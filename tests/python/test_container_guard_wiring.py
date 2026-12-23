"""The container guard as it ships: inside the two real compose files, next to Watchtower.

Run: python tests/run.py container_guard_wiring

test_container_guard.py covers how the guard behaves and test_container_guard_sync.py covers the
embedding tool, both on made-up data. This file checks the real compose files, the memory files
that guards already running on customer machines have written, and the container those customers
get back. Docker itself is never called.
"""

from _paths import ROOT  # noqa: E402  (also points tempfile at a per-run folder)
import ast, base64, copy, json, subprocess, sys, tempfile
from pathlib import Path

import yaml

FAILED = []


def check(label, passed):
    print(('PASS' if passed else 'FAIL') + ': ' + label)
    if not passed:
        FAILED.append(label)


# ---------------- 1. What the compose files run ----------------
HOSTINGER = 'docker-compose.hostinger.yml'
EMBEDDED = {}
for compose_name in ('docker-compose.yml', HOSTINGER):
    text = (ROOT / compose_name).read_text(encoding='utf-8')
    services = yaml.safe_load(text)['services']
    service = services.get('guard') or {}
    [EMBEDDED[compose_name]] = service['command']
    volumes = service['volumes']
    expected = {
        'image': 'python:3.12-alpine',
        'container_name': '${NAOTA_NAME:-naota}-guard',
        'environment': {'NAOTA_NAME': '${NAOTA_NAME:-naota}'},
        'entrypoint': ['python', '-u', '-c'],
        'network_mode': 'none',
        'restart': 'unless-stopped',
        # `docker compose down` stops the guard first, so it never sees Naota vanish.
        'depends_on': ['naota'],
    }
    for key, wanted in expected.items():
        check(f'{compose_name}: guard {key} is {wanted}', service.get(key) == wanted)
    check(
        f'{compose_name}: guard gets the Docker socket and its own volume, nothing else',
        sorted(volumes) == ['/var/run/docker.sock:/var/run/docker.sock', 'guard-data:/guard'],
    )
    check(
        f'{compose_name}: guard-data is a declared volume',
        'guard-data' in yaml.safe_load(text)['volumes'],
    )
    # Watchtower goes by exact name, so it never updates the guard.
    watchtower = services['watchtower']
    check(
        f'{compose_name}: Watchtower watches Naota only',
        watchtower['command'].strip() == '${NAOTA_NAME:-naota}',
    )
    check(
        f'{compose_name}: an update from the button gets 30 minutes',
        watchtower['environment']['WATCHTOWER_HTTP_API_UPDATE_TIMEOUT'] == '30m',
    )
check(
    'on Hostinger, Traefik is told to skip the guard',
    'traefik.enable=false' in yaml.safe_load((ROOT / HOSTINGER).read_text())['services']['guard']['labels'],
)

# ---------------- 2. The embedded copy is the current docker/guard.py and fits ----------------
SOURCE = (ROOT / 'docker' / 'guard.py').read_text(encoding='utf-8')
in_step = subprocess.run(
    [sys.executable, str(ROOT / 'tools' / 'sync_guard.py'), '--check'],
    capture_output=True,
    text=True,
)
check('sync_guard.py --check: both compose files are in step', in_step.returncode == 0)
if in_step.returncode:
    print(in_step.stdout + in_step.stderr)
for compose_name, code in EMBEDDED.items():
    check(f'{compose_name}: pure ASCII, no dollar sign', code.isascii() and chr(36) not in code)
    # The guard runs in the python:3.12-alpine image, whatever Python runs this test.
    check(
        f'{compose_name}: the same program as docker/guard.py, in Python 3.12 syntax',
        ast.dump(ast.parse(code, feature_version=(3, 12)))
        == ast.dump(ast.parse(SOURCE, feature_version=(3, 12))),
    )
# hPanel refuses more than 32,768 characters. test_hostinger_compose_size.py holds the file to a
# tighter budget; this is the hard wall, on the count that grows the most.
pasted = (ROOT / HOSTINGER).read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
check('the Hostinger file stays under 32,768 even as base64', len(base64.b64encode(pasted)) <= 32768)

