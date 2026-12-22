"""Grok Build tells the hub whose turn is calling, and one process can never speak for another.

    python tests/run.py grok_turn_identity      (offline)

Every `grok` in a brain reads the same <brain>/.grok/config.toml, so a turn's key must not be written
there: a customer bot running next to the owner would pick it up. The file only names a variable, and
each process gets the key of its own turn in its own environment.
"""

from _paths import SERVER  # noqa: F401
import asyncio, os, tempfile, tomllib  # noqa: E401
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-grok-turn-'))
os.environ['NAOTA_TURN'] = 'left-over-from-the-server'

import grok_cli, turn_context  # noqa: E401,E402

failed = []


def check(label, passed, seen=''):
    print(f'ok   {label}' if passed else f'FAIL {label}  {seen!r}')
    if not passed:
        failed.append(label)


brain = Path(tempfile.mkdtemp(prefix='naota-grok-brain-'))
started = []


class FakeProcess:
    """Stands in for `grok`: remembers its environment and answers one line."""

    pid, returncode = 4242, 0

    def __init__(self, argv, env=None, **_rest):
        started.append(env)
        # What Grok does while reading its config: ${VAR:-} becomes the value in ITS environment.
        written = (brain / '.grok' / 'config.toml').read_text(encoding='utf-8')
        header = tomllib.loads(written)['mcp_servers']['naota']['headers'][turn_context.HEADER]
        sent = header.replace('${NAOTA_TURN:-}', env.get('NAOTA_TURN', ''))
        calls.append(turn_context.resolve_key(sent))
        self.stdout = iter(['{"type":"text","data":"xin chao"}\n', '{"type":"end"}\n'])
        self.stderr = iter(())

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


calls = []


class Lines:
    def __init__(self, rows):
        self.rows = list(rows)

    def readline(self):
        return self.rows.pop(0) if self.rows else ''

    def __iter__(self):
        while self.rows:
            yield self.rows.pop(0)

    def read(self):
        return ''.join(self)

    def close(self):
        pass


real_init = FakeProcess.__init__


def with_streams(self, *args, **named):
    real_init(self, *args, **named)
    self.stdout, self.stderr = Lines(self.stdout), Lines(self.stderr)


FakeProcess.__init__ = with_streams
grok_cli.subprocess.Popen = FakeProcess
grok_cli._help_text = lambda: '--output-format --prompt-file --model'
grok_cli.find_grok_cli = lambda: 'grok'
grok_cli.ghi_mcp_settings(brain, grok_cli.hub_entry('http://127.0.0.1:7777/mcp', {'X-Naota-Mode': 'full'}))


async def run_turn(turn):
    bound = turn_context.bind(turn)
    try:
        engine = grok_cli.GrokCLI(cwd=str(brain), tag='t')
        return [event async for event in engine.query('hi')]
    finally:
        turn_context.reset(bound)


async def side_by_side():
    owner = turn_context.make('dashboard', chat_id='c1', la_chu=True)
    customer = turn_context.make('zalo', sender_id='khach-7', chat_id='k1', la_chu=False)
    await asyncio.gather(run_turn(owner), run_turn(customer))


asyncio.run(side_by_side())
who = sorted((bool(turn and turn.get('la_chu')), (turn or {}).get('chat_id') or '') for turn in calls)
check('the owner and a customer bot in one brain are each themselves', who == [(False, 'k1'), (True, 'c1')], who)
keys = [env['NAOTA_TURN'] for env in started]
check('each process has a key of its own', len(set(keys)) == 2 and all(keys), len(keys))
check('a key is dead once its turn is over', [turn_context.resolve_key(key) for key in keys] == [None, None])
text = (brain / '.grok' / 'config.toml').read_text(encoding='utf-8')
check('no key is ever in the shared file', not any(key in text for key in keys) and 'NAOTA_TURN' in text)

calls.clear(), started.clear()
asyncio.run(run_turn(None))
check(
    'outside a turn nobody is named, whatever the server itself had in its environment',
    calls == [None] and started[0]['NAOTA_TURN'] == '',
    (calls, started[0].get('NAOTA_TURN')),
)
check('an entry without headers stays bare', grok_cli.hub_entry('http://x') == {'url': 'http://x'})

# A text-only turn answers a customer: no name to call with, and no hub to call.
def config_in(folder):
    return (Path(folder) / '.grok' / 'config.toml').exists()


class TextOnlyProcess(FakeProcess):
    def __init__(self, argv, env=None, cwd=None, **_rest):
        started.append({**env, 'cwd has hub': config_in(cwd)})
        self.stdout = Lines(['{"type":"text","data":"xin chao"}\n', '{"type":"end"}\n'])
        self.stderr = Lines(())


async def customer_turn():
    bound = turn_context.bind(turn_context.make('zalo', chat_id='k1', la_chu=False))
    try:
        engine = grok_cli.GrokCLI(cwd=str(brain), tag='bot')
        engine.text_only = True
        return [event async for event in engine.query('hi')]
    finally:
        turn_context.reset(bound)


started.clear()
grok_cli.subprocess.Popen = TextOnlyProcess
grok_cli._help_text = lambda: '--output-format --prompt-file --model --deny'
grok_cli._HELP_CACHE.update(path=None, text='', ts=0.0)
answer = asyncio.run(customer_turn())
check('a customer turn still answers', any(e.get('type') == 'final' for e in answer), answer)
check(
    '... without a key and without the hub',
    started and all(env['NAOTA_TURN'] == '' and not env['cwd has hub'] for env in started),
    [(env['NAOTA_TURN'], env['cwd has hub']) for env in started],
)

if failed:
    raise SystemExit(f'\n{len(failed)} failed')
print('\nAll passed.')
