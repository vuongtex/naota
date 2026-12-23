"""The note map as the app mounts it: main's three addresses, the shared compression and login layers,
data left by earlier releases, and the two browser-side guards. Real watcher when installed.

    python tests/run.py note_map_wiring      (NO network)
"""
from _paths import ROOT, SERVER, moi_route  # noqa: F401
import json, os, queue, re, sys, tempfile, threading, time, unicodedata
from pathlib import Path
from urllib.parse import quote

STATE = tempfile.mkdtemp(prefix='naota-notemap-')
os.environ.update(NAOTA_STATE_DIR=STATE, BRAINS_DIR=str(Path(STATE) / 'brains'), NAOTA_ALLOWED_HOSTS='testserver')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
fails = []
def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{extra}]' if extra and not cond else ''))
    if not cond: fails.append(name)

# data written by 1.176.0 (origin/main graph_builder) for some store, placed where that version kept it
OLD_CACHE = {"v": 2, "root": "C:\\x\\Vuon", "files": {"A.md": [1797989105123456700, 12, 1797989105, ["b"]], "B.md": [1797989105123456700, 0, 1797989105, []]}}
old_dir = Path(STATE, 'cache', 'graph'); old_dir.mkdir(parents=True)
(old_dir / '51bc614460d6ce9f33c2.json').write_text(json.dumps(OLD_CACHE), encoding='utf-8')

import main
from fastapi.testclient import TestClient
import wiki_recall
main.cfgmod.gate_active = lambda: False
V = Path(tempfile.mkdtemp(prefix='vault-'))
for rel, text in (('wiki/A.md', '[[B]] [[C]]'), ('wiki/B.md', '```bash\n[[ -f x ]]\n```\n[[A]]'), ('wiki/C.md', 'c')):
    (V / rel).parent.mkdir(parents=True, exist_ok=True); (V / rel).write_text(text, encoding='utf-8')
cl = TestClient(main.app)
Q = {'path': str(V), 'orphans': 1}
r = cl.get('/graph', params=Q, headers={'Accept-Encoding': 'gzip'})
check('/graph through main: 200, ETag, no-cache', r.status_code == 200 and r.headers.get('etag') and r.headers.get('cache-control') == 'no-cache', dict(r.headers))
check('graph data', (r.json()['stats']['total_notes'], r.json()['stats']['total_links']) == (3, 2), r.json()['stats'])
r2 = cl.get('/graph', params=Q, headers={'If-None-Match': r.headers['etag']})
check('304 with the ETag', r2.status_code == 304 and not r2.content, r2.status_code)
check('counts', cl.get('/graph/counts', params={'path': str(V)}).json() == {'nodes': 3, 'links': 2, 'capped': False})
for i in range(60):
    (V / 'lon').mkdir(exist_ok=True); (V / 'lon' / f'Ghi chú số {i}.md').write_text(f'[[Ghi chú số {(i + 1) % 60}]] ' + 'chữ ' * 50, encoding='utf-8')
big = cl.get('/graph', params=Q, headers={'Accept-Encoding': 'gzip'})
check('large answer is gzipped by the shared layer', big.headers.get('content-encoding') == 'gzip', dict(big.headers))
r3 = cl.get('/graph', params=Q, headers={'If-None-Match': big.headers['etag'], 'Accept-Encoding': 'gzip'})
check('304 still works for the gzipped answer', r3.status_code == 304, r3.status_code)
check('old 1.176 cache file left alone', (old_dir / '51bc614460d6ce9f33c2.json').exists() and json.loads((old_dir / '51bc614460d6ce9f33c2.json').read_text(encoding='utf-8')) == OLD_CACHE)
check('new cache lives under the state folder', any(Path(STATE, 'graph-cache').glob('*.json')))
check('wiki recall still gets link names', wiki_recall.extract_link_targets('[[Kho/Đất phèn#pH|đất]] `[[x]]`') == ['đất phèn'])
named = {(getattr(r, 'path', None), getattr(r, 'name', None)) for r in moi_route(main.app)}
check('the three addresses are mounted once each', {('/graph', 'graph'), ('/graph/counts', 'counts'), ('/ws/graph', 'live')} <= named
      and sum(1 for p, _ in named if p in ('/graph', '/graph/counts', '/ws/graph')) == 3, sorted(n for n in named if n[0] and 'graph' in n[0]))
