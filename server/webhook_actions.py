"""The list of things a webhook does: check it before saving, read it when running, describe it for the page."""
import re
from ipaddress import ip_address
from urllib.parse import urlsplit

from webhook_config import DOTS, lower_level
from webhook_json import dumps, is_number, whole
from webhook_rules import check_filter, is_bool, loads_strict, need
from webhook_template import check_args

KINDS = ("http", "apps_script", "plugin", "tool", "ai")
SAFETY = ("manual_on_ambiguous", "idempotent", "at_least_once")  # strictest first
MAX_ACTIONS, MAX_HEADERS, MAX_HEADER_VALUE, MAX_ARGS, MAX_ARG_TEXT = 10, 10, 2000, 30, 8000  # imposed
FORBIDDEN_HEADERS = ("host", "content-length", "cookie", "transfer-encoding", "connection", "idempotency-key",
                     "x-naota-delivery", "x-naota-event-id")
MAX_URL = 2000  # what every common server still reads; the same room a header value gets
MAX_NAME = 200  # room for any tool or plugin name, as for a path in the rules
DEFAULT_BODY = "fields"  # imposed
INDIRECT_TOOLS = ("naota_run_tool", "naota_search_tools")  # they would walk around the permission level
_ID = re.compile(r"[a-z0-9_-]{1,32}")
_SLUG = re.compile(r"[a-z0-9][a-z0-9_.-]{0,199}")  # MAX_NAME
_TOOL = re.compile(r"[\w.:/-]{1,200}")  # MAX_NAME
_TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]{1,200}")  # MAX_NAME
_SCRIPT = re.compile(r"https://script\.google\.com(/a/[^/]+)?/macros/(u/\d+/)?s/[\w-]{10,}/exec(\?.*)?", re.A)
_COMMON = ("id", "kind", "type", "approve", "when", "depends_on", "retry_safety", "retry")
_SEND = ("url", "body", "body_mode", "headers", "timeout_s", "allow_private", "delivery_ref", "redirect_profile")
_OWN = {"http": _SEND, "apps_script": _SEND, "plugin": ("plugin", "handler", "allow_ai"), "tool": ("tool", "args"), "ai": ()}


def check_url(url, where, allow_private=False):
    url = url.strip() if isinstance(url, str) else ""
    need(re.match("https://" if allow_private is not True else "https?://", url, re.I), where, "url_https")
    need(len(url) <= MAX_URL and url.isascii() and not re.search(r"[\s\x00-\x1f\\]", url), where, "url_bad")
    try:
        parts = urlsplit(url)
        host, _port = parts.hostname, parts.port
        if host and ":" in host:
            ip_address(host)
    except ValueError:
        host = None
    need(host and "@" not in parts.netloc, where, "url_bad")
    return url


def check_tool(name, args, where="action main: "):
    name = name.strip() if isinstance(name, str) else ""
    need(_TOOL.fullmatch(name), where, "tool")
    need(name not in INDIRECT_TOOLS, where, "tool_indirect", name=name)
    args = {} if args is None else args
    need(isinstance(args, dict) and len(args) <= MAX_ARGS, where, "args_object", most=MAX_ARGS)
    check_args(args, where)
    need(len(dumps(args)) <= MAX_ARG_TEXT, where, "args_long", most=MAX_ARG_TEXT)
    return name, args


