"""The Phase 5 fast path, a small canary that answers simple questions with one plain model call.

Pinned here: which turns may take it (allocation, channel, intent), how a turn is admitted
against the shared token quota, and that config.py ships with the canary switched off.
"""

from _paths import ROOT

import asyncio
import inspect
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from capability_registry import CapabilityRegistry
from capability_resolver import DeterministicResolver
from context_compiler import ContextCompiler
from context_runtime import ObserveRuntime
import fast_path_runtime

ENTROPY_QUESTION = 'Giải thích entropy là gì'
FULL_ALLOCATION = 10_000


def canary_settings(allocation=FULL_ALLOCATION, rolling_tpm=12_000, mode='canary'):
    """Runtime settings holding one Groq quota profile; each knob a test turns is a keyword."""
    groq_quota = dict(
        id='groq-test',
        provider='groq',
        model_pattern='llama-*',
        rolling_tpm=rolling_tpm,
        max_input_tokens=8000,
        reserved_output_tokens=600,
        window_seconds=60,
    )
    canary = dict(
        policy_version='test-fast-v1',
        allocation_basis_points=allocation,
        salt='test-salt-v1',
        channels=['dashboard'],
        provider_kinds=['api'],
        registry_max_age_seconds=900,
        estimator_safety_factor=1.35,
        quota_profiles=[groq_quota],
    )
    return {'context_runtime': dict(mode=mode, retention_days=14, canary=canary)}


def pin_revision(turn, own_registry, brain_dir):
    """Copy this stack's registry revision onto the turn, where verdict looks for it."""
    turn.registry_revision = own_registry.revision(brain_dir)


def build_stack(tmp_path, settings=None):
    """A private registry, resolver, compiler and runtime joined into one canary."""
    current = settings or canary_settings()
    brain = tmp_path / 'brain'
    registry = CapabilityRegistry(tmp_path / 'registry')
    registry.refresh_tools(brain, [], {})
    observer = ObserveRuntime(tmp_path / 'runtime', settings_reader=lambda: current)
    trace = observer.start_turn('session-alpha', str(brain), 'dashboard')
    # The production runtime singleton reads the production registry's revision. This stack has
    # a registry of its own, so its revision goes onto the trace before verdict.
    pin_revision(trace, registry, brain)
    canary = fast_path_runtime.FastPathCanary(
        registry,
        DeterministicResolver(registry),
        ContextCompiler(registry),
        observer,
        settings_reader=lambda: current,
    )
    return brain, registry, observer, trace, canary


def ask_groq(canary, trace, brain, prompt=ENTROPY_QUESTION, channel='dashboard'):
    return canary.prepare(trace, prompt, str(brain), channel, 'groq', 'llama-3.3', 'api')


# Policy and intent, no runtime needed


def test_bucket_depends_only_on_session_and_salt():
    bucket = fast_path_runtime.stable_bucket
    assert bucket('sid-a', 'v1') == bucket('sid-a', 'v1')
    assert bucket('sid-a', 'v1') != bucket('sid-b', 'v1')
    assert 0 <= bucket('sid-a', 'v1') < 10_000


def test_policy_stays_off_until_allocation_and_quota_are_set():
    policy = fast_path_runtime.CanaryPolicy.from_settings({'context_runtime': {'mode': 'canary'}})
    assert policy.allocation_basis_points == 0
    assert policy.quota_rule('groq', 'llama-3') is None


def test_intent_classifier_sends_risky_prompts_to_the_full_path():
    classifier = fast_path_runtime.FastIntentClassifier()
    assert classifier.classify(ENTROPY_QUESTION).eligible
    assert classifier.classify('Viết cho anh 5 tiêu đề về học tập').eligible
    # Anything needing live data, files, a write, past memory or the web stays on the full path.
    needs_full_path = (
        'Thời tiết hôm nay thế nào?',
        'Đọc file trong vault giúp anh',
        'Xóa lịch họp ngày mai',
        'Anh đã nói gì với em lần trước?',
        'Kiểm tra giúp anh trên internet',
    )
    for prompt in needs_full_path:
        assert not classifier.classify(prompt).eligible, prompt
    assert not classifier.classify('Tóm tắt nội dung', has_attachments=True).eligible


