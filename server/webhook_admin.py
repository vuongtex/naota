"""Create, change, show and try webhooks. Settings and their secrets are saved together or not at all."""
import hashlib
import re
import secrets

import webhook_breaker as breaker
import webhook_config as C
from webhook_actions import INDIRECT_TOOLS, MAX_NAME, actions_of, check_tool, normalize_actions, target_text, tool_args, uses_ai
from webhook_deliver import Deliverer, ask
from webhook_intake import previous_secret
from webhook_journal import event_state, history
from webhook_json import MISSING, dumps, plain, whole
from webhook_legacy import remove_hook
from webhook_masking import Masker
from webhook_queue import delivery_id, wake_hook
from webhook_rules import evaluate, is_bool, need, normalize, RuleError
from webhook_runner import job_for, judge, plan
from webhook_signatures import PROVIDERS, adapter_status
from webhook_store import ConfigError, audit, insert, is_pruned, update
from webhook_template import MissingValue, build_prompt
from webhook_vault import VaultError, own_name
from webhook_words import ADMIN, config_error, say

MAX_HOOKS, MAX_TEXT, NAME_NEW, NAME_EDIT = 100, 5000, 120, 200  # imposed
SAMPLE = {"test": True, "note": "sample event sent from the Naota dashboard"}  # imposed
MAX_PLACE = 300  # a folder or a workflow: longer than the 260 characters Windows gives a path
MAX_SAMPLE = C.LIMITS["body_kb"][1] * 1024
_HEADER_NAME = re.compile(r"[A-Za-z0-9-]{1,64}")
_VERIFY = ("provider", "overlap_h", "header", "encoding", "prefix", "timestamp_header", "tolerance_s")
KEY_LENGTH, OVERLAP_H, TOLERANCE_S = (8, 500), (1, 168), (1, 3600)  # imposed; the tolerance: up to an hour
MAX_PREFIX = 64  # as long as a header name
_RUNS = ("target", "workflow", "text", "tool", "tool_args", "actions", "rules", "level", "brain")

Problem = C.ConfigProblem


def truth(value):
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "off", "no", "")
    return bool(value)


def _text(value, limit):
    return ("" if value is None else str(value)).strip()[:limit]


def _refs(config, hook_id):
    """Every vault name of this webhook a config points at. Names of other webhooks are none of its business."""
    verify = config.get("verify") if isinstance(config.get("verify"), dict) else {}
    boxes = [verify.get("secret"), verify.get("previous_secret")]
    for action in config.get("actions") or []:
        boxes += list((action.get("headers") or {}).values()) if isinstance(action, dict) else []
    return {name for box in boxes if (name := own_name(box, hook_id))}


def _undotted(actions):
    """Saved actions keep a header as a vault name; its value does not matter here."""
    if not isinstance(actions, list):
        return actions
    return [{**a, "headers": {n: C.DOTS for n in a["headers"]}} if isinstance(a, dict) and isinstance(a.get("headers"), dict) else a for a in actions]


def _seal_actions(raw, old_config, hook_id, batch):
    """Move header values into the vault; dots keep a stored value, but only for the same address."""
    out = normalize_actions(raw)
    before = {a.get("id"): a for a in old_config.get("actions") or [] if isinstance(a, dict)}
    for action in out:
        old, headers = before.get(action["id"], {}), action.get("headers", {})
        kept = {n.lower(): v for n, v in (old.get("headers") or {}).items()}
        for name, value in headers.items():
            if value == C.DOTS:
                if name.lower() not in kept:
                    raise RuleError(f"action {action['id']}: ", "header_value", name=name)
                # Opening the way to private addresses is another destination too.
                opened = action.get("allow_private") is True and old.get("allow_private") is not True
                if old.get("url") != action["url"] or opened or not own_name(kept[name.lower()], hook_id):
                    raise RuleError(f"action {action['id']}: ", "header_again", name=name)
                headers[name] = kept[name.lower()]
            else:
                ref = f"{hook_id}/a/{action['id']}/{name}"
                batch.put(ref, value)
                headers[name] = {"$secret": ref}
    return out


