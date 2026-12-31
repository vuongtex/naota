"""Chrome extensions for the Browser page: unpacking, trimming, consent and storage.

An extension is somebody else's code running beside pages the owner is signed in to, so four things
hold here:
- nothing is installed before the owner has seen what it may do (`prepare`, then `install`);
- a .crx must carry a valid signature, and one fetched from the Web Store must be the one asked for;
- its manifest is rewritten to web pages only (no local files) and to the permissions in _ALLOWED;
- it runs only in the throwaway browser of the Browser page (browser_panel.py), never in the
  browser the AI drives. With extensions on, that browser reaches only the public Internet, not
  this machine or its network (browser_gate.py), and a saved sign-in enters it only when the owner
  opens its site.

What stays possible, and what the consent text therefore says: an extension allowed on a site sees
and changes that site's pages, signed-in ones included, and can send what it sees elsewhere.

On disk, under STATE_DIR/browser-extensions: `list.json`, one folder of files per extension, and
`<id>.data` with the settings the extension saved, because the browser's profile is deleted at
every stop.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import struct
import threading
import time
import zipfile
from pathlib import Path, PurePosixPath

import localefmt
import optional_tools

MAX_FILE = 60 * 1024 * 1024
_MAX_UNPACKED = 250 * 1024 * 1024
_MAX_FILES = 8000
_MAX_DATA = 50 * 1024 * 1024
MAX_EXTENSIONS = 10
_STAGED_S = 30 * 60

_STORE_ID = re.compile(r'(?<![a-z])[a-p]{32}(?![a-z])')
_STORE_HOSTS = ('chromewebstore.google.com', 'chrome.google.com')
_STORE_URL = (
    'https://clients2.google.com/service/update2/crx?response=redirect&acceptformat=crx3'
    '&prodversion=140.0.0.0&x=id%3D{id}%26uc'
)
# chrome.storage.local and chrome.storage.sync (nothing is synced here, it is a second local store).
_SETTINGS_FOLDERS = ('Default/Local Extension Settings', 'Default/Sync Extension Settings')

# Everything else an extension asks for is taken out. Left out on purpose: debugger (reads any tab),
# nativeMessaging (talks to programs on the machine), proxy, desktopCapture, tabCapture, pageCapture,
# management, downloads, history, clipboardRead, userScripts, activeTab (there is no toolbar button).
_ALLOWED = frozenset(
    'alarms clipboardWrite contextMenus cookies declarativeNetRequest '
    'declarativeNetRequestWithHostAccess favicon idle notifications offscreen scripting sidePanel '
    'storage tabs tts unlimitedStorage webNavigation webRequest'.split()
)
_DROPPED_KEYS = (
    'chrome_settings_overrides',
    'chrome_url_overrides',
    'devtools_page',
    'incognito',  # "split" takes this browser down; the default works
    'oauth2',
    'optional_host_permissions',
    'optional_permissions',
    'update_url',
)
_WEB = ('http://*/*', 'https://*/*')
_EVERY_SITE = ('<all_urls>', '*://*/*', 'http://*/*', 'https://*/*')

_lock = threading.Lock()


class ExtensionError(ValueError):
    """The message is ready to show as it is."""


def _say(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def _home(state_dir) -> Path:
    return Path(state_dir) / 'browser-extensions'


# ---- the list ----


def installed(state_dir) -> list:
    """Every installed extension, oldest first; [] when the list is missing or unreadable."""
    with contextlib.suppress(OSError, ValueError):
        rows = json.loads((_home(state_dir) / 'list.json').read_text(encoding='utf-8'))
        if isinstance(rows, list):
            return rows
    return []


def _save(state_dir, rows: list) -> None:
    home = _home(state_dir)
    home.mkdir(parents=True, exist_ok=True)
    draft = home / f'list.{secrets.token_hex(4)}.tmp'
    try:
        draft.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
        os.replace(draft, home / 'list.json')
    finally:
        draft.unlink(missing_ok=True)


def active(state_dir) -> list:
    """The extensions to load at the next browser start; [] when no browser here can run them."""
    rows = [
        {**row, 'path': str(_home(state_dir) / row['id'])}
        for row in installed(state_dir)
        if row.get('on') and (_home(state_dir) / row['id'] / 'manifest.json').is_file()
    ]
    return rows if rows and full_browser() else []


# ---- the browser that can run them ----


def full_browser() -> str:
    """A full Chromium for extensions (the headless shell has no extension support), '' when none.

    The machine's own Chrome or Edge is never used: Chrome's branded builds are shutting this
    door release by release, and it is the owner's everyday browser."""
    custom = str(os.getenv('NAOTA_BROWSER_PATH', '') or '').strip()
    if custom and os.path.isfile(custom) and 'headless' not in os.path.basename(custom).lower():
        return custom
    return optional_tools.full_chromium()


