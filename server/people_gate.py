"""The outer door for staff sessions: whatever is not listed here is closed to them.

A staff member signs in on /staff and holds the cookie `naota_staff`, which no owner route accepts: the sign-in
gate and every WebSocket route only read `naota_session`. This ASGI layer adds two rules on top, for HTTP and
WebSocket alike, before anything else looks at the request:

1. A browser holding a live staff session and no owner session gets 403 on every path that is not public. It also
   covers what the owner's own gate does not: a machine whose password was lost (the gate is then off and any
   visitor would be the owner), an API token sent along, the calls allowed to tools on the same machine, and any
   route added later.
2. Under /staff/ only the routes in STAFF_ROUTES go on. A closed one needs a live session, checked before the body
   is read, so nobody without an account can make the server take in an upload.

The routes check again for themselves (people_api.py). tests/python/test_people_gate.py walks every route the
app really has."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import tempfile
from http.cookies import CookieError, SimpleCookie

import app_guards
import config as cfgmod
import localefmt
import people_store

COOKIE = 'naota_staff'
MB = 1024 * 1024
UPLOAD_MAX = 100 * MB
JSON_MAX = 64 * 1024
# Free space no staff request may eat into: uploads stop early, words and tasks only when the machine is in trouble.
DISK_KEEP, DISK_FLOOR = 2048 * MB, 256 * MB

# (method, path, open to people who have not signed in). Listing a route here is what lets staff reach it.
STAFF_ROUTES = (
    ('GET', '/staff', True),
    ('GET', '/staff/join/{token}', True),
    ('GET', '/staff/api/link/{token}', True),
    ('POST', '/staff/api/link/{token}', True),
    ('POST', '/staff/api/login', True),
    ('POST', '/staff/api/logout', True),
    ('POST', '/staff/api/password', False),
    ('GET', '/staff/api/state', False),
    ('POST', '/staff/api/notices/read', False),
    ('GET', '/staff/api/groups/{group_id}', False),
    ('PATCH', '/staff/api/groups/{group_id}', False),
    ('POST', '/staff/api/groups/{group_id}/mute', False),
    ('POST', '/staff/api/groups/{group_id}/read', False),
    ('POST', '/staff/api/groups/{group_id}/members', False),
    ('DELETE', '/staff/api/groups/{group_id}/members/{user_id}', False),
    ('GET', '/staff/api/groups/{group_id}/messages', False),
    ('POST', '/staff/api/groups/{group_id}/messages', False),
    ('DELETE', '/staff/api/groups/{group_id}/messages/{message_id}', False),
    ('GET', '/staff/api/groups/{group_id}/search', False),
    ('GET', '/staff/api/files/{file_id}', False),
    ('GET', '/staff/api/tasks', False),
    ('POST', '/staff/api/tasks', False),
    ('PATCH', '/staff/api/tasks/{task_id}', False),
)
_UPLOAD_PATH = '/groups/{group_id}/messages'


def _compiled(path: str):
    return re.compile(re.sub(r'\{\w+\}', r'[A-Za-z0-9_\\-]{1,80}', path) + r'\Z')


_TABLE = [(method, _compiled(path), is_open, path) for method, path, is_open in STAFF_ROUTES]


def is_staff_path(path: str) -> bool:
    return path == '/staff' or path.startswith('/staff/')


def feature_open() -> bool:
    """Staff may come in only while the owner has a password: without one, everybody is the owner."""
    return cfgmod.auth_enabled()


def cookie_of(headers, name: str) -> str:
    """One cookie from raw ASGI headers, '' when absent or malformed."""
    for key, value in headers or ():
        if key.lower() == b'cookie':
            jar = SimpleCookie()
            try:
                jar.load(value.decode('latin-1'))
            except CookieError:
                jar = SimpleCookie()
            if name in jar:
                return jar[name].value
            # SimpleCookie stops at the first cookie it dislikes; the one asked for may come later.
            for piece in value.decode('latin-1').split(';'):
                label, _, held = piece.strip().partition('=')
                if label == name:
                    return held.strip('"')
    return ''


def _header(scope, name: bytes) -> str:
    return next((value.decode('latin-1') for key, value in scope.get('headers') or () if key.lower() == name), '')


def _public(path: str) -> bool:
    """The paths anybody on the Internet may open. Those reserved for tools on this machine do not count."""
    return path in app_guards._AUTH_PUBLIC_EXACT or path.startswith(app_guards._AUTH_PUBLIC_PREFIX)


async def _refuse(scope, send, status: int, vi: str, en: str) -> None:
    if scope['type'] == 'websocket':
        await send({'type': 'websocket.close', 'code': 1008})
        return
    body = json.dumps({'ok': False, 'error': localefmt.chu(vi, en)}, ensure_ascii=False).encode('utf-8')
    await send({'type': 'http.response.start', 'status': status, 'headers': [
        (b'content-type', b'application/json; charset=utf-8'), (b'content-length', str(len(body)).encode()),
        (b'cache-control', b'no-store')]})
    await send({'type': 'http.response.body', 'body': body})


def _body_refusal(scope, limit: int):
    """The size is judged by its header, and the server never reads past that number."""
    if scope['method'] in ('GET', 'HEAD', 'DELETE'):
        limit = 0
    declared = _header(scope, b'content-length')
    if _header(scope, b'transfer-encoding') or (declared and not declared.isdigit()):
        return 411, 'Yêu cầu thiếu kích thước.', 'The request has no size.'
    if int(declared or 0) > limit:
        return 413, 'Tệp gửi lên lớn quá.', 'The upload is too large.'
    return None


_arriving = {'bytes': 0}   # declared size of the uploads being received; they sit in the temp folder until complete


def _room_for(size: int) -> bool:
    """Whether the disks can take this request beside those still arriving."""
    keep = DISK_KEEP if size > JSON_MAX else DISK_FLOOR
    free = min(shutil.disk_usage(folder).free for folder in (tempfile.gettempdir(), cfgmod.STATE_DIR))
    return free - _arriving['bytes'] - size >= keep


class PeopleGate:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] not in ('http', 'websocket'):
            await self.app(scope, receive, send)
            return
        path = scope.get('path') or ''
        if is_staff_path(path):
            await self._staff(scope, receive, send, path)
            return
        token = cookie_of(scope.get('headers'), COOKIE)
        if token and path == '/' and scope['type'] == 'http' and await asyncio.to_thread(self._only_staff, scope, token):
            # The dashboard would open as an empty frame full of refusals; send them to their own page.
            await send({'type': 'http.response.start', 'status': 303,
                        'headers': [(b'location', b'/staff'), (b'cache-control', b'no-store')]})
            await send({'type': 'http.response.body', 'body': b''})
            return
        if token and not _public(path) and await asyncio.to_thread(self._only_staff, scope, token):
            await _refuse(scope, send, 403, 'Tài khoản nhân viên không mở được phần này.',
                          'A staff account cannot open this.')
            return
        await self.app(scope, receive, send)

    @staticmethod
    def _only_staff(scope, token: str) -> bool:
        return (people_store.user_of_session(token) is not None
                and not cfgmod.valid_session(cookie_of(scope.get('headers'), 'naota_session')))

    async def _staff(self, scope, receive, send, path: str) -> None:
        entry = None
        if scope['type'] == 'http':
            entry = next((row for row in _TABLE if row[0] == scope['method'] and row[1].match(path)), None)
        if entry is None:
            await _refuse(scope, send, 404, 'Không tìm thấy.', 'Not found.')
            return
        _method, _pattern, is_open, template = entry
        if not is_open:
            token = cookie_of(scope.get('headers'), COOKIE)
            if not feature_open() or await asyncio.to_thread(people_store.user_of_session, token) is None:
                await _refuse(scope, send, 401, 'Bạn cần đăng nhập.', 'Please sign in.')
                return
        refusal = _body_refusal(scope, UPLOAD_MAX if template.endswith(_UPLOAD_PATH) else JSON_MAX)
        if refusal:
            await _refuse(scope, send, *refusal)
            return
        size = int(_header(scope, b'content-length') or 0)
        if not size or is_open:
            await self.app(scope, receive, send)
            return
        if not _room_for(size):
            await _refuse(scope, send, 507, 'Máy chủ sắp hết chỗ, chưa nhận thêm được.', 'The server is nearly full.')
            return
        _arriving['bytes'] += size
        try:
            await self.app(scope, receive, send)
        finally:
            _arriving['bytes'] -= size
