"""The container's Claude Code install, driven by the REAL npm against a small local registry.

Run: python tests/run.py docker_claude_npm   (Linux with node, npm and flock; no Internet)

A fake `npm` that writes one file cannot show what matters here: the package is a shell whose
program is an optional dependency, npm exits 0 when that part is missing, and npm moves the old
version away before it downloads the new one. The registry below serves packages of that same shape
and can lose the program, stall in the middle of it, or go away.

A "container" is a new HOME on the same volume, which is what an image update is.
"""

from _paths import ROOT  # noqa: E402,F401
import base64
import contextlib
import hashlib
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

failures = []


def expect(name, cond, detail=''):
    note = '' if cond else f'  [{detail!r}]'
    print(f"{'ok  ' if cond else 'FAIL'} {name}{note}", flush=True)
    if not cond:
        failures.append(name)


if os.name == 'nt' or not all(map(shutil.which, ('node', 'npm', 'flock', 'timeout'))):
    if os.name != 'nt' and os.environ.get('CI'):
        print('FAIL this test needs node, npm and flock on CI')
        raise SystemExit(1)
    print('ok   (skipped: needs Linux with node, npm and flock)')
    raise SystemExit(0)

SHELL, PROGRAM = '@anthropic-ai/claude-code', '@anthropic-ai/claude-code-linux-x64'
OLD, NEW, NEWER = '2.1.400', '2.1.401', '2.1.402'
# Like the published install.cjs: puts the program in place of the stub, and only warns without it.
INSTALL_JS = """const fs=require('fs'),path=require('path');let d;
try{d=path.dirname(require.resolve('%s/package.json'))}catch(e){console.error('native binary missing');process.exit(0)}
const dest=path.join(__dirname,'bin/claude.exe');fs.rmSync(dest,{force:true});
fs.copyFileSync(path.join(d,'claude'),dest);fs.chmodSync(dest,0o755);""" % PROGRAM


def tarball(files):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w:gz') as archive:
        for name, text, mode in files:
            entry = tarfile.TarInfo('package/' + name)
            entry.size, entry.mode = len(text.encode()), mode
            archive.addfile(entry, io.BytesIO(text.encode()))
    return raw.getvalue()


PACKAGES = {}
for version in (OLD, NEW, NEWER):
    meta = {'name': PROGRAM, 'version': version}
    program = f'#!/bin/sh\necho "{version} (Claude Code)"\n'
    PACKAGES[PROGRAM, version] = meta, tarball(
        [('package.json', json.dumps(meta), 0o644), ('claude', program, 0o755)]
    )
    meta = {
        'name': SHELL,
        'version': version,
        'bin': {'claude': 'bin/claude.exe'},
        'optionalDependencies': {PROGRAM: version},
        'scripts': {'postinstall': 'node install.cjs'},
    }
    stub = '#!/bin/sh\necho "Error: claude native binary not installed." >&2\nexit 126\n'
    PACKAGES[SHELL, version] = meta, tarball(
        [
            ('package.json', json.dumps(meta), 0o644),
            ('install.cjs', INSTALL_JS, 0o644),
            ('bin/claude.exe', stub, 0o755),
        ]
    )


