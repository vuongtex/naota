"""Carry out one action of one event and say honestly what is known about the result."""
import asyncio
import hashlib
import inspect
import threading
from decimal import Decimal

import webhook_breaker as breaker
import webhook_net as net
from webhook_actions import DEFAULT_BODY, allowed_level, level_problem, safe_to_repeat, seconds_of
from webhook_config import LEVELS, number_of
from webhook_json import MISSING, dumps, plain
from webhook_rules import RuleError, check_schema, schema_rows
from webhook_template import MissingValue, build_prompt, fill, is_silent
from webhook_vault import VaultError
from webhook_words import detail

PLUGIN_S = 60  # imposed
PLUGIN_SLOTS = 4
TOOL_S = 150  # a little longer than the 120 s the app's own tool door waits, so that its answer still arrives
AI_S = 7200
USER_AGENT = "Naota-Webhook/1"  # imposed
# Sentences the app's tool door says; the match is a contract with it.
_TOOL_UNSURE = "ERROR: gọi tool lỗi"
_TOOL_LATER = ("vượt giới hạn tần suất", "không khởi động được")
_TOOL_CLOSED = ("bị chặn", "không tồn tại", "không có tool", "route entry")
_PLUGIN_STATUS = {"completed": "completed", "accepted": "accepted", "retryable_error": "retry", "permanent_error": "failed",
                  "unknown": "unknown", "waiting_approval": "waiting"}


def in_thread(fn, *args, done=None):
    """Run blocking code beside the loop. The thread is a daemon: code that hangs cannot hold the app open."""
    loop = asyncio.get_running_loop()
    future = loop.create_future()

    def finish(value, error):
        if done:
            done()
        if not future.done():
            future.set_exception(error) if error else future.set_result(value)

    def work():
        value = error = None
        try:
            value = fn(*args)
        except BaseException as problem:  # noqa: BLE001 - handed to the waiter
            error = problem if isinstance(problem, Exception) else RuntimeError(type(problem).__name__)
        try:
            loop.call_soon_threadsafe(finish, value, error)
        except RuntimeError:
            pass  # the loop is gone, nobody waits any more

    threading.Thread(target=work, daemon=True, name="webhook-work").start()
    return future


def is_async(fn):
    return inspect.iscoroutinefunction(fn) or inspect.iscoroutinefunction(getattr(fn, "__call__", None))


async def ask(fn, *args):
    """Call something handed in from outside, plain or async, without standing on the loop."""
    value = await fn(*args) if is_async(fn) else await in_thread(fn, *args)
    return await value if inspect.isawaitable(value) else value


def _of(thing, name, default=None):
    return thing.get(name, default) if isinstance(thing, dict) else getattr(thing, name, default)


def result(status, key, **slots):
    more = {k: slots.pop(k) for k in ("result", "receipt", "maybe_acted", "until") if k in slots}
    return {"status": status, "detail": detail(key, **slots), **more}


