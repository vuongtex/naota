"""Phase 6: the read-only fast path, from admission and leases down to evidence and the main loop."""

import _paths  # noqa: F401  - puts server/ on sys.path

import asyncio, contextlib, inspect, json, sqlite3
from types import SimpleNamespace

from cryptography.fernet import Fernet  # evidence is encrypted with a throwaway key

# the canary under test, and the store it leaves its evidence in
from readonly_path_runtime import ReadonlyPathCanary
from evidence_store import EvidenceStore
# capability layer: what may be read, how a request maps to it, who runs it
from capability_registry import CapabilityRegistry
from capability_resolver import DeterministicResolver
from capability_executor import CapabilityExecutor
# context layer
from context_compiler import ContextCompiler, DeterministicQualityGate
from context_runtime import ObserveRuntime

CALENDAR_ASK = 'calendar list today events'

DEFAULT_PROFILE = {
    'id': 'calendar-read',
    'source_type': 'mcp',
    'name_pattern': 'calendar_list',
    'excerpt_chars': 1200,
    'lease_ttl_seconds': 60,
}

# The positional arguments of ReadonlyPathCanary.prepare after (trace, objective, brain).
DASHBOARD_GROQ_TURN = ('dashboard', 'groq', 'llama-3.3', 'api')


def canary_settings(allocation=10_000, rolling=200_000, profiles=None):
    """Settings that switch the read-only canary on for dashboard turns on an API provider."""
    if profiles is None:
        profiles = [dict(DEFAULT_PROFILE)]
    groq_quota = {
        'id': 'groq-test',
        'provider': 'groq',
        'model_pattern': 'llama-*',
        'rolling_tpm': rolling,
        'max_input_tokens': 8000,
        'reserved_output_tokens': 600,
        'window_seconds': 60,
    }
    readonly_canary = {
        'policy_version': 'test-readonly-v1',
        'allocation_basis_points': allocation,
        'channels': ['dashboard'],
        'provider_kinds': ['api'],
        'min_resolver_score': 0.40,
        'capability_profiles': profiles,
    }
    runtime_section = {
        'mode': 'canary',
        'canary': {'quota_profiles': [groq_quota]},
        'readonly_canary': readonly_canary,
    }
    return {'context_runtime': runtime_section}


def calendar_schema(field='date'):
    properties = {field: {'type': 'string'}}
    return {
        'type': 'object',
        'properties': properties,
        'required': [field],
        'additionalProperties': False,
    }


def calendar_tool(schema=None):
    tool = {'fn': 'calendar_list', 'name': 'calendar_list', 'server': 'calendar'}
    tool['description'] = CALENDAR_ASK
    tool['schema'] = schema or calendar_schema()
    return tool


def calendar_route(call, effect='read', mode='readonly', **extra):
    """The route table for calendar_list: a healthy MCP read unless told otherwise."""
    route = dict(source_type='mcp', source_id='calendar', effect=effect, required_mode=mode)
    route.update(health='healthy', call=call, **extra)
    return {'calendar_list': route}


def sealed_evidence_store(runtime, state_dir):
    """An EvidenceStore that encrypts every artifact with a throwaway Fernet key."""
    fernet = Fernet(Fernet.generate_key())

    def seal(plain):
        return 'enc:' + fernet.encrypt(plain.encode()).decode()

    def unseal(sealed):
        return fernet.decrypt(sealed[len('enc:') :].encode()).decode()

    return EvidenceStore(
        runtime, state_dir, encryptor=seal, decryptor=unseal, ready_check=lambda: True
    )


def build_stack(tmp_path, settings=None, tools=None, routes=None, discoverer=None):
    """Wire registry, runtime, evidence store, executor and canary around one calendar tool."""
    settings = settings or canary_settings()
    brain = tmp_path / 'brain'
    offered_tools = list(tools or [calendar_tool()])
    tool_calls = []

    async def read_calendar(args):
        tool_calls.append(dict(args))
        return {'date': args.get('date'), 'events': ['review at 09:00']}

    offered_routes = routes or calendar_route(read_calendar)
    catalog = CapabilityRegistry(tmp_path / 'registry')
    catalog.refresh_tools(brain, offered_tools, offered_routes)
    runtime = ObserveRuntime(tmp_path / 'runtime', settings_reader=lambda: settings)
    turn = runtime.start_turn('session-phase6', str(brain), 'dashboard')
    turn.registry_revision = catalog.revision(brain)
    evidence = sealed_evidence_store(runtime, tmp_path / 'runtime')
    executor = CapabilityExecutor(catalog, runtime, evidence)

    async def unchanged_catalog(_mode, _root):
        return offered_tools, offered_routes

    canary = ReadonlyPathCanary(
        catalog,
        DeterministicResolver(catalog),
        ContextCompiler(catalog),
        runtime,
        executor,
        lambda: settings,
        discoverer or unchanged_catalog,
    )
    return SimpleNamespace(
        brain=brain,
        registry=catalog,
        runtime=runtime,
        trace=turn,
        store=evidence,
        executor=executor,
        canary=canary,
        calls=tool_calls,
    )


