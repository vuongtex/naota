"""Save images returned by connection tools into the brain so the owner can see them in chat.

An MCP tool can reply with an `image` content block (base64 `data` and a `mimeType`): Playwright's
browser_take_screenshot does, as do chart and design tools. `mcp_client._format_result` once turned
that block into JSON text, handing the model hundreds of KB of base64 it could not view while the
chat showed nothing, so the owner never got the screenshot they had asked for (reported 2026-11-16).

While a model's tool call runs, the hub declares which brain it belongs to (`saving_to`, entered in
`mcp_hub._shaped_call`). Within that scope an image block is written to `<attachments>/tool-images/`
of the brain and swapped for a single line holding the relative path and the `![...](path)` the
chat shows inline, as `naota_generate_image` does. Anywhere else (internal callers, no brain,
unknown or damaged data) the block passes through untouched."""

import os
import re
from base64 import b64decode
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from pathlib import Path
from time import strftime
from uuid import uuid4

SUBDIR = 'tool-images'
# A full-page screenshot weighs a few MB; anything heavier is no preview.
MAX_BYTES = 25 << 20

# (vault root, tool name) of the model tool call active in this context; blank outside one.
_active = ContextVar('naota_tool_image_scope', default=('', ''))

# The bytes decide the type, never the declared mimeType. No SVG on purpose: it can carry script.
_MAGIC_PREFIXES = {
    b'\x89PNG\r\n\x1a\n': 'png',
    b'\xff\xd8\xff': 'jpg',
    b'GIF87a': 'gif',
    b'GIF89a': 'gif',
}
_ATTACHMENTS_NAME_RE = re.compile(r'^(\d+\s*[-_.]\s*)?attachments$', re.IGNORECASE)
_SLUG_JUNK_RE = re.compile(r'[^a-z0-9_-]+')
_SLUG_MAX = 60


@contextmanager
def saving_to(vault_root, tool=''):
    """Within this block a tool's image block is stored in `vault_root`; a blank root changes nothing."""
    marker = _active.set((str(vault_root or ''), str(tool or '')))
    try:
        yield
    finally:
        _active.reset(marker)


def current() -> tuple[str, str]:
    return _active.get()


def _image_type(raw: bytes) -> str:
    for magic, ext in _MAGIC_PREFIXES.items():
        if raw.startswith(magic):
            return ext
    is_webp = raw[:4] == b'RIFF' and raw[8:12] == b'WEBP'
    return 'webp' if is_webp else ''


def _attachments_folder(vault: Path) -> Path:
    """The brain's attachments folder ("attachments", "Attachments", "05 - Attachments"), as vault_paths finds it."""
    entries = []
    with suppress(OSError):
        entries = sorted(os.listdir(vault))
    matching = (vault / entry for entry in entries if _ATTACHMENTS_NAME_RE.match(entry.strip()))
    return next((folder for folder in matching if folder.is_dir()), vault / 'attachments')


def _tool_slug(tool: str) -> str:
    slug = _SLUG_JUNK_RE.sub('-', tool.lower()).strip('-')
    return slug[:_SLUG_MAX] or 'tool'


def _encoded_payload(block) -> str:
    """The base64 text of an image block that claims an image type, "" for anything else."""
    if not isinstance(block, dict) or block.get('type') != 'image':
        return ''
    declared = str(block.get('mimeType') or '').lower()
    payload = block.get('data')
    usable = declared.startswith('image/') and isinstance(payload, str)
    return payload if usable else ''


def _decoded(block) -> bytes:
    """Raw bytes of an acceptable image block; b"" when there are none or too many."""
    raw = b''
    with suppress(ValueError):  # binascii.Error is a ValueError
        raw = b64decode(''.join(_encoded_payload(block).split()), validate=True)
    return raw if len(raw) <= MAX_BYTES else b''


def _store(folder: Path, target: Path, raw: bytes) -> bool:
    """Write the image; False when the brain cannot be written, so the block stays as it was."""
    with suppress(OSError):
        os.makedirs(folder, exist_ok=True)
        target.write_bytes(raw)
        return True
    return False


def _saved_note(brain: Path, target: Path, tool: str, byte_count: int) -> str:
    relative = os.path.relpath(target, brain).replace(os.sep, '/')
    alt_text = 'screenshot' if 'screenshot' in tool.lower() else 'image'
    size_kb = max(1, byte_count // 1024)
    shown = f'put ![{alt_text}]({relative}) in your reply'
    return (
        f'[Image from this tool saved in the brain: {relative} ({size_kb} KB). The owner sees it '
        f'only if you show it: {shown}. To look at it yourself, open {target}]'
    )


def note_for(block: object) -> str | None:
    """Text that takes the place of an image block, or None to keep the block unchanged."""
    vault, tool = _active.get()
    raw = _decoded(block) if vault else b''
    ext = _image_type(raw) if raw else ''
    brain = Path(vault)
    note = None
    # Never create a brain folder that does not exist.
    if ext and brain.is_dir():
        folder = _attachments_folder(brain).joinpath(SUBDIR)
        name = f'{_tool_slug(tool)}-{strftime("%Y%m%d-%H%M%S")}-{uuid4().hex[:6]}.{ext}'
        target = folder / name
        if _store(folder, target, raw):
            note = _saved_note(brain, target, tool, len(raw))
    return note
