"""Bookmarks of the Browser page: one small JSON file, one level of folders.

They belong to the machine, like the Cookies vault, not to a brain. Only http(s) addresses are kept,
so a file exported elsewhere cannot bring in a `javascript:` link.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
from html.parser import HTMLParser
from pathlib import Path

MAX_ITEMS = 5000
MAX_IMPORT_BYTES = 10 * 1024 * 1024
_MAX_URL = 2000
_MAX_NAME = 200
_lock = threading.Lock()


class BookmarkError(ValueError):
    """`code` tells the route which sentence to show."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _file(state_dir) -> Path:
    return Path(state_dir) / 'browser-bookmarks.json'


def _name(value) -> str:
    return ' '.join(str(value or '').split())[:_MAX_NAME]


def _good_url(value) -> str:
    url = str(value or '').strip()
    return url if url.lower().startswith(('http://', 'https://')) and len(url) <= _MAX_URL else ''


def load(state_dir) -> dict:
    """{folders: [{id, name}], items: [{id, title, url, folder}]}; an unreadable file raises, so a
    later save cannot wipe it."""
    path = _file(state_dir)
    if not path.is_file():
        return {'folders': [], 'items': []}
    data = json.loads(path.read_text(encoding='utf-8'))
    return {'folders': list(data.get('folders') or []), 'items': list(data.get('items') or [])}


def _save(state_dir, data: dict) -> dict:
    path = _file(state_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(f'{path.name}.{secrets.token_hex(4)}.tmp')
    try:
        draft.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)
    return data


def _find(rows: list, ident) -> dict | None:
    return next((row for row in rows if row['id'] == ident), None)


def _folder_named(data: dict, name: str) -> str:
    """Id of the folder called `name`, made when missing; '' for no name."""
    name = _name(name)
    if not name:
        return ''
    for folder in data['folders']:
        if folder['name'].casefold() == name.casefold():
            return folder['id']
    folder = {'id': secrets.token_hex(6), 'name': name}
    data['folders'].append(folder)
    return folder['id']


def save_item(state_dir, ident, url, title, folder='', new_folder='') -> tuple[dict, str]:
    """Add a bookmark, or change the one with this id. Returns (everything, its id)."""
    with _lock:
        data = load(state_dir)
        item = _find(data['items'], ident) if ident else None
        if ident and item is None:
            raise BookmarkError('gone')
        if item is None:
            url = _good_url(url)
            if not url:
                raise BookmarkError('url')
            item = next((row for row in data['items'] if row['url'] == url), None)
            if item is None:
                if len(data['items']) >= MAX_ITEMS:
                    raise BookmarkError('full')
                item = {'id': secrets.token_hex(6), 'url': url}
                data['items'].append(item)
        item['title'] = _name(title) or item.get('title') or item['url']
        known = folder if _find(data['folders'], folder) else ''
        item['folder'] = _folder_named(data, new_folder) or known
        return _save(state_dir, data), item['id']


def remove_item(state_dir, ident) -> dict:
    with _lock:
        data = load(state_dir)
        data['items'] = [row for row in data['items'] if row['id'] != ident]
        return _save(state_dir, data)


def rename_folder(state_dir, ident, name) -> dict:
    with _lock:
        data = load(state_dir)
        folder = _find(data['folders'], ident)
        if folder is None or not _name(name):
            raise BookmarkError('gone')
        folder['name'] = _name(name)
        return _save(state_dir, data)


def remove_folder(state_dir, ident) -> dict:
    """Drop the folder; its bookmarks stay, outside any folder."""
    with _lock:
        data = load(state_dir)
        data['folders'] = [row for row in data['folders'] if row['id'] != ident]
        for item in data['items']:
            if item.get('folder') == ident:
                item['folder'] = ''
        return _save(state_dir, data)


class _ExportReader(HTMLParser):
    """Reads the bookmark HTML every browser exports: <H3> names a folder, the <DL> after it holds
    its links, <A HREF> is a link. Folders inside folders become one name, "Outer / Inner"."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list = []  # (folder name, title, url)
        self._stack: list = []
        self._next = ''
        self._text: list | None = None
        self._url = ''
        self._is_bar = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'dl':
            self._stack.append(self._next)
            self._next = ''
        elif tag == 'h3':
            # The browser's own bookmark bar is the top level here, not a folder.
            self._is_bar = (attrs.get('personal_toolbar_folder') or '').lower() == 'true'
            self._text = []
        elif tag == 'a':
            self._url = attrs.get('href') or ''
            self._text = []

    def handle_data(self, data):
        if self._text is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == 'dl':
            if self._stack:
                self._stack.pop()
        elif tag == 'h3' and self._text is not None:
            self._next = '' if self._is_bar else _name(''.join(self._text))
            self._text = None
        elif tag == 'a' and self._text is not None:
            folder = ' / '.join(name for name in self._stack if name)
            self.links.append((folder, _name(''.join(self._text)), self._url))
            self._text = None


def import_html(state_dir, payload: bytes) -> tuple[dict, int]:
    """Add the links of an exported file; one already kept is skipped. Returns (everything, added)."""
    if len(payload) > MAX_IMPORT_BYTES:
        raise BookmarkError('big')
    reader = _ExportReader()
    reader.feed(payload.decode('utf-8-sig', 'replace'))
    reader.close()
    if not reader.links:
        raise BookmarkError('not_bookmarks')
    with _lock:
        data = load(state_dir)
        known = {row['url'] for row in data['items']}
        added = 0
        for folder, title, link in reader.links:
            url = _good_url(link)
            if not url or url in known or len(data['items']) >= MAX_ITEMS:
                continue
            known.add(url)
            added += 1
            data['items'].append(
                {
                    'id': secrets.token_hex(6),
                    'url': url,
                    'title': title or url,
                    'folder': _folder_named(data, folder),
                }
            )
        return (_save(state_dir, data) if added else data), added
