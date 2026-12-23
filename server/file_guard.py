"""What one turn may touch. Every refusal here happens before anything on disk changes."""
import os

from fs_paths import Places, key, inside, long_path, real_path, slashes

READ_ONLY, DRAFT, FULL = "read-only", "draft", "full"
ANSWER_CAP = 60_000     # imposed: characters of one answer, notes included
_DOCS = (".pdf", ".docx", ".xlsx")


class Turn:
    """Everything one turn is allowed to do. What is not said is not allowed.

    sealed(path) -> refusal text or ''; secret(path) -> bool; protected(relative path) -> bool;
    note_sealed(tool, name, typed path); mask(text) -> text; read_document(path) -> text;
    checkpoint(path, reason) -> warning or ''; touched(path);
    approve(tool, args, action) -> (allowed, text), plain or async, only for groups that need approval.
    """

    def __init__(self, *, brain, pick, sealed, secret, workspaces=(), session="", level=READ_ONLY, is_bot=True,
                 uploads=None, allow_uploads=False, protected=None, note_sealed=None, mask=None, read_document=None,
                 document_types=_DOCS, checkpoint=None, touched=None, approve=None, memory_files=(),
                 memory_off=False, yaml_load=None, answer_cap=ANSWER_CAP):
        self.places = Places(brain, workspaces, uploads)
        self.pick, self.sealed, self.secret, self.session = pick, sealed, secret, session
        self.level, self.is_bot = level, is_bot
        self.allow_uploads, self.note_sealed = allow_uploads is True, note_sealed
        self.protected, self.approve = protected or (lambda rel: True), approve
        self.mask = mask or (lambda s: s)
        self.read_document, self.document_types = read_document, tuple(e.lower() for e in document_types)
        self.checkpoint, self.touched = checkpoint, touched
        self.memory_files, self.memory_off = tuple(memory_files), memory_off
        self.yaml_load, self.answer_cap = yaml_load, answer_cap


class Stop(Exception):
    """Ends a tool with a finished answer."""


class NeedsApproval(Exception):
    """The write needs an approval for this real path first."""

    def __init__(self, spot):
        super().__init__()
        self.spot = spot


