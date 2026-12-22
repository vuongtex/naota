"""Phase 7: the read-only orchestrator (ReadonlyOrchestrator) runs several reads in parallel,
keeps an encrypted checkpoint, resumes after a crash and always stops inside its budget.

test_profile_every_saving_level.py borrows `_stack` and `_prepare`: keep both names and the
way they are called.
"""

import _paths  # noqa: F401  - puts server/ on sys.path

import asyncio, inspect, json, sqlite3, time
from types import SimpleNamespace

from cryptography.fernet import Fernet  # checkpoints are encrypted with a throwaway key

import engine
# the unit under test, and the store it leaves its evidence in
from readonly_orchestrator import ReadonlyOrchestrator
from evidence_store import EvidenceStore
# capability layer: what may be read, how a request maps to it, who runs it
from capability_registry import CapabilityRegistry
from capability_resolver import DeterministicResolver
from capability_executor import CapabilityExecutor
# context layer the orchestrator compiles and observes through
from context_compiler import ContextCompiler, DeterministicQualityGate
from context_runtime import ObserveRuntime

OBJECTIVE = 'calendar tasks project review status'
QUERY_SCHEMA = {
    'type': 'object',
    'properties': {'query': {'type': 'string'}},
    'required': ['query'],
    'additionalProperties': False,
}
LIST_PROFILE = {
    'id': 'read-lists',
    'source_type': 'mcp',
    'name_pattern': '*_list',
    'excerpt_chars': 800,
    'lease_ttl_seconds': 60,
    'timeout_seconds': 10,
}
# The three list tools differ only in where they read from.
READ_SOURCES = (
    ('calendar', 'calendar project review status schedule list'),
    ('tasks', 'tasks project review status todo list'),
    ('notes', 'notes project review status document list'),
)
# Everything ReadonlyOrchestrator.prepare takes after (trace, objective, brain), minus the actor.
DASHBOARD_GROQ_API = ('dashboard', 'groq', 'llama-test', 'api')


def _canary_settings(
    allocation=10_000,
    rolling=500_000,
    max_parallel=2,
    max_task_input=100_000,
    profiles=None,
    min_gain=0.20,
):
    """Orchestrator canary settings: every limit generous except the knobs a test turns."""
    if profiles is None:
        profiles = [dict(LIST_PROFILE)]
    priced_quota = {
        'id': 'groq-priced-test',
        'provider': 'groq',
        'model_pattern': 'llama-*',
        'rolling_tpm': rolling,
        'max_input_tokens': 20_000,
        'reserved_output_tokens': 500,
        'window_seconds': 60,
        'input_cost_per_million': 0.10,
        'output_cost_per_million': 0.20,
    }
    orchestrator_canary = {
        'policy_version': 'test-orchestrator-v1',
        'allocation_basis_points': allocation,
        'channels': ['dashboard'],
        'provider_kinds': ['api'],
        'min_resolver_score': 0.18,
        'max_candidate_manifests': 8,
        'max_cycles': 2,
        'max_total_steps': 4,
        'max_parallel': max_parallel,
        'max_model_rounds': 8,
        'max_evidence': 4,
        'max_task_input_tokens': max_task_input,
        'max_task_output_tokens': 5000,
        'max_cost_usd': 1.0,
        'deadline_seconds': 60,
        'planner_output_tokens': 200,
        'argument_output_tokens': 150,
        'per_evidence_excerpt_chars': 800,
        'min_information_gain': min_gain,
        'quota_profiles': [priced_quota],
        'capability_profiles': profiles,
    }
    runtime_section = {'mode': 'canary', 'orchestrator_canary': orchestrator_canary}
    return {'context_runtime': runtime_section}


def _canary(settings):
    return settings['context_runtime']['orchestrator_canary']


def _read_tools():
    def list_tool(server, description):
        name = f'{server}_list'
        return {
            'fn': name,
            'name': name,
            'server': server,
            'description': description,
            'schema': QUERY_SCHEMA,
        }

    return [list_tool(server, description) for server, description in READ_SOURCES]


def _cipher_pair():
    """Fernet encrypt and decrypt; sealed text starts with 'enc:' so tests can spot it."""
    fernet = Fernet(Fernet.generate_key())
    marker = 'enc:'

    def seal(plain_text):
        return marker + fernet.encrypt(plain_text.encode()).decode()

    def unseal(sealed):
        return fernet.decrypt(sealed[len(marker) :].encode()).decode()

    return seal, unseal


