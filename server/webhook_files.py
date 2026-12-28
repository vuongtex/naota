"""Small file helpers: private whole-file writes and locks the system frees when a process dies."""
import os
import secrets
import time

try:
    import fcntl
except ImportError:
    fcntl = None
    import msvcrt


def private(path):
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass  # not every file system keeps permissions


def patiently(fn, *args):
    """Windows refuses to touch a file another process holds open for an instant."""
    for wait in (0.01, 0.03, 0.1, 0.3, 0.6):
        try:
            return fn(*args)
        except PermissionError:
            time.sleep(wait)
    return fn(*args)


def write_whole(path, data):
    """Replace a file so readers see the old or the new content, never half of it."""
    data = data.encode("utf-8") if isinstance(data, str) else data
    temp = f"{path}.{secrets.token_hex(4)}.tmp"
    handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        patiently(os.replace, temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def read_whole(path):
    """Bytes of a file, or None when it does not exist."""
    def read():
        with open(path, "rb") as source:
            return source.read()
    try:
        return patiently(read)
    except FileNotFoundError:
        return None


class FileLock:
    """An exclusive lock between processes; also between two handles of one process."""

    def __init__(self, path):
        self.path = path
        self._file = None

    def try_acquire(self, create=True):
        try:
            handle = os.open(self.path, os.O_RDWR | (os.O_CREAT if create else 0), 0o600)
        except FileNotFoundError:
            return False
        try:
            if fcntl:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                msvcrt.locking(handle, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(handle)
            return False
        self._file = handle
        return True

    def acquire(self, timeout):
        until = time.monotonic() + timeout
        while not self.try_acquire():
            if time.monotonic() > until:
                return False
            time.sleep(0.01)
        return True

    def release(self):
        if self._file is not None:
            if not fcntl:
                try:
                    os.lseek(self._file, 0, os.SEEK_SET)
                    msvcrt.locking(self._file, msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            os.close(self._file)
            self._file = None