# ---- reading a package ----


def _fields(raw: bytes):
    """(number, bytes) of each length-delimited field of a protobuf message."""
    at = 0

    def varint() -> int:
        nonlocal at
        value = shift = 0
        while True:
            byte = raw[at]
            at += 1
            value |= (byte & 0x7F) << shift
            if not byte & 0x80:
                return value
            shift += 7
            if shift > 63:
                raise ValueError('varint')

    while at < len(raw):
        tag = varint()
        if tag & 7 != 2:
            raise ValueError('field type')
        size = varint()
        if at + size > len(raw):
            raise ValueError('field size')
        yield tag >> 3, raw[at : at + size]
        at += size


def _letters(digest: bytes) -> str:
    return ''.join(chr(97 + int(char, 16)) for char in digest[:16].hex())


def _open_crx(payload: bytes) -> tuple:
    """(zip bytes, id, public key) of a .crx whose signature holds."""
    broken = ExtensionError(
        _say(
            'File .crx này hỏng hoặc chữ ký không đúng, nên không cài.',
            'This .crx is damaged or its signature is wrong, so it was not installed.',
        )
    )
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec, padding
    except ImportError as exc:
        raise ExtensionError(
            _say(
                'Máy này thiếu phần kiểm chữ ký nên chưa cài được file .crx.',
                'This machine cannot check signatures, so a .crx cannot be installed.',
            )
        ) from exc
    try:
        version, size = struct.unpack('<II', payload[4:12])
        header, archive = payload[12 : 12 + size], payload[12 + size :]
        if version != 3 or len(header) != size:
            raise broken
        parts = list(_fields(header))
        signed = next(value for number, value in parts if number == 10000)
        crx_id = next(value for number, value in _fields(signed) if number == 1)
        message = b'CRX3 SignedData\x00' + struct.pack('<I', len(signed)) + signed + archive
        for number, proof in parts:
            if number not in (2, 3):
                continue
            pair = dict(_fields(proof))
            if hashlib.sha256(pair[1]).digest()[:16] != crx_id:
                continue  # Google's own co-signature; the developer's key is the one naming the id
            key = serialization.load_der_public_key(pair[1])
            if number == 2:
                key.verify(pair[2], message, padding.PKCS1v15(), hashes.SHA256())
            else:
                key.verify(pair[2], message, ec.ECDSA(hashes.SHA256()))
            return archive, _letters(crx_id), pair[1]
    except (InvalidSignature, StopIteration, KeyError, IndexError, ValueError, struct.error) as exc:
        raise broken from exc
    raise broken


def _bad_zip() -> ExtensionError:
    return ExtensionError(
        _say(
            'File này không phải tiện ích Chrome, hoặc bị hỏng.',
            'This file is not a Chrome extension, or it is damaged.',
        )
    )


