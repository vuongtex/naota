"""Joins remote access (remote_tunnel.py) to the app: settings, password, login guard, start and stop.

`tunnel` is built when this module is first imported and does nothing until the app starts."""

from __future__ import annotations

import asyncio

import config
import localefmt
import screen_words
import winproc
from remote_tunnel import RemoteTunnel
from routes.remote_access import build_router

tunnel = RemoteTunnel(
    config.STATE_DIR,
    config.read_settings,
    config.update_settings,
    config.auth_enabled,
    localefmt.chu,
    screen_words.words,
    winproc.kill_tree,
)
# The login guard asks this on every request: the door counts as open until it is really shut.
config.tunnel_may_be_open = tunnel.may_be_open


async def _stop():
    await asyncio.to_thread(tunnel.stop)


def connect(app, *, session_refusal) -> RemoteTunnel:
    app.include_router(build_router(tunnel, session_refusal, screen_words.words))
    app.on_event('startup')(tunnel.start)
    app.on_event('shutdown')(_stop)
    return tunnel
