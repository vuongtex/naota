"""Routes added at the end of the route table, and the boot and shutdown hooks next to them.

1. The "/" commands of the web chat box: /compact, rewind, /status, /memory, /plan and /goal. The
   logic shared with Telegram lives in lenh_he_thong.py; these handlers only adapt it to HTTP.
2. The group-chat reply judge of a dedicated bot (state, thumbs, forgetting), the voice brain
   model list, renaming a share link and the "Try bot" button.
3. Startup hooks (credential guard, broken-secret report, orphan voice cards, MCP hub warm-up)
   and the shutdown hook that stops workers and closes MCP sessions.

They all sit after the last route of main.py on purpose: tests/python/route_table.json records
the order routes are added in, and a route inserted mid-file would renumber everything after it.

main.py hands its helpers over as `WebChatCommandsDeps`, every one a callable used at call time, so
a name a test swaps on main is the one that runs here.
"""

import asyncio
import contextlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Body, Form, Query
from fastapi.responses import JSONResponse

import brain_label
import chatbot_reply_policy
import chatbot_runtime
import chatbot_store
import claude_cli
import config as cfgmod
import learned_mirror
import lenh_he_thong
import limit_resume
import localefmt
import mcp_client
import mcp_hub
import mcp_store
import owner_channels
import share_render
import share_store
import turn_ledger
import voice_brain
import zalo_personal_channel

router = APIRouter()


class WebChatCommandsDeps(NamedTuple):
    """main.py's functions and values, each behind a callable resolved when it is used. The last
    two are modules main.py imported; reading them through main keeps a swapped `main.<module>`
    in effect, as when this code lived there."""

    get_store: Callable[[], Any]
    chat_runtime: Callable[[], Any]
    context_runtime: Callable[[], Any]
    evidence_store: Callable[[], Any]
    tasks_feature: Callable[[], Any]
    chat_provider_for_session: Callable[..., tuple]
    api_stream: Callable[..., Any]
    provider_def: Callable[..., Any]
    brain_root: Callable[..., Any]
    app_version: Callable[[], str]
    setup_error: Callable[..., Any]
    voice_brain_models: Callable[..., list]
    share_name: Callable[..., Any]
    hub_enabled: Callable[[], bool]
    stop_improvement_candidates: Callable[[], Any]
    stop_improvement_trials: Callable[[], Any]
    reply_policy_store: Callable[[], Any]
    terminal: Callable[[], Any]


_wired: list = []


def _deps() -> WebChatCommandsDeps:
    return _wired[-1]


def _error(vi: str, en: str, status: int, **extra) -> JSONResponse:
    return JSONResponse({'error': localefmt.chu(vi, en), **extra}, status_code=status)


def _log(text: str) -> None:
    print(text, file=sys.stderr)


# ---- /compact and rewind ----------------------------------------------------------------------

def _session_refusal(chats, session_id: str):
    """404 when the chat does not exist, 409 while it is still answering, None otherwise."""
    known = chats.get_session(session_id)
    if not known:
        return _error('phiên không tồn tại', 'session does not exist', 404)
    if _deps().chat_runtime().get_job(session_id):
        return _error('phiên đang trả lời', 'session is still answering', 409, ly_do='dang_chay')
    return None


def _session_engine(session):
    """(provider, kind, key, model) the next turn of `session` would use."""
    models = cfgmod.read_settings().get('model', {})
    return _deps().chat_provider_for_session(models, session)


@router.post('/sessions/{session_id}/compact')
async def sessions_compact(session_id: str):
    chats = _deps().get_store()
    blocked = _session_refusal(chats, session_id)
    if blocked:
        return blocked
    provider, kind, api_key, api_model = _session_engine(chats.get_session(session_id))
    result = await lenh_he_thong.nen_phien(chats, session_id, kind=kind, prov=provider, api_key=api_key,
                                           model=api_model, api_stream=_deps().api_stream)
    result.update(provider=provider, model=api_model or '')
    return result


# Attachment lines ("📎 name") the dashboard appends under a typed question.
_TRAILING_FILES = re.compile(r'(?:\s*\n\U0001F4CE [^\n]*)+\s*$')


def _squash(value) -> str:
    return ' '.join(str(value or '').split())


