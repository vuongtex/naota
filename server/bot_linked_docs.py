"""Lets a dedicated bot answer from Google Docs and Google Sheets that its Agent links to.

Why it exists: owners attach something like "Bảng giá" to an Agent as a Google Sheets link, or
paste the link into the Agent text, and expect the bot to use it. Grounding used to search only the
`.md` and `.txt` files on disk (`chatbot_grounding`), so the link went unseen, and a bot told to
"answer only from the documents" replied "chưa có thông tin" for every product in the sheet.

How the documents are read, and why this is not an MCP connector:

1. **Owner links only.** URLs are taken from the Agent file (`assets.links` plus links in its text),
   never from what a customer writes, so a link pasted by a customer triggers no fetch at all.
2. **Only Google's public export, rebuilt from the document id.** The id is pulled out of the
   owner's URL and Naota itself requests `docs.google.com/<kind>/d/<id>/export?...`, so a URL can
   never steer the request elsewhere. The file must be shared as "Anyone with the link can view".
   A private file answers with a Google sign-in page and the owner is told precisely that, making
   the fix a single click in Google instead of guesswork.
3. **No connector and no extra permission level.** Fetching happens in Naota's own code before the
   turn, the same as the keyword search, so it works at every bot level (the read-only default
   too), on every engine and on every fork. A hub connector would hand a stranger-driven turn a
   live data source, exactly what the "read_docs" level is there to stop.
4. **Cached, stale-while-revalidate.** A copy younger than `FRESH_S` is reused as is. Past that the
   old copy keeps answering while a single background thread refreshes it, so a busy bot never
   waits on Google every few minutes. Only the very first read of a link holds up a turn.

The text lands in the same keyword index as the brain's files (`extra` in
`chatbot_grounding.thu_thap`). Docs are split by heading and Sheets by tab, and every sheet row
becomes a line that repeats its column names, so each chunk still makes sense on its own."""

import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO, StringIO
from typing import Any
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

import agent_assets
from localefmt import chu

FRESH_S = 300  # age under which a fetched copy is used without asking Google again
RETRY_ERR_S = 60  # minimum wait before a link that failed is tried again
KEEP_STALE_S = 24 * 3600  # how long an old copy may stand in while Google cannot be reached
TIMEOUT_S = 12.0  # seconds allowed for one export request
MAX_LINKS = 10  # per Agent, so a single Agent cannot make each turn fetch dozens of files
MAX_DOWNLOAD = 8_000_000  # bytes accepted from one export
MAX_XML = 40_000_000  # unzipped size allowed for an ODS content.xml (zip bomb guard)
# Characters kept per document. Brain files stop at 120,000, yet a price sheet of roughly 700 rows
# reaches about 270,000 once each row repeats its column names, and half of it used to disappear
# silently. This text lives only in the keyword index (500,000 characters index in about 0.1 s);
# what reaches a prompt is still bounded by chatbot_grounding.NGAN_SACH.
MAX_TEXT = 500_000  # characters per document
MAX_ROWS = 3_000  # rows taken from each sheet tab
MAX_CELL = 2_000  # characters taken from each sheet cell

_ID = r'([A-Za-z0-9_-]{20,})'
_DOC_LINK = re.compile(r'^https?://docs\.google\.com/document/(?:u/\d+/)?d/' + _ID, re.I)
_SHEET_LINK = re.compile(r'^https?://docs\.google\.com/spreadsheets/(?:u/\d+/)?d/' + _ID, re.I)
_GID = re.compile(r'[#?&]gid=(\d+)')
_GOOGLE_PREFIX = re.compile(r'^https?://(?:docs|drive)\.google\.com/', re.I)
_GOOGLE_IN_TEXT = re.compile(r"https?://(?:docs|drive)\.google\.com/[^\s<>\"')\]]+", re.I)

_NS = {
    'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
    'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0',
    'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0',
    'dc': 'http://purl.org/dc/elements/1.1/',
}
_T = '{%s}' % _NS['table']
_PARA = '{%s}p' % _NS['text']
_CELLS = (_T + 'table-cell', _T + 'covered-table-cell')
_BOM = '\ufeff'

_TRANSPORT = None  # tests swap in an httpx.MockTransport; None means the real network


class LinkError(Exception):
    """Raised for a link that cannot be read; the message tells the owner what to do."""


def _log(message: str) -> None:
    print(f'[bot linked docs] {message}', file=sys.stderr)


