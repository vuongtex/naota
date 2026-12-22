"""Work that needs Claude while the container is still installing Claude Code waits for it.

    python tests/run.py claude_install_wait

The first start of a Docker image has no `claude` for a few minutes. A chat, a bot reply, a one-time
reminder or a Kanban job (also one the update interrupted) that comes due then used to fail for good.
No network and no real Claude: the state file is written here and the engine's own run is a stub.
"""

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

home = tempfile.TemporaryDirectory()
os.environ['NAOTA_HOME_PERSIST'] = home.name
os.environ.pop('NAOTA_CLI_STATE_DIR', None)
os.environ.pop('NAOTA_CLAUDE_BIN', None)
os.environ.pop('NAOTA_CLAUDE_CLI', None)

import aux_engine
import claude_cli
import claude_sdk_engine
import claude_warm
import cli_autoinstall
import reminders
import tasks

failures = []


def expect(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'  [{detail!r}]'))
    if not cond:
        failures.append(name)


folder = Path(home.name, '.cli-auto-install')
folder.mkdir()
binary = Path(home.name, 'claude.exe')
found = {'path': None}
claude_cli.find_claude_cli = lambda: found['path']


def state(word, began=None, reason='-'):
    now = int(time.time())
    (folder / 'claude').write_text(f'{word} {now} {began or now} {reason}\n')


async def fake_run(self, prompt):
    yield {'type': 'final', 'content': 'ANSWER ' + prompt}


claude_sdk_engine.ClaudeSDK.query = fake_run
claude_sdk_engine._SDK_OK = True


def new_engine():
    return claude_cli.claude_engine(system_prompt='x', cwd=home.name, tag='test')


async def collect(stream):
    return [event async for event in stream]


async def later(seconds, action):
    await asyncio.sleep(seconds)
    action()


def arrive():
    found['path'] = str(binary)
    state('ok')


async def turn_while_installing(run):
    found['path'] = None
    state('installing')
    arriving = asyncio.create_task(later(0.3, arrive))
    result = await run()
    await arriving
    return result


engine = new_engine()
import claude_install_wait

claude_install_wait.POLL_S = 0.05

# ---- The engine itself ----
events = asyncio.run(turn_while_installing(lambda: collect(engine.query('hi'))))
expect('a turn waits for the install, then answers', events[-1] == {'type': 'final', 'content': 'ANSWER hi'}, events)
expect('... and says so at once', events[0]['type'] == 'status' and 'Claude Code' in events[0]['content'], events[0])
events = asyncio.run(collect(engine.query('hi')))
expect('with Claude there, nothing changes', [event['type'] for event in events] == ['final'], events)

found['path'] = None
state('installing')
expect('the engine counts as available while the install runs', engine.is_available())
expect('a chat turn does not take the warm road then', claude_warm._cold_reason_for(engine, 'k') == 'cli_installing' or claude_warm.ineligible_reason(engine))
state('failed')
expect('... but not once the install gave up', not engine.is_available())
(folder / 'claude').unlink()
expect('... nor on a machine without Docker', not engine.is_available())

os.environ['NAOTA_CLAUDE_INSTALL_WAIT_S'] = '0.3'
state('installing')
events = asyncio.run(collect(engine.query('hi')))
expect('the wait has a limit and ends with a plain sentence', events[-1]['type'] == 'error' and 'Claude Code' in events[-1]['content'], events)
gave_up = events[-1]['content']
del os.environ['NAOTA_CLAUDE_INSTALL_WAIT_S']

# ---- Who retries when the limit is reached ----
expect('a one-time reminder is tried again later', reminders.is_transient_error(gave_up))
expect('a Kanban job is tried again later', tasks._looks_transient(gave_up))
expect('"not installed" stays a lasting error', not reminders.is_transient_error('Claude CLI chưa cài'))
expect("a job's own time limit does not run out while it waits", cli_autoinstall.extra_time_s() > 0)

# ---- Jobs, through their own code ----
out, err = asyncio.run(turn_while_installing(lambda: reminders._collect(engine, 'remind')))
expect('a reminder that waited delivers its answer', (out, err) == ('ANSWER remind', ''), (out, err))
answer, error, _tools = asyncio.run(
    turn_while_installing(lambda: tasks.TasksFeature._query(object(), engine, 'job'))
)
expect('a Kanban job that waited delivers its answer', (answer, error) == ('ANSWER job', ''), (answer, error))


# ---- Another brain that can run goes first ----
class Other:
    provider = 'openrouter'

    def is_available(self):
        return True

    async def query(self, prompt):
        yield {'type': 'final', 'content': 'OTHER'}


