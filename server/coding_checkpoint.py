"""AUTOMATIC restore points for Coding sessions, and a safe Undo.

Why this exists
---------------
In a Coding session the API engines have a real terminal and edit files piece by piece. A model
breaking something is routine, and the manual restore point (`coding_store.tao_diem_hoi`) does not
cover it: that is a git tag a PERSON creates by hand, it only exists in a folder that is already a
repo with a commit, and going back uses `git reset --hard`, which also wipes whatever the user
changed by hand after the tag.

This module takes a restore point AUTOMATICALLY, right before the first change-making action of
every chat turn, and restores selectively. It keeps its own private git database next to Naota's
state and points git at the user's folder only as a work tree, so a snapshot is a plain commit in
a store nobody else looks at:

- The store sits at `STATE_DIR/checkpoints/store` and every git call sets GIT_DIR, GIT_WORK_TREE
  and GIT_INDEX_FILE explicitly. The user's `.git`, index, stash and branches are never read or
  written, and a folder that is not a repo at all works the same way.
- A restore point is a parentless commit pinned by one ref of its own, so forgetting an old point
  means deleting that single ref.
- A "safe" Undo only puts back files the model touched. Files the user edited AFTER the model last
  worked are left alone and listed. The two are told apart by a ledger of content hashes for the
  files the model wrote through tools, plus the time the model was last active in the session (a
  file changed after that belongs to the person).

Nothing here may ever break a chat turn: every public function swallows errors and returns a
sentence that can be shown.
"""

import difflib, hashlib, json, os, shutil, subprocess, threading, time, uuid  # noqa: E401
from contextlib import suppress
from pathlib import Path

import winproc
from config import STATE_DIR

GOC = STATE_DIR / 'checkpoints'
KHO = GOC / 'store'
SO = GOC / 'so.json'

# Limits. Each one is read at call time (tests shrink some of them), and each has a reason:
# - GIU_MOC: twenty points is a long working session's worth of turns; Undo rarely goes further.
# - KHO_TOI_DA_MB: the store lives on the same disk as the user's work, so past 500 MB the oldest
#   points are dropped before a new one is written.
# - FILE_TOI_DA_MB: a single file above 10 MB is almost always data or a build artefact, so it is
#   left out of the snapshot and named in the result instead.
# - FILE_TOI_DA_SO: walking more than 50,000 files would stall the turn, so such a folder is refused.
# - GIT_TIMEOUT: no git call on the private store may hold a turn longer than 30 seconds.
GIU_MOC = 20
KHO_TOI_DA_MB = 500
FILE_TOI_DA_MB = 10
FILE_TOI_DA_SO = 50_000
GIT_TIMEOUT = 30

_MB = 1 << 20

# What never goes into a snapshot. Written once into the store's info/exclude, and the folder
# entries are also skipped while counting files.
_DEPENDENCY_DIRS = ('node_modules/', '.venv/', 'venv/')
_PYTHON_LEFTOVERS = (
    '__pycache__/', '*.pyc', '.mypy_cache/', '.pytest_cache/', '.ruff_cache/', '.tox/',
)
_BUILD_OUTPUT = ('.next/', '.nuxt/', '.cache/', 'dist/', 'build/', 'target/')
_OTHER_NOISE = ('.worktrees/', '.DS_Store')
_IGNORED = _DEPENDENCY_DIRS + _PYTHON_LEFTOVERS + _BUILD_OUTPUT + _OTHER_NOISE
_SKIPPED_DIRS = {'.git', *(entry.rstrip('/') for entry in _IGNORED if entry.endswith('/'))}
_NAOTA_NAME = 'Naota'
_NAOTA_EMAIL = 'naota@localhost'
_IDENTITY = {
    'GIT_AUTHOR_NAME': _NAOTA_NAME,
    'GIT_AUTHOR_EMAIL': _NAOTA_EMAIL,
    'GIT_COMMITTER_NAME': _NAOTA_NAME,
    'GIT_COMMITTER_EMAIL': _NAOTA_EMAIL,
    'GIT_TERMINAL_PROMPT': '0',
    'GIT_CONFIG_NOSYSTEM': '1',
    'LC_ALL': 'C',
}

