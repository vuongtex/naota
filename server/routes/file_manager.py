"""Files going in and out of a brain: uploads, whole-brain export and import, the File Manager
listing and search, the Vault tree preferences, plus the token dashboard routes.

The routes sit in four groups because main.py registers them at four different spots: other
route modules were registered between them, and Starlette tries routes in the order they were
added (routes/__init__.py, rule 2). Each group has its own `register_*` call.

main.py is never imported here. Its names are read through `brain_paths.host` at the moment of
use, so a test that swaps `main.<name>` reaches these routes as well.
"""

import asyncio
import json
import os
import sys
import time
import zipfile
from contextlib import suppress
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

import brain_export
import brain_label
import config
import git_brain
import localefmt
import md_repair
import mcp_hub
import usage_chats
import usage_index
import vault_tree_prefs
from brain_paths import IMG_EXTS, STAGING, TEXT_SUFFIXES, host

upload_router = APIRouter()
transfer_router = APIRouter()
browse_router = APIRouter()
usage_router = APIRouter()


def register_upload(app) -> None:
    """POST /upload, right after the note graph routes."""
    app.include_router(upload_router)


def register_brain_transfer(app) -> None:
    """/brains/export/* and /brains/import/*, right after routes/brains.py."""
    app.include_router(transfer_router)


def register_browse(app) -> None:
    """/files/list, /files/tree-prefs and /files/search, right after routes/studio.py."""
    app.include_router(browse_router)


def register_usage(app) -> None:
    """/usage/summary, /usage/insights and /usage/refresh, right after routes/notes_share.py."""
    app.include_router(usage_router)


# ---- Upload into staging --------------------------------------------------------------------

SOURCES_FOLDER_RE = r'^(\d+\s*[-_.]\s*)?sources$'
ATTACHMENTS_FOLDER_RE = r'^(\d+\s*[-_.]\s*)?attachments$'


@upload_router.post('/upload')
async def upload(file: UploadFile = File(...), brain: str = Form('')):
    """Accept a file into staging (not Sources yet); /ingest-upload later turns it into a .md note.

    Any failure (staging folder not creatable, disk full, brain not writable...) is answered as JSON
    {ok: false, error} with the traceback in the log, never as a bare HTTP 500, so the page can say "error:
    <reason>" instead of "server error (500)"."""
    try:
        os.makedirs(STAGING, exist_ok=True)
        named = file.filename or ''
        if named in ('', 'blob', 'image.png'):
            # A pasted image comes without a name, or with a generic one: make it unique.
            named = f"paste-{int(time.time())}{os.path.splitext(named)[1] or '.png'}"
        staged = host._unique_path(str(STAGING), host._sanitize_filename(named))
        await host._save_upload_stream(file, staged)
        kept_as = os.path.basename(staged)
        home = host._brain_root(brain)
        suffix = os.path.splitext(staged)[1].lower()
        return {
            'ok': True,
            'staged': staged,
            'name': kept_as,
            'kind': 'image' if suffix in IMG_EXTS else 'file',
            'size': os.path.getsize(staged),
            "url": "/upload/raw?name=" + quote(kept_as),
            'sources': host._resolve_subfolder(home, SOURCES_FOLDER_RE, 'Sources'),
            'attachments': host._resolve_subfolder(home, ATTACHMENTS_FOLDER_RE, 'Attachments'),
        }
    except Exception as err:
        import traceback

        traceback.print_exc(file=sys.stderr)
        why = localefmt.chu(f'Không lưu được file tạm: {err}', f'Could not save the temporary file: {err}')
        return {'ok': False, 'error': why}


# ---- A whole brain as one .zip, out and back in (server/brain_export.py) ----------------------

def _zip_name_for(folder) -> str:
    """Download name of an exported brain: its label without characters a file name refuses."""
    label = brain_label.display(folder)
    for bad in '\\/:*?"<>|':
        label = label.replace(bad, '')
    label = ''.join(c for c in label if ord(c) >= 0x20).strip()
    return f"{label or folder.name or 'brain'}.zip"


