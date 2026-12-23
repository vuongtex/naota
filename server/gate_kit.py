"""Small helpers shared by the login vault and the remote tunnel."""
import os
import re
import tempfile
from pathlib import Path


class UserError(Exception):
    """A refusal the owner can act on. str() is ready to show; .en is for the AI."""

    def __init__(self, message, en=""):
        super().__init__(message)
        self.en = en or message


def phrase(words, key, **values):
    """The app's own sentence for a key. One pass, so braces inside a value stay as they are."""
    return re.sub(r"\{(\w+)\}", lambda gap: str(values.get(gap[1], gap[0])), str(words(key)))


def write_whole(path, data, mode=0o600):
    """Replace a small file completely or not at all."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data.encode("utf-8") if isinstance(data, str) else data)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def reply(body, code=200):
    # Imported here so the vault and the tunnel load without a web framework.
    from fastapi.responses import JSONResponse
    return JSONResponse(body, status_code=code, headers={"Cache-Control": "no-store"})
