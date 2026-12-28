"""The background loop: lease events, run their actions, send notices, keep leases alive."""
import asyncio
import contextlib

import webhook_notices as notices
from webhook_actions import actions_of, merge
from webhook_config import level_of, lower_level, triage_of
from webhook_deliver import Deliverer, Job, ask, result
from webhook_json import MISSING, BodyError, body_kind, loads, parse_body
from webhook_queue import CONFIG_RETRY_S, LEASE_S, LeaseLost, cancel_hook_events
from webhook_rules import evaluate, matches
from webhook_signatures import event_block
from webhook_store import ConfigError, StoreError, json_or, update
from webhook_words import detail

AI_SLOTS, PLAIN_SLOTS = 4, 8  # AI work can never take the plain slots
IDLE_S = 2  # how soon work left by another process is noticed
AHEAD = 20 * IDLE_S  # new events looked up at a time: what 20 a second bring between two rounds
STOP_S = 3
CLEAN_EVERY_S = 3600


def rules_event(event, config):
    """The verified `_event` block, rebuilt from what is stored."""
    verify = config.get("verify")
    if not event["verified_at"] or not isinstance(verify, dict):
        return None
    trace = json_or(event["trace"], {})
    form = (trace.get("event") or {}).get("signed_form") or (trace.get("verify") or {}).get("form") or ""  # the second: as an older version kept it
    return event_block(verify.get("provider"), json_or(event["headers"], {}), event["body"], event["content_type"], form)


def job_for(event, hook, then, verdict=None):
    """Everything the actions of one event need. `verdict` is given when the rules were judged just now."""
    level = lower_level(level_of(then), level_of(hook["cfg"]))
    if verdict is not None:
        doc, fields = verdict["doc"], verdict["fields"]
    else:
        fields = loads(event["fields"] or "{}")
        try:
            doc = parse_body(event["body"], event["content_type"])
        except BodyError:
            doc = MISSING
    return Job(event, hook, level, doc, fields, rules_event(event, then), body_kind(event["content_type"], event["body"]))


def judge(event, then, values=False):
    return evaluate(then.get("rules") or {}, event["body"], event["content_type"], event["hook_id"],
                    rules_event(event, then), event["source"] == "test", values)


def unmet_conditions(actions, doc, block):
    """{action id: reason} for actions whose `when` does not hold."""
    out = {}
    for action in actions.values():
        if action.get("when"):
            try:
                holds, why = matches(action["when"], None if doc is MISSING else doc, block)
            except ValueError:
                holds, why = False, ["evaluation_error"]
            if not holds:
                out[action["id"]] = why[0] if why else "filter_mismatch"
    return out


