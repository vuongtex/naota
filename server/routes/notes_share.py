"""Brain file routes that live between the File Manager and the token dashboard.

Moved out of main.py as one block, in the order the routes were added there (Starlette matches
them in that order):

- `/files/*` reads, writes, renames, uploads and zips brain files, repairs notes damaged by the
  retired visual editor, opens a file with the owner's own app, and feeds the dataview index;
- `/auth/reset-help*` points the owner at the password reset script;
- `/share/*`, `/s/*` and `/brains/<name>/<path>` are the public share links and the old file
  links (the only doors onto brain files that need no sign-in);
- `/workflows*`, `/capability/meta`, `/agents/tags/*`, `/export`, `/import` and `/usage`.

Nothing here imports main. Everything borrowed from it comes through `NotesShareDeps`, and most
fields are callables so each request sees main's current binding: tests replace `main.<name>`
and expect these routes to notice.
"""

import asyncio
import contextlib
import dataclasses
import functools
import hashlib
import ipaddress
import json
import mimetypes
import os
import posixpath
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Body, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

import agent_tags
import brain_paths
import config
import git_brain
import image_thumb
import local_open
import localefmt
import md_repair
import naota_core
import share_bundle
import share_render
import share_stats
import share_store
import skill_router
import store_guard
import system_sync
import usage_store
import vault_tree_prefs
import workflow_graph
import workflow_runtime


@dataclasses.dataclass(frozen=True)
class NotesShareDeps:
    """What these routes take from main.py.

    Callables are looked up again on every call. `agent_gone` and `meta_folders` are plain values,
    taken once when main registers the routes."""

    brain_root: Callable[..., Any]
    brain_key: Callable[..., str]
    brains_dir: Callable[[], Any]
    files_root: Callable[..., Path]
    files_rel: Callable[..., str]
    safe_path: Callable[..., Path]
    safe_serve_path: Callable[..., Path]
    path_within: Callable[..., bool]
    outside_error: Callable[[], Exception]
    resolve_subfolder: Callable[..., str]
    sanitize_filename: Callable[..., str]
    unique_path: Callable[..., str]
    save_upload_stream: Callable[..., Any]
    atomic_write_text: Callable[..., None]
    text_exts: Callable[[], Any]
    safe_brain_name: Callable[..., str]
    direct_local_request: Callable[..., bool]
    damaged_notes: Callable[..., list]
    damaged_note_cap: Callable[[], int]
    zip_add: Callable[..., None]
    zip_max_files: Callable[[], int]
    reset_kind: Callable[[], str]
    reset_script: Callable[..., Any]
    reset_scripts: Callable[[], dict]
    get_store: Callable[[], Any]
    scan_note: Callable[..., tuple]
    taskinbox_seed: Callable[[], str]
    today: Callable[[], str]
    read_md: Callable[..., tuple]
    write_md: Callable[..., None]
    edit_file_meta: Callable[..., dict]
    edit_agent_meta: Callable[..., dict]
    agent_gone: type
    meta_folders: dict
    agents_dir: Callable[..., Path]
    workflows_dir: Callable[..., Path]
    skills_dir: Callable[..., Path]
    agents_index: Callable[..., list]
    group_of: Callable[..., str]
    agent_tag_fields: Callable[..., dict]
    tag_refusal: Callable[..., JSONResponse]
    core_refusal: Callable[[], JSONResponse]
    ascii_slug: Callable[..., str]
    load_workflow_graph: Callable[..., Any]
    context_runtime: Callable[[], Any]
    app_version: Callable[[], str]
    rebuild_index: Callable[..., Any]


class _Wiring:
    deps: Optional[NotesShareDeps] = None


def _host() -> NotesShareDeps:
    return _Wiring.deps


router = APIRouter()

# Same name main.py keeps as NHOM_MAC_DINH. It has to be a literal here because it is the
# default of a form field, read when this module is imported.
DEFAULT_GROUP = 'Chung'

_YES = ('1', 'true', 'yes', 'on')


def _refuse(status: int, **body) -> JSONResponse:
    """A JSON error reply. The keys keep the order they are written in."""
    return JSONResponse(body, status_code=status)


def _resolved(resolve: Callable, brain: str, rel: str):
    """`resolve(brain, rel)`, or the 400 reply naming why it refused the path.

    Like the other helpers here that may refuse, it hands back either the value or a
    JSONResponse, and the caller returns the latter as it is."""
    try:
        return resolve(brain, rel)
    except ValueError as exc:
        return _refuse(400, error=str(exc))


def _file_not_found() -> JSONResponse:
    return _refuse(404, error=localefmt.chu('Không tìm thấy file', 'File not found'))


def _guess_type(target: Path, fallback: str) -> str:
    return mimetypes.guess_type(target.name)[0] or fallback


def _within(folder: Path, target: Path) -> bool:
    """True when `target` sits in `folder` or anywhere below it."""
    return target.parent == folder or folder in target.parents


# ---- Damaged notes: the memory of brains already found clean ----
# The file name predates this module; existing installs already have one on disk.
_CLEAN_MARKS_FILE = config.STATE_DIR / 'md_hong_da_soi.json'


def _clean_marks() -> dict:
    try:
        loaded = json.loads(_CLEAN_MARKS_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def brain_marked_clean(broot: str) -> bool:
    """True once a full check of this brain root found nothing to repair."""
    try:
        entry = _clean_marks().get(str(broot), {})
        return bool(entry.get('sach'))
    except (AttributeError, ValueError):
        return False


def _remember_check(broot: str, clean: bool) -> None:
    """Store the result of a full check. A failure is logged and the check simply runs again."""
    try:
        marks = _clean_marks()
        marks[str(broot)] = {'sach': bool(clean), 'ts': time.time()}
        text = json.dumps(marks, ensure_ascii=False, indent=1)
        _host().atomic_write_text(_CLEAN_MARKS_FILE, text)
    except Exception as exc:
        reason = f'{type(exc).__name__}: {exc}'
        print(f'[md-hong] could not save the checked mark: {reason}', file=sys.stderr)


_IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.gif', '.webp')


@router.get('/files/resolve')
def files_resolve(brain: str = Query('brain'), path: str = Query('')):
    """Absolute path of a file already inside the brain, for the composer's "Pick a file from the brain" item. `path` is
    ceiling-relative as /files/search returns it; only a real file under the brain root passes (no `..`, absolute
    paths or symlinks leading out)."""
    host = _host()
    rel = (path or '').strip().replace('\\', '/')
    if not rel or rel.startswith('/') or re.match(r'^[A-Za-z]:', rel):
        return _refuse(400, ok=False, error='path')
    ceiling = Path(host.files_root(brain)).resolve()
    brain_dir = Path(host.brain_root(brain)).resolve()
    try:
        target = (ceiling / rel).resolve(strict=True)
    except (OSError, RuntimeError):
        return _refuse(400, ok=False, error='not_found')
    if not (target.is_file() and host.path_within(brain_dir, target)):
        return _refuse(400, ok=False, error='outside')
    kind = 'image' if target.suffix.lower() in _IMAGE_SUFFIXES else 'file'
    size = target.stat().st_size
    return {'ok': True, 'path': str(target), 'name': target.name, 'size': size, 'kind': kind}


@router.get('/files/md-hong', name='files_md_hong')
async def files_md_damaged(brain: str = Query('brain'), force: str = Query('')):
    """Read-only: list .md files still carrying the old editor's damage.

    Each brain is checked once. The check reads every note, and the dashboard calls it whenever the Files page opens;
    on a VPS brain with thousands of notes that meant tens of MB re-read each time, fighting the user's own search for
    disk and threads (the "folder tree loads very slowly" reports). A clean result is remembered for good, because the
    damage came from an editor that no longer exists. A dirty result is not remembered, so the repair offer returns.
    `force=1` re-checks from scratch (for a vault copied in from another machine)."""
    host = _host()
    brain_key = str(Path(host.brain_root(brain)).resolve())
    rescan = str(force or '').strip() in ('1', 'true', 'on')
    if not rescan and brain_marked_clean(brain_key):
        return {'items': [], 'cham_nguong': False, 'bo_qua': 'da-soi-sach'}
    found = await run_in_threadpool(host.damaged_notes, brain)
    _remember_check(brain_key, not found)
    return {'items': found, 'cham_nguong': len(found) >= host.damaged_note_cap()}


@router.post('/files/md-hong/sua', name='files_md_hong_sua')
async def files_md_repair(brain: str = Form('brain'), paths: str = Form('')):
    """Repair for real. `paths` is a JSON list of ceiling-relative paths; empty repairs everything the check finds.
    Writes are atomic, and a brain with git backup keeps every change traceable like any other edit."""
    host = _host()
    selected = None
    if (paths or '').strip():
        try:
            selected = {str(item).replace('\\', '/').strip('/') for item in json.loads(paths)}
        except (ValueError, TypeError):
            unreadable = localefmt.chu('Danh sách đường dẫn không đọc được',
                                       'Could not read the path list')
            return _refuse(400, error=unreadable)

    def repair_selected():
        repaired, refused = [], []
        for hit in host.damaged_notes(brain, selected):
            try:
                note = host.safe_path(brain, hit['path'])
                fixed_text, problems = md_repair.sua(note.read_text(encoding='utf-8'))
                host.atomic_write_text(note, fixed_text)
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                refused.append({'path': hit['path'], 'name': hit['name'], 'loi': str(exc)})
            else:
                repaired.append({'path': hit['path'], 'name': hit['name'], 'van_de': problems})
        return repaired, refused

    repaired, refused = await run_in_threadpool(repair_selected)
    return {'ok': True, 'da_sua': repaired, 'loi': refused}


_VIEW_LIMIT = 2_000_000  # bytes the editor opens as text


@router.get('/files/read')
def files_read(brain: str = Query('brain'), path: str = Query(...)):
    host = _host()
    target = _resolved(host.safe_serve_path, brain, path)
    if isinstance(target, JSONResponse):
        return target
    if not target.is_file():
        return _file_not_found()
    if target.stat().st_size > _VIEW_LIMIT:
        return _refuse(413, error=localefmt.chu('File quá lớn để xem (>2MB) - hãy tải về',
                                                'File too large to view (>2MB) - download it instead'))
    try:
        text = target.read_text(encoding='utf-8')
    except Exception:
        return _refuse(415, error=localefmt.chu('File nhị phân - không xem được dạng văn bản',
                                                'Binary file - cannot be shown as text'))
    suffix = target.suffix.lower()
    # `abs` is the real location. The editor hands it to the engine when the open file is pinned
    # to the chat; `path` counts from the browse ceiling, which is not always the brain root.
    return {'path': path, 'name': target.name, 'content': text, 'abs': str(target), 'rev': _text_rev(text),
            'editable': suffix in host.text_exts(), 'ext': suffix}


def _text_rev(text: str) -> str:
    """Short fingerprint of a file's text. Line ends do not count: forms send them as CRLF."""
    plain = text.replace('\r\n', '\n').replace('\r', '\n')
    return hashlib.sha1(plain.encode('utf-8', 'surrogatepass')).hexdigest()[:20]


def _changed_since(target: Path, rev: str, content: str) -> Optional[JSONResponse]:
    """A 409 with the text now on disk when it is neither the one the editor started from (`rev`)
    nor the one it is sending. None when the save may go ahead, a deleted file included."""
    if not target.is_file():
        return None
    try:
        current = target.read_text(encoding='utf-8')
    except (OSError, ValueError):
        return None
    now = _text_rev(current)
    if now in (rev, _text_rev(content)):
        return None
    why = localefmt.chu('File đã được sửa ở nơi khác sau khi bạn mở.',
                        'The file was changed elsewhere after you opened it.')
    return _refuse(409, ok=False, code='changed', error=why, content=current, rev=now)


def _name_in_use() -> JSONResponse:
    """The 409 for a new or renamed entry whose name is already taken. `code` lets the dashboard
    ask for another name rather than show a generic failure."""
    taken = localefmt.chu('Đã có tệp hoặc thư mục tên này. Hãy đặt tên khác.',
                          'A file or folder with this name already exists. Choose another name.')
    return _refuse(409, ok=False, code='exists', error=taken)


def _create_new_file(target: Path, content: str):
    """Write `content` into a file that must not exist yet; a taken name gets the 409."""
    # A folder of that name: Windows would answer "permission denied" instead of "exists".
    if target.is_dir():
        return _name_in_use()
    try:
        # Mode 'x' fails when the file exists, so of two racing requests only one creates it.
        with open(target, 'x', encoding='utf-8', newline='') as fresh:
            fresh.write(content)
    except FileExistsError:
        return _name_in_use()
    except OSError as exc:
        return _refuse(500, ok=False, error=str(exc))
    return {'ok': True}


# Copies of words that could not go into their file. One folder of its own and a `.txt` ending: beside
# the file, and as `.md`, a copy of a loop would run, a copy of an assistant or workflow would be listed.
# The path of the file is kept under it, so backup and export treat the copy as that file (git_brain).
def _keep_aside(brain: str, original: Path, content: str, into: str):
    """Keep `content`, typed into `original`, as `ban-cat-rieng/<its path> (<time>).txt` of the brain. `into` names
    a copy to write again. Answers {ok, kept: path inside the brain}."""
    host = _host()
    root = Path(host.brain_root(brain)).resolve()
    folder = root / git_brain.KEPT_COPIES_DIR
    if into != 'new':
        again = (root / into).resolve()
        if folder.resolve() not in again.parents or not again.is_file():
            return _refuse(404, ok=False, error=localefmt.chu('Không thấy bản đã cất', 'The kept copy was not found'))
        host.atomic_write_text(again, content)
        return {'ok': True, 'kept': into}
    try:
        inside = original.resolve().relative_to(root).as_posix()
    except ValueError:
        inside = original.name
    beside = folder / inside
    stamp = time.strftime('%Y-%m-%d %H-%M-%S')
    for extra in ('', *(f' {number}' for number in range(2, 100))):
        target = beside.with_name(f'{beside.name} ({stamp}{extra}).txt')
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, 'x', encoding='utf-8', newline='') as copy:
                copy.write(content)
        except FileExistsError:
            continue
        except OSError as exc:
            return _refuse(500, ok=False, error=str(exc))
        return {'ok': True, 'kept': target.relative_to(root).as_posix()}
    return _name_in_use()


