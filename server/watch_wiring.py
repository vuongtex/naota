"""Joins page watching and the safe page loader to the rest of the app.

`watch_desk` keeps the watches, `web_address` and `page_fetch` load pages; none of them knows the
app. The login vault and the watches call each other, so the vault is looked up when it is needed.
"""

from __future__ import annotations

from pathlib import Path

import ip_safety
import localefmt
import login_cookies
import login_desk
import luot_dang_chay
import page_fetch
import screen_words
import watch_desk
import web_address
import work_log
from routes import watch_routes


def open_the_fence() -> None:
    """Hand the loader what it needs. Until then it refuses every address."""
    web_address.configure(
        public_check=ip_safety.is_public_ip, chooser=localefmt.chu, words=screen_words.words
    )
    page_fetch.configure(cookies_for=login_cookies.cookie_line)


def _not_ready() -> dict:
    return {'ok': False, 'error': screen_words.words('ww.e.logins')}


def _find_login(url: str, wanted: str) -> dict:
    desk = login_desk.current()
    if desk is None:
        return _not_ready()
    found = desk.lookup(url, wanted)
    return {'id': found['id'], 'name': found['name']} if found['ok'] else {'error': found['error']}


async def _open_with_login(url: str, login_id: str) -> dict:
    desk = login_desk.current()
    if desk is None:
        return _not_ready()
    page = await desk.open_page(url, login_id)
    return {**page, 'login': (page['login'] or {}).get('name', '')}


def _count(kind: str, id: str, title: str, status: str, brain: str) -> None:
    work_log.record(brain, kind, id, title, status)


def connect(app, *, state_dir, brain_root, send, ask_ai, missing_channels) -> watch_desk.WatchDesk:
    """Build the desk, put its routes on the app and make it the one the chat tool talks to."""

    async def deliver(to, text, card, web_text, brain, dedupe_key):
        return await send(to, text, job_card=card, web=web_text, brain=brain, dedup=dedupe_key)

    desk = watch_desk.WatchDesk(
        state_dir=state_dir,
        brain_root=lambda name: str(Path(brain_root(name)).resolve()),
        send=deliver,
        words=screen_words.words,
        pick=localefmt.chu,
        find_login=_find_login,
        open_with_login=_open_with_login,
        ask_ai=ask_ai,
        missing_channels=missing_channels,
        ledger=_count,
        current_chat=luot_dang_chay.doan_chat_id,
    )
    watch_desk.install(desk)
    app.include_router(watch_routes.make_router(localefmt.chu))
    return desk


open_the_fence()
