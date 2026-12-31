"""The private key box: the owner types a key or token into a box of the web chat, and the model works
with it knowing only its NAME.

Where a value goes:
- typed into the box (or the "Private keys" card) -> POST /private-keys/save -> encrypted in
  STATE_DIR/private_keys.json with the same Fernet key the connections use. Without encryption
  nothing is stored. A key of a service Naota has a connection for goes into that connection
  instead (mcp_store), and here only the link is kept.
- used by tool `naota_secret`: op=request (Naota sends the HTTP call itself). op=run (the value is in
  the environment of one child process) is off unless `run_enabled`. private_key_use.py holds both.
- never into a prompt, a tool result, a log, a saved answer or a notice: `hide` runs at those exits
  with private_key_mask.Masker.

Who may use it: only a turn the owner opened in the web chat (`refusal`). Everything is refused unless
the turn itself carries the mark `turn_mark` put there, so a new kind of turn starts out refused.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import threading
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

import localefmt
import private_key_mask
import secrets_store
import turn_context

FILE_NAME = 'private_keys.json'
MAX_VALUE = 8000
MAX_KEYS = 100
MAX_HOSTS = 6
TURN_FLAG = 'private_keys'  # extra key on the turn identity, as `assistant` and `bot_id` are

_NAME = re.compile(r'[A-Z][A-Z0-9_]{2,59}')
_HOST = re.compile(r'(?=.{4,200}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,61}')
_LOCAL_ENDINGS = ('.local', '.localhost', '.internal', '.lan', '.home', '.arpa', '.onion')
# Variables that change how a program starts or what it loads: never the name of a key.
_TAKEN_NAMES = re.compile(
    r'PATH|HOME|SHELL|USER|USERNAME|USERPROFILE|TEMP|TMP|TMPDIR|PWD|IFS|ENV|BASH.*|LD_.*|DYLD_.*|PS\d|'
    r'PYTHON.*|NODE_(OPTIONS|PATH|EXTRA.*)|PERL.*|RUBY(OPT|LIB)|JAVA_.*|GIT_.*|COMSPEC|PATHEXT|SYSTEMROOT|'
    r'WINDIR|APPDATA|LOCALAPPDATA|PROMPT_COMMAND|(HTTP|HTTPS|ALL|NO)_PROXY|SSL_.*|CURL_.*|REQUESTS_.*|'
    r'NAOTA_.*|LANG|LC_.*|EDITOR|PAGER'
)
_SECRET_FIELD = re.compile(r'key|token|secret|password|auth|service_account', re.I)

# Set while a message from an outside AI (Naota Gate) is handed to the chat.
FROM_OUTSIDE: ContextVar[bool] = ContextVar('naota_keys_from_outside', default=False)
# Engine name of the hub request being served: '' inside the server's own process.
HUB_ENGINE: ContextVar[str] = ContextVar('naota_keys_hub_engine', default='')


class KeyRefused(ValueError):
    """A refusal to show the owner."""


@dataclass
class PrivateKeyDeps:
    state_dir: Callable[[], Path]
    has_session: Callable[[Request], bool]
    # async (frame) -> None, to every open page
    publish: Optional[Callable[[dict], Awaitable[Any]]] = None
    # async (payload) -> {'ok', 'id', 'error'}: the same path as the Connections page
    connect_add: Optional[Callable[[dict], Awaitable[dict]]] = None
    connect_update: Optional[Callable[[dict], Awaitable[dict]]] = None
    after_connection_change: Optional[Callable[[], Any]] = None


def _say(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def _log(where: str, exc: BaseException) -> None:
    # The kind only: an exception text could quote what it choked on.
    print(f'[private keys] {where}: {type(exc).__name__}', file=sys.stderr)


# ---- checking what a model or the page sends ----


def clean_name(raw) -> str:
    """An environment-variable style name, or KeyRefused."""
    name = re.sub(r'[\s-]+', '_', str(raw or '').strip()).upper()
    if not _NAME.fullmatch(name) or _TAKEN_NAMES.fullmatch(name):
        raise KeyRefused(
            _say(
                'Tên khoá chỉ gồm chữ không dấu, số và gạch dưới, ví dụ SHOP_API_KEY.',
                'A key name uses plain letters, digits and underscores, for example SHOP_API_KEY.',
            )
        )
    return name


def clean_hosts(raw) -> list[str]:
    """Web addresses a key may be sent to: public domain names only."""
    items = re.split(r'[\s,;]+', raw) if isinstance(raw, str) else list(raw or [])
    hosts: list[str] = []
    for item in items:
        text = str(item or '').strip().lower().rstrip('.')
        if not text:
            continue
        text = re.sub(r'^https://', '', text).split('/', 1)[0]
        if text.endswith(':443'):
            text = text[:-4]
        if not _HOST.fullmatch(text) or text.endswith(_LOCAL_ENDINGS):
            raise KeyRefused(
                _say(f'Địa chỉ {text[:80]} không dùng được.', f'The address {text[:80]} cannot be used.')
            )
        if text not in hosts:
            hosts.append(text)
    if len(hosts) > MAX_HOSTS:
        raise KeyRefused(_say('Quá nhiều địa chỉ cho một khoá.', 'Too many addresses for one key.'))
    return hosts


def clean_value(raw) -> str:
    value = str(raw or '').strip()
    if not value:
        raise KeyRefused(_say('Bạn chưa dán khoá.', 'Paste the key first.'))
    if len(value) > MAX_VALUE or '\0' in value:
        raise KeyRefused(_say('Khoá này dài quá, không cất được.', 'This key is too long to store.'))
    if not private_key_mask.maskable(value):
        raise KeyRefused(
            _say(
                'Khoá này ngắn quá nên Naota không giấu kín được.',
                'This key is too short for Naota to keep hidden.',
            )
        )
    return value


# ---- connections ----


def usable_connector(connector_id: str) -> dict | None:
    """A catalog connector that signs in with keys typed into a form, or None."""
    import mcp_catalog

    entry = mcp_catalog.get(str(connector_id or '').strip()) or {}
    if (entry.get('auth') or {}).get('type') != 'apikey' or entry.get('needs_local_browser'):
        return None
    return None if mcp_catalog.is_api_gateway(entry) or not entry['auth'].get('fields') else entry


def connector_for(name: str) -> str:
    """The connector a key name belongs to (CLOUDFLARE_API_TOKEN -> cloudflare), or ''."""
    import mcp_catalog

    lead = name.replace('_', '-').lower() + '-'
    best = ''
    for entry in (mcp_catalog.load() or {}).values():
        cid = str(entry.get('id') or '')
        if cid and lead.startswith(cid + '-') and len(cid) > len(best) and usable_connector(cid):
            best = cid
    return best


def _fields_of(connector_id: str) -> list[dict]:
    entry = usable_connector(connector_id) or {}
    return [
        {
            'key': str(field.get('key') or ''),
            'label': str(field.get('label') or field.get('key') or ''),
            'optional': bool(field.get('optional')),
            'multiline': bool(field.get('multiline') or field.get('file')),
            'secret': bool(_SECRET_FIELD.search(str(field.get('key') or ''))),
        }
        for field in (entry.get('auth') or {}).get('fields') or []
    ]


# ---- the store ----


class KeyStore:
    def __init__(self, state_dir: Callable[[], Path]):
        self._dir = state_dir
        self._lock = threading.RLock()
        self._seen: Any = None
        self._masker = private_key_mask.Masker([])
        # Values replaced or deleted since start: a running turn may still hold one.
        self._old: dict[str, str] = {}

    @property
    def path(self) -> Path:
        return Path(self._dir()) / FILE_NAME

    def rows(self) -> list[dict]:
        try:
            saved = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return []
        rows = saved.get('keys') if isinstance(saved, dict) else None
        return [row for row in rows or [] if isinstance(row, dict) and row.get('name')]

    def _write(self, rows: list[dict]) -> None:
        import webpush

        webpush._write_json_atomic(self.path, {'version': 1, 'keys': rows}, private=True)

    def find(self, name: str) -> dict | None:
        return next((row for row in self.rows() if row['name'] == name), None)

    def value(self, name: str) -> str:
        """The value itself. Only private_key_use.py asks for it."""
        row = self.find(name) or {}
        return secrets_store.decrypt(row.get('value') or '') if row.get('value') else ''

    def put(self, name: str, **changes) -> dict:
        """Create or change a row; `value` is given in the clear and stored encrypted."""
        value = changes.pop('value', None)
        with self._lock:
            rows = self.rows()
            row = next((item for item in rows if item['name'] == name), None)
            if row is None:
                if len(rows) >= MAX_KEYS:
                    raise KeyRefused(_say('Đã cất quá nhiều khoá.', 'Too many keys are stored.'))
                row = {'id': uuid.uuid4().hex[:12], 'name': name, 'created': int(time.time())}
                rows.append(row)
            if value is not None:
                self._retire(row)
                try:
                    row['value'] = secrets_store.encrypt_required(value)
                except RuntimeError as exc:
                    raise KeyRefused(
                        _say(
                            'Máy này chưa mã hoá được nên Naota không cất khoá.',
                            'This computer cannot encrypt, so Naota does not store the key.',
                        )
                    ) from exc
            row.update(changes, updated=int(time.time()))
            self._write(rows)
            return row

    def remove(self, name: str) -> dict | None:
        with self._lock:
            rows = self.rows()
            row = next((item for item in rows if item['name'] == name), None)
            if row is not None:
                self._retire(row)
                self._write([item for item in rows if item is not row])
            return row

    def _retire(self, row: dict) -> None:
        old = secrets_store.decrypt(row.get('value') or '') if row.get('value') else ''
        if old:
            self._old[old] = row['name']

    def retire_value(self, name: str, value: str) -> None:
        if value:
            with self._lock:
                self._old[value] = name

    def _signature(self):
        import mcp_store

        marks: list[Any] = [str(self.path), len(self._old)]
        for path in (self.path, Path(mcp_store.STATE_DIR) / 'mcp_servers.json'):
            try:
                stat = path.stat()
                marks.append((stat.st_mtime_ns, stat.st_size))
            except OSError:
                marks.append(None)
        return tuple(marks)

    def masker(self) -> private_key_mask.Masker:
        if not self._old and not self.path.exists():
            return _EMPTY
        with self._lock:
            now = self._signature()
            if now != self._seen:
                self._masker = private_key_mask.Masker(self._secrets())
                self._seen = now
            return self._masker

    def _secrets(self) -> list[tuple[str, str]]:
        found = [(name, value) for value, name in self._old.items()]
        for row in self.rows():
            if row.get('value'):
                found.append((row['name'], secrets_store.decrypt(row['value'])))
            elif row.get('conn_id'):
                found += [(row['name'], value) for value in connection_values(row['conn_id'])]
        return found


_EMPTY = private_key_mask.Masker([])


def connection_values(conn_id: str) -> list[str]:
    import mcp_store

    fields = mcp_store.connection_secrets(conn_id) or {}
    return [str(value) for key, value in fields.items() if value and _SECRET_FIELD.search(str(key))]


# ---- hiding values at the exits ----

_box: Optional['KeyBox'] = None


def current() -> Optional['KeyBox']:
    return _box


def hide(value):
    """`value` (text, dict or list) with every key value replaced. Costs nothing without keys and
    never raises: a broken store must not silence an answer."""
    if _box is None:
        return value
    try:
        masker = _box.store.masker()
        return masker.data(value) if masker else value
    except Exception as exc:  # noqa: BLE001
        _log('hide', exc)
        return value


class StreamGuard:
    """Hides values in the live answer. A piece of text that may be the start of a value waits for
    the next piece, and is let go with the first frame that is not text."""

    def __init__(self):
        self._waiting: dict[str, tuple[str, dict]] = {}

    def frames(self, event: dict) -> list[dict]:
        if _box is None or not isinstance(event, dict):
            return [event]
        sid = str(event.get('session_id') or '')
        try:
            masker = _box.store.masker()
            if not masker and sid not in self._waiting:
                return [event]
            if event.get('type') == 'stream' and isinstance(event.get('content'), str):
                return self._stream(masker, sid, event)
            before = self._waiting.pop(sid, None)
            out = [{**before[1], 'content': masker.text(before[0])}] if before else []
            return out + [masker.data(event)]
        except Exception as exc:  # noqa: BLE001 - the answer must still arrive
            _log('stream', exc)
            return [event]

    def _stream(self, masker, sid: str, event: dict) -> list[dict]:
        before = self._waiting.pop(sid, None)
        text = (before[0] if before else '') + event['content']
        keep = masker.held(text)
        if keep and keep < 20000:
            self._waiting[sid] = (text[len(text) - keep :], event)
            text = text[: len(text) - keep]
        return [{**event, 'content': masker.text(text)}] if text else []


STREAM = StreamGuard()


# ---- who may use a key ----

_outside_messages: dict[str, list[str]] = {}  # chat -> what outside AIs put into its running turn


def note_outside_message(session_id: str, text: str) -> None:
    """An outside AI put a message into this chat while a turn runs: that turn may no longer use keys."""
    _outside_messages.setdefault(str(session_id or ''), []).append(str(text or '').strip())


def turn_mark(session_id: str, self_started: bool, words: str = '') -> bool:
    """For chat_socket, once per web chat turn: may this turn use private keys? `words` is what it
    answers: a message the last turn never read comes back as the next turn, still not the owner's."""
    left_over = _outside_messages.pop(str(session_id or ''), [])
    if any(text in str(words or '') for text in left_over):
        return False
    return bool(session_id) and not self_started and not FROM_OUTSIDE.get()


