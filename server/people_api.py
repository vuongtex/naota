"""HTTP side of staff accounts: the staff pages under /staff and the owner's side under /people.

Both sides run the SAME handlers over people_store; what differs is who the caller is. Under /staff/api it is the
holder of the staff cookie, read again here after people_gate already did. Under /people/api it is the owner, behind
main's sign-in gate like every owner route, and by browser session only: an API token must not make accounts."""

from __future__ import annotations

import asyncio
import contextlib
import re
import secrets
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, List, NamedTuple, Optional
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

import config as cfgmod
import people_ai
import people_gate
import people_store as store
import security_log
from people_store import PeopleError
from routes import owner_auth

FILE_MAX = 25 * people_gate.MB
TICK_S = 20.0

_IMAGE_MARKS = ((b'\x89PNG\r\n\x1a\n', 'image/png'), (b'\xff\xd8\xff', 'image/jpeg'), (b'GIF87a', 'image/gif'),
                (b'GIF89a', 'image/gif'))
_PAGE_HEADERS = {
    'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
                               "form-action 'self'; frame-ancestors 'none'",
}


class PeopleDeps(NamedTuple):
    dashboard_path: Callable[[], Any]
    ai: people_ai.AiDeps


_wiring: dict = {}


# ---- Who is asking ----------------------------------------------------------------------------
def _staff(request: Request) -> dict:
    user = store.user_of_session(request.cookies.get(people_gate.COOKIE, '')) if people_gate.feature_open() else None
    if user is None:
        raise PeopleError(401, 'Bạn cần đăng nhập.', 'Please sign in.')
    return user


def _owner(request: Request) -> dict:
    if owner_auth._browser_session_refusal(request) is not None:
        raise PeopleError(403, 'Thao tác này phải đăng nhập bằng trình duyệt.',
                          'This action requires signing in from a browser.')
    return store.owner_actor()


async def _refused(_request, error: PeopleError) -> JSONResponse:
    return JSONResponse({'ok': False, 'error': error.text()}, status_code=error.status)


def _page() -> HTMLResponse:
    html = (Path(_wiring['deps'].dashboard_path()) / 'people.html').read_text(encoding='utf-8')
    return HTMLResponse(owner_auth._stamp_asset_keys(html, owner_auth._asset_fps(html), owner_auth._version()),
                        headers=_PAGE_HEADERS)


# ---- What both sides can do -------------------------------------------------------------------
def _image_type(path: Path) -> str:
    with path.open('rb') as handle:
        head = handle.read(16)
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'image/webp'
    return next((kind for mark, kind in _IMAGE_MARKS if head.startswith(mark)), '')


def _file_label(name) -> str:
    bare = re.split(r'[\\/]', str(name or ''))[-1]
    clean = ''.join(ch if ch.isprintable() and ch not in '<>:"|?*' else '_' for ch in bare).strip(' .')
    return clean[-120:] or 'file'


def _keep_uploads(uploads: list) -> list:
    """Write the attachments under random names. Any refusal removes what was already written."""
    if len(uploads) > store.FILES_MAX:
        raise store.invalid('Mỗi tin gửi được tối đa 10 tệp.', 'At most 10 files per message.')
    folder, kept = store.files_dir(), []
    folder.mkdir(parents=True, exist_ok=True)
    try:
        for upload in uploads:
            if shutil.disk_usage(folder).free < people_gate.DISK_KEEP:
                raise PeopleError(507, 'Máy chủ sắp hết chỗ, chưa nhận thêm tệp.', 'The server is nearly full.')
            item = {'id': 'f' + secrets.token_hex(16), 'name': _file_label(upload.filename), 'size': 0, 'image': ''}
            kept.append(item)
            target = folder / item['id']
            with target.open('wb') as handle:
                while chunk := upload.file.read(people_gate.MB):
                    item['size'] += len(chunk)
                    if item['size'] > FILE_MAX:
                        raise PeopleError(413, 'Mỗi tệp tối đa 25 MB.', 'Each file can be 25 MB at most.')
                    handle.write(chunk)
            item['image'] = _image_type(target)
        return kept
    except BaseException:
        _drop_uploads(kept)
        raise


def _drop_uploads(kept: list) -> None:
    for item in kept:
        with contextlib.suppress(OSError):
            (store.files_dir() / item['id']).unlink()


