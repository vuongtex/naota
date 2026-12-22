"""Everything the CLI shows in the terminal goes through here, under one Unix rule:

    stdout carries the ANSWER and nothing else; progress, notes and errors go to stderr.

That is what keeps `naota "..." > ghi-chu.md` clean. If a spinner or a status line ever slipped
into stdout, the note would fill with noise and the CLI would be no good in scripts, which is
the main reason to have a CLI at all. tra_loi() below is the only function allowed to write to
stdout.
"""

import os
import sys

# SGR codes for the few styles in use.
_SGR = {"bold": "1", "dim": "2", "red": "31", "yellow": "33"}

# Name of each context path, in the same words the dashboard uses, so the two never disagree.
_PATH_LABEL = {
    "fast": "Tức thì",
    "sources": "Tối ưu",
    "legacy": "Đầy đủ",
    "readonly": "Tra cứu",
    "orchestrator": "Tra cứu sâu",
    "write": "Thực thi",
    "workflow": "Quy trình",
}


def use_color() -> bool:
    """Colour is for a person watching stderr. Sent into a file or a pipe it is only junk, and
    NO_COLOR (https://no-color.org) turns it off everywhere."""
    if os.getenv("NO_COLOR"):
        return False
    stream_is_tty = getattr(sys.stderr, "isatty", None)
    try:
        return bool(stream_is_tty and stream_is_tty())
    except (OSError, ValueError):
        return False


def _styled(style: str, text: str) -> str:
    return f"\033[{_SGR[style]}m{text}\033[0m" if use_color() else text


def _side_channel(line: str) -> None:
    sys.stderr.write(line + "\n")
    sys.stderr.flush()


def tra_loi(text: str) -> None:
    """Print the answer itself to stdout."""
    sys.stdout.write((text or "").rstrip() + "\n")
    sys.stdout.flush()


def note(text: str) -> None:
    """A dim progress or detail line; empty text prints nothing."""
    if text:
        _side_channel(_styled("dim", "  " + text))


def error(text: str) -> None:
    _side_channel(_styled("red", "Lỗi: ") + (text or ""))


def warn(text: str) -> None:
    _side_channel(_styled("yellow", text))


def heading(text: str) -> None:
    _side_channel(_styled("bold", text))


def duong_chay(ctx_path: str) -> None:
    """After an answer: one small line naming the path the turn took (nothing if unknown)."""
    label = _PATH_LABEL.get(ctx_path or "")
    if label:
        _side_channel(_styled("dim", "  · " + label))
