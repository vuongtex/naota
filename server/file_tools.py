"""The five file tools given to a model: read, list, write, edit, search."""
import asyncio
import inspect
import os
import sys
import threading
import time
from weakref import WeakValueDictionary

import edit_report
import file_search
from file_guard import FileGuard, Stop, NeedsApproval, READ_ONLY, DRAFT, FULL, Turn  # noqa: F401 (re-exported)
from file_ledger import Ledger
from file_reader import (EMPTY, IMAGES, cut_page, looks_numbered, number, open_text, split_lines, truth)
from fs_paths import Changed, Refused, disk_reason, is_link, long_path, read_bytes, slashes, write_replacing
from syntax_check import fresh_error
from text_edit import replace_text

PAGE_LINES = 2_000      # imposed
PAGE_CHARS = 50_000     # imposed
LIST_CAP = 300          # imposed
EDIT_CAP = 5 * 1024 * 1024  # imposed
ADVISE_AFTER = 3        # imposed: failed edits in a row before advising to read again
EDIT_TIME = 15          # imposed: seconds; an edit gives up then if another program keeps rewriting the file
NAMED = edit_report.PLACES  # skipped files named; the rest is a number, as with places
NOTE_ROOM = 200         # characters kept free for the notes around a page
FIND_ROOM = 5_000       # the same around search results, which name the files left out


def _schema(required, **props):
    return {"type": "object", "properties": {k: v if isinstance(v, dict) else {"type": v} for k, v in props.items()},
            "required": required}


TOOLS = [       # name, does it write, description, parameters
    ("naota_read_file", False,
     "Read a file: text, code, PDF, Word, Excel. Paths are relative to the brain or the working folder; a file just "
     "attached in chat is read by its full path. offset (first line, from 1) and limit (lines) read part of it and "
     "number the lines as `12|text`.",
     _schema(["path"], path="string", offset="integer", limit="integer")),
    ("naota_list_dir", False, "List a folder. Without path: the brain.", _schema([], path="string")),
    ("naota_write_file", True,
     "Create a file or replace all of it. To change a few lines use naota_edit_file instead of overwriting. "
     "Read an existing project file in full first.",
     _schema(["path", "content"], path="string", content="string")),
    ("naota_edit_file", True,
     "Replace one passage of a file; the rest stays untouched. Copy old_string from the file without line numbers, "
     "with enough lines around it to fit one place only, or set replace_all.",
     _schema(["path", "old_string", "new_string"], path="string", old_string="string", new_string="string",
             replace_all="boolean")),
    ("naota_search_files", False,
     "Find text inside files (regular expression; results are path:line:text) or, with target=files, find files by "
     "name (*.py or part of a name). Default place: the working folder.",
     _schema(["pattern"], pattern="string", target={"type": "string", "enum": ["content", "files"]}, path="string",
             file_glob="string", limit="integer", offset="integer", context="integer")),
]


