"""Files a web page hands over: watch the size, then move them into the brain."""
from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any

from browser_config import SLOW_FILE_SECONDS

log = logging.getLogger("naota.browser")


def _reason(error: Exception) -> str:
    """The system's own words; `strerror` leaves out the path."""
    return getattr(error, "strerror", None) or str(error) or type(error).__name__


class Files:
    def __init__(self, cdp: Any, host: Any, folder: str) -> None:
        self._cdp, self._host = cdp, host
        self._folder = os.path.join(folder, "files")
        self._context = ""
        self._running: dict[str, str] = {}  # browser's id of the download -> name
        self._tasks: set[asyncio.Task] = set()

    async def open(self, context: str) -> None:
        self._context = context
        os.makedirs(self._folder, mode=0o700, exist_ok=True)
        await self._cdp.call("Browser.setDownloadBehavior", {
            "behavior": "allowAndName", "downloadPath": self._folder, "eventsEnabled": True, "browserContextId": context})

    def begins(self, params: dict) -> None:
        self._running[params["guid"]] = str(params.get("suggestedFilename") or "")

    def moves(self, params: dict) -> None:
        guid, state = params["guid"], params.get("state")
        if guid not in self._running:
            return
        limit = self._host.config.max_download_mb
        if max(params.get("totalBytes") or 0, params.get("receivedBytes") or 0) > limit * 1048576:
            name = self._running.pop(guid)
            self._cdp.send("Browser.cancelDownload", {"guid": guid, "browserContextId": self._context})
            self._host.tell({"type": "file", "state": "too_big", "name": name, "limit_mb": limit})
            self._spawn(self._discard(guid))
        elif state == "canceled":
            self._host.tell({"type": "file", "state": "cancelled", "name": self._running.pop(guid)})
            self._spawn(self._discard(guid))
        elif state == "completed":
            self._spawn(self._keep(guid, self._running.pop(guid)))

    async def close(self) -> None:
        """What is still coming in is given up; what has arrived is still put away."""
        for name in self._running.values():
            self._host.tell({"type": "file", "state": "cancelled", "name": name})
        self._running.clear()
        if self._tasks:
            await asyncio.wait(self._tasks, timeout=SLOW_FILE_SECONDS)

    def _spawn(self, work: Any) -> None:
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _keep(self, guid: str, name: str) -> None:
        try:
            path, kept, size = await self._host.store_file(os.path.join(self._folder, guid), name)
            self._host.tell({"type": "file", "state": "saved", "name": kept, "path": path, "size": size})
        except Exception as error:
            log.warning("a download could not be kept: %s", type(error).__name__)
            self._host.tell({"type": "file", "state": "failed", "name": name, "text": self._host.pick(
                f"Không lưu được file tải về: {_reason(error)}", f"Could not save the download: {_reason(error)}")})
            await self._discard(guid)

    async def _discard(self, guid: str) -> None:
        def remove() -> None:
            until = time.monotonic() + SLOW_FILE_SECONDS  # a virus scanner may be reading it from end to end
            for name in (guid, guid + ".crdownload"):
                while os.path.exists(os.path.join(self._folder, name)) and time.monotonic() < until:
                    try:
                        os.unlink(os.path.join(self._folder, name))
                    except OSError:
                        time.sleep(0.1)

        await asyncio.to_thread(remove)
