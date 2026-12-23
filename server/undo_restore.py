"""Compare a checkpoint with the folder now, and put files back without ever losing content."""
import errno
import hashlib
import json
import os
import stat
import unicodedata

from fs_paths import WINDOWS, is_link, key, long_path, real_name, real_path, unusable
from undo_activity import stamp
from undo_old import LFS, OldMark
from undo_scan import MAX_FILE, covering, plain_path
from undo_store import short

_SQLITE = ("-wal", "-shm", "-journal")

REASONS = {      # words imposed, but for "name" and "file_in_way"
    "big": ("quá lớn nên mốc không giữ nội dung", "too big, so this point does not hold its content"),
    "ignored": ("nằm trong .gitignore nên mốc không giữ nội dung", "listed in .gitignore, so this point does not hold its content"),
    "link": ("là liên kết tới chỗ khác, Hoàn tác không đụng vào", "a link to another place, which Undo does not touch"),
    "locked": ("lúc tạo mốc không đọc được nên mốc không giữ nội dung",
               "could not be read when this point was made, so its content is not held"),
    "skipped": ("thư mục này không được chụp vào mốc", "restore points do not cover this folder"),
    "big_now": ("bản hiện tại quá lớn để cất trước khi hoàn tác", "the present version: too big to save before undoing"),
    "locked_now": ("bản hiện tại đang không đọc được", "the present version: cannot be read right now"),
    "new_big": ("mới có sau mốc nhưng quá lớn để cất trước khi hoàn tác", "new since this point, but too big to save before undoing"),
    "new_ignored": ("mới có sau mốc nhưng nằm trong .gitignore nên không cất được trước khi hoàn tác",
                    "new since this point, but listed in .gitignore, so it cannot be saved before undoing"),
    "new_link": ("mới có sau mốc nhưng là liên kết tới chỗ khác", "new since this point, but a link to another place"),
    "theirs": ("đã đổi sau lần cuối Naota làm việc, có thể do bạn sửa", "changed after Naota last worked, possibly by you"),
    "unsure": ("không chắc do Naota hay bạn sửa", "not certain whether Naota or you changed it"),
    "unknown": ("không còn ghi chép file này do Naota sửa hay do bạn sửa",
                "there is no record left of whether Naota or you changed this file"),
    "unknown_age": ("mốc tạo từ bản NAOTA cũ, không rõ file này có từ trước hay không",
                    "this point comes from an older NAOTA, which did not note whether the file already existed"),
    "lfs": ("mốc cũ chỉ giữ con trỏ Git LFS, không giữ nội dung thật",
            "this older point holds only the Git LFS pointer, not the real content"),
    "db": ("là cơ sở dữ liệu SQLite còn file -wal hoặc -journal bên cạnh: có chương trình đang dùng, hoặc lần trước tắt ngang. "
           "Đổi nó lúc này sẽ làm hỏng dữ liệu; hãy tắt chương trình đó, hay mở rồi đóng lại cho nó ghi nốt, rồi hoàn tác lại",
           "a SQLite database with a -wal or -journal file beside it: a program is using it, or it was cut off last time. "
           "Changing it now would damage the data; close that program, or open and close it so it finishes writing, then undo again"),
    "linked": ("đang có một liên kết trỏ tới file này", "a link points to this file"),
    "moving": ("file vừa đổi trong lúc hoàn tác, hãy thử lại", "the file changed during the Undo, please try again"),
    "damaged": ("bản cất của file này bị hỏng", "the saved copy of this file is damaged"),
    "in_way": ("chỗ này đang là một thư mục có file bên trong", "a folder with files is there now"),
    "file_in_way": ("có file nằm đúng chỗ thư mục của nó", "a file stands where its folder should be"),
    "name": ("tên file không dùng được trên máy này", "this machine cannot use the name"),
}


class Names:
    """Find a name again although its letter case changed, as a disk that ignores case allows."""

    def __init__(self, ws, names):
        self.ws, self.names, self.folded = ws, names, {_fold(n): n for n in names}

    def find(self, rel):
        """The name in `names` that is the file (or `folder/`) now called `rel`, or None."""
        if rel in self.names:
            return rel
        was = self.folded.get(_fold(rel))
        try:        # asked of the disk itself: a Linux server may work on a Windows or macOS folder
            one, two = (os.lstat(long_path(os.path.join(self.ws, r.rstrip("/")))) for r in (was, rel)) if was else (0, 1)
            return was if was and os.path.samestat(one, two) else None
        except OSError:
            return None

    def cover(self, rel):
        """The same for `rel` or the nearest folder above it."""
        while rel:
            was = self.find(rel)
            if was is not None:
                return was
            rel = rel[:rel.rstrip("/").rfind("/") + 1]
        return None


