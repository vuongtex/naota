"""Joins the self-upgrading ears (`stt_upgrade`, which knows nothing of the app) to the app.

It says where the state folder is, how to hear one clip with exactly one model
(`stt.transcribe_with`), and keeps the single upgrader of that folder for the whole server.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Optional

import stt_upgrade

# The upgrader owns stt_models.json and reads it once, so a folder never gets a second one.
_upgraders: Dict[Path, stt_upgrade.ModelUpgrader] = {}


async def _hear_one(
    provider: str, audio: bytes, file_name: str, api_key: str, model: str, language: Optional[str]
) -> dict:
    import stt  # stt imports this file

    return await stt.transcribe_with(provider, audio, file_name, api_key, model, language)


async def _read_list(url: str, headers: dict, params: dict, timeout: float) -> tuple:
    """The vendor's model list; the server log says why when it cannot be read."""
    import httpx

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            answer = await client.get(url, headers=headers, params=params)
    except Exception as exc:
        # The kind only: a refused header quotes the key.
        print(f'[stt models] {url}: {type(exc).__name__}', file=sys.stderr)
        raise
    if answer.status_code != 200:
        print(f'[stt models] {url}: HTTP {answer.status_code}', file=sys.stderr)
    return answer.status_code, answer.text


def upgrader() -> stt_upgrade.ModelUpgrader:
    import config

    folder = Path(config.STATE_DIR)
    found = _upgraders.get(folder)
    if found is None:
        found = stt_upgrade.ModelUpgrader(folder, _hear_one, http_get=_read_list)
        _upgraders[folder] = found
    return found


async def hear(
    provider: str, api_key: str, pinned: str, attempt: Callable[[str], Awaitable[dict]]
) -> Dict[str, Any]:
    """One utterance through `attempt(model)`, on the model that is right for `provider` now."""
    return await upgrader().listen(provider, api_key, pinned, attempt)
