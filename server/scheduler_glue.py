"""Glue between main.py and the background schedulers: Kanban, reminders, the Mine tab, webhooks,
page watches, scouts and the incident desk.

Each scheduler is its own module (tasks.py, reminders.py, my_tasks.py, webhook_lazy.py,
web_watch.py, scout.py, incident_desk.py) and is registered in main.py, where the route order is
pinned. What they need from the app arrives as small callables, and those callables live here:

- which brains a sweep visits (`background_brains`) and how an outside brain joins the sweep,
- whether a phone channel is wired or failing, for the Tasks page (display only, never a gate),
- text-only model turns in an empty sandbox for anything that quotes text Naota did not write
  (a customer's chat, a web page, an error message),
- the webhook actions (workflow, tool, task) and the page watch hooks,
- incident triage, delivery and retries,
- the prompt-cache rules for subscription chats (keep-warm, rotation after a cold pause),
- the routes /incidents, /sentinel/scan, /cache-keepwarm, /schedules/this-machine and /viec/all.

main.py owns the feature objects and the names tests swap (`_brain_root`, `claude_engine`,
`_notify_owner`, ...). They come in through `SchedulerDeps`, every field resolved in main at call
time, so a patched `main.<name>` reaches the code here exactly as before the move. `configure`
runs before the schedulers are built; `register` mounts the routes later, at their old spot.
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Body, Form

import aux_engine
import brain_label
import cache_keepwarm
import compaction
import config as cfgmod
import customer_profile
import localefmt
import mcp_client
import mcp_hub
import owner_channels
import plugins_host
import sentinel
import tasks as tasks_mod
import turn_context
import voice_note
import web_security
from improvement_loops import (
    READONLY_TOOLS,
    SAFE_FILE_TOOLS,
    alert_owner_telegram,
    owner_telegram_id,
)
from telegram_bot import parse_chat_ids as tg_parse_ids


class SchedulerDeps(NamedTuple):
    """What main.py lends this module; objects as zero-argument getters, functions as wrappers."""

    # live objects owned by main
    brains_dir: Callable[[], Any]
    telegram_bot: Callable[[], Any]
    zalo_bot: Callable[[], Any]
    context_runtime: Callable[[], Any]
    loop_feature: Callable[[], Any]
    tasks_feature: Callable[[], Any]
    reminders_feature: Callable[[], Any]
    incident_desk: Callable[[], Any]
    keepwarm: Callable[[], Any]
    # brain folders and indexes
    brain_root: Callable[[Any], Any]
    default_brain_dir: Callable[[], Path]
    agents_index: Callable[..., list]
    list_brains: Callable[[], dict]
    # engines
    claude_engine: Callable[..., Any]
    apply_mcp: Callable[..., Any]
    aux_swap: Callable[..., Any]
    sandbox_engine: Callable[..., Any]
    execute_workflow: Callable[..., Any]
    # notice helpers main exports under their old names
    notify_owner: Callable[..., Any]
    loop_mcp_allow: Callable[[], list]
    # the money meter: its one-item time mark, the slot for main's event loop, Naota Core's
    # improvement round, the budget check (with its reminder) and the weekly report
    budget_mark: Callable[[], list]
    main_loop_slot: Callable[[], list]
    improve_tick: Callable[[], Any]
    budget_check: Callable[[], Any]
    weekly_report: Callable[[], Any]


router = APIRouter()
_deps: SchedulerDeps = None


def configure(deps: SchedulerDeps) -> None:
    """Hand over main's objects; called before any scheduler is built."""
    global _deps
    _deps = deps


def register(app) -> APIRouter:
    """Mount the routes at the spot main.py used to define them (route_table.json pins it)."""
    app.include_router(router)
    return router


# Thin wrappers so the calls below read like the names main.py exports, while every call still
# looks the name up in main.

def _brain_root(brain):
    return _deps.brain_root(brain)


def _aux_swap(engine, **options):
    return _deps.aux_swap(engine, **options)


def _notify_owner(*args, **kwargs):
    return _deps.notify_owner(*args, **kwargs)


# ---- which brains a sweep visits ----------------------------------------------------------------

