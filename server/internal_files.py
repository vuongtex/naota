"""Files Naota writes for itself, which never leave with an answer on their own.

A turn on Telegram, Slack, Zalo... attaches the files it wrote (`channel_context.collect_turn_files`).
A memory, a skill or an assistant saved along the way is housekeeping: the owner asked a question and
got `facts/gia-si.md` under the answer. Reports, pictures and documents still go out. The owner who
asks for one of these files, by name or by kind, gets it.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

# First folder of a brain -> the words an owner uses for what is in it (accents removed).
_FOLDERS = {
    'memory': ('memory', 'ky uc', 'ghi nho', 'tri nho'),
    'skills': ('skill', 'ky nang'),
    'agents': ('agent', 'tro ly', 'tac tu', 'cong su'),
    'workflows': ('workflow', 'quy trinh'),
    'loops': ('loop', 'vong lap', 'viec lap'),
    'plugins': ('plugin',),
}
_APP_FOLDER = 'naota'  # Naota/loops, Naota/index.md, the older Naota/agents...
_ENGINE_FOLDERS = {'.claude', '.codex', '.agents', '.grok', '.gemini'}
_FILE_NAMES = {'claude.md', 'agents.md', 'gemini.md', 'memory.md', 'skill.md'}
# What such a file is written in. A picture, a PDF or a spreadsheet made by a skill is a result.
_SUFFIXES = {'', '.md', '.json', '.jsonl', '.yaml', '.yml', '.toml', '.txt', '.py', '.js', '.sh', '.db'}
# "gửi anh file kỹ năng viết email", "send me the skill": the kind stands right after the asking word,
# at most two words in between. "Gửi file báo cáo, rồi ghi nhớ giúp anh" asks for the report only.
_ASKING = r'\b(?:gui|dinh kem|xuat|send|attach|share|file|tep)\s+(?:\w+\s+){0,2}(?:%s)'


def _plain(text: object) -> str:
    split = unicodedata.normalize('NFD', str(text or '').lower().replace('đ', 'd'))
    return ''.join(ch for ch in split if unicodedata.category(ch) != 'Mn')


def _below(path: Path, root: object) -> tuple:
    """(is `path` in the brain, its lower-case parts below the brain or, elsewhere, all of them)."""
    if root:
        base = Path(str(root))
        for place, start in ((path, base), (path.resolve(), base.resolve())):
            try:
                return True, tuple(part.lower() for part in place.relative_to(start).parts)
            except ValueError:
                continue
    return False, tuple(part.lower() for part in path.parts)


def _kinds(path: Path, root: object) -> tuple | None:
    """Words for the kind of internal file `path` is, or None for an ordinary file."""
    if path.suffix.lower() not in _SUFFIXES:
        return None
    in_brain, parts = _below(path, root)
    if in_brain:
        in_app = parts[0] == _APP_FOLDER and len(parts) > 1
        inside = parts[1:] if in_app else parts
        if len(inside) > 1 and inside[0] in _FOLDERS:
            return _FOLDERS[inside[0]]
        if in_app:
            return ()
    if path.name.lower() in _FILE_NAMES or _ENGINE_FOLDERS.intersection(parts):
        return ()
    return None


def _asked_for(path: Path, kinds: tuple, asked: object) -> bool:
    text = _plain(asked)
    if _plain(path.name) in text:
        return True
    return bool(kinds and re.search(_ASKING % '|'.join(kinds), text))


def stays_home(path: object, root: object = None, asked: object = '') -> bool:
    """True when `path` is one of Naota's own files and the owner's message `asked` does not want it."""
    target = Path(str(path))
    kinds = _kinds(target, root)
    return kinds is not None and not _asked_for(target, kinds, asked)
