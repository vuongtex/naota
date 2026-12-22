"""Saved connection profiles of the CLI, kept in ~/.naota/config.json.

Environment variables take precedence over the file. CI jobs, containers and background
scripts rarely have a good place to mount a config file, so `NAOTA_URL` with `NAOTA_TOKEN`
must be enough on their own, with nothing saved anywhere.
"""

import json
import os
from pathlib import Path

DUONG_DAN = Path(os.path.expanduser("~")) / ".naota" / "config.json"

# Which profile field each environment variable replaces when it is set.
_OVERRIDES = {"NAOTA_URL": "url", "NAOTA_TOKEN": "token", "NAOTA_BRAIN": "brain"}
# Owner read/write only: the file holds a token worth as much as a signed-in session, and this
# mode decides whether other accounts on the machine can read it.
_PRIVATE_MODE = 0o600


def _load() -> dict:
    """The saved document, or {} when it is missing, unreadable or not a JSON object."""
    try:
        if DUONG_DAN.is_file():
            parsed = json.loads(DUONG_DAN.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                return parsed
    except Exception:
        pass
    return {}


def _save(document: dict) -> None:
    DUONG_DAN.parent.mkdir(parents=True, exist_ok=True)
    DUONG_DAN.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(DUONG_DAN, _PRIVATE_MODE)
    except Exception:
        # Some filesystems (or Windows) cannot honour the mode; the file is still written.
        pass


def _trim(url) -> str:
    return (url or "").rstrip("/")


def ho_so(ten: str = "") -> dict:
    """The active profile as {url, token, brain, ten}; set environment variables BEAT the file.

    The name comes from `ten`, else NAOTA_PROFILE, else the saved default.
    """
    document = _load()
    chosen = ten or os.getenv("NAOTA_PROFILE") or document.get("default") or ""
    stored = (document.get("profiles") or {}).get(chosen) or {}
    active = dict(stored)
    active.update({field: os.environ[var] for var, field in _OVERRIDES.items() if os.getenv(var)})
    active["ten"] = chosen
    active["url"] = _trim(active.get("url"))
    return active


def luu(ten: str, url: str, token: str, brain: str = "", dat_mac_dinh: bool = True):
    """Store a profile under `ten`; it becomes the default when asked or when none exists."""
    document = _load()
    document.setdefault("profiles", {})[ten] = {
        "url": _trim(url),
        "token": token or "",
        "brain": brain or "",
    }
    if dat_mac_dinh or not document.get("default"):
        document["default"] = ten
    _save(document)


def danh_sach() -> dict:
    """Every saved profile and the name of the default one."""
    document = _load()
    return {
        "default": document.get("default") or "",
        "profiles": document.get("profiles") or {},
    }