def _build_routes(tools, calls, route_call):
    """One read route per tool. By default it answers from the tool name; route_call overrides."""

    async def answer_from_name(tool_name, args):
        calls.append((tool_name, dict(args)))
        return {'source': tool_name, 'items': [f'{tool_name}:{args.get("query")}']}

    def call_for(tool_name):
        async def call(args):
            if route_call:
                return await route_call(tool_name, args, calls)
            return await answer_from_name(tool_name, args)

        return call

    routes = {}
    for tool in tools:
        name = tool['name']
        routes[name] = {
            'source_type': 'mcp',
            'source_id': tool['server'],
            'effect': 'read',
            'required_mode': 'readonly',
            'health': 'healthy',
            'call': call_for(name),
        }
    return routes


def _orchestrator(registry, runtime, executor, settings, tools, routes, encrypt, decrypt):
    async def same_catalog(_mode, _root):
        return tools, routes

    resolver = DeterministicResolver(registry)
    compiler = ContextCompiler(registry)
    gate = DeterministicQualityGate()
    return ReadonlyOrchestrator(
        registry,
        resolver,
        compiler,
        runtime,
        executor,
        lambda: settings,
        same_catalog,
        gate,
        state_encryptor=encrypt,
        state_decryptor=decrypt,
    )


def _evidence_store(runtime, folder, encrypt, decrypt):
    sealing = {'encryptor': encrypt, 'decryptor': decrypt}
    return EvidenceStore(runtime, folder, ready_check=lambda: True, **sealing)


def _stack(tmp_path, settings=None, route_call=None, crypto=None):
    """Registry, runtime, evidence store, executor and orchestrator, all inside tmp_path."""
    settings = settings or _canary_settings()
    vault = tmp_path / 'brain'
    runtime_dir = tmp_path / 'runtime'
    tools = _read_tools()
    call_log = []
    routes = _build_routes(tools, call_log, route_call)
    catalog = CapabilityRegistry(tmp_path / 'registry')
    catalog.refresh_tools(vault, tools, routes)
    runtime = ObserveRuntime(runtime_dir, settings_reader=lambda: settings)
    turn = runtime.start_turn('phase7-session', str(vault), 'dashboard')
    # start_turn takes its revisions from the global registry (get_registry()), not from this
    # test's own one, so both are overwritten here. Resume compares model_profile_revision with
    # its registry: on a machine that once ran the real app (model_profiles has rows) the two
    # differ and the test goes red, while a clean CI state dir matches by luck. The cause sits
    # in data outside the repo, which makes it very hard to track down.
    turn.registry_revision = catalog.revision(vault)
    turn.model_profile_revision = catalog.model_revision()
    encrypt, decrypt = crypto or _cipher_pair()
    evidence = _evidence_store(runtime, runtime_dir, encrypt, decrypt)
    executor = CapabilityExecutor(catalog, runtime, evidence)
    orchestrator = _orchestrator(
        catalog, runtime, executor, settings, tools, routes, encrypt, decrypt
    )
    return {
        'brain': vault,
        'tools': tools,
        'routes': routes,
        'registry': catalog,
        'runtime': runtime,
        'trace': turn,
        'store': evidence,
        'executor': executor,
        'calls': call_log,
        'encrypt': encrypt,
        'decrypt': decrypt,
        'settings': settings,
        'orchestrator': orchestrator,
    }


def _restarted(stack, tmp_path, crypto):
    """A new runtime and orchestrator over the same folder, as after the process restarts."""
    encrypt, decrypt = crypto
    runtime_dir = tmp_path / 'runtime'
    runtime = ObserveRuntime(runtime_dir, settings_reader=lambda: stack['settings'])
    executor = CapabilityExecutor(
        stack['registry'], runtime, _evidence_store(runtime, runtime_dir, encrypt, decrypt)
    )
    same_inputs = (stack['settings'], stack['tools'], stack['routes'], encrypt, decrypt)
    return runtime, _orchestrator(stack['registry'], runtime, executor, *same_inputs)