def _fractions_as_text(value):
    """What receivers already read: a whole number stays one, a fraction is text with the sender's own digits."""
    if isinstance(value, dict):
        return {k: _fractions_as_text(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_fractions_as_text(v) for v in value]
    return str(value) if isinstance(value, Decimal) else value


class PluginContext:
    """What a plugin may use while it handles one delivery."""

    def __init__(self, loop, call_tool, brain, level, envelope):
        self._loop, self._call, self._closed = loop, call_tool, False
        self.brain, self.level = brain, level
        self.delivery_id, self.test = envelope["delivery_id"], envelope.get("test", False)

    def _start(self, name, args):
        if self._closed:
            raise RuntimeError("this delivery is over")
        if not self._call:
            raise RuntimeError("no tools are connected")
        return asyncio.run_coroutine_threadsafe(ask(self._call, self.brain, self.level, name, args or {}), self._loop)

    def call_tool(self, name, args=None):
        return self._start(name, args).result(TOOL_S)

    async def acall_tool(self, name, args=None):
        return await asyncio.wrap_future(self._start(name, args))

    def close(self):
        self._closed = True


class Job:
    """One event being worked on: its data in the shapes actions need."""

    def __init__(self, event, hook, level, doc, fields, event_block, kind):
        self.event, self.hook, self.level, self.doc, self.fields = event, hook, level, doc, fields
        self.event_block, self.kind = event_block, kind
        self.test = event["source"] == "test"

    def meta(self, row):
        out = {"delivery_id": row["delivery_id"], "event_id": self.event["id"], "hook_id": self.event["hook_id"],
               "action_id": row["action_id"], "received_at": self.event["received_at"]}
        return {**out, "test": True} if self.test else out

    def payload(self):
        if self.doc is MISSING:
            return self.event["body"].decode("utf-8", "replace")
        return self.doc


class Deliverer:
    def __init__(self, hub):
        self.hub, self.deps = hub, hub.deps
        self._plugin_slots = {}

    async def run(self, job, row, action, before):
        """`before(ai, request_sha)` marks the delivery as sent on disk; it returns a time to wait for, or None."""
        kind = action["kind"]
        need = level_problem(action, job.level)
        if need:
            return result("blocked", "too_low", need=need)
        if kind in ("ai", "tool", "plugin") and self.deps.brain_ok and not await ask(self.deps.brain_ok, job.event["brain"]):
            return result("blocked", "brain_gone")
        if kind in ("http", "apps_script"):
            return await self._send(job, row, action, before)
        return await {"ai": self._ai, "tool": self._tool, "plugin": self._plugin}[kind](job, row, action, before)

    # ---- http and Apps Script ----

    def open_headers(self, action, hook_id):
        return {name: self.hub.vault.own(value, hook_id) if isinstance(value, dict) else str(value)
                for name, value in (action.get("headers") or {}).items()}

    def _request(self, job, row, action, own):
        """(url, headers, body bytes)."""
        meta, choice, content_type = job.meta(row), action.get("body") or DEFAULT_BODY, "application/json"
        if choice == "raw":
            body, content_type = job.event["body"], job.event["content_type"]
        elif choice == "fields":
            body = dumps({**job.fields, "_naota": meta}, spaced=True).encode()
        else:
            body = dumps({"fields": job.fields, "payload": _fractions_as_text(job.payload()), "_naota": meta}, spaced=True).encode()
        headers = {"user-agent": USER_AGENT}
        if content_type:
            headers["content-type"] = content_type
        headers.update({name.lower(): value for name, value in own.items()})
        headers.update({"idempotency-key": row["delivery_id"], "x-naota-delivery": row["delivery_id"], "x-naota-event-id": job.event["id"]})
        query = {}
        if job.test:
            headers["x-naota-test"] = "1"
            if action["kind"] == "apps_script":
                query["naota_test"] = "1"
        if action.get("delivery_ref") == "query":
            query.update(naota_delivery=row["delivery_id"], naota_event=job.event["id"])
        return net.add_query(action["url"], query) if query else action["url"], headers, body

    async def _resolve(self, host, port):
        return list(await ask(self.deps.resolve or net.system_resolve, host, port))

    async def _send(self, job, row, action, before):
        hub, now = self.hub, self.deps.clock
        def look():
            own = self.open_headers(action, job.event["hook_id"])
            key = breaker.receiver_key(action, own, hub.vault)
            off = net.outside_calls_off()
            return own, key, off, 0 if off else breaker.wait_until(hub.store, key, now())
        try:
            own, key, off, until = await hub.db(look)
        except VaultError:
            return result("blocked", "secret")
        if off:
            return result("blocked", "no_network")
        if until:
            return result("wait", "paused", until=until)
        url, headers, body = self._request(job, row, action, own)
        secrets, seconds = list(own.values()), seconds_of(action, 30 if action["kind"] == "apps_script" else 15)
        out, sick = await self._attempt(action, row, url, headers, body, seconds, secrets, before)
        await hub.db(breaker.report, hub.store, self.deps.pick, key, None if sick is None else not sick, now(), job.hook,
                     job.event["id"], action["id"], out["detail"])
        return out

    async def _attempt(self, action, row, url, headers, body, seconds, secrets, before):
        """(outcome, is the receiver sick: True, False, or None when this says nothing about it)."""
        script, safe = action["kind"] == "apps_script", safe_to_repeat(action)
        private = action.get("allow_private") is True
        try:
            addresses = await net.addresses_for(url, private, self._resolve, self.deps.v4_in_v6)
            await before(False, hashlib.sha256(body).hexdigest())
            reply = await net.call("POST", url, addresses, headers, body, seconds, self.deps.transport)
        except net.NotSent as problem:
            return {"status": problem.status, "detail": problem.text}, True if problem.status == "retry" else None
        except net.Broken as problem:
            if not problem.sent:
                return result("retry", "not_reached"), True
            key, slots = ("timeout", {"seconds": round(seconds)}) if problem.kind == "timeout" else ("cut_off", {})
            return result("retry" if safe else "unknown", key, maybe_acted=True, **slots), True
        if not script or reply.status in (401, 403, 429) or reply.status >= 400:
            out = net.read_http(reply, safe, self.deps.clock(), secrets)
            if reply.status in (401, 403, 429):
                return out, None  # it is up, and these have their own handling: not a broken receiver
            return out, reply.status >= 500
        return await self._script_receipt(reply, row, seconds, secrets, private), False

    async def _script_receipt(self, reply, row, seconds, secrets, private):
        """Apps Script answers by sending the reader to a second address. Only Google's own is followed, once, bare."""
        if not 300 <= reply.status < 400:
            return net.read_script(reply, row["delivery_id"], secrets)
        place = reply.headers.get("location", "")
        try:
            parts = net.urlsplit(place)
            host = parts.hostname if parts.scheme == "https" and parts.port in (None, 443) else None
        except ValueError:
            host = None
        if host == "accounts.google.com":
            return {**result("blocked", "script_login"), "http_status": reply.status}
        if host != "script.googleusercontent.com":
            return {**result("unknown", "http_redirect", code=reply.status, maybe_acted=True), "http_status": reply.status}
        try:
            addresses = await net.addresses_for(place, False, self._resolve, self.deps.v4_in_v6)
            receipt = await net.call("GET", place, addresses, {}, None, seconds, self.deps.transport)
        except (net.NotSent, net.Broken):
            return result("unknown", "script_lost", maybe_acted=True)
        return net.read_script(receipt, row["delivery_id"], secrets, followed=True)

    # ---- AI ----

    async def _ai(self, job, row, action, before):
        config, deps = job.hook["cfg"], self.deps
        flow = action["target"] == "workflow"
        if not (deps.run_workflow if flow else deps.run_ai):
            return result("blocked", "not_connected")
        if not number_of(config, "ai_per_hour"):
            return result("blocked", "ai_zero")
        if flow and deps.workflow_exists and not await ask(deps.workflow_exists, job.event["brain"], action["workflow"]):
            return result("blocked", "workflow_gone", name=action["workflow"])
        zone = await self.hub.owner_zone()
        prompt = build_prompt(action["text"], hook_name=job.hook["name"], received_at=job.event["received_at"], zone=zone,
                              event_id=job.event["id"], delivery_id=row["delivery_id"], fields=job.fields, doc=job.doc,
                              body=job.event["body"], kind=job.kind)
        until = await before(config, "")
        if until:
            return result("wait", "ai_limit", until=until)
        waiting = False
        try:
            if flow:
                call = ask(deps.run_workflow, job.event["brain"], action["workflow"], prompt, job.level)
                text, error, waiting = await asyncio.wait_for(call, self.hub.ai_seconds)
            else:
                text, error = await asyncio.wait_for(ask(deps.run_ai, job.event["brain"], prompt, job.level), self.hub.ai_seconds)
        except asyncio.TimeoutError:
            return result("unknown", "ai_time", seconds=round(self.hub.ai_seconds), maybe_acted=True)
        text, error = str(text or ""), str(error or "")
        if waiting:
            return result("waiting", "ai_asks", result=text, maybe_acted=True)
        if error and text.strip():
            return result("unknown", "ai_mixed", error=error[:net.KEEP_TEXT], result=text, maybe_acted=True)
        if error:
            return result("failed", "ai_failed", error=error[:net.KEEP_TEXT], maybe_acted=True)
        silent = is_silent(text)
        return result("silent" if silent else "completed", "ai_silent" if silent else "ai_ok", result=text, maybe_acted=True)

    # ---- tools ----

    def arguments(self, job, row, action):
        """The tool's arguments filled in; raises MissingValue or RuleError."""
        event = {"id": job.event["id"], "hook_id": job.event["hook_id"], "received_at": job.event["received_at"], "_event": job.event_block}
        rules = job.hook["cfg"].get("rules") or {}
        known = rules.get("mapping") if isinstance(rules, dict) and isinstance(rules.get("mapping"), dict) else {}
        return fill(action.get("args") or {}, doc=job.doc, fields=job.fields, event=event, known=known,
                    delivery={"id": row["delivery_id"], "action_id": row["action_id"]})

    async def _tool(self, job, row, action, before):
        try:
            args = self.arguments(job, row, action)
        except (MissingValue, RuleError) as error:
            return {**result("failed", "missing_value", error=str(error)), "not_sent": True}
        return await self.call_tool(job.event["brain"], job.level, action["tool"], args, before)

    async def call_tool(self, brain, level, name, args, before=None):
        if not self.deps.call_tool:
            return result("blocked", "not_connected")
        if before:
            await before(False, "")
        try:
            text = str(await asyncio.wait_for(ask(self.deps.call_tool, brain, level, name, args), self.hub.tool_seconds) or "")
        except asyncio.TimeoutError:
            return result("unknown", "tool_time", seconds=round(self.hub.tool_seconds), maybe_acted=True)
        except Exception as error:  # the door broke while calling: it may have gone through
            return result("unknown", "tool_unknown", error=type(error).__name__, maybe_acted=True)
        said = {"receipt": {"result": text[:net.KEEP_TEXT]}}
        if not text.startswith("ERROR:"):
            return result("completed", "tool_ok", tool=name, result=text, maybe_acted=True, **said)
        error = text[6:].strip()[:net.KEEP_TEXT]
        if text.startswith(_TOOL_UNSURE):
            return result("unknown", "tool_unknown", error=error, maybe_acted=True, **said)
        if any(words in text for words in _TOOL_LATER):
            return result("retry", "tool_failed", error=error, **said)
        if any(words in text for words in _TOOL_CLOSED):
            return result("blocked", "tool_blocked", error=error, **said)
        return result("failed", "tool_failed", error=error, **said)

    # ---- plugins ----

    def envelope(self, job, row):
        event = job.event
        provider = (job.event_block or {}).get("provider", "none")
        return {**job.meta(row), "attempt": row["tries"] + 1, "generation": event["generation"], "source": event["source"],
                "brain": event["brain"], "revision": event["hook_rev"],
                "verified": {"provider": provider, "verified_at": event["verified_at"], "key_version": event["key_version"]},
                "fields": plain(job.fields), "payload": plain(job.payload()), "raw_sha256": event["body_sha"],
                "business_key": event["biz_key"], "level": job.level}

    async def _plugin(self, job, row, action, before):
        deps, name = self.deps, action["plugin"]
        found = await ask(deps.plugin_handler, job.event["brain"], name, action["handler"]) if deps.plugin_handler else None
        if not found or not callable(_of(found, "call")):
            return result("blocked", "plugin_gone", name=name)
        need = {"readonly": "suggest", "safe": "auto"}.get(_of(found, "min_mode", "full"), "full")
        if LEVELS.index(job.level) < LEVELS.index(need):
            return result("blocked", "too_low", need=need)
        ai = bool(_of(found, "uses_ai", False))
        if ai and not action.get("allow_ai"):
            return result("blocked", "plugin_ai")
        envelope = self.envelope(job, row)
        if _of(found, "schema"):
            try:
                bad = [r["path"] for r in schema_rows(check_schema(_of(found, "schema")), envelope) if not r["pass"]]
            except RuleError:
                bad = ["schema"]
            if bad:
                return result("failed", "plugin_schema", fields=", ".join(bad))
        if ai and not number_of(job.hook["cfg"], "ai_per_hour"):
            return result("blocked", "ai_zero")
        calls, own_id = self.hub.plugin_calls, row["delivery_id"]
        if own_id in calls:  # an earlier call ran out of time but is still at work: never two at once
            return result("wait", "plugin_busy", until=self.deps.clock() + self.hub.plugin_seconds)
        calls.add(own_id)
        slots = self._plugin_slots.setdefault(name, asyncio.Semaphore(PLUGIN_SLOTS))
        try:
            await asyncio.wait_for(slots.acquire(), self.hub.plugin_seconds)
        except BaseException as error:
            calls.discard(own_id)
            if isinstance(error, asyncio.TimeoutError):
                return result("retry", "plugin_queue")
            raise

        def over():
            calls.discard(own_id)
            slots.release()
        try:
            until = await before(job.hook["cfg"] if ai else None, "")
        except BaseException:
            over()
            raise
        if until:
            over()
            return result("wait", "ai_limit", until=until)
        safe = safe_to_repeat(action) or bool(_of(found, "idempotent", False))
        context = PluginContext(asyncio.get_running_loop(), deps.call_tool, job.event["brain"], allowed_level(job.level, need), envelope)
        handler, inner = _of(found, "call"), {}

        def work():
            if not is_async(handler):
                return handler(envelope, context)

            async def main():
                inner["loop"], inner["task"] = asyncio.get_running_loop(), asyncio.current_task()
                return await handler(envelope, context)
            return asyncio.run(main())

        waiting = in_thread(work, done=over)  # the slot is free only when the call really ends
        try:
            answer = await asyncio.wait_for(waiting, self.hub.plugin_seconds)
        except asyncio.TimeoutError:
            if "task" in inner:
                try:
                    inner["loop"].call_soon_threadsafe(inner["task"].cancel)
                except RuntimeError:
                    pass  # it ended in this very moment
            return result("retry" if safe else "unknown", "plugin_time", seconds=round(self.hub.plugin_seconds), maybe_acted=True)
        except Exception as error:
            return result("retry" if safe else "unknown", "plugin_raised", error=type(error).__name__, maybe_acted=True)
        finally:
            context.close()
        status = _PLUGIN_STATUS.get(answer.get("status")) if isinstance(answer, dict) and isinstance(answer.get("status"), str) else None
        if not status:
            return result("unknown", "plugin_answer", maybe_acted=True)
        said = str(answer.get("detail") or "")[:net.KEEP_TEXT]
        silent = {"retry": "plugin_later", "failed": "plugin_failed", "unknown": "plugin_unknown"}.get(status, "plugin_done")
        out = result(status, "plugin_said" if said else silent, **({"text": said} if said else {}),
                     maybe_acted=status in ("completed", "accepted", "unknown", "waiting"), receipt={"result": answer["status"]})
        if answer.get("ref") is not None:
            out["receipt"] = {"ref": str(answer["ref"])[:net.KEEP_TEXT], **out["receipt"]}
        return out
