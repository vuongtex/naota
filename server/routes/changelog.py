"""The update log and everything that tells the owner something: News, the bell, push, branding.

What lives here, in the order the routes are mounted:

- /changelog: CHANGELOG.md of this install merged with the copy on GitHub main, so a version that
  is not installed yet already shows. A translated CHANGELOG.<code>.md is laid over each page.
- /notifications: the News tab (releases plus ANNOUNCEMENTS.json), and its read state.
- /naota-core/cite: copy a notice or a bell item into Naota Core's chat to ask about it.
- /inbox and /notify/policy: the bell. inbox.py keeps every background result; a push only rings.
- /push/*, /sw.js: browser push (webpush.py) and the service worker that receives it.
- the white-label files: theme, logo, tab icon, robots.txt, favicon and uploaded avatars.

Tests replace some functions of this module under their old main.py names
(`main._cl_local_releases`, `main.changelog_index`, `main._notifications_data`,
`main._current_logo_file`...). main.py imports them back under those names, and every call
made from here goes through the ChangelogDeps lambda over that name, so a swapped `main.<name>` is the one that runs. The login hash helpers and the
bundled logo path stay in main.py itself.
"""

import asyncio
import binascii
import contextlib
import json
import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, Body, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

import avatar_upload
import bot_shield
import brain_label
import config as cfgmod
import deploy_info
import inbox
import lang_registry
import localefmt
import naota_core
import node_security
import notify_policy
import push_policy
import push_presence
import webpush


@dataclass
class ChangelogDeps:
    """What main.py hands over. Its functions come wrapped in lambdas (see the module docstring)."""

    project_root: Path
    dashboard_path: Path
    github_repo: str
    web_chat_prefix: str
    push_tasks: set
    installed_version: Callable
    version_key: Callable
    is_newer: Callable
    local_releases: Callable
    remote_translation: Callable
    changelog_index: Callable
    news_feed: Callable
    community_notices: Callable
    brain_root: Callable
    brain_key: Callable
    brain_ui_value: Callable
    same_brain: Callable
    get_store: Callable
    send_to_channel: Callable
    session_hash: Callable
    live_session_hashes: Callable
    custom_logo: Callable
    default_logo: Callable
    publish: Callable


class _Wiring:
    deps: ChangelogDeps = None


_wiring = _Wiring()
router = APIRouter()
branding_router = APIRouter()


def _refuse(vi: str, en: str, status: int = 400):
    return JSONResponse({'ok': False, 'error': localefmt.chu(vi, en)}, status_code=status)


async def _from_github(path: str):
    """GET one file of the main branch on GitHub, e.g. '/CHANGELOG.md' (8 second timeout)."""
    import httpx

    url = f'https://raw.githubusercontent.com/{_wiring.deps.github_repo}/main{path}'
    async with httpx.AsyncClient(timeout=8) as http:
        return await http.get(url)


# ---- Reading CHANGELOG.md and ANNOUNCEMENTS.json ----------------------------------------------

_RELEASE_LINE = re.compile(r'^##\s+\[?(\d+\.\d+\.\d+)\]?\s*[-:]?\s*(.*)$')
_GROUP_LINE = re.compile(r'^###\s+(.+?)\s*$')
_CHANGE_LINE = re.compile(r'^[-*]\s+(.+?)\s*$')


def parse_changelog(md: str) -> list:
    """CHANGELOG.md as [{version, date, sections: [{title, items}]}].

    A release opens at '## [x.y.z] - date', a group at '### Title' and a change is a '- text'
    bullet. Lines before the first release, and bullets outside any group, are ignored."""
    releases = []
    group = None
    for line in (md or '').splitlines():
        heading = _RELEASE_LINE.match(line)
        if heading:
            date = (heading.group(2) or '').strip()
            releases.append({'version': heading.group(1), 'date': date, 'sections': []})
            group = None
        elif releases and (title := _GROUP_LINE.match(line)):
            group = {'title': title.group(1).strip(), 'items': []}
            releases[-1]['sections'].append(group)
        elif group is not None and (change := _CHANGE_LINE.match(line)):
            group['items'].append(change.group(1).strip())
    return releases


_NOTICE_KINDS = ('community', 'marketing', 'security')
_NOTICE_PRIORITIES = ('high', 'normal', 'low')
_NOTICE_ID = re.compile(r'[\w.:-]+', re.UNICODE)


def _clip(value, limit: int) -> str:
    return str(value or '').strip()[:limit]


def _notice_button(raw) -> dict:
    """The optional call to action: a label, the in-app 'changelog' action, an http(s) link."""
    source = raw if isinstance(raw, dict) else {}
    button = {}
    label = _clip(source.get('label'), 80)
    if label:
        button['label'] = label
    if _clip(source.get('action'), 32).lower() == 'changelog':
        button['action'] = 'changelog'
    link = _clip(source.get('url'), 500)
    if re.match(r'^https?://', link, flags=re.I):
        button['url'] = link
    return button


def _clean_notice(entry: dict, today: str):
    """One announcement reduced to the fields and values we accept, or None to drop it
    (no usable id or title, or already expired)."""
    ident = _clip(entry.get('id'), 120)
    title = _clip(entry.get('title'), 180)
    expires = _clip(entry.get('expires_at'), 32)
    usable = ident and title and _NOTICE_ID.fullmatch(ident)
    if not usable or (expires and expires[:10] < today):
        return None
    kind = _clip(entry.get('kind'), 24).lower()
    priority = _clip(entry.get('priority'), 16).lower()
    return {
        'id': ident,
        'kind': kind if kind in _NOTICE_KINDS else 'community',
        'title': title,
        'summary': _clip(entry.get('summary'), 500),
        'body': _clip(entry.get('body'), 3000),
        'published_at': _clip(entry.get('published_at'), 32),
        'expires_at': expires,
        'priority': priority if priority in _NOTICE_PRIORITIES else 'normal',
        'cta': _notice_button(entry.get('cta')),
    }


