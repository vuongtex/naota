"""Whole-brain export to a single .zip, and import of such a file as a brand new brain.

The point: an owner can carry a brain to another machine, or keep a copy, as one file. Each row of
the brain picker has an Export button (GET /brains/export) and the panel has an "Upload a brain"
button (POST /brains/import).

What travels is knowledge: notes, pictures, agents, skills, workflows, memory. What never travels
is anything unfit for a file that might be forwarded: the brain's git folder, raw chat and run
logs, learned files that hold customer chat text, and configs Naota writes with a hub token in
them. That list is the backup's own (git_brain._BACKUP_SKIP_SUBSTR), so backup and export can never
disagree about what is private, plus a handful of names that are secret anywhere (.env, private
keys, .mcp.json).

An uploaded file is foreign and is treated as such:
- every member name is checked (no absolute path, no "..", no symlink) and the private names are
  left out while unpacking;
- the disk has to fit it with KEEP_FREE left over, and unpacking halts once the sizes the zip
  declared prove false;
- it always becomes a NEW brain folder, unpacked into a work folder first and moved into place
  only once whole, never on top of an existing brain;
- whatever would run on its own arrives turned off: plugins (real Python), loops and pending
  reminders. The owner switches back on what they want, on this machine, knowing what it does.

Size: a brain can hold tens of thousands of files and gigabytes of text, so bytes are not capped.
Free disk protects the server instead: a job starts only if KEEP_FREE still remains after it. The
one-million file cap exists only to stop a zip of endless empty entries.

Shaped for Cloudflare Tunnel (the HTTPS route DEPLOY.md recommends), which cuts request bodies
beyond roughly 100MB and replies that have not started within roughly 100 seconds:
- an export is packed in the background (start it, poll progress) and downloaded once ready, so
  the download starts at once whatever the size;
- an upload arrives in CHUNK-sized pieces that the server appends; a failed piece is sent again
  from the offset the server reports."""

import contextlib, itertools, json, os, re, time
from pathlib import Path
from shutil import disk_usage, move, rmtree
from threading import Lock, Thread
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

import brain_label, fastyaml, git_brain, localefmt

MAX_FILES = 1000 * 1000  # exists only to refuse a zip of countless empty entries
KEEP_FREE = 1 << 30  # bytes the disk must still have free after an export or an import
CHUNK = 32 << 20  # one upload piece, well under the ~100MB Cloudflare accepts per request
MANIFEST = 'naota-brain.json'
IMPORT_PREFIX = '.naota-import-'
_ID_SHAPE = re.compile(r'^[0-9a-f]{32}$')  # export jobs and uploads carry a uuid4 hex, nothing else
_READ_SIZE = 1 << 20  # bytes per read when unpacking one member
_REPORT_STEP = 200  # exported files between two progress calls

_SECRET_NAMES = frozenset(
    (
        '.env',
        '.mcp.json',
        '.mcp_hub.json',
        '.naota-learn.lock',
        '.ds_store',
        '.credentials.json',
        'settings.local.json',
    )
)
_KEY_FILE_PREFIXES = ('id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519')
_SECRET_SUFFIXES = ('.tmp', '.pem', '.key', '.p12', '.pfx')
_SKIPPED_DIRS = frozenset(('.git', '.trash'))

# Import-only check (since 2026-11-10). These folders hold what an engine RUNS, not knowledge:
# hooks and permissions in .claude/settings*.json, MCP servers and commands in the folders of the
# other engines. Naota writes its own copies when it needs them, so a brain file made by someone
# else never supplies any. Skills inside them (.claude/skills, .agents/skills) and the rest of
# .claude are plain content and stay.
_ENGINE_DIRS = frozenset(
    ('.codex', '.grok', '.agents', '.gemini', '.antigravity', '.antigravitycli', '.naota')
)
_CLAUDE_EXEC = re.compile(r'^\.claude/(settings[^/]*\.json|hooks(/.*)?)$')


def _posix_rel(rel) -> str:
    return str(rel or '').replace('\\', '/').strip('/')


def import_kept_out(rel):
    """True for a path that an imported brain may not bring along, on top of `kept_out`."""
    # Windows and macOS ignore case and trailing dots or spaces, so the comparison does too.
    parts = [piece.rstrip('. ').casefold() for piece in _posix_rel(rel).split('/') if piece]
    for index, piece in enumerate(parts[:-1]):
        if piece in _ENGINE_DIRS and (index + 2 == len(parts) or parts[index + 1] != 'skills'):
            return True
    return bool(_CLAUDE_EXEC.match('/'.join(parts)))