@router.post('/files/write')
async def files_write(brain: str = Form('brain'), path: str = Form(...), content: str = Form(''),
                      create: str = Form(''), rev: str = Form(''), aside: str = Form('')):
    """Save a file. `rev` is the fingerprint /files/read gave with the text being edited: when Naota or another
    device changed the file since, nothing is written and the 409 carries the newer text. `aside` (`new`, or the name
    an earlier call gave) leaves the file alone and keeps the text as a copy, see _keep_aside. `create=1` only ever makes a new file and
    answers 409 for a taken name, leaving that file alone (the dashboard's "New file" once sent a plain empty save that wiped a same-named file)."""
    host = _host()
    target = _resolved(host.safe_path, brain, path)
    if isinstance(target, JSONResponse):
        return target
    if isinstance(aside, str) and aside.strip():
        return _keep_aside(brain, target, content, aside.strip())
    target.parent.mkdir(parents=True, exist_ok=True)
    if create.strip().lower() in _YES:
        return _create_new_file(target, content)
    newer = _changed_since(target, rev, content) if rev and isinstance(rev, str) else None
    if newer is not None:
        return newer
    host.atomic_write_text(target, content)
    return {'ok': True, 'rev': _text_rev(content)}


@router.post('/files/mkdir')
async def files_mkdir(brain: str = Form('brain'), path: str = Form(''), name: str = Form(...)):
    host = _host()
    rel = (path.rstrip('/') + '/' + host.sanitize_filename(name)).lstrip('/')
    folder = _resolved(host.safe_path, brain, rel)
    if isinstance(folder, JSONResponse):
        return folder
    if folder.exists():
        return _name_in_use()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return _refuse(500, ok=False, error=str(exc))
    return {'ok': True}


def _remove_entry(target: Path) -> None:
    if target.is_dir():
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()


@router.post('/files/delete')
async def files_delete(brain: str = Form('brain'), path: str = Form(...)):
    host = _host()
    target = _resolved(host.safe_path, brain, path)
    if isinstance(target, JSONResponse):
        return target
    if target in (host.files_root(brain), Path(host.brain_root(brain)).resolve()):
        return _refuse(400, error=localefmt.chu('Không thể xoá thư mục gốc / brain',
                                                'Cannot delete the root / brain folder'))
    try:
        _remove_entry(target)
    except Exception as exc:
        return _refuse(500, error=str(exc))
    await asyncio.to_thread(_follow_tree_prefs, brain, target, None)
    return {'ok': True}


@router.post('/files/rename')
async def files_rename(brain: str = Form('brain'), path: str = Form(...), newname: str = Form(...)):
    host = _host()
    try:
        source = host.safe_path(brain, path)
        parent = str(Path(path).parent).replace('\\', '/')
        parent = '' if parent == '.' else parent
        new_rel = (parent + '/' + host.sanitize_filename(newname)).lstrip('/')
        target = host.safe_path(brain, new_rel)
    except ValueError as exc:
        return _refuse(400, error=str(exc))
    if not source.exists():
        return _refuse(404, error=localefmt.chu('Không tìm thấy', 'Not found'))
    # Path.rename would quietly replace a file on Linux and macOS, so a taken name is refused
    # first. A change of letter case on a case-insensitive disk is the same file: allowed.
    if target.exists() and not _same_file(source, target):
        return _name_in_use()
    try:
        source.rename(target)
    except FileExistsError:  # Windows: the name got taken between the check and the rename
        return _name_in_use()
    except OSError as exc:
        return _refuse(500, ok=False, error=str(exc))
    await asyncio.to_thread(_follow_tree_prefs, brain, source, target)
    return {'ok': True}


def _same_file(first: Path, second: Path) -> bool:
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def _follow_tree_prefs(brain: str, old: Path, new) -> None:
    """Keep the Vault tree's pinned and open-by-default folders in step with a rename (or drop
    them on delete). The file operation already worked, so a failure here is only logged."""
    try:
        change = vault_tree_prefs.moved(config.read_settings(), _host().brain_root(brain), old, new)
        if change:
            config.update_settings(change)
    except Exception as exc:
        print(f'[vault_tree_prefs] could not follow {old} -> {new}: {exc}', file=sys.stderr)


# The dashboard names a folder by its role; the brain's real folder for that role is looked up
# with the pattern ("05 - Attachments" counts), and the plain name is created only when none
# exists, so a brain never ends up with two attachment folders.
LOGICAL_FOLDERS = {
    'sources': (r'^(\d+\s*[-_.]\s*)?sources$', 'Sources'),
    'attachments': (r'^(\d+\s*[-_.]\s*)?attachments$', 'Attachments'),
    # Pictures pasted into notes (dashboard/note-images.js). Not attachments/: media_gc clears
    # that folder after 30 days, and a note links its pictures for good.
    'images': (r'^(\d+\s*[-_.]\s*)?images$', 'images'),
}
# Note pictures are raster only: they show inline, and an SVG can carry script.
_NOTE_IMAGE_SUFFIXES = {'.webp', '.jpg', '.jpeg', '.png', '.gif', '.avif', '.bmp'}


def _upload_place_by_role(host, brain: str, folder: str, filename):
    """`(folder, path sent back)` for an upload aimed at a logical folder, or a refusal."""
    role = folder.strip().lower()
    pattern = LOGICAL_FOLDERS.get(role)
    if not pattern:
        return _refuse(400, error=localefmt.chu('Thư mục không hợp lệ', 'Invalid folder'))
    note_picture = role == 'images'
    if note_picture:
        suffix = os.path.splitext(host.sanitize_filename(filename))[1].lower()
        if suffix not in _NOTE_IMAGE_SUFFIXES:
            return _refuse(400, error=localefmt.chu(
                'Ảnh trong note chỉ nhận WebP, JPG, PNG, GIF, AVIF hoặc BMP',
                'Note images accept only WebP, JPG, PNG, GIF, AVIF or BMP'))
    target_dir = Path(host.resolve_subfolder(host.brain_root(brain), *pattern))
    # Uploads come back relative to the browse ceiling, because the client stores and reopens
    # them that way and a server path must never reach the project database. A note picture is
    # the exception: the note embeds it from the brain root, which survives a move to another
    # machine.
    try:
        if note_picture:
            brain_dir = Path(host.brain_root(brain)).resolve()
            rel_dir = target_dir.resolve().relative_to(brain_dir).as_posix()
        else:
            rel_dir = target_dir.relative_to(host.files_root(brain)).as_posix()
    except ValueError:
        return _refuse(400, error=localefmt.chu('Thư mục nằm ngoài phạm vi duyệt',
                                                'The folder is outside the browsable area'))
    return target_dir, rel_dir


def _upload_place_by_path(host, brain: str, path: str):
    target_dir = _resolved(host.safe_path, brain, path)
    if isinstance(target_dir, JSONResponse):
        return target_dir
    return target_dir, (path or '').strip().replace('\\', '/').strip('/')


@router.post('/files/upload')
async def files_upload(file: UploadFile = File(...), brain: str = Form('brain'),
                       path: str = Form(''), folder: str = Form('')):
    """Upload into the brain. A logical `folder` lets the server pick the real folder; otherwise `path` (relative to
    the browse ceiling) is used as before."""
    host = _host()
    if folder:
        place = _upload_place_by_role(host, brain, folder, file.filename)
    else:
        place = _upload_place_by_path(host, brain, path)
    if isinstance(place, JSONResponse):
        return place
    target_dir, rel_dir = place
    target_dir.mkdir(parents=True, exist_ok=True)
    destination = host.unique_path(str(target_dir), host.sanitize_filename(file.filename))
    try:
        await host.save_upload_stream(file, destination)
    except Exception as exc:
        return _refuse(500, error=localefmt.chu(f'Ghi file thất bại: {exc}',
                                                f'Writing the file failed: {exc}'))
    stored = os.path.basename(destination)
    # The caller gets the exact path used, so it never rebuilds it or guesses the folder.
    where = f'{rel_dir}/{stored}' if rel_dir else stored
    return {'ok': True, 'name': stored, 'dir': rel_dir, 'path': where}


@router.get('/files/download')
async def files_download(brain: str = Query('brain'), path: str = Query(...)):
    target = _resolved(_host().safe_serve_path, brain, path)
    if isinstance(target, JSONResponse):
        return target
    if target.is_dir():
        return await zip_dir_response(brain, path)  # a folder arrives as a .zip
    if target.is_file():
        return FileResponse(str(target), filename=target.name)
    return _file_not_found()


# ---- Folder downloads as .zip ----
# On localhost the ceiling can be a whole drive, and one click near the top would try to pack
# hundreds of thousands of files. The walk stops at the first limit crossed and nothing partial
# is sent. The file count limit stays in main.py (tests lower it there).
ZIP_BYTE_LIMIT = 2 * 1024 ** 3  # 2 GB of file data before compression


class FolderTooLarge(Exception):
    """The folder passed a zip limit: the owner is asked to download its subfolders instead."""


