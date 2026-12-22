"""The app's one ChatSorter, connected to the session store, the settings and the state folder.

chat_sorter.py decides and files; this file only lends it what it needs. main.py calls `wire()`
once it can say which brain a stored name means. Reading the switch works before that.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import config as cfgmod
import localefmt
import sessions
from chat_sorter import ChatSorter, Ports

_host: dict[str, Callable[..., Any]] = {}


def wire(get_store: Callable[[], Any], same_brain: Callable[[Any, str], bool]) -> None:
    """`same_brain(stored name, resolved root)`; both are called at use time."""
    _host.update(get_store=get_store, same_brain=same_brain)


def _store():
    return _host['get_store']()


def _typed_only(row: dict, field: str) -> dict:
    """The row with the app's own blocks taken off the front of `field`. They name files and the
    app itself, which says nothing about what the owner is talking about."""
    return {**row, field: sessions.typed_text(row.get(field))}


def _list_chats(limit=50, project_id=None, unfiled=False, brain=None):
    rows = _store().list_sessions(
        limit=limit, brain=brain, project='none' if unfiled else project_id
    )
    return [_typed_only(row, 'preview') for row in rows]


def _get_messages(chat_id):
    return [_typed_only(message, 'content') for message in _store().get_messages(chat_id)]


def _first_messages(chat_id, limit):
    return [
        _typed_only(message, 'content')
        for message in _store().first_typed_messages(chat_id, limit)
    ]


sorter = ChatSorter(
    Ports(
        list_projects=lambda: _store().list_projects(),
        get_project=lambda project_id: _store().get_project_full(project_id),
        list_chats=_list_chats,
        get_chat=lambda chat_id: _store().get_session(chat_id),
        get_messages=_get_messages,
        set_project=lambda chat_id, project_id: _store().set_project(chat_id, project_id),
        same_brain=lambda stored, root: _host['same_brain'](stored, root),
        read_settings=lambda: cfgmod.read_settings(),
        state_dir=lambda: cfgmod.STATE_DIR,
        pick_text=lambda vi, en: localefmt.chu(vi, en),
        place_if_unfiled=lambda chat_id, project_id: _store().file_if_unfiled(chat_id, project_id),
        first_messages=_first_messages,
    )
)