def _work_dir(kind: str) -> Path:
    return config.STATE_DIR / kind


def _refuse(vi: str, en: str):
    return host._brain_error(vi, en, 404)


@transfer_router.post('/brains/export/start')
async def brain_export_start(brain: str = Form('brain')):
    """Pack a whole brain into one .zip in the background (Export on each row of the brain picker).

    The page polls /brains/export/status and then downloads /brains/export/file: packing a big brain takes longer
    than a proxy such as Cloudflare Tunnel waits for an answer, while a ready file downloads at once. Private files
    stay out (brain_export.kept_out) and the disk must keep brain_export.KEEP_FREE free."""
    folder = host._managed_brain_dir(brain)
    if folder is None:
        return _refuse('Chỉ xuất được bộ não Naota quản lý', 'Only brains Naota manages can be exported')
    started = await asyncio.to_thread(
        brain_export.export_start, folder, _work_dir('brain-export'), _zip_name_for(folder),
        host._app_version(),
    )
    return {'ok': True, **started}


@transfer_router.get('/brains/export/status')
def brain_export_status(id: str = Query('')):
    state = brain_export.export_status(id)
    if state:
        return {'ok': True, **state}
    return _refuse('Không thấy việc nén này (máy chủ vừa khởi động lại?)',
                   'This export is gone (did the server restart?)')


@transfer_router.get('/brains/export/file')
def brain_export_file(id: str = Query('')):
    ready = brain_export.export_file(id)
    if not ready:
        return _refuse('File chưa sẵn sàng hoặc đã hết hạn', 'The file is not ready or has expired')
    return FileResponse(ready[0], media_type='application/zip', filename=ready[1])


def _settle_imported(done: dict) -> None:
    # A brain removed earlier under this name left a tombstone that would sweep the new one away.
    git_brain.clear_tombstone(host.BRAINS_DIR, done['name'])
    host._ensure_brain_scaffold(Path(done['path']))


def _import_failure(err: Exception):
    """HTTP answer for an import step that failed."""
    if isinstance(err, brain_export.Offset):
        return JSONResponse({'ok': False, 'received': err.received}, status_code=409)
    if isinstance(err, brain_export.NoSpace):
        status, why = 507, brain_export.no_space_text(err)
    elif isinstance(err, brain_export.BadFile):
        status, why = 400, brain_export.bad_file_text()
    else:
        status, why = 500, localefmt.chu(f'Không nhập được: {err}', f'Could not import: {err}')
    return JSONResponse({'ok': False, 'error': why}, status_code=status)


async def _import_step(fn, *args):
    """Run one import step off the event loop: ('ok', value) or ('failed', http answer)."""
    try:
        return 'ok', await asyncio.to_thread(fn, _work_dir('brain-import'), *args)
    except Exception as err:  # noqa: BLE001
        return 'failed', _import_failure(err)


@transfer_router.post('/brains/import/start')
async def brain_import_start(size: int = Form(0), name: str = Form('')):
    """Open the upload of a brain file made by Export ("Upload a brain" in the brain picker).

    The file follows in pieces of `chunk` bytes (POST /brains/import/chunk), far below the ~100MB a request may
    carry through Cloudflare Tunnel, and /brains/import/finish unpacks it into a NEW brain in the background."""
    outcome, value = await _import_step(brain_export.upload_start, size, name)
    return {'ok': True, **value} if outcome == 'ok' else value


@transfer_router.post('/brains/import/chunk')
async def brain_import_chunk(request: Request, id: str = Query(''), offset: int = Query(0)):
    """One piece as raw bytes in the body, written at `offset`. A 409 carries `received`, where to resume from."""
    piece = await request.body()
    outcome, value = await _import_step(brain_export.upload_chunk, id, offset, piece)
    return {'ok': True, 'received': value} if outcome == 'ok' else value