def parse_announcements(raw: str) -> list:
    """The announcements of an ANNOUNCEMENTS.json text that pass the checks.

    The file comes from GitHub, so it is not trusted: only plain text, http(s) links and a short
    list of kinds and actions get through. Expired entries are dropped. The dashboard still
    escapes everything it renders."""
    payload = None  # what an unreadable file leaves: no announcements
    with contextlib.suppress(Exception):
        payload = json.loads(raw or '{}')
    entries = payload.get('announcements', []) if isinstance(payload, dict) else payload
    if not isinstance(entries, list):
        return []
    today = time.strftime('%Y-%m-%d')
    cleaned = (_clean_notice(entry, today) for entry in entries if isinstance(entry, dict))
    return [notice for notice in cleaned if notice]


_MD_LINK = re.compile(r'\[([^\]]+)\]\([^)]+\)')
_MD_MARKS = re.compile(r'[*_`#]')


def release_plain(value) -> str:
    """A changelog bullet as plain text: a link becomes its label, emphasis marks are dropped."""
    return _MD_MARKS.sub('', _MD_LINK.sub(r'\1', str(value or ''))).strip()


# ---- The merged update log --------------------------------------------------------------------
# CHANGELOG.md holds hundreds of releases. Parsing it and fetching GitHub's copy on every request
# made the Updates page look broken, so three caches sit in front:
#   LOCAL_LOG   the installed file, parsed again only when its mtime or size changes
#   REMOTE_LOG  the GitHub copy, kept for REMOTE_TTL seconds
#   MERGED_LOG  the merged, sorted, installed-flagged result, kept while its inputs stay the same
LOCAL_LOG = {'sig': None, 'releases': []}
REMOTE_LOG = {'at': 0.0, 'releases': [], 'err': None}
MERGED_LOG = {'key': None, 'data': None}
REMOTE_TTL = 600


def file_signature(path):
    """(mtime_ns, size) of a file, or None when it cannot be stat'ed."""
    with contextlib.suppress(OSError):
        info = path.stat()
        return info.st_mtime_ns, info.st_size
    return None


def local_releases():
    """The releases of the installed CHANGELOG.md, parsed again only after the file changed.

    Parsing is CPU work, so callers run this in a worker thread. A file that cannot be read keeps
    the last good parse."""
    log_file = _wiring.deps.project_root / 'CHANGELOG.md'
    stamp = file_signature(log_file)
    if stamp is None:
        return []
    if LOCAL_LOG['sig'] == stamp:
        return LOCAL_LOG['releases']
    try:
        text = log_file.read_text(encoding='utf-8')
    except Exception:  # noqa: BLE001 - unreadable for now: keep what was parsed before
        return LOCAL_LOG['releases']
    fresh = parse_changelog(text)
    LOCAL_LOG.update(sig=stamp, releases=fresh)
    return fresh


async def remote_releases(refresh: bool = False):
    """(releases, error) from GitHub main, so versions that are not installed yet can be listed.

    A failed fetch keeps the last good list, since a short outage should not hide new versions,
    and schedules a retry in about 30 seconds."""
    now = time.monotonic()
    young = now - REMOTE_LOG['at'] < REMOTE_TTL
    if REMOTE_LOG['releases'] and young and not refresh:
        return REMOTE_LOG['releases'], REMOTE_LOG['err']
    try:
        reply = await _from_github('/CHANGELOG.md')
        if reply.status_code == 200:
            parsed = await asyncio.to_thread(parse_changelog, reply.text)
            REMOTE_LOG.update(at=now, releases=parsed, err=None)
            return parsed, None
        problem = f'HTTP {reply.status_code}'
    except Exception as exc:
        problem = type(exc).__name__
    REMOTE_LOG.update(err=problem, at=now - REMOTE_TTL + 30)
    return REMOTE_LOG['releases'], problem


def _release_rank(release) -> tuple:
    return _wiring.deps.version_key(release['version']) or (0, 0, 0)


async def changelog_full(refresh: bool = False):
    """Every release, installed and GitHub ones merged, newest first; offline, the installed."""
    deps = _wiring.deps
    installed = deps.installed_version()
    local = await asyncio.to_thread(deps.local_releases)
    remote, problem = await remote_releases(refresh)
    inputs = (installed, LOCAL_LOG['sig'], len(local), REMOTE_LOG['at'], len(remote))
    if not refresh and MERGED_LOG['data'] is not None and MERGED_LOG['key'] == inputs:
        return MERGED_LOG['data']

    by_version = {release['version']: release for release in local}
    for release in remote:
        # A version only GitHub knows is one not installed yet; for the others the local text wins.
        by_version.setdefault(release['version'], release)
    ordered = sorted(by_version.values(), key=_release_rank, reverse=True)
    installed_rank = deps.version_key(installed) or (0, 0, 0)
    for release in ordered:
        rank = _release_rank(release)
        release['installed'] = rank <= installed_rank
        release['is_current'] = rank == installed_rank
    newest = ordered[0]['version'] if ordered else None
    merged = {
        'current': installed,
        'latest': newest,
        'update_available': bool(deps.is_newer(newest, installed)),
        'releases': ordered,
        'total': len(ordered),
        'error': problem,
    }
    MERGED_LOG.update(key=inputs, data=merged)
    return merged


# Translations. CHANGELOG.md (Vietnamese) is the source and CHANGELOG.<code>.md lists translated
# releases only. A page is translated AFTER merging and slicing, so the caches above hold one copy,
# and a release nobody translated keeps its original text.
TRANSLATED_LOCAL: dict = {}  # code -> {'sig': ..., 'map': {version: release}}
TRANSLATED_REMOTE: dict = {}  # code -> {'at': ..., 'map': {version: release}}


def translated_local(code: str) -> dict:
    """{version: release} from the installed translation for `code`, cached by file signature."""
    path = _wiring.deps.project_root / f'CHANGELOG.{code}.md'
    signature = file_signature(path)
    if signature is None:
        return {}
    known = TRANSLATED_LOCAL.get(code)
    if known and known['sig'] == signature:
        return known['map']
    try:
        releases = parse_changelog(path.read_text(encoding='utf-8'))
        by_version = {release['version']: release for release in releases}
    except Exception:
        return known['map'] if known else {}
    TRANSLATED_LOCAL[code] = {'sig': signature, 'map': by_version}
    return by_version


