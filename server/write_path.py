"""Chat turns that skip the full engine loop, plus the background measurements around them.

Four short roads leave a chat turn here instead of the usual agent loop:

- the guarded write: one round drafts the arguments and asks the owner for a code, a later
  round runs the tool once after the code is typed back;
- the fast path: one model call with a compiled capsule, no tools at all;
- the read-only path: pick arguments, read through the gateway, answer from the evidence;
- the read-only orchestrator, which owns its own steps and only needs a socket adapter here.

Around them sit the shadow measurements (what the capability resolver and the quality gate
would have said), which run off the hot path and never reach the user when they fail, and the
schedule-cancel gateway that lets any engine delete a reminder.

The singletons these roads use (context runtime, registry, executor, compiler, quality gate)
belong to main.py, and tests swap them there. Every one of them is therefore fetched through
`WritePathDeps` at the moment it is needed, never kept in this module.
"""

import asyncio
import contextlib
import json
import sys
from collections.abc import Callable
from typing import Any, NamedTuple

import capability_resolver
import context_compiler
import engine
import mcp_hub
import usage_store

# The engine name a frame carries when the gateway itself, not a model, wrote the text.
GATEWAY_ENGINE = 'naota-gateway'


class WritePathDeps(NamedTuple):
    """What main.py lends this module. Each field is called when needed, so a value replaced on
    main (by a test or a reload) is the one in use."""

    context_runtime: Callable[[], Any]
    capability_registry: Callable[[], Any]
    capability_resolver: Callable[[], Any]
    capability_executor: Callable[[], Any]
    context_compiler: Callable[[], Any]
    quality_gate: Callable[[], Any]
    write_canary: Callable[[], Any]
    readonly_orchestrator: Callable[[], Any]
    pending_writes: Callable[[], dict]
    pending_writes_cap: Callable[[], int]
    shadow_jobs: Callable[[], set]
    ctx_frame: Callable[..., dict]
    api_stream: Callable[..., Any]
    brain_root: Callable[[Any], Any]
    compile_shadow: Callable[..., Any]   # main's compiler, run in a worker thread


_deps: WritePathDeps | None = None


def configure(deps: WritePathDeps) -> None:
    """Called once by main.py right after this module is imported."""
    global _deps
    _deps = deps


def last_user_text(messages) -> str:
    """The newest user message when its content is a plain string; otherwise ''."""
    for item in reversed(messages or []):
        if isinstance(item, dict) and item.get('role') == 'user':
            content = item.get('content')
            return content if isinstance(content, str) else ''
    return ''


async def hub_inventory_discover(mode, brain_root):
    """Discovery callback shared by the lazy canaries.

    'refresh_full' asks for a forced refresh at the full level; any other mode is used as it is.
    The answer is the hub's registry inventory for that level.
    """
    forced = mode == 'refresh_full'
    level = 'full' if forced else mode
    await mcp_hub.discover_all(level, vault_root=brain_root, force_refresh=forced)
    return mcp_hub.registry_inventory(level, vault_root=brain_root)


async def _send(ws, frame: dict) -> None:
    await ws.send_text(json.dumps(frame))


# ---- Guarded writes: propose first, run only after the owner types the code back ----

def _write_proposal_text(status: str, registered: dict, args: dict, capability_name: str) -> str:
    """What the owner reads once the write intent went (or failed to go) into the ledger.

    A prepared intent shows its confirmation code twice: inside the NAOTA_ASK buttons and in a
    sentence to type, for channels that draw no buttons.
    """
    if status == 'duplicate':
        state = registered.get('invocation_status')
        return ('Hành động này đã được ghi nhận trước đó nên Naota KHÔNG chạy lại. '
                f'Trạng thái hiện tại: {state}.')
    if status == 'locked':
        return ('Đang có một hành động ghi khác trên cùng tài nguyên chưa kết thúc. '
                'Naota dừng để tránh ghi chồng; bạn xử lý xong việc kia rồi nhắn lại.')
    if status != 'prepared':
        return ('Không ghi được ý định vào sổ nên Naota dừng trước khi gọi tool. '
                'Chưa có gì thay đổi.')
    code = str(registered.get('confirmation_code')).strip()
    shown_args = ', '.join(
        f'{key}={json.dumps(args[key], ensure_ascii=False)}' for key in sorted(args)
    )[:600]
    # The approve chip sends its own label back as the user's message, so the label carries this
    # intent's code: an approval stays bound to one action, and a stray "ok" approves nothing.
    ask = {
        'question': f'Chạy hành động ghi này chứ? ({capability_name})',
        'header': 'Duyệt ghi',
        'options': [
            {'label': f'Xác nhận {code}', 'desc': 'Chạy thật, không hoàn tác được'},
            {'label': 'Huỷ', 'desc': 'Không chạy, bỏ ý định này'},
        ],
    }
    parts = (
        f'Naota chuẩn bị chạy hành động ghi: {capability_name}.\n',
        f'Tham số: {shown_args}\n\n',
        'Việc này thay đổi dữ liệu thật và không tự hoàn tác được, nên Naota ',
        'CHƯA chạy. Bạn bấm nút duyệt bên dưới, hoặc nhắn lại đúng câu: ',
        f'XAC NHAN {code}\n',
        'Không muốn nữa thì nhắn: huỷ\n',
        '<!-- NAOTA_ASK: ' + json.dumps(ask, ensure_ascii=False) + ' -->',
    )
    return ''.join(parts)


