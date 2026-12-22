"""The host side of an assistant's layer-3 pulse (T3; design 5, 6, 10; team-chat-t3-contract).

agent_pulse.py decides when an assistant looks around and what it may say; agent_pulse_host.py
runs the 30-second tick. What the tick needs from the rest of Naota lives here: the store, which
places an assistant may act in (its private chat, the active teams it belongs to), whether it is
busy, what is worth a look, the engine of a scan turn, and how a proactive message, proposal or
team job is delivered. The judge's history and correction buttons of the assistant card are here
too.

Nothing here imports main.py. main.py hands its namespace over in `wire()` and every name of the
main family is read through `host` when it is used, so a test that replaces `main.<name>`
(`_pulse_dm_session`, `_pulse_engine_for`, `_pulse_on_loop`, `get_store`...) reaches this code.
main.py imports the functions back under their old `_pulse_*` names.
"""
import asyncio
import contextlib
import os
import sys
import time
from datetime import datetime, timedelta

from fastapi import Request
from fastapi.responses import JSONResponse

import agent_jobs
import agent_pulse
import agent_pulse_host
import localefmt
import memory_control
import team_api
import turn_context
import workflow_chat_glue
from team_host import MainNames, forward

host = MainNames()

# The host is built on the first tick and kept: [PulseHost | None]. A list so a test can reset it.
HOST_SLOT = [None]
# Set while a tick runs, so a slow tick is never overlapped by the next one.
TICK_BUSY = [False]
# The event loop of the last tick; worker threads hand coroutines to it.
TICK_LOOP = [None]
# Agents a scan holds when there is no team store to keep the busy lock in.
LOCAL_BUSY = set()
# Wake-ups still running on a worker thread (asyncio only keeps weak references to tasks).
WAKE_JOBS = set()

TEAM_PREFIX = 'team:'
ACTIVE_GOALS = (
    "FROM goals g JOIN goal_agents a ON a.goal_id=g.id "
    "WHERE g.status='active' AND g.run_state='running'"
)
TEAM_JOB_LIVE_STATES = ('team_running', 'team_queued')
# Labels of a scan message that stay on it, so the next scan turn knows what it already said.
KEPT_LABELS = ('proactive', 'pulse_source', 'decision_id', 'kind', 'did')
# Full-authority Auto (repo owner, 14/11/2026) sends suggestions and reminders, not notices: a
# timed reminder rings in the Reminders group (urgent, like the owner's own reminders), a
# suggestion goes to "Gợi ý của trợ lý" and rings from "important" up by default
# (notify_policy.GROUP_DEFAULT_MODE). The owner lowers or mutes either on the Notifications page.
INBOX_GROUP_OF_KIND = {
    'reminder': ('reminder', 'urgent'),
    'suggestion': ('suggest', 'important'),
}
WEEKDAY_NAMES = ('Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ Nhật')
# Caps of the scan-turn context, in characters or messages.
CONTEXT_MEMORY_CHARS = 6000   # the owner's memory index (an ordinary chat turn allows 20,000)
CONTEXT_TALK_CHARS = 5000     # end of today's and yesterday's conversation logs
CONTEXT_DM_MESSAGES = 12      # newest messages of the private chat


def wire(namespace):
    """Read main.py's names from `namespace` (its globals()) from now on."""
    host.names = namespace


# ---- store ----

def store():
    """The resonance store if it already exists. The pulse never creates it, not even to read."""
    if host._resonance_db_present():
        return host._resonance_store()
    return None


def _rows(query, params=()):
    db = host._pulse_store()
    if db is None:
        return []
    with contextlib.closing(db._conn()) as conn:
        return [dict(item) for item in conn.execute(query, params).fetchall()]


def agents():
    return _rows(
        "SELECT agent_key, brain_id, slug FROM resonance_agents WHERE enabled=1 AND status='active'")


def registration(key):
    """{brain_id, slug} of an assistant, or None."""
    hits = _rows("SELECT brain_id, slug FROM resonance_agents WHERE agent_key=?", (key,))
    return hits[0] if hits else None


def brain_of(key):
    hits = _rows("SELECT brain_id FROM resonance_agents WHERE agent_key=?", (key,))
    return hits[0]['brain_id'] if hits else ''


# ---- where an assistant may act ----

def _team_id_of(ctx):
    text = str(ctx)
    return text[len(TEAM_PREFIX):] if text.startswith(TEAM_PREFIX) else None


def team_of(ctx):
    """The team row a `team:<id>` context names, or None."""
    team_id = _team_id_of(ctx)
    if team_id is None or not host._TEAM_API.exists():
        return None
    return host._TEAM_API.teams().get(team_id)


