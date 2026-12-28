"""Glue between main.py and the background schedulers: Kanban, reminders, the Mine tab, webhooks,
page watches, scouts and the incident desk.

Each scheduler is its own module (tasks.py, reminders.py, my_tasks.py, webhook_app.py,
watch_desk.py, scout.py, incident_desk.py) and is registered in main.py, where the route order is
pinned. What they need from the app arrives as small callables, and those callables live here:

- text-only model turns in an empty sandbox for anything that quotes text Naota did not write
  (a customer's chat, a web page, an error message),
- the webhook actions (workflow, tool, task) and the page watch hooks,
- incident triage, delivery and retries,
- the prompt-cache rules for subscription chats (keep-warm, rotation after a cold pause),
- the routes /incidents, /sentinel/scan and /cache-keepwarm; /schedules/this-machine and /viec/all
  are mounted here too, at their pinned spot, and answered by schedule_overview_glue.py.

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

from fastapi import APIRouter, Body

import aux_engine
import cache_keepwarm
import compaction
import config as cfgmod
import customer_profile
import health_scan
import incident_desk as incident_desk_mod
import localefmt
import mcp_client
import mcp_hub
import plugins_host
import schedule_overview_glue
import store_guard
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
    schedule_overview_glue.configure(deps)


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
    """One or two sentences on what changed on a watched page (the page text is untrusted). The
    prompt names the language to answer in."""
    return await _sandbox_text_turn(
        prompt,
        'You tell a shop owner briefly what changed on a web page. Answer with plain text only.',
        'web-watch-summary',
        'web_watch_cwd',
    )


async def incident_ask(prompt: str) -> str:
    """One incident question for the model; the prompt may quote error text an outsider shaped
    and states the form of the answer itself."""
    return await _sandbox_text_turn(
        prompt,
        'Bạn trực sự cố của việc chạy nền. Trả lời đúng dạng mà lời hỏi yêu cầu.',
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
    import webhook_template

    runner = _deps.reminders_feature()
    return runner._run_task(brain, text, level, intro=webhook_template.PROMPT_INTRO)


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

def build_incident_desk(state_dir, write_text) -> incident_desk_mod.IncidentDesk:
    """The desk every background source reports to. The ledger is read and written off the event
    loop; store_guard keeps a damaged one aside and raises while another program holds it. The
    model call is looked up at call time, so a test or a rehearsal can shut it off."""

    async def read_ledger(path):
        return await asyncio.to_thread(store_guard.read_json, path)

    async def write_ledger(path, text):
        await asyncio.to_thread(write_text, path, text)

    return incident_desk_mod.IncidentDesk(
        state_dir,
        read_ledger,
        write_ledger,
        localefmt.chu,
        ask_model=lambda prompt: incident_ask(prompt),
        send=incident_post,
        retriers={'kanban': incident_retry_kanban, 'reminder': incident_retry_reminder},
        enabled=incidents_enabled,
    )


async def incident_post(brain: str, text: str, chat: str = '') -> None:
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
                        viec=card)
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
    return await _deps.incident_desk().handle_list(brain, limit)


@router.post('/incidents/resolve', name='incidents_resolve')
async def resolve_incident(payload: dict = Body(None)):
    return await _deps.incident_desk().handle_resolve(payload)


def _unread_ledgers(report: dict) -> list:
    """The Health page draws issues only: a ledger the scan could not open is shown as one of them."""
    at, rows = report['scanned_at'], []
    for path in report['unreadable']:
        name = Path(path).name
        sample = {'source': 'store', 'ref': name, 'brain': '', 'title': name, 'at': at}
        rows.append({'signature': f'store:{path}', 'count': 1, 'error': name, 'sources': ['store'],
                     'first_at': at, 'last_at': at, 'examples': [sample]})
    return rows


@router.get('/sentinel/scan', name='sentinel_scan')
async def scan_stores(hours: float = 24):
    """What failed lately, for the Health page. Reads disk, so it runs on a worker thread; a brain
    list that cannot be had leaves the two shared ledgers in the report."""

    def brain_paths():
        return [brain['path'] for brain in _deps.list_brains()['brains'] if brain.get('path')]

    report = await asyncio.to_thread(
        health_scan.scan, cfgmod.STATE_DIR, brain_paths, health_scan.app_hours(hours)
    )
    return {**report, 'issues': _unread_ledgers(report) + report['issues']}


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


# ---- the money meter, then the routes of the Tasks page overview ---------------------------------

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


# /schedules/this-machine and /viec/all, after the routes above (route_table.json pins the order).
schedule_overview_glue.mount(router)


def notify_ready() -> tuple:
    """(ready, reason) for the check run when a reminder or job is created: always ready.

    Creation was once refused until a Telegram or Zalo bot existed, since a result with nowhere to
    go looks forgotten. The server inbox now always receives, and the missing phone channels are
    only described on the Tasks page."""
    return True, ''
