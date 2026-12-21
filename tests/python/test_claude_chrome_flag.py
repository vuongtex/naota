"""Claude in Chrome tools reach owner chats that run on the Claude Code engine.

The Agent SDK drives Claude Code in print mode, and in that mode the CLI skips
its own "Enabled by default" Chrome setting: the browser tools only appear when
`--chrome` is on the command line. Naota adds the flag for owner chat turns when
that setting is on and the installed CLI understands it. Customer bots and gated
background runs must never receive it.

    python tests/run.py claude_chrome
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import importlib
import json
import os
import sys
import tempfile
import types

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-chrome-'))
import claude_cli  # noqa: E402
import main as srv  # noqa: E402

failures = []


def check(name, cond, extra='') -> None:
    detail = f'  [{extra}]' if extra and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + detail)
    if not cond:
        failures.append(name)


def optional_module(name):
    """Import a module, or give None when this build does not ship it."""
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


# The CLI capability probe is faked so the test controls whether --chrome is known.
fake_cli = {'knows_chrome': True}
claude_cli.co_co = lambda flag: fake_cli['knows_chrome'] if flag == '--chrome' else False

config_dir = tempfile.mkdtemp(prefix='naota-claude-cfg-')
os.environ['CLAUDE_CONFIG_DIR'] = config_dir
claude_json_path = os.path.join(config_dir, '.claude.json')


def save_claude_json(payload) -> None:
    """Write the CLI settings file; a plain string goes in verbatim (for broken JSON)."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    with open(claude_json_path, 'w', encoding='utf-8') as out:
        out.write(text)


def cli_extras(engine):
    return getattr(engine._options(), 'extra_args', None) or {}


def chat_engine(mode=None):
    """A chat engine marked for Chrome, optionally pinned to a permission mode."""
    engine = claude_cli.claude_engine(tag='chat')
    engine.chrome = True
    if mode is not None:
        engine.naota_mode = mode
    return engine


# Part 1: how Naota reads the "Enabled by default" switch from Claude Code.
default_on = getattr(optional_module('claude_chrome'), 'default_on', None)
check('claude_chrome.default_on exists', callable(default_on))
if callable(default_on):
    check('no .claude.json: off', default_on() is False)
    save_claude_json({'claudeInChromeDefaultEnabled': True})
    check('Enabled by default on + CLI knows --chrome: on', default_on() is True)
    fake_cli['knows_chrome'] = False
    check(
        'an old CLI without --chrome: off, so the turn never dies on an unknown option',
        default_on() is False,
    )
    fake_cli['knows_chrome'] = True
    off_cases = [
        ({'claudeInChromeDefaultEnabled': False}, 'Enabled by default off: off'),
        ('{broken', 'unreadable .claude.json: off'),
        ([1], '.claude.json that is not an object: off'),
    ]
    for payload, label in off_cases:
        save_claude_json(payload)
        check(label, default_on() is False)

save_claude_json({'claudeInChromeDefaultEnabled': True})

# Part 2: the per-turn switch flips on for the owner and back off for a bot.
toggle = getattr(srv, '_cli_chrome', None)
check('main._cli_chrome exists', callable(toggle))
if callable(toggle):
    shared_engine = types.SimpleNamespace(chrome=False)
    toggle(shared_engine)
    check('owner chat turn: chrome on', shared_engine.chrome is True)
    toggle(shared_engine, owner=False)
    check(
        'customer bot turn on the same engine object: chrome switched back off',
        shared_engine.chrome is False,
    )

# Part 3: claude_cli.claude_engine attaches --chrome next to the system prompt
# file, from outside claude_sdk_engine.py (that file must match the qualified
# source byte for byte), and leaves it off for gated runs.
owner = claude_cli.claude_engine(system_prompt='hello', tag='chat')
owner.chrome = True
owner_extras = cli_extras(owner)
check(
    'owner chat options carry --chrome',
    'chrome' in owner_extras and owner_extras['chrome'] is None,
    owner_extras,
)
check(
    '--chrome keeps the system prompt file',
    'append-system-prompt-file' in owner_extras,
    owner_extras,
)
owner._cleanup_tmp()

check(
    'a run nobody marked never passes --chrome',
    'chrome' not in cli_extras(claude_cli.claude_engine(tag='loop:x')),
)
gated = claude_cli.claude_engine(tag='loop:x', allowed_tools=['Read'])
gated.chrome = True
check('a gated run never passes --chrome', 'chrome' not in cli_extras(gated))

# Browser tools are not hub tools, so the lighter modes cannot be trusted with them.
for mode in ('suggest', 'auto'):
    restricted = chat_engine(mode)
    check(
        f'a {mode} turn never passes --chrome (browser tools are not hub tools)',
        'chrome' not in cli_extras(restricted),
    )
    restricted._cleanup_tmp()
unrestricted = chat_engine('full')
check('a full-access turn passes --chrome', 'chrome' in cli_extras(unrestricted))
unrestricted._cleanup_tmp()

# A qualification trial brings its own options object with empty extras.
trial = chat_engine()
trial.trial_profile = types.SimpleNamespace(
    options=lambda engine: types.SimpleNamespace(extra_args={})
)
check(
    'a qualification trial keeps its exact options',
    'chrome' not in (trial._options().extra_args or {}),
)

# Part 4: both owner chat paths call the switch each turn; the channel path
# passes owner=False for customer bots.
main_source = (ROOT / 'server' / 'main.py').read_text(encoding='utf-8')
check(
    'dashboard chat turn calls _cli_chrome',
    '_cli_fast(cli)\n    _cli_chrome(cli)\n' in main_source,
)
check(
    'channel turn calls _cli_chrome only for the owner',
    '_cli_chrome(cli, owner=not turn.bot)' in main_source,
)

summary = 'ALL OK' if not failures else f'{len(failures)} FAIL'
print('\n' + summary)
sys.exit(1 if failures else 0)