def test_shipped_defaults_keep_the_canary_off():
    import config

    shipped = config._DEFAULT['context_runtime']
    assert shipped['mode'] == 'shadow'
    assert shipped['canary']['allocation_basis_points'] == 0


# Canary decisions


def test_admitted_turn_gets_a_small_capsule_and_a_pinned_task(tmp_path):
    brain, registry, observer, trace, canary = build_stack(tmp_path)
    decision = ask_groq(canary, trace, brain)
    assert decision.action == 'execute'
    assert decision.execution_path == 'fast'
    assert decision.reservation_id.startswith('qa_')
    assert len(decision.messages) == 2
    system_prompt = decision.messages[0]['content']
    assert 'provider=groq' in system_prompt and 'model=llama-3.3' in system_prompt
    assert ENTROPY_QUESTION == decision.messages[1]['content']
    assert len(json.dumps(decision.messages, ensure_ascii=False)) < 5000

    task = observer.get_task(trace.task_id)
    assert task['execution_path'] == 'fast'
    assert task['canary_policy_version'] == 'test-fast-v1'
    event_types = [event['event_type'] for event in observer.list_events(trace.task_id)]
    assert any(kind == 'quota.admitted' for kind in event_types)

    # The raw question text must not end up anywhere in the runtime database.
    observer.close()
    stored = (tmp_path / 'runtime' / 'runtime.db').read_bytes()
    assert ENTROPY_QUESTION.encode('utf-8') not in stored
    registry.close()


