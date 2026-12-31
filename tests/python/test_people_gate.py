"""A staff session opens /staff and nothing else: every real route of the app is tried.

    python tests/run.py people_gate      (no network, no engine)

The walk is over the app's own route table, so a route added tomorrow is covered the day it is added: unless
people_gate.STAFF_ROUTES names it, staff are refused. Each path is first tried against the gate with a stand-in
behind it (a hole then shows without running an owner's route), then against the whole app."""

from _paths import moi_route  # noqa: E402
import asyncio
import json
import os
import re
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-people-gate-')
os.environ.pop('NAOTA_REQUIRE_LOGIN', None)
os.environ.pop('NAOTA_ADMIN_PASSWORD', None)

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402
import app_guards  # noqa: E402
import config as c  # noqa: E402
import main  # noqa: E402
import people_gate as gate  # noqa: E402
import people_store as store  # noqa: E402

failures = []


def check(label, passed, detail=''):
    if not passed:
        failures.append(label)
    if not passed or not label.startswith('.'):
        print(f'{"ok  " if passed else "FAIL"} {label}{f"  [{detail}]" if detail and not passed else ""}')


_real_auth_enabled = c.auth_enabled


def set_password(on=True):
    """config.py refuses to lose a password by a plain write, so "no password" is played by the switch itself."""
    c.auth_enabled = _real_auth_enabled if on else (lambda cfg=None: False)


LOGIN = 'Trùm Bí Mật'   # must never reach a staff member
settings = c.read_settings()
digest, salt = c.hash_password('matkhauchu1')
settings['auth'] = {'username': LOGIN, 'password_hash': digest, 'salt': salt}
c.write_settings(settings)
OWNER = store.owner_actor()
person = store.invite(OWNER, 'Lan')
STAFF = store.accept_link(person['link']['token'], 'matkhaulan')
OWNER_COOKIE = c.new_session()

# ---- The route table --------------------------------------------------------------------------
METHODS = ('GET', 'POST', 'PUT', 'PATCH', 'DELETE')
paths, sockets = {}, set()
for route in moi_route(main.app):
    path = getattr(route, 'path', None)
    if not path:
        continue
    if 'WebSocket' in type(route).__name__:
        sockets.add(path)
    else:
        paths.setdefault(path, set()).update(getattr(route, 'methods', None) or METHODS)
check('the walk sees the whole app', len(paths) > 400 and len(sockets) >= 5, f'{len(paths)} {len(sockets)}')
listed = {(method, path) for method, path, _ in gate.STAFF_ROUTES}
real = {(method, path) for path, methods in paths.items() if gate.is_staff_path(path) for method in methods}
check('every staff route is listed and every listed one exists', listed == real, str(listed ^ real))


def filled(path):
    return re.sub(r'\{[^}]+\}', 'x1', path)


def is_public(path):
    return path in app_guards._AUTH_PUBLIC_EXACT or path.startswith(app_guards._AUTH_PUBLIC_PREFIX)


# One event loop for thousands of tries: on Windows each new loop costs a pair of sockets, and they run out.
LOOP = asyncio.new_event_loop()


# ---- The gate alone, with a stand-in behind it --------------------------------------------------
def through(path, method='GET', cookie='', kind='http', extra=()):
    """(status or close code, whether the stand-in behind the gate was reached)."""
    seen, sent = [], []

    async def behind(scope, receive, send):
        seen.append(scope['path'])

    async def send(message):
        sent.append(message)

    async def receive():
        return {'type': 'http.request', 'body': b''}

    headers = [(b'host', b'localhost'), *extra]
    if cookie:
        headers.append((b'cookie', cookie.encode()))
    scope = {'type': kind, 'path': path, 'headers': headers}
    if kind == 'http':
        scope['method'] = method
    LOOP.run_until_complete(gate.PeopleGate(behind)(scope, receive, send))
    first = sent[0] if sent else {}
    return first.get('status') or first.get('code'), bool(seen)