_LOCK = threading.RLock()
# Turn counter per session, and the turn that already took a point for each (session, folder).
_TURNS: dict[str, int] = {}
_TAKEN: dict[tuple[str, str], int] = {}
# What the model wrote, by content hash: {sid: {path: sha256}}.
_WRITTEN: dict[str, dict[str, str]] = {}
# Last moment the model did something able to change files in the session (write, edit, command).
_LAST_ACTIVE: dict[str, float] = {}


class LoiMoc(Exception):
    """A restore point could not be made, found or applied; the text is shown to the user."""


def _git_binary() -> str:
    binary = shutil.which('git')
    if binary:
        return binary
    raise LoiMoc('máy không có git')


def _git_env(ws: str, index: Path) -> dict[str, str]:
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    environment.update(GIT_DIR=str(KHO), GIT_WORK_TREE=str(ws), GIT_INDEX_FILE=str(index))
    environment.update(_IDENTITY)
    return environment


def _run_quietly(argv, *, timeout, **options):
    return subprocess.run(
        argv, capture_output=True, timeout=timeout, creationflags=winproc.no_window(), **options
    )


def _git(args: list[str], ws: str, index: Path, inp: bytes | None = None, bytes_out: bool = False):
    """Run git on the shadow store with `ws` as its work tree; raises LoiMoc when git fails."""
    argv = [_git_binary(), '-c', 'core.autocrlf=false', '-c', 'core.quotepath=false', *args]
    finished = _run_quietly(
        argv, timeout=GIT_TIMEOUT, cwd=str(ws), env=_git_env(ws, index), input=inp
    )
    if finished.returncode:
        stderr_text = (finished.stderr or b'').decode('utf-8', 'replace').strip()[:300]
        raise LoiMoc(stderr_text or f'git {args[0]} lỗi')
    return finished.stdout if bytes_out else finished.stdout.decode('utf-8', 'replace')


def _workspace_key(ws: str) -> str:
    """A short, stable name for a working folder: the first 8 bytes of the SHA-256 of its
    resolved path, as hex. Index files and refs use it, so it must never change."""
    absolute = os.fspath(Path(ws).resolve())
    return hashlib.sha256(absolute.encode('utf-8')).digest()[:8].hex()


def _index(ws: str, scratch: bool = False) -> Path:
    """The git index used for `ws`; with `scratch`, a one-off file the caller deletes."""
    indexes = GOC / 'index'
    indexes.mkdir(parents=True, exist_ok=True)
    name = _workspace_key(ws)
    if scratch:
        name = f'{name}-{uuid.uuid4().hex[:6]}.tmp'
    return indexes / name


def _ensure_store() -> None:
    if not (KHO / 'HEAD').is_file():
        KHO.mkdir(parents=True, exist_ok=True)
        _run_quietly([_git_binary(), 'init', '--bare', '-q', str(KHO)], timeout=GIT_TIMEOUT)
        # git reads info/exclude of the store itself, so the user's own .gitignore stays untouched.
        info_dir = KHO / 'info'
        info_dir.mkdir(exist_ok=True)
        exclude_text = ''.join(f'{entry}\n' for entry in _IGNORED)
        (info_dir / 'exclude').write_text(exclude_text, encoding='utf-8')


def _load_ledger() -> dict:
    with suppress(Exception):
        return json.loads(SO.read_text(encoding='utf-8'))
    return {}


def _save_ledger(ledger: dict) -> None:
    GOC.mkdir(parents=True, exist_ok=True)
    partial = SO.with_suffix('.tmp')
    partial.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(partial, SO)


def _size_or_zero(path: str) -> int:
    with suppress(OSError):
        return os.path.getsize(path)
    return 0


def _store_mb() -> float:
    used = sum(
        _size_or_zero(os.path.join(folder, name))
        for folder, _subdirs, names in os.walk(KHO)
        for name in names
    )
    return used / _MB