def live_team(key, ctx):
    """The context's team only while it is active and `key` is an active member (review T3 P
    P2-1). Every unprompted post or job into a team (pulse, judge, learning) passes here, so
    leaving the team, or pausing or archiving it, stops all of them."""
    team = host._pulse_team(ctx)
    if not team or team.get('status') != 'active':
        return None
    try:
        member = host._TEAM_API.teams().is_active_member(team['team_id'], key)
    except Exception:  # noqa: BLE001
        member = False
    return team if member else None


def contexts(key):
    """The places an assistant was given: its private chat with the owner, then every active
    team it actively belongs to."""
    places = [f'dm:{key}']
    if not host._TEAM_API.exists():
        return places
    teams = host._TEAM_API.teams()
    for entry in teams.teams_of_agent(key):
        team_id = entry['team_id'] if isinstance(entry, dict) else str(entry)
        team = teams.get(team_id)
        if team and team.get('status') == 'active' and teams.is_active_member(team_id, key):
            places.append(TEAM_PREFIX + team_id)
    return places


# ---- busy ----

def _job_members(job):
    return job.get('assignee_key'), job.get('coordinator_key')


def _live_team_jobs():
    board = host.tasks_feature.store
    for state in TEAM_JOB_LIVE_STATES:
        yield from board.team_tasks_by_status(state)


def busy(key):
    """effective_due (3.3, 3.4): layer 3 waits 60 seconds while the assistant holds the busy lock
    (a team turn), has a team job running or queued, or has an A2 goal running."""
    if host._TEAM_API.exists():
        if host._TEAM_API.teams().busy_of(key):
            return True
        if any(key in _job_members(job) for job in _live_team_jobs()):
            return True
    query = "SELECT 1 " + ACTIVE_GOALS + " AND a.agent_key=? LIMIT 1"
    return bool(_rows(query, (key,)))


def busy_snapshot():
    """`busy` for a whole tick with each store read ONCE (T3 performance): busy locks, running or
    queued team jobs, running goals. Earlier every due assistant scanned each team job twice.
    Returns a function agent_key -> busy."""
    held = set()
    if host._TEAM_API.exists():
        held |= set(host._TEAM_API.teams().busy_keys())
        for job in _live_team_jobs():
            held.update(member for member in _job_members(job) if member)
    held.update(row['agent_key'] for row in _rows("SELECT DISTINCT a.agent_key " + ACTIVE_GOALS))
    return held.__contains__


def try_busy(key, token):
    """Take the busy lock team turns share (3.4) without waiting. With no team store no team turn
    can hold it, and a set in this process keeps two scans of one assistant apart."""
    if host._TEAM_API.exists():
        return host._TEAM_API.teams().acquire_busy(
            key, 'pulse', token, lease_s=agent_pulse.CLAIM_S + 60)
    if key in LOCAL_BUSY:
        return False
    LOCAL_BUSY.add(key)
    return True


def release_busy(key, token):
    if host._TEAM_API.exists():
        host._TEAM_API.teams().release_busy(key, token)
    LOCAL_BUSY.discard(key)


# ---- what is worth a look ----

def _opportunity(ref, version, kind, summary):
    return {'source_ref': ref, 'version': version, 'kind': kind, 'summary': summary}


def _takes_part(key, job, teams):
    if key in _job_members(job):
        return True
    return any(step['agent_key'] == key for step in teams.steps(job['id']))


def _job_opportunities(key, open_jobs, teams, sessions, session_id, idle_s, now):
    """A blocked job of the team that got new messages, or one nobody touched for too long; only
    jobs the assistant takes part in."""
    found = []
    for job in open_jobs:
        if not _takes_part(key, job, teams):
            continue
        job_id = job['id']
        touched = float(job.get('updated_at') or 0)
        if job['status'] != 'team_blocked':
            if touched < now - idle_s:
                found.append(_opportunity(f'task:{job_id}', str(int(touched)), 'stale_job',
                                          str(job.get('title') or '')[:300]))
            continue
        thread = sessions.team_messages_of_task(session_id, job_id, 200)
        later = [msg['id'] for msg in thread if float(msg.get('created_at') or 0) > touched]
        if later:
            summary = f"{job.get('title') or ''}: {job.get('block_reason') or ''}"[:300]
            found.append(_opportunity(f'task:{job_id}', f'b{max(later)}', 'blocked_new_data',
                                      summary))
    return found