def _serve_file(actor: dict, file_id: str) -> FileResponse:
    """A picture shows in the page; anything else only downloads. Neither can run on this origin, where a page
    sent by one person would act with the session of whoever opens it."""
    found = store.file_for(actor, file_id)
    if not found['path'].is_file():
        raise store.missing()
    kind = 'inline' if found['image'] else 'attachment'
    return FileResponse(found['path'], media_type=found['image'] or 'application/octet-stream', headers={
        'Content-Disposition': f"{kind}; filename*=UTF-8''{quote(found['name'], safe='')}",
        'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'private, no-store',
        'Content-Security-Policy': "default-src 'none'; sandbox", 'Cross-Origin-Resource-Policy': 'same-origin'})


def _shared(api: APIRouter, who: Callable[[Request], dict]) -> None:
    Actor = Depends(who)

    @api.get('/state')
    def state(request: Request, rev: int = -1, actor: dict = Actor):
        now = store.rev()
        if rev == now:
            return {'ok': True, 'rev': now, 'same': True}
        return {'ok': True, 'rev': now, 'me': {**actor, 'owner': store.is_owner(actor)}, 'groups': store.groups(actor),
                'notices': store.notices(actor), 'ai': people_ai.offered()}

    @api.post('/notices/read')
    def notices_read(actor: dict = Actor):
        store.read_notices(actor)
        return {'ok': True}

    @api.get('/groups/{group_id}')
    def group(group_id: str, actor: dict = Actor):
        return {'ok': True, 'group': store.group_view(actor, group_id)}

    @api.patch('/groups/{group_id}')
    def rename(group_id: str, data: dict = Body(...), actor: dict = Actor):
        store.update_group(actor, group_id, name=data.get('name'))
        return {'ok': True}

    @api.post('/groups/{group_id}/mute')
    def mute(group_id: str, data: dict = Body(...), actor: dict = Actor):
        store.set_muted(actor, group_id, bool(data.get('muted')))
        return {'ok': True}

    @api.post('/groups/{group_id}/read')
    def read(group_id: str, data: dict = Body(...), actor: dict = Actor):
        store.mark_read(actor, group_id, _whole(data.get('upto')))
        return {'ok': True}

    @api.post('/groups/{group_id}/members')
    def member_add(group_id: str, data: dict = Body(...), actor: dict = Actor):
        store.add_member(actor, group_id, str(data.get('user_id') or ''))
        return {'ok': True}

    @api.delete('/groups/{group_id}/members/{user_id}')
    def member_out(group_id: str, user_id: str, actor: dict = Actor):
        store.remove_member(actor, group_id, user_id)
        return {'ok': True}

    @api.get('/groups/{group_id}/messages')
    def messages(group_id: str, before: int = 0, actor: dict = Actor):
        return {'ok': True, **store.messages(actor, group_id, before)}

    @api.post('/groups/{group_id}/messages')
    async def send(group_id: str, text: str = Form(''), reply_to: str = Form(''), model: str = Form(''),
                   files: Optional[List[UploadFile]] = File(None), actor: dict = Actor):
        def keep_and_send():
            view = store.group_view(actor, group_id)   # refuses before a byte is written
            kept = _keep_uploads([f for f in files or [] if f.filename])
            try:
                return view, store.send(actor, group_id, text, reply_to=_whole(reply_to) or None, files=kept)
            except BaseException:
                _drop_uploads(kept)
                raise

        view, message_id = await asyncio.to_thread(keep_and_send)
        note = ''
        if view['ai_on'] and people_ai.called(text):
            try:
                await people_ai.answer(actor, group_id, message_id, text, model)
            except PeopleError as refusal:
                note = refusal.text()   # the message itself went out
        return {'ok': True, 'id': message_id, 'note': note}

    @api.delete('/groups/{group_id}/messages/{message_id}')
    def message_out(group_id: str, message_id: int, actor: dict = Actor):
        store.remove_message(actor, group_id, message_id)
        return {'ok': True}

    @api.get('/groups/{group_id}/search')
    def search(group_id: str, q: str = '', actor: dict = Actor):
        return {'ok': True, 'messages': store.search(actor, group_id, q)}

    @api.get('/files/{file_id}')
    def file(file_id: str, actor: dict = Actor):
        return _serve_file(actor, file_id)

    @api.get('/tasks')
    def tasks(group: str = '', actor: dict = Actor):
        return {'ok': True, 'tasks': store.tasks(actor, group)}

    @api.post('/tasks')
    def task_new(data: dict = Body(...), actor: dict = Actor):
        return {'ok': True, 'id': store.create_task(actor, data)}

    @api.patch('/tasks/{task_id}')
    def task_edit(task_id: str, data: dict = Body(...), actor: dict = Actor):
        store.update_task(actor, task_id, data)
        return {'ok': True}