staff_cookie = f'a=1; naota_staff={STAFF}'
closed = [path for path in paths if not is_public(path) and not gate.is_staff_path(path)]
for gate_on in (True, False):
    set_password(gate_on)
    state = 'password set' if gate_on else 'no password'
    holes = [(m, p) for p in closed for m in METHODS if through(filled(p), m, staff_cookie)[1]]
    check(f'staff reach none of {len(closed)} owner paths ({state})', not holes, str(holes[:8]))
    holes = [p for p in closed if through(filled(p), 'POST', staff_cookie, extra=[(b'authorization', b'Bearer nts_x')])[1]]
    check(f'an API token beside the staff cookie opens nothing ({state})', not holes, str(holes[:8]))
    holes = [p for p in sorted(sockets) if through(filled(p), cookie=staff_cookie, kind='websocket')[1]]
    check(f'staff open none of {len(sockets)} sockets ({state})', not holes, str(holes))
    holes = [p for p in ('/zzz', '/people', '/people/api/users', '/openapi.json', '/STAFF/api/state', '//staff', '/reminders')
             if through(p, 'POST', staff_cookie)[1]]
    check(f'unknown and look-alike paths stay closed ({state})', not holes, str(holes))
set_password()
check('an owner session beside a staff one still works',
      through('/sessions', 'GET', f'naota_staff={STAFF}; naota_session={OWNER_COOKIE}')[1])
check('the front page sends staff to theirs, and only them', through('/', cookie=staff_cookie) == (303, False)
      and through('/')[1] and through('/', cookie=f'naota_staff={STAFF}; naota_session={OWNER_COOKIE}')[1])
check('nobody else is touched', through('/sessions')[1] and through('/sessions', cookie='naota_staff=wrong')[1])
check('the cookie is found behind a malformed one', not through('/sessions', cookie=f'b@d[=x; naota_staff={STAFF}')[1])

for method, template, is_open in gate.STAFF_ROUTES:
    path = filled(template)
    code, reached = through(path, method, extra=[(b'content-length', b'0')])
    check(f'.{method} {template} without a session', reached if is_open else (code == 401 and not reached), str(code))
check('a path under /staff/ that is not listed is refused', through('/staff/api/users', cookie=staff_cookie) == (404, False))
check('the wrong method is refused', through('/staff/api/state', 'POST', staff_cookie) == (404, False))
check('no staff socket', through('/staff/api/state', cookie=staff_cookie, kind='websocket') == (1008, False))
big = [(b'content-length', str(gate.JSON_MAX + 1).encode())]
check('a large body is refused by its size', through('/staff/api/tasks', 'POST', staff_cookie, extra=big)[0] == 413)
check('even before signing in', through('/staff/api/login', 'POST', extra=big)[0] == 413)
check('a body without a size is refused', through('/staff/api/tasks', 'POST', staff_cookie,
                                                  extra=[(b'transfer-encoding', b'chunked')])[0] == 411)
real_usage = gate.shutil.disk_usage
gate.shutil.disk_usage = lambda folder: type('Usage', (), {'free': gate.DISK_KEEP + 150 * gate.MB})
send_path, whole = '/staff/api/groups/g1/messages', [(b'content-length', str(100 * gate.MB).encode())]
check('an upload fits', through(send_path, 'POST', staff_cookie, extra=whole) == (None, True))
gate._arriving['bytes'] = 100 * gate.MB
check('not beside another one still arriving, words do', through(send_path, 'POST', staff_cookie, extra=whole) == (507, False)
      and through(send_path, 'POST', staff_cookie, extra=[(b'content-length', b'900')])[1])