async def translated_remote(code: str, refresh: bool = False) -> dict:
    """{version: release} of CHANGELOG.<code>.md on GitHub main, so releases that are not installed
    yet show translated too. Cached for REMOTE_TTL; a failed fetch keeps the old map (missing
    entries only mean the Vietnamese text shows) and is tried again sooner."""
    clock = time.monotonic()
    held = TRANSLATED_REMOTE.get(code) or {'at': 0.0, 'map': {}}
    fresh_enough = clock - held['at'] < REMOTE_TTL
    if held['map'] and fresh_enough and not refresh:
        return held['map']
    known = held['map']
    try:
        reply = await _from_github(f'/CHANGELOG.{code}.md')
        if reply.status_code == 200:
            parsed = await asyncio.to_thread(parse_changelog, reply.text)
            held = {'at': clock, 'map': {release['version']: release for release in parsed}}
        else:  # look again in five minutes
            held = {'at': clock - REMOTE_TTL + 300, 'map': known}
    except Exception:  # noqa: BLE001 - offline: look again in half a minute
        held = {'at': clock - REMOTE_TTL + 30, 'map': known}
    TRANSLATED_REMOTE[code] = held
    return held['map']


def _with_translation(release: dict, translation, code: str) -> dict:
    if not translation or not translation.get('sections'):
        return release
    date = translation.get('date') or release.get('date')
    return dict(release, sections=translation['sections'], date=date, lang=code)


async def localize_releases(releases: list, refresh: bool = False) -> list:
    """`releases` in the interface language, release by release, where a translation exists.

    A language without its own CHANGELOG falls back to lang_registry.DU_PHONG_GIAO_DIEN's."""
    code = localefmt.ngon_ngu_giao_dien()
    if not releases or code == lang_registry.MAC_DINH:
        return releases
    if not (_wiring.deps.project_root / f'CHANGELOG.{code}.md').exists():
        code = lang_registry.DU_PHONG_GIAO_DIEN
        if code == lang_registry.MAC_DINH:
            return releases
    translations = dict(await asyncio.to_thread(translated_local, code))
    # The GitHub copy is newer than the installed one, so it is applied last.
    translations.update(await _wiring.deps.remote_translation(code, refresh))
    return [_with_translation(r, translations.get(r.get('version')), code) for r in releases]


async def changelog_page(limit: int = 0, offset: int = 0, refresh: bool = False):
    """What GET /changelog answers, also read by the News feed.

    With `limit` above 0 one page from `offset` comes back, otherwise the whole log. `latest`,
    `update_available` and `total` always describe the full log."""
    whole = await changelog_full(refresh)
    releases = whole['releases']
    start = 0
    if limit and limit > 0:
        start = max(offset, 0)
        releases = releases[start:start + limit]
    return dict(whole, releases=await localize_releases(releases, refresh), offset=start)


@router.get('/changelog')
async def changelog_info(limit: int = 20, offset: int = 0, refresh: int = 0):
    """The update log, one page at a time (20 by default, at most 200, `limit=0` for all)."""
    size = max(min(int(limit or 0), 200), 0)
    start = int(offset or 0)
    return await _wiring.deps.changelog_index(limit=size, offset=start, refresh=bool(refresh))


# ---- News -------------------------------------------------------------------------------------

NEWS_CACHE = {'at': 0.0, 'data': None}
NEWS_TTL = 120  # seconds, per interface language


async def community_announcements():
    """ANNOUNCEMENTS.json of this install merged with the one on GitHub main, as (items, error).

    For an id in both, GitHub wins: news can go out without a release. Offline, the bundled file
    is all there is."""
    by_id = {}
    bundled = _wiring.deps.project_root / 'ANNOUNCEMENTS.json'
    with contextlib.suppress(Exception):
        if bundled.exists():
            text = await asyncio.to_thread(bundled.read_text, encoding='utf-8')
            by_id.update((n['id'], n) for n in parse_announcements(text))
    error = None
    try:
        reply = await _from_github('/ANNOUNCEMENTS.json')
        if reply.status_code == 200:
            by_id.update((n['id'], n) for n in parse_announcements(reply.text))
        else:
            error = f'HTTP {reply.status_code}'
    except Exception as exc:  # noqa: BLE001 - reported in the feed's `errors`
        error = type(exc).__name__
    return list(by_id.values()), error


def _feed_order(entry) -> tuple:
    weight = {'high': 2, 'normal': 1, 'low': 0}.get(entry.get('priority'), 1)
    return str(entry.get('published_at') or ''), weight, str(entry.get('id') or '')


async def news_feed():
    """The News feed, kept two minutes per interface language.

    Shared by the route and by code that needs the items themselves (mark all read, cite one in
    Naota Core); a route handler is not meant to be called like a function."""
    clock = time.monotonic()
    language = localefmt.ngon_ngu_giao_dien()
    cached = NEWS_CACHE.get('data')
    still_good = clock - float(NEWS_CACHE.get('at') or 0) < NEWS_TTL
    if cached is not None and still_good and NEWS_CACHE.get('lang') == language:
        return cached
    deps = _wiring.deps
    log, (notices, notice_error), node_ver = await asyncio.gather(
        asyncio.create_task(deps.changelog_index()),
        asyncio.create_task(deps.community_notices()),
        asyncio.create_task(asyncio.to_thread(node_security.node_version)),
    )
    # The bundled Node.js advisory is for installs too old to check themselves. Here the Node.js
    # version of this machine decides whether it shows.
    advisory_id = node_security.ADVISORY_ID
    notices = [n for n in notices if not str(n.get('id') or '').startswith(advisory_id)]
    advisory = node_security.notice(node_ver, deploy_info.deploy_mode())
    if advisory:
        notices.append(advisory)
    newest = log.get('latest')
    releases = (log.get('releases') or [])[:30]
    entries = notices + [release_notice(release, newest) for release in releases]
    entries.sort(key=_feed_order, reverse=True)
    feed = {
        'current': log.get('current'),
        'latest': newest,
        'unified': True,
        'items': entries[:60],
        'errors': {'changelog': log.get('error'), 'announcements': notice_error},
    }
    NEWS_CACHE.update(at=clock, data=feed, lang=language)
    return feed


