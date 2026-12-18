"""An owner chat on the Claude Code engine gets the Claude in Chrome tools.

Print mode (what the Agent SDK runs) ignores Claude Code's own "Enabled by
default" setting for Chrome and only adds the browser tools with `--chrome`.
Naota passes the flag for owner chat turns when that setting is on and the CLI
knows the flag; customer bots and gated background runs never get it.

    python tests/run.py claude_chrome
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-chrome-'))
import claude_cli  # noqa: E402
import main as srv  # noqa: E402

fails = []


def check(name, cond, extra='') -> None:
    print(
        ('ok   ' if cond else 'FAIL ')
        + name
        + (('  [' + str(extra) + ']') if extra and not cond else '')
    )
    if not cond:
        fails.append(name)


cfg = tempfile.mkdtemp(prefix='naota-claude-cfg-')
os.environ['CLAUDE_CONFIG_DIR'] = cfg
has_flag = {'v': True}
claude_cli.co_co = lambda co: has_flag['v'] if co == '--chrome' else False


def write_cfg(obj) -> None:
    with open(os.path.join(cfg, '.claude.json'), 'w', encoding='utf-8') as full_eng:
        full_eng.write(obj if isinstance(obj, str) else json.dumps(obj))


try:
    import claude_chrome
except ImportError:
    claude_chrome = None
default_on = getattr(claude_chrome, 'default_on', None)
check('claude_chrome.default_on exists', callable(default_on))
if callable(default_on):
    check('no .claude.json: off', default_on() is False)
    write_cfg({'claudeInChromeDefaultEnabled': True})
    check('Enabled by default on + CLI knows --chrome: on', default_on() is True)
    has_flag['v'] = False
    check(
        'an old CLI without --chrome: off, so the turn never dies on an unknown option',
        default_on() is False,
    )
    has_flag['v'] = True
    write_cfg({'claudeInChromeDefaultEnabled': False})
    check('Enabled by default off: off', default_on() is False)
    write_cfg('{broken')
    check('unreadable .claude.json: off', default_on() is False)
    write_cfg([1])
    check('.claude.json that is not an object: off', default_on() is False)

write_cfg({'claudeInChromeDefaultEnabled': True})


class _Cli:
    chrome = False


cli_chrome = getattr(srv, '_cli_chrome', None)
check('main._cli_chrome exists', callable(cli_chrome))
if callable(cli_chrome):
    cli = _Cli()
    cli_chrome(cli)
    check('owner chat turn: chrome on', cli.chrome is True)
    cli_chrome(cli, owner=False)
    check(
        'customer bot turn on the same engine object: chrome switched back off', cli.chrome is False
    )

# Every engine Naota builds (claude_cli.claude_engine) puts --chrome next to
# the system prompt file, never on a gated run. claude_sdk_engine.py itself
# stays byte for byte the qualified source: the flag is added from outside.
owner_eng = claude_cli.claude_engine(system_prompt='hello', tag='chat')
owner_eng.chrome = True
extra = getattr(owner_eng._options(), 'extra_args', None) or {}
check(
    'owner chat options carry --chrome',
    'chrome' in extra and extra['chrome'] is None,
    extra,
)
check('--chrome keeps the system prompt file', 'append-system-prompt-file' in extra, extra)
owner_eng._cleanup_tmp()
plain = claude_cli.claude_engine(tag='loop:x')
check(
    'a run nobody marked never passes --chrome',
    'chrome' not in (getattr(plain._options(), 'extra_args', None) or {}),
)
gated_eng = claude_cli.claude_engine(tag='loop:x', allowed_tools=['Read'])
gated_eng.chrome = True
check(
    'a gated run never passes --chrome',
    'chrome' not in (getattr(gated_eng._options(), 'extra_args', None) or {}),
)
for mode in ('suggest', 'auto'):
    mode_eng = claude_cli.claude_engine(tag='chat')
    mode_eng.chrome = True
    mode_eng.naota_mode = mode
    check(
        f'a {mode} turn never passes --chrome (browser tools are not hub tools)',
        'chrome' not in (getattr(mode_eng._options(), 'extra_args', None) or {}),
    )
    mode_eng._cleanup_tmp()
full_eng = claude_cli.claude_engine(tag='chat')
full_eng.chrome = True
full_eng.naota_mode = 'full'
check(
    'a full-access turn passes --chrome',
    'chrome' in (getattr(full_eng._options(), 'extra_args', None) or {}),
)
full_eng._cleanup_tmp()
trial_eng = claude_cli.claude_engine(tag='chat')
trial_eng.chrome = True
trial_eng.trial_profile = type(
    'P', (), {'options': staticmethod(lambda eng: type('O', (), {'extra_args': {}})())}
)()
check(
    'a qualification trial keeps its exact options',
    'chrome' not in (trial_eng._options().extra_args or {}),
)

# Both owner chat paths set it every turn; the channel path only for the owner, never for a customer bot.
src = (ROOT / 'server' / 'main.py').read_text(encoding='utf-8')
check(
    'dashboard chat turn calls _cli_chrome',
    '_cli_fast(cli)\n                _cli_chrome(cli)\n' in src,
)
check(
    'channel turn calls _cli_chrome only for the owner',
    '_cli_chrome(cli, owner=not bot)' in src,
)

print(f"\n{'ALL OK' if not fails else str(len(fails)) + ' FAIL'}")
sys.exit(1 if fails else 0)