def _squash(text: str) -> str:
    return re.sub(r'\s+', ' ', text).strip()


# ---------------------------------------------------------------- which links


def parse(url: str) -> dict | None:
    """{"kind": "doc"|"sheet", "id", "gid"} for a Google Docs or Sheets URL, None for anything else.

    Publish-to-web links (`/d/e/2PACX.../pub`) are refused on purpose: the id in them is not the
    document id, so they show up as unsupported rather than being fetched wrongly."""
    raw = str(url or '').strip()
    if '/d/e/' in raw:
        return None
    if found := _DOC_LINK.match(raw):
        return {'kind': 'doc', 'id': found.group(1), 'gid': ''}
    if found := _SHEET_LINK.match(raw):
        tab = _GID.search(raw)
        return {'kind': 'sheet', 'id': found.group(1), 'gid': tab.group(1) if tab else ''}
    return None


def is_google(url: str) -> bool:
    return _GOOGLE_PREFIX.match(str(url or '').strip()) is not None


def links_of_agent(meta: dict | None, body: str = '') -> list[dict]:
    """Google links attached to the Agent, followed by Google links found in its text.

    Gives [{"url", "label"}] with one entry per document and at most `MAX_LINKS` of them. Any
    other link is ignored: it is a web page, not a document this module knows how to read."""
    by_document: dict[Any, dict] = {}

    def remember(url: Any, label: Any) -> None:
        link = str(url or '').strip().rstrip('.,;:')
        if is_google(link):
            ref = parse(link)
            key = (ref['kind'], ref['id'], ref['gid']) if ref else link
            by_document.setdefault(key, {'url': link, 'label': str(label or '').strip()})

    try:
        for attached in agent_assets.doc(meta or {}).get('links') or []:
            remember(attached.get('url'), attached.get('label'))
    except Exception as exc:  # noqa: BLE001 - a broken hand-edited frontmatter must not stop the bot
        _log(f'reading Agent links failed: {type(exc).__name__}: {exc}')
    for hit in _GOOGLE_IN_TEXT.finditer(str(body or '')):
        remember(hit.group(0), '')
    return list(by_document.values())[:MAX_LINKS]


# ---------------------------------------------------------------- download


def _export_url(ref: dict, fmt: str) -> str:
    area = 'document' if ref['kind'] != 'sheet' else 'spreadsheets'
    tab = f'&gid={ref["gid"]}' if fmt == 'csv' and ref.get('gid') else ''
    return f'https://docs.google.com/{area}/d/{ref["id"]}/export?format={fmt}{tab}'


def _refusal(status: int, host: str, ctype: str) -> LinkError | None:
    """The reason Google's reply is not the document, or None when it is the document."""
    # A private file either bounces to the sign-in page (200 HTML on accounts.google.com) or says
    # 401/403. For the owner both have the same fix: share it publicly.
    if host.startswith('accounts.google.') or (status == 200 and 'text/html' in ctype):
        vi = (
            'chưa chia sẻ công khai: mở file trên Google, bấm Chia sẻ, '
            "chọn 'Bất kỳ ai có đường liên kết' ở quyền Người xem"
        )
        en = (
            'is not shared publicly: open it on Google, click Share, '
            "choose 'Anyone with the link' as Viewer"
        )
        return LinkError(chu(vi, en))
    # Shared, yet with "viewers can download, print and copy" turned off, so export is denied.
    if status in (401, 403):
        vi = (
            'bị Google từ chối cho tải: kiểm tra file đã chia sẻ '
            "'Bất kỳ ai có đường liên kết' và chưa tắt quyền tải xuống, "
            'in, sao chép của Người xem'
        )
        en = (
            'was refused by Google: check it is shared with '
            "'Anyone with the link' and that downloading, printing "
            'and copying are not turned off for viewers'
        )
        return LinkError(chu(vi, en))
    if status == 404:
        vi = 'không có trên Google (link sai hoặc file đã bị xoá)'
        return LinkError(chu(vi, 'was not found on Google (wrong link or deleted file)'))
    if status == 200:
        return None
    return LinkError(chu('lỗi: Google trả mã {n}', 'failed: Google returned {n}', n=status))