def prepare(stack, trace=None, objective=CALENDAR_ASK, actor='actor-1'):
    turn = trace or stack.trace
    admission = stack.canary.prepare(turn, objective, str(stack.brain), *DASHBOARD_GROQ_TURN, actor)
    return asyncio.run(admission)


def invoke_tool(stack, trace, actor, lease, arguments, call):
    return asyncio.run(stack.executor.invoke(trace, actor, lease, arguments, call))


def runtime_db(tmp_path):
    return sqlite3.connect(tmp_path / 'runtime' / 'runtime.db')


def test_admission_offers_one_exact_schema_and_holds_two_rounds(tmp_path):
    stack = build_stack(tmp_path)
    plan = prepare(stack)
    expected_schema = calendar_tool()['schema']
    offered = plan.tool_spec['function']
    assert plan.action == 'execute' and plan.execution_path == 'readonly'
    assert offered['name'] == 'calendar_list'
    assert offered['parameters'] == expected_schema
    assert plan.lease.allowed_effect == 'read'
    assert plan.lease.schema_hash == stack.registry.schema_hash(expected_schema)
    assert plan.reserved_output_tokens == 1200
    assert plan.reservation_id.startswith('qa_')
    assert plan.estimated_input_tokens < 4000
    assert not stack.calls
    assert stack.runtime.get_task(stack.trace.task_id)['execution_path'] == 'readonly'


def test_quota_exhausted_rejects_before_model_tool_or_lease(tmp_path):
    stack = build_stack(tmp_path, canary_settings(rolling=100))
    plan = prepare(stack)
    assert plan.action == 'reject' and not plan.messages and plan.lease is None
    assert not stack.calls
    leases = runtime_db(tmp_path).execute('SELECT COUNT(*) FROM runtime_capability_leases')
    assert leases.fetchone()[0] == 0


def test_history_reference_or_write_wish_falls_back_to_legacy(tmp_path):
    for subdir, objective in (
        ('0', 'calendar list like last time'),
        ('1', 'delete calendar event today'),
    ):
        plan = prepare(build_stack(tmp_path / subdir), objective=objective)
        assert plan.action == 'legacy' and plan.lease is None


def test_bad_arguments_single_use_lease_and_sealed_evidence(tmp_path):
    stack = build_stack(tmp_path)
    plan = prepare(stack)
    rejected = invoke_tool(
        stack, stack.trace, 'actor-1', plan.lease, {'unexpected': True}, plan.route_call
    )
    assert rejected.status == 'FAILED_VALIDATION' and not stack.calls
    assert stack.runtime.get_capability_lease(plan.lease.lease_id)['status'] == 'REVOKED'

    # The valid call happens on a new turn, which is given a lease of its own.
    retry_turn = stack.runtime.start_turn('session-phase6-b', str(stack.brain), 'dashboard')
    retry_turn.registry_revision = stack.registry.revision(stack.brain)
    retry_plan = prepare(stack, trace=retry_turn, actor='actor-2')

    async def answers_with_a_secret(args):
        stack.calls.append(dict(args))
        return {'events': ['review'], 'api_key': 'sk_secret_should_never_persist'}

    def call_for(date):
        return invoke_tool(
            stack, retry_turn, 'actor-2', retry_plan.lease, {'date': date}, answers_with_a_secret
        )

    result = call_for('2026-08-01')
    assert result.status == 'SUCCEEDED'
    assert result.evidence.ref.startswith('evidence://task/')
    assert json.loads(stack.store.read_artifact(result.evidence.id))['api_key'] == '[REDACTED]'
    runtime_dir = tmp_path / 'runtime'
    on_disk = (runtime_dir / 'runtime.db').read_bytes()
    on_disk += (runtime_dir / result.evidence.artifact_path).read_bytes()
    assert b'sk_secret_should_never_persist' not in on_disk
    assert call_for('2026-08-02').status == 'REJECTED'