@transfer_router.post('/brains/import/finish')
async def brain_import_finish(id: str = Form(''), label: str = Form('')):
    """Every piece has arrived: unpack in the background and poll /brains/import/status. Plugins, loops and pending
    reminders in the file arrive switched off (brain_export.import_zip explains why)."""
    outcome, value = await _import_step(
        brain_export.upload_finish, id, host.BRAINS_DIR, label, _settle_imported)
    return {'ok': True, **value} if outcome == 'ok' else value


@transfer_router.get('/brains/import/status')
def brain_import_status(id: str = Query('')):
    state = brain_export.import_status(id)
    if state:
        return {'ok': True, **state}
    return _refuse('Không thấy việc nhập này (máy chủ vừa khởi động lại?)',
                   'This import is gone (did the server restart?)')


# ---- File Manager: listing, Vault tree preferences, search -----------------------------------

HIDDEN_FOLDER_NAMES = ('.', 'node_modules', '__pycache__')
# Folders brain-wide scans never enter (search, the damaged-note check).
SCAN_SKIPPED = {'.git', 'node_modules', '__pycache__', '.obsidian', '.trash', '.venv', '.pytest_cache'}


def has_visible_subfolder(folder: Path, limit: int = 400) -> bool:
    """Does the folder hold at least one visible subfolder? It gives up (False) after `limit`
    entries, so one huge flat folder cannot slow the listing; search still finds its files."""
    dot, skipped = HIDDEN_FOLDER_NAMES[0], HIDDEN_FOLDER_NAMES[1:]
    with suppress(OSError), os.scandir(folder) as entries:
        for count, entry in enumerate(entries):
            if count >= limit:
                break
            if entry.name.startswith(dot) or entry.name in skipped:
                continue
            with suppress(OSError):
                if entry.is_dir():
                    return True
    return False


def _row_for(child: Path, with_dirs) -> dict:
    stat = child.stat()
    folder = child.is_dir()
    row = {
        'name': child.name,
        'type': 'dir' if folder else 'file',
        'size': stat.st_size if child.is_file() else 0,
        'mtime': stat.st_mtime,
        'ext': child.suffix.lower(),
    }
    if with_dirs and folder:
        row['dirs'] = has_visible_subfolder(child)
    return row


def _nearest_existing(target: Path, top: Path, home: Path) -> Path:
    """Where a link to a missing path opens: the closest folder that exists, but never the
    browse top when that sits above the brain (a mistyped link would list a whole drive)."""
    up = target.parent
    while top in up.parents and not up.is_dir():
        up = up.parent
    if up.is_dir() and not (up == top and top != home):
        return up
    return home if home.is_dir() else top


@browse_router.get('/files/list')
def files_list(brain: str = Query('brain'), path: str = Query(None), subdirs: int = Query(0)):
    """`subdirs=1` adds `dirs` to each folder row (does it hold folders?) so a folder picker can draw a ">" to enter
    it. The file browser does not ask for it."""
    top = host._files_root(brain)
    home = Path(host._brain_root(brain)).resolve()
    # No path opens the brain, "" the browse top, anything else is read against the top. The
    # read resolver also takes brain-relative paths, which is how chat links are written.
    try:
        where = home if path is None else host._safe_serve_path(brain, path)
    except ValueError as err:
        return JSONResponse({'error': str(err)}, status_code=400)
    # A link from chat may name a file, or nothing at all. Rather than an empty error page, the
    # parent (or nearest existing folder) opens and the client learns what was asked for:
    #   focus   = the file the path named (highlighted and opened for editing)
    #   missing = the path that does not exist (the client then searches by name, accents optional)
    focus = missing = ''
    if where.is_file():
        focus, where = where.name, where.parent
    elif not where.is_dir():
        missing = (path or '').replace('\\', '/').strip('/')
        where = _nearest_existing(where, top, home)
    try:
        children = list(where.iterdir())
    except OSError:
        refusal = localefmt.chu('Không mở được thư mục này (máy không cho đọc, hoặc ổ đĩa đã rút).',
                                'This folder cannot be opened (no permission, or its disk is gone).')
        return JSONResponse({'error': refusal}, status_code=403)
    rows = []
    for child in sorted(children, key=lambda c: (c.is_file(), c.name.lower())):
        with suppress(PermissionError, OSError):
            rows.append(_row_for(child, subdirs))
    rel = host._files_rel
    return {
        'root': brain_label.display(top) or str(top),
        'path': rel(top, where),
        'home': rel(top, home),  # the brain is "home" (the house button)
        'parent': rel(top, where.parent) if where != top else None,  # None hides "Up"
        'focus': focus,
        'missing': missing,
        'items': rows,
    }


