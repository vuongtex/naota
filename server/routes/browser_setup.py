"""Puts the Browse page together: gives the browser parts what they need from the rest of NAOTA.

The parts themselves (browser_service.py, browser_downloads.py and the two route files) import
nothing of NAOTA; every tie to settings, the login vault, the Tools page and the owner's session
is in this file.
"""

from __future__ import annotations

import os
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

import config, lang_registry, localefmt, login_vault, optional_tools, secrets_store, winproc  # noqa: E401
from browser_downloads import Downloads
from browser_service import BrowserService, Needs
from routes import browser_downloads_routes, browser_routes

auto_clean_days = browser_downloads_routes.auto_clean_days

# One store for the whole process: it keeps nothing, the disk is its memory.
downloads = Downloads(today=lambda: localefmt.now().date())


@dataclass(frozen=True)
class BrowserDeps:
    """What main.py hands in."""

    has_session: Callable[[object], bool]  # a signed-in dashboard, never an API token
    brain_root: Callable[[str], object]
    kept_files: Callable[[str], set[str]]  # files attached to a project or a chat
    state_dir: Callable[[], object]
    naota_port: Callable[[], int]


class VaultDoor:
    """The login vault in the words the browser uses. All of it may touch the disk."""

    Error = login_vault.VaultError

    def __init__(self, vault: login_vault.LoginVault) -> None:
        self._vault = vault

    site_of = staticmethod(login_vault.site_of)
    to_browser = staticmethod(login_vault.to_browser)
    from_browser = staticmethod(login_vault.from_browser)
    looks_signed_out = staticmethod(login_vault.looks_signed_out)
    can_encrypt = staticmethod(secrets_store.encryption_available)

    def pick_for_load(self) -> dict:
        chosen = self._vault.pick_per_site()
        return {s: {'id': row['id'], 'name': row['name'], 'cookies': jar} for s, (row, jar) in chosen.items()}

    def list(self) -> list[dict]:
        return [self._vault.view(row) for row in self._vault.store.list()]

    def read(self, login_id: str) -> dict | None:
        row = self._vault.store.get(login_id)
        if row is None:
            return None
        shown = self._vault.view(row)
        return {'check_url': shown['test_url'], 'domains': shown['domains']}

    def create(self, name: str, cookies: list, check_url: str) -> dict:
        return self._vault.create_from_cookies(name, cookies, check_url)

    def replace(self, login_id: str, cookies: list, sites: list[str]) -> dict:
        return self._vault.replace_from_cookies(login_id, cookies, set(sites))

    def save_back(self, login_id: str, cookies: list, sites: list[str]) -> bool:
        return self._vault.save_browser_cookies(login_id, cookies, set(sites))


def _vault() -> VaultDoor | None:
    vault = login_vault.current()
    return VaultDoor(vault) if vault else None


def _downloaded() -> list[str]:
    """Browsers fetched on the Tools page; the ones without a window first, they need half the memory."""
    builds = optional_tools._cac_ban_da_tai()
    light = [b for b in builds if 'headless' in b.name]
    ordered = light + [b for b in builds if b not in light]
    return [path for path in map(optional_tools._binary_trong, ordered) if path]


def _languages() -> str:
    """The languages web pages are told: the dashboard's, then English."""
    entry = lang_registry.get(localefmt.ngon_ngu_giao_dien())
    tags = list(dict.fromkeys(t for t in (entry.number_locale, entry.code, 'en-US', 'en') if t))
    return ','.join(t if not place else f'{t};q={(10 - place) / 10}' for place, t in enumerate(tags))


def _system_proxies() -> tuple[Callable[[], dict], Callable[[str], object]]:
    """Where an ordinary browser on this machine finds its proxies, and the test for exceptions."""
    if os.name == 'nt':
        return urllib.request.getproxies_registry, urllib.request.proxy_bypass_registry
    if sys.platform == 'darwin':
        return urllib.request.getproxies_macosx_sysconf, urllib.request.proxy_bypass_macosx_sysconf
    return urllib.request.getproxies_environment, urllib.request.proxy_bypass_environment


def _proxy_for(address: str) -> str | None:
    """The proxy this machine uses to reach `address`; None means go straight there."""
    known, is_exception = _system_proxies()
    parts, proxies = urlsplit(address), known()
    host = parts.hostname or ''
    if not proxies or host == 'localhost' or host.startswith(('127.', '::1')) or is_exception(host):
        return None
    proxy = proxies.get(parts.scheme) or proxies.get('all') or ''
    if proxy and '://' not in proxy:
        proxy = 'http://' + proxy
    return proxy if proxy.startswith('http://') else None


def _edit_settings(change: Callable[[dict], None]) -> None:
    section = {'browser': dict(config.read_settings().get('browser') or {})}
    change(section)
    config.update_settings(section)


def register(app, deps: BrowserDeps) -> BrowserService:
    """Build the service, add its addresses, and tie it to NAOTA's start and stop."""
    pick = localefmt.chu
    service = BrowserService(
        Needs(
            brain_dir=lambda name: str(deps.brain_root(name)),
            state_dir=lambda: str(deps.state_dir()),
            own_port=deps.naota_port,
            downloaded=_downloaded,
            system_browser=optional_tools._chrome_he_thong,
            languages=_languages,
            pick=pick,
            store_file=downloads.store,
            vault=_vault,
            tie=winproc.job_kill_on_close,
            untie=winproc.close_job,
            kill_tree=winproc.kill_tree,
            proxy=_proxy_for,
        )
    )
    app.include_router(browser_routes.make_router(service=service, is_session=deps.has_session, pick=pick))
    app.include_router(
        browser_downloads_routes.make_router(
            downloads=downloads,
            is_session=deps.has_session,
            brain_dir=lambda name: str(deps.brain_root(name)),
            attached=deps.kept_files,
            read_settings=config.read_settings,
            edit_settings=_edit_settings,
            pick=pick,
        )
    )
    app.on_event('startup')(service.startup)
    app.on_event('shutdown')(service.shutdown)
    return service
