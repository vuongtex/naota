"""One text-only model call: which engine may make it, and how its answer is judged."""
import asyncio
import inspect

from goal_text import EM_DASH, lf, one_line

RUN_SECONDS, STOP_SECONDS = 600, 30
MAX_OUTPUT = 200_000
DETAIL = 300


def pick(built, bare_claude, choice, describe, codex_text_only):
    """(engine or None, info): the first link of `built`, only when it is the provider the owner
    chose and certainly cannot call a tool. Never a fallback: that one may cost money.

    describe(engine) -> {provider, model, kind, tools_off, gated, links}; kind is claude_code, api,
    codex or another name; `gated`: every tool call is denied; `links`: the engines of a chain.
    bare_claude: Claude Code opened in an empty folder with its tool gate."""
    wanted, model = choice
    info = {"requested_provider": wanted, "requested_model": model, "provider": "", "model": "",
            "kind": "", "fallback_links_dropped": 0, "text_only": False}

    def no(why):
        return None, dict(info, blocked=why)

    if built is None:
        return no("no engine")
    seen = describe(built)
    links = list(seen.get("links") or [])
    engine = built
    if links:
        engine, seen = links[0], describe(links[0])
        info["fallback_links_dropped"] = len(links) - 1
    info.update(provider=seen.get("provider") or "", model=seen.get("model") or "",
                kind=seen.get("kind") or "")
    if info["provider"] != wanted:
        return no("the first engine is %s, not the chosen %s" % (info["provider"] or "unknown", wanted))
    if info["kind"] == "claude_code":
        engine = bare_claude if bare_claude is not None else engine
        safe = bool(describe(engine).get("gated"))
    elif info["kind"] == "api":
        safe = bool(seen.get("tools_off"))
    elif info["kind"] == "codex":
        safe = bool(codex_text_only(engine))
    else:
        safe = False
    if not safe:
        return no("%s cannot run without tools" % (info["kind"] or "this engine"))
    info["text_only"] = True
    return engine, info


async def _call(fn, *args):
    """Call a function that may be plain or async, off the event loop when plain."""
    if inspect.iscoroutinefunction(fn):
        return await fn(*args)
    value = await asyncio.to_thread(fn, *args)
    return await value if inspect.isawaitable(value) else value


def _number(item, names):
    for name in names:
        value = item.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
    return None


def add_usage(usage, item):
    """Sum what the provider reported. What it did not report stays None, not 0."""
    for field, names in (("tokens_in", ("tokens_in", "input_tokens", "input")),
                         ("tokens_out", ("tokens_out", "output_tokens", "output")),
                         ("cost_usd", ("cost_usd", "cost"))):
        value = _number(item, names)
        if value is not None:
            usage[field] = (usage[field] or 0) + value


async def _read(engine, prompt, out):
    stream = engine.query(prompt)
    if inspect.isawaitable(stream):
        stream = await stream
    try:
        async for item in stream:
            kind = item.get("type")
            if kind == "tool_call":
                out["tool_calls"] += 1
                return                       # a run that reached for tools is not trusted
            if kind == "error":
                out["errors"].append(str(item.get("content") or "error"))
            elif kind == "usage":
                add_usage(out["usage"], item.get("usage") if isinstance(item.get("usage"), dict) else item)
            elif kind == "final":
                add_usage(out["usage"], item)
                out["usage"]["engine_ms"] = _number(item, ("duration_ms",))
                out["final"] = item
    finally:
        closer = getattr(stream, "aclose", None)
        if closer:
            await closer()


def _verdict(ports, out):
    """(text, error code, detail) of a finished run."""
    final, errors = out["final"], out["errors"]
    if out["tool_calls"]:
        return "", "tool_call_in_text_only", "the model tried to use a tool"
    said = str((final or {}).get("content") or "")
    trouble = " ".join(errors) or said
    if final and (final.get("dua_token") or final.get("auth_refresh_race")):
        return "", "engine_session_race", trouble
    failed = bool(errors) or bool(final and (final.get("is_error")
                                             or str(final.get("subtype") or "").startswith("error")))
    notice = ports.engines.provider_message(trouble if failed else said)
    if notice == "engine_auth":
        return "", notice, trouble
    if errors:
        return "", "engine_error", trouble
    if failed:
        return "", "engine_result_error", trouble or str(final.get("subtype") or "")
    if notice:
        return "", notice, said
    text = lf(said).strip()
    if not text:
        return "", "empty_output", "the model answered nothing"
    if len(text) > MAX_OUTPUT:
        return "", "output_too_large", "%d characters, at most %d" % (len(text), MAX_OUTPUT)
    return text, "", ""


def blank():
    return {"text": "", "error": "", "detail": "", "touched": False, "tool_calls": 0, "engine": {},
            "usage": {"tokens_in": None, "tokens_out": None, "cost_usd": None, "engine_ms": None},
            "normalized_em_dash": False, "retry_at": None}


async def prepare(ports, system, label):
    """(engine or None, info, error code, detail). Reaches no model, costs nothing."""
    try:
        engine, info = await _call(ports.engines.build, system, label)
    except Exception as error:
        return None, {}, "engine_build", one_line("%s: %s" % (type(error).__name__, error), DETAIL)
    info = dict(info or {})
    if engine is None:
        return None, info, "engine_blocked", one_line(info.get("blocked"), DETAIL)
    try:
        ready = await _call(engine.is_available)
    except Exception as error:
        ready, info["unavailable"] = False, "%s: %s" % (type(error).__name__, error)
    if not ready:
        return None, info, "engine_unavailable", one_line(info.get("unavailable") or "not ready", DETAIL)
    return engine, info, "", ""


async def run(ports, engine, info, prompt, before_call=None, seconds=None):
    """Call a prepared engine once. before_call() leaves the durable mark; False means do not call."""
    result = dict(blank(), engine=info)
    if before_call is not None and not await _call(before_call):
        result["error"] = "not_run"
        return result
    result["touched"] = True
    out = {"tool_calls": 0, "errors": [], "final": None, "usage": result["usage"]}
    try:
        await asyncio.wait_for(_read(engine, prompt, out), seconds or RUN_SECONDS + STOP_SECONDS)
        text, code, detail = _verdict(ports, out)
    except asyncio.TimeoutError:
        text, code, detail = "", "timeout", "no answer within the time limit"
    except asyncio.CancelledError:
        raise
    except Exception as error:
        text, code, detail = "", "engine_exception", "%s: %s" % (type(error).__name__, error)
    if EM_DASH in text:
        text, result["normalized_em_dash"] = text.replace(EM_DASH, "-"), True
    if code:
        result["retry_at"] = ports.engines.quota_reset(detail)
    result.update(text=text, error=code, detail=one_line(detail, DETAIL), tool_calls=out["tool_calls"])
    return result


async def ask(ports, prompt, system, label, before_call=None, seconds=None):
    """Build an engine and make one text-only call. The answer is a dict; `error` is '' on success."""
    engine, info, code, detail = await prepare(ports, system, label)
    if code:
        return dict(blank(), engine=info, error=code, detail=detail)
    return await run(ports, engine, info, prompt, before_call, seconds)