def _read_capped(response) -> bytes:
    parts, size = [], 0
    for chunk in response.iter_bytes():
        parts.append(chunk)
        size += len(chunk)
        if size > MAX_DOWNLOAD:
            mb = MAX_DOWNLOAD // 1_000_000
            raise LinkError(chu('quá lớn (hơn {n} MB)', 'is too large (over {n} MB)', n=mb))
    return b''.join(parts)


def _download(url: str) -> tuple[bytes, str]:
    """(bytes, content type) of a public export; LinkError says why when that is not possible."""
    import httpx

    options = {'follow_redirects': True, 'timeout': TIMEOUT_S, 'transport': _TRANSPORT}
    try:
        with httpx.Client(**options) as client, client.stream('GET', url) as resp:
            ctype = (resp.headers.get('content-type') or '').lower()
            refused = _refusal(resp.status_code, (resp.url.host or '').lower(), ctype)
            if refused is not None:
                raise refused
            return _read_capped(resp), ctype
    except Exception as exc:  # noqa: BLE001 - any network failure becomes one owner message
        if isinstance(exc, LinkError):
            raise
        name = type(exc).__name__
        raise LinkError(
            chu('không tải được ({n})', 'could not be downloaded ({n})', n=name)
        ) from exc


# ---------------------------------------------------------------- convert

# Google's Markdown export appends base64 images at the end: megabytes of noise for a keyword
# index. These go, in this order: image definitions, image references, any stray data URI.
_IMAGE_NOISE = (
    (re.compile(r'^\[[^\]]+\]:\s*<?data:[^\n]*$', re.M), ''),
    (re.compile(r'!\[[^\]]*\]\[[^\]]*\]'), ''),
    (re.compile(r'data:[a-z]+/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=]+', re.I), ''),
    (re.compile(r'\n{3,}'), '\n\n'),
)


def _clean_markdown(text: str) -> str:
    """Strip the embedded images (and the blank runs they leave) from a Docs Markdown export."""
    out = text.lstrip(_BOM)
    for pattern, replacement in _IMAGE_NOISE:
        out = pattern.sub(replacement, out)
    return out.strip()


def _cell_text(cell: ElementTree.Element) -> str:
    joined = ' '.join(''.join(para.itertext()) for para in cell.iter(_PARA))
    return _squash(joined)[:MAX_CELL]


def _open_ods(data: bytes) -> ZipFile:
    """Open the ODS archive, refusing one whose content.xml is too big once unzipped."""
    try:
        archive = ZipFile(BytesIO(data))
        size = archive.getinfo('content.xml').file_size
    except (BadZipFile, KeyError) as exc:
        broken = chu(
            'bị Google trả về bản bảng tính hỏng', 'came back from Google as a broken spreadsheet'
        )
        raise LinkError(broken) from exc
    if size > MAX_XML:
        raise LinkError(chu('là bảng tính quá lớn để đọc', 'is a spreadsheet too large to read'))
    return archive


def _ods_title(archive: ZipFile) -> str:
    try:
        title = ElementTree.fromstring(archive.read('meta.xml')).find('.//dc:title', _NS)
    except Exception:  # noqa: BLE001 - a missing title costs nothing
        return ''
    return '' if title is None else (title.text or '').strip()


def _trim_tail(cells: list[str]) -> list[str]:
    while cells and not cells[-1]:
        del cells[-1]
    return cells


def _row_cells(row: ElementTree.Element) -> list[str]:
    out: list[str] = []
    for cell in (child for child in row if child.tag in _CELLS):
        value = _cell_text(cell)
        times = int(cell.get(_T + 'number-columns-repeated') or 1)
        # Empty trailing cells come as one cell repeated about a thousand times: keep that bounded.
        out += [value] * min(times, 50 if value else 200)
    return _trim_tail(out)


def _tab_rows(table: ElementTree.Element) -> tuple[list[list[str]], bool]:
    """(rows with content in one tab, True when a row with text beyond MAX_ROWS was left out)."""
    kept: list[list[str]] = []
    for row in table.iter(_T + 'table-row'):
        if len(kept) < MAX_ROWS:
            cells = _row_cells(row)
            if any(cells):
                times = int(row.get(_T + 'number-rows-repeated') or 1)
                kept += [cells] * min(times, 50)
        elif any(_cell_text(cell) for cell in row):
            # Google pads each tab with blank rows; only a row carrying words past the cap is a cut.
            return kept, True
    return kept, False