def _walk_for_zip(src: Path, archive=None, tick=None):
    """Count the files under `src` and their bytes; with `archive`, write them into it as well.

    Symlinks are left out so the walk cannot leave the ceiling. Raises FolderTooLarge past a
    limit. Slow on big folders, so callers run it in the threadpool. `tick(n)` hears every chunk
    written."""
    host = _host()
    top = Path(src.name)
    count = total = 0
    for dirpath, dirnames, filenames in os.walk(src, followlinks=False):
        here = Path(dirpath)
        dirnames[:] = [sub for sub in dirnames if not os.path.islink(os.path.join(dirpath, sub))]
        if archive is not None:
            inner = here.relative_to(src)
            entry = src.name if str(inner) == '.' else (top / inner).as_posix()
            archive.writestr(entry + '/', b'')  # an empty folder still shows up in the archive
        for name in filenames:
            item = here / name
            if item.is_symlink() or brain_paths.is_key_store(item):
                continue
            try:
                size = item.stat().st_size
            except OSError:
                continue  # locked, or gone since the folder was listed
            count += 1
            total += size
            if count > host.zip_max_files() or total > ZIP_BYTE_LIMIT:
                raise FolderTooLarge()
            if archive is not None:
                with contextlib.suppress(OSError, ValueError):
                    host.zip_add(archive, item, (top / item.relative_to(src)).as_posix(), tick)
    return count, total


# Download token -> bytes zipped so far, polled through /files/zip?progress=1 for a real
# percentage. An entry lives only while its archive is being built.
ZIP_PROGRESS: dict = {}
_TOKEN_SHAPE = re.compile(r'[a-z0-9]{4,16}')


def _build_zip(src: Path, dst: str, token: str = ''):
    """Write the archive of `src` to `dst`; returns (files, bytes). With a token, ZIP_PROGRESS
    shows how far it got until it finishes."""
    import zipfile

    def add_progress(amount):
        ZIP_PROGRESS[token] = ZIP_PROGRESS.get(token, 0) + amount

    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        if not token:
            return _walk_for_zip(src, archive)
        ZIP_PROGRESS[token] = 0
        try:
            return _walk_for_zip(src, archive, add_progress)
        finally:
            ZIP_PROGRESS.pop(token, None)


def _discard(file_path) -> None:
    with contextlib.suppress(OSError):
        os.unlink(file_path)


def _too_big_reply() -> JSONResponse:
    files = f'{_host().zip_max_files():,}'
    gigabytes = ZIP_BYTE_LIMIT // (1024 ** 3)
    text = localefmt.chu(
        f'Thư mục quá lớn để nén (trần {files} file hoặc {gigabytes}GB). '
        'Hãy tải từng thư mục con.',
        f'Folder too large to compress (limit {files} files or {gigabytes}GB). '
        'Download the subfolders one by one.',
    )
    return _refuse(413, error=text)


async def _measure_folder(folder: Path, archive_name: str):
    try:
        count, total = await run_in_threadpool(_walk_for_zip, folder, None)
    except FolderTooLarge:
        return _too_big_reply()
    except Exception as exc:
        return _refuse(500, error=localefmt.chu(f'Không đọc được thư mục: {exc}',
                                                f'Could not read the folder: {exc}'))
    return {'ok': True, 'files': count, 'bytes': total, 'name': archive_name}


async def zip_dir_response(brain: str, path: str, probe: bool = False, token: str = ''):
    """What /files/zip and folder downloads answer: a .zip of the folder, or with `probe` only its
    size as JSON. Kept apart from the handlers, which must not call one another.

    The archive is finished in a temp file before the first byte leaves, so a page cannot see the
    download begin. The dashboard therefore sends a short token, polls the byte count kept under
    it, and hides its "zipping" note when the cookie named after the token arrives with the file
    (dashboard/folder-download.js). The temp file is removed once it has been sent."""
    import tempfile

    from starlette.background import BackgroundTask

    folder = _resolved(_host().safe_serve_path, brain, path)
    if isinstance(folder, JSONResponse):
        return folder
    if not folder.is_dir():
        return _refuse(404, error=localefmt.chu('Không phải thư mục', 'Not a folder'))
    archive_name = (folder.name or 'brain') + '.zip'
    if probe:
        return await _measure_folder(folder, archive_name)
    if not (isinstance(token, str) and _TOKEN_SHAPE.fullmatch(token)):
        token = ''
    handle, temp_path = tempfile.mkstemp(prefix='naota-zip-', suffix='.zip')
    os.close(handle)
    try:
        await run_in_threadpool(_build_zip, folder, temp_path, token)
    except FolderTooLarge:
        _discard(temp_path)
        return _too_big_reply()
    except Exception as exc:
        _discard(temp_path)
        return _refuse(500, error=localefmt.chu(f'Nén thất bại: {exc}', f'Compression failed: {exc}'))
    cleanup = BackgroundTask(_discard, temp_path)
    reply = FileResponse(temp_path, media_type='application/zip', filename=archive_name,
                         background=cleanup)
    if token:
        # Tells the page the download has started; there is nothing secret in it.
        reply.set_cookie('jvdl_' + token, '1', max_age=60, path='/', samesite='lax')
    return reply


@router.get('/files/zip')
async def files_zip(brain: str = Query('brain'), path: str = Query(''), probe: int = Query(0),
                    t: str = Query(''), progress: int = Query(0)):
    """Download a whole folder as .zip (download button in the File Manager and the file tree).

    `probe=1` measures first (file count, size) and returns JSON, so the dashboard can explain a refusal or ask for
    confirmation on a heavy folder instead of the browser saving an error page. `progress=1` reports the raw bytes
    zipped so far for token `t`, or null when no such zip is running."""
    if isinstance(progress, int) and progress:
        return {'done': ZIP_PROGRESS.get(t) if isinstance(t, str) else None}
    return await zip_dir_response(brain, path, probe=bool(probe), token=t)


# ---- Serving a file as it is ----
# Types a browser runs script in when it opens them as a page. A customer could send the shop bot
# an .html file that lands in inbox/khach/; served inline on the dashboard's own origin, its
# script would run with the owner's session (chat, file writes, the terminal). Those types get
# the sandbox of a /s/ share page, an opaque origin. PDFs and images are left alone: Chrome does
# not render a PDF inside a sandbox.
_SCRIPTABLE_TYPES = ('text/html', 'application/xhtml+xml', 'image/svg+xml', 'text/xml',
                     'application/xml')


def sandbox_if_scriptable(resp, media_type: str):
    """Give `resp` the share sandbox policy when its media type can run script; returns `resp`."""
    base = str(media_type or '').split(';')[0].strip().lower()
    if base in _SCRIPTABLE_TYPES or base.endswith('+xml'):
        resp.headers['Content-Security-Policy'] = share_render.CSP_HTML
    return resp


def raw_file_response(brain: str, path: str, dl: bool = False):
    """The answer of /files/raw, outside the handler so other code can reuse it: the file shown
    in the browser, or saved as a download when `dl` is true."""
    target = _resolved(_host().safe_serve_path, brain, path)
    if isinstance(target, JSONResponse):
        return target
    if not target.is_file():
        return _file_not_found()
    if dl:
        return FileResponse(str(target), filename=target.name)  # keeps the accented name
    guessed = mimetypes.guess_type(target.name)[0]
    # Inline yet named, so a type the browser cannot show (.xlsx) is saved under its own name
    # rather than "raw". Starlette writes non-ASCII names the RFC 5987 way.
    reply = FileResponse(str(target), media_type=guessed or 'application/octet-stream',
                         filename=target.name, content_disposition_type='inline')
    reply.headers['X-Content-Type-Options'] = 'nosniff'
    return sandbox_if_scriptable(reply, guessed)


# What else an .html preview may pull in besides the presentation files of a share link.
_PREVIEW_EXTRA_TYPES = ('.vtt', '.m4v', '.mov', '.ogv', '.aac', '.flac', '.jfif')


def _project_folder(page: Path) -> Path:
    """The folder an .html file outside the brain belongs to: its git checkout, else its own."""
    for folder in page.parents:
        if (folder / '.git').exists():
            return folder
    return page.parent


def preview_asset_allowed(brain: str, page_rel: str, target: Path) -> bool:
    """May the dashboard hand the file `target` to the preview of the .html file `page_rel`?

    The preview runs the page's own script, and the page may come from a stranger or a model, so
    whatever is put into it can leave the machine. Only presentation files qualify (never notes,
    data or settings), no hidden path, and by place:
      - a page in inbox/, memory/ or a hidden folder gets nothing: its neighbours are other
        people's files;
      - a page elsewhere in the brain gets files of the same top-level folder and of attachments/
        (a page at the root: the whole brain), never those private zones;
      - a page outside the brain gets files of its own project.
    `target` is already resolved, so a symlink counts as the file it points at."""
    host = _host()
    try:
        page = host.safe_serve_path(brain, page_rel)
        home = Path(host.brain_root(brain)).resolve()
    except (ValueError, OSError):
        return False
    types = share_render.DUOI_TAI_NGUYEN + _PREVIEW_EXTRA_TYPES
    if not page.is_file() or page.suffix.lower() not in share_render.DUOI_HTML:
        return False
    if target.suffix.lower() not in types:
        return False
    if _within(home, page):
        if _in_private_zone(page, home) or not _within(home, target):
            return False
        if _in_private_zone(target, home):
            return False
        inside = page.relative_to(home).parts
        scope = home / inside[0] if len(inside) > 1 else home
        allowed = _within(scope, target) or _within(home / 'attachments', target)
        root = home
    else:
        root = _project_folder(page)
        allowed = _within(root, target) and not _within(home, target)
    return allowed and not any(part.startswith('.') for part in target.relative_to(root).parts)


def _preview_refusal(brain: str, page_rel: str) -> str:
    """Why a preview went without a file, and what the owner can do; shown above the preview."""
    host = _host()
    try:
        stranger = _in_private_zone(host.safe_serve_path(brain, page_rel),
                                    Path(host.brain_root(brain)).resolve())
    except (ValueError, OSError):
        stranger = False
    if stranger:
        return localefmt.chu(
            'Trang này nằm trong thư mục riêng (như inbox, chỗ file người khác gửi tới) nên Naota '
            'không đưa file nào của bạn vào đó. Trang do bạn làm thì chuyển sang thư mục khác.',
            'This page is in a private folder (such as inbox, where files from other people '
            'arrive), so Naota puts none of your files into it. If you made the page, move it to '
            'another folder.')
    return localefmt.chu(
        'Bản xem trước chỉ lấy ảnh, tiếng, kiểu chữ, CSS và JS nằm cùng thư mục lớn với trang, '
        'hoặc trong thư mục attachments. Chép file vào một trong hai chỗ đó rồi sửa đường dẫn.',
        'The preview only takes pictures, sound, fonts, CSS and JS from the same top folder as the '
        'page, or from the attachments folder. Copy the file to one of the two and fix the path.')


@router.get('/files/raw')
async def files_raw(brain: str = Query('brain'), path: str = Query(...), dl: int = Query(0),
                    page: str = Query(None), thumb: int = Query(0)):
    """Serve a file as-is for viewing in the browser (images in <img>, PDFs in a tab, a stable URL for anything else).
    Unlike /files/download it is inline unless `dl=1`. Same traversal guard (_safe_serve_path).
    `page` is the .html file whose preview wants this one: preview_asset_allowed then decides.
    `thumb=1` asks for the small copy of a heavy picture (image_thumb.py); the original goes out when
    there is none."""
    if page is not None:
        target = _resolved(_host().safe_serve_path, brain, path)
        if isinstance(target, JSONResponse):
            return target
        # A file that is not there is a plain 404: "refused" would send the owner after a rule.
        if target.is_file() and not preview_asset_allowed(brain, page, target):
            return _refuse(403, error=_preview_refusal(brain, page))
    elif thumb == 1 and not dl:
        target = _resolved(_host().safe_serve_path, brain, path)
        small = None
        if not isinstance(target, JSONResponse) and target.is_file():
            small = await image_thumb.small_copy(target)
        if small:
            return FileResponse(str(small), media_type='image/webp',
                                headers={'X-Content-Type-Options': 'nosniff'})
    return raw_file_response(brain, path, dl=bool(dl))


# ---- Opening a file with the owner's own app ----
_OPEN_REFUSALS = {
    'not_absolute': ('Đây không phải đường dẫn đầy đủ tới một file trên máy.',
                     'This is not a full path to a file on this computer.'),
    'outside': ('Chỉ mở được file trong thư mục người dùng của máy này.',
                "Only files inside this computer's home folder can be opened."),
    'missing': ('Không tìm thấy file. Có thể nó đã bị đổi tên, chuyển chỗ hoặc xoá.',
                'File not found. It may have been renamed, moved or deleted.'),
}