@browse_router.get('/files/tree-prefs')
async def files_tree_prefs(brain: str = Query('brain')):
    """Folders the brain's Vault tree pins on top (`pinned`) and expands on load (`open`), brain-relative
    (vault_tree_prefs.py). Folders that no longer exist are dropped."""
    def read():
        return vault_tree_prefs.read(config.read_settings(), host._brain_root(brain))

    return {'ok': True, **(await asyncio.to_thread(read))}


@browse_router.post('/files/tree-prefs')
async def files_tree_prefs_save(brain: str = Form('brain'), pinned: str = Form('[]'),
                                open_dirs: str = Form('[]', alias='open')):
    """Replace both Vault tree lists of this brain. Each is a JSON list of brain-relative folders; the client sends
    exactly what it shows."""
    try:
        wanted = {'pinned': json.loads(pinned or '[]'), 'open': json.loads(open_dirs or '[]')}
    except json.JSONDecodeError:
        refusal = localefmt.chu('Danh sách thư mục không hợp lệ', 'Invalid folder list')
        return JSONResponse({'ok': False, 'error': refusal}, status_code=400)
    change = vault_tree_prefs.patch(host._brain_root(brain), wanted)
    await asyncio.to_thread(config.update_settings, change)
    return {'ok': True, **vault_tree_prefs.clean(wanted)}


def fold_accents(text: str) -> str:
    """Lower-case text without Vietnamese accents (đ becomes d), for accent-free name matching."""
    import unicodedata

    parts = unicodedata.normalize('NFD', text or '')
    plain = ''.join(c for c in parts if not unicodedata.combining(c))
    return plain.replace('đ', 'd').replace('Đ', 'D').lower()


def walk_brain(start: Path):
    """os.walk over a brain, pruning hidden and heavy folders as it goes."""
    for here, folders, names in os.walk(start):
        folders[:] = [f for f in folders if not f.startswith('.') and f not in SCAN_SKIPPED]
        yield here, folders, names


def first_hit(path: Path, needle: str):
    """(line, snippet) of the first case-blind match of `needle` in a text file of at most
    1 MB; None otherwise."""
    with suppress(OSError, ValueError):
        if path.stat().st_size <= 1_000_000:
            text = path.read_text(encoding='utf-8', errors='ignore')
            spot = text.lower().find(needle)
            if spot >= 0:
                around = text[max(0, spot - 40):spot + 80]
                return text.count('\n', 0, spot) + 1, around.replace('\n', ' ').replace('\r', ' ').strip()
    return None