def _whole(value) -> int:
    try:
        return max(0, min(int(value), 1 << 60))
    except (TypeError, ValueError):
        return 0


# ---- Signing in as staff ------------------------------------------------------------------------
class _Brake:
    """Counts wrong tries per key and rests it for five minutes once there are too many."""

    REST_S = 300

    def __init__(self, limit: int):
        self.limit, self.tries = limit, {}

    def resting(self, key: str) -> bool:
        count, until = self.tries.get(key, (0, 0.0))
        return until > time.time()

    def fail(self, key: str) -> None:
        # A try that was already running, or one more against a resting name, must not end the rest.
        if self.resting(key):
            return
        if len(self.tries) > 5000:
            self.tries = {held: state for held, state in list(self.tries.items()) if state[1] > time.time()}
        count = self.tries.get(key, (0, 0.0))[0] + 1
        self.tries[key] = (0, time.time() + self.REST_S) if count >= self.limit else (count, 0.0)

    def clear(self, key: str) -> None:
        self.tries.pop(key, None)


_by_address, _by_name = _Brake(8), _Brake(20)
staff_api, owner_api, pages = APIRouter(prefix='/staff/api'), APIRouter(prefix='/people/api'), APIRouter()


def _signed_in(request: Request, token: str) -> JSONResponse:
    reply = JSONResponse({'ok': True})
    reply.set_cookie(people_gate.COOKIE, token, httponly=True, samesite='lax', path='/',
                     secure=owner_auth._cookie_secure(request), max_age=store.SESSION_IDLE_S)
    return reply


def _need_open() -> None:
    if not people_gate.feature_open():
        raise PeopleError(403, 'Chủ máy đang tắt đăng nhập cho nhân viên.', 'Staff sign-in is turned off.')


def _slow_down(address: str) -> None:
    if _by_address.resting(address):
        raise PeopleError(429, 'Quá nhiều lần sai, thử lại sau ít phút.', 'Too many tries, wait a few minutes.')


@pages.get('/staff')
def staff_page():
    return _page()


@pages.get('/staff/join/{token}')
def join_page(token: str):
    return _page()


@pages.get('/people')
def owner_page():
    return _page()


@staff_api.get('/link/{token}')
def link_info(token: str):
    _need_open()
    return {'ok': True, **store.link_state(token)}


@staff_api.post('/link/{token}')
def link_accept(token: str, request: Request, data: dict = Body(...)):
    _need_open()
    address = security_log.client_ip(request) or '?'
    _slow_down(address)
    try:
        return _signed_in(request, store.accept_link(token, str(data.get('password') or '')))
    except PeopleError as refusal:
        if refusal.status == 410:
            _by_address.fail(address)
        raise


@staff_api.post('/login')
def login(request: Request, data: dict = Body(...)):
    _need_open()
    address, name = security_log.client_ip(request) or '?', store.fold(data.get('username')).strip()[:60]
    _slow_down(address)
    token = '' if _by_name.resting(name) else store.sign_in(name, str(data.get('password') or ''))
    if not token:
        _by_address.fail(address)
        _by_name.fail(name)
        time.sleep(0.5)
        raise PeopleError(401, 'Sai tên đăng nhập hoặc mật khẩu.', 'Wrong username or password.')
    _by_address.clear(address)
    _by_name.clear(name)
    return _signed_in(request, token)


@staff_api.post('/logout')
def logout(request: Request):
    store.sign_out(request.cookies.get(people_gate.COOKIE, ''))
    reply = JSONResponse({'ok': True})
    reply.delete_cookie(people_gate.COOKIE, path='/')
    return reply