class TooBig(Exception):
    """The brain or the zip has more than MAX_FILES files."""


class NoSpace(Exception):
    """KEEP_FREE would not stay free. Carries the bytes needed and the bytes available."""

    def __init__(self, need, free):
        self.need = need
        self.free = free
        super().__init__(f'need {need}, free {free}')


def free_bytes(path):
    where = Path(path)
    # The destination may not exist yet: measure the closest ancestor that does.
    while not where.exists() and where.parent != where:
        where = where.parent
    available = 0
    with contextlib.suppress(OSError):
        available = disk_usage(str(where)).free
    return available


def need_space(path, need):
    """NoSpace unless `need` bytes fit under `path` with KEEP_FREE still left afterwards."""
    have = free_bytes(path)
    if have < need + KEEP_FREE:
        raise NoSpace(KEEP_FREE + int(need), have)


def gb(n):
    return '%.1f GB' % (max(0, n) / 1024**3)


def no_space_text(e: NoSpace) -> str:
    want, left = gb(e.need), gb(e.free)
    return localefmt.chu(
        f'Máy chủ không đủ chỗ trống: cần khoảng {want}, còn {left}.',
        f'Not enough free disk on the server: about {want} needed, {left} free.',
    )


def too_many_text():
    limit = f'{MAX_FILES:,}'
    return localefmt.chu(f'Quá nhiều file (trần {limit}).', f'Too many files (limit {limit}).')


class BadFile(Exception):
    """Cannot be unpacked as a brain: not a zip, empty or damaged."""


def _failure_text(exc: BaseException, vi: str, en: str, bad_file_known: bool = False) -> str:
    """The owner-facing message for a job that stopped on `exc`."""
    if isinstance(exc, TooBig):
        return too_many_text()
    if isinstance(exc, NoSpace):
        return no_space_text(exc)
    if bad_file_known and isinstance(exc, BadFile):
        return bad_file_text()
    return localefmt.chu(f'{vi}: {exc}', f'{en}: {exc}')


def _is_private_name(file_name: str) -> bool:
    low = file_name.lower()
    return (
        low in _SECRET_NAMES or low.startswith(_KEY_FILE_PREFIXES) or low.endswith(_SECRET_SUFFIXES)
    )


def _in_agent_run_logs(folders: list) -> bool:
    # An agent's run logs live in memory/agents/<slug>/runs/, all four folders above the file.
    return any(
        first in ('memory', 'Memory') and second == 'agents' and fourth == 'runs'
        for first, second, fourth in zip(folders, folders[1:], folders[3:])
    )


def kept_out(rel):
    """True for a path, relative to the brain root, that a brain file never carries either way."""
    clean = _posix_rel(rel)
    parts = clean.split('/')
    wrapped = f'/{clean}/'
    original = git_brain.kept_copy_of(clean)
    return (
        not clean
        or (bool(original) and kept_out(original))
        or not _SKIPPED_DIRS.isdisjoint(parts)
        or any(marker in wrapped for marker in git_brain._BACKUP_SKIP_SUBSTR)
        or git_brain._learned_private(clean)
        or _is_private_name(parts[-1])
        or _in_agent_run_logs(parts[:-1])
    )


def _walk(root):
    """(path, rel) for each file an export takes. Symlinks are skipped so the walk never leaves
    the brain."""
    for current, dirs, files in os.walk(root, followlinks=False):
        here = Path(current)
        lead = here.relative_to(root).as_posix() + '/' if here != root else ''
        # Pruned in place: os.walk then never enters a link or a private folder.
        dirs[:] = [
            d for d in dirs if not (os.path.islink(os.path.join(current, d)) or kept_out(lead + d))
        ]
        for fname in files:
            full = here / fname
            if not (full.is_symlink() or kept_out(lead + fname)):
                yield full, lead + fname


def _size_of(path: Path) -> int | None:
    with contextlib.suppress(OSError):
        return path.stat().st_size
    return None


def _counted(root: Path):
    """(number, path, rel, size) for every exported file whose size can be read, numbered from 1.
    TooBig as soon as the number passes MAX_FILES."""
    number = 0
    for path, rel in _walk(root):
        size = _size_of(path)
        if size is None:
            continue
        number += 1
        if number > MAX_FILES:
            raise TooBig()
        yield number, path, rel, size


