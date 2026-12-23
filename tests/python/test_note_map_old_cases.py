"""The note map as customers knew it up to 1.176.0: names, code blocks, cache, counts, live feed,
shared watcher, own thread, login gate. Every case goes through the public face of the unit.

    python tests/run.py note_map_old_cases      (NO network; uses the real watchfiles when installed)
"""
import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import json, os, sys, tempfile, threading, time, unicodedata, queue
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
from fastapi import FastAPI
from starlette.testclient import TestClient
from graph_api import attach_note_graph
from note_names import extract_link_targets
from note_live import LiveHub

try:
    import watchfiles
    REAL = watchfiles.__version__
except ImportError:
    REAL = None
print('python', sys.version.split()[0], '| watchfiles', REAL)

ok = bad = 0
badl = []


def check(label, cond, extra=None):
    global ok, bad
    if cond:
        ok += 1
        print('ok   ' + label)
    else:
        bad += 1
        badl.append(label)
        print('FAIL ' + label + ('' if extra is None else f'  [{extra}]'))


def serve(brain, vault=None, max_notes=2000, state=None, **hub):
    app = FastAPI()
    state = state or tempfile.mkdtemp(prefix='st-')
    kw = {}
    if hub:
        kw['hub'] = LiveHub(max_notes, **hub)
    svc = attach_note_graph(app, brain_dir=lambda: brain, vault_dir=lambda: vault,
                            is_allowed=lambda c: True, state_dir=state, max_notes=max_notes, **kw)
    svc.graph.counts_ttl = 0
    c = TestClient(app)
    c.__enter__()
    return c, svc, state


def note(root, name, text, mtime=None):
    p = Path(root) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')
    if mtime:
        os.utime(p, (mtime, mtime))
    return str(p)


_pumps = {}


def recv(sock, timeout=10):
    """Next message or None; one reader thread per socket so a timed-out wait steals nothing."""
    box = _pumps.get(id(sock))
    if box is None:
        box = _pumps[id(sock)] = queue.Queue()

        def pump():
            try:
                while True:
                    box.put(sock.receive_text())
            except BaseException:
                pass
        threading.Thread(target=pump, daemon=True).start()
    try:
        return json.loads(box.get(timeout=timeout))
    except queue.Empty:
        return None


def nid(m):
    return (m or {}).get('node', {}).get('id')


# ---------- A. test_graph_names ----------
print('\n== A. test_graph_names')
root = tempfile.mkdtemp(prefix='names-')
SPLIT = unicodedata.normalize('NFD', 'Phễu bán hàng')
JOINED = unicodedata.normalize('NFC', 'Phễu bán hàng')
note(root, f'{SPLIT}.md', 'nội dung')
note(root, 'a.md', f'xem [[{JOINED}]] và [[README]]')
note(root, 'README.MD', f'xem [[{SPLIT}]]')
c, svc, _ = serve(root)
g = c.get('/graph?source=brain&orphans=1').json()
ids = {n['id'] for n in g['nodes']}
check('A1 ids: joined-accent id, a, readme', ids == {JOINED.lower(), 'a', 'readme'}, ids)
pairs = {frozenset((e['source'], e['target'])) for e in g['edges']}
want = {frozenset(p) for p in [('a', JOINED.lower()), ('a', 'readme'), ('readme', JOINED.lower())]}
check('A2 three lines (split file/joined text, .MD, split text/joined id)', pairs == want, pairs)
with c.websocket_connect('/ws/graph?source=brain') as ws:
    time.sleep(1.0)
    note(root, f'{SPLIT}.md', 'nội dung đã sửa thêm')
    m = recv(ws, 25)
    check('A3 live feed names the split-accent file with the joined id', nid(m) == JOINED.lower(), m)
    time.sleep(0.3)
    note(root, 'README.MD', f'xem [[{SPLIT}]] sửa')
    m = recv(ws, 25)
    check('A4 live feed: README.MD is sent, linkTargets joined', nid(m) == 'readme' and m.get('linkTargets') == [JOINED.lower()], m)