def background_brains():
    """Brains every background sweep must visit (Kanban dispatcher, reminders): the folders in
    BRAINS_DIR plus the outside folders the loop scheduler knows.

    Reminders once went by `loop_feature.scheduler_brains` alone, which only knows the default
    brain and brains where a loop was touched, so a reminder in a brain without loops stayed due
    for ever."""
    paths = []
    try:
        paths = [
            str(child) for child in Path(_deps.brains_dir()).iterdir()
            if child.is_dir() and not child.name.startswith('.')
        ]
    except Exception:
        pass
    paths += _safely(lambda: list(_deps.loop_feature().scheduler_brains() or []), [])
    return list(dict.fromkeys(paths))


def register_outside_brain(brain: str) -> None:
    """Record a brain kept outside BRAINS_DIR with the loop scheduler so the sweep finds it after a
    restart. Folders directly under BRAINS_DIR are found by listing and need no record."""
    try:
        where = Path(_brain_root(brain)).resolve()
        inside = where.parent == Path(_deps.brains_dir()).resolve()
        if inside and not where.name.startswith('.'):
            return
        _deps.loop_feature().register_brain(str(where))
    except Exception:
        return


# ---- phone channels, as the Tasks page shows them ---------------------------------------------

def missing_phone_channel() -> tuple:
    """(has_phone_channel, what_is_missing) for the Tasks page; it never blocks anything, and one
    working channel is enough."""
    try:
        settings = cfgmod.read_settings()
    except Exception:
        return True, ''  # settings unreadable: no false alarm
    gaps = []
    for key, name in (('telegram', 'Telegram'), ('zalo_bot', 'Zalo')):
        bot = settings.get(key, {}) or {}
        on, token = bot.get('enabled'), bot.get('token')
        if on and token and tg_parse_ids(bot.get('chat_id')):
            return True, ''
        if not on:
            gaps.append(localefmt.chu(f'bot {name} chưa bật', f'{name} bot is not enabled'))
        elif not token:
            gaps.append(localefmt.chu(f'bot {name} chưa có token', f'{name} bot has no token'))
        else:
            gaps.append(localefmt.chu(f'bot {name} chưa có Chat ID được phép',
                                      f'{name} bot has no allowed Chat ID'))
    for channel in owner_channels.ALL:
        gap = channel.missing()
        if not gap:
            return True, ''
        gaps.append(gap)
    return False, localefmt.chu(' và ', ' and ').join(gaps)


def live_channel_warning() -> str:
    """A reporting bot that is set up but failing right now (revoked token, a second poller...),
    worded for the Tasks page. Such errors can heal on their own, so they never block work.
    Empty when all is well."""

    def short(err) -> str:
        return (err or '')[:160]

    try:
        found = []
        tg = _deps.telegram_bot()
        if tg and tg.status in ('error', 'conflict'):
            found.append(localefmt.chu(
                f'bot Telegram đang lỗi ({tg.status}): {short(tg.last_error)}',
                f'Telegram bot error ({tg.status}): {short(tg.last_error)}',
            ))
        zb = _deps.zalo_bot()
        if zb and zb.status == 'error':
            found.append(localefmt.chu(
                f'bot Zalo đang lỗi: {short(zb.last_error)}',
                f'Zalo bot error: {short(zb.last_error)}',
            ))
        for channel in owner_channels.ALL:
            bot = channel.bot
            if bot and bot.status == 'error':
                found.append(localefmt.chu(
                    f'{channel.label} đang lỗi: {short(bot.last_error)}',
                    f'{channel.label} error: {short(bot.last_error)}',
                ))
        return '; '.join(found)
    except Exception:
        return ''


async def voice_note_path(brain, text) -> str:
    """Speak a reminder result into an mp3 inside the brain; its relative path, or ''."""
    spoken = await voice_note.make(_brain_root(brain), text)
    return spoken.get('rel_path', '') if spoken.get('ok') else ''


# ---- text-only turns in a sandbox -------------------------------------------------------------