def _fold(name):
    return unicodedata.normalize("NFC", name).casefold()


class Item:
    """One file that differs. `why` tells in advance that it cannot be put back."""

    def __init__(self, state, rel, why="", now=None, was=None, name_now=None):
        self.state, self.rel, self.why, self.now, self.was = state, rel, why, now, was
        self.name_now = name_now or rel     # differs from rel only in letter case


def compare(mark, now):
    """Items that differ between a checkpoint and a snapshot of the present, plus side notes [(name, reason)]."""
    ws, items, taken = now.ws, [], set()
    present = Names(ws, now.files)
    old = isinstance(mark, OldMark)
    small = []
    for rel, was in mark.files.items():
        name = present.find(rel)
        path = plain_path(ws, rel)
        if name:
            taken.add(name)
            f = now.files[name]
            same = mark.same(was, long_path(os.path.join(ws, name)), f[1]) if old else f[0] == was[0]
            runs = 0o100 if old else 0o111      # git only knew whether a file can be run at all
            if not same or name != rel or (not WINDOWS and (f[2] ^ was[2]) & runs):
                items.append(Item("M", rel, "", f, was, name))
        elif unusable(rel) or ("\\" in rel and WINDOWS):
            items.append(Item("D", rel, "name", None, was))
        elif path is None:
            items.append(Item("M", rel, "link", None, was))
        elif os.path.lexists(long_path(path)) and not os.path.isdir(long_path(path)):
            here = covering(now.left, rel)
            why = "big_now" if here and here[0] == "big" or os.path.getsize(long_path(path)) > MAX_FILE else "locked_now"
            items.append(Item("M", rel, why, None, was))
        else:
            items.append(Item("D", rel, "", None, was))
            continue
        if old and mark.left is None and items and items[-1].rel == rel and was[1] < 1024:
            small.append(items[-1])
    if old and mark.left is None:
        small += [i for i in items if i.state == "D" and i.was[1] < 1024]
        held = dict(mark.store.contents([i.was[0] for i in small]))
        for i in small:
            if (held.get(i.was[0]) or b"").startswith(LFS):
                i.why = i.why or "lfs"
    left = mark.left if mark.left is not None else {}
    known = Names(ws, left)
    rules = [(files.get(".gitignore") or [""])[0] for files in (mark.files, now.files)]
    renamed = {}        # folders never kept whose letter case changed: named once, not file by file
    unsure = "" in left and rules[0] != rules[1]    # a crowd of ignored files at the top, and other rules since
    for rel, f in now.files.items():
        if rel in taken:
            continue
        was = known.cover(rel)
        if mark.left is None:
            items.append(Item("A", rel, "unknown_age", f))
        elif was is None:
            if not unsure or "/" in rel:
                items.append(Item("A", rel, "", f))
        elif _fold(was) == _fold(rel) and [f[1], f[3]] != left[was][1:]:
            items.append(Item("M", rel, left[was][0], f))
        elif not rel.startswith(was):
            renamed[rel[:len(was)]] = left[was][0]
    notes = _outside(mark, now, known, items) + list(renamed.items())
    _mark_databases(ws, items)
    links = {key(real_path(os.path.join(ws, r))) for r, v in now.left.items() if v[0] == "link"}
    for i in items:
        if i.state == "A" and not i.why and key(os.path.join(ws, i.rel)) in links:
            i.why = "linked"
    items.sort(key=lambda i: i.rel)
    return items, notes


def _outside(mark, now, known, items):
    """Things whose content is never kept: heavy files and links are listed, the rest is at most a note."""
    ws, left, held, notes = now.ws, known.names, Names(now.ws, mark.files), []
    if mark.left is None:
        return [(r, "unknown_age") for r, v in now.left.items() if v[0] == "big" and r not in mark.files]
    for rel, v in now.left.items():
        if v[0] == "skipped" or held.find(rel) is not None:
            continue
        was = known.cover(rel)
        if v[0] in ("big", "link"):
            if was is None:
                items.append(Item("A", rel, "new_" + v[0]))
            elif _fold(was) == _fold(rel) and left[was][1:] != v[1:]:
                items.append(Item("M", rel, v[0]))
        elif v[0] == "ignored" and was is None:
            notes.append((rel, "new_ignored"))
    for rel, v in left.items():
        gone = rel not in now.left and rel not in now.files and not os.path.lexists(long_path(os.path.join(ws, rel)))
        if gone and v[0] in ("big", "link", "locked"):
            items.append(Item("D", rel, v[0]))
        elif gone and rel.rstrip("/").rsplit("/", 1)[-1] in ("build", "dist"):
            notes.append((rel, "skipped"))
    return notes


