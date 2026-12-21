"""What an assistant learns, and the hooks around it (T3 part L; design 4.4, 6.4, 8, 9).

agent_review.py reviews reactions and runs self-reviews; agent_learned.py is the Learned tab of
an assistant on the Partners page; memory_chat.py and project_context.py let a chat turn read and
change lessons and project notes; inbox_agent_chat.py is "Bàn với Agent" in the inbox. main.py
wires each of them at its old place. This module holds the host functions those wires call:
delivering a review's new message, the engine of a learning turn, the learning tick, the turn
being served right now, and how an inbox discussion reaches the agent.

main.py hands its namespace over in `wire()`; every main-family name is read through `host` when
it is used, so a test that replaces `main.<name>` (`_pulse_dm_session`, `_pulse_on_loop`,
`_pulse_engine_for`, `_tg_answer`...) reaches this code too.
"""
import asyncio
import os
from pathlib import Path

import agent_lessons
import agent_review
import config as cfgmod
import naota_core
import turn_context
from team_host import MainNames

host = MainNames()

# Whether the review sender is hooked into the judge yet: [bool].
SENDER_HOOKED = [False]
# Either flag set to "1" stops a learning turn before any engine is built (tests set the first).
ENGINE_BLOCKERS = ('NAOTA_NO_REAL_JUDGE_ENGINE', 'NAOTA_NO_REAL_REVIEW_ENGINE')


def wire(namespace):
    """Read main.py's names from `namespace` (its globals()) from now on."""
    host.names = namespace


# ---- the new message of a reaction review ----

def _review_labels(meta):
    return {'proactive': True, 'review': meta.get('review') or '',
            'pulse_source': meta.get('source_ref') or '', 'decision_id': meta.get('decision_id')}


def _send_to_team(key, ctx, text, meta):
    team = host._pulse_team_live(key, ctx)
    if not team:
        # out of the team, or the team is paused or archived: post nothing (review T3 P P2-1)
        return None
    sessions = host.get_store()
    session_id = team['session_id']
    message_id, _ = sessions.append_team_message(
        session_id, 'assistant', text, author_kind='agent', author_ref=key,
        reply_to=meta.get('reply_to'), meta=_review_labels(meta))
    message = sessions.team_message(session_id, message_id)
    if message and host._TEAM_API.exists():
        message = host._TEAM_API.runner().message_view(team, message)
    host._pulse_on_loop(host._CHAT_RUNTIME.publish(
        {'type': 'team_message', 'team_id': team['team_id'], 'message': message}))
    return {'session_id': session_id, 'message_id': message_id}


def owns_dm_session(sessions, session_id, key):
    """Whether session `session_id` is the private chat of assistant `key`: pinned to it, or not
    pinned at all and on its `agent:<slug>` channel."""
    try:
        session = sessions.get_session(session_id)
        if not session:
            return False
        pin = host._resonance_store().session_pin(session_id)
        if pin:
            return pin.get('agent_key') == key
        found = host._pulse_registration(key)
        return found is not None and session.get('channel') == f"agent:{found['slug']}"
    except Exception:  # noqa: BLE001 - a session that cannot be read is nobody's private chat
        return False


def send(key, ctx, text, meta):
    """A NEW message from a reaction review (`ask_back` / `revise`) once the judge said `speak`.
    In a team it is the assistant's reply to the message that got the reaction; in a private
    chat, the assistant's message in its own chat (like a proactive pulse message)."""
    if str(ctx).startswith('team:'):
        return _send_to_team(key, ctx, text, meta)
    if str(ctx) != f'dm:{key}':
        return None
    # Private chat (review T3 L P2-2): the message answers the exact message that got the
    # reaction, so it goes into the session holding that one (not the report session), with
    # `reply_to` and the review mark. When that session is gone, or is not this assistant's
    # private chat, the report session is used, as for a proactive pulse message.
    sessions = host.get_store()
    session_id = str(meta.get('session_id') or '')
    if session_id and not owns_dm_session(sessions, session_id, key):
        session_id = ''
    session_id = session_id or host._pulse_dm_session(key)[0]
    if not session_id:
        return None
    message_id = sessions.append_message(session_id, 'assistant', text)
    if meta.get('reply_to') is not None:
        sessions.set_message_reply(session_id, message_id, int(meta.get('reply_to')))
    sessions.update_team_message_meta(session_id, message_id, _review_labels(meta))
    found = host._pulse_registration(key)
    host._pulse_on_loop(host._bo_vao_hom_thu(
        host.WEB_CHAT_PREFIX + str(session_id), text, kind='report',
        label=found['slug'] if found else '', source='pulse'))
    return {'session_id': session_id, 'message_id': message_id}


def judge_team_payload(ctx):
    """A team's `judge_daily` for judging proactive messages (P's `say` scans, L's `ask_back` /
    `revise`). Read through `runner._judge_caps` so full authority overrides it exactly as for the
    team's own judge batch (None means no limit). Private chats get {}."""
    team = host._pulse_team(ctx)
    if not team:
        return {}
    try:
        caps = host._TEAM_API.runner()._judge_caps(team)
    except Exception as exc:  # noqa: BLE001
        host._report_failure('judge team payload', exc)
        caps = {'judge_daily': (team.get('caps') or {}).get('judge_daily', 40)}
    return {'judge_daily': caps.get('judge_daily')}