@router.get('/notifications')
async def notifications_info():
    """The News feed: releases plus community announcements from GitHub main."""
    return await _wiring.deps.news_feed()


def release_notice(release: dict, newest) -> dict:
    """A release of the update log shaped as a News item."""
    changes = (c for group in release.get('sections') or [] for c in group.get('items') or [])
    lines = [text for text in map(release_plain, changes) if text]
    version = release.get('version')
    waiting = not release.get('installed')
    current = bool(release.get('is_current'))
    is_newest = str(version or '') == str(newest or '')
    summary = lines[0] if lines else localefmt.chu('Bản cập nhật NAOTA mới.', 'A new NAOTA update.')
    button_text = localefmt.chu('Xem chi tiết bản cập nhật →', 'See update details →')
    return {
        'id': f'release:{version}',
        'kind': 'update',
        'title': f'NAOTA v{version}',
        'summary': summary,
        'body': '\n'.join('• ' + line for line in lines[1:5]),
        'published_at': release.get('date') or '',
        'priority': 'high' if current or (waiting and is_newest) else 'normal',
        'installed': bool(release.get('installed')),
        'is_current': current,
        'update_available': waiting,
        'action': 'changelog',
        'cta': {'label': button_text, 'action': 'changelog'},
    }


@router.get('/notifications/read')
def notifications_read_get():
    """Which News items this account has read. Stored server side, so every device agrees."""
    return inbox.news_state()


@router.post('/notifications/read')
async def notifications_read_post(payload: dict = Body(None)):
    """Mark News items read: `ids`, or `all` for everything the tab shows now. `initialized` ends the first run."""
    body = payload or {}
    read_ids = [str(i) for i in body.get('ids') or [] if i]
    if body.get('all'):
        try:
            feed = await _wiring.deps.news_feed()
            read_ids.extend(str(e.get('id')) for e in feed.get('items') or [] if e.get('id'))
        except Exception as exc:  # noqa: BLE001 - the ids the client sent are marked anyway
            print(f'[news read] {type(exc).__name__}: {exc}', file=sys.stderr)
    return inbox.news_mark(read_ids, initialized=bool(body.get('initialized')))


# ---- Asking Naota Core about a notice ---------------------------------------------------------

_SNAPSHOT_NOTE = ('Nội dung tại thời điểm thông báo, không phải trạng thái hiện tại. '
                  'Hỏi gì tiếp cứ nhắn ở đây.',
                  'Content as of the notice, not the current state. Ask anything about it here.')
_NOTICE_HEADING = ('Thông báo hệ thống', 'System notice')
_REPORT_HEADING = ('Báo cáo', 'Report')


def _cite_marker(src: str, ident) -> str:
    """Hidden tag at the end of a cited copy; finding it again means the copy is already there.

    It is an HTML comment (ending in -->), so the chat never shows it."""
    return f'<!-- naota-cite:{src}:{ident} -->'


def cite_text(src: str, item: dict, brain: str) -> str:
    """What goes into Naota Core's chat when the owner opens a notice or report there.

    The copy is labelled as a snapshot with its source and time (Naota has to check the live state
    with tools before it talks about "now") and ends with the hidden marker."""
    stamp = item.get('ts') or 0
    when = item.get('published_at') or ''
    if not when and stamp:
        when = localefmt.format_ts(stamp, '%d/%m/%Y %H:%M')
    title = str(item.get('title') or '').strip()
    both = src == 'news' and item.get('summary') and item.get('body')
    if both:
        text = f"{item['summary']}\n{item['body']}"
    else:
        text = str(item.get('body') or item.get('summary') or '').strip()
    if title and text.startswith(title):
        # Inbox items repeat the first line of the body as their title.
        text = text[len(title) :].strip()
    label = str(item.get('label') or '').strip()  # a human label, never a code like "system"
    brain_name = ''
    with contextlib.suppress(Exception):
        brain_name = brain_label.display(_wiring.deps.brain_root(item.get('brain') or brain))
    is_notice = src == 'news' or item.get('kind') == 'system'
    heading = localefmt.chu(*(_NOTICE_HEADING if is_notice else _REPORT_HEADING))
    details = ' · '.join(part for part in (label, brain_name, when) if part)
    note = localefmt.chu(*_SNAPSHOT_NOTE)
    top = f'📌 **{heading}**' + (f' · {details}' if details else '')
    return f'{top}\n\n**{title}**\n{text}\n\n_{note}_\n{_cite_marker(src, item.get("id", ""))}'


async def _cited_item(src: str, wanted: str):
    if src == 'inbox':
        return inbox.get(wanted)
    feed = await _wiring.deps.news_feed()
    return next((e for e in feed.get('items') or [] if str(e.get('id')) == wanted), None)


def _core_session(store, brain: str):
    deps = _wiring.deps
    return naota_core.default_session(store, deps.brain_key(brain), same_brain=deps.same_brain)


@router.post('/naota-core/cite')
async def naota_core_cite(payload: dict = Body(None)):
    """Put a notice ("news") or a bell item ("inbox") into this brain's Naota Core chat to ask about it.

    `brain` (the brain open now) is used for news and for an inbox item without a source brain.
    The copy goes into the person's own chat, never into the shared notice; asking again reuses it."""
    body = payload or {}
    src = 'news' if body.get('source') == 'news' else 'inbox'
    wanted = str(body.get('id') or '')
    item = await _cited_item(src, wanted)
    if not item:
        missing = localefmt.chu('Không tìm thấy thông báo này', 'Notice not found')
        return JSONResponse({'ok': False, 'error': missing}, status_code=404)
    own_brain = item.get('brain') if src == 'inbox' else ''
    brain = own_brain or str(body.get('brain') or 'brain')
    store = _wiring.deps.get_store()
    session_id = _core_session(store, brain)
    marker = _cite_marker(src, wanted)
    reused = False  # also when the history cannot be read: a second copy beats none
    with contextlib.suppress(Exception):
        recent = (store.get_messages(session_id) or [])[-80:]
        reused = any(marker in str(message.get('content') or '') for message in recent)
    if not reused:
        store.append_message(session_id, 'assistant', cite_text(src, item, brain))
    return {'ok': True, 'id': session_id, 'channel': naota_core.CHANNEL, 'reused': reused}


