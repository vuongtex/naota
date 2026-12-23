"""AUTOMATIC restore points for Coding sessions, and a safe Undo.

Why this exists
---------------
In a Coding session the API engines have a real terminal and edit files piece by piece. A model
breaking something is routine, and the manual restore point (`coding_store.tao_diem_hoi`) does not
cover it: that is a git tag a PERSON creates by hand, it only exists in a folder that is already a
repo with a commit, and going back uses `git reset --hard`, which also wipes whatever the user
changed by hand after the tag.

This module takes a restore point by itself right before the first change of every chat turn.

What it promises
----------------
- The user's own git is left alone. Points live in a private store under `STATE_DIR/checkpoints`,
  and a folder that is not a repo works the same way. Every point is one commit under one ref.
- A point also lists what existed but was NOT stored: files too big, ignored files, links, files
  another program had locked. So Undo can tell "was not there" from "was there, not stored".
- Undo removes a file only when the point proves it did not exist, and changes a file only while
  its present bytes sit in the safety point taken just before. No safety point, no Undo. Whatever
  fails these tests stays as it is and is named with the reason.
- A "safe" Undo also leaves alone the files the user edited AFTER the model last worked. They are
  told apart by the hashes of what the model wrote plus the time it was last active. That record
  is kept on disk beside the points; without it Undo says so and leaves changed files alone.

No public function breaks a chat turn: `tao_neu_can` answers with a warning, the others raise only
`LoiMoc`, whose text can be shown.
"""

import difflib, fnmatch, hashlib, json, os, shutil, stat  # noqa: E401
import subprocess, threading, time, unicodedata, uuid, zlib  # noqa: E401
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path

import winproc
from config import STATE_DIR
from localefmt import chu

GOC = STATE_DIR / 'checkpoints'
KHO = GOC / 'store'
SO = GOC / 'so-2.json'
# The list up to 1.174. It is read once and never written again: a machine put back on 1.174 must
# not see the points made here, because its Undo loses files over 10 MB and follows links.
SO_CU = GOC / 'so.json'

# Limits, all read at call time.
# - GIU_MOC: points per session and folder. One per changing turn, so about a long day of work.
# - KHO_TOI_DA_MB: 1 GB is what a small VPS (20 to 25 GB of disk) can spare; it holds fifty versions
#   of the biggest file below. Above it, old points go first.
# - FILE_TOI_DA_MB: the biggest file whose content is stored. A phone photo, a deck or a price list
#   fits; a video does not. Bigger files are never touched by Undo, only named.
# - FILE_TOI_DA_SO: a point costs about 0.1 s per 1,000 files, and the turn waits for it. Past six
#   seconds a turn that is too much, so a bigger folder gets no point and the model is told.
# - GIT_TIMEOUT: seconds for one git call. Only the first point of a big folder comes near it.
# - LEFT_OUT_CAP: above this many left-out paths, ignored files are recorded by folder.
# - KEPT_SHOWN: how many untouched files an Undo names one by one.
# - MAX_REFUSED: files git may refuse one by one before the trouble must be the disk or the store.
GIU_MOC = 30
KHO_TOI_DA_MB = 1000
FILE_TOI_DA_MB = 20
FILE_TOI_DA_SO = 60_000
GIT_TIMEOUT = 60
LEFT_OUT_CAP = 4000
KEPT_SHOWN = 40
MAX_REFUSED = 60

_MB = 1 << 20

# Folders a tool rebuilds by itself, folders too heavy to copy every turn, and stray files. None
# of them goes into a point; only the second kind is worth a word to the user when it vanishes.
_REBUILT_DIRS = {
    'node_modules', '.venv', 'venv', '__pycache__', '.mypy_cache', '.pytest_cache', '.ruff_cache',
    '.tox', '.next', '.nuxt', '.cache',
}
_SKIPPED_DIRS = _REBUILT_DIRS | {'dist', 'build', 'target', '.worktrees'}
_STRAY_FILES = ('*.pyc', '.DS_Store')

_LEFT_OUT_MARK = 'naota-left-out: '
_GIT_SETTINGS = {
    'GIT_AUTHOR_NAME': 'Naota',
    'GIT_AUTHOR_EMAIL': 'naota@localhost',
    'GIT_COMMITTER_NAME': 'Naota',
    'GIT_COMMITTER_EMAIL': 'naota@localhost',
    'GIT_TERMINAL_PROMPT': '0',
    'GIT_CONFIG_NOSYSTEM': '1',
    'LC_ALL': 'C',
}

# Three locks, so that a long snapshot or Undo of one folder holds up nobody else:
# - _LOCK guards the small things all sessions share (the counters below, the ledger, setting the
#   store up). It is never held while a folder is read or written.
# - one lock per working folder (_folder_lock) is held for a whole snapshot or Undo of that folder.
# - _STORE lets many folders use the store at once, and lets the cleanup have it alone.
_LOCK = threading.RLock()
_FOLDER_LOCKS: dict[str, threading.RLock] = {}


def _folder_lock(ws) -> threading.RLock:
    key = os.path.normcase(str(Path(ws).resolve()))
    with _LOCK:
        return _FOLDER_LOCKS.setdefault(key, threading.RLock())


class _Gate:
    """Many may be inside together, or one alone. git's cleanup deletes content that a snapshot
    still under way has stored but not yet named, so the cleanup must be alone."""

    def __init__(self):
        self._turn = threading.Condition()
        self._inside = 0

    @contextmanager
    def shared(self):
        with self._turn:
            self._inside += 1
        try:
            yield
        finally:
            with self._turn:
                self._inside -= 1
                self._turn.notify_all()

    @contextmanager
    def alone(self):
        """Never ask for this while inside `shared`: it would wait for itself."""
        with self._turn:
            while self._inside:
                self._turn.wait()
            yield


_STORE = _Gate()
# Turn counter per session, and the turn that already took a point for each (session, folder).
_TURNS: dict[str, int] = {}
_TAKEN: dict[tuple[str, str], int] = {}
# The record of the model's work, in memory and in a file per session (see _save_activity).
# Content of the files Naota last wrote in each session, by hash: {sid: {path: sha256}}.
_WRITTEN: dict[str, dict[str, str]] = {}
# Files that changed while a CLI engine worked without a tool call naming them: {sid: {path: sha256}}.
_NOT_OURS: dict[str, dict[str, str]] = {}
# Last moment the model did something able to change files in the session (write, edit, command).
_LAST_ACTIVE: dict[str, float] = {}


class LoiMoc(Exception):
    """A restore point could not be made, found or applied; the text is shown to the user."""


class _TooSlow(LoiMoc):
    """git ran into GIT_TIMEOUT. Trying again would only make the turn wait longer."""


# ---------------------------------------------------------------- the private git store


def _git_binary() -> str:
    binary = shutil.which('git')
    if binary:
        return binary
    raise LoiMoc(chu('máy không có git', 'git is not installed on this machine'))


def _run_quietly(argv, *, timeout, **options):
    return subprocess.run(
        argv, capture_output=True, timeout=timeout, creationflags=winproc.no_window(), **options
    )