def _stale_leader_proposals(key, team, sessions, handled, idle_s, now):
    """The leader's own proposal cards nobody acted on for too long."""
    session_id = team['session_id']
    found = []
    for row in sessions.get_messages_page(session_id, 100)['messages']:
        if row.get('role') != 'assistant':
            continue
        message = sessions.team_message(session_id, int(row['id'])) or {}
        proposal = (message.get('meta') or {}).get('proposal')
        ref = f"proposal:{session_id}:{int(message['id'])}"
        if not proposal or message.get('author_ref') != key or ref in handled:
            continue
        if float(message.get('created_at') or 0) < now - idle_s:
            found.append(_opportunity(ref, '1', 'proposal_open',
                                      str(proposal.get('title') or '')[:300]))
    return found


def _team_opportunities(key, team, idle_s, now):
    teams, sessions = host._TEAM_API.teams(), host.get_store()
    board = host.tasks_feature.store
    lanes = board.team_queue(team['team_id'])
    open_jobs = lanes['running'] + lanes['waiting'] + lanes['blocked']
    found = _job_opportunities(key, open_jobs, teams, sessions, team['session_id'], idle_s, now)
    if team.get('leader_key') == key:
        history = board.team_history(team['team_id'], 200)
        handled = {str(job.get('source_ref') or '') for job in [*history, *open_jobs]}
        found += _stale_leader_proposals(key, team, sessions, handled, idle_s, now)
    return found


def opportunities(key, ctx, iv):
    """What is worth a look inside one context, listed by code (5.5). Each item is keyed by
    (source_ref, version)."""
    now = time.time()
    team = host._pulse_team(ctx)
    if team is not None:
        return _team_opportunities(key, team, float(iv), now)
    if str(ctx) != f'dm:{key}':
        return []
    waiting = _rows(
        "SELECT g.id, g.run_state, g.block_reason, g.updated_at FROM goals g JOIN goal_agents a "
        "ON a.goal_id=g.id WHERE a.agent_key=? AND g.status='active' AND (g.paused=1 OR "
        "g.run_state IN ('waiting','blocked')) AND g.updated_at<?", (key, now - 86400.0))
    return [
        _opportunity(f"goal:{goal['id']}", str(int(goal['updated_at'])), 'goal_waiting',
                     f"{goal['run_state']} {goal.get('block_reason') or ''}".strip())
        for goal in waiting
    ]


def persona(key):
    found = host._team_agent_info(host._pulse_brain_of(key), key) or {}
    return found.get('system') or ''


# ---- the engine of a scan turn ----

def engine_for(key, ctx, purpose):
    """A text-only engine for a scan turn, on the contract of team turns (`_team_engine_for`: an
    empty folder, no tools, the assistant's own model or the main one). Tests replace it to prove
    no real engine gets built."""
    team_id = _team_id_of(ctx)
    scope = str(ctx) if team_id is None else team_id
    provider, model, inner = host._team_engine_for(
        {'brain_id': host._pulse_brain_of(key), 'team_id': scope}, key, purpose)

    async def run(req):
        turn = dict(req, team_id=scope, task_id=None, purpose=purpose)
        if not req.get('tool_turn'):
            return await inner(turn)
        # A tool turn of full-authority Auto is background work the owner allowed by turning Auto
        # on, like a reminder or a Kanban job. What it queues (naota_task, naota_schedule) reports
        # to the assistant's private chat, and `job` feeds the do-it-once ledger (once_ledger), so
        # a retried turn never sends, posts or orders twice.
        session_id, _slug = await asyncio.to_thread(host._pulse_dm_session, key)
        token = turn_context.bind(turn_context.make(
            'pulse', chat_id=host.WEB_CHAT_PREFIX + str(session_id) if session_id else '',
            session_id=session_id or '', job='pulse:' + str(req.get('turn_id') or '')))
        try:
            return await inner(turn)
        finally:
            turn_context.reset(token)

    run.marks_engine = True
    return provider, model, run


# ---- acting ----

def can_enqueue(key, ctx):
    """Opening a job takes authority: the leader of an active team whose full authority is still
    in force. Never in a private chat, where the owner assigns with the Assign button and the
    assistant can only propose."""
    team = host._pulse_team_live(key, ctx)
    if not team or team.get('leader_key') != key:
        return False
    return bool(host._TEAM_API.teams().active_authority(team['team_id']))


def on_loop(coro):
    """Run `coro` on the tick's event loop from any thread; without a loop it is closed unrun."""
    loop = TICK_LOOP[0]
    if loop is None:
        coro.close()
        return
    try:
        asyncio.run_coroutine_threadsafe(coro, loop)
    except Exception:  # noqa: BLE001
        coro.close()