def refusal(turn: dict | None = None) -> str:
    """Why the running turn may not touch private keys, or ''."""
    turn = turn if turn is not None else turn_context.current()
    turn = turn or {}
    sid = str(turn.get('session_id') or '')
    own_turn = (
        turn.get(TURN_FLAG) is True
        and turn.get('kenh') == 'dashboard'
        and turn.get('la_chu') is True
        and sid
        and sid not in _outside_messages
        and not any(turn.get(key) for key in ('job', 'team_gate', 'execution', 'bot_id'))
    )
    if own_turn:
        return ''
    return (
        'ERROR: private keys work only in a turn the owner starts in the web chat. This is not one '
        '(background work, a bot, a scheduled job, another AI, or an engine that did not say which chat '
        'it serves). Ask the owner to write to you in the web chat; do not ask for the key itself.'
    )


# Over HTTP only Claude Code has a hook that hides values in the results of its own shell.
_SAFE_SHELL_ENGINES = ('', 'claude')
CLAUDE_HOOK_OK = True  # claude_key_hook.install() turns it off when the SDK has no such hook


def run_enabled() -> bool:
    """op=run is off unless whoever runs this server sets NAOTA_SECRET_RUN=1: a program holding a value
    can do anything with it, and the checks in private_key_use.py are not a sandbox."""
    return os.environ.get('NAOTA_SECRET_RUN', '').strip() == '1'