gate._arriving['bytes'] = 0
gate.shutil.disk_usage = lambda folder: type('Usage', (), {'free': gate.DISK_FLOOR})
check('a full disk takes nothing more', through('/staff/api/tasks', 'POST', staff_cookie, extra=[(b'content-length', b'900')]) == (507, False))
check('but can be read, and signed in to', through('/staff/api/state', cookie=staff_cookie)[1]
      and through('/staff/api/login', 'POST', extra=[(b'content-length', b'50')])[1] and gate._arriving['bytes'] == 0)
gate.shutil.disk_usage = real_usage
set_password(False)
check('without an owner password staff are out', through('/staff/api/state', cookie=staff_cookie) == (401, False))
set_password()

# ---- The whole app ------------------------------------------------------------------------------
if not failures:   # a hole above must not run an owner's route here
    tc = TestClient(main.app, base_url='http://localhost:7777')
    tc.cookies.set('naota_staff', STAFF)
    bad = []

    async def try_all():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url='http://localhost:7777',
                                     cookies={'naota_staff': STAFF}) as everywhere:
            for path in closed:
                for method in sorted(paths[path] & set(METHODS)):
                    reply = await everywhere.request(method, filled(path))
                    if reply.status_code != 403:
                        bad.append((method, path, reply.status_code))

    LOOP.run_until_complete(try_all())
    check('the whole app answers 403 on every owner route', not bad, str(bad[:8]))
    for path in sorted(sockets):
        try:
            with tc.websocket_connect(filled(path)):
                bad.append(path)
        except WebSocketDisconnect:
            pass
    check('and on every socket', not bad, str(bad))

    # Public paths answer a staff session exactly as they answer a stranger.
    stranger = TestClient(main.app, base_url='http://localhost:7777')
    status = tc.get('/auth/status').json()
    check('the owner sign-in page does not take staff for the owner', status['authed'] is False
          and not status['username'] and not status['totp_recovery_left'])
    check('the hub needs its own key', tc.post('/hub/mcp', json={}).status_code == stranger.post('/hub/mcp', json={}).status_code
          and tc.post('/hub/mcp', json={}).status_code in (401, 403))
    check('a staff token is no owner token', c.valid_session(STAFF) is False)
    check('nor the other way round', store.user_of_session(OWNER_COOKIE) is None)
    as_owner = TestClient(main.app, base_url='http://localhost:7777')
    as_owner.cookies.set('naota_session', STAFF)
    check('the staff token in the owner cookie is refused', as_owner.get('/people/api/users').status_code == 401)

    check('staff read their own state', tc.get('/staff/api/state').json()['me']['name'] == 'Lan')
    check('a foreign page cannot act for them', tc.post('/staff/api/notices/read', headers={'origin': 'https://xau.example'}).status_code == 403)
    page = tc.get('/staff')
    check('the page carries no data and cannot be framed', page.status_code == 200 and 'Lan' not in page.text
          and "frame-ancestors 'none'" in page.headers['content-security-policy'])

    owner = TestClient(main.app, base_url='http://localhost:7777')
    owner.cookies.set('naota_session', OWNER_COOKIE)
    check('the owner sees the list', [u['name'] for u in owner.get('/people/api/users').json()['users']] == ['Lan'])
    token = c.create_api_token('t', 'full')
    raw = token['token']
    by_token = TestClient(main.app, base_url='http://localhost:7777', headers={'authorization': 'Bearer ' + raw})
    answer = by_token.post('/people/api/users', json={'name': 'X'})
    check('an API token cannot make accounts', answer.status_code == 403, f'{answer.status_code} {answer.text[:200]}')
    check('login cannot be turned off while staff exist',
          TestClient(main.app, base_url='http://localhost:7777', client=('127.0.0.1', 5000), cookies={'naota_session': OWNER_COOKIE})
          .post('/auth/disable', data={'password': 'matkhauchu1'}).status_code == 409)

    # ---- The owner's sign-in name, in everything /staff answers
    lan = store.user_of_session(STAFF)
    mate = store.invite(OWNER, 'Minh')
    room = store.create_group(OWNER, 'Kho', [lan['id'], mate['id']], lead=lan['id'])
    said = store.send(OWNER, room, 'chủ dặn @lan', files=[{'id': 'f' + '1' * 32, 'name': 'a.txt', 'size': 1, 'image': ''}])
    store.files_dir().mkdir(exist_ok=True)
    (store.files_dir() / ('f' + '1' * 32)).write_bytes(b'1')
    store.send(lan, room, 'dạ @chu', reply_to=said)
    job = store.create_task(OWNER, {'title': 'Đếm kho', 'group_id': room, 'assignee': lan['id']})
    store.create_task(lan, {'title': 'Ký giấy', 'group_id': room, 'assignee': 'owner'})
    ids = {'token': mate['link']['token'], 'group_id': room, 'user_id': mate['id'], 'message_id': str(said),
           'file_id': 'f' + '1' * 32, 'task_id': job}
    bodies = {'/login': {'username': LOGIN, 'password': 'saisaisai'}, '/tasks': {'title': 'x', 'group_id': room, 'assignee': 'owner'},
              '/mute': {'muted': False}, '/read': {'upto': 1}, '/members': {'user_id': mate['id']}, '/tasks/{task_id}': {'status': 'doing'},
              '/groups/{group_id}': {'name': 'Kho 2'}, '/password': {'current': 'sai', 'new': 'matkhaumoi'}}
    words = {store.fold(LOGIN), re.sub('[^a-z0-9]', '', store.fold(LOGIN))}
    leaks, codes, heard = [], {}, ''
    asked = [row for row in gate.STAFF_ROUTES if row[1] != '/staff/api/logout']
    for lang in ('vi', 'en'):
        tc.cookies.set('naota_lang', lang)
        for method, template, _open in [row for row in asked if row[0] == 'GET'] + asked:
            path = re.sub(r'\{(\w+)\}', lambda m: ids[m[1]], template) + ('?q=chu' if template.endswith('/search') else '')
            tail = next((key for key in sorted(bodies, key=len, reverse=True) if template.endswith(key)), '')
            sent = {'data': {'text': '@' + LOGIN.split()[0]}} if (method, template[-9:]) == ('POST', '/messages') else (
                {} if method in ('GET', 'DELETE') else {'json': bodies.get(tail, {})})
            reply = tc.request(method, path, **sent)
            told = store.fold(json.dumps(reply.json(), ensure_ascii=False) if 'json' in reply.headers.get('content-type', '')
                              else reply.text) + store.fold(str(reply.headers))
            codes.setdefault((method, template), reply.status_code)
            heard += told
            if any(word in told for word in words):
                leaks.append((lang, method, template))
    check("no answer of /staff carries the owner's sign-in name", not leaks, str(leaks))
    quiet = [route for route, code in codes.items() if code >= 400 and not route[1].endswith(
        ('/login', '/password', '/link/{token}', '/messages/{message_id}'))]
    check('and the walk got real answers', not quiet and '"name": "chu"' in heard and '"name": "owner"' in heard, str(codes))
    tc.cookies.delete('naota_lang')

    owner.post(f"/people/api/users/{person['id']}/lock", json={'locked': True})
    check('a lock ends the open session at once', tc.get('/staff/api/state').status_code == 401)
    check('and the password no longer signs in',
          stranger.post('/staff/api/login', json={'username': 'lan', 'password': 'matkhaulan'}).status_code == 401)
    owner.post(f"/people/api/users/{person['id']}/lock", json={'locked': False})
    signed = stranger.post('/staff/api/login', json={'username': 'LAN ', 'password': 'matkhaulan'})
    cookie = signed.headers.get('set-cookie', '')
    check('unlocked, they sign in again', signed.status_code == 200 and 'HttpOnly' in cookie and 'samesite=lax' in cookie.lower(), cookie)

print(json.dumps({'failed': failures}, ensure_ascii=False))
raise SystemExit(1 if failures else 0)