def scan(root):
    """(files, bytes) an export of this brain would hold. TooBig past MAX_FILES."""
    seen, size_sum = 0, 0
    for seen, _path, _rel, size in _counted(Path(root)):
        size_sum += size
    return seen, size_sum


def _add_file(archive: ZipFile, path: Path, name: str) -> bool:
    """Store one file; False when it vanished or cannot be read in the meantime."""
    try:
        archive.write(path, name)
    except (OSError, ValueError):
        return False
    return True


def export_zip(root, dst: str, app_version: str = '', progress=None) -> tuple:
    """Write the brain at `root` into the zip `dst`, everything under one top folder named like the
    brain's folder, next to a small manifest (label, folder, date) so an import keeps the name.
    Gives (files, bytes); `progress(files_done)` runs every few hundred files."""
    brain = Path(root)
    top = brain.name or 'brain'
    done, packed = 0, 0
    with ZipFile(dst, 'w', ZIP_DEFLATED, compresslevel=6) as out:
        about = dict(
            kind='naota-brain',
            label=brain_label.display(brain),
            folder=top,
            exported_at=time.strftime('%Y-%m-%dT%H:%M:%S'),
            app_version=app_version,
        )
        out.writestr(f'{top}/{MANIFEST}', json.dumps(about, ensure_ascii=False, indent=2))
        for done, path, rel, size in _counted(brain):
            packed += size
            stored = _add_file(out, path, f'{top}/{rel}')
            if stored and progress and done % _REPORT_STEP == 0:
                progress(done)
    if progress:
        progress(done)
    return done, packed


def safe_name(name):
    """A brain folder name, following the same rule as /brains/new."""
    stripped = (name or '').strip().strip('.')
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', '', stripped)[:60].strip()


def _clean_member(name) -> str | None:
    """The member name as a safe relative POSIX path, or None when it has to be skipped."""
    path = str(name or '').replace('\\', '/')
    if not path or path.startswith('/') or re.match(r'^[A-Za-z]:', path):
        return None
    parts = [part for part in path.split('/') if part not in ('', '.')]
    return '/'.join(parts) if parts and '..' not in parts else None


def _is_link(info) -> bool:
    mode = info.external_attr >> 16
    return mode & 0o170000 == 0o120000


def _unique_folder(brains_dir, base):
    stem = base or 'Brain'
    spot = brains_dir / stem
    for copy_no in itertools.count(2):
        if not spot.exists():
            return spot
        spot = brains_dir / f'{stem} ({copy_no})'


def _unique_label(brains_dir, label, root):
    wanted = brain_label.clean(label)
    if not wanted:
        return ''
    guess = wanted
    for copy_no in itertools.count(2):
        if not brain_label.taken_by(brains_dir, guess, except_root=root):
            return guess
        suffix = f' ({copy_no})'
        guess = wanted[: brain_label.MAX_LEN - len(suffix)].rstrip() + suffix


def _children(d, name):
    """Folders inside `d` called `name` in any case (macOS and Windows open `Plugins/` as `plugins/`)."""
    found = []
    with contextlib.suppress(OSError):
        found = [sub for sub in d.iterdir() if sub.is_dir() and sub.name.casefold() == name]
    return found


def _under_naota(root: Path, name: str) -> list:
    return [hit for naota in _children(root, 'naota') for hit in _children(naota, name)]


def _plugin_dirs(root):
    return _children(root, 'plugins') + _under_naota(root, 'plugins')


_MANIFEST_NAMES = ('plugin.yaml', 'plugin.yml')
_PLUGIN_CODE = ('plugin.py', '__init__.py')


def _plugin_manifests(d):
    folders = []
    with contextlib.suppress(OSError):
        folders = [sub for sub in d.iterdir() if sub.is_dir()]
    found = []
    for folder in folders:
        with contextlib.suppress(OSError):
            found += [
                f for f in folder.iterdir() if f.is_file() and f.name.casefold() in _MANIFEST_NAMES
            ]
    return found


def _set_aside(path: Path) -> None:
    path.rename(path.with_name(f'{path.name}.off'))


def _manifest_of(spec_file: Path):
    """The parsed plugin manifest ({} when empty), or None when it cannot be parsed."""
    with contextlib.suppress(Exception):
        return fastyaml.safe_load(spec_file.read_text(encoding='utf-8')) or {}
    return None


