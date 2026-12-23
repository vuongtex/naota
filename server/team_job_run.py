"""One job being worked on by this process: starts steps, waits, never leaves the job unattended."""

import asyncio
from collections import Counter
from dataclasses import dataclass
from typing import Any

from team_kit import log
from team_turn_store import LEASE_S

BLOCK_TRIES = 3


@dataclass
class Halt:
    """Why a job must stop once the steps already running are back."""

    kind: str
    reason: str
    revision: int
    retry: Any = None  # for auto_retry: {step_id, at, kind, attempt}


class JobRun:
    def __init__(self, service, task):
        self.service, self.kit = service, service.kit
        self.task_id, self.team_id = task["id"], task["team_id"]
        self.active, self.agents = {}, {}
        self.halt, self.lost_holds = None, Counter()
        self.wake = asyncio.Event()
        self.task = None

    async def main(self):
        kit, service = self.kit, self.service
        keeper = asyncio.get_running_loop().create_task(self._keep())
        try:
            while True:
                self.wake.clear()
                starts = await kit.io(service.advance, self)
                if starts is None:
                    break
                for step in starts:
                    self.agents[step["step_id"]] = step["agent_key"]
                    self.active[step["step_id"]] = asyncio.get_running_loop().create_task(service.do_step(self, step))
                await self._next_event()
            while self.active:
                await self._next_event()
        except asyncio.CancelledError:
            await self._cut_all()
            raise
        except Exception as exc:
            log.exception("team job %s crashed", self.task_id)
            await self._cut_all()
            await self._give_up(exc)
        finally:
            keeper.cancel()
            if service.runs.get(self.task_id) is self:
                del service.runs[self.task_id]
            service.wake()

    async def _next_event(self):
        waiter = asyncio.get_running_loop().create_task(self.wake.wait())
        try:
            await asyncio.wait({waiter, *self.active.values()}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            waiter.cancel()
        self.wake.clear()
        for step_id, task in list(self.active.items()):
            if task.done():
                del self.active[step_id], self.agents[step_id]
                if not task.cancelled() and task.exception():
                    raise task.exception()

    async def _cut_all(self):
        for task in self.active.values():
            task.cancel()
        if self.active:
            await asyncio.wait(set(self.active.values()))
        self.active.clear()

    async def _give_up(self, exc):
        for attempt in range(BLOCK_TRIES):
            try:
                return await self.kit.io(self.service.crashed, self, exc)
            except Exception:
                log.exception("stopping a crashed team job failed")
                await asyncio.sleep(1 + attempt)
        # Still failing: the sweep for orphans finds the job once the store is back.

    async def _keep(self):
        while True:
            await asyncio.sleep(LEASE_S / 3)
            try:
                if not await self.kit.io(self.kit.ports.jobs.renew, self.task_id, self.service.owner, LEASE_S):
                    self.wake.set()
            except Exception as exc:
                log.warning("renewing a team job failed: %s", exc)

    def cut(self):
        """The owner cancelled the job: stop the models now."""
        for task in self.active.values():
            task.cancel()
        self.wake.set()


class StepEffects:
    """Lets a turn hand its answer to the job inside its own commit."""

    def __init__(self, service, run, step_id):
        self.service, self.run, self.step_id = service, run, step_id

    def before_post(self, result):
        pass

    def after_post(self, result):
        return self.service.apply(self.run, self.step_id, result)
