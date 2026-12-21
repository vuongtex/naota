"""A background job never ends up stuck without telling anyone.

Run with: python tests/run.py workflow_stop_asks_owner   (offline, the engines are fakes)

Certain Kanban stops are the owner's call: a workflow step whose check still fails once the last
retry is spent, a workflow paused waiting for approval, a run escalated to a human. Every one of
them must turn the job into a question, status blocked with `needs_input`, plus a Q&A entry that
shows on the Tasks page and in the bell. Before the fix, the linear runner emitted `step_error`
and then `error` + `needs_input` with identical text; the worker reacted to the step error first
and so either retried quietly (any verifier reason mentioning "timeout") or blocked the job with
no question at all. The graph runner, for its part, closed the same stop as `done` with an empty
result.

Both runners execute for real below, driven by scripted engines, and their events are handed to
the real Kanban worker.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import copy
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-wf-stop-'))

import pytest  # noqa: E402

import verify_rubric  # noqa: E402
from tasks import TasksDeps, TasksFeature, workflow_stops_for_owner  # noqa: E402

# FAIL, PASS, _drain and _workflow_brain are imported by test_verify_rubric.py: their names and
# signatures stay fixed. The rejection mentions "timeout" on purpose, since the old worker read
# such a step error as a passing network hiccup and retried straight away.
FAIL = '{"pass": false, "reason": "trang giá bị timeout nên bài thiếu giá", "fixes": "thêm giá"}'
PASS = '{"pass": true, "reason": "ok"}'

DEMO_WORKFLOW = """---
type: workflow
name: Demo
slug: demo
status: active
steps:
  - agent: writer
    task: 'Viết {{input}}'
    verify_agent: checker
    max_retries: 1
  - agent: poster
    task: 'Đăng {{prev}}'
---
"""
DEMO_AGENTS = ['writer', 'checker', 'poster']
POSTER_PROMPT_PREFIX = (
    'Đăng'  # step two's prompt starts like this; a stop must keep it from running
)


def _drain(gen):
    async def collect():
        out = []
        async for event in gen:
            out.append(event)
        return out

    return asyncio.run(collect())


def write_demo_brain(root):
    (root / 'workflows').mkdir(parents=True)
    (root / 'agents').mkdir(parents=True)
    (root / 'workflows' / 'demo.md').write_text(DEMO_WORKFLOW, encoding='utf-8')
    for name in DEMO_AGENTS:
        front = ['---', 'type: agent', f'name: {name}', f'slug: {name}', 'role: r', 'skills: []']
        text = '\n'.join(front + ['---', 'body', ''])
        (root / 'agents' / f'{name}.md').write_text(text, encoding='utf-8')


def _workflow_brain(tmp_path, monkeypatch, verify_answers, graph=False):
    """main.py's real workflow runner on a two-step demo (step one is verified), engines scripted.

    Returns (main, prompts): every prompt any engine received, in order.
    """
    import config as cfgmod
    import main

    root = tmp_path / 'brain'
    write_demo_brain(root)
    seen_prompts = []
    queued_verdicts = list(verify_answers)

    class ScriptedEngine:
        model = None

        def __init__(self, **options):
            self.options = options

        async def query(self, prompt):
            seen_prompts.append(prompt)
            if verify_rubric.STEP_RESULT_HEADING not in prompt:
                text = f'draft {len(seen_prompts)}'
            else:
                text = queued_verdicts.pop(0) if queued_verdicts else ''
            yield {'type': 'final', 'content': text}

    settings = copy.deepcopy(cfgmod._DEFAULT)
    if graph:
        settings['context_runtime']['mode'] = 'canary'
        canary = settings['context_runtime']['workflow_canary']
        canary['allocation_basis_points'] = 10_000
        canary['allowed_slugs'] = ['demo']

    def noop(*args, **kwargs):
        return None

    monkeypatch.setattr(main, 'claude_engine', lambda **options: ScriptedEngine(**options))
    monkeypatch.setattr(main, '_brain_root', lambda b: str(root))
    monkeypatch.setattr(main, '_workflows_dir', lambda b: root / 'workflows')
    monkeypatch.setattr(main, '_agents_dir', lambda b: root / 'agents')
    monkeypatch.setattr(main, '_agent_memory', lambda b, s: '')
    monkeypatch.setattr(main, '_log_agent_run', noop)
    monkeypatch.setattr(main.system_sync, 'ensure_synced', noop)
    monkeypatch.setattr(main.system_sync, 'mirror_skills', noop)
    monkeypatch.setattr(main.cfgmod, 'read_settings', lambda: settings)
    return main, seen_prompts


async def report_ok(*args, **kwargs):
    return True


def write_file(path, text):
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding='utf-8')


def run_through_kanban(tmp_path, events):
    """Push a workflow's event stream through the real Kanban worker; return the stored job."""
    kanban_root = tmp_path / 'kanban-brain'
    kanban_root.mkdir(parents=True, exist_ok=True)

    async def replay(*args, **kwargs):
        for item in events:
            yield item

    deps = TasksDeps(
        brain_root=lambda v: str(kanban_root),
        atomic_write_text=write_file,
        execute_workflow=replay,
        workflows_dir=lambda b: Path(kanban_root) / 'workflows',
        build_system_prompt=lambda b: 'system',
        aux_model=lambda: None,
        safe_tools=['Read', 'Write'],
        state_dir=tmp_path / 'kanban-state',
        scheduler_brains=lambda: [str(kanban_root)],
        report=report_ok,
    )
    feature = TasksFeature(deps)
    store = feature.store
    queued = store.enqueue(
        feature._ensure(str(kanban_root)),
        'Bài S07',
        'chạy quy trình',
        capability='files',
        status='ready',
        route='wf:demo',
    )
    lease = store.claim(queued, 'w')
    assert lease
    asyncio.run(feature._run_worker(lease, 'w'))
    stored = store.get_task(queued)
    store.close()
    return stored