def _off_plugins(root):
    # Reading goes through fastyaml as everywhere else; PyYAML is only needed for writing.
    import yaml

    count = 0
    for folder in _plugin_dirs(root):
        for spec_file in _plugin_manifests(folder):
            spec = _manifest_of(spec_file)
            if not isinstance(spec, dict):
                # A manifest that cannot be read cannot be edited to off: park the code instead.
                for item in list(spec_file.parent.iterdir()):
                    if item.is_file() and item.name.casefold() in _PLUGIN_CODE:
                        _set_aside(item)
                count += 1
            elif spec.get('enabled'):
                spec['enabled'] = False
                text = yaml.safe_dump(spec, allow_unicode=True, sort_keys=False)
                spec_file.write_text(text, encoding='utf-8')
                count += 1
    return count


# Each `enabled:` line of a frontmatter, whatever the value, quoting or trailing comment.
_ENABLED_LINE = re.compile(r'^([ \t]*["\']?enabled["\']?[ \t]*:[ \t]*).*$', re.I | re.M)
# The very pattern the loop loader uses (self_improve._FM_RE).
_FM = re.compile(r'^---\s*\n(.*?)\n---\s*\n?(.*)$', re.S)


def _header_of(block: str):
    """The frontmatter block parsed by fastyaml, or None when it does not parse."""
    with contextlib.suppress(Exception):  # noqa: BLE001
        return fastyaml.safe_load(block)
    return None


def _loop_enabled(text):
    """True or False exactly as the loop loader reads it (`bool(frontmatter["enabled"])`), or None
    when the loader would see no loop in the text at all."""
    fm = _FM.match(text)
    meta = _header_of(fm.group(1)) if fm else None
    return bool(meta.get('enabled', False)) if isinstance(meta, dict) else None


def _forced_off(text) -> str | None:
    """The text with each `enabled:` line rewritten to false, or None when the loader would still
    not read the result as off."""
    fm = _FM.match(text)
    if fm:
        lo, hi = fm.span(1)
        body = _ENABLED_LINE.sub(lambda m: m.group(1) + 'false', fm.group(1))
        edited = text[:lo] + body + text[hi:]
        if _loop_enabled(edited) is False:
            return edited
    return None


def _switch_loop_off(path: Path) -> int:
    """1 when the loop file had to be changed (edited or set aside), else 0."""
    text = None
    with contextlib.suppress(OSError, UnicodeDecodeError):
        text = path.read_text(encoding='utf-8')
    if text is None:
        _set_aside(path)
        return 1
    if _loop_enabled(text) is not False:
        edited = _forced_off(text)
        if edited is not None:
            path.write_text(edited, encoding='utf-8')
            return 1
        if text.lstrip().startswith('---'):
            # Frontmatter no edit can switch off (flow style, broken YAML): keep the file, but
            # where the loader never looks.
            _set_aside(path)
            return 1
    return 0


def _off_loops(root):
    """Turn off every loop of an imported brain; gives how many needed turning off.

    Security fix of 2026-11-10: the old rule rewrote only a line reading exactly
    `enabled: true|yes|on`, while the loader takes `bool()` of whatever YAML returns. Hence
    `enabled: true # x`, `enabled: 1`, `enabled: "true"` and `"enabled": true` all came through an
    import still on, in whatever `mode` the file asked for. Now the frontmatter is parsed the way
    the loader parses it, every `enabled:` line is rewritten and the outcome is parsed once more.
    A file that still reads as on, or can no longer be judged, becomes `<name>.md.off`, which the
    loader never opens."""
    return sum(
        _switch_loop_off(path)
        for folder in _under_naota(root, 'loops')
        for path in sorted(folder.iterdir())
        if path.is_file() and path.suffix.casefold() == '.md'
    )


def _off_reminders(root):
    store = root / 'Naota' / 'reminders.json'
    data = None
    with contextlib.suppress(OSError, ValueError):
        data = json.loads(store.read_text(encoding='utf-8'))
    items = data.get('reminders') if isinstance(data, dict) else None
    if not isinstance(items, list):
        return 0
    pending = [item for item in items if isinstance(item, dict) and item.get('status') == 'pending']
    for item in pending:
        item['status'] = 'paused'
    if pending:
        tmp = store.with_name(f'{store.name}.import')
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, store)
    return len(pending)


