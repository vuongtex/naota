"""Connection profiles of the CLI, stored in ~/.naota/config.json.

The file looks like {"default": "<name>", "profiles": {"<name>": {"url", "token", "brain"}}}.

Environment variables are read first and win over the file. A CI job, a container or a cron
script often has nowhere sensible to mount a config file, so NAOTA_URL plus NAOTA_TOKEN have to
be enough by themselves, with nothing saved on disk.
"""

import json
import os
from pathlib import Path

CONFIG_PATH = Path.home() / ".naota" / "config.json"

# Environment variable -> the profile field it replaces whenever it is set.
ENV_FIELDS = (("NAOTA_URL", "url"), ("NAOTA_TOKEN", "token"), ("NAOTA_BRAIN", "brain"))

# The file holds a token that is as good as a signed-in session, so only its owner may read or
# write it (other accounts on the same machine get nothing).
FILE_MODE = 0o600


def _read_document() -> dict:
    """What is saved, or an empty dict when there is no file or it is not a JSON object."""
    try:
        document = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return document if isinstance(document, dict) else {}


def _write_document(document: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(document, ensure_ascii=False, indent=2)
    # Create the file already private, so the token is never readable by others, not even for
    # the moment between writing and chmod. chmod still runs for a file that existed before.
    handle = os.open(str(CONFIG_PATH), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(text)
    try:
        os.chmod(CONFIG_PATH, FILE_MODE)
    except OSError:
        pass  # Windows and some mounted filesystems ignore Unix modes; the file is written anyway.


def _saved_profiles(document: dict) -> dict:
    found = document.get("profiles")
    return found if isinstance(found, dict) else {}


def active_profile(name: str = "") -> dict:
    """The profile in use as a dict with url, token, brain and name.

    Which one: `name` when given, otherwise $NAOTA_PROFILE, otherwise the saved default. Any of
    NAOTA_URL / NAOTA_TOKEN / NAOTA_BRAIN that is set then overrides the stored value.
    """
    document = _read_document()
    picked = name or os.getenv("NAOTA_PROFILE") or document.get("default") or ""
    profile = dict(_saved_profiles(document).get(picked) or {})
    for variable, field in ENV_FIELDS:
        value = os.getenv(variable)
        if value:
            profile[field] = value
    profile["url"] = (profile.get("url") or "").rstrip("/")
    profile["name"] = picked
    return profile


def save_profile(name: str, url: str, token: str, brain: str = "", make_default: bool = True):
    """Store (or replace) the profile `name`. It becomes the default when asked to, and always
    when there is no default yet."""
    document = _read_document()
    profiles = _saved_profiles(document)
    profiles[name] = {"url": (url or "").rstrip("/"), "token": token or "", "brain": brain or ""}
    document["profiles"] = profiles
    if make_default or not document.get("default"):
        document["default"] = name
    _write_document(document)


def all_profiles():
    """(name of the default profile, {name: saved profile})."""
    document = _read_document()
    return document.get("default") or "", _saved_profiles(document)