async def _sandbox_text_turn(prompt: str, system: str, tag: str, cwd_name: str) -> str:
    """One text-only turn on the owner's background model, in the judge's sandbox: an empty
    working folder, no tools, no MCP. For prompts quoting text Naota did not write, so nothing in
    it can make the model act. Raises when no engine is ready, and under the test switch
    NAOTA_NO_REAL_JUDGE_ENGINE=1 (the group judge's switch)."""
    if os.environ.get('NAOTA_NO_REAL_JUDGE_ENGINE') == '1':
        raise RuntimeError('NAOTA_NO_REAL_JUDGE_ENGINE')
    sandboxed = _deps.sandbox_engine(system, tag, cwd_name=cwd_name)
    engine = aux_engine.strip_tools(_aux_swap(sandboxed, mode="suggest", tag=tag), sandboxed)
    if not engine.is_available():
        raise RuntimeError('background engine not ready')
    text = ''
    async for event in engine.query(prompt):
        what = event.get('type')
        if what == 'error':
            raise RuntimeError(str(event.get('content') or 'engine error')[:200])
        if what == 'final':
            text = event.get('content', '') or ''
    return text


async def habit_coach_ask(prompt: str) -> str:
    """The habit coach line of the Mine tab, written by the background model."""
    persona = "You write short, warm habit lines as Naota's star mascot. Answer with JSON only."
    return await _sandbox_text_turn(prompt, persona, 'habit-coach', 'habit_coach_cwd')


def my_task_notice(chat_id, text, brain='', dedup='', source='habit', ngan=''):
    """Report hook of the Mine tab (habits, timed tasks, appointments, the morning list): sent
    like a reminder's report. `ngan` is the short line for Telegram and Zalo."""
    return _notify_owner(chat_id, text, kind='report', source=source, brain=brain, dedup=dedup,
                         ngan=ngan)


async def _customer_profile_ask(prompt: str) -> str:
    """Writer of customer_profile.py. The prompt quotes a stranger's chat, so it runs in the
    sandbox where the model has nothing to act with."""
    return await _sandbox_text_turn(
        prompt, customer_profile.SYSTEM_PROMPT, "customer-profile", "customer_profile_cwd"
    )


async def order_draft_ask(prompt: str) -> str:
    """Draft order from a customer's chat (order_draft.py); sandboxed like the profile writer."""
    import order_draft

    return await _sandbox_text_turn(prompt, order_draft.SYSTEM_PROMPT, 'order-draft',
                                    'order_draft_cwd')


async def watch_summarize(prompt: str) -> str:
    """One to three sentences on what changed on a watched page (the page text is untrusted)."""
    return await _sandbox_text_turn(
        prompt,
        'Bạn tóm tắt ngắn một thay đổi trên trang web cho chủ shop. Chỉ trả lời bằng chữ, 1-3 câu.',
        'web-watch-summary',
        'web_watch_cwd',
    )


async def incident_ask(prompt: str) -> str:
    """Incident triage as one JSON line; the report may quote error text an outsider shaped."""
    return await _sandbox_text_turn(
        prompt,
        'Bạn phân loại sự cố của việc nền. Chỉ trả về đúng một dòng JSON được yêu cầu, '
        'không thêm lời dẫn.',
        'incident-triage',
        'incident_cwd',
    )


# ---- scouts -------------------------------------------------------------------------------------

async def scout_run(vault_root: str, prompt: str, tag: str, wall_s: int) -> dict:
    """One read-only scout (scout.py) on the background model; returns its report.

    Built like a `suggest` reminder: read tools plus the Naota hub, which enforces `suggest`
    whatever the prompt asks, on the owner's background engine. The scout gets scout.py's short
    system prompt rather than the brain's, since it only looks things up."""
    import scout

    tools = list(READONLY_TOOLS)
    try:
        tools += _deps.loop_mcp_allow() or []
    except Exception:  # noqa: BLE001 - no connection yet: files stay readable
        pass
    if vault_root and os.path.isdir(vault_root):
        folder = vault_root
    else:
        folder = _brain_root('brain')
    engine = _deps.claude_engine(system_prompt=scout.SYSTEM_PROMPT, cwd=folder, tag=tag,
                                 allowed_tools=tools)
    _deps.apply_mcp(engine, mode='suggest', brain=folder)
    engine = _aux_swap(engine, mode='suggest', tag=tag)
    engine.max_wall_s = int(wall_s)
    if not engine.is_available():
        return {'text': '', 'error': 'the background engine is not ready (Models page)'}
    spec = aux_engine.read_spec(tag=tag)
    report = failure = ''
    used = {'input': 0, 'output': 0}
    async for event in engine.query(prompt):
        what = event.get('type')
        if what == 'usage':
            used['input'] += int(event.get('input') or 0)
            used['output'] += int(event.get('output') or 0)
        elif what == 'final':
            report = event.get('content', '') or report
            used['input'] += int(event.get('tokens_in') or 0)
            used['output'] += int(event.get('tokens_out') or 0)
        elif what == 'error':
            failure = str(event.get('content') or '') or failure
    model = ' '.join(bit for bit in (str(spec.get('provider') or ''), str(spec.get('model') or ''))
                     if bit)
    return {'text': report, 'error': failure, 'model': model, 'usage': used}


