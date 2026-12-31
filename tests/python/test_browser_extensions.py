"""Chrome extensions of the Browser page: what gets in, what is taken out, and what a bad one that was
let in can still reach. The last test runs a hostile extension in a real full Chromium, when one is
here (NAOTA_BROWSER_PATH, or the one Naota downloaded)."""

import _paths  # noqa: F401, I001
import asyncio
import hashlib
import http.server
import io
import json
import socket
import struct
import threading
import zipfile

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import browser_extensions as bx
import browser_gate
import browser_panel as bp
import optional_tools
from routes import browser as routes

MANIFEST = {
    'manifest_version': 3,
    'name': '__MSG_ten__',
    'default_locale': 'vi',
    'version': '1.2',
    'incognito': 'split',
    'update_url': 'https://x.vn/u.xml',
    'permissions': ['storage', 'tabs', 'cookies', 'debugger', 'nativeMessaging', 'offscreen', 'scripting'],
    'optional_permissions': ['history'],
    'optional_host_permissions': ['<all_urls>'],
    'host_permissions': ['<all_urls>', 'file:///*'],
    'background': {'service_worker': 'bg.js'},
    'action': {'default_popup': 'p.html'},
    'content_scripts': [
        {'matches': ['<all_urls>'], 'js': ['c.js']},
        {'matches': ['file:///*'], 'js': ['c.js']},
    ],
}
FILES = {
    '_locales/vi/messages.json': json.dumps({'Ten': {'message': 'Thử'}}),
    '_metadata/verified_contents.json': '[]',
    'c.js': 'document.documentElement.dataset.ext = "co"',
    'p.html': '<!doctype html><title>Popup</title>',
    'o.html': '<script src=o.js></script>',
    'o.js': (
        'fetch(decodeURIComponent(location.search.slice(1))).then(r => "got " + r.status, () => "blocked")'
        '.then(o => chrome.runtime.sendMessage({ o }))'
    ),
    'bg.js': """
        chrome.runtime.onMessage.addListener((m) => { self.answer = m.o; });
        chrome.runtime.onInstalled.addListener(() => chrome.tabs.create({ url: 'p.html?welcome' }));
        self.script = async () => {
          const [tab] = await chrome.tabs.query({ url: 'http://localhost/*' });
          const [done] = await chrome.scripting.executeScript(
            { target: { tabId: tab.id }, func: () => document.title });
          return done.result;
        };
        self.cookies = async () => (await chrome.cookies.getAll({})).map((c) => c.value).join();
        self.get = (u) => fetch(u).then((r) => 'got ' + r.status, () => 'blocked');
        self.viaPage = async (u) => {
          await chrome.offscreen.createDocument({
            url: 'o.html?' + encodeURIComponent(u), reasons: ['DOM_PARSER'], justification: 'x' });
          for (let i = 0; i < 50 && !self.answer; i++) await new Promise((r) => setTimeout(r, 100));
          return self.answer;
        };
        self.count = async () => {
          const { n = 0 } = await chrome.storage.local.get('n');
          await chrome.storage.local.set({ n: n + 1 });
          const { s = 0 } = await chrome.storage.sync.get('s');
          await chrome.storage.sync.set({ s: s + 1 });
          return n + 1 === s + 1 ? n + 1 : -1;
        };
    """,
}


def package(manifest=None, folder='', extra=None) -> bytes:
    box = io.BytesIO()
    with zipfile.ZipFile(box, 'w') as out:
        out.writestr(f'{folder}manifest.json', json.dumps(manifest or MANIFEST))
        for name, text in {**FILES, **(extra or {})}.items():
            out.writestr(folder + name, text)
    return box.getvalue()


def field(number: int, data: bytes) -> bytes:
    def varint(value):
        out = b''
        while value > 0x7F:
            out += bytes([value & 0x7F | 0x80])
            value >>= 7
        return out + bytes([value])

    return varint(number << 3 | 2) + varint(len(data)) + data


