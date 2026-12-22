"""`naota up --port N` starts Naota on port N and waits for it THERE.

It used to wait on 7777 whatever the port, so any other port always ended in "no answer after 30
seconds" while Naota was in fact running. A tiny stand-in install (a real uvicorn app in a temp
folder) is started for real; HOME points at a temp folder so no real profile is touched.
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import contextlib
import io
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'cli'))
import naota_cli.__main__ as cli  # noqa: E402

FAILED = []
APP = '''
import os
async def app(scope, receive, send):
    if scope["type"] != "http":
        return
    body = os.environ.get("NAOTA_PORT", "").encode()
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": body})
'''


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


def run_up(home, *words):
    """naota up ...: (exit code, stderr text, commands started, addresses asked for /health)."""
    started, asked, screen = [], [], io.StringIO()
    real_popen, real_ask = subprocess.Popen, cli.cmd._answers_health

    def popen(command, **kwargs):
        child = real_popen(command, **kwargs)
        started.append((command, child))
        return child

    def ask(url):
        asked.append(url)
        return real_ask(url)

    config_path = Path(home) / 'config.json'
    with (
        patch.object(cli.cmd.config, 'CONFIG_PATH', config_path),
        patch.object(cli.cmd.subprocess, 'Popen', popen),
        patch.object(cli.cmd.shutil, 'which', lambda _name: None),
        patch.object(cli.cmd, '_answers_health', ask),
        patch.object(cli.cmd, 'START_CHECKS', 40),
        contextlib.redirect_stderr(screen),
    ):
        code = cli.main(['up', *words])
        saved = cli.cmd.config.active_profile().get('url')
    return code, screen.getvalue(), started, asked, saved


for name in ('NAOTA_URL', 'NAOTA_TOKEN', 'NAOTA_PROFILE', 'NAOTA_PORT'):
    os.environ.pop(name, None)

with tempfile.TemporaryDirectory(prefix='naota-up-', ignore_cleanup_errors=True) as folder:
    root = Path(folder)
    (root / 'install' / 'server').mkdir(parents=True)
    (root / 'install' / 'server' / 'main.py').write_text(APP, encoding='utf-8')
    with patch.dict(os.environ, {'NAOTA_HOME': str(root / 'install')}):
        for label, words in (
            ('--port', lambda port: ['--port', str(port)]),
            ('--url with a port', lambda port: ['--url', f'http://127.0.0.1:{port}']),
        ):
            port = free_port()
            home = root / label.strip('-').split()[0]
            code, screen, started, asked, saved = run_up(home, *words(port))
            try:
                here = f'http://127.0.0.1:{port}'
                check(f'{label}: reports success', code == 0, screen)
                check(f'{label}: only asks the chosen port', set(asked) == {here}, set(asked))
                check(f'{label}: the saved profile points there', saved == here, saved)
                told = ''
                if code == 0:
                    told = cli.cmd.httpx.get(here + '/health', timeout=5).text
                check(f'{label}: the server is told its own port', told == str(port), told)
            finally:
                for _command, child in started:
                    child.kill()
                    child.wait()

        # The libraries live in the install's own .venv: a system Python would not find uvicorn.
        inside = 'Scripts/python.exe' if os.name == 'nt' else 'bin/python'
        venv = root / 'install' / '.venv' / inside
        venv.parent.mkdir(parents=True)
        venv.write_bytes(b'')
        launched = []
        with (
            patch.object(cli.cmd.subprocess, 'Popen', lambda command, **_kw: launched.append(command)),
            patch.object(cli.cmd, '_answers_health', lambda url: bool(launched)),
            patch.object(cli.cmd.config, 'CONFIG_PATH', root / 'venv' / 'config.json'),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            code = cli.main(['up'])
        check("the install's own Python is used", code == 0 and launched[0][0] == str(venv), launched)
        check('the default port is still 7777', launched and launched[0][-1] == '7777', launched)

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: naota up waits on the port it was given')
