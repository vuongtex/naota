"""A Kanban job that runs a workflow, while the container has no Claude Code yet.

    python tests/run.py claude_install_workflows

The real workflow runner and the real Kanban store; only the engines are stubs. The first step runs on
another brain, its check on Claude: the first step must not be done before Claude is there, and never
twice."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import contextlib
import os
import sys
import tempfile
import time
from pathlib import Path

with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

work = Path(tempfile.mkdtemp(prefix='naota-claude-wf-'))
for name in ('state', 'brains'):
    (work / name).mkdir()
os.environ.update(
    NAOTA_HOME_PERSIST=str(work),
    NAOTA_STATE_DIR=str(work / 'state'),
    BRAINS_DIR=str(work / 'brains'),
    OBSIDIAN_VAULT_PATH=str(work / 'brains' / 'Brain Default'),
)
os.environ.pop('NAOTA_CLI_STATE_DIR', None)

import claude_cli
import claude_sdk_engine
import main
import tasks
import workflow_runner

failures = []


def expect(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'  [{detail!r}]'))
    if not cond:
        failures.append(name)


(work / '.cli-auto-install').mkdir()
found = {'path': None}
claude_cli.find_claude_cli = lambda: found['path']
ran = []


def state(word, path=None):
    found['path'] = path
    now = int(time.time())
    (work / '.cli-auto-install' / 'claude').write_text(f'{word} {now} {now} network registry.npmjs.org\n')


async def claude_run(self, prompt):
    ran.append('claude')
    yield {'type': 'final', 'content': '{"passed": true, "reason": "fine"}\nVERDICT: PASS'}


class Other:
    provider = 'openrouter'

    def is_available(self):
        return True

    async def query(self, prompt):
        ran.append('other')
        yield {'type': 'final', 'content': 'the text'}


claude_sdk_engine.ClaudeSDK.query = claude_run
claude_sdk_engine._SDK_OK = True
brain = work / 'brains' / 'Brain Default'
(brain / 'workflows').mkdir(parents=True, exist_ok=True)


def workflow(slug, steps):
    text = f'---\nname: {slug}\nstatus: active\nsteps:\n{steps}---\n'
    (brain / 'workflows' / f'{slug}.md').write_text(text, encoding='utf-8')


workflow('checked', '  - agent: writer\n    task: write\n    verify_agent: judge\n    max_retries: 0\n')
workflow('two-steps', '  - agent: writer\n    task: write\n  - agent: judge\n    task: send\n')
workflow('no-claude', '  - agent: writer\n    task: write\n')


def helpers(_brain, tools, mode=None):
    def make_engine(system, model=None, provider='', extra=(), **options):
        if provider == 'other':
            return Other()
        return claude_cli.claude_engine(system_prompt=system, cwd=str(brain), tag='workflow')

    def agent_prompt(slug, surface=None, **options):
        return slug, 'role', None, 'other' if slug == 'writer' else ''

    return make_engine, agent_prompt, lambda *args: None, lambda slug, text: text


main._workflow_agent_helpers = helpers


async def accept(*args, **kwargs):
    return True


def save_text(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding='utf-8')


board = tasks.TasksFeature(
    tasks.TasksDeps(
        brain_root=lambda _brain: str(brain),
        atomic_write_text=save_text,
        execute_workflow=lambda root, *a, **k: main.execute_workflow('Brain Default', *a, **k),
        workflows_dir=lambda _brain: brain / 'workflows',
        build_system_prompt=lambda _brain: 'system',
        aux_model=lambda: None,
        safe_tools=['Read'],
        state_dir=work / 'state',
        scheduler_brains=lambda: [str(brain)],
        report=accept,
    )
)


def new_job(slug):
    ran.clear()
    job = board.store.enqueue(
        str(brain), slug, 'do it', capability='files', status='ready', route=f'wf:{slug}'
    )
    return job['id'] if isinstance(job, dict) else job


async def work_on(task_id):
    leased = board.store.claim(task_id, 'w1', 90)
    await board._run_worker(leased, 'w1')
    return board.store.get_task(task_id)


for slug in ('checked', 'two-steps'):
    state('failed')
    job_id = new_job(slug)
    for _ in range(3):
        row = asyncio.run(work_on(job_id))
    expect(f'{slug}: the job is put off, like the others', row['status'] == 'ready' and row['not_before'] > time.time() and not int(row['attempts']), row)
    expect(f'{slug}: ... before any step ran', not ran, ran)
    state('ok', path=str(work / 'claude'))
    row = asyncio.run(work_on(job_id))
    expect(f'{slug}: Claude arrives: every step runs once', ran.count('other') == 1 and 'claude' in ran and row['status'] in ('done', 'review'), (ran, row))

state('failed')
row = asyncio.run(work_on(new_job('no-claude')))
expect('a workflow that needs no Claude does not wait for it', ran[:1] == ['other'], (ran, row['status'], row.get('block_reason')))

# Claude disappears after the first step (somebody removed it): the finished step is not repeated.
workflow_runner._waits_for_claude = lambda *args: False
job_id = new_job('two-steps')
row = asyncio.run(work_on(job_id))
expect('stopped halfway: the job goes to the owner instead of starting over', row['status'] == 'blocked' and ran == ['other'], (row['status'], row.get('block_reason'), ran))

if failures:
    print(f'\nĐỎ {len(failures)} mục: ' + ', '.join(failures))
    raise SystemExit(1)
print('\nTất cả xanh.')