def expect_question_for_owner(job, *must_mention):
    state = (job['status'], job['block_kind'], job['block_reason'])
    assert state[:2] == ('blocked', 'needs_input'), state
    qa = (job.get('metadata') or {}).get('qa') or []
    assert qa and not qa[-1].get('a'), 'the owner gets a question to answer'
    asked = qa[-1]['q']
    for text in must_mention:
        assert text in asked, asked


def gated_run(main):
    return _drain(
        main._execute_workflow_raw('brain', 'demo', input='S07', tools=['Read'], mode='auto')
    )


def ungated_run(main):
    return _drain(main._execute_workflow_raw('brain', 'demo', input='S07'))


def graph_runner_used(events):
    starts = [e for e in events if e['type'] == 'step_start']
    return any(e.get('node') for e in starts)


def poster_ran(prompts):
    return any(p.startswith(POSTER_PROMPT_PREFIX) for p in prompts)


# == Linear runner ==


def test_linear_failed_check_asks_the_owner(tmp_path, monkeypatch):
    main, prompts = _workflow_brain(tmp_path, monkeypatch, [FAIL, FAIL])
    events = gated_run(main)
    types_seen = [e['type'] for e in events]
    # Expected ending: the step's own error, then the owner stop, and nothing after it.
    assert types_seen[-2:] == ['step_error', 'error'] and events[-1].get('needs_input'), types_seen
    step_error, stop = events[-2], events[-1]
    assert step_error['content'] == stop['content']
    assert not poster_ran(prompts), 'the next step does not run'
    expect_question_for_owner(run_through_kanban(tmp_path, events), 'thiếu giá')


def test_linear_passing_check_completes(tmp_path, monkeypatch):
    main, _ = _workflow_brain(tmp_path, monkeypatch, [PASS])
    events = ungated_run(main)
    assert events[-1]['type'] == 'done'


# == Graph runner ==


def test_graph_failed_check_asks_the_owner_instead_of_done(tmp_path, monkeypatch):
    main, prompts = _workflow_brain(tmp_path, monkeypatch, [FAIL, FAIL], graph=True)
    events = gated_run(main)
    assert graph_runner_used(events), 'the graph runner ran'
    assert all(e['type'] != 'done' for e in events), 'a run stopped on a failed check is not done'
    final = events[-1]
    is_owner_stop = final['type'] == 'error' and final.get('needs_input')
    assert is_owner_stop and 'thiếu giá' in final['content'], final
    assert (final.get('i'), final.get('agent')) == (0, 'writer'), final
    assert not poster_ran(prompts), 'the next step does not run'
    expect_question_for_owner(run_through_kanban(tmp_path, events), 'thiếu giá')


