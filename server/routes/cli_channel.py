"""Talking to Naota over plain HTTP: the CLI channel and two helper endpoints.

Before this channel existed, a question could only arrive through the dashboard WebSocket (tied to
the login cookie) or through Telegram polling. Nothing could be piped in from cron, a shell or a
terminal client. The routes here fill that gap without a second chat core: every turn goes through
main's `_tg_answer` with `channel="cli"`, the wrapper Telegram uses, so a CLI turn writes the
stored session, the conversation memory, the runtime trace and the quality score like any other.

Also here: importing finished turns from the owner's own coding agents (`/chat/external`) and
sending one file to a Telegram chat (`/telegram/send-file`).

main.py passes its helpers in `CliChannelDeps`. Each entry is a function called at use time, so a
test that replaces `main.<name>` (for example `main._cli_turn`) is seen here as well.
"""

import asyncio
import json
import os
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Body, Form, Request
from fastapi.responses import JSONResponse, StreamingResponse

import account_wiring
import chat_bridge
import chat_jobs
import delivery_ledger
import localefmt

router = APIRouter()


class CliChannelDeps(NamedTuple):
    """What this module borrows from main.py, always as callables looked up when used."""

    brain_root: Callable[..., Any]
    brain_key: Callable[..., Any]
    tg_brain: Callable[..., Any]
    tg_session: Callable[..., Any]
    tg_answer: Callable[..., Any]
    agent_md_path: Callable[..., Any]
    agent_turn_system_prompt: Callable[..., str]
    get_store: Callable[[], Any]
    setup_error: Callable[..., Any]
    bearer: Callable[..., Any]
    router_path: Callable[..., Any]
    cli_turn: Callable[..., Any]
    telegram_bot: Callable[[], Any]
    telegram_sessions: Callable[[], dict]
    chat_jobs: Callable[[], Any]


_state: dict = {}


def _deps() -> CliChannelDeps:
    return _state['deps']


async def _tg_answer(*args, **kwargs):
    """main's Telegram answer wrapper, looked up at call time."""
    return await _deps().tg_answer(*args, **kwargs)


def _brain_root(name):
    return _deps().brain_root(name)


def _tg_brain(key):
    return _deps().tg_brain(key)


# ---- Who is asking, and about what ----------------------------------------------------------

def session_key(session: str) -> str:
    """RAM session key of one terminal, `cli:<name>`.

    Only letters, digits, `-` and `_` survive (64 at most), so a dot, and with it `..`, never gets
    into the key or into a log line. The prefix keeps CLI keys apart from the Telegram keys sharing
    the same `_TG_SESS` map and shows where a session came from."""
    name = str(session or '').strip()
    # The answer names the session `cli:<name>`; a script that sends that back means the same one.
    name = name.removeprefix('cli:')
    kept = ''.join(ch for ch in name if ch.isalnum() or ch in '-_')
    return 'cli:' + (kept[:64] or 'default')


def _brain_problem(name: str, field: str) -> str:
    """'' when `name` is empty, "brain" or a folder on disk; otherwise the error for `field`."""
    if name in ('', 'brain') or os.path.isdir(name):
        return ''
    return localefmt.chu(
        f"Không có brain '{name}': với {field}, brain phải là đường dẫn tới một thư mục brain trên máy chủ.",
        f"Brain '{name}' not found: with {field}, brain must be the path of a brain folder on the server.",
    )


def _turn_brain(brain: str, session: str) -> str:
    """The brain the turn will run in: the one given, else the one the session already uses."""
    return brain or _tg_brain(session_key(session))


def resolve_agent(brain: str, session: str, agent: str):
    """The agent a CLI turn names, as ({"brain", "slug"}, '') when it exists.

    (None, error) when it does not, (None, '') when no agent was asked for. The agent is looked up
    in the brain the turn resolves to, and a brain that does not exist is an error (a plain turn
    would fall back to the default brain), so an agent with the same slug in another brain can
    never answer instead."""
    wanted = str(agent or '').strip()
    if not wanted:
        return None, ''
    brain = str(brain or '').strip()
    refusal = _brain_problem(brain, 'agent')
    if refusal:
        return None, refusal
    root = _brain_root(_turn_brain(brain, session))
    md_file = _deps().agent_md_path(root, wanted)
    if md_file is None:
        return None, localefmt.chu(f"Brain này không có agent '{wanted}'", f"This brain has no agent '{wanted}'")
    # The file name on disk is what later readers rebuild as `<slug>.md`; the lookup above also
    # accepts the other Unicode normal form, so the stem is the safe value to hand on.
    return {'brain': root, 'slug': md_file.stem}, ''


