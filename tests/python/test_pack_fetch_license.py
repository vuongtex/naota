"""Packs whose third-party files may not be redistributed: licence tick plus fetch at install time.

    python tests/run.py pack_fetch_license

No network: `pack_fetch._download` is replaced by a copy of a zip built here, and the Claude Code
plugin install is replaced by a recorder.

What is guarded:
  1. `license_terms` and `fetch` are validated on inspect; a malformed one is refused before the
     consent screen, and the screen gets both fields.
  2. A pack with `license_terms` does not install without `license_ack`, and the ledger records
     what was accepted and when.
  3. A GitHub fetch takes only the pinned folder (and only the names in `only`), skips symlinks,
     traversal, `.py` and other code Naota would load, and puts the skills under `skills/`.
  4. A failed download leaves nothing installed and says why in plain words.
  5. A `claude-plugin` fetch may only name Anthropic's official marketplace, and removing the pack
     removes the plugin only when Naota added it.
  6. The download never holds the event loop, stays on GitHub's hosts and has a time limit.
  7. The consent screen shows the licence box and blocks Install until it is ticked.
"""

from _paths import ROOT, SERVER, DASHBOARD  # noqa: E402,F401
import asyncio, io, json, shutil, sys, tempfile, time, zipfile  # noqa: E401
from pathlib import Path

import fastapi, httpx  # noqa: E401
import pack_fetch, pack_install, packs  # noqa: E401
from routes import packs as packs_routes

real_download = pack_fetch._download

_failed = []


def check(name, cond, detail='') -> None:
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'  [{detail!r}]'))
    if not cond:
        _failed.append(name)


COMMIT = '0123456789abcdef0123456789abcdef01234567'
TERMS = (
    'license_terms:\n  name: "PolyForm Noncommercial 1.0.0"\n'
    '  url: "https://polyformproject.org/licenses/noncommercial/1.0.0"\n'
    '  vi: "Chỉ dùng phi thương mại."\n  en: "Noncommercial use only."\n'
)
FETCH = (
    'fetch:\n  kind: github\n  repo: "acme/skills"\n  ref: "0123456789abcdef0123456789abcdef01234567"\n'
    '  path: "plugin/skills"\n  only: [alpha, beta]\n'
)


def manifest(pid, extra):
    return (
        f'format: naota-pack\nspec: 1\nid: {pid}\nversion: 1.0.0\n'
        'name: {vi: "Gói thử", en: "Test pack"}\ncompat: {app: ">=0.1.0"}\n'
        'provides:\n  skills: [alpha, beta]\n' + extra
    )


def pack_zip(pid, extra):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('naota-pack.yaml', manifest(pid, extra))
        archive.writestr('docs/NGUON.md', '# nguồn\n')
    return buffer.getvalue()


def source_zip(target: Path):
    """What codeload would serve: a wrapper folder, the pinned skills folder, plus traps."""
    with zipfile.ZipFile(target, 'w') as archive:
        top = 'skills-0123456789abcdef0123456789abcdef01234567/'
        archive.writestr(top + 'README.md', 'root file, not taken')
        archive.writestr(top + 'plugin/skills/alpha/SKILL.md', '---\nname: alpha\n---\nA')
        archive.writestr(top + 'plugin/skills/alpha/refs/x.json', '{}')
        archive.writestr(top + 'plugin/skills/alpha/tool.py', 'print(1)')  # code: skipped
        archive.writestr(top + 'plugin/skills/beta/SKILL.md', '---\nname: beta\n---\nB')
        archive.writestr(top + 'plugin/skills/gamma/SKILL.md', 'not in only')
        archive.writestr(top + 'plugin/skills/alpha/../../../escape.md', 'traversal')
        link = zipfile.ZipInfo(top + 'plugin/skills/beta/link.md')
        link.external_attr = 0o120777 << 16
        archive.writestr(link, '/etc/passwd')


def fake_download_ok(url, target):
    fake_download_ok.urls.append(url)
    source_zip(Path(target))
    return ''


fake_download_ok.urls = []


def fake_download_down(url, target):
    return 'ConnectError: offline'


