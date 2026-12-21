"""Encrypted revisions of bytes that outlive the short-lived evidence they came with.

The native worker imports this module from a copied set of sources, which is why everything it
imports at module level comes from the standard library.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Callable

MAX_ASSET_BYTES = 1024 * 1024
# A stored revision is base64 plus the encryption overhead, so a bigger file cannot be valid.
_STORED_LIMIT = 3 * MAX_ASSET_BYTES
_DIGEST_PATTERN = re.compile(r'[0-9a-f]{64}')
_PLAIN_TAG = 'revision-v1:'
_SEALED_TAG = 'enc:'
# FILE_ATTRIBUTE_REPARSE_POINT, the bit Windows sets on junctions and other reparse points.
_REPARSE_FLAG = 0x400
# What a failed read of a stored revision may raise before it is reported as unavailable.
_READ_FAILURES = (OSError, ValueError, UnicodeError)


class AssetUnavailable(RuntimeError):
    """A required immutable blob is missing, damaged or cannot be decrypted."""


def is_link(path: Path) -> bool:
    """True for a symlink and, on Windows, also for a junction or any other reparse point."""
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode):
        return True
    return bool(getattr(info, 'st_file_attributes', 0) & _REPARSE_FLAG)


def check_ancestry(path: Path) -> None:
    """Reject ``path`` when it, or any folder above it, is a link; walked from the root down."""
    for step in [*reversed(path.parents), path]:
        present = step.exists() or step.is_symlink()
        if present and is_link(step):
            raise AssetUnavailable('linked_asset_path')


def _digest_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _remove_leftover(name: str) -> None:
    if os.path.exists(name):
        os.unlink(name)


class RevisionBlobs:
    """Bytes stored under their SHA-256 in a folder per brain, decrypted and verified on each read."""

    def __init__(
        self,
        root: Path,
        encrypt: Callable[[str], str] | None = None,
        decrypt: Callable[[str], str] | None = None,
    ):
        self.root = Path(root).absolute()
        self.encrypt = encrypt
        self.decrypt = decrypt

    def _path(self, brain: str, digest: str) -> Path:
        if not _DIGEST_PATTERN.fullmatch(digest):
            raise AssetUnavailable('invalid_asset_hash')
        folder = self.root / _digest_of(brain.encode('utf-8'))
        target = folder / f'{digest}.enc'
        check_ancestry(target)
        return target

    @staticmethod
    def _secrets(name: str) -> Callable[[str], str]:
        import secrets_store

        return getattr(secrets_store, name)

    def _sealer(self) -> Callable[[str], str]:
        return self._secrets('encrypt_required') if self.encrypt is None else self.encrypt

    def _opener(self) -> Callable[[str], str]:
        return self._secrets('decrypt') if self.decrypt is None else self.decrypt

    def _assert_identical(self, brain: str, digest: str, content: bytes) -> None:
        stored = self.read(brain, digest)
        if stored != content:
            raise AssetUnavailable('asset_hash_collision')

    def write(self, brain: str, content: bytes) -> str:
        sized = isinstance(content, bytes) and len(content) <= MAX_ASSET_BYTES
        if not sized:
            raise ValueError('invalid_asset_size')
        digest = _digest_of(content)
        target = self._path(brain, digest)
        if target.exists():
            self._assert_identical(brain, digest, content)
        else:
            self._store_new(brain, digest, content, target)
        return digest

    def _store_new(self, brain: str, digest: str, content: bytes, target: Path) -> None:
        payload = _PLAIN_TAG + base64.b64encode(content).decode('ascii')
        sealed = self._sealer()(payload)
        if not isinstance(sealed, str) or not sealed.startswith(_SEALED_TAG):
            raise AssetUnavailable('asset_encryption_unavailable')
        target.parent.mkdir(parents=True, exist_ok=True)
        check_ancestry(target.parent)
        self._place(brain, digest, content, target, sealed)
        # One read back now, so a revision that will not decrypt fails here rather than later.
        self.read(brain, digest)

    def _place(self, brain: str, digest: str, content: bytes, target: Path, sealed: str) -> None:
        """Write ``sealed`` into a temp file beside ``target`` and move it in; no temp is left."""
        handle, staged = tempfile.mkstemp(prefix='.write-', dir=target.parent)
        with contextlib.ExitStack() as cleanup:
            cleanup.callback(_remove_leftover, staged)
            with os.fdopen(handle, 'w', encoding='ascii', newline='\n') as out:
                out.write(sealed)
                out.flush()
                os.fsync(out.fileno())
            self._replace_or_accept(staged, brain, digest, content, target)

    def _replace_or_accept(self, temp_name, brain, digest, content, target) -> None:
        try:
            os.replace(temp_name, target)
        except PermissionError:
            # Windows may refuse the replace while another writer or reader has the finished file
            # open. That file is taken only after it proves identical; when there is none, fail.
            if not target.exists():
                raise
            self._assert_identical(brain, digest, content)

    def read(self, brain: str, digest: str) -> bytes:
        target = self._path(brain, digest)
        try:
            return self._load(target, digest)
        except _READ_FAILURES as exc:
            raise AssetUnavailable('asset_unavailable') from exc

    def _load(self, target: Path, digest: str) -> bytes:
        if not target.is_file() or target.stat().st_size > _STORED_LIMIT:
            raise AssetUnavailable('asset_missing_or_oversized')
        sealed = target.read_text(encoding='ascii')
        if not sealed.startswith(_SEALED_TAG):
            raise AssetUnavailable('asset_not_encrypted')
        opened = self._opener()(sealed)
        if not isinstance(opened, str) or not opened.startswith(_PLAIN_TAG):
            raise AssetUnavailable('asset_decryption_failed')
        content = base64.b64decode(opened[len(_PLAIN_TAG) :], validate=True)
        if len(content) > MAX_ASSET_BYTES or _digest_of(content) != digest:
            raise AssetUnavailable('asset_integrity_failed')
        return content
