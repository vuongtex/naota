"""Picking a model for an assistant, running it once, and reading what comes back.

Used by team turns, and by the other units that need a text-only answer (the judge,
an assistant looking around or reviewing itself) without a team turn.
"""

import asyncio
import shutil
import tempfile
import time
from collections import deque
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from typing import Any

from team_kit import env_number

SUBSCRIPTIONS = frozenset(("antigravity-cli", "anthropic-cli", "grok-cli", "openai-oauth"))
NO_TEXT_ONLY = frozenset(("antigravity-cli", "grok-cli"))


def slot_limits():
    return {"cli": env_number("NAOTA_TEAM_CLI_SLOTS", 3, 1, 64), "api": env_number("NAOTA_TEAM_API_SLOTS", 6, 1, 64),
            "tools": env_number("NAOTA_TEAM_TOOL_SLOTS", 3, 1, 64)}


def timeout_s(replying):
    name, least = ("NAOTA_TEAM_TURN_TIMEOUT", 30) if replying else ("NAOTA_TEAM_STEP_TIMEOUT", 60)
    value = env_number(name, 0, 0, 10 ** 9)
    return max(least, value) if value > 0 else None


class SlotGate:
    """First come, first served places per key."""

    def __init__(self):
        self._used, self._queues = {}, {}

    @asynccontextmanager
    async def hold(self, key, limit):
        queue = self._queues.setdefault(key, deque())
        if queue or self._used.get(key, 0) >= limit:
            ticket = asyncio.get_running_loop().create_future()
            queue.append(ticket)
            try:
                await ticket
            except asyncio.CancelledError:
                if ticket.done() and not ticket.cancelled():
                    self._leave(key)  # the place was handed over just before the cut
                raise
        else:
            self._used[key] = self._used.get(key, 0) + 1
        try:
            yield
        finally:
            self._leave(key)

    def _leave(self, key):
        queue = self._queues[key]
        while queue:
            ticket = queue.popleft()
            if not ticket.done():
                ticket.set_result(None)  # the place passes on, so the count stays
                return
        self._used[key] -= 1


@dataclass
class Choice:
    provider: str
    model: str
    effort: str = ""
    notes: list = field(default_factory=list)


@dataclass
class Answer:
    ok: bool = False
    text: str = ""
    kind: str = ""
    error: str = ""
    touched: bool = False
    provider: str = ""
    model: str = ""
    tools: Any = 0
    tokens_in: Any = None
    tokens_out: Any = None
    cost_usd: Any = None
    limit: Any = None
    race: bool = False
    cut: bool = False
    notes: list = field(default_factory=list)


class Reader:
    """Folds a runner's events into one answer."""

    def __init__(self):
        self.text, self.final, self.errors = [], None, []
        self.calls = self.results = 0
        self.total, self.each = None, []

    def feed(self, event):
        kind = event.get("type")
        if kind == "text":
            self.text.append(str(event.get("content") or ""))
        elif kind == "final":
            self.final = event
        elif kind == "usage":
            if "input_tokens" in event or "output_tokens" in event:
                self.total = (event.get("input_tokens"), event.get("output_tokens"))
            else:
                self.each.append((event.get("input"), event.get("output")))
        elif kind in ("tool_call", "tool_use"):
            self.calls += 1
        elif kind == "tool_result":
            self.results += 1
        elif kind == "error" and not event.get("resume_failed"):
            self.errors.append(event)

    @property
    def tools(self):
        return max(self.calls, self.results)

    def tokens(self):
        if self.total:
            return self.total
        if self.each:
            return tuple(None if None in side else sum(side) for side in zip(*self.each))
        final = self.final or {}
        return final.get("tokens_in"), final.get("tokens_out")

    def spent(self):
        """Only the numbers reported so far, for a call that was cut."""
        tokens_in, tokens_out = self.tokens()
        return Answer(tokens_in=tokens_in, tokens_out=tokens_out, cost_usd=(self.final or {}).get("cost_usd"))

    def answer(self):
        final = self.final or {}
        said = str(final.get("content") or "")
        body = said if said.strip() else "".join(self.text)
        race = any(e.get("auth_refresh_race") for e in [final, *self.errors])
        signed_out = race or any(e.get("subtype") == "auth" for e in [final, *self.errors])
        failed = bool(self.errors or final.get("is_error") or signed_out or not self.final or not body.strip())
        told = [str(e.get("content") or "").strip() for e in self.errors] + ([said.strip()] if final.get("is_error") or signed_out else [])
        tokens_in, tokens_out = self.tokens()
        return Answer(ok=not failed, text="" if failed else body, kind="auth" if signed_out else "",
                      error=next((t for t in told if t), "") if failed else "", tokens_in=tokens_in, tokens_out=tokens_out,
                      cost_usd=final.get("cost_usd")), race