def test_a_fast_workload_sends_far_fewer_input_tokens(tmp_path):
    brain, registry, observer, first_trace, canary = build_stack(
        tmp_path, canary_settings(rolling_tpm=1_000_000)
    )
    workload = (
        ENTROPY_QUESTION,
        'Viết cho anh 5 tiêu đề về học tập',
        'Tóm tắt đoạn sau: hệ thống tốt cần quan sát được và có đường rollback.',
        'Phân biệt throughput và latency',
        'Brainstorm 10 ý tưởng tên cho ứng dụng ghi chú',
    )
    fast_tokens = 0
    for turn, prompt in enumerate(workload):
        if turn == 0:
            trace = first_trace
        else:
            trace = observer.start_turn(f'session-{turn}', str(brain), 'dashboard')
        pin_revision(trace, registry, brain)
        decision = ask_groq(canary, trace, brain, prompt)
        assert decision.action == 'execute', (prompt, decision.reason)
        fast_tokens += decision.estimated_input_tokens

    # The legacy baseline is built from a committed synthetic fixture, never from a real brain:
    # brains/ is git-ignored (so CI would always fail), and Phase 0 forbids benchmarks touching
    # user data that has not been redacted.
    fixture = ROOT / 'tests' / 'fixtures' / 'legacy_memory_baseline.md'
    legacy_prompt_chars = len((ROOT / 'CLAUDE.md').read_text(encoding='utf-8'))
    legacy_prompt_chars += len(fixture.read_text(encoding='utf-8'))
    legacy_tokens_estimate = len(workload) * (legacy_prompt_chars // 4)
    assert fast_tokens < legacy_tokens_estimate * 0.25


def test_a_matching_tool_sends_the_turn_back_to_legacy(tmp_path):
    brain, registry, observer, trace, canary = build_stack(tmp_path)
    matching_tool = {
        'name': 'explain_entropy',
        'description': 'Giải thích entropy',
        'schema': {'type': 'object', 'properties': {}},
    }
    registry.refresh_tools(brain, [matching_tool], {})
    pin_revision(trace, registry, brain)
    decision = ask_groq(canary, trace, brain)
    assert decision.action == 'legacy'
    assert decision.reason in ('capability_selected', 'capability_ambiguous')


def test_no_allocation_or_other_channel_stays_on_legacy(tmp_path):
    brain, _, _, trace, canary = build_stack(tmp_path, canary_settings(allocation=0))
    no_allocation = ask_groq(canary, trace, brain)
    assert no_allocation.action == 'legacy' and no_allocation.reason == 'outside_allocation'

    other_brain, _, _, other_trace, other_canary = build_stack(
        tmp_path / 'second', canary_settings()
    )
    from_telegram = ask_groq(other_canary, other_trace, other_brain, channel='telegram')
    assert from_telegram.action == 'legacy' and from_telegram.reason == 'channel_not_allowed'


def test_a_task_keeps_its_path_when_rollout_changes_midway(tmp_path):
    settings = canary_settings(allocation=0)
    brain, registry, observer, trace, canary = build_stack(tmp_path, settings)
    before_rollout = ask_groq(canary, trace, brain)
    settings['context_runtime']['canary']['allocation_basis_points'] = FULL_ALLOCATION
    after_rollout = ask_groq(canary, trace, brain)
    assert before_rollout.execution_path == 'legacy'
    assert after_rollout.execution_path == 'legacy'
    decisions = [
        event
        for event in observer.list_events(trace.task_id)
        if event['event_type'] == 'canary.decision'
    ]
    assert len(decisions) == 1


# Quota verdict


def test_over_quota_turn_is_rejected_and_reserves_nothing(tmp_path):
    brain, registry, observer, trace, canary = build_stack(
        tmp_path, canary_settings(rolling_tpm=100)
    )
    decision = ask_groq(canary, trace, brain)
    assert decision.action == 'reject'
    assert not decision.messages
    runtime_db = sqlite3.connect(tmp_path / 'runtime' / 'runtime.db')
    (admitted,) = runtime_db.execute(
        "SELECT COUNT(*) FROM quota_reservations WHERE status='ADMITTED'"
    ).fetchone()
    assert admitted == 0


def test_concurrent_admissions_never_overcommit_the_window(tmp_path):
    observer = ObserveRuntime(tmp_path, settings_reader=lambda: canary_settings())
    traces = [observer.start_turn(f's-{i}', 'brain', 'dashboard') for i in range(10)]

    def reserve_300_of_1000(trace):
        return observer.admit_quota(trace, 'groq', 'm', 250, 50, 1000, 60)

    with ThreadPoolExecutor(max_workers=10) as pool:
        verdicts = list(pool.map(reserve_300_of_1000, traces))
    # Ten racing turns at 300 tokens each against 1000: exactly three may get in.
    assert sum(verdict.allowed for verdict in verdicts) == 3
    assert all(verdict.reason in ('admitted', 'rolling_tpm') for verdict in verdicts)


def test_legacy_usage_counts_against_the_canary_window(tmp_path):
    """Tokens a legacy turn just spent must be subtracted from what the canary may admit.

    Since `quota_scheduler` exists, real usage is recorded through `usage_store.record`, and the
    reservation table only tracks what is still in flight (so nothing is counted twice). In
    production both calls always happen as a pair (a separate test locks that), so this test
    makes both to follow the real path.
    """
    import quota_scheduler
    import usage_store

    quota_scheduler.reset()
    observer = ObserveRuntime(tmp_path, settings_reader=lambda: canary_settings())
    legacy_turn = observer.start_turn('legacy', 'brain', 'dashboard')
    long_message = [{'role': 'user', 'content': 'x' * 1200}]
    observer.observe_payload(legacy_turn, long_message, provider='groq', model='m')
    usage_store.record('groq', 'm', 700, 100)
    observer.record_usage(legacy_turn, 700, 100)

    canary_turn = observer.start_turn('canary', 'brain', 'dashboard')
    verdict = observer.admit_quota(canary_turn, 'groq', 'm', 150, 100, 1000, 60)
    assert not verdict.allowed
    assert verdict.used_tokens == 800
    assert verdict.remaining_tokens == 200
    quota_scheduler.reset()


def test_a_shadow_era_database_is_migrated_in_place(tmp_path):
    database_path = tmp_path / 'runtime.db'
    # The two tables with the columns the shadow phase gave them, before Phase 5 added any.
    shadow_columns = {
        'runtime_tasks': (
            'id TEXT PRIMARY KEY',
            'session_id TEXT NOT NULL',
            'brain TEXT NOT NULL',
            'channel TEXT NOT NULL',
            'status TEXT NOT NULL',
            'version INTEGER NOT NULL',
            'runtime_version TEXT NOT NULL',
            'resolver_policy_version TEXT NOT NULL',
            'compiler_policy_version TEXT NOT NULL',
            'registry_revision TEXT NOT NULL',
            'model_profile_revision TEXT NOT NULL',
            "budget_json TEXT NOT NULL DEFAULT '{}'",
            'deadline_at REAL',
            'created_at REAL NOT NULL',
            'updated_at REAL NOT NULL',
        ),
        'quota_reservations': (
            'id TEXT PRIMARY KEY',
            'task_id TEXT NOT NULL',
            'step_id TEXT NOT NULL',
            'provider TEXT NOT NULL',
            'model TEXT NOT NULL',
            'input_reserved INTEGER NOT NULL',
            'output_reserved INTEGER NOT NULL',
            'status TEXT NOT NULL',
            'expires_at REAL NOT NULL',
            'created_at REAL NOT NULL',
        ),
    }
    shadow_schema = ''.join(
        f'CREATE TABLE {table} ({", ".join(columns)});\n'
        for table, columns in shadow_columns.items()
    )
    shadow = sqlite3.connect(database_path)
    shadow.executescript(shadow_schema)
    shadow.close()

    observer = ObserveRuntime(tmp_path, settings_reader=lambda: canary_settings())
    observer._conn()
    migrated = sqlite3.connect(database_path)

    def column_names(table):
        return {row[1] for row in migrated.execute(f'PRAGMA table_info({table})')}

    assert {'execution_path', 'canary_bucket', 'canary_policy_version'} <= column_names(
        'runtime_tasks'
    )
    assert {'actual_input_tokens', 'actual_output_tokens'} <= column_names('quota_reservations')


# Executor


def test_fast_executor_makes_one_plain_model_stream(monkeypatch):
    import main

    stream_calls = []

    async def two_events():
        yield {'type': 'meta', 'model': 'llama-test'}
        yield {'type': 'text', 'content': 'Câu trả lời'}

    def recording_stream(provider, key, model, messages, reasoning):
        stream_calls.append((provider, model, messages))
        return two_events()

    sent_frames = []

    async def keep_frame(frame):
        # The executor sends JSON text; keep it decoded for the assertions below.
        sent_frames.append(json.loads(frame))

    monkeypatch.setattr(main, '_api_stream', recording_stream)
    socket = SimpleNamespace(send_text=keep_frame)
    decision = fast_path_runtime.FastPathPlan(
        action='execute',
        reason='admitted',
        execution_path='fast',
        messages=({'role': 'system', 'content': 'core'}, {'role': 'user', 'content': 'question'}),
        capsule_hash='hash',
        estimated_input_tokens=10,
    )
    run = main._execute_fast_path(
        decision, 'groq', 'key', 'llama-test', 'off', socket, 'sid', None, 'question'
    )
    text, model = asyncio.run(run)
    assert text == 'Câu trả lời' and model == 'llama-test'
    assert len(stream_calls) == 1
    assert [frame['type'] for frame in sent_frames] == ['stream', 'response']
    # No tool loop and no compaction may sneak into the fast executor.
    executor_source = inspect.getsource(main._execute_fast_path)
    assert '_api_stream_mcp' not in executor_source
    assert 'compaction.' not in executor_source


if __name__ == '__main__':
    # CI runs each file as a plain script, not through pytest. Without this block the file would
    # only define functions and exit 0: green, with not one assertion ever executed.
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    sys.exit(pytest.main([__file__, '-q']))