def enqueue(key, ctx, item, src):
    team = host._pulse_team_live(key, ctx)
    if team is None:
        return None
    team_id, title = team['team_id'], item['title']
    task_id, created = host.tasks_feature.store.enqueue_team(
        team['brain_id'], team_id, title, item.get('brief') or title,
        source_ref=f'pulse:{key}:{src}', coordinator_key=key, chat_id=TEAM_PREFIX + team_id,
        created_by=f'agent:{key}')
    if not created:
        return task_id
    # The same audit trail as a leader's open_job command (review T3 P P3, section 10): a team
    # event and a system message.
    runner = host._TEAM_API.runner()
    with host._failure_logged('pulse enqueue audit'):
        host._TEAM_API.teams().log_event(
            team_id, 'job_opened', f'pulse:{key}', None,
            {'task_id': task_id, 'title': title, 'source_ref': src, 'via': 'pulse'})
        leader = runner._name(team, key)
        runner._system(
            team, f'Trưởng nhóm {leader} đã mở việc "{title}" (lượt tự rà soát định kỳ).',
            'job_opened')
    host._TEAM_API.kick()
    runner._state(team_id)
    return task_id


def dm_session(key):
    """(session id, slug) of the assistant's private chat, made when missing; (None, '') when the
    assistant is unknown."""
    found = host._pulse_registration(key)
    if found is None:
        return None, ''
    root, slug = found['brain_id'], found['slug']
    sessions = host.get_store()
    session_id = agent_jobs.report_session(
        key, slug, host._brain_keys(root), sessions, host._resonance_store())
    if not session_id:
        session_id = sessions.create_session(brain=root, channel=f'agent:{slug}', title=slug[:120])
    return session_id, slug


def _post_to_team(key, ctx, sessions, text, meta):
    team = host._pulse_team_live(key, ctx)
    if team is None:
        return None
    session_id = team['session_id']
    message_id, _ = sessions.append_team_message(
        session_id, 'assistant', text, author_kind='agent', author_ref=key, meta=meta)
    host._pulse_on_loop(host._CHAT_RUNTIME.publish({
        'type': 'team_message', 'team_id': team['team_id'],
        'message': sessions.team_message(session_id, message_id)}))
    return {'session_id': session_id, 'message_id': message_id}


def post(key, ctx, text, meta):
    sessions = host.get_store()
    if str(ctx).startswith(TEAM_PREFIX):
        return _post_to_team(key, ctx, sessions, text, meta)
    if str(ctx) != f'dm:{key}':
        return None
    session_id, slug = host._pulse_dm_session(key)
    if not session_id:
        return None
    message_id = sessions.append_message(session_id, 'assistant', text)
    labels = meta or {}
    kind = str(labels.get('kind') or '')
    if kind:
        # Scan messages of a tool turn (full-authority Auto) keep their kind on the message,
        # so the next turn knows what it already said. A label that fails stops nothing.
        with host._failure_logged('pulse meta'):
            sessions.update_team_message_meta(
                session_id, message_id,
                {name: labels[name] for name in labels if name in KEPT_LABELS})
    bucket, weight = INBOX_GROUP_OF_KIND.get(kind, ('', ''))
    host._pulse_on_loop(host._bo_vao_hom_thu(
        host.WEB_CHAT_PREFIX + str(session_id), text, kind='report', label=slug, source='pulse',
        group=bucket, level=weight))
    return {'session_id': session_id, 'message_id': message_id}


def tool_scan(key, ctx):
    """Whether a context's scan turn runs WITH tools at full authority (MCP, web, files, making
    work): only the assistant's private chat while Auto is on (the pulse only runs for assistants
    with Auto on). Team scans stay text-only; there the team's own authority decides.
    NAOTA_PULSE_TOOLS=0 makes every scan text-only."""
    if os.getenv('NAOTA_PULSE_TOOLS', '1').strip() == '0':
        return False
    return str(ctx) == f'dm:{key}'


