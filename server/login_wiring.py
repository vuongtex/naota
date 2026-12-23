"""Joins the login vault to the rest of the app: encryption, page loading, the AI browser, routes.

The vault, the page loader and the AI browser call each other, so the live desk is always looked up
when it is needed (`desk()`, `vault()`), never at import."""

from __future__ import annotations

import localefmt
import login_desk
import page_fetch
import screen_words
import secrets_store
import web_address
from login_vault import LoginVault
from routes.logins import build_router


def desk() -> login_desk.LoginDesk | None:
    return login_desk.current()


def vault() -> LoginVault | None:
    """The open vault; None until the server has built it."""
    live = login_desk.current()
    return live.vault if live else None


async def _load(url: str, cookies: list) -> dict:
    """One page through the safe loader, with its refusals in the desk's own shape."""
    try:
        page = await page_fetch.load_page(url, cookies)
    except web_address.PageError as why:
        raise login_desk.PageError(str(why), why.status) from None
    return {'final_url': page['url'], 'title': page['title'], 'text': page['text']}


def connect(app, *, state_dir, has_session, forget, drive) -> login_desk.LoginDesk:
    """Build the vault on the data folder, put its routes on the app and make it the live one."""
    store = LoginVault(
        state_dir,
        secrets_store.encrypt_required,
        secrets_store.decrypt,
        secrets_store.encryption_available,
        localefmt.chu,
        screen_words.words,
    )
    live = login_desk.LoginDesk(
        store, localefmt.chu, screen_words.words, _load, forget=forget, drive=drive
    )
    login_desk.install(live)
    app.include_router(build_router(live, has_session, localefmt.chu, screen_words.words))
    return live
