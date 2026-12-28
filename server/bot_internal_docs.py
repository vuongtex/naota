"""Files of a brain that must never reach a customer, wherever they lie.

An owner may attach a whole folder to a bot's Agent, so what is internal has to be told from the
file itself: its name or the name of a folder above it says so (price paid to suppliers, "nội bộ",
"internal"), it holds instructions to an assistant (CLAUDE.md, AGENTS.md, `agents/`), or its
frontmatter carries `noi_bo: true`. A file the owner attached to the Agent by itself is the owner's own
choice and stays readable, whatever its name (only CLAUDE.md and AGENTS.md never are). The document search, the document tools, the hub's file tools
and the picture gate of a customer bot all ask here."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path, PurePath
from typing import Any

# Word sequences that mark a name as internal, as (written with accents, without).
_NAMES = tuple(
    (tuple(marked.split()), tuple(plain.split()))
    for marked, plain in (
        ('nội bộ', 'noi bo'),
        ('giá nhập', 'gia nhap'),
        ('giá vốn', 'gia von'),
        ('lời dặn trợ lý', 'loi dan tro ly'),
        ('lời dặn cho trợ lý', 'loi dan cho tro ly'),
        ('lời dặn bot', 'loi dan bot'),
        ('lời dặn cho bot', 'loi dan cho bot'),
        ('lời dặn ai', 'loi dan ai'),
        ('internal', 'internal'),
        ('system prompt', 'system prompt'),
    )
)
# "gia nhập" is to join: a membership guide is not a purchase price.
_JOIN = ('gia', 'nhập')
_ASSISTANT_FILES = {'claude.md', 'agents.md'}
_WORD = re.compile(r'[^\W_]+')
_HEAD_BYTES = 4_096
_FRONT = re.compile(r'\A\ufeff?---\r?\n(.*?)(?:\r?\n---|\Z)', re.DOTALL)
_FRONT_MARK = re.compile(
    r'^noi_bo\s*:\s*["\']?(?:true|yes|co|có|1)\b', re.IGNORECASE | re.MULTILINE
)


def _plain(word: str) -> str:
    split = unicodedata.normalize('NFD', word.replace('đ', 'd'))
    return ''.join(ch for ch in split if unicodedata.category(ch) != 'Mn')


@lru_cache(maxsize=20_000)
def _says_internal(name: str) -> bool:
    words = _WORD.findall(unicodedata.normalize('NFC', name).lower())
    for marked, plain in _NAMES:
        size = len(marked)
        for at in range(len(words) - size + 1):
            piece = tuple(words[at : at + size])
            # Each word as it should be written, or typed without accents. Another accent is
            # another word ("nơi bỏ rác").
            if piece != _JOIN and all(w in pair for w, pair in zip(piece, zip(marked, plain))):
                return True
    return False


def _parts(relative: Any) -> list:
    return [part for part in str(relative or '').replace('\\', '/').split('/') if part]


def named_internal(relative: Any) -> bool:
    """True when a file name, a folder name or any other text says "nội bộ", "giá nhập"..."""
    return any(_says_internal(part) for part in _parts(relative))


def hidden_name(relative: Any) -> bool:
    """`named_internal`, or the instructions of an assistant (CLAUDE.md, AGENTS.md, `agents/`)."""
    parts = _parts(relative)
    if not parts:
        return False
    if parts[-1].lower() in _ASSISTANT_FILES or (len(parts) > 1 and parts[0].lower() == 'agents'):
        return True
    return named_internal(relative)


def marked_internal(head: str) -> bool:
    """True when the frontmatter opening `head` says `noi_bo: true`."""
    front = _FRONT.match(head)
    return bool(front and _FRONT_MARK.search(front.group(1)))


def _attached(root: Any = '') -> tuple:
    """Relative paths the bot of this turn was given one by one (folders do not count)."""
    from chatbot_doc_tools import turn_files

    named = [rel for rel in turn_files() if PurePath(rel).name.lower() not in _ASSISTANT_FILES]
    return tuple(rel for rel in named if not (root and (Path(root) / rel).is_dir()))


def text_names_internal(text: Any, root: Any = '') -> bool:
    """`hidden_name` for a text that holds paths, those of attached files left out."""
    rest = unicodedata.normalize('NFC', str(text or '')).replace('\\', '/')
    if not hidden_name(rest):
        return False
    for rel in _attached(root):
        if '.' in PurePath(rel).name:
            rest = rest.replace(unicodedata.normalize('NFC', rel), '')
    return hidden_name(rest)


def tool_call_touches(tool_input: Any, cwd: Any = '') -> bool:
    """True when the path fields or the command of an engine's own tool call name an internal file.
    `cwd`, the brain's own place on the machine, says nothing about a file and is left out."""
    fields = tool_input if isinstance(tool_input, dict) else {}
    for key in ('file_path', 'path', 'notebook_path', 'pattern', 'glob', 'command'):
        text = str(fields.get(key) or '').replace('\\', '/')
        if cwd:
            text = text.replace(str(cwd).replace('\\', '/').rstrip('/'), '')
        if (named_internal(text) and text_names_internal(text, cwd)) or re.search(r'\b(?:claude|agents)\.md\b', text, re.IGNORECASE):
            return True
    return False


REFUSAL = 'ERROR: file nội bộ của chủ, không mở được trong cuộc chat với khách.'


def customer_turn() -> bool:
    """True inside a dedicated bot's turn, whatever its level and whichever brain runs it."""
    import turn_context

    return bool((turn_context.current() or {}).get('bot_id'))


def is_internal(path: Any, root: Any) -> bool:
    """True when the file or folder `path` of the brain `root` must stay away from customers."""
    target, base = Path(path), Path(root)
    try:
        relative: PurePath = target.resolve().relative_to(base.resolve())
    except (OSError, ValueError):
        relative = PurePath(target.name)
    named = relative.as_posix()
    if hidden_name(named) and named not in _attached():
        return True
    try:
        if target.suffix.lower() not in ('.md', '.markdown', '.txt') or not target.is_file():
            return False
        with open(target, 'rb') as handle:
            marked = marked_internal(handle.read(_HEAD_BYTES).decode('utf-8', 'replace'))
        return marked and named not in _attached()
    except OSError:
        return True