def _keep_pending_write(invocation_id, args: dict) -> None:
    """Hold approved-to-be arguments in memory, dropping the oldest when the table is full."""
    table = _deps.pending_writes()
    if len(table) >= _deps.pending_writes_cap():
        oldest = next(iter(table))
        table.pop(oldest, None)
    table[str(invocation_id or '')] = dict(args)


async def _execute_write_proposal(plan, provider: str, api_key: str, model: str, reasoning: str,
                                  ws, session_id: str, runtime_trace):
    """First round of a guarded write. The model drafts the arguments and nothing runs.

    The tool is called on a later turn, and only after the owner sends back the exact code
    shown in the proposal (see `_execute_write_confirmation`).
    """
    runtime = _deps.context_runtime()
    lease = plan.lease
    model_used = model or '?'
    runtime.record_runtime_event(runtime_trace, 'write_path.proposal_started', {
        'provider': provider,
        'model': model_used,
        'model_rounds': 1,
        'capability_id': lease.capability_id,
        'capability_revision': lease.revision,
        'schema_hash': lease.schema_hash,
        'policy_version': plan.policy_version,
        'profile_id': (plan.profile or {}).get('id', ''),
    })
    draft = await engine.single_tool_plan(provider, api_key, model, list(plan.messages),
                                          reasoning, plan.tool_spec)
    spent_in = int(draft.get('input') or 0)
    spent_out = int(draft.get('output') or 0)
    if draft.get('model'):
        model_used = draft['model']
        runtime.set_route(runtime_trace, provider, model_used)
    runtime.consume_quota(runtime_trace, plan.reservation_id, spent_in, spent_out)
    if spent_in or spent_out:
        usage_store.record(provider, model_used, spent_in, spent_out)

    async def answer(text, engine_name):
        frame = {'type': 'response', 'content': text, 'engine': engine_name,
                 'model': model_used, 'session_id': session_id}
        frame.update(_deps.ctx_frame(runtime_trace, spent_in))
        await _send(ws, frame)
        return text, model_used

    async def give_up(stage, reason, text, error_code=None):
        # Nothing has run yet: hand the lease back, note why, say that nothing changed.
        runtime.revoke_capability_lease(runtime_trace, lease.lease_id, reason)
        runtime.record_runtime_event(runtime_trace, 'write_path.failed', {
            'stage': stage, 'error_code': error_code or reason, 'model_rounds': 1, 'tool_calls': 0,
        })
        return await answer(text, GATEWAY_ENGINE)

    if draft.get('status') != 'ok':
        problem = draft.get('error_code')
        return await give_up(
            'argument_planner',
            problem or 'planner_failed',
            'Model không lập được tham số đúng hợp đồng cho hành động ghi này. '
            'Naota đã dừng an toàn, chưa gọi tool và chưa thay đổi gì.',
            error_code=problem or 'unknown',
        )
    args = draft.get('arguments') or {}
    accepted, schema_problem = _deps.capability_executor()._validate(lease, args)
    if not accepted:
        return await give_up(
            'argument_validation',
            schema_problem,
            'Tham số model đề xuất không đạt JSON Schema của capability. '
            'Naota chưa gọi tool và chưa thay đổi gì.',
        )

    ledger = _deps.write_canary().register_proposal(runtime_trace, plan, args, session_id)
    status = ledger.get('status')
    if status == 'prepared' and not str(ledger.get('confirmation_code') or '').strip():
        # A proposal nobody can approve (dead button, meaningless typed reply) is worse than
        # saying plainly that it could not be prepared.
        status = 'no_confirmation_code'
        text = 'Naota không tạo được mã duyệt cho hành động ghi này nên đã dừng. Chưa có gì thay đổi.'
    else:
        text = _write_proposal_text(status, ledger, args, lease.capability_name)
    if status == 'prepared':
        _keep_pending_write(ledger.get('invocation_id'), args)
    else:
        runtime.revoke_capability_lease(runtime_trace, lease.lease_id,
                                        str(status or 'register_failed'))
    runtime.record_runtime_event(runtime_trace, 'write_path.proposed', {
        'register_status': status,
        'model_rounds': 1,
        'tool_calls': 0,
        'capability_id': lease.capability_id,
        'invocation_id': ledger.get('invocation_id', ''),
    })
    return await answer(text, provider)