def find_rewind_anchor(messages, text: str, nth: int = 0):
    """The stored question a Rewind button points at, or None.

    Walking back from the newest message, it is the (nth+1)-th user message whose typed text equals
    `text` once whitespace is folded. The stored content may start with the dashboard's context
    blocks (`share_render.chu_nguoi_go` takes them off, as the bubble's chuNguoiGo does) and end with
    attachment lines, so both go first. Only an exact match counts, because the dashboard numbers
    `nth` by equality: "ok" must never land on "ok làm đi"."""
    wanted = _squash(text)
    if not wanted:
        return None
    skip = nth
    for message in reversed(messages):
        if message.get('role') != 'user':
            continue
        typed = share_render.chu_nguoi_go(message.get('content') or '')
        if _squash(_TRAILING_FILES.sub('', typed)) == wanted:
            if skip <= 0:
                return message
            skip -= 1
    return None


def _visible_turns(chats, session_id: str) -> int:
    return sum(1 for row in chats.get_messages(session_id)
               if row.get('role') in ('user', 'assistant') and (row.get('content') or '').strip())


@router.post('/sessions/{session_id}/rewind')
async def sessions_rewind(session_id: str, text: str = Form(...), nth: int = Form(0)):
    chats = _deps().get_store()
    blocked = _session_refusal(chats, session_id)
    if blocked:
        return blocked
    anchor = find_rewind_anchor(chats.get_messages(session_id), text, max(0, int(nth or 0)))
    if not anchor:
        return _error('không tìm thấy câu này trong hội thoại đã lưu',
                      'this message is not in the saved conversation', 404, ly_do='khong_thay')
    deleted = chats.rewind_from(session_id, int(anchor['id']))
    # A summary that covers turns which are gone now has to go too.
    summarised = int((chats.get_session(session_id) or {}).get('compact_count') or 0)
    if summarised > _visible_turns(chats, session_id):
        chats.set_compact(session_id, '', 0)
    # Native engine threads still hold the removed turns: drop them as /compact does.
    threads = chats.clear_native_threads(session_id)
    chats.mark_thread_rotated(session_id)
    chats.set_last_input_tokens(session_id, 0)
    # Otherwise a queued quota rerun would answer the question that was just taken out.
    limit_resume.REGISTRY.cancel(session_id)
    return {'ok': True, 'deleted': deleted, 'remaining': chats.count_messages(session_id), 'threads': threads}


# ---- /status, /memory, /plan and /goal --------------------------------------------------------

@router.get('/slash/status')
async def slash_status(session_id: str = Query(''), brain: str = Query('brain')):
    deps = _deps()
    session = (deps.get_store().get_session(session_id) if session_id else None) or {}
    provider, kind, _key, model = _session_engine(session)
    card = deps.provider_def(provider) or {}

    def number(field: str) -> int:
        return int(session.get(field) or 0)

    return {
        'provider': provider,
        'provider_label': card.get('label') or provider,
        'kind': kind,
        'model': model or '',
        'pinned': bool(session.get('pinned_provider')),
        'brain': brain_label.display(deps.brain_root(brain)),
        'session_id': session_id or '',
        'msg_count': number('msg_count'),
        'last_input_tokens': number('last_input_tokens'),
        'compact_count': number('compact_count'),
        'running': bool(session_id and deps.chat_runtime().get_job(session_id)),
        'version': deps.app_version(),
    }


def read_memory_index(brain: str, limit: int = 20000) -> dict:
    """The brain's `memory/MEMORY.md` (cut at `limit` characters) and how many facts it has.

    The folder name is lowercase on purpose: on Linux `Memory/` would be another folder, one Naota
    never reads."""
    root = Path(_deps().brain_root(brain))
    folder = root / 'memory'
    index = folder / 'MEMORY.md'
    text = ''
    with contextlib.suppress(OSError):
        if index.is_file():
            text = index.read_text(encoding='utf-8', errors='replace')
    try:
        facts = sum(1 for _ in (folder / 'facts').glob('*.md'))
    except OSError:
        facts = 0
    return {'text': text[:limit], 'cat_bot': len(text) > limit, 'facts': facts,
            'path': 'memory/MEMORY.md', 'brain': brain_label.display(root)}


@router.get('/slash/memory')
async def slash_memory(brain: str = Query('brain')):
    return await asyncio.to_thread(read_memory_index, brain)


def _typed_while_running(raw: str) -> list:
    """`them` is a JSON list of what the owner typed while the goal ran; anything else gives []."""
    items = None
    if (raw or '').strip():
        with contextlib.suppress(ValueError):
            items = json.loads(raw)
    return [str(item) for item in items] if isinstance(items, list) else []