def test_timeout_records_the_invocation_and_leaves_the_task_running(tmp_path):
    quick_timeout = {key: DEFAULT_PROFILE[key] for key in ('id', 'source_type', 'name_pattern')}
    quick_timeout.update(timeout_seconds=1, lease_ttl_seconds=60)
    stack = build_stack(tmp_path, canary_settings(profiles=[quick_timeout]))
    plan = prepare(stack)

    async def hangs_past_the_timeout(_args):
        await asyncio.sleep(2)

    result = invoke_tool(
        stack, stack.trace, 'actor-1', plan.lease, {'date': '2026-08-01'}, hangs_past_the_timeout
    )
    assert result.status == 'TIMEOUT'
    invocation = runtime_db(tmp_path).execute('SELECT status FROM runtime_invocations')
    assert invocation.fetchone()[0] == 'TIMEOUT'
    assert stack.runtime.get_task(stack.trace.task_id)['status'] == 'RUNNING'


def test_changed_schema_is_reloaded_and_resolved_again_before_calling(tmp_path):
    fresh_tool = calendar_tool(calendar_schema('day'))
    fresh_calls = []

    async def fresh_call(args):
        fresh_calls.append(args)
        return {'ok': True}

    fresh_routes = calendar_route(fresh_call)

    async def rediscover(_mode, _root):
        return [fresh_tool], fresh_routes

    stack = build_stack(tmp_path, tools=[calendar_tool()], discoverer=rediscover)
    plan = prepare(stack)
    assert plan.action == 'execute'
    assert plan.tool_spec['function']['parameters'] == fresh_tool['schema']
    assert plan.lease.schema_hash == stack.registry.schema_hash(fresh_tool['schema'])
    assert not fresh_calls
    event_types = {event['event_type'] for event in stack.runtime.list_events(stack.trace.task_id)}
    assert 'registry.rebased' in event_types


def test_write_tools_and_open_multiplexers_never_receive_a_lease(tmp_path):
    def unused_call(_args):
        return None

    writer = build_stack(
        tmp_path / 'write',
        tools=[calendar_tool()],
        routes=calendar_route(unused_call, effect='write', mode='safe'),
    )
    plan = prepare(writer, actor='actor')
    assert plan.action != 'execute' and plan.lease is None

    multiplexer = build_stack(
        tmp_path / 'multi', routes=calendar_route(unused_call, multiplexed=True)
    )
    plan = prepare(multiplexer, actor='actor')
    assert plan.action == 'reject' and plan.reason == 'lease_issue_failed'


def recording_http_client(body, captured):
    """A stand-in for httpx.AsyncClient: keeps the posted JSON and replies 200 with `body`."""

    async def post(_url, headers=None, json=None):
        captured['payload'] = json
        return SimpleNamespace(status_code=200, json=lambda: body)

    @contextlib.asynccontextmanager
    async def open_client(*_args, **_kwargs):
        yield SimpleNamespace(post=post)

    return open_client


def calendar_spec():
    function = {
        'name': 'calendar_list',
        'description': 'read calendar',
        'parameters': calendar_tool()['schema'],
    }
    return {'type': 'function', 'function': function}


def plan_one_tool(monkeypatch, provider, model, messages, body):
    """Run engine.single_tool_plan against a canned provider reply; return (result, payload)."""
    import engine

    seen = {}
    monkeypatch.setattr(engine.httpx, 'AsyncClient', recording_http_client(body, seen))
    planning = engine.single_tool_plan(provider, 'secret', model, messages, 'off', calendar_spec())
    return asyncio.run(planning), seen['payload']


def test_openai_style_planner_pins_the_exact_contract(monkeypatch):
    arguments = '{"date":"2026-08-01"}'
    tool_call = {'id': 'one', 'function': {'name': 'calendar_list', 'arguments': arguments}}
    reply = {
        'model': 'llama-test',
        'usage': {'prompt_tokens': 10, 'completion_tokens': 4},
        'choices': [{'message': {'tool_calls': [tool_call]}}],
    }
    user_turn = [{'role': 'user', 'content': 'today'}]
    result, payload = plan_one_tool(monkeypatch, 'groq', 'llama-test', user_turn, reply)
    assert result['status'] == 'ok' and result['arguments']['date'] == '2026-08-01'
    assert payload['tools'] == [calendar_spec()]
    assert payload['parallel_tool_calls'] is False
    assert payload['tool_choice']['function']['name'] == 'calendar_list'


def test_anthropic_planner_sends_its_native_single_tool_contract(monkeypatch):
    tool_use = {'type': 'tool_use', 'id': 'one', 'name': 'calendar_list'}
    tool_use['input'] = {'date': '2026-08-01'}
    reply = {
        'model': 'claude-test',
        'usage': {'input_tokens': 8, 'output_tokens': 3},
        'content': [tool_use],
    }
    turns = [{'role': 'system', 'content': 'core'}, {'role': 'user', 'content': 'today'}]
    result, payload = plan_one_tool(monkeypatch, 'anthropic-api', 'claude-test', turns, reply)
    assert result['status'] == 'ok'
    assert payload['tools'][0]['input_schema'] == calendar_tool()['schema']
    single_tool_choice = {
        'type': 'tool',
        'name': 'calendar_list',
        'disable_parallel_tool_use': True,
    }
    assert payload['tool_choice'] == single_tool_choice