class _Search:
    """One /files/search walk: what is matched, where paths are reported from, how many."""

    def __init__(self, query: str, mode: str, cap: int, top: Path, list_dirs: bool, dirs_only: bool):
        self.needle = query.lower()
        self.plain = fold_accents(query)
        # Several words also match a name holding all of them in any order
        # ("bảng giá" finds bang-gia-dich-vu.md).
        self.words = self.plain.split()
        self.mode, self.cap, self.top = mode, cap, top
        self.by_name = mode in ('name', 'all')
        self.by_text = mode in ('content', 'all')
        self.folders = self.by_name and (list_dirs or dirs_only)
        self.dirs_only = dirs_only
        self.found: list = []

    def name_matches(self, name: str) -> bool:
        plain = fold_accents(name)
        if self.needle in name.lower() or self.plain in plain:
            return True
        return len(self.words) > 1 and all(w in plain for w in self.words)

    def rel(self, path):
        with suppress(ValueError):
            return host._files_rel(self.top, path)
        return None  # outside the top: cannot be reported

    def full(self) -> bool:
        return len(self.found) >= self.cap

    def add_folders(self, here, folders) -> bool:
        for name in sorted(folders):
            if self.full():
                return False
            spot = self.rel(Path(here) / name) if self.name_matches(name) else None
            if spot is not None:
                self.found.append({'path': spot, 'name': name, 'type': 'dir', 'ext': '', 'snippet': '',
                                   'line': 0, 'match': 'name'})
        return True

    def add_files(self, here, names) -> bool:
        for name in sorted(names):
            if self.full():
                return False
            path = Path(here) / name
            suffix = path.suffix.lower()
            hit = first_hit(path, self.needle) if self.by_text and suffix in TEXT_SUFFIXES else None
            if hit is None and not (self.by_name and self.name_matches(name)):
                continue
            spot = self.rel(path)
            if spot is None:
                continue
            line, snippet = hit or (0, '')
            how = 'content' if self.mode == 'content' or hit is not None else 'name'
            self.found.append({'path': spot, 'name': name, 'ext': suffix, 'snippet': snippet,
                               'line': line, 'match': how})
        return True

    def run(self, start: Path) -> list:
        for here, folders, names in walk_brain(start):
            if self.folders and not self.add_folders(here, folders):
                break
            if self.dirs_only:
                continue  # the folder picker: files must not use up the limit
            if not self.add_files(here, names):
                break
        return self.found


@browse_router.get('/files/search')
async def files_search(
    brain: str = Query('brain'),
    q: str = Query(''),
    limit: int = Query(50),
    mode: str = Query('all'),
    include_dirs: bool = False,
    only_dirs: bool = False,
):
    """Look for files under the brain root, never the browse ceiling.

    On localhost the ceiling can be a whole drive, which is why it is not walked. `mode=name`
    matches file names of every type with or without accents, `mode=content` looks inside text
    files, `mode=all` (the default) does both. Files above 1 MB and hidden or heavy folders are
    skipped. Paths come back relative to the ceiling, as /files/list returns them, and the walk
    runs in the threadpool so the event loop is never blocked."""
    from starlette.concurrency import run_in_threadpool

    query = (q or '').strip()
    if not query:
        return {'items': [], 'q': query}
    how = (mode or 'all').strip().lower()
    how = how if how in ('name', 'content', 'all') else 'all'
    cap = 50
    with suppress(TypeError, ValueError):
        cap = max(1, min(int(limit), 200))
    # Paths are reported against the browse top, as /files/list does; the brain is what is walked.
    search = _Search(query, how, cap, host._files_root(brain), include_dirs, only_dirs)
    start = Path(host._brain_root(brain)).resolve()
    items = await run_in_threadpool(search.run, start)
    return {'items': items, 'q': query, 'mode': how}


# ---- Notes damaged by an old editor -----------------------------------------------------------
# An old visual editor rewrote frontmatter (`---` became `* * *`) and stacked escapes (`1.` turned
# into `1\.`, then `1\\.`). That path is closed, but damaged files still need repair. md_repair.py
# detects only what that one bug could produce.
DAMAGED_MAX_BYTES = 1_000_000  # the same size limit as content search
DAMAGED_MAX_HITS = 500  # enough for a very large brain without growing without bound


