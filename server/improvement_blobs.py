"""Encrypted byte revisions that are kept after the short-lived evidence is cleaned away.

The native worker code imports this module from a copied set of sources, so the module-level
imports stay inside the standard library.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import stat
import tempfile
from pathlib import Path
from typing import Callable

MAX_ASSET_BYTES = 1024 * 1024
# On disk a revision is base64 plus encryption overhead; a file larger than this cannot be valid.
_STORED_LIMIT = 3 * MAX_ASSET_BYTES
_DIGEST_PATTERN = re.compile(r'[0-9a-f]{64}')
_PLAIN_TAG = 'revision-v1:'
_SEALED_TAG = 'enc:'
# FILE_ATTRIBUTE_REPARSE_POINT: Windows junctions and other reparse points carry this bit.
_REPARSE_FLAG = 0x400


class AssetUnavailable(RuntimeError):
    """A required immutable blob is missing, damaged or cannot be decrypted."""


def is_link(path: Path) -> bool:
    """True for a symlink, and on Windows for a junction or any other reparse point too."""
    details = path.lstat()
    flags = getattr(details, 'st_file_attributes', 0)
    return stat.S_ISLNK(details.st_mode) or bool(flags & _REPARSE_FLAG)


def check_ancestry(path: Path) -> None:
    """Refuse ``path`` if it or a folder above it is a link of some kind, checked from the root."""
    chain = list(reversed(path.parents))
    chain.append(path)
    for node in chain:
        if (node.exists() or node.is_symlink()) and is_link(node):
            raise AssetUnavailable('linked_asset_path')


def _digest_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class RevisionBlobs:
    """Bytes filed by SHA-256 in one folder per brain, decrypted and checked on every read."""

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
        if _DIGEST_PATTERN.fullmatch(digest) is None:
            raise AssetUnavailable('invalid_asset_hash')
        location = self.root / _digest_of(brain.encode('utf-8')) / f'{digest}.enc'
        check_ancestry(location)
        return location

    def _sealer(self) -> Callable[[str], str]:
        if self.encrypt is not None:
            return self.encrypt
        from secrets_store import encrypt_required

        return encrypt_required

    def _opener(self) -> Callable[[str], str]:
        if self.decrypt is not None:
            return self.decrypt
        from secrets_store import decrypt

        return decrypt

    def _assert_identical(self, brain: str, digest: str, content: bytes) -> None:
        if self.read(brain, digest) != content:
            raise AssetUnavailable('asset_hash_collision')

    def write(self, brain: str, content: bytes) -> str:
        if not isinstance(content, bytes) or len(content) > MAX_ASSET_BYTES:
            raise ValueError('invalid_asset_size')
        digest = _digest_of(content)
        location = self._path(brain, digest)
        if location.exists():
            self._assert_identical(brain, digest, content)
            return digest
        encoded = base64.b64encode(content).decode('ascii')
        sealed = self._sealer()(f'{_PLAIN_TAG}{encoded}')
        if not (isinstance(sealed, str) and sealed.startswith(_SEALED_TAG)):
            raise AssetUnavailable('asset_encryption_unavailable')
        location.parent.mkdir(parents=True, exist_ok=True)
        check_ancestry(location.parent)
        self._place(brain, digest, content, location, sealed)
        # Read it back once, so a revision that cannot be decrypted fails now and not later on.
        self.read(brain, digest)
        return digest

    def _place(self, brain: str, digest: str, content: bytes, target: Path, sealed: str) -> None:
        """Write ``sealed`` to a temp file next to ``target``, then move it in; no temp remains."""
        fd, temp_name = tempfile.mkstemp(prefix='.write-', dir=target.parent)
        try:
            with os.fdopen(fd, 'w', encoding='ascii', newline='\n') as stream:
                stream.write(sealed)
                stream.flush()
                os.fsync(stream.fileno())
            self._replace_or_accept(temp_name, brain, digest, content, target)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def _replace_or_accept(self, temp_name, brain, digest, content, target) -> None:
        try:
            os.replace(temp_name, target)
        except PermissionError:
            # Windows can refuse the replace while another writer or reader holds the finished
            # file open. That file is accepted only once proven identical; if none exists, fail.
            if not target.exists():
                raise
            self._assert_identical(brain, digest, content)

    def read(self, brain: str, digest: str) -> bytes:
        location = self._path(brain, digest)
        try:
            return self._load(location, digest)
        except (OSError, ValueError, UnicodeError) as error:
            raise AssetUnavailable('asset_unavailable') from error

    def _load(self, target: Path, digest: str) -> bytes:
        if not target.is_file() or target.stat().st_size > _STORED_LIMIT:
            raise AssetUnavailable('asset_missing_or_oversized')
        sealed = target.read_text(encoding='ascii')
        if not sealed.startswith(_SEALED_TAG):
            raise AssetUnavailable('asset_not_encrypted')
        opened = self._opener()(sealed)
        if not (isinstance(opened, str) and opened.startswith(_PLAIN_TAG)):
            raise AssetUnavailable('asset_decryption_failed')
        content = base64.b64decode(opened[len(_PLAIN_TAG) :], validate=True)
        if len(content) > MAX_ASSET_BYTES or _digest_of(content) != digest:
            raise AssetUnavailable('asset_integrity_failed')
        return content