def _ods_tables(data: bytes) -> tuple[str, list[tuple[str, list[list[str]]]], bool]:
    """(spreadsheet title, [(tab name, rows)], True when rows past MAX_ROWS were left out).

    Covers every tab of an ODS export and skips empty rows."""
    archive = _open_ods(data)
    title = _ods_title(archive)
    content = ElementTree.fromstring(archive.read('content.xml'))
    sheets = []
    cut = False
    for table in content.iter(_T + 'table'):
        tab, tab_cut = _tab_rows(table)
        cut = cut or tab_cut
        if tab:
            sheets.append((table.get(_T + 'name') or '', tab))
    return title, sheets, cut


def _csv_rows(data: bytes) -> tuple[list[list[str]], bool]:
    """(rows of one CSV tab, True when rows past MAX_ROWS were left out)."""
    import csv

    kept: list[list[str]] = []
    source = StringIO(data.decode('utf-8', errors='replace').lstrip(_BOM))
    for record in csv.reader(source):
        cells = _trim_tail([_squash(value)[:MAX_CELL] for value in record])
        if any(cells):
            if len(kept) >= MAX_ROWS:
                return kept, True
            kept.append(cells)
    return kept, False


def _labelled_row(header: list[str], row: list[str]) -> str:
    named = ((header[i] if i < len(header) else '', value) for i, value in enumerate(row))
    return '; '.join(f'{col}: {value}' if col else value for col, value in named if value)


def rows_to_markdown(tab: str, rows: list[list[str]]) -> str:
    """A heading per tab, then a line per row carrying its column names ("Giá: 120.000").

    Column names are repeated on every row because the index splits long tabs into chunks, and a
    chunk that starts at row 200 still has to say which number is the price."""
    if not rows:
        return ''
    head, *body = rows
    out = ['## ' + (tab or 'Bảng')]
    if body:
        out += ['- ' + line for line in map(lambda row: _labelled_row(head, row), body) if line]
    else:
        out.append('- ' + ' | '.join(filter(None, head)))
    return '\n'.join(out)


def _as_cached(kind: str, title: str, text: str, cut: bool = False) -> dict:
    """Cache form of a document; `truncated` means something was dropped and the owner hears so."""
    return {
        'kind': kind,
        'title': title[:120],
        'text': text[:MAX_TEXT],
        'truncated': cut or len(text) > MAX_TEXT,
    }


def _first_line(text: str) -> str:
    first = next((line for line in text.splitlines() if line.strip()), '')
    return first.strip('# ').strip()


def fetch(url: str) -> dict:
    """{"title", "text", "kind", "truncated"} for one link, or LinkError. Blocks: call from a thread."""
    ref = parse(url)
    if not ref:
        vi = (
            'chưa đọc được: Naota mới đọc link Google Docs và Google Sheets dạng '
            'docs.google.com/.../d/...'
        )
        en = (
            'cannot be read: Naota reads Google Docs and Google Sheets links of the form '
            'docs.google.com/.../d/...'
        )
        raise LinkError(chu(vi, en))
    if ref['kind'] == 'doc':
        markdown = _clean_markdown(_download(_export_url(ref, 'md'))[0].decode('utf-8', 'replace'))
        return _as_cached('doc', _first_line(markdown), markdown)
    if not ref['gid']:
        # No tab in the link (#gid=...): read the whole workbook.
        title, tabs, cut = _ods_tables(_download(_export_url(ref, 'ods'))[0])
        joined = '\n\n'.join(rows_to_markdown(name, tab) for name, tab in tabs)
        return _as_cached('sheet', title, joined, cut)
    rows, cut = _csv_rows(_download(_export_url(ref, 'csv'))[0])
    return _as_cached('sheet', '', rows_to_markdown('', rows), cut)


# ---------------------------------------------------------------- cache

_lock = threading.Lock()
_CACHE: dict[str, dict] = {}  # url -> {"doc", "ok_at", "err", "err_at"}
_REFRESHING: set[str] = set()


def _record(url: str, doc: dict | None, err: str) -> None:
    stamp = time.time()
    with _lock:
        slot = _CACHE.setdefault(url, {'doc': None, 'ok_at': 0.0, 'err': '', 'err_at': 0.0})
        if doc is not None:
            slot.update(doc=doc, ok_at=stamp, err='', err_at=0.0)
        else:
            slot.update(err=err, err_at=stamp)
        _REFRESHING.discard(url)