# ---- The bell ---------------------------------------------------------------------------------
# inbox.py is the durable record of every background result. A push (webpush.py) only rings and
# points at an item, so a push that never arrives (browser closed, permission refused, iOS
# without the installed app) loses nothing. Read state is kept on the server: the phone and the
# computer count the same unread items.


@router.get('/inbox')
def inbox_list(limit: int = 50):
    # A plain def on purpose: SQLite is read on a worker thread, not on the event loop.
    items = inbox.danh_sach(limit, all_unread=True)
    for item in items:
        if item.get('brain'):
            # Opening the item first switches the dashboard to its brain.
            item['brain_ui'] = _wiring.deps.brain_ui_value(item['brain'])
    push = {'supported': True, 'subs': webpush.so_sub()}
    return {'items': items, 'unread': inbox.so_chua_doc(), 'push': push}


@router.post('/inbox/read')
async def inbox_read(payload: dict = Body(None)):
    """Mark read: one `id`, a list of `ids`, a whole `session_id`, or `all`."""
    body = payload or {}
    before = inbox.so_chua_doc()
    if body.get('all'):
        changed = inbox.doc_het()
    elif body.get('session_id'):
        changed = inbox.doc_theo_phien(str(body['session_id']))
    elif isinstance(body.get('ids'), list):
        # "Read all" of one kind in the bell filter.
        changed = inbox.mark_read_many(body["ids"])
    else:
        done = inbox.danh_dau_doc(str(body.get('id') or ''))
        return {'ok': done, 'unread': await _bell_changed(before)}
    return {'ok': True, 'changed': changed, 'unread': await _bell_changed(before)}


async def _bell_changed(before: int) -> int:
    """The unread count now. When it moved, dashboards open elsewhere reload their bell."""
    unread = inbox.so_chua_doc()
    if unread != before:
        try:
            await _wiring.deps.publish({'type': 'inbox', 'session_id': '', 'cleared': True})
        except Exception as exc:  # noqa: BLE001 - they catch up on their next load
            print(f'[inbox] read event: {type(exc).__name__}: {exc}', file=sys.stderr)
    return unread


@router.post('/inbox/delete')
async def inbox_delete(payload: dict = Body(None)):
    before = inbox.so_chua_doc()
    removed = inbox.xoa(str((payload or {}).get('id') or ''))
    return {'ok': removed, 'unread': await _bell_changed(before)}


async def core_say(brain: str, text: str) -> None:
    """One short line from Naota Core in its chat (what its notification judge changed).

    Never raises: a missing chat must not cost the change it reports."""
    try:
        session_id = _core_session(_wiring.deps.get_store(), brain or 'brain')
        if session_id:
            await _wiring.deps.send_to_channel(_wiring.deps.web_chat_prefix + session_id, text)
    except Exception as exc:  # noqa: BLE001
        why = f'{type(exc).__name__}: {exc}'
        print(f'[notify policy] Naota Core could not say it: {why}', file=sys.stderr)


def _describe_all(changes) -> str:
    return '\n'.join(map(notify_policy.describe, changes))


@router.post('/inbox/react')
async def inbox_react(payload: dict = Body(None)):
    """Owner feedback on a bell item: a Resonance emoji (`value`) and/or "needed"/"not_needed" (`axis`).

    Naota Core's judge learns from it (notify_policy.react) and reports any change in its chat."""
    body = payload or {}
    value = str(body.get('value') or '').strip()
    axis = str(body.get('axis') or '').strip()
    if value and value not in notify_policy.EMOJI_SCORE:
        return _refuse('Cảm xúc không hợp lệ', 'Invalid reaction')
    if axis and axis not in notify_policy.AXES:
        return _refuse('Lựa chọn không hợp lệ', 'Invalid choice')
    item = inbox.phan_hoi(str(body.get('id') or ''), value, axis)
    if not item:
        return _refuse('Không còn thông báo này', 'This notice is gone', 404)
    changes = notify_policy.react(item, value, axis) if value or axis else []
    if changes:
        await core_say(item.get('brain') or '', _describe_all(changes))
    wording = [notify_policy.describe(change, hint=False) for change in changes]
    return {'ok': True, 'reaction': item.get('reaction'), 'changes': changes, 'messages': wording}


# The reason kept with a mode or a rule the owner set by hand.
_OWNER_CHOICE = ('Bạn chọn.', 'Your choice.')


@router.get('/notify/policy')
async def notify_policy_get():
    return {'ok': True, **notify_policy.status()}


@router.post('/notify/policy/group')
async def notify_policy_group(payload: dict = Body(None)):
    body = payload or {}
    group = str(body.get('group') or '')
    mode = str(body.get('mode') or '')
    if mode not in notify_policy.MODES or group not in notify_policy.GROUPS:
        return _refuse('Nhóm hoặc chế độ không hợp lệ', 'Invalid group or mode')
    reason = localefmt.chu(*_OWNER_CHOICE)
    change = notify_policy.set_mode(group, mode, set_by='owner', reason=reason)
    return {'ok': True, 'change': change, **notify_policy.status()}


@router.post('/notify/policy/rule')
async def notify_policy_rule(payload: dict = Body(None)):
    """Set ("mute"/"always") or clear (empty) the owner's rule for one kind of notice; `key` is group|signature."""
    body = payload or {}
    group, _, signature = str(body.get('key') or '').partition('|')
    rule = str(body.get('rule') or '') or None
    label = str(body.get('label') or '')
    reason = localefmt.chu(*_OWNER_CHOICE)
    change = notify_policy.set_rule(group, signature, rule, set_by='owner',
                                    label=label, reason=reason)
    if change is None and rule not in (None, 'mute', 'always'):
        return _refuse('Luật không hợp lệ', 'Invalid rule')
    return {'ok': True, 'change': change, **notify_policy.status()}


