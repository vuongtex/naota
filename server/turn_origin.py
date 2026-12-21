"""Marks whether the chat turn in progress was opened by Naota itself or by the owner.

Some turns start without the owner typing anything: the follow-up when background work ends
(each GitHub fix round included), the rerun once the plan quota resets, the resume after a
server restart. learn.py keeps such a turn alongside its conversation, yet it must neither start
a learning batch nor move the owner's activity clock. Only a message the owner wrote does that.

This lives outside main.py and needs nothing beyond the standard library, since tests drive the
code that opens a turn on its own (no main globals) and that code imports this module late."""

from contextvars import ContextVar

# A turn belongs to the owner unless whoever opens it flips this to True.
SELF_STARTED_TURN: ContextVar[bool] = ContextVar('naota_self_started_turn', default=False)