def _dm_lines(key, session_id):
    """The newest private-chat lines for a scan turn, with proactive messages and the owner's
    reactions marked."""
    sessions = host.get_store()
    page = sessions.get_messages_page(session_id, CONTEXT_DM_MESSAGES, with_tools=False) or {}
    newest = page.get('messages') or []
    proactive = set()
    if host._pulse_store() is not None:
        query = ("SELECT message_id FROM pulse_proactive WHERE agent_key=? AND session_id=? "
                 "ORDER BY id DESC LIMIT 50")
        proactive = {int(row['message_id']) for row in _rows(query, (key, session_id))}
    reactions = {}
    if newest:
        reactions = sessions.dm_reactions_for(session_id, [int(msg['id']) for msg in newest])
    lines = []
    for msg in newest:
        message_id = int(msg['id'])
        stamp = ''
        if msg.get('ts'):
            stamp = localefmt.format_ts(float(msg.get('ts') or 0), '%d/%m %H:%M')
        if msg.get('role') == 'user':
            speaker = 'Chủ'
        else:
            speaker = 'Bạn (tin chủ động)' if message_id in proactive else 'Bạn'
        words = ' '.join(str(msg.get('content') or '').split())[:500]
        emoji = (reactions.get(message_id) or {}).get('value')
        reaction = f' [chủ phản hồi: {emoji}]' if emoji else ''
        lines.append(f'[{stamp}] {speaker}: {words}{reaction}')
    return lines


def scan_context(key, ctx, now):
    """The CONTEXT block of a scan turn with tools: the owner's clock, profile and memory, what
    they just talked about (conversation logs), the newest private-chat messages (proactive ones
    and the owner's reactions marked) and the follow-ups the assistant scheduled. Every part is
    capped and a part that fails is left out. Data, not orders."""
    brain = host._pulse_brain_of(key)
    clock = datetime.fromtimestamp(float(now), tz=localefmt.tz())
    sections = [
        "## Giờ hiện tại của chủ\n"
        f"{WEEKDAY_NAMES[clock.weekday()]}, {clock.strftime('%d/%m/%Y %H:%M')} "
        f"({localefmt.ten_tz()})"
    ]
    memory_folder = []

    def add(label, build):
        try:
            text = build()
        except Exception as exc:  # noqa: BLE001
            print(f'[pulse ctx {label}] {type(exc).__name__}: {exc}', file=sys.stderr)
            return
        if text:
            sections.append(text)

    def memory():
        memory_folder.append(host._brain_memory_dir(brain))
        index = memory_folder[0] / 'MEMORY.md'
        text = index.read_text(encoding='utf-8') if index.exists() else ''
        if not text.strip():
            return ''
        return ("## Bộ nhớ về chủ (chỉ mục)\n"
                + host._fit_memory_index(text, CONTEXT_MEMORY_CHARS))

    def talk():
        logs = []
        for day in (clock - timedelta(days=1), clock):
            log = memory_folder[0] / 'conversations' / f"{day.strftime('%Y-%m-%d')}.md"
            if log.exists():
                body = log.read_text(encoding='utf-8', errors='replace')
                logs.append(f"\n# {day.strftime('%d/%m')}\n{body}")
        text = ''.join(logs).strip()
        if not text:
            return ''
        return ("## Chủ vừa trao đổi với Naota (hôm qua và hôm nay, phần cuối)\n<chat_data>\n"
                f"{text[-CONTEXT_TALK_CHARS:]}\n</chat_data>")

    def chat():
        session_id, _slug = host._pulse_dm_session(key)
        lines = _dm_lines(key, session_id) if session_id else []
        if not lines:
            return ''
        joined = '\n'.join(lines)
        return f"## Chat riêng gần đây giữa bạn và chủ\n<chat_data>\n{joined}\n</chat_data>"

    def followups():
        db = host._pulse_store()
        due = agent_pulse.pending_followups(db, key, ctx) if db is not None else []
        if not due:
            return ''
        rows = (f"- #{row['id']} {localefmt.format_ts(float(row['due_at']), '%d/%m %H:%M')}: "
                f"{row.get('note') or ''}" for row in due)
        return "## Mốc bạn đã hẹn (đang chờ)\n" + '\n'.join(rows)

    add('profile', lambda: memory_control.profile_block().strip())
    if brain:
        add('memory', memory)
    if memory_folder:
        add('talk', talk)
    add('dm', chat)
    add('followups', followups)
    return '\n\n'.join(sections)


def propose(key, ctx, item, src):
    """A sourced proposal for the owner or the team leader: in a team a message carrying
    `proposal` (with its Create job button), in a private chat a proposal message. The job itself
    is never created here."""
    title, brief = item['title'], item.get('brief') or ''
    if not str(ctx).startswith(TEAM_PREFIX):
        text = localefmt.chu(f'Đề xuất: {title}\n{brief}\n(Nguồn: {src})',
                             f'Proposal: {title}\n{brief}\n(Source: {src})')
        return host._pulse_post(key, ctx, text, {'pulse_source': src})
    if host._pulse_team_live(key, ctx) is None:
        return None
    card = {'proposal': {'title': title, 'brief': brief or title}, 'pulse_source': src,
            'proactive': True}
    return host._pulse_post(key, ctx, f'{title}\n{brief}'.strip(), card)


