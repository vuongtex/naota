"""Signing in to Claude in the browser, with no code to paste, finishes the
Models card on its own.

    python tests/run.py claude_login_browser      (no network: a fake `claude` stands in for the CLI)

Why this file exists: on a machine with a browser, `claude auth login` opens the
sign-in page itself and gets the answer back over localhost. The page then only
says "You're all set up for Claude Code" and shows NO code. The CLI saves the
login and exits, but the card kept waiting for a code and asked
`/claude/status`, whose 90 s cache still said "signed out", so the owner had to
reload the page (seen on Windows). The card now asks `/claude/login-poll`, which
reads the sign-in process itself."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import stat
import sys
import tempfile
import time
from pathlib import Path

import claude_cli  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


if os.name == 'nt':
    print('skip: the fake CLI is a POSIX script')
    raise SystemExit(0)

_scratch = Path(tempfile.mkdtemp(prefix='naota-claude-browser-'))
_condition = _scratch / 'state'
_GO_val = _scratch / 'browser-done'
_stub = _scratch / 'claude'
# auth login: prints the link like the real CLI, then waits for the "browser"
# (a trigger file). FAKE_MODE=ok saves and succeeds, FAKE_MODE=fail exits 1
# without saving. auth status: signed in when the state file exists.
_stub.write_text(
    f"""#!{sys.executable}
import json, os, sys, time
state, go = {str(_condition)!r}, {str(_GO_val)!r}
if sys.argv[1:3] == ["auth", "status"]:
    print(json.dumps({{"loggedIn": os.path.exists(state), "email": "a@b.c", "subscriptionType": "max"}}))
    sys.exit(0)
if sys.argv[1:3] == ["auth", "login"]:
    print("Opening browser to sign in\\u2026", flush=True)
    print("If the browser didn't open, visit: https://claude.com/cai/oauth/authorize?code=true&state=s", flush=True)
    sys.stdout.write("Paste code here if prompted > "); sys.stdout.flush()
    while not os.path.exists(go):
        time.sleep(0.05)
    if os.environ.get("FAKE_MODE") == "fail":
        sys.stderr.write("OAuth error: access denied\\n"); sys.stderr.flush(); sys.exit(1)
    open(state, "w").close()
    print("Login successful.", flush=True); sys.exit(0)
sys.exit(2)
""",
    encoding='utf-8',
)
_stub.chmod(_stub.stat().st_mode | stat.S_IEXEC)
claude_cli.find_claude_cli = lambda: str(_stub)


def await_for_poll(predicate, secs_val=10.0):
    finish = time.time() + secs_val
    entry = claude_cli.auth_login_ui_poll()
    while not predicate(entry) and time.time() < finish:
        time.sleep(0.1)
        entry = claude_cli.auth_login_ui_poll()
    return entry


# == 1. Signed in in the browser: the poll says connected, and the status cache no longer says signed out ==
_condition.unlink(missing_ok=True)
_GO_val.unlink(missing_ok=True)
claude_cli.auth_quen_cache()
verify('before: status says signed out', claude_cli.auth_status().get('connected') is False)
entry = claude_cli.auth_login_ui_start({'FAKE_MODE': 'ok'})
verify(
    'the sign-in link comes back',
    entry.get('ok') and entry.get('url', '').startswith('https://claude.com/'),
)
entry = claude_cli.auth_login_ui_poll()
verify(
    'while the browser has not answered: waiting',
    entry.get('waiting') is True and not entry.get('connected'),
)
_GO_val.touch()
entry = await_for_poll(lambda x: x.get('connected') or x.get('ended'))
verify('browser finished: poll says connected', entry.get('connected') is True)
verify(
    'the cached status now says signed in (no reload needed)',
    claude_cli.auth_status().get('connected') is True,
)
verify(
    'asking again keeps saying connected', claude_cli.auth_login_ui_poll().get('connected') is True
)

# == 2. The CLI exits without signing in: the poll says it ended, with the reason ==
_condition.unlink(missing_ok=True)
_GO_val.unlink(missing_ok=True)
claude_cli.auth_quen_cache()
claude_cli.auth_login_ui_start({'FAKE_MODE': 'fail'})
_GO_val.touch()
entry = await_for_poll(lambda x: x.get('connected') or x.get('ended'))
verify('failed sign-in: poll says ended', entry.get('ended') is True and not entry.get('connected'))
verify(
    "failed sign-in: the CLI's reason is passed on", 'access denied' in (entry.get('error') or '')
)
verify('the error has no em dash', '\u2014' not in (entry.get('error') or ''))

# == 3. No sign-in started: nothing to wait for ==
claude_cli._LOGIN['proc'] = None
entry = claude_cli.auth_login_ui_poll()
verify(
    'no sign-in: not waiting, not connected',
    not entry.get('waiting') and not entry.get('connected'),
)

# == 4. The card asks the sign-in process, not the cached status, and asks again when the user comes back ==
js = (Path(ROOT) / 'dashboard' / 'console.js').read_text(encoding='utf-8')
# The card's one way in is a long-lived token (`claude setup-token`); a
# browser on the same machine finishes it without a code too, so it keeps the
# same rule: ask the command itself, and again on coming back. The same card
# also runs `claude auth login` (claude.ai connectors next to the token); both
# flows' addresses sit in CLAUDE_FLOWS right above the function, so the table
# counts as part of it.
idx = js.index('const CLAUDE_FLOWS')
content = js[idx : js.index('\n  }\n', js.index('async function startClaudeToken', idx))]
verify('the card polls the command itself (/claude/token/poll)', '/claude/token/poll' in content)
verify(
    'the connectors sign-in polls its own command too (/claude/login-poll)',
    '"/claude/login-poll"' in content,
)
verify('the card does not poll the cached /claude/status', '"/claude/status"' not in content)
verify(
    'the card asks again when the tab gets focus',
    '"focus"' in content and 'visibilitychange' in content,
)
main = (Path(SERVER) / 'main.py').read_text(encoding='utf-8')
verify('the server has /claude/login-poll', '@app.get("/claude/login-poll")' in main)

if _breaks:
    print(f'\n{len(_breaks)} FAIL')
    raise SystemExit(1)
print('\nall ok')