def _database(rel):
    return next((rel[:-len(s)] for s in _SQLITE if rel.endswith(s)), rel)


def _in_use(ws, rel):
    base = os.path.join(ws, _database(rel))
    return any(os.path.lexists(long_path(base + s)) for s in ("-wal", "-journal"))


def _mark_databases(ws, items):
    for i in items:
        if not i.why and _in_use(ws, i.rel):
            i.why = "db"


def put_back(service, sid, mark, mode, only, activity):
    """Do the undo. mode: safe, all, one. Returns (names put back, [(name, reason)], id of the new checkpoint).

    Raises whatever stops the checkpoint of the present state: then nothing was changed.
    """
    store, ws = service.store, mark.ws
    now = store.snapshot(ws, keep=False, force=mark.files, max_files=None)
    items, notes = compare(mark, now)
    if only is not None:
        items, notes = [i for i in items if key(i.rel) == key(only)], [n for n in notes if key(n[0]) == key(only)]
        was = Names(ws, mark.left or {}).cover(only)
        if not items and not notes and was is not None and Names(ws, mark.files).find(only) is None:
            notes = [(only, mark.left[was][0])]     # asked for by name, so it is answered by name
    chosen, left = [], []
    for i in items:
        why = i.why
        if not why and mode == "safe":
            who = activity.whose(os.path.join(ws, i.name_now), i.now[0] if i.now else "",
                                 stamp(i.now[3], i.now[4]) if i.now else 0)
            why = "" if who == "ours" else who
        (left.append((i.rel, why)) if why else chosen.append(i))
    left += notes
    if not chosen:
        return [], left, ""
    pre = store.snapshot(ws, force=[i.name_now for i in chosen if i.now], max_files=None)
    head = service.publish_before_undo(pre, sid)
    work = _Work(service, sid, mark, pre, head["id"], activity, now)
    done = work.run(chosen)
    return done, left + work.left, head["id"]