class FileTools(FileGuard):
    """Lives as long as the server: it remembers what each chat has read."""

    def __init__(self):
        self.ledger = Ledger()
        self._door, self._locks = threading.Lock(), WeakValueDictionary()   # file -> lock, while anyone uses it

    async def call(self, name, turn, args):
        """Run one tool by name. Always returns text."""
        work = {"naota_read_file": self._read, "naota_list_dir": self._list, "naota_write_file": self._write,
                "naota_edit_file": self._edit, "naota_search_files": self._search}.get(name)
        pick = turn.pick
        if not work:
            return "ERROR: " + pick("không có công cụ này", "no such tool")
        args = args if isinstance(args, dict) else {}
        try:
            try:
                text = await asyncio.to_thread(self._guarded, work, turn, args, None)
            except NeedsApproval as ask:
                allowed, said = await self._approval(turn, name, args, ask.spot)
                if not allowed:
                    return self._finish(turn, "ERROR: " + (said or pick("việc ghi này chưa được duyệt",
                                                                       "this write was not approved")))
                text = await asyncio.to_thread(self._guarded, work, turn, args, ask.spot.real)
                text += "\n" + said if said else ""
        except NeedsApproval:
            text = "ERROR: " + pick("đường dẫn đã đổi trong lúc chờ duyệt, chưa ghi gì",
                                    "the path changed while waiting for approval; nothing was written")
        except Exception as e:      # nothing may escape to the caller
            text = "ERROR: " + pick("công cụ gặp lỗi bất ngờ (%s)", "the tool failed unexpectedly (%s)") % type(e).__name__
        return self._finish(turn, text)

    async def read_file(self, turn, args):
        return await self.call("naota_read_file", turn, args)

    async def list_dir(self, turn, args):
        return await self.call("naota_list_dir", turn, args)

    async def write_file(self, turn, args):
        return await self.call("naota_write_file", turn, args)

    async def edit_file(self, turn, args):
        return await self.call("naota_edit_file", turn, args)

    async def search_files(self, turn, args):
        return await self.call("naota_search_files", turn, args)

    # -- frame

    @staticmethod
    async def _approval(turn, name, args, spot):
        action = turn.pick("ghi vào %s", "write to %s") % slashes(spot.real)
        if inspect.iscoroutinefunction(turn.approve):
            got = await turn.approve(name, args, action)
        else:       # may wait long for a person, so it gets a thread of its own, not one of the shared pool
            loop, done = asyncio.get_running_loop(), asyncio.Event()
            box = []

            def ask():
                try:
                    box.append(turn.approve(name, args, action))
                except Exception:
                    box.append(False)
                try:
                    loop.call_soon_threadsafe(done.set)
                except RuntimeError:        # the server is stopping
                    pass
            threading.Thread(target=ask, daemon=True).start()
            await done.wait()
            got = await box[0] if inspect.isawaitable(box[0]) else box[0]
        return (bool(got[0]), str(got[1] or "")) if isinstance(got, (tuple, list)) else (got is True, "")

    @staticmethod
    def _guarded(work, turn, args, approved):
        try:
            return work(turn, args, approved)
        except Stop as e:
            return str(e)
        except Refused as e:
            return FileGuard.refused(turn, e.why, args.get("path"))
        except OSError as e:
            return "ERROR: " + turn.pick("Không làm được: %s.", "Could not do it: %s.") % disk_reason(e, turn.pick)

    @staticmethod
    def _finish(turn, text):
        try:
            text = turn.mask(text)
        except Exception:       # unmasked text must not go out
            return "ERROR: " + turn.pick("không che được nội dung nên không trả ra", "the text could not be masked, so it is withheld")
        if len(text) <= turn.answer_cap:
            return text
        note = "\n" + turn.pick("(đã cắt vì quá dài)", "(cut: too long)")
        return text[:max(0, turn.answer_cap - len(note))].rpartition("\n")[0] + note

    def _lock(self, path):
        """The one lock of this file; whoever writes holds on to it until done."""
        with self._door:
            return self._locks.setdefault(self.lock_key(path), threading.Lock())

    @staticmethod
    def _before(turn, spot, reason):
        """Save a checkpoint for a project file; returns the warning to pass on."""
        if spot.area != "work" or not turn.session or not turn.checkpoint:
            return ""
        try:
            return turn.checkpoint(spot.real, reason) or ""
        except Exception:
            return turn.pick("Lượt này không lưu được mốc hoàn tác.", "No undo point could be saved for this turn.")

    @staticmethod
    def _after(turn, spot):
        if spot.area == "work" and turn.session and turn.touched:
            try:
                turn.touched(spot.real)
            except Exception:
                pass        # the file is already written; undo only knows less

    # -- read

    def _read(self, turn, args, _):
        pick, typed = turn.pick, self.path_of(turn, args)
        spot = turn.places.find(typed, uploads=turn.allow_uploads)
        self.check_sealed(turn, "naota_read_file", spot, typed)
        self.check_bot_secret(turn, spot)
        if os.path.isdir(long_path(spot.real)):
            raise Stop("ERROR: " + pick("Đây là thư mục. Dùng naota_list_dir để xem trong đó có gì.",
                                        "This is a folder. Use naota_list_dir to see what is inside."))
        ext = os.path.splitext(spot.real)[1].lower()
        shown = slashes(spot.real) if spot.area == "upload" else turn.places.show(spot.real)
        if ext in IMAGES:
            return pick("Đây là ảnh, không đọc ra chữ được. Muốn biết trong ảnh có gì thì gọi naota_describe_image với "
                        "images=[\"%s\"]. Muốn cho chủ xem ảnh thì viết `![](%s)` trong câu trả lời.",
                        "This is an image, not text. To know what it shows call naota_describe_image with images=[\"%s\"]. To show "
                        "it to the owner write `![](%s)` in the answer.") % (typed, shown)
        first, count = number(args.get("offset"), 0, 1, sys.maxsize), number(args.get("limit"), 0, 1, PAGE_LINES)
        raw = spot.area != "work" and not first and not count
        first = first or 1
        text = open_text(turn, spot.real, ext)
        whole = text.whole.replace("\r\n", "\n") if raw and text.whole is not None else None
        if whole is not None and len(whole) + (len(text.note) + 1 if text.note else 0) <= turn.answer_cap:
            total = len(split_lines(whole))
            self._saw(turn, spot, text.sign(), 1, total, total)
            return whole + ("\n" + text.note if text.note else "") if whole else pick(*EMPTY)
        room = turn.answer_cap - NOTE_ROOM if raw else min(PAGE_CHARS, turn.answer_cap - NOTE_ROOM)
        out, following, total, too_long = cut_page(text.lines(), first, None if raw else count or PAGE_LINES, room, not raw)
        if not total:
            self._saw(turn, spot, text.sign(), 1, 0, 0)
            return pick(*EMPTY)
        if first > total:
            return pick("Dòng %d vượt quá cuối file; file chỉ có %d dòng.", "Line %d is past the end; the file has %d lines.") % (first, total)
        if not out:
            return pick("Dòng %d dài %d ký tự, quá trần một lần đọc nên không cắt ra đây. Dùng naota_search_files với path là file "
                        "này để xem phần cần%s.",
                        "Line %d has %d characters, more than one answer may hold, so it is not cut up here. Use naota_search_files "
                        "with this file as path%s.") % (first, too_long, pick(
                            "; đọc tiếp sau dòng này bằng offset=%d", "; read on after it with offset=%d") % (first + 1) if first < total else "")
        self._saw(turn, spot, text.sign(), first, following - 1, total)
        said = pick("(dòng %d tới %d trên tổng %d dòng, cả file %d KB)", "(lines %d to %d of %d, the whole file is %d KB)") % (
            first, following - 1, total, (text.size + 1023) // 1024)
        if following <= total:
            said += " " + pick("Đọc tiếp bằng offset=%d.", "Read on with offset=%d.") % following
        return "\n".join(out + ["", said] + ([text.note] if text.note else []))

    def _saw(self, turn, spot, sign, first, last, total):
        if turn.session:
            self.ledger.saw(turn.session, spot.real, sign, first, last, total)

    # -- list

    def _list(self, turn, args, _):
        pick = turn.pick
        typed = self.path_of(turn, args, default="")
        real = turn.places.find(typed, folder=True).real if typed else turn.places.brain
        if not os.path.isdir(long_path(real)):
            raise Stop("ERROR: " + pick("Đây là file. Dùng naota_read_file để đọc.", "This is a file. Use naota_read_file."))
        rows = []
        with os.scandir(long_path(real)) as it:
            for e in it:
                folder = os.path.isdir(long_path(e.path)) if is_link(e.path) else e.is_dir()
                rows.append((not folder, e.name.lower(), e.name + ("/" if folder else "")))
        if not rows:
            return pick("(thư mục trống)", "(the folder is empty)")
        rows.sort()
        out = [name for _, _, name in rows[:LIST_CAP]]
        if len(rows) > LIST_CAP:
            out.append(pick("(còn %d mục nữa; tìm bằng naota_search_files với target=files)",
                            "(%d more; find them with naota_search_files and target=files)") % (len(rows) - LIST_CAP))
        return "\n".join(out)

    # -- write

    def _write(self, turn, args, approved):
        pick, content = turn.pick, args.get("content")
        spot = self.writable(turn, "naota_write_file", args, approved)
        if not isinstance(content, str):
            raise Stop("ERROR: " + pick("Thiếu content (phải là chữ).", "content is missing (it must be text)."))
        try:
            data = content.encode("utf-8")
        except UnicodeEncodeError:
            raise Stop("ERROR: " + pick("content có ký tự hỏng, không ghi được.", "content holds broken characters.")) from None
        ruled = spot.area == "work" and bool(turn.session)

        def current(now):
            """May this content be replaced? Asked first, and again just before the swap."""
            return now is None or not ruled or not self.ledger.knows(turn.session, spot.real, now)[0]

        there = read_bytes(spot.real) if os.path.exists(long_path(spot.real)) else None
        if spot.area == "work" and looks_numbered(content) and \
                not (there and looks_numbered(there.decode("utf-8", "replace"))):
            raise Stop("ERROR: " + pick("content còn dính số dòng của kết quả đọc (`12|`). Bỏ số dòng rồi ghi lại.",
                                        "content still carries the line numbers of a read result (`12|`). Remove them."))
        if not current(there):
            raise Stop(self._unread(turn, spot, there))
        warn = self._before(turn, spot, pick("ghi %s", "write %s") % args["path"])
        with self._lock(spot.real):
            os.makedirs(os.path.dirname(long_path(spot.real)), exist_ok=True)
            try:
                write_replacing(spot.real, data, current if ruled else None)
            except Changed:
                raise Stop(self._unread(turn, spot, read_bytes(spot.real))) from None
            if turn.session:
                self.ledger.wrote(turn.session, spot.real, data)
                self.ledger.worked(turn.session, spot.real)
        self._after(turn, spot)
        said = pick("Đã ghi %s: %d dòng, %d ký tự.", "Wrote %s: %d lines, %d characters.") % (
            turn.places.show(spot.real), len(split_lines(content)), len(content))
        return said + ("\n" + warn if warn else "")

    def _unread(self, turn, spot, data):
        pick = turn.pick
        why, line, total = self.ledger.knows(turn.session, spot.real, data)
        if why == "never":
            reason = pick("cuộc này chưa đọc file đó (file có %d dòng)", "this chat has not read it (%d lines)") % (data.count(b"\n") + 1)
        elif why == "part":
            reason = pick("mới đọc tới dòng %d trên %d, còn thiếu %d dòng; đọc tiếp bằng offset=%d",
                          "only read up to line %d of %d, %d lines are missing; read on with offset=%d") % (
                              line - 1, total, total - line + 1, line)
        else:
            reason = pick("file đã đổi từ lần đọc trước", "the file changed since it was read")
        return "ERROR: " + pick("Chưa ghi gì: file đang có sẵn và %s. Đọc hết bằng naota_read_file rồi ghi, hoặc chỉ sửa đoạn cần "
                                "bằng naota_edit_file.",
                                "Nothing was written: the file exists and %s. Read all of it with naota_read_file first, or change "
                                "only the passage you need with naota_edit_file.") % reason

    # -- edit

    def _edit(self, turn, args, approved):
        pick, old, new = turn.pick, args.get("old_string"), args.get("new_string")
        spot = self.writable(turn, "naota_edit_file", args, approved)
        if not isinstance(old, str) or not isinstance(new, str):
            raise Stop("ERROR: " + pick("Cần old_string và new_string, đều là chữ.", "old_string and new_string are needed, both text."))
        every, name = truth(args.get("replace_all")), turn.places.show(spot.real)
        secret = self.is_secret(turn, spot.real)
        text = self._editable(turn, spot)
        if turn.session and self.ledger.already(turn.session, spot.real, old, new, every, text):
            return pick("Lần sửa này đã có sẵn trong %s từ trước, không ghi lại.", "This edit is already in %s; nothing was written.") % name
        res = self._replace(turn, spot, text, old, new, every, secret)
        warn = self._before(turn, spot, pick("sửa %s", "edit %s") % args["path"])
        with self._lock(spot.real):
            until = time.monotonic() + EDIT_TIME
            while True:     # each round means the file changed meanwhile: work from its new content
                now = self._editable(turn, spot)
                if now != text:
                    text, res = now, self._replace(turn, spot, now, old, new, every, secret)
                was, data = text.encode("utf-8"), res.text.encode("utf-8")
                try:
                    write_replacing(spot.real, data, lambda there: there == was)
                    break
                except Changed:
                    if time.monotonic() > until:
                        raise Stop("ERROR: " + pick("File đổi liên tục trong lúc sửa, chưa sửa gì. Thử lại sau.",
                                                    "The file keeps changing, nothing was edited. Try again later.")) from None
            if turn.session:
                self.ledger.wrote(turn.session, spot.real, data)
                self.ledger.worked(turn.session, spot.real)
                self.ledger.edited(turn.session, spot.real, old, new, every, res)
        self._after(turn, spot)
        secret = secret or self.is_secret(turn, spot.real)
        out = [edit_report.success(res, pick, name, secret)]
        bad = fresh_error(spot.real, text.lstrip("\ufeff"), res.text.lstrip("\ufeff"), turn.yaml_load)
        if bad:
            out.append(pick("CẢNH BÁO: sau lần sửa này file bị lỗi cú pháp ở dòng %d%s. Hãy sửa tiếp.",
                            "WARNING: after this edit the file has a syntax error at line %d%s. Please fix it.")
                       % (bad[0], "" if secret else ": " + bad[1]))
        return "\n".join(out + ([warn] if warn else []))

    @staticmethod
    def _editable(turn, spot):
        pick, path = turn.pick, long_path(spot.real)
        if not os.path.exists(path):
            raise Stop("ERROR: " + pick("Chưa có file này. Tạo file mới bằng naota_write_file.",
                                        "There is no such file yet. Create it with naota_write_file."))
        data = read_bytes(path, EDIT_CAP + 1)
        if len(data) > EDIT_CAP:
            raise Stop("ERROR: " + pick("File quá nặng, chỉ sửa được file tới 5 MB.", "The file is too large; up to 5 MB can be edited."))
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            raise Stop("ERROR: " + pick("File không phải chữ UTF-8 nên không sửa từng đoạn được.",
                                        "The file is not UTF-8 text, so a passage cannot be edited.")) from None

    def _replace(self, turn, spot, text, old, new, every, secret):
        pick = turn.pick
        res = replace_text(text, old, new, every, spot.real)
        if res.ok:
            try:
                res.text.encode("utf-8")
            except UnicodeEncodeError:
                raise Stop("ERROR: " + pick("new_string có ký tự hỏng, chưa sửa gì.",
                                            "new_string holds broken characters; nothing was changed.")) from None
            return res
        said = edit_report.refusal(res, old, new, pick, secret)
        if res.why == "nothing":
            raise Stop(said)
        if secret:
            said += " " + pick("File này có chứa khoá nên không trích dòng nào ra đây.",
                               "This file holds secrets, so no line of it is quoted here.")
        if turn.session and self.ledger.failed(turn.session, spot.real) >= ADVISE_AFTER:
            said += "\n" + pick("Đã hỏng nhiều lần liền trên file này: đọc lại file bằng naota_read_file rồi chép nguyên văn đoạn cần sửa.",
                                "Several edits of this file failed in a row: read it again with naota_read_file and copy the "
                                "passage word for word.")
        raise Stop("ERROR: " + said)

    # -- search

    def _search(self, turn, args, _):
        pick, places, pattern = turn.pick, turn.places, args.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            raise Stop("ERROR: " + pick("Thiếu pattern (chữ cần tìm).", "pattern is missing (what to look for)."))
        typed = self.path_of(turn, args, default="")
        root = (places.work or [places.brain])[0]
        if typed:
            spot = places.find(typed)
            root = spot.real
            if os.path.isfile(long_path(root)):
                self.check_sealed(turn, "naota_search_files", spot, typed)
        offset, glob = number(args.get("offset"), 0, 0, sys.maxsize), args.get("file_glob")
        got = file_search.search(
            root, places.roots, pattern, args.get("target") == "files", glob if isinstance(glob, str) else "",
            number(args.get("limit"), 50, 1, file_search.MAX_HITS), offset,
            number(args.get("context"), 0, 0, file_search.MAX_AROUND),
            lambda p: self.is_secret(turn, p), places.show, min(PAGE_CHARS, turn.answer_cap - FIND_ROOM))
        out, notes = got.rows, []
        if not got.hits:
            notes.append(pick("Hết kết quả, trang này trống.", "No more results on this page.") if offset
                         else pick("Không thấy gì khớp.", "Nothing matches."))
        if got.more:
            notes.append(pick("Còn nữa: tìm tiếp bằng offset=%d.", "There is more: go on with offset=%d.") % (offset + got.hits))
        if got.cut:
            notes.append(pick("Hết giờ tìm nên kết quả chưa đủ. Thu hẹp path, file_glob hoặc viết pattern đơn giản hơn.",
                              "The search ran out of time, so the results are not complete. Narrow path or file_glob, or simplify pattern."))
        for names, said in ((got.secret, pick("Đã bỏ qua vì có chứa khoá: %s.", "Skipped because they hold secrets: %s.")),
                            (got.heavy, pick("Đã bỏ qua vì nặng hơn 2 MB: %s.", "Skipped because they are over 2 MB: %s."))):
            if names:
                more = pick(" và %d file nữa", " and %d more") % (len(names) - NAMED) if len(names) > NAMED else ""
                notes.append(said % (", ".join(names[:NAMED]) + more))
        return "\n".join(out + ([""] if out and notes else []) + notes)
