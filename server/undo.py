"""Undo for chats that let an AI change files: the public face of the undo_* modules."""
import os
import re
import threading
from collections import OrderedDict

from file_reader import split_lines
from fs_paths import disk_reason, inside, key, long_path, real_path
from line_diff import unified
from undo_activity import Activity, sha_of
from undo_old import LFS, BookLocked, OldStore
from undo_restore import REASONS, Names, compare, interrupted, put_back
from undo_scan import MAX_FILE, MAX_FILES, TooMany, plain_path, unfit
from undo_store import CAP, KEEP, NoRoom, Store
from undo_cli import CliTurns

DIFF_CAP = 60_000       # imposed: characters of one file's difference
NAMED = 40              # imposed: files left alone that are named, the rest is a number
CHATS = 5_000           # chats whose turn counter stays in memory


class UndoError(Exception):
    """A request that cannot be done; the text is ready for the owner."""


class _Turn:
    def __init__(self):
        self.number, self.done, self.locks, self.lock = 1, set(), {}, threading.Lock()


class Undo(CliTurns):
    """One per server. `private` are NAOTA's other own folders, never copied; `log(text)` gets full reasons."""

    def __init__(self, state_dir, pick, private=(), cap=CAP, log=None):
        root = os.path.join(real_path(state_dir), "checkpoints")
        self.pick, self.log = pick, log or (lambda text: None)
        self.store = Store(root, [real_path(p) for p in private], cap, OldStore(root))
        self._lock = threading.Lock()
        self._turns, self._records, self._folders = OrderedDict(), OrderedDict(), {}
        self._checked = False
        CliTurns.__init__(self)

    # ------------------------------------------------ engines that use NAOTA's own tools

    def new_turn(self, sid):
        """A turn starts. Quick and never blocks, safe on the shared loop."""
        with self._lock:
            turn = self._turns.get(sid)
            if turn:
                fresh = _Turn()
                fresh.number = turn.number + 1
                turn = fresh
            self._turns[sid] = turn or _Turn()
            self._turns.move_to_end(sid)
            while len(self._turns) > CHATS:
                self._turns.popitem(last=False)

    def before_change(self, sid, ws, reason):
        """Save a checkpoint unless this turn has one. Returns a warning or ''. May take long, never raises."""
        try:
            ws = real_path(ws)
            with self._lock:
                turn = self._turns.setdefault(sid, _Turn())
            with turn.lock:
                mine = turn.locks.setdefault(key(ws), threading.Lock())
            with mine:      # a second change of the same turn waits here until the checkpoint is there
                if key(ws) in turn.done:
                    return ""
                turn.done.add(key(ws))
                self._save(sid, ws, reason, turn.number)
            return ""
        except Exception as e:
            return self.pick("(Không tạo được mốc khôi phục trước thao tác này: %s. Hoàn tác sẽ không có mốc của lượt này.)",
                             "(No restore point could be made before this action: %s. Undo will have no point for this turn.)") % self._why(e)

    def note_activity(self, sid, path=None):
        """The AI wrote `path`, or (without a path) ran a command."""
        try:
            record = self._record(sid)
            path = real_path(path) if path else ""
            sha = sha_of(path) if path else ""
            with record.lock:
                record.touch()
                if path:
                    record.ours(path, sha)
                record.save()
        except Exception:
            pass        # undo knows a little less; the AI's work goes on

    def hooks(self, sid, workspaces):
        """(checkpoint, touched) as file_tools.Turn wants them, for the pinned folders of a chat."""
        roots = sorted((real_path(w) for w in workspaces), key=len, reverse=True)

        def folder(path):
            return next((r for r in roots if inside(path, r)), None)

        def checkpoint(path, reason):
            ws = folder(path)
            return self.before_change(sid, ws, reason) if ws else ""
        return checkpoint, lambda path: self.note_activity(sid, path)

    def forget(self, sid):
        """The chat was deleted: its checkpoints, records and contents go too. May take long."""
        with self._lock:
            self._turns.pop(sid, None)
            record = self._records.pop(sid, None) or Activity(self.store.root, sid)
        self.cli_forget(sid)
        heads, known = self._heads(sid), os.path.exists(record.path)
        self.store.discard(heads)
        try:
            os.unlink(record.path)
        except OSError:
            pass
        if heads or known:
            self.store.clear_out()

    # ------------------------------------------------ inside

    def _record(self, sid):
        with self._lock:
            record = self._records.get(sid)
            if not record:
                record = self._records[sid] = Activity(self.store.root, sid)
                while len(self._records) > CHATS:
                    self._records.popitem(last=False)
            self._records.move_to_end(sid)
            return record

    def _folder_lock(self, ws):
        """One undo at a time in a folder. Saving takes no lock, so chats never wait for each other's copies."""
        with self._lock:
            return self._folders.setdefault(key(ws), threading.Lock())

    def _fit(self, ws):
        if not os.path.isdir(long_path(ws)):
            raise FileNotFoundError(2, "gone")
        if unfit(ws):
            raise NoRoom("home")

    def _admit(self, weight, need):
        """Room for a checkpoint of NAOTA's own tools: old ones make way, a hopeless one is refused at once."""
        if need > self.store.cap:
            raise NoRoom("heavy")
        if not self.store.make_room(need):
            raise NoRoom("full")

    def _save(self, sid, ws, reason, number):
        self._fit(ws)
        heads = self._heads(sid)        # also proves the list can be read before anything is added
        snap = self.store.snapshot(ws, admit=self._admit)
        record = self._record(sid)
        with record.lock:
            record.notice_owner(snap)
            record.save()
        self.store.publish(snap, sid, self._turn_number(heads, sid, number), str(reason or ""))
        self._trim(sid, ws)

    def _turn_number(self, heads, sid, number):
        """Turn numbers go on from the checkpoints of an earlier run of the server."""
        with self._lock:
            turn = self._turns.get(sid)
            if turn and not hasattr(turn, "base"):
                last = max((int(h.get("luot") or 0) for h in heads), default=0)
                turn.base = max(0, last + 1 - number)
            return number + (turn.base if turn else 0)

    def publish_before_undo(self, snap, sid):
        last = max((int(h.get("luot") or 0) for h in self._heads(sid)), default=0)
        return self.store.publish(snap, sid, last, self.pick("trước khi hoàn tác", "before undoing"))

    def _trim(self, sid, ws):
        mine = [h for h in self._heads(sid) if key(h["ws"]) == key(ws) and h["id"] not in self.store.busy]
        if len(mine) > KEEP:
            self.store.discard(mine[:len(mine) - KEEP])

    def _heads(self, sid):
        """Checkpoints of a chat, oldest first."""
        return sorted(self.store.old.marks(sid) + self.store.marks(sid), key=lambda h: h["luc"])

    def _why(self, e):
        pick = self.pick
        if isinstance(e, TooMany):
            return pick("thư mục có hơn %d file", "the folder has more than %d files") % MAX_FILES
        if isinstance(e, NoRoom):
            full = self.store.cap // (1024 * 1024)
            return pick(*{
                "home": ("thư mục làm việc là gốc ổ đĩa hoặc thư mục home", "the working folder is a drive root or the home folder"),
                "heavy": ("thư mục quá nặng so với chỗ dành cho mốc hoàn tác", "the folder is too heavy for the space kept for undo"),
                "heavy_cli": ("thư mục nặng hơn 300 MB", "the folder is over 300 MB"),
                "full": ("kho mốc đã quá %d MB" % full, "the store of restore points is over %d MB" % full),
                "late": ("thư mục lưu không kịp trong 5 giây", "the folder could not be saved within 5 seconds"),
            }[e.why])
        if isinstance(e, BookLocked):
            return pick("sổ mốc đang bị chương trình khác giữ", "another program holds the list of undo points")
        if isinstance(e, OSError):
            return disk_reason(e, pick)
        return pick("có lỗi khi lưu mốc", "saving the undo point failed")

    def _reason(self, why):
        kind, _, code = why.partition(":")
        if not code:
            return self.pick(*REASONS[kind])
        said = disk_reason(OSError(int(code), ""), self.pick)
        return self.pick("lỗi: %s", "error: %s") % said if kind == "disk" else self.pick(
            "file đang ghi dở vì %s; bản trước khi hoàn tác nằm trong mốc an toàn",
            "left half written because of %s; the safety point holds it as it was") % said

    # ------------------------------------------------ what the owner sees

    def list_marks(self, sid):
        """{"moc": [...]}, newest first."""
        self.cli_settle(sid)
        self._after_a_stop()
        broken = self._record(sid).broken
        rows = self._guard(lambda: self._heads(sid))[::-1]
        out = [{"id": h["id"], "ws": h["ws"], "luc": h["luc"], "luot": h.get("luot") or 0, "ly_do": h.get("ly_do") or ""}
               for h in rows]
        for i, name in broken.items():
            for row in (r for r in out if r["id"] == i):
                row["ly_do"] = self.pick(
                    'trước khi hoàn tác. Lần hoàn tác đó bị ngắt giữa chừng, file "%s" có thể đang ghi dở; mốc này giữ bản đầy đủ của nó',
                    'before undoing. That Undo was cut short and "%s" may be half written; this point holds it whole') % name \
                    if name else self.pick(
                    "trước khi hoàn tác. Lần hoàn tác đó bị ngắt giữa chừng nên mới trả lại một phần; mốc này giữ trạng thái ngay trước đó",
                    "before undoing. That Undo was cut short, so only part went back; this point holds the state right before it")
        return {"moc": out}

    def view(self, sid, mark_id, file=None):
        """{"ws", "file": [{"trang_thai", "file", "vi_sao"?}]}, or {"diff"} for one file."""
        self.cli_settle(sid)
        head, mark = self._open(sid, mark_id)
        return self._guard(lambda: self._diff(mark, file) if file else self._differences(mark))

    def restore(self, sid, mark_id, everything=False, file=None):
        """Go back. {"ok", "da_tra", "giu_nguyen", "moc_truoc_khi_hoan_tac"}"""
        self.cli_settle(sid)
        head, mark = self._open(sid, mark_id)
        if file:
            self._inside(mark.ws, file)
        record = self._record(sid)

        def work():
            with self._folder_lock(mark.ws), record.lock:
                self.store.busy.add(mark_id)
                try:
                    done = put_back(self, sid, mark, "one" if file else "all" if everything else "safe", file or None, record)
                    if record.broken.pop(mark_id, None) is not None:
                        record.save()
                    return done
                finally:
                    self.store.busy.discard(mark_id)
        done, left, pre = self._guard(work, self.pick("Chưa hoàn tác gì cả vì không cất được trạng thái hiện tại trước: %s",
                                                      "Nothing was undone, because the present state could not be saved: %s"))
        said = ["%s (%s)" % (rel, self._reason(why)) for rel, why in left[:NAMED]]
        if len(left) > NAMED:
            said.append(self.pick("… và %d mục khác", "… and %d more") % (len(left) - NAMED))
        return {"ok": True, "da_tra": done, "giu_nguyen": said, "moc_truoc_khi_hoan_tac": pre}

    def _guard(self, work, frame=None):
        try:
            return work()
        except UndoError:
            raise
        except Exception as e:
            raise UndoError((frame or self.pick("Không làm được: %s.", "Could not do it: %s.")) % self._why(e)) from e

    def _open(self, sid, mark_id):
        pick = self.pick
        head = next((h for h in self._guard(lambda: self._heads(sid)) if h["id"] == mark_id), None)
        if not head:
            raise UndoError(pick("không có mốc đó trong phiên này", "this session has no such point"))
        if not os.path.isdir(long_path(head["ws"])):
            raise UndoError(pick("thư mục làm việc của mốc này không còn trên đĩa", "the working folder of this point is no longer on disk"))
        try:
            mark = self.store.open_mark(head) if "path" in head else self.store.old.open_mark(head)
        except Exception:
            mark = None
        if mark is None:
            raise UndoError(pick("Không mở được mốc này: kho bị hỏng, hoặc máy không có git (mốc cũ cần git).",
                                 "This undo point cannot be opened: the store is damaged, or git is missing (old ones need it)."))
        return head, mark

    def _differences(self, mark):
        items, _ = compare(mark, self.store.snapshot(mark.ws, keep=False, force=mark.files, max_files=None))
        return {"ws": mark.ws, "file": [{"trang_thai": i.state, "file": i.rel, **({"vi_sao": self._reason(i.why)} if i.why else {})}
                                        for i in items]}

    def _inside(self, ws, rel):
        path = None if re.match(r"[/\\]|[A-Za-z]:", rel) or "\0" in rel or (os.name == "nt" and ":" in rel) else plain_path(ws, rel)
        if not path:
            raise UndoError(self.pick("đường dẫn nằm ngoài thư mục làm việc", "the path is outside the working folder"))
        return path

    def _diff(self, mark, rel):
        pick, path, was = self.pick, long_path(self._inside(mark.ws, rel)), mark.files.get(rel)

        def cannot(why):
            return {"diff": pick("(không so được: %s)", "(cannot compare: %s)") % self._reason(why)}
        note = None if was else Names(mark.ws, mark.left or {}).find(rel)
        if note:
            return cannot(mark.left[note][0])
        old = b""
        if was:
            old = mark.content(was[0]) if hasattr(mark, "content") else self.store.content(was[0])
            if old is None:
                return cannot("damaged")
            if mark.left is None and old.startswith(LFS):
                return cannot("lfs")
        new = b""
        if os.path.isfile(path):
            if os.path.getsize(path) > MAX_FILE:
                return cannot("big_now" if was else "new_big")
            try:
                with open(path, "rb") as f:
                    new = f.read()
            except OSError:
                return cannot("locked_now")
        elif not was:
            raise UndoError(pick("Không có file này.", "There is no such file."))
        try:
            if b"\0" in old + new:
                raise ValueError
            a, b = (split_lines(t.decode("utf-8-sig")) for t in (old, new))
        except ValueError:
            return {"diff": ""}
        text = unified(a, b, pick("mốc/", "point/") + rel, pick("hiện tại/", "now/") + rel)
        if len(text) > DIFF_CAP:
            text = text[:DIFF_CAP] + "\n" + pick("… [diff dài %d ký tự, đã cắt]", "… [the diff has %d characters, cut here]") % len(text)
        return {"diff": text}

    def _after_a_stop(self):
        """Once per start: undo runs that were cut off are remembered with the checkpoint that holds whole files."""
        with self._lock:
            if self._checked:
                return
            self._checked = True
        for row in interrupted(self.store.root):
            record = self._record(row["sid"])
            with record.lock:
                record.broken[row["moc"]] = row["file"]
                path = plain_path(row["ws"], row["file"]) if row["file"] else None
                if path and os.path.isfile(long_path(path)):
                    record.ours(path, sha_of(path))
                record.save()