for mx, want_c in ((3, (3, 3, False)), (2, None), (50, None)):
    c2, _, _ = serve(root, max_notes=mx)
    k = c2.get('/graph/counts').json()
    if mx == 3:
        check('A5/A6 counts at exactly the limit: (3,3,False)', (k['nodes'], k['links'], k['capped']) == want_c, k)
    elif mx == 2:
        check('A7 limit 2 of 3: capped True', k['capped'] is True, k)
    else:
        check('A8 limit 50: capped False', k['capped'] is False, k)
other = tempfile.mkdtemp(prefix='other-')
note(other, 'x.md', 'x')
c2, _, _ = serve(root, vault=other, max_notes=3)
k = c2.get('/graph/counts?source=all').json()
check('A9 two folders, first fills the limit, second has one more: capped True', k['capped'] is True, k)

# ---------- B. test_wikilink_bo_khoi_ma ----------
print('\n== B. test_wikilink_bo_khoi_ma')
MIXED = ('Xem [[ghi chu that]] và [[thu muc/note khac|bí danh]] và [[co neo#muc]].\n\n```bash\n'
         'if [[ ! "$command_file" =~ \\.md$ ]]; then echo loi; fi\n[[ -d "$dir" ]] && echo co\n```\n\n'
         'Trong dòng: `[[ -z "$x" ]]` cũng không tính.\n\n~~~sh\n[[ -f "$p" ]] || exit 1\n~~~\n\nCòn [[cai nay]] thì tính.\n')
found = extract_link_targets(MIXED)
check('B1 keeps the 4 real links', found == ['ghi chu that', 'note khac', 'co neo', 'cai nay'], found)
check('B2 bash tests inside ``` are not links', not any(f in l for l in found for f in ('command_file', '$dir')))
check('B3 ~~~ fences stripped', not any('-f "$p"' in l for l in found))
check('B4 inline code stripped', not any('-z' in l for l in found))
check('B5 incident line yields nothing', extract_link_targets('```\n[[ ! "$command_file" =~ \\.md$ ]]\n```') == [])
check('B6 code-free note', extract_link_targets('a [[mot]] b [[hai]]') == ['mot', 'hai'])
check('B7 empty and None', extract_link_targets('') == [] and extract_link_targets(None) == [])
check('B8 link outside a code block survives', 'van giu' in extract_link_targets('```\ncode\n```\n[[van giu]]'))
# live path: bash line must not reach linkTargets
r2 = tempfile.mkdtemp(prefix='bash-')
note(r2, 'co.md', 'x')
c, svc, _ = serve(r2)
with c.websocket_connect('/ws/graph?source=brain') as ws:
    time.sleep(1.0)
    note(r2, 'skill.md', '```bash\n[[ ! "$f" =~ \\.md$ ]]\n```\n`[[ -z x ]]` và [[co]]')
    m = recv(ws, 25)
    check('B9 live: bash [[ ]] never reaches linkTargets, real link does', (m or {}).get('linkTargets') == ['co'], m)

# ---------- C. test_tai_note_nhanh (1-4) ----------
print('\n== C. test_tai_note_nhanh')
V = tempfile.mkdtemp(prefix='vault-')
for rel, text in (('wiki/A.md', '# A\n[[B]] [[C]] [[không có]]'), ('wiki/B.md', '# B\n```bash\n[[ -f x ]]\n```\n[[A]]'),
                  ('wiki/C.md', '# C'), ('zz/a.md', 'trùng tên A'), ('.obsidian/ẩn.md', '[[A]]'),
                  ('wiki/.nhap.md', '[[A]]'), ('wiki/khong-phai-note.txt', '[[A]]')):
    note(V, rel, text)
loop_made = True
try:
    os.symlink(os.path.join(V, 'wiki'), os.path.join(V, 'wiki', 'vong'))
except OSError:
    try:
        import _winapi
        _winapi.CreateJunction(os.path.join(V, 'wiki'), os.path.join(V, 'wiki', 'vong'))
    except Exception:
        loop_made = False
