"""A round whose check breaks, or that breaks anywhere outside the engine call, is still recorded.

Without a recorded run time the loop stayed the most overdue one and started again on every tick,
doing its work (messages, orders) over and over.

Run:
    python tests/python/test_loop_checker_failure.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, os, tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-loop-check-state-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import memory_layout, self_improve  # noqa: E402,E401

failures = []
queries = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


class Engine:
    max_wall_s = None

    def __init__(self, checker, how):
        self.checker, self.how = checker, how

    def is_available(self):
        return True

    async def query(self, _prompt):
        queries.append('check' if self.checker else 'work')
        if not self.checker:
            yield {'type': 'final', 'content': 'đã gửi báo cáo cho khách'}
        elif self.how == 'raises':
            raise ConnectionError('mạng rớt')
        else:
            yield {'type': 'error', 'content': 'usage limit reached'}


def run_two_ticks(how, prompt=lambda _b: ''):
    brain = Path(tempfile.mkdtemp(prefix='naota-loop-check-brain-'))
    loops = self_improve.LoopFeature(
        self_improve.LoopDeps(
            project_root=STATE,
            state_dir=Path(tempfile.mkdtemp(prefix='naota-loop-check-cfg-')),
            brain_root=lambda _b: str(brain),
            atomic_write_text=memory_layout.atomic_write_text,
            aux_model=lambda: None,
            build_system_prompt=prompt,
            readonly_tools=[],
            safe_tools=[],
        )
    )
    loops._make_cli = lambda *_a, for_verify=False, **_k: Engine(for_verify, how)
    loops.save_loop('b', {'slug': 'bao-cao', 'enabled': True, 'body': 'gửi báo cáo'})
    loops.register_brain('b')
    queries.clear()

    async def go():
        for _ in range(2):
            await loops.tick()
            await loops.wait_background()

    asyncio.run(go())
    return loops.read_state('b').get('bao-cao', {})


for how in ('raises', 'reports an error'):
    entry = run_two_ticks(how)
    expect(f'checker {how}: the work runs once, not on every tick', queries.count('work') == 1)
    expect(f'checker {how}: the run is stamped', entry.get('last_run', 0) > 0 and entry.get('runs_today') == 1)
    expect(f'checker {how}: a broken check is not a failed round', entry.get('fail_streak') == 0)
    expect(f'checker {how}: the page says the round was not checked', 'kiểm chứng' in entry.get('last_status', '').lower() or 'check' in entry.get('last_status', '').lower())


def no_prompt(_brain):
    raise RuntimeError('file kỹ năng hỏng')


entry = run_two_ticks('raises', no_prompt)
expect('a round that cannot start is stamped as failed', entry.get('last_run', 0) > 0 and entry.get('fail_streak') == 1)
expect('the reason is kept', 'file kỹ năng hỏng' in entry.get('last_summary', ''))

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
