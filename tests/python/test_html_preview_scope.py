"""What the preview of an .html file, and a shared .html page, may reach.

    python tests/run.py html_preview_scope

The page's script runs in a frame with no origin of its own, so it cannot use the owner's session.
But the dashboard writes the page's relative files into it, and whatever is in the page can be sent
elsewhere. So the server decides, file by file, what a page may get: `/files/raw?...&page=<page>`.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-prev-state-')
BRAINS = tempfile.mkdtemp(prefix='naota-prev-brains-')
os.environ['BRAINS_DIR'] = BRAINS
BRAIN = Path(BRAINS) / 'brain'
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 20
failed = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  [{detail}]'))
    if not passed:
        failed.append(label)


def put(rel, data=PNG):
    target = BRAIN / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8'))


for page in ('exports/shop/index.html', 'inbox/khach/from-customer.html', 'home.html',
             'memory/page.html', '.hidden/page.html', 'exports/shop/sub/deep.html'):
    put(page, '<!doctype html><p>x</p>')
for picture in ('exports/shop/img/a.png', 'exports/logo.png', 'attachments/b.png',
                'inbox/khach/other-customer.jpg', 'inbox/khach/mine/c.png', 'memory/d.png',
                '.hidden/e.png', 'exports/shop/.cache/f.png', 'private/id-card.png'):
    put(picture)
put('exports/shop/app.js', 'let a')
put('exports/shop/style.css', 'p{}')
put('exports/shop/subs.vtt', 'WEBVTT')
put('exports/shop/data.json', '{"n":1}')
put('exports/shop/notes.md', 'private')
put('memory/MEMORY.md', 'owner memory')
put('.grok/config.toml', 'token')
put('note.md', 'private')

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import share_render  # noqa: E402
import web_security  # noqa: E402

client = TestClient(main.app, base_url='http://localhost')


def preview(page, rel):
    asked = {'brain': str(BRAIN), 'path': rel, 'page': page}
    return client.get('/files/raw', params=asked).status_code


SHOP = 'exports/shop/index.html'
CUSTOMER = 'inbox/khach/from-customer.html'

# ---- kept as before -----------------------------------------------------------------------------
for rel in ('exports/shop/img/a.png', 'exports/shop/app.js', 'exports/shop/style.css',
            'exports/shop/subs.vtt', 'exports/logo.png', 'attachments/b.png'):
    check(f'a page of the owner still gets {rel}', preview(SHOP, rel) == 200, preview(SHOP, rel))
check('a page deeper down reaches ../style.css', preview('exports/shop/sub/deep.html', 'exports/shop/style.css') == 200)
check('a page at the brain root still gets pictures', preview('home.html', 'exports/logo.png') == 200)
check(
    'without a page, the owner opens any file as before',
    client.get('/files/raw', params={'brain': str(BRAIN), 'path': 'note.md'}).status_code == 200,
)

# ---- refused ------------------------------------------------------------------------------------
for rel in ('memory/MEMORY.md', 'note.md', '.grok/config.toml', 'exports/shop/notes.md',
            'exports/shop/data.json', 'memory/d.png', '.hidden/e.png', 'exports/shop/.cache/f.png',
            'inbox/khach/other-customer.jpg', 'private/id-card.png', '../../x.png'):
    check(f'a page gets no {rel}', preview(SHOP, rel) in (400, 403, 404), preview(SHOP, rel))
for rel in ('memory/MEMORY.md', 'memory/d.png', 'inbox/khach/other-customer.jpg'):
    check(f'nor does a page at the brain root get {rel}', preview('home.html', rel) == 403)
for rel in ('inbox/khach/other-customer.jpg', 'inbox/khach/mine/c.png', 'attachments/b.png',
            'exports/shop/app.js', 'memory/MEMORY.md'):
    check(f"a customer's page gets no {rel}", preview(CUSTOMER, rel) == 403, preview(CUSTOMER, rel))
check('a page in memory/ gets nothing', preview('memory/page.html', 'memory/d.png') == 403)
check('a page in a hidden folder gets nothing', preview('.hidden/page.html', '.hidden/e.png') == 403)
for page in ('', 'missing.html', 'note.md', '../../outside.html'):
    check(f'no real page ({page!r}), no file', preview(page, 'attachments/b.png') == 403)

link = BRAIN / 'exports/shop/link.png'
try:
    link.symlink_to(BRAIN / 'memory/d.png')
except OSError:
    print('skip  symlink (not allowed on this machine)')
else:
    check('a symlink counts as the file it points at', preview(SHOP, 'exports/shop/link.png') == 403)

def words(page, rel, lang='vi'):
    asked = {'brain': str(BRAIN), 'path': rel, 'page': page}
    return client.get('/files/raw', params=asked).json().get('error', '')


check('a refusal says where the file may be', 'attachments' in words(SHOP, 'private/id-card.png'), words(SHOP, 'private/id-card.png'))
check('... and a private page is told apart', 'inbox' in words(CUSTOMER, 'attachments/b.png'), words(CUSTOMER, 'attachments/b.png'))
check('a file that does not exist is missing, not refused', preview(SHOP, 'exports/shop/none.png') == 404, preview(SHOP, 'exports/shop/none.png'))

# ---- a page outside the brain (a project folder) --------------------------------------------------
project = Path(tempfile.mkdtemp(prefix='naota-prev-project-')).resolve()
(project / 'repo/.git').mkdir(parents=True)
(project / 'repo/pages').mkdir()
(project / 'repo/pages/about.html').write_text('<p>x</p>')
(project / 'repo/style.css').write_text('p{}')
(project / 'other.png').write_bytes(PNG)
from routes import notes_share  # noqa: E402

real_serve = main._safe_serve_path
main._safe_serve_path = lambda brain, rel: (project / rel).resolve()
page = 'repo/pages/about.html'
allowed = notes_share.preview_asset_allowed
check('a project page gets files of its project', allowed(str(BRAIN), page, project / 'repo/style.css'))
check('and none from outside it', not allowed(str(BRAIN), page, project / 'other.png'))
check('nor from the brain', not allowed(str(BRAIN), page, (BRAIN / 'attachments/b.png').resolve()))
main._safe_serve_path = real_serve

# ---- the frame itself -----------------------------------------------------------------------------
page_reply = client.get('/files/raw', params={'brain': str(BRAIN), 'path': CUSTOMER})
policy = page_reply.headers.get('content-security-policy', '')
check('an .html opened in its own tab is sandboxed', policy == share_render.CSP_HTML, policy)
check('and never gets the origin of Naota', 'allow-same-origin' not in policy and 'top-navigation' not in policy)
for gate in (True, False):
    refused = web_security.csrf_decision('POST', 'localhost:7777', 'null', gate)
    check(f'a write from a sandboxed page is refused (gate {gate})', bool(refused) and refused[0] == 403)
    refused = web_security.ws_decision('localhost:7777', 'null', gate)
    check(f'so is a WebSocket (gate {gate})', bool(refused) and refused[0] == 403)

# ---- share links ------------------------------------------------------------------------------------


def share(rel):
    return client.post('/share/create', json={'brain': str(BRAIN), 'path': rel}).json()['token']


def status(url):
    return client.get(url, follow_redirects=False).status_code


token = share(SHOP)
check('a shared app keeps its own files', status(f'/s/{token}/data.json') == 200 and status(f'/s/{token}/img/a.png') == 200)
for rel in ('../logo.png', '%2e%2e/logo.png', '..%2f..%2fnote.md', '.cache/f.png'):
    check(f'and gets no {rel}', status(f'/s/{token}/{rel}') in (307, 404), status(f'/s/{token}/{rel}'))
reply = client.get(f'/s/{token}/')
check('a shared page is sandboxed', reply.headers.get('content-security-policy') == share_render.CSP_HTML)
token = share(CUSTOMER)
check("a customer's page can be shared", status(f'/s/{token}/') == 200)
for url in (f'/s/{token}/other-customer.jpg', f'/s/{token}/asset?p=other-customer.jpg',
            f'/s/{token}/asset?p=/attachments/b.png'):
    check(f'but not the files beside it ({url.split("/", 3)[3]})', status(url) == 404, status(url))

print()
if failed:
    print(f'FAILED {len(failed)}: {failed}')
    sys.exit(1)
print('OK - test_html_preview_scope')
