"""The chat box's WebSocket: what one open page sends in, and the turns it starts.

A connection is only a listener. `_chat_socket` greets the page, then reads frames until the page
goes away: small control actions (ping, stop, steer, resume...) are answered on the spot, and a
message becomes a background job of the chat runtime, so a closed or reloaded tab never stops a
turn. The turn functions (`run_turn`, `run_workflow_turn`, `run_voice_turn`, `_voice_bg_task`) and
the openers of turns Naota starts by itself are closures of the connection.

Two constraints shape this file:

* Tests lift several of those closures (and the receive loop itself) out of the source with `ast`
  and run them against stub globals. Their names, their order and the free names each one reaches
  must therefore stay as they are; a new helper inside one of them is defined in its own body.
* Everything that belongs to main.py comes through `ChatSocketDeps`. `_chat_socket` binds those
  entries to the very local names the closures use, and an object main.py owns (the chat runtime,
  the context runtime, the task board) is wrapped in `_Current`, which looks it up on main again on
  every use. A test that swaps `main._CHAT_RUNTIME` or patches `main._brain_root` is still the one
  reached.

A connection never owns a turn. While a turn is running the receive loop is never blocked, so Stop,
steer and ping still reach the running turn. Naota keeps every running job in the chat runtime:
that is how a reloaded page finds a turn already running, and how Naota Gate watches one it did not
start. When the page goes away the loop ends without a break out of anything running; each running
job stores its own result, so what ran while nobody watched (a turn that ran out of quota and was
run again, a job Naota started by itself) is in the history next time Naota is opened. Every job
is registered with the trace_id pair (task, step) of its context trace, and the running turn ends
on its own. Nothing here guarantees the order across chats: each one is its own strand."""

import asyncio
import json
import sys
import time
import uuid
from typing import Any, Callable, NamedTuple

from fastapi import WebSocketDisconnect

import brain_label
import channel_context
import chat_recall
import config as cfgmod
import context_runtime
import lang as lang_mod
import limit_resume
import localefmt
import luot_dang_chay
import nghe_sua
import steer_inbox
import tien_trinh_nen
import turn_context
import turn_ledger
import ui_bridge
import ui_targets
import voice_brain
import voice_turn_protocol
import warm_pool
import workflow_chat


class ChatSocketDeps(NamedTuple):
    """The parts of main.py the chat socket uses. main passes lambdas that look the name up when
    called, never the function itself."""

    # objects owned by main.py, fetched again on every use (see _Current)
    get_store: Callable[[], Any]
    chat_runtime: Callable[[], Any]
    context_runtime: Callable[[], Any]
    tasks_feature: Callable[[], Any]
    tg_sessions: Callable[[], dict]
    followup_depth: Callable[[], dict]
    followup_openers: Callable[[], dict]
    web_chat_prefix: Callable[[], str]
    voice_bg_timeout: Callable[[], float]
    # brains
    brain_root: Callable
    brain_key: Callable
    brain_keys: Callable
    brain_ui_value: Callable
    same_brain: Callable
    # the turn engine and its bookkeeping
    turn_frames: Callable
    chat_turn: Callable
    run_chat_turn: Callable
    chat_greeting: Callable
    chat_report_failure: Callable
    engine_outcome_reset: Callable
    engine_outcome_turn: Callable
    engine_outcome_exception: Callable
    engine_outcome_pop: Callable
    record_quality_shadow: Callable
    persist_turn: Callable
    persist_limit_notice: Callable
    stop_web_chat: Callable
    cancel_all: Callable
    # who speaks, and Resonance
    resonance_turn_agent: Callable
    resonance_after_turn: Callable
    session_assistant: Callable
    # models of a chat
    chat_provider_for_session: Callable
    pin_to_stamp: Callable
    # notices back to a chat or the bell
    long_turn_notice: Callable
    report_to_origin: Callable
    push_to_chat: Callable
    job_block: Callable
    # workflows
    workflow_turn: Callable
    open_workflow_block: Callable
    # the fast voice lane
    voice_skip_notice: Callable
    voice_brain_conf: Callable
    voice_ask_naota: Callable
    keep_voice_job: Callable
    cancel_voice_jobs: Callable


_wired: list = []  # the ChatSocketDeps handed to configure(), the latest one wins


def configure(deps: ChatSocketDeps) -> None:
    """Called once by main.py, right where the chat socket used to be defined."""
    _wired.append(deps)


class _Current:
    """Stands in for one object of main.py and fetches it again on every attribute read or item
    write, so the socket always talks to whatever main holds at that moment."""

    __slots__ = ('_fetch',)

    def __init__(self, fetch: Callable[[], Any]):
        object.__setattr__(self, '_fetch', fetch)

    def __getattr__(self, name):
        return getattr(self._fetch(), name)

    def __setitem__(self, key, value):
        self._fetch()[key] = value


def _forward(field: str) -> Callable:
    # a module-level stand-in for one ChatSocketDeps entry, resolved at call time
    def call(*args, **kwargs):
        return getattr(_wired[-1], field)(*args, **kwargs)

    call.__name__ = field
    return call


# Eight entries keep main.py's Vietnamese names inside the closures, because tests lift those
# closures and stub exactly these names. `_chat_socket` takes them in with an import alias from
# the English objects below, so this file still defines nothing under a Vietnamese name.
followup_depth = _Current(lambda: _wired[-1].followup_depth())
followup_openers = _Current(lambda: _wired[-1].followup_openers())
long_turn_notice = _forward('long_turn_notice')
report_to_origin = _forward('report_to_origin')
open_workflow_block = _forward('open_workflow_block')
voice_skip_notice = _forward('voice_skip_notice')
keep_voice_job = _forward('keep_voice_job')
cancel_voice_jobs = _forward('cancel_voice_jobs')


# Messages typed while a turn ran: page reference -> (chat, stored message id, text). What "take it
# back" needs to remove the message from the history. The newest TYPED_KEPT are remembered.
TYPED_KEPT = 200
_typed: dict[str, tuple[str, int, str]] = {}


def remember_typed(page_ref: str, chat_sid: str, message_id: Any, text: str) -> None:
    if page_ref and message_id:
        _typed[page_ref] = (chat_sid, int(message_id), text)
        while len(_typed) > TYPED_KEPT:
            _typed.pop(next(iter(_typed)))


def keep_cut_answer(store, chat_sid: str, text: str) -> None:
    """Store what a turn had written when "Send now" cut it, unless its whole answer is in already."""
    written = str(text or '')
    opened = written.rfind('<!--')
    if opened >= 0 and '-->' not in written[opened:]:
        written = written[:opened]  # a control block cut in half would show as text
    written = written.strip()
    if not written:
        return
    rows = store.get_messages(chat_sid)
    last = rows[-1] if rows else {}
    if last.get('role') == 'assistant' and str(last.get('content') or '').startswith(written):
        return
    store.append_message(chat_sid, 'assistant', written)


async def waiting_message_action(action, payload, runtime, store, cancel_engine, tell) -> None:
    """The X and "Send now" next to a message still waiting for the running turn.

    `tell` sends the page that asked its answer: `steer_recalled` with `ok` (False: a turn has the
    message already), or `steer_cut` with `ok` (False with `why`: "read" when the turn has it, "busy"
    when this kind of turn cannot be cut, as a workflow run is)."""
    chat_sid = str(payload.get('session_id') or '').strip()
    page_ref = str(payload.get('client_id') or '')[:40]
    try:
        steer_id = int(payload.get('steer_id') or 0)
    except (TypeError, ValueError):
        steer_id = 0
    inbox = steer_inbox.INBOX
    reply = {'session_id': chat_sid, 'client_id': page_ref, 'steer_id': steer_id}
    if action == 'steer_recall':
        taken = inbox.recall(chat_sid, steer_id) is not None if steer_id else (
            inbox.unshelve(page_ref, chat_sid))
        typed = _typed.pop(page_ref, None) if taken else None
        if typed and typed[0] == chat_sid:
            await asyncio.to_thread(store.take_back_message, *typed)
        await tell({'type': 'steer_recalled', 'ok': bool(taken), **reply})
        return
    job = runtime.get_job(chat_sid)
    if not steer_id or not inbox.holds(chat_sid, steer_id) or job is None:
        waits = not steer_id and job is not None
        why = 'busy' if waits else 'read'
        await tell({'type': 'steer_cut', 'ok': False, 'why': why, **reply})
        return
    # The page hears it first: the closing frames of the cut turn follow at once.
    await tell({'type': 'steer_cut', 'ok': True, **reply})
    if inbox.holds(chat_sid, steer_id) and runtime.get_job(chat_sid) is job:
        job.cut_short(inbox.waiting(chat_sid))
        cancel_engine(job.tag)


def _decode_frame(raw: str) -> dict | None:
    """A frame from the page as a dict, or None for anything else. The page only ever sends JSON
    objects, so text that does not parse, or parses to a list or a number, is ignored."""
    try:
        frame = json.loads(raw)
    except ValueError:
        return None
    return frame if isinstance(frame, dict) else None


