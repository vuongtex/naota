"""Brain backup: every brain folder kept in step with one GitHub repo, both ways.

A laptop and a VPS can point at the same repo and meet there. The owner drives it from the
Self-learning page (console.js renderLearn). The access token lives in settings.json, a file
git never sees, under the `backup` block together with the schedule and the last result.

Routes, in the order main.py used to add them:
    GET  /backup/status          what the page shows
    POST /backup/config          save the form
    POST /backup/test            can the token reach the repo?
    POST /backup/now             sync right away
    GET  /backup/github/repos    private repos of the connected GitHub account
    POST /backup/github/link     use one of them
    POST /backup/github/create   make a new private repo and use it
    POST /backup/github/unlink   forget the chosen repo
"""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from fastapi import APIRouter, Form, Query
from fastapi.responses import JSONResponse

import backup_alert    # rings the bell when syncs keep failing
import backup_github   # the GitHub account, its repos and the token a sync should use
import config
import git_brain       # the git work itself: mirror, pull, merge, push
import localefmt       # Vietnamese or English, per device

router = APIRouter()

# Form switches arrive as text; any of these means "on".
_SWITCH_ON = ('1', 'true', 'True', 'on')

# The sync result may carry long git errors and conflict lists; settings.json keeps a short copy.
_STATUS_ERROR_CHARS = 150
_REPORT_ERROR_CHARS = 200
_REPORT_CONFLICTS = 20


class BackupDeps(NamedTuple):
    """What main.py lends this module. Both are read at call time: tests swap main.BRAINS_DIR."""

    brains_dir: Callable[[], str]
    # The default brain is never deleted by a sync, even when the repo lacks it.
    default_brain_folder: Callable[[], Path]


_deps: BackupDeps | None = None


def _sync_summary(outcome) -> str:
    """The one-line status the Self-learning page shows after a sync."""
    say = localefmt.chu
    if not outcome.get('ok'):
        reason = outcome.get('error') or say('lỗi', 'error')
        return '✗ ' + reason[:_STATUS_ERROR_CHARS]
    received, removed = outcome.get('applied'), outcome.get('deleted')
    clashes = len(outcome.get('conflicts') or [])
    notes = []
    if received:
        notes.append(say(f'nhận {received} file', f'received {received} files'))
    if removed:
        notes.append(say(f'xoá {removed}', f'removed {removed}'))
    if clashes:
        notes.append(say(f'{clashes} xung đột (giữ cả 2 bản)', f'{clashes} conflicts (both kept)'))
    if outcome.get('restored'):
        notes.append(say('khôi phục từ backup', 'restored from the backup'))
    stamp = localefmt.now().strftime('%H:%M %d/%m')
    detail = (' · ' + ', '.join(notes)) if notes else ''
    return say('✓ Đồng bộ 2 chiều ', '✓ Two-way sync ') + stamp + detail


def _short_report(outcome: dict) -> dict:
    """The part of a sync outcome worth keeping in settings for the page to show later."""
    return {
        'ts': time.time(),
        'ok': bool(outcome.get('ok')),
        'pushed': bool(outcome.get('pushed')),
        'applied': outcome.get('applied', 0),
        'deleted': outcome.get('deleted', 0),
        'conflicts': (outcome.get('conflicts') or [])[:_REPORT_CONFLICTS],
        'restored': bool(outcome.get('restored')),
        'error': (outcome.get('error') or '')[:_REPORT_ERROR_CHARS],
    }


def _no_repo_yet() -> dict:
    hint = localefmt.chu(
        'Chưa chọn repository để đồng bộ. Kết nối GitHub rồi chọn một repository riêng tư.',
        'No repository to sync with yet. Connect GitHub, then pick a private repository.',
    )
    return {'ok': False, 'error': hint}


def _do_backup(brain: str = '') -> dict:
    """Run one two-way sync of every brain with the chosen repo, then note how it went.

    The sync always covers the whole brains folder; `brain` is accepted only because older
    callers still pass one. The result is written to backup.last_backup, last_status and
    last_report in settings.json."""
    plan = config.read_settings().get('backup', {}) or {}
    token = backup_github.effective_token(plan)
    repo_url = plan.get('repo_url')
    if not (repo_url and token):
        return _no_repo_yet()
    state_dir = config.STATE_DIR
    outcome = git_brain.sync_brains(
        _deps.brains_dir(),
        # A mirror of its own, so no brain ever ends up nested inside another git repo.
        str(state_dir / 'brains-backup'),
        plan['repo_url'],
        token,
        plan.get('branch') or 'main',
        trash_dir=str(state_dir / 'brain-trash'),
        protected_names={_deps.default_brain_folder().name},
        sync_images=bool(plan.get('sync_images')),
    )
    # A sync can take minutes. Settings are read afresh here so that anything the owner saved
    # meanwhile survives this write.
    fresh = config.read_settings()
    record = fresh.setdefault('backup', {})
    record['last_backup'] = time.time()
    record['last_status'] = _sync_summary(outcome)
    record['last_report'] = _short_report(outcome)
    # After repeated failures the bell rings once a day. A status line alone once hid a broken
    # backup for weeks, because nobody opened the page.
    backup_alert.record(record, outcome)
    config.write_settings(fresh)
    return outcome