def tool_args(raw):
    """The arguments typed for the webhook's own tool: an object, or its JSON text."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return {}
    raw = loads_strict(raw, "args_json") if isinstance(raw, str) else raw
    need(isinstance(raw, dict), "", "args_not_object")
    return raw


def _check_headers(raw, where):
    raw = {} if raw is None else raw
    need(isinstance(raw, dict) and len(raw) <= MAX_HEADERS, where, "headers", most=MAX_HEADERS)
    seen = set()
    for name, value in raw.items():
        need(_TOKEN.fullmatch(name) and name.lower() not in FORBIDDEN_HEADERS, where, "header_name", name=repr(name))
        need(name.lower() not in seen, where, "header_twice", name=name)
        seen.add(name.lower())
        need(not isinstance(value, dict), where, "header_secret", name=name)
        # Never repeat the value: it is a secret. The caller looks at the dots that stand for a kept one.
        good = isinstance(value, str) and 0 < len(value) <= MAX_HEADER_VALUE and value == value.strip()
        need(value == DOTS or (good and value.isascii() and value.isprintable()), where, "header_value", name=name)
    return dict(raw)


def _check_send(raw, kind, where):
    profile = raw.get("redirect_profile") or "none"
    need(profile in ("none", "google_apps_script"), where, "redirect_profile")
    private = raw.get("allow_private", False)
    need(is_bool(private), where, "true_false", name="allow_private")
    if kind == "apps_script":
        need(isinstance(raw.get("url"), str) and _SCRIPT.fullmatch(raw["url"].strip()), where, "script_url")
    out = {"url": check_url(raw.get("url"), where, private)}
    out["body"] = raw.get("body") or raw.get("body_mode") or DEFAULT_BODY
    need(out["body"] in ("fields", "raw", "event"), where, "body")
    out["headers"] = _check_headers(raw.get("headers"), where)
    seconds = raw.get("timeout_s", 30 if kind == "apps_script" else 15)
    need(is_number(seconds), where, "timeout_number")
    need(1 <= seconds <= 60, where, "timeout_range", low=1, high=60)
    ref = raw.get("delivery_ref") or "header"
    need(ref in ("header", "query"), where, "delivery_ref")
    return {**out, "timeout_s": float(seconds), "allow_private": private, "delivery_ref": ref}


def kind_of_action(raw):
    kind = raw.get("kind") or raw.get("type")
    if kind == "http_forward":
        google = raw.get("redirect_profile") == "google_apps_script"
        kind = "apps_script" if google or str(raw.get("url", "")).startswith("https://script.google.com/") else "http"
    return kind


def _no_loop(actions):
    waits = {a["id"]: [d["id"] for d in a.get("depends_on", [])] for a in actions}
    done = set()

    def walk(action_id, path):
        need(action_id not in path, "", "depends_loop", names=" -> ".join(path[path.index(action_id):] + [action_id]) if action_id in path else "")
        if action_id not in done:
            for other in waits[action_id]:
                walk(other, path + [action_id])
            done.add(action_id)

    for action_id in waits:
        walk(action_id, [])


def _check_links(raw, where):
    raw = raw or []
    need(isinstance(raw, list), where, "depends_list")
    links = []
    for link in raw:
        link = {"id": link} if isinstance(link, str) else link
        need(isinstance(link, dict) and set(link) <= {"id", "on"} and isinstance(link.get("id"), str), where, "depends_item")
        need(link.get("on", "succeeded") in ("succeeded", "accepted"), where, "depends_on")
        links.append({"id": link["id"], "on": link.get("on", "succeeded")})
    return links


def normalize_actions(raw):
    """The stored form of an action list. Header values stay as given; the caller moves them to the vault."""
    if raw is None or raw == "":
        return []
    raw = loads_strict(raw, "actions_json") if isinstance(raw, str) else raw
    need(isinstance(raw, list), "", "actions_list")
    need(len(raw) <= MAX_ACTIONS, "", "actions_many", most=MAX_ACTIONS)
    out = []
    for item in raw:
        need(isinstance(item, dict), "", "action_object")
        kind, action_id = kind_of_action(item), item.get("id")
        action_id = action_id.strip().lower() if isinstance(action_id, str) else action_id
        need(isinstance(action_id, str) and _ID.fullmatch(action_id), "", "action_id", name=repr(action_id))
        need(all(a["id"] != action_id for a in out), "", "action_twice", name=action_id)
        where = f"action {action_id}: "
        need(isinstance(kind, str) and kind in KINDS, where, "kind", names=", ".join(KINDS))
        for key in item:
            need(key in _COMMON or key in _OWN[kind], where, "key_unknown", name=key)
        row = {"id": action_id, "kind": kind}
        if kind in ("http", "apps_script"):
            row.update(_check_send(item, kind, where))
        elif kind == "plugin":
            slug, handler = item.get("plugin"), item.get("handler")
            need(isinstance(slug, str) and _SLUG.fullmatch(slug) and isinstance(handler, str) and 0 < len(handler) <= MAX_NAME, where, "plugin")
            row.update(plugin=slug, handler=handler, allow_ai=item.get("allow_ai", False))
            need(is_bool(row["allow_ai"]), where, "true_false", name="allow_ai")
        elif kind == "tool":
            row["tool"], row["args"] = check_tool(item.get("tool"), item.get("args"), where)
        old = item.get("retry")
        need(old in (None, "", "never", "safe"), where, "retry")
        safety = item.get("retry_safety") or ("idempotent" if old == "safe" else SAFETY[0])
        need(safety in SAFETY, where, "retry_safety", names=", ".join(SAFETY))
        row["retry_safety"], row["retry"] = safety, "never" if safety == SAFETY[0] else "safe"
        approve = item.get("approve", kind == "tool")
        need(is_bool(approve), where, "true_false", name="approve")
        if approve or kind == "tool":
            row["approve"] = approve
        if item.get("when"):
            row["when"] = check_filter(item["when"], where + "when: ")
        links = _check_links(item.get("depends_on"), where)
        if links:
            row["depends_on"] = links
        out.append(row)
    need(sum(a["kind"] == "ai" for a in out) <= 1, "", "one_ai")
    known = {a["id"] for a in out}
    for action in out:
        for link in action.get("depends_on", []):
            need(link["id"] in known and link["id"] != action["id"], f"action {action['id']}: ", "depends_unknown", name=repr(link["id"]))
    _no_loop(out)
    return out


def actions_of(config):
    """The actions that really run, by id, in order. An empty list means one `main` that runs the target."""
    out = {}
    job = {"target": config.get("target") or "task", "workflow": config.get("workflow") or "", "text": config.get("text") or ""}
    listed = config.get("actions")
    for raw in listed if isinstance(listed, list) else []:
        action = {**raw, "kind": kind_of_action(raw)}
        if action["kind"] in ("http", "apps_script"):
            action["body"] = action.get("body") or action.get("body_mode") or DEFAULT_BODY
        if "retry_safety" not in action:
            action["retry_safety"] = "idempotent" if action.get("retry") == "safe" else SAFETY[0]
        action["approve"] = action.get("approve", action["kind"] == "tool") is not False
        action["depends_on"] = [{"id": d, "on": "succeeded"} if isinstance(d, str) else d for d in action.get("depends_on") or []]
        if action["kind"] == "ai":
            action.update(job)
        out[action["id"]] = action
    if not out:
        main = {"id": "main", "kind": "ai", "approve": False, "retry_safety": SAFETY[0], "depends_on": []}
        if job["target"] == "tool":
            main.update(kind="tool", tool=config.get("tool") or "", args=config.get("tool_args") or {})
        else:
            main.update(job)
        out["main"] = main
    return out


def uses_ai(config):
    return any(a["kind"] == "ai" or (a["kind"] == "plugin" and a.get("allow_ai")) for a in actions_of(config).values())


def _what(action):
    keys = ("kind", "url", "body", "tool", "args", "plugin", "handler", "delivery_ref", "target", "workflow", "text")
    return dumps({k: action.get(k) for k in keys})


def counterpart(then, now, action_id):
    """The same action in two versions of the settings: (then, now), None where it is missing.

    The AI job of a webhook without a list and the AI job inside a list are one job, whatever the list calls it.
    """
    old, there = actions_of(then).get(action_id), actions_of(now)
    if old and old["kind"] == "ai" and not (then.get("actions") and now.get("actions")):
        return old, next((a for a in there.values() if a["kind"] == "ai"), None)
    return old, there.get(action_id)


def merge(then, now, action_id):
    """The action for an event received under `then` while the webhook is now set as `now`: (action, problem).

    The event keeps what it arrived with. Permissions take the stricter side; the key is the newest one,
    but only for the same address, or an old address would receive a new key.
    """
    old, new = counterpart(then, now, action_id)
    if not old or not new:
        return None, "removed"
    out = dict(old)
    out["approve"] = old["approve"] or new["approve"]
    same_place = old["kind"] == new["kind"] and old.get("url") == new.get("url")
    if (out["approve"] and _what(old) != _what(new)) or (not same_place and old.get("headers")):
        return None, "changed"
    if same_place:
        for key in ("headers", "allow_private", "timeout_s"):
            if key in new:
                out[key] = new[key]
    out["retry_safety"] = SAFETY[min(SAFETY.index(a["retry_safety"]) if a["retry_safety"] in SAFETY else 0 for a in (old, new))]
    out["allow_ai"] = bool(old.get("allow_ai")) and bool(new.get("allow_ai"))
    return out, ""


def safe_to_repeat(action):
    return action.get("retry_safety") in SAFETY[1:]


def target_text(action):
    """Where an action goes, in words that never contain a secret (query strings often do)."""
    kind = action["kind"]
    if kind in ("http", "apps_script"):
        parts = urlsplit(action.get("url", ""))
        return f"{parts.scheme}://{parts.netloc}{parts.path}" + ("?..." if parts.query else "")
    if kind == "plugin":
        return f"{action.get('plugin')}/{action.get('handler')}"
    if kind == "tool":
        return action.get("tool", "")
    return action.get("workflow") if action.get("target") == "workflow" else "task"


def level_problem(action, level):
    """The level an action needs but does not have, or ''."""
    return "full" if action["kind"] in ("http", "apps_script") and level != "full" else ""


def allowed_level(level, plugin_level):
    """Plugins name their levels readonly, safe, full; webhooks suggest, auto, full."""
    return lower_level(level, {"readonly": "suggest", "safe": "auto"}.get(plugin_level, plugin_level))


def seconds_of(action, fallback):
    value = action.get("timeout_s")
    return float(value) if is_number(value) and whole(value) != 0 else fallback