@router.post('/notify/policy/undo')
async def notify_policy_undo(payload: dict = Body(None)):
    change = notify_policy.undo(str((payload or {}).get('id') or ''))
    if change is None:
        return _refuse('Không hoàn tác được thay đổi này', 'This change cannot be undone', 404)
    return {'ok': True, 'change': change, **notify_policy.status()}


# ---- Push -------------------------------------------------------------------------------------


def _device_row(sub: dict) -> dict:
    return {
        'dich_vu': webpush.ten_dich_vu(sub.get('endpoint', '')),
        'nhan': sub.get('nhan', ''),
        'lan_cuoi': sub.get('lan_cuoi', 0),
        'ok_lan_cuoi': bool(sub.get('ok_lan_cuoi')),
        "loi_lan_cuoi": sub.get('loi_lan_cuoi', ''),
    }


@router.get('/push/key')
async def push_key():
    """The VAPID public key plus every registered device.

    "Is push on?" is asked per device, but "who receives it?" concerns the whole household; listing
    the devices shows whether the server recorded a phone, and one device's send error stays visible."""
    devices = [_device_row(sub) for sub in webpush.danh_sach_sub()]
    return {'key': webpush.khoa_cong_khai(), 'subs': len(devices), 'devices': devices}


@router.post('/push/subscribe')
async def push_subscribe(request: Request, payload: dict = Body(None)):
    body = payload or {}
    login = _wiring.deps.session_hash(request.cookies.get('naota_session', ''))
    subscription = body.get('subscription') or body
    ok, problem = webpush.dang_ky(subscription, str(body.get('nhan') or ''), phien=login)
    return {'ok': ok, 'error': problem, 'subs': webpush.so_sub()}


def _read_elsewhere(sent: dict) -> bool:
    """True for a push about a chat answer when that chat was read afterwards on some device.

    Such a push was not ignored, so it must not teach push_policy to mute its kind."""
    about_chat = sent.get('kind') == 'answer' and bool(sent.get('sid'))
    return about_chat and bool(push_presence.seen_after(sent['sid'], sent.get('ts') or 0))


async def push_learn() -> list:
    """Mute the kinds of push the owner keeps ignoring (push_policy.learn decides which).

    Each becomes a rule set by Naota Core that the bell filter can undo, and Core says so in its
    chat. Returns the changes made; never raises."""
    made = []
    try:
        for candidate in push_policy.learn(seen=_read_elsewhere):
            group, _, signature = candidate['key'].partition('|')
            label = candidate.get('label') or signature
            change = notify_policy.set_rule(group, signature, 'mute', set_by='core', label=label,
                                            reason=candidate.get('reason') or '')
            push_policy.mark_learned(candidate['key'])
            if change:
                made.append(change)
        if made:
            await core_say('', _describe_all(made))
    except Exception as exc:  # noqa: BLE001
        print(f'[push policy] learn: {type(exc).__name__}: {exc}', file=sys.stderr)
    return made


async def push_digest_tick() -> bool:
    """Send the digest once a push_policy.DIGEST_TIMES slot has come and items wait."""
    slot = push_policy.digest_due()
    if not slot:
        return False
    settings = cfgmod.read_settings()
    waiting = push_policy.take_digest(slot)
    if not (waiting and push_policy.digest_on(settings) and webpush.so_sub()):
        return False
    title, text = push_policy.digest_text(waiting)
    if (settings.get('push') or {}).get('preview') == 'hidden':
        # Private lock screen: only say that something came in.
        title = 'Naota'
        text = localefmt.chu('Bạn có tin mới trong Naota.', 'You have a new message in Naota.')
    push_id = push_policy.record_push(push_policy.DIGEST_KEY, 'digest', label=title)
    valid_logins = _wiring.deps.live_session_hashes()
    await webpush.gui_het(title, text, '/?mo_thu=digest', tag='naota-digest',
                          phien_hop_le=valid_logins, nid=push_id)
    return True


async def _push_ticks():
    """Every minute check the digest; every hour learn from the pushes that were ignored."""
    minutes = 0
    while True:
        try:
            await asyncio.sleep(60)
            await push_digest_tick()
            minutes += 1
            if minutes % 60 == 0:
                await push_learn()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            print(f'[push policy] loop: {type(exc).__name__}: {exc}', file=sys.stderr)


async def _push_policy_loop_start():
    """Start the push ticks in the background; the set in main keeps the task referenced."""
    _wiring.deps.push_tasks.add(asyncio.create_task(_push_ticks()))


_PUSH_WORKS = ('Thông báo đẩy đã chạy. Từ giờ có kết quả là Naota báo ngay cả khi bạn không mở '
               'dashboard.',
               'Push notifications work. From now on Naota tells you as soon as there is a '
               'result, even when the dashboard is closed.')