def _confirmed_write_message(state, result) -> str | None:
    """The sentence for a finished confirmed write; None for UNKNOWN, which needs a re-check."""
    if state == 'SUCCEEDED':
        proof = result.get('evidence')
        if proof is None:
            return 'Đã thực hiện xong hành động ghi.'
        return f'Đã thực hiện xong hành động ghi.\n\nNguồn: {proof.ref}'
    if state == 'FAILED_FINAL':
        return ('Tool báo lỗi rõ ràng nên hành động KHÔNG được thực hiện. '
                f"Mã lỗi: {result.get('error_code')}.")
    if state == 'UNKNOWN':
        return None
    return ('Naota dừng trước khi gọi tool vì ý định ghi không còn hợp lệ. '
            f"Mã: {result.get('error_code')}.")


def _reconciled_message(verdict_state) -> str:
    """The sentence after a dropped connection, once a read decided whether the write landed."""
    if verdict_state == 'SUCCEEDED':
        return ('Kết nối bị gián đoạn giữa chừng nên Naota đã kiểm chứng lại bằng một '
                'lệnh đọc: hành động ĐÃ được thực hiện. Naota không chạy lại.')
    if verdict_state == 'FAILED_FINAL':
        return ('Kết nối bị gián đoạn, Naota kiểm chứng lại bằng lệnh đọc và thấy hành '
                'động CHƯA được thực hiện. Nhắn lại nếu muốn Naota làm lại.')
    return ('Kết nối bị gián đoạn và Naota KHÔNG kiểm chứng được là hành động đã '
            'chạy hay chưa. Naota tuyệt đối không chạy lại để tránh làm hai lần. '
            'Hãy kiểm tra trực tiếp bên hệ thống đích rồi báo lại.')


async def _execute_write_confirmation(plan, ws, session_id: str, runtime_trace, brain,
                                      provider: str, model: str):
    """Second round of a guarded write: the owner typed the right code, so the tool runs once.

    No model takes part. The arguments were approved a round earlier and their hash pins them,
    so nothing can alter them between the approval and the call.
    """
    runtime = _deps.context_runtime()
    intent = plan.invocation or {}
    intent_id = str(intent.get('id') or '')
    intent_lease = str(intent.get('lease_id') or '')
    canary = _deps.write_canary()
    policy = canary.policy()
    capability_id = str(intent.get('capability_id') or '')
    vault = _deps.brain_root(brain)
    matches = _deps.capability_registry().get_capabilities([capability_id], vault)
    capability = matches[0] if len(matches) == 1 else None
    profile = None if capability is None else policy.profile_for(capability)

    async def answer(text: str) -> str:
        frame = {'type': 'response', 'content': text, 'engine': GATEWAY_ENGINE,
                 'model': model, 'session_id': session_id}
        frame.update(_deps.ctx_frame(runtime_trace, 0))
        await _send(ws, frame)
        return text

    def finish(state: str, code: str) -> None:
        runtime.finish_write_invocation(runtime_trace, intent_id, intent_lease, state,
                                        error_code=code)

    moved = capability is not None and (
        capability.get('capability_revision') != intent.get('capability_revision'))
    if profile is None or moved:
        finish('FAILED_VALIDATION', 'capability_changed_since_proposal')
        return await answer(
            'Capability đã thay đổi kể từ lúc Naota đề xuất, nên hành động ghi bị '
            'huỷ để không chạy nhầm phiên bản cũ. Chưa có gì thay đổi.')

    # The raw arguments never go into the trace. They wait in this process only, keyed by the
    # invocation id, so a restart in between loses them on purpose.
    approved_args = _deps.pending_writes().pop(intent_id, None)
    if approved_args is None:
        finish('FAILED_FINAL', 'approved_arguments_unavailable')
        return await answer(
            'Naota không còn giữ tham số đã được duyệt (tiến trình đã khởi động lại), '
            'nên không chạy hành động ghi này. Bạn nhắn lại yêu cầu để Naota đề xuất mới.')

    tool = capability['name']
    route = None
    try:
        _tools, routes = await mcp_hub.discover_all('write', vault_root=vault)
        route = routes.get(tool)
    except Exception as exc:
        runtime.record_runtime_event(runtime_trace, 'write.discovery_failed',
                                     {'mode': 'confirm', 'error_type': type(exc).__name__})
    callable_route = bool(route) and callable(route.get('call'))
    if not callable_route or str(route.get('effect') or '') != 'write':
        finish('FAILED_FINAL', 'write_route_unavailable')
        return await answer(
            'Không còn đường gọi tool ghi này, Naota dừng an toàn. Chưa có gì thay đổi.')

    await _send(ws, {'type': 'tool_call', 'tool': tool,
                     'content': f'⚙ MCP write (đã xác nhận): {tool}'})
    timeout = float(profile.get('timeout_seconds') or 30)
    result = await canary.execute_confirmed(runtime_trace, intent, route['call'], approved_args,
                                            timeout, str(intent.get('actor_hash') or ''))
    state = result.get('status')
    message = _confirmed_write_message(state, result)
    if message is None:
        verdict = await canary.reconcile_unknown(runtime_trace, intent, vault, profile)
        message = _reconciled_message(verdict.get('status'))
    runtime.record_runtime_event(runtime_trace, 'write_path.completed', {
        'status': state,
        'model_rounds': 0,
        'tool_calls': 0 if state == 'REJECTED' else 1,
        'capability_id': capability_id,
        'invocation_id': result.get('invocation_id', ''),
    })
    return await answer(message)