# ---- 1. Validation of the two fields ----
check('no fields: nothing to fetch, no terms', pack_fetch.license_terms({}) == (None, '') and pack_fetch.fetch_spec({}) == (None, ''))
_, why = pack_fetch.license_terms({'license_terms': {'name': 'X', 'vi': 'a'}})
check('terms without en are refused', bool(why))
_, why = pack_fetch.license_terms({'license_terms': {'name': 'X', 'vi': 'a', 'en': 'b', 'url': 'http://x'}})
check('terms url must be https', bool(why))
for bad in (
    {'kind': 'github', 'repo': 'a/b', 'ref': COMMIT, 'path': '../x'},
    {'kind': 'github', 'repo': 'nope', 'ref': COMMIT, 'path': 'x'},
    {'kind': 'github', 'repo': 'a/b', 'ref': '..', 'path': 'x'},
    {'kind': 'github', 'repo': 'a/b', 'ref': 'main', 'path': 'x'},
    {'kind': 'github', 'repo': 'a/b', 'ref': 'v1.0', 'path': 'x'},
    {'kind': 'github', 'repo': 'a/b', 'ref': COMMIT[:12], 'path': 'x'},
    {'kind': 'github', 'repo': 'a/b', 'ref': COMMIT, 'path': 'x', 'only': ['other']},
    {'kind': 'github', 'repo': 'a/b', 'ref': COMMIT, 'path': 'x', 'only': ['../evil']},
    {'kind': 'claude-plugin', 'plugin': 'claude-security', 'marketplace': 'someone/else'},
    {'kind': 'curl-bash', 'url': 'https://x'},
):
    spec, why = pack_fetch.fetch_spec({'fetch': bad, 'provides': {'skills': ['alpha']}})
    check(f'unsafe fetch refused: {bad}', spec is None and bool(why))
spec, why = pack_fetch.fetch_spec(
    {'fetch': {'kind': 'claude-plugin', 'plugin': 'claude-security', 'marketplace': 'anthropics/claude-plugins-official'}}
)
check("claude-plugin from Anthropic's official marketplace is accepted", spec and not why)

shown = pack_install.soi(pack_zip('acme.hong', 'fetch: {kind: github, repo: "x"}\n'), 'hong.zip')
check('inspect refuses a malformed fetch before the consent screen', not shown.get('ok') and shown.get('stage') == 'validate')

# ---- 2 + 3. Licence tick, then fetch on install ----
pack_fetch._download = fake_download_ok
shown = pack_install.soi(pack_zip('acme.licence', TERMS + FETCH), 'licence.zip')
check('inspect accepts the pack', shown.get('ok'), shown)
check('consent screen gets the licence terms', (shown.get('license_terms') or {}).get('name') == 'PolyForm Noncommercial 1.0.0')
check('consent screen gets where the files come from', 'github.com/acme/skills' in ((shown.get('fetch') or {}).get('url') or ''))
check('consent screen lists the skills to come', (shown.get('vault') or {}).get('skills') == ['alpha', 'beta'])

refused = pack_install.cai(shown['staging_id'], shown['sha256'])
check('no licence tick: refused with license_ack_required', not refused.get('ok') and refused.get('code') == 'license_ack_required', refused)
check('... and nothing was downloaded', fake_download_ok.urls == [])
check('... and the pack is not installed', not (packs.PACKS_DIR / 'acme.licence').exists())

done = pack_install.cai(shown['staging_id'], shown['sha256'], license_ack=True)
check('with the tick it installs', done.get('ok'), done)
check('the zip came from codeload at the pinned ref', fake_download_ok.urls == ['https://codeload.github.com/acme/skills/zip/0123456789abcdef0123456789abcdef01234567'])
skills = packs.PACKS_DIR / 'acme.licence' / 'skills'
taken = sorted(p.relative_to(skills).as_posix() for p in skills.rglob('*') if p.is_file()) if skills.exists() else []
check('only the pinned folder and the names in `only` are taken', taken == ['alpha/SKILL.md', 'alpha/refs/x.json', 'beta/SKILL.md'], taken)
check('nothing escaped the pack folder', not (packs.PACKS_DIR / 'escape.md').exists())
row = pack_install.doc_so().get('acme.licence') or {}
check('the ledger records the accepted licence and time', (row.get('license_ack') or {}).get('name') == 'PolyForm Noncommercial 1.0.0' and (row.get('license_ack') or {}).get('at'))
check('the ledger records the official source', 'github.com/acme/skills' in str(row.get('fetched_from')))

