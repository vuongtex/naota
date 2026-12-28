"""One object that owns the webhook group: store, vault, runner, and everything handed in by the app."""
import asyncio
import logging
import os
import secrets
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone

from webhook_config import AI_PER_HOUR_DEFAULT, DEFAULT_BODY_KB, zone_of
from webhook_files import FileLock, write_whole
from webhook_journal import ACK_SAMPLE
from webhook_store import StoreError

DB_THREADS = 8
READY_WAIT_S = 5  # same patience as a busy store


class Deps:
    """What the app hands in. Everything but `state_dir` may stay None: the action that needs it is then
    `blocked` with a clear reason. Functions may be plain or async."""

    NAMES = ("state_dir", "write_file", "clock", "pick", "owner_zone", "run_ai", "run_workflow", "workflow_exists", "send",
             "plugin_handler", "call_tool", "list_tools", "brain_ok", "incident", "v4_in_v6", "resolve", "transport", "base_url",
             "disk_free")

    def __init__(self, **given):
        for name in self.NAMES:
            setattr(self, name, None)
        self.write_file, self.clock, self.pick = write_whole, time.time, lambda vi, en: vi
        self.set(**given)

    def set(self, **given):
        for name, value in given.items():
            if name not in self.NAMES:
                raise TypeError(f"unknown dependency {name}")
            setattr(self, name, value)