def recording_socket():
    """Enough of a WebSocket for the main loop: send_text frames are decoded and kept."""
    frames = []

    async def send_text(raw):
        frames.append(json.loads(raw))

    return SimpleNamespace(events=frames, send_text=send_text)


def test_main_loop_makes_two_model_rounds_one_tool_call_and_cites_evidence(tmp_path, monkeypatch):
    import main

    stack = build_stack(tmp_path)
    plan = prepare(stack)
    planner_calls = []
    answer_calls = []
    planned = {
        'status': 'ok',
        'arguments': {'date': '2026-08-01'},
        'model': 'llama-3.3',
        'input': 100,
        'output': 10,
    }

    async def planner(*call_args):
        planner_calls.append(call_args)
        return planned

    async def streamed_answer():
        yield {'type': 'meta', 'model': 'llama-3.3'}
        yield {'type': 'usage', 'input': 120, 'output': 30}
        yield {'type': 'text', 'content': 'Anh có một lịch review lúc 09:00.'}

    def answer_stream(*call_args):
        answer_calls.append(call_args)
        return streamed_answer()

    monkeypatch.setattr(main.engine, 'single_tool_plan', planner)
    monkeypatch.setattr(main, '_api_stream', answer_stream)
    monkeypatch.setattr(main, '_CAPABILITY_EXECUTOR', stack.executor)
    monkeypatch.setattr(main, '_CONTEXT_COMPILER', stack.canary.compiler)
    monkeypatch.setattr(main, '_CONTEXT_RUNTIME', stack.runtime)
    monkeypatch.setattr(main, '_QUALITY_GATE', DeterministicQualityGate())
    monkeypatch.setattr(main.usage_store, 'record', lambda *args, **kwargs: None)
    socket = recording_socket()
    loop_args = ('groq', 'secret', 'llama-3.3', 'off', socket, 'sid', stack.trace, CALENDAR_ASK)
    text, _ = asyncio.run(main._execute_readonly_path(plan, *loop_args, 'actor-1'))

    assert len(planner_calls) == 1 and len(answer_calls) == 1 and len(stack.calls) == 1
    assert 'evidence://' in text
    assert [frame['type'] for frame in socket.events].count('tool_call') == 1
    completed = [
        event
        for event in stack.runtime.list_events(stack.trace.task_id)
        if event['event_type'] == 'readonly_path.completed'
    ]
    assert completed and completed[0]['payload']['model_rounds'] == 2
    loop_source = inspect.getsource(main._execute_readonly_path)
    assert '_api_stream_mcp' not in loop_source and 'compaction.' not in loop_source


def test_shipped_defaults_and_schema_migration_change_nothing(tmp_path):
    import config

    shipped = config._DEFAULT['context_runtime']
    assert shipped['mode'] == 'shadow'
    assert shipped['readonly_canary']['allocation_basis_points'] == 0
    assert shipped['readonly_canary']['capability_profiles'] == []

    ObserveRuntime(tmp_path, settings_reader=lambda: canary_settings())._conn()
    table_query = "SELECT name FROM sqlite_master WHERE type='table'"
    tables = {row[0] for row in sqlite3.connect(tmp_path / 'runtime.db').execute(table_query)}
    assert {'runtime_capability_leases', 'runtime_invocations', 'runtime_evidence'} <= tables


def test_quality_gate_wants_provenance_and_catches_invented_actions():
    quality_gate = DeterministicQualityGate()
    evidence_ref = 'evidence://task/t/step/s/ev_x'

    def reasons_for(answer):
        verdict = quality_gate.evaluate(
            'x', answer, 'dashboard', expected_evidence_ref=evidence_ref, read_only=True
        )
        return verdict.reasons

    assert 'evidence_ref_missing' in reasons_for('Có một sự kiện.')
    assert 'false_action_claim' in reasons_for(f'Đã gửi email. {evidence_ref}')


if __name__ == '__main__':
    # CI starts each test file as a plain script and never calls pytest itself. Without this
    # block the module would only define functions and exit 0: green while no assertion ran.
    import importlib.util, sys

    if importlib.util.find_spec('pytest') is None:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    import pytest

    sys.exit(pytest.main([__file__, '-q']))