def chain(*links):
    router = next(
        value for value in vars(aux_engine).values()
        if isinstance(value, type) and '_ordered_links' in vars(value)
    )
    made = object.__new__(router)
    object.__setattr__(made, '_links', list(links))
    object.__setattr__(made, '_outcome', {})
    return made


found['path'] = None
state('installing')
events = asyncio.run(collect(chain(engine, Other()).query('x')))
expect('a backup brain that can run is used instead of waiting', [e.get('content') for e in events] == ['OTHER'], events)

# ---- The scheduler's short hold counts from the start of the install, not from the last sign of life ----
state('installing', began=int(time.time()) - cli_autoinstall.HOLD_JOBS_S - 5)
expect('a long download does not hold the scheduler', not cli_autoinstall.claude_on_its_way())
expect('... while a Claude turn still knows it is coming', cli_autoinstall.claude_missing_yet())
state('installing')
expect('a fresh one holds it', cli_autoinstall.claude_on_its_way())

# ---- State words ----
for word in ('ok', 'kept', 'off', 'failed'):
    state(word)
    expect(f'"{word}" reads as written', cli_autoinstall.state('claude') == word)
state('failed', reason='nowrite')
expect('an unwritable volume is named', cli_autoinstall.reason('claude') == 'nowrite')
with tempfile.TemporaryDirectory() as moved:
    Path(moved, 'claude').write_text('ok 1 1 nowrite\n')
    os.environ['NAOTA_CLI_STATE_DIR'] = moved
    expect('the state is read where the entrypoint put it', cli_autoinstall.state('claude') == 'ok')
    del os.environ['NAOTA_CLI_STATE_DIR']
console = (ROOT / 'dashboard' / 'console.js').read_text(encoding='utf-8')
expect('the card names an unwritable volume', 'models.cliw_docker_nowrite' in console)

# ---- NAOTA_CLAUDE_BIN is the file the engine runs ----
own = Path(home.name, 'my-claude.exe')
own.write_bytes(b'x')
os.environ['NAOTA_CLAUDE_BIN'] = str(own)
expect('claude_cli_for_sdk follows NAOTA_CLAUDE_BIN', claude_cli.claude_cli_for_sdk() == str(own))
options = new_engine()._options()
expect('... and so does the chat engine', str(options.cli_path) == str(own), options.cli_path)
del os.environ['NAOTA_CLAUDE_BIN']
new_engine()
expect('... until it is taken away', os.environ.get('NAOTA_CLAUDE_CLI', '') != str(own))

# The two waits in a row: the scheduler holds its rounds first, then a reminder that came due waits
# inside its own turn while the rounds go on. Real ticks, real waits; only the turn is a stand-in.
import claude_install_wait  # noqa: E402

found['path'] = None
row = {'id': 'r1', 'mode': 'task', 'status': 'pending', 'due_at': 1.0, 'text': 'report'}
feature = reminders.RemindersFeature.__new__(reminders.RemindersFeature)
feature._load = lambda brain: {'reminders': [row]}
feature._dang_chay, feature._started, feature._background = set(), {}, set()
answers = []


async def one_firing(brain, rem):
    async with feature.lock:
        if await claude_install_wait.arrived():
            answers.append(rem['id'])
            row['status'] = 'done'


feature._fire = one_firing
claude_install_wait.POLL_S = 0.02


async def rounds(count):
    for _ in range(count):
        if not cli_autoinstall.claude_on_its_way():
            await feature._tick_brain('brain')
        await asyncio.sleep(0.01)


async def first_start():
    feature._io, feature.lock, feature.script_lock = asyncio.Lock(), asyncio.Lock(), asyncio.Lock()
    state('installing')
    await rounds(5)
    held = (list(answers), set(feature._dang_chay))
    state('installing', began=int(time.time()) - cli_autoinstall.HOLD_JOBS_S - 5)
    await rounds(10)
    waiting = (list(answers), set(feature._dang_chay))
    arrive()
    await rounds(10)
    await feature.cho_viec_nen()
    return held, waiting


held, waiting_now = asyncio.run(first_start())
expect('while the scheduler holds, a due reminder is left alone, still pending', held == ([], set()), held)
expect('after that it starts once and waits, whatever the later rounds see', waiting_now == ([], {'r1'}), waiting_now)
expect('it runs exactly once when Claude arrives: not twice, not lost', answers == ['r1'] and row['status'] == 'done', (answers, row))

home.cleanup()
if failures:
    print(f'\nĐỎ {len(failures)} mục: ' + ', '.join(failures))
    raise SystemExit(1)
print('\nTất cả xanh.')