# ---- 4. Offline ----
pack_fetch._download = fake_download_down
shown = pack_install.soi(pack_zip('acme.offline', TERMS + FETCH), 'offline.zip')
failed = pack_install.cai(shown['staging_id'], shown['sha256'], license_ack=True)
check('offline: install fails with fetch_failed', not failed.get('ok') and failed.get('code') == 'fetch_failed', failed)
check('... with a plain message naming the source', 'github.com/acme/skills' in str(failed.get('error')))
check('... and nothing is installed', not (packs.PACKS_DIR / 'acme.offline').exists())

# ---- 4b. The source does not match what the owner agreed to, or breaks while unpacking ----
def source_without_beta(url, target):
    with zipfile.ZipFile(target, 'w') as archive:
        archive.writestr('x/plugin/skills/alpha/SKILL.md', 'A')
        archive.writestr('x/plugin/skills/gamma/SKILL.md', 'never mentioned')
    return ''


def source_that_breaks(url, target):
    with zipfile.ZipFile(target, 'w') as archive:
        archive.writestr('x/plugin/skills/alpha/a', 'a file...')
        archive.writestr('x/plugin/skills/alpha/a/b', '... and a folder of the same name')
        archive.writestr('x/plugin/skills/beta/SKILL.md', 'B')
    return ''


# No `only` here: the list on the consent screen is what counts.
FETCH_ALL = FETCH.replace('  only: [alpha, beta]\n', '')
for name, source, needle in (
    ('a skill promised on the consent screen is missing at the source', source_without_beta, 'beta'),
    ('an error while unpacking is a sentence, not a crash', source_that_breaks, ''),
):
    pack_fetch._download = source
    shown = pack_install.soi(pack_zip('acme.lech', TERMS + FETCH_ALL), 'lech.zip')
    failed = pack_install.cai(shown['staging_id'], shown['sha256'], license_ack=True)
    check(name, failed.get('code') == 'fetch_failed' and needle in failed.get('error', ''), failed)
    check('... nothing installed', not (packs.PACKS_DIR / 'acme.lech').exists())

shown = pack_install.soi(pack_zip('acme.khongkhai', FETCH), 'khongkhai.zip')
check('a fetch without licence terms is refused on inspect', not shown.get('ok') and 'license_terms' in shown.get('error', ''), shown)

# ---- 4c. The download itself: hosts, redirects, total time ----
check(
    "only GitHub's own hosts over https",
    pack_fetch._source_url('https://codeload.github.com/a/b/zip/x')
    and not any(map(pack_fetch._source_url, ('http://codeload.github.com/a', 'https://codeload.github.com.evil.io/a', 'https://evil.io/a', 'https://codeload.github.com:8443/a'))),
)
real_client = httpx.Client
asked = []


def answer(request):
    asked.append(str(request.url))
    if 'go-away' in str(request.url):
        return httpx.Response(302, headers={'location': 'https://evil.io/x.zip'})
    if 'loop' in str(request.url):
        return httpx.Response(302, headers={'location': str(request.url)})
    return httpx.Response(200, content=iter([b'x' * 70000] * 5))


httpx.Client = lambda **options: real_client(transport=httpx.MockTransport(answer), **options)
with tempfile.TemporaryDirectory() as work:
    out = Path(work) / 'o.zip'
    why = real_download('https://codeload.github.com/a/b/zip/go-away', out)
    check('a redirect to another host is not followed', bool(why) and not any('evil' in url for url in asked), asked)
    check('endless redirects stop', bool(real_download('https://codeload.github.com/a/b/zip/loop', out)) and len(asked) < 10)
    check('a normal download is saved', real_download('https://codeload.github.com/a/b/zip/ok', out) == '' and out.stat().st_size == 350000)
    kept_limit, pack_fetch.TOTAL_TIMEOUT_S = pack_fetch.TOTAL_TIMEOUT_S, -1
    check('the whole download has a time limit', bool(real_download('https://codeload.github.com/a/b/zip/ok', out)))
    pack_fetch.TOTAL_TIMEOUT_S = kept_limit
httpx.Client = real_client

# ---- 4d. The server keeps answering while a pack downloads ----
app = fastapi.FastAPI()
packs_routes.register(app, packs_routes.PacksDeps(co_phien=lambda request: True, brain_root=lambda name: '', lam_moi_hub=lambda: None))


def slow_download(url, target):
    time.sleep(1.5)
    source_zip(Path(target))
    return ''