def _usable_members(archive: ZipFile) -> list:
    """[(info, clean name)] of the file members worth unpacking. TooBig or BadFile otherwise."""
    entries = [info for info in archive.infolist() if not info.is_dir()]
    if len(entries) > MAX_FILES + 1:
        raise TooBig()
    kept = [
        (info, name)
        for info, name in ((info, _clean_member(info.filename)) for info in entries)
        if name and not _is_link(info)
    ]
    if not kept:
        raise BadFile('empty')
    return kept


def _shared_top(members: list) -> str:
    """'name/' when all members share one top folder (what Naota writes, and what zipping a folder
    by hand produces), else ''."""
    names = [name for _info, name in members]
    heads = {name.split('/', 1)[0] for name in names}
    if len(heads) == 1 and all('/' in name for name in names):
        return heads.pop() + '/'
    return ''


def _read_manifest(archive: ZipFile, members: list, top: str) -> dict:
    target = top + MANIFEST
    info = next((i for i, name in members if name == target), None)
    data = None
    if info is not None:
        with contextlib.suppress(Exception):
            data = json.loads(archive.read(info).decode('utf-8')) or {}
    return data if isinstance(data, dict) else {}


def _copy_member(archive, info, target: Path, copied: int, declared: int) -> int:
    """Stream one member into `target` and give the running byte count. The count may never exceed
    what the zip declared: more data than announced means the sizes lie, and unpacking stops before
    the disk fills up."""
    with archive.open(info) as src, open(target, 'wb') as dst:
        while block := src.read(_READ_SIZE):
            copied += len(block)
            if copied > declared:
                raise BadFile('sizes lie')
            dst.write(block)
    return copied


def _folder_name(manifest: dict, top: str, filename) -> str:
    for candidate in (
        manifest.get('folder') or '',
        top.rstrip('/'),
        Path(str(filename or '')).stem,
    ):
        name = safe_name(str(candidate))
        if name:
            return name
    return 'Brain'


def _may_import(inner: str) -> bool:
    """Whether a member path (below the shared top folder) is unpacked at all."""
    if not inner or inner == MANIFEST:
        return False
    return not kept_out(inner) and not import_kept_out(inner)


def _unpack_into(archive, members, top, staging: Path, declared: int) -> int:
    """Copy the members that may come in below `staging`; gives how many files were written."""
    root = staging.resolve()
    written = copied = 0
    for info, name in members:
        inner = name[len(top) :] if top else name
        if not _may_import(inner):
            continue
        target = (staging / inner).resolve()
        if root in target.parents:
            written += 1
            if written > MAX_FILES:
                raise TooBig()
            target.parent.mkdir(parents=True, exist_ok=True)
            copied = _copy_member(archive, info, target, copied, declared)
    if not written:
        raise BadFile('empty')
    return written


def _open_zip(fileobj) -> ZipFile:
    try:
        return ZipFile(fileobj)
    except (BadZipFile, OSError, ValueError):
        raise BadFile('not a zip')


def import_zip(fileobj, brains_dir, filename: str = '', label: str = '', work_dir=None) -> dict:
    """Unpack a brain file into a NEW folder of `brains_dir`. Gives {name, path, label, files,
    paused}. Raises BadFile or TooBig and then leaves nothing behind.

    The unpacking happens under `work_dir` first (the state folder, outside BRAINS_DIR, so a backup
    sync running at the same time never copies a half-unpacked brain); the folder then moves into
    place in a single step."""
    home = Path(brains_dir)
    scratch = Path(work_dir or home)
    with _open_zip(fileobj) as archive:
        members = _usable_members(archive)
        top = _shared_top(members)
        manifest = _read_manifest(archive, members, top)
        declared = sum(info.file_size for info, _name in members)
        need_space(home, declared)
        folder = _folder_name(manifest, top, filename)
        for d in (home, scratch):
            d.mkdir(parents=True, exist_ok=True)
        staging = scratch / (IMPORT_PREFIX + uuid4().hex[:12])
        staging.mkdir()
        try:
            files = _unpack_into(archive, members, top, staging, declared)
            paused = {
                'plugins': _off_plugins(staging),
                'loops': _off_loops(staging),
                'reminders': _off_reminders(staging),
            }
            final = _unique_folder(home, folder)
            # A rename on the same disk, a copy across disks.
            move(str(staging), str(final))
        except BaseException:
            rmtree(staging, ignore_errors=True)
            raise

    asked = (label or '').strip() or str(manifest.get('label') or '') or brain_label.display(final)
    shown = brain_label.write(final, _unique_label(home, asked, final) or final.name)
    return {
        'name': final.name,
        'path': str(final),
        'label': shown,
        'files': files,
        'paused': paused,
    }