def _clamp(value, low: int, high: int) -> int:
    return min(max(int(value), low), high)


@router.post('/slash/block')
async def slash_block(kind: str = Form(...), dk: str = Form(''), vong: int = Form(1),
                      max_rounds: int = Form(lenh_he_thong.GOAL_MAX_ROUNDS, alias='toi_da'),
                      left: str = Form(''), typed: str = Form('', alias='them')):
    if kind == 'plan':
        return {'block': lenh_he_thong.khoi_ke_hoach()}
    if kind != 'goal':
        return _error('kind phải là plan hoặc goal', 'kind must be plan or goal', 400)
    if not (dk or '').strip():
        return _error('thiếu điều kiện của mục tiêu', 'missing the goal condition', 400)
    rounds = _clamp(max_rounds, 1, 20)
    current = _clamp(vong, 1, rounds)
    return {'block': lenh_he_thong.khoi_muc_tieu(dk, current, rounds, left, _typed_while_running(typed))}


# ---- The group-chat reply judge of a bot ------------------------------------------------------

_CASE_COLUMNS = ('id', 'chat_id', 'ts', 'text', 'correct_verdict', 'reason', 'source', 'weight')
_STAT_KEYS = ('decisions', 'silent', 'labeled', 'cases', 'cases_bootstrap', 'lessons')


def _bot_or_404(bot_id: str):
    """(bot, None) when the bot exists, else (None, a 404 response)."""
    record = chatbot_store.get_bot(bot_id)
    if record:
        return record, None
    return None, JSONResponse({'ok': False, 'error': chatbot_store.LOI_KHONG_CO_BOT}, status_code=404)


def _judge_db():
    return _deps().reply_policy_store()


def _judge_db_exists() -> bool:
    reply_policy_store = _judge_db()
    return reply_policy_store.db_path().exists()


@router.get('/chatbots/{bot_id}/reply-policy')
async def reply_policy_state(bot_id: str, limit: int = Query(100), only_silent: bool = Query(False),
                             chat_id: str = Query('')):
    bot, missing = _bot_or_404(bot_id)
    if missing:
        return missing
    config = chatbot_reply_policy.normalize_config(bot.get('reply_policy'))
    if not _judge_db_exists():
        # Reading must not create (write) the store for a bot that never used the judge.
        return {'ok': True, 'config': config, 'stats': dict.fromkeys(_STAT_KEYS, 0), 'decisions': [],
                'cases': [], 'lessons': [], 'offsets': [], 'role_profile': ''}
    db = _judge_db()
    decisions = db.recent_decisions(bot_id, limit=limit, chat_id=chat_id, only_silent=only_silent)
    cases = [{column: row[column] for column in _CASE_COLUMNS} for row in db.list_cases(bot_id, limit=100)]
    return {
        'ok': True,
        'config': config,
        'stats': db.stats(bot_id),
        'decisions': decisions,
        'cases': cases,
        'lessons': db.list_lessons(bot_id),
        'offsets': db.list_offsets(bot_id),
        'role_profile': (db.get_role_profile(bot_id) or {}).get('generated_text', ''),
    }


@router.post('/chatbots/{bot_id}/reply-policy/label')
async def reply_policy_label(bot_id: str, decision_id: int = Form(...), thumb: str = Form(...)):
    bot, missing = _bot_or_404(bot_id)
    if missing:
        return missing
    label = chatbot_reply_policy.owner_label(
        _judge_db(), chatbot_runtime._rp_profile(bot, with_role=False), decision_id, thumb)
    if not label:
        return _deps().setup_error(localefmt.chu(
            'Không gắn được nhãn (quyết định không thuộc bot này, hoặc nút lạ)',
            'Could not apply the label (the decision does not belong to this bot, or the button is unknown)',
        ))
    return {'ok': True, 'label': label}


@router.post('/chatbots/{bot_id}/reply-policy/cases/{case_id}/delete')
async def reply_policy_case_delete(bot_id: str, case_id: int):
    _bot, missing = _bot_or_404(bot_id)
    if missing:
        return missing
    gone = _judge_db().delete_case(bot_id, case_id) if _judge_db_exists() else False
    return {'ok': True, 'deleted': gone}


