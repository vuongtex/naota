"""The dashboard's start-up scripts served as a single bundle, put together as the page goes out.

Why: index.html loads about 110 classic scripts before it can draw. Bytes are not the issue (some
1.3 MB measured on the Partners page); the number of requests is. On plain HTTP/1.1 (Naota at
http://<vps-ip>:7777) a browser keeps six connections per host, so the files queue in roughly 19
rounds, and every one also walks the full Python middleware stack. At 150 ms from the VPS the page
showed after 4.7 s; as a bundle after 1.7 s (at 60 ms: 2.1 s to 0.95 s), with no errors.

How: `apply(html, dashboard_dir)` gets the page just before root() sends it (every `?v=` already
the file's crc). Each stretch of adjacent plain `<script src="/static/x.js?v=crc"></script>` tags
turns into ONE tag for /static/_bundle/<id>.js, standing where the stretch's last tag stood. On
disk the files stay apart, so editing them and the tests that read index.html are not affected.

What keeps the old behaviour intact:
- A stretch stops at any script that runs where it stands (inline code, extra attributes such as
  `id` or `type="module"`). JSON data blocks and `defer` scripts do not stop it; they do not run there.
- File order is kept; a script that moves later only sees more of the page already in place.
- Separate files isolated errors for free. Now the bundle counts each file it gets through
  (`window.__naotaBundle[id] = n`), and a small inline script behind it loads, in order, each file
  the bundle did not get through: those after a file that threw, or all of them after a syntax
  error, a missing bundle or a network failure. A broken file still costs nothing but itself.
- The counter is the bundle's very first statement, so no file's leading "use strict" can turn
  the whole bundle strict.
- The minifier preserves each file's line count, and the bundle starts with a table of where each
  file begins (`window.__naotaBundleMap`); loi-may-khach.js maps errors back to file and line.
- freshness.js checks what the browser runs against the server: in `naota-fresh` the bundled
  files make way for the bundle itself (`_bundle/<id>.js`), fetched from cache by the page's URL.

NAOTA_BUNDLE=0 switches this off and the page loads every file separately, just as before.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import threading
import zlib
from pathlib import Path

import tinh_gon

PREFIX = '_bundle/'
# How many bundles stay in memory. An update makes a new one, and an old tab may ask for its own once.
MAX_KEPT = 8

_TAGS = re.compile(r'<!--[\s\S]*?-->|<script\b([^>]*)>([\s\S]*?)</script>', re.I)
_PLAIN_SCRIPT = re.compile(r'\s*src="/static/([\w./-]+\.js)\?v=([\w.]+)"\s*', re.I)
_DECLARED_TYPE = re.compile(r'\btype\s*=\s*"([^"]*)"', re.I)
_HAS_SRC = re.compile(r'\bsrc\s*=')
_LATER = re.compile(r'\b(defer|async)\b')
_JS_TYPES = frozenset(('', 'text/javascript', 'application/javascript', 'module'))
_FALSY = frozenset(('0', 'false', 'no', 'off'))
_LOADER = (
    '(function(i,L){var d=(window.__naotaBundle||{})[i];if(d===L.length)return;'
    'for(var k=(typeof d==="number"?d+1:0);k<L.length;k++)'
    "document.write('<script src=\"'+L[k]+'\"><\\/script>');})"
)

Tag = tuple[int, int, str, str]

# bundle file name -> (plain bytes, gzip bytes, crc)
_bundles: dict[str, tuple[bytes, bytes, str]] = {}
_store_guard = threading.Lock()


def enabled() -> bool:
    return os.environ.get('NAOTA_BUNDLE', '1').strip().lower() not in _FALSY


def _crc8(blob: bytes) -> str:
    return '%08x' % (zlib.crc32(blob) & 0xFFFFFFFF)


def _is_data(attrs: str) -> bool:
    """True for a `type` that is not JavaScript (JSON, templates...): browsers never run those."""
    found = _DECLARED_TYPE.search(attrs or '')
    return found is not None and found.group(1).strip().lower() not in _JS_TYPES


def _blocks_run(attrs: str, body: str) -> bool:
    """Whether this <script> runs in its own spot, so no bundled file may move across it."""
    if _is_data(attrs):
        return False
    low = (attrs or '').lower()
    later = bool(_HAS_SRC.search(low)) and bool(_LATER.search(low)) and not body.strip()
    return not later


def find_runs(html: str) -> list[list[Tag]]:
    """Stretches of two or more bundleable tags in page order, each tag (start, end, rel, crc)."""
    found: list[list[Tag]] = []
    stretch: list[Tag] = []
    for hit in _TAGS.finditer(html):
        if hit.group(0).startswith('<!--'):
            continue
        attrs, body = hit.group(1) or '', hit.group(2) or ''
        plain = _PLAIN_SCRIPT.fullmatch(attrs)
        if plain is not None and not body.strip():
            stretch.append((hit.start(), hit.end(), plain.group(1), plain.group(2)))
        elif _blocks_run(attrs, body):
            if len(stretch) > 1:
                found.append(stretch)
            stretch = []
    if len(stretch) > 1:
        found.append(stretch)
    return found


def _lines_in(data: bytes) -> int:
    breaks = data.count(b'\n')
    return breaks + (0 if data.endswith(b'\n') else 1)


def build(files: list[tuple[str, bytes]]) -> tuple[bytes, str, str, list[list]]:
    """Put the bundle for [(rel, served bytes)] together: (bytes, crc, id, [[first line, rel], ...]).

    `id` is a function of the files alone; the completion counter and the line table use it.
    """
    ident = _crc8(b'\0'.join(name.encode() + b'\1' + blob for name, blob in files))
    # Line 1 carries the counter and the table. Each file begins on a new line and is followed by
    # one counter line, which puts line k of a file at bundle line (its start + k - 1).
    starts: list[list] = []
    body = bytearray()
    at = 2
    for count, (name, blob) in enumerate(files, 1):
        starts.append([at, name])
        body += blob if blob.endswith(b'\n') else blob + b'\n'
        body += f';window.__naotaBundle["{ident}"]={count};\n'.encode()
        at += _lines_in(blob) + 1
    table = json.dumps(starts, ensure_ascii=False, separators=(',', ':'))
    head = (
        'window.__naotaBundle=window.__naotaBundle||{};'
        f'window.__naotaBundle["{ident}"]=0;'
        'window.__naotaBundleMap=window.__naotaBundleMap||{};'
        f'window.__naotaBundleMap["{ident}"]={table};\n'
    )
    whole = head.encode() + bytes(body)
    return whole, _crc8(whole), ident, starts


def _fallback(ident: str, urls: list[str]) -> str:
    """Inline script after the bundle tag that loads, in order, each file the bundle left unfinished."""
    return '<script>' + _LOADER + '(' + json.dumps(ident) + ',' + json.dumps(urls) + ');</script>'


def _served_files(run: list[Tag], dashboard_dir: Path) -> list[tuple[str, bytes]]:
    """Served bytes for each file of a stretch; ValueError if one changed since its fingerprint."""
    out = []
    for *_where, rel, wanted in run:
        blob, real = tinh_gon.ban_phuc_vu(dashboard_dir / rel, rel)
        if real != wanted:
            raise ValueError(rel)
        out.append((rel, blob))
    return out


def _readable(run: list[Tag], dashboard_dir: Path) -> list[tuple[str, bytes]] | None:
    """The served files of a stretch, or None when any is missing, unreadable or changed."""
    try:
        return _served_files(run, dashboard_dir)
    except (OSError, ValueError):
        return None


def _keep(name: str, blob: bytes, crc: str) -> None:
    with _store_guard:
        if name in _bundles:
            return
        if len(_bundles) >= MAX_KEPT:
            del _bundles[next(iter(_bundles))]
        _bundles[name] = (blob, gzip.compress(blob, tinh_gon.GZIP_LEVEL, mtime=0), crc)


def _bundle_markup(run: list[Tag], name: str, crc: str, ident: str) -> str:
    urls = ['/static/%s?v=%s' % (rel, file_crc) for _a, _b, rel, file_crc in run]
    return '<script src="/static/%s%s?v=%s"></script>%s' % (
        PREFIX,
        name,
        crc,
        _fallback(ident, urls),
    )


def apply(html: str, dashboard_dir: Path) -> tuple[str, dict[str, str]]:
    """The page with every stretch replaced by one bundle tag, plus the naota-fresh changes.

    The mapping tells root() how to fix the `naota-fresh` asset list: each bundled file maps to
    None (it drops out) and the bundle maps to its crc. A stretch with any problem (missing file,
    read error, changed file) stays as separate tags.
    """
    runs = find_runs(html) if enabled() else []
    if not runs:
        return html, {}
    changes: dict[str, str | None] = {}
    parts: list[str] = []
    cursor = 0
    for stretch in runs:
        files = _readable(stretch, dashboard_dir)
        if files is None:
            continue
        blob, crc, ident, _starts = build(files)
        name = f'{ident}.js'  # loi-may-khach.js finds the line table under this name
        _keep(name, blob, crc)
        for start, end, rel, _file_crc in stretch:
            parts.append(html[cursor:start])
            cursor = end
            changes[rel] = None
        parts.append(_bundle_markup(stretch, name, crc, ident))
        changes[PREFIX + name] = crc
    parts.append(html[cursor:])
    return ''.join(parts), changes


def get(rel: str) -> tuple[bytes, bytes, str] | None:
    """(bytes, gzip, crc) of the bundle at a /static/ path (`_bundle/<id>.js`), or None."""
    found = None
    if rel.startswith(PREFIX):
        with _store_guard:
            found = _bundles.get(rel[len(PREFIX) :])
    return found


def _worth_warming(rel: str) -> bool:
    hidden = (piece.startswith('.') or piece == 'node_modules' for piece in rel.split('/'))
    return rel.endswith(('.js', '.css')) and not any(hidden)


def warm(dashboard_dir: Path) -> dict:
    """Minify and gzip each dashboard script and stylesheet once, then prune cache entries of files
    that no longer exist, so the first page after a restart or update finds it all ready.

    Runs on a worker thread at start-up; main.py then renders the page once so the bundle exists.
    """
    done = 0
    for item in sorted(dashboard_dir.rglob('*')):
        try:
            rel = item.relative_to(dashboard_dir).as_posix()
            if item.is_file() and _worth_warming(rel):
                tinh_gon.gzip_of(item, rel)
                done += 1
        except OSError:
            pass
    return {'files': done, 'pruned': tinh_gon.prune_disk_cache()}
