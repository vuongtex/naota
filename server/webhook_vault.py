"""The vault for secrets that must be used again: signing keys and outgoing headers."""
import base64
import binascii
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import threading
import time

from webhook_files import FileLock, private, read_whole, write_whole

ENV_KEY = "NAOTA_WH_MASTER_KEY"
LOCK_WAIT_S = 5  # same patience as the event store


class VaultError(Exception):
    """Text says what is broken and never contains a secret."""


def _decode(text, size, what):
    try:
        raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise VaultError(f"{what} is not valid base64") from None
    if size and len(raw) != size:
        raise VaultError(f"{what} must be {size} bytes")
    return raw


def own_name(box, hook_id):
    """The vault name a setting points at, or '' when it is not this webhook's own."""
    name = box.get("$secret") if isinstance(box, dict) else None
    return name if isinstance(name, str) and hook_id and name.startswith(hook_id + "/") else ""


class Vault:
    def __init__(self, folder, write_file=write_whole, clock=time.time):
        self.folder = folder
        self.path = os.path.join(folder, "webhook_secrets.json")
        self.keys_path = os.path.join(folder, "webhook_keys.json")
        self._write_file = write_file
        self._clock = clock
        self._thread_lock = threading.RLock()

    def _json(self, path, what):
        raw = read_whole(path)
        if raw is None:
            return None
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise VaultError(f"{what} is damaged")
        return data

    def _items(self):
        data = self._json(self.path, "webhook_secrets.json")
        if data is None:
            return {}
        if not isinstance(data.get("items"), dict):
            raise VaultError("webhook_secrets.json is damaged")
        return data["items"]

    def _keys(self):
        """(active key id or '', {id: key bytes})."""
        data = self._json(self.keys_path, "webhook_keys.json") or {}
        stored = data.get("keys") or {}
        if not isinstance(stored, dict):
            raise VaultError("webhook_keys.json is damaged")
        keys = {kid: _decode(text, 32, "a key in webhook_keys.json") for kid, text in stored.items()}
        active = data.get("active") or ""
        if active and active not in keys:
            raise VaultError("webhook_keys.json is damaged")
        if os.environ.get(ENV_KEY):
            keys["env"] = _decode(os.environ[ENV_KEY].strip(), 32, ENV_KEY)
            active = "env"
        return active, keys

    def _save(self, path, data):
        self._write_file(path, json.dumps(data, indent=1))
        private(path)

    def _save_keys(self, active, keys):
        self._save(self.keys_path, {
            "active": active, "keys": {k: base64.b64encode(v).decode() for k, v in keys.items() if k != "env"}})

    @staticmethod
    def _cipher(key):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(key)

    def _open(self, name, item, keys):
        key = keys.get(item.get("kid")) if isinstance(item, dict) else None
        if key is None:
            raise VaultError(f"the master key for {name} is missing")
        try:
            sealed = _decode(item["c"], 0, name)
            return self._cipher(key).decrypt(_decode(item["n"], 12, name), sealed, name.encode()).decode("utf-8")
        except VaultError:
            raise
        except Exception:
            raise VaultError(f"{name} cannot be opened") from None

    def _seal(self, name, value, kid, key):
        nonce = secrets.token_bytes(12)
        sealed = self._cipher(key).encrypt(nonce, value.encode("utf-8"), name.encode())
        return {"kid": kid, "n": base64.b64encode(nonce).decode(), "c": base64.b64encode(sealed).decode(),
                "at": int(self._clock())}

    def get(self, name):
        items = self._items()
        if name not in items:
            raise VaultError(f"{name} is not in the vault")
        return self._open(name, items[name], self._keys()[1])

    def own(self, box, hook_id):
        """The secret behind a setting of this webhook. Another webhook's name counts as no key at all."""
        name = own_name(box, hook_id)
        if not name:
            raise VaultError("the key is not in the vault under this webhook")
        return self.get(name)

    def fingerprint(self, text):
        """A name for a secret that says nothing about it, equal for equal secrets."""
        active, keys = self._keys()
        if not active:
            raise VaultError("webhook_keys.json is missing")
        return hmac.new(keys[active], text.encode("utf-8"), hashlib.sha256).hexdigest()

    @contextlib.contextmanager
    def _locked(self):
        with self._thread_lock:
            os.makedirs(self.folder, exist_ok=True)
            lock = FileLock(os.path.join(self.folder, "webhook_secrets.lock"))
            if not lock.acquire(LOCK_WAIT_S):
                raise VaultError("the vault is busy")
            try:
                yield
            finally:
                lock.release()

    @contextlib.contextmanager
    def change(self):
        """Change secrets together with whatever the caller saves inside the block.

        The block gets a Batch. Its secrets are on disk when `commit()` returns;
        an exception afterwards puts the previous content back.
        """
        with self._locked():
            batch = Batch(self)
            try:
                yield batch
                batch.commit()
            except BaseException:
                batch.undo()
                raise

    def rotate(self):
        """Seal every item again with a new master key; each step leaves every item readable."""
        with self._locked():
            if os.environ.get(ENV_KEY):
                raise VaultError(f"the master key comes from {ENV_KEY}; change it there")
            items = self._items()
            active, keys = self._keys()
            if not items and not active:
                return 0
            opened = {name: self._open(name, item, keys) for name, item in items.items()}
            kid = "k" + secrets.token_hex(4)
            keys[kid] = secrets.token_bytes(32)
            self._save_keys(kid, keys)
            sealed = {name: self._seal(name, value, kid, keys[kid]) for name, value in opened.items()}
            self._save(self.path, {"v": 1, "items": sealed})
            self._save_keys(kid, {kid: keys[kid]})
            return len(sealed)


class Batch:
    def __init__(self, vault):
        self._vault = vault
        self._before = None
        self._put, self._drop = {}, set()

    def get(self, name):
        return self._put[name] if name in self._put else self._vault.get(name)

    def names(self):
        return list(self._vault._items())

    def put(self, name, value):
        if not name or any(c.isspace() for c in name):
            raise VaultError("a secret name cannot contain spaces")
        self._put[name] = value
        self._drop.discard(name)

    def drop(self, name):
        self._put.pop(name, None)
        self._drop.add(name)

    def commit(self):
        """Write what is staged. Safe to call more than once."""
        if not self._put and not self._drop:
            return
        vault = self._vault
        items = vault._items()
        fresh = {k: v for k, v in items.items() if k not in self._drop}
        if self._put:
            active, keys = vault._keys()
            if not active:
                if items:
                    raise VaultError("webhook_keys.json is missing while the vault still holds secrets")
                active = "k" + secrets.token_hex(4)
                keys = {active: secrets.token_bytes(32)}
                vault._save_keys(active, keys)
            for name, value in self._put.items():
                fresh[name] = vault._seal(name, value, active, keys[active])
        if fresh != items:
            if self._before is None:
                self._before = items
            vault._save(vault.path, {"v": 1, "items": fresh})
        self._put, self._drop = {}, set()

    def undo(self):
        if self._before is not None:
            self._vault._save(self._vault.path, {"v": 1, "items": self._before})
            self._before = None
