"""A Claude turn that comes due while the container is still installing Claude Code waits for it.

On the first start of a Docker image there is no `claude` for a few minutes (docker/entrypoint.sh
downloads it). Everything that runs Claude ends in `ClaudeSDK.query`, so the wait lives there, once:
chat, bot replies, one-time reminders, Kanban jobs (also the ones an update interrupted) and loops
all get it, and none of them needs to know.

The wait is bounded (cli_autoinstall.claude_wait_s). When it runs out the turn ends with a sentence
that says what is going on, which reminders and Kanban recognise as "try again later".

Put on by `claude_cli.claude_engine`, like the other wrappers: claude_sdk_engine.py itself is pinned
by the native qualification evidence and does not change."""

from __future__ import annotations

import asyncio
import functools
import time

import cli_autoinstall

POLL_S = 2.0


def waiting(engine) -> bool:
    """True when this Claude engine cannot run yet but its Claude Code is on the way."""
    if not getattr(type(engine), '_waits_for_install', False):
        return False  # not a Claude engine
    if getattr(engine, 'trial_profile', None) is not None:
        return False  # a qualified trial names its own binary
    return cli_autoinstall.claude_missing_yet()


async def arrived(limit: float | None = None) -> bool:
    """Wait until Claude Code is there. False when the install gave up or the limit passed."""
    give_up = time.monotonic() + (cli_autoinstall.claude_wait_s() if limit is None else limit)
    while await asyncio.to_thread(cli_autoinstall.claude_missing_yet):
        if time.monotonic() >= give_up:
            return False
        await asyncio.sleep(POLL_S)
    return await asyncio.to_thread(cli_autoinstall.claude_there)


def install() -> bool:
    """Wrap ClaudeSDK.is_available and ClaudeSDK.query, once."""
    import claude_sdk_engine

    engine_class = claude_sdk_engine.ClaudeSDK
    if getattr(engine_class, '_waits_for_install', False):
        return True
    ready_now, run_now = engine_class.is_available, engine_class.query

    @functools.wraps(ready_now)
    def is_available(self) -> bool:
        return ready_now(self) or (claude_sdk_engine._SDK_OK and waiting(self))

    @functools.wraps(run_now)
    async def query(self, prompt):
        if await asyncio.to_thread(waiting, self):
            yield {'type': 'status', 'content': cli_autoinstall.waiting_text()}
            if not await arrived():
                yield {'type': 'error', 'content': cli_autoinstall.not_yet_text()}
                return
        source = run_now(self, prompt)
        try:
            async for event in source:
                yield event
        finally:
            await source.aclose()  # a stopped turn ends its `claude` now, not at garbage collection

    engine_class.is_available, engine_class.query = is_available, query
    engine_class._waits_for_install = True
    return True