def _add_push_routes(app) -> None:
    """The push feedback routes and /sw.js, added on the app itself between the two routers.

    Tests look for these decorators as `@app.` text, and the routes must keep their place in the
    route order, so they sit here instead of on a router."""

    @app.post("/push/engage")
    async def push_engage(payload: dict = Body(None)):
        """From sw.js: the owner opened ("open") or dismissed ("close") a push; push_policy learns from it."""
        body = payload or {}
        event = body.get('ev')
        recorded = push_policy.engage(str(body.get('nid') or ''), str(event or ''))
        if recorded and event == 'close':
            await push_learn()
        return {'ok': bool(recorded)}

    @app.get("/push/stats")
    async def push_stats():
        """Pushes of the last 7 days for the bell filter: sent, opened, and the kinds opened least."""
        return {'ok': True, **push_policy.stats(settings=cfgmod.read_settings())}

    @app.post("/push/presence")
    async def push_presence_report(payload: dict = Body(None)):
        """A dashboard tab reports the chat it shows and whether the owner is looking (push.js).

        An answer in a chat being read on one device then rings no other device (push_presence.py)."""
        body = payload or {}
        tab = str(body.get('tab') or '')
        session_id = str(body.get('session_id') or '')
        return {'ok': push_presence.report(tab, session_id, bool(body.get('active')))}

    @app.post("/push/unsubscribe")
    async def push_unsubscribe(payload: dict = Body(None)):
        endpoint = str((payload or {}).get('endpoint') or '')
        return {'ok': webpush.huy_dang_ky(endpoint), 'subs': webpush.so_sub()}

    @app.post("/push/test")
    async def push_test():
        """Send a test push, so turning push on can be checked now instead of at the first real result.

        The answer is per device: an earlier version said ok when ANY device got it, which hid a broken
        phone behind a working computer."""
        message = localefmt.chu(*_PUSH_WORKS)
        sent = await webpush.gui_het('Naota', message, '/?mo_thu=test', tag='naota-test')
        delivered, cleaned, per_device = sent
        return {
            'ok': delivered > 0,
            'sent': delivered,
            'cleaned': cleaned,
            'subs': webpush.so_sub(),
            'all_ok': delivered > 0 and delivered == len(per_device),
            "devices": per_device,
        }

    @app.get("/sw.js")
    async def service_worker():
        """The service worker, served from the site root.

        A worker's default scope is its own folder; under /static it would control only /static/* and miss
        pushes and focus for the main page. Serving it at the root avoids that."""
        worker = _wiring.deps.dashboard_path / 'sw.js'
        if not worker.exists():
            return Response('// no sw', media_type='application/javascript')
        headers = {'Cache-Control': 'no-cache', "Service-Worker-Allowed": "/"}
        return FileResponse(worker, media_type='application/javascript', headers=headers)


# ---- Branding: theme, logo, tab icon, avatars -------------------------------------------------
# A logo, theme or avatar changed from the UI is kept under STATE_DIR/branding (cfgmod.BRANDING_DIR)
# so it outlives updates. In Docker the code tree is read-only, so dashboard/logo.png itself is
# never overwritten.

_LOGO_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}
_LOGO_LIMIT = 5 * 1024 * 1024
BRAND_THEME_MAX_BYTES = 512 * 1024
_THEME_MODE = re.compile(r'/\*\s*naota-default-mode:\s*(light|dark|auto)\s*\*/')


def _theme_sheet():
    """BRANDING_DIR/theme.css when it exists, is not empty and is not too big; else None.

    It lives beside the custom logo, so a white-label theme survives updates."""
    sheet = cfgmod.BRANDING_DIR / 'theme.css'
    with contextlib.suppress(OSError):
        if sheet.is_file() and 0 < sheet.stat().st_size <= BRAND_THEME_MAX_BYTES:
            return sheet
    return None


def inject_brand_theme(html: str) -> str:
    """Link the operator theme after the bundled stylesheets, so its rules win.

    A `/* naota-default-mode: light */` comment in it picks light or dark for a device that never
    chose; a choice already saved in localStorage still wins."""
    sheet = _theme_sheet()
    content = None
    if sheet is not None:
        with contextlib.suppress(OSError):
            content = sheet.read_bytes()
    if content is None:
        return html
    mode = _THEME_MODE.search(content[:4096].decode('utf-8', 'ignore'))
    if mode:
        # First thing in <head>: the inline theme script further down reads this key.
        script = (
            "<script>try{if(!localStorage.getItem('naota.theme'))"
            f"localStorage.setItem('naota.theme','{mode.group(1)}')}}catch(e){{}}</script>"
        )
        html = html.replace('<head>', f'<head>\n  {script}', 1)
    stamp = format(binascii.crc32(content), '08x')
    link = f'<link rel="stylesheet" href="/brand-theme.css?v={stamp}">'
    return html.replace('</head>', f'{link}\n</head>', 1)


@branding_router.get('/brand-theme.css')
async def brand_theme_css():
    sheet = _theme_sheet()
    if sheet is None:
        empty = {'Cache-Control': 'no-cache'}
        return Response('/* no brand theme */', media_type='text/css', headers=empty)
    # The page links it with a content hash, so it can be cached until the file changes.
    immutable = {'Cache-Control': 'public, max-age=31536000, immutable'}
    return FileResponse(str(sheet), media_type='text/css', headers=immutable)


def custom_logo_file():
    """The logo uploaded from the UI (settings branding.logo_ext), or None for the bundled one."""
    suffix = (cfgmod.read_settings().get('branding', {}) or {}).get('logo_ext', '')
    if not suffix:
        return None
    uploaded = cfgmod.BRANDING_DIR / f'logo{suffix}'
    return uploaded if uploaded.exists() else None


def _active_logo():
    return _wiring.deps.custom_logo() or _wiring.deps.default_logo()


def logo_stamp(ver) -> str:
    """The ?v= token of /brand-logo: the app version plus the logo file's modification time."""
    with contextlib.suppress(OSError):
        return f'{ver}.{int(_active_logo().stat().st_mtime)}'
    return str(ver)


@branding_router.get('/brand-logo')
async def brand_logo(v: str = ""):
    logo = _active_logo()
    if not logo.exists():
        return JSONResponse({'error': 'no logo'}, status_code=404)
    # A ?v= URL changes whenever the logo does, so keeping it 30 days is safe and stops the logo
    # from breaking on a flaky reload. The bare URL is kept for a minute only.
    seconds = 2592000 if v else 60
    return FileResponse(str(logo), headers={'Cache-Control': f'public, max-age={seconds}'})


_IMAGE_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
                '.webp': 'image/webp', '.gif': 'image/gif'}


def pet_icon_file():
    """The mascot's uploaded picture when it is used as the tab icon, else None.

    With several Naota tabs open it tells them apart. It is on as soon as a picture exists, unless
    `favicon` is false. avatar_upload resolves the name, so settings cannot point at other files."""
    dashboard = cfgmod.read_settings().get('dashboard') or {}
    pet = dashboard.get('pet') or {}
    shown = isinstance(pet, dict) and pet.get('favicon') is not False
    return avatar_upload.duong_dan(pet.get('image')) if shown else None


def _tab_icon():
    return pet_icon_file() or _active_logo()


def _image_type(path) -> str:
    return _IMAGE_TYPES.get(path.suffix.lower(), 'image/png')