def _decide_team_proposal(team, proposal, decision):
    if proposal.get('message_id') is None:
        raise ValueError('đề xuất không gắn tin của nhóm')
    runner = host._TEAM_API.runner()
    message_id = int(proposal['message_id'])
    try:
        if decision == 'accepted':
            task_id = runner.accept_proposal(team['team_id'], message_id)
            host._TEAM_API.kick()
            return {'task_id': task_id}
        runner.reject_proposal(team['team_id'], message_id)
    except team_api.TeamError as refusal:
        raise ValueError(str(refusal))
    return {'rejected': True}


def proposal_action(prop, decision):
    """The owner decides a scan proposal from the Pulse panel. A team's proposal goes through the
    team's own card (Create job queues it in the team's shared queue, Skip rejects it), and the
    team runner records the signal. In a private chat an accepted proposal becomes an assigned
    job like the Assign button (Kanban, reported to the private chat, one per proposal) and
    records +0.6; a rejection records -0.4."""
    team = host._pulse_team(str(prop['context_ref']))
    if team is not None:
        return _decide_team_proposal(team, prop, decision)
    db = host._pulse_store()
    if decision == 'rejected':
        decided = agent_pulse.decide_proposal(db, prop['id'], 'rejected', by='owner')
        return decided and {'rejected': True}
    agent_key = prop['agent_key']
    found = host._pulse_registration(agent_key)
    if found is None:
        raise ValueError('trợ lý không còn')
    root, slug = found['brain_id'], found['slug']
    session_id = prop.get('session_id') or host._pulse_dm_session(agent_key)[0]
    name = (host._team_agent_info(root, agent_key) or {}).get('name') or slug
    task_id = host.tasks_feature.enqueue(
        root, agent_jobs.assign_title(name, prop['title']),
        agent_jobs.brief(f"{prop['title']}\n{prop.get('brief') or ''}".strip()),
        chat_id=host.WEB_CHAT_PREFIX + str(session_id),
        idempotency_key=agent_jobs.assign_key(agent_key, slug, f"pp{prop['id']}"),
        dedupe_title=False)
    agent_pulse.decide_proposal(db, prop['id'], 'accepted', by='owner', task_id=str(task_id or ''))
    return {'task_id': task_id}


def send(key, ctx, text, meta):
    labels = {'proactive': True, 'pulse_source': meta.get('source_ref') or '',
              'decision_id': meta.get('decision_id')}
    if meta.get('kind'):
        labels['kind'] = meta.get('kind')
    if meta.get('did'):
        labels['did'] = list(meta.get('did'))
    return host._pulse_post(key, ctx, text, labels)


def notify(key, ctx, text):
    label = localefmt.chu('Nhịp trợ lý', 'Assistant pulse')
    host._pulse_on_loop(host._bo_vao_hom_thu('', text, kind='report', label=label, source='pulse'))


def interacted(p):
    """Did the owner engage after a proactive message (6.1, 6.2): a reaction on it, or a later
    owner message in the same context."""
    sessions = host.get_store()
    message_id = int(p['message_id'])
    team = host._pulse_team(str(p['context_ref']))
    if team is not None:
        session_id = team['session_id']
        if host._TEAM_API.teams().reaction_of(session_id, message_id, 'owner'):
            return True
        later = sessions.team_messages_after(session_id, message_id, 50)
        return any(msg.get('author_kind') == 'owner' for msg in later)
    session_id = p.get('session_id') or ''
    if not session_id:
        return False
    if sessions.dm_reaction_of(session_id, message_id):
        return True
    return any(msg.get('role') == 'user' and int(msg.get('id') or 0) > message_id
               for msg in sessions.get_messages(session_id))


# ---- the tick ----

def _host_deps():
    """The tick's hooks, read from main.py when the host is built (tests reset HOST_SLOT after
    replacing one). The engine and the judge cap are looked up on every call."""
    return agent_pulse_host.PulseHostDeps(
        store=host._pulse_store, agents=host._pulse_agents, contexts=host._pulse_contexts,
        busy=host._pulse_busy, busy_snapshot=host._pulse_busy_snapshot,
        try_busy=host._pulse_try_busy, release_busy=host._pulse_release_busy,
        opportunities=host._pulse_opportunities, persona=host._pulse_persona,
        engine_for=lambda key, ctx, purpose: host._pulse_engine_for(key, ctx, purpose),
        can_enqueue=host._pulse_can_enqueue, enqueue=host._pulse_enqueue,
        propose=host._pulse_propose, send=host._pulse_send, notify=host._pulse_notify,
        interacted=host._pulse_interacted, project_pending=host._feedback_pulse_tick,
        brain_of=host._pulse_brain_of, judge_payload=lambda ctx: host._judge_team_payload(ctx),
        tool_scan=host._pulse_tool_scan, scan_context=host._pulse_scan_context, tz=localefmt.tz)


