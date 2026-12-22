"""Where the default brain lives, and how the owner picks a different one.

For a long time the default was the fixed folder `<BRAINS_DIR>/Brain Default`. Several things
leaned on that name: records tagged just "brain", chat turns whose own brain folder was gone,
and the GitHub backup, which always restored the default. So the folder could not really be
deleted; the next request or the next restore put it back.

Now the default is a choice. The brain picker can promote any brain, after which the old one is
a normal brain and can be removed. The choice is written to `.naota-default-brain.json` at the
top of BRAINS_DIR rather than to settings.json:
- the backup syncs everything under BRAINS_DIR, so all machines on one repo share the choice;
  a per-machine setting would keep one machine restoring the old brain for everyone;
- processes that never import main (MCP hub, plugins) can read the same file;
- a name starting with a dot is never listed as a brain.

A missing or broken file, or a name that fails validation, leaves the default at `Brain Default`.
The chosen folder may be absent; main._default_brain_dir recreates it, the same way it always
recreated `Brain Default`, instead of sliding back to the old folder.
"""

import contextlib
import json
import os
import threading
import time
from pathlib import Path

FALLBACK_FOLDER = 'Brain Default'
POINTER_FILE = '.naota-default-brain.json'

# Characters Windows or the path splitter would choke on; ASCII control codes are refused too.
_FORBIDDEN = frozenset('\\/:*?"<>|')
_LONGEST_NAME = 200

# Every chat turn and every brain filter asks for the default, so a pointer file is parsed only
# when its modification time or size changes. Key: pointer path. Value: (stamp, folder or None).
_choices_lock = threading.Lock()
_choices: dict[str, tuple] = {}


def _has_forbidden_character(text: str) -> bool:
    return any(ch in _FORBIDDEN or ord(ch) < 0x20 for ch in text)


def valid_folder(name) -> bool:
    """Whether ``name`` can be the default: one visible path part, no padding, no bad chars."""
    text = str(name or '')
    if not text or text.startswith('.') or text != text.strip():
        return False
    return len(text) <= _LONGEST_NAME and not _has_forbidden_character(text)


def pointer_path(brains_dir) -> Path:
    return Path(brains_dir).joinpath(POINTER_FILE)


def _load_choice(pointer: Path) -> str | None:
    """The folder named by the pointer file, or None when what it holds is wrong. OSError when it cannot be
    read right now."""
    record = None
    with contextlib.suppress(ValueError):
        record = json.loads(pointer.read_text(encoding='utf-8'))
    named = record.get('folder') if isinstance(record, dict) else None
    return str(named) if valid_folder(named) else None


def _file_stamp(pointer: Path) -> tuple | None:
    with contextlib.suppress(OSError):
        meta = pointer.stat()
        return meta.st_mtime_ns, meta.st_size
    return None


def _cached_choice(pointer: Path) -> str | None:
    stamp = _file_stamp(pointer)
    if stamp is None:
        return None
    key = str(pointer)
    with _choices_lock:
        seen = _choices.get(key)
    if seen is not None and seen[0] == stamp:
        return seen[1]
    try:
        choice = _load_choice(pointer)
    except OSError:
        # Locked for a moment (an antivirus, the backup). Falling back to `Brain Default` here would recreate
        # that folder and send the next chats there, so the last known choice stands and nothing is remembered.
        return seen[1] if seen is not None else None
    with _choices_lock:
        _choices[key] = (stamp, choice)
    return choice


def folder(brains_dir) -> str:
    """Folder name of the default brain under ``brains_dir``."""
    return _cached_choice(pointer_path(brains_dir)) or FALLBACK_FOLDER


def path(brains_dir) -> Path:
    """Full path of the default brain; nothing is created here (see main._default_brain_dir)."""
    return Path(brains_dir).joinpath(folder(brains_dir))


def brains_dir_from_env() -> Path:
    """BRAINS_DIR resolved the way main.py does it, for code that cannot import main."""
    repo_root = Path(__file__).resolve().parent.parent
    return Path(os.getenv('BRAINS_DIR', str(repo_root / 'brains')))


def _write_pointer(root: Path, pointer: Path, payload: str) -> None:
    # Written beside the target first; the backup ignores ".tmp", so half a file never syncs. Once
    # os.replace has moved the draft there is nothing left to clean, so the draft is only removed
    # when a step fails.
    draft = pointer.with_name(f'{pointer.name}.tmp')
    try:
        root.mkdir(parents=True, exist_ok=True)
        draft.write_text(payload, encoding='utf-8')
        os.replace(str(draft), str(pointer))
    except BaseException:
        with contextlib.suppress(OSError):
            draft.unlink()
        raise


def set_folder(brains_dir, name: str) -> tuple[bool, str]:
    """Promote ``<brains_dir>/<name>`` to default brain; returns (ok, reason).

    The reason is 'invalid' or 'missing' when nothing was saved. Choosing `Brain Default` again
    still writes a pointer: synced machines notice a changed value more reliably than a delete.
    """
    choice = str(name or '')
    if not valid_folder(choice):
        return False, 'invalid'
    root = Path(brains_dir)
    if not root.joinpath(choice).is_dir():
        return False, 'missing'
    pointer = pointer_path(root)
    record = {'folder': choice, 'set_at': int(time.time()), 'v': 1}
    _write_pointer(root, pointer, json.dumps(record, ensure_ascii=False))
    with _choices_lock:
        _choices.pop(str(pointer), None)
    return True, ''