def _unpack(archive: bytes, target: Path) -> None:
    """Write the package's files under `target`. A .zip may keep everything in one folder."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as box:
            entries = [entry for entry in box.infolist() if not entry.is_dir()]
            names = [entry.filename for entry in entries]
            manifests = [name for name in names if PurePosixPath(name).name == 'manifest.json']
            root = min(manifests, key=lambda name: name.count('/'))[: -len('manifest.json')]
            total = sum(entry.file_size for entry in entries)
            if root.count('/') > 1 or len(entries) > _MAX_FILES or total > _MAX_UNPACKED:
                raise _bad_zip()
            for entry in entries:
                name = entry.filename
                inner = PurePosixPath(name[len(root) :])
                if not name.startswith(root) or inner.parts[0] == '_metadata':
                    continue
                unsafe = '\\' in name or ':' in name or inner.is_absolute() or '..' in inner.parts
                if unsafe or entry.external_attr >> 28 == 0xA:  # 0xA: a symbolic link
                    raise _bad_zip()
                place = target.joinpath(*inner.parts)
                place.parent.mkdir(parents=True, exist_ok=True)
                with box.open(entry) as source, open(place, 'wb') as out:
                    shutil.copyfileobj(source, out)
    except (zipfile.BadZipFile, ValueError, RuntimeError, OSError, NotImplementedError) as exc:
        raise exc if isinstance(exc, ExtensionError) else _bad_zip() from exc


# ---- the manifest ----


def _strings(value) -> list:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _web_only(patterns) -> list:
    """The same match patterns without local files or other schemes."""
    kept = []
    for pattern in _strings(patterns):
        if pattern in _EVERY_SITE:
            kept += _WEB if pattern in ('<all_urls>', '*://*/*') else (pattern,)
        elif pattern.startswith(('http://', 'https://', '*://')):
            kept.append(pattern)
    return list(dict.fromkeys(kept))


def _trim(manifest: dict) -> tuple:
    """(manifest to run, names of the permissions taken out)."""
    slim = {key: value for key, value in manifest.items() if key not in _DROPPED_KEYS}
    asked = _strings(manifest.get('permissions'))
    slim['permissions'] = [name for name in asked if name in _ALLOWED]
    slim['host_permissions'] = _web_only(manifest.get('host_permissions'))
    scripts = []
    for script in manifest.get('content_scripts') or []:
        matches = _web_only(script.get('matches')) if isinstance(script, dict) else []
        if matches:
            scripts.append({**script, 'matches': matches})
    slim['content_scripts'] = scripts
    return slim, [name for name in asked if name not in _ALLOWED]


def _localized(folder: Path, manifest: dict, field: str) -> str:
    """A manifest text, with __MSG_name__ looked up in the extension's own default language."""
    text = str(manifest.get(field) or '')
    found = re.fullmatch(r'__MSG_(\w+)__', text)
    if found:
        text = ''
        language = re.sub(r'[^\w-]', '', str(manifest.get('default_locale') or 'en'))
        with contextlib.suppress(OSError, ValueError, AttributeError):
            path = folder / '_locales' / language / 'messages.json'
            for name, entry in json.loads(path.read_text('utf-8-sig')).items():
                if name.lower() == found.group(1).lower():
                    text = str(entry.get('message') or '')
    return ' '.join(text.split())


def _own_page(folder: Path, manifest: dict) -> str:
    """The extension's small window or its settings page, as a path inside it; '' when none."""
    options = manifest.get('options_ui')
    action = manifest.get('action')
    for page in (
        action.get('default_popup') if isinstance(action, dict) else '',
        options.get('page') if isinstance(options, dict) else '',
        manifest.get('options_page'),
    ):
        path = str(page or '').lstrip('/')
        plain = re.split(r'[?#]', path)[0]
        if plain and '..' not in plain and ':' not in plain and (folder / plain).is_file():
            return path
    return ''


def _rights(manifest: dict) -> list:
    """What the trimmed extension may do, one plain sentence each."""
    hosts = list(manifest['host_permissions'])
    for script in manifest['content_scripts']:
        hosts += script['matches']
    asked = manifest['permissions']
    lines = []
    names = sorted({re.sub(r'^[^/]*//', '', host).split('/')[0] for host in hosts})
    if '*' in names or '' in names:
        lines.append(
            _say(
                'Đọc và sửa mọi trang bạn mở ở đây, kể cả trang bạn đang đăng nhập.',
                'Read and change every page you open here, including pages you are signed in to.',
            )
        )
    elif names:
        shown = ', '.join(name.removeprefix('*.') for name in names[:8])
        more = f' (+{len(names) - 8})' if len(names) > 8 else ''
        lines.append(
            _say(f'Đọc và sửa các trang: {shown}{more}.', f'Read and change: {shown}{more}.')
        )
    if 'cookies' in asked and names:
        lines.append(
            _say(
                'Đọc phiên đăng nhập (cookies) của các trang đó.',
                'Read the sign-ins (cookies) of those sites.',
            )
        )
    if {'tabs', 'webNavigation', 'webRequest'} & set(asked):
        lines.append(_say('Biết bạn đang mở trang nào.', 'See which pages you have open.'))
    if any(name.startswith('declarativeNetRequest') for name in asked):
        lines.append(
            _say(
                'Chặn hoặc đổi thứ trang tải về, ví dụ chặn quảng cáo.',
                'Block or change what pages load, such as ads.',
            )
        )
    lines.append(_say('Lưu cài đặt của nó và gửi dữ liệu qua mạng.', 'Keep its settings and use the network.'))
    return lines