def _refresh(url: str) -> None:
    try:
        doc = fetch(url)
    except LinkError as exc:
        _record(url, None, str(exc))
        return
    except Exception as exc:  # noqa: BLE001 - a parser bug turns into a warning, never a crash
        _log(f'{url}: {type(exc).__name__}: {exc}')
        _record(url, None, chu('đọc lỗi ({n})', 'failed to read ({n})', n=type(exc).__name__))
        return
    _record(url, doc, '')


def _due(entry: dict | None, now: float) -> str:
    """'now' when nothing usable is cached, 'later' when a background refresh is due, else ''."""
    if not entry:
        return 'now'
    have_copy = entry['doc'] is not None
    if have_copy and now - entry['ok_at'] >= KEEP_STALE_S:
        return 'now'
    if not have_copy and now - entry['err_at'] >= RETRY_ERR_S:
        return 'now'
    # After a failed refresh the error clock decides, so the owner's warning goes away a minute
    # after Google recovers rather than FRESH_S later.
    clock, interval = ('err_at', RETRY_ERR_S) if entry['err'] else ('ok_at', FRESH_S)
    return 'later' if now - entry[clock] >= interval else ''


def _plan(urls: list[str]) -> tuple[list[str], list[str]]:
    """(urls to fetch at once since nothing usable is cached, urls to refresh in the background)."""
    now = time.time()
    queues: dict[str, list[str]] = {'now': [], 'later': []}
    with _lock:
        for url in urls:
            when = '' if url in _REFRESHING else _due(_CACHE.get(url), now)
            if when:
                queues[when].append(url)
                _REFRESHING.add(url)
    return queues['now'], queues['later']


def _fetch_due(urls: list[str]) -> None:
    urgent, later = _plan(urls)
    if urgent:
        with ThreadPoolExecutor(max_workers=min(4, len(urgent))) as workers:
            for _ in workers.map(_refresh, urgent):
                pass
    for url in later:
        threading.Thread(
            target=_refresh, args=(url,), daemon=True, name='bot-linked-doc-refresh'
        ).start()


def _error_warning(label: str, url: str, entry: dict) -> str:
    last = entry.get('doc')
    shown = label or (last or {}).get('title') or url
    text = chu(
        "Link Google '{name}' {err}",
        "Google link '{name}' {err}",
        name=shown[:80],
        err=entry['err'],
    )
    if not last:
        return text
    return text + chu(
        ' (bot đang dùng bản đọc được lần trước)', ' (the bot uses the last copy it read)'
    )


def _length_warning(title: str, length: int) -> str:
    return chu(
        "Link Google '{name}' dài quá, bot chỉ đọc {n} ký tự đầu. "
        'Chia thành nhiều link nhỏ hơn (mỗi trang tính một link) để bot đọc hết.',
        "Google link '{name}' is too long, the bot reads only its first {m} "
        'characters. Split it into smaller links (one per sheet tab) so the bot reads all of it.',
        name=title[:80],
        n=f'{length:,}'.replace(',', '.'),
        m=f'{length:,}',
    )


def collect(links: list[dict]) -> dict:
    """Readable documents plus owner warnings for the Google files a bot links to.

    Gives {"docs": [{"path", "title", "text"}], "warnings": [str]}. `path` is only a display name
    for the source line ("Google Sheets: Bảng giá"); no document tool ever opens it as a file."""
    wanted = [link['url'] for link in links if link.get('url')]
    _fetch_due(wanted)
    with _lock:
        copies = {url: dict(_CACHE.get(url) or {}) for url in wanted}

    found, notes = [], []
    for link in links:
        url = link.get('url') or ''
        entry = copies.get(url) or {}
        label = link.get('label') or ''
        if entry.get('err'):
            notes.append(_error_warning(label, url, entry))
        doc = entry.get('doc')
        if doc and (doc.get('text') or '').strip():
            source = 'Google Sheets' if doc.get('kind') == 'sheet' else 'Google Docs'
            title = label or doc.get('title') or source
            if doc.get('truncated'):
                notes.append(_length_warning(title, len(doc['text'])))
            found.append(
                {
                    'path': f'{source}: {title}',
                    'title': title,
                    'source_title': str(doc.get('title') or ''),
                    'text': doc['text'],
                }
            )
    return {'docs': found, 'warnings': notes}


def clear_cache() -> None:
    with _lock:
        for store in (_CACHE, _REFRESHING):
            store.clear()