@router.post('/chatbots/{bot_id}/reply-policy/forget')
async def reply_policy_forget(bot_id: str, chat_id: str = Form('')):
    _bot, missing = _bot_or_404(bot_id)
    if missing:
        return missing
    if not _judge_db_exists():
        return {'ok': True, 'cases': 0, 'lessons': 0}
    removed = _judge_db().forget(bot_id, chat_id)
    try:
        # The forgotten text leaves the brain folder now, not at the next mirror pass.
        await asyncio.to_thread(learned_mirror.sync_bot, bot_id, True)
    except Exception as exc:  # noqa: BLE001
        _log(f'[learned mirror] forget {bot_id}: {type(exc).__name__}: {exc}')
    return {'ok': True, **removed}


# ---- Voice brain models, share links, trying a bot -------------------------------------------

@router.get('/voice/brain-models')
async def voice_brain_models_route(provider: str = ''):
    wanted = str(provider or '').strip().lower()
    card = voice_brain.BRAIN_PROVIDERS.get(wanted)
    if not wanted or not card:
        return {'ok': False, 'error': 'unknown provider'}
    conf = cfgmod.read_settings()
    models = await asyncio.to_thread(_deps().voice_brain_models, wanted, conf)
    return {'ok': True, 'provider': wanted, 'models': models, 'default_model': card['default_model'],
            'current': voice_brain.brain_model_for(conf.get('voice', {}) or {}, wanted)}


@router.post('/share/rename')
async def share_rename(body: dict = Body(...)):
    token = body.get('token') or ''
    new_address = 'slug' in body
    if new_address:
        # The address goes first, so a taken address changes nothing at all.
        try:
            if share_store.set_slug(token, body.get('slug') or '') is None:
                token = ''
        except ValueError as taken:
            return {'ok': False, 'error': str(taken), 'field': 'slug'}
    renaming = 'nhan' in body or not new_address
    link = share_store.rename(token, body.get('nhan') or '') if renaming else share_store.get(token)
    if not link:
        return {'ok': False, 'error': localefmt.chu('Link không tồn tại hoặc đã bị thu hồi.',
                                                    'The link does not exist or has been revoked.')}
    return {'ok': True, 'token': link['token'], 'nhan': link.get('nhan') or '', 'slug': link.get('slug') or '',
            'url': share_store.public_path(link), 'ten': await asyncio.to_thread(_deps().share_name, link)}


def _truthy(value) -> bool:
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


@router.post('/chatbots/{bot_id}/try')
async def chatbot_try(bot_id: str, text: str = Form(''), chat_type: str = Form('private'),
                      mentioned: str = Form(''), user_name: str = Form('')):
    result = await chatbot_runtime.try_message(bot_id, text, chat_type=chat_type,
                                               mentioned=_truthy(mentioned), user_name=user_name)
    if result.get('code') == 'no_bot':
        return JSONResponse(result, status_code=404)
    return result


# ---- Boot hooks -------------------------------------------------------------------------------

async def guard_claude_credentials():
    """Every five minutes, look after ~/.claude/.credentials.json: write a copy of a healthy file,
    put it back (loudly) when the file is broken or missing. This is the fix for Claude Code
    "signing out at random" after the watchdog killed `claude` in the middle of a write. Codex
    does not need it: Naota holds the ChatGPT token itself."""
    async def forever():
        while True:
            with contextlib.suppress(Exception):
                await asyncio.to_thread(claude_cli.giu_credentials)
            await asyncio.sleep(5 * 60)

    asyncio.create_task(forever())


async def report_broken_secrets():
    """At boot, print a loud block listing encrypted secrets that no longer decrypt (the
    .secret_key was lost or replaced). Before, one vague log line hid that 2FA was failing open."""
    with contextlib.suppress(Exception):
        broken = cfgmod.secret_paths_hong()
        if broken:
            rule = '=' * 68
            _log('\n'.join([
                rule,
                f'[secrets] {len(broken)} secret MÃ HOÁ KHÔNG GIẢI MÃ ĐƯỢC '
                f'(file .secret_key trong {cfgmod.STATE_DIR} bị mất/đổi?):',
                *(f'  - {path}' for path in broken),
                'Các giá trị này cần nhập lại (2FA: đăng nhập bằng mã khôi phục rồi bật lại).',
                rule,
            ]))