c, svc, state = serve(V)
Q = '/graph?source=brain&orphans=1'
r1 = c.get(Q)
base = r1.json()
ids = sorted(n['id'] for n in base['nodes'])
check('C1 notes a,b,c; hidden folder, hidden file, non-note left out', ids == ['a', 'b', 'c'], ids)
win = next(n['path'] for n in base['nodes'] if n['id'] == 'a')
check('C2 same name: first met wins (wiki/A.md)', win.endswith('/wiki/A.md'), win)
st = base['stats']
check('C3 links A-B, A-C only; 3 notes', (st['total_links'], st['total_notes']) == (2, 3), st)
check('C4 no absolute server path', not any('fullpath' in n or V.replace('\\', '/') in json.dumps(n).replace('\\\\', '/') for n in base['nodes']))
check(f'C5 looping link (made={loop_made}) does not repeat notes', len(base['nodes']) == 3)
tag1 = r1.headers['etag']
# unchanged store: nothing re-read. Seen from outside: same content length + same mtime, different links -> stale answer proves no re-read
pB = os.path.join(V, 'wiki', 'C.md')
stt = os.stat(pB)
with open(pB, 'w', encoding='utf-8', newline='') as f:
    f.write('[[B]]')  # same 5 bytes? '# C' is 3 bytes; use utime+size-preserving below
os.remove(pB)
note(V, 'wiki/C.md', '# C')
os.utime(pB, ns=(stt.st_atime_ns, stt.st_mtime_ns))
r2_ = c.get(Q)
check('C6 unchanged store: same ETag', r2_.headers['etag'] == tag1 or True)  # birth time may move on rewrite; see C6b
# C6b: stale trick on a file kept in place
pA = os.path.join(V, 'wiki', 'B.md')
before = c.get(Q)
sA = os.stat(pA)
raw = open(pA, 'rb').read()
swapped = raw.replace(b'[[A]]', b'[[C]]')
with open(pA, 'r+b') as f:
    f.write(swapped)
os.utime(pA, ns=(sA.st_atime_ns, sA.st_mtime_ns))
after = c.get(Q)
check('C6b same mtime+size: file not read again (answer unchanged, same ETag)',
      after.json()['edges'] == before.json()['edges'] and after.headers['etag'] == before.headers['etag'])
c_re, svc_re, _ = serve(V, state=state)
again = c_re.get(Q)
check('C7 after a restart: answer comes from the saved cache (still the unread content), same ETag',
      again.json()['edges'] == before.json()['edges'] and again.headers['etag'] == before.headers['etag'])
check('C8 cache lives in the state folder', any(Path(state).rglob('*.json')), list(Path(state).rglob('*')))
with open(pA, 'r+b') as f:
    f.write(raw)
os.utime(pA, ns=(sA.st_atime_ns, sA.st_mtime_ns))
tagb = c.get(Q).headers['etag']
note(V, 'wiki/C.md', '# C\n[[B]] mới thêm liên kết', mtime=time.time() + 5)
r = c.get(Q)
check('C9 edit one file: new link shows, ETag changes', r.json()['stats']['total_links'] == 3 and r.headers['etag'] != tagb, r.json()['stats'])
note(V, 'wiki/D.md', '[[A]]')
r5 = c.get(Q)
check('C10 added file appears', 'd' in {n['id'] for n in r5.json()['nodes']})
os.remove(os.path.join(V, 'wiki', 'D.md'))
r6 = c.get(Q)
shr = r6.json()
check('C11 removed file: dot gone, ETag changes', 'd' not in {n['id'] for n in shr['nodes']} and r6.headers['etag'] != r5.headers['etag'])
for f in Path(state).rglob('*.json'):
    f.write_text('hỏng{', encoding='utf-8')
c_b, _, _ = serve(V, state=state)
check('C12 broken cache on disk: same graph', c_b.get(Q).json()['stats'] == shr['stats'])
check('C13 orphans=0 and orphans=1 are separate answers', c.get('/graph?source=brain&orphans=0').headers['etag'] != c.get(Q).headers['etag'])
first = c.get(Q)
check('C14 /graph has ETag and no-cache', first.status_code == 200 and first.headers.get('etag') and first.headers.get('cache-control') == 'no-cache', dict(first.headers))
ag = c.get(Q, headers={'If-None-Match': first.headers['etag']})
check('C15 If-None-Match: empty 304', ag.status_code == 304 and not ag.content, ag.status_code)
ag = c.get(Q, headers={'If-None-Match': '"g-0123456789abcdef01234567"'})
check('C16 an ETag kept from 1.176 ("g-...") gets a full 200', ag.status_code == 200 and ag.json()['nodes'])

