"""Agents as files: where they live, how a brain's list looks, what each model
can do, and the retired per-brain switch."""
import json
import os
import threading
import uuid

CORE = "naota-core"
TITLE_LIMIT = 120

_API = ("openrouter", "anthropic-api", "openai", "gemini", "groq", "deepseek", "ollama",
        "ollama-local", "openai-compat", "anthropic-compat")
# Providers that carry the chat turn's mark through to the tools.
GOAL_PROVIDERS = frozenset(("anthropic-cli", "openai-oauth") + _API)

_switch_lock = threading.Lock()


def brain_present(brain):
    return bool(brain) and os.path.isdir(brain)


def agent_path(brain, slug):
    """Path of the agent's file, or "" for a name that could leave the folder."""
    if not brain or not slug or "/" in slug or "\\" in slug or ".." in slug:
        return ""
    folder = os.path.join(brain, "agents")
    if not os.path.isdir(folder):
        folder = os.path.join(brain, "Naota", "agents")
    return os.path.join(folder, slug + ".md")


def has_file(brain, slug):
    path = agent_path(brain, slug)
    return bool(path) and os.path.isfile(path)


def support(provider, tool_support):
    """`tool_support(provider)` gives submit_tool and observed_write."""
    known = provider in GOAL_PROVIDERS
    try:
        tools = tool_support(provider) if known else {}
    except Exception:
        tools = {}
    return {"provider": provider, "goal": known, "chat_output": known,
            "submit_tool": bool(tools.get("submit_tool")),
            "observed_write": bool(tools.get("observed_write")), "background": True}


def _main(read_main):
    try:
        provider, model = read_main()
        return provider or "", model or ""
    except Exception:
        return "", ""  # unreadable settings must not hide the list


def _ask(fn, value, *more):
    try:
        return (fn(value, *more) or "") if value else ""
    except Exception:
        return ""


def _line(row, main, provider_of, provider_label):
    own = str(row.get("model") or "").strip()
    provider, model = (_ask(provider_of, own, row), own) if own else main
    return {"slug": row["slug"], "name": row.get("name") or row["slug"], "provider": provider,
            "avatar": row.get("avatar") or "", "title": str(row.get("title") or "")[:TITLE_LIMIT],
            "model": model, "model_label": _ask(provider_label, provider), "model_main": not own}


def roster(rows, read_main, provider_of, provider_label):
    """The brain's agents without Naota Core, as teams use it. `provider_of(model, row)`
    gets the whole row: two providers may share a model name and the row says which."""
    main = _main(read_main)
    return [_line(r, main, provider_of, provider_label) for r in rows if r["slug"] != CORE]


def roster_with_core(rows, read_core, read_main, provider_of, provider_label):
    """The Auto page's list: Naota Core first, exactly once."""
    lines = roster(rows, read_main, provider_of, provider_label)
    try:
        core = dict(read_core(), slug=CORE)
        line = _line(core, _main(read_main), provider_of, provider_label)
    except Exception:
        return lines
    head = {k: line[k] for k in ("slug", "name", "provider", "avatar", "title")}
    return [dict(head, system=True)] + lines


def _switch_path(brain):
    return os.path.join(brain, "Naota", "resonance.json")


def _switch_data(brain):
    try:
        with open(_switch_path(brain), encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def legacy_switch(brain):
    return _switch_data(brain).get("enabled") is True


def set_legacy_switch(brain, enabled):
    path = _switch_path(brain)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = "%s.%s.tmp" % (path, uuid.uuid4().hex)
    with _switch_lock:
        data = dict(_switch_data(brain), enabled=bool(enabled))
        try:
            with open(temp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(temp, path)  # readers see the old file or the new one, whole
        finally:
            if os.path.exists(temp):
                os.remove(temp)
    return bool(enabled)