# ---- webhooks -----------------------------------------------------------------------------------

def _webhook_brain_visible(brain) -> bool:
    """The default brain, or a brain whose folder still exists. A deleted folder must never fall
    back silently to the default brain's tools or plugins."""
    return not brain or brain == 'brain' or os.path.isdir(brain)


def _tools_for_level(level):
    """Reminder ladder: full is every tool, auto adds file writes, anything else reads only."""
    if level == 'full':
        return None
    return SAFE_FILE_TOOLS if level == 'auto' else READONLY_TOOLS


async def webhook_run_workflow(brain, slug, prompt, level):
    """Webhook action "workflow", with the permissions of the reminder ladder; events are read as
    for a Kanban `wf:` route. (result, error, needs_input)."""
    if turn_context.current() is None:
        # Always a background turn, never the owner's chat: owner-only tools (the Mine tab) look
        # at the turn kind. reminders._run_task does the same for the "task" action.
        bound = turn_context.bind(turn_context.make('background'))
        try:
            return await webhook_run_workflow(brain, slug, prompt, level)
        finally:
            turn_context.reset(bound)
    result = error = ''
    waiting = False
    steps = _deps.execute_workflow(_brain_root(brain), slug, prompt, _tools_for_level(level),
                                   source='webhook', mode=level)
    async for event in steps:
        what = event.get('type')
        if what == 'done':
            result = event.get('result') or result
        elif tasks_mod.workflow_stops_for_owner(event):
            # paused for the owner; the step error just before it tells the same pause
            waiting, error = True, ''
            reason = event.get('content') or event.get('reason') or event.get('prompt')
            reason = str(reason or event.get('node') or '')
            result = f'{result}\n{reason}' if result else reason
        elif what in ('error', 'step_error'):
            error = event.get('content') or error
    return result, error, waiting


async def webhook_call_tool(brain, level, name, args):
    """Webhook action "tool": one call through the hub dispatcher at the hook's level, with its
    permission guard, connection limits, rate limit and audit, and no model."""
    if not _webhook_brain_visible(brain):
        return "ERROR: the webhook's brain folder no longer exists"
    _, route = await mcp_hub.discover_all(level, vault_root=str(_brain_root(brain)),
                                          include_plugins=True)
    params = args or {}
    lazy = mcp_hub._LAZY_RUN
    if lazy in route and name not in route:
        # Lazy tool menu: the tool sits behind naota_run_tool, which takes the same guarded route.
        return str(await mcp_client.call_route(route, lazy, {'name': name, 'args': params}))
    return str(await mcp_client.call_route(route, name, params))


async def webhook_list_tools(brain, level):
    """All hub tools a webhook may call directly at its level (no lazy tier)."""
    if not _webhook_brain_visible(brain):
        return []
    tools, _ = await mcp_hub.discover_all(level, vault_root=str(_brain_root(brain)),
                                          include_plugins=True, tool_allowlist=('*',))
    return tools


async def webhook_send(chat_id, text, job_card=None, web='', brain='', dedup=''):
    return await _notify_owner(chat_id, text, source='webhook', kind='report', viec=job_card, web=web,
                               brain=brain, dedup=dedup)


def webhook_task(brain, text, level):
    """Webhook action "task": a one-off background run introduced as coming from a webhook."""
    import webhook_triggers

    runner = _deps.reminders_feature()
    return runner._run_task(brain, text, level, intro=webhook_triggers.TASK_INTRO)