def _browser_on_this_machine(request: Request) -> bool:
    """True only when the browser runs on the computer serving Naota: no tunnel, no proxy, and not
    inside Docker."""
    if os.path.exists('/.dockerenv'):
        return False
    return _host().direct_local_request(request)


@router.get('/files/open-local')
async def files_open_local_available(request: Request):
    """Can a click on a file outside the brain open it for this browser? The chat asks once per page and only turns
    such paths into links on yes; on a VPS, behind a tunnel or in Docker they stay plain text."""
    return {'available': _browser_on_this_machine(request) and local_open.can_launch()}


@router.post('/files/open-local')
async def files_open_local(request: Request, path: str = Form(...), brain: str = Form('brain')):
    """Open a file outside the brain (a full path written in chat) with the owner's own app, like a double click.

    Nothing travels over HTTP; the OS is asked to open it. That only makes sense for a browser on this machine,
    otherwise the file would pop up on a screen nobody watches. What may be opened or only revealed is decided in
    local_open.py."""
    if not _browser_on_this_machine(request):
        return _refuse(403, error=localefmt.chu(
            'Link này chỉ mở được khi bạn dùng Naota ngay trên máy đang chạy nó.',
            'This link only opens when you use Naota on the computer that runs it.'))
    roots = [Path.home()]
    with contextlib.suppress(Exception):
        roots.append(Path(_host().brain_root(brain)))
    try:
        target = local_open.resolve_target(path, roots)
    except local_open.LocalOpenError as exc:
        vi_text, en_text = _OPEN_REFUSALS.get(exc.code) or _OPEN_REFUSALS['missing']
        status = 404 if exc.code == 'missing' else 400
        return _refuse(status, error=localefmt.chu(vi_text, en_text), code=exc.code)
    action = local_open.plan(target)
    try:
        local_open.launch(action, target)
    except Exception as exc:
        lead = localefmt.chu('Không mở được file: ', 'Could not open the file: ')
        return _refuse(500, error=lead + str(exc))
    return {'ok': True, 'action': action, 'path': str(target)}


# ---- "Forgot your current password?" on the Account page ----
# The script lookup itself stays in main.py: it is found next to main's own file, and tests
# replace it there.


@router.get('/auth/reset-help')
async def auth_reset_help(request: Request):
    """What to show under "Forgot your current password?": `can_open` means a button that reveals the reset script on
    this computer; otherwise the page shows the steps for `kind` (docker, linux, or a desktop reached remotely)."""
    host = _host()
    kind = host.reset_kind()
    revealable = bool(host.reset_script(kind)) and _browser_on_this_machine(request)
    can_open = revealable and local_open.can_launch()
    return {'kind': kind, 'file': host.reset_scripts().get(kind, ''), 'can_open': can_open}


@router.post('/auth/reset-help/open')
async def auth_reset_help_open(request: Request):
    """Reveal (select) the reset script in Explorer or Finder. It is never run from here: running it stays a deliberate
    double click on the machine, so a signed-in browser left open cannot change the password without the current one."""
    host = _host()
    if not _browser_on_this_machine(request):
        return _refuse(403, error=localefmt.chu(
            'Chỉ mở được khi bạn dùng Naota ngay trên máy đang chạy nó.',
            'This only works when you use Naota on the computer that runs it.'))
    script = host.reset_script(host.reset_kind())
    if not script:
        return _refuse(404, error=localefmt.chu('Không tìm thấy file đặt lại mật khẩu trên máy này.',
                                                'The password reset file is not on this computer.'))
    try:
        local_open.launch('reveal', script)
    except Exception as exc:
        lead = localefmt.chu('Không mở được thư mục: ', 'Could not open the folder: ')
        return _refuse(500, error=lead + str(exc))
    return {'ok': True, 'file': script.name, 'folder': str(script.parent)}


# ---- Public share links ----
# A reader of a share link is not signed in, which makes these the only public way onto brain
# files. Three things keep that safe:
#   - tokens carry 144 random bits (share_store), far beyond guessing;
#   - nothing is written, and only the shared item plus the resources it needs can be read;
#   - every page is sent with isolation headers (share_render.CSP_*), so its content never
#     reaches the reader's sign-in cookie.

# Headers of the pages the server builds itself; they contain no script at all.
_BUILT_PAGE_HEADERS = {
    'Content-Security-Policy': share_render.CSP_TINH,
    'X-Content-Type-Options': 'nosniff',
    'Referrer-Policy': 'no-referrer',
}


def _share_footer(link) -> str:
    """The line under a shared page telling the reader what they are looking at."""
    if share_store.is_conversation(link):
        return localefmt.chu('Đoạn hội thoại được chia sẻ từ NAOTA', 'A conversation shared from NAOTA')
    shown = os.path.basename(str(link.get('path') or '')) or 'file'
    return share_render.esc(shown) + localefmt.chu(' · được chia sẻ từ NAOTA', ' · shared from NAOTA')


def _shared_file(link):
    """The file a link points at; None for a conversation or once the file is deleted or moved."""
    if share_store.is_conversation(link):
        return None
    try:
        target = _host().safe_serve_path(link.get('brain') or 'brain', link.get('path') or '')
    except ValueError:
        return None
    return target if target.is_file() else None


def asset_candidates(note_path: str, ref: str) -> list:
    """Where a picture `ref` written inside the note `note_path` may be, best guess first.

    Same order as `ungVienAnh` in dashboard/chat-render.js: next to the note (how Obsidian,
    VS Code and GitHub read a relative link), then from the brain root (what older notes
    expect), then attachments/<name>, where Naota saves the pictures it makes. Every guess must
    still pass both checks of _shared_asset, so more guesses open nothing new."""
    clean = (ref or '').replace('\\', '/').strip().lstrip('/')
    if clean.startswith('./'):
        clean = clean[2:]
    if not clean:
        return []
    note_dir = posixpath.dirname((note_path or '').replace('\\', '/'))
    guesses = [posixpath.normpath(posixpath.join(note_dir, clean))] if note_dir else []
    guesses.append(posixpath.normpath(clean))
    guesses.append('attachments/' + posixpath.basename(clean))
    # A guess that still starts with ".." after normpath climbs out of the root: dropped.
    return list(dict.fromkeys(guess for guess in guesses if not guess.startswith('..')))


_PRIVATE_TOP_FOLDERS = ('inbox', 'memory')


def _in_private_zone(target, brain_root) -> bool:
    """True inside inbox/ (customer and Telegram uploads), memory/ or any dot folder of the brain.

    Sharing a note from the brain root once made the whole brain "its folder", so one token
    served every picture and sound, inbox photos with numbered names included. Both the asset
    and the sibling lookups apply this."""
    try:
        parts = Path(target).resolve().relative_to(brain_root).parts
    except (ValueError, OSError):
        return False
    if not parts:
        return False
    hidden_folder = any(part.startswith('.') for part in parts[:-1])
    return parts[0].lower() in _PRIVATE_TOP_FOLDERS or hidden_folder


def _shown_by_note(note: Path, ref: str) -> bool:
    """Whether the note itself shows the picture `ref`. In inbox/ a note lies among the files
    other customers sent, so sharing it shares its own pictures and nothing beside them."""
    def plain(written: str) -> str:
        return unquote(written).replace('\\', '/').strip().lstrip('/').removeprefix('./')

    try:
        text = note.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return False
    return plain(ref or '') in {plain(target) for target in share_render.image_targets(text)}


def _asset_allowed(candidate: Path, home: Path, attachments: Path, brain_dir: Path,
                   shared_is_private: bool) -> bool:
    """Both checks for a resource of a shared file: a presentation type (share_render's
    DUOI_TAI_NGUYEN: pictures, css, js, fonts, sound, video, never documents) and a place, the
    shared file's own folder tree or the brain's attachments. Without the type check a note
    shared from the brain root would hand out every other note (test_share_link.py caught it)."""
    if not candidate.is_file() or candidate.suffix.lower() not in share_render.DUOI_TAI_NGUYEN:
        return False
    # A private zone stays closed unless the shared file lives in one itself.
    if not shared_is_private and _in_private_zone(candidate, brain_dir):
        return False
    if _within(home, candidate):
        return True
    return attachments.is_dir() and _within(attachments, candidate)


def _shared_asset(link, ref: str):
    """A resource a shared file needs (pictures of a note, css or js next to a page), or None."""
    shared = _shared_file(link)
    if shared is None:
        return None
    host = _host()
    brain = link.get('brain') or 'brain'
    brain_dir = Path(host.brain_root(brain)).resolve()
    private = _in_private_zone(shared, brain_dir)
    if private and shared.suffix.lower() in share_render.DUOI_HTML:
        return None   # see sibling_of_page
    if private and not _shown_by_note(shared, ref):
        return None
    for rel in asset_candidates(str(link.get('path') or ''), ref or ''):
        try:
            candidate = host.safe_serve_path(brain, rel)
        except ValueError:
            continue
        if _asset_allowed(candidate, shared.parent, brain_dir / 'attachments', brain_dir, private):
            return candidate
    return None


def _message_position(message) -> tuple:
    return float(message.get('ts') or 0), int(message.get('id') or 0)


def _messages_until_cutoff(link) -> list:
    """A shared conversation as it stood when it was shared (share_store keeps the cutoff).
    Older links carry no cutoff and show every message."""
    messages = _host().get_store().get_messages(str(link.get('session_id') or ''))
    cutoff = link.get('moc')
    if not isinstance(cutoff, (list, tuple)) or len(cutoff) != 2:
        return messages
    try:
        last = (float(cutoff[0]), int(cutoff[1]))
        return [message for message in messages if _message_position(message) <= last]
    except (TypeError, ValueError):
        return messages


def _conversation_page(link, addr: str = ''):
    """The public page of a shared conversation; `addr` is the slug or token the reader used."""
    session = _host().get_store().get_session(str(link.get('session_id') or ''))
    if not session:
        return _error_page('Hội thoại đã bị xoá.', 'The conversation was deleted.')
    shown = share_render.tin_cong_khai(_messages_until_cutoff(link))
    count_line = localefmt.chu(f'{len(shown)} tin nhắn', f'{len(shown)} messages')
    page = share_render.trang_hoi_thoai(
        share_display_name(link), shown, f"/s/{addr or link['token']}/asset", count_line,
        _share_footer(link), nhan_nguoi=localefmt.chu('Người hỏi', 'Question'), nhan_naota='Naota',
    )
    return HTMLResponse(page, headers=dict(_BUILT_PAGE_HEADERS))


def _conversation_image(link, ref: str):
    """A picture in a shared conversation. Only presentation files under the brain's attachments
    (where Naota keeps what it makes) qualify: no notes, nothing else of the brain."""
    host = _host()
    brain = str(link.get('brain') or 'brain')
    attachments = Path(host.brain_root(brain)).resolve() / 'attachments'
    clean = (ref or '').replace('\\', '/').strip().lstrip('/')
    for rel in (clean, 'attachments/' + clean.split('/')[-1]):
        try:
            candidate = host.safe_serve_path(brain, rel)
        except ValueError:
            continue
        presentable = candidate.is_file() and candidate.suffix.lower() in share_render.DUOI_TAI_NGUYEN
        if presentable and attachments.is_dir() and attachments in candidate.parents:
            return candidate
    return None


def _visitor_address(request: Request) -> str:
    """The reader's address, used only to build the visitor hash. A loopback or private peer means
    a tunnel or proxy sits in front, and its forwarding header names the real reader."""
    peer = request.client.host if request.client else ''
    try:
        peer_ip = ipaddress.ip_address(peer)
    except ValueError:
        return peer
    if not (peer_ip.is_loopback or peer_ip.is_private):
        return peer
    cloudflare = (request.headers.get('cf-connecting-ip') or '').strip()
    if cloudflare:
        return cloudflare
    forwarded = request.headers.get('x-forwarded-for', '')
    return forwarded.split(',')[-1].strip() if forwarded else peer