@branding_router.get('/pet-icon')
async def pet_icon():
    """Tab icon from the mascot picture, falling back to the logo. Public, like /brand-logo, since the
    login screen needs it before any session exists."""
    icon = _tab_icon()
    if not icon.exists():
        return JSONResponse({'error': 'no icon'}, status_code=404)
    headers = {'Cache-Control': 'public, max-age=60', 'X-Content-Type-Options': 'nosniff'}
    return FileResponse(str(icon), media_type=_image_type(icon), headers=headers)


@branding_router.get('/robots.txt', include_in_schema=False)
async def robots_txt():
    """Asks AI crawlers and unknown robots to fetch nothing (see bot_shield.robots_txt). Public."""
    hour = {'Cache-Control': 'public, max-age=3600'}
    return PlainTextResponse(bot_shield.robots_txt(), headers=hour)


@branding_router.get('/favicon.ico')
async def favicon_ico():
    """The current tab icon (mascot picture or logo). Browsers request /favicon.ico on their own and
    cache it hard, so answering with the real logo keeps the tab in step with the app."""
    icon = _tab_icon()
    if not icon.exists():
        return JSONResponse({'error': 'no favicon'}, status_code=404)
    headers = {'Cache-Control': 'public, max-age=300'}
    return FileResponse(str(icon), media_type=_image_type(icon), headers=headers)


# Avatars of assistants and teams (avatar_upload.py). An upload only answers with the picture's
# name; POST /agents or PATCH /teams/{id} (avatar_image) attaches it.
_AVATAR_REFUSALS = {
    'avatar_too_big': ('Ảnh quá lớn (tối đa 2MB).', 'Image too large (max 2MB).'),
    'avatar_empty': ('File rỗng.', 'The file is empty.'),
}
_AVATAR_WRONG_TYPE = ('Chỉ nhận ảnh PNG, JPG, WEBP hoặc GIF.',
                      'Only PNG, JPG, WEBP or GIF images are accepted.')
# Avatar names are content hashes (a new picture gets a new name), so browsers may keep them.
_AVATAR_HEADERS = {'Cache-Control': 'private, max-age=31536000, immutable',
                   'X-Content-Type-Options': 'nosniff'}


@branding_router.post('/avatars/upload')
async def avatar_upload_post(file: UploadFile = File(...), full: UploadFile | None = File(None)):
    content = await file.read(avatar_upload.MAX_BYTES + 1)
    try:
        stored = await asyncio.to_thread(avatar_upload.luu, content)
    except ValueError as exc:
        code = str(exc)
        reason = localefmt.chu(*_AVATAR_REFUSALS.get(code, _AVATAR_WRONG_TYPE))
        return JSONResponse({'ok': False, 'code': code, 'error': reason}, status_code=400)
    has_full = False
    if full is not None:
        # The uncropped picture for the zoom view (agent-avatar.js). Optional: it never fails
        # the upload.
        original = await full.read(avatar_upload.FULL_MAX_BYTES + 1)
        has_full = await asyncio.to_thread(avatar_upload.save_full, stored, original)
    return {'ok': True, 'image': stored, 'url': f'/avatars/{stored}', 'full': has_full}


def _avatar_reply(found):
    if found is None:
        return JSONResponse({'error': 'not found'}, status_code=404)
    return FileResponse(str(found), headers=dict(_AVATAR_HEADERS))


@branding_router.get('/avatars/full/{name}')
async def avatar_full_get(name: str):
    """The large copy for the zoom view; 404 for avatars uploaded before large copies were kept."""
    return _avatar_reply(avatar_upload.full_path(name))


@branding_router.get('/avatars/{name}')
async def avatar_get(name: str):
    return _avatar_reply(avatar_upload.duong_dan(name))


def _drop_custom_logos():
    """Delete every stored logo.* whatever its extension; a file that refuses to go stays."""
    for old in cfgmod.BRANDING_DIR.glob('logo.*'):
        with contextlib.suppress(Exception):
            old.unlink()


def _bump_logo_version(suffix: str) -> int:
    """Save the logo's extension and raise logo_v so every client reloads it. Returns logo_v."""
    settings = cfgmod.read_settings()
    branding = settings.setdefault('branding', {})
    branding['logo_ext'] = suffix
    branding['logo_v'] = int(branding.get('logo_v', 0) or 0) + 1
    cfgmod.write_settings(settings)
    return branding['logo_v']


@branding_router.post('/branding/logo')
async def branding_logo_set(file: UploadFile = File(...)):
    suffix = os.path.splitext(file.filename or '')[1].lower()
    if suffix == '.jpe':
        suffix = '.jpg'
    if suffix not in _LOGO_EXTS:
        return _refuse('Chỉ nhận ảnh PNG / JPG / WEBP / GIF',
                       'Only PNG / JPG / WEBP / GIF images are accepted')
    content = await file.read()
    if not content:
        return _refuse('File rỗng', 'File is empty')
    if len(content) > _LOGO_LIMIT:
        return _refuse('Ảnh quá lớn (tối đa 5MB)', 'Image too large (max 5MB)')
    try:
        cfgmod.BRANDING_DIR.mkdir(parents=True, exist_ok=True)
        _drop_custom_logos()
        (cfgmod.BRANDING_DIR / f'logo{suffix}').write_bytes(content)
    except Exception as exc:
        return _refuse(f'Lưu ảnh thất bại: {exc}', f'Failed to save image: {exc}', 500)
    return {'ok': True, 'logo_v': _bump_logo_version(suffix)}


@branding_router.post('/branding/logo/reset')
async def branding_logo_reset():
    with contextlib.suppress(Exception):
        if cfgmod.BRANDING_DIR.exists():
            _drop_custom_logos()
    _bump_logo_version('')
    return {'ok': True}


def register(app, deps: ChangelogDeps) -> None:
    """Mount everything in the old route order, and start the push ticks with the server."""
    _wiring.deps = deps
    app.include_router(router)
    _add_push_routes(app)
    app.on_event('startup')(_push_policy_loop_start)
    app.include_router(branding_router)