@staff_api.post('/password')
def password(request: Request, data: dict = Body(...), actor: dict = Depends(_staff)):
    address = security_log.client_ip(request) or '?'
    _slow_down(address)
    try:
        store.change_password(actor, request.cookies.get(people_gate.COOKIE, ''), str(data.get('current') or ''),
                              str(data.get('new') or ''))
    except PeopleError as refusal:
        if refusal.status == 403:
            _by_address.fail(address)
        raise
    return {'ok': True}


# ---- The owner's side -----------------------------------------------------------------------------
Owner = Depends(_owner)


@owner_api.get('/users')
def users(actor: dict = Owner):
    return {'ok': True, 'users': store.list_users(actor), 'password_set': cfgmod.auth_enabled(),
            'public': cfgmod.require_login()}


@owner_api.post('/users')
def user_new(data: dict = Body(...), actor: dict = Owner):
    if not cfgmod.auth_enabled():
        raise store.invalid('Bạn đặt mật khẩu cho máy này trước, rồi mới mời người được.',
                            'Set a password for this Naota first, then invite people.')
    return {'ok': True, **store.invite(actor, data.get('name'))}


@owner_api.post('/users/{user_id}/link')
def user_link(user_id: str, actor: dict = Owner):
    return {'ok': True, **store.reset_link(actor, user_id)}


@owner_api.post('/users/{user_id}/lock')
def user_lock(user_id: str, data: dict = Body(...), actor: dict = Owner):
    store.set_locked(actor, user_id, bool(data.get('locked')))
    return {'ok': True}


@owner_api.delete('/users/{user_id}')
def user_out(user_id: str, actor: dict = Owner):
    store.delete_user(actor, user_id)
    return {'ok': True}


@owner_api.get('/overview')
def overview(actor: dict = Owner):
    return {'ok': True, 'people': store.overview(actor)}


@owner_api.post('/groups')
def group_new(data: dict = Body(...), actor: dict = Owner):
    chosen = [str(item) for item in data.get('users') or []][:200]
    return {'ok': True, 'id': store.create_group(actor, data.get('name'), chosen, str(data.get('lead') or ''))}


@owner_api.delete('/groups/{group_id}')
def group_out(group_id: str, actor: dict = Owner):
    store.close_group(actor, group_id)
    return {'ok': True}


@owner_api.post('/groups/{group_id}/lead')
def group_lead(group_id: str, data: dict = Body(...), actor: dict = Owner):
    store.set_lead(actor, group_id, str(data.get('user_id') or ''), bool(data.get('lead')))
    return {'ok': True}


@owner_api.post('/groups/{group_id}/ai')
def group_ai(group_id: str, data: dict = Body(...), actor: dict = Owner):
    folder = data.get('folder')
    if folder is not None:
        folder = people_ai.checked_folder(str(folder))
    store.update_group(actor, group_id, ai_on=data.get('on'), ai_folder=folder)
    return {'ok': True}


@owner_api.get('/ai')
def ai_settings(actor: dict = Owner):
    return {'ok': True, **people_ai.settings_view()}


@owner_api.post('/ai')
def ai_save(data: dict = Body(...), actor: dict = Owner):
    people_ai.save_settings(data)
    return {'ok': True}


# ---- Reminders --------------------------------------------------------------------------------------
_tasks: set = set()


async def _tick_forever() -> None:
    while True:
        await asyncio.sleep(TICK_S)
        try:
            if await asyncio.to_thread(store.exists):
                await asyncio.to_thread(store.tick)
        except Exception as error:  # noqa: BLE001 - one bad tick must not end the reminders
            print(f'[people tick] {type(error).__name__}: {error}')


def register(app, deps: PeopleDeps) -> None:
    _wiring['deps'] = deps
    people_ai.configure(deps.ai)
    _shared(staff_api, _staff)
    _shared(owner_api, _owner)
    app.add_exception_handler(PeopleError, _refused)
    for router in (pages, staff_api, owner_api):
        app.include_router(router)

    @app.on_event('startup')
    async def _people_start():
        if await asyncio.to_thread(store.exists):
            await asyncio.to_thread(people_ai.clear_interrupted)
            await asyncio.to_thread(store.sweep_files)
        task = asyncio.create_task(_tick_forever())
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