# ---------------- 3. A customer machine: the memory file an earlier guard wrote ----------------
OLD_IMAGE, NEW_IMAGE = 'sha256:' + '1' * 64, 'sha256:' + '2' * 64
REF = 'ghcr.io/vuongtex/naota:latest'
OLD_ID, NEW_ID = 'a' * 64, 'b' * 64
NAMELESS = 'f' * 64
OWNER_MAC = '02:11:22:33:44:55'
IMAGE_CONFIG = {
    'Env': ['PATH=/usr/bin', 'NAOTA_PORT=7777'],
    'Cmd': ['sh', '-c', 'run'],
    'Entrypoint': ['/usr/bin/tini', '--', '/e.sh'],
    'WorkingDir': '/app',
    'User': 'naota',
    'Labels': {'org.v': '1'},
    'Volumes': {'/data': {}, '/brains': {}},
    'ExposedPorts': {'7777/tcp': {}},
    'Healthcheck': {'Test': ['CMD-SHELL', 'probe']},
}
CONTAINER = {
    'Id': OLD_ID,
    'Name': '/naota',
    'Image': OLD_IMAGE,
    'State': {'Status': 'running'},
    'Config': {
        **IMAGE_CONFIG,
        'Hostname': OLD_ID[:12],
        'Image': REF,
        'MacAddress': '',
        'Env': ['WATCHTOWER_TOKEN=t', 'SECRET=s', *IMAGE_CONFIG['Env']],
        'Cmd': ['sh', '-c', 'NAOTA_DEPLOY_TARGET=hostinger run'],
        'Labels': {
            'org.v': '1',
            'com.docker.compose.project': 'naota',
            'com.docker.compose.image': OLD_IMAGE,
            'traefik.enable': 'true',
            'traefik.http.routers.naota.rule': 'Host(`shop.vn`)',
        },
        'Healthcheck': {'Test': ['CMD', 'mine']},
    },
    'HostConfig': {
        'NetworkMode': 'naota_default',
        'RestartPolicy': {'Name': 'unless-stopped'},
        'PortBindings': {'7777/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '7778'}]},
        'Binds': ['/srv/x:/x:ro', '/var/run/gw:/gw'],
        'Mounts': [{'Type': 'volume', 'Source': 'naota_naota-data', 'Target': '/data'}],
    },
    'Mounts': [
        {'Type': 'volume', 'Name': 'naota_naota-data', 'Destination': '/data', 'RW': True},
        {'Type': 'volume', 'Name': NAMELESS, 'Destination': '/brains', 'RW': True},
        {'Type': 'bind', 'Source': '/srv/x', 'Destination': '/x', 'RW': False},
        {'Type': 'bind', 'Source': '/var/run/gw', 'Destination': '/gw', 'RW': True},
    ],
    'NetworkSettings': {
        'Networks': {
            'naota_default': {
                'Aliases': ['naota', OLD_ID[:12]],
                'NetworkID': 'n1',
                'IPAddress': '1.2.3.4',
                'MacAddress': '02:42:ac:12:00:02',
            },
            'naota-web': {'Aliases': ['naota'], 'NetworkID': 'n2', 'DriverOpts': {'x': 'y'}},
        }
    },
}


class Machine:
    """One NAOTA at most, a clock that only moves on request, and the guard from the Hostinger file."""

    def __init__(self, memory=None, status=None, tag=NEW_IMAGE, container=CONTAINER):
        self.box = copy.deepcopy(container) if status else None
        self.set(status)
        self.images, self.tag = {OLD_IMAGE: IMAGE_CONFIG, NEW_IMAGE: {'Env': ['NEW=1']}}, tag
        self.now, self.sent = 0.0, []
        self.folder = Path(tempfile.mkdtemp())
        if memory:
            (self.folder / 'naota.json').write_text(json.dumps(memory), encoding='utf-8')
        self.boot()

    def boot(self):
        space = {'__name__': 'guard', 'print': lambda *a, **k: None}
        exec(compile(EMBEDDED[HOSTINGER], 'guard', 'exec'), space)
        self.guard = space['Guard']('naota', str(self.folder), self.docker, lambda: self.now)

    def set(self, status):
        if self.box:
            self.box['State']['Status'] = status

    def docker(self, method, path, body, limit):
        code, out = self.answer(method, path, body)
        if method != 'GET':
            self.sent.append((method, path, copy.deepcopy(body)))
        return code, json.dumps(out).encode() if out else b''

    def answer(self, method, path, body):
        if method == 'GET' and path == '/containers/naota/json':
            return (200, self.box) if self.box else (404, {'message': 'No such container'})
        if method == 'GET':
            image = path.removeprefix('/images/').removesuffix('/json')
            ident = self.tag if image == REF else image
            if ident not in self.images:
                return 404, {'message': 'No such image'}
            return 200, {'Id': ident, 'Config': self.images[ident]}
        if path == '/containers/create?name=naota':
            self.box = {**copy.deepcopy(CONTAINER), 'Id': NEW_ID, 'Image': self.tag}
            self.set('created')
            return 201, {'Id': NEW_ID}
        if method == 'DELETE':
            self.box = None
            return 204, None
        if path.endswith('/start'):
            self.set('running')
            return 204, None
        return 200, None

    def wait(self, seconds):
        end = self.now + seconds
        while self.now < end:
            self.now += self.guard.tick()
        return self.box['State']['Status'] if self.box else 'gone'

    def requests(self):
        return [method + ' ' + path for method, path, _ in self.sent]


RUNNING = {'container': CONTAINER, 'image': IMAGE_CONFIG}
STOPPED = {**RUNNING, 'owner_stopped': OLD_ID}

vm = Machine(STOPPED, 'exited')
check(
    'the owner had stopped Naota before the guard was replaced: still left alone',
    vm.wait(4000) == 'exited' and not vm.sent,
)
vm.set('running')
vm.wait(10)
check(
    'the owner starts it again: watched as usual, the mark is gone',
    'owner_stopped' not in json.loads((vm.folder / 'naota.json').read_text()),
)
vm.set('exited')
check('and an unfinished update is repaired again', vm.wait(130) == 'running')

vm = Machine(RUNNING, tag=NEW_IMAGE)
check('Naota is gone while the guard is replaced: waits first', vm.wait(110) == 'gone' and not vm.sent)
check('then it is back', vm.wait(20) == 'running')
check(
    'created under its name, joined to the shared proxy network, started',
    vm.requests()
    == [
        'POST /containers/create?name=naota',
        'POST /networks/naota-web/connect',
        f'POST /containers/{NEW_ID}/start',
    ],
)
body = vm.sent[0][2]
host = body['HostConfig']
check('from the image NAME, so on the version already pulled', body['Image'] == REF)
check('what the owner set in Env, and only that', body['Env'] == ['WATCHTOWER_TOKEN=t', 'SECRET=s'])
check('the Hostinger command is kept', body['Cmd'][2].startswith('NAOTA_DEPLOY_TARGET=hostinger'))
check(
    'Entrypoint, WorkingDir and User are left to the new image',
    not body.get('Entrypoint') and not body.get('WorkingDir') and not body.get('User'),
)
check('the compose healthcheck is kept', body['Healthcheck'] == {'Test': ['CMD', 'mine']})
check(
    "Traefik and Compose labels stay, the old image's label goes, Compose sees the new image",
    body['Labels']
    == {
        'com.docker.compose.project': 'naota',
        'com.docker.compose.image': NEW_IMAGE,
        'traefik.enable': 'true',
        'traefik.http.routers.naota.rule': 'Host(`shop.vn`)',
    },
)
check(
    'ports and restart policy are kept',
    host['PortBindings'] == CONTAINER['HostConfig']['PortBindings']
    and host['RestartPolicy'] == {'Name': 'unless-stopped'},
)
check(
    'named volumes, binds and the nameless volume come back in place, each once',
    host['Mounts'] == CONTAINER['HostConfig']['Mounts']
    and host['Binds'] == ['/srv/x:/x:ro', '/var/run/gw:/gw', NAMELESS + ':/brains'],
)
check(
    'the main network keeps the service name and no trace of the old id',
    body['NetworkingConfig'] == {'EndpointsConfig': {'naota_default': {'Aliases': ['naota']}}}
    and body['Hostname'] == '',
)
check(
    'the second network keeps its alias and options',
    vm.sent[1][2]['EndpointConfig'] == {'Aliases': ['naota'], 'DriverOpts': {'x': 'y'}},
)

# ---------------- 4. The MAC address ----------------
check('an address Docker picked is not carried over', '02:42:ac:12:00:02' not in json.dumps(vm.sent))
own = copy.deepcopy(RUNNING)
own['container']['Config']['MacAddress'] = OWNER_MAC
vm = Machine(own)
vm.wait(130)
body = vm.sent[0][2]
check(
    'an address the owner chose is kept, where old and new Docker look for it',
    body['MacAddress'] == OWNER_MAC
    and body['NetworkingConfig']['EndpointsConfig']['naota_default']['MacAddress'] == OWNER_MAC,
)

# ---------------- 5. The states an update leaves behind, one after the other ----------------
vm = Machine(RUNNING, 'running')
vm.wait(10)
vm.set('dead')
check('dead: waits first', vm.wait(110) == 'dead' and not vm.sent)
check(
    'then removed once, by full id, volumes untouched, and rebuilt',
    vm.wait(20) == 'running' and vm.requests()[0] == 'DELETE /containers/' + OLD_ID,
)
vm = Machine(RUNNING, 'running')
vm.set('exited')
vm.wait(60)
vm.set('removing')
vm.wait(900)  # a slow disk
check('a slow removal is never disturbed', not vm.sent)
vm.box = None
vm.wait(5)
vm.box = {**copy.deepcopy(CONTAINER), 'Id': NEW_ID, 'Image': NEW_IMAGE}
vm.wait(600)
check('and an update that finishes after it is left alone', not vm.sent)
stored = json.loads((vm.folder / 'naota.json').read_text())
check(
    'the memory keeps the three known keys, so an earlier guard can read it back',
    stored['container']['Id'] == NEW_ID and set(stored) <= {'container', 'image', 'owner_stopped', 'made'},
)

if FAILED:
    print('\nFAILED:', ', '.join(FAILED))
    sys.exit(1)
print('\nOK - test_container_guard_wiring: all passed')