class _Work:
    """One undo while it writes."""

    def __init__(self, service, sid, mark, pre, pre_id, activity, now):
        self.service, self.store, self.sid, self.mark, self.ws = service, service.store, sid, mark, mark.ws
        self.pre, self.pre_id, self.activity, self.now, self.left = pre, pre_id, activity, now, []
        self.journal = os.path.join(self.store.root, "undoing", short(key(self.ws), 16) + ".json")

    def run(self, chosen):
        chosen = [i for i in chosen if self._saved(i)]
        plan = [(os.path.join(self.ws, i.rel), i) for i in chosen]
        done, before = [], dict(self.activity.written)
        fresh = {}
        # Written down first: if NAOTA is stopped halfway, what it already put back still counts as its own.
        for path, i in plan:
            if i.was and not isinstance(self.mark, OldMark):
                self.activity.written[key(path)] = i.was[0]
        os.makedirs(os.path.dirname(self.journal), exist_ok=True)
        try:
            self.activity.save()
            with open(self.journal, "w", encoding="utf-8") as log:
                removed = [i for i in chosen if i.state == "A"]
                for i in sorted(removed, key=lambda i: -i.rel.count("/")) + [i for i in chosen if i.state != "A"]:
                    self._note(log, i.rel)
                    why = self._one(i, fresh)
                    self._note(log, "")
                    if why:
                        self.left.append((i.rel, why))
                    else:
                        done.append(i.rel)
        finally:
            good = set(done)
            for path, i in plan:
                k = key(path)
                if i.rel in good:
                    self.activity.ours(path, fresh.get(i.rel, ""))
                else:
                    self.activity.written.pop(k, None)
                    if k in before:
                        self.activity.written[k] = before[k]
            for step in (self.activity.save, lambda: os.unlink(self.journal)):
                try:
                    step()
                except OSError:
                    pass        # the files are back already; only the record is poorer
        return sorted(done)

    def _note(self, log, rel):
        log.write(json.dumps({"sid": self.sid, "ws": self.ws, "moc": self.pre_id, "file": rel}) + "\n")
        log.flush()

    def _saved(self, i):
        """The present version must be in the new checkpoint and readable from it."""
        if not i.now:
            return True
        f = self.pre.files.get(i.name_now)
        if not f or f[0] != i.now[0]:
            self.left.append((i.rel, "moving"))
            return False
        if self.store.content(f[0]) is None:
            data = self._read(os.path.join(self.ws, i.name_now))
            if data is None or hashlib.sha256(data).hexdigest() != f[0]:
                self.left.append((i.rel, "moving"))
                return False
            self.store.save_again(self.pre, f[0], data)
            if self.store.content(f[0]) is None:
                self.left.append((i.rel, "damaged"))
                return False
        return True

    @staticmethod
    def _read(path):
        try:
            with open(long_path(path), "rb") as f:
                return f.read()
        except OSError:
            return None

    def _one(self, i, fresh):
        """Put one file back; returns '' or the reason it was left alone."""
        if _in_use(self.ws, i.rel):
            return "db"
        path = plain_path(self.ws, i.name_now)
        if not path:
            return "link"
        try:
            if i.state == "A":
                data = self._read(path)
                if data is None or hashlib.sha256(data).hexdigest() != i.now[0]:
                    return "moving"
                os.unlink(long_path(path))
                return ""
            data = self.mark.content(i.was[0]) if isinstance(self.mark, OldMark) else self.store.content(i.was[0])
            if data is None:
                return "damaged"
            fresh[i.rel] = hashlib.sha256(data).hexdigest()
            if i.name_now != i.rel:
                self._fix_case(i.rel)
            path = os.path.join(self.ws, i.rel)
            return self._overwrite(path, i, data) if i.now else self._create(path, i, data)
        except OSError as e:
            return "disk:%s" % (e.errno or 0)

    def _fix_case(self, rel):
        """Give a file or folder its old name back where only the letter case changed."""
        at = self.ws
        for part in rel.split("/"):
            name = real_name(at, part)
            if name != part and os.path.lexists(long_path(os.path.join(at, name))):
                os.rename(long_path(os.path.join(at, name)), long_path(os.path.join(at, part)))
            at = os.path.join(at, part)

    def _overwrite(self, path, i, data):
        """Write into the very same file, so its owner, rights and open readers stay."""
        with open(long_path(path), "r+b", buffering=0) as f:
            had = f.read()
            if hashlib.sha256(had).hexdigest() != i.now[0]:
                return "moving"
            if had != data:
                try:
                    _write_all(f, data)
                except OSError as e:
                    try:
                        _write_all(f, had)
                    except OSError:
                        return "half:%s" % (e.errno or 0)
                    raise
        if not WINDOWS and (i.now[2] ^ i.was[2]) & 0o111:
            os.chmod(path, (stat.S_IMODE(i.now[2]) & ~0o111) | (i.was[2] & 0o111))
        return ""

    def _create(self, path, i, data):
        at = self.ws
        for part in i.rel.split("/")[:-1]:
            at = os.path.join(at, part)
            if is_link(at):
                return "link"
            if os.path.lexists(long_path(at)) and not os.path.isdir(long_path(at)):
                return "file_in_way"
        os.makedirs(long_path(os.path.dirname(path)), exist_ok=True)
        if os.path.isdir(long_path(path)) and not _remove_empty(long_path(path)):
            return "in_way"
        try:
            f = open(long_path(path), "xb", buffering=0)
        except FileExistsError:
            return "moving"
        try:
            with f:
                _write_all(f, data)
        except OSError:
            os.unlink(long_path(path))
            raise
        if not WINDOWS:
            os.chmod(path, stat.S_IMODE(i.was[2]))
        return ""


def _write_all(f, data):
    f.seek(0)
    view = memoryview(data)
    while view:
        n = f.write(view)
        if not n:
            raise OSError(errno.EIO, "nothing written")
        view = view[n:]
    f.truncate(len(data))
    os.fsync(f.fileno())


def _remove_empty(folder):
    """Remove a folder that holds nothing but empty folders."""
    for at, dirs, files in os.walk(folder):
        if files or any(is_link(os.path.join(at, d)) for d in dirs):
            return False
    for at, _, _ in os.walk(folder, topdown=False):
        os.rmdir(at)
    return True


def interrupted(root):
    """Undo runs that were cut off: [{"sid", "ws", "moc", "file"}]. Their notes are removed."""
    out, folder = [], os.path.join(root, "undoing")
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for name in names:
        path, last = os.path.join(folder, name), None
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        if line.endswith("\n") and all(isinstance(row[k], str) for k in ("sid", "ws", "moc", "file")):
                            last = row
                    except (ValueError, KeyError, TypeError):
                        continue
            os.unlink(path)
        except OSError:
            continue
        if last:
            out.append(last)
    return out