# ---- Shadow measurements: run after or beside the turn, never able to break it ----

def _track_shadow_task(coro) -> None:
    """Start a background observation; if it cannot even start, close it quietly."""
    try:
        job = asyncio.create_task(coro)
    except Exception:
        with contextlib.suppress(Exception):
            coro.close()
        return
    running = _deps.shadow_jobs()
    running.add(job)
    job.add_done_callback(running.discard)


def _shadow_failure(trace, prefix: str, exc: BaseException) -> dict:
    """The shadow record for a failed observation. Only the exception class is kept: its text
    can carry file paths or source."""
    return {
        'policy_version': capability_resolver.RESOLVER_POLICY_VERSION,
        'registry_revision': trace.registry_revision,
        'miss_class': prefix + type(exc).__name__,
    }


def _schedule_registry_shadow(trace, brain, tools, route, query, provider, model,
                              kind='unknown', actor_mode='full') -> None:
    """Find out, away from the hot path, which capability the resolver would have chosen.

    `actor_mode` has to be the permission level the turn really runs at. Assuming 'full' would
    over-grant for a suggest or auto loop, and misses caused by permissions would never show.
    """
    if not trace:
        return
    from improvement_task_skill_scope import has_binding
    if has_binding():
        # A frozen task descriptor is its owner's, not the shared derived store's; skipping an
        # optional measurement is the safe side.
        return
    level = str(actor_mode or 'full')
    who = provider or 'unknown'
    which = model or 'unknown'
    goal = query or ''

    async def observe():
        runtime = _deps.context_runtime()
        root = _deps.brain_root(brain)
        try:
            registry = _deps.capability_registry()
            await asyncio.to_thread(registry.refresh_tools, root, tools or [], route or {})
            await asyncio.to_thread(registry.refresh_model_profile, who, which, kind, True,
                                    {'observed': True})
            actor = capability_resolver.ActorPolicy(mode=level, channel=trace.channel)
            picked = await asyncio.to_thread(_deps.capability_resolver().resolve, goal, root, actor)
            picked = {**picked, 'actor_mode': level}
            runtime.record_shadow_resolution(trace, picked)
            ask = context_compiler.CompileRequest(
                task_id=trace.task_id, step_id=trace.step_id, objective=goal, brain=root,
                channel=trace.channel, provider=who, model=which, model_kind=kind)
            compiled = await asyncio.to_thread(_deps.compile_shadow, ask, picked)
            calibration = runtime.token_estimate_stats(provider, model)
            report = dict(compiled.trace_report)
            report['calibration_samples'] = calibration.get('samples', 0)
            report['median_abs_pct_error'] = calibration.get('median_abs_pct_error', 0)
            runtime.record_compiler_shadow(trace, report)
        except Exception as exc:
            runtime.record_shadow_resolution(trace, _shadow_failure(trace, 'shadow_error:', exc))

    _track_shadow_task(observe())


