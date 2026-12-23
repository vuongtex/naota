"""Between the browser's in-memory cookies and the owner's login vault.

One instance per browser run. Vault calls touch the disk, so each runs in a
worker thread. The rule that matters most: a login the AI relies on is never
overwritten by a session that was not seen signed in.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable

from browser_config import is_web_address, urlsplit_host

log = logging.getLogger("naota.browser")

NAME_LIMIT = 80


class LoginProblem(Exception):
    """`code` for the page; `text` when the vault wrote the sentence itself."""

    def __init__(self, code: str, text: str = "") -> None:
        super().__init__(code)
        self.code, self.text = code, text


class Logins:
    def __init__(self, vault: Callable[[], Any], cdp: Any, context: str) -> None:
        """`vault` gives the login vault, or None while it is not ready."""
        self._vault, self._cdp, self._context = vault, cdp, context
        self.bound: dict[str, dict[str, str]] = {}  # site -> {id, name} whose cookies are in the browser
        self._signed_in: dict[str, bool] = {}  # sites opened in this run; False sticks until saved again
        self._wanted: dict[str, str] = {}  # site -> login the owner is signing in to again
        self._sites: dict[str, str] = {}
        self._writing = asyncio.Lock()

    async def _ask(self, method: str, *values: Any) -> Any:
        vault = self._vault()
        if vault is None:
            raise LoginProblem("vault_not_ready")
        try:
            return await asyncio.to_thread(getattr(vault, method), *values)
        except vault.Error as error:
            raise LoginProblem("vault", str(error)) from error

    # --- sites ---

    def site_now(self, url: str) -> str | None:
        """The site when already known; None means ask `site_of`."""
        return self._sites.get(urlsplit_host(url)) if is_web_address(url) else ""

    async def site_of(self, url: str) -> str:
        return await self._site_of_host(urlsplit_host(url)) if is_web_address(url) else ""

    async def _site_of_host(self, host: str) -> str:
        host = host.lower().lstrip(".")
        if host not in self._sites:
            try:
                self._sites[host] = str(await self._ask("site_of", host) or host).lower()
            except Exception:
                return host
        return self._sites[host]

    async def _by_site(self, cookies: list[dict]) -> dict[str, list[dict]]:
        groups: dict[str, list[dict]] = {}
        for cookie in cookies:
            groups.setdefault(await self._site_of_host(str(cookie.get("domain") or "")), []).append(cookie)
        return groups

    # --- into the browser ---

    async def load(self) -> None:
        """Put the vault's choice for every site into the browser. Never fatal."""
        try:
            chosen = await self._ask("pick_for_load")
        except Exception as error:
            log.warning("saved logins were not loaded: %s", type(error).__name__)
            return
        ready: list[dict] = []
        for site, login in chosen.items():
            site = str(site).lower()
            own = (await self._by_site(login["cookies"])).get(site, [])
            self.bound[site] = {"id": str(login["id"]), "name": str(login["name"])}
            try:
                ready += await self._ask("to_browser", own)
            except Exception:
                for cookie in own:
                    try:
                        ready += await self._ask("to_browser", [cookie])
                    except Exception:
                        continue
        await self._set(ready)

    async def _set(self, cookies: list[dict]) -> None:
        """All at once; when the browser refuses, halve until only the bad ones are left out."""
        if not cookies:
            return
        try:
            await self._cdp.call("Storage.setCookies", {"cookies": cookies, "browserContextId": self._context})
        except Exception:
            if len(cookies) > 1 and not self._cdp.closed:
                await self._set(cookies[: len(cookies) // 2])
                await self._set(cookies[len(cookies) // 2:])

    async def _raw(self) -> list[dict]:
        return (await self._cdp.call("Storage.getCookies", {"browserContextId": self._context})).get("cookies") or []

    async def _current(self) -> dict[str, list[dict]]:
        """The browser's cookies in vault form, per site."""
        return await self._by_site(await self._ask("from_browser", await self._raw()))

    async def forget(self, sites: set[str], session: str) -> None:
        """Remove every cookie of these sites, leaving the others."""
        for cookie in await self._raw():
            if await self._site_of_host(str(cookie.get("domain") or "")) in sites:
                which = {k: cookie[k] for k in ("name", "domain", "path", "partitionKey") if cookie.get(k)}
                try:
                    await self._cdp.call("Network.deleteCookies", which, session)
                except Exception:
                    continue

    # --- watching ---

    async def observe(self, url: str, title: str) -> None:
        """A page finished loading: is its site still signed in?"""
        site = await self.site_of(url)
        if site:
            try:
                out = await self._ask("looks_signed_out", url, title)
            except Exception:
                return
            self._signed_in[site] = not out and self._signed_in.get(site, True)

    async def save_back(self) -> None:
        """Before the browser closes: refresh the logins that are still good."""
        async with self._writing:
            by_login: dict[str, list[str]] = {}
            for site, login in self.bound.items():
                by_login.setdefault(login["id"], []).append(site)
            good = {i: [s for s in sites if self._signed_in.get(s)] for i, sites in by_login.items()
                    if all(self._signed_in.get(s, True) for s in sites)}
            if not any(good.values()):
                return
            cookies = await self._current()
            for login_id, sites in good.items():
                try:
                    kept = await self._ask("read", login_id) if sites else None
                    if not kept:  # deleted meanwhile: do not bring it back
                        continue
                    still = {await self._site_of_host(str(d)) for d in kept.get("domains") or ()}
                    sites = [s for s in sites if s in still and cookies.get(s)]
                    if sites:
                        await self._ask("save_back", login_id, [c for s in sites for c in cookies[s]], sites)
                except Exception as error:
                    log.warning("a login was not refreshed: %s", type(error).__name__)

    # --- the save box ---

    async def _matching(self, site: str) -> list[dict[str, Any]]:
        found = []
        for login in await self._ask("list"):
            sites = sorted({await self._site_of_host(str(d)) for d in login.get("domains") or ()})
            if site in sites:
                found.append({"id": str(login["id"]), "name": str(login["name"]), "sites": sites})
        return found

    async def preview(self, url: str, title: str) -> dict[str, Any]:
        site = await self.site_of(url)
        if not site:
            raise LoginProblem("no_site")
        cookies, matches = await self._current(), await self._matching(site)
        ids = {m["id"] for m in matches}
        likely = [self._wanted.get(site), self.bound.get(site, {}).get("id")]
        return {
            "site": site, "url": url, "title": title,
            "sites": [{"site": s, "count": len(cookies.get(s, ())), "checked": s == site} for s in [site, *sorted(s for s in cookies if s and s != site)]],
            "matches": matches, "selected": next((i for i in likely if i in ids), ""), "encryption": bool(await self._ask("can_encrypt"))}

    async def save(self, url: str, title: str, sites: list[str], login_id: str, name: str) -> dict[str, Any]:
        site = await self.site_of(url)
        if not site:
            raise LoginProblem("no_site")
        async with self._writing:
            cookies = await self._current()
            chosen = [s for s in dict.fromkeys([site, *(str(s).lower() for s in sites)]) if cookies.get(s)]
            if not chosen:
                raise LoginProblem("no_cookies")
            jar = [c for s in chosen for c in cookies[s]]
            if login_id:
                if not await self._ask("read", login_id):
                    raise LoginProblem("login_gone")
                login = await self._ask("replace", login_id, jar, chosen)
            else:
                out = await self._ask("looks_signed_out", url, title)
                login = await self._ask("create", name.strip()[:NAME_LIMIT] or site, jar, f"https://{site}/" if out else url)
            for s in chosen:
                self.bound[s] = {"id": str(login["id"]), "name": str(login["name"])}
                self._signed_in[s] = True
                self._wanted.pop(s, None)
            return login

    # --- signing in again ---

    async def renew(self, login_id: str, url: str, fresh: bool, session: Callable[[], Awaitable[str]]) -> str:
        """Where to go to sign in again; with `fresh` the old cookies go first."""
        login = await self._ask("read", login_id) if login_id else None
        domains = [str(d).lstrip(".") for d in (login or {}).get("domains") or ()]
        sites = {await self._site_of_host(d) for d in domains}
        if fresh and sites:
            await self.forget(sites, await session())
            for site in sites:  # signed out on purpose: not to be written back until saved
                self._signed_in[site] = False
        self._wanted.update({site: login_id for site in sites})
        choices = [url, (login or {}).get("check_url"), f"https://{domains[0]}/" if domains else ""]
        return next((c for c in choices if is_web_address(c)), "")