async def _prepare(stack, actor='actor-7'):
    """Ask the orchestrator for a plan for OBJECTIVE: dashboard, groq llama-test over the API."""
    return await _ask_orchestrator(stack, OBJECTIVE, actor)


async def _ask_orchestrator(stack, objective, actor):
    brain = str(stack['brain'])
    return await stack['orchestrator'].prepare(
        stack['trace'], objective, brain, *DASHBOARD_GROQ_API, actor
    )


def _prepared(tmp_path, **stack_options):
    """A fresh stack plus the plan prepared for it, for the tests that need nothing else."""
    stack = _stack(tmp_path, **stack_options)
    return stack, asyncio.run(_prepare(stack))


DEFAULT_PLAN = [
    {'id': 'calendar', 'capability_id': '', 'objective': 'calendar review', 'depends_on': []},
    {'id': 'tasks', 'capability_id': '', 'objective': 'tasks review', 'depends_on': []},
]


def _fake_planner(plan_steps=None, invalid=False, call_log=None):
    """Stands in for engine.single_tool_plan: plans from plan_steps, fills tool args by name."""
    templates = plan_steps or DEFAULT_PLAN

    def read_plan(spec):
        step_items = spec['function']['parameters']['properties']['steps']['items']
        capability_ids = step_items['properties']['capability_id']['enum']
        if not invalid:
            chosen = templates[: len(capability_ids)]
            steps = [{**step, 'capability_id': capability_ids[n]} for n, step in enumerate(chosen)]
            return {'steps': steps, 'completion_criteria': 'all reads returned'}
        dangling = {
            'id': 'bad',
            'capability_id': capability_ids[0],
            'objective': 'bad',
            'depends_on': ['missing'],
        }
        return {'steps': [dangling], 'completion_criteria': 'invalid dependency'}

    async def planner(provider, api_key, model, messages, reasoning, spec):
        tool_name = spec['function']['name']
        if call_log is not None:
            call_log.append(tool_name)
        if tool_name == 'submit_read_plan':
            arguments, tokens_in, tokens_out = read_plan(spec), 40, 10
        else:
            arguments, tokens_in, tokens_out = {'query': tool_name}, 30, 8
        reply = {'status': 'ok', 'arguments': arguments, 'model': model}
        reply.update(input=tokens_in, output=tokens_out)
        return reply

    return planner


def _scripted_answer(*args):
    """A fake final-answer stream: meta (model is the third argument), usage, then the text."""
    model = args[2]

    async def stream():
        yield {'type': 'meta', 'model': model}
        yield {'type': 'usage', 'input': 60, 'output': 20}
        yield {'type': 'text', 'content': 'Tổng hợp project review từ các nguồn đã đọc.'}

    return stream()


def _run(stack, plan, emit=None):
    return asyncio.run(stack['orchestrator'].run(plan, 'secret', 'off', emit, _scripted_answer))


def _resume(orchestrator, task_id):
    resume_args = ('resume-actor', 'groq', 'llama-test', 'secret', 'off', None, _scripted_answer)
    return asyncio.run(orchestrator.resume(task_id, *resume_args))


def _checkpointed_plan(stack, state_changes=None):
    """Plan for resume-actor and write the first checkpoint; with state_changes, write again."""
    plan = asyncio.run(_prepare(stack, actor='resume-actor'))
    orchestrator = stack['orchestrator']
    state = orchestrator._initial_state(plan)
    assert orchestrator._checkpoint(plan.trace, state, initialize=True)
    if state_changes is not None:
        state.update(state_changes)
        assert orchestrator._checkpoint(plan.trace, state)
    return plan, state


def _saved_state(stack, task_id):
    stored = stack['runtime'].load_orchestrator_checkpoint(task_id)
    return json.loads(stack['decrypt'](stored['checkpoint']['state_encrypted']))


def _overdue_state():
    """A task that was cut off long ago: its deadline passed an hour back."""
    return {'deadline_at': time.time() - 3600, 'status': 'EXECUTING'}


def _use_planner(monkeypatch, **planner_options):
    monkeypatch.setattr(engine, 'single_tool_plan', _fake_planner(**planner_options))