def _counts_as_view(request: Request, agent: str) -> bool:
    """A real reader: a GET that is no prefetch, no bot and not the signed-in owner."""
    if request.method != 'GET':
        return False
    purpose = (request.headers.get('sec-purpose') or request.headers.get('purpose') or '').lower()
    if 'prefetch' in purpose or share_stats.is_bot(agent):
        return False
    owner = config.gate_active() and config.valid_session(request.cookies.get('naota_session', ''))
    return not owner


def _count_view(request: Request, link) -> None:
    """Add one view to a share page's counter (share_stats decides what is unique)."""
    try:
        agent = request.headers.get('user-agent', '')
        if _counts_as_view(request, agent):
            visitor = share_stats.visitor_key(_visitor_address(request), agent)
            share_stats.record_view(link['token'], visitor)
    except Exception as exc:  # a broken counter must never break the page
        print(f'[share] view count: {type(exc).__name__}: {exc}', file=sys.stderr)


def _address_used(token: str, link) -> str:
    """The address the reader came by (custom slug or random token), reused for redirects and for
    asset links; anything else falls back to the token."""
    used = str(token or '').strip()
    known = used == link.get('token') or used.lower() == link.get('slug')
    return used if used and known else str(link.get('token') or '')


@router.post('/share/create')
async def share_create(body: dict = Body(...)):
    """Turn sharing on for a file; asking again for the same file returns the existing link."""
    brain = body.get('brain') or 'brain'
    rel = body.get('path') or ''
    # Without a name the link is called after the file's title, or the folder of an index.html,
    # or the file name; the owner can rename it later.
    label = str(body.get('nhan') or '').strip() or _automatic_name({'brain': brain, 'path': rel})
    try:
        link = share_store.create(brain, rel, label)
    except (ValueError, store_guard.StoreLocked) as exc:
        return _refuse(400, ok=False, error=str(exc))
    # Relative on purpose: the browser adds location.origin, the server would have to trust Host.
    return {'ok': True, 'token': link['token'], 'path': share_store.public_path(link)}


@router.post('/share/revoke')
async def share_revoke(body: dict = Body(...)):
    """Revoke a link: from now on it (and its custom address) answers 404 to everyone."""
    token = str(body.get('token') or '')
    removed = share_store.remove(token)
    if removed:
        share_stats.forget(token)
    return {'ok': removed}


@router.get('/share/of')
async def share_of(brain: str = Query('brain'), path: str = Query(...)):
    """Is this file shared? The Share button asks to know whether it shows on or off."""
    link = share_store.for_file(brain, path)
    if not link:
        return {'ok': True, 'share': None}
    return {'ok': True, 'share': {'token': link['token'], 'path': share_store.public_path(link)}}


def _automatic_name(link) -> str:
    """A name for a link nobody named: the conversation's title, or the file's title with
    share_render's fallback."""
    if share_store.is_conversation(link):
        session = _host().get_store().get_session(str(link.get('session_id') or '')) or {}
        title = str(session.get('title') or '').strip()[:120]
        return title or localefmt.chu('Hội thoại', 'Conversation')
    target = _shared_file(link)
    title = share_render.tieu_de_file(target) if target else ''
    return title or share_render.ten_du_phong(link.get('path') or '')


def share_display_name(link) -> str:
    """The name a link shows: the stored one, else (older links) the automatic one."""
    return str(link.get('nhan') or '').strip() or _automatic_name(link)


def _share_list_row(link, name: str) -> dict:
    token = link['token']
    return {
        'token': token,
        'brain': link.get('brain'),
        'path': link.get('path'),
        'tao_luc': link.get('tao_luc'),
        'loai': link.get('loai') or 'file',
        'session_id': link.get('session_id') or '',
        'ten': name,
        'slug': link.get('slug') or '',
        'url': share_store.public_path(link),
        'token_url': '/s/' + token,
        # views, unique visitors, the last view, the last 7 days and a 14-day chart
        'stats': share_stats.summary(token),
    }


@router.get('/share/list')
async def share_list(brain: str = Query('')):
    links = share_store.list_links(brain)
    # A link without a stored name reads the head of its file, possibly for hundreds of links:
    # that runs off the event loop, and the names are not saved (they follow the file).
    names = await asyncio.to_thread(lambda: [share_display_name(link) for link in links])
    return {'ok': True, 'items': [_share_list_row(link, name) for link, name in zip(links, names)]}


def _error_page(vi_text: str, en_text: str) -> HTMLResponse:
    return HTMLResponse(share_render.trang_loi(localefmt.chu(vi_text, en_text)), status_code=404)


def _link_gone() -> HTMLResponse:
    return _error_page('Link không tồn tại hoặc đã bị thu hồi.',
                       'This link does not exist or has been revoked.')


def _file_gone() -> HTMLResponse:
    return _error_page('File đã bị xoá hoặc đổi tên.', 'The file was deleted or renamed.')


def _not_found_json() -> JSONResponse:
    return _refuse(404, error='not found')


def _sandboxed_file(target: Path, media_type: str) -> FileResponse:
    """A shared file sent inline, inside the share sandbox."""
    reply = FileResponse(str(target), media_type=media_type)
    reply.headers['Content-Disposition'] = 'inline'
    reply.headers['X-Content-Type-Options'] = 'nosniff'
    reply.headers['Content-Security-Policy'] = share_render.CSP_HTML
    return reply


# The public /s/ pages are plain `def`, so FastAPI runs them in worker threads. Each one looks
# up the link and reads the file, and a stalled disk on the event loop would freeze the server
# for every reader at once.
@router.get('/s/{token}', name='share_xem')
def share_view(token: str, request: Request):
    """Public viewer page, no sign-in (see the block comment above). `token` may also be the link's custom address."""
    link = share_store.get(token)
    if not link:
        return _link_gone()
    addr = _address_used(token, link)
    if share_store.is_conversation(link):
        page = _conversation_page(link, addr)
        if page.status_code == 200:
            _count_view(request, link)
        return page
    target = _shared_file(link)
    if target is None:
        return _file_gone()
    suffix = target.suffix.lower()
    if suffix in share_render.DUOI_HTML:
        # A page lives at `/s/<token>/`. From `/s/abc` a relative fetch('data.json') would go to
        # `/s/data.json`; from `/s/abc/` it reaches `/s/abc/data.json`, which the sibling route
        # serves. Links already sent out use the short form, hence the redirect.
        return RedirectResponse(url=f'/s/{addr}/', status_code=307)
    if suffix in share_render.DUOI_XEM_THANG:
        _count_view(request, link)
        return _sandboxed_file(target, _guess_type(target, 'application/octet-stream'))
    try:
        text = target.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return _error_page('Không đọc được file.', 'Could not read the file.')
    footer = _share_footer(link)
    if suffix in share_render.DUOI_MD:
        page = share_render.trang_markdown(target.stem, text, f'/s/{addr}/asset', footer)
    else:
        page = share_render.trang_van_ban(target.name, text, footer)
    _count_view(request, link)
    return HTMLResponse(page, headers=dict(_BUILT_PAGE_HEADERS))


@router.get('/s/{token}/raw')
def share_raw(token: str, dl: int = Query(0)):
    """The original file, as a download or for an .html page to embed directly."""
    link = share_store.get(token)
    target = _shared_file(link) if link else None
    if target is None:
        return _not_found_json()
    if dl:
        return FileResponse(str(target), filename=target.name)
    return _sandboxed_file(target, _guess_type(target, 'text/plain'))


@router.get('/s/{token}/asset')
def share_asset(token: str, p: str = Query(...)):
    """Images and resources that go with a shared item; scope is narrow (see _share_asset)."""
    link = share_store.get(token)
    if not link:
        return _not_found_json()
    find = _conversation_image if share_store.is_conversation(link) else _shared_asset
    target = find(link, p)
    if target is None:
        return _not_found_json()
    return _sandboxed_file(target, _guess_type(target, 'application/octet-stream'))


def _sibling_path(page_rel: str, ref: str):
    """`ref`, as asked for by the page at `page_rel`, made brain-relative; None when it climbs
    out of the brain or into a hidden folder (.git, .claude)."""
    clean = (ref or '').replace('\\', '/').strip().lstrip('/')
    if not clean:
        return None
    page_dir = posixpath.dirname(page_rel.replace('\\', '/'))
    wanted = posixpath.normpath(posixpath.join(page_dir, clean) if page_dir else clean)
    if wanted.startswith(('..', '/')):
        return None
    if any(part.startswith('.') for part in wanted.split('/') if part):
        return None
    return wanted


def sibling_of_page(link, ref: str):
    """A file next to a shared .html page that the page fetches by relative path (data.json,
    style.css, page2.html, sub/table.csv...), or None to refuse.

    Only shared pages have siblings; a note gets its pictures through `/asset`. The file must
    sit in the page's own folder tree, outside private zones, and the page must still exist. A page
    that itself sits in a private zone has no siblings: an .html file a customer sent runs its own
    script, and the files beside it belong to other customers. Presentation files (DUOI_TAI_NGUYEN) always pass. Data files and
    further pages (DUOI_DU_LIEU) pass only when the page has a folder of its own: a page at the
    brain root would otherwise open every note through one token, the hole DUOI_TAI_NGUYEN was
    made to close. An app that reads data keeps it in its own folder (apps/app-name/)."""
    page = _shared_file(link)
    if page is None or page.suffix.lower() not in share_render.DUOI_HTML:
        return None
    wanted = _sibling_path(str(link.get('path') or ''), ref)
    if wanted is None:
        return None
    host = _host()
    brain = link.get('brain') or 'brain'
    try:
        target = host.safe_serve_path(brain, wanted)
    except ValueError:
        return None
    page_dir = page.parent
    if not target.is_file() or not _within(page_dir, target):
        return None
    brain_dir = Path(host.brain_root(brain)).resolve()
    if _in_private_zone(target, brain_dir) or _in_private_zone(page, brain_dir):
        return None
    suffix = target.suffix.lower()
    if suffix in share_render.DUOI_TAI_NGUYEN:
        return target
    if suffix in share_render.DUOI_DU_LIEU and page_dir != brain_dir:
        return target
    return None


@router.get('/s/{token}/', name='share_xem_html')
def share_view_html(token: str, request: Request):
    """A shared .html page, served at the trailing-slash address (share_xem explains why)."""
    link = share_store.get(token)
    if not link:
        return _link_gone()
    addr = _address_used(token, link)
    if share_store.is_conversation(link):
        return RedirectResponse(url='/s/' + addr, status_code=307)
    target = _shared_file(link)
    if target is None:
        return _file_gone()
    if target.suffix.lower() not in share_render.DUOI_HTML:
        return RedirectResponse(url='/s/' + addr, status_code=307)
    # The owner's own page, scripts and all: sent as written, but inside the sandbox.
    try:
        html = target.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return _error_page('Không đọc được file.', 'Could not read the file.')
    # The one thing added to the page: a storage stand-in. In the sandbox the page's origin is
    # "null", touching localStorage throws SecurityError and the script dies on a blank page.
    html = share_render.chen_polyfill_luu_tru(html)
    _count_view(request, link)
    headers = dict(_BUILT_PAGE_HEADERS)
    headers['Content-Security-Policy'] = share_render.CSP_HTML  # the page's own script may run
    headers['Cache-Control'] = 'no-cache'
    return HTMLResponse(html, headers=headers)


