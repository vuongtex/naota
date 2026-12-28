"""What governs a bot's answer at one moment: its rules, its role and its documents.

The owner may change any of them while a reply is being written, or between two messages of a chat
whose brain keeps a session of its own. `chatbot_runtime` takes a mark before composing and again
right before sending; a different one means the reply was written under rules that no longer hold.

A mark is `{'rules': digest, 'docs': {path: stamp}}`. What the bot itself wrote into its documents
during a turn is not the owner's change (`note_own_write`)."""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Any, Iterable, Optional

_OWN_MAX = 500
_own_writes: dict = {}
_lock = threading.Lock()

NOTE = (
    '[Ghi chú của Naota: chủ vừa đổi hướng dẫn hoặc tài liệu của bạn trong lúc bạn soạn, nên câu '
    'trả lời vừa rồi CHƯA gửi cho khách. Trả lời lại tin dưới đây theo hướng dẫn và tài liệu hiện '
    'tại, không nhắc tới ghi chú này.]'
)
PROMPT_NOTE = (
    '\nCHỦ ĐÃ ĐỔI hướng dẫn hoặc tài liệu của bạn từ khi cuộc chat này bắt đầu. Câu nào bạn đã nói '
    'trước đây trong cuộc chat mà khác hướng dẫn và tài liệu hiện tại thì hướng dẫn và tài liệu '
    'hiện tại mới đúng.'
)


def _place(path: Any) -> str:
    return os.path.normcase(os.path.realpath(path))


def stamp(path: Any) -> tuple:
    try:
        info = os.stat(path)
    except OSError:
        return (-1, 0)
    return (info.st_size, info.st_mtime_ns)


def make(rules: Iterable[Any], root: Any, documents: Iterable[str], linked: Iterable[dict]) -> dict:
    digest = hashlib.sha256('\0'.join(map(str, rules)).encode('utf-8', 'replace')).hexdigest()
    docs = {_place(Path(root) / name): stamp(Path(root) / name) for name in documents}
    for doc in linked:
        text = str(doc.get('text') or '').encode('utf-8', 'replace')
        docs[f'link:{doc.get("path")}'] = hashlib.sha256(text).hexdigest()
    return {'rules': digest, 'docs': docs}


def note_own_write(path: Any) -> None:
    """A tool of a bot's turn has just written this file."""
    with _lock:
        _own_writes.pop(_place(path), None)
        while len(_own_writes) >= _OWN_MAX:
            del _own_writes[next(iter(_own_writes))]
        _own_writes[_place(path)] = stamp(path)


def changed(before: Optional[dict], now: Optional[dict]) -> str:
    """'rules', 'docs' or ''. An unknown mark on either side counts as no change."""
    if not before or not now:
        return ''
    if before['rules'] != now['rules']:
        return 'rules'
    old, new = before['docs'], now['docs']
    with _lock:
        moved = [
            name
            for name in old.keys() | new.keys()
            if old.get(name) != new.get(name)
            and not (name in new and _own_writes.get(name) == new[name])
        ]
    return 'docs' if moved else ''
