"""An owner chat on the Claude Code engine gets the Claude in Chrome tools.

Print mode (what the Agent SDK runs) ignores Claude Code's own "Enabled by
default" setting for Chrome and only adds the browser tools with `--chrome`.
Naota passes the flag for owner chat turns when that setting is on and the CLI
knows the flag; customer bots and gated background runs never get it.

    python tests/run.py claude_chrome"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-chrome-'))
import claude_cli  # noqa: E402
import main as srv  # noqa: E402

breaks = []


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (('  [' + str(additional) + ']') if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


conf = tempfile.mkdtemp(prefix='naota-claude-cfg-')
os.environ['CLAUDE_CONFIG_DIR'] = conf
has_toggle = {'v': True}
claude_cli.co_co = lambda co: has_toggle['v'] if co == '--chrome' else False


def write_conf(obj_val) -> None:
    with open(os.path.join(conf, '.claude.json'), 'w', encoding='utf-8') as handle:
        handle.write(obj_val if isinstance(obj_val, str) else json.dumps(obj_val))


try:
    import claude_chrome
except ImportError:
    claude_chrome = None
on_val = getattr(claude_chrome, 'default_on', None)
verify('claude_chrome.default_on exists', callable(on_val))
if callable(on_val):
    verify('no .claude.json: off', on_val() is False)
    write_conf({'claudeInChromeDefaultEnabled': True})
    verify('Enabled by default on + CLI knows --chrome: on', on_val() is True)
    has_toggle['v'] = False
    verify(
        'an old CLI without --chrome: off, so the turn never dies on an unknown option',
        on_val() is False,
    )
    has_toggle['v'] = True
    write_conf({'claudeInChromeDefaultEnabled': False})
    verify('Enabled by default off: off', on_val() is False)
    write_conf('{broken')
    verify('unreadable .claude.json: off', on_val() is False)
    write_conf([1])
    verify('.claude.json that is not an object: off', on_val() is False)

write_conf({'claudeInChromeDefaultEnabled': True})


class _Cli:
    chrome = False


cli_chrome_val = getattr(srv, '_cli_chrome', None)
verify('main._cli_chrome exists', callable(cli_chrome_val))
if callable(cli_chrome_val):
    ch = _Cli()
    cli_chrome_val(ch)
    verify('owner chat turn: chrome on', ch.chrome is True)
    cli_chrome_val(ch, owner=False)
    verify(
        'customer bot turn on the same engine object: chrome switched back off', ch.chrome is False
    )

# Every engine Naota builds (claude_cli.claude_engine) puts --chrome next to
# the system prompt file, never on a gated run. claude_sdk_engine.py itself
# stays byte for byte the qualified source: the flag is added from outside.
exc = claude_cli.claude_engine(system_prompt='hello', tag='chat')
exc.chrome = True
additional = getattr(exc._options(), 'extra_args', None) or {}
verify(
    'owner chat options carry --chrome',
    'chrome' in additional and additional['chrome'] is None,
    additional,
)
verify(
    '--chrome keeps the system prompt file', 'append-system-prompt-file' in additional, additional
)
exc._cleanup_tmp()
plain = claude_cli.claude_engine(tag='loop:x')
verify(
    'a run nobody marked never passes --chrome',
    'chrome' not in (getattr(plain._options(), 'extra_args', None) or {}),
)
gen_item = claude_cli.claude_engine(tag='loop:x', allowed_tools=['Read'])
gen_item.chrome = True
verify(
    'a gated run never passes --chrome',
    'chrome' not in (getattr(gen_item._options(), 'extra_args', None) or {}),
)
for variant in ('suggest', 'auto'):
    mat = claude_cli.claude_engine(tag='chat')
    mat.chrome = True
    mat.naota_mode = variant
    verify(
        f'a {variant} turn never passes --chrome (browser tools are not hub tools)',
        'chrome' not in (getattr(mat._options(), 'extra_args', None) or {}),
    )
    mat._cleanup_tmp()
handle = claude_cli.claude_engine(tag='chat')
handle.chrome = True
handle.naota_mode = 'full'
verify(
    'a full-access turn passes --chrome',
    'chrome' in (getattr(handle._options(), 'extra_args', None) or {}),
)
handle._cleanup_tmp()
tmv = claude_cli.claude_engine(tag='chat')
tmv.chrome = True
tmv.trial_profile = type(
    'P', (), {'options': staticmethod(lambda eng: type('O', (), {'extra_args': {}})())}
)()
verify(
    'a qualification trial keeps its exact options',
    'chrome' not in (tmv._options().extra_args or {}),
)

# Both owner chat paths set it every turn; the channel path only for the owner, never for a customer bot.
code_text = (ROOT / 'server' / 'main.py').read_text(encoding='utf-8')
verify(
    'dashboard chat turn calls _cli_chrome',
    '_cli_fast(cli)\n                _cli_chrome(cli)\n' in code_text,
)
verify(
    'channel turn calls _cli_chrome only for the owner',
    '_cli_chrome(cli, owner=not bot)' in code_text,
)

print(f"\n{'ALL OK' if not breaks else str(len(breaks)) + ' FAIL'}")
raise SystemExit(1 if breaks else 0)