def test_graph_passing_check_completes(tmp_path, monkeypatch):
    main, _ = _workflow_brain(tmp_path, monkeypatch, [PASS], graph=True)
    events = ungated_run(main)
    assert graph_runner_used(events), 'the graph runner ran'
    final = events[-1]
    assert final['type'] == 'done' and final['result'], final
    assert not any(e['type'] == 'error' for e in events)


def test_graph_engine_breakage_is_not_a_question():
    """Only a failed CHECK reaches the owner; a step that broke on a timeout ends as before."""
    import main

    def saved_run(nodes):
        return SimpleNamespace(load_state=lambda task_id: {'nodes': nodes})

    def result(status, why):
        return SimpleNamespace(status=status, stop_reason=why, task_id='t1')

    no_node_graph = SimpleNamespace(node=lambda node_id: None)
    unverified = {'status': 'FAILED', 'verified': False, 'error': 'Bước 1 chưa qua kiểm chứng'}
    timeout = {'status': 'FAILED', 'verified': None, 'error': 'node_timeout'}
    failed_node = result('FAILED', 'node_failed')

    def owner_stop(nodes, outcome):
        return main._graph_owner_stop(saved_run(nodes), no_node_graph, outcome)

    assert owner_stop({'a': unverified}, failed_node)['needs_input'] is True
    assert owner_stop({'a': unverified, 'b': timeout}, failed_node) is None
    assert owner_stop({'b': timeout}, failed_node) is None
    assert owner_stop({'a': unverified}, result('FAILED', 'checkpoint_failed')) is None
    assert owner_stop({'a': unverified}, result('COMPLETED', 'objective_satisfied')) is None


# == Every kind of stop that belongs to the owner ==

OWNER_STOPS = [
    {'type': 'wait_user', 'node': 'w', 'prompt': 'Gửi email cho khách?'},
    {'type': 'escalation', 'reason': 'Agent gặp lại đúng một lỗi nhiều lần'},
    {'type': 'error', 'needs_input': True, 'content': "Quy trình 'Demo' đang tắt"},
]


@pytest.mark.parametrize('stop', OWNER_STOPS)
def test_earlier_step_error_does_not_override_owner_stop(tmp_path, stop):
    flaky = 'connection reset while fetching the price page'
    stream = [
        {'type': 'start', 'workflow': 'Demo', 'steps': 2},
        {'type': 'step_start', 'i': 0, 'agent': 'writer'},
        {'type': 'step_error', 'i': 0, 'content': flaky},
        stop,
    ]
    assert workflow_stops_for_owner(stop)
    expect_question_for_owner(run_through_kanban(tmp_path, stream))


def test_webhook_workflow_stopped_for_owner_is_waiting(monkeypatch):
    import main

    why = 'Bước 1 chưa qua kiểm chứng: thiếu giá'

    async def halts_for_owner(*args, **kwargs):
        yield {'type': 'step_error', 'i': 0, 'content': why}
        yield {'type': 'error', 'i': 0, 'needs_input': True, 'content': why}

    monkeypatch.setattr(main, 'execute_workflow', halts_for_owner)
    outcome = asyncio.run(main._webhook_run_workflow('brain', 'demo', 'x', 'auto'))
    text, err, waiting = outcome
    assert waiting and not err and 'thiếu giá' in text


def test_plain_engine_error_stays_an_error(tmp_path):
    crash = 'engine crashed'
    stream = [
        {'type': 'step_start', 'i': 0},
        {'type': 'step_error', 'i': 0, 'content': crash},
        {'type': 'error', 'i': 0, 'content': crash},
    ]
    assert not workflow_stops_for_owner(stream[-1])
    job = run_through_kanban(tmp_path, stream)
    assert job['block_kind'] != 'needs_input', job['status']
    assert job['status'] in ('blocked', 'ready'), job['status']


if __name__ == '__main__':
    import sys

    sys.exit(pytest.main([__file__, '-q']))
