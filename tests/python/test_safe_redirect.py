"""A key sent through urllib never follows a redirect to another server.

    python tests/run.py safe_redirect

Plain `urllib.request.urlopen` copies `Authorization` onto the redirected request, wherever it
points. `safe_redirect.open_credentialed` keeps headers on the same origin (and a same-host
http -> https upgrade) and strips everything but Accept/User-Agent elsewhere. Two local HTTP
servers stand in for the gateway and a foreign host; no outside network is used.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import email.message
import http.server
import io
import os
import pathlib
import socket
import sys
import threading
import urllib.error
import urllib.request
import urllib.response

import safe_redirect  # noqa: E402

_fails = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _fails.append(name)


SEEN = {}


def _server(name, redirect_to=None):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            SEEN[name] = {k.lower(): v for k, v in self.headers.items()}
            if redirect_to and self.path == '/start':
                self.send_response(302)
                self.send_header('Location', redirect_to() + '/landed')
                self.end_headers()
                return
            body = b'{}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


foreign = _server('foreign')
foreign_url = f'http://localhost:{foreign.server_port}'  # another host name: another origin
gateway = _server('gateway', redirect_to=lambda: foreign_url)
gateway_url = f'http://127.0.0.1:{gateway.server_port}'
same = _server('same', redirect_to=lambda: f'http://127.0.0.1:{same.server_port}')
same_url = f'http://127.0.0.1:{same.server_port}'


def _req(url):
    return urllib.request.Request(
        url + '/start',
        headers={
            'Authorization': 'Bearer SECRET-KEY',
            'X-Api-Key': 'SECRET-2',
            'Accept': 'application/json',
            'User-Agent': 'naota',
        },
    )


# ---- the bug: stdlib urlopen re-sends the key to the other server ----
SEEN.clear()
with urllib.request.urlopen(_req(gateway_url), timeout=5) as r:
    r.read()
check(
    'plain urlopen leaks the key (shows why this module exists)',
    SEEN.get('foreign', {}).get('authorization') == 'Bearer SECRET-KEY',
)

# ---- the fix ----
SEEN.clear()
with safe_redirect.open_credentialed(_req(gateway_url), timeout=5) as r:
    check('cross-origin redirect still followed', r.status == 200)
check(
    'first hop carries the key', SEEN.get('gateway', {}).get('authorization') == 'Bearer SECRET-KEY'
)
hdrs = SEEN.get('foreign', {})
check('Authorization dropped on the other server', 'authorization' not in hdrs)
check('custom key header dropped too', 'x-api-key' not in hdrs)
check('Accept kept', hdrs.get('accept') == 'application/json')
check('User-Agent kept', hdrs.get('user-agent') == 'naota')

SEEN.clear()
with safe_redirect.open_credentialed(_req(same_url), timeout=5) as r:
    r.read()
check(
    'same-origin redirect keeps the key',
    SEEN.get('same', {}).get('authorization') == 'Bearer SECRET-KEY',
)

# ---- origin rules ----
o = safe_redirect.same_origin_or_upgrade
check('same origin', o('https://a.example/x', 'https://a.example:443/y'))
check('http -> https same host allowed', o('http://a.example/x', 'https://a.example/y'))
check('https -> http refused', not o('https://a.example/x', 'http://a.example/y'))
check('other host refused', not o('https://a.example/x', 'https://b.example/y'))
check('other port refused', not o('https://a.example/x', 'https://a.example:8443/y'))
check(
    'http upgrade on a custom port refused', not o('http://a.example:8080/x', 'https://a.example/y')
)
check('malformed port refused', not o('https://a.example/x', 'https://a.example:bad/y'))
check('host case and trailing dot ignored', o('https://A.Example./x', 'https://a.example/y'))

for old, new, want in [
    ('HTTP://A.Example/x', 'http://a.example/y', True),
    ('http://a.example:80/x', 'https://a.example:443/y', True),
    ('http://a.example/x', 'https://a.example:8443/y', False),
    ('https://a.example/x', 'https://sub.a.example/y', False),
    ('http://127.0.0.1/x', 'http://localhost/y', False),
    ('http://[::1]/x', 'http://[::1]:80/y', True),
    ('https://bücher.example/', 'https://xn--bcher-kva.example/', False),
    ('https://a.example/x', 'https://u:p@a.example/y', True),
    ('https://a.example/x', 'https://a.example@b.example/y', False),
    ('https://a.example/x', 'https://a.example:0/y', False),
    ('https://a.example/x', '/relative', False),
    ('https://a.example/x', '', False),
    ('https://a.example/x', None, False),
    ('https://a.example/x', 'https://[a.example/y', False),
    ('https://a.example/x', 'https://a.example\\@b.example/y', False),
    ('https://a.example/x', 'https://a.exam\tple/y', False),
    ('https://a.example/x', 'https://a%2eexample/y', False),
    ('', '', False),
    (None, None, False),
    ('ftp://a.example/x', 'ftp://a.example/x', False),
    ('file:///x', 'file:///x', False),
]:
    check(f'origin rule {old!r} -> {new!r}', o(old, new) is want)

# ---- the rest of the redirect rules, on servers that write down what they get ----
KEY = 'Bearer ' + 'SECRET' + '-KEY'
LOG = []  # (server, method, path, headers, body) in order
PLAN = {}  # (server, path) -> (code, Location or None)


def _recorder(name, address='127.0.0.1'):
    class H(http.server.BaseHTTPRequestHandler):
        def _any(self):
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
            headers = {k.lower(): v for k, v in self.headers.items()}
            LOG.append((name, self.command, self.path, headers, body))
            code, location = PLAN.get((name, self.path), (200, None))
            self.send_response(code)
            if location is not None:
                self.send_header('Location', location)
            answer = b'' if self.command == 'HEAD' else f'{name} {code}'.encode()
            self.send_header('Content-Length', str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = _any

        def log_message(self, *a):
            pass

    class Server(http.server.ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ':' in address else socket.AF_INET

    srv = Server((address, 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


a_srv, b_srv = _recorder('a'), _recorder('b')
A = f'http://127.0.0.1:{a_srv.server_port}'
B = f'http://127.0.0.1:{b_srv.server_port}'


def send(url, plan=None, method='GET', data=None, headers=None, unredirected=None, timeout=5):
    """(status or the exception, body). LOG then holds every request that reached a server."""
    LOG.clear()
    PLAN.clear()
    PLAN.update(plan or {})
    headers = headers or {'Authorization': KEY}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    for k, v in (unredirected or {}).items():
        req.add_unredirected_header(k, v)
    before = (dict(req.headers), dict(req.unredirected_hdrs))
    try:
        with safe_redirect.open_credentialed(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()
    except Exception as err:
        return err, b''
    finally:
        if before != (req.headers, req.unredirected_hdrs):
            check("the caller's request is left alone", False)


def trail():
    """Which server was asked, and whether it got the key."""
    return [(name, headers.get('authorization') == KEY) for name, _m, _p, headers, _b in LOG]


send(A + '/', {('a', '/'): (302, B + '/x')})
check('chain A, B', trail() == [('a', True), ('b', False)])
send(A + '/', {('a', '/'): (302, B + '/x'), ('b', '/x'): (302, A + '/back')})
check(
    'chain A, B, A: no key when it comes back',
    trail() == [('a', True), ('b', False), ('a', False)],
)
send(A + '/', {('a', '/'): (302, '/other'), ('a', '/other'): (302, B + '/x')})
check('chain A, A, B', trail() == [('a', True), ('a', True), ('b', False)])

MANY = {
    'authorization': KEY,
    'X-Api-Key': KEY,
    'Cookie': KEY,
    'Host': 'by-hand.example',
    'X-Unknown': 'x',
    'ACCEPT': 'text/plain',
    'user-agent': 'naota',
}
send(
    A + '/',
    {('a', '/'): (302, 'next'), ('a', '/next'): (302, B + '/x')},
    headers=MANY,
    unredirected={'X-Apart': KEY},
)
check('three hops', [x[2] for x in LOG] == ['/', '/next', '/x'])
for hop in LOG[:2]:
    check(
        f'all headers sent to {hop[2]} of the same server',
        all(hop[3].get(k.lower()) == v for k, v in {**MANY, 'X-Apart': KEY}.items()),
    )
last = LOG[-1][3]
check('Accept goes along', last.get('accept') == 'text/plain')
check('User-Agent goes along', last.get('user-agent') == 'naota')
check(
    'nothing else goes to another server',
    set(last) <= {'accept', 'user-agent', 'host', 'connection', 'accept-encoding'}
    and last['host'] == B[len('http://') :]
    and KEY not in last.values(),
)
send(A + '/dir/', {('a', '/dir/'): (302, B.removeprefix('http:') + '/l')})
check('a Location without scheme is followed', LOG[-1][0] == 'b' and LOG[-1][2] == '/l')

for code in (301, 302, 303, 307, 308):
    plan = {('a', '/'): (code, '/l')}
    for method in ('GET', 'HEAD'):
        status, _ = send(A + '/', plan, method=method)
        check(f'{method} {code} followed', status == 200 and trail() == [('a', True)] * 2)
    status, body = send(
        A + '/',
        plan,
        method='POST',
        data=b'secret body',
        headers={'Authorization': KEY, 'Content-Type': 'text/plain', 'X-Other': '1'},
    )
    if code <= 303:
        after = LOG[-1]
        check(
            f'POST {code} becomes a GET without a body',
            status == 200
            and (after[1], after[2], after[4]) == ('GET', '/l', b'')
            and not {'content-length', 'content-type'} & set(after[3])
            and after[3].get('x-other') == '1',
        )
    else:
        check(
            f'POST {code} is not repeated',
            status == code and body == f'a {code}'.encode() and len(LOG) == 1,
        )
    for method in ('PUT', 'PATCH', 'DELETE'):
        status, _ = send(A + '/', plan, method=method, data=b'x')
        check(f'{method} {code} is not followed', status == code and len(LOG) == 1)

for target in (
    'file:///etc/passwd',
    'data:text/plain,x',
    'javascript:alert(1)',
    'gopher://127.0.0.1/',
    f'ftp://127.0.0.1:{b_srv.server_port}/x',
):
    status, _ = send(A + '/', {('a', '/'): (302, target)})
    check(f'Location {target} is refused', status == 302 and len(LOG) == 1)
for target in (
    'http://a:bad/',
    B.replace('//', '//u:p@') + '/',
    B.replace('//', '//u@') + '/',
    A.replace('//', '//u:p@') + '/x',
    'http://[bad/',
):
    status, _ = send(A + '/', {('a', '/'): (302, target)})
    check(f'Location {target} raises', isinstance(status, Exception) and len(LOG) == 1)
status, _ = send(A + '/', {('a', '/'): (302, None)})
check('a redirect without Location is an HTTPError', status == 302 and len(LOG) == 1)
status, _ = send(A + '/', {('a', '/'): (302, '/')})
check('a loop ends', status == 302 and len(LOG) < 20)
status, body = send(A + '/', {('a', '/'): (404, None)})
check('an error answer keeps its code and body', (status, body) == (404, b'a 404'))

for url in (
    pathlib.Path(__file__).resolve().as_uri(),
    'ftp://127.0.0.1/x',
    'data:text/plain,x',
    'http:///x',
    A.replace('//', '//u:p@') + '/x',
):
    status, _ = send(url)
    check(
        f'first address refused: {url[:20]}',
        isinstance(status, urllib.error.URLError) and not LOG and 'u:p' not in str(status),
    )


# ---- http and https on the default ports, without a network ----
def fake_hops(url, hops):
    """Send with a transport that answers from `hops`. Says for each request whether it had the key."""
    seen = []

    def answer(_handler, req):
        seen.append(req.get_header('Authorization') == KEY)
        location = hops.get(req.full_url)
        head = email.message.Message()
        if location:
            head['Location'] = location
        code = 302 if location else 200
        res = urllib.response.addinfourl(io.BytesIO(b''), head, req.full_url, code)
        res.msg = ''
        return res

    plain, tls = urllib.request.HTTPHandler, urllib.request.HTTPSHandler
    saved = plain.http_open, tls.https_open
    plain.http_open = tls.https_open = answer
    try:
        req = urllib.request.Request(url, headers={'Authorization': KEY})
        safe_redirect.open_credentialed(req).close()
    finally:
        plain.http_open, tls.https_open = saved
    return seen


up = {'http://a.example/1': 'https://a.example/2', 'https://a.example/2': 'https://a.example/3'}
check('http, https, https keep the key', fake_hops('http://a.example/1', up) == [True] * 3)
down = {'http://a.example/1': 'https://a.example/2', 'https://a.example/2': 'http://a.example/3'}
check('never back from https to http', fake_hops('http://a.example/1', down) == [True, True, False])

# ---- proxies ----
proxy = _recorder('proxy')
PROXY_VARS = ('http_proxy', 'HTTP_PROXY', 'https_proxy', 'HTTPS_PROXY')
drop = [n for n in os.environ if n.lower().endswith('_proxy') or n == 'REQUEST_METHOD']
saved_env = {n: os.environ.pop(n) for n in drop}
try:
    login = 'user:' + 'proxy' + 'pass'
    for n in PROXY_VARS:
        os.environ[n] = f'http://{login}@127.0.0.1:{proxy.server_port}'
    env = dict(os.environ)

    local = [(A, 'a'), (A.replace('127.0.0.1', 'LocalHost.'), 'a')]
    try:
        six = _recorder('six', '::1')
        local.append((f'http://[::1]:{six.server_port}', 'six'))
    except OSError:
        six = None
        print('skip IPv6 loopback: this computer has none')
    for url, name in local:
        status, _ = send(url + '/')
        check(f'{url} is reached without the proxy', status == 200 and trail() == [(name, True)])

    send('http://shop.invalid/x')
    check('another host uses the proxy', [x[0] for x in LOG] == ['proxy'])
    check('the proxy is told the full address', LOG[0][2] == 'http://shop.invalid/x')
    check('the proxy gets its login', LOG[0][3].get('proxy-authorization', '')[:6] == 'Basic ')
    send(A + '/', {('a', '/'): (302, 'http://shop.invalid/x')})
    check(
        'direct first, then the proxy without the key', trail() == [('a', True), ('proxy', False)]
    )
    send('http://shop.invalid/x', {('proxy', 'http://shop.invalid/x'): (302, A + '/y')})
    check('from the proxy to a direct hop', trail() == [('proxy', True), ('a', False)])
    check('no proxy login reaches a server', 'proxy-authorization' not in LOG[-1][3])
    send(A + '/', headers={'Proxy-Authorization': KEY})
    check('a proxy login set by hand reaches no server', 'proxy-authorization' not in LOG[0][3])

    os.environ['no_proxy'] = 'shop.invalid'
    status, _ = send('http://shop.invalid/x', timeout=2)
    check('no_proxy is respected', isinstance(status, Exception) and not LOG)
    del os.environ['no_proxy']
    check('the environment is left alone', env == dict(os.environ))
finally:
    for n in (*PROXY_VARS, 'no_proxy'):
        os.environ.pop(n, None)
    os.environ.update(saved_env)

for host, want in {
    'localhost': True,
    'x.localhost': True,
    '127.8.9.1': True,
    '::1': True,
    '::ffff:127.0.0.1': True,
    'localhost.example': False,
    'notlocalhost': False,
    '10.0.0.1': False,
    '::ffff:10.0.0.1': False,
    '128.0.0.1': False,
}.items():
    check(f'loopback {host}: {want}', safe_redirect._is_loopback(host) is want)

# ---- several threads at once ----
LOG.clear()
PLAN.clear()
PLAN[('a', '/go')] = (302, B + '/x')


def _one(i):
    req = urllib.request.Request(A + '/go', headers={'Authorization': KEY, 'User-Agent': f't{i}'})
    safe_redirect.open_credentialed(req, timeout=10).close()


threads = [threading.Thread(target=_one, args=(i,)) for i in range(12)]
for t in threads:
    t.start()
for t in threads:
    t.join()
check(
    'threads do not mix their headers',
    sorted(h['user-agent'] for n, _m, _p, h, _b in LOG if n == 'b')
    == sorted(f't{i}' for i in range(12))
    and all((h.get('authorization') == KEY) == (n == 'a') for n, _m, _p, h, _b in LOG),
)

for s in filter(None, (a_srv, b_srv, proxy, six)):
    s.shutdown()
for s in (foreign, gateway, same):
    s.shutdown()

if _fails:
    print(f'\n{len(_fails)} FAIL')
    sys.exit(1)
print('\nall ok')