class WebhookHub:
    default_body_kb = DEFAULT_BODY_KB
    default_ai_per_hour = AI_PER_HOUR_DEFAULT

    def __init__(self, **deps):
        self.deps = Deps(**deps)
        self.store = self.vault = self.ledger = self.runner = None
        self.zone = timezone.utc
        self.ack_ms = deque(maxlen=ACK_SAMPLE)
        self.ai_seconds, self.tool_seconds, self.plugin_seconds = _seconds()
        self.log = logging.getLogger("naota.webhook").warning
        self._opening = threading.Lock()
        self._slot = None
        self._folder = None
        self._pools = {}
        self._later = None
        self.closing = False
        self.plugin_calls = set()  # delivery ids whose plugin call has not really ended

    def attach(self, **deps):
        """Hand in more parts at any time, also before the runner starts."""
        self.deps.set(**deps)

    # ---- opening ----

    def open(self):
        """Open the store in this folder, importing older data. Safe to call often; raises StoreError."""
        folder = str(self.deps.state_dir())
        if self.store and folder == self._folder:
            return self.store
        if not self._opening.acquire(timeout=READY_WAIT_S):
            raise StoreError("store_busy")
        try:
            if self.store and folder == self._folder:
                return self.store
            self._close_store(in_use=True)
            self._open_folder(folder)
        finally:
            self._opening.release()
        return self.store

    def _open_folder(self, folder):
        from webhook_legacy import import_file, move_plain_secrets
        from webhook_queue import Ledger
        from webhook_rollback import SERVER_SLOTS, slot_path
        from webhook_store import Store
        from webhook_vault import Vault, VaultError
        store = Store(folder, lambda: self.deps.clock(), self.deps.disk_free)
        slot = None
        try:
            store.open()
            vault = Vault(folder, self.deps.write_file, lambda: self.deps.clock())
            try:
                import_file(store, vault, self.deps.write_file)
                move_plain_secrets(store, vault)
            except VaultError as error:
                if os.path.exists(os.path.join(folder, "webhooks.json")) and not store.meta("hooks_migrated"):
                    raise StoreError("store_unavailable", str(error)) from None
                self.log("webhook secrets were not moved into the vault: %s", error)
            for number in range(SERVER_SLOTS):
                lock = FileLock(slot_path(folder, number))
                if lock.try_acquire():
                    slot = lock
                    break
            place = f"s{number}-" if slot else "x-"  # without a slot, only the lease time tells that this one died
            owner = place + secrets.token_hex(4)
            ledger = Ledger(store, lambda vi, en: self.deps.pick(vi, en), owner)
            if slot:  # holding slot n proves that every earlier holder of slot n is dead
                ledger.recover(dead_owner=place)
        except BaseException as error:
            store.close()
            if slot:
                slot.release()
            if isinstance(error, OSError):
                raise StoreError("store_unavailable", type(error).__name__) from None
            raise
        self.vault, self.ledger, self._slot, self._folder, self.store = vault, ledger, slot, folder, store

    def _close_store(self, in_use=False):
        """`in_use`: other threads may be reading, so their connections close by themselves when those are done."""
        if self.store and not in_use:
            self.store.close()
        if self._slot:
            self._slot.release()
        self.store = self._slot = self._folder = None

    async def db(self, fn, *args, lane="work"):
        """Run something that touches disk or keys beside the event loop. The door has its own lane:
        judging many large events never makes a sender wait. Once the app is closing this is a StoreError."""
        if self.closing:
            raise StoreError("store_unavailable", "the app is closing")
        pool = self._pools.get(lane)
        if pool is None:
            pool = self._pools[lane] = ThreadPoolExecutor(DB_THREADS, thread_name_prefix="webhook-" + lane)
        try:
            waiting = asyncio.get_running_loop().run_in_executor(pool, lambda: fn(*args))
        except RuntimeError:  # threads refuse work only when everything is ending
            self.closing = True
            raise StoreError("store_unavailable", "the app is closing") from None
        return await waiting

    async def ready(self):
        """The open store, or StoreError after a short wait."""
        if self.store and not self.closing and str(self.deps.state_dir()) == self._folder:
            return self.store
        try:
            return await asyncio.wait_for(self.db(self.open, lane="door"), READY_WAIT_S + 1)
        except asyncio.TimeoutError:
            raise StoreError("store_unavailable", "still starting") from None

    async def owner_zone(self):
        zone = self.deps.owner_zone
        if callable(zone):
            from webhook_deliver import ask
            zone = await ask(zone)
        self.zone = (zone_of(zone) if isinstance(zone, str) else zone) or timezone.utc
        return self.zone

    # ---- life ----

    async def start(self):
        """Open and begin working. A damaged file does not stop the app: doors answer 503 and opening is tried again."""
        from webhook_runner import Runner
        self.closing = False
        await self.owner_zone()
        try:
            await self.ready()
        except StoreError as error:
            self.log("webhook store could not be opened: %s", error)
            self._later = asyncio.create_task(self._start_later())
            return False
        self.runner = Runner(self)
        self.runner.start()
        return True

    async def _start_later(self):
        pause = 0.25  # Windows may hold the files of a process that just died for a moment
        while True:
            await asyncio.sleep(pause)
            pause = min(READY_WAIT_S, pause * 2)
            try:
                await self.ready()
            except StoreError:
                continue
            from webhook_runner import Runner
            self.runner = Runner(self)
            self.runner.start()
            return

    async def stop(self):
        if self._later:
            self._later.cancel()
            await asyncio.gather(self._later, return_exceptions=True)
            self._later = None
        if self.runner:
            await self.runner.stop()
            self.runner = None
        self.closing = True
        pools, self._pools = list(self._pools.values()), {}

        def close():
            for pool in pools:
                pool.shutdown(wait=True)  # SQLite must not be closed under a thread that is still using it
            self._close_store()
        await asyncio.get_running_loop().run_in_executor(None, close)

    def wake(self):
        if self.runner:
            self.runner.wake()

    async def wait_idle(self, timeout=30):
        until = time.monotonic() + timeout
        while not self.runner and time.monotonic() < until:
            await asyncio.sleep(0.05)
        return bool(self.runner) and await self.runner.wait_idle(max(0.0, until - time.monotonic()))

    def clean(self):
        from webhook_journal import clean
        clean(self.store, self.deps.clock())


def _seconds():
    from webhook_deliver import AI_S, PLUGIN_S, TOOL_S
    return AI_S, TOOL_S, PLUGIN_S