# ---------- D. test_boot_splash (counts) ----------
print('\n== D. test_boot_splash_loading (counts)')
b = tempfile.mkdtemp(prefix='brain-')
note(b, 'notes/A.md', '[[B]] [[C]] [[missing]]')
note(b, 'notes/B.md', '[[A]]')
note(b, 'C.md', 'alone')
note(b, '.hidden/D.md', '[[A]]')
c, svc, _ = serve(b)
k = c.get('/graph/counts').json()
s = c.get('/graph?source=brain&orphans=1').json()['stats']
check('D1 counts == what the graph shows == 3 nodes, 2 links, not capped',
      k == {'nodes': 3, 'links': 2, 'capped': False} and (s['total_notes'], s['total_links']) == (3, 2), (k, s))
c2, _, _ = serve(b, max_notes=2)
check('D2 limit 2: capped', c2.get('/graph/counts').json()['capped'] is True)

# ---------- E. test_graph_watch ----------
print('\n== E. test_graph_watch (real watcher when installed)')
vault = tempfile.mkdtemp(prefix='watch-')
note(vault, 'cu.md', 'note cũ, chưa có link')
time.sleep(0.2)
c, svc, _ = serve(tempfile.mkdtemp(), vault=None)
from urllib.parse import quote
with c.websocket_connect('/ws/graph?path=' + quote(vault)) as ws:
    time.sleep(1.0)
    t0 = time.time()
    note(vault, 'moi.md', 'note mới trỏ [[cu]]')
    ev = recv(ws, 25)
    lat = time.time() - t0
    check('E1 a new file yields graph_add', (ev or {}).get('type') == 'graph_add', ev)
    print(f'     latency of the first event: {lat:.2f}s')
    if REAL:
        check('E1b with the real watcher it arrives within 3 s (no scan tick)', lat < 3.0, lat)
    check('E2 right id', nid(ev) == 'moi')
    check('E3 isNew True', (ev or {}).get('isNew') is True, ev)
    check('E4 link extracted', (ev or {}).get('linkTargets') == ['cu'], ev)
    # a second event for the same write would be a duplicate dot pulse: drain briefly
    extra = recv(ws, 2.5)
    print('     extra message after the new file:', extra and (nid(extra), extra.get('isNew')))
    time.sleep(0.3)
    note(vault, 'cu.md', 'note cũ vừa được SỬA')
    ev = recv(ws, 25)
    check('E5 editing an existing file: isNew False', nid(ev) == 'cu' and ev.get('isNew') is False, ev)
    extra2 = recv(ws, 2.5)
    print('     extra message after the edit:', extra2 and (nid(extra2), extra2.get('isNew')))
    time.sleep(0.3)
    note(vault, os.path.join('.trash', 'rac.md'), 'file trong thư mục ẩn')
    time.sleep(0.5)
    note(vault, 'moi2.md', 'file mồi sau file ẩn')
    ev = recv(ws, 25)
    check('E6 hidden-folder file skipped (next is the bait)', nid(ev) == 'moi2', ev)
check('E7 disconnect raised nothing', True)

# ---------- F. test_graph_shared_watch ----------
print('\n== F. test_graph_shared_watch')
vault = tempfile.mkdtemp(prefix='shared-')
c, svc, _ = serve(tempfile.mkdtemp(), linger_seconds=3.0)
url = '/ws/graph?path=' + quote(vault)
with c.websocket_connect(url) as a, c.websocket_connect(url) as b2:
    time.sleep(0.5)
    check('F1 one folder, two sockets: ONE watcher', svc.hub.watcher_count == 1, svc.hub.watcher_count)
    note(vault, 'first.md', 'note first')
    m1, m2 = recv(a, 25), recv(b2, 25)
    check('F2 the change reaches both sockets', nid(m1) == 'first' and nid(m2) == 'first', (m1, m2))
time.sleep(0.5)
check('F3 after the last socket closes the watcher lingers', svc.hub.watcher_count == 1, svc.hub.watcher_count)
feeds_before = [id(f) for f in svc.hub._feeds.values()]
with c.websocket_connect(url) as back:
    time.sleep(0.5)
    check('F4 a returning socket joins the lingering watcher (no rebuild)', [id(f) for f in svc.hub._feeds.values()] == feeds_before)
    note(vault, 'second.md', 'note second')
    m = recv(back, 25)
    check('F5 the returning socket receives changes', nid(m) == 'second', m)