def _schedule_registry_discovery_shadow(trace, brain, query, provider, model,
                                        kind='cli', actor_mode='full') -> None:
    """For CLI engines, which bring their own tools: refresh the hub inventory in the background,
    then take the same measurement as an API turn."""
    if not trace:
        return

    async def refresh_first():
        vault = _deps.brain_root(brain)
        try:
            await mcp_hub.discover_all('full', vault_root=vault, include_ambient=True)
            listed, routes = mcp_hub.registry_inventory('full', vault_root=vault,
                                                        include_ambient=True)
            _schedule_registry_shadow(trace, brain, listed, routes, query, provider, model,
                                      kind, actor_mode)
        except Exception as exc:
            _deps.context_runtime().record_shadow_resolution(
                trace, _shadow_failure(trace, 'discovery_error:', exc))

    _track_shadow_task(refresh_first())


def _record_quality_shadow(trace, objective: str, response: str, channel: str) -> None:
    """Score a finished answer for the diagnostics page and nothing else.

    The reply already exists when this runs, so every error stays here: one escaping would turn
    a good turn into an error message.
    """
    if not trace:
        return
    try:
        report = _deps.context_compiler().report_for_task(trace.task_id)
        verdict = _deps.quality_gate().evaluate(objective, response, channel,
                                                had_error=bool(trace.had_error),
                                                compiler_report=report)
        _deps.context_runtime().record_quality_shadow(trace, verdict.trace_report())
    except Exception as exc:
        print('[quality shadow] ' + type(exc).__name__, file=sys.stderr)


# ---- Fast path: one model call, no tools ----

_FAST_PATH_BUDGET_FIELDS = (
    'capsule_hash', 'estimated_input_tokens', 'reserved_input_tokens',
    'reserved_output_tokens', 'policy_version',
)


async def fast_path_round(plan, provider: str, api_key: str, model: str, reasoning: str,
                          runtime_trace, objective: str = '', quiet_on_error: bool = False,
                          channel: str = 'dashboard', on_text=None, on_error=None):
    """One fast-path call that knows nothing about the channel. Returns (text, model, tokens_in).

    Kept apart from the socket wrapper so Telegram and the other outside channels save the same
    tokens as the dashboard. `on_text(piece)` and `on_error(text)` deliver as the reply comes;
    without them the call stays silent and the caller sends the final text itself.

    With `quiet_on_error` a stream error is only traced, and an empty reply returns ('', model, 0)
    so the caller can hand the turn to the full engine without leaving a blank bubble behind.
    """
    runtime = _deps.context_runtime()
    model_seen = model or '?'
    pieces = []
    spent = {'in': 0, 'out': 0}
    opening = {'provider': provider, 'model': model_seen, 'model_rounds': 1}
    for field in _FAST_PATH_BUDGET_FIELDS:
        opening[field] = getattr(plan, field)
    runtime.record_runtime_event(runtime_trace, 'fast_path.started', opening)
    async for event in _deps.api_stream(provider, api_key, model, list(plan.messages), reasoning):
        kind = event['type']
        if kind == 'usage':
            spent['in'] += int(event.get('input') or 0)
            spent['out'] += int(event.get('output') or 0)
        elif kind == 'text':
            pieces.append(event['content'])
            if on_text:
                await on_text(event['content'])
        elif kind == 'meta':
            model_seen = event.get('model') or model_seen
            runtime.set_route(runtime_trace, provider, model_seen)
        elif kind == 'error':
            if quiet_on_error:
                # The full engine answers instead, so the user still gets a reply; the trace
                # keeps the miss for the diagnostics page.
                runtime.record_runtime_event(runtime_trace, 'fast_path.stream_error',
                                             {'provider': provider, 'model': model_seen})
            elif on_error:
                await on_error(event['content'])
    text = ''.join(pieces)
    if quiet_on_error and not text.strip():
        runtime.record_runtime_event(runtime_trace, 'fast_path.empty',
                                     {'provider': provider, 'model': model_seen})
        return '', model_seen, 0
    if spent['in'] or spent['out']:
        usage_store.record(provider, model_seen, spent['in'], spent['out'])
        runtime.consume_quota(runtime_trace, plan.reservation_id, spent['in'], spent['out'])
    task_id = runtime_trace.task_id if runtime_trace else ''
    verdict = _deps.quality_gate().evaluate(
        objective, text, channel,
        had_error=bool(runtime_trace and runtime_trace.had_error),
        compiler_report=_deps.context_compiler().report_for_task(task_id),
    )
    runtime.record_runtime_event(runtime_trace, 'quality.canary',
                                 {**verdict.trace_report(), 'model_rounds': 1})
    runtime.record_runtime_event(runtime_trace, 'fast_path.completed', {
        'provider': provider,
        'model': model_seen,
        'model_rounds': 1,
        'response_chars': len(text),
        'quality_status': verdict.status,
        'channel': channel,
    })
    return text, model_seen, spent['in']