@router.get('/s/{token}/{p:path}')
def share_sibling(token: str, p: str):
    """A file beside a shared .html page, by the relative path the page asked for (scope: _share_sibling).

    `Access-Control-Allow-Origin: *` is required, not generous: the sandbox has no `allow-same-origin`, so the page's
    origin is "null" and each of its fetch() calls is cross-origin. Without the header the browser downloads the file
    but hides it from the script, and the app stays empty while the Network tab looks fine. Nothing extra leaks: anyone
    holding the link can request the same file by typing its URL."""
    link = share_store.get(token)
    target = sibling_of_page(link, p) if link else None
    if target is None:
        return _not_found_json()
    suffix = target.suffix.lower()
    media_type = share_render.KIEU_DU_LIEU.get(suffix) or _guess_type(target, 'application/octet-stream')
    reply = _sandboxed_file(target, media_type)
    reply.headers['Access-Control-Allow-Origin'] = '*'
    reply.headers['Cache-Control'] = 'no-cache'
    return reply


@router.get('/brains/{brain_name}/{path:path}')
async def brain_file_compat(brain_name: str, path: str, dl: int = Query(0)):
    """Keeps old ``/brains/<name>/<path>`` file links working.

    /files/raw is the real route, but links of this shape already sit in chat history or were copied elsewhere. The
    name must map to exactly one real subfolder of BRAINS_DIR (no symlink, no traversal); after that the /files/raw
    guard (_safe_serve_path) applies unchanged."""
    host = _host()
    cleaned = host.safe_brain_name(brain_name)
    if not cleaned or cleaned != str(brain_name or '').strip():
        return _refuse(400, error=localefmt.chu('Tên brain không hợp lệ', 'Invalid brain name'))
    brains = Path(host.brains_dir()).resolve()
    folder = (brains / cleaned).resolve()
    if folder.parent != brains or not folder.is_dir():
        return _refuse(404, error=localefmt.chu('Không tìm thấy brain', 'Brain not found'))
    return raw_file_response(str(folder), path, dl=bool(dl))


# ---- Light dataview and task ticking (after obsidian-dataview and obsidian-tasks) ----
# /files/mdindex lists the brain's notes with frontmatter, tags and tasks (dates and priority in
# obsidian-tasks marks), and the dashboard runs its queries on that list. /files/taskcheck flips
# one "- [ ]" / "- [x]" line where it stands: a tick is a save.
# The note parser itself stays in main.py (tests replace it there); its pieces live here.

TASK_LINE = re.compile(r'^(\s*)([-*+]|\d+[.)])\s+\[( |x|X)\]\s+(.*)$')
INLINE_TAG = re.compile(r'(?<![\w#])#([A-Za-zÀ-ỹ][\w\-/À-ỹ]*)')
_DATE_MARKS = {'📅': 'due', '⏳': 'scheduled', '🛫': 'start', '✅': 'done', '➕': 'created'}
_PRIORITY_MARKS = {'🔺': 0, '⏫': 1, '🔼': 2, '🔽': 4, '⏬': 5}  # later marks win
_DATED_MARK = re.compile(r'(📅|⏳|🛫|✅|➕)\s*(\d{4}-\d{2}-\d{2})')


def task_fields(text):
    """Split a task's text from its obsidian-tasks marks: `(clean text, fields)`.

    Fields are the dates (📅 due, ⏳ scheduled, 🛫 start, ✅ done, ➕ created) and the priority
    (🔺⏫🔼🔽⏬, 3 when there is no mark)."""
    fields = {'priority': 3}
    for mark, day in _DATED_MARK.findall(text):
        fields[_DATE_MARKS[mark]] = day
    rest = _DATED_MARK.sub('', text)
    for mark, level in _PRIORITY_MARKS.items():
        if mark in rest:
            fields['priority'] = level
            rest = rest.replace(mark, '')
    return ' '.join(rest.split()), fields


def json_safe_value(value):
    """A YAML frontmatter value JSON can carry: dates as ISO text, unknown types as text."""
    import datetime

    match value:
        case None | str() | int() | float() | bool():
            return value
        case datetime.date():  # datetime.datetime is a date too
            return value.isoformat()
        case dict():
            return {str(key): json_safe_value(item) for key, item in value.items()}
        case list() | tuple():
            return [json_safe_value(item) for item in value]
    return str(value)


def frontmatter_tags(meta) -> set:
    """The tags a frontmatter declares (`tags` or `tag`, a list or a comma/space separated text)."""
    declared = meta.get('tags') or meta.get('tag')
    match declared:
        case str():
            names = [piece for piece in re.split(r'[,\s]+', declared) if piece]
        case list():
            names = declared
        case _:
            return set()
    return {'#' + str(name).lstrip('#') for name in names}


# Incremental cache keyed on (mtime, size): between two calls usually one note or two changed, and
# only those are parsed again. A vault of thousands of notes pays for the full parse once; later
# calls cost a walk and a stat per note.
_INDEX_CACHE = {}  # str(brain root) -> {rel: {'mtime', 'size', 'entry'}}
_INDEX_SKIPPED_DIRS = frozenset({'.git', 'node_modules', '__pycache__', '.obsidian', '.trash',
                                 '.venv', '.pytest_cache', '.claude', '.agents'})
INDEX_CAP = 20000
_INDEX_NOTE_MAX_BYTES = 1_000_000


def _index_roots(broot: Path, prefixes):
    """Folders to walk: the brain root, or every existing prefix folder inside it; None when no
    prefix qualifies."""
    if not prefixes:
        return [broot]
    roots = []
    for prefix in prefixes:
        folder = (broot / prefix).resolve()
        if (folder == broot or broot in folder.parents) and folder.is_dir():
            roots.append(folder)
    return roots or None


def _note_stats(broot: Path, roots) -> dict:
    """{brain-relative path: (mtime, size)} of the notes under `roots`; nested prefixes meet once."""
    stats = {}
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [sub for sub in dirnames
                           if not sub.startswith('.') and sub not in _INDEX_SKIPPED_DIRS]
            for name in filenames:
                if len(stats) >= INDEX_CAP or not name.lower().endswith('.md'):
                    continue
                note = Path(dirpath) / name
                try:
                    info = note.stat()
                except OSError:
                    continue
                if info.st_size <= _INDEX_NOTE_MAX_BYTES:
                    stats[str(note.relative_to(broot)).replace('\\', '/')] = (info.st_mtime, info.st_size)
    return stats


def _index_etag(prefixes, stats: dict) -> str:
    entries = sorted(f'{rel}\x00{state!r}' for rel, state in stats.items())
    fingerprint = '|'.join(sorted(prefixes)) + '\n' + '\n'.join(entries)
    return '"' + hashlib.md5(fingerprint.encode('utf-8', 'ignore')).hexdigest() + '"'


def _index_entry(rel: str, mtime, text: str) -> dict:
    meta, tags, tasks = _host().scan_note(text)
    folder, _slash, name = rel.rpartition('/')
    return {'path': rel, 'name': name, 'folder': folder, 'mtime': mtime, 'fm': meta, 'tags': tags,
            'tasks': tasks}


def _cached_entry(cache: dict, broot: Path, rel: str, mtime, size):
    """The index entry of one note, parsed again only when its mtime or size moved; None when
    the note cannot be read (an older cached entry, if any, is kept)."""
    known = cache.get(rel)
    if known is not None and known['mtime'] == mtime and known['size'] == size:
        return known['entry']
    try:
        text = (broot / rel).read_text(encoding='utf-8', errors='ignore')
    except (OSError, ValueError):
        return None
    cache[rel] = {'mtime': mtime, 'size': size, 'entry': _index_entry(rel, mtime, text)}
    return cache[rel]['entry']


def index_brain_notes(broot: Path, prefixes):
    """`(entries, etag)` for one brain's notes. /files/mdindex and the startup warm-up share it,
    so the first visit to the dashboard does not wait for the whole vault to be parsed."""
    cache = _INDEX_CACHE.setdefault(str(broot), {})
    roots = _index_roots(broot, prefixes)
    if roots is None:
        return [], 'empty'
    stats = _note_stats(broot, roots)
    etag = _index_etag(prefixes, stats)
    entries = []
    for rel in sorted(stats):
        entry = _cached_entry(cache, broot, rel, *stats[rel])
        if entry is not None:
            entries.append(entry)
    if not prefixes:
        # Only a walk of the whole brain shows which notes were deleted.
        for gone in [rel for rel in cache if rel not in stats]:
            cache.pop(gone, None)
    return entries, etag


@router.get('/files/mdindex')
async def files_mdindex(brain: str = Query('brain'),
                        path: Optional[list[str]] = Query(None),
                        if_none_match: Optional[str] = Header(None)):
    """Index of the brain's .md notes for ```dataview blocks in the dashboard; the client filters and sorts it.

    `path` narrows the walk to brain-relative folder prefixes and may repeat (?path=A&path=B; dataview.js derives it
    from FROM). The `etag` is also sent as the ETag header; when the client's If-None-Match still matches, an empty
    304 replaces the whole JSON."""
    host = _host()
    brain_dir = Path(host.brain_root(brain)).resolve()
    ceiling = host.files_root(brain)
    if path is None:
        asked = []
    else:
        asked = [path] if isinstance(path, str) else list(path)
    prefixes = [item.strip().replace('\\', '/').strip('/') for item in asked if item and item.strip('/ ')]
    entries, etag = await run_in_threadpool(index_brain_notes, brain_dir, prefixes)
    if if_none_match and if_none_match == etag:
        return Response(status_code=304, headers={'ETag': etag})
    body = {'home': host.files_rel(ceiling, brain_dir), 'files': entries, 'etag': etag,
            'capped': len(entries) >= INDEX_CAP}
    return JSONResponse(body, headers={'ETag': etag})


def _warm_one_brain(folder: Path) -> None:
    try:
        index_brain_notes(folder.resolve(), [])
    except Exception as exc:
        print(f'[mdindex prewarm] {folder.name}: {exc}', file=sys.stderr)


def _warm_every_brain() -> None:
    try:
        brains = Path(_host().brains_dir())
        if not brains.is_dir():
            return
        for folder in sorted(brains.iterdir()):
            if folder.is_dir() and not folder.name.startswith('.'):
                _warm_one_brain(folder)
    except Exception as exc:
        print(f'[mdindex prewarm] {exc}', file=sys.stderr)


async def _prewarm_mdindex():
    """Startup hook: index every brain in a background thread, so startup itself does not wait
    and the first dashboard visit finds the index ready."""
    import threading

    threading.Thread(target=_warm_every_brain, daemon=True, name='mdindex-prewarm').start()


def _task_target(host, brain_dir: Path, path: str):
    """The file a new task goes into, or a refusal. No path means the default Task Inbox in the
    brain's Dashboard folder, the only place that file is ever created."""
    rel = (path or '').strip().replace('\\', '/').strip('/')
    if not rel:
        dashboard = host.resolve_subfolder(str(brain_dir), r'^(\d+\s*[-_.]\s*)?dashboard$',
                                           '00 - Dashboard')
        return Path(dashboard) / 'Task Inbox.md'
    target = (brain_dir / rel).resolve()
    if not host.path_within(brain_dir, target):
        return _refuse(400, error=str(host.outside_error()))
    if target.suffix.lower() not in ('.md', '.txt'):
        return _refuse(400, error=localefmt.chu('Chỉ thêm task vào file .md/.txt',
                                                'Tasks can only be added to .md/.txt files'))
    return target


def _new_task_line(text: str, due: str) -> str:
    line = '- [ ] ' + text
    day = (due or '').strip()
    if '📅' not in text and re.match(r'^\d{4}-\d{2}-\d{2}$', day):
        line += f' 📅 {day}'
    return line


def _with_task_appended(target: Path, new_line: str, seed: str) -> str:
    """The file's text with `new_line` at the end; a missing file starts from `seed`."""
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        return f'{seed}\n{new_line}\n'
    existing = target.read_text(encoding='utf-8')
    gap = '\n' if existing.strip() else ''
    return existing.rstrip('\n') + gap + new_line + '\n'