def pulse_host():
    """The process-wide PulseHost, built on first use."""
    if HOST_SLOT[0] is None:
        HOST_SLOT[0] = agent_pulse_host.PulseHost(_host_deps())
        # Build the judge now too: it registers the related_review / wait_unblocked handlers and
        # the sender, so reasons still waiting after a restart are served at once rather than
        # after the first team message.
        with host._failure_logged('pulse host judge'):
            host._agent_judge()
    return HOST_SLOT[0]


def _tick_paused():
    flags = (os.environ.get('NAOTA_PULSE_TICK_PAUSED'), os.environ.get('NAOTA_RESONANCE_TICK_PAUSED'))
    return '1' in flags


async def tick():
    """The 30-second layer-3 tick, its OWN coroutine in `_scheduler_loop` (own busy flag, not
    inside `_resonance_tick`). Pending feedback is always projected; with
    NAOTA_PULSE_TICK_PAUSED=1 or NAOTA_RESONANCE_TICK_PAUSED=1 (sandbox, pilot) no schedule is
    taken."""
    if TICK_BUSY[0]:
        return
    TICK_BUSY[0] = True
    try:
        TICK_LOOP[0] = asyncio.get_running_loop()
        if _tick_paused():
            await host._feedback_pulse_tick()
        else:
            await host._learn_tick()
            await host._pulse_host().tick()
    except Exception as exc:  # noqa: BLE001
        host._report_failure('pulse tick', exc)
    finally:
        TICK_BUSY[0] = False


def _wake_log(slug, exc):
    print(f'[pulse wake dm] {slug}: {type(exc).__name__}: {exc}', file=sys.stderr)