async def fast_path_over_socket(plan, provider: str, api_key: str, model: str, reasoning: str,
                                ws, session_id: str, runtime_trace, objective: str = '',
                                quiet_on_error: bool = False):
    """The dashboard's fast path: stream the pieces into the chat box, then close the turn."""

    async def stream_piece(piece):
        await _send(ws, {'type': 'stream', 'content': piece, 'tts': False})

    async def show_error(problem):
        await _send(ws, {'type': 'error', 'content': problem})

    text, model_used, spent_in = await fast_path_round(
        plan, provider, api_key, model, reasoning, runtime_trace, objective, quiet_on_error,
        channel='dashboard', on_text=stream_piece, on_error=show_error)
    if quiet_on_error and not text.strip():
        return '', model_used
    # The closing frame carries the route and token line as well, so even the cheapest turn can
    # show that it took the fast path.
    closing = {'type': 'response', 'content': text, 'engine': provider, 'model': model_used,
               'session_id': session_id}
    closing.update(_deps.ctx_frame(runtime_trace, spent_in))
    await _send(ws, closing)
    return text, model_used


# ---- Read-only roads ----

def _orchestrator_frame(kind: str, payload: dict, turn_task):
    """The chat frame for one orchestrator progress event, or None for events not shown."""
    if kind == 'started':
        most = payload.get('candidate_count', 0)
        return {'type': 'system',
                'content': f'Orchestrator read-only: tối đa {most} '
                           'capability ứng viên, có checkpoint/resume.',
                'task_id': payload.get('task_id') or turn_task}
    if kind == 'plan':
        count = payload.get('step_count', 0)
        cycle = payload.get('cycle', 0)
        return {'type': 'system', 'content': f'Đã lập {count} read step cho vòng {cycle}.',
                'task_id': turn_task}
    if kind == 'tool_call':
        tool = payload.get('tool')
        return {'type': 'tool_call', 'tool': tool or 'read-only',
                'content': f"⚙ MCP read-only: {tool or 'capability'}", 'task_id': turn_task}
    if kind == 'tool_result':
        ref = payload.get('evidence_ref') or ''
        return {'type': 'tool_result', 'content': f'Evidence đã lưu: {ref}',
                'task_id': turn_task}
    return None


async def _execute_readonly_orchestrator(plan, provider: str, api_key: str, model: str,
                                         reasoning: str, ws, session_id: str, runtime_trace):
    """A thin socket adapter. The read-only runtime owns the steps, the budget and the
    checkpoints; this only turns its events into chat frames."""
    turn_task = runtime_trace.task_id

    async def emit(kind: str, payload: dict):
        frame = _orchestrator_frame(kind, payload, turn_task)
        if frame is not None:
            await _send(ws, frame)

    done = await _deps.readonly_orchestrator().run(plan, api_key, reasoning, emit,
                                                    _deps.api_stream)
    model_used = done.model or model or '?'
    if done.tokens_in or done.tokens_out:
        usage_store.record(provider, model_used, done.tokens_in, done.tokens_out, done.cost_usd)
    runtime = _deps.context_runtime()
    if done.status != 'COMPLETED':
        runtime.note_error(runtime_trace, done.stop_reason or done.status)
    runtime.record_runtime_event(runtime_trace, 'orchestrator.completed', {
        'status': done.status,
        'stop_reason': done.stop_reason,
        'model_rounds': done.model_rounds,
        'evidence_count': len(done.evidence_refs),
        'input_tokens': done.tokens_in,
        'output_tokens': done.tokens_out,
        'cost_usd': done.cost_usd,
    })
    # The runtime held the text back until its quality check passed, so it goes out in one piece.
    await _send(ws, {'type': 'stream', 'content': done.text, 'tts': False,
                     'task_id': done.task_id})
    closing = {'type': 'response', 'content': done.text, 'engine': provider,
               'model': model_used, 'session_id': session_id, 'task_id': done.task_id,
               'stop_reason': done.stop_reason, 'evidence_refs': list(done.evidence_refs)}
    closing.update(_deps.ctx_frame(runtime_trace, 0))
    await _send(ws, closing)
    return done.text, model_used