def _git(args: list[str], ws: str, inp: bytes | None = None, accept=(0,)) -> bytes:
    """Run git on the store with `ws` as its work tree; LoiMoc when it fails for any reason."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    environment.update(_GIT_SETTINGS)
    environment.update(GIT_DIR=str(KHO), GIT_WORK_TREE=str(ws), GIT_INDEX_FILE=str(_index(ws)))
    argv = [_git_binary(), '-c', 'core.autocrlf=false', '-c', 'core.longpaths=true', *args]
    try:
        done = _run_quietly(argv, timeout=GIT_TIMEOUT, cwd=str(ws), env=environment, input=inp)
    except subprocess.TimeoutExpired:
        raise _TooSlow(
            chu('git chạy quá {n} giây', 'git took longer than {n} seconds', n=GIT_TIMEOUT)
        ) from None
    except OSError as problem:
        raise LoiMoc(chu(f'không chạy được git: {problem}', f'could not run git: {problem}')) from None
    if done.returncode not in accept:
        said = (done.stderr or b'').decode('utf-8', 'replace').strip()[:300]
        raise LoiMoc(said or chu(f'git {args[0]} lỗi', f'git {args[0]} failed'))
    return done.stdout


def _workspace_key(ws: str) -> str:
    """Short stable name of a working folder. Refs of saved points contain it: never change it."""
    return hashlib.sha256(str(Path(ws).resolve()).encode('utf-8')).hexdigest()[:16]


def _index(ws: str) -> Path:
    """git's list of files for `ws`, kept between points so unchanged files are not read again."""
    return GOC / 'index' / f'{_workspace_key(ws)}.raw'


def _ensure_store() -> None:
    with _LOCK:
        _set_store_up()


def _set_store_up() -> None:
    if not (KHO / 'HEAD').is_file():
        KHO.mkdir(parents=True, exist_ok=True)
        made = _run_quietly([_git_binary(), 'init', '--bare', '-q', str(KHO)], timeout=GIT_TIMEOUT)
        if made.returncode:
            raise LoiMoc(chu('không tạo được kho mốc', 'could not create the store of points'))
    (GOC / 'index').mkdir(parents=True, exist_ok=True)
    info = KHO / 'info'
    info.mkdir(exist_ok=True)
    # Both files live in the store, so the user's own .gitignore and .gitattributes are not
    # touched. The attributes switch every conversion off: a point must hold the bytes on disk, not
    # a Git LFS pointer or a file with its line endings rewritten.
    # The skipped folders are never walked, so this code does not need them in `exclude`. They are
    # listed for NAOTA up to 1.174.0, which reads the same store after a step back to it: its Undo
    # removes whatever this file does not name, and `build` or `node_modules` must not go that way.
    skipped = [f'{name}/' for name in sorted(_SKIPPED_DIRS)]
    for name, text in (
        ('exclude', '\n'.join([*_STRAY_FILES, *skipped]) + '\n'),
        ('attributes', '* -text -filter -ident -working-tree-encoding\n'),
    ):
        if not (info / name).is_file() or (info / name).read_text(encoding='utf-8') != text:
            (info / name).write_text(text, encoding='utf-8', newline='\n')