async def install_while_ticking():
    pack_fetch._download = slow_download
    shown = pack_install.soi(pack_zip('acme.cham', TERMS + FETCH), 'cham.zip')
    body = {'staging_id': shown['staging_id'], 'consent_sha256': shown['sha256'], 'license_ack': True}
    gaps, running = [], True

    async def ticker():
        while running:
            before = time.monotonic()
            await asyncio.sleep(0.02)
            gaps.append(time.monotonic() - before)

    ticking = asyncio.create_task(ticker())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://localhost', timeout=60) as client:
        first = asyncio.create_task(client.post('/packs/install', json=body))
        await asyncio.sleep(0.5)
        second = await client.post('/packs/install', json=body)
        reply = (await first).json()
    running = False
    await ticking
    return reply, second.json(), max(gaps)


reply, second, gap = asyncio.run(install_while_ticking())
check('installing over HTTP works', reply.get('ok'), reply)
check('the event loop is never held during the download', gap < 1.0, gap)
check('a second press meanwhile does not download again', second.get('code') == 'fetch_busy', second)

# ---- 5. A claude-plugin fetch: Claude Code installs it, and removal takes back only our own ----
CLAUDE = {'plugins': set(), 'calls': [], 'broken': False}


def fake_claude(binary, *arguments):
    CLAUDE['calls'].append(arguments)
    name = 'claude-security@claude-plugins-official'
    if arguments[0] == 'list':
        return True, json.dumps([{'id': plugin, 'scope': 'user'} for plugin in CLAUDE['plugins']])
    if CLAUDE['broken']:
        return False, 'boom'
    (CLAUDE['plugins'].add if arguments[0] == 'install' else CLAUDE['plugins'].discard)(name)
    return True, ''


pack_fetch._claude_plugin = fake_claude
pack_fetch._claude_binary = lambda: 'claude'
plugin_fetch = (
    'fetch:\n  kind: claude-plugin\n  plugin: claude-security\n'
    '  marketplace: "anthropics/claude-plugins-official"\n'
)


def install_plugin_pack():
    shown = pack_install.soi(pack_zip('acme.plugin', TERMS + plugin_fetch), 'plugin.zip')
    return pack_install.cai(shown['staging_id'], shown['sha256'], license_ack=True)


done = install_plugin_pack()
check('claude-plugin fetch installs through Claude Code', done.get('ok') and CLAUDE['plugins'], done)
check('the uninstall dialog names the plugin', pack_install.ke_hoach_go('acme.plugin').get('claude_plugin') == 'claude-security@claude-plugins-official')
install_plugin_pack()  # an update of the pack: still ours
gone = asyncio.run(pack_install.go('acme.plugin'))
check('removing the pack removes the plugin it added', gone.get('ok') and not CLAUDE['plugins'], CLAUDE)

CLAUDE['plugins'].add('claude-security@claude-plugins-official')  # the owner's own
install_plugin_pack()
asyncio.run(pack_install.go('acme.plugin'))
check("a plugin the owner already had stays", bool(CLAUDE['plugins']), CLAUDE)

CLAUDE['plugins'].clear()
install_plugin_pack()
CLAUDE['broken'] = True
gone = asyncio.run(pack_install.go('acme.plugin'))
check('a plugin that will not go is reported with the command', 'claude plugin uninstall' in ' '.join(gone.get('errors') or []), gone)

# ---- 6. The consent screen ----
js = (Path(DASHBOARD) / 'packs.js').read_text(encoding='utf-8')
check('consent screen draws the licence box and the fetch notice', 'licenseBox(d.license_terms)' in js and 'fetchNotice(d.fetch)' in js)
check('Install is blocked until the licence box is ticked', "if (licenseTick && !licenseTick.checked)" in js)
check('the tick is sent to the server', 'license_ack: !!(licenseTick && licenseTick.checked)' in js)
route = (Path(SERVER) / 'routes' / 'packs.py').read_text(encoding='utf-8')
check('the route only counts a real true as consent', "license_ack = body.get('license_ack') is True" in route)

for pid in ('acme.licence', 'acme.cham', 'acme.plugin'):
    shutil.rmtree(packs.PACKS_DIR / pid, ignore_errors=True)
print()
if _failed:
    print(f'ĐỎ {len(_failed)} mục: ' + '; '.join(_failed[:4]))
    sys.exit(1)
print('Tất cả xanh.')