@router.post('/files/taskadd')
async def files_taskadd(brain: str = Form('brain'), text: str = Form(...),
                        due: str = Form(''), path: str = Form('')):
    """Append one "- [ ] ..." line to a file (the "+ Task" button on dataview/tasks blocks). Without `path` it goes to
    the default inbox "<Dashboard folder>/Task Inbox.md", the only place that file is ever created (new brains no
    longer ship it). A YYYY-MM-DD `due` adds an obsidian-tasks "📅 date"."""
    text = ' '.join((text or '').split())
    if not text:
        return _refuse(400, error=localefmt.chu('Nội dung việc trống', 'The task text is empty'))
    host = _host()
    brain_dir = Path(host.brain_root(brain)).resolve()
    target = _task_target(host, brain_dir, path)
    if isinstance(target, JSONResponse):
        return target
    new_line = _new_task_line(text, due)
    try:
        content = _with_task_appended(target, new_line, host.taskinbox_seed())
        host.atomic_write_text(target, content)
    except Exception as exc:
        return _refuse(500, error=str(exc))
    rel = str(target.relative_to(brain_dir)).replace('\\', '/')
    return {'ok': True, 'path': rel, 'line': content.count('\n'), 'raw': new_line}


def _task_index(lines: list, line: int, expected: str):
    """Which line to flip: line `line` (1-based) when it is a task equal to `expected` (or no
    `expected` was sent), else the one and only task line equal to `expected`, else None."""
    if 1 <= line <= len(lines):
        at_line = lines[line - 1]
        if TASK_LINE.match(at_line) and (not expected or at_line.strip() == expected):
            return line - 1
    if not expected:
        return None
    same = [index for index, text in enumerate(lines)
            if TASK_LINE.match(text) and text.strip() == expected]
    return same[0] if len(same) == 1 else None


def _flipped_task(line: str, done: bool) -> str:
    """The task line with its box set to `done`. A dated task (📅 ⏳ 🛫 🔁) gains "✅ day" when
    ticked and every task loses it when unticked, as the Tasks plugin does."""
    parts = TASK_LINE.match(line)
    ending = '\r' if line.endswith('\r') else ''
    body = parts.group(4).rstrip('\r')
    if not done:
        body = re.sub(r'\s*✅\s*\d{4}-\d{2}-\d{2}', '', body).rstrip()
    elif '✅' not in body and re.search(r'[📅⏳🛫🔁]', body):
        body = f'{body.rstrip()} ✅ {_host().today()}'
    box = '[x]' if done else '[ ]'
    return f'{parts.group(1)}{parts.group(2)} {box} {body}{ending}'


@router.post('/files/taskcheck')
async def files_taskcheck(brain: str = Form('brain'), path: str = Form(...),
                          line: int = Form(...), checked: int = Form(...),
                          expect: str = Form('')):
    """Tick or untick one task line ("[ ]" <-> "[x]") and save at once. The target must really be a task line matching
    `expect`; if the file changed, the line is looked up again by content and anything but a single match answers 409
    so the client reloads. obsidian-tasks style tasks (with 📅/⏳/🛫/🔁) gain "✅ YYYY-MM-DD" when ticked and lose it
    when unticked, like the Tasks plugin; plain checklist text is left as is."""
    host = _host()
    note = _resolved(host.safe_serve_path, brain, path)
    if isinstance(note, JSONResponse):
        return note
    if not note.is_file() or note.suffix.lower() not in ('.md', '.txt'):
        return _refuse(404, error=localefmt.chu('Không tìm thấy file task', 'Task file not found'))
    try:
        content = note.read_text(encoding='utf-8')
    except Exception:
        return _refuse(415, error=localefmt.chu('Không đọc được file', 'Could not read the file'))
    lines = content.split('\n')
    index = _task_index(lines, line, (expect or '').strip())
    if index is None:
        return _refuse(409, error=localefmt.chu('File đã thay đổi - tải lại rồi tick lại giúp nhé',
                                                'The file has changed - reload, then tick it again'))
    done = bool(int(checked))
    lines[index] = _flipped_task(lines[index], done)
    host.atomic_write_text(note, '\n'.join(lines))
    return {'ok': True, 'line': index + 1, 'raw': lines[index].rstrip('\r'), 'checked': done}


# ---- Workflows ----


def _latest_runs(brain: str) -> dict:
    """{slug: time of its last run} for one brain, read in one go; empty when it cannot be read."""
    try:
        import workflow_runs

        return workflow_runs.get_store().moc_moi_nhat_theo_slug(_host().brain_key(brain))
    except Exception:
        return {}


def workflows_index(brain: str) -> list:
    """All workflows of a brain, as GET /workflows and Telegram list them."""
    host = _host()
    rows = []
    for md in sorted(host.workflows_dir(brain).glob('*.md')):
        meta = host.read_md(md)[0]
        rows.append({
            'slug': md.stem,
            'name': meta.get('name', md.stem),
            'status': workflow_graph.workflow_status(meta),
            'description': meta.get('description', ''),
            'group': host.group_of(meta),
            'pinned': bool(meta.get('pinned')),
            'steps': meta.get('steps', []) or [],
        })
    # The Partners and Studio pages tell live workflows from idle ones by the last run.
    latest = _latest_runs(brain)
    for row in rows:
        row['last_run_at'] = float(latest.get(row['slug'], 0) or 0)
    return rows


def workflow_canary(brain):
    """A canary bound to one brain. Never share one: its graph loader would pull sub-workflows
    from whichever brain built it. It only holds references, so making one costs nothing."""
    host = _host()

    def load_graph(slug):
        return host.load_workflow_graph(brain, slug)

    return workflow_runtime.WorkflowCanary(host.context_runtime(), config.read_settings,
                                           graph_loader=load_graph)


def _compiled_or_none(host, md: Path):
    try:
        return workflow_graph.compile_workflow(host.read_md(md)[0], md.stem)
    except Exception:
        return None


def workflow_manifests(brain: str) -> list[dict]:
    """The orchestrator's view of the workflows: manifest and contract of each, without the node
    prompts. One broken definition is left out alone instead of failing them all."""
    host = _host()
    manifests = []
    for md in sorted(host.workflows_dir(brain).glob('*.md')):
        graph = _compiled_or_none(host, md)
        if graph is not None:
            manifests.append(workflow_graph.manifest_of(graph, relative_path=md.name))
    return manifests


@router.get('/workflows')
def list_workflows(brain: str = Query('brain')):
    return {'workflows': workflows_index(brain)}


def _bad_slug() -> JSONResponse:
    """The slug becomes part of a file name; unchecked, `../x` would name a file elsewhere."""
    return _refuse(400, ok=False, error=localefmt.chu('slug không hợp lệ', 'invalid slug'))


@router.post('/workflows')
async def save_workflow(name: str = Form(...), description: str = Form(''), steps: str = Form('[]'),
                        status: str = Form('active'), slug: str = Form(''), brain: str = Form('brain'),
                        group: str = Form(DEFAULT_GROUP)):
    host = _host()
    is_new = not (slug or '').strip()
    slug = slug or host.ascii_slug(name)
    if not skill_router.stays_in_folder(slug):
        return _bad_slug()
    try:
        step_list = json.loads(steps)
    except ValueError:
        step_list = None
    if not isinstance(step_list, list):
        # Saving these as "no steps" would empty a workflow the owner built.
        return _refuse(400, ok=False, error=localefmt.chu(
            'Các bước bị hỏng nên chưa lưu. Hãy tải lại trang.',
            'The steps are damaged, nothing was saved. Reload the page.'))
    md = host.workflows_dir(brain) / f'{slug}.md'
    exists = md.is_file()
    if is_new and exists:
        # Two workflows of one name share a file: the new one would silently replace the old one.
        return _refuse(409, ok=False, code='slug_taken', error=localefmt.chu(
            f'Đã có quy trình mang tên tệp {slug}. Đổi tên quy trình mới, hoặc sửa quy trình đang có.',
            f'A workflow with file name {slug} already exists. Rename the new one, or edit the existing one.'))
    if exists and brain_paths.header_unreadable(md):
        return brain_paths.header_refusal()
    # Keys this form does not know (`pinned`...) survive the save, as they do for agents.
    old_meta, old_body = host.read_md(md) if exists else ({}, '')
    meta = dict(old_meta or {})
    # The form does not show the body either: notes and the learning history below the description.
    body = (old_body or '').strip()
    shown = str(meta.get('description') or '').strip()
    if body == shown or (shown and body.startswith(shown + '\n')):
        body = description + body[len(shown):]
    meta.update(type='workflow', name=name, slug=slug, status=status,
                group=(group or '').strip() or DEFAULT_GROUP, description=description,
                steps=step_list, updated=host.today())
    host.write_md(md, meta, body)
    return {'ok': True, 'slug': slug}


@router.post('/workflows/toggle')
async def toggle_workflow(slug: str = Form(...), brain: str = Form('brain')):
    host = _host()
    if not skill_router.stays_in_folder(slug):
        return _bad_slug()
    md = host.workflows_dir(brain) / f'{slug}.md'
    if not md.exists():
        return {'ok': False, 'error': 'not found'}
    if brain_paths.header_unreadable(md):
        return brain_paths.header_refusal()
    meta, body = host.read_md(md)
    # workflow_status normalises first, since a hand-written `status: off` is read as False.
    meta['status'] = 'off' if workflow_graph.workflow_status(meta) == 'active' else 'active'
    host.write_md(md, meta, body)
    return {'ok': True, 'status': meta['status']}


# ---- Editing a few frontmatter keys of an agent or workflow (pin, group, tags) ----
# POST /agents and POST /workflows rewrite the whole file from the whole definition, so pinning
# through them means sending the full prompt again; an old client, a missing field or a dropped
# connection could then save a cut-down agent. /capability/meta changes only the keys it gets.


def _capability_missing(kind, slug) -> JSONResponse:
    message = localefmt.chu(f"không thấy {kind} '{slug}'", f"{kind} '{slug}' not found")
    return _refuse(404, ok=False, error=message)


def _sent_text(value):
    """A form value only counts as sent when it is text. Called straight from Python (tests,
    Telegram), unsent parameters still hold their Form objects, and those are truthy."""
    return value if isinstance(value, str) else None


@dataclasses.dataclass(frozen=True)
class _TagChange:
    replace: Optional[list]
    add: Optional[list]
    remove: Optional[list]

    @property
    def requested(self) -> bool:
        return self.replace is not None or self.add is not None or self.remove is not None


def _parse_tag_change(tags, add_tags, remove_tags, is_agent: bool, group) -> _TagChange:
    """The tag edit asked for; raises agent_tags.TagError for a malformed or misplaced one."""
    change = _TagChange(agent_tags.parse_list(tags), agent_tags.parse_list(add_tags),
                        agent_tags.parse_list(remove_tags))
    if change.requested and not is_agent:
        raise agent_tags.TagError('tags_not_for_kind')
    if change.requested and group is not None:
        raise agent_tags.TagError('group_and_tags')
    return change


def _edit_meta(meta, *, pinned, group, is_agent: bool, change: _TagChange) -> None:
    if pinned is not None:
        if str(pinned).strip().lower() in _YES:
            meta['pinned'] = True
        else:
            meta.pop('pinned', None)  # unpinned means no key at all, not `pinned: false`
    if is_agent:
        # Read under the write lock, so two tabs changing different tags both keep theirs. Every
        # agent edit, a pin included, writes the current form: an old `group`-only file is
        # converted once.
        current = agent_tags.tags_of(meta)
        if change.requested:
            current = agent_tags.apply_ops(current, replace=change.replace, add=change.add,
                                           remove=change.remove)
        elif group is not None:
            current = agent_tags.from_old_group(current, group)
        agent_tags.write_tags(meta, current)
    elif group is not None:
        meta['group'] = (group or '').strip() or DEFAULT_GROUP
    meta['updated'] = _host().today()