def _block_stale_voice_cards() -> int:
    """Mark voice background Task cards still "running" as blocked; returns how many."""
    board = None
    with contextlib.suppress(Exception):  # the task board is not wired yet
        board = _deps().tasks_feature().store
    if board is None:
        return 0
    blocked = 0
    for root in board.board_roots() or []:
        voice_running = [card for card in board.list_tasks(root, limit=500)
                         if (str(card.get('created_by')), str(card.get('status'))) == ('voice', 'running')]
        for card in voice_running:
            with contextlib.suppress(Exception):
                board.block(str(card['id']), '', 'voice_bg', 'server khởi động lại nên việc nền không còn chạy')
                blocked += 1
    return blocked


async def release_orphan_voice_cards():
    """Voice background work runs as an asyncio task inside this process, with no worker to pick
    it up again. After a restart its Task card would say "running" forever, so it is blocked with
    the real reason and the owner can hand the job out again."""
    try:
        count = await asyncio.to_thread(_block_stale_voice_cards)
    except Exception as failure:
        _log(f'[voice bg] dọn thẻ mồ côi lỗi: {type(failure).__name__}: {failure}')
        return
    if count:
        _log(f'[voice bg] dọn {count} thẻ Việc mồ côi sau khi khởi động lại')


async def _tidy_after_restart() -> None:
    """Housekeeping that has to be done before the first chat turn after a restart."""
    deps = _deps()
    # Evidence that outlived its turn: the store's own cleanup does the write, off the loop.
    await asyncio.to_thread(deps.evidence_store().cleanup)
    # Stored tool results have their own expiry; sweep those that ran out while the server was
    # down (while running, the store sweeps itself on every write).
    from tool_result_store import sweep as sweep_tool_results

    await asyncio.to_thread(sweep_tool_results)
    # Writes still RUNNING when the process died are never replayed: they turn UNKNOWN and keep
    # their resource lock until someone resolves them.
    stale = await asyncio.to_thread(deps.context_runtime().sweep_stale_writes)
    if stale:
        _log(f'[write ledger] {len(stale)} write chuyển UNKNOWN sau restart')


async def _warm_mcp_hub():
    """Open the MCP hub's sessions after boot, so the first message does not wait for them (a
    first `npx` start may still be downloading its package).

    A plain `discover_all("full")` here used to drop sources right after an update, Pancake POS
    among them. That path uses the chat turn's 20 second limit per source, which suits a person
    waiting. After an update the pool is empty (on Docker the npm and uv caches are gone too),
    slow sources missed the cut, the short tool list was cached, and the CLI engines, which read
    the list once per session, kept it for the whole chat.

    So the pool is warmed first with a generous limit (`mcp_client.warm_pool`) and only then is
    the list cached. Sources still cold get two more tries, each followed by a cache refresh."""
    async def connected_sources():
        return await asyncio.to_thread(mcp_store.resolved, True)

    async def warm():
        try:
            await _tidy_after_restart()
            await asyncio.sleep(3)
            if not _deps().hub_enabled():
                return
            _, cold = await mcp_client.warm_pool(await connected_sources())
            await mcp_hub.discover_all("full", force_refresh=True)
            # Cold mostly means npx/uvx still downloading or a flaky remote. so retry only those
            # (a warm one costs a single round trip) and refresh the cache so they show up.
            for pause in (20, 60):
                if not cold:
                    return
                await asyncio.sleep(pause)
                still_cold = set(cold)
                retry = [conn for conn in await connected_sources() if conn['id'] in still_cold]
                if not retry:
                    return
                _, cold = await mcp_client.warm_pool(retry)
                await mcp_hub.discover_all("full", force_refresh=True)
            if cold:
                _log(f'[hub warmup] {len(cold)} nguồn MCP vẫn chưa nóng sau 3 lượt - '
                     'vòng kiểm sức khoẻ sẽ thử tiếp')
        except Exception as problem:
            _log(f'[hub warmup] {problem}')

    asyncio.create_task(warm())


# ---- Shutdown hook ----------------------------------------------------------------------------

def _try(step) -> None:
    """Run one shutdown step; a failure is ignored so the steps after it still run."""
    with contextlib.suppress(Exception):
        step()