def _restart_and_resume(stack, tmp_path, crypto, task_id, monkeypatch):
    """Close the runtime, bring up a new one on the same folder, and resume `task_id` there."""
    stack['runtime'].close()
    runtime, orchestrator = _restarted(stack, tmp_path, crypto)
    _use_planner(monkeypatch, call_log=[])
    return runtime, _resume(orchestrator, task_id)


def _events_named(runtime, task_id, event_type):
    return [event for event in runtime.list_events(task_id) if event['event_type'] == event_type]


def test_defaults_ship_off_and_migration_adds_needed_storage(tmp_path):
    import config

    shipped = config._DEFAULT['context_runtime']['orchestrator_canary']
    assert shipped['allocation_basis_points'] == 0
    assert shipped['capability_profiles'] == []
    ObserveRuntime(tmp_path, settings_reader=lambda: _canary_settings())._conn()
    db = sqlite3.connect(tmp_path / 'runtime.db')
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert 'runtime_checkpoints' in tables
    columns = {row[1] for row in db.execute('PRAGMA table_info(runtime_tasks)')}
    assert {'objective_encrypted', 'active_state_encrypted', 'orchestration_status'} <= columns


def test_prepare_needs_several_allowed_reads_and_defers_tool_schemas(tmp_path):
    stack, plan = _prepared(tmp_path)
    assert plan.action == 'execute' and plan.execution_path == 'orchestrator'
    assert len(plan.candidates) >= 2 and plan.estimated_input_tokens > 0
    assert plan.estimated_cost_usd <= plan.policy.max_cost_usd
    assert not stack['calls']
    manifest_keys = ('capability_id', 'name', 'summary', 'capability_revision', 'score')
    manifests = [{key: option.get(key) for key in manifest_keys} for option in plan.candidates]
    compiler = stack['orchestrator'].compiler
    planning_round = compiler.compile_orchestrator_plan(plan.compile_request, manifests, [], 2)
    sent = json.dumps(planning_round.capsule.rendered_request, ensure_ascii=False)
    assert 'submit_read_plan' in sent
    # The planning round has not loaded the real argument schema of any MCP tool yet.
    assert '"query"' not in sent


def test_parallel_reads_checkpoint_and_cite_their_evidence(tmp_path, monkeypatch):
    in_flight = {'now': 0, 'peak': 0}

    async def overlapping_read(name, args, calls):
        calls.append((name, dict(args)))
        in_flight['now'] += 1
        in_flight['peak'] = max(in_flight['peak'], in_flight['now'])
        await asyncio.sleep(0.03)
        in_flight['now'] -= 1
        return {'source': name, 'items': [name + ' result']}

    stack = _stack(tmp_path, route_call=overlapping_read)
    _use_planner(monkeypatch)
    plan = asyncio.run(_prepare(stack))
    pushed = []

    async def record_push(kind, payload):
        pushed.append((kind, payload))

    result = _run(stack, plan, record_push)
    assert result.status == 'COMPLETED'
    assert result.model_rounds == 4
    assert len(stack['calls']) == 2 and in_flight['peak'] == 2
    cited = all(ref in result.text for ref in result.evidence_refs)
    assert len(result.evidence_refs) == 2 and cited
    assert [kind for kind, _payload in pushed].count('tool_call') == 2
    state = _saved_state(stack, plan.trace.task_id)
    assert state['status'] == 'COMPLETED' and state['model_rounds'] == 4
    assert state['budget']['used_cost_usd'] > 0


def test_checkpoint_never_stores_objective_or_arguments_in_clear(tmp_path, monkeypatch):
    stack = _stack(tmp_path)
    _use_planner(monkeypatch)
    plan = asyncio.run(_prepare(stack, actor='private-actor'))
    _run(stack, plan)
    raw_db = (tmp_path / 'runtime' / 'runtime.db').read_bytes()
    assert b'calendar tasks project review status' not in raw_db
    assert b'"query":"calendar_list"' not in raw_db
    task_row = stack['runtime'].get_task(plan.trace.task_id)
    assert task_row['objective_encrypted'].startswith('enc:')
    assert task_row['active_state_encrypted'].startswith('enc:')