@router.post('/capability/meta')
async def capability_meta(kind: str = Form(...), slug: str = Form(...),
                          brain: str = Form('brain'),
                          pinned: str = Form(None), group: str = Form(None),
                          tags: str = Form(None), add_tags: str = Form(None),
                          remove_tags: str = Form(None)):
    """Pin or unpin and regroup an agent or workflow; add or remove an agent's tags.

    `pinned`: "1"/"true" pins, "0"/"false" unpins, absent leaves it. `group` (workflow): the new group, empty = the
    default group, absent leaves it. Agents: `add_tags`/`remove_tags` (JSON lists) edit the current set, `tags`
    replaces it (`[]` clears). An old client's `group` follows the compatibility rule (409 for an agent with several
    tags, never collapsing many into one)."""
    host = _host()
    kind_name = (kind or '').strip()
    is_agent = kind_name == 'agent'
    if is_agent and naota_core.is_core_slug(slug):
        return host.core_refusal()
    folder_of = host.meta_folders.get(kind_name)
    if not folder_of:
        return _refuse(400, ok=False, error=localefmt.chu('kind phải là agent hoặc workflow',
                                                          'kind must be agent or workflow'))
    md = folder_of(brain) / f'{slug}.md'
    if not skill_router.stays_in_folder(slug) or not md.is_file():
        return _capability_missing(kind, slug)
    pinned, group = _sent_text(pinned), _sent_text(group)
    try:
        change = _parse_tag_change(_sent_text(tags), _sent_text(add_tags), _sent_text(remove_tags),
                                   is_agent, group)
    except agent_tags.TagError as exc:
        return host.tag_refusal(str(exc))
    edit = functools.partial(_edit_meta, pinned=pinned, group=group, is_agent=is_agent,
                             change=change)
    try:
        if is_agent:
            # The read, the edit, the write and the wait for the lock all happen in a worker, so a
            # slow disk never holds the loop; a file deleted meanwhile is not written back.
            meta = await asyncio.to_thread(host.edit_agent_meta, md, edit)
        else:
            # Like every other workflow route, on the loop: no worker can slip in between.
            meta = host.edit_file_meta(md, edit)
    except host.agent_gone:
        return _capability_missing(kind, slug)
    except agent_tags.TagError as exc:
        code = str(exc)
        return host.tag_refusal(code, 409 if code == 'stale_client' else 400)
    except ValueError as exc:
        broken = localefmt.chu(
            'Phần đầu file (frontmatter) đang hỏng, chưa ghi gì. Sửa file trước rồi thử lại.',
            'The file header (frontmatter) is broken; nothing was saved. Fix the file and try again.',
        )
        return _refuse(422, ok=False, code=str(exc), error=broken)
    reply = {'ok': True, 'slug': slug, 'pinned': bool(meta.get('pinned'))}
    if is_agent:
        reply.update(host.agent_tag_fields(meta))
    else:
        reply['group'] = host.group_of(meta)
    return reply


def _retag_one(host, md: Path, change) -> bool:
    """Run `change` on one agent's tags under its write lock; True when they changed. An agent
    whose tags stay the same is not written at all."""
    outcome = {'changed': False}

    def edit(meta):
        new_tags, did_change = change(agent_tags.tags_of(meta))
        if did_change:
            agent_tags.write_tags(meta, new_tags)
            meta['updated'] = host.today()
        outcome['changed'] = did_change

    host.edit_agent_meta(md, edit, chi_ghi_khi=lambda: outcome['changed'])
    return outcome['changed']


def _retag_all_agents(brain: str, change) -> dict:
    """Apply `change(tags) -> (new tags, changed)` to every agent of the brain, one file at a time.
    A failing agent is listed under `failed` and the others go on; `ok` means none failed."""
    host = _host()
    changed, failed = [], []
    for md in sorted(host.agents_dir(brain).glob('*.md')):
        try:
            did_change = _retag_one(host, md, change)
        except host.agent_gone:
            continue  # deleted after the listing: nothing to do, and it must not come back
        except Exception as exc:
            failed.append({'slug': md.stem, 'error': f'{type(exc).__name__}: {exc}'[:200]})
            continue
        if did_change:
            changed.append(md.stem)
    return {'ok': not failed, 'changed': changed, 'failed': failed}


def _batch_reply(result: dict, vi_text: str, en_text: str) -> JSONResponse:
    if not result['ok']:
        result['error'] = localefmt.chu(vi_text, en_text)
    return JSONResponse(result, status_code=200 if result['ok'] else 500)


def _rename_tag_everywhere(brain: str, source: str, target: str) -> dict:
    host = _host()
    spellings = {}
    for agent in host.agents_index(brain, kem_prompt=False):
        for existing in agent['tags']:
            spellings.setdefault(agent_tags.tag_key(existing), existing)
    target_key = agent_tags.tag_key(target)
    merged = target_key in spellings and target_key != agent_tags.tag_key(source)
    # Merging into a tag that exists keeps its spelling, so every agent agrees and the reply
    # names the tag as it is shown.
    final = spellings[target_key] if merged else target
    result = _retag_all_agents(brain, lambda current: agent_tags.rename(current, source, final))
    result.update(tag=final, tag_key=agent_tags.tag_key(final), merged=merged)
    return result


@router.post('/agents/tags/rename')
async def agent_tag_rename(brain: str = Form('brain'), from_tag: str = Form(...), to_tag: str = Form(...)):
    """Rename a tag on every agent of the brain that has it, keeping their other tags. An agent that already has the
    target tag gets one copy, not two. `merged` says the target already existed in the brain."""
    try:
        # The old tag is matched by key whatever its length, so long legacy tags can be renamed;
        # the new one has to be a valid name.
        source = agent_tags.clean_tag(from_tag)
        target = agent_tags.normalize_tag(to_tag)
        if not source or not target:
            raise agent_tags.TagError('bad_tags')
    except agent_tags.TagError as exc:
        return _host().tag_refusal(str(exc))
    # The listing, the reads and the writes (lock waits included) run in a worker.
    result = await asyncio.to_thread(_rename_tag_everywhere, brain, source, target)
    return _batch_reply(result, 'Đổi tên chưa xong: có agent không ghi được.',
                        'Rename incomplete: some agents could not be saved.')


@router.post('/agents/tags/delete')
async def agent_tag_delete(brain: str = Form('brain'), tag: str = Form(...)):
    """Remove a tag from every agent of the brain. Agents, chats, goals and teams are not deleted."""
    try:
        key = agent_tags.tag_key(tag)
        if not key:
            raise agent_tags.TagError('bad_tags')
    except agent_tags.TagError as exc:
        return _host().tag_refusal(str(exc))

    def without_tag(current):
        remaining = [item for item in current if agent_tags.tag_key(item) != key]
        return remaining, remaining != current

    result = await asyncio.to_thread(_retag_all_agents, brain, without_tag)
    return _batch_reply(result, 'Xoá tag chưa xong: có agent không ghi được.',
                        'Tag removal incomplete: some agents could not be saved.')


@router.post('/workflows/delete')
async def delete_workflow(slug: str = Form(...), brain: str = Form('brain')):
    if not skill_router.valid_file_slug(slug):
        return _bad_slug()
    md = _host().workflows_dir(brain) / f'{slug}.md'
    if md.exists():
        md.unlink()
    return {'ok': True}


# ---- Sharing capabilities: agents, skills and workflows as a .zip bundle ----
_EXPORT_KINDS = ('agent', 'skill', 'workflow')
_IMPORT_MAX_BYTES = 25 * 1024 * 1024


@router.get('/export')
async def export_capability(kind: str = Query(...), slug: str = Query(...),
                            brain: str = Query('brain'), deps: int = Query(1)):
    """Package an agent, skill or workflow (plus its dependencies when deps=1) as a downloadable .zip.

    `slug` may list several comma separated slugs (multi-select or select-all on the Studio page); they still come out
    as one bundle that imports in one go."""
    if kind not in _EXPORT_KINDS:
        return _refuse(400, error=localefmt.chu('kind phải là agent/skill/workflow',
                                                'kind must be agent/skill/workflow'))
    slugs = [part.strip() for part in str(slug or '').split(',') if part.strip()]
    if not 1 <= len(slugs) <= 200:
        return _refuse(400, error=localefmt.chu('slug rỗng hoặc quá nhiều (tối đa 200)',
                                                'slug is empty or there are too many (max 200)'))
    acceptable = skill_router.valid_slug if kind == 'skill' else skill_router.valid_file_slug
    bad = [item for item in slugs if not acceptable(item)]
    if bad:
        listed = ', '.join(bad[:5])
        return _refuse(400, error=localefmt.chu(f'slug không hợp lệ: {listed}', f'invalid slug: {listed}'))
    host = _host()
    payload, file_name = share_bundle.build_bundle(
        kind, slugs[0] if len(slugs) == 1 else slugs,
        agents_dir=host.agents_dir(brain), workflows_dir=host.workflows_dir(brain),
        skills_root=host.skills_dir(brain), include_deps=bool(deps),
        system_slugs=system_sync.system_skill_slugs(), app_version=host.app_version(),
    )
    if not payload:
        return _refuse(404, error=localefmt.chu(f"Không tìm thấy {kind} '{slug}' để xuất",
                                                f"{kind} '{slug}' not found for export"))
    headers = {'Content-Disposition': f'attachment; filename="{file_name}"'}
    return Response(content=payload, media_type='application/zip', headers=headers)


@router.post('/import')
async def import_capability(file: UploadFile = File(...), brain: str = Form('brain'),
                            overwrite: str = Form('0')):
    """Bring a .zip bundle (or one .md agent or workflow) into the brain. Slugs that already exist
    are skipped unless overwrite is ticked; share_bundle blocks zip-slip and oversized content."""
    data = await file.read()
    if not data:
        return _refuse(400, error=localefmt.chu('File rỗng', 'Empty file'))
    if len(data) > _IMPORT_MAX_BYTES:
        return _refuse(413, error=localefmt.chu('File quá lớn (>25MB)', 'File too large (>25MB)'))
    host = _host()
    brain_root = host.brain_root(brain)
    outcome = share_bundle.import_bundle(
        data, file.filename,
        agents_dir=host.agents_dir(brain), workflows_dir=host.workflows_dir(brain),
        skills_root=host.skills_dir(brain), overwrite=overwrite in ('1', 'true', 'True', 'on'),
    )
    # New skills reach native Claude through the .claude mirror; the index lists everything.
    refreshers = [host.rebuild_index]
    if any(str(entry).startswith('skill:') for entry in outcome.get('imported', [])):
        refreshers.insert(0, system_sync.mirror_skills)
    for refresh in refreshers:
        with contextlib.suppress(Exception):
            refresh(brain_root)
    return {'ok': not outcome.get('errors'), **outcome}


@router.get('/usage')
async def usage_stats():
    """Tokens and cost Naota measured itself, per provider (today and total), plus OpenRouter's real balance when a
    key is set; it is the only provider whose API exposes one."""
    report = usage_store.summary()
    report['daily'] = usage_store.daily(14)  # 14 days for the chart of the Usage page
    try:
        report['openrouter'] = await openrouter_credits(config.read_settings().get('model', {}) or {})
    except Exception:
        report['openrouter'] = None
    return report


_OPENROUTER_CREDITS_URL = 'https://openrouter.ai/api/v1/credits'


async def openrouter_credits(mcfg: dict):
    """The real OpenRouter balance, or None. /usage and /usage/tong-quan both show it: it is the
    one money figure there that does not come from a price table."""
    api_key = (mcfg or {}).get('openrouter_key')
    if not api_key:
        return None
    import httpx

    async with httpx.AsyncClient(timeout=8) as client:
        reply = await client.get(_OPENROUTER_CREDITS_URL, headers={'Authorization': f'Bearer {api_key}'})
    if reply.status_code != 200:
        return None
    data = (reply.json() or {}).get('data') or {}
    granted, spent = data.get('total_credits'), data.get('total_usage')
    if granted is None or spent is None:
        return None
    granted, spent = float(granted), float(spent)
    return {'total': round(granted, 4), 'used': round(spent, 4), 'remaining': round(granted - spent, 4)}


def register(app, deps: NotesShareDeps) -> None:
    """Mount the routes where main.py calls this, and add the dataview warm-up to startup."""
    _Wiring.deps = deps
    app.include_router(router)
    app.on_event('startup')(_prewarm_mdindex)