def webhook_base_url(request):
    """Public base URL of the server as the caller sees it, proxy headers included."""
    seen = request.headers
    return web_security.external_base(request.url.scheme, request.url.netloc,
                                      seen.get('x-forwarded-proto', ''),
                                      seen.get('x-forwarded-host', ''))


def webhook_plugin_handler(brain, slug, name):
    """A plugin's webhook handler seen from the hook's brain. A vanished brain folder only sees
    bundled, pack and global plugins (vault None), never the default brain's."""
    vault = str(_brain_root(brain)) if _webhook_brain_visible(brain) else None
    return plugins_host.find_webhook_handler(vault, slug, name)


async def order_pos_specs(brain):
    """Hub tools of the chat's brain at the owner's (full) level, for "Gửi sang POS" on an
    approved draft order; order_push.py picks the order tools out of it."""
    return await webhook_list_tools(brain, 'full')


async def order_pos_call(brain, name, args):
    """The POS order tool, once, for an approved draft: hub dispatcher with guard, limits and
    audit, no model."""
    return await webhook_call_tool(brain, 'full', name, args)


# ---- page watches, stats, the login vault -------------------------------------------------------

async def watch_send(chat_id, text, job_card=None, web='', brain='', dedup=''):
    # A change the owner asked about rings like a reminder; a watch that stopped working
    # (signed out, paused) is an important connection notice instead.
    stopped = str((job_card or {}).get('status') or '') == 'blocked'
    group, level = ('connection', 'important') if stopped else ('job', 'urgent')
    return await _notify_owner(chat_id, text, kind='report', source='watch', viec=job_card, web=web,
                               brain=brain, dedup=dedup, group=group, level=level)


def stats_agent_names(brain: str) -> dict:
    """slug -> display name of each agent in the brain; {} when the index cannot be read."""
    try:
        return {
            agent['slug']: agent.get('name') or agent['slug']
            for agent in _deps.agents_index(brain, kem_prompt=False)
            if agent.get('slug')
        }
    except Exception:
        return {}


def vault_has_session(request) -> bool:
    return cfgmod.valid_session(request.cookies.get('naota_session', ''))


# ---- incidents ----------------------------------------------------------------------------------

async def incident_post(brain: str, text: str, chat: str = '', fault: str = '') -> None:
    """Deliver one incident notice.

    `chat` is where the broken job came from (a partner chat, a Telegram id). Empty means the
    brain's Naota Core chat, the inbox and the owner's Telegram, and a deleted chat falls back to
    Naota Core (both through report_route). A notice opening with the warning sign needs the
    owner and rings as urgent, the only level Naota Core rings for by default."""
    needs_owner = text.startswith('⚠')
    card = {'kind': 'incident', 'id': '', 'title': text[:120],
            'status': 'failed' if needs_owner else 'done'}
    level = 'urgent' if needs_owner else 'info'
    await _notify_owner(chat, text, source="incident", kind="report", brain=brain, level=level,
                        viec=card, fault=fault and f'{level}\n{brain}\n{chat}\n{fault}')
    if not needs_owner or not chat or chat == owner_telegram_id():
        return
    # The job reported to another chat the owner may not be watching: one copy to their Telegram.
    sent, reason = await alert_owner_telegram(text, source='incident', level='urgent')
    if not sent and reason not in ('no_owner_telegram', 'filtered'):
        print(f'[incident] Telegram copy not sent: {reason}', file=sys.stderr)


def _move_job_to_ready(job_id: str) -> bool:
    return _deps.tasks_feature().store.move(job_id, 'ready', 'incident retry by Naota Core')


async def incident_retry_kanban(inc: dict) -> tuple:
    # the Kanban store writes to disk: off the event loop, the answer is the same
    if await asyncio.to_thread(_move_job_to_ready, str(inc.get('ref') or '')):
        return True, 'moved back to ready'
    return False, 'could not move the job'