def test_resume_picks_up_a_finished_read_instead_of_calling_again(tmp_path, monkeypatch):
    crypto = _cipher_pair()
    stack = _stack(tmp_path, crypto=crypto)
    plan, state = _checkpointed_plan(stack)
    first_capability = plan.candidates[0]
    first_id = first_capability['capability_id']
    child = stack['runtime'].create_child_step(plan.trace, 'read', 'objective-hash')
    in_progress = {
        'id': 'resume-read',
        'capability_id': first_id,
        'objective': 'calendar review',
        'depends_on': [],
        'status': 'RUNNING',
        'child_step_id': child.step_id,
        'evidence_ref': '',
        'error_code': '',
        'attempt': 1,
    }
    state.update(cycle=1, status='EXECUTING', used_capability_ids=[first_id], steps=[in_progress])
    assert stack['orchestrator']._checkpoint(plan.trace, state)

    # The read itself finishes before the "crash", so resume must reuse it rather than call again.
    executor = stack['executor']
    profile = plan.profiles[first_id]
    lease = executor.issue_lease(
        child, 'resume-actor', str(stack['brain']), first_capability, profile
    )
    finished = executor.invoke(
        child, 'resume-actor', lease, {'query': 'calendar_list'}, plan.routes[first_id]['call']
    )
    invocation = asyncio.run(finished)
    assert invocation.status == 'SUCCEEDED' and len(stack['calls']) == 1

    task_id = plan.trace.task_id
    runtime, result = _restart_and_resume(stack, tmp_path, crypto, task_id, monkeypatch)
    assert result.status == 'COMPLETED' and len(stack['calls']) == 1
    reconciled = _events_named(runtime, task_id, 'orchestrator.resume_reconciled')
    assert reconciled and reconciled[-1]['payload']['recovered_steps'] == 1


def test_resume_stops_when_a_quota_rule_changed_under_the_same_id(tmp_path):
    """Changing a price or TPM while keeping the `id` must stop resume, not quietly use the new price."""
    crypto = _cipher_pair()
    stack = _stack(tmp_path, crypto=crypto)
    plan, _state = _checkpointed_plan(stack)
    resumed_task = plan.trace.task_id
    stack['runtime'].close()

    # An operator edits the unit price but leaves the rule id and policy_version alone.
    _canary(stack['settings'])['quota_profiles'][0]['input_cost_per_million'] = 9.99
    _runtime, orchestrator = _restarted(stack, tmp_path, crypto)
    try:
        _resume(orchestrator, resumed_task)
    except ValueError as exc:
        refusal = str(exc)
    else:
        raise AssertionError('resume phải từ chối khi nội dung quota rule đã đổi')
    assert 'quota_rule_mismatch' in refusal
    assert not stack['calls']


def test_invalid_plan_twice_fails_fast_without_reading(tmp_path, monkeypatch):
    planner_calls = []
    _use_planner(monkeypatch, invalid=True, call_log=planner_calls)
    stack, plan = _prepared(tmp_path)
    result = _run(stack, plan)
    assert result.status == 'FAILED'
    assert result.stop_reason == 'repeated_failure'
    assert planner_calls == ['submit_read_plan', 'submit_read_plan']
    assert not stack['calls'] and not result.evidence_refs


def test_task_budget_refuses_up_front(tmp_path, monkeypatch):
    planner_calls = []
    _use_planner(monkeypatch, call_log=planner_calls)
    stack, plan = _prepared(tmp_path, settings=_canary_settings(max_task_input=1000))
    assert plan.action == 'reject' and plan.reason == 'task_budget_preflight_rejected'
    assert not planner_calls and not stack['calls']
    checkpoints = sqlite3.connect(tmp_path / 'runtime' / 'runtime.db').execute(
        'SELECT COUNT(*) FROM runtime_checkpoints'
    )
    assert checkpoints.fetchone()[0] == 0


def test_little_new_information_ends_the_task_without_a_second_cycle(tmp_path, monkeypatch):
    async def always_the_same(name, args, calls):
        calls.append((name, dict(args)))
        return {'same_verified_fact': True}

    planner_calls = []
    _use_planner(monkeypatch, call_log=planner_calls)
    stack, plan = _prepared(
        tmp_path, settings=_canary_settings(min_gain=0.75), route_call=always_the_same
    )
    result = _run(stack, plan)
    assert result.stop_reason == 'marginal_information_gain'
    assert planner_calls.count('submit_read_plan') == 1
    assert len(stack['calls']) == 2