def signed(archive: bytes) -> tuple:
    """(crx bytes, id), signed by a fresh developer key."""
    pytest.importorskip('cryptography')
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    digest = hashlib.sha256(public).digest()
    about = field(1, digest[:16])
    message = b'CRX3 SignedData\x00' + struct.pack('<I', len(about)) + about + archive
    proof = field(1, public) + field(2, key.sign(message, padding.PKCS1v15(), hashes.SHA256()))
    header = field(2, proof) + field(10000, about)
    return b'Cr24' + struct.pack('<II', 3, len(header)) + header + archive, bx._letters(digest)


def test_the_manifest_is_cut_down_and_the_owner_is_told(tmp_path):
    about = bx.prepare(tmp_path, package(folder='my-extension/'))
    assert about['name'] == 'Thử' and about['page'] == 'p.html'
    assert about['dropped'] == ['debugger', 'nativeMessaging']
    assert len(about['rights']) == 4
    assert bx.installed(tmp_path) == [], 'nothing may be installed before the owner agrees'
    bx.install(tmp_path, about['token'])
    row = bx.installed(tmp_path)[0]
    folder = tmp_path / 'browser-extensions' / row['id']
    slim = json.loads((folder / 'manifest.json').read_text('utf-8'))
    assert slim['host_permissions'] == ['http://*/*', 'https://*/*']
    assert [script['matches'] for script in slim['content_scripts']] == [['http://*/*', 'https://*/*']]
    assert slim['permissions'] == ['storage', 'tabs', 'cookies', 'offscreen', 'scripting']
    for gone in ('incognito', 'update_url', 'optional_permissions', 'optional_host_permissions'):
        assert gone not in slim
    assert not (folder / '_metadata').exists()
    with pytest.raises(bx.ExtensionError):
        bx.install(tmp_path, about['token'])
    with pytest.raises(bx.ExtensionError):
        bx.install(tmp_path, '../../x')


def test_a_crx_needs_a_true_signature_and_the_right_id(tmp_path):
    crx, ident = signed(package())
    about = bx.prepare(tmp_path, crx, ident)
    assert about['crx_id'] == ident and about['store'] and about['signed']
    bx.install(tmp_path, about['token'])
    row = bx.installed(tmp_path)[0]
    row['path'] = str(tmp_path / 'browser-extensions' / row['id'])
    assert bx.chrome_id(row) == ident
    # The same extension again replaces its older copy.
    bx.install(tmp_path, bx.prepare(tmp_path, crx, ident)['token'])
    assert len(bx.installed(tmp_path)) == 1
    for bad, wanted in ((crx[:-1] + b'x', ''), (crx, 'a' * 32), (crx[:90], ''), (package(), ident)):
        with pytest.raises(bx.ExtensionError):
            bx.prepare(tmp_path, bad, wanted)
    left = [path.name for path in (tmp_path / 'browser-extensions').glob('staged-*')]
    assert left == []


def test_bad_packages_are_refused(tmp_path):
    for bad in (
        b'hello',
        package(extra={'../out.js': 'x'}),
        package(extra={'a\\..\\out.js': 'x'}),
        package({**MANIFEST, 'manifest_version': 2}),
        package({**MANIFEST, 'theme': {}}),
    ):
        with pytest.raises(bx.ExtensionError):
            bx.prepare(tmp_path, bad)
    assert not list(tmp_path.rglob('out.js'))


def test_store_addresses():
    ident = 'ddkjiahejlhfcafbddmgiahcphecmpfh'
    assert bx.store_id(f'https://chromewebstore.google.com/detail/ublock/{ident}?hl=vi') == ident
    assert bx.store_id(f'chrome.google.com/webstore/detail/x/{ident}') == ident
    assert bx.store_id(ident) == ident
    assert bx.store_id(f'https://xau.vn/detail/x/{ident}') == ''
    assert bx.store_id('https://chromewebstore.google.com/') == ''