async def finish(task):
    """Wait for a task to be over, however often we are cut meanwhile."""
    cut = None
    while not task.done():
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError as exc:
            cut = exc
    if cut:
        raise cut


class ModelRunner:
    def __init__(self, kit):
        self.kit, self.ports = kit, kit.ports
        self.slots = SlotGate()

    # choosing

    def usable(self, provider, tools, own=False):
        """(can run this kind of turn now, why not). own: asked for the assistant's own model."""
        if not tools and provider in NO_TEXT_ONLY:
            return False, self.kit.say("kind_unsupported")
        try:
            ready, why = self.ports.engines.ready(provider, tools, own)
        except Exception as exc:
            return False, str(exc)
        return bool(ready), why or ""

    def shown(self, provider, model):
        return f"{self.label(provider)} {model}".strip()

    def label(self, provider):
        return self.kit.quiet("engines", "label", provider) or provider

    def choose(self, agent, tools):
        engines, notes = self.ports.engines, []
        own = agent.get("model") or ""
        own_provider = (agent.get("provider") or engines.provider_of(own)) if own else ""
        why_own = why_main = ""
        pick = None
        if own:
            ready, why_own = self.usable(own_provider, tools, own=True)
            if ready:
                pick = own_provider, own, agent.get("effort")
        main_provider, main_model = engines.main()
        if not pick:
            ready, why_main = self.usable(main_provider, tools)
            if ready:
                pick = main_provider, main_model, None if own else agent.get("effort")
        if not pick:
            for provider, model in engines.priority():
                if provider != main_provider and self.usable(provider, tools)[0]:
                    pick = provider, model, None
                    break
        # Nothing is ready: run the main model so the owner sees its own error.
        provider, model, effort = pick or (main_provider, main_model, None if own else agent.get("effort"))
        used = self.shown(provider, model)
        if own and (provider, model) != (own_provider, own):
            notes.append(self.kit.say("own_model_off", own=self.shown(own_provider, own), why=why_own, used=used))
        elif not own and pick and provider != main_provider:
            notes.append(self.kit.say("main_model_off", main=self.shown(main_provider, main_model), why=why_main, used=used))
        return Choice(provider, model, effort or self.kit.quiet("engines", "effort", provider) or "", notes)

    # running

    async def run(self, choice, system, prompt, label, *, tools=None, timeout=None, on_start=None, on_end=None, scope=None,
                  record=None, on_spent=None):
        """Run a model to its end. `tools` holds the working folder and gate, or None for a text-only turn.

        on_start(provider, model) runs right before each model call and may raise to stop it.
        on_end() runs on the loop the moment the final outcome is known.
        on_spent(answer) gets the numbers of each model call as it ends, also when the run is cut.
        """
        limits = slot_limits()
        places = "cli" if choice.provider in SUBSCRIPTIONS else "api"
        folder = self.slots.hold(("folder", tools["folder_key"]), limits["tools"]) if tools else nullcontext()
        async with folder, self.slots.hold(("provider", choice.provider), limits[places]):
            answer = await self._attempts(choice, system, prompt, label, tools, timeout, on_start, scope, record or {}, on_spent)
            if on_end:
                on_end(answer)
        return answer

    async def _attempts(self, choice, system, prompt, label, tools, timeout, on_start, scope, record, on_spent):
        kit, accounts, notes, hops = self.kit, self.ports.accounts, list(choice.notes), 0
        deadline = None
        spare = None if tools else await kit.io(tempfile.mkdtemp, prefix="naota-team-")
        try:
            while True:
                account = await kit.io(kit.quiet, "accounts", "current", choice.provider)
                try:
                    runner, extra = await kit.io(self._build, choice, system, label, tools, spare, account)
                except Exception as exc:
                    return Answer(error=str(exc) or type(exc).__name__, provider=choice.provider, model=choice.model, notes=notes)
                if on_start:
                    await on_start(choice.provider, choice.model)
                if deadline is None and timeout:
                    deadline = time.monotonic() + timeout
                began, reader = kit.now(), Reader()
                try:
                    try:
                        answer = await self._call(reader, runner, prompt + extra, label, tools is None, deadline, timeout, scope)
                    finally:
                        spent = reader.spent()
                        if on_spent and (spent.tokens_in, spent.tokens_out, spent.cost_usd) != (None, None, None):
                            on_spent(spent)
                    answer.provider, answer.model, answer.touched, answer.notes = choice.provider, choice.model, True, notes
                    following = await kit.io(self._after, choice, answer, account)
                except asyncio.CancelledError:
                    await kit.io(self._record, choice, record, "interrupted", spent, began, account)
                    raise
                await kit.io(self._record, choice, record, "ok" if answer.ok else "error", answer, began, account)
                if not following or answer.tools != 0 or hops >= (accounts.max_hops() if accounts else 0):
                    return answer
                hops += 1
                notes.append(kit.say("account_switched", old=(account or {}).get("name") or "?", new=following.get("name") or "?"))
        finally:
            if spare:
                await kit.io(shutil.rmtree, spare, ignore_errors=True)

    def _build(self, choice, system, label, tools, spare, account):
        engines = self.ports.engines
        if tools:
            runner = engines.build_tools(choice.provider, choice.model, system, label, cwd=tools["cwd"], brain=tools["brain"],
                                         mode="gated" if tools.get("gate_id") else "full", gate_id=tools.get("gate_id"),
                                         steerable=bool(tools.get("steerable")))
        else:
            runner, locked = engines.build_text(choice.provider, choice.model, system, label, cwd=spare)
            if locked is not True:
                raise RuntimeError(self.kit.say("not_locked", used=self.shown(choice.provider, choice.model)))
        if account:
            runner.set_account(account)
        extra = runner.set_effort(choice.effort) if choice.effort else ""
        return runner, f"\n\n{extra}" if isinstance(extra, str) and extra else ""

    async def _call(self, reader, runner, prompt, label, text_only, deadline, timeout, scope):
        kit = self.kit

        async def consume():
            with scope() if scope else nullcontext():
                stream = runner.run(prompt)
                try:
                    async for event in stream:
                        reader.feed(event)
                        if text_only and reader.tools:
                            break
                finally:
                    if hasattr(stream, "aclose"):
                        await stream.aclose()

        task, late = asyncio.get_running_loop().create_task(consume()), False
        try:
            left = None if deadline is None else max(0.0, deadline - time.monotonic())
            done, _ = await asyncio.wait({task}, timeout=left)
            late = not done
        finally:
            if not task.done() or (text_only and reader.tools):
                try:
                    await kit.io(kit.quiet, "engines", "stop", label)
                finally:
                    task.cancel()
                    await finish(task)
        crash = None if task.cancelled() else task.exception()
        if crash:
            reader.errors.append({"content": str(crash) or type(crash).__name__})
        elif task.cancelled() and not late:
            reader.errors.append({"content": ""})
        answer, race = reader.answer()
        answer.tools = reader.tools if getattr(runner, "reports_tools", True) else (reader.tools or None)
        if late:
            answer.ok, answer.text, answer.kind = False, "", "timeout"
            answer.error = f"{timeout / 60:g}"
        elif text_only and reader.tools:
            answer.ok, answer.text, answer.kind, answer.error = False, "", "", kit.say("tool_in_text")
        elif not answer.ok and not answer.error:
            answer.error = kit.say("no_answer")
        answer.race = race
        return answer

    def _after(self, choice, answer, account):
        """Quota and sign-in consequences. Returns the next account of the same plan, if any."""
        kit = self.kit
        if answer.ok:
            limit = kit.quiet("accounts", "printed_limit", choice.provider, answer.text)
            if limit:
                answer.ok, answer.error, answer.text = False, answer.text.strip(), ""
        elif answer.kind in ("", "auth"):
            limit = kit.quiet("accounts", "limit_of", choice.provider, answer.error) if not answer.kind else None
            if not limit and (answer.kind == "auth" or kit.quiet("accounts", "is_signed_out", choice.provider, answer.error)):
                answer.kind = "auth"
                if not answer.race:  # two processes refreshing at once does not mean the plan is signed out
                    kit.quiet("accounts", "signed_out", choice.provider, answer.error)
        else:
            limit = None
        answer.limit = limit
        if limit and account:
            return kit.quiet("accounts", "rest", choice.provider, account, limit.get("until"), answer.error)
        return None

    def _record(self, choice, record, status, answer, began, account):
        entry = dict(record, provider=choice.provider, model=choice.model, status=status, started_at=began,
                     ended_at=self.kit.now(), account=(account or {}).get("id"))
        if choice.provider in SUBSCRIPTIONS:
            entry.update(tokens_in=answer.tokens_in, tokens_out=answer.tokens_out, cost_usd=answer.cost_usd, run_only=False)
        else:
            entry.update(run_only=True)  # API models log every call themselves
        self.kit.quiet("usage", "record", entry)

    async def ask_text(self, agent, system, prompt, label, timeout=None, record=None):
        """A text-only answer outside any team turn."""
        choice = await self.kit.io(self.choose, agent, False)
        return await self.run(choice, system, prompt, label, timeout=timeout, record=record)