def _load_ledger() -> dict:
    try:
        ledger = json.loads((SO if SO.exists() else SO_CU).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except OSError as problem:
        # Treating it as empty would write an empty ledger back and forget every point.
        raise LoiMoc(
            chu(f'không đọc được sổ mốc: {problem}', f'could not read the list of points: {problem}')
        ) from None
    except ValueError:
        with suppress(OSError):
            os.replace(SO, SO.with_suffix('.hong'))
        return {}
    return ledger if isinstance(ledger, dict) else {}


def _save_ledger(ledger: dict) -> None:
    GOC.mkdir(parents=True, exist_ok=True)
    partial = SO.with_suffix('.tmp')
    partial.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(partial, SO)


def _store_mb() -> float:
    used = 0
    for folder, _subdirs, names in os.walk(KHO):
        for name in names:
            with suppress(OSError):
                used += os.path.getsize(os.path.join(folder, name))
    return used / _MB


# ---------------------------------------------------------------- the state of a folder

# Why a path that exists is not held by a point: the code is stored; the words are shown, first
# about a point that lacks the content, then about a present file that cannot be saved.
_TOO_BIG, _IGNORED, _LINK, _LOCKED, _SKIPPED = 'big', 'ignored', 'link', 'locked', 'skipped'
# Each text is a pair: Vietnamese, English.
_NOT_HELD = {
    _TOO_BIG: (
        'quá lớn nên mốc không giữ nội dung',
        'too big, so this point does not hold its content',
    ),
    _IGNORED: (
        'nằm trong .gitignore nên mốc không giữ nội dung',
        'listed in .gitignore, so this point does not hold its content',
    ),
    _LINK: (
        'là liên kết tới chỗ khác, Hoàn tác không đụng vào',
        'a link to another place, which Undo does not touch',
    ),
    _LOCKED: (
        'lúc tạo mốc không đọc được nên mốc không giữ nội dung',
        'could not be read when this point was made, so its content is not held',
    ),
    _SKIPPED: (
        'thư mục này không được chụp vào mốc',
        'restore points do not cover this folder',
    ),
}
_CANNOT_SAVE = {
    _TOO_BIG: ('quá lớn để cất trước khi hoàn tác', 'too big to save before undoing'),
    _IGNORED: (
        'nằm trong .gitignore nên không cất được trước khi hoàn tác',
        'listed in .gitignore, so it cannot be saved before undoing',
    ),
    _LINK: ('là liên kết tới chỗ khác', 'a link to another place'),
    _LOCKED: ('đang không đọc được', 'cannot be read right now'),
    _SKIPPED: (
        'nằm trong thư mục không được chụp vào mốc',
        'in a folder restore points do not cover',
    ),
}
_CHANGED_LATER = (
    'đã đổi sau lần cuối Naota làm việc, có thể do bạn sửa',
    'changed after Naota last worked, possibly by you',
)
_UNSURE = (
    'đổi trong lúc Naota làm việc nhưng không chắc do Naota hay do bạn',
    'changed while Naota worked, but it is not certain whether by Naota or by you',
)
_NO_RECORD = (
    'không còn ghi chép file này do Naota sửa hay do bạn sửa',
    'there is no record left of whether Naota or you changed this file',
)
_OLD_POINT = (
    'mốc tạo từ bản NAOTA cũ, không rõ file này có từ trước hay không',
    'this point comes from an older NAOTA, which did not note whether the file already existed',
)


@dataclass
class _State:
    """What a folder held at one moment.

    `held`: path -> (git mode, blob id), for files whose bytes are in the store.
    `left_out`: path -> (reason, size, mtime_ns) for everything else that existed; a path ending in
    "/" stands for a whole folder.
    `complete`: False for a point made before `left_out` was recorded.
    `tree`: git's id of the whole of `held`.
    """

    held: dict[str, tuple[str, str]]
    left_out: dict[str, tuple[str, int, int]] = field(default_factory=dict)
    complete: bool = True
    tree: str = ''

    def reason_missing(self, rel: str) -> str:
        """Why `rel`, or a folder above it, was left out; '' when it was not."""
        entry = self.left_out.get(rel)
        above = rel
        while entry is None and '/' in above:
            above = above.rpartition('/')[0]
            entry = self.left_out.get(above + '/') or self.left_out.get(above)
        return entry[0] if entry else ''


def _is_link(path) -> bool:
    """A symbolic link, or a Windows junction (which os.path.islink does not report)."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    tag = getattr(info, 'st_reparse_tag', 0)
    return stat.S_ISLNK(info.st_mode) or tag == getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', -1)


def _own_state_dirs() -> set[str]:
    """Naota's own folders. When its state lives inside the working folder they must not be in a
    point: a snapshot of the snapshot store would grow for ever."""
    return {os.path.normcase(str(path.resolve())) for path in (GOC, STATE_DIR / 'coding-terminal')}


def _quet(ws: str) -> tuple[dict, dict, str]:
    """Walk `ws`: ({path: stat} that may be stored, what is left out, why it is refused or '')."""
    root = Path(ws).resolve()
    skip = len(str(root)) + 1
    if len(root.parts) <= 1 or root == Path.home().resolve():
        refused = chu(
            'thư mục làm việc là gốc ổ đĩa hoặc thư mục home',
            'the working folder is a drive root or the home folder',
        )
        return {}, {}, refused
    files: dict[str, os.stat_result] = {}
    left_out: dict[str, tuple[str, int, int]] = {}
    own_dirs = _own_state_dirs()

    def rel_of(path: str) -> str:
        # Cut, not os.path.relpath: that one fails on a file with a device name, such as "nul".
        return path[skip:].replace(os.sep, '/')

    def unreadable(problem: OSError) -> None:
        if not rel_of(problem.filename):
            raise LoiMoc(
                chu(
                    f'không đọc được thư mục làm việc: {problem}',
                    f'could not read the working folder: {problem}',
                )
            )
        left_out[rel_of(problem.filename) + '/'] = (_LOCKED, 0, 0)

    counted = 0
    for folder, subdirs, names in os.walk(root, onerror=unreadable):
        going_in = []
        for name in subdirs:
            path = os.path.join(folder, name)
            if name == '.git' or os.path.normcase(path) in own_dirs:
                continue
            if _is_link(path):
                left_out[rel_of(path)] = (_LINK, 0, 0)
            elif name in _SKIPPED_DIRS:
                left_out[rel_of(path) + '/'] = (_SKIPPED, 0, 0)
            else:
                going_in.append(name)
        subdirs[:] = going_in
        for name in names:
            if name == '.git':  # a worktree or submodule keeps its pointer in a file
                continue
            counted += 1
            if counted > FILE_TOI_DA_SO:
                limit = f'{FILE_TOI_DA_SO:,}'
                return {}, {}, chu(
                    f'thư mục có hơn {limit} file', f'the folder has more than {limit} files'
                )
            path = os.path.join(folder, name)
            try:
                info = os.lstat(path)
            except FileNotFoundError:
                continue
            except OSError:
                left_out[rel_of(path)] = (_LOCKED, 0, 0)
                continue
            if _is_link(path):
                left_out[rel_of(path)] = (_LINK, 0, 0)
            elif not stat.S_ISREG(info.st_mode):  # a pipe, a socket, a device
                left_out[rel_of(path)] = (_LOCKED, 0, 0)
            elif info.st_size > FILE_TOI_DA_MB * _MB:
                left_out[rel_of(path)] = (_TOO_BIG, info.st_size, info.st_mtime_ns)
            else:
                files[rel_of(path)] = info
    return files, left_out, ''


def _on_stdin(names) -> bytes:
    return b''.join(name.encode('utf-8', 'surrogateescape') + b'\0' for name in names)


def _entries(listing: bytes) -> dict[str, tuple[str, str]]:
    """{path: (mode, blob)} of the regular files in `ls-files -s -z` or `ls-tree -r -z` output."""
    found = {}
    for record in listing.split(b'\0'):
        about, tab, name = record.partition(b'\t')
        if tab and about.startswith(b'100'):
            mode, *_kind, blob = about.decode().removesuffix(' 0').split(' ')
            found[name.decode('utf-8', 'surrogateescape')] = (mode, blob)
    return found


# File names are compared exactly even on a disk that ignores letter case, or a file renamed from
# README.md to Readme.md would still be listed under its old name.
_EXACT_NAMES = ('-c', 'core.ignorecase=false')


def _indexed(ws: str) -> dict[str, tuple[str, str]]:
    return _entries(_git([*_EXACT_NAMES, 'ls-files', '-s', '-z'], ws))


def _drop_from_index(ws: str, names: list[str]) -> None:
    if names:
        rows = b''.join(b'0 ' + b'0' * 40 + b'\t' + _on_stdin([name]) for name in names)
        _git([*_EXACT_NAMES, 'update-index', '-z', '--index-info'], ws, rows)


def _store_files(ws: str, names: list[str], refused: list[str]) -> None:
    """Put the files into the store and the index. One file git cannot take (held open by another
    program, a name it forbids) fails its whole batch, so a failed batch is halved until the bad
    ones stand alone; they end up in `refused`."""
    if not names:
        return
    command = [*_EXACT_NAMES, 'update-index', '--add', '--remove', '-z', '--stdin']
    try:
        _git(command, ws, _on_stdin(names))
    except _TooSlow:
        raise
    except LoiMoc:
        if len(refused) >= MAX_REFUSED:
            raise
        if len(names) == 1:
            refused.append(names[0])
            return
        middle = len(names) // 2
        _store_files(ws, names[:middle], refused)
        _store_files(ws, names[middle:], refused)


def _ignored_among(ws: str, names: list[str]) -> set[str]:
    if not names:
        return set()
    # Exit code 1 only means that nothing is ignored.
    # "./" keeps git from reading a name that begins with ":" as a search option.
    asked = _on_stdin('./' + name for name in names)
    said = _git(['check-ignore', '-z', '--stdin'], ws, asked, accept=(0, 1))
    return {name[2:].decode('utf-8', 'surrogateescape') for name in said.split(b'\0') if name}


def _drop_damaged(ws: str, blob: str) -> bool:
    """Remove a stored copy whose bytes are not what its name says, so git stores it anew. git
    itself only looks whether the name exists. An intact copy is never removed."""
    loose = KHO / 'objects' / blob[:2] / blob[2:]
    with suppress(OSError):
        try:
            intact = hashlib.sha1(zlib.decompress(loose.read_bytes())).hexdigest() == blob
        except zlib.error:
            intact = False
        if not intact:
            loose.chmod(0o644)
            loose.unlink()
            os.unlink(_index(ws))  # it would vouch for the copy that is gone
            return True
    return False


def _capture(ws: str, also=(), max_mb: int = 0) -> _State:
    """Bring the bytes of `ws` into the store and describe the folder as it is now.

    `also`: paths stored even when .gitignore names them now. Without it, a model that adds a file
    to .gitignore after changing it would put that change out of Undo's reach."""
    files, left_out, refused = _quet(ws)
    if refused:
        raise LoiMoc(refused)
    size_mb = sum(info.st_size for info in files.values()) // _MB if max_mb else 0
    if size_mb > max_mb:
        raise LoiMoc(
            chu(
                f'thư mục nặng {size_mb} MB, quá mức {max_mb} MB',
                f'the folder holds {size_mb} MB, over the limit of {max_mb} MB',
            )
        )
    with suppress(OSError):  # left by a git that was killed; the folder's lock keeps others out
        os.unlink(f'{_index(ws)}.lock')
    try:
        return _store_folder(ws, dict(files), dict(left_out), also)
    except _TooSlow:
        raise
    except LoiMoc:
        # A damaged index, or one that lists content the store lost: read every file afresh.
        with suppress(OSError):
            os.unlink(_index(ws))
        return _store_folder(ws, files, left_out, also)


def _store_folder(ws: str, files: dict, left_out: dict, also) -> _State:
    def leave_out(names, reason: str) -> None:
        for name in names:
            info = files.pop(name)
            left_out[name] = (reason, info.st_size, info.st_mtime_ns)

    tracked = _indexed(ws)
    untracked = [name for name in files if name not in tracked and name not in also]
    leave_out(_ignored_among(ws, untracked) & files.keys(), _IGNORED)
    _drop_from_index(ws, [name for name in tracked if name not in files])
    refused: list[str] = []
    _store_files(ws, list(files), refused)
    leave_out(refused, _LOCKED)
    _drop_from_index(ws, [name for name in refused if name in tracked])
    held = _indexed(ws)
    # git passes over some names without an error (a folder called "git~1", say).
    leave_out([n for n in files if n not in held and os.path.lexists(Path(ws, n))], _LOCKED)
    tree = _git(['write-tree'], ws).decode().strip()
    return _State(held, _folded(left_out, held), tree=tree)


def _folded(left_out: dict, held: dict) -> dict:
    """Past LEFT_OUT_CAP entries, name ignored files by their topmost folder that holds nothing
    stored, so that a data folder with 40,000 files does not bloat every point."""
    if len(left_out) <= LEFT_OUT_CAP:
        return left_out
    in_use = set()
    for name in held:
        while '/' in name:
            name = name.rpartition('/')[0]
            in_use.add(name)
    short = {}
    for name, entry in left_out.items():
        parts = name.split('/') if entry[0] == _IGNORED else []
        for depth in range(1, len(parts)):
            above = '/'.join(parts[:depth])
            if above not in in_use:
                name, entry = above + '/', (_IGNORED, 0, 0)
                break
        short[name] = entry
    return short


# ---------------------------------------------------------------- turns and activity


def luot_moi(sid: str) -> None:
    """A fresh chat turn began in the session, so the next change takes a new restore point."""
    if sid:
        with _LOCK:  # never held for long, so this is safe to call from the event loop
            _TURNS[sid] = 1 + _TURNS.get(sid, 0)


def _digest(path: Path) -> str:
    """SHA-256 of the file's bytes, '' when it cannot be read."""
    try:
        if not path.is_file():  # opening a pipe would wait for ever
            return ''
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ''


def _activity_file(sid: str) -> Path:
    """Beside the points, so both survive a restart or an update, and both go with the session."""
    name = hashlib.sha256(str(sid).encode('utf-8', 'replace')).hexdigest()[:32]
    return GOC / 'activity' / f'{name}.json'


def _save_activity(sid: str) -> None:
    """Best effort: a full disk must not stop the model, it only makes a later Undo more careful."""
    record = {'active': _LAST_ACTIVE.get(sid, 0.0), 'written': _WRITTEN.get(sid) or {}}
    record['not_ours'] = _NOT_OURS.get(sid) or {}
    target = _activity_file(sid)
    with suppress(OSError):
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix('.tmp')
        partial.write_text(json.dumps(record), encoding='utf-8')
        os.replace(partial, target)


def _recall_activity(sid: str) -> bool:
    """Read the session's record back after a restart. False when there is none, for example for a
    session last used before the record was kept on disk: then nobody knows whose edit is whose."""
    if sid in _LAST_ACTIVE:
        return True
    try:
        record = json.loads(_activity_file(sid).read_text(encoding='utf-8'))
        active, written = float(record['active']), dict(record['written'])
        others = dict(record.get('not_ours') or {})
    except (OSError, ValueError, TypeError, KeyError):
        return False
    _LAST_ACTIVE[sid] = min(active, time.time())
    _WRITTEN[sid] = {**written, **(_WRITTEN.get(sid) or {})}
    _NOT_OURS[sid] = {**others, **(_NOT_OURS.get(sid) or {})}
    return True


def _remember_written(sid: str, path: Path, digest: str | None = None) -> None:
    digest = _digest(path) if digest is None else digest
    if digest:
        with _LOCK:
            _WRITTEN.setdefault(sid, {})[str(path.resolve())] = digest


def ghi_nhan_hoat_dong(sid: str, path: Path | None = None) -> None:
    """The model just did something that may change files: note when, and hash the file if given."""
    if not sid:
        return
    digest = _digest(Path(path)) if path is not None else ''  # read outside the lock
    with _LOCK:
        _recall_activity(sid)
        _LAST_ACTIVE[sid] = time.time()
        if digest:
            _remember_written(sid, Path(path), digest)
        _save_activity(sid)


def tao_neu_can(sid: str, ws: str, ly_do: str = '') -> str:
    """Make a restore point for `ws` unless this turn already made one.

    Gives back a warning sentence when it could not and "" when all went well. It never raises:
    a missing restore point is only a warning and must never stop what the model is doing.
    """
    if not (sid and ws):
        return ''
    # The folder's lock is held for the whole snapshot: a second tool call of the same turn has to
    # wait for the point to exist, or it would change files the snapshot has not reached yet.
    with _folder_lock(ws):
        with _LOCK:
            turn = _TURNS.get(sid, 0)
            slot = (sid, str(Path(ws).resolve()))
            if _TAKEN.get(slot) == turn:
                return ''
            _TAKEN[slot] = turn
        try:
            tao(sid, ws, ly_do=ly_do, luot=turn)
        except Exception as problem:
            return chu(
                f'(Không tạo được mốc khôi phục trước thao tác này: {problem}. '
                'Hoàn tác sẽ không có mốc của lượt này.)',
                f'(No restore point could be made before this action: {problem}. '
                'Undo will have no point for this turn.)',
            )
    return ''


# ---------------------------------------------------------------- making and dropping points


def tao(sid: str, ws: str, ly_do: str = '', luot: int = 0) -> dict:
    """Snapshot `ws` as a restore point of session `sid`. Raises LoiMoc when it cannot."""
    folder = str(Path(ws).resolve())
    with _folder_lock(folder):
        _ensure_store()
        if not _make_room():
            raise _store_full()
        with _STORE.shared():
            return _record(sid, folder, _capture(folder), ly_do, luot)


def _store_full() -> LoiMoc:
    return LoiMoc(
        chu(
            'kho mốc đã quá {n} MB',
            'the store of restore points is over {n} MB',
            n=KHO_TOI_DA_MB,
        )
    )


def _record(
    sid: str, folder: str, state: _State, ly_do: str, luot: int = 0, protect='', taken: float = 0.0,
    limit: int = 0,
) -> dict:
    """Write the state just captured as a point. `protect`: id of a point that must survive.
    `limit`: points kept for this folder, GIU_MOC when not given."""
    # The left-out list travels in the commit message: it lives and dies with the point, and the
    # ledger stays small. json.dumps keeps it on one line of plain ASCII.
    message = f'naota {sid} {ly_do}'[:200].replace('\n', ' ')
    message += f'\n\n{_LEFT_OUT_MARK}{json.dumps(state.left_out)}\n'
    text = message.encode('utf-8', 'replace')
    commit = _git(['commit-tree', state.tree, '-F', '-'], folder, text)
    stamp = f'{time.strftime("%Y%m%d-%H%M%S")}-{uuid.uuid4().hex[:6]}'
    point = {
        'id': stamp,
        'ws': folder,
        'ref': f'refs/naota/{_workspace_key(folder)}/{stamp}',
        'commit': commit.decode().strip(),
        'luc': taken or time.time(),
        'luot': luot,
        'ly_do': str(ly_do or '')[:120],
    }
    with _LOCK:
        ledger = _load_ledger()
        _git(['update-ref', point['ref'], point['commit']], folder)
        points = [*(ledger.get(sid) or []), point]
        ledger[sid], dropped = _split_old(points, limit or GIU_MOC, protect, only=folder)
        _save_ledger(ledger)
    _drop_refs(dropped)
    return point


@dataclass
class Snapshot:
    """A folder as it was at `taken`, not yet on any session's list."""

    folder: str
    state: _State
    taken: float


def snapshot(ws: str, max_mb: int) -> Snapshot:
    """Capture `ws` for a point that may turn out not to be needed. Raises LoiMoc when it cannot.

    Unlike `tao` it never makes room: older points of other chats must not go for a turn that may
    change nothing. A folder over `max_mb`, or a full store, is refused (see `make_room_later`)."""
    folder, taken = str(Path(ws).resolve()), time.time()
    with _folder_lock(folder):
        _ensure_store()
        if _store_mb() > KHO_TOI_DA_MB:
            raise _store_full()
        with _STORE.shared():
            return Snapshot(folder, _capture(folder, max_mb=max_mb), taken)


def keep(sid: str, snap: Snapshot, ly_do: str = '') -> dict:
    """List a snapshot as a point of session `sid`. It pushes no older point off the list yet:
    `settle` does that once the turn proved to change something."""
    with _STORE.shared():
        return _record(sid, snap.folder, snap.state, ly_do, taken=snap.taken, limit=GIU_MOC + 1)


def changes_since(snap: Snapshot) -> list[str]:
    """Paths (posix, relative) that differ from the snapshot now."""
    with _folder_lock(snap.folder), _STORE.shared():
        now = _capture(snap.folder)
        return [change.rel for change in _compare(snap.state, now, Path(snap.folder))]


def blob_before(snap: Snapshot, rel: str) -> str:
    return (snap.state.held.get(rel) or ('', ''))[1]


def settle(sid: str, snap: Snapshot, mid: str, ours: list[Path], others: list[Path]) -> None:
    """The turn is over: note which changed files were the model's and which may be the owner's."""
    marks = {str(path.resolve()): _digest(path) for path in others}
    with _LOCK:
        _recall_activity(sid)
        _LAST_ACTIVE.setdefault(sid, 0.0)  # the clock proves nothing about a turn like this
        known = _NOT_OURS.setdefault(sid, {})
        known.update(marks)
        for path in ours:
            known.pop(str(path.resolve()), None)
            _remember_written(sid, path)
        _save_activity(sid)
        ledger = _load_ledger()
        ledger[sid], dropped = _split_old(ledger.get(sid) or [], GIU_MOC, mid, only=snap.folder)
        _save_ledger(ledger)
    _drop_refs(dropped)


def make_room_later() -> None:
    """Drop old points of a store that is over its limit, away from any turn that waits."""
    with suppress(LoiMoc, OSError, subprocess.SubprocessError):
        _make_room()


def discard(sid: str, mid: str) -> None:
    """Take one point off the session's list, for example one that turned out to hold no change."""
    with _LOCK:
        ledger = _load_ledger()
        points = ledger.get(sid) or []
        gone = [point for point in points if point.get('id') == mid]
        if gone:
            ledger[sid] = [point for point in points if point.get('id') != mid]
            _save_ledger(ledger)
    _drop_refs(gone)


def _split_old(points: list, keep: int, protect='', only='') -> tuple[list, list]:
    """(points to keep, points to drop) when each folder keeps its newest `keep`."""
    seen: dict[str, int] = {}
    kept, dropped = [], []
    for point in reversed(points):
        folder = point.get('ws', '')
        seen[folder] = seen.get(folder, 0) + 1
        too_old = seen[folder] > keep and only in ('', folder) and point.get('id') != protect
        (dropped if too_old else kept).append(point)
    return kept[::-1], dropped


def _drop_refs(points: list) -> None:
    for point in points:
        with suppress(LoiMoc, KeyError):
            # The working folder may be gone, so git runs from the store itself.
            _git(['update-ref', '-d', point['ref']], str(KHO))


def _make_room(protect='') -> bool:
    """Drop old points while the store is above its limit; False when that was not enough."""
    for keep in (5, 2):
        if _store_mb() <= KHO_TOI_DA_MB:
            return True
        _prune(keep, protect)
    return _store_mb() <= KHO_TOI_DA_MB


def _prune(keep: int, protect='') -> None:
    """Shrink every session to its newest `keep` points per folder, then let git free the space."""
    with _STORE.alone():
        with _LOCK:
            ledger = _load_ledger()
            dropped = []
            for session, points in ledger.items():
                ledger[session], old = _split_old(points or [], keep, protect)
                dropped += old
            _save_ledger(ledger)
        _drop_refs(dropped)
        # gc removes blobs no point needs, among them blobs an index still lists. Start those afresh.
        shutil.rmtree(GOC / 'index', ignore_errors=True)
        (GOC / 'index').mkdir(parents=True, exist_ok=True)
        with suppress(OSError, subprocess.TimeoutExpired):
            command = [_git_binary(), '--git-dir', str(KHO), 'gc', '--prune=now', '-q']
            _run_quietly(command, timeout=120)


def danh_sach(sid: str) -> list[dict]:
    """The restore points of the session, newest first."""
    with suppress(LoiMoc):
        _report_cut_short()
        return list(reversed(_load_ledger().get(str(sid)) or []))
    return []


def _find(sid: str, mid: str) -> dict:
    points = _load_ledger().get(str(sid)) or []
    found = next((point for point in points if point.get('id') == mid), None)
    if found is None:
        raise LoiMoc(chu('không có mốc đó trong phiên này', 'this session has no such point'))
    return found


def _state_of(point: dict) -> _State:
    """The folder as the point recorded it."""
    commit = point['commit']
    held = _entries(_git(['ls-tree', '-r', '-z', commit], str(KHO)))
    message = _git(['cat-file', 'commit', commit], str(KHO)).decode('utf-8', 'replace')
    for line in message.splitlines():
        if line.startswith(_LEFT_OUT_MARK):
            listed = json.loads(line[len(_LEFT_OUT_MARK) :])
            return _State(held, {name: tuple(entry) for name, entry in listed.items()})
    return _State(held, complete=False)


def _blob(blob: str) -> bytes:
    return _git(['cat-file', 'blob', blob], str(KHO))


# ---------------------------------------------------------------- inspect


@dataclass
class _Change:
    """One path that differs between a point and now. A: new since, M: modified, D: gone."""

    kind: str
    rel: str
    # Not empty: Undo must leave the path as it is, for this reason.
    why: str = ''
    # The same file under another letter case (README.md / Readme.md on Windows).
    twin: str = ''
    # False for what is only worth a word after an Undo, not a line in the list of changes.
    listed: bool = True


def _blob_id(path: Path) -> str:
    """The id git gives the file's present bytes, '' when they cannot be read or are a link's."""
    try:
        if _is_link(path) or not path.is_file():
            return ''
        with open(path, 'rb') as handle:
            return _stream_id(handle)
    except OSError:
        return ''


def _stream_id(handle) -> str:
    digest = hashlib.sha1(b'blob %d\0' % os.fstat(handle.fileno()).st_size)
    while block := handle.read(_MB):
        digest.update(block)
    return digest.hexdigest()


def _unix_ends_id(path: Path) -> str:
    """The id git gives the file once its CRLF line ends are written as LF; '' when it has none
    or cannot be read."""
    try:
        content = path.read_bytes()
    except OSError:
        return ''
    if b'\r\n' not in content:
        return ''
    content = content.replace(b'\r\n', b'\n')
    return hashlib.sha1(b'blob %d\0' % len(content) + content).hexdigest()


def _same_name(name: str) -> str:
    return unicodedata.normalize('NFC', name).casefold()


def _find_twin(root: Path, rel: str, by_name: dict[str, str]) -> str:
    """The new path that is really `rel` renamed only in letter case, on a disk that ignores it."""
    other = by_name.get(_same_name(rel), '')
    with suppress(OSError):
        if other and os.path.samefile(root / rel, root / other):
            return other
    return ''


def _current_unsaved(reason: str) -> str:
    vi, en = _CANNOT_SAVE[reason]
    return chu(f'bản hiện tại {vi}', f'the present version: {en}')


def _no_diff(why: str) -> str:
    return chu(f'(không so được: {why})', f'(cannot compare: {why})')


def _compare(then: _State, now: _State, root: Path) -> list[_Change]:
    new_names = now.held.keys() - then.held.keys()
    by_name = {_same_name(rel): rel for rel in new_names}
    changes: dict[str, _Change] = {}
    for rel, before in then.held.items():
        after = now.held.get(rel)
        reason = now.reason_missing(rel) if after is None else ''
        if after is not None:
            if before[1] != after[1] or (os.name != 'nt' and before[0] != after[0]):
                # A point from an older NAOTA followed the folder's .gitattributes, so under
                # "* text=auto" it holds a CRLF file with LF ends. Such a file is the same file:
                # calling it changed would have Undo rewrite line ends nobody touched.
                if then.complete or _unix_ends_id(root / rel) != before[1]:
                    changes[rel] = _Change('M', rel)
        elif not reason:
            twin = _find_twin(root, rel, by_name)
            changes[rel] = _Change('D', rel, twin=twin)
            if twin:
                changes[twin] = _Change('A', twin, twin=rel)
        elif _blob_id(root / rel) != before[1]:
            # It exists but cannot be stored any more, so putting the old one back would lose it.
            changes[rel] = _Change('M', rel, _current_unsaved(reason))
    not_held = {_same_name(rel): rel for rel in then.left_out}
    for rel in new_names:
        reason = then.reason_missing(rel)
        if not reason and rel not in changes:
            reason = then.reason_missing(_find_twin(root, rel, not_held))
        if reason:
            changes[rel] = _Change('M', rel, chu(*_NOT_HELD[reason]), listed=reason == _TOO_BIG)
        elif rel not in changes:
            changes[rel] = _Change('A', rel, '' if then.complete else chu(*_OLD_POINT))
    if then.complete:
        for change in _changes_left_out(then, now, root):
            changes.setdefault(change.rel, change)
    return [changes[rel] for rel in sorted(changes)]


def _is_stray(rel: str) -> bool:
    """Something a tool makes and remakes: nobody needs to hear that it changed."""
    name = rel.rpartition('/')[2]
    return name in _REBUILT_DIRS or any(fnmatch.fnmatch(name, glob) for glob in _STRAY_FILES)


def _changes_left_out(then: _State, now: _State, root: Path):
    """What changed among the things the point never held. Undo can only mention these."""
    for rel, (reason, *mark) in then.left_out.items():
        leaf = rel.rstrip('/')
        if rel in now.held or _is_stray(leaf):
            continue
        if not os.path.lexists(root / leaf):
            yield _Change('D', rel, chu(*_NOT_HELD[reason]), listed=reason != _IGNORED)
        elif rel in now.left_out and list(now.left_out[rel][1:]) != mark:
            yield _Change('M', rel, chu(*_NOT_HELD[reason]), listed=reason != _IGNORED)
        elif leaf == rel and not now.reason_missing(rel):  # a folder stands there now
            yield _Change('M', rel, chu(*_NOT_HELD[reason]), listed=reason != _IGNORED)
    for rel, (reason, *_mark) in now.left_out.items():
        known = rel in then.held or then.reason_missing(rel)
        if not known and reason != _SKIPPED and not _is_stray(rel):
            vi, en = _CANNOT_SAVE[reason]
            why = chu(f'mới có sau mốc nhưng {vi}', f'new since this point, but {en}')
            yield _Change('A', rel, why, listed=reason != _IGNORED)


def _examine(point: dict) -> tuple[_State, _State, list[_Change]]:
    """(the folder at the point, the folder now, what differs). The caller holds the folder's lock
    and is inside `_STORE.shared()`."""
    folder = point['ws']
    if not Path(folder).is_dir() or _is_link(folder):
        raise LoiMoc(
            chu(
                'thư mục làm việc của mốc này không còn trên đĩa',
                'the working folder of this point is no longer on disk',
            )
        )
    _ensure_store()
    then = _state_of(point)
    now = _capture(folder, also=then.held)
    return then, now, _compare(then, now, Path(folder))


def _printable(rel: str) -> str:
    return rel.encode('utf-8', 'replace').decode('utf-8')


def thay_doi(sid: str, mid: str) -> dict:
    """Files that differ between the restore point and now: [{"trang_thai": A|M|D, "file": ...}].
    An entry Undo cannot put back also has "vi_sao"."""
    point = _find(sid, mid)
    listed = []
    with _folder_lock(point['ws']), _STORE.shared():
        changes = _examine(point)[2]
    for change in changes:
        if change.listed:
            row = {'trang_thai': change.kind, 'file': _printable(change.rel)}
            listed.append({**row, 'vi_sao': change.why} if change.why else row)
    return {'moc': point, 'file': listed}


def _stays_inside(rel: str) -> bool:
    plain = rel.replace('\\', '/') if os.name == 'nt' else rel
    return bool(plain) and not Path(rel).anchor and '..' not in plain.split('/')


def _crosses_link(root: Path, rel: str) -> bool:
    """Whether `rel` is a link or is reached through one. Its real place is then somewhere else,
    maybe outside the working folder."""
    step = root
    for part in rel.split('/'):
        step = step / part
        if _is_link(step):
            return True
    return False


def diff_file(sid: str, mid: str, rel: str, tran: int = 60_000) -> str:
    """Unified diff of one file from the restore point to now, cut off at `tran` characters."""
    point = _find(sid, mid)
    folder = Path(point['ws'])
    if not _stays_inside(rel):
        raise LoiMoc(
            chu('đường dẫn nằm ngoài thư mục làm việc', 'the path is outside the working folder')
        )
    then = _state_of(point)
    reason = _LINK if _crosses_link(folder, rel) else then.reason_missing(rel)
    if reason:
        return _no_diff(chu(*_NOT_HELD[reason]))
    old_text = new_text = ''
    if rel in then.held:
        old_text = _blob(then.held[rel][1]).decode('utf-8', 'replace')
    target = folder / rel
    with suppress(OSError):
        if target.stat().st_size > FILE_TOI_DA_MB * _MB:
            return _no_diff(_current_unsaved(_TOO_BIG))
        new_text = target.read_bytes().decode('utf-8', 'replace')
    rendered = ''.join(
        difflib.unified_diff(
            old_text.splitlines(True),
            new_text.splitlines(True),
            fromfile=chu(f'mốc/{rel}', f'point/{rel}'),
            tofile=chu(f'hiện tại/{rel}', f'now/{rel}'),
            n=3,
        )
    )
    if len(rendered) > tran:
        size = f'{len(rendered):,}'
        return rendered[:tran] + chu(
            f'\n… [diff dài {size} ký tự, đã cắt]', f'\n… [the diff has {size} characters, cut here]'
        )
    return rendered


# ---------------------------------------------------------------- restore


def _maybe_theirs(sid: str, path: Path) -> bool:
    """Changed while a CLI engine worked, but not by a tool call that names it, and the same since."""
    noted = (_NOT_OURS.get(sid) or {}).get(str(path.resolve()))
    return noted is not None and noted == _digest(path)


def _model_owns(sid: str, path: Path) -> bool:
    """Whether the model touched this file last, so a safe Undo may restore it."""
    if _maybe_theirs(sid, path):
        return False
    try:
        modified = path.stat().st_mtime
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False
    # Untouched since the model was last active (2 s of slack for coarse mtimes).
    if modified <= _LAST_ACTIVE.get(sid, 0.0) + 2.0:
        return True
    written = (_WRITTEN.get(sid) or {}).get(str(path.resolve()))
    return written is not None and written == _digest(path)


class _LeaveAlone(Exception):
    """This path cannot go back safely; the text says why."""


def _changed_meanwhile() -> _LeaveAlone:
    return _LeaveAlone(
        chu(
            'file vừa đổi trong lúc hoàn tác, hãy thử lại',
            'the file changed during the Undo, please try again',
        )
    )


def _saved_copy(saved: tuple[str, str] | None) -> bytes:
    """The bytes the safety point holds for a file, read back and checked: a disk fault can leave
    the store with a name and nothing behind it."""
    if not saved:
        raise _changed_meanwhile()
    copy = _blob(saved[1])
    if hashlib.sha1(b'blob %d\0' % len(copy) + copy).hexdigest() != saved[1]:
        raise _LeaveAlone(
            chu('bản cất của file này bị hỏng', 'the saved copy of this file is damaged')
        )
    return copy


_SQLITE_LOGS = ('-wal', '-journal')


def _is_sqlite(path: str) -> bool:
    with suppress(OSError), open(path, 'rb') as handle:
        return handle.read(16) == b'SQLite format 3\0'
    return False


def _sqlite_in_use(target: Path) -> bool:
    """Whether `target` is a SQLite database with its log beside it, or such a log. A program then
    has it open or left work unfinished in the log, and changing one file of the set breaks it."""
    name = str(target)
    if any(os.path.lexists(name + log) for log in _SQLITE_LOGS) and _is_sqlite(name):
        return True
    for ending in (*_SQLITE_LOGS, '-shm'):
        if name.endswith(ending) and _is_sqlite(name[: -len(ending)]):
            return True
    return False


def _pour(handle, content: bytes) -> None:
    handle.seek(0)
    handle.write(content)
    handle.truncate()
    handle.flush()


def _write_over(target: Path, content: bytes, executable: bool, saved, about_to_write) -> None:
    """Put `content` into the file that stands at `target`, keeping the file itself. Replacing it
    with a new one would give it a new owner and new permissions, and would leave a program that
    holds it open (a log being written, a database) with a file nobody can see any more.

    The price is that a failure can strike halfway. The safety point holds the present bytes, read
    back before the first byte is written: a failed write puts them back, and a crash leaves the
    note of `_Underway` naming the file."""
    present = _saved_copy(saved)
    if not stat.S_ISREG(os.lstat(target).st_mode):  # opening a pipe would wait for ever
        raise _changed_meanwhile()
    with open(target, 'r+b') as handle:
        # Hashed through the very handle that writes, as the last thing before writing: whatever
        # another program saved while this Undo was busy elsewhere is seen here and kept.
        if _stream_id(handle) != saved[1]:
            raise _changed_meanwhile()
        about_to_write()
        try:
            _pour(handle, content)
        except OSError as problem:
            try:
                _pour(handle, present)
            except OSError:
                raise LoiMoc(
                    chu(
                        f'file đang ghi dở vì {problem}; bản trước khi hoàn tác nằm trong mốc an toàn',
                        f'left half written because of {problem}; the safety point holds it as it was',
                    )
                ) from None
            raise
        if os.name != 'nt':
            mode = os.fstat(handle.fileno()).st_mode & 0o777
            wanted = mode | 0o111 if executable else mode & ~0o111
            if wanted != mode:
                os.fchmod(handle.fileno(), wanted)


def _write_new(target: Path, content: bytes, executable: bool, about_to_write) -> None:
    """Make the file at `target`, where nothing stands. Should a file have appeared there a moment
    ago, it is left alone."""
    target.parent.mkdir(parents=True, exist_ok=True)
    about_to_write()
    try:
        handle = open(target, 'xb')
    except FileExistsError:
        raise _changed_meanwhile() from None
    try:
        with handle:
            handle.write(content)
            handle.flush()
            if os.name != 'nt':
                os.fchmod(handle.fileno(), 0o755 if executable else 0o644)
                if os.geteuid() == 0:  # root's new file belongs to whoever owns the folder
                    keeper = os.stat(target.parent)
                    with suppress(OSError):
                        os.fchown(handle.fileno(), keeper.st_uid, keeper.st_gid)
    except OSError:
        with suppress(OSError):
            target.unlink()
        raise


def _note_of(ws) -> Path:
    return GOC / 'undoing' / f'{_workspace_key(ws)}.json'


# Notes of the Undos running in this process; any other note was left by a process that died.
_UNDERWAY: set[str] = set()


class _Underway:
    """A note on disk of the file an Undo is writing right now. An Undo that ends, well or badly,
    removes it; one that dies with the process leaves it, and `_report_cut_short` then tells the
    user which file may be half written and which point holds it whole."""

    def __init__(self, sid: str, ws: str, safety: str):
        self.path = _note_of(ws)
        self.about = {'sid': sid, 'ws': ws, 'moc': safety}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            _UNDERWAY.add(str(self.path))
        self.handle = open(self.path, 'w', encoding='utf-8')
        self.writing('')
        with suppress(OSError):
            os.fsync(self.handle.fileno())

    def writing(self, rel: str) -> None:
        """One line per step, the last whole line counts. '' means no file is being written."""
        self.handle.write(json.dumps({**self.about, 'file': rel}) + '\n')
        self.handle.flush()

    def done(self) -> None:
        with suppress(OSError):
            self.handle.close()
        with suppress(OSError):
            self.path.unlink()
        with _LOCK:
            _UNDERWAY.discard(str(self.path))


def _report_cut_short() -> None:
    """Find the notes of Undos that died with their process, and write on each safety point what
    happened, so the list of points tells the user where the whole file is."""
    for note in (GOC / 'undoing').glob('*.json'):
        with _LOCK, suppress(OSError):
            if str(note) in _UNDERWAY:
                continue
            last: dict = {}
            for line in note.read_text(encoding='utf-8').splitlines():
                with suppress(ValueError):
                    step = json.loads(line)
                    last = step if isinstance(step, dict) else last
            sid, rel = str(last.get('sid') or ''), str(last.get('file') or '')
            if rel:
                told = chu(
                    f'trước khi hoàn tác. Lần hoàn tác đó bị ngắt giữa chừng, file "{rel}" có thể '
                    'đang ghi dở; mốc này giữ bản đầy đủ của nó',
                    f'before undoing. That Undo was cut short and "{rel}" may be half written; '
                    'this point holds it whole',
                )
            else:
                told = chu(
                    'trước khi hoàn tác. Lần hoàn tác đó bị ngắt giữa chừng nên mới trả lại một '
                    'phần; mốc này giữ trạng thái ngay trước đó',
                    'before undoing. That Undo was cut short, so only part went back; this point '
                    'holds the state right before it',
                )
            ledger = _load_ledger()
            for point in ledger.get(sid) or []:
                if point.get('id') == last.get('moc'):
                    point['ly_do'] = told
                    _save_ledger(ledger)
                    if rel and _recall_activity(sid):
                        # The half-written file is Naota's doing, so a careful Undo may take it back.
                        _remember_written(sid, Path(point['ws'], rel))
                        _save_activity(sid)
            note.unlink()


def _rename_case(root: Path, current: str, wanted: str) -> None:
    """Give every part of the path that differs only in letter case its old name back."""
    folder = root
    for have, want in zip(current.split('/'), wanted.split('/')):
        if have != want:
            os.rename(folder / have, folder / want)
        folder = folder / want


def _remove_empty(folder) -> bool:
    """Remove `folder` when there is nothing but empty folders in it; True when it is gone."""
    inside = list(os.scandir(folder))
    if any(_is_link(entry.path) or not entry.is_dir(follow_symlinks=False) for entry in inside):
        return False
    if not all([_remove_empty(entry.path) for entry in inside]):
        return False
    os.rmdir(folder)
    return True


def _link_targets(root: Path, now: _State) -> set[str]:
    links = [rel for rel, entry in now.left_out.items() if entry[0] == _LINK]
    return {os.path.realpath(root / rel) for rel in links}


def _undo_one(root: Path, change: _Change, then: _State, now: _State, about_to_write) -> None:
    """Put one path back. Raises _LeaveAlone, LoiMoc or OSError; the file is then as it was, unless
    the text says otherwise."""
    target = root / change.rel
    if _crosses_link(root, change.rel):
        raise _LeaveAlone(chu(*_NOT_HELD[_LINK]))
    if os.path.lexists(target) and _sqlite_in_use(target):
        raise _LeaveAlone(
            chu(
                'là cơ sở dữ liệu SQLite còn file -wal hoặc -journal bên cạnh: có chương trình đang '
                'dùng, hoặc lần trước tắt ngang. Đổi nó lúc này sẽ làm hỏng dữ liệu; hãy tắt chương '
                'trình đó, hay mở rồi đóng lại cho nó ghi nốt, rồi hoàn tác lại',
                'a SQLite database with a -wal or -journal file beside it: a program is using it, or '
                'was cut off last time. Changing it now would damage the data; close that program, '
                'or open and close it so it finishes writing, then undo again',
            )
        )
    if change.kind == 'A':
        if not change.twin:  # a twin is handled together with its old name
            saved = now.held.get(change.rel)
            _saved_copy(saved)
            if os.path.realpath(target) in _link_targets(root, now):
                raise _LeaveAlone(
                    chu('đang có một liên kết trỏ tới file này', 'a link points to this file')
                )
            # Hashed as the last thing before the removal, after every slower check.
            if _blob_id(target) != saved[1]:
                raise _changed_meanwhile()
            target.unlink()
        return
    mode, blob = then.held[change.rel]
    content = _blob(blob)
    if not then.complete and content.startswith(b'version https://git-lfs'):
        raise _LeaveAlone(
            chu(
                'mốc cũ chỉ giữ con trỏ Git LFS, không giữ nội dung thật',
                'this older point holds only the Git LFS pointer, not the real content',
            )
        )
    if target.is_dir() and not _remove_empty(target):
        raise _LeaveAlone(
            chu('chỗ này đang là một thư mục có file bên trong', 'a folder with files is there now')
        )
    executable = mode == '100755'
    if not os.path.lexists(target):
        _write_new(target, content, executable, lambda: about_to_write(change.rel))
        return
    saved = now.held.get(change.twin or change.rel)
    if change.twin:
        # Checked before the rename, so that a file left alone keeps its present name as well.
        if not saved or _blob_id(target) != saved[1]:
            raise _changed_meanwhile()
        _rename_case(root, change.twin, change.rel)
    _write_over(target, content, executable, saved, lambda: about_to_write(change.rel))


def khoi_phuc(sid: str, mid: str, an_toan: bool = True, chi_file: str = '') -> dict:
    """Return the working folder to restore point `mid`.

    an_toan=True: only files the model touched go back; files the user changed by hand later stay
    put. chi_file: restore exactly that file (always, since the user chose it deliberately).

    Nothing on disk changes before a safety point holds the present state, so every Undo can be
    undone. What cannot be put back safely is named in `giu_nguyen` with the reason.
    """
    restored, kept, minor = [], [], []
    point = _find(sid, mid)
    root = Path(point['ws'])
    # Only this folder waits; other folders and other sessions go on meanwhile.
    with _folder_lock(root), ExitStack() as held:
        try:
            _ensure_store()
            _make_room(protect=mid)  # above the limit is fine here: saving the present comes first
            held.enter_context(_STORE.shared())
            then, now, changes = _examine(point)
            at_risk = {now.held[c.rel][1] for c in changes if c.rel in now.held}
            if any([_drop_damaged(point['ws'], blob) for blob in at_risk]):
                then, now, changes = _examine(point)
            before_undo = chu('trước khi hoàn tác', 'before undoing')
            safety = _record(sid, point['ws'], now, before_undo, protect=mid)
            with _LOCK:
                whose = _CHANGED_LATER if _recall_activity(sid) else _NO_RECORD
            underway = _Underway(sid, point['ws'], safety['id'])
            held.callback(underway.done)
        except (LoiMoc, OSError, ValueError, subprocess.SubprocessError) as problem:
            raise LoiMoc(
                chu(
                    f'Chưa hoàn tác gì cả vì không cất được trạng thái hiện tại trước: {problem}',
                    f'Nothing was undone, because the present state could not be saved: {problem}',
                )
            ) from None
        if chi_file:
            changes = [c for c in changes if chi_file in (_printable(c.rel), c.twin)]
        # New files go first, since one may stand where an old folder has to come back.
        for change in sorted(changes, key=lambda c: c.kind != 'A'):
            shown = _printable(change.rel)
            target = root / change.rel
            if change.why:
                (kept if change.listed else minor).append(f'{shown} ({change.why})')
                continue
            if an_toan and not chi_file and not _model_owns(sid, target):
                reason = _UNSURE if _maybe_theirs(sid, target) else whose
                kept.append(f'{shown} ({chu(*reason)})')
                continue
            try:
                _undo_one(root, change, then, now, underway.writing)
                underway.writing('')
            except _LeaveAlone as reason:
                kept.append(f'{shown} ({reason})')
            except (LoiMoc, OSError) as problem:
                kept.append(chu(f'{shown} (lỗi: {problem})', f'{shown} (error: {problem})'))
            else:
                restored.append(shown)
                _remember_written(sid, target)
        if restored and whose == _CHANGED_LATER:
            with _LOCK:
                _save_activity(sid)
    kept += minor
    if len(kept) > KEPT_SHOWN:
        more = len(kept) - KEPT_SHOWN
        kept[KEPT_SHOWN:] = [chu(f'… và {more} mục khác', f'… and {more} more')]
    return {
        'ok': True,
        'da_tra': restored,
        'giu_nguyen': kept,
        'moc_truoc_khi_hoan_tac': safety['id'],
    }


def don_phien(sid: str) -> None:
    """The session was deleted, so all of its restore points go."""
    points = []
    with _LOCK:
        with suppress(LoiMoc):
            ledger = _load_ledger()
            points = ledger.pop(str(sid), None) or []
            _save_ledger(ledger)
        for store in (_WRITTEN, _NOT_OURS, _LAST_ACTIVE, _TURNS):
            store.pop(sid, None)
        with suppress(OSError):
            _activity_file(sid).unlink()
        for slot in [slot for slot in _TAKEN if slot[0] == sid]:
            del _TAKEN[slot]
    _drop_refs(points)