class FileGuard:
    """The checks shared by the five tools."""

    lock_key = staticmethod(key)

    @staticmethod
    def refused(turn, why, path):
        """Words for a path that fs_paths refused."""
        pick = turn.pick
        if why == "bad":
            return "ERROR: " + pick("Máy này không hiểu được đường dẫn đó.", "This machine cannot use that path.")
        if why == "missing":
            return "ERROR: " + pick("Không có file hay thư mục này: %s", "No such file or folder: %s") % path
        rows = [pick("bộ não (đường dẫn tính từ gốc bộ não)", "the brain (paths relative to its root)")]
        rows += [pick("thư mục làm việc %s", "working folder %s") % slashes(w) for w in turn.places.work]
        if turn.allow_uploads:
            rows.append(pick("file chủ vừa đính kèm trong chat (chỉ đọc)", "a file just attached in chat (read only)"))
        return "ERROR: " + pick(
            "Đường dẫn này nằm ngoài các chỗ được phép: %s. Dùng đường dẫn trong các chỗ đó, hoặc nói chủ ghim thêm thư mục "
            "làm việc. Không cần chủ chép file đi đâu cả.",
            "That path is outside the allowed places: %s. Use a path inside them, or tell the owner to pin another working "
            "folder. The owner does not need to copy files around.") % "; ".join(rows)

    @staticmethod
    def path_of(turn, args, default=None):
        path = args.get("path")
        if path in (None, "") and default is not None:
            return default
        if not isinstance(path, str) or not path.strip():
            raise Stop("ERROR: " + turn.pick("Thiếu path (đường dẫn, dạng chữ).", "path is missing (text)."))
        return path

    @staticmethod
    def check_sealed(turn, tool, spot, typed):
        """Refuse NAOTA's and the machine's own closed files, in the guard's words."""
        for path in dict.fromkeys((spot.real, spot.typed)):
            try:
                said = turn.sealed(path)
            except Exception:
                said = True     # a guard that fails keeps the door shut
            if not said:
                continue
            if turn.note_sealed:
                try:
                    turn.note_sealed(tool, os.path.basename(spot.real), typed)
                except Exception:
                    pass        # a log that fails must not open the file
            raise Stop(said if isinstance(said, str) else "ERROR: " + turn.pick("File này được khoá.", "This file is closed."))

    @staticmethod
    def is_secret(turn, path):
        try:
            return bool(turn.secret(path) or turn.sealed(path))
        except Exception:
            return True

    def check_bot_secret(self, turn, spot):
        if turn.is_bot and self.is_secret(turn, spot.real):
            raise Stop("ERROR: " + turn.pick("File này không mở cho cuộc chat này.", "This file is not open to this chat."))

    def writable(self, turn, tool, args, approved):
        """The place to write, after every check that may refuse it. Touches nothing."""
        pick, places = turn.pick, turn.places
        if turn.level not in (DRAFT, FULL):
            raise Stop("ERROR: " + pick(
                "Chủ đang đặt mức chỉ đọc cho cuộc này nên không ghi được; đây không phải lỗi ổ đĩa, cũng không phải lỗi sandbox. "
                "Đừng thử ghi lại, hãy đưa trọn nội dung vào câu trả lời. Muốn ghi thẳng vào file thì nói chủ nâng mức: trang Việc, mức của việc đó, chọn Viết nháp trở lên.",
                "The owner set this chat to read-only, so nothing can be written; this is neither a disk error nor a sandbox "
                "error. Do not try to write again, put the full content in your answer. To write files directly the owner can raise the level: Tasks page, the level of that task, "
                "\"Drafts only\" or higher."))
        path = self.path_of(turn, args)
        if path[-1] in "/\\":
            raise Stop("ERROR: " + pick("Đây là đường dẫn thư mục, cần tên file.", "This is a folder path; a file name is needed."))
        asks = turn.approve is not None and not turn.is_bot
        spot = places.for_write(path, outside=asks)
        self.check_sealed(turn, tool, spot, path)
        self.check_bot_secret(turn, spot)
        self._check_memory(turn, spot)
        try:
            guarded = spot.area == "outside" or any(turn.protected(rel) for rel in places.relatives(spot))
        except Exception:
            guarded = True
        if guarded and asks:
            if approved is None or key(approved) != key(spot.real):
                raise NeedsApproval(spot)
        elif guarded and (turn.is_bot or turn.level != FULL):
            raise Stop("ERROR: " + pick(
                "Chỗ này chứa mã chạy hoặc cấu hình chạy lệnh nên có rào bảo mật, không phải lỗi ổ đĩa. Hãy ghi vào chỗ khác, "
                "ví dụ `drafts/`.",
                "This place holds running code or command settings and is behind a security barrier; it is not a disk error. "
                "Write somewhere else, for example `drafts/`."))
        if os.path.isdir(long_path(spot.real)):
            raise Stop("ERROR: " + pick("Đây là thư mục, không phải file.", "This is a folder, not a file."))
        return spot

    @staticmethod
    def _check_memory(turn, spot):
        pick, folder = turn.pick, os.path.join(turn.places.brain, "memory")
        for path in turn.memory_files:
            path = path if os.path.isabs(path) else os.path.join(folder, path)
            same, real = key(real_path(path)) == key(spot.real) or key(path) == key(spot.typed), long_path(spot.real)
            if not same and os.path.exists(path) and os.path.exists(real):
                same = os.path.samefile(path, real)
            if same:
                raise Stop("ERROR: " + pick("File này do chủ tự giữ (công tắc ghi nhớ, danh sách đã quên), công cụ không sửa được.",
                                            "The owner keeps this file (memory switch, forgotten list); tools cannot change it."))
        if turn.memory_off and (inside(spot.real, real_path(folder)) or inside(spot.typed, folder)):
            raise Stop("ERROR: " + pick(
                "Chủ đang tắt ghi nhớ cho bộ não này nên không ghi vào memory/. Chủ bật lại ở Naota Core > Trí nhớ. "
                "Chỗ khác vẫn ghi được.",
                "The owner turned memory off for this brain, so memory/ is closed. The owner can turn it back on in "
                "Naota Core > Memory. Other places can still be written."))