def resolve_project(brain: str, session: str, project: str, agent=None):
    """The project a CLI turn is filed under, as (id, '') when found.

    ('', error) when it is not, ('', '') when none was asked for. `project` is an id or an exact
    name (case ignored) inside the brain the turn resolves to. An agent turn takes no project: the
    CLI never files agent chats into projects (the dashboard does that from the history column)."""
    wanted = str(project or '').strip()
    if not wanted:
        return '', ''
    if agent:
        return '', localefmt.chu(
            "Không dùng được project cùng với agent: lượt agent chạy bằng prompt riêng của agent.",
            "project cannot be combined with agent: an agent turn runs with the agent's own prompt.",
        )
    brain = str(brain or '').strip()
    refusal = _brain_problem(brain, 'project')
    if refusal:
        return '', refusal
    deps = _deps()
    home = deps.brain_key(_turn_brain(brain, session))

    def in_this_brain(row) -> bool:
        return bool(row) and deps.brain_key(row.get('brain') or 'brain') == home

    store = deps.get_store()
    by_id = store.get_project(wanted)
    if in_this_brain(by_id):
        return by_id['id'], ''
    needle = wanted.casefold()
    hits = [row for row in store.list_projects()
            if in_this_brain(row) and str(row.get('name') or '').strip().casefold() == needle]
    if len(hits) == 1:
        return hits[0]['id'], ''
    if hits:
        return '', localefmt.chu(f"Brain này có nhiều project tên '{wanted}': gửi id của project.",
                                 f"This brain has several projects named '{wanted}': send the project id.")
    return '', localefmt.chu(f"Brain này không có project '{wanted}'", f"This brain has no project '{wanted}'")


def agent_prompt(brain, slug, conv_sid='', channel='cli') -> str:
    """System prompt of an agent turn: the dashboard's agent-chat prompt, ending on this channel.

    Like the dashboard it carries no CLAUDE.md and no owner memory; the engine adds the CLI
    channel block. The Telegram owner chat calls it with `channel="telegram"`."""
    return _deps().agent_turn_system_prompt(brain, slug, conv_sid, channel=channel)


async def answer_turn(message: str, brain: str, session: str, host: str, progress=None, agent=None,
                   project_id: str = ''):
    """One CLI turn; returns (out, key) where `out` is a dict (an answer) or a str (an error).

    `agent` comes already checked by `resolve_agent`. An agent turn runs in its own session
    `<key>@<slug>` (own RAM session, own `_TG_SID_MAP` entry, own stored chat), since a shared one
    would keep the system prompt of whichever turn came first. `@` never survives `session_key`,
    so plain and agent sessions cannot meet; the reply always names the plain key. `project_id`
    (from `resolve_project`) is attached to the chat before the turn."""
    key = session_key(session)
    ram = _deps().tg_session(key)
    if brain:
        # Telegram's /brain does the same: without it every CLI turn would use the default brain.
        try:
            root = _brain_root(brain)
            if os.path.isdir(root):
                ram['brain'] = root
        except Exception:  # noqa: BLE001 - an unusable name keeps the default brain
            pass
    chat_key = key if not agent else f"{key}@{agent['slug']}"
    out = await _tg_answer(
        message,
        meta={"chat_id": chat_key, "host": (host or '')[:64]},
        progress=progress,
        channel="cli",
        agent=agent,
        project_id=project_id,
    )
    return out, key


def client_reply(out, key: str) -> dict:
    """What the client receives. A failed turn (a string) is still HTTP 200 with ok=false: an agent
    that could not answer is ordinary chat business, not a broken request."""
    if isinstance(out, dict):
        return {'ok': True, 'text': out.get('text') or '', 'session': key,
                'files': list(out.get('files') or []), 'ctx_path': out.get('ctx_path') or 'legacy'}
    return {'ok': False, 'text': str(out or ''), 'session': key, 'files': [], 'ctx_path': ''}


def _precheck(message: str, brain: str, session: str, agent: str, project: str):
    """The 400 checks every chat entry makes before a turn starts.

    (agent, project_id, None) to go on, or (None, '', the 400 response)."""
    if not str(message or '').strip():
        return None, '', _deps().setup_error(localefmt.chu('message rỗng', 'message is empty'))
    picked, refusal = resolve_agent(brain, session, agent)
    if not refusal:
        project_id, refusal = resolve_project(brain, session, project, agent=picked)
        if not refusal:
            return picked, project_id, None
    return None, '', _deps().setup_error(refusal)


def _start_turn(message, brain, session, host, agent, project_id, progress=None):
    """The turn as main's `_cli_turn` runs it (tests swap that name)."""
    return _deps().cli_turn(message, brain, session, host, progress=progress, agent=agent,
                            project_id=project_id)


# ---- The chat entries -----------------------------------------------------------------------

