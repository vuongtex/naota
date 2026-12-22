"""Content-addressed, encrypted byte revisions that stay readable after their evidence expires.

The native worker loads this file from a copied source set, so its module-level imports must
all be standard library; the secrets store is only imported when a default cipher is needed.
"""

from __future__ import annotations

import base64, hashlib, os, re, stat, tempfile
from collections.abc import Callable
from pathlib import Path

MAX_ASSET_BYTES = 1024 * 1024

# Base64 grows data by a third and encryption adds a little more; three times the cap is a
# ceiling no genuine stored revision reaches.
_FILE_CEILING = MAX_ASSET_BYTES * 3
_HEX64 = re.compile(r'[0-9a-f]{64}')
_INNER_PREFIX = 'revision-v1:'
_CIPHER_PREFIX = 'enc:'
# Windows marks junctions and other reparse points with FILE_ATTRIBUTE_REPARSE_POINT.
_WINDOWS_REPARSE_BIT = 0x400


class AssetUnavailable(RuntimeError):
    """A required immutable blob is missing, damaged or cannot be decrypted."""


def is_link(path: Path) -> bool:
    """Whether the path itself is a symlink or, on Windows, any reparse point such as a junction."""
    facts = path.lstat()
    reparse = getattr(facts, 'st_file_attributes', 0) & _WINDOWS_REPARSE_BIT
    return stat.S_ISLNK(facts.st_mode) or bool(reparse)


def check_ancestry(path: Path) -> None:
    """Raise AssetUnavailable when the path or any existing folder above it is a link.

    Checked top-down, starting at the filesystem root.
    """
    chain = list(path.parents)[::-1] + [path]
    for step in chain:
        if (step.exists() or step.is_symlink()) and is_link(step):
            raise AssetUnavailable('linked_asset_path')


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _default_cipher(name: str) -> Callable[[str], str]:
    import secrets_store

    return getattr(secrets_store, name)


def _wrap(content: bytes) -> str:
    return _INNER_PREFIX + base64.b64encode(content).decode('ascii')


def _unwrap(opened, digest: str) -> bytes:
    """The bytes inside a decrypted envelope, checked against size cap and expected digest."""
    if not (isinstance(opened, str) and opened.startswith(_INNER_PREFIX)):
        raise AssetUnavailable('asset_decryption_failed')
    content = base64.b64decode(opened[len(_INNER_PREFIX) :], validate=True)
    if len(content) > MAX_ASSET_BYTES or _sha256(content) != digest:
        raise AssetUnavailable('asset_integrity_failed')
    return content


def _write_staged(folder: Path, text: str) -> str:
    """Write text to a fresh, synced temp file in `folder` and return its name."""
    handle, name = tempfile.mkstemp(prefix='.write-', dir=folder)
    try:
        with os.fdopen(handle, 'w', encoding='ascii', newline='\n') as staged:
            staged.write(text)
            staged.flush()
            os.fsync(staged.fileno())
    except BaseException:
        _discard(name)
        raise
    return name


def _discard(name: str) -> None:
    if os.path.exists(name):
        os.unlink(name)


class RevisionBlobs:
    """Bytes kept under their SHA-256, one folder per brain; every read decrypts and re-verifies."""

    def __init__(
        self,
        root: Path,
        encrypt: Callable[[str], str] | None = None,
        decrypt: Callable[[str], str] | None = None,
    ):
        # Absolute so a later chdir never moves where revisions are found.
        self.root, self.encrypt, self.decrypt = Path(root).absolute(), encrypt, decrypt

    def _path(self, brain: str, digest: str) -> Path:
        """Where a revision lives; also refuses malformed digests and linked folders."""
        if not _HEX64.fullmatch(digest):
            raise AssetUnavailable('invalid_asset_hash')
        location = self.root / _sha256(brain.encode('utf-8')) / f'{digest}.enc'
        check_ancestry(location)
        return location

    def _seal(self, payload: str):
        cipher = self.encrypt if self.encrypt is not None else _default_cipher('encrypt_required')
        return cipher(payload)

    def _open(self, sealed: str):
        cipher = self.decrypt if self.decrypt is not None else _default_cipher('decrypt')
        return cipher(sealed)

    def _require_same(self, brain: str, digest: str, content: bytes) -> None:
        stored = self.read(brain, digest)
        if stored != content:
            raise AssetUnavailable('asset_hash_collision')

    def write(self, brain: str, content: bytes) -> str:
        """Store `content` (bytes, at most MAX_ASSET_BYTES) and return its digest.

        Storing the same bytes twice is a no-op once the existing copy proves identical.
        """
        fits = isinstance(content, bytes) and len(content) <= MAX_ASSET_BYTES
        if not fits:
            raise ValueError('invalid_asset_size')
        digest = _sha256(content)
        location = self._path(brain, digest)
        if location.exists():
            self._require_same(brain, digest, content)
            return digest
        sealed = self._seal(_wrap(content))
        if not (isinstance(sealed, str) and sealed.startswith(_CIPHER_PREFIX)):
            raise AssetUnavailable('asset_encryption_unavailable')
        location.parent.mkdir(parents=True, exist_ok=True)
        check_ancestry(location.parent)
        self._publish(brain, digest, content, location, sealed)
        # Read it back at once, so a revision that cannot be opened fails now and not later.
        self.read(brain, digest)
        return digest

    def _publish(self, brain: str, digest: str, content: bytes, location: Path, sealed: str):
        """Move a staged copy into place; the temp file never outlives this call."""
        staged = _write_staged(location.parent, sealed)
        try:
            os.replace(staged, location)
        except PermissionError:
            # On Windows the replace can be refused while someone else holds the finished file
            # open. Such a file is accepted only after it proves identical; with none, re-raise.
            if not location.exists():
                raise
            self._require_same(brain, digest, content)
        finally:
            _discard(staged)

    def read(self, brain: str, digest: str) -> bytes:
        """The verified bytes of a stored revision; any failure is an AssetUnavailable."""
        location = self._path(brain, digest)
        try:
            if not location.is_file() or location.stat().st_size > _FILE_CEILING:
                raise AssetUnavailable('asset_missing_or_oversized')
            sealed = location.read_text(encoding='ascii')
            if not sealed.startswith(_CIPHER_PREFIX):
                raise AssetUnavailable('asset_not_encrypted')
            return _unwrap(self._open(sealed), digest)
        except (OSError, ValueError, UnicodeError) as exc:
            raise AssetUnavailable('asset_unavailable') from exc
