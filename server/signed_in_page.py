"""Open a page with one saved sign-in in a throwaway browser, for a script that reads a report.

`naota_login op=fetch` downloads a page without running its scripts, so an app drawn by JavaScript
comes back empty, and op=browser needs a Playwright connection and a model turn for every click.
This module is for plugins that know the page they read: the same private Chromium as the Browser
page (browser_panel.py), in an instance of its own, holding ONE sign-in and closed right after.

    async with signed_in_page.opened('https://example.com/report') as page:
        rows = await page.evaluate('...')

It never signs in. A page that lands on a sign-in screen raises SignedOut and marks the sign-in on
the Saved logins page, so the owner knows to sign in again. A session the site renewed on the way
is written back to the vault, and handed to the owner's Browser page when that is open. Cookies
and localStorage values never reach the caller.
"""

from __future__ import annotations

import asyncio, contextlib, time
from pathlib import Path

import browser_panel, login_vault

_WAIT_S = 45
_one_at_a_time = asyncio.Lock()  # each run costs a whole Chromium


class ReadError(Exception):
    """The page could not be read."""


class SignedOut(ReadError):
    """The site asked for a sign-in: only the owner can fix that."""


class _OneSignIn:
    """The vault as the throwaway browser sees it: a single sign-in."""

    def __init__(self, vault, login_id: str):
        self._vault, self._id = vault, login_id
        self.store = vault.store
        self.storage = vault.storage
        self.save_browser_cookies = vault.save_browser_cookies

    def pick_per_site(self) -> dict:
        row, jar = self.store.get(self._id), self._vault.cookies(self._id)
        return {site: (row, jar) for site in login_vault.sites_of(jar)} if row else {}


class Page:
    def __init__(self, panel: browser_panel.BrowserPanel):
        self._panel = panel

    @property
    def _tab(self):
        tab = self._panel._tabs.get(self._panel._active)
        if tab is None or not tab.session:
            raise ReadError('the page was closed')
        return tab

    def check_signed_in(self) -> None:
        tab = self._tab
        if login_vault.looks_signed_out(tab.url, tab.title):
            raise SignedOut('the site shows its sign-in page')

    async def goto(self, url: str) -> None:
        try:
            answer = await self._panel._run.conn.call(
                'Page.navigate', {'url': url}, session=self._tab.session, timeout=_WAIT_S
            )
        except browser_panel.CdpError as exc:
            raise ReadError(str(exc)) from exc
        if answer.get('errorText'):
            raise ReadError(f"the page did not open: {answer['errorText']}")

    async def evaluate(self, expression: str, timeout: float = _WAIT_S):
        """Value of a JavaScript expression (promises are awaited) in the page."""
        params = {'expression': expression, 'returnByValue': True, 'awaitPromise': True}
        try:
            answer = await self._panel._run.conn.call(
                'Runtime.evaluate', params, session=self._tab.session, timeout=timeout
            )
        except browser_panel.CdpError as exc:
            raise ReadError(str(exc)) from exc
        if answer.get('exceptionDetails'):
            raise ReadError('the script failed on the page')
        return (answer.get('result') or {}).get('value')

    async def wait_for(self, expression: str, timeout: float = _WAIT_S) -> bool:
        """Poll until `expression` is true; False when time runs out. SignedOut as soon as the
        site shows its sign-in page."""
        give_up_at = time.monotonic() + timeout
        while time.monotonic() < give_up_at:
            self.check_signed_in()
            # A navigation under way drops the script: that is "not yet", not a failure.
            with contextlib.suppress(ReadError):
                if await self.evaluate(f'Boolean({expression})', 10):
                    return True
            await asyncio.sleep(0.3)
        self.check_signed_in()
        return False


@contextlib.asynccontextmanager
async def opened(url: str, login: str = ''):
    """A Page showing `url`, signed in with the saved sign-in `login` (or the best fitting one that
    the owner lets Naota use)."""
    vault, owner_panel = login_vault.current(), browser_panel.current()
    if vault is None or owner_panel is None:
        raise ReadError('Naota is still starting')
    row, _jar, problem = await asyncio.to_thread(vault.pick, url, login)
    if problem:
        raise ReadError(problem)
    deps = owner_panel.deps
    async with _one_at_a_time, owner_panel.lent_out(row['id']):
        panel = browser_panel.BrowserPanel(
            browser_panel.PanelDeps(
                state_dir=lambda: Path(deps.state_dir()) / 'signed-in-page',
                naota_port=deps.naota_port,
                vault=lambda: _OneSignIn(vault, row['id']),
                ui_lang=deps.ui_lang,
            )
        )
        panel.cleanup_leftovers()  # one run at a time, so any folder here is from a crash
        try:
            try:
                await panel.ensure_started()
            except browser_panel.PanelError as exc:
                raise ReadError(str(exc)) from exc
            page = Page(panel)
            await page.goto(url)
            yield page
            page.check_signed_in()
            await asyncio.to_thread(vault.mark, row['id'], 'ok', '', True)
        except SignedOut as exc:
            await asyncio.to_thread(vault.mark, row['id'], 'signed_out', str(exc), True)
            raise
        finally:
            await panel.stop('read done')
