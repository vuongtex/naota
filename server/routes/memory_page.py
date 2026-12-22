"""The memory side of a brain: what Naota has learnt, the shared profile, and the Learn button.

The rules about memories (listing, editing, forgetting, the learning switch, the profile text)
live in memory_control.py; these routes only read the request, pick the brain and shape the
answer. POST /reflect runs one learning pass on demand through learn.py.

Routes: /memory/items, /memory/edit, /memory/forget, /memory/learning, /profile (GET and POST),
/memory/stats and /reflect.
"""

import pathlib
from collections.abc import Callable
from typing import Any, NamedTuple

from fastapi import APIRouter, Body, Form, Query
from fastapi.responses import JSONResponse

import brain_label      # the name a brain is shown under, whatever its folder is called
import claude_cli       # whether the `claude` binary is there, and what to say when it is not
import git_brain        # every brain gets a git repo before learning, so a pass can be undone
import localefmt        # Vietnamese or English, per device
import memory_control   # the memory files themselves
import store_guard      # StoreLocked: a list held by another program is not saved over

router = APIRouter()


class MemoryPageDeps(NamedTuple):
    """Brain folders and the learning feature, looked up in main.py at call time.

    `learn_feature` is built further down in main.py than these routes, and tests replace
    `find_claude_cli` and `_brain_root` on main, so none of them is captured early."""

    brain_memory_dir: Callable[[str], pathlib.Path]
    brain_root: Callable[[str], pathlib.Path]
    find_claude_cli: Callable[[], str | None]
    learn_feature: Callable[[], Any]


_deps: MemoryPageDeps | None = None


def _memory_folder(payload) -> pathlib.Path:
    """The memory folder of the brain a JSON body names; the default brain when it names none."""
    brain = (payload or {}).get('brain') or 'brain'
    return _deps.brain_memory_dir(str(brain))


def _refusal(vi: str, en: str, status: int) -> JSONResponse:
    return JSONResponse({'ok': False, 'error': localefmt.chu(vi, en)}, status_code=status)


def _missing_memory() -> JSONResponse:
    return _refusal('Không có ghi nhớ này', 'No such memory', 404)


def _text(body: dict, key: str) -> str:
    return str(body.get(key) or '')


@router.get('/memory/items')
def memory_items(brain: str = Query('brain')):
    """This brain's memories with type, origin, source and dates (spec 13)."""
    folder = _deps.brain_memory_dir(brain)
    listing = memory_control.list_memories(folder)
    learning = memory_control.learning_enabled(folder)
    forgotten = len(memory_control.forgotten(folder))
    shown_name = brain_label.display(_deps.brain_root(brain))
    return {'items': listing, 'learning': learning, 'forgotten': forgotten, 'brain': shown_name}


def _change_memory(change: Callable[[], dict], bad_input: tuple):
    """Run one change to a memory and answer the page.

    memory_control raises FileNotFoundError for a slug that is not there (404) and ValueError for
    input it will not take (400, worded by `bad_input`, a (Vietnamese, English) pair)."""
    try:
        changed = change()
    except (FileNotFoundError, ValueError) as problem:
        if isinstance(problem, FileNotFoundError):
            return _missing_memory()
        return _refusal(*bad_input, 400)
    except store_guard.StoreLocked as held:
        return JSONResponse({'ok': False, 'error': str(held)}, status_code=503)
    return {'ok': True, **changed}


@router.post('/memory/edit')
def memory_edit(payload: dict = Body(None)):
    body = payload or {}

    def edit():
        folder = _memory_folder(body)
        new_type = _text(body, 'type') or None
        return memory_control.edit_memory(folder, _text(body, 'slug'), _text(body, 'body'), new_type)

    return _change_memory(edit, ('Nội dung không hợp lệ', 'Invalid content'))


@router.post('/memory/forget')
def memory_forget(payload: dict = Body(None)):
    """Forget one memory: its file and index line are removed and a fingerprint is kept so it is not learnt again.
    Chats stay as they are."""
    body = payload or {}

    def forget():
        return memory_control.forget_memory(_memory_folder(body), _text(body, 'slug'))

    return _change_memory(forget, ('Tên ghi nhớ không hợp lệ', 'Invalid memory name'))


@router.post('/memory/learning')
def memory_learning(payload: dict = Body(None)):
    """Turn the saving of NEW memories on or off for one brain; existing memories stay in use either way."""
    switch_on = bool((payload or {}).get('enabled'))
    now_learning = memory_control.set_learning(_memory_folder(payload), switch_on)
    return {'ok': True, 'learning': now_learning}


@router.get('/profile')
def profile_get():
    """The profile every brain shares (spec 10.2). Only the person writes it; nothing is guessed."""
    return {'text': memory_control.read_profile(), 'max': memory_control.PROFILE_MAX}


@router.post('/profile')
def profile_set(payload: dict = Body(None)):
    saved = memory_control.write_profile(_text(payload or {}, 'text'))
    return {'ok': True, 'text': saved}


def _fact_count(brain: str) -> int:
    """Learnt memories (memory/facts/*.md) in the brain; 0 when the folder cannot be read."""
    try:
        facts_dir = _deps.brain_memory_dir(brain) / 'facts'
        return sum(1 for _ in facts_dir.glob('*.md'))
    except Exception:  # noqa: BLE001 - an unreadable brain simply has no facts to count
        return 0


@router.get('/memory/stats')
def memory_stats(brain: str = Query('brain')):
    """Number of learnt memories in the selected brain."""
    return {'facts': _fact_count(brain)}


# A pass started by hand writes memories and wiki notes but never new skills.
_REFLECT_CAPS = {'memory': True, 'wiki': True, 'skill': False}


@router.post('/reflect')
async def reflect(brain: str = Form('brain')):
    """The manual "Learn from conversations" button: memories and Wiki notes drawn from recent chats.

    It goes through learn.py rather than a Claude run with full rights: an isolated READ-ONLY fork (no MCP, no
    Bash or web) writes a manifest that trusted Python then applies. The brain gets a git repo first, so the result
    can be undone, and secrets are scanned before the commit. The click is the owner's own decision, so it writes
    even in dry-run mode (force_write); memory and wiki are on, skills stay off."""
    if not _deps.find_claude_cli():
        return {'ok': False, 'error': claude_cli.cau_thieu_cli('claude', 'Claude')}
    repo = git_brain.ensure_git_repo(_deps.brain_root(brain))
    outcome = await _deps.learn_feature().run_once(
        brain, reason='reflect', force_write=True, caps_override=dict(_REFLECT_CAPS)
    )
    facts = _fact_count(brain)
    if not outcome.get('ok'):
        error = outcome.get('error', localefmt.chu('reflect lỗi', 'reflect failed'))
        return {'ok': False, 'error': error, 'git': repo}
    return {
        'ok': True,
        'summary': outcome.get('summary', ''),
        'facts': facts,
        'status': outcome.get('status', ''),
        'report': outcome.get('report', {}),
        'git': repo,
    }


def register(app, deps: MemoryPageDeps) -> None:
    """Keep what main.py lends and mount the memory, profile and reflect routes."""
    global _deps
    _deps = deps
    app.include_router(router)