def damaged_notes(brain: str, only_paths: set = None) -> list:
    """Damaged .md files under the brain: [{path, name, van_de, mo_ta}], paths relative to the
    browse top like /files/list. `only_paths` (top-relative) limits the check to those."""
    top = host._files_root(brain)
    found = []
    for here, _folders, names in walk_brain(Path(host._brain_root(brain)).resolve()):
        for name in sorted(names):
            if len(found) >= DAMAGED_MAX_HITS:
                return found
            if not name.lower().endswith('.md'):
                continue
            note = Path(here) / name
            rel = None
            with suppress(ValueError):
                rel = host._files_rel(top, note)
            if rel is None or (only_paths is not None and rel not in only_paths):
                continue
            text = _small_text(note)
            problems = md_repair.tim_van_de(text) if text is not None else None
            if problems:
                found.append({'path': rel, 'name': name, 'van_de': problems,
                              'mo_ta': md_repair.mo_ta_van_de(problems)})
    return found


def _small_text(note: Path):
    with suppress(OSError, ValueError, UnicodeDecodeError):
        if note.stat().st_size <= DAMAGED_MAX_BYTES:
            return note.read_text(encoding='utf-8')
    return None


# ---- Folder zips and password reset help (answered by routes/notes_share.py) ------------------
# Tests replace the file cap and the chunked copy on main, so notes_share reads both through its deps.
ZIP_FILE_CAP = 20000


def add_to_zip(archive, path: Path, arcname: str, tick=None) -> None:
    """The entry zf.write(path, arcname) would make (the file's own time and mode, the archive's
    compression), copied 1 MB at a time with tick(n) after each piece so the dashboard shows real
    progress even for one large file."""
    entry = zipfile.ZipInfo.from_file(path, arcname)
    entry.compress_type = archive.compression
    field = 'compress_level' if hasattr(entry, 'compress_level') else '_compresslevel'
    setattr(entry, field, archive.compresslevel)
    with open(path, 'rb') as src, archive.open(entry, 'w') as dst:
        while block := src.read(1024 * 1024):
            dst.write(block)
            if tick is not None:
                tick(len(block))


# "Forgot your current password?": the script sits next to the repo, so the lookup is made here.
RESET_SCRIPT_NAMES = {'windows': 'reset-auth.bat', 'mac': 'reset-auth.command'}


def install_kind() -> str:
    if os.path.exists('/.dockerenv'):
        return 'docker'
    if sys.platform.startswith('win'):
        return 'windows'
    return {'darwin': 'mac'}.get(sys.platform, 'linux')


def reset_script_for(kind: str):
    """This install's reset script, or None when it cannot help: not a desktop install, the
    file is missing, or settings.json is not where the script looks (<repo>/server)."""
    wanted = RESET_SCRIPT_NAMES.get(kind)
    if not wanted:
        return None
    repo = Path(__file__).resolve().parent.parent.parent
    script = repo / wanted
    expected = repo / 'server' / 'settings.json'
    matches = False
    with suppress(Exception):
        matches = Path(config.SETTINGS_PATH).resolve() == expected.resolve()
    return script if matches and script.is_file() else None


# ---- Token dashboard (raw Claude and Codex logs plus the API path) -----------------------------
# One lock for every refresh: refresh() deletes a file's rows and inserts them again, so two at
# once insert duplicates and the page shows twice the tokens. Two tabs were enough, or one tab
# asking /usage/summary and /usage/tong-quan together.
_USAGE_REFRESH_LOCK = asyncio.Lock()


async def refresh_usage_once() -> dict:
    """Serialised incremental refresh; a failure is logged and swallowed, since stale numbers
    beat an error page."""
    try:
        async with _USAGE_REFRESH_LOCK:
            return await asyncio.to_thread(usage_index.refresh)
    except Exception as err:  # noqa: BLE001
        print(f'[usage refresh] {type(err).__name__}: {err}', file=sys.stderr)
        return {}