def wake_dm(brain, slug, why='owner_message'):
    """The owner wrote to an assistant in its private chat: wake the `dm:<agent_key>` pulse
    (5.2). Nothing happens without a store.

    Called at the end of a chat turn, on the event loop: the store work (a BEGIN IMMEDIATE
    transaction that may wait up to 10 seconds on a busy store) runs on a worker thread and the
    turn does not wait for it (review T3 P P2-3). Outside an event loop it runs inline."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return wake_dm_now(brain, slug, why)
    try:
        job = asyncio.ensure_future(asyncio.to_thread(wake_dm_now, brain, slug, why))
    except Exception as exc:  # noqa: BLE001
        _wake_log(slug, exc)
        return None
    WAKE_JOBS.add(job)
    job.add_done_callback(WAKE_JOBS.discard)
    return None


def wake_dm_now(brain, slug, why='owner_message'):
    try:
        db = host._pulse_store()
        row = db.agent(host._brain_key(brain), slug) if db is not None else None
        if row and row.get('status') == 'active' and row.get('enabled'):
            agent_pulse.wake(db, row['agent_key'], f"dm:{row['agent_key']}", why)
    except Exception as exc:  # noqa: BLE001
        _wake_log(slug, exc)


# ---- which messages an assistant wrote (the "seen" marks of the Pulse panel) ----

def _seen_in_team(ref, sessions, ids):
    team = host._pulse_team(ref)
    if team is None:
        return []
    session_id = team['session_id']
    seen = []
    for raw_id in ids:
        msg = sessions.team_message(session_id, int(raw_id))
        if msg and msg.get('author_kind') == 'agent' and msg.get('author_ref'):
            seen.append((ref, int(raw_id), msg['author_ref'], session_id))
    return seen


def _session_agent_key(session_id, session, slug):
    db = host._pulse_store()
    if db is None:
        return None
    pin = db.session_pin(session_id)
    if pin:
        row = db.agent_any(pin['agent_key'])
    else:
        row = db.agent(host._brain_key(session.get('brain')), slug)
    return (row or {}).get('agent_key')


def seen_resolve(ctx, ids, session_id):
    """Keep only ASSISTANT messages inside Naota: team messages an assistant wrote, replies in an
    `agent:<slug>` session. Returns (normalised context, message id, agent_key, session id)."""
    sessions = host.get_store()
    ref = str(ctx or '')
    if ref.startswith(TEAM_PREFIX):
        return _seen_in_team(ref, sessions, ids)
    if ref.startswith('session:'):
        session_id = ref[len('session:'):]
    else:
        session_id = str(session_id or '')
    session = sessions.get_session(session_id) if session_id else None
    persona_of = workflow_chat_glue.partner_of(session or {}) if session else None
    if not persona_of or persona_of[0] != 'agent':
        return []
    agent_key = _session_agent_key(session_id, session, persona_of[1])
    if not agent_key:
        return []
    own = f'dm:{agent_key}'
    if ref.startswith('dm:') and ref != own:
        return []
    seen = []
    for raw_id in ids:
        msg = sessions.message_row(session_id, int(raw_id))
        if msg and msg.get('role') == 'assistant':
            seen.append((own, int(raw_id), agent_key, session_id))
    return seen


# ---- the judge part of an assistant card (T3 part J) ----

def _judge_key(root, slug):
    if not host._agent_md_path(root, slug) or not host._resonance_db_present():
        return None
    row = host._resonance_store().agent(root, slug)
    if row and row.get('status') == 'active':
        return row['agent_key']
    return None


def _judge_refusal(message_vi, message_en, status):
    return JSONResponse({'ok': False, 'error': localefmt.chu(message_vi, message_en)},
                        status_code=status)


def register_judge_routes(app, labels):
    """Mount the two judge routes where main.py used to define them (routes/__init__.py, rule 2).
    `labels` are the correction labels the judge store accepts (agent_judge_store.LABELS)."""

    @app.get('/agents/{slug}/judge')
    async def agent_judge_view(slug: str, brain: str = "brain", context_ref: str = ""):
        """The "judge" part of an assistant card (also part of part P's `GET /agents/{slug}/pulse`): where it applies,
        thresholds per context, recent speak/wait/silent decisions (silent ones without a message too).
        `context_ref` narrows it to one context (a team member row)."""
        root = host._brain_key(brain)

        def view():
            agent_key = _judge_key(root, slug)
            if not agent_key:
                empty = {'name': 'judge', 'agent_key': '', 'contexts': [], 'waits': [],
                         'changes': []}
                return {'ok': True, 'judge': empty}
            shown = host._judge_view_for(agent_key, root)
            if context_ref:
                shown['contexts'] = [
                    item for item in shown['contexts'] if item['context_ref'] == context_ref]
            return {'ok': True, 'judge': shown}

        return await asyncio.to_thread(view)

    @app.post('/agents/{slug}/judge/label')
    async def agent_judge_label(slug: str, request: Request, brain: str = "brain"):
        """Correction buttons in the decision history: "should have spoken" (`should_speak`) / "should have stayed
        quiet" (`should_silent`), or an empty `label` to clear it. Only decisions of THIS assistant; grants nothing.
        The page reports success only on 200."""
        root = host._brain_key(brain)
        body = await host._json_dict_or_empty(request)
        try:
            decision_id = int(body.get('decision_id'))
        except (TypeError, ValueError):
            return _judge_refusal('Thiếu mã quyết định', 'Missing decision id', 400)
        label = str(body.get('label') or '')
        if label and label not in labels:
            return _judge_refusal('Nhãn không hợp lệ', 'Invalid label', 400)

        def save():
            agent_key = _judge_key(root, slug)
            db = host._agent_judge_store(create=False)
            found = None
            if agent_key and db is not None:
                found = db.get_decision(decision_id)
            if found is None or found.get('agent_key') != agent_key:
                return _judge_refusal('Không có quyết định này', 'No such decision', 404)
            outcome = host._agent_judge().label(decision_id, label or None, 'owner',
                                                source='history')
            if not outcome.get('ok'):
                return _judge_refusal('Không ghi được nhãn', 'Could not save the label', 409)
            return {'ok': True, 'effect': outcome.get('effect') or '',
                    'decision': outcome.get('decision')}

        return await asyncio.to_thread(save)


def _agent_listed(root, slug):
    return host._agent_md_path(root, slug) is not None


def _agent_key_of(root, slug):
    return host._agent_jobs_key(root, slug)


def route_deps(deps_type):
    """What the pulse routes of agent_pulse_host.py get (`deps_type` is its PulseRouteDeps). The
    store and the seen-resolver are main.py's names as they are now; the other hooks look main.py
    up again on every call."""
    return deps_type(
        brain_key=forward(host, '_brain_key'),
        agent_exists=_agent_listed,
        agent_key=_agent_key_of,
        store=host._pulse_store,
        seen_resolve=host._pulse_seen_resolve,
        proposal_action=lambda proposal, decision: host._pulse_proposal_action(proposal, decision),
        contexts=forward(host, '_pulse_contexts'),
    )