async def incident_retry_reminder(inc: dict) -> tuple:
    import reminders

    runner = _deps.reminders_feature()
    brain = str(inc.get('brain') or 'brain')
    wanted = inc.get('ref')
    saved = runner._load(brain).get('reminders', [])
    found = next((item for item in saved if item.get('id') == wanted), None)
    if found is None or found.get('mode') != 'task':
        return False, 'reminder not found'  # deleted, done, or a plain notify reminder
    job = dict(found)
    if found.get('last_slot') and not found.get('retry_of'):
        # Replay the firing that failed, not the next one. Its slot keeps the once-only ledger
        # key, so an outside action that already happened is not repeated; a retry number past
        # the automatic ones gives it its own inbox entry and no further retries.
        job['retry_of'] = found['last_slot']
        job['retry_count'] = len(reminders.RETRY_DELAYS_S) + 1
    runner._chay_nen(brain, job)
    return True, 'reminder fired again'


def incidents_enabled() -> bool:
    return bool((cfgmod.read_settings().get('incidents') or {}).get('enabled', True))


@router.get('/incidents', name='incidents_list')
async def list_incidents(brain: str = '', limit: int = 50):
    return {'ok': True, 'incidents': _deps.incident_desk().list(brain, limit)}


@router.post('/incidents/resolve', name='incidents_resolve')
async def resolve_incident(payload: dict = Body(None)):
    wanted = str((payload or {}).get('id') or '')
    return {'ok': _deps.incident_desk().resolve(wanted)}


@router.get('/sentinel/scan', name='sentinel_scan')
async def scan_stores(hours: float = 24):
    """Health scan of every store, read only and model free (same as `python tools/sentinel.py`)."""
    try:
        found = await asyncio.to_thread(_deps.list_brains)
        roots = [Path(entry['path']) for entry in found.get('brains', []) if entry.get('path')]
    except Exception:  # an unreadable brain list still scans the shared stores
        roots = []
    span_h = min(max(float(hours or 24), 1.0), 24 * 14)
    return await asyncio.to_thread(sentinel.scan, cfgmod.STATE_DIR, roots, None, span_h * 3600)


# ---- prompt cache of subscription chats -----------------------------------------------------------

def keepwarm_settings() -> dict:
    return dict(cfgmod.read_settings().get('cache_keepwarm') or {})


def keepwarm_window() -> int:
    return int(keepwarm_settings().get('window_min') or cache_keepwarm.DEFAULT_WINDOW_MIN)


def _cold_rule_off() -> bool:
    flag = str(os.environ.get('NAOTA_COLD_ROTATE', '1')).strip().lower()
    return flag in ('0', 'false', 'off', 'no')