def _check_verify(raw):
    """(settings without the secret, new secret or None), or RuleError."""
    if raw in (None, {}, "") or (isinstance(raw, dict) and raw.get("provider") in (None, "", "none")):
        return {"provider": "none"}, None
    need(isinstance(raw, dict), "", "verify_object")
    provider = raw["provider"]
    need(provider != "poscake", "", "poscake")
    need(isinstance(provider, str) and provider in PROVIDERS, "", "provider", names=", ".join(PROVIDERS))
    # The key before the last change is Naota's own business: what a caller says about it is passed over. `previous` is
    # what the page was told, yes or no; anything else there is an attempt to name a key.
    for key, value in raw.items():
        known = key in _VERIFY + ("secret", "previous_secret", "previous_until") or (key == "previous" and is_bool(value))
        need(known, "", "verify_unknown", name=key)
    secret = raw.get("secret")
    secret = None if secret in (None, "", C.DOTS) else secret
    need(secret is None or (isinstance(secret, str) and KEY_LENGTH[0] <= len(secret) <= KEY_LENGTH[1]), "", "verify_secret",
         low=KEY_LENGTH[0], high=KEY_LENGTH[1])
    out = {"provider": provider, "overlap_h": _whole_in(raw.get("overlap_h", 24), OVERLAP_H, "overlap")}
    if provider == "hmac_sha256":
        header, stamp = raw.get("header"), raw.get("timestamp_header") or ""
        need(isinstance(header, str) and _HEADER_NAME.fullmatch(header), "", "signature_header")
        need(isinstance(stamp, str) and (not stamp or _HEADER_NAME.fullmatch(stamp)), "", "timestamp_header")
        out.update(header=header, timestamp_header=stamp, encoding=raw.get("encoding") or "hex", prefix=raw.get("prefix") or "")
        need(out["encoding"] in ("hex", "base64"), "", "encoding")
        need(isinstance(out["prefix"], str) and len(out["prefix"]) <= MAX_PREFIX, "", "prefix", most=MAX_PREFIX)
        out["tolerance_s"] = _whole_in(raw.get("tolerance_s", 300), TOLERANCE_S, "tolerance")
    return out, secret


def _whole_in(raw, limits, name):
    need(whole(raw) is not None, "", name + "_number")
    need(limits[0] <= raw <= limits[1], "", name + "_range", low=limits[0], high=limits[1])
    return whole(raw)


def _seal_verify(raw, old, hook_id, now, batch):
    try:
        out, secret = _check_verify(raw)
    except RuleError as error:
        raise Problem("verify_invalid", error=str(error)) from None
    if out["provider"] == "none":
        return out
    old = old if isinstance(old, dict) else {}
    ref, prev = old.get("secret"), previous_secret(old, now)
    ref, prev = ref if own_name(ref, hook_id) else None, prev if own_name(prev, hook_id) else None
    if secret is None:
        if not isinstance(ref, dict):
            raise Problem("verify_invalid", error=config_error("verify_secret", low=KEY_LENGTH[0], high=KEY_LENGTH[1]))
    else:
        try:
            current = batch.get(ref["$secret"]) if isinstance(ref, dict) else None
        except VaultError:
            current = None  # it cannot be opened any more: the new key simply replaces it
        if current is not None and current != secret and old.get("provider") == out["provider"]:
            batch.put(f"{hook_id}/verify_prev", current)
            prev = {"$secret": f"{hook_id}/verify_prev"}
            old = {**old, "previous_until": now + out["overlap_h"] * 3600}
        batch.put(f"{hook_id}/verify", secret)
        ref = {"$secret": f"{hook_id}/verify"}
    out["secret"] = ref
    if prev:
        out["previous_secret"], out["previous_until"] = prev, old.get("previous_until") or now + out["overlap_h"] * 3600
    return out