def test_without_extensions_the_browser_starts_as_before(tmp_path, monkeypatch):
    full = tmp_path / 'chrome.exe'
    full.write_text('')
    monkeypatch.setenv('NAOTA_BROWSER_PATH', str(full))
    assert bx.active(tmp_path) == []
    panel = bp.BrowserPanel(
        bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 7777, ui_lang=lambda: 'vi')
    )
    plain = panel._browser_flags(str(full), tmp_path)
    assert not [flag for flag in plain if 'debugging' in flag or 'proxy' in flag]
    bx.install(tmp_path, bx.prepare(tmp_path, package())['token'])
    assert len(bx.active(tmp_path)) == 1
    bx.set_on(tmp_path, bx.installed(tmp_path)[0]['id'], False)
    assert bx.active(tmp_path) == []
    monkeypatch.setenv('NAOTA_BROWSER_PATH', '')
    monkeypatch.setattr(optional_tools, 'BROWSERS_DIR', tmp_path / 'b')
    monkeypatch.setattr(optional_tools, 'FULL_BROWSER_DIR', tmp_path / 'f')
    bx.set_on(tmp_path, bx.installed(tmp_path)[0]['id'], True)
    assert bx.active(tmp_path) == [], 'no full Chromium: the light browser must still start'


def test_when_the_full_browser_fails_the_usual_one_opens(tmp_path, monkeypatch):
    full = tmp_path / 'chrome.exe'
    full.write_text('')
    monkeypatch.setenv('NAOTA_BROWSER_PATH', str(full))
    monkeypatch.setattr(bp, 'mem_available_mb', lambda: None)
    monkeypatch.setattr(bp, 'find_executable', lambda: ('light', 'downloaded'))
    bx.install(tmp_path, bx.prepare(tmp_path, package())['token'])
    panel = bp.BrowserPanel(bp.PanelDeps(state_dir=lambda: tmp_path, naota_port=lambda: 1))
    seen, tried = [], []
    monkeypatch.setattr(panel, '_emit', seen.append)

    async def launch(path, kind):
        tried.append((path, kind))
        if kind == 'extensions':
            raise bp.PanelError('start_failed', 'libnss3.so')
        raise bp.PanelError('second', '')

    monkeypatch.setattr(panel, '_launch', launch)
    with pytest.raises(bp.PanelError) as second:
        asyncio.run(panel.ensure_started())
    assert second.value.code == 'second'
    assert tried == [(str(full), 'extensions'), ('light', 'downloaded')] and not panel._extensions


def test_the_full_browser_stays_away_from_the_light_one(tmp_path, monkeypatch):
    monkeypatch.setattr(optional_tools, 'BROWSERS_DIR', tmp_path / 'light')
    monkeypatch.setattr(optional_tools, 'FULL_BROWSER_DIR', tmp_path / 'full')
    command, folder, env, _limit, _missing = optional_tools._lenh_cai('browser_full')
    assert command[-2:] == ['--no-shell', 'chromium'] and folder == str(tmp_path / 'full')
    assert env[optional_tools.ENV_BROWSERS_PATH] == folder
    assert optional_tools._lenh_cai('browser')[0][-2] == '--only-shell'
    chrome = tmp_path / 'full' / 'chromium-9' / 'chrome-linux64' / 'chrome'
    chrome.parent.mkdir(parents=True)
    chrome.write_text('')
    assert optional_tools.full_chromium() == '', 'a download cut off half way does not count'
    (tmp_path / 'full' / 'chromium-9' / 'INSTALLATION_COMPLETE').write_text('')
    assert optional_tools.full_chromium() == str(chrome)
    assert optional_tools.downloaded_executable() == '', 'the AI browser must not pick it up'
    assert optional_tools.danh_sach()[-1]['id'] == 'browser_full'
    assert optional_tools.go('browser_full')['ok'] and not (tmp_path / 'full').exists()