class Runner:
    def __init__(self, hub):
        self.hub, self.ledger = hub, hub.ledger
        self.deliverer = Deliverer(hub)
        self.running = {}  # event id: (task, fence, uses AI)
        self._wake = asyncio.Event()
        self._side = set()
        self._ahead = None
        self._loop_task = None
        self._stopping = False
        self._next_clean = 0
        self._chores_at = None

    def start(self):
        self._loop_task = asyncio.create_task(self._loop())

    def wake(self):
        self._wake.set()

    async def stop(self):
        """Let work in hand finish for a moment, then hand the rest back. What was already sent becomes unknown."""
        self._stopping = True  # up to Python 3.11 a cancel can get lost while the loop wakes up
        self._loop_task.cancel()
        await asyncio.gather(self._loop_task, return_exceptions=True)
        clock = asyncio.get_running_loop().time
        until = clock() + STOP_S
        while tasks := [t for t, _, _ in self.running.values()] + list(self._side):  # one that ends may start another
            _, slow = await asyncio.wait(tasks, timeout=max(0, until - clock()))
            for task in slow:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.sleep(0)  # let finished tasks take themselves off the lists
        with contextlib.suppress(StoreError):
            await self.hub.db(self.ledger.abandon)

    async def _loop(self):
        beat = 0
        clock = asyncio.get_running_loop().time
        while not self._stopping and not self.hub.closing:
            self._wake.clear()
            try:
                if self.running and clock() >= beat:
                    beat = clock() + LEASE_S / 4
                    lost = await self.hub.db(self.ledger.renew, {i: f for i, (_, f, _) in self.running.items()})
                    for event_id in lost:
                        if event_id in self.running:
                            self.running[event_id][0].cancel()
                await self._round()
            except StoreError:
                pass  # busy or full: the next round tries again, events are safe on disk
            except Exception as error:
                self.hub.log("webhook runner round failed: %s", type(error).__name__)
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._wake.wait(), IDLE_S)

    async def _round(self):
        ai = sum(1 for _, _, uses in self.running.values() if uses)
        events, waiting, notes = await self.hub.db(self._look, AI_SLOTS - ai, PLAIN_SLOTS - (len(self.running) - ai))
        for event_id, fence, uses in events:
            task = asyncio.create_task(self._handle(event_id, fence))
            self.running[event_id] = (task, fence, uses)
            task.add_done_callback(lambda t, i=event_id: (self.running.pop(i, None), self.wake()))
        for row in notes:
            self.aside(self._tell(row))
        if waiting:
            self._look_ahead()

    def _look(self, ai_slots, plain_slots):
        """Everything one round takes from the store: (events to run, is there something to judge ahead, notices to send)."""
        now = self.hub.deps.clock()
        if self._chores_at is None or not 0 <= now - self._chores_at < IDLE_S:  # rounds come with every event, these need not
            self._chores_at = now
            self._chores(now)
        events = self.ledger.claim(ai_slots, plain_slots)
        return events, self.ledger.unjudged(1), notices.claim(self.hub.store, now) if self.hub.deps.send else []

    def _chores(self, now):
        store, pick, zone = self.hub.store, self.hub.deps.pick, self.hub.zone
        self.ledger.recover()
        self.ledger.expire_approvals()
        notices.digests(store, pick, zone, now)
        notices.store_level(store, pick, zone, now)
        if now >= self._next_clean:
            self._next_clean = now + CLEAN_EVERY_S
            self.hub.clean()
        store.keep_folded()

    def aside(self, work):
        task = asyncio.create_task(work)
        self._side.add(task)
        task.add_done_callback(self._side.discard)
        return task

    # ---- judging what has to wait for its turn ----

    def _look_ahead(self):
        if not self._stopping and (self._ahead is None or self._ahead.done()):
            self._ahead = self.aside(self._judge_waiting())

    async def _judge_waiting(self):
        """Duplicates, filtered and broken events are settled now; only real work waits behind a long run."""
        with contextlib.suppress(StoreError):
            while not self._stopping:
                ids = await self.hub.db(self.ledger.unjudged, AHEAD)
                for event_id in ids:  # oldest first: the first order keeps the key
                    if self._stopping:
                        return
                    await self.hub.db(self._judge_one, event_id)
                if len(ids) < AHEAD:
                    return

    def _judge_one(self, event_id):
        try:
            event, hook, then, rows = self.ledger.load(event_id)
            if not rows and hook and hook["cfg"] is not None:
                return self._decide(event, hook, then, ahead=True)
        except StoreError:
            raise
        except Exception as error:
            self.hub.log("webhook event %s could not be judged ahead: %s", event_id, type(error).__name__)
        self.ledger.put_off(event_id)

    async def _tell(self, row):
        try:
            answer = await ask(self.hub.deps.send, {
                "text": row["text"], "web": row["web"], "brain": row["brain"], "chat_id": row["chat_id"], "key": row["dkey"],
                "viec": json_or(row["viec"], {})})
            ok, error = answer if isinstance(answer, tuple) else (bool(answer), "")
        except Exception as problem:
            ok, error = False, type(problem).__name__
        with contextlib.suppress(StoreError):
            await self.hub.db(notices.settle, self.hub.store, row, ok, error, self.hub.deps.clock())

    # ---- one event ----

    async def _handle(self, event_id, fence):
        try:
            await self._run_event(event_id, fence)
        except LeaseLost:
            pass  # another process has it, or the webhook was deleted
        except ConfigError:
            await self.hub.db(self._postpone, event_id, fence)
        except StoreError as error:
            if self.hub.closing:
                return  # not a trouble: the next start takes the event up
            self.hub.log("webhook event %s waits for the store: %s", event_id, error)
            await asyncio.sleep(1)  # the lease runs out and the event is taken up again
        except Exception as error:
            self.hub.log("webhook event %s could not be handled: %s", event_id, type(error).__name__)
            with contextlib.suppress(StoreError):
                await self.hub.db(self._postpone, event_id, fence)

    def _postpone(self, event_id, fence):
        with self.hub.store.tx() as con:
            update(con, "events", {"status": "queued", "next_at": self.hub.deps.clock() + CONFIG_RETRY_S, "lease_owner": "", "lease_until": 0},
                   "id=? AND fence=? AND status='running'", (event_id, fence))
            ended = {"ended_at": self.hub.deps.clock(), "outcome": "queued", "error": detail("run_put_off")}
            update(con, "attempts", ended, "event_id=? AND fence=?", (event_id, fence))

    def _prepare(self, event_id, fence):
        """Judge a new event, or pick an old one up where it stopped. Returns (event, hook, settings then, job, what to run first),
        or None, and whether other events can be judged now."""
        event, hook, then, rows = self.ledger.load(event_id)
        event["fence"] = fence
        if not hook:
            with self.hub.store.tx() as con:
                cancel_hook_events(con, event["hook_id"], self.hub.deps.clock())
            raise LeaseLost(event_id)
        if hook["cfg"] is None:
            raise ConfigError("saved settings are not readable")
        event["config"] = hook["cfg"]
        verdict = None
        if not rows:
            verdict = self._decide(event, hook, then)
            if not verdict:
                return None, self.ledger.unjudged(1)
        job = job_for(event, hook, then, verdict)
        return (event, hook, then, job, self.ledger.ready(event, hook, then)), self.ledger.unjudged(1)

    def _decide(self, event, hook, then, ahead=False):
        """Judge a new event and save the outcome. Returns the verdict when it runs."""
        verdict, actions = judge(event, then), actions_of(then)
        skipped = unmet_conditions(actions, verdict["doc"], rules_event(event, then))
        return verdict if self.ledger.decide(event, hook, verdict, actions, skipped, ahead) else None

    async def _run_event(self, event_id, fence):
        ready, waiting = await self.hub.db(self._prepare, event_id, fence)
        if waiting:
            self._look_ahead()
        if not ready:
            return
        event, hook, then, job, due = ready
        ai_failed, end = await self._run_actions(event, hook, then, job, due)
        status, error = end or await self.hub.db(self.ledger.conclude, event, hook)
        if ai_failed and status in ("failed", "dead", "unknown") and self.hub.deps.incident and triage_of(hook["cfg"], hook["legacy"]):
            self.aside(self._report_incident(event, hook, error))

    async def _run_actions(self, event, hook, then, job, due):
        """Run every action as soon as nothing stands in its way. Returns (did an AI run here and not succeed, how the event ended
        when that is already written)."""
        going, ai_failed = {}, False  # task: action id

        def last():  # asked when an answer is in hand
            return (hook, then) if len(going) == 1 else None
        try:
            while True:
                for row, action in due:
                    going[asyncio.create_task(self._deliver(job, row, action, last))] = row["action_id"]
                if not going:
                    return ai_failed, None
                for task in (await asyncio.wait(going, return_when=asyncio.FIRST_COMPLETED))[0]:
                    del going[task]
                    failed, end = task.result()
                    ai_failed |= failed
                    if end:
                        return ai_failed, end
                due = await self.hub.db(self.ledger.ready, event, hook, then, set(going.values()))
        except asyncio.CancelledError:
            for task in going:
                task.cancel()
            raise
        finally:  # the others may have been sent: their answers are still written down
            await asyncio.gather(*going, return_exceptions=True)

    async def _deliver(self, job, row, action, last):
        """One action from start to its saved result. Returns (was it an AI that ran and did not succeed, how the event ended)."""
        async def before(ai_config, request_sha):
            return await self.hub.db(lambda: self.ledger.dispatch(job.event, row, ai_config=ai_config or None, request_sha=request_sha))

        try:
            out = await self.deliverer.run(job, row, action, before)
        except (LeaseLost, StoreError, asyncio.CancelledError):
            raise
        except Exception as error:
            name = type(error).__name__  # nothing sent yet: like a receiver out of reach, it is tried again
            out = result("unknown", "internal", error=name, maybe_acted=True) if row.get("sent") else result("retry", "internal_before", error=name)
        for pause in (1, 2, 4, 8, None):  # the answer is in hand: keep trying for longer than one lease
            try:
                status, end = await self.hub.db(self.ledger.settle, job.event, row, action, out, last())
                return action["kind"] == "ai" and bool(row.get("sent")) and status in ("failed", "unknown"), end
            except StoreError:
                if pause is None:
                    raise
                await asyncio.sleep(pause)

    async def _report_incident(self, event, hook, error):
        if await self.hub.db(self.ledger.take_ai, hook, event["id"]):
            request = actions_of(hook["cfg"]).get("main", {}).get("text") or hook["name"]
            try:
                await ask(self.hub.deps.incident, {"kind": "webhook", "id": hook["id"], "brain": hook["brain"], "name": hook["name"],
                                                   "error": error, "request": request})
            except Exception as problem:
                self.hub.log("webhook incident could not be handed over: %s", type(problem).__name__)

    # ---- for the app's own tests ----

    def _busy(self):
        now = self.hub.deps.clock()
        return bool(self.hub.store.one(
            "SELECT 1 FROM events e LEFT JOIN hooks h ON h.id=e.hook_id WHERE e.status='running' OR (e.status IN ('received','queued') "
            "AND e.next_at<=? AND COALESCE(h.paused,0)=0) LIMIT 1", (now,)) or (self.hub.deps.send and self.hub.store.one(
                "SELECT 1 FROM notifications WHERE status='pending' AND next_at<=? LIMIT 1", (now,))))

    async def wait_idle(self, timeout):
        """True once nothing due is left. Later retries and approvals do not count as work."""
        until = asyncio.get_running_loop().time() + timeout
        while asyncio.get_running_loop().time() < until:
            if not self.running and not self._side and not await self.hub.db(self._busy):
                return True
            self.wake()
            await asyncio.sleep(0.02)
        return False


def plan(event, hook_config, verdict, snapshot=None):
    """What would run and why not, for the page: one entry per action, nothing done."""
    then = snapshot or hook_config
    actions = actions_of(then)
    skipped = unmet_conditions(actions, verdict["doc"], rules_event(event, then))
    level = level_of(then)
    out = []
    for action in actions.values():
        merged, problem = merge(then, hook_config, action["id"])
        why = verdict["reason"] or verdict["decision"] if verdict["decision"] != "run" else skipped.get(action["id"], "") or problem
        if not why and action["kind"] in ("http", "apps_script") and level != "full":
            why = "level_too_low"
        out.append({"action": action, "runs": not why, "why_not": why, "needs_approval": (merged or action)["approve"]})
    return out