def build(data, hook, hook_id, now, batch):
    """The settings to save: (columns, config). Raises Problem with the sentence to show."""
    old = (hook["cfg"] or {}) if hook else {}
    cfg, columns = dict(old), {}
    if "name" in data or not hook:
        columns["name"] = _text(data.get("name"), NAME_EDIT if hook else NAME_NEW) or "Webhook"
    if "brain" in data or not hook:
        columns["brain"] = _text(data.get("brain"), MAX_PLACE)
    if "enabled" in data:
        columns["enabled"] = int(truth(data["enabled"]))
    for name, limit in (("workflow", MAX_PLACE), ("text", MAX_TEXT), ("chat_id", MAX_NAME), ("tool", MAX_NAME)):
        if name in data:
            cfg[name] = _text(data[name], limit)
    if "target" in data:
        if data["target"] not in C.TARGETS and data["target"] not in (None, ""):
            raise Problem("need_target")
        cfg["target"] = data["target"] or ""
    if data.get("level") not in (None, *C.LEVELS):
        raise Problem("bad_level")
    if "level" in data or not hook:
        cfg["level"] = data.get("level") or "full"
    if "token_header" in data:
        name = _text(data["token_header"], 65)
        if name and (not _HEADER_NAME.fullmatch(name) or name.lower() in C.BANNED_TOKEN_HEADERS):
            raise Problem("token_header", error=config_error("token_header"))
        cfg["token_header"] = name
    if "rules" in data:
        try:
            cfg["rules"] = normalize(data["rules"])
        except RuleError as error:
            raise Problem("rules_invalid", error=str(error)) from None
    if "actions" in data:
        try:
            cfg["actions"] = _seal_actions(data["actions"], old, hook_id, batch)
        except RuleError as error:
            raise _action_problem(error) from None
    if "verify" in data:
        cfg["verify"] = _seal_verify(data["verify"], old.get("verify"), hook_id, now, batch)
    if "limits" in data:
        cfg["limits"] = C.check_limits(data["limits"])
    if "retry" in data:
        cfg["retry"] = C.check_retry(data["retry"])
    for name in C.NUMBERS:
        if data.get(name) is not None:
            cfg[name] = C.check_numbers(name, data[name], C.NUMBERS)
    if data.get("ai_triage") is not None:
        if not isinstance(data["ai_triage"], bool):
            raise Problem("bad_ai_triage")
        cfg["ai_triage"] = data["ai_triage"]
    if "digest_timezone" in data:
        cfg["digest_timezone"] = _text(data["digest_timezone"], MAX_NAME)
        if cfg["digest_timezone"] and not C.zone_of(cfg["digest_timezone"]):
            raise Problem("bad_timezone")
    if "tool_args" in data or cfg.get("target") == "tool":
        if cfg.get("target") == "tool" and not cfg.get("tool"):
            raise Problem("need_tool")
        try:
            if cfg.get("tool"):
                cfg["tool"], cfg["tool_args"] = check_tool(cfg["tool"], tool_args(data.get("tool_args", cfg.get("tool_args"))))
        except RuleError as error:
            raise Problem("tool_invalid", error=str(error)) from None
    if not hook or any(k in data for k in _RUNS):
        _check_job(cfg)
    if data.get("notify") not in (None, *C.NOTIFY):
        raise Problem("bad_notify")
    if data.get("notify") or not hook:
        cfg["notify"] = data.get("notify") or ("all" if uses_ai(cfg) else "errors_only")
    if not hook:
        cfg.setdefault("ai_triage", False)
    return columns, cfg


def _action_problem(error):
    return Problem("secret_invalid" if error.key == "header_secret" else "actions_invalid", error=str(error))


def _check_job(cfg):
    listed, target = cfg.get("actions") or [], cfg.get("target")
    if listed and all(a.get("kind") != "ai" for a in listed):
        return
    if not target or (listed and target == "tool"):
        raise Problem("need_target")
    if target == "workflow" and not cfg.get("workflow"):
        raise Problem("need_workflow")
    if target == "task" and not cfg.get("text"):
        raise Problem("need_text")


def tool_rows(raw):
    """The app's tool list in the shape the page reads."""
    out = []
    for tool in raw or []:
        params = tool.get("params")
        if params is None:
            schema = tool.get("inputSchema") or tool.get("input_schema") or {}
            needed = schema.get("required") or []
            params = [{"name": n, "type": str(p.get("type", "any")) if isinstance(p, dict) else "any", "required": n in needed}
                      for n, p in (schema.get("properties") or {}).items()]
        rows = [{"name": p["name"], "type": p.get("type", "any"), "required": bool(p.get("required"))} for p in params[:20]]
        out.append({"name": tool["name"], "description": " ".join(str(tool.get("description") or "").split())[:200], "params": rows})
    return sorted((t for t in out if t["name"] not in INDIRECT_TOOLS), key=lambda t: t["name"])