class Registry(http.server.BaseHTTPRequestHandler):
    mode = 'ok'  # ok | lost (the program 404s) | slow (it stalls) | off
    downloads = []
    latest = NEW

    def log_message(self, *args):
        pass

    def reply(self, body, kind='application/octet-stream'):
        self.send_response(200)
        self.send_header('content-type', kind)
        self.send_header('content-length', str(len(body)))
        self.end_headers()
        return self.wfile.write(body)

    def do_GET(self):
        path = self.path.replace('%2f', '/').replace('%2F', '/')[1:]
        if Registry.mode == 'off':
            self.connection.close()
            return
        if path.endswith('.tgz'):
            name, version = path[:-4].split('/-/')
            body = PACKAGES[name, version][1]
            if name == PROGRAM:
                Registry.downloads.append(version)
                if Registry.mode == 'lost':
                    self.send_error(404)
                    return
                if Registry.mode == 'slow':
                    with contextlib.suppress(OSError):
                        self.send_response(200)
                        self.send_header('content-length', str(len(body)))
                        self.end_headers()
                        self.wfile.write(body[:40])
                        self.wfile.flush()
                        while Registry.mode == 'slow':
                            time.sleep(0.2)
                        self.wfile.write(body[40:])
                    return
            self.reply(body)
            return
        versions = {}
        for (name, version), (meta, body) in PACKAGES.items():
            if name == path:
                digest = base64.b64encode(hashlib.sha512(body).digest()).decode()
                url = f'http://127.0.0.1:{PORT}/{name}/-/{version}.tgz'
                dist = {'tarball': url, 'integrity': 'sha512-' + digest}
                versions[version] = {**meta, 'dist': dist, 'hasInstallScript': 'scripts' in meta}
        if not versions:
            self.send_error(404)
            return
        listing = {'name': path, 'dist-tags': {'latest': Registry.latest}, 'versions': versions}
        self.reply(json.dumps(listing).encode(), 'application/json')


server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Registry)
PORT = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
NODE_BIN = str(Path(shutil.which('npm')).parent)


class Container:
    """One container on `volume`: runs docker/entrypoint.sh around a server that just sleeps."""

    count = 0

    def __init__(self, workdir, pin, volume=None, retries='', **extra):
        Container.count += 1
        self.root = Path(workdir) / f'c{Container.count}'
        self.home = self.root / 'home'
        self.home.mkdir(parents=True)
        self.volume = volume or Path(workdir) / 'data' / 'home'
        tools = self.root / 'tools'
        tools.mkdir()
        (tools / 'curl').write_text('#!/bin/sh\nexit 6\n')  # agy and grok are not under test
        (tools / 'curl').chmod(0o755)
        self.env = {
            'HOME': str(self.home),
            'NAOTA_HOME_PERSIST': str(self.volume),
            # The order of the image's own PATH.
            'PATH': os.pathsep.join(
                (
                    str(tools),
                    f'{self.home}/.naota-claude/current/bin',
                    f'{self.home}/.local/bin',
                    NODE_BIN,
                    '/usr/bin',
                    '/bin',
                )
            ),
            'npm_config_registry': f'http://127.0.0.1:{PORT}',
            'npm_config_fetch_retries': '0',
            'NAOTA_CLAUDE_CLI_VERSION': pin,
            'NAOTA_CLAUDE_RETRY_DELAYS': retries,
            **extra,
        }
        entry = str(ROOT / 'docker' / 'entrypoint.sh')
        self.process = subprocess.Popen(
            ['sh', entry, 'sh', '-c', 'echo UP; exec sleep 600'],
            env=self.env,
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            start_new_session=True,
        )
        assert self.process.stdout.readline() == 'UP\n'

    def state(self):
        for folder in (self.volume / '.cli-auto-install', self.home / '.naota-cli-state'):
            with contextlib.suppress(OSError, IndexError):
                return (folder / 'claude').read_text().split()[0]
        return ''

    def settled(self, timeout=60):
        """The state once the install is over."""
        give_up = time.monotonic() + timeout
        while self.state() in ('', 'installing') and time.monotonic() < give_up:
            time.sleep(0.1)
        return self.state()

    def says(self):
        """What `claude --version` answers on this container's PATH; '' when it does not run."""
        done = subprocess.run(
            ['sh', '-c', 'claude --version'], env=self.env, capture_output=True, text=True
        )
        return done.stdout.split(' ')[0].strip() if done.returncode == 0 else ''

    def kill(self):
        """The container dies at once, install and all."""
        # By session, not by process group: `timeout` puts npm in a group of its own.
        subprocess.run(['pkill', '-KILL', '-s', str(self.process.pid)], check=False)
        self.process.wait()
        self.process.stdout.close()


