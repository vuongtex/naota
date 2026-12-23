"""Workflow files written by hand: odd values stop a run with a plain reason or are read sensibly,
never crash it halfway. And a chat only opens runs of its own brain.

Run:
    python tests/python/test_workflow_odd_files.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, importlib.util, os, tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-wf-odd-state-')

import main, plugins_host, workflow_runs  # noqa: E402,E401

failures = []
prompts = []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


class Engine:
    model = None

    def __init__(self, **_options):
        pass

    async def query(self, prompt):
        prompts.append(prompt)
        yield {'type': 'final', 'content': f'kết quả {len(prompts)}'}


root = Path(tempfile.mkdtemp(prefix='naota-wf-odd-brain-'))
for folder in ('workflows', 'agents'):
    (root / folder).mkdir()
(root / 'agents' / 'lan.md').write_text('---\ntype: agent\nname: Lan\nrole: r\n---\nbody\n', encoding='utf-8')

main.claude_engine = lambda **options: Engine(**options)
main._brain_root = lambda _b: str(root)
main._workflows_dir = lambda _b: root / 'workflows'
main._agents_dir = lambda _b: root / 'agents'
main._agent_memory = lambda _b, _s: ''
main._log_agent_run = lambda *_a, **_k: None
main.system_sync.ensure_synced = main.system_sync.mirror_skills = lambda *_a, **_k: None


def run(steps, text='chủ đề'):
    prompts.clear()
    (root / 'workflows' / 'thu.md').write_text(
        f'---\ntype: workflow\nname: Thử\nstatus: active\n{steps}---\n', encoding='utf-8'
    )

    async def collect():
        return [event async for event in main._execute_workflow_raw('b', 'thu', text)]

    return asyncio.run(collect())


for label, steps in (('no steps key', ''), ('an empty list', 'steps: []\n')):
    last = run(steps)[-1]
    expect(f'{label}: the owner is told the workflow has no step', last['type'] == 'error' and last.get('needs_input') and 'Thử' in last['content'], last)

two = 'steps:\n  - agent: lan\n    task: một {{input}}\n    max_retries: nhiều\n  - agent: lan\n    task:\n'
try:
    events = run(two)
except Exception as exc:  # noqa: BLE001
    events = [{'type': f'crash {type(exc).__name__}: {exc}'}]
expect('a retry count in words and a blank task do not crash the run', events[-1]['type'] == 'done', events[-1])

run('steps:\n  - agent: lan\n    task: A\n  - agent: lan\n    task: viết {{input}} từ {{prev}}\n', 'cách dùng {{prev}}')
expect('{{prev}} typed by the owner stays as typed', prompts[-1].endswith('viết cách dùng {{prev}} từ kết quả 1'), prompts[-1][-80:])

# ---- naota_workflow op=show ----
where = ROOT / 'system' / 'plugins' / 'naota-workflow'
spec = importlib.util.spec_from_file_location('wf_tool_odd', where / 'plugin.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
store = workflow_runs.get_store()
mine, other = (str(Path(tempfile.mkdtemp()).resolve()) for _ in range(2))
ids = {b: store.bat_dau(brain=b, slug='x', name=f'của {n}', input='', source='chat') for n, b in (('tôi', mine), ('khác', other))}
context = plugins_host.PluginContext('naota-workflow', 'bundled', where, mine)


def show(run_id):
    return asyncio.run(tool._handle({'op': 'show', 'id': run_id}, context))


expect('a run of this brain opens', 'của tôi' in show(ids[mine]), show(ids[mine]))
expect('a run of another brain does not', show(ids[other]).startswith('ERROR') and 'của khác' not in show(ids[other]))

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