class Admin:
    def __init__(self, hub):
        self.hub = hub

    # ---- checks that ask the app ----

    async def tools(self, brain, level):
        if level not in C.LEVELS:
            raise Problem("bad_level")
        if not self.hub.deps.list_tools:
            raise Problem("tool_list_unreadable", 503, error="")
        try:
            return tool_rows(await ask(self.hub.deps.list_tools, brain, level))
        except Exception as error:
            raise Problem("tool_list_unreadable", 503, error=type(error).__name__) from None

    async def _ask_app(self, data, hook):
        """Does the chosen workflow or tool exist? Only when this change touches it."""
        old = (hook["cfg"] or {}) if hook else {}
        now = {k: data.get(k, old.get(k)) for k in ("target", "workflow", "tool", "level", "actions")}
        brain, deps = _text(data.get("brain", hook["brain"] if hook else ""), MAX_PLACE), self.hub.deps
        level = now["level"] if now["level"] in C.LEVELS else "full"
        if now["target"] == "workflow" and now["workflow"] and ({"target", "workflow", "brain"} & set(data)) and deps.workflow_exists:
            if not await ask(deps.workflow_exists, brain, _text(now["workflow"], MAX_PLACE)):
                raise Problem("workflow_missing", name=_text(now["workflow"], MAX_PLACE))
        asked = now["target"] == "tool" and now["tool"] and {"target", "tool", "level", "brain"} & set(data)
        wanted = [_text(now["tool"], MAX_NAME)] if asked else []
        if {"actions", "level", "brain"} & set(data):
            try:  # a list with a mistake in it is refused later, with the words for that mistake
                wanted += [a["tool"] for a in normalize_actions(_undotted(now["actions"])) if a["kind"] == "tool"]
            except RuleError:
                pass
        wanted = [w for w in wanted if w not in INDIRECT_TOOLS]
        if wanted and deps.list_tools:
            there = {t["name"] for t in await self.tools(brain, level)}
            for name in wanted:
                if name not in there:
                    raise Problem("tool_unavailable", name=name)

    async def _hook(self, hook_id):
        await self.hub.ready()
        hook = await self.hub.db(self.hub.store.hook, str(hook_id or ""))
        if not hook:
            raise Problem("hook_not_found", 404)
        return hook

    # ---- webhooks ----

    async def create(self, data):
        await self.hub.ready()
        await self._ask_app(data, None)
        token = secrets.token_urlsafe(24)
        hook = await self.hub.db(self._save, data, None, "wh_" + secrets.token_hex(6), token)
        return hook, token

    async def edit(self, data):
        hook = await self._hook(data.get("id"))
        given = {k for k in data if k not in ("id", "revision")}
        wanted = data.get("revision")
        if wanted is not None and whole(wanted) is None:
            raise Problem("value_range", name="revision", low=1, high=10 ** 9)
        if wanted is not None and whole(wanted) != hook["revision"]:
            raise Problem("edited_elsewhere", 409, revision=hook["revision"])
        if given <= {"enabled"}:  # an emergency switch: works even when the other settings are broken
            saved = await self.hub.db(self._set, hook["id"], {"enabled": int(truth(data["enabled"]))} if given else {}, "enable", True)
            self.hub.wake()
            return saved
        if hook["cfg"] is None and "target" not in data:
            raise ConfigError("saved settings are not readable")  # saving now would wipe what may still be repaired
        await self._ask_app(data, hook)
        saved = await self.hub.db(self._save, data, hook, hook["id"], None)
        self.hub.wake()
        return saved

    def _save(self, data, hook, hook_id, token):
        store, vault, now = self.hub.store, self.hub.vault, self.hub.deps.clock()
        try:
            with vault.change() as batch:
                columns, cfg = build(data, hook, hook_id, now, batch)
                for gone in _refs((hook or {}).get("cfg") or {}, hook_id) - _refs(cfg, hook_id):
                    batch.drop(gone)
                batch.commit()
                with store.tx() as con:  # a refusal here also puts the old secrets back
                    text = dumps(cfg)
                    if hook is None:
                        if con.execute("SELECT COUNT(*) FROM hooks").fetchone()[0] >= MAX_HOOKS:
                            raise Problem("hook_limit")
                        revision = 1
                        insert(con, "hooks", {"id": hook_id, "enabled": 1, **columns, "config": text, "created_at": now, "updated_at": now,
                                              "token_hash": hashlib.sha256(token.encode()).hexdigest()})
                    else:
                        revision = hook["revision"] + 1
                        if not update(con, "hooks", {**columns, "config": text, "revision": revision, "updated_at": now},
                                      "id=? AND revision=?", (hook_id, hook["revision"])):
                            row = con.execute("SELECT revision FROM hooks WHERE id=?", (hook_id,)).fetchone()
                            if not row:
                                raise Problem("hook_not_found", 404)
                            raise Problem("edited_elsewhere", 409, revision=row["revision"])
                        wake_hook(con, hook_id)
                    con.execute("INSERT OR REPLACE INTO hook_revisions(hook_id,revision,config,at,by) VALUES(?,?,?,?,'owner')",
                                (hook_id, revision, text, now))
                    audit(con, now, "update_hook" if hook else "create_hook", hook_id, detail=f"revision {revision}")
        except VaultError as error:
            raise Problem("secret_not_stored", error=str(error)) from None
        return self.view(store.hook(hook_id))

    def _set(self, hook_id, columns, action, saved=False):
        """`saved`: the owner pressed Save, so blocked events get another chance, unless this switches the webhook off."""
        now = self.hub.deps.clock()
        if columns:
            with self.hub.store.tx() as con:
                update(con, "hooks", {**columns, "updated_at": now}, "id=?", (hook_id,))
                audit(con, now, action, hook_id, detail=", ".join(f"{k}={v}" for k, v in columns.items() if k != "token_hash"))
        hook = self.hub.store.hook(hook_id)
        if not hook:
            raise Problem("hook_not_found", 404)
        if saved and hook["enabled"]:
            with self.hub.store.tx() as con:
                wake_hook(con, hook_id)
        return self.view(hook)

    async def pause(self, hook, on):
        view = await self.hub.db(self._set, hook["id"], {"paused": int(truth(on))}, "pause")
        self.hub.wake()
        return view

    async def rotate_token(self, hook_id):
        hook, token = await self._hook(hook_id), secrets.token_urlsafe(24)
        return await self.hub.db(self._set, hook["id"], {"token_hash": hashlib.sha256(token.encode()).hexdigest()}, "rotate_token"), token

    async def remove(self, hook_id):
        await self.hub.ready()
        return await self.hub.db(self._remove, str(hook_id or ""))

    def _remove(self, hook_id):
        store = self.hub.store
        if not store.hook(hook_id):
            return False

        def gone():
            with store.tx() as con:
                remove_hook(con, hook_id, self.hub.deps.clock())

        try:
            with self.hub.vault.change() as batch:
                for name in batch.names():
                    if name.startswith(hook_id + "/"):
                        batch.drop(name)
                batch.commit()
                gone()
        except VaultError:
            gone()  # a broken vault must not keep a webhook alive
        return True

    async def rotate_vault(self):
        await self.hub.ready()

        def work():
            count = self.hub.vault.rotate()
            with self.hub.store.tx() as con:
                audit(con, self.hub.deps.clock(), "rotate_vault", detail=count)
            return count
        return await self.hub.db(work)

    # ---- showing ----

    def list(self, brain=""):
        hooks = [h for h in self.hub.store.hooks() if not brain or h["brain"] == brain]
        counts = {}
        for r in self.hub.store.rows("SELECT hook_id, status, COUNT(*) n FROM events GROUP BY hook_id, status"):
            counts.setdefault(r["hook_id"], {})[r["status"]] = r["n"]
        return [self.view(h, counts.get(h["id"], {})) for h in hooks]

    def view(self, hook, counts=None):
        store, cfg, now = self.hub.store, hook["cfg"] or {}, self.hub.deps.clock()
        if counts is None:
            counts = {r["status"]: r["n"] for r in store.rows("SELECT status, COUNT(*) n FROM events WHERE hook_id=? GROUP BY status", (hook["id"],))}
        verify = cfg.get("verify") if isinstance(cfg.get("verify"), dict) else {}
        provider = verify.get("provider", "none")
        shown = {k: verify[k] for k in _VERIFY if k in verify}
        if provider != "none":
            shown.update(secret=C.DOTS, previous=previous_secret(verify, now) is not None)
        actions = [{**a, "headers": {n: C.DOTS for n in a["headers"]}} if isinstance(a.get("headers"), dict) else a
                   for a in cfg.get("actions") or [] if isinstance(a, dict)]
        total = lambda *names: sum(counts.get(n, 0) for n in names)  # noqa: E731
        return {
            "id": hook["id"], "name": hook["name"], "brain": hook["brain"], "target": cfg.get("target") or "",
            **{k: cfg.get(k) or "" for k in ("workflow", "text", "tool")}, "tool_args": cfg.get("tool_args") or {}, "level": C.level_of(cfg),
            "chat_id": cfg.get("chat_id") or "", "enabled": bool(hook["enabled"]), "paused": bool(hook["paused"]), "revision": hook["revision"],
            "legacy": bool(hook["legacy"]), "created_at": hook["created_at"], "count": hook["runs"], "last_at": hook["last_at"],
            "last_status": hook["last_status"], "url": f"/hooks/{hook['id']}", "token_header": cfg.get("token_header") or C.DEFAULT_TOKEN_HEADER,
            "query_token": bool(hook["legacy"]) and provider == "none", "history": history(store, hook),
            "unknown": total("unknown"), "blocked": total("blocked"), "waiting": total("waiting"), "failed": total("failed", "dead"),
            "open": total("received", "queued", "running"), "rules": cfg.get("rules") or {}, "actions": actions,
            "verify": shown or {"provider": "none"}, "adapter_status": adapter_status(provider), "notify": C.notify_of(cfg),
            "limits": C.limits_of(cfg), **{n: C.number_of(cfg, n) for n in C.NUMBERS}, "ai_triage": C.triage_of(cfg, hook["legacy"]),
            "retry": C.retry_of(cfg), "digest_timezone": cfg.get("digest_timezone") or "", "breakers": self._breakers(hook["id"], cfg, now)}

    def _breakers(self, hook_id, cfg, now):
        store, out = self.hub.store, []
        if not store.one("SELECT 1 FROM breakers WHERE fails>0 LIMIT 1"):
            return out
        for action in actions_of(cfg).values():
            if action["kind"] not in ("http", "apps_script"):
                continue
            try:
                own = Deliverer(self.hub).open_headers(action, hook_id)
                key = breaker.receiver_key(action, own, self.hub.vault)
            except VaultError:
                continue
            row = store.one("SELECT * FROM breakers WHERE hook_id='*' AND action_id=?", (key,))
            until = abs(row["open_until"]) if row else 0
            if row and (until > now or row["fails"] > 0):  # failures piling up are worth seeing before the pause
                out.append({"action": action["id"], "open_until": until if until > now else 0, "fails": row["fails"]})
        return out

    # ---- trying ----

    async def simulate(self, data):
        """What an event would do. Writes nothing, sends nothing, takes no key."""
        if data.get("event") and not data.get("id"):
            raise Problem("simulate_needs_id")
        if data.get("id"):
            hook = await self._hook(data["id"])
        else:
            await self.hub.ready()
            hook = {"id": "wh_preview", "name": "Webhook", "brain": _text(data.get("brain"), MAX_PLACE), "cfg": {}, "revision": 0}
        cfg = dict(hook["cfg"] or {})
        if data.get("rules") is not None:
            try:
                cfg["rules"] = normalize(data["rules"])
            except RuleError as error:
                raise Problem("rules_invalid", error=str(error)) from None
        if data.get("actions") is not None:
            try:
                cfg["actions"] = normalize_actions(data["actions"])
            except RuleError as error:
                raise _action_problem(error) from None
        event = await self._sample(data, hook)
        stored, raw = bool(data.get("event")), truth(data.get("raw"))
        if stored and raw:
            await self.hub.db(self._note, "simulate_raw", hook["id"], event["id"])
        out = await self.hub.db(self._simulate, {**hook, "cfg": cfg}, event, stored and not raw)
        return {**out, "masked": not raw} if stored else out

    def _note(self, action, hook_id, event_id=""):
        with self.hub.store.tx() as con:
            audit(con, self.hub.deps.clock(), action, hook_id, event_id)

    async def _sample(self, data, hook):
        if data.get("event"):
            row = await self.hub.db(self.hub.store.one, "SELECT * FROM events WHERE id=? AND hook_id=?", (str(data["event"]), hook["id"]))
            if not row:
                raise Problem("not found", 404)
            event = dict(row)
            event["body"] = bytes(event["body"])
            if is_pruned(event["body"], event["body_sha"]):
                raise Problem("body_pruned", 409)
            return event
        body = sample_body(data.get("payload", SAMPLE))
        return {"id": "", "hook_id": hook["id"], "brain": hook["brain"], "body": body, "content_type": _text(data.get("content_type"), 300) or
                "application/json", "source": "test", "verified_at": 0, "headers": "{}", "received_at": self.hub.deps.clock(), "generation": 1}

    def _simulate(self, hook, event, hide):
        cfg = hook["cfg"]
        verdict = judge({**event, "source": "http"}, cfg, values=True)  # look keys up among real orders
        key, masker, holder = verdict["business_key"], Masker(), ""
        if key:
            row = self.hub.store.one("SELECT event_id FROM biz_keys WHERE brain=? AND scope=? AND bkey=? AND expires_at>?",
                                     (event["brain"], key["scope"], key["key"], self.hub.deps.clock()))
            holder = row["event_id"] if row and row["event_id"] != event["id"] else ""
        decision, reasons = verdict["decision"], verdict["reasons"]
        would_run = decision == "run" and not holder
        status = "filtered" if decision == "filtered" else "invalid" if decision == "invalid" else "duplicate" if holder else "received"
        if holder:
            reasons = [f"duplicate_of:{holder}"]
        mapping = (cfg.get("rules") or {}).get("mapping") or {}
        fields, trace, correlation = verdict["fields"], verdict["trace"], verdict["correlation"]
        if hide:
            fields, trace = masker.fields(fields), mask_trace(masker, trace, mapping)
            correlation = str(masker.at_path((cfg.get("rules") or {}).get("correlation") or "$", correlation))
        out = {"decision": decision, "state": event_state(status, []), "reason": reasons[0] if holder else verdict["reason"], "reasons": reasons,
               "fields": fields, "trace": trace, "business_key": {"scope": key["scope"], "key": key["key"]} if key else None,
               "correlation": correlation, "would_run": would_run}
        if holder:
            out["duplicate_of"] = holder
        shown_hook = {**hook, "cfg": cfg}
        job = job_for(event, shown_hook, cfg, verdict)
        entries = plan(event, cfg, verdict)
        rows = [self.entry(e, job, event, masker if hide else None) for e in entries] if would_run else []
        if would_run:  # otherwise nothing is delivered, and the reason says why
            out["deliveries"] = rows
        for e in entries:
            action = e["action"]
            if action["kind"] == "ai" and decision == "run":
                if hide:
                    out["prompt_hidden"] = True
                else:
                    out["prompt"] = build_prompt(action["text"], hook_name=hook["name"], received_at=event["received_at"], zone=self.hub.zone,
                                                 event_id=event["id"], delivery_id=delivery_id(event["id"], action["id"]) if event["id"] else "",
                                                 fields=job.fields, doc=job.doc, body=event["body"], kind=job.kind)
        out["would_run"] = would_run and any(d["runs"] for d in rows)
        return out

    def entry(self, planned, job, event, masker):
        """One line of 'what would run'. The target never shows a secret."""
        action, why = planned["action"], planned["why_not"]
        out = {"action": action["id"], "kind": action["kind"], "runs": planned["runs"], "why_not": why, "depends_on": action["depends_on"],
               "needs_approval": planned["needs_approval"], "target": target_text(action)}
        if action["kind"] == "tool":
            out["args"] = None  # stays so when a value is missing
            own_id = delivery_id(event["id"], action["id"], event["generation"]) if event["id"] else "dlv_preview"
            row = {"action_id": action["id"], "delivery_id": own_id}
            try:
                args = Deliverer(self.hub).arguments(job, row, action)
                out["args"] = masker.fields(args) if masker else args
            except (MissingValue, RuleError) as error:
                if out["runs"]:
                    out.update(runs=False, why_not=str(error))
        return out

    async def test(self, data):
        """A dry run, or with `confirm` a real event marked as a test."""
        if not truth(data.get("confirm")):
            return {"preview": True, **await self.simulate({k: v for k, v in data.items() if k in ("id", "payload", "content_type")})}
        hook = await self._hook(data.get("id"))
        body = sample_body(data.get("payload", SAMPLE))
        done = await self.hub.db(lambda: self.hub.store.admit(hook["id"], body=body, source="test",
                                                              content_type=_text(data.get("content_type"), 300) or "application/json"))
        self.hub.wake()
        return done

    async def tool_try(self, data):
        hook = await self._hook(data["id"]) if data.get("id") else None
        await self.hub.ready()
        cfg = (hook["cfg"] or {}) if hook else {}
        level = data.get("level") or C.level_of(cfg)
        if level not in C.LEVELS:
            raise Problem("bad_level")
        name = _text(data.get("tool", cfg.get("tool")), MAX_NAME)
        if not name:
            raise Problem("need_tool")
        try:
            name, args = check_tool(name, tool_args(data.get("tool_args", cfg.get("tool_args"))))
        except RuleError as error:
            raise Problem("tool_invalid", error=str(error)) from None
        brain, run = _text(data.get("brain", hook["brain"] if hook else ""), MAX_PLACE), truth(data.get("run"))
        shown = {"id": hook["id"] if hook else "wh_preview", "name": "", "brain": brain, "cfg": cfg}
        pasted = data.get("payload")
        if pasted is not None and not (isinstance(pasted, str) and not pasted.strip()):
            source, event = "pasted", await self._sample({"payload": data["payload"], "content_type": data.get("content_type")}, shown)
        else:
            row = hook and await self.hub.db(self.hub.store.one, "SELECT * FROM events WHERE hook_id=? AND size>0 AND length(body)>0 ORDER BY "
                                             "received_at DESC, rowid DESC LIMIT 1", (hook["id"],))
            if not row:
                return {"ok": False, "error": "no_sample"}
            source, event = "last", {**dict(row), "body": bytes(row["body"])}
            await self.hub.db(self._note, "tool_try_run" if run else "tool_try", hook["id"], event["id"])
        verdict = await self.hub.db(lambda: evaluate(cfg.get("rules") or {}, event["body"], event["content_type"], shown["id"]))
        job = job_for(event, shown, cfg, verdict)
        row = {"action_id": "main", "delivery_id": delivery_id(event["id"], "main") if event["id"] else "dlv_preview"}
        worker = Deliverer(self.hub)
        try:
            filled = worker.arguments(job, row, {"args": args})
        except (MissingValue, RuleError) as error:
            return {"ok": False, "error": str(error), "source": source}
        out = {"ok": True, "source": source, "args": filled}
        if run:
            offered = {t["name"] for t in await self.tools(brain, level)}
            if name not in offered or (self.hub.deps.brain_ok and not await ask(self.hub.deps.brain_ok, brain)):
                return {**out, "status": "blocked", "detail": say(self.hub.deps.pick, ADMIN, "tool_unavailable", name=name), "result": ""}
            told = await worker.call_tool(brain, level, name, filled)
            out.update(status=told["status"], detail=told["detail"], result=told.get("result", ""))
        return out


def sample_body(payload):
    body = payload.encode("utf-8", "replace") if isinstance(payload, str) else dumps(payload).encode("utf-8")
    if len(body) > MAX_SAMPLE:
        raise Problem("sample_too_large", 413)
    return body


def mask_trace(masker, trace, mapping):
    out = {}
    for name, rows in trace.items():
        if name == "business_key" and "values" in rows:
            rows = {**rows, "values": [
                masker.fields({p["part"]: v})[p["part"]] if p["part"] in mapping else masker.at_path(p["part"], v)
                for p, v in zip(rows["parts"], rows["values"])]}
        if not isinstance(rows, list):
            out[name] = rows
            continue
        out[name] = []
        for row in rows:
            row = dict(row)
            for cell in ("value", "actual"):
                if cell in row and name == "mapping":
                    row[cell] = masker.fields({row["field"]: plain(row[cell])})[row["field"]]
                elif cell in row and not (name == "filter" and cell == "value"):
                    row[cell] = masker.at_path(row.get("path") or "$", plain(row[cell]))
            out[name].append(row)
    return out

