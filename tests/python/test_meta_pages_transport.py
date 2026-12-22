"""What the Facebook Pages plugin really puts on the wire, after every call went through `_send`.

    python tests/python/test_meta_pages_transport.py

Offline: httpx gets a MockTransport, nothing reaches Meta. For each helper the HTTP verb, the
host and path, where the token travels (query for GET/DELETE, form body for POST, the OAuth
header for rupload), the body encoding (form vs multipart vs a streamed file) and the timeout
are pinned. A transport failure, or a file that vanished before a Reel upload, must come back
as a Graph-style error dict and never raise into the tool.
"""

from _paths import ROOT  # noqa: E402  (also puts server/ on sys.path)

import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs

import httpx

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-metapages-wire-'))

PLUGIN_FILE = ROOT / 'system' / 'plugins' / 'meta-pages-graph' / 'plugin.py'
_spec = importlib.util.spec_from_file_location('meta_pages_wire', str(PLUGIN_FILE))
plugin = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plugin)

failed = []


def check(label, passed):
    print(f'{"ok  " if passed else "FAIL "}{label}')
    if not passed:
        failed.append(label)


RealClient = httpx.AsyncClient


def run_with(answer, coro_factory):
    """Run one coroutine with every AsyncClient wired to `answer`; returns (result, seen)."""
    seen = {}

    def handler(request):
        seen['method'] = request.method
        seen['url'] = request.url
        seen['headers'] = dict(request.headers)
        seen['body'] = request.read()
        return answer(request)

    class Mocked(RealClient):
        def __init__(self, *args, **kwargs):
            seen['timeout'] = kwargs.get('timeout')
            kwargs['transport'] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    httpx.AsyncClient = Mocked
    try:
        return asyncio.run(coro_factory()), seen
    finally:
        httpx.AsyncClient = RealClient


def ok_json(request):
    return httpx.Response(200, json={'id': '1_2', 'success': True})


# ---- GET: token in the query, no body ------------------------------------------------------
reply, seen = run_with(ok_json, lambda: plugin._get('123/feed', {'limit': 5}, 'PAGE_TOKEN'))
query = parse_qs(seen['url'].query.decode())
check('GET: verb', seen['method'] == 'GET')
check('GET: host and path', str(seen['url']).startswith(plugin.GRAPH + '/123/feed?'))
check('GET: token and params in the query', query == {'limit': ['5'], 'access_token': ['PAGE_TOKEN']})
check('GET: empty body', seen['body'] == b'')
check('GET: 30s timeout', seen['timeout'] == 30)
check('GET: JSON decoded', reply == {'id': '1_2', 'success': True})

# ---- POST: urlencoded form with the token, nothing in the query ----------------------------
reply, seen = run_with(
    ok_json, lambda: plugin._post('123/feed', {'message': 'Xin chào', 'link': 'https://a.b'}, 'TK')
)
form = parse_qs(seen['body'].decode())
check('POST: verb', seen['method'] == 'POST')
check('POST: no query string (token not in the URL)', seen['url'].query == b'')
check('POST: form encoded', seen['headers'].get('content-type') == 'application/x-www-form-urlencoded')
check(
    'POST: fields and token in the form',
    form == {'message': ['Xin chào'], 'link': ['https://a.b'], 'access_token': ['TK']},
)
check('POST: 30s timeout', seen['timeout'] == 30)

# ---- DELETE: token in the query ------------------------------------------------------------
reply, seen = run_with(ok_json, lambda: plugin._delete('1_2', 'TK'))
check('DELETE: verb', seen['method'] == 'DELETE')
check('DELETE: url', str(seen['url']) == plugin.GRAPH + '/1_2?access_token=TK')
check('DELETE: empty body', seen['body'] == b'')