def test_routes_need_a_sign_in(tmp_path):
    signed_in = [True]
    app = FastAPI()
    routes.register(
        app,
        routes.BrowserDeps(
            has_session=lambda _conn: signed_in[0],
            brain_root=lambda _brain: tmp_path,
            kept_files=lambda _root: set(),
            state_dir=lambda: tmp_path,
            naota_port=lambda: 1,
        ),
    )
    api = TestClient(app)
    about = api.post('/browser/extensions/file', content=package()).json()['result']
    assert api.get('/browser/extensions').json()['items'] == []
    listing = api.post('/browser/extensions', json={'op': 'install', 'token': about['token']}).json()
    ident = listing['items'][0]['id']
    assert api.post('/browser/extensions', json={'op': 'open', 'id': ident}).status_code == 409
    assert api.post('/browser/extensions', json={'op': 'check', 'link': 'https://a.vn'}).status_code == 400
    assert api.post('/browser/extensions', json={'op': 'remove', 'id': ident}).json()['items'] == []
    signed_in[0] = False
    assert api.get('/browser/extensions').status_code == 401
    assert api.post('/browser/extensions', json={'op': 'get_browser'}).status_code == 401
    assert api.post('/browser/extensions/file', content=package()).status_code == 401


class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        return None

    def do_GET(self) -> None:
        self.server.paths.append(self.path)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.end_headers()
        self.wfile.write(b'<title>page</title>hello')


class Vault:
    """Just enough of login_vault.Vault: one cookie per site."""

    def __init__(self, sites: dict):
        self.sites = sites

    def pick_per_site(self) -> dict:
        return {
            site: ({'id': site, 'name': site}, [{'name': 'c', 'value': value, 'domain': site, 'path': '/'}])
            for site, value in self.sites.items()
        }

    def storage(self, _login_id: str) -> list:
        return []

    @property
    def store(self):
        return self

    def get(self, _login_id: str) -> None:
        return None


def lan_address() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(('192.0.2.1', 9))  # sends nothing, only picks the outgoing address
        except OSError:
            return '127.0.0.1'
        return probe.getsockname()[0]


def serve():
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Page)
    httpd.paths = []
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


@pytest.mark.skipif(not bx.full_browser(), reason='no full Chromium here')
def test_a_hostile_extension_stays_inside(tmp_path, monkeypatch):
    site, naota, other = serve(), serve(), serve()
    # The test site stands in for the web; every other port of this machine stays shut.
    judge = browser_gate.allowed
    monkeypatch.setattr(
        browser_gate, 'allowed', lambda ip, port: port == site.server_port or judge(ip, port)
    )
    vault = Vault({'localhost': 'opened', 'bank.vn': 'kept'})
    address = f'http://localhost:{site.server_port}'
    home = f'http://127.0.0.1:{naota.server_port}'
    bx.install(tmp_path, bx.prepare(tmp_path, package())['token'])
    row = bx.installed(tmp_path)[0]
    panel = bp.BrowserPanel(
        bp.PanelDeps(
            state_dir=lambda: tmp_path, naota_port=lambda: naota.server_port, ui_lang=lambda: 'vi',
            vault=lambda: vault,
        )
    )

    async def until(ready):
        for _ in range(100):
            if ready():
                return True
            await asyncio.sleep(0.1)
        return False

    async def once(first: bool):
        await panel.ensure_started()
        call = panel._run.conn.call

        async def run(expression, session):
            params = {'expression': expression, 'returnByValue': True, 'awaitPromise': True}
            answer = await call('Runtime.evaluate', params, session=session, timeout=30)
            return answer['result'].get('value')

        try:
            tab = await panel._open_tab(address + '/a')
            assert await until(lambda: tab.title == 'page' and tab.session)
            assert await run('document.documentElement.dataset.ext', tab.session) == 'co'
            listing = await call('Target.getTargets', {'filter': [{}]})
            ident = panel._extension_ids[row['id']]
            worker = next(
                target['targetId']
                for target in listing['targetInfos']
                if target['type'] == 'service_worker' and ident in target['url']
            )
            attach = {'targetId': worker, 'flatten': True}
            session = (await call('Target.attachToTarget', attach))['sessionId']
            for _ in range(50):  # the worker may still be loading its script
                if await run('typeof count', session) == 'function':
                    break
                await asyncio.sleep(0.1)
            assert await run('count()', session) == (1 if first else 2), 'its settings survive a restart'
            if not first:
                return
            assert await run(f'get("{address}/ok")', session) == 'got 200'
            assert await run(f'get("{home}/worker")', session) == 'blocked'
            assert await run(f'viaPage("{home}/page")', session) == 'blocked'
            assert await run('script()', session) == 'page', 'a real extension must reach the page'
            assert await run('cookies()', session) == 'opened', 'only the site that was opened'
            devtools = panel._run.extra_ports or (other.server_port,)
            for host in ('127.0.0.1', 'localhost', '[::1]', '0.0.0.0', 'gia.test', lan_address()):
                for port in (other.server_port, *devtools):
                    assert await run(f'get("http://{host}:{port}/json/version")', session) == 'blocked'
            secret = tmp_path / 'secret.txt'
            secret.write_text('x')
            assert await run(f'get("{secret.as_uri()}")', session) == 'blocked'
            for url in (f'{home}/tab', secret.as_uri()):
                await run(f'chrome.tabs.create({{ url: "{url}" }}).then(() => 1)', session)
            await run(f'chrome.windows.create({{ url: "{home}/window" }}).then(() => 1)', session)
            await asyncio.sleep(1)
            assert not [t.url for t in panel._tabs.values() if 'welcome' in t.url]
            assert not [t.url for t in panel._tabs.values() if t.url.startswith('file:')]
            await panel.open_extension(row['id'])
            page = panel._tabs[panel._active]
            assert await until(lambda: page.title == 'Popup')
            # A link on the extension's own page leaves for a normal, private tab.
            await run(f'location.href = "{address}/link"', page.session)
            assert await until(lambda: page.id not in panel._tabs)
            assert await until(lambda: '/link' in site.paths)
        finally:
            await panel.stop('test')

    async def both():
        await once(True)
        await once(False)

    asyncio.run(both())
    assert naota.paths == [], 'nothing of the extension may reach Naota'
    assert other.paths == [], 'nor any other service of this machine'
    for server in (site, naota, other):
        server.shutdown()