@usage_router.get('/usage/summary')
async def usage_summary(period: str = 'this_month', provider: str = '', project: str = '', refresh: int = 1):
    """Token report for a period: KPIs, breakdowns and a time series compared with the previous period. By default it
    refreshes incrementally first (cheap once the index is warm)."""
    if refresh:
        await refresh_usage_once()
    # The sqlite query also runs off the loop: tens of milliseconds there stall every request,
    # Docker's healthcheck included.
    try:
        report = await asyncio.to_thread(
            usage_index.summary, period=period, provider=provider or None, project=project or None)
    except ValueError as err:
        return JSONResponse({'error': str(err)}, status_code=400)
    try:
        report['by_chat'] = await asyncio.to_thread(
            usage_chats.top_chats, *report['range'], provider or None)
    except Exception as err:  # noqa: BLE001 - one table less, never a page that will not open
        print(f'[usage chats] {type(err).__name__}: {err}', file=sys.stderr)
        report['by_chat'] = []
    return report


@usage_router.get('/usage/insights')
async def usage_insights(period: str = 'this_month', refresh: int = 0):
    """Suggested actions for a period. Not refreshed by default: the page already did that through
    /usage/summary."""
    if refresh:
        await refresh_usage_once()
    try:
        items = await asyncio.to_thread(usage_index.insights, period=period)
    except ValueError as err:
        return JSONResponse({'error': str(err)}, status_code=400)
    extra = None
    with suppress(Exception):  # one more line must never sink the whole list
        extra = await asyncio.to_thread(tool_output_insight)
    if extra:
        items = [*(items or []), extra]
    return {'items': items}


def tool_output_insight():
    """Usage-page hint from the hub meter (mcp_hub.result_size_stats): over the past week, how much
    tool output the sources produced and how much of it a model had to read. None when there is
    nothing worth saying."""
    stats = mcp_hub.result_size_stats(7)
    if not stats.get('calls') or int(stats.get('raw_chars') or 0) < 50_000:
        return None
    total, read = int(stats['raw_chars']), int(stats['sent_chars'])
    vietnamese = localefmt.ngon_ngu_giao_dien() == 'vi'

    def num(value) -> str:
        text = f'{int(value):,}'
        return text.replace(',', '.') if vietnamese else text

    biggest = (stats.get('by_tool') or [{}])[0]
    heaviest = ' '.join(filter(None, (str(biggest.get('source') or ''), str(biggest.get('tool') or ''))))
    if stats.get('shaping_on'):
        if stats.get('saved_pct', 0) < 5:
            return None
        pct, saved = stats['saved_pct'], num(stats['saved_tokens_est'])
        return {
            'level': 'info',
            'title': localefmt.chu(f'Kết quả tool: giữ {pct}% ngoài hội thoại',
                                   f'Tool results: {pct}% kept out of the conversation'),
            'detail': localefmt.chu(
                f'7 ngày qua các nguồn trả về {num(total)} ký tự, model chỉ phải đọc '
                f'{num(read)} (ước khoảng {saved} token). Bản đầy đủ vẫn được cất '
                f'để tra lại. Nặng nhất: {heaviest}.',
                f'In the last 7 days the sources returned {num(total)} characters and the '
                f'model read {num(read)} (about {saved} tokens saved). Full copies '
                f'stay stored. Heaviest: {heaviest}.',
            ),
        }
    too_big = stats.get('over_cap')
    if not too_big:
        return None
    return {
        'level': 'warn',
        'title': localefmt.chu('Làm gọn kết quả tool đang tắt', 'Tool result shaping is off'),
        'detail': localefmt.chu(
            f'7 ngày qua có {num(too_big)} kết quả tool vượt 8.000 ký tự, model phải nhận '
            f'nguyên hoặc bị cắt. Nặng nhất: {heaviest}.',
            f'In the last 7 days {num(too_big)} tool results were over 8,000 characters; '
            f'the model got them whole or cut. Heaviest: {heaviest}.',
        ),
    }


@usage_router.post('/usage/refresh')
async def usage_refresh():
    """Run one incremental scan of the three usage sources and return what it processed."""
    return await refresh_usage_once()