@router.post('/chat')
async def chat_once(message: str = Form(...), brain: str = Form(''),
                    session: str = Form(''), host: str = Form(''), agent: str = Form(''),
                    project: str = Form('')):
    picked, project_id, refused = _precheck(message, brain, session, agent, project)
    if refused is not None:
        return refused
    # No timeout on purpose: an agentic turn can take minutes and the client decides how long to wait.
    out, key = await _start_turn(message, brain, session, host, picked, project_id)
    return client_reply(out, key)


@router.post('/chat/stream')
async def chat_stream(message: str = Form(...), brain: str = Form(''),
                      session: str = Form(''), host: str = Form(''), agent: str = Form(''),
                      project: str = Form('')):
    picked, project_id, refused = _precheck(message, brain, session, agent, project)
    if refused is not None:
        # The checks must run first: once the stream opens the status is already 200.
        return refused
    queue: asyncio.Queue = asyncio.Queue()
    end_of_stream = object()

    async def on_progress(note):
        await queue.put({'type': 'status', 'content': str(note or '')})

    async def produce():
        try:
            try:
                out, key = await _start_turn(message, brain, session, host, picked, project_id,
                                             progress=on_progress)
                last = {'type': 'response', **client_reply(out, key)}
            except Exception as exc:  # noqa: BLE001 - the client has to see what went wrong
                last = {'type': 'error', 'content': f'{type(exc).__name__}: {exc}'}
            await queue.put(last)
        finally:
            await queue.put(end_of_stream)

    async def frames():
        producer = asyncio.create_task(produce())
        try:
            while True:
                packet = await queue.get()
                if packet is end_of_stream:
                    break
                yield 'data: ' + json.dumps(packet, ensure_ascii=False) + '\n\n'
        finally:
            if not producer.done():
                producer.cancel()

    no_buffering = {'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'}
    return StreamingResponse(frames(), media_type='text/event-stream', headers=no_buffering)


def job_owner(request: Request) -> str:
    """Whose job this is: `token:<id>` for an API token, else `owner` (cookie or no login gate).

    Jobs are kept per owner, so one token never reads the answers of another."""
    token_id = str(getattr(request.state, 'api_token_id', '') or '')
    if not token_id:
        bearer = _deps().bearer(request)
        if bearer:
            # With no login gate the middleware never looked at the token; resolve it here.
            entry = account_wiring.parts().keys.check(bearer, _deps().router_path(request)) or {}
            token_id = str(entry.get('id') or '')
    return 'token:' + token_id if token_id else 'owner'


@router.post('/chat/jobs')
async def chat_job_start(request: Request, message: str = Form(...), brain: str = Form(''),
                         session: str = Form(''), host: str = Form(''), agent: str = Form(''),
                         project: str = Form('')):
    picked, project_id, refused = _precheck(message, brain, session, agent, project)
    if refused is not None:
        return refused
    lane = session_key(session) + (f"@{picked['slug']}" if picked else '')

    async def job():
        out, key = await _start_turn(message, brain, session, host, picked, project_id)
        return client_reply(out, key)

    job_id, refusal = _deps().chat_jobs().start(job_owner(request), lane, job)
    if refusal == 'busy_owner':
        limit = chat_jobs.MAX_RUNNING_PER_OWNER
        text = localefmt.chu(f'Đang có {limit} job chạy, chờ một job xong rồi gửi tiếp',
                             f'{limit} jobs are already running, wait for one to finish')
        return _deps().setup_error(text, 429)
    if refusal == 'busy_lane':
        text = localefmt.chu('Phiên này đang có một job chạy, chờ nó xong rồi gửi tiếp',
                             'This session already has a running job, wait for it to finish')
        return _deps().setup_error(text, 409)
    return {'ok': True, 'job_id': job_id}


@router.get('/chat/jobs/{job_id}')
async def chat_job_status(job_id: str, request: Request):
    found = _deps().chat_jobs().get(job_owner(request), job_id)
    if found is None:
        return _deps().setup_error(localefmt.chu('Không có job này', 'No such job'), 404)
    return {'ok': True, **found}


@router.post('/chat/external')
async def chat_external(payload: dict = Body(...)):
    if payload.get('check'):
        return {'ok': True, 'sources': sorted(chat_bridge.TRANSCRIPT_SOURCES)}
    result = await chat_bridge.log_transcript(payload.get('source') or '', payload.get('session') or '',
                                              payload.get('turns'), str(payload.get('project') or ''))
    if result.get('ok'):
        return result
    return JSONResponse(result, status_code=409 if result.get('busy') else 400)


# ---- Sending a file over Telegram -----------------------------------------------------------

def _running_bot():
    """main's Telegram bot when its polling task is alive, else None."""
    bot = _deps().telegram_bot()
    if bot and bot._task and not bot._task.done():
        return bot
    return None