check('the server stops the watchers when it shuts down', main.NOTE_MAP.close in main.app.router.on_shutdown)

# the dot keeps the day the note was made, also after a later edit (the replay of the brain growing)
made = time.time()
(V / 'wiki' / 'Sinh.md').write_text('[[A]]', encoding='utf-8')
later = made + 30 * 86400
os.utime(V / 'wiki' / 'Sinh.md', (later, later))
dot = next(n for n in cl.get('/graph', params=Q).json()['nodes'] if n['id'] == 'sinh')
if os.name == 'nt' or sys.platform == 'darwin':
    check('creation date survives an edit 30 days later', abs(dot['t'] - made) < 5, dot['t'] - made)
else:
    check('no creation date on this system: the edit date is used', abs(dot['t'] - later) < 5, dot['t'] - later)

box = queue.Queue()
with cl.websocket_connect('/ws/graph?path=' + quote(str(V)), headers={'host': '127.0.0.1'}) as ws:
    threading.Thread(target=lambda: [box.put(ws.receive_text()) for _ in range(9)], daemon=True).start()
    time.sleep(1)
    t0 = time.time(); (V / 'moi.md').write_text('[[A]]', encoding='utf-8')
    m = json.loads(box.get(timeout=25)); print('     latency %.2fs' % (time.time() - t0))
    check('live note through main', m['type'] == 'graph_add' and m['node']['id'] == 'moi' and m['isNew'] is True and m['linkTargets'] == ['a'], m)
    # a note that links to itself: the live message draws the same picture as a reload (no line to itself)
    split = unicodedata.normalize('NFD', 'Tự trỏ'); joined = unicodedata.normalize('NFC', 'tự trỏ')
    (V / (split + '.md')).write_text('[[' + unicodedata.normalize('NFC', 'Tự trỏ') + ']] [[A]] [[chưa có]]', encoding='utf-8')
    m = json.loads(box.get(timeout=25))
    check('a note linking to itself is not among its own link targets', m['node']['id'] == joined and m['linkTargets'] == ['a', 'chưa có'], m)
    reloaded = cl.get('/graph', params=Q).json()
    check('and the reloaded map agrees: no line from the dot to itself', not any(e['source'] == e['target'] for e in reloaded['edges'])
          and {'source': joined, 'target': 'a'} in reloaded['edges'], [e for e in reloaded['edges'] if joined in e.values()])
main.cfgmod.gate_active = lambda: True
main.cfgmod.valid_session = lambda s: s == 'tot'
try:
    with cl.websocket_connect('/ws/graph', headers={'host': '127.0.0.1'}):
        check('signed out: socket refused', False)
except Exception as e:
    check('signed out: socket closed 1008', getattr(e, 'code', None) == 1008, repr(e))

# The browser never links to a dot that does not exist (a lone note hidden from the map, a name without a note):
# one dangling line end used to stop the whole picture.
graph_js = (ROOT / 'dashboard' / 'graph.js').read_text(encoding='utf-8')
check('addOrUpdate collects the existing dot ids before linking', 'const existing = new Set(data.nodes.map((other) => other.id));' in graph_js)
check('a line end pointing at nothing is skipped', re.search(r'if \(!existing\.has\(targetId\)\) continue;', graph_js) is not None)
check('the page still asks the three addresses', "'/graph/counts?'" in (ROOT / 'dashboard' / 'brain-picker.js').read_text(encoding='utf-8')
      and '/ws/graph' in (ROOT / 'dashboard' / 'app.js').read_text(encoding='utf-8') and '/graph?' in graph_js)
print('FAIL %d' % len(fails) if fails else 'OK - all pass'); sys.stdout.flush()
import _paths; _paths.don_thu_muc_tam(); os._exit(1 if fails else 0)