# ---- consent, install, change ----


def store_id(link: str) -> str:
    """The extension id in a Web Store address, or an id typed alone; '' for anything else."""
    text = str(link or '').strip()
    if _STORE_ID.fullmatch(text):
        return text
    host = re.match(r'(?:https?://)?([^/?#]+)', text)
    found = _STORE_ID.search(text)
    return found.group(0) if found and host and host.group(1).lower() in _STORE_HOSTS else ''


async def fetch_from_store(link: str) -> tuple:
    """(package bytes, id) of the extension a Web Store address points at."""
    import packs_fetch

    wanted = store_id(link)
    if not wanted:
        raise ExtensionError(
            _say(
                'Đường dẫn này không phải trang tiện ích trên Chrome Web Store.',
                'This is not the address of an extension on the Chrome Web Store.',
            )
        )
    try:
        payload = await packs_fetch.tai(_STORE_URL.format(id=wanted), tran=MAX_FILE)
    except packs_fetch.LoiTai as exc:
        raise ExtensionError(str(exc)) from exc
    if not payload:  # the store answers "nothing" for a removed or too old extension
        raise ExtensionError(
            _say(
                'Chrome Web Store không còn phát tiện ích này, hoặc nó quá cũ.',
                'The Chrome Web Store no longer offers this extension, or it is too old.',
            )
        )
    return payload, wanted


def _sweep_staged(home: Path) -> None:
    for folder in home.glob('staged-*'):
        with contextlib.suppress(OSError):
            if time.time() - folder.stat().st_mtime > _STAGED_S:
                shutil.rmtree(folder, ignore_errors=True)


def prepare(state_dir, payload: bytes, wanted: str = '') -> dict:
    """Unpack a .crx or .zip aside and describe it. Nothing runs until `install` gets the token."""
    if len(payload) > MAX_FILE:
        raise ExtensionError(_say('File lớn quá 60 MB.', 'The file is larger than 60 MB.'))
    home = _home(state_dir)
    _sweep_staged(home)
    crx_id = key = ''
    signed = payload[:4] == b'Cr24'
    if signed:
        payload, crx_id, public_key = _open_crx(payload)
        key = base64.b64encode(public_key).decode()
    if wanted and crx_id != wanted:
        raise ExtensionError(
            _say(
                'File tải về không đúng tiện ích bạn chọn, nên không cài.',
                'The download is not the extension you chose, so it was not installed.',
            )
        )
    token = secrets.token_hex(8)
    staged = home / f'staged-{token}'
    files = staged / 'files'
    files.mkdir(parents=True)
    try:
        _unpack(payload, files)
        try:
            manifest = json.loads((files / 'manifest.json').read_text('utf-8-sig'))
        except (OSError, ValueError) as exc:
            raise _bad_zip() from exc
        if not isinstance(manifest, dict) or 'theme' in manifest or 'app' in manifest:
            raise _bad_zip()
        if manifest.get('manifest_version') != 3:
            raise ExtensionError(
                _say(
                    'Tiện ích này viết theo kiểu cũ, Chromium bản mới không chạy nữa.',
                    'This extension uses the old format, which current Chromium no longer runs.',
                )
            )
        slim, dropped = _trim(manifest)
        if key:
            slim['key'] = key  # keeps the id it has on the Web Store
        (files / 'manifest.json').write_text(json.dumps(slim, ensure_ascii=False), 'utf-8')
        about = {
            'name': _localized(files, manifest, 'name')[:120] or crx_id or '?',
            'version': str(manifest.get('version') or '')[:40],
            'store': bool(wanted),
            'signed': signed,
            'rights': _rights(slim),
            'dropped': [name[:60] for name in dropped[:20]],
            'page': _own_page(files, slim),
            'crx_id': crx_id,
        }
        (staged / 'about.json').write_text(json.dumps(about, ensure_ascii=False), 'utf-8')
    except BaseException:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    return {'token': token, **about}


def _staged(state_dir, token: str) -> Path:
    folder = _home(state_dir) / f'staged-{token}'
    if not re.fullmatch(r'[0-9a-f]{16}', str(token)) or not (folder / 'about.json').is_file():
        raise ExtensionError(
            _say('Đã chờ quá lâu, bạn chọn lại tiện ích.', 'That took too long. Pick it again.')
        )
    return folder