# ---- background export: start, poll, download ----

_JOBS = {}
_LOCK = Lock()
# How long a finished file is kept for its download (retries included) before being swept.
_DONE_KEEP_S = 30 * 60


def _quiet_unlink(path):
    with contextlib.suppress(OSError):
        os.unlink(path)


def _sweep_exports(out_dir):
    moment = time.time()
    with _LOCK:
        expired = [
            key
            for key, job in _JOBS.items()
            if job['status'] in ('done', 'error')
            and moment - job.get('finished', moment) > _DONE_KEEP_S
        ]
        for key in expired:
            gone = _JOBS.pop(key, None)
            if gone.get('path'):
                _quiet_unlink(gone['path'])
        busy = {job.get('path') for job in _JOBS.values()}
    # Zips from jobs this process does not know (after a restart, say) go after the same delay.
    with contextlib.suppress(OSError):
        for stray in Path(out_dir).glob('*.zip'):
            if str(stray) not in busy and moment - stray.stat().st_mtime > _DONE_KEEP_S:
                stray.unlink()


def _run_export(job, root, app_version):
    def note(**fields):
        with _LOCK:
            job.update(fields)

    problem = None
    try:
        count, size = scan(root)
        note(total=count, status='pack')
        # Deflate never grows the data, so the raw byte total is a safe upper bound.
        need_space(Path(job['path']).parent, size)
        export_zip(root, job['path'], app_version, progress=lambda n: note(done=n))
        note(status='done', done=count, finished=time.time())
    except Exception as exc:  # noqa: BLE001
        problem = _failure_text(exc, 'Nén thất bại', 'Compression failed')
    if problem is not None:
        note(status='error', error=problem, finished=time.time())
    if job['status'] == 'error':
        _quiet_unlink(job['path'])


def _lookup(table: dict, key):
    """The entry for a well-formed id, else None. _LOCK must be held."""
    return table.get(key) if _ID_SHAPE.match(str(key or '')) else None


def _packing(root_key: str):
    """The export job already packing `root_key`, if one is. _LOCK must be held."""
    for job in _JOBS.values():
        if job['root'] == root_key and job['status'] in ('scan', 'pack'):
            return job
    return None


def export_start(root, out_dir, name: str, app_version: str = '') -> dict:
    """Pack `root` on a background thread, or attach to the run already packing it. Gives the job's
    public view."""
    brain = Path(root)
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    _sweep_exports(dest)
    with _LOCK:
        running = _packing(str(brain))
        if running is not None:
            return _view(running)
        key = uuid4().hex
        fresh = {
            'id': key,
            'root': str(brain),
            'name': name,
            'status': 'scan',
            'done': 0,
            'total': 0,
            'error': '',
            'path': str(dest / f'{key}.zip'),
            'started': time.time(),
        }
        _JOBS[key] = fresh
    Thread(
        target=_run_export, args=(fresh, brain, app_version), name='brain-export', daemon=True
    ).start()
    return _view(fresh)


_PUBLIC_FIELDS = ('id', 'status', 'done', 'total', 'error', 'name')


def _view(j):
    return {field: j[field] for field in _PUBLIC_FIELDS}


def export_status(jid) -> dict | None:
    with _LOCK:
        found = _lookup(_JOBS, jid)
        return _view(found) if found else None


def export_file(jid) -> tuple | None:
    """(path, download name) of a finished export, else None."""
    with _LOCK:
        found = _lookup(_JOBS, jid)
        if found and found['status'] == 'done' and os.path.isfile(found['path']):
            return found['path'], found['name']
        return None


# ---- chunked upload: start, send pieces, finish ----


class Offset(Exception):
    """A piece came for another position than the one the server reached. Carries that position."""

    def __init__(self, received):
        self.received = received
        super().__init__(f'{received}')


def _part(work, uid):
    if _ID_SHAPE.match(str(uid or '')) is None:
        raise BadFile('bad id')
    stem = f'{uid}'
    return work / (stem + '.part'), work / (stem + '.json')


