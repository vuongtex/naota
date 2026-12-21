"""CLI connection profiles: read and write ~/.naota/config.json, with environment variables on top.

Why the environment wins: CI, Docker and background scripts have no decent place to mount a
config file. `NAOTA_URL` plus `NAOTA_TOKEN` is a way in that needs no saved state.
"""

import json
import os
from pathlib import Path

DUONG_DAN = Path(os.path.expanduser("~")) / ".naota" / "config.json"

# Environment variable -> profile field it overrides.
_ENV_FIELDS = (("NAOTA_URL", "url"), ("NAOTA_TOKEN", "token"), ("NAOTA_BRAIN", "brain"))


def _doc() -> dict:
    try:
        if not DUONG_DAN.is_file():
            return {}
        saved = json.loads(DUONG_DAN.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return saved if isinstance(saved, dict) else {}


def _ghi(d: dict):
    DUONG_DAN.parent.mkdir(parents=True, exist_ok=True)
    DUONG_DAN.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    # The file holds a token as strong as a signed-in session. Mode 600 is the difference
    # between "only I can read it" and "every account on this machine can".
    try:
        os.chmod(DUONG_DAN, 0o600)
    except Exception:
        pass


def ho_so(ten: str = "") -> dict:
    """The profile in use: {url, token, brain, ten}. Environment variables BEAT the file."""
    saved = _doc()
    name = ten or os.getenv("NAOTA_PROFILE") or saved.get("default") or ""
    profile = dict((saved.get("profiles") or {}).get(name) or {})
    for var, field in _ENV_FIELDS:
        if os.getenv(var):
            profile[field] = os.environ[var]
    profile["ten"] = name
    profile["url"] = (profile.get("url") or "").rstrip("/")
    return profile


def luu(ten: str, url: str, token: str, brain: str = "", dat_mac_dinh: bool = True):
    saved = _doc()
    entry = {"url": (url or "").rstrip("/"), "token": token or "", "brain": brain or ""}
    saved.setdefault("profiles", {})[ten] = entry
    if dat_mac_dinh or not saved.get("default"):
        saved["default"] = ten
    _ghi(saved)


def danh_sach() -> dict:
    saved = _doc()
    return {"default": saved.get("default") or "", "profiles": saved.get("profiles") or {}}
