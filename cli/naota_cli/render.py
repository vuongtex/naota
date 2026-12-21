"""Terminal output for the CLI.

This module exists for one rule the whole CLI obeys, the Unix one:

    the ANSWER goes to stdout, EVERYTHING ELSE goes to stderr.

Break it and `naota "..." > ghi-chu.md` ends up with spinners, status lines and tool names mixed
into the note, which makes the CLI useless in scripts, the very reason anyone wants a CLI.
"""

import os
import sys

_RESET = "\033[0m"
_STYLE = {
    "dim": "\033[2m",
    "cyan": "\033[36m",
    "yellow": "\033[33m",
    "red": "\033[31m",
    "bold": "\033[1m",
}

# The label for each context path, the same words the dashboard shows, so both say one thing.
_PATH_LABEL = {
    "legacy": "Đầy đủ",
    "sources": "Tối ưu",
    "fast": "Tức thì",
    "readonly": "Tra cứu",
    "orchestrator": "Tra cứu sâu",
    "write": "Thực thi",
    "workflow": "Quy trình",
}


def co_mau() -> bool:
    """Colour only when a person is reading. Into a file or a pipe, escape codes are noise."""
    if os.getenv("NO_COLOR"):
        return False
    try:
        return sys.stderr.isatty()
    except Exception:
        return False


def _paint(style: str, text: str) -> str:
    if not co_mau():
        return text
    return _STYLE[style] + text + _RESET


def _to_stderr(line: str):
    sys.stderr.write(line + "\n")
    sys.stderr.flush()


def tra_loi(text: str):
    """The answer itself, the ONLY thing ever written to stdout."""
    sys.stdout.write((text or "").rstrip() + "\n")
    sys.stdout.flush()


def trang_thai(text: str):
    if text:
        _to_stderr(_paint("dim", "  " + text))


def loi(text: str):
    _to_stderr(_paint("red", "Lỗi: ") + (text or ""))


def nhac(text: str):
    _to_stderr(_paint("yellow", text))


def duong_chay(ctx_path: str):
    """The small line at the end of a turn naming the path this turn took."""
    label = _PATH_LABEL.get(ctx_path or "", "")
    if label:
        _to_stderr(_paint("dim", "  · " + label))


def tieu_de(text: str):
    _to_stderr(_paint("bold", text))