def _brain_folder_count() -> int:
    """Brains a sync would carry, for the "backup N brains" line; 0 when the folder is unreadable."""
    try:
        entries = Path(_deps.brains_dir()).iterdir()
        return sum(1 for entry in entries if entry.is_dir() and not entry.name.startswith('.'))
    except Exception:  # noqa: BLE001 - a missing or locked folder just reads as zero
        return 0


@router.get('/backup/status')
def backup_status(brain: str = Query('brain')):
    plan = config.read_settings().get('backup', {}) or {}
    folder_count = _brain_folder_count()
    return {
        'enabled': bool(plan.get('enabled')),
        'repo_url': plan.get('repo_url', ''),
        'branch': plan.get('branch', 'main'),
        'interval_hours': plan.get('interval_hours', 6),
        'sync_images': bool(plan.get('sync_images')),
        'token_set': bool(plan.get('token')),
        # Where the token comes from: "github" when signed in on the Connections page, "token"
        # when pasted on this page, "" when there is none.
        'use_github': bool(plan.get('use_github')),
        'token_source': backup_github.token_source(plan),
        'ready': backup_github.ready(plan),
        'last_backup': plan.get('last_backup', 0.0),
        'last_status': plan.get('last_status', ''),
        'last_report': plan.get('last_report') or {},
        'has_git': git_brain.has_git(),
        'brains_dir': _deps.brains_dir(),
        'brains_count': folder_count,
    }


def _whole_hours(typed):
    """The sync interval typed in the form, at least one hour; None when absent or not a number."""
    hours = None
    if typed is not None:
        try:
            hours = max(1, int(typed))
        except ValueError:
            pass  # not a number: the saved interval stays
    return hours


@router.post('/backup/config')
async def backup_config(
    repo_url: str = Form(None), token: str = Form(None),
    branch: str = Form(None), enabled: str = Form(None),
    interval_hours: str = Form(None), sync_images: str = Form(None),
):
    stored = config.read_settings()
    plan = stored.setdefault('backup', {})
    if repo_url is not None:
        plan['repo_url'] = repo_url.strip()
    if token:
        # The page only ever shows the token masked, so an empty field means "unchanged". A token
        # pasted by hand is a deliberate choice and wins over the GitHub connection.
        plan.update(token=token.strip(), use_github=False)
    if branch:
        plan['branch'] = branch.strip() or 'main'
    for name, value in (('enabled', enabled), ('sync_images', sync_images)):
        if value is not None:
            plan[name] = value in _SWITCH_ON
    hours = _whole_hours(interval_hours)
    if hours is not None:
        plan['interval_hours'] = hours
    config.write_settings(stored)
    return {'ok': True}


@router.post('/backup/test')
async def backup_test():
    """Check that the token can reach the repo (git ls-remote) before automatic sync is switched on."""
    plan = config.read_settings().get('backup', {}) or {}
    url = plan.get('repo_url', '')
    return await asyncio.to_thread(git_brain.remote_reachable, url, backup_github.effective_token(plan))


@router.post('/backup/now')
async def backup_now(brain: str = Form('brain')):
    return await asyncio.to_thread(_do_backup, brain)


async def _github_step(step, *args):
    """Run one backup_github call off the event loop and shape its answer for the page.

    BackupLinkError messages are already in the owner's language, so they go out as they are."""
    try:
        answer = await asyncio.to_thread(step, *args)
    except backup_github.BackupLinkError as refusal:
        return JSONResponse({'ok': False, 'error': str(refusal)}, status_code=400)
    if isinstance(answer, list):
        return {'ok': True, 'items': answer}
    return {'ok': True, **answer}


@router.get('/backup/github/repos')
async def backup_github_repos():
    """The connected account's private repos, offered by the one-tap backup picker."""
    return await _github_step(backup_github.repos)


@router.post('/backup/github/link')
async def backup_github_link(full_name: str = Form('')):
    return await _github_step(backup_github.link, full_name)


@router.post('/backup/github/create')
async def backup_github_create(name: str = Form('')):
    return await _github_step(backup_github.create, name)


@router.post('/backup/github/unlink')
async def backup_github_unlink():
    return await _github_step(backup_github.unlink)


def register(app, deps: BackupDeps) -> None:
    """Keep what main.py lends and mount the /backup/* routes on the app."""
    global _deps
    _deps = deps
    app.include_router(router)