# ---- multipart: a photo file plus form fields ----------------------------------------------
with tempfile.TemporaryDirectory() as folder:
    photo = Path(folder) / 'anh.jpg'
    photo.write_bytes(b'\xff\xd8JPEGDATA')
    reply, seen = run_with(
        ok_json,
        lambda: plugin._post_file('123/photos', photo, {'published': 'false'}, 'TK'),
    )
    ctype = seen['headers'].get('content-type', '')
    body = seen['body']
    check('multipart: verb POST', seen['method'] == 'POST')
    check('multipart: graph host', str(seen['url']) == plugin.GRAPH + '/123/photos')
    check('multipart: content type', ctype.startswith('multipart/form-data'))
    check('multipart: file bytes, field and name', b'JPEGDATA' in body and b'name="source"; filename="anh.jpg"' in body)
    check('multipart: image mime type', b'image/jpeg' in body)
    check('multipart: form fields and token in the body', b'name="published"' in body and b'name="access_token"' in body and b'TK' in body)
    check('multipart: long timeout', seen['timeout'] == 900)

    video = Path(folder) / 'clip.mp4'
    video.write_bytes(b'MP4DATA')
    reply, seen = run_with(
        ok_json,
        lambda: plugin._post_file('123/videos', video, {'title': 't'}, 'TK', base=plugin.GRAPH_VIDEO),
    )
    check('video file: graph-video host', str(seen['url']) == plugin.GRAPH_VIDEO + '/123/videos')

    # No files at all (video by file_url with no cover) still sends a valid form.
    reply, seen = run_with(
        ok_json, lambda: plugin._post_multipart('123/videos', {}, {'file_url': 'https://x/y.mp4'}, 'TK')
    )
    check(
        'multipart without files: plain form with token',
        parse_qs(seen['body'].decode()) == {'file_url': ['https://x/y.mp4'], 'access_token': ['TK']},
    )

    # ---- rupload: token only in the OAuth header, file streamed ---------------------------
    reply, seen = run_with(ok_json, lambda: plugin._rupload('V1', video, '', 'TK'))
    check('rupload file: POST to rupload', seen['method'] == 'POST' and str(seen['url']).startswith(plugin.RUPLOAD + '/V1'))
    check('rupload file: OAuth header', seen['headers'].get('authorization') == 'OAuth TK')
    check('rupload file: token not in the URL', b'TK' not in seen['url'].query)
    check('rupload file: body and size', seen['body'] == b'MP4DATA' and seen['headers'].get('file_size') == '7')
    check('rupload file: long timeout', seen['timeout'] == 900)

    reply, seen = run_with(ok_json, lambda: plugin._rupload('V1', None, 'https://cdn/v.mp4', 'TK'))
    check('rupload url: file_url header, empty body', seen['headers'].get('file_url') == 'https://cdn/v.mp4' and seen['body'] == b'')

    gone = Path(folder) / 'da-xoa.mp4'
    try:
        reply = asyncio.run(plugin._rupload('V1', gone, '', 'TK'))
        check('rupload: a vanished file is an error reply, not a raise', plugin._failed(reply))
    except Exception as exc:  # noqa: BLE001
        check(f'rupload: a vanished file is an error reply, not a raise ({type(exc).__name__})', False)

# ---- failures never raise ------------------------------------------------------------------


def boom(request):
    raise httpx.ConnectError('no route', request=request)


reply, _seen = run_with(boom, lambda: plugin._post('123/feed', {'message': 'x'}, 'TK'))
check('transport failure: Graph-style error', plugin._failed(reply) and 'ConnectError' in reply['error']['message'])


def html(request):
    return httpx.Response(502, text='<html>Bad gateway</html>')


reply, _seen = run_with(html, lambda: plugin._get('me/accounts', {}, 'TK'))
check('non-JSON reply: error with the status', plugin._failed(reply) and 'HTTP 502' in reply['error']['message'])

reply = asyncio.run(plugin._post_file('123/photos', '/khong/co/file.jpg', {}, 'TK'))
check('missing upload file: error reply', plugin._failed(reply))

if failed:
    print(f'\nFAIL - {len(failed)} test: {failed}')
    sys.exit(1)
print('\nOK - test_meta_pages_transport: tất cả pass')