@contextlib.contextmanager
def scene():
    Registry.mode = 'ok'
    Registry.downloads.clear()
    boxes = []
    with TemporaryDirectory() as workdir:

        def start(pin, **options):
            boxes.append(Container(workdir, pin, **options))
            return boxes[-1]

        try:
            yield Path(workdir), start
        finally:
            Registry.mode = 'ok'
            for box in boxes:
                box.kill()


def wait_for(question, timeout=30):
    give_up = time.monotonic() + timeout
    while not question() and time.monotonic() < give_up:
        time.sleep(0.1)
    return bool(question())


def versions_kept(volume):
    folder = volume / '.naota-claude' / 'versions'
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


# ---- The program does not arrive ----
with scene() as (work, start):
    Registry.mode = 'lost'
    box = start(OLD)
    expect('program lost on first install: the state is not ok', box.settled() == 'failed', box.state())
    expect('... and no broken claude is left on PATH', shutil.which('claude', path=box.env['PATH']) is None)
    Registry.mode = 'ok'
    box = start(OLD)
    expect('... the next start repairs it', (box.settled(), box.says()) == ('ok', OLD), box.says())
    Registry.mode = 'lost'
    box = start(NEW)
    expect(
        'program lost during an upgrade: the old version keeps working, and the state says so',
        (box.settled(), box.says()) == ('kept', OLD),
        (box.state(), box.says()),
    )
    Registry.mode = 'ok'
    box = start(NEW)
    expect('... the next start upgrades', (box.settled(), box.says()) == ('ok', NEW), box.says())

# ---- It tries again by itself ----
with scene() as (work, start):
    Registry.mode = 'lost'
    box = start(OLD, retries='1 1 1 1 1 1')
    wait_for(lambda: Registry.downloads)
    Registry.mode = 'ok'
    expect('a lost download is tried again in the same start', (box.settled(), box.says()) == ('ok', OLD))

# ---- Slow download, then the container is killed ----
with scene() as (work, start):
    box = start(OLD)
    box.settled()
    box.kill()
    Registry.mode = 'slow'
    box = start(NEW)
    wait_for(lambda: NEW in Registry.downloads)
    answers = set()
    for _ in range(10):
        answers.add(box.says())
        time.sleep(0.2)
    expect('the old version answers during the whole download', answers == {OLD}, answers)
    expect('... while the state says installing', box.state() == 'installing', box.state())
    box.kill()
    Registry.mode = 'off'
    box = start(NEW)
    expect('killed halfway, then offline: the old version still runs', box.says() == OLD, box.says())
    expect('... and the state is honest', box.settled() == 'kept' and box.says() == OLD, box.state())
    Registry.mode = 'ok'
    box = start(NEW)
    expect('... network back: upgraded', (box.settled(), box.says()) == ('ok', NEW), box.says())

# ---- Nothing is downloaded twice, damage heals, disk stays small ----
with scene() as (work, start):
    box = start(OLD)
    box.settled()
    before = len(Registry.downloads)
    box = start(OLD)
    box.settled()
    expect('same version on the next start: nothing downloaded', len(Registry.downloads) == before)
    program = Path(os.path.realpath(box.home / '.naota-claude' / 'current' / 'bin' / 'claude'))
    program.write_text('#!/bin/sh\nexit 126\n')
    box = start(OLD)
    expect('a damaged install is noticed and repaired', (box.settled(), box.says()) == ('ok', OLD))
with scene() as (work, start):
    for pin in (OLD, NEW, NEWER):
        box = start(pin)
        box.settled()
        volume = box.volume
        if pin != NEWER:
            box.kill()
            time.sleep(0.2)
    expect('the version in use and one before it are kept', versions_kept(volume) == [NEW, NEWER], versions_kept(volume))
    leftovers = [name for name in ('.npm-cache', '.staging') if (volume / '.naota-claude' / name).exists()]
    expect('the download cache is gone once the version is proven', not leftovers, leftovers)
    shared = volume / '.npm' / '_cacache'
    expect('... and nothing went into the shared npm cache', not shared.exists())