async def _chat_socket(ws):
    """The receive loop of the chat box, for one connection.

    Naota Gate (`chat_bridge`) reaches this same function with a virtual connection, so a message
    from ChatGPT or Claude streams to every tab, can be stopped and is stored and learned from like
    one the owner typed. The sign-in check is done by the endpoint in front of it: only code inside
    this process can call it directly."""
    host = _wired[-1]
    # Names below are exactly the ones the closures use (and the ones tests stub).
    _CHAT_RUNTIME = _Current(host.chat_runtime)
    _CONTEXT_RUNTIME = _Current(host.context_runtime)
    tasks_feature = _Current(host.tasks_feature)
    _TG_SESS = _Current(host.tg_sessions)
    from chat_socket import (
        followup_depth as _DO_SAU_NOI_TIEP,
        followup_openers as _NOI_TIEP_WEB,
        cancel_voice_jobs as huy_viec_nen_giong,
        keep_voice_job as _nho_viec_nen_giong,
        long_turn_notice as _bao_luot_dai_xong,
        open_workflow_block as _khoi_quy_trinh_mo,
        report_to_origin as _bao_ve_khung_goc,
        voice_skip_notice as _bao_lan_nhanh_bo_qua,
    )
    WEB_CHAT_PREFIX = host.web_chat_prefix()
    VOICE_BG_TIMEOUT = host.voice_bg_timeout()
    _brain_root, _brain_key, _brain_keys = host.brain_root, host.brain_key, host.brain_keys
    _brain_ui_value, _cung_brain = host.brain_ui_value, host.same_brain
    _TurnFrames, _ChatTurn, _run_chat_turn = host.turn_frames, host.chat_turn, host.run_chat_turn
    _engine_outcome_reset = host.engine_outcome_reset
    _engine_outcome_turn = host.engine_outcome_turn
    _engine_outcome_exception = host.engine_outcome_exception
    _engine_outcome_pop = host.engine_outcome_pop
    _record_quality_shadow = host.record_quality_shadow
    _persist_turn, _persist_limit_notice = host.persist_turn, host.persist_limit_notice
    _stop_web_chat, cancel_all = host.stop_web_chat, host.cancel_all
    _resonance_turn_agent = host.resonance_turn_agent
    _resonance_after_turn = host.resonance_after_turn
    _session_assistant = host.session_assistant
    _chat_provider_for_session, _pin_to_stamp = host.chat_provider_for_session, host.pin_to_stamp
    push_to_chat, job_block, run_workflow = host.push_to_chat, host.job_block, host.workflow_turn
    _voice_brain_conf, _voice_ask_naota = host.voice_brain_conf, host.voice_ask_naota

    # The page's turns belong to the chat runtime, not to this connection: closing the tab leaves
    # them running and the next connection is handed a snapshot to watch or stop them.
    conn_tag = f'chat:{uuid.uuid4().hex[:8]}'
    client_id = uuid.uuid4().hex
    _real_ws = ws  # turns write through frames named after their own chat, not straight here
    store = host.get_store()
    # Several chats answer side by side on this one socket, each turn a task of its own; the lock
    # keeps their frames from interleaving mid-write.
    writing = asyncio.Lock()

    async def send_client(obj):
        # A page that has gone away simply misses the frame; the turn itself carries on.
        try:
            frame = json.dumps(obj)
            async with writing:
                await ws.send_text(frame)
        except Exception:  # noqa: BLE001
            pass

    def _drop_client():
        # The runtime gave up on a page stuck for chat_runtime.STUCK_S. Closing the socket makes the
        # page dial again and catch up from `hello`.
        asyncio.ensure_future(ws.close(code=1011))

    _CHAT_RUNTIME.add_client(client_id, send_client, _drop_client)
    await send_client(host.chat_greeting(conn_tag))

    async def send_raw(frame):
        # to every open page, through the runtime
        await _CHAT_RUNTIME.publish(voice_turn_protocol.frame(frame))

    async def _message_failed(payload, failure):
        await host.chat_report_failure(send_client, payload, failure)

    def warn(line):
        print(line, file=sys.stderr)

    try:

        async def _do_turn(
            conv_sid, user_message, brain, turn_tag, runtime_trace=None, has_attachments=False,
            resume_attempt=0, user_mid=0, user_text=None, _task_skills=None, _turn_token=None,
            _route=None, _tried=(), _hops_left=0, effort=''):
            """Run the engine once for a turn (_run_chat_turn). `effort` overrides the card's level
            for this turn only. `_route`, `_tried` and `_hops_left` are set when run_turn retries
            the same turn on the next route after an early quota error (_chat_next_route); with 0
            hops left the engine never hands over again."""
            frames = _TurnFrames(conv_sid, runtime_trace)
            turn = _ChatTurn(
                frames, store, conv_sid, brain, user_message, turn_tag, runtime_trace,
                has_files=has_attachments, resume_attempt=resume_attempt, user_mid=user_mid,
                user_text=user_text, task_skills=_task_skills, turn_token=_turn_token,
                route=_route, tried=_tried, hops_left=_hops_left, effort=effort,
                start_resumed=_start_resumed_turn)
            return await _run_chat_turn(turn)

        async def run_turn(
            conv_sid, user_message, brain, turn_tag, runtime_trace=None, has_attachments=False,
            resume_attempt=0, user_mid=0, user_text=None, effort='', **origin):
            """A dashboard chat turn, from its first frame to `turn_done`.

            Steps: bind the trace and the speaker, prepend recalled context to what the engine
            reads, run the engine (on the next route again, three times at most, when a route was
            out of quota before it wrote anything), and close the turn the same way whether it
            succeeded, was stopped or failed. Tests exec this body by itself with stub globals, so it
            reaches only names they provide; the rest is imported here or guarded by a try.

            `goc_chat=` (in **origin) names the main chat that opened this assistant chat with a
            "/" command; its answer goes back there."""
            origin_chat = origin.pop('goc_chat', '')
            if origin:
                raise TypeError(f'run_turn: unexpected {sorted(origin)}')

            def log_failure(tag, exc):
                from sys import stderr

                print(f'[{tag}] {type(exc).__name__}: {exc}', file=stderr)

            def turn_frame(kind, **body):
                frame = {'type': kind, **body, 'session_id': conv_sid}
                frame.update(context_runtime.event_fields(runtime_trace))
                return frame

            own_task = asyncio.current_task()
            trace_binding = context_runtime.bind_trace(runtime_trace)
            # Who this turn is, for the tools it calls (A1): the owner, on the dashboard, in this
            # chat, about this message. The host resolves the chat's assistant and its authority
            # order is fixed here, so a grant given later never reaches this turn (A4). A failed
            # read gives -1, which closes the gate.
            agent_card = _resonance_turn_agent(conv_sid, brain, store.get_session)
            card_meta = agent_card or {}
            identity = turn_context.make(
                'dashboard', chat_id=conv_sid, la_chu=True, session_id=conv_sid,
                message_id=user_mid, agent=agent_card,
                authority_seq=card_meta.get('authority_seq'),
                provider=card_meta.get('provider') or '')
            # The Partners-page assistant of the chat ('' outside one), read by naota_schedule. It
            # rides as an extra key, as `bot_id` does for chatbots: turn_context.py itself is pinned
            # by the native profile evidence.
            identity["assistant"] = _session_assistant(conv_sid, brain, store.get_session)
            # May this turn use the owner's private keys (private_keys.py)? Same kind of extra key.
            try:
                import private_keys as _private_keys
                from turn_origin import SELF_STARTED_TURN as _self_started

                identity[_private_keys.TURN_FLAG] = _private_keys.turn_mark(
                    conv_sid, _self_started.get(), user_text or user_message)
            except Exception as exc:  # noqa: BLE001 - without the mark every key is refused
                log_failure('private keys', exc)
            identity_binding = turn_context.bind(identity)
            # Grounding quotes only what the person typed, never the host notes or the UI block
            # that the prompt may carry around it.
            if user_text is None:  # the typed words, without the UI block in front of them
                user_text = nghe_sua.split_ui_context(user_message)[1]
            # Context goes in front of the ENGINE's copy only; the stored message, the title and
            # the log keep the person's words. First: opening lines of the owner's other chats on
            # the same subject (chat_recall.py).
            try:
                settings_now = cfgmod.read_settings()
                if (settings_now.get('recall') or {}).get('enabled', True):
                    chat_row = await asyncio.to_thread(store.get_session, conv_sid) or {}
                    if chat_recall.allowed_channel(chat_row.get('channel')):
                        related = await asyncio.to_thread(
                            chat_recall.recall, store, user_text,
                            brain=_brain_keys(brain), current_sid=conv_sid)
                        if related:
                            user_message = chat_recall.block(related) + user_message
            except Exception as exc:  # noqa: BLE001 - recall is a bonus, never a reason to fail
                log_failure('recall', exc)
            # Then, in a chat with an assistant, the parts of its memory that match this message
            # (agent_recall.py). The import is local: lifted copies of this body have no global.
            try:
                import agent_recall as _assistant_memory

                memory_block = await _assistant_memory.turn_block(store, conv_sid, brain, user_text)
                if memory_block:
                    user_message = memory_block + user_message
            except Exception as exc:  # noqa: BLE001
                log_failure('agent recall', exc)
            started_at = time.time()
            # luot_dang_chay.py lists the running turns: work handed out with no chat_id still
            # reports here, and naota_goal learns the message id (0 makes it refuse a goal).
            running_entry = luot_dang_chay.bat_dau(f"{WEB_CHAT_PREFIX}{conv_sid}",
                                                   _brain_root(brain),
                                                   user_text=user_text, msg_id=user_mid)
            # From here on, what the owner types reaches this turn (steer_inbox.py).
            inbox_ticket = steer_inbox.INBOX.open(conv_sid, turn_tag)
            _engine_outcome_reset(conv_sid)
            from improvement_task_skill_turn import TaskSkillTurn as _TaskSkillScope

            skill_scope = _TaskSkillScope()

            async def engine_pass(route=None, tried=(), hops_left=3):
                return await _do_turn(conv_sid, user_message, brain, turn_tag, runtime_trace,
                                      has_attachments, resume_attempt=resume_attempt,
                                      user_mid=user_mid, user_text=user_text,
                                      _task_skills=skill_scope, _turn_token=identity_binding,
                                      _route=route, _tried=tried, _hops_left=hops_left,
                                      effort=effort)

            try:
                answer = await engine_pass()
                # A route out of quota before any word or tool: the same turn moves on to the
                # next route, after one line that says why (spec 6.4), at most three times.
                hops_used = 0
                while getattr(answer, 'reroute', None):
                    detour = answer.reroute
                    hops_used += 1
                    _engine_outcome_reset(conv_sid)
                    skill_scope.close()  # one task-skill scope per engine run
                    skill_scope = _TaskSkillScope()
                    await send_raw(turn_frame("reroute", content=detour['status']))
                    answer = await engine_pass(detour["route"], detour["tried"], 3 - hops_used)
                _resonance_after_turn(conv_sid, brain, user_mid, started_at, runtime_trace)
                text_answer = answer if isinstance(answer, str) else ''
                # A long turn (it waited on a render, or followed a background job) rings the bell.
                try:
                    await _bao_luot_dai_xong(conv_sid, brain, turn_tag, user_message, text_answer,
                                             time.time() - started_at)
                except Exception as exc:  # noqa: BLE001 - a missed bell never fails the turn
                    log_failure('long turn notice', exc)
                # An assistant chat opened by a "/" command answers back in the chat that called
                # it, with a link to reopen this one (the workflow rule).
                if origin_chat:
                    row_now = await asyncio.to_thread(store.get_session, conv_sid)
                    persona = workflow_chat.persona_cua_phien(row_now or {})
                    if persona:
                        # out of quota, signed out...: the chat that asked is told, not left waiting
                        unanswered = localefmt.chu(
                            'Lần này chưa trả lời được. Mở hội thoại để xem lý do.',
                            'No answer this time. Open the conversation to see why.')
                        try:
                            await _bao_ve_khung_goc(origin_chat, brain, persona[0], persona[1],
                                                    conv_sid, answer or unanswered)
                        except Exception as exc:  # noqa: BLE001
                            log_failure('bao khung goc', exc)
                _record_quality_shadow(runtime_trace, user_message, answer or '', 'dashboard')
                had_error = bool(runtime_trace and runtime_trace.had_error)
                ending = 'COMPLETED_WITH_ERROR' if had_error else 'COMPLETED'
                _CONTEXT_RUNTIME.finish(runtime_trace, ending)
            except asyncio.CancelledError:  # Stop
                _engine_outcome_turn(conv_sid, "cancelled")
                _CONTEXT_RUNTIME.finish(runtime_trace, 'CANCELLED', 'cancelled')
                cut_job = _CHAT_RUNTIME.get_job(conv_sid)
                if getattr(cut_job, 'cut', False):
                    # "Send now": nothing was stopped for good. What was written so far stays in
                    # the chat, and the next turn goes on from it.
                    cut_job.asked = [*cut_job.asked, user_text]
                    try:
                        from chat_socket import keep_cut_answer

                        await asyncio.to_thread(keep_cut_answer, store, conv_sid, cut_job.text)
                    except Exception as exc:  # noqa: BLE001 - the page still shows it
                        log_failure('cut answer', exc)
                else:
                    stopped = localefmt.chu('Đã dừng lượt này.', 'Stopped this turn.')
                    await send_raw(turn_frame('system', content=stopped))
            except Exception as failure:  # noqa: BLE001 - reported to the chat below
                kind = type(failure).__name__
                _engine_outcome_exception(conv_sid, failure)
                _CONTEXT_RUNTIME.note_error(runtime_trace, kind)
                _CONTEXT_RUNTIME.finish(runtime_trace, 'FAILED', kind)
                why = localefmt.chu(f'Lỗi xử lý: {kind}: {failure}',
                                    f'Processing error: {kind}: {failure}')
                await send_raw(turn_frame('error', content=why))
                if origin_chat:
                    try:
                        origin_row = await asyncio.to_thread(store.get_session, conv_sid)
                        persona = workflow_chat.persona_cua_phien(origin_row or {})
                        await _bao_ve_khung_goc(origin_chat, brain, *persona, conv_sid, why)
                    except Exception as exc:  # noqa: BLE001
                        log_failure('bao khung goc', exc)
            finally:
                skill_scope.close()
                luot_dang_chay.ket_thuc(running_entry)
                unread = steer_inbox.INBOX.close(conv_sid, turn_tag, inbox_ticket)
                if not unread:
                    # A turn cut by "Send now" may have grabbed the message while it was dying.
                    unread = [m for m in getattr(_CHAT_RUNTIME.get_job(conv_sid), 'cut_for', ())
                              if not m.get('goal')]
                if unread:
                    # Typed during this turn but never read by it: they run as the chat's next turn
                    # right after, unless Stop ended this one (`after` is this turn's job, see
                    # _start_steer_turn).
                    this_job = _CHAT_RUNTIME.get_job(conv_sid)
                    steer_ids = [m['id'] for m in unread]
                    asyncio.create_task(_start_steer_turn(conv_sid, [m["text"] for m in unread],
                                                          brain, steer_ids, after=this_job))
                tien_trinh_nen.bo_tag(turn_tag)  # stopped or failed turns are never adopted
                turn_context.reset(identity_binding)
                context_runtime.reset_trace(trace_binding)
                await send_raw({**turn_frame("turn_done"), **_engine_outcome_pop(conv_sid)})
                _CHAT_RUNTIME.finish_job(conv_sid, own_task)
                # Naota Gate: ChatGPT or Claude may have left this chat a job and stopped waiting.
                # It cannot wake itself, so the bridge rings the owner's phone if the answer stays
                # unread.
                try:
                    import chat_bridge as _gate_bridge

                    _gate_bridge.luot_xong(conv_sid)
                except Exception as exc:  # noqa: BLE001 - a missed notice never fails the turn
                    log_failure('gate notice', exc)

        async def run_workflow_turn(conv_sid, user_message, brain, turn_tag, runtime_trace, slug,
                                    resume=None, **origin):
            """A turn of a workflow:<slug> chat: run_turn's frame (trace binding, Stop,
            `turn_done`) around _luot_quy_trinh. Even a run that blows up leaves a message in the
            chat, because on the Partners page a workflow never ends without a word. `goc_chat=`
            is the main chat that started it, if any."""
            origin_chat = origin.pop('goc_chat', '')
            if origin:
                raise TypeError(f'run_workflow_turn: unexpected {sorted(origin)}')
            own_task = asyncio.current_task()
            frames = _TurnFrames(conv_sid, runtime_trace)
            trace_binding = context_runtime.bind_trace(runtime_trace)
            who = turn_context.make('dashboard', chat_id=conv_sid, la_chu=True)
            identity_binding = turn_context.bind(who)

            def stamped(kind, **body):
                # this chat's frame plus the trace fields the page matches it to its turn by
                return {'type': kind, **body, 'session_id': conv_sid,
                        **context_runtime.event_fields(runtime_trace)}

            async def quietly(coro):
                # a side notice of the closing run must never hide the run's own outcome
                try:
                    await coro
                except Exception:  # noqa: BLE001 - only the notice is lost
                    pass

            async def emit(event):
                await frames.send_text(json.dumps(event, ensure_ascii=False))

            try:
                outcome = await run_workflow(store, conv_sid, user_message, brain, slug, emit,
                                                resume=resume)
                _CONTEXT_RUNTIME.finish(runtime_trace, 'COMPLETED')
                # started with a "/" command from the main chat: the result goes back there
                try:
                    await _bao_ve_khung_goc(origin_chat, brain, 'workflow', slug, conv_sid, outcome)
                except Exception as exc:  # noqa: BLE001
                    warn(f'[bao khung goc] {type(exc).__name__}: {exc}')
            except asyncio.CancelledError:  # Stop
                _CONTEXT_RUNTIME.finish(runtime_trace, 'CANCELLED', 'cancelled')
                notice = 'Đã dừng lần chạy này theo yêu cầu.'
                # The right column and the spinner on the left follow `wf_event`, not the chat
                # messages: without this frame a stopped run would read "running, step 1/3"
                # forever.
                stop_event = {"type": "wf_event", "session_id": conv_sid,
                              "event": {"type": "stopped"}}
                await quietly(send_raw(stop_event))
                await quietly(_persist_turn(store, conv_sid, brain, user_message, notice))
                await send_raw(stamped('system', content=notice))
            except Exception as failure:  # noqa: BLE001 - turned into the chat's error message
                kind = type(failure).__name__
                _CONTEXT_RUNTIME.note_error(runtime_trace, kind)
                _CONTEXT_RUNTIME.finish(runtime_trace, 'FAILED', kind)
                notice = workflow_chat.tin_loi(None, '', f'{kind}: {failure}')
                await quietly(_persist_turn(store, conv_sid, brain, user_message, notice))
                # The calling chat hears about a failure too, or it would wait for nothing.
                await quietly(_bao_ve_khung_goc(origin_chat, brain, 'workflow', slug, conv_sid,
                                                notice))
                await send_raw(stamped('error', content=notice))
            finally:
                turn_context.reset(identity_binding)
                context_runtime.reset_trace(trace_binding)
                await send_raw(stamped('turn_done'))
                _CHAT_RUNTIME.finish_job(conv_sid, own_task)

        async def run_voice_turn(
            conv_sid, user_message, brain, turn_tag, runtime_trace, conf, voice_turn_id='',
            giu_ban_chep=False, user_mid=0):
            """The FAST voice lane (Voice V2, voice-call-spec appendix A3).

            Speech from the mic goes to the small voice brain (voice_brain) rather than the main
            one, so the answer starts within a second or two. When the request needs data, a tool
            or an action, the voice brain writes a `NAOTA_ASK_MAIN:` line: its holding sentence is
            spoken and the request becomes a background job of the SAME chat, keeping one thread
            of history.

            A voice brain that fails (agy missing, no key, a timeout) hands the turn to run_turn
            instead of going quiet. Only complete lines go out, so a marker line is never spoken."""

            own_task = asyncio.current_task()

            def voice_frame(kind, content):
                return {'type': kind, 'content': content, 'session_id': conv_sid, 'lane': 'voice'}

            async def close_turn(answer, engine, model, **extra):
                # the voice lane handled it alone: send the answer and end the turn here
                final = voice_frame('response', answer)
                final.update(engine=engine, model=model, **extra)
                await send_raw(final)
                await send_raw({'type': 'turn_done', 'session_id': conv_sid})
                _CHAT_RUNTIME.finish_job(conv_sid, own_task)

            async def save_reply(answer):
                try:
                    await _persist_turn(store, conv_sid, brain, user_message, answer)
                except Exception:  # noqa: BLE001 - the spoken answer is out already
                    pass

            def stop_background_reply(stopped):
                # the sentence for a chat whose background jobs were just cancelled
                if not stopped:
                    return "Hiện không có việc nền nào đang chạy đâu."
                return f'Rồi, em dừng {stopped} việc nền đang chạy.'

            async def say_and_close(answer, engine, model):
                await send_raw(voice_frame('stream', answer))
                await save_reply(answer)
                await close_turn(answer, engine, model)

            # "Stop the background work" is a COMMAND, answered here with no model. A model once
            # replied "ok" and queued ANOTHER job whose task was to stop the running one, one more
            # per repeat (its rule sends actions to the main brain, and stopping sounds like one).
            # Spotting the command and cancelling at once is right and instant.
            if voice_brain.la_lenh_dung_viec(user_message):
                answer = stop_background_reply(huy_viec_nen_giong(conv_sid))
                await say_and_close(answer, 'voice:local', 'lenh')
                return

            history = []
            try:
                spoken_before = [m for m in store.get_messages(conv_sid)
                                 if m.get('role') in ('user', 'assistant')]
                # the newest message is this one; hidden blocks (a background card's NAOTA_VIEC...)
                # are cut so the voice model never reads them out
                history = spoken_before[-(voice_brain.HISTORY_N + 1):-1]
                history = [dict(m, content=channel_context.strip_control_blocks(m.get("content") or ""))
                           for m in history]
            except Exception:  # noqa: BLE001 - no history is better than no answer
                pass
            reply, spoken_upto, voice_engine = '', 0, None
            first_line_checked = False  # the first line (NAOTA_NGHE) of this reply was looked at
            transcript_ok = False
            as_heard = user_message
            # what the person said, without the UI context block, for naota_goal (Resonance M2)
            spoken_words = nghe_sua.split_ui_context(as_heard)[1]

            async def fall_back_to_heard_words():
                checking = localefmt.chu('Naota đang kiểm tra lại câu vừa nghe...',
                                         'Naota is double-checking what it just heard...')
                await send_raw({'type': 'status', 'session_id': conv_sid, 'content': checking})
                # The bubble and the history keep the sentence as heard; only the main brain's copy
                # gets the note that lets it read past a misheard word (voice_brain.GHI_CHU_CAU_NGHE).
                await run_turn(conv_sid, as_heard + "\n\n" + voice_brain.GHI_CHU_CAU_NGHE, brain,
                               turn_tag, runtime_trace, user_mid=user_mid, user_text=spoken_words)

            async def accept_rewrite(rewritten):
                """Adopt the sentence as the voice brain UNDERSTOOD it, only when it is a repair by
                sound of a misheard word (voice_brain.safe_transcript_rewrite): no meaning added or
                lost, numbers, negations and commands left alone, a short "vâng" never turned into
                the name "Vân". Anything more returns False and the main brain gets the raw words.

                Turning this layer off once cost Naota its sense of context. It now sits behind
                that guard and is never silent: the repaired sentence replaces the bubble, with the
                raw words under it. With a receipt (giu_ban_chep) the stored copy stays, since the
                utterance_id fixed its content; the answer still follows the repaired sentence."""
                nonlocal user_message
                rewritten = (rewritten or '').strip()
                proposed = nghe_sua.split_ui_context(rewritten)[1]
                guarded = voice_brain.safe_transcript_rewrite(as_heard, rewritten) if proposed else ''
                guarded_words = nghe_sua.split_ui_context(guarded)[1]
                if not proposed or guarded_words.strip() != proposed.strip():
                    return False  # nothing proposed, or the guard changed what was proposed
                if guarded == user_message:
                    return True
                if giu_ban_chep:  # the receipt keeps the stored copy
                    user_message = guarded
                    return True
                try:
                    replaced = store.replace_last_message(
                        conv_sid, 'user', guarded, expected_content=user_message)
                except Exception:  # noqa: BLE001 - treated as a refused rewrite
                    replaced = False
                if not replaced:
                    return False
                await send_raw({'type': 'user_text', 'session_id': conv_sid, 'text': guarded_words,
                                'raw': nghe_sua.split_ui_context(user_message)[1],
                                'voice_turn_id': voice_turn_id})
                user_message = guarded
                return True

            # Only what can be read aloud is sent: finished sentences or lines
            # (voice_brain.split_speakable). The browser asks TTS once per frame, so a frame every
            # few words would sound choppy; marker lines never reach the speaker.
            async def speak_ready(final=False):
                nonlocal spoken_upto
                pieces, spoken_upto = voice_brain.split_speakable(reply, spoken_upto, final)
                for piece in pieces:
                    await send_raw(voice_frame('stream', piece))

            # A partner's chat speaks with that partner's prompt. The helper logs what goes wrong
            # inside it; any other error just leaves the Naota voice in place for this lane.
            try:
                partner_conf = _voice_brain_conf(conf, conv_sid, brain)
            except Exception:  # noqa: BLE001
                partner_conf = conf
            conf = partner_conf
            try:
                voice_engine = await voice_brain.get_brain(conv_sid, conf)
                quick = localefmt.chu('Naota đang trả lời nhanh...', 'Naota is answering quickly...')
                await send_raw({'type': 'status', 'content': quick, 'session_id': conv_sid})
                # With background work running the voice brain is told so (V3): results arrive by
                # themselves, nothing is to be invented or queued twice.
                notes = [voice_brain.pending_note(conv_sid), voice_brain.GHI_CHU_TAT_LOC]
                prompt = '\n\n'.join([user_message] + [note for note in notes if note])
                async for delta in voice_engine.stream(prompt, history):
                    reply += delta
                    # Line one is NAOTA_NGHE, the sentence as understood. It comes off as soon as
                    # it closes, before anything is spoken, so the bubble changes first and
                    # spoken_upto never counts it.
                    if not first_line_checked and '\n' in reply:
                        first_line_checked = True
                        reply, rewritten = voice_brain.tach_nghe_dau(reply)
                        if rewritten:
                            transcript_ok = await accept_rewrite(rewritten)
                            if not transcript_ok:
                                await fall_back_to_heard_words()
                                return
                    # nothing is said or done before the transcript marker passed; a reply that
                    # was one unterminated line is settled after the stream ends
                    if transcript_ok:
                        await speak_ready()
            except asyncio.CancelledError:  # Stop during the fast answer
                stopped = localefmt.chu('Đã dừng lượt này.', 'Stopped this turn.')
                await send_raw({'type': 'system', 'content': stopped, 'session_id': conv_sid})
                await send_raw({'type': 'turn_done', 'session_id': conv_sid})
                _CHAT_RUNTIME.finish_job(conv_sid, own_task)
                return
            except Exception as exc:
                # The fall back to the main brain must SHOW in the chat. A bare `status` used to be
                # replaced within milliseconds by run_turn's "thinking" line, and the owner then
                # waited tens of seconds not knowing why. A `system` bubble stays (like "Stopped
                # this turn."), and the error is kept for the Voice card in Settings (/voice/options).
                provider = conf.get('provider')
                print(f'[voice lane] {provider}: {type(exc).__name__}: {exc} - rơi về bộ não chính',
                      file=sys.stderr)
                voice_brain.ghi_loi_lan_nhanh(provider, exc)
                bubble = voice_brain.cau_roi_ve_bo_nao_chinh(provider, exc)
                await send_raw({"type": "system", 'session_id': conv_sid, 'content': bubble})
                fallback = localefmt.chu(f'Bộ não giọng nói lỗi ({exc}), dùng bộ não chính...',
                                         f'Voice brain error ({exc}), using the main brain...')
                await send_raw({'type': 'status', 'content': fallback, 'session_id': conv_sid})
                await run_turn(conv_sid, user_message, brain, turn_tag, runtime_trace,
                               user_mid=user_mid)
                return
            # the voice brain answered: an older failure is over and Settings stops showing it
            voice_brain.xoa_loi_lan_nhanh()
            # A noise guess made from text alone may not drop accepted speech: an old-style BO_QUA
            # with no valid transcript marker falls back to the heard words below. Second net for
            # the marker, when it was not on line one or the reply was one unfinished line that
            # split_speakable held back: cut it now, and when it sat before spoken_upto move that
            # back by its length so the final flush repeats nothing.
            if voice_brain.NGHE_MARKER in reply:
                marker_at = reply.find(voice_brain.NGHE_MARKER)
                rest, rewritten = voice_brain.parse_nghe(reply)
                if marker_at < spoken_upto:
                    spoken_upto = max(0, spoken_upto - (len(reply) - len(rest)))
                reply = rest
                if rewritten:
                    transcript_ok = await accept_rewrite(rewritten)
            if not transcript_ok:
                await fall_back_to_heard_words()
                return
            engine_label, engine_model = f'voice:{voice_engine.provider}', voice_engine.model

            async def finish_spoken():
                # flush what is left of the reply, store it, close the turn
                await speak_ready(final=True)
                answer = reply.strip()
                await save_reply(answer)
                await close_turn(answer, engine_label, engine_model)

            # A UI SHORTCUT (open a tab, expand a group, scroll) needs no data, so the main brain
            # stays asleep: its turn carries the whole chat, at times over 200 thousand tokens,
            # and "open the Models page" would take tens of seconds. The dashboard is asked here.
            spoken, ui_action = voice_brain.parse_ui(reply)
            if ui_action is not None:
                action, target = ui_action
                # The voice brain is a SMALL model and tends to write what the person said
                # ("công cụ", "kỹ năng") instead of a page id. The dashboard takes real ids only,
                # so the alias goes through the table naota_ui uses, and an unknown one is said
                # plainly rather than sending odd text over.
                known = ui_targets.normalize_target(action, target)
                if action in ('open_page', 'open_group') and not known:
                    noun = 'trang' if action == 'open_page' else 'nhóm'
                    result = {'ok': False, 'detail': f"không có {noun} '{target}'"}
                else:
                    try:
                        result = await ui_bridge.request(action, known or target,
                                                         session_id=conv_sid)
                    except Exception as exc:  # noqa: BLE001 - said to the owner below
                        result = {'ok': False, 'detail': f'{type(exc).__name__}: {exc}'}
                if result.get('ok'):
                    reply = spoken or 'Xong.'
                else:
                    why = result.get('detail') or 'dashboard không trả lời'
                    reply = (spoken + ' ' if spoken else '') + f'(chưa làm được: {why})'
                spoken_upto = 0
                await finish_spoken()
                return
            filler, ask = voice_brain.parse_marker(reply)
            if ask is None:
                await finish_spoken()
                return
            # The main brain is needed. V3 KEEPS TALKING APART FROM DOING (spec section 14):
            # awaiting run_turn here once locked the chat for the main brain's tens of seconds and
            # anything said meanwhile met "the chat is answering". The voice turn now ENDS after its
            # holding sentence and the request runs as a background job of its own (several can run
            # at once); push_to_chat brings the result in and the speaker reads it when free.
            # SECOND NET: the model may still queue a job whose task is to STOP another, which
            # breeds exactly what the person wants gone, so that is blocked here rather than left
            # to the prompt.
            if voice_brain.la_lenh_dung_viec(ask):
                answer = stop_background_reply(huy_viec_nen_giong(conv_sid))
                spoken_upto = 0
                await speak_ready(final=True)
                await say_and_close(answer, engine_label, engine_model)
                return
            # THIRD NET: the same job already runs, or the chat holds its fill of background work,
            # so nothing new is queued. A prompt note alone did not hold: on a repeated request or
            # a progress question the voice model queued an identical job each time, one more card
            # on the Tasks page.
            duplicate = voice_brain.viec_trung(conv_sid, ask)
            if duplicate:
                await say_and_close('Việc này em đang làm rồi, xong là kết quả hiện ngay ở đây.',
                                    engine_label, engine_model)
                return
            if voice_brain.day_viec_nen(conv_sid):
                full = (f'Em đang chạy {voice_brain.VIEC_NEN_TOI_DA} việc nền rồi, '
                        'đợi xong bớt một việc rồi em nhận tiếp nhé.')
                await say_and_close(full, engine_label, engine_model)
                return
            if not (filler or '').strip():
                filler = 'Ừ, để xem ngay.'
                await send_raw(voice_frame('stream', filler))
            await speak_ready(final=True)
            answer = filler.strip()
            try:
                # Stored together with the NAOTA_VIEC "giao" block, so a reopened chat still shows
                # "working in the background: ..." under the holding sentence.
                handed = job_block({'kind': 'voice', "status": "giao", 'title': str(ask)[:160]})
                await _persist_turn(store, conv_sid, brain, user_message, f'{answer}\n\n{handed}')
            except Exception:  # noqa: BLE001 - the job still runs, only the card line is lost
                pass
            await close_turn(answer, engine_label, engine_model, background=ask)
            voice_brain.note_task_start(conv_sid, ask)
            # The voice brain rewrote the request, so the job is pinned to the language the person
            # spoke. _nho_viec_nen_giong keeps a STRONG reference to the task: asyncio holds only a
            # weak one, and a loose create_task() may be collected mid-run and die with no result,
            # no error and no note_task_done (two jobs once hung forever like that).
            call_lang = lang_mod.call_language(user_message)
            _nho_viec_nen_giong(conv_sid, asyncio.create_task(_voice_bg_task(ask, conv_sid, brain, call_lang=call_lang)))

        async def _voice_bg_task(request, conv_sid, brain, call_lang=''):
            """A background job the voice brain handed out: the main brain does it and the result
            is pushed into the chat.

            Every job has its OWN engine key (`voice:<sid>:<id>`), so two jobs asked one after the
            other truly run side by side; the request stands alone and needs no shared thread. The
            result lands in the web chat history (push_to_chat), where the voice brain sees it on
            the next turn."""
            # Each way out MUST report to the chat. An older version awaited push_to_chat outside
            # try/finally, so a cancelled job (brain switched, chat closed) died without a word
            # while the owner waited. There is a time limit too: a hung main brain (a CLI engine
            # that never exits, a stalled network) once sat forever, note_task_done never ran and
            # the queue said "running" for good. One honest sentence beats endless silence.
            # The job is also a REAL card on the Tasks page, visible while it runs and kept once it
            # is done. It is created `running`, so the orchestrator never takes it again:
            # next_candidate picks only triage/ready, and reclaim_stale only cards with a claim
            # (claim_expires_at > 0), which this one never has.
            chat_key = f'{WEB_CHAT_PREFIX}{conv_sid}'
            title = str(request)[:160]
            tid = ''
            try:
                root = _brain_root(brain)
                tid = tasks_feature.store.enqueue(
                    root, title=title, intent=str(request), status="running", created_by="voice",
                    chat_id=chat_key)
            except Exception as exc:  # noqa: BLE001 - the job runs without its card
                warn(f'[voice bg] không tạo được thẻ Việc: {type(exc).__name__}: {exc}')

            def close_card(outcome: str, failure: str = '') -> None:
                """Close the job's card. A failed job leaves it BLOCKED with the reason, never
                done: a green card for a failed job would lie on screen."""
                if not tid:
                    return
                try:
                    if failure:
                        tasks_feature.store.block(tid, '', 'voice_bg', failure[:2000],
                                                  result=outcome[:20000])
                    else:
                        tasks_feature.store.complete(tid, '', outcome[:20000])
                except Exception as exc:  # noqa: BLE001 - the result still reaches the chat
                    warn(f'[voice bg] không đóng được thẻ Việc: {type(exc).__name__}: {exc}')

            # An ENGINE key for this job alone, so two jobs never wait on one engine thread. It is
            # not the chat's key: the turn stays pinned to the chat spoken in through `conv_sid`.
            engine_key = f"voice:{conv_sid}:{uuid.uuid4().hex[:8]}"
            running_entry = luot_dang_chay.bat_dau(chat_key, _brain_root(brain))
            empty_note = "(việc nền xong nhưng không có nội dung)"
            result = ''
            # the job card the chat shows (dashboard/chat-viec.js)
            card_state = {'kind': 'voice', 'status': 'done', 'title': title, 'id': tid}
            try:
                asked = _voice_ask_naota(request, conv_sid, brain, key=engine_key, call_lang=call_lang)
                result = await asyncio.wait_for(asked, timeout=VOICE_BG_TIMEOUT)
            except asyncio.TimeoutError:
                result = (f'Chạy quá {int(VOICE_BG_TIMEOUT // 60)} phút mà chưa xong nên em dừng lại. '
                          'Anh thử giao lại, hoặc hỏi thẳng ở khung chat để chạy trực tiếp.')
                card_state['status'] = 'timeout'
                close_card(result, failure="quá hạn giờ")
            except asyncio.CancelledError:  # chat closed, brain switched, Stop
                voice_brain.note_task_done(conv_sid, request)
                close_card('', failure='bị dừng giữa chừng')
                await push_to_chat(conv_sid, 'Đã dừng giữa chừng, chưa có kết quả.',
                                   viec=dict(card_state, status="cancelled"))
                raise
            except Exception as exc:  # noqa: BLE001 - becomes the job's result
                result = f"Chưa làm được việc này. Lỗi gặp phải: {exc or type(exc).__name__}"
                card_state["status"] = "failed"
                close_card(result, failure=f'{type(exc).__name__}: {exc}')
            else:
                close_card(result or empty_note)
            finally:
                voice_brain.note_task_done(conv_sid, request)
                luot_dang_chay.ket_thuc(running_entry)
                # The one-off key's in-memory session goes too: `_TG_SESS` is emptied only when the
                # Telegram bot restarts, so an afternoon of talking would pile up a hundred dead
                # keys, each holding a CLI engine object.
                _TG_SESS.pop(engine_key, None)
            await push_to_chat(conv_sid, result or empty_note, viec=card_state)

        def register_turn(conv_sid, task, turn_tag, runtime_trace, **extra):
            # a turn Naota opened goes on the runtime like any other chat job
            ticket = (runtime_trace.task_id, runtime_trace.step_id) if runtime_trace else ('', '')
            _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, runtime_task_id=ticket[0],
                                       runtime_step_id=ticket[1], **extra)

        async def _start_steer_turn(conv_sid, texts, brain, ids, after=None, client_ids=()):
            """What the owner typed while no turn was listening (a one-shot CLI engine, or a turn
            already writing its last answer) becomes the chat's next turn once the current one is
            over. The messages reached the history on arrival; just the engine reads them wrapped
            in a prompt.

            `after` is the chat_runtime.ChatJob they were typed during. When Stop ended it they
            are dropped: the owner asked to stop, not to go on with what came meanwhile (Telegram
            and Zalo /stop drop theirs as well). The page gets `steer_dropped` with the steer ids,
            or with `client_ids` for messages that had none, so nothing still reads as "runs
            next"; the messages stay in the history and can be sent again."""
            # Messages with no inbox entry can still be taken back while they wait here.
            refs = [ref for ref in client_ids if ref]
            for ref in refs:
                steer_inbox.INBOX.shelve(ref, conv_sid)
            # Look every half second, ten minutes at most, until that turn has gone.
            looks = 0
            while _CHAT_RUNTIME.get_job(conv_sid):
                if looks == 1200:
                    return
                looks += 1
                await asyncio.sleep(0.5)
            if refs and not all([steer_inbox.INBOX.unshelve(ref, conv_sid) for ref in refs]):
                return  # the owner took it back
            if getattr(after, 'stopped', False):
                dropped = {'type': 'steer_dropped', 'session_id': conv_sid, 'ids': list(ids or []),
                           'client_ids': [cid for cid in client_ids if cid]}
                try:
                    await _CHAT_RUNTIME.publish(dropped)
                except Exception:  # noqa: BLE001 - the page may be gone already
                    pass
                return
            turn_tag = f'chat:{conv_sid[:12]}:{uuid.uuid4().hex[:8]}'
            runtime_trace = _CONTEXT_RUNTIME.start_turn(conv_sid, brain, 'dashboard')
            # The owner's own words even inside a turn Naota opened, so learning counts them. The
            # flag is read when the task is created, hence the tight wrap.
            from turn_origin import SELF_STARTED_TURN as _opened_by_naota

            if getattr(after, 'cut', False):
                wrapped = steer_inbox.followup_prompt(texts, cut=after)
            else:
                wrapped = steer_inbox.followup_prompt(texts)
            mark = _opened_by_naota.set(False)
            try:
                task = asyncio.create_task(run_turn(conv_sid, wrapped, brain, turn_tag,
                                                    runtime_trace, False,
                                                    user_text='\n\n'.join(texts)))
            finally:
                _opened_by_naota.reset(mark)
            ticket = (runtime_trace.task_id, runtime_trace.step_id) if runtime_trace else ('', '')
            _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, runtime_task_id=ticket[0],
                                       runtime_step_id=ticket[1])
            if getattr(after, 'cut', False):
                # cut again before it got to them, the older requests stay on the list
                started = _CHAT_RUNTIME.get_job(conv_sid)
                if started is not None:
                    started.asked = list(after.asked)
            try:
                await _CHAT_RUNTIME.publish({'type': 'steer_turn', 'session_id': conv_sid,
                                             'ids': list(ids or [])})
            except Exception:  # noqa: BLE001 - the turn runs whether the page heard or not
                pass

        async def _start_followup_turn(conv_sid, text, brain, depth):
            """The turn that picks up after a background job ends (tien_trinh_nen): an ordinary
            server chat job, streamed to every tab, stoppable, saved to the history. A turn the
            owner is in finishes first (ten minutes of waiting at most) and is never cut. The
            opening message is saved as a marked user message, so the chat later shows why Naota
            spoke up by itself."""
            looks = 0  # one look every 5 seconds, ten minutes in all
            while _CHAT_RUNTIME.get_job(conv_sid) and looks < 120:
                looks += 1
                await asyncio.sleep(5)
            if _CHAT_RUNTIME.get_job(conv_sid):
                await push_to_chat(conv_sid, 'Việc chạy nền đã xong nhưng hội thoại bận quá lâu nên '
                                             'chưa làm tiếp được. Nhắn "làm tiếp" để làm nốt.')
                return
            store.append_message(conv_sid, "user", text)
            turn_tag = f'chat:{conv_sid[:12]}:{uuid.uuid4().hex[:8]}'
            _DO_SAU_NOI_TIEP[conv_sid] = int(depth) if depth else 0
            runtime_trace = _CONTEXT_RUNTIME.start_turn(conv_sid, brain, 'dashboard')
            # opened by Naota, not the owner: learning queues it but never opens a batch for it
            from turn_origin import SELF_STARTED_TURN as _opened_by_naota

            mark = _opened_by_naota.set(True)
            try:
                task = asyncio.create_task(run_turn(conv_sid, text, brain, turn_tag,
                                                    runtime_trace, False))
            finally:
                _opened_by_naota.reset(mark)
            ticket = (runtime_trace.task_id, runtime_trace.step_id) if runtime_trace else ('', '')
            _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, runtime_task_id=ticket[0],
                                       runtime_step_id=ticket[1])

        async def _start_resumed_turn(conv_sid, user_message, brain, attempt, notice, user_mid=0,
                                      user_text=None):
            """Run again a turn that hit the plan's limit (limit_resume calls this at the reset
            time, or when the owner presses "Run again now").

            It is an ordinary server chat job registered in _CHAT_RUNTIME: every tab watches it,
            Stop works and it is saved like any turn. The owner's message is in the history since
            the first attempt and is NOT added again; only the trailing "out of quota" line goes,
            so the history does not end on an assistant line."""
            if _CHAT_RUNTIME.get_job(conv_sid):
                return  # something else runs (a new message just came): no barging in
            try:
                store.pop_last_message(conv_sid, 'assistant', notice)
            except Exception as exc:  # noqa: BLE001 - the rerun goes ahead anyway
                print(f'[limit resume] {type(exc).__name__}: {exc}', file=sys.stderr)
            turn_tag = f'chat:{conv_sid[:12]}:{uuid.uuid4().hex[:8]}'
            runtime_trace = _CONTEXT_RUNTIME.start_turn(conv_sid, brain, 'dashboard')
            rerun_no = int(attempt or 0)
            await send_raw({'type': 'resume', 'session_id': conv_sid, 'state': 'running',
                            'attempt': rerun_no})
            # The first message id travels with it, so no second goal is set (one per message). A
            # rerun at the plan's reset or after a restart is not the owner typing, so it never
            # opens a learning batch either.
            from turn_origin import SELF_STARTED_TURN as _opened_by_naota

            mark = _opened_by_naota.set(True)
            try:
                task = asyncio.create_task(run_turn(
                    conv_sid, user_message, brain, turn_tag, runtime_trace, False,
                    resume_attempt=rerun_no, user_mid=user_mid, user_text=user_text))
            finally:
                _opened_by_naota.reset(mark)
            ticket = (runtime_trace.task_id, runtime_trace.step_id) if runtime_trace else ('', '')
            _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, runtime_task_id=ticket[0],
                                       runtime_step_id=ticket[1])

        async def _resume_cut_turns():
            """Answer once more the chat turns the last restart cut off (owner, 16/11/2026: "việc
            nào đang dang dở kể cả ở trợ lý, ở chat ... khởi động lại server sau khi update cũng
            phải khởi động lại").

            A chat turn is made of this handler's closures, so this runs when a page connects: the
            first page back after a restart (the dashboard reloads by itself after an update)
            takes every cut turn, once. A turn runs again only while its question is still the
            chat's last message, and NOT when it had already acted outside (sent, posted, ordered)
            or restarts cut it turn_ledger.MAX_RESUMES times; then the chat keeps one saved line
            with the reason."""

            def reason_to_hold(row):
                # '' lets the turn run again; any other text is the line the chat keeps instead
                if row['acted']:
                    why = (
                        'Máy chủ khởi động lại khi Naota đang làm dở câu này, và lượt đó đã làm '
                        'một việc ra ngoài (gửi, đăng, tạo...). Naota không tự chạy lại để tránh '
                        'làm trùng. Nhắn "làm tiếp" nếu bạn muốn Naota làm nốt.',
                        'The server restarted while Naota was in the middle of this, and that turn '
                        'had already done something outside (sent, posted, created...). Naota did '
                        'not run it again so nothing happens twice. Say "continue" if you want '
                        'Naota to finish.')
                elif int(row['resumes'] or 0) >= turn_ledger.MAX_RESUMES:
                    why = (
                        'Máy chủ đã khởi động lại nhiều lần khi đang trả lời câu này nên Naota dừng '
                        'tự chạy lại. Gửi lại câu hỏi khi máy chủ đã ổn.',
                        'The server restarted several times while answering this, so Naota stopped '
                        'running it again. Send the question again once the server is steady.')
                else:
                    return ''
                return localefmt.chu(*why)

            async def still_waiting(row):
                # the cut question still closes the chat, and nothing runs there now
                sid = row['session_id']
                try:
                    messages = await asyncio.to_thread(store.get_messages, sid) or []
                except Exception:  # noqa: BLE001 - the chat is gone
                    messages = []
                last = messages[-1] if messages else {}
                asked_last = last.get('role') == 'user' and int(last.get('id') or 0) == int(
                    row['user_mid'] or 0)
                return bool(turn_ledger.resume_on() and row['user_mid'] and asked_last
                            and not _CHAT_RUNTIME.get_job(sid))

            cut_rows = turn_ledger.take_cut()
            for row in cut_rows:
                sid = row['session_id']
                held_line = reason_to_hold(row) if await still_waiting(row) else None
                if held_line != '':
                    # not waiting any more (None), or kept back with a reason: off the ledger
                    turn_ledger.drop(sid)
                    if held_line:
                        _persist_limit_notice(store, sid, row['user_message'], held_line)
                        await send_raw({'type': 'system', 'session_id': sid, 'content': held_line})
                    continue
                restarted = localefmt.chu(
                    'Máy chủ vừa khởi động lại. Naota trả lời lại câu đang dở.',
                    'The server just restarted. Naota is answering the question it was on again.')
                await send_raw({'type': 'system', 'session_id': sid, 'content': restarted})
                # on disk again until this run ends, so the same question keeps counting restarts
                turn_ledger.begin(sid, int(row["user_mid"]), row["user_message"], row["user_text"], row["brain"])
                await _start_resumed_turn(sid, row['user_message'], row['brain'], 0, None,
                                          user_mid=int(row['user_mid']),
                                          user_text=row['user_text'])

        def names_assistants(chat_row, message):
            # "Gửi cho Mai và Lan: ..." typed in the main chat (assistant_broadcast.py)
            try:
                if workflow_chat.persona_cua_phien(chat_row or {}):
                    return None
                import assistant_broadcast
                import brain_paths

                if ':' not in message:
                    return None
                listed = brain_paths.agents_index(chat_row['brain'], kem_prompt=False)
                return assistant_broadcast.read(message, listed)
            except Exception as exc:  # noqa: BLE001 - the main brain gets the message as before
                warn(f'[send to assistants] {type(exc).__name__}: {exc}')
                return None

        async def tell_assistants(order, chat_sid, brain):
            import assistant_broadcast

            return await assistant_broadcast.deliver(
                order, store=store, brain=brain, brain_key=_brain_key(brain),
                brain_keys=_brain_keys(brain), busy=_CHAT_RUNTIME.get_job, origin=chat_sid,
                chat=_chat_socket)

        async def run_broadcast_turn(order, conv_sid, message, brain, trace):
            own_task = asyncio.current_task()
            fields = context_runtime.event_fields(trace)
            try:
                answer = await tell_assistants(order, conv_sid, brain)
                await _persist_turn(store, conv_sid, brain, message, answer)
                await send_raw({'type': 'response', 'content': answer, 'session_id': conv_sid,
                                **fields})
                _CONTEXT_RUNTIME.finish(trace, 'COMPLETED')
            except asyncio.CancelledError:
                _CONTEXT_RUNTIME.finish(trace, 'CANCELLED', 'cancelled')
            finally:
                await send_raw({'type': 'turn_done', 'session_id': conv_sid, **fields})
                _CHAT_RUNTIME.finish_job(conv_sid, own_task)

        def busy_line():
            return localefmt.chu(
                'Phiên này đang trả lời - đợi lượt hiện tại xong đã.',
                'This session is still answering - wait for the current turn to finish.')

        async def flip_auto_resume(chat_sid, enabled):
            # The "resume when the limit resets" box sets the waiting item AND the default for
            # later ones, like Claude Code's box of the same name.
            try:
                stored = cfgmod.read_settings()
                stored.setdefault('dashboard', {})['auto_resume'] = enabled
                cfgmod.write_settings(stored)
            except Exception as exc:  # noqa: BLE001 - the waiting item still changes
                warn(f'[resume_auto] {type(exc).__name__}: {exc}')
            item = limit_resume.REGISTRY.set_auto(chat_sid, enabled)
            if item:
                state = 'scheduled' if item.auto else 'off'
                await send_raw({'type': 'resume', 'state': state, **item.payload()})

        try:
            await _resume_cut_turns()
        except Exception as exc:  # noqa: BLE001 - a failed resume must never block a connect
            warn(f'[turn resume] {type(exc).__name__}: {exc}')

        while True:
            raw = await _real_ws.receive_text()
            payload = _decode_frame(raw)
            if payload is None:
                continue
            # One bad message must not take the socket down. An error here once ended this
            # handler: the socket closed, the page dialled again, its `hello` resent the message
            # it still held, the same error closed it again every 3 seconds, and the held message
            # outlived F5 and restarts in localStorage, so the page said "Mất kết nối tới máy chủ"
            # for hours. Now the failure is logged, the page hears the message was not taken, and
            # the socket keeps serving the rest.
            try:
                action = payload.get('action')
                if action == "ping":
                    # The page asks "still there?" after a quiet spell. A socket that died
                    # without a close frame never answers, so the page drops it and dials again
                    # (_checkSocket in app.js).
                    await send_client({"type": "pong"})
                    continue
                if action == 'reset':
                    continue  # the page keeps its own chats; reset no longer stops a turn
                if action == "typing":
                    # The owner started typing: wake this chat's engine process if it was closed
                    # for idling, so the message lands on a warm one (warm_pool.prewarm, same
                    # budget).
                    warm_pool.POOL.prewarm(str(payload.get('session_id') or ''))
                    continue
                if action == "stop":
                    chat_sid = payload.get('session_id') or ''
                    job_tag = await _stop_web_chat(chat_sid)
                    if job_tag:
                        cancel_all(job_tag)  # ends the engine process of exactly that turn
                    continue
                if action == "ui_result":
                    # The page finished (or refused) a `ui_action` of the naota_ui tool; resolving
                    # the future waiting in ui_bridge lets the tool answer the model within the
                    # same turn.
                    ui_bridge.resolve(str(payload.get('id') or ''), bool(payload.get('ok')),
                                      str(payload.get('detail') or ''),
                                      skipped=bool(payload.get('skipped')))
                    continue
                if action == "steer":
                    # Typed while this chat's turn still runs (steer_inbox.py): stored at once as
                    # the owner's message, read by the running turn at its next step, or run once
                    # that turn is over.
                    chat_sid = str(payload.get('session_id') or '').strip()
                    steer_text = str(payload.get('message') or '').strip()[: steer_inbox.MAX_CHARS]
                    page_ref = str(payload.get('client_id') or '')[:40]
                    # 2026-11-16: typed during a /goal. The goal goes on (its round reads the
                    # message, or the page folds it into the next round); it is never a turn of
                    # its own ("goal" mode), which would race that round.
                    wants_goal = bool(payload.get("goal"))
                    chat_row = store.get_session(chat_sid) if chat_sid else None
                    if not chat_row or not steer_text:
                        continue
                    stored_id = store.append_message(chat_sid, "user", steer_text)
                    order = None if wants_goal else names_assistants(chat_row, steer_text)
                    if order:
                        # The running turn has no part in it: hand it over now, say so in the chat.
                        for told in ({'type': 'steer_ack', 'steer_id': -stored_id, 'mode': 'live'},
                                     {'type': 'steer_read', 'ids': [-stored_id]}):
                            await send_client({**told, 'session_id': chat_sid,
                                               'client_id': page_ref})
                        await push_to_chat(chat_sid, await tell_assistants(
                            order, chat_sid, chat_row.get('brain') or 'brain'))
                        continue
                    queued = steer_inbox.INBOX.put(chat_sid, steer_text, goal=wants_goal)
                    steer_id = queued['id'] if queued else 0
                    remember_typed(page_ref, chat_sid, stored_id, steer_text)
                    if queued:
                        live = steer_inbox.INBOX.live(chat_sid)
                        mode = 'live' if live else ('goal' if wants_goal else 'after')
                    elif wants_goal:
                        mode = "goal"
                    else:
                        # The turn just ended (or too many wait): the message is its own next
                        # turn, unless Stop ends the turn it waits behind (`after`, see
                        # _start_steer_turn).
                        mode = 'after'
                        asyncio.create_task(_start_steer_turn(
                            chat_sid, [steer_text], chat_row.get('brain') or 'brain', [],
                            after=_CHAT_RUNTIME.get_job(chat_sid), client_ids=[page_ref]))
                    await send_client({"type": "steer_ack", 'session_id': chat_sid,
                                       'client_id': page_ref, 'steer_id': steer_id, 'mode': mode})
                    continue
                if action in ("steer_recall", "steer_now"):
                    await waiting_message_action(action, payload, _CHAT_RUNTIME, store,
                                                 cancel_all, send_client)
                    continue
                if action == "wf_resume":
                    # Approve, in the right column of the Partners page: the waiting run goes on
                    # and reports back to the same chat.
                    chat_sid = str(payload.get('session_id') or '')
                    chat_row = store.get_session(chat_sid) or {}
                    persona = workflow_chat.persona_cua_phien(chat_row)
                    if not (persona and persona[0] == 'workflow'):
                        refusal = localefmt.chu('Phiên này không phải phiên quy trình.',
                                                'This session is not a workflow session.')
                    elif _CHAT_RUNTIME.get_job(chat_sid):
                        refusal = localefmt.chu('Quy trình đang chạy, đợi xong đã.',
                                                'The workflow is running, wait for it to finish.')
                    else:
                        refusal = None
                    if refusal:
                        await send_raw({'type': 'error', 'session_id': chat_sid,
                                        'content': refusal})
                        continue
                    node = str(payload.get('node') or '')
                    approval = f'Đã duyệt bước "{node}".'
                    store.append_message(chat_sid, "user", approval)
                    run_brain = chat_row.get('brain') or payload.get('brain') or 'brain'
                    job_tag = f'chat:{chat_sid[:12]}:{uuid.uuid4().hex[:8]}'
                    trace = _CONTEXT_RUNTIME.start_turn(chat_sid, run_brain, 'dashboard')
                    waiting = {'task_id': str(payload.get('task_id') or ''), 'node': node,
                               'code': str(payload.get('code') or '')}
                    task = asyncio.create_task(run_workflow_turn(
                        chat_sid, approval, run_brain, job_tag, trace, persona[1], resume=waiting))
                    register_turn(chat_sid, task, job_tag, trace)
                    continue
                if action == "resume_now":
                    # "Run again now" on an out-of-quota card, without waiting for the reset.
                    chat_sid = payload.get('session_id') or ''
                    if _CHAT_RUNTIME.get_job(chat_sid):
                        await send_raw({'type': 'error', 'session_id': chat_sid,
                                        'content': busy_line()})
                    elif not await limit_resume.REGISTRY.run_now(chat_sid):
                        await send_raw({'type': 'resume', 'session_id': chat_sid, 'state': 'gone'})
                    continue
                if action == 'resume_auto':
                    await flip_auto_resume(payload.get('session_id') or '',
                                           bool(payload.get('enabled')))
                    continue
                answer_receipt = None
                if action == 'voice_answer':
                    # the page wants the answer to an utterance already stored: it runs as that
                    # message
                    chat_sid = str(payload.get('session_id') or '')
                    if _CHAT_RUNTIME.get_job(chat_sid):
                        await send_client({'type': 'voice_busy', 'session_id': chat_sid})
                        continue
                    answer_receipt = voice_turn_protocol.request_answer(
                        store, chat_sid, payload.get('message_id'))
                    if not answer_receipt:
                        await send_client({'type': 'voice_answer_unavailable',
                                           'session_id': chat_sid})
                        continue
                    payload.update(message=answer_receipt['content'],
                                   utterance_id=answer_receipt['utterance_id'], voice=True)
                if not (user_message := payload.get('message', '').strip()):
                    continue
                # A message typed on the phone just before the app was swiped away once vanished
                # from the chat and from History: it went into a socket the phone had let die. The
                # page now holds each typed message until `chat_ack` comes back and resends it on
                # the next socket; this id makes a resend land only once (the turn never ran twice),
                # here and across a server restart.
                client_msg = str(payload.get('client_msg_id') or '').strip()[:64]
                claimed_sid = str(payload.get('session_id') or '')
                if client_msg and claimed_sid and store.message_by_client_id(claimed_sid,
                                                                            client_msg):
                    await send_client({'type': 'chat_ack', 'session_id': claimed_sid,
                                       'client_msg_id': client_msg, 'dup': True,
                                       'running': bool(_CHAT_RUNTIME.get_job(claimed_sid))})
                    continue
                heard_raw = str(payload.get('voice_text') or user_message).strip()
                brain = payload.get('brain', 'brain')
                owner_settings = cfgmod.read_settings()
                mcfg = owner_settings.get('model', {})
                # From the MIC, misheard NAMES ("Nauta", "Nota", "Nau ta" -> "Naota", and the
                # owner's own words) are fixed BEFORE storing, by nghe_sua's fixed sound matching,
                # not by an AI or a second STT. Dropping this layer together with the block on AI
                # rewrites once made Naota answer "anh nói là Nauta". Negations, numbers and
                # commands (PROTECTED_WORDS) and other people's names are never touched, the
                # bubble shows the raw words as well, and the fix is idempotent, so a resend under
                # the same utterance_id still matches its receipt.
                raw_speech = ''
                if payload.get('voice_input', payload.get('voice')):
                    try:
                        vocabulary = nghe_sua.fix_vocabulary(owner_settings)
                        ui_block, speech = nghe_sua.split_ui_context(user_message)
                        fixed = nghe_sua.sua(speech, vocabulary)
                        if fixed != speech:
                            raw_speech, user_message = speech, ui_block + fixed
                            heard_raw = nghe_sua.sua(heard_raw, vocabulary)
                    except Exception as exc:  # noqa: BLE001 - the sentence stays as heard
                        print(f'[voice nghe_sua] lỗi, giữ nguyên câu: {type(exc).__name__}',
                              file=sys.stderr)
                # A chat with its own pinned model takes engine_label from its EFFECTIVE provider,
                # not the global default: a wrong label makes clear_native_threads drop the wrong
                # native thread, or none.
                session_row = store.get_session(payload.get('session_id') or '') or {}
                # A chat belongs to ONE brain. A turn sent to a chat of brain B while brain A is
                # picked on screen (opened from the bell, a link, another tab) runs on B: its
                # memory, files and tools. The page is told, so it can say so and switch.
                own_brain = session_row.get('brain')
                if own_brain and not _cung_brain(str(own_brain), _brain_key(brain)):
                    brain = str(own_brain)
                    try:
                        follow = {'type': 'brain_follow', 'session_id': session_row.get('id') or '',
                                  'brain_ui': _brain_ui_value(brain),
                                  'brain_name': brain_label.display(_brain_root(brain))}
                        await send_client(follow)
                    except Exception:  # noqa: BLE001 - the turn runs on that brain regardless
                        pass
                prov, kind, api_key, api_model = _chat_provider_for_session(mcfg, session_row)
                if prov == "openai-oauth":
                    engine_label = 'codex'
                elif prov in ("grok-cli", "antigravity-cli") or kind == 'oauth':
                    engine_label = prov
                elif kind == 'api' and api_key:
                    engine_label = prov
                else:
                    engine_label = 'cli'
                conv_sid = store.get_or_create(payload.get('session_id'), brain=_brain_key(brain),
                                               engine=engine_label,
                                               model=api_model or mcfg.get('claude_model'))
                is_voice = bool(payload.get("voice"))
                if is_voice and payload.get('utterance_id') and not answer_receipt:
                    # the same utterance again: confirm it, or refuse another transcript under
                    # its id
                    utterance_id = str(payload['utterance_id'])
                    earlier = voice_turn_protocol.lookup(store, conv_sid, utterance_id)
                    if earlier:
                        if earlier['content'] == heard_raw:
                            await send_client({'type': 'voice_receipt', **earlier,
                                               'running': bool(_CHAT_RUNTIME.get_job(conv_sid))})
                        else:
                            await send_client({'type': 'voice_commit_error',
                                               'session_id': conv_sid,
                                               'utterance_id': utterance_id,
                                               'content': 'Utterance transcript conflict'})
                        continue
                # Every turn STAMPS the model it REALLY runs on as the chat's pin. One rule covers
                # three cases: a new or never-pinned chat gets the effective model (a later change
                # of the default no longer flips a chat in progress); a broken pin (its provider
                # lost its key and fell back) is replaced, so the model bar stops showing a dead
                # pin; a healthy pin resolves to itself and nothing is written. A turn on a
                # fallback only because a card RESTS (out of quota, signed out) keeps the owner's
                # pin: `_pin_to_stamp` sees to that.
                try:
                    pin_stamp = _pin_to_stamp(mcfg, session_row, prov, api_model)
                    if pin_stamp:
                        store.set_pinned_model(conv_sid, *pin_stamp)
                except Exception:  # noqa: BLE001 - an unstamped chat keeps its old pin
                    pass
                # Switching brains mid-chat makes the native thread of EVERY engine but this turn's
                # stale, as it will not hold the turn about to run. Resuming it later leaves that
                # engine blind to what came between and it answers off topic (seen for real). The
                # session store owns the rule (sessions.py): an engine that keeps threads is added
                # there, not with one more clear here.
                cleared_threads = store.clear_native_threads(conv_sid, keep=engine_label)
                if cleared_threads:
                    print(f'[chat] đổi engine sang {engine_label!r}, dọn mạch stale: '
                          f'{", ".join(cleared_threads)}', file=sys.stderr)
                if _CHAT_RUNTIME.get_job(conv_sid):
                    if is_voice and payload.get('utterance_id'):
                        await send_client({'type': 'voice_busy', 'session_id': conv_sid,
                                           'utterance_id': str(payload['utterance_id'])})
                        continue
                    if client_msg:
                        # answered by the error below, so the page stops holding it for a resend
                        await send_client({'type': 'chat_ack', 'session_id': conv_sid,
                                           'client_msg_id': client_msg, 'dup': False,
                                           'rejected': True})
                    await send_raw({'type': 'error', 'content': busy_line(),
                                    'session_id': conv_sid})
                    continue
                # A new message replaces a question waiting for its quota: the scheduled rerun is
                # dropped, or two turns would meet in one chat. "Gửi lại" asks the old one again.
                rerun_dropped = limit_resume.REGISTRY.cancel(conv_sid)
                if rerun_dropped:
                    await send_raw({'type': 'resume', 'session_id': conv_sid, 'state': 'cancelled'})
                voice_receipt = None
                # Row id of the owner's message in the store (Resonance M2): one goal per id.
                stored_mid = 0
                utterance = str(payload.get('utterance_id') or '') if is_voice else ''
                if not utterance:
                    if client_msg and store.message_by_client_id(conv_sid, client_msg):
                        # The same message came in on another socket while this one got ready (no
                        # await sits between this check and the insert below, so one copy passes).
                        await send_client({'type': 'chat_ack', 'session_id': conv_sid,
                                           'client_msg_id': client_msg, 'dup': True,
                                           'running': bool(_CHAT_RUNTIME.get_job(conv_sid))})
                        continue
                    stored_mid = store.append_message(conv_sid, "user", user_message, client_msg_id=client_msg or None)
                    if client_msg:
                        await send_client({'type': 'chat_ack', 'session_id': conv_sid,
                                           'client_msg_id': client_msg, 'dup': False})
                else:
                    try:
                        receipt = answer_receipt or voice_turn_protocol.commit(
                            store, conv_sid, utterance, heard_raw,
                            str(payload.get('response_policy') or 'auto'),
                            payload.get('continuation_of'))
                    except ValueError as refused:
                        await send_client({'type': 'voice_commit_error', 'session_id': conv_sid,
                                           'utterance_id': utterance, 'content': str(refused)})
                        continue
                    asked = bool(answer_receipt) or bool(receipt.get('answer_requested'))
                    voice_receipt = {'type': 'voice_receipt', **receipt, 'utterance_id': utterance,
                                     'session_id': conv_sid, 'answer_requested': asked}
                    # a repeat, or speech only to be acknowledged: confirm it, run nothing
                    if not answer_receipt and (not receipt['created']
                                               or receipt['response_policy'] == 'ack_only'):
                        await send_client(voice_receipt)
                        continue
                    stored_mid = int(receipt.get('message_id') or 0)
                # The bubble still holds the raw hearing: send the sentence with the names fixed,
                # so the owner sees what Naota understood, the raw words small under it.
                if raw_speech:
                    await send_raw({'type': 'user_text', 'session_id': conv_sid,
                                    'text': nghe_sua.split_ui_context(user_message)[1],
                                    "raw": raw_speech,
                                    'voice_turn_id': str(payload.get('voice_turn_id') or '')})
                turn_tag = f'chat:{conv_sid[:12]}:{uuid.uuid4().hex[:8]}'
                runtime_trace = _CONTEXT_RUNTIME.start_turn(conv_sid, brain, 'dashboard')
                # How to open a follow-up turn here: when background work this turn leaves is
                # done, tien_trinh_nen calls it to finish the job (add audio, check, send a file).
                _NOI_TIEP_WEB[conv_sid] = (
                    lambda _t, _d, _s=conv_sid, _b=brain: _start_followup_turn(_s, _t, _b, _d))
                # The main chat CALLED this partner with a "/" command (the page sends it with each
                # message). It counts only in a partner's chat, never pointing at the chat itself.
                chat_row = store.get_session(conv_sid) or {}
                persona = workflow_chat.persona_cua_phien(chat_row)
                origin_chat = str(payload.get("origin_chat") or '').strip()
                if origin_chat == conv_sid or not persona:
                    origin_chat = ''
                ticket = {'runtime_task_id': runtime_trace.task_id if runtime_trace else '',
                          'runtime_step_id': runtime_trace.step_id if runtime_trace else ''}
                has_attachments = bool(payload.get('attachments') or payload.get('files'))
                order = None if is_voice else names_assistants(chat_row, user_message)
                if order:
                    task = asyncio.create_task(run_broadcast_turn(
                        order, conv_sid, user_message, brain, runtime_trace))
                    _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, **ticket)
                    continue
                # In a workflow:<slug> chat each message is one run of the workflow, not a
                # question for the main brain. This comes BEFORE Voice V2: the Partners page has
                # no mic.
                if persona and persona[0] == 'workflow':
                    # A message ABOUT the workflow ("update the workflow...", "merge some steps")
                    # goes to the MAIN brain, which reads and edits the file, instead of turning
                    # into the `{{input}}` of a run. That happened: "review the 7-step workflow,
                    # cut steps" became the brief, ran 640 seconds and returned an unrelated
                    # article review, on the plan's quota. The Run button sends `wf_run`, so it
                    # always runs and is never second-guessed.
                    wf_choice, wf_message = workflow_chat.quyet_dinh_luot(
                        user_message, ep_chay=bool(payload.get("wf_run")))
                    if wf_choice == 'tra_loi':
                        wf_name, wf_block = _khoi_quy_trinh_mo(brain, persona[1])
                        # Say AT ONCE that no run starts: the right column still shows the last
                        # run, and silence would leave the owner waiting for one that never comes.
                        await send_raw({'type': 'system', 'session_id': conv_sid,
                                        'content': workflow_chat.tin_khong_chay(wf_name)})
                        task = asyncio.create_task(run_turn(
                            conv_sid, wf_block + '\n\n' + wf_message, brain, turn_tag,
                            runtime_trace, has_attachments, goc_chat=origin_chat,
                            user_mid=stored_mid,
                            user_text=nghe_sua.split_ui_context(user_message)[1]))
                    else:
                        task = asyncio.create_task(run_workflow_turn(
                            conv_sid, wf_message, brain, turn_tag, runtime_trace, persona[1],
                            goc_chat=origin_chat))
                    _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, **ticket)
                    if voice_receipt:
                        await send_client(voice_receipt)
                    continue
                # Voice V2: a message from the MIC (`voice: true`) goes to run_voice_turn when the
                # fast lane and its voice brain are set in Settings; anything else to run_turn.
                voice_conf = None
                if is_voice and not has_attachments:
                    try:
                        voice_conf = voice_brain.config_from_settings(cfgmod.read_settings())
                    except Exception:  # noqa: BLE001 - no fast lane, the main brain answers
                        voice_conf = None
                    _bao_lan_nhanh_bo_qua(voice_conf)
                ledger_row = None
                if voice_conf and voice_conf.get("mode") == "fast" and voice_conf.get('provider'):
                    turn_coro = run_voice_turn(
                        conv_sid, user_message, brain, turn_tag, runtime_trace, voice_conf,
                        voice_turn_id=str(payload.get('voice_turn_id') or ''),
                        giu_ban_chep=bool(utterance), user_mid=stored_mid)
                else:
                    # `effort` holds for this one message and is never saved; _do_turn ignores
                    # anything off the ladder. Naota Gate used to send it per message and now pins
                    # the chat's effort instead (model_gates.pin_effort).
                    turn_coro = run_turn(
                        conv_sid, user_message, brain, turn_tag, runtime_trace, has_attachments,
                        goc_chat=origin_chat, user_mid=stored_mid,
                        effort=str(payload.get('effort') or ''))
                    # 16/11/2026: the owner's question goes on disk with its job (`turn=`), so a
                    # restart midway answers it again (the ledger of turns in flight,
                    # `_resume_cut_turns`). The runtime writes it rather than this block, since
                    # tests run this block and `run_turn` alone with stubs.
                    ledger_row = {'user_mid': stored_mid, 'user_message': user_message,
                                  'user_text': None, 'brain': brain}
                if utterance:
                    turn_coro = voice_turn_protocol.run(turn_coro, store, conv_sid, utterance)
                task = asyncio.create_task(turn_coro)
                _CHAT_RUNTIME.register_job(conv_sid, task, turn_tag, **ticket, turn=ledger_row)
                if voice_receipt:
                    await send_client(voice_receipt)
            except (WebSocketDisconnect, asyncio.CancelledError):
                raise
            except Exception as failure:  # noqa: BLE001 - see the comment above this try
                await _message_failed(payload, failure)
    except WebSocketDisconnect:
        return  # the page closed the socket: the normal way out
    finally:
        # Only this page stops listening. Its jobs run on and save their own results.
        _CHAT_RUNTIME.remove_client(client_id)
