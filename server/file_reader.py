"""Turn a file into lines of text, and tidy what a model sends as arguments."""
import hashlib
import os
import re

from file_guard import Stop
from fs_paths import long_path, read_bytes

IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".tif", ".tiff", ".heic", ".heif", ".avif")
EMPTY = "(file rỗng)", "(the file is empty)"
SNIFF = 4096                    # bytes in which a binary file shows a zero
IN_MEMORY = 16 * 1024 * 1024    # larger files are read line by line instead of all at once
_ROW = re.compile(r"\s*(\d+)\|")


def number(value, default, low, high):
    """An integer argument as models send it ("12", 12.0); anything unusable gives the default."""
    if isinstance(value, bool):
        return default
    try:
        n = value if isinstance(value, int) else int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default
    return default if n < low else min(n, high)


def truth(value):
    return value.strip().lower() in ("true", "1", "yes") if isinstance(value, str) else bool(value)


def split_lines(text):
    """Lines without their ends; a final newline does not open another line."""
    lines = text.split("\n")
    if not lines[-1]:
        lines.pop()
    return [s[:-1] if s.endswith("\r") else s for s in lines]


def looks_numbered(text):
    """Most lines carry `12|` and the numbers go up: a read result, not a file."""
    lines = [s for s in text.split("\n") if s.strip()]
    found = [int(m.group(1)) for m in map(_ROW.match, lines) if m]
    return bool(found) and len(found) * 2 > len(lines) and all(b > a for a, b in zip(found, found[1:]))


class Text:
    """Readable content of a file: `whole` when it is in memory, else only `lines()`."""

    def __init__(self, whole, sign, size, note="", path=""):
        self.whole, self._sign, self.size, self.note, self._path = whole, sign, size, note, path

    def sign(self):
        """Digest of the file; for a streamed file it is known once lines() was used up."""
        return self._sign

    def lines(self):
        if self.whole is not None:
            yield from split_lines(self.whole)
            return
        h = hashlib.sha256()
        with open(self._path, "rb") as f:
            for i, line in enumerate(f):
                h.update(line)
                yield (line[3:] if not i and line[:3] == b"\xef\xbb\xbf" else line)
        self._sign = h.hexdigest()


def open_text(turn, path, ext):
    pick, path = turn.pick, long_path(path)
    size = os.path.getsize(path)
    if turn.read_document and ext in turn.document_types:
        try:
            text = turn.read_document(path)
        except Exception:
            raise Stop("ERROR: " + pick("Không lấy được chữ từ file này; có thể file hỏng hoặc có mật khẩu.",
                                        "No text could be taken from this file; it may be damaged or locked.")) from None
        return Text(text or "", hashlib.sha256(read_bytes(path)).hexdigest(), size)
    data = read_bytes(path, SNIFF if size > IN_MEMORY else None)
    wide = data[:2] in (b"\xff\xfe", b"\xfe\xff")
    if b"\0" in data[:SNIFF] and not wide:
        raise Stop("ERROR: " + pick("Đây là file nhị phân, không có chữ để đọc.", "This is a binary file with no text to read."))
    if size > IN_MEMORY and not wide:
        return Text(None, "", size, path=path)
    if wide and size > IN_MEMORY:
        data = read_bytes(path)
    sign, note = hashlib.sha256(data).hexdigest(), ""
    if wide:
        text = data.decode("utf-16", "replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
            note = pick("(file không phải UTF-8, vài chữ có thể sai)", "(the file is not UTF-8; some letters may be wrong)")
    return Text(text, sign, size, note)


def cut_page(lines, first, most, room, numbered):
    """Whole lines from `first` on: (shown lines, number of the next one, lines in all, length of a line too long to show)."""
    out, used, total, too_long, full = [], 0, 0, 0, False
    for line in lines:
        total += 1
        if full or total < first:
            continue
        if isinstance(line, bytes):
            line = line.decode("utf-8", "replace").rstrip("\r\n")
        row = "%d|%s" % (total, line) if numbered else line
        if (most and len(out) >= most) or used + len(row) + 1 > room:
            too_long = 0 if out else len(line)
            full = True
            continue
        out.append(row)
        used += len(row) + 1
    return out, first + len(out), total, too_long