async def _shutdown_mcp_pool():
    """Close the long-lived MCP sessions (stdio processes, httpx clients) and the other workers."""
    deps = _deps()
    # From here on (since 16/11/2026) a cancelled chat turn was cut off by the stop, not
    # finished: its ledger row stays so the next process answers it again (turn_ledger.py).
    turn_ledger.closing = True
    # The improvement workers stop first, in this order; each says so when it cannot.
    steps = (
        (deps.stop_improvement_candidates, 'candidate_shutdown_incomplete'),
        # Trial workers are already drained when the service reports storage it could not settle.
        (deps.stop_improvement_trials, 'trial_shutdown_incomplete'),
    )
    for stop, label in steps:
        try:
            await stop()
        except Exception:
            _log(f'[improvement shutdown] {label}')
    try:
        await deps.tasks_feature().shutdown()
    except Exception as problem:
        _log(f'[kanban shutdown] {problem}')
    _try(lambda: zalo_personal_channel.stop())
    for channel in owner_channels.ALL:
        _try(lambda current=channel: current.stop())
    with contextlib.suppress(Exception):
        await mcp_client.pool.close_all()
    # The Code tab's shells run in their own process group (setsid): unless closed here they
    # outlive the server and keep ports and files open.
    terminal = deps.terminal()
    _try(lambda: terminal.KHO.dong_het())


# The hooks keep the names main.py gave them: the startup list is compared by name.
guard_claude_credentials.__name__ = '_ve_si_claude_creds'
report_broken_secrets.__name__ = '_soat_secret_hong'
release_orphan_voice_cards.__name__ = '_don_the_viec_giong_mo_coi'

STARTUP_HOOKS = (guard_claude_credentials, report_broken_secrets, release_orphan_voice_cards, _warm_mcp_hub)

_ABOUT = {
    'sessions_compact': (
        '`/compact` from the chat box: compress the conversation now instead of at the '
        'automatic threshold.\n'
        '\n'
        "How depends on the session's engine (API engines fold into a summary, "
        'subscription engines rotate\n'
        'their native thread), see `lenh_he_thong.nen_phien`. Refused while a turn is '
        'reading the history.'
    ),
    'sessions_rewind': (
        'Rewind under a chat question: remove it and every later message so the chat '
        'resumes just before it;\n'
        'the dashboard then refills the composer with that question.\n'
        '\n'
        'Native engine threads still contain the removed turns, so they are dropped as '
        '`/compact` does and the\n'
        'next turn reseeds from what remains; a compaction summary covering removed '
        'turns goes too. Refused\n'
        'while the chat is answering.'
    ),
    'slash_status': (
        "`/status` from the chat box: the session's real engine and model, brain, and "
        'whether it is running.\n'
        '\n'
        'Served as one endpoint because only here does `_chat_provider_for_session` '
        'apply the exact rule the\n'
        'next turn will run with (a broken pin falls back to the default); assembling '
        'it client-side drifted.'
    ),
    'slash_memory': (
        '`/memory` from the chat box: the long-term memory index '
        'of the selected brain.'
    ),
    'slash_block': (
        'Instruction block for `/plan` and `/goal` in the web chat.\n'
        '\n'
        'The server is the only author of this text (Telegram shares `lenh_he_thong`); '
        'the browser fetches it\n'
        'instead of keeping a JS copy that could silently drift.'
    ),
    'reply_policy_state': (
        "A bot's judge state: config, recent decisions (silent ones included), learned "
        'cases, lessons and\n'
        'per-chat threshold offsets. A bot that never used it leaves the store '
        'untouched (no empty file).'
    ),
    'reply_policy_label': (
        "Owner's thumbs up (up) or down (down) on one decision; the strongest label "
        'there is.'
    ),
    'reply_policy_forget': (
        '"Forget everything": wipe the bot\'s learned cases, offsets and lessons (or '
        'those of one chat).'
    ),
    'voice_brain_models_route': (
        'Model list for ONE fast-reply voice brain, so Settings never waits on `agy '
        'models` unless\n'
        'Antigravity is the one chosen. Placed after the last route so the route table '
        'only grows.'
    ),
    'share_rename': (
        'Rename a link on the Share page (an empty name returns to the file-title '
        'default), and/or change\n'
        'its custom address. Placed after the last route so the route table only grows.'
    ),
    'chatbot_try': (
        '"Try bot" button: a fake message walks the real pipeline but nothing is sent '
        'out and no trace is\n'
        'kept (`chatbot_runtime.try_message`). Placed after the last route so the route '
        'table only grows.'
    ),
}


def register(app, deps: WebChatCommandsDeps) -> None:
    """Mount the routes, then add the boot hooks and the shutdown hook in their old order."""
    _wired.append(deps)
    for route in router.routes:
        if route.name in _ABOUT:
            route.description = _ABOUT[route.name]
    app.include_router(router)
    for hook in STARTUP_HOOKS:
        app.on_event('startup')(hook)
    app.on_event('shutdown')(_shutdown_mcp_pool)
