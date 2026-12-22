"""The other files behind the Tasks page and the bell survive damage and short locks the same way
reminders.json does: a damaged file is kept beside the new one, a locked file is never written over.

Covered: my-tasks.json, habit-coach.json, inbox.json, news_read.json, incidents.json,
loop-state.json, loop_config.json, notify_policy.json, push_policy.json.

Run:
    python tests/python/test_task_stores_damaged_file.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, contextlib, json, os, tempfile, time
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-damaged-stores-state-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import inbox, incident_desk, memory_layout, my_tasks, notify_policy, push_policy, self_improve  # noqa: E402,E401

failures = []
TORN = b'{"half": [1, 2'


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


@contextlib.contextmanager
def lock(target):
    """Every read of `target` fails, as while another program holds it on Windows."""
    real = Path.read_bytes, Path.read_text

    def guard(which):
        def read(self, *args, **kwargs):
            if self == target:
                raise PermissionError(13, 'in use')
            return real[which](self, *args, **kwargs)

        return read

    Path.read_bytes, Path.read_text = guard(0), guard(1)
    try:
        yield
    finally:
        Path.read_bytes, Path.read_text = real


def survives(path, write):
    """Run `write()` over a damaged file, then over a locked good one, and check what is left."""
    with contextlib.suppress(FileNotFoundError):
        path.unlink()
    write()
    fuller = json.loads(path.read_text(encoding='utf-8'))
    fuller['earlier'] = {'last_run': 1.0}
    whole = json.dumps(fuller).encode()
    path.write_bytes(TORN)
    write()
    kept = [p.read_bytes() for p in path.parent.glob(f'{path.stem}.broken-*')]
    expect(f'{path.name}: the damaged file is kept', kept == [TORN])
    path.write_bytes(whole)
    with lock(path), contextlib.suppress(OSError):
        write()
    expect(f'{path.name}: a locked file is not written over', path.exists() and path.read_bytes() == whole)


brain = Path(tempfile.mkdtemp(prefix='naota-damaged-stores-brain-'))
(brain / 'Naota').mkdir()

# ---- my own tasks ----
told = []


async def notify(_chat, text, **_kw):
    told.append(text)


mine = my_tasks.MyTasks(
    my_tasks.MyTasksDeps(
        brain_root=lambda _b: str(brain),
        atomic_write_text=memory_layout.atomic_write_text,
        notify=notify,
        scheduler_brains=lambda: ['b'],
    )
)
tasks_file = brain / 'Naota' / 'my-tasks.json'
survives(tasks_file, lambda: mine.create('b', {'title': 'gọi thợ'}))
survives(brain / 'Naota' / 'habit-coach.json', lambda: mine._append_nudge('b', {'d': 'x', 'id': 'm_1'}))


def route(feature, path, method):
    return next(
        r.endpoint for r in feature.router.routes if r.path == path and method in r.methods
    )


with lock(tasks_file):
    reply = asyncio.run(route(mine, '/my-tasks', 'POST')({'brain': 'b', 'title': 'x'}))
    expect('adding a task to a locked list says why it was not saved', not reply['ok'] and 'my-tasks.json' in reply['error'])
    listed = asyncio.run(route(mine, '/my-tasks', 'GET')('b'))
    expect('the page still opens while the file is locked', listed['tasks'] == [])
    asyncio.run(mine.tick())
    expect('no morning list goes out from a file that could not be read', told == [])
expect('a damaged task list leaves the owner a note', any('my-tasks.broken-' in n['body'] for n in inbox.danh_sach()))

# ---- bell ----
survives(inbox.STORE, lambda: inbox.add('xong việc'))
survives(inbox.NEWS_STORE, lambda: inbox.news_mark(['n1']))

# ---- incidents ----
desk = incident_desk.IncidentDesk(
    incident_desk.IncidentDeps(
        state_dir=lambda: STATE,
        enabled=lambda: True,
        atomic_write_text=memory_layout.atomic_write_text,
    )
)


def report():
    async def go():
        desk.report('kanban', f't{time.time_ns()}', error='boom')
        await desk.wait_idle()

    asyncio.run(go())


survives(STATE / 'incidents.json', report)

# ---- loops ----
loops = self_improve.LoopFeature(
    self_improve.LoopDeps(
        project_root=STATE,
        state_dir=STATE,
        brain_root=lambda _b: str(brain),
        atomic_write_text=memory_layout.atomic_write_text,
        aux_model=lambda: None,
        build_system_prompt=lambda _b: '',
        readonly_tools=[],
        safe_tools=[],
    )
)
state_file = brain / 'Naota' / 'loop-state.json'
survives(state_file, lambda: loops._update_state('b', 'viec', last_run=5.0))
survives(loops.config_path, lambda: loops._mirror_legacy_state({'last_run': 7.0}))
loops.save_loop('b', {'slug': 'viec', 'enabled': True, 'interval_min': 60, 'body': 'x'})
loops._update_state('b', 'viec', last_run=time.time())
with lock(state_file):
    expect('a loop that just ran is not due again because its state is locked', loops._most_overdue() is None)

# ---- notification rules ----
survives(notify_policy.STORE, lambda: notify_policy._write_state(notify_policy._read_state()))
survives(push_policy.STORE, lambda: push_policy._write_state(push_policy._read_state()))

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