def _fallback_payload(evidence, lease, tool_name) -> dict:
    """What the final round reads when the executor's own payload is not valid JSON."""
    return {
        'evidence_ref': evidence.ref,
        'source_type': evidence.source_type,
        'capability_id': lease.capability_id,
        'capability_name': tool_name,
        'capability_revision': lease.revision,
        'content_hash': evidence.content_hash,
        'excerpt': evidence.inline_excerpt,
    }


async def _execute_readonly_path(plan, provider: str, api_key: str, model: str, reasoning: str,
                                 ws, session_id: str, runtime_trace, objective: str,
                                 actor_id: str):
    """At most two model rounds: choose the arguments, read through the gateway, then answer
    from the evidence that read produced."""
    runtime = _deps.context_runtime()
    lease = plan.lease
    seen = {'model': model or '?', 'in': 0, 'out': 0}

    def count(source):
        seen['in'] += int(source.get('input') or 0)
        seen['out'] += int(source.get('output') or 0)

    def bill(floor_in=0, floor_out=0):
        runtime.consume_quota(runtime_trace, plan.reservation_id,
                              max(seen['in'], floor_in), max(seen['out'], floor_out))

    def closing_frame(text, engine_name):
        return {'type': 'response', 'content': text, 'engine': engine_name,
                'model': seen['model'], 'session_id': session_id,
                **_deps.ctx_frame(runtime_trace, seen['in'])}

    async def stop(text: str, failure: dict):
        """Close the turn for the gateway after a safe early stop."""
        runtime.record_runtime_event(runtime_trace, 'readonly_path.failed', failure)
        await _send(ws, closing_frame(text, GATEWAY_ENGINE))
        return text, seen['model']

    opening = {'provider': provider, 'model': seen['model'], 'model_rounds': 2}
    for name in ('capability_id', 'revision', 'schema_hash'):
        key = 'capability_revision' if name == 'revision' else name
        opening[key] = getattr(lease, name) if lease else ''
    for field in ('estimated_input_tokens', 'reserved_input_tokens', 'reserved_output_tokens',
                  'policy_version'):
        opening[field] = getattr(plan, field)
    runtime.record_runtime_event(runtime_trace, 'readonly_path.started', opening)

    choice = await engine.single_tool_plan(provider, api_key, model, list(plan.messages),
                                           reasoning, plan.tool_spec)
    count(choice)
    if choice.get('model'):
        seen['model'] = choice['model']
        runtime.set_route(runtime_trace, provider, seen['model'])
    if choice.get('status') != 'ok':
        problem = choice.get('error_code')
        if lease:
            runtime.revoke_capability_lease(runtime_trace, lease.lease_id,
                                            problem or 'planner_failed')
        # A provider that crashed leaves its bill unknown: charge a careful estimate rather
        # than the zero that was observed.
        crashed = str(problem or '').startswith('provider_exception:')
        bill(plan.estimated_input_tokens if crashed else 0,
             plan.reserved_output_tokens // 2 if crashed else 0)
        return await stop(
            'Model không tạo được arguments đúng contract cho capability read-only. Naota đã '
            'dừng an toàn, chưa gọi tool và không tự chuyển sang vòng agent cũ.',
            {'stage': 'argument_planner', 'error_code': problem or 'unknown',
             'model_rounds': 1, 'tool_calls': 0},
        )

    tool_name = lease.capability_name
    await _send(ws, {'type': 'tool_call', 'tool': tool_name,
                     'content': f'⚙ MCP read-only: {tool_name}'})
    read = await _deps.capability_executor().invoke(runtime_trace, actor_id, lease,
                                                    choice.get('arguments'), plan.route_call)
    evidence = read.evidence
    if evidence is None or read.status != 'SUCCEEDED':
        bill()
        text = ('Capability read-only đã dừng an toàn trước vòng tổng hợp. Mã trạng thái: '
                f'{read.error_code or read.status}.')
        if evidence:
            text = f'{text} Evidence đã lưu: {evidence.ref}'
        return await stop(text, {'stage': 'capability_execute', 'error_code': read.error_code,
                                 'model_rounds': 1, 'tool_calls': 1})

    await _send(ws, {'type': 'tool_result', 'content': f'Evidence đã lưu: {evidence.ref}'})
    try:
        model_payload = json.loads(read.model_payload)
    except (TypeError, json.JSONDecodeError):
        model_payload = _fallback_payload(evidence, lease, tool_name)
    compiler = _deps.context_compiler()
    compiled = compiler.compile_evidence_final(plan.compile_request, model_payload)
    if compiled.capsule is None or compiled.status != 'compiled':
        bill()
        return await stop(
            'Đã đọc dữ liệu và lưu evidence nhưng capsule tổng hợp vượt policy hiện tại. Bạn có '
            f'thể dùng lại nguồn này: {evidence.ref}',
            {'stage': 'final_compile', 'error_code': compiled.status, 'model_rounds': 1,
             'tool_calls': 1, 'evidence_id': evidence.id},
        )

    written = []
    broke = False
    final_messages = list(compiled.capsule.rendered_request.get('messages') or [])
    async for event in _deps.api_stream(provider, api_key, model, final_messages, reasoning):
        kind = event['type']
        if kind == 'usage':
            count(event)
        elif kind == 'text':
            written.append(event['content'])
        elif kind == 'meta':
            seen['model'] = event.get('model') or seen['model']
            runtime.set_route(runtime_trace, provider, seen['model'])
        elif kind == 'error':
            broke = True
            runtime.note_error(runtime_trace, 'readonly_final_engine_error')
    reply = ''.join(written) or (
        'Vòng tổng hợp không trả nội dung, nhưng dữ liệu đọc được đã lưu an toàn tại '
        + evidence.ref)

    if seen['in'] or seen['out']:
        usage_store.record(provider, seen['model'], seen['in'], seen['out'])
    if broke:
        bill(plan.reserved_input_tokens, plan.reserved_output_tokens)
    else:
        bill()
    # The gate reads the model's own words before the source line is appended; appending first
    # would make the missing-evidence check impossible to trip.
    verdict = _deps.quality_gate().evaluate(
        objective, reply, 'dashboard', had_error=broke, compiler_report=compiled.trace_report,
        expected_evidence_ref=evidence.ref, read_only=True)
    if evidence.ref not in reply:
        reply = f'{reply}\n\nNguồn: {evidence.ref}'
    blocked = 'false_action_claim' in verdict.reasons
    if blocked:
        reply = ('Bản tổng hợp của model đã bị Quality Gate chặn vì có tuyên bố hành động không '
                 'phù hợp với lease read-only. Dữ liệu gốc vẫn được giữ an toàn tại '
                 + evidence.ref)
    # The final round was held back so a blocked claim never reaches the screen.
    await _send(ws, {'type': 'stream', 'content': reply, 'tts': False})
    runtime.record_runtime_event(runtime_trace, 'quality.canary', {
        **verdict.trace_report(), 'model_rounds': 2, 'evidence_id': evidence.id,
        'response_blocked': blocked,
    })
    runtime.record_runtime_event(runtime_trace, 'readonly_path.completed', {
        'provider': provider,
        'model': seen['model'],
        'model_rounds': 2,
        'tool_calls': 1,
        'response_chars': len(reply),
        'quality_status': verdict.status,
        'evidence_id': evidence.id,
    })
    await _send(ws, closing_frame(reply, provider))
    return reply, seen['model']


# ---- Cancelling a reminder or cron job, for every engine ----

async def _schedule_cancel_action(message: str, brain):
    """Delete a reminder or cron job whatever the engine, function calling or not.

    The gateway only acts on an unambiguous target, so engines without tool calls can cancel
    schedules too and the never-guess rule still holds. None: the message asks for no cancel.
    """
    conversation = [{'role': 'user', 'content': message or ''}]
    if not engine._schedule_cancel_request(conversation):
        return None
    try:
        tools, route = await mcp_hub.discover_all('full', vault_root=_deps.brain_root(brain))
        return await engine.schedule_cancel_gateway(conversation, tools, route)
    except Exception as exc:
        return {'handled': False, 'calls': [],
                'error': f'Không truy cập được kho lịch: {type(exc).__name__}: {exc}'}


def _schedule_cancel_reply(action: dict) -> str:
    """The sentence the owner reads for a gateway outcome."""
    found = action.get('list_result')
    if action.get('handled'):
        return str(action.get('result') or 'Đã huỷ lịch.')
    if action.get('not_found'):
        return str(found or 'Không có lịch đang chạy để xoá.')
    if action.get('needs_choice'):
        return ('Đã đọc danh sách lịch thật nhưng có nhiều mục gần giống nhau nên chưa xoá để '
                'tránh nhầm. Cho biết đúng tên hoặc ID cần xoá:\n\n' + str(found or ''))
    return '⚠ ' + str(action.get('error') or 'Không thể thao tác lịch.')