def test_writes_and_unpriced_models_stay_on_the_legacy_path(tmp_path):
    write_stack = _stack(tmp_path / 'write')
    write_plan = asyncio.run(_ask_orchestrator(write_stack, 'delete calendar and tasks', 'actor'))
    assert write_plan.action == 'legacy'

    unpriced = _canary_settings()
    _canary(unpriced)['quota_profiles'][0].pop('input_cost_per_million')
    _price_stack, unpriced_plan = _prepared(tmp_path / 'price', settings=unpriced)
    priced_out = unpriced_plan.reason == 'task_budget_metadata_unknown'
    assert unpriced_plan.action == 'legacy' and priced_out


def test_parallel_and_sequential_runs_collect_the_same_evidence(tmp_path, monkeypatch):
    _use_planner(monkeypatch)
    hashes_by_width = []
    for width in (1, 2):
        stack, plan = _prepared(
            tmp_path / str(width), settings=_canary_settings(max_parallel=width)
        )
        state = _saved_state(stack, _run(stack, plan).task_id)
        hashes_by_width.append(sorted(item['content_hash'] for item in state['evidence']))
    assert hashes_by_width[0] == hashes_by_width[1] and len(hashes_by_width[0]) == 2


def test_main_adapter_sends_one_buffered_answer_with_task_id(tmp_path, monkeypatch):
    import main

    _use_planner(monkeypatch)
    stack, plan = _prepared(tmp_path)
    monkeypatch.setattr(main, '_READONLY_ORCHESTRATOR', stack['orchestrator'])
    monkeypatch.setattr(main, '_api_stream', _scripted_answer)
    monkeypatch.setattr(main, '_CONTEXT_RUNTIME', stack['runtime'])
    monkeypatch.setattr(main.usage_store, 'record', lambda *args, **kwargs: None)

    frames = []

    async def keep_frame(raw):
        frames.append(json.loads(raw))

    socket = SimpleNamespace(events=frames, send_text=keep_frame)
    adapter_args = ('groq', 'secret', 'llama-test', 'off', socket, 'session', stack['trace'])
    text, model = asyncio.run(main._execute_readonly_orchestrator(plan, *adapter_args))
    responses = [frame for frame in frames if frame['type'] == 'response']
    assert text and model == 'llama-test' and len(responses) == 1
    assert responses[0]['task_id'] == stack['trace'].task_id
    assert len(responses[0]['evidence_refs']) == 2
    adapter_source = inspect.getsource(main._execute_readonly_orchestrator)
    assert '_api_stream_mcp' not in adapter_source and 'compaction.' not in adapter_source


def test_resume_after_long_downtime_gets_more_time(tmp_path, monkeypatch):
    """The deadline counts from task creation. Without an extension, any outage longer than the
    deadline would make resume useless, and avoiding exactly that is why resume exists."""
    crypto = _cipher_pair()
    stack = _stack(tmp_path, crypto=crypto)
    plan, _state = _checkpointed_plan(stack, _overdue_state())
    overdue_task = plan.trace.task_id
    runtime, result = _restart_and_resume(stack, tmp_path, crypto, overdue_task, monkeypatch)
    assert result.stop_reason != 'batch_budget_or_quota', 'phải gia hạn, không chặn ngay'
    assert _events_named(runtime, overdue_task, 'orchestrator.deadline_extended')


def test_deadline_can_only_be_extended_a_limited_number_of_times(tmp_path, monkeypatch):
    """Resuming over and over must not keep a broken task alive forever."""
    no_extensions = _canary_settings()
    _canary(no_extensions)['max_deadline_extensions'] = 0
    crypto = _cipher_pair()
    stack = _stack(tmp_path, settings=no_extensions, crypto=crypto)
    plan, _state = _checkpointed_plan(stack, _overdue_state())

    _use_planner(monkeypatch, call_log=[])
    result = _resume(stack['orchestrator'], plan.trace.task_id)
    assert result.status == 'FAILED'
    assert result.stop_reason == 'deadline_extension_budget_exhausted'


if __name__ == '__main__':
    # CI starts each file as a plain script, not through pytest. Without this block the file
    # would only define functions and exit 0: it would look green with no assert ever run.
    import importlib.util, sys

    if importlib.util.find_spec('pytest') is None:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    import pytest

    sys.exit(pytest.main([__file__, '-q']))