def cancel(state_dir, token: str) -> None:
    with contextlib.suppress(ExtensionError):
        shutil.rmtree(_staged(state_dir, token), ignore_errors=True)


def install(state_dir, token: str) -> None:
    """The owner said yes: put the prepared extension in place. The same one replaces its older copy
    and keeps its settings."""
    with _lock:
        staged = _staged(state_dir, token)
        about = json.loads((staged / 'about.json').read_text(encoding='utf-8'))
        rows = installed(state_dir)
        older = next(
            (row for row in rows if about['crx_id'] and row.get('crx_id') == about['crx_id']), None
        )
        if older is None and len(rows) >= MAX_EXTENSIONS:
            raise ExtensionError(
                _say(
                    f'Đã đủ {MAX_EXTENSIONS} tiện ích, bạn bỏ bớt rồi cài thêm.',
                    f'You already have {MAX_EXTENSIONS} extensions. Remove one first.',
                )
            )
        # A new folder each time: files of a running extension cannot be replaced on Windows.
        ident = secrets.token_hex(6)
        home = _home(state_dir)
        os.replace(staged / 'files', home / ident)
        shutil.rmtree(staged, ignore_errors=True)
        row = {'id': ident, 'on': True, 'added': int(time.time()), **about}
        if older is not None:
            with contextlib.suppress(OSError):
                os.replace(home / f'{older["id"]}.data', home / f'{ident}.data')
            rows[rows.index(older)] = row
        else:
            rows.append(row)
        _save(state_dir, rows)
        if older is not None:
            shutil.rmtree(home / older['id'], ignore_errors=True)


def set_on(state_dir, ident: str, on: bool) -> None:
    with _lock:
        rows = installed(state_dir)
        for row in rows:
            if row['id'] == ident:
                row['on'] = bool(on)
        _save(state_dir, rows)


def remove(state_dir, ident: str) -> None:
    with _lock:
        rows = installed(state_dir)
        if not any(row['id'] == ident for row in rows):
            return
        _save(state_dir, [row for row in rows if row['id'] != ident])
        for name in (ident, f'{ident}.data'):
            shutil.rmtree(_home(state_dir) / name, ignore_errors=True)


# ---- settings the extensions save, carried from one throwaway profile to the next ----


def chrome_id(row: dict) -> str:
    """The id Chromium gives this extension: from its key, else from the folder it is loaded from."""
    with contextlib.suppress(OSError, ValueError):
        manifest = json.loads(Path(row['path'], 'manifest.json').read_text(encoding='utf-8'))
        if manifest.get('key'):
            return _letters(hashlib.sha256(base64.b64decode(manifest['key'])).digest())
    encoding = 'utf-16-le' if os.name == 'nt' else 'utf-8'
    return _letters(hashlib.sha256(os.path.realpath(row['path']).encode(encoding)).digest())


def _size(folder: Path) -> int:
    return sum(path.stat().st_size for path in folder.rglob('*') if path.is_file())


def restore_settings(state_dir, rows: list, profile: Path) -> None:
    """Before the browser starts: give each extension the settings it had last time."""
    for row in rows:
        kept = _home(state_dir) / f'{row["id"]}.data'
        for folder in _SETTINGS_FOLDERS:
            source = kept / Path(folder).name
            if source.is_dir():
                with contextlib.suppress(OSError):
                    shutil.copytree(source, profile / folder / chrome_id(row))


def keep_settings(state_dir, rows: list, profile: Path) -> None:
    """After the browser has gone: take the settings out of its profile."""
    present = {row['id'] for row in installed(state_dir)}
    for row in rows:
        sources = [profile / folder / chrome_id(row) for folder in _SETTINGS_FOLDERS]
        sources = [source for source in sources if source.is_dir()]
        if row['id'] not in present or not sources:
            continue
        kept = _home(state_dir) / f'{row["id"]}.data'
        draft = kept.with_name(f'{kept.name}.new')
        with contextlib.suppress(OSError):
            if sum(map(_size, sources)) > _MAX_DATA:
                continue
            shutil.rmtree(draft, ignore_errors=True)
            for source in sources:
                place = draft / source.parent.name
                shutil.copytree(source, place, ignore=shutil.ignore_patterns('LOCK'))
            shutil.rmtree(kept, ignore_errors=True)
            os.replace(draft, kept)