def _upload_state(part: Path, meta: Path) -> tuple:
    """(metadata, bytes received) of an open upload; BadFile when no such upload exists."""
    try:
        info = json.loads(meta.read_text(encoding='utf-8'))
        return info, part.stat().st_size
    except (OSError, ValueError):
        raise BadFile('unknown upload')


def _drop_stale(item: Path, stamp: float, older_than_s) -> None:
    if stamp - item.stat().st_mtime > older_than_s:
        if item.is_dir() and item.name.startswith(IMPORT_PREFIX):
            rmtree(item, ignore_errors=True)
        elif item.suffix in ('.part', '.json'):
            item.unlink()


def sweep_uploads(work, older_than_s=86400):
    """Remove the pieces of abandoned uploads and import folders a crash left behind."""
    stamp = time.time()
    with contextlib.suppress(OSError):
        for item in Path(work).iterdir():
            with contextlib.suppress(OSError):
                _drop_stale(item, stamp, older_than_s)


def upload_start(work, size: int, filename: str = '') -> dict:
    """Open an upload of `size` bytes. The disk must fit the file and, later, roughly as much
    again once it is unpacked."""
    folder = Path(work)
    folder.mkdir(parents=True, exist_ok=True)
    sweep_uploads(folder)
    total = int(size or 0)
    if total <= 0:
        raise BadFile('empty')
    need_space(folder, 2 * total)
    new_id = uuid4().hex
    blob, info_file = _part(folder, new_id)
    blob.write_bytes(b'')
    info_file.write_text(
        json.dumps({'size': total, 'filename': str(filename or '')[:200], 'started': time.time()}),
        encoding='utf-8',
    )
    return {'id': new_id, 'chunk': CHUNK}


def upload_chunk(work, uid, offset, data):
    """Append one piece at `offset` and give the bytes received so far. Offset when `offset` is not
    where the file stands (the client resends from there); BadFile for an unknown upload or a
    piece that is too large."""
    blob, info_file = _part(Path(work), uid)
    info, at = _upload_state(blob, info_file)
    if at != int(offset):
        raise Offset(at)
    upto = at + len(data)
    if len(data) > CHUNK or upto > int(info.get('size') or 0):
        raise BadFile('piece too big')
    with open(blob, 'ab') as out:
        out.write(data)
    return upto


def bad_file_text():
    return localefmt.chu(
        'File này không phải bộ não Naota xuất ra (cần file .zip có ghi chú bên trong).',
        'This is not a brain file exported by Naota (a .zip with notes inside).',
    )


_IMPORTS = {}


def upload_finish(work, uid: str, brains_dir, label: str = '', after=None) -> dict:
    """Unpack a complete upload into a new brain on a background thread (a big brain takes longer
    than a proxy waits for an answer). `after(result)` runs on that thread once the brain is in
    place; poll with import_status(uid). Raises Offset while pieces are still missing, dropping
    nothing, so the client can carry on."""
    blob, info_file = _part(Path(work), uid)
    scratch = Path(work)
    info, at = _upload_state(blob, info_file)
    if at != int(info.get('size') or 0):
        raise Offset(at)
    with _LOCK:
        known = _IMPORTS.get(uid)
        if known is not None:
            return dict(known)
        entry = _IMPORTS[uid] = {'status': 'unpack', 'error': '', 'result': None}

    def unpack():
        result, problem = None, ''
        try:
            with open(blob, 'rb') as stream:
                result = import_zip(stream, brains_dir, info.get('filename') or '', label, scratch)
            # The brain already stands in place, so a failing follow-up is not fatal.
            if after is not None:
                with contextlib.suppress(Exception):
                    after(result)
        except Exception as exc:  # noqa: BLE001
            problem = _failure_text(exc, 'Không nhập được', 'Could not import', bad_file_known=True)
        finally:
            for leftover in (blob, info_file):
                _quiet_unlink(leftover)
        with _LOCK:
            entry.update(
                status='done' if not problem else 'error',
                error=problem,
                result=result,
                finished=time.time(),
            )
            # Answers nobody collected are dropped after the same delay as exports.
            for key, other in list(_IMPORTS.items()):
                if other.get('finished') and time.time() - other['finished'] > _DONE_KEEP_S:
                    del _IMPORTS[key]

    Thread(target=unpack, name='brain-import', daemon=True).start()
    return dict(entry)


def import_status(uid) -> dict | None:
    with _LOCK:
        found = _lookup(_IMPORTS, uid)
        return dict(found) if found else None