def judge_payload(ctx):
    return host._judge_team_payload(ctx)


def legacy(key):
    """Older lessons without a scope in the assistant's MEMORY.md (shown, never migrated alone)."""
    found = host._pulse_registration(key)
    if not found:
        return []
    return agent_lessons.legacy_lessons(host._agent_memory(found['brain_id'], found['slug']))


def engine_for(key, ctx, purpose):
    """The engine of reaction reviews and self-reviews, on the text-only contract of scan turns.
    Test guard: with NAOTA_NO_REAL_JUDGE_ENGINE=1 (tests/python/_paths.py sets it for EVERY test)
    or NAOTA_NO_REAL_REVIEW_ENGINE=1 it raises BEFORE any engine is built, so the turn is refunded
    and no model is called. A test that needs a learning turn gives ReviewHost a fake engine."""
    if any(os.environ.get(flag) == '1' for flag in ENGINE_BLOCKERS):
        raise RuntimeError('engine thật của lượt học bị chặn (môi trường test)')
    return host._pulse_engine_for(key, ctx, purpose)


# ---- the turn being served now (turn_context) ----

def bound_turn_value(name):
    return (turn_context.current() or {}).get(name)


def bound_turn_team_chat():
    if bound_turn_value('kenh') != 'team':
        return ''
    return str(bound_turn_value('chat_id') or '')


# ---- memory and lessons ----

def memory_chat_agents(root):
    listed = [{'slug': item.get('slug'), 'name': item.get('name')}
              for item in host.agents_index(root, kem_prompt=False)]
    return listed + [{'slug': naota_core.SLUG, 'name': naota_core.NAME}]


def assistant_memory_file(root, slug):
    return host._brain_memory_dir(root) / 'agents' / slug / 'MEMORY.md'


def register_sender():
    """Hook the review sender into part J's judge (`register_sender`) for messages the judge held
    and released later. The judge is built lazily, so every tick tries again until it holds."""
    if SENDER_HOOKED[0]:
        return
    try:
        import agent_judge  # part J; older installs may not have it
        judge_ready = getattr(agent_judge, 'default', None) and agent_judge.default() is not None
        if judge_ready:
            agent_judge.register_sender(agent_review.default().on_judge_send)
            SENDER_HOOKED[0] = True
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001
        host._report_failure('learn sender', exc)


async def tick():
    """Runs before P's tick: refreshes the labels of observation windows (6.4) and checks the
    self-reviews that are due (8.3). Code only; model turns run in their own task."""

    def assistants():
        if host._pulse_store() is None:
            return None
        return host._pulse_agents()

    with host._failure_logged('learn tick'):
        host._learn_register_sender()
        reviewer = agent_review.default()
        # the tick runs on the event loop, so the store is read on a worker thread (GOAL 10)
        rows = await asyncio.to_thread(assistants)
        if reviewer is not None and rows is not None:
            await reviewer.tick(agents=[row['agent_key'] for row in rows])


def agent_file_present(root, slug):
    return bool(host._agent_md_path(root, slug))


# ---- "Bàn với Agent" in the inbox ----

async def inbox_answer(text, meta, progress, agent, sid):
    return await host._tg_answer(text, meta=meta, progress=progress, channel='inbox', agent=agent,
                                 phien_kho=sid or '')


def inbox_agent_file(root, slug):
    found = host._agent_md_path(root, slug)
    return host._read_md(found) if found is not None else None


def inbox_agent_mode(root, slug):
    """What a turn with this agent runs on when the panel chose nothing: the agent's model (or the
    main model it follows) at its own effort, chosen the way `_tg_answer` and
    `_bot_turn_reasoning` do."""
    chosen = host._model_cua_agent(root, slug)
    if not chosen:
        main_model = host._effective_main({'model': cfgmod.read_settings().get('model', {})})
        chosen = {'provider': main_model.get('provider') or '',
                  'model': main_model.get('model') or ''}
    effort = host.AGENT_REASONING_DEFAULT
    try:
        effort = host._agent_reasoning(host._read_md(host._agents_dir(root) / f'{slug}.md')[0])
    except Exception:  # noqa: BLE001 - an unreadable file keeps the default level
        pass
    return {'provider': chosen.get('provider') or '', 'model': chosen.get('model') or '',
            'reasoning': effort}


def inbox_staged_file(path):
    """The resolved path of a file the panel's + uploaded (`/upload` writes straight into
    STAGING), or ''."""
    try:
        target = Path(str(path or '')).resolve()
        if target.parent == Path(host.STAGING).resolve() and target.is_file():
            return str(target)
    except (OSError, ValueError):
        pass
    return ''


def inbox_turn_session(chat_key, agent):
    kept = host._TG_SESS.get(host._agent_sess_key(chat_key, agent)) or {}
    return str(kept.get('sid') or '')