@router.post('/telegram/send-file')
async def telegram_send_file(payload: dict = Body(...)):
    request = payload or {}
    path = str(request.get('path', '')).strip().strip('"')
    caption = str(request.get('caption', '')).strip()
    chat_id = str(request.get('chat_id', '')).strip()
    bot = _running_bot()
    if bot is None:
        return {'ok': False, 'error': 'Bot Telegram chưa chạy (bật ở Settings → Telegram).'}
    if not path:
        return {'ok': False, 'error': 'Thiếu path'}
    allowed = bot.chat_ids or []
    # A chat that is not on the list gets nothing; the file goes to the bot owner instead.
    recipient = chat_id if chat_id and chat_id in allowed else None
    sent, problem = await bot.send_file(path, caption, chat=recipient)
    if sent:
        # The end-of-turn auto-attach skips files the session already received.
        try:
            ram = _deps().telegram_sessions().get(chat_id) if chat_id else None
            if ram is not None:
                ram['sent'].add(os.path.normcase(os.path.normpath(os.path.abspath(path))))
        except Exception:
            pass
        # Every send path writes this record; the end of a turn on any channel reads it.
        delivery_ledger.note(recipient or (_deps().telegram_bot().chat_ids or [''])[0], files=[path])
    return {'ok': sent, 'error': problem}


_ABOUT = {
    'chat_once': (
        'One synchronous turn; returns the final answer.\n'
        '\n'
        'There is deliberately no server-side timeout: an agentic turn may take minutes '
        'and cutting it wastes\n'
        'the work. Clients choose their own wait, or use /chat/stream to watch '
        'progress.\n'
        '\n'
        '`agent` (optional): slug of an agent in the chosen brain; the turn uses its '
        'prompt, skills and model\n'
        'in a dedicated session. `project` (optional): id or name of a project in that '
        'brain, attached to the\n'
        'conversation before the turn. Unknown agent/project/brain, or both together, '
        'answer 400.'
    ),
    'chat_stream': (
        'The same turn as Server-Sent Events, pushing progress as it happens.\n'
        '\n'
        'Packets follow the dashboard WebSocket convention (`{"type": ...}`): `status` '
        'updates (progress, tool\n'
        'names) then the final `response`. This is not token streaming, which stays on '
        'the WebSocket path.\n'
        'Clients must silently ignore unknown types, since new ones may appear.\n'
        '\n'
        '`agent` and `project` behave as on /chat and are validated before the stream '
        'opens (after that the\n'
        'status is already 200).'
    ),
    'chat_job_start': (
        'Queue a /chat turn in the background and reply immediately with `{"ok": true, '
        '"job_id"}`.\n'
        '\n'
        'Accepts the /chat fields with the same 400 checks. Poll `GET '
        '/chat/jobs/{job_id}` for the result.\n'
        '429 when the caller already runs too many jobs, 409 when this conversation '
        '(session + agent) has one.'
    ),
    'chat_job_status': (
        'Job state `{"ok", "job_id", "status": running|done|error, "created_at", '
        '"finished_at"}`, with the\n'
        '/chat payload once done or `error` on failure. Unknown, expired or foreign ids '
        'answer 404.'
    ),
    'chat_external': (
        "Import finished turns from the owner's own Claude Code or Codex session (owner "
        'request, 20/11/2026).\n'
        '\n'
        'Sent by `tools/naota-sync/naota_sync.py` (Claude Code Stop hook / Codex '
        '`notify`) with an API token\n'
        '(scope `chat`). Body: {"source": "claude-code"|"codex", "session", "project", '
        '"turns": [{"id", "user",\n'
        '"assistant"}]}, or {"check": true} to verify URL and token only. No Naota turn '
        'runs\n'
        '(`chat_bridge.log_transcript`). 409 while the owner is chatting in that '
        'conversation; the hook retries.'
    ),
    'telegram_send_file': (
        'Send one file over Telegram to a whitelisted chat. Agents call it with curl '
        'from localhost\n'
        '(exempt from login via _AUTH_LOCAL_EXACT; outside callers stay blocked).\n'
        'Body: {"path": "<absolute path>", "caption": "<short note>", "chat_id": '
        '"<asker id>"}.\n'
        'A whitelisted chat_id gets the file and the dedupe of its own session; without '
        'one the file goes to\n'
        'the bot owner (first whitelisted id). Files made during a turn are '
        'auto-attached anyway\n'
        '(collect_turn_files), so chats rarely need this.'
    ),
}


def register(app, deps: CliChannelDeps) -> None:
    """Keep main's helpers and mount the routes at this point of the table."""
    _state['deps'] = deps
    for route in router.routes:
        if route.name in _ABOUT:
            route.description = _ABOUT[route.name]
    app.include_router(router)
