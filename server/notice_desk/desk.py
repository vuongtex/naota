"""Where the app leaves its notice desk for the chat tool, which may be reloaded at any time."""
from __future__ import annotations

from typing import Callable, NamedTuple

from .phone import Phone
from .rules import RuleBook


class Desk(NamedTuple):
    rules: RuleBook
    phone: Phone
    recent: Callable[[], list]  # inbox messages as dicts, newest first
    say: Callable[[str, str], str]  # (Vietnamese, English) -> the one for the interface


_current: Desk | None = None


def connect(rules: RuleBook, phone: Phone, recent: Callable[[], list],
            say: Callable[[str, str], str]) -> None:
    """The app calls this once at start, however often the plugin is loaded afterwards."""
    global _current
    _current = Desk(rules, phone, recent, say)


def disconnect() -> None:
    global _current
    _current = None


def current() -> Desk | None:
    return _current