def _quet(ws: str) -> tuple[bool, list[str], str]:
    """(whether it may be snapshotted, files too big to include, why not when it may not)."""
    root = Path(ws).resolve()
    too_broad = str(root) in ('/', str(Path.home().resolve())) or len(root.parts) <= 1
    if too_broad:
        return False, [], 'thư mục làm việc là gốc ổ đĩa hoặc thư mục home'
    big_files = []
    counted = 0
    byte_limit = FILE_TOI_DA_MB * _MB
    for folder, subdirs, names in os.walk(root):
        subdirs[:] = [sub for sub in subdirs if sub not in _SKIPPED_DIRS]
        for name in names:
            counted += 1
            if counted > FILE_TOI_DA_SO:
                return False, [], f'thư mục có hơn {FILE_TOI_DA_SO:,} file'
            path = os.path.join(folder, name)
            if _size_or_zero(path) > byte_limit:
                big_files.append(os.path.relpath(path, root).replace('\\', '/'))
    return True, big_files, ''


def _snapshot(ws: str, index: Path) -> str:
    """Store the present state of `ws` as a tree in the shadow store; returns the tree id."""
    allowed, big_files, reason = _quet(ws)
    if not allowed:
        raise LoiMoc(reason)
    _git(['add', '-A', '--ignore-errors', '--', '.'], ws, index)
    if big_files:
        with suppress(LoiMoc):
            _git(['rm', '-q', '--cached', '--ignore-unmatch', '--', *big_files], ws, index)
    return _git(['write-tree'], ws, index).strip()


def _drop_ref(ref: str, ws: str, index: Path) -> None:
    _git(['update-ref', '-d', ref], ws, index)


# ---------------------------------------------------------------- turns and activity


def luot_moi(sid: str) -> None:
    """A fresh chat turn began in the session, so the next change takes a new restore point."""
    if sid:
        with _LOCK:
            _TURNS[sid] = 1 + _TURNS.get(sid, 0)


def _file_digest(path) -> tuple[str, str] | None:
    try:
        content_hash = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        resolved = str(Path(path).resolve())
    except OSError:
        return None
    return resolved, content_hash


def ghi_nhan_hoat_dong(sid: str, path: Path | None = None) -> None:
    """The model just did something that may change files: note when, and hash the file if given."""
    if not sid:
        return
    with _LOCK:
        _LAST_ACTIVE[sid] = time.time()
        recorded = None if path is None else _file_digest(path)
        if recorded is not None:
            where, content_hash = recorded
            _WRITTEN.setdefault(sid, {})[where] = content_hash


def tao_neu_can(sid: str, ws: str, ly_do: str = '') -> str:
    """Make a restore point for `ws` unless this turn already made one.

    Gives back a warning sentence when it could not and "" when all went well. It never raises:
    a missing restore point is only a warning and must never stop what the model is doing.
    """
    if not (sid and ws):
        return ''
    with _LOCK:
        turn = _TURNS.get(sid, 0)
        slot = (sid, str(Path(ws).resolve()))
        already = _TAKEN.get(slot) == turn
        _TAKEN[slot] = turn
    if already:
        return ''
    try:
        tao(sid, ws, ly_do=ly_do, luot=turn)
    except Exception as problem:
        return (
            f'(Không tạo được mốc khôi phục trước thao tác này: {problem}. '
            'Hoàn tác sẽ không có mốc của lượt này.)'
        )
    return ''


def _trim(points: list[dict], ws: str, index: Path) -> list[dict]:
    """Keep only the newest GIU_MOC points of `ws` in the session; the older refs are deleted."""
    in_folder = [point for point in points if point.get('ws') == ws]
    excess = in_folder[:-GIU_MOC] if len(in_folder) > GIU_MOC else []
    for old_point in excess:
        with suppress(LoiMoc):
            _drop_ref(old_point['ref'], ws, index)
    return [point for point in points if point not in excess]