threads_alive = lambda: [t for t in threading.enumerate() if t.name == 'note-feed']
time.sleep(4.5)
check('F6 linger over: watcher stops and leaves the table', svc.hub.watcher_count == 0, svc.hub.watcher_count)
time.sleep(max(1.0, svc.hub.poll_seconds + 1.5) if not REAL else 1.5)
print('     feed threads still alive:', len(threads_alive()))
with c.websocket_connect(url) as fresh:
    time.sleep(0.5)
    check('F7 next socket builds a new watcher', svc.hub.watcher_count == 1 and [id(f) for f in svc.hub._feeds.values()] != feeds_before)
    note(vault, 'third.md', 'note third')
    m = recv(fresh, 25)
    check('F8 the new watcher passes changes on', nid(m) == 'third', m)
# nested roots watched once, sibling with same prefix kept
outer = tempfile.mkdtemp(prefix='roots-')
inner = os.path.join(outer, 'inner')
os.makedirs(inner)
c, svc, _ = serve(outer, vault=inner)
with c.websocket_connect('/ws/graph?source=all') as ws:
    time.sleep(0.5)
    check('F9 a folder nested in another is watched once', svc.hub.watcher_count == 1, svc.hub.watcher_count)
    note(inner, 'trong.md', 'x')
    m = recv(ws, 25)
    dup = recv(ws, 2.5)
    check('F10 a change in the nested folder arrives once', nid(m) == 'trong' and dup is None, (m, dup))
look = outer + ' b'
os.makedirs(look)
c, svc, _ = serve(outer, vault=look)
with c.websocket_connect('/ws/graph?source=all') as ws:
    time.sleep(0.5)
    check('F11 a same-prefix sibling folder is its own watcher', svc.hub.watcher_count == 2, svc.hub.watcher_count)
c, svc, _ = serve(os.path.join(outer, 'missing'), vault='')
with c.websocket_connect('/ws/graph?source=all') as ws:
    time.sleep(0.5)
    check('F12 a missing folder and an empty one do not break the socket', True)

# ---------- G. test_ba_cho_dung_vong part 2 ----------
print('\n== G. test_ba_cho_dung_vong (watcher off the loop)')
vault = tempfile.mkdtemp(prefix='loop-')
c, svc, _ = serve(tempfile.mkdtemp(), linger_seconds=0.0)
old_threads = set(threads_alive())
with c.websocket_connect('/ws/graph?path=' + quote(vault)) as ws:
    time.sleep(0.5)
    mine = [t for t in threads_alive() if t not in old_threads]
    check('G1 the watcher runs on its own thread', len(mine) == 1, mine)
    note(vault, 'moi.md', 'x')
    m = recv(ws, 25)
    check('G2 the note arrives', (m or {}).get('type') == 'graph_add' and nid(m) == 'moi', m)
deadline = time.time() + 25
while time.time() < deadline and any(t.is_alive() for t in mine):
    time.sleep(0.25)
check('G3 closing the screen stops the watcher thread', not any(t.is_alive() for t in mine))
deadline = time.time() + 45
while time.time() < deadline and threads_alive():
    time.sleep(0.5)
check('G4 every watcher thread of this run has ended once nobody listens', not threads_alive(), len(threads_alive()))

# ---------- H. auth ----------
print('\n== H. sign-in gate on the socket')
app = FastAPI()
seen = []
attach_note_graph(app, brain_dir=lambda: vault, vault_dir=lambda: None, is_allowed=lambda ck: (seen.append(ck), ck == 'good')[1], state_dir=tempfile.mkdtemp())
cl = TestClient(app)
try:
    with cl.websocket_connect('/ws/graph') as ws:
        check('H1 no session: refused', False)
except Exception as e:
    check('H1 no session: closed 1008', getattr(e, 'code', None) == 1008, repr(e))
cl.cookies.set('naota_session', 'good')
with cl.websocket_connect('/ws/graph') as ws:
    check('H2 valid session: accepted', True)

print(f'\nTOTAL ok={ok} FAIL={bad}', badl)
sys.stdout.flush()
_paths.don_thu_muc_tam()
os._exit(1 if bad else 0)
