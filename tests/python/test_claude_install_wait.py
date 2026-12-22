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


def state(word, reason='-', where='-'):
    now = int(time.time())
    (folder / 'claude').write_text(f'{word} {now} {now} {reason} {where}\n')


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
expect('... and between two attempts after a failed one', engine.is_available())
events = asyncio.run(collect(engine.query('hi')))
expect('a chat then hears at once that Claude is not there yet', [e['type'] for e in events] == ['error'] and 'Claude Code' in events[0]['content'], events)
state('off')
expect('... but not when the install is switched off', not engine.is_available())
(folder / 'claude').unlink()
expect('... nor on a machine without Docker', not engine.is_available())

os.environ['NAOTA_CLAUDE_INSTALL_WAIT_S'] = '0.3'
state('installing')
events = asyncio.run(collect(engine.query('hi')))
expect('the wait has a limit and ends with a plain sentence', events[-1]['type'] == 'error' and 'Claude Code' in events[-1]['content'], events)
gave_up = events[-1]['content']
del os.environ['NAOTA_CLAUDE_INSTALL_WAIT_S']

expect('the sentence is recognised as "not there yet"', cli_autoinstall.is_not_yet_text(gave_up))
expect('... and "not installed" is not', not cli_autoinstall.is_not_yet_text('Claude CLI chưa cài'))

# ---- What stands in the way is named, with the ways out ----
for why, where, needles in (
    ('network', 'registry.npmjs.org,downloads.claude.ai', ('registry.npmjs.org, downloads.claude.ai', 'NAOTA_CLAUDE_BIN', 'NAOTA_NPM_REGISTRY')),
    ('nospace', '800,312', ('800 MB', '312 MB')),
    ('nowrite', '-', ('/data',)),
):
    state('failed', reason=why, where=where)
    told = cli_autoinstall.not_yet_text()
    expect(f'{why}: the message is exact', all(needle in told for needle in needles), told)

# ---- Stop, while a turn waits and right before it starts ----
runs = []


async def counted_run(self, prompt):
    runs.append(prompt)
    yield {'type': 'final', 'content': 'RAN'}


async def slow_start(self, prompt):
    await asyncio.sleep(0.6)  # connecting: not in the list of running turns yet
    runs.append(prompt)
    yield {'type': 'final', 'content': 'RAN'}


async def stopped_turn(make_stream, stop_tag, arrive_first):
    found['path'] = None
    state('installing')
    runs.clear()
    turn = asyncio.create_task(collect(make_stream()))
    await asyncio.sleep(0.2)
    if arrive_first:
        arrive()
        await asyncio.sleep(0.3)
    count = claude_cli.cancel_all(stop_tag)
    await asyncio.sleep(0.05)
    if not arrive_first:
        arrive()
    events = await turn
    await asyncio.sleep(0.7)
    return count, events, list(runs)


def engine_with(run, tag):
    # The wrapper keeps the run it was put on with; hand it another one for these scenes.
    claude_sdk_engine.ClaudeSDK._waits_for_install = False
    claude_sdk_engine.ClaudeSDK.query = run
    claude_install_wait.install()
    return claude_cli.claude_engine(system_prompt='x', cwd=home.name, tag=tag)


# Each surface stops its turn with cancel_all and one of these tags.
for surface, tag, stop_tag in (
    ('web chat', 'chat:abc', 'chat:abc'),
    ('Telegram', 'telegram:5', 'telegram:5'),
    ('a bot', 'telegram:bot-7:99', 'telegram:bot-7:99'),
    ('a reminder', 'reminder:r1', 'reminder:r1'),
    ('a loop', 'loop', 'loop'),
    ('Kanban', 'dispatch:t1:execute', 'dispatch:t1'),
):
    for moment, run, arrive_first in (('while it waits', counted_run, False), ('right before it starts', slow_start, True)):
        turn_engine = engine_with(run, tag)
        count, events, ran = asyncio.run(stopped_turn(lambda: turn_engine.query('send'), stop_tag, arrive_first))
        expect(f'{surface}: Stop {moment} ends the turn, nothing runs later', count == 1 and not ran and events[-1].get('stopped'), (count, events, ran))
turn_engine = engine_with(counted_run, 'chat:warm')
count, events, ran = asyncio.run(stopped_turn(lambda: claude_warm.query(turn_engine, 'send', 'warm-key'), 'chat:warm', False))
expect('... on the warm path of the web chat too', count == 1 and not ran, (count, events, ran))
expect('nothing stays behind in the list of running turns', not claude_sdk_engine._ACTIVE, claude_sdk_engine._ACTIVE)
engine = engine_with(fake_run, 'test')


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



class Broken(Other):
    def __init__(self, after_tool):
        self.after_tool = after_tool

    async def query(self, prompt):
        if self.after_tool:
            yield {'type': 'tool_call', 'name': 'send'}
        yield {'type': 'error', 'content': 'boom'}


def chain_error(after_tool):
    aux_engine._SIDELINED.clear()  # both scenes use the same made-up brain
    with claude_install_wait.may_come_back():
        return asyncio.run(collect(chain(engine, Broken(after_tool)).query('x')))[-1]['content']


expect('no brain ran: the job may come back', cli_autoinstall.is_not_yet_text(chain_error(False)))
expect('another brain had already acted: the job must not run again', not cli_autoinstall.is_not_yet_text(chain_error(True)))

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

home.cleanup()
if failures:
    print(f'\nĐỎ {len(failures)} mục: ' + ', '.join(failures))
    raise SystemExit(1)
print('\nTất cả xanh.')