def _make_room() -> None:
    if _store_mb() <= KHO_TOI_DA_MB:
        return
    _prune(keep=5)
    if _store_mb() > KHO_TOI_DA_MB:
        raise LoiMoc(f'kho mốc đã quá {KHO_TOI_DA_MB} MB')


def tao(sid: str, ws: str, ly_do: str = '', luot: int = 0) -> dict:
    """Snapshot `ws` as a restore point of session `sid`. Raises LoiMoc when it cannot."""
    folder = str(Path(ws).resolve())
    with _LOCK:
        _ensure_store()
        _make_room()
        index = _index(folder)
        tree = _snapshot(folder, index)
        label = f'naota {sid} {ly_do}'[:200]
        commit = _git(['commit-tree', tree, '-m', label], folder, index).strip()
        stamp = f'{time.strftime("%Y%m%d-%H%M%S")}-{uuid.uuid4().hex[:6]}'
        ref = f'refs/naota/{_workspace_key(folder)}/{stamp}'
        _git(['update-ref', ref, commit], folder, index)
        point = dict(
            id=stamp,
            ws=folder,
            ref=ref,
            commit=commit,
            luc=time.time(),
            luot=luot,
            ly_do=str(ly_do or '')[:120],
        )
        ledger = _load_ledger()
        ledger[sid] = _trim([*(ledger.get(sid) or []), point], folder, index)
        _save_ledger(ledger)
        return point


def _keep_newest(points: list, keep: int) -> list:
    groups: dict[str, list] = {}
    for point in points:
        groups.setdefault(point.get('ws', ''), []).append(point)
    survivors = []
    for folder, group in groups.items():
        for old_point in group[:-keep]:
            with suppress(Exception):
                _drop_ref(old_point['ref'], folder, _index(folder))
        survivors.extend(group[-keep:])
    return sorted(survivors, key=lambda point: point.get('luc', 0))


def _prune(keep: int = 5) -> None:
    """Shrink every session to its newest `keep` points per folder, then let git free the space."""
    ledger = _load_ledger()
    for session in list(ledger):
        ledger[session] = _keep_newest(ledger[session], keep)
    _save_ledger(ledger)
    binary = shutil.which('git')
    if binary:
        _run_quietly([binary, '--git-dir', str(KHO), 'gc', '--prune=now', '-q'], timeout=120)


def danh_sach(sid: str) -> list[dict]:
    """The restore points of the session, newest first."""
    points = _load_ledger().get(str(sid)) or []
    return list(reversed(points))


def _find(sid: str, mid: str) -> dict:
    points = _load_ledger().get(str(sid)) or []
    found = next((point for point in points if point.get('id') == mid), None)
    if found is None:
        raise LoiMoc('không có mốc đó trong phiên này')
    return found


def _show(point: dict, rel: str) -> bytes:
    """The bytes `rel` had inside the restore point."""
    folder = point['ws']
    return _git(['show', f'{point["commit"]}:{rel}'], folder, _index(folder), bytes_out=True)


# ---------------------------------------------------------------- inspect and restore


def _parse_name_status(listing: str) -> list:
    changes = []
    for line in listing.splitlines():
        status, tab, name = line.partition('\t')
        if tab:
            # Read from the point to now: A was created after the point, D was deleted after it.
            changes.append({'trang_thai': status.strip()[:1], 'file': name})
    return changes


def thay_doi(sid: str, mid: str) -> dict:
    """Files that differ between the restore point and now: [{"trang_thai": A|M|D, "file": ...}]."""
    point = _find(sid, mid)
    folder = point['ws']
    if not Path(folder).is_dir():
        raise LoiMoc('thư mục làm việc của mốc này không còn trên đĩa')
    with _LOCK:
        scratch = _index(folder, scratch=True)
        try:
            now_tree = _snapshot(folder, scratch)
            listing = _git(
                ['diff-tree', '-r', '--no-renames', '--name-status', point['commit'], now_tree],
                folder,
                scratch,
            )
        finally:
            with suppress(OSError):
                scratch.unlink()
    return {'moc': point, 'file': _parse_name_status(listing), 'tree_nay': now_tree}