def run_refusal() -> str:
    """Why op=run is not offered to the engine asking, or ''."""
    if not run_enabled():
        return (
            'ERROR: programs on this computer may not use private keys, because a program could pass the key '
            'on. Use op=request, where Naota sends the call itself to an address the owner allowed.'
        )
    engine = HUB_ENGINE.get()
    if engine in _SAFE_SHELL_ENGINES and CLAUDE_HOOK_OK:
        return ''
    return (
        'ERROR: op=run is off on this engine: it has a shell of its own that Naota cannot watch, so a '
        'command could write the key to a file and the engine could read it back. Use op=request, or tell '
        'the owner to switch this chat to Claude or to an API model.'
    )


# ---- box, routes ----


class _FormRequest:
    """What the connect routes read from a request: its JSON body."""

    def __init__(self, body: dict):
        self._body = body

    async def json(self) -> dict:
        return self._body


class KeyBox:
    def __init__(self, deps: PrivateKeyDeps):
        self.deps = deps
        self.store = KeyStore(deps.state_dir)
        self.asked: dict[str, dict] = {}  # session id -> the box open in that chat
        # The store is read and written in worker threads. One step at a time, so that looking at a
        # row and acting on it stay together, as they were when both ran on the event loop.
        self._step = asyncio.Lock()

    # -- the card --

    def view(self, row: dict) -> dict | None:
        """One row for the page: never the value. None when its connection is gone."""
        out = {
            'name': row['name'],
            'purpose': row.get('purpose') or '',
            'hosts': row.get('hosts') or [],
            'programs': run_enabled() and bool(row.get('programs')),
            'updated': row.get('updated') or 0,
            'leaked': row.get('leaked') or '',
            'connection': '',
            'fields': [],
        }
        if row.get('conn_id'):
            import mcp_store

            conn = mcp_store.get_connection(row['conn_id'])
            if not conn:
                return None
            out['connection'] = str(conn.get('label') or row.get('connector') or '')
            out['fields'] = _fields_of(row.get('connector') or '')
        return out

    def views(self) -> list[dict]:
        shown = [self.view(row) for row in self.store.rows()]
        return [item for item in shown if item]

    # -- asking --

    async def ask(self, session_id, name, purpose='', hosts=(), programs=False, connector='') -> dict:
        """Open the box in one chat. Returns {'have': True} when nothing needs asking."""
        async with self._step:
            return await self._ask(session_id, name, purpose, hosts, programs, connector)

    async def _ask(self, session_id, name, purpose, hosts, programs, connector) -> dict:
        name = clean_name(name)
        hosts = clean_hosts(hosts)
        programs = bool(programs) and run_enabled()
        row = await asyncio.to_thread(self.store.find, name)
        if row and self.view(row) is None:
            row = None
        if row and row.get('conn_id'):
            return {'have': True, 'name': name, 'connection': self.view(row)['connection']}
        wanted = str(connector or '').strip().lower()
        connector = '' if wanted == 'none' else (wanted or ('' if row else connector_for(name)))
        if connector and not usable_connector(connector):
            raise KeyRefused(f'Naota has no key-based connection called {connector[:60]}.')
        if not connector and not hosts and not programs and not row:
            raise KeyRefused('hosts is missing: name the web address the key is for.')
        known = set((row or {}).get('hosts') or [])
        grown = [host for host in hosts if host not in known]
        if row and not grown and (not programs or row.get('programs')):
            return {'have': True, 'name': name, 'connection': ''}
        request = {
            'id': uuid.uuid4().hex,
            'session_id': session_id,
            'name': name,
            'purpose': ' '.join(str(purpose or '').split())[:200],
            'hosts': [*sorted(known), *grown][:MAX_HOSTS],
            'programs': run_enabled() and bool(programs or (row or {}).get('programs')),
            'connector': connector,
            'connector_name': '',
            'have': bool(row),
            'fields': _fields_of(connector) if connector else [],
        }
        if connector:
            request['connector_name'] = str(usable_connector(connector).get('name') or connector)
        self.asked[session_id] = request
        await self._tell({'type': 'private_key', 'session_id': session_id, 'request': request})
        return {'have': False, 'name': name}

    async def _tell(self, frame: dict) -> None:
        if self.deps.publish:
            try:
                await self.deps.publish(frame)
            except Exception as exc:  # noqa: BLE001 - the page also asks by itself on load
                _log('publish', exc)

    async def close(self, session_id: str, request: dict | None = None) -> None:
        """Close the box of a chat; with `request`, only while that very box is still the open one."""
        if request is not None and self.asked.get(session_id) is not request:
            return
        if self.asked.pop(session_id, None):
            await self._tell({'type': 'private_key', 'session_id': session_id, 'request': None})

    async def save(self, session_id: str, request_id: str, fields: dict) -> str:
        """Store what the owner typed for the open box; returns the key's name."""
        async with self._step:
            request = self._open_box(session_id, request_id)
            if not request['connector']:
                changes = {key: request[key] for key in ('hosts', 'purpose')}
                if run_enabled():
                    changes['programs'] = request['programs']
                if fields.get('value') or not request['have']:
                    changes['value'] = clean_value(fields.get('value'))
                    changes['leaked'] = ''
                await asyncio.to_thread(self.store.put, request['name'], **changes)
                await self.close(session_id, request)
                return request['name']
        # Connecting calls the service: other chats' boxes do not wait for it.
        await self._save_connection(request, fields)
        await self.close(session_id, request)
        return request['name']

    def _open_box(self, session_id: str, request_id: str) -> dict:
        request = self.asked.get(session_id)
        if not request or request['id'] != request_id:
            raise KeyRefused(
                _say('Ô này đã cũ, nhờ Naota hỏi lại nhé.', 'This box is out of date, ask Naota again.')
            )
        return request

    async def _save_connection(self, request: dict, fields: dict) -> None:
        if not secrets_store.encryption_available() or not self.deps.connect_add:
            raise KeyRefused(
                _say(
                    'Máy này chưa mã hoá được nên Naota không cất khoá.',
                    'This computer cannot encrypt, so Naota does not store the key.',
                )
            )
        typed = _typed_fields(request['fields'], fields, need_all=True)
        answer = await self.deps.connect_add(
            _FormRequest({'connector_id': request['connector'], 'fields': typed})
        )
        if not answer.get('ok'):
            raise KeyRefused(str(answer.get('error') or ''))
        await asyncio.to_thread(
            self.store.put,
            request['name'],
            conn_id=answer['id'],
            connector=request['connector'],
            purpose=request['purpose'],
        )

    # -- the card's two buttons --

    async def replace(self, name: str, fields: dict) -> None:
        async with self._step:
            row = await asyncio.to_thread(self.store.find, name)
            if not row:
                raise KeyRefused(_say('Không còn khoá này.', 'This key is gone.'))
            if not row.get('conn_id'):
                value = clean_value(fields.get('value'))
                await asyncio.to_thread(self.store.put, name, value=value, leaked='')
                return
        typed = _typed_fields(_fields_of(row.get('connector') or ''), fields, need_all=False)
        if not typed:
            raise KeyRefused(_say('Bạn chưa dán khoá.', 'Paste the key first.'))
        self._retire_connection(row)
        done = await self.deps.connect_update(_FormRequest({'id': row['conn_id'], 'fields': typed}))
        if not done.get('ok'):
            raise KeyRefused(_say('Không còn kết nối này.', 'This connection is gone.'))
        async with self._step:
            if await asyncio.to_thread(self.store.find, name):  # not one deleted meanwhile
                await asyncio.to_thread(self.store.put, name)

    async def delete(self, name: str) -> None:
        async with self._step:
            await self._delete(name)

    async def _delete(self, name: str) -> None:
        row = await asyncio.to_thread(self.store.find, name)
        if row and row.get('conn_id'):
            import mcp_store

            self._retire_connection(row)
            keys = [field['key'] for field in _fields_of(row.get('connector') or '') if field['secret']]
            mcp_store.forget_keys(row['conn_id'], keys)
            if self.deps.after_connection_change:
                self.deps.after_connection_change()
        await asyncio.to_thread(self.store.remove, name)

    def _retire_connection(self, row: dict) -> None:
        for value in connection_values(row['conn_id']):
            self.store.retire_value(row['name'], value)

    # -- routes --

    def router(self) -> APIRouter:
        router = APIRouter()

        def signed_out():
            # Shown in the box as it is: a machine with no password yet has nobody signed in.
            message = _say(
                'Cần đăng nhập Naota mới cất được khoá. Chưa có mật khẩu thì đặt ở trang Tài khoản.',
                'Sign in to Naota to store a key. No password yet? Set one on the Account page.',
            )
            return JSONResponse({'ok': False, 'error': message}, status_code=401)

        async def attempt(work) -> dict:
            try:
                done = await work
            except KeyRefused as exc:
                return {'ok': False, 'error': str(exc)}
            except Exception as exc:  # noqa: BLE001 - never echo what was typed
                _log('save', exc)
                return {'ok': False, 'error': _say('Chưa lưu được, thử lại nhé.', 'Not saved, try again.')}
            return {'ok': True, 'name': done or ''}

        @router.get('/private-keys')
        async def private_keys_list(request: Request, session_id: str = ''):
            if not self.deps.has_session(request):
                return signed_out()
            return {'ok': True, 'keys': self.views(), 'request': self.asked.get(session_id)}

        @router.post('/private-keys/save')
        async def private_keys_save(request: Request, payload: dict = Body(None)):
            if not self.deps.has_session(request):
                return signed_out()
            form = payload or {}
            sid = str(form.get('session_id') or '')
            return await attempt(self.save(sid, str(form.get('id') or ''), dict(form.get('fields') or {})))

        @router.post('/private-keys/action')
        async def private_keys_action(request: Request, payload: dict = Body(None)):
            if not self.deps.has_session(request):
                return signed_out()
            form = payload or {}
            verb, name = form.get('action'), str(form.get('name') or '')
            if verb == 'close':
                return await attempt(self.close(str(form.get('session_id') or '')))
            if verb == 'replace':
                return await attempt(self.replace(name, dict(form.get('fields') or {})))
            if verb == 'delete':
                return await attempt(self.delete(name))
            return {'ok': False, 'error': 'unknown action'}

        return router


def _typed_fields(known: list[dict], given: dict, need_all: bool) -> dict:
    typed = {}
    for field in known:
        value = str(given.get(field['key']) or '').strip()
        if not value:
            if need_all and not field['optional']:
                raise KeyRefused(_say(f'Còn trống: {field["label"]}', f'Still empty: {field["label"]}'))
            continue
        if len(value) > MAX_VALUE:
            raise KeyRefused(_say('Khoá này dài quá, không cất được.', 'This key is too long to store.'))
        typed[field['key']] = clean_value(value) if field['secret'] else value
    return typed


def register(app, deps: PrivateKeyDeps) -> KeyBox:
    global _box
    _box = KeyBox(deps)
    app.include_router(_box.router())
    return _box