# ---- A native install of the owner's ----
with scene() as (work, start):
    native = work / 'data' / 'home' / '.local' / 'share' / 'claude' / 'versions' / '2.1.100'
    native.parent.mkdir(parents=True)
    native.write_text('#!/bin/sh\necho "2.1.100 (Claude Code)"\n')
    native.chmod(0o755)
    link = work / 'data' / 'home' / '.local' / 'bin' / 'claude'
    link.parent.mkdir(parents=True)
    link.symlink_to(native)
    box = start(OLD)
    expect('a native Claude does not block the pinned one', (box.settled(), box.says()) == ('ok', OLD), box.says())
    expect('... and is left exactly as it was', link.is_symlink() and os.readlink(link) == str(native))

# ---- Switches ----
with scene() as (work, start):
    box = start(OLD, NAOTA_AUTO_INSTALL_CLIS='0')
    expect('refusing agy and grok does not take Claude away', (box.settled(), box.says()) == ('ok', OLD))
with scene() as (work, start):
    box = start(OLD, NAOTA_AUTO_INSTALL_CLAUDE='0')
    time.sleep(1)
    expect('NAOTA_AUTO_INSTALL_CLAUDE=0 downloads nothing and says off', box.state() == 'off' and not Registry.downloads)
with scene() as (work, start):
    own = work / 'my-claude'
    own.write_text('#!/bin/sh\necho "2.1.50 (Claude Code)"\n')
    own.chmod(0o755)
    box = start(OLD, NAOTA_CLAUDE_BIN=str(own))
    expect('a working NAOTA_CLAUDE_BIN is used as is', box.settled() == 'ok' and not Registry.downloads)
with scene() as (work, start):
    box = start('latest')
    expect('"latest" installs the newest version', (box.settled(), box.says()) == ('ok', NEW), box.says())
    before = len(Registry.downloads)
    box = start('latest')
    box.settled()
    expect('... once per Naota version', len(Registry.downloads) == before)

# ---- `docker compose run --rm naota claude ...` before anything is installed ----
with scene() as (work, start):
    box = start(NEWER)  # only for its environment
    box.settled()
    home = work / 'one-off'
    home.mkdir()
    env = {**box.env, 'HOME': str(home), 'NAOTA_HOME_PERSIST': str(work / 'fresh')}
    env['PATH'] = env['PATH'].replace(str(box.home), str(home))
    entry = str(ROOT / 'docker' / 'entrypoint.sh')
    done = subprocess.run(['sh', entry, 'claude', '--version'], env=env, capture_output=True, text=True, timeout=60)
    expect('a one-off claude command waits for the install, then runs', done.stdout.startswith(NEWER), done.stderr[-300:])

# ---- A volume that refuses writes ----
if os.geteuid() != 0:
    with scene() as (work, start):
        locked = work / 'data'
        locked.mkdir()
        locked.chmod(0o555)
        box = start(OLD)
        settled, answer = box.settled(), box.says()
        told = (box.home / '.naota-cli-state' / 'claude').is_file()
        locked.chmod(0o755)
        expect('unwritable volume: Claude still works, inside the container', (settled, answer) == ('ok', OLD), (settled, answer))
        expect('... and the state is written where the server can read it', told)

# ---- Two containers, one volume, two versions ----
with scene() as (work, start):
    one, two = start(OLD), start(NEW)
    one.settled(), two.settled()
    wait_for(lambda: one.says() == OLD and two.says() == NEW)
    expect('two containers on one volume each run their own version', (one.says(), two.says()) == (OLD, NEW), (one.says(), two.says()))
    three = start(NEWER)
    wait_for(lambda: three.says() == NEWER)
    wait_for(lambda: not (three.volume / '.naota-claude' / '.npm-cache').exists())
    expect('cleaning never removes a version another container runs', (one.says(), two.says()) == (OLD, NEW), versions_kept(three.volume))

server.shutdown()
if failures:
    print(f'\nĐỎ {len(failures)} mục: ' + ', '.join(failures))
    raise SystemExit(1)
print('\nTất cả xanh.')