def _text_or_empty(read, tolerated) -> str:
    try:
        return read()
    except tolerated:
        return ''


def diff_file(sid: str, mid: str, rel: str, tran: int = 60_000) -> str:
    """Unified diff of one file from the restore point to now, cut off at `tran` characters."""
    point = _find(sid, mid)
    folder = Path(point['ws'])
    target = (folder / rel).resolve()
    if folder.resolve() not in target.parents:
        raise LoiMoc('đường dẫn nằm ngoài thư mục làm việc')
    old_text = _text_or_empty(lambda: _show(point, rel).decode('utf-8', 'replace'), LoiMoc)
    new_text = _text_or_empty(
        lambda: target.read_text(encoding='utf-8', errors='replace') if target.is_file() else '',
        OSError,
    )
    rendered = ''.join(
        difflib.unified_diff(
            old_text.splitlines(True),
            new_text.splitlines(True),
            fromfile=f'mốc/{rel}',
            tofile=f'hiện tại/{rel}',
            n=3,
        )
    )
    if len(rendered) > tran:
        return rendered[:tran] + f'\n… [diff dài {len(rendered):,} ký tự, đã cắt]'
    return rendered


def _model_owns(sid: str, path: Path) -> bool:
    """Whether the model touched this file last, so a safe Undo may restore it."""
    with _LOCK:
        model_hash = (_WRITTEN.get(sid) or {}).get(str(path.resolve()))
        active_at = _LAST_ACTIVE.get(sid, 0.0)
    if model_hash is not None and path.is_file():
        try:
            unchanged = hashlib.sha256(path.read_bytes()).hexdigest() == model_hash
        except OSError:
            return False
        if unchanged:
            return True
    if not path.exists():
        return True
    # Untouched since the model was last active (2 s of slack for coarse mtimes).
    try:
        modified = path.stat().st_mtime
    except OSError:
        return False
    return modified <= active_at + 2.0


def _put_back(point: dict, change: dict, target: Path) -> None:
    if change['trang_thai'] != 'A':
        content = _show(point, change['file'])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    elif target.is_file():
        target.unlink()


def khoi_phuc(sid: str, mid: str, an_toan: bool = True, chi_file: str = '') -> dict:
    """Return the working folder to restore point `mid`.

    an_toan=True: only files the model touched go back; files the user changed by hand later stay
    put. chi_file: restore exactly that file (always, since the user chose it deliberately). The
    present state is snapshotted first, so the Undo can itself be undone.
    """
    point = _find(sid, mid)
    folder = point['ws']
    diff = thay_doi(sid, mid)
    try:
        safety = tao(sid, folder, ly_do='trước khi hoàn tác')
    except LoiMoc:
        safety = None
    restored = []
    kept = []
    root = Path(folder).resolve()
    for change in diff['file']:
        rel = change['file']
        if chi_file and rel != chi_file:
            continue
        target = (root / rel).resolve()
        if root not in target.parents:
            continue
        if an_toan and not chi_file and not _model_owns(sid, target):
            kept.append(rel)
            continue
        try:
            _put_back(point, change, target)
        except (LoiMoc, OSError) as problem:
            kept.append(f'{rel} (lỗi: {problem})')
        else:
            restored.append(rel)
    with _LOCK:
        hashes = _WRITTEN.get(sid) or {}
        for rel in restored:
            hashes.pop(str((root / rel).resolve()), None)
    return {
        'ok': True,
        'da_tra': restored,
        'giu_nguyen': kept,
        'moc_truoc_khi_hoan_tac': (safety or {}).get('id', ''),
    }


def don_phien(sid: str) -> None:
    """The session was deleted, so all of its restore points go."""
    with _LOCK:
        ledger = _load_ledger()
        for point in ledger.pop(str(sid), []) or []:
            folder = point.get('ws') or str(GOC)
            with suppress(Exception):
                _drop_ref(point['ref'], folder, _index(folder))
        _save_ledger(ledger)
        for store in (_WRITTEN, _LAST_ACTIVE, _TURNS):
            store.pop(sid, None)