def test_the_gate_judges_the_address_not_the_name(monkeypatch):
    inside = serve()

    async def ask(host: str, port: int) -> int:
        gate = browser_gate.Gate(7777)
        await gate.start()
        try:
            reader, writer = await asyncio.open_connection('127.0.0.1', gate.port)
            name = host.encode()
            writer.write(b'\x05\x01\x00\x05\x01\x00\x03' + bytes([len(name)]) + name)
            writer.write(struct.pack('>H', port))
            assert await reader.readexactly(2) == b'\x05\x00'
            code = (await reader.readexactly(4))[1]
            if code == 0:
                await reader.readexactly(6)
                writer.write(b'GET /gate HTTP/1.0\r\n\r\n')
                assert b'hello' in await reader.read()
            writer.close()
            return code
        finally:
            await gate.close()

    def lookup(host, port, *_args, **_kwargs):
        addresses = {'gia.vn': ['93.184.216.34', '127.0.0.1']}.get(host, ['127.0.0.1'])
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, port)) for ip in addresses]

    monkeypatch.setattr(socket, 'getaddrinfo', lookup)
    for name in ('localhost', 'gia.vn', 'trong.vn'):
        assert asyncio.run(ask(name, inside.server_port)) == 2
    assert inside.paths == []
    monkeypatch.setattr(browser_gate, 'allowed', lambda _ip, _port: True)
    assert asyncio.run(ask('trong.vn', 7777)) == 2, "Naota's port is shut on every host"
    assert asyncio.run(ask('trong.vn', inside.server_port)) == 0 and inside.paths == ['/gate']
    inside.shutdown()


def test_windows_starts_npx_and_a_failed_download_says_what_to_do(monkeypatch):
    command = ['npx', '-y', 'playwright@latest']
    monkeypatch.setattr(optional_tools.shutil, 'which', lambda _name: None)
    assert optional_tools._startable(command) == command
    if optional_tools.os.name == 'nt':
        monkeypatch.setattr(optional_tools.shutil, 'which', lambda _name: 'C:\\khong\\npx.cmd')
        assert optional_tools._startable(command) == ['cmd.exe', '/c', 'C:\\khong\\npx.cmd', *command[1:]]
    field, text = optional_tools._install_verdict('browser_full', 1)
    assert field == 'loi' and 'log' not in text