def cold_cache_decision(store, conv_sid: str, context_tokens, row: dict,
                        keepwarm: bool = False) -> dict:
    """compaction.cold_cache_rotates for one subscription chat turn.

    {} keeps the native thread; {"idle_min", "saving"} means the cache went cold and the thread is
    re-seeded from the transcript. Idle time runs from the newest assistant reply, or from the
    last successful keep-warm ping when `keepwarm` is set (Claude Code chats only).
    NAOTA_COLD_ROTATE=0 turns the rule off on one machine, deliberately with no screen setting.
    Any error keeps the thread."""
    if _cold_rule_off():
        return {}
    facts = row or {}
    try:
        replied_at, chars = store.reply_activity(conv_sid)
        warmed = _deps.keepwarm().last_warm(conv_sid) if keepwarm else 0.0
        last = max(float(replied_at or 0), warmed)
        if last <= 0:
            return {}
        idle_s = time.time() - last
        if not compaction.cold_cache_rotates(context_tokens, idle_s, chars,
                                             msg_count=facts.get('msg_count'),
                                             rotated_at=facts.get('thread_rotated_msg')):
            return {}
        return {
            'idle_min': int(idle_s // 60),
            'saving': compaction.cold_cache_saving(context_tokens, chars),
        }
    except Exception as exc:  # noqa: BLE001
        print(f'[cold-cache] {type(exc).__name__}: {exc}', file=sys.stderr)
        return {}


def cold_cache_note(cold: dict, context_tokens) -> str:
    """Progress line telling the chat that a cold cache made Naota start a new thread."""
    hours = max(1, round((cold.get('idle_min') or 0) / 60))
    size = f'{int(context_tokens or 0):,}'
    saved = f"{int(cold.get('saving') or 0):,}"
    return localefmt.chu(
        f'⚙ Chat đã nghỉ khoảng {hours} giờ nên bộ nhớ đệm đã nguội. Naota mở mạch mới từ bản '
        f'ghi hội thoại thay vì đọc lại cả mạch {size} token (đỡ khoảng {saved} token).',
        f'⚙ The chat was idle for about {hours} h, so its cache went cold. Naota started a new '
        f'thread from the saved conversation instead of re-reading the whole {size}-token '
        f'thread (about {saved} tokens saved).',
    )


async def cold_cache_rotate(ws, store, conv_sid: str, runtime_trace, engine: str, context_tokens,
                            row: dict, keepwarm: bool = False) -> bool:
    """Cold-cache step of one subscription lane: decide, mark the thread rotated, log why and tell
    the chat. True means the caller drops its native thread id (each lane owns its column). Kept
    out of the turn handler so the lanes stay short (test_claude_cli_moi_lai_mach.py measures the
    Claude lane)."""
    cold = await asyncio.to_thread(cold_cache_decision, store, conv_sid, context_tokens, row,
                                   keepwarm)
    if not cold:
        return False
    await asyncio.to_thread(store.mark_thread_rotated, conv_sid)
    _deps.context_runtime().record_runtime_event(runtime_trace, 'thread.rotated', {
        'engine': engine,
        "reason": "cold_cache",
        'last_input_tokens': int(context_tokens or 0),
        'idle_min': cold.get('idle_min', 0),
        'expected_saving': cold.get('saving', 0),
    })
    line = cold_cache_note(cold, context_tokens)
    await ws.send_text(json.dumps({'type': 'tool_call', 'tool': 'naota_nen_mach', 'content': line}))
    return True


@router.get('/cache-keepwarm', name='cache_keepwarm_get')
async def read_keepwarm():
    status = dict(_deps.keepwarm().status())
    return {'ok': True, 'window_min': keepwarm_window(), **status}


@router.post('/cache-keepwarm', name='cache_keepwarm_set')
async def save_keepwarm(payload: dict = Body(None)):
    asked = payload or {}
    section = keepwarm_settings()
    if 'enabled' in asked:
        section['enabled'] = bool(asked.get('enabled'))
    if asked.get('window_min') is not None:
        minutes = int(asked.get('window_min') or 120)
        section['window_min'] = min(max(minutes, 30), cache_keepwarm.MAX_WINDOW_MIN)
    cfgmod.update_settings({'cache_keepwarm': section})
    return {'ok': True, **section}


# ---- scheduled work on this machine, and the Tasks page overview --------------------------------

async def budget_tick() -> None:
    """Token budget and weekly report every 10 minutes, not every scheduler round: each check is a
    month-wide sqlite query, and every 30 s the money meter would be the server's heaviest job.
    Naota Core's improvement rules read their counters once, in a worker thread; each moves its
    knob at most once a day."""
    mark, started = _deps.budget_mark(), time.time()
    if started - mark[0] >= 600:
        mark[0] = started
        _deps.main_loop_slot()[0] = asyncio.get_running_loop()
        await asyncio.to_thread(_deps.improve_tick)
        await _deps.budget_check()
        await _deps.weekly_report()


def schedules_run_here() -> bool:
    """Whether scheduled work may fire on this machine. Reminders and loops travel with the brain
    repo to every machine but settings.json does not, so the per-machine switch lives there;
    otherwise one reminder would fire on every machine running Naota."""
    return not cfgmod.read_settings().get('schedules_off_here')


@router.get('/schedules/this-machine', name='schedules_this_machine_get')
async def read_machine_switch():
    return {'ok': True, 'runs': schedules_run_here()}


@router.post('/schedules/this-machine', name='schedules_this_machine_set')
async def save_machine_switch(runs: str = Form('1')):
    on = runs.strip().lower() in ('1', 'true', 'on', 'yes')
    cfgmod.update_settings({'schedules_off_here': not on})
    return {'ok': True, 'runs': schedules_run_here()}


@router.get('/viec/all', name='viec_all')
async def tasks_overview():
    """Tasks page overview. Reading every brain's loop files is slow, so it runs in a worker
    thread; on the event loop it used to stall every other request while the page polled."""
    return await asyncio.to_thread(tasks_overview_sync)


def _safely(call, fallback):
    """call(), or `fallback` when it raises: the Tasks page shows whatever it can read."""
    try:
        return call()
    except Exception:
        return fallback


def _brain_entry(name: str, path: str, is_default: bool) -> dict:
    """Loops and live reminders of one brain, each tagged with the brain it lives in. A brain with
    work is registered with the loop scheduler, so a reminder there keeps running after a restart
    even when no loop was ever created in it."""
    loops_api = _deps.loop_feature()

    def tagged(view: dict) -> dict:
        view['brain_name'], view['brain_path'] = name, path
        return view

    def loop_views():
        states = loops_api.read_state(path)
        return [tagged(loops_api.loop_view(path, loop, states))
                for loop in loops_api.list_loops(path)]

    loops = _safely(loop_views, [])
    pending = _safely(
        lambda: [tagged(view) for view in _deps.reminders_feature().live_views(path)], [])
    if loops or pending:
        loops_api.register_brain(path)  # it has work, so the background sweep must visit it
    return {'name': name, 'path': path, 'is_default': is_default, 'loops': loops,
            'reminders': pending}


def _listed_folders(root: Path) -> list:
    def visible():
        found = [child for child in root.iterdir()
                 if child.is_dir() and not child.name.startswith('.')]
        found.sort(key=lambda child: child.name.lower())
        return found

    return _safely(visible, [])


def tasks_overview_sync():
    """Loops and pending reminders of EVERY brain, for the Tasks page.

    Each item carries brain_name and brain_path, so its buttons act on the brain it lives in, not
    the one picked in the sidebar. Brains are found by listing the folder rather than only the
    registered ones, so work created from Telegram in a brain never opened on the dashboard still
    shows. The folder is listed directly instead of through list_brains(), whose recursive note
    count took seconds on a big brain and let a VPS proxy cut /viec/all with a 504."""
    loops_api = _deps.loop_feature()
    loops_api.ensure_migrated()
    root = Path(_deps.brains_dir())
    _safely(lambda: root.mkdir(parents=True, exist_ok=True), None)
    default_dir = _safely(lambda: _deps.default_brain_dir().resolve(), None)
    brains, seen = [], set()
    for folder in _listed_folders(root):
        real = _safely(folder.resolve, None)
        if real is not None:
            seen.add(str(real))
        same = real is not None and default_dir is not None and real == default_dir
        brains.append(_brain_entry(brain_label.display(folder), str(folder), same))
    # Brains the scheduler knows outside BRAINS_DIR (an outside folder, a legacy loop_config
    # brain) run their loops too, so they show, but only when they have work.
    for ident in _safely(loops_api.scheduler_brains, []):
        try:
            folder = _brain_root(ident)
            real = str(Path(folder).resolve())
        except Exception:
            continue
        if real in seen or not os.path.isdir(folder):
            continue
        seen.add(real)
        entry = _brain_entry(brain_label.display(folder), folder, False)
        if entry['loops'] or entry['reminders']:
            brains.append(entry)
    ready, reason = _deps.reminders_feature().notify_status()
    has_phone, missing = missing_phone_channel()
    running = loops_api._running  # (brain, slug) of the loop running now, or None
    # notify.ok is almost always true now that the inbox always receives. A missing Telegram or
    # Zalo is a note with its own keys rather than "error"; "warn" is a set-up bot failing now.
    return {
        'brains': brains,
        'running': loops_api.lock.locked(),
        'running_slug': running[1] if running else '',
        'notify': {
            'ok': ready,
            'error': reason,
            'warn': live_channel_warning(),
            'kenh_ngoai': bool(has_phone),
            'thieu_kenh_ngoai': missing,
        },
    }


def notify_ready() -> tuple:
    """(ready, reason) for the check run when a reminder or job is created: always ready.

    Creation was once refused until a Telegram or Zalo bot existed, since a result with nowhere to
    go looks forgotten. The server inbox now always receives, and the missing phone channels are
    only described by `missing_phone_channel`."""
    return True, ''
