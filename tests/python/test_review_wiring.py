"""The three places that have finished work reviewed all send the wording of review_criteria.py.

    python tests/run.py review_wiring        (no network, no model call)

Each caller runs for real with a scripted engine; the test reads what that engine was sent and
what the owner is told afterwards.
"""

from _paths import SERVER  # noqa: E402
import asyncio, os, tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-review-wiring-'))

import pytest  # noqa: E402

import review_criteria as rc  # noqa: E402
from test_workflow_stop_asks_owner import FAIL, PASS, _drain, _workflow_brain  # noqa: E402

CRITERIA = rc.criteria_block('X')[1:]
REPORT_LIMIT = 8000  # characters of a job report tasks.py shows its checker


# ---- workflow steps, linear runner and graph runner ----


@pytest.mark.parametrize('graph', [False, True])
def test_a_rejected_step_is_redone_from_its_draft(tmp_path, monkeypatch, graph):
    main, prompts = _workflow_brain(tmp_path, monkeypatch, [FAIL, PASS], graph=graph)
    systems, scripted = [], main.claude_engine

    def recording(**options):
        systems.append(options.get('system_prompt') or '')
        return scripted(**options)

    monkeypatch.setattr(main, 'claude_engine', recording)
    _drain(main._execute_workflow_raw('brain', 'demo', input='giá 120k', tools=['Read'], mode='auto'))

    reviews = [text for text in prompts if rc.DATA_HEADING in text]
    assert len(reviews) == 2
    assert all('Viết giá 120k' in text and CRITERIA in text for text in reviews)
    role = rc.step_review_system()
    asked = [text for text in systems if text.endswith(role)]
    assert len(asked) == 2 and all(len(text) > len(role) for text in asked), 'persona, then role'

    redo = [text for text in prompts if 'trang giá bị timeout' in text]
    assert len(redo) == 1
    assert 'thêm giá' in redo[0] and 'Viết giá 120k' in redo[0]
    draft = prompts[prompts.index(reviews[0]) - 1]
    assert f'draft {prompts.index(draft) + 1}' in redo[0], 'the rejected draft comes along'


# ---- jobs on the board ----


def _board(folder, verdict):
    from tasks import TasksDeps, TasksFeature

    feature = TasksFeature(
        TasksDeps(
            brain_root=lambda _b: str(folder),
            atomic_write_text=lambda _p, _t: None,
            execute_workflow=None,
            workflows_dir=lambda _b: folder / 'workflows',
            build_system_prompt=lambda _b: '',
            aux_model=lambda: None,
            safe_tools=['Read'],
            state_dir=folder / 'state',
            report=None,
        )
    )
    sent = []

    async def answer(_engine, prompt):
        sent.append(prompt)
        return verdict, '', []

    feature._query = answer
    feature._base_cli = lambda *_a, **_k: object()
    return feature, sent


def _judge(feature, job, report):
    return asyncio.run(feature._check_acceptance(job, report))


def test_a_board_job_is_judged_with_the_criteria_before_its_report(tmp_path):
    feature, sent = _board(tmp_path, '{"pass": false, "missing": "cộng ba kênh chỉ ra 11"}')
    job = {'intent': 'Báo cáo tuần', 'metadata': {'acceptance': ['có file bao-cao.md']}}
    passed, why, how = _judge(feature, job, 'Tổng 12, đã lưu bao-cao.md')
    assert (passed, how) == (False, 'ai') and 'chỉ ra 11' in why
    prompt = sent[0]
    assert prompt.index('có file bao-cao.md') < prompt.index(CRITERIA) < prompt.index('Tổng 12')
    assert rc.TRUNCATION_MARK not in prompt

    _judge(feature, job, 'a' * REPORT_LIMIT)
    assert rc.TRUNCATION_MARK not in sent[-1]
    _judge(feature, job, 'a' * (REPORT_LIMIT + 1))
    assert f'{"a" * REPORT_LIMIT}\n{rc.TRUNCATION_MARK}' in sent[-1]
    assert 'a' * (REPORT_LIMIT + 1) not in sent[-1]


def test_a_board_job_with_no_conditions_costs_no_review(tmp_path):
    feature, sent = _board(tmp_path, PASS)
    assert _judge(feature, {'metadata': {}}, 'Xong.') == (True, '', 'none') and not sent


# ---- loops ----


def _round(folder, front, body, verdict):
    """One round of a loop file; returns (system prompts, prompts, outcome)."""
    import self_improve

    def write(path, text):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding='utf-8')

    feature = self_improve.LoopFeature(
        self_improve.LoopDeps(
            build_system_prompt=lambda _b: 'NAOTA',
            brain_root=lambda _b: str(folder),
            aux_model=lambda: None,
            atomic_write_text=write,
            project_root=folder,
            state_dir=folder / 'state',
            safe_tools=['Read', 'Write'],
            readonly_tools=['Read'],
        )
    )
    systems, prompts, answers = [], [], ['Đã nhắn 14 khách, tổng 12 đơn.', verdict]

    class Engine:
        max_wall_s = 0

        def is_available(self):
            return True

        async def query(self, prompt):
            prompts.append(prompt)
            yield {'type': 'final', 'content': answers[len(prompts) - 1]}

    def engine(_loop, _cwd, system, for_verify=False, **_k):
        systems.append((system, for_verify))
        return Engine()

    feature._make_cli = engine
    write(
        folder / 'Naota' / 'loops' / 'don.md',
        f'---\nname: don\nenabled: false\nnotify: false\n{front}\n---\n{body}\n',
    )
    outcome = asyncio.run(feature.run_cycle('brain', 'don', 'manual'))
    return systems, prompts, outcome


@pytest.mark.parametrize(
    'front,profile,goal,mode',
    [
        ('goal: business\nmode: auto', '', 'business', 'auto'),
        ('goal: business\nmode: full', '', 'business', 'full'),
        ('goal: brain\nmode: auto', '', 'brain', 'auto'),
        ('mode: full', '', 'custom', 'full'),
    ],
)
def test_a_loop_round_is_reviewed_by_its_goal_and_level(tmp_path, front, profile, goal, mode):
    systems, prompts, outcome = _round(
        tmp_path, front, 'Nhắn khách chưa trả tiền.', '{"pass": false, "reason": "không có dấu vết gửi"}'
    )
    assert systems[1] == (rc.loop_review_system(), True)
    assert rc.LOOP_REVIEWER_ROLE in systems[1][0]
    report = 'Đã nhắn 14 khách, tổng 12 đơn.'
    assert prompts[1] == rc.loop_review_prompt('Nhắn khách chưa trả tiền.', report, profile, goal, mode)
    assert len(prompts) == 2 and not outcome.get('ok')
    assert 'không có dấu vết gửi' in (outcome.get('verify') or '')


def test_a_loop_with_no_text_of_its_own_is_named_to_the_reviewer(tmp_path):
    _, prompts, outcome = _round(tmp_path, 'goal: business\nmode: auto', '', PASS)
    assert 'JOB:\ndon\n' in prompts[1] and outcome.get('ok')


# ---- the old module is gone ----


def test_no_caller_is_left_on_the_former_module():
    former = 'verify' + '_rubric'
    left = [p.name for p in SERVER.rglob('*.py') if former in p.read_text(encoding='utf-8')]
    assert not left, left


if __name__ == '__main__':
    import sys

    sys.exit(pytest.main([__file__, '-q']))
