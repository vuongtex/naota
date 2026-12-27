"""Read an AI provider's refusal and say which allowance ran out and when it returns.

Two separate questions:
  read_api_limit()   API key: which counter refused, and is shrinking or waiting the cure?
  PlanReader         monthly plan: which usage window closed, and when does it reopen?
CeilingMemory keeps the real ceilings learned from the first question.

Pure text in, structured answer out: no network, no disk, no user-facing sentences.
Texts of every real size are read whole; reading is cheap next to the provider wait that
came before it. Every regex uses bounded repeats, so time grows with length and no more.
"""
from __future__ import annotations

import bisect
import json
import math
import re
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, time as clock_time, timedelta, timezone, tzinfo
from typing import Any, Callable
from zoneinfo import ZoneInfo

import limit_footer

# Sizes of real input come from the table in mo-ta 5A; quyet-dinh.md derives each number.
SENTENCE_CHARS = 200       # a bare provider sentence runs to "nearly two hundred" characters
URL_CHARS = 2_000          # an address with parameters: "a few hundred", doubled past 999
READ_EDGE = 1_000_000      # above every real size; longer texts are read at both ends only
MAX_LINKS = 4              # real notices carry up to two addresses before the time
MAX_NOTICES = 900_000 // SENTENCE_CHARS  # the largest real text filled with bare notices
RESET_REACH = 2 * SENTENCE_CHARS  # an offer and a reminder may sit before the time
NEARBY = SENTENCE_CHARS
QUOTE_CHARS = 600          # twice the longest real API sentence on record
REMINDER_WORDS = 33        # the words one bare sentence holds
WAIT_CAP_SHORT = 3600.0    # per-minute kinds also hold hourly windows (A9)
WAIT_CAP_DAY = 86400.0     # no API window in mo-ta is longer than a day
CEILING_TTL_SECONDS = 24 * 3600.0
RETRY_SHARE = 0.74
MIN_USEFUL_TOKENS = 207
MAX_AHEAD_SECONDS = 31 * 86400
_S = SENTENCE_CHARS

ENGINE_OF_PROVIDER = {
    "anthropic-cli": "claude-code",
    "openai-oauth": "codex",
    "grok-cli": "grok-cli",
    "antigravity-cli": "antigravity-cli",
}
WINDOW_5H, WINDOW_WEEK, WINDOW_DAY = "5 giờ", "tuần", "ngày"
WINDOWS = (WINDOW_5H, WINDOW_WEEK, WINDOW_DAY)


def _rx(pattern: str) -> re.Pattern[str]:
    """Compile case-insensitively; a literal space stands for one to three blanks."""
    return re.compile(pattern.replace(" ", r"\s{1,3}"), re.IGNORECASE)


def _as_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).decode("utf-8", "replace")
    return ""


# --- durations, shared by both readers -------------------------------------------------

_PIECE = (r"\d{1,10}(?:\.\d{1,17})?\s?(?:milliseconds?|ms|seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d)(?![a-z])")
_DURATION = rf"{_PIECE}(?:[\s,]{{0,3}}(?:and\s)?{_PIECE}){{0,4}}"
_PIECE_PARTS = re.compile(r"(\d{1,10}(?:\.\d{1,17})?)\s?([a-z]+)", re.IGNORECASE)
_UNIT_SECONDS = {"s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0}


def _seconds(duration: str) -> float:
    total = 0.0
    for amount, unit in _PIECE_PARTS.findall(duration):
        unit = unit.lower()
        scale = 0.001 if unit == "ms" or unit.startswith("milli") else _UNIT_SECONDS[unit[0]]
        total += float(amount) * scale
    return round(total, 3)


# --- question one: API key limits ------------------------------------------------------

@dataclass(frozen=True)
class ApiLimit:
    kind: str             # tpm | tpd | rpm | rpd | context | rate
    action: str           # shrink | wait | wait_long | unknown
    unit: str             # "tokens" | "requests" | "" when nobody said
    ceiling: int = 0      # 0 means not stated, here and in the next three
    requested: int = 0
    used: int = 0
    wait_seconds: float = 0.0
    wait_cut: bool = False  # a wait longer than the window itself was dropped as absurd
    quote: str = ""


_NUM = r"(?:\d{1,3}(?:[,_]\d{3}){1,3}|\d{1,12})(?![\d%]|[.,_]\d)"
_METRIC = re.compile(r"(tokens?|requests?)[\s_-]?per[\s_-]?(min|hour|day)(?:ute)?|\b([TR])P([MD])\b", re.IGNORECASE)
# "Limit 3 retries" is not a ceiling, so the word after the number is checked too.
_LEDGER_ITEM = re.compile(rf"\b(limit|used|requested)\b\s{{0,3}}[:=]?\s{{0,3}}({_NUM})(?![a-z])", re.IGNORECASE)
_AFTER_CEILING = re.compile(r"\s{0,3}(?:$|[^\w\s]|(?:tokens?|requests?|used|requested|and|please)\b)", re.IGNORECASE)
_LEDGER_GAP = re.compile(r"\s{0,3}(?:tokens?|requests?)?\s{0,3}[,;/|.]?\s{0,3}(?:and\s)?\s{0,3}", re.IGNORECASE)
_METRIC_GAP = re.compile(r"[\s():,.-]{0,5}")
# Each shape names its own groups, so providers that state the request first cannot swap them.
_CONTEXT_NUMBERS = (
    _rx(rf"maximum context length (?:is|of) (?P<cap>{_NUM})(?: tokens)?"
        rf"(?:[^\d]{{0,{_S}}}?(?:requested|resulted in|has|contains) (?:about )?(?P<ask>{_NUM}))?"),
    _rx(rf"prompt is too long\s?:?\s?(?P<ask>{_NUM})(?: tokens)?\s?>\s?(?P<cap>{_NUM})"),
    _rx(rf"input token count(?: \(?(?P<ask>{_NUM})\)?)? exceeds the maximum number of "
        rf"(?:input )?tokens allowed(?: \(?(?P<cap>{_NUM})\)?)?"),
)
_TOO_LONG = _rx(r"\b(?:request|payload|prompt|input)(?: entity)?(?: is)?[\s_]too[\s_](?:large|long)"
    rf"|context[\s_]length[\s_]exceeded|maximum context length|exceed\w{{0,3}} [^\n]{{0,{_S}}}context (?:window|length)"
    rf"|input token count [^\n]{{0,{_S}}}exceeds|reduce the length of the messages")
_MANY_TOKENS = _rx(r"too[\s_]many[\s_](?:input |total )?tokens")
_TOKEN_THROTTLE = _rx(r"wait before|please wait|try again (?:in|later)|slow down")
# Only the three throttle wordings of mo-ta 6.1 are grounds (A10c). Every other talk of quota or
# pacing ("rate_limit_error", "Rate limit exceeded: <bucket>") is passing congestion: the caller
# resends quietly, so reading it as a limit would put an error in front of a shop's customer.
_THROTTLED = _rx(r"\brate limit reached\b|\btoo many requests\b|\brate_limit_exceeded\b")
_RATE_WORDS = _rx(r"rate[\s_-]?limit")
_OTHER_FAULT = _rx(r"overloaded|(?:service|temporarily) unavailable|internal[\s_](?:server[\s_])?error|bad gateway"
    r"|gateway time-?out|server(?: is)? (?:busy|at capacity|had an error)|over capacity"
    r"|(?:invalid|incorrect|missing|expired)[\s_](?:x-)?api[\s_-]?key|unauthori[sz]ed"
    r"|authentication[\s_](?:error|failed)|permission[\s_]denied|invalid[\s_]model"
    rf"|model[\s_](?:\S{{1,{_S}}} )?(?:not[\s_]found|does not exist|is not found)")
_WAIT = _rx(rf"(?:try again|\bretry|\bwait|retry[\s_-]?after|retry[\s_-]?delay)[\"']?"
            rf"(?: in| after| for|\s?[:=])?(?: about)?\s{{0,3}}[\"']?(?P<span>{_DURATION})")
_WAIT_HEADER = re.compile(r"retry[\s_-]?after[\"']?\s{0,3}[:=]?\s{0,3}(\d{1,7})(?![\w.])", re.IGNORECASE)


def _json_in(raw: str) -> tuple[Any, int]:
    """Decode the JSON value starting at the first brace: (value or None, where it starts)."""
    brace = raw.find("{")
    if 0 <= brace and len(raw) <= 2 * READ_EDGE:
        try:
            return json.JSONDecoder().raw_decode(raw, brace)[0], brace
        except (ValueError, RecursionError):
            pass
    return None, brace


def _flatten(body: Any) -> tuple[str, str]:
    """Return (text to search, the provider's own sentence), decoding JSON when there is any.

    Each string value gets a line of its own, so the sentence can be quoted without its key.
    Broken JSON is searched as plain text: the sentence still stands in it word for word.
    """
    raw = _as_text(body)
    parsed, brace = (body, 0) if isinstance(body, (dict, list)) else _json_in(raw)
    if parsed is None:
        return raw, raw
    lines, sentence, spare = [raw[:brace]] if brace > 0 else [], "", ""
    stack: list[tuple[str, Any]] = [("", parsed)]
    seen: set[int] = set()  # ends the walk on a self-referencing dict
    while stack:
        key, value = stack.pop()
        if isinstance(value, str) and "{" in value:
            inner = _json_in(value)[0]  # some gateways wrap the provider's JSON in a string
            value = inner if isinstance(inner, (dict, list)) else value
        if isinstance(value, (dict, list)):
            if id(value) not in seen:
                seen.add(id(value))
                pairs = value.items() if isinstance(value, dict) else ((key, v) for v in value)
                stack.extend(reversed([(str(k), v) for k, v in pairs]))
        elif isinstance(value, str):
            lines.append(f"{key}:\n{value}")
            if key == "message":
                sentence = sentence or value
            elif key in ("error", "detail", "error_description"):
                spare = spare or value
        elif isinstance(value, (int, float)) and abs(value) < 1e12:
            lines.append(f"{key}: {value}")
    text = "\n".join(lines)
    return text, sentence or spare or text


def _number(text: str | None) -> int:
    return int(re.sub(r"[,_]", "", text)) if text else 0


def _metrics(text: str) -> list[tuple[int, int, str]]:
    """Every named counter as (start, end, kind). Hourly counters file under per-minute."""
    found = []
    for m in _METRIC.finditer(text):
        what, per = (m[1], m[2]) if m[1] else (m[3], m[4])
        found.append((m.start(), m.end(), what[0].lower() + ("pd" if per[0].lower() == "d" else "pm")))
    return found


def _ledger(text: str, metrics: list[tuple[int, int, str]]) -> tuple[dict[str, int], str, Any]:
    """Find the trustworthy Limit/Used/Requested group, its counter, and where it stands."""
    groups: list[list[Any]] = []  # [start, end, numbers]
    for m in _LEDGER_ITEM.finditer(text):
        label = m[1].lower()
        if label == "limit" and not _AFTER_CEILING.match(text, m.end()):
            continue
        joined = groups and label not in groups[-1][2] and _LEDGER_GAP.fullmatch(text, groups[-1][1], m.start())
        if not joined:
            groups.append([m.start(), 0, {}])
        groups[-1][1] = m.end()
        groups[-1][2][label] = _number(m[2])
    ends = [entry[1] for entry in metrics]
    best: tuple[dict[str, int], str, Any] | None = None
    for start, end, numbers in groups:
        at = bisect.bisect_right(ends, start) - 1  # the counter named last before the group
        owner = metrics[at] if at >= 0 else None
        beside = owner and _METRIC_GAP.fullmatch(text, owner[1], start)
        if len(numbers) < 2:
            continue  # one number by "limit" is no ledger, even right after a counter's name (A13)
        found = numbers, (owner[2] if owner else ""), (owner[0] if beside else start, end)
        over = numbers.get("used", 0) + numbers.get("requested", 0) > numbers.get("limit", 0) > 0
        if over:
            return found  # with several counters listed, the overflowing one refused us
        best = best or found
    return best or ({}, "", None)


def _wait_hint(text: str) -> tuple[float, Any]:
    m = _WAIT.search(text)
    if m:
        return _seconds(m["span"]), m.span()
    m = _WAIT_HEADER.search(text)
    return (float(m[1]), m.span()) if m else (0.0, None)


def _quote(text: str, span: Any, fallback: str) -> str:
    """The provider's words on one line: the line that holds the numbers, never cut before them."""
    if span is None:
        piece = fallback[:QUOTE_CHARS * 3]
    else:
        start = text.rfind("\n", 0, span[0]) + 1
        stop = text.find("\n", span[1])
        if span[1] - start > QUOTE_CHARS:
            start = span[0]  # a long lead on the same line would push the numbers out
        piece = text[start:min(len(text) if stop < 0 else stop, start + QUOTE_CHARS * 3)]
    line = " ".join("".join(c if c.isprintable() else " " for c in piece).split())
    return line if len(line) <= QUOTE_CHARS else line[:QUOTE_CHARS - 3].rstrip() + "..."


def _choose_action(kind: str, ceiling: int, requested: int, too_long: bool, wait: float) -> str:
    if kind == "context":
        return "shrink"
    if kind in ("tpd", "rpd"):
        return "wait_long"
    if kind == "rate":
        return "wait" if wait else "unknown"
    if kind == "tpm":
        oversize = requested > ceiling if ceiling and requested else too_long
        if oversize:
            return "shrink"
    return "wait"


def read_api_limit(body: Any, status: Any = None) -> ApiLimit | None:
    """Classify an API error body. None is the separate answer "not a limit error" (A15).

    A result needs the provider's own words to state a full counter with numbers, an oversized
    call, or one of the listed throttle phrases (A10). The status code is accepted for the
    caller's convenience and never read: the same body always gets the same answer (A11).
    """
    text, sentence = _flatten(body)
    if len(text) > 2 * READ_EDGE:
        text = text[:READ_EDGE] + "\n" + text[-READ_EDGE:]
    metrics = _metrics(text)
    numbers, kind, core = _ledger(text, metrics)
    ceiling, requested = numbers.get("limit", 0), numbers.get("requested", 0)
    too_long, throttled = _TOO_LONG.search(text), _THROTTLED.search(text)
    wait, wait_span = _wait_hint(text)

    context = next((m for rx in _CONTEXT_NUMBERS if (m := rx.search(text))), None)
    if context and not kind:
        kind, core = "context", context.span()
        ceiling, requested = _number(context["cap"]), _number(context["ask"])
    elif not kind:
        fault = bool(_OTHER_FAULT.search(text))
        many = _MANY_TOKENS.search(text)
        if metrics and not fault and (throttled or too_long or many):
            kind, core = metrics[0][2], metrics[0][:2]
        elif too_long:
            kind, core = "context", too_long.span()
        elif numbers and _RATE_WORDS.search(text):
            kind = "rate"
        elif fault:
            return None
        elif many and not throttled and not wait and not _TOKEN_THROTTLE.search(text):
            kind, core = "context", many.span()
        elif throttled or many:
            kind, core = "rate", (throttled or many).span()
        else:
            return None

    if core and wait_span and max(core[1], wait_span[1]) - min(core[0], wait_span[0]) <= QUOTE_CHARS:
        core = min(core[0], wait_span[0]), max(core[1], wait_span[1])  # keep the wait in the quote
    # A real wait is passed on exactly as said (A8); only one longer than its window is dropped.
    absurd = wait > (WAIT_CAP_SHORT if kind in ("tpm", "rpm") else WAIT_CAP_DAY)
    wait = 0.0 if absurd else wait
    unit = {"t": "tokens", "c": "tokens", "r": "requests"}[kind[0]] if kind != "rate" else ""
    return ApiLimit(
        kind=kind, unit=unit, ceiling=ceiling, requested=requested, used=numbers.get("used", 0),
        action=_choose_action(kind, ceiling, requested, bool(too_long), wait),
        wait_seconds=wait, wait_cut=absurd, quote=_quote(text, core, sentence))


def retry_token_target(limit: ApiLimit | None) -> int:
    """Tokens to aim for when resending, or 0 for "do not guess".

    When earlier calls already hold over half of the minute, squeezing into the rest would
    gut the question, so the target uses the whole ceiling: wait for the window first.
    """
    if limit is None or limit.action != "shrink" or limit.ceiling <= 0:
        return 0
    room = limit.ceiling
    if limit.kind == "tpm" and limit.used <= limit.ceiling / 2:
        room -= limit.used
    target = int(room * RETRY_SHARE)
    return target if target >= MIN_USEFUL_TOKENS else 0


class CeilingMemory:
    """Latest ceiling per (provider, model). In memory only, safe from any thread.

    Callers do not spell provider names alike, so case and outer blanks are ignored (B7).
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic, ttl: float = CEILING_TTL_SECONDS):
        self._clock, self._ttl = clock, ttl
        self._lock = threading.Lock()
        self._known: dict[tuple[str, str], tuple[float, ApiLimit]] = {}

    def learn(self, provider: str, model: str, limit: ApiLimit | None) -> bool:
        if limit is None or limit.ceiling <= 0:
            return False
        with self._lock:
            self._drop_stale()
            self._known[_pair(provider, model)] = (self._clock(), limit)
        return True

    def recall(self, provider: str, model: str) -> ApiLimit | None:
        with self._lock:
            self._drop_stale()
            entry = self._known.get(_pair(provider, model))
        return entry[1] if entry else None

    def single_call_ceiling(self, provider: str, model: str) -> int:
        """Tokens one call may hold, or 0. Counts of calls and daily totals never qualify."""
        limit = self.recall(provider, model)
        return limit.ceiling if limit and limit.kind in ("tpm", "context") else 0

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            now = self._drop_stale()
            entries = sorted(self._known.items(), key=lambda item: item[0])
        return [{"provider": provider, "model": model, "kind": limit.kind, "ceiling": limit.ceiling,
                 "unit": limit.unit, "action": limit.action, "age_seconds": max(0.0, now - learned)}
                for (provider, model), (learned, limit) in entries]

    def _drop_stale(self) -> float:
        now = self._clock()
        for key in [k for k, (learned, _) in self._known.items() if now - learned > self._ttl]:
            del self._known[key]
        return now


def _pair(provider: Any, model: Any) -> tuple[str, Any]:
    return str(provider).strip().casefold(), model


# --- question two: monthly plan windows ------------------------------------------------

@dataclass(frozen=True)
class PlanLimit:
    engine: str = ""        # "" when neither the caller nor the text names one
    window: str = ""        # one of WINDOWS or ""
    resets_at: int = 0      # epoch seconds, never in the past; 0 means unknown
    reset_phrase: str = ""  # exact words about the reopening time; "" for a bare epoch
    span: tuple[int, int] | None = None  # where the notice sits in the original text


# One character for one character, so offsets still point into the original text.
_SAME_LENGTH = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'", "\u00b4": "'", "`": "'",
                              "\uff07": "'", "\u201c": '"', "\u201d": '"', "\u2212": "-"})
_ANSI = re.compile(r"\x1b\[[0-9;?]{0,33}[A-Za-z]")
_YOU = r"\byou(?:'?ve| have)"
_HOURS5 = r"(?:5|five)[\s-]{0,3}hours?"
_QUALIFIER = (rf"(?:(?:weekly|daily|session|usage|{_HOURS5}|opus|sonnet|haiku|fable|claude|ai|code|codex"
              r"|chatgpt|grok|gemini|antigravity|plan|free|pro|plus|max) )")
# Model families of the plan providers, with version and suffix ("gpt-5.1-codex", "Opus 4.5").
_VERSION = r"\d{1,2}(?:[.-]\d{1,2})?(?:-\d{8})?"
_MODEL = (rf"(?:(?:claude[\s-])?(?:opus|sonnet|haiku|fable)(?:[\s-]{_VERSION})?|claude[\s-]{_VERSION}(?:-(?:opus|sonnet|haiku))?"
          rf"|gpt[\s-]?\d(?:\.\d{{1,2}})?o?(?:[\s-](?:codex|mini|max|nano|pro|turbo)\b){{0,3}}"
          rf"|gemini(?:[\s-]{_VERSION})?(?:[\s-](?:pro|flash|lite|preview|ultra)\b){{0,3}}"
          rf"|grok(?:[\s-]{_VERSION})?(?:[\s-](?:fast|heavy|mini|code)\b){{0,3}})")
_NOTICE = _rx(rf"{_YOU} (?:hit|reached|exceeded) your (?:monthly spend |{_QUALIFIER}{{0,4}})limit\b(?! of\b)"
    rf"|{_YOU} (?:hit|reached|exceeded) your {_MODEL} {_QUALIFIER}{{0,2}}limit\b(?! of\b)|\byou(?:'?re| are) out of (?:extra )?usage\b"
    r"|(?<!disk\s)(?<!data\s)(?<!cpu\s)(?<!memory\s)(?<!storage\s)"
    rf"\b{_QUALIFIER}{{0,3}}(?:weekly|daily|session|usage|{_HOURS5})[\s_]limit[\s_](?:has been )?reached\b|\bquota exceeded for your plan\b"
    rf"|(?:{_YOU} )?\bexhausted your (?:daily )?(?:quota|capacity)\b(?: on this model\b)?"
    r"|\bquota exceeded for quota metric\b(?:[^'\"\n]{0,3}(?:'[^'\n]{1,200}'|\"[^\"\n]{1,200}\")){0,1}"
    r"|\bresource has been exhausted\b(?: \(e\.g\. check quota\))?|\bresource_exhausted\b")
_CONDITIONAL = re.compile(r"\b(?:if|when|once|unless|until|before|after|nếu|khi)\s{1,3}$", re.IGNORECASE)
_ONLY_AI = _rx(rf"session|{_HOURS5}|extra usage|claude")
_SPEND = _rx(r"monthly spend")
_CLAUDE_LINK = "cc_cli_limit_message"  # Claude Code's own mark; it outlives rewordings
_OWN_LINK = re.compile(r"claude\.ai|" + _CLAUDE_LINK, re.IGNORECASE)
_FOREIGN = _rx(r"\bads?\b|\badvert|\bcampaign|quảng cáo|chiến dịch|\bspend(?:ing)?\b|\bbudget|ngân sách"
               r"|mức chi|\bfacebook\b|\btiktok\b|\bbank\b|\bcredit card")
_SENTENCE_END = re.compile(r"[.!?](?=\s)|\n")
_BLANK_LINE = re.compile(r"\n\s{0,198}\n")
_ENGINE_NAMES = (
    ("claude-code", _rx(r"\bclaude\b|\banthropic\b|cc_cli_limit_message")),
    ("codex", _rx(r"\bcodex(?:\b|_)|\bchatgpt\b|\bopenai\b")),
    ("grok-cli", _rx(r"\bgrok\b|\bsupergrok\b|\bx\.ai\b|\bxai\b")),
    ("antigravity-cli", _rx(r"\bantigravity\b")),
    ("gemini-cli", _rx(r"\bgemini\b")),
)
_WINDOW_WORDS = ((WINDOW_5H, _rx(rf"\b{_HOURS5}|\bsession\b")), (WINDOW_WEEK, _rx(r"\bweekly\b")),
                 (WINDOW_DAY, _rx(r"\bdaily\b|per[\s_-]?day")))

_EPOCH = re.compile(r"(\d{13}|\d{10})(?!\d)")
_PIPE = re.compile(r"\s{0,3}\|\s{0,3}(?=\d)")
_INTRO = _rx(r"\b(?:resets?|resetting|renews?|try again|retry|available again)\b"
             r"(?P<prep>(?: (?:at|on|in|after|by|about|around|approximately)\b){0,2})[\s:~]{0,3}")
_OTHER_RESET = re.compile(r"(?:password|passcode|key|token|mật khẩu|khoá|khóa)\s{0,3}$", re.IGNORECASE)
_AFTER_SPAN = re.compile(rf"{_DURATION}(?!\s{{1,3}}(?:of|after)\b)", re.IGNORECASE)
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_MONTH = rf"(?P<mon>{'|'.join(_MONTHS)})[a-z]{{0,6}}\.?"
_DATES = (
    _rx(rf"{_MONTH} (?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?:[\s,]{{1,3}}(?P<y>\d{{4}}))?(?![\d:])"),
    _rx(rf"(?P<d>\d{{1,2}})(?:st|nd|rd|th)? {_MONTH}(?:[\s,]{{1,3}}(?P<y>\d{{4}}))?(?![\d:])"),
    re.compile(r"(?P<y>\d{4})-(?P<mon>\d{2})-(?P<d>\d{2})(?!\d)"),
)
_RELATIVE = re.compile(r"(?:(today)|(tomorrow))\b", re.IGNORECASE)
_WEEKDAY = re.compile(rf"({'|'.join(_DAYS)})(?:s|nes|rs|ur)?(?:day)?\b\.?", re.IGNORECASE)
_GLUE = re.compile(r"[\s,]{0,3}(?:(?:at|on)\b|t(?=\d))?\s{0,3}", re.IGNORECASE)
# A bare "7", or "3:40 hours", may be a length of time, so neither counts as a clock (C6).
_CLOCK = re.compile(r"(?:(?P<word>(?:12\s)?noon|(?:12\s)?midnight)\b"
    r"|(?P<h>\d{1,2})(?::(?P<mi>\d{2})(?::(?P<s>\d{2})(?:\.\d{1,9})?)?(?:\s{0,3}(?P<ap>[ap])(?:m\b|\.m\b\.?))?"
    r"|\s{0,3}(?P<ap2>[ap])(?:m\b|\.m\b\.?)))(?![\d:])(?!\s{0,3}(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s|left|remaining)\b)",
    re.IGNORECASE)
_ZONE = re.compile(r"\s{0,3}\((?P<paren>[A-Za-z0-9_+\-/: ]{1,44})\)"
                   r"|\s{0,3}\b(?P<bare>(?:UTC|GMT)(?:[+-]\d{1,2}(?::?\d{2})?)?)(?![\w+-])|(?P<z>Z)\b", re.IGNORECASE)
_OFFSET = re.compile(r"(?:UTC|GMT|Z)?\s?(?:([+-])(\d{1,2})(?::?(\d{2}))?)?", re.IGNORECASE)

_URL = re.compile(r"https?://[^\s\"'<>]{1,2000}", re.IGNORECASE)
_URL_REST = re.compile(r"[^\s\"'<>]{0,2000}")
_LABEL = _rx(r"\b(?:\d{4}-\d\d-\d\d[t\s]\d\d:\d\d(?::\d\d)?(?:[.,]\d{1,9})?z?|[45]\d\d"
    r"|(?:exit(?:ed)?|returned)(?: with)?(?: code| status)? \d{1,3}|stderr|stdout|process|command|tool"
    r"|(?:api|http|[a-z]{1,14}_)?errors?|warning|notice|fatal|failed|status|code|type|message|details?|result"
    r"|api|http|is_error|true|null|claude|ai|codex|chatgpt|openai|grok|antigravity|gemini|google|cli)\b")
_CONNECTIVE = re.compile(r"\W*(?:(?:and|or|please|then|you can|also)\W*)+", re.IGNORECASE)
_REMINDER = _rx(r"^[^\w/]{0,7}(?:(?:and|or|please|then|you can|also)[\s,]{1,3}){0,3}"
    r"(?:upgrade|try|retry|wait|run\s{1,3}/|visit|switch to|raise it|contact your|ask your|purchase|request more"
    rf"|to (?:get|continue|increase)|resets?|(?:check|see) your|your {_QUALIFIER}{{0,3}}(?:limit|quota|usage|plan|access)"
    r"|/[a-z]|(?:vui lòng |hãy |xin )?thử lại)")
# Separators between the parts of a notice: sentence ends and the mid-line dots tools print.
_PIECES = re.compile("[.!?\n\x00\u00b7\u2219\u2022\u2027\u22c5\u30fb|;]+")
_PLAN_WORD = _rx(r"\b(?:usage|limits?|quota|plan|credits?|billing|settings|subscription|resets?|access|admin"
                 r"|again|another model|upgrade|raise it|pro|plus|max|extra-usage)\b|thử lại")

# --- "is the whole text the notice?" (D1): every piece must be one of three known origins.
_TOOL = (r"(?:claude(?:[\s_-](?:code|ai|cli))?|openai(?:-oauth)?|(?:codex|gemini|antigravity)(?:[\s-]cli)?|chatgpt"
         r"|grok(?:[\s-](?:build|cli))?|xai|anthropic(?:-cli)?|google)")
_PLANS = ("free", "go", "plus", "pro", "max", "team", "business", "enterprise", "ultra", "heavy")
_FAULT = (r"(?:(?:fatal|api|http|tool(?:[\s_-]call)?|command|process|request|execution)[\s_-]){0,2}"
          r"(?:err(?:ors?)?|warn(?:ing)?|fatal|fail(?:ed|ure))")
_EXIT_NUMBER = r"\s?[:=]?\s?-?\d{1,10}"
# Machine print, never a sentence. An HTTP code or an exit number counts only beside its label.
_LABELLED = (
    rf"(?:(?:process|command|{_TOOL}) )?(?:has )?(?:exited|failed) with (?:an? )?(?:exit )?(?:code|status){_EXIT_NUMBER}\b"
    rf"|(?:with )?exit[\s_]?(?:code|status){_EXIT_NUMBER}\b"
    r"|(?:with )?(?:http(?:/\d(?:\.\d)?)?(?: status)?(?: code)?|status code|error(?: code)?)\s?[:=]?\s?[45]\d\d\b(?: too many requests\b)?"
    rf"|{_FAULT}\s{{0,3}}[:(\[]{{0,2}}\s?(?:code\s?[:=]?\s?)?[45]\d\d\b"
    rf"|[45]\d\d[\s:]{{1,3}}(?:{_FAULT}|too many requests)\b|[45]\d\d(?= resource_exhausted)"
    rf"|(?:{_FAULT}|stderr|stdout|info|debug)(?![\w@/]|[.'-]\w)")
# A time or a tool's name may be the answer itself ("17:00", "Claude"), so it needs company on its line.
_STAMP = (
    r"\d{4}[-/]\d\d[-/]\d\d[t\s]{1,3}\d\d:\d\d(?::\d\d(?:[.,]\d{1,9})?)?\s?(?:z|utc|gmt|[+-]\d\d:?\d\d)?(?![\w:])"
    r"|\d\d:\d\d(?::\d\d(?:[.,]\d{1,9})?)?\s?(?:z|utc|gmt)?(?![\w:]| [ap]\.?m\b|\s{0,3}(?:-|\u2013|to\b|until\b)\s{0,3}\d)")
_MACHINE = _rx(rf"(?P<alone>{_LABELLED})|{_STAMP}|{_TOOL}(?![\w@/]|[.'-]\w)")
_COMPANY = _rx(rf"(?<![\w/.])(?:{_LABELLED})")
# Commands about the plan speak for themselves; the others say nothing until their gloss does.
_PLAN_COMMAND = (r"/(?:upgrade|usage|limits?|log(?:in|out)|models?|stat(?:us|s)|billing|plans?|account|cost|credits"
                 r"|extra-usage|rate-limit-options|subscription|quota)(?![\w/-]|\.\w)")
_COMMAND = (rf"(?:{_PLAN_COMMAND}|/(?:help|clear|compact|new|resume|continue|quit|exit|config|settings|support|feedback"
            r"|doctor|fast|effort)(?![\w/-]|\.\w))")
_COMMAND_LIST = _rx(rf"(?:(?P<label>[a-z][a-z' -]{{0,{_S}}}?)\s?:\s{{0,3}})?{_COMMAND}"
                    rf"(?:(?:\s?[,|]\s?| )(?:(?:or|and) )?{_COMMAND})*(?=\s*(?:$|[\n.,;|)\]\u00b7\u2219\u2022]))")

# Provider pages about plan, account and limits. A home page, a product page, a technical manual or
# someone's own document is an answer, so an address needs a word that says so and none that is unknown.
_PLAN_HOSTS = tuple(
    "claude.ai claude.com anthropic.com openai.com chatgpt.com x.ai grok.com console.anthropic.com platform.claude.com"
    " platform.openai.com chat.openai.com accounts.x.ai console.x.ai antigravity.google one.google.com gemini.google.com"
    " cloud.google.com console.cloud.google.com gemini.google aistudio.google.com ai.google.dev codeassist.google.com".split())
_DOC_WORDS = frozenset("billing pricing plans limit limits subscription subscriptions credits quota quotas".split())
_SURE_WORDS = _DOC_WORDS | frozenset("usage account plan upgrade status settings supergrok".split())
_SIDE_WORDS = frozenset(
    "explore pro plus max team business enterprise free codex org organization admin iam manage overview docs api console"
    " general claude code gemini chatgpt grok antigravity google ai openai anthropic rate extra purchase help articles"
    " article answer faq support about your the how what are with for and change cancel view check understand"
    " understanding using use work works length message weekly daily session window reset tier tiers premium compare spend"
    " guide guides best practices profile".split())
_LINK = _rx(r"(?:https?://)?(?:[a-z0-9-]{1,63}\.){1,3}[a-z]{2,6}(?![\w@])(?:[/?#][^\s\"'<>]{0,2000})?")
_MAIL = _rx(r"\b(?:support|help|sales|billing|contact)@(?:[a-z]+\.)?(?:claude\.(?:ai|com)|anthropic\.com|openai\.com|x\.ai|google\.com)\b")

# Placeholders for recognised things inside a sentence, one character for one.
_PAGE, _AT, _SPAN, _TOOLS, _PLAN, _RUN, _ODD_RUN, _NAME, _SOFT_PLAN, _MODELS, _HELP = map(chr, range(0xE001, 0xE00C))
_BRAIN = f"[{_TOOLS}{_MODELS}]"
_CLI = _rx(rf"'{_PLAN_COMMAND}'|{_PLAN_COMMAND}|'?\b(?:claude|codex|grok|gemini|agy) (?:login|logout|--model)\b'?|(?<![\w-])--model\b")
_BRAINS = _rx(rf"\b(?:grok build|{_MODEL}|{_TOOL})(?![\w@/]|\.\w|'(?!s\b)\w|-\w)")
_AI = re.compile(r"(?!google\b)" + _BRAINS.pattern, re.IGNORECASE)  # a Google account is mostly mail
_ONE_MODEL = _rx(_MODEL)
_NEW_COMMAND = re.compile(r"(?<![\w/.:])/[a-z][a-z-]{2,}(?![\w/.-])")
_PLAN_NAME = re.compile(  # a bare "Pro" may be a phone; with "plan" beside it, or as SuperGrok, it is a plan
    r"\b(?:(?:Plus|Pro|Max|Ultra|Heavy|plus|pro|max|ultra)\s(?:plan|tier|subscription)|SuperGrok(?:\s(?:Heavy|Lite))?|X\sPremium\+?"
    r"|(?:ChatGPT|Claude|Codex|Gemini|Google\sAI)\s(?:Go|Plus|Pro|Max|Team|Business|Enterprise|Ultra))(?![\w'-])")
_TEAM_PLAN = re.compile(  # shops have those too
    r"\b(?:Free|Go|Team|Business|Enterprise|free)\s(?:plan|tier|subscription)\b")
_BARE_NAME = re.compile(r"\b(?:(?<=to )Go|Plus|Pro|Max|Team|Business|Enterprise|Ultra)(?![\w'-])")
_LENGTH = _rx(rf"(?:{_DURATION}|\b(?:\d{{1,3}}|five|few)[\s-](?:minute|hour|day)s?\b"
              r"(?! (?:usage|limits?|windows?|resets?|quota|allowance)\b))")
_TIMED = re.compile(_INTRO.pattern + r"|\b(?P<until>until|till|after|before|by|at)\s", re.IGNORECASE)

# Words a line reworded beside Claude Code's own mark may hold; one word outside means unknown origin.
_WORDS = frozenset(
    "a an the this that your you you've you're it is are was has have been will can may to for from in into on of at by"
    " with and or if when until after again now more extra higher current new monthly weekly daily session hour hours usage"
    " used limit limits quota plan subscription credit credits balance billing cap spend spending account settings model"
    " organization period hit reached exceeded exhausted passed up out all raise increase continue keep working using wait"
    " try upgrade manage change adjust see check visit get add buy purchase lift reset resets renew renews here please"
    " claude code full paused stopped".split())

# --- Provider advice (D1, type 3). A sentence is advice only when these patterns join up from its
# first word to its last. Each carries points: 2 can only mean a plan or a tool, 1 could also be
# daily life ("your plan", "another account"), 0 says nothing. A sentence needs 2.
# It may ask for what D1 lists and nothing else: wait, try again, upgrade, buy more, change model,
# sign in, look at a plan or account page, turn to the admin or the provider's support.
_ANY = r"(?:your|the|a|an|any|this)"
_MORE = r"(?:more|extra|additional|higher|bigger|larger|greater|increased|further)"
_KIND = (r"(?:weekly|daily|monthly|hourly|5-hour|five-hour|session|rate|usage|plan|token|message|spend|spending|current"
         rf"|remaining|overall|account|subscription|organization|{_BRAIN})")
_USAGE = (rf"(?:(?:{_ANY}|{_MORE}|some|{_KIND}) )*(?:usage (?:limits?|credits?|quotas?|allowance|settings|page|dashboard|window|cap|tier)"
          rf"|plan (?:limits?|usage|quota|allowance)|remaining (?:usage|quota)|{_BRAIN} (?:usage|limits?|quota|credits))"
          rf"|{_MORE} usage|usage credits")
_LIMIT = (rf"(?:{_ANY} )?(?:(?:{_MORE}|{_KIND}) )+(?:limits?|quotas?|allowance|allotment|cap)"
          r"|your (?:limits?|quota|allowance|allotment|cap)|(?:a )?limit increase")
_BETTER = rf"(?:(?:{_ANY}|new) )?(?:{_PLAN}|{_BRAIN} (?:{_NAME} )?(?:plan|subscription|tier))"
_HIGHER = (rf"(?:(?:{_ANY}|new) )?(?:{_SOFT_PLAN}|(?:higher|bigger|larger|paid) (?:usage )?(?:plan|tier|subscription))"
           rf"|(?:(?:a|the) )?(?:plan|tier) with {_MORE} (?:usage|limits?)")
_OWN_PLAN = (r"your (?:current |existing )?(?:plan|subscription|tier)"
             r"|(?:another|a different|a new|the next) (?:plan|subscription|tier)|plans|tiers")
_CREDITS = (rf"(?:some )?(?:more|extra|additional|usage|prepaid|api) (?:usage )?credits?|(?:the )?credits? for {_MORE} usage")
_FUNDS = (r"(?:some )?credits?(?: to your (?:account|balance|plan))?|(?:some |more )?funds(?: to your (?:account|balance|plan))?")
_ACCOUNT = rf"(?:(?:another|a different|a second|your other) (?:{_BRAIN} )?account|accounts)"
_DOCS = (
    rf"(?:(?:the|your|our) )?(?:{_BRAIN} )?"
    r"(?:(?:billing|pricing|account|usage|plan|subscription|status|help|support|limits?|rate limits?|usage limits?|plans)"
    r" (?:page|guide|table|settings|dashboard|docs|documentation|center|centre|portal|article|details|overview|options"
    r"|faq)|documentation|docs)")
_OTHER_MODEL = (r"(?:(?:another(?: (?:smaller|lighter|cheaper|faster|different))?"
                r"|(?:an?|the|some)(?: other)? (?:smaller|lighter|cheaper|faster|different))"
                rf" (?:{_BRAIN} )?model|(?:smaller|lighter|cheaper|faster|different) models)")
_STAFF = (rf"(?:(?:your|the|an?) )?(?:(?:workspace|organization|org|account|plan|team|billing|google|{_BRAIN}(?:'s)?) )?"
          r"(?:admins?|administrators?|support(?: team)?|sales(?: team)?|help desk)"
          r"|(?:your|the) (?:workspace|organization|org|account|plan|team|subscription) (?:owner|manager)")
_HALF_DAY = (rf"(?:(?:a|an|another|about|around|at least|the next|just|up to) )*(?:{_SPAN}"
             r"|(?:few|couple of|little) (?:minutes|hours|days|while)|while|bit|moment|hour|minute|day|little)")
_RESET = (rf"(?:(?:your|the|its|next|scheduled|{_KIND}) )*reset(?: time| date)?|your (?:{_KIND} )*renewal(?: date)?"
          r"|your (?:plan|subscription) (?:to )?(?:resets?|renews?)")
_POOL = (rf"(?:(?:{_ANY}|{_KIND}) )*(?:(?:your|the|next|{_KIND}) (?:limits?|quotas?|usage|allowance|allotment|credits|usage period)"
         rf"|{_KIND} (?:(?:limit|usage) )?(?:window|cap))")
_REFILLED = (r"(?:(?:has|have|is|are|was|were|gets?|will|be|been|comes?|just|fully|next) )*"
             r"(?:resets?|renews?|renewed|refresh(?:es|ed)?|reopen(?:s|ed)?|opens?(?: up)?|opened|restored|replenished"
             r"|refilled|back|available|lift(?:s|ed)?|clear(?:s|ed)?|rolls? over|ends?|expires?|expired|passes|passed"
             r"|returns?|frees? up|starts? over|over)(?: again)?")
_REOPENED = rf"(?:until|till|after|once|when|as soon as|before|at|on|following|by) (?:{_RESET}|{_POOL} {_REFILLED})"
_IN_FORCE = (rf"(?:while|as long as) {_POOL} (?:(?:is|are|remains?|stays?) "
             r"(?:in force|in effect|in place|active|reached|exhausted|on)|lasts?|applies)")
_UPGRADED = (rf"(?:if|once|when|after|because) (?:(?:your (?:{_BRAIN} |{_NAME} )?(?:plan|subscription)|{_BETTER})"
             r" (?:(?:was|has|is|been|just|recently|already) )*(?:upgraded|changed|renewed|updated)"
             r"|(?:you|you've|you have) (?:just |already |recently )?(?:upgraded?(?: your (?:plan|subscription))?|changed plans"
             r"|(?:changed|renewed) your (?:plan|subscription))(?: recently)?)")
_LIFT, _THE_CAP = r"(?:raise|increase|lift|extend)", rf"(?:the|this) (?:{_KIND} )*(?:limits?|quota|cap)"
_TAKE = (r"(?:get|buy|purchase|choose|pick|select|consider|subscribe to|sign up for|switch to|move(?: up)? to|change to|go to|step up to)")
_WORK = (r"(?:continue|keep going|keep working|carry on|proceed|resume|keep coding)(?: (?:working|work|your work|your session))?"
         r"(?: (?:now|right away|immediately|sooner|today|past (?:the|your|this) limit"
         r"|without (?:interruptions?|wait(?:ing)?|a break|delays?)))?")
_BAD = r"(?:a mistake|an error|wrong|incorrect|in error|a bug)"
_TROUBLE = r"(?:this|it|(?:the|this) (?:error|problem|issue|message|limit))"
_FAULTY = (rf"if (?:{_TROUBLE} (?:(?:still )?(?:persists|continues|remains)|keeps (?:happening|coming back)|happens again"
           rf"|does(?: not|n't) go away)|(?:you (?:think|believe|feel|suspect) )?(?:that )?{_TROUBLE}"
           rf" (?:is|was|looks|seems|appears)(?: to be)?(?: like)? {_BAD})")
_LEFT = (r"(?:(?:what is|what's|how much(?: usage| quota)?(?: is| you have)?|whatever is) (?:left|remaining)"
         r" (?:on|in|of) your (?:plan|quota|allowance|limits?|subscription|usage)"
         r"|(?:what|how much(?: usage| quota)?) your (?:plan|quota|subscription) (?:still )?has (?:left|remaining)"
         r"|how much (?:usage|quota) (?:(?:is|you have|you still have) )?(?:left|remaining)"
         r"|how much (?:usage|quota|of your (?:plan|quota|usage|allowance)) (?:you have used|you've used|is used|is left))")
_WHEN_BACK = rf"when (?:{_POOL} {_REFILLED}|your (?:\w+ )?(?:limit|quota|usage) resets)"


def _moves(after: str, *rows: tuple[int, str]) -> list[tuple[re.Pattern[str], int, str]]:
    whole = "" if after in ("next", "then", "aim", "report") else r"(?![\w'/-])"
    return [(re.compile(rf"(?:{pattern}){whole}"), points, after) for points, pattern in rows]


# What may go with an instruction anywhere in the sentence.
_WITH = (
    (2, f"{_REOPENED}|{_IN_FORCE}|{_UPGRADED}"),
    (2, rf"if (?:you|you'd) (?:need|want|like|require) (?:{_USAGE}|{_CREDITS})|if {_POOL} (?:looks|seems|is|appears) {_BAD}"),
    (1, rf"if (?:you|you'd) (?:need|want|like|require) (?:{_LIMIT}|to {_WORK})|if you (?:cannot|can't) wait"),
    (0, _FAULTY),
    (2, rf"(?:(?:at|on|via|from|in|under|here|see|visit|through) )?(?:the )?\(?{_PAGE}\)?"),
    (0, rf"(?:at|on|via|through) {_HELP}"),
    (2, rf"(?:with|using|via|through) {_RUN}(?: {_BRAIN})?"),
    (2, rf"for (?:\d+x )?(?:{_USAGE})|(?:with|on|through) (?:{_BETTER})"),
    (1, rf"(?:for|about|regarding|on) (?:{_LIMIT}|{_CREDITS}|{_MORE} (?:limits|prompts))"),
    (1, rf"to avoid (?:hitting|reaching) (?:this|the|your) limit(?: again)?|(?:to )?(?:keep|continue) us(?:e|ing) {_BRAIN}"
        rf"|to skip the wait|to (?:learn|read|see|understand) (?:more )?(?:about )?how (?:{_KIND} )*limits (?:work|are calculated|apply)"),
    (2, rf"to (?:see|check|find out|know|learn) (?:{_WHEN_BACK}|{_LEFT})"),
    (1, r"to (?:see|check|find out|know|learn) (?:where you stand|when you can (?:send prompts|continue|resume|start)(?: again)?)"
        r"|to (?:stretch|save|preserve|conserve) (?:your )?(?:remaining )?(?:usage|quota|credits)"),
    (1, rf"instead of (?:your (?:plan|subscription|{_BRAIN} plan)|{_BETTER}|waiting)|for how (?:{_KIND} )*limits work"
        r"|for plan (?:details|options)|for help with your (?:plan|account|limits?|usage)"),
    (1, r"(?:in|from|under|on|through|via) (?:(?:your|the) )?"
        rf"(?:(?:billing|account|usage|plan|subscription|admin|workspace|organization|{_BRAIN}) )+"
        r"(?:settings|page|dashboard)|(?:in|from|under) (?:your )?billing"),
    (0, rf"(?:in|from|under) (?:your |the )?settings|(?:to|and) {_WORK}"),
    (1, rf"from (?:{_STAFF})|(?:when|once|after) the window (?:reopens|resets|rolls over)"),
    (0, r"(?:for (?:more |other )?(?:details|information|info|options|plans|help)|for (?:service )?updates|(?:right )?now"
        r"|immediately|directly|instead|for now|in the meantime|meanwhile|temporarily"
        r"|to avoid (?:(?:any|more|further|future|additional) )?(?:delays?|interruptions?|wait(?:ing)?|downtime)"
        rf"|to avoid being (?:cut off|interrupted|blocked)(?: again)?|if you need {_MORE} (?:room|capacity|access|messages|prompts))"))
_CLOCKED = (
    (0, rf"{_AT}|(?:in|for|after|another|within) {_HALF_DAY}|{_HALF_DAY}|later(?: today| on)?|again|tomorrow|tonight|today"
        r"|soon|shortly|until (?:then|later|tomorrow)|once more"),)
_PROMPTS = (r"(?:send|submit|enter) (?:another|a new|new|more|any more) prompts?"
            r"|(?:send|submit|resend|resubmit|rerun|run|repeat|enter|type)"
            r" (?:your|the|this|another|a new|more|new|any more) (?:last |next )?prompts?(?: again|(?= (?:when|once|after|until|if)\b))")
_TIMED_CORES = (
    (0, r"(?:wait|hold off|stand by|hang on|sit tight|be patient|pause|take a (?:short )?break|come back|check back|return)(?: here)?"),
    (0, r"(?:continue|resume|proceed|start again)(?: (?:your work|working|(?:this|your) session))?"
        r"|pick (?:(?:this|it|things) (?:back )?up|up)(?: where you left off)?"),
    (2, rf"wait for (?:{_RESET}|{_POOL} to {_REFILLED})|wait out (?:the|your) (?:{_KIND} )*limit"),
    (2, _PROMPTS))
_THIS_JOB = r"(?:request|prompt|command|message|task)"
_RETRY = (rf"retry(?: (?:(?:your|the|this) (?:last )?{_THIS_JOB}|later|again))?"
          rf"|try (?:(?:your|the|this) (?:last )?{_THIS_JOB} )?(?:again|once more|later)")
_SENT_CORES = (
    (1, r"(?:send|submit|resend|resubmit|rerun|run|repeat) (?:your|the|this|another|a new|more|new)"
        r" (?:last |next )?(?:requests?|prompts?|command|messages?|task)|try it again|give it another try"),)
_MODEL_CORES = (
    (1, rf"(?:use|select|choose|pick|try|continue with|keep going with|carry on with) (?:the )?{_MODELS}(?: model)?(?: instead)?"),)
# Weak on their own, but "... to continue" tells they are what stands between the user and the tool.
_GATE_CORES = (
    (1, f"{_TAKE} (?:{_HIGHER})"),
    (1, rf"(?:use|select|choose|pick|try|continue with|(?:switch|change|move|fall back|drop down) to) {_OTHER_MODEL}(?: instead)?"),
    (1, rf"upgrade|(?:get|switch to|move(?: up)? to|change to|subscribe to) {_NAME}"
        rf"|(?:choose|pick|select|switch to|move to|change to|buy|purchase|change|switch|renew) (?:{_OWN_PLAN})"),
    (1, rf"(?:raise|increase|lift|extend|get|unlock|request|ask for|apply for) (?:{_LIMIT})"
        rf"|(?:buy|purchase|add|load|get|request) (?:{_FUNDS}|{_CREDITS})|top up(?: your (?:account|balance|credits?))?"),
    (1, r"(?:turn on|switch on|enable|activate|set up|use) auto(?:matic)?[- ](?:top[- ]?ups?|reloads?|recharges?|refills?)"),
    (1, r"(?:(?:use|switch to|try|change|switch|select)|(?:log|sign) in (?:with|to|using)|login (?:with|to))"
        rf" {_ACCOUNT}|(?:use|switch to|add|connect|set|try|enter) (?:an?|your)(?: own)? (?:{_BRAIN} )?api key"))
_PLAN_CORE = (2, f"(?:{_TAKE}|upgrade to|go for|try|activate) (?:{_BETTER})")
_LOOK = r"(?:visit|see|check|view|open|go to|read|look at|review|consult|browse|manage|head to|refer to|find|monitor)"
_CORES = (
    (2, rf"(?:switch|change|move|swap|fall back|drop down|drop|go back|go) (?:over )?to (?:the )?{_MODELS}(?: model)?"
        rf"|(?:switch|change) models?|restart(?: {_TOOLS})? with {_RUN} {_MODELS}"),
    (2, rf"upgrade (?:your (?:account|(?:{_BRAIN} |{_NAME} )?(?:plan|subscription|tier))|to (?:{_HIGHER}|{_NAME})|plans?|{_BETTER})"),
    (2, r"(?:buy|purchase|add|get|load|unlock|request|turn on|switch on|enable|activate|set up|use|manage)"
        rf" (?:{_MORE} (?:{_KIND} )?usage|usage credits)"
        rf"|(?:raise|increase|extend|adjust|manage) your (?:{_KIND} )*(?:usage|rate|plan) limits?"),
    (2, rf"(?:buy|purchase|top up) (?:{_CREDITS})|top up (?:{_OWN_PLAN}|{_BETTER})"),
    (1, rf"(?:adjust|manage) (?:{_LIMIT}|{_OWN_PLAN})|(?:switch|change) (?:your|the) model"),
    (2, rf"(?:(?:contact|ask|reach out to|talk to|speak to|speak with) (?:{_STAFF}) (?:to|about)|(?:have|get) (?:{_STAFF})(?: to)?)"
        rf" {_LIFT} (?:{_THE_CAP}|{_LIMIT})"),
    (0, r"(?:select|choose|pick|try) (?:another|a different)(?: one)?"),
    (2, rf"(?:{_LOOK}|take a look at|use|look up) (?:{_PAGE}|{_USAGE}|(?:the |your )?(?:model (?:picker|menu)|reset time))"),
    (2, rf"(?:see|check|view|show|find out|know) (?:{_LEFT}|{_WHEN_BACK})"),
    (1, rf"(?:{_LOOK}|show|look up|compare) (?:{_DOCS}|{_LIMIT}|(?:your )?(?:remaining|available) credits|your usage|usage"
        r"|plans|plan options|available plans|upgrade options|status)"),
    (1, r"(?:learn|read|find out|see) (?:more )?(?:about )?"
        rf"(?:when it resets|{_LIMIT}|how (?:{_KIND} )*limits (?:work|are calculated|apply))"),
    (0, rf"get {_MORE} (?:messages|prompts|requests|capacity|access|headroom)"))
_REACH = r"(?:contact|email|e-mail|ask|reach out to|talk to|talk with|speak to|speak with|write to|get in touch with)"
_STAFF_CORES = (
    (1, rf"(?:{_REACH}|message|check with|notify|let) (?:{_STAFF})(?: know)?|(?:contact|reach out to) {_TOOLS}"),
    (2, rf"{_REACH} (?:(?:the )?{_TOOLS}(?:'s)? (?:support|sales|help)(?: team)?|{_PAGE})"),
    (1, r"open (?:a|an) (?:support )?ticket|(?:file|submit) a support ticket"))
_IN = r"(?:(?:log|sign) in|login)"
_LOGIN_CORES = (
    (2, r"(?:log|sign) (?:back )?in(?: again| once more| one more time)|(?:log|sign) back in|re-?login|re-?authenticate"
        r"|authenticate (?:again|once more)|(?:log|sign) out,? (?:and|then|and then) (?:(?:log|sign) )?(?:back )?in(?: again)?"),
    (2, rf"{_IN} (?:to|with|using) (?:your|a|another|a different) (?:{_BRAIN}|{_NAME}|{_BRAIN} {_NAME}|{_PLAN})"
        r" (?:account|plan|subscription)|refresh your (?:login|credentials|access token|sign-in)"),
    (1, rf"(?:{_IN}|authenticate)(?: to your account)?"),
    (2, rf"(?:(?:run|use|type|enter|try|execute|launch|do|check|see) )?{_RUN}(?: {_BRAIN})?(?:(?:,| or| and|, or) {_RUN})*(?: again)?"),
    (0, rf"(?:(?:run|use|type|enter|try|execute) )?{_ODD_RUN}(?: to start a (?:new|fresh) (?:session|conversation|chat))?"))
_OPEN = [  # how a sentence may begin
    *_moves("next",
            (0, r"(?:please|kindly|or|and|then|also|alternatively|otherwise|instead|now|meanwhile|simply|just|until then"
                r"|in the meantime|for now|tip:|hint:|note:|next|try|consider),? "),
            (0, r"(?:you|you'll|you'd) (?:(?:can|may|could|should|must|will|might|also|now|still|always|need to|have to"
                r"|want to|either|instead|simply|just|be able to) )+"),
            (0, r"(?:to|if you want to|if you'd like to|if you need to|for) (?=[^,]*, )"),
            (0, rf"(?:{'|'.join(p for w, p in _WITH if w == 0)}), "),
            *((points, rf"(?:{pattern}), ") for points, pattern in _WITH if points)),
    *_moves("aim", (0, rf"(?:to|if you (?:want|need|wish) to|if you'd like to) {_WORK}, (?:please |you can |you may )?")),
    *_moves("report", (0, rf"{_FAULTY}, (?:please |you can |you may )?"))]
_START = [
    *_moves("clock", *_TIMED_CORES), *_moves("sent", *_SENT_CORES), *_moves("staff", *_STAFF_CORES),
    *_moves("model", *_MODEL_CORES), *_moves("gate", *_GATE_CORES), *_moves("plan", _PLAN_CORE),
    *_moves("done", *_CORES, *_LOGIN_CORES),
    # Restarting is software talk ("restart to load the settings") unless the plan is given as the reason.
    *_moves("restart", (0, rf"(?:restart|relaunch|reopen)(?: {_TOOLS})?"))]
_ON = [
    *_moves("then", (0, rf"(?:,| -|:|;)? (?:(?:and|or|then|to(?! (?:{_RUN}|{_ODD_RUN}))|by|about|before|after|so) )?"
                        r"(?:(?:then|you|please|also|you can|instead) )?")),
    *_moves("done", *((points, rf",? (?:{pattern})") for points, pattern in _WITH), (2, rf"(?::| -)? \(?{_PAGE}\)?"))]
_GATED = _moves("done", (1, rf",? to {_WORK}")) + _ON
_OF_TIME = [
    *_moves("clock", *((points, rf",? (?:{pattern})") for points, pattern in _CLOCKED + _WITH)),
    *_moves("then", (1, rf",? or (?={_TAKE} (?:{_HIGHER}))"))]
# "Try again" speaks for itself first or after a wait, but adds nothing to "Send the form and ...".
_FIRST, _NOT_FIRST = (_OPEN + _moves("clock", (points, _RETRY)) + _START for points in (2, 0))
_MOVES = {
    "next": _FIRST, "then": _NOT_FIRST, "gate": _GATED, "model": _GATED, "done": _ON,
    "aim": [(rx, points + (after in ("gate", "model")), after) for rx, points, after in _NOT_FIRST],
    "report": [(rx, points + (after == "staff"), after) for rx, points, after in _NOT_FIRST],
    "staff": _moves("done", (1, rf",? {_FAULTY}"), (1, rf" at {_HELP}(?: {_FAULTY})?")) + _ON,
    "plan": _moves("done", (0, rf" for {_MORE} (?:room|capacity|headroom|access|messages)")) + _ON,
    "sent": _OF_TIME + _ON,
    "clock": _OF_TIME + [(rx, points, "next" if after == "then" else after) for rx, points, after in _ON],
    "restart": [
        *_moves("done", (2, rf" (?:{_REOPENED}|{_UPGRADED})")),
        *_moves("then", (0, rf" (?:to|and|and then) (?=(?:switch|change|move) to (?:{_MODELS}|{_OTHER_MODEL}))"))]}
_GERUNDS = {(verb[:-1] if verb.endswith("e") else verb) + "ing": verb for verb in (
    "upgrade use change purchase raise increase resume continue reduce save choose activate enable authenticate take manage"
    " stretch wait switch add buy send contact ask try check visit select pick request enter start read view open sign"
    " log").split()} | {"getting": "get", "logging": "log"}
# A label introduces commands or names a chore of the plan; "Redirect now points to:" does neither.
_COMMAND_LABEL = re.compile(
    r"(?:(?:your|the|some|these|other|available|useful|helpful|related|quick|slash|supported|suggested|valid|possible|more"
    r"|next|following|all|built-in|try|use|run|one of|you can (?:use|run|try)|recommended) )*"
    r"(?:commands?|options?|shortcuts?|choices|actions?|steps|these|try|use|run)"
    r"|or|tip|hint|help|what (?:next|now)|(?:what )?you can (?:do|also try)(?: now| next)?"
    r"|(?:log|sign) (?:back )?in(?: again)?|(?:(?:change|switch|manage|check|view|see|upgrade|add) (?:(?:the|your) )?)?"
    r"(?:usage|limits?|plans?|billing|account|status|credits|models?)|upgrade|switch|change|manage|login")

# "It stopped" is a notice when it speaks of this very session. An agent, a task or a command is stopped
# at the owner's word every day, so those need the cut in mid-work or the used-up limit in the sentence.
_WAS = r"(?:(?:has|have|was|were|is|been|automatically) ){0,3}"
_ENDED = r"(?:stopped|ended|halted|aborted|terminated|interrupted|cut (?:off|short)|timed out)"
_THIS_RUN = rf"(?:this|the current|current|this {_TOOLS}) (?:session|run|request|execution|turn)"
_ANY_RUN = (rf"(?:(?:this|that|the|your|current|{_TOOLS}) ){{0,2}}(?:session|run|request|execution|turn|prompt|generation"
            r"|response|command|process|task|job|tool(?: call)?|agent(?: run| session)?)")
_CAP = (rf"(?:(?:the|your|a|this) )?(?:(?:weekly|daily|hourly|5-hour|five-hour|session|rate|usage|plan|{_BRAIN}) )+"
        r"(?:limits?|quotas?|allowance|cap)|(?:the|your) quota")
_LIMIT_CAUSE = (
    r"(?:(?:because|since|as|when|after|while|now that) (?:(?:you|it|you've|you have|it has)"
    rf" (?:hit|reached|exceeded|ran out of|used up) (?:{_CAP}|(?:the|your) limit)|(?:{_CAP}|(?:the|your) limit)"
    r" (?:(?:was|is|has been|were) )?(?:hit|reached|exceeded|exhausted|used up))"
    rf"|(?:because of|due to|by) (?:{_CAP})|until {_POOL} {_REFILLED}|{_IN_FORCE})")
_CUT_WORK = (
    r"(?:midway|halfway|part ?way(?: through)?|mid-(?:task|run|way|session|turn)|in the middle of (?:the|a|your) (?:task|run|request)"
    r"|before (?:(?:it|(?:the|your|this) (?:job|task|work|run|request|response|answer|command))"
    r" (?:(?:was|were|could|had|is|be) ){0,2}(?:finish(?:ed)?|done|completed?)|finishing|completing|completion)"
    r"(?: (?:it|the (?:task|job|run|work)))?)")
_STOPPED = re.compile(
    rf"(?:{_THIS_RUN} {_WAS}(?:{_ENDED}|paused)|(?:(?:the|your|{_TOOLS}) )?session {_WAS}{_ENDED}|execution {_WAS}{_ENDED}"
    r"|(?:(?:the|your|this) )?(?:session|run|request) (?:could not|couldn't|was not|wasn't) (?:be )?"
    r"(?:completed?|finish(?:ed)?|processed|continued?)"
    rf"|{_TOOLS} {_WAS}{_ENDED} (?:this|the|your) session)(?:,? (?:{_CUT_WORK}|{_LIMIT_CAUSE}|for now))?"
    rf"|(?:{_ANY_RUN} {_WAS}{_ENDED}|{_TOOLS} {_WAS}(?:{_ENDED}|quit|exited|closed|shut down))"
    rf" (?:{_CUT_WORK}(?:,? {_LIMIT_CAUSE})?|{_LIMIT_CAUSE})"
    rf"|(?:{_ANY_RUN} {_WAS}paused|stopped|halted|paused|aborted|unable to (?:continue|proceed)) {_LIMIT_CAUSE}"
    r"|no (?:more|further|new|additional) (?:requests|prompts|messages) (?:can|will|may) be (?:sent|processed|run|accepted)"
    rf" {_LIMIT_CAUSE}")
# Also the reply to "cancel it", so it counts only with advice right behind it.
_CLOSED = re.compile(rf"(?:(?:the|your|this) )?(?:request|session) {_WAS}(?:cancell?ed|closed)")

# What a notice's own sentence goes on with (type 1), in the wordings of mo-ta 6.1.
_SENTENCE_STOP = re.compile("[.!?]+(?=[\\s)\\]]|$)|[\n;|\u00b7\u2219\u2022\u2027\u22c5\u30fb]|$")
_QUOTING = "\"'\u00ab\u00bb\u201e\u201f\u2039\u203a\u300c\u300d"
_SEP = re.compile(r"[\s\u00b7\u2219\u2022\u2027\u22c5\u30fb.,;()\[\]|\u2502*_-]*")
_TAIL_OFFER = _rx(rf"(?:raise it at|visit|or visit)(?=\s{{1,3}}http)|upgrade to (?:chatgpt )?(?:{'|'.join(_PLANS)})\b"
                  rf"|to purchase more credits\b|to continue using {_TOOL}\b|or(?=\s{{1,3}}try again)")
# Codex prints these two right behind "You've hit your usage limit"; elsewhere they are judged like any sentence.
_CODEX_NOTICE = _rx(r"hit your usage limit\Z")
_CODEX_OFFERS = ("to get more access now, send a request to your admin", "switch to another model now")
_CODEX_OFFER = _rx(rf"(?:{'|'.join(_CODEX_OFFERS)})\b")
_TAIL_WINDOW = _rx(rf"(?:(?:your|the|it) )?(?:{_QUALIFIER}{{0,3}}(?:limit|quota|usage|plan|access) )?(?:will )?(?=resets?\b|renews?\b)")
_TAIL_OF = _rx(rf"(?:for|on) (?:(?:this|your) (?:account|model|plan)"
               rf"|(?:the )?(?:(?:codex|gpt)(?:_[a-z0-9]+)+|{_MODEL}|{_TOOL}|(?:{'|'.join(_PLANS)}) plan))(?: models?)?"
               rf"(?![\w'-]|\.\w)|\((?:{_MODEL})\)")
_TAIL_COUNTER = _rx(r"(?:and (?:limit|metric)|of service|for consumer) (?:'[^'\n]{1,200}'|\"[^\"\n]{1,200}\")")
# Wordings the text may break off inside while it still arrives (D6): what must stand right before, the
# wordings, and whether only the Codex notice goes on so. Without that, a one-letter answer would pass.
_CUT_AFTER = tuple((re.compile(before, re.IGNORECASE), words, codex) for before, words, codex in (
    (r"", ("resets at ", "resets in ", "resets on ", "try again at ", "try again in "), False),
    (r"[\u00b7\u2219\u2022\u2027\u22c5\u30fb|-]\s*$", ("raise it at https://",) + tuple(
        f"your {window} limit resets " for window in ("5-hour", "weekly", "session", "daily", "usage")), False),
    (r"\.\s+$", tuple(f"upgrade to {name} (" for name in _PLANS), False),
    (r"^\w\.\s+$", tuple(f"{offer} or try again at " for offer in _CODEX_OFFERS) + ("visit https://",), True),
    (rf"\b(?:{'|'.join(_PLANS)})\s+$", tuple(f"to continue using {name} (" for name in ("codex", "chatgpt")), False),
    (r"(?:http\S+|\bcredits|\badmin|\bnow,?)\s+$",
     ("visit https://", "to purchase more credits", "or try again at ", "or try again in "), False),
    (r"\bvisit\s+$", ("https://chatgpt.com/settings/usage", "https://chatgpt.com/codex/settings/usage"), True),
    (r"\braise it at\s+$", ("https://claude.ai/settings/usage",), False),
    (r"\($", tuple(f"https://chatgpt.com/explore/{name}" for name in _PLANS) + ("https://openai.com/chatgpt/pricing",), True),
    (r"\($", ("e.g. check quota)",), False),
    (r"^\w\s$", ("for this account", "for this model", "for opus", "for sonnet", "for haiku", "for fable", "for claude ",
                 "for codex", "for gpt-", "for gemini ", "for grok "), False),
    (r"['\"]\s$", ("and limit '", "of service '", "for consumer '"), False)))
_PIPE_END = re.compile(r"\s{0,3}\|\s{0,3}(?=\d|\Z)")
_RUNS_ON = re.compile(r"[ \t()\[\]]*[^\W_]")
_CUT_COUNTER = _rx(r"(?:quota metric|and limit|of service|for consumer) ['\"][^'\"\n]{0,200}\Z")
_CUT_MODEL = _rx(rf"for (?:{_MODEL}(?:[\s.-][a-z]{{0,7}})?|(?:codex|gpt)_\w*)")
_ZONE_SHAPE = re.compile(r"(?:UTC|GMT|Z)?\s?[+-]?[\d:]{0,5}|[A-Z]{1,5}|local time|[A-Za-z_]{2,14}(?:/[A-Za-z0-9_+-]*){0,2}", re.IGNORECASE)
_TIME_WORDS = _MONTHS + tuple(
    "january february march april june july august september october november december monday tuesday wednesday thursday"
    " friday saturday sunday am pm a.m. p.m. noon midnight tomorrow today at hours minutes seconds days and st nd rd th".split())
_TIME_ENDS = ("|m|h|0|00|:00|0pm|00pm| 4pm| 9 4pm| 9, 4pm| 2027 4pm|pm| hours| 5 minutes|4pm|9 4pm|9, 4pm|Jan 9 4pm"
              "|3 hours|5 minutes|2027 4pm|027 4pm|27 4pm|7 4pm").split("|")


def _page_kind(link: str) -> str:
    """_PAGE for a provider's page about plan, account or limits, _HELP for its help desk, else ""."""
    host, _, path = re.sub(r"^https?://", "", link.lower()).partition("/")
    host, path = re.split("[?#]", host)[0].removeprefix("www."), re.split("[?#]", path)[0].strip("/")
    site, _, base = host.partition(".")
    if site == "status" and base in _PLAN_HOSTS:
        return _PAGE
    desk = site in ("help", "support")
    if host not in _PLAN_HOSTS and not ((desk or site == "docs") and base in _PLAN_HOSTS + ("google.com",)):
        return ""
    named = {word for word in re.split(r"[/_-]+", path) if not word.isdigit() and len(word) > 2} | (
        {"ai"} & set(re.split(r"[/_-]+", path)))
    if host.endswith("google.com") and not host.startswith(("gemini.", "aistudio.", "codeassist.")) and not (
            named & {"ai", "gemini", "antigravity"}):
        return ""  # its cloud, mail, video and ads have plans and limits of their own
    manual = site == "docs" or host == "ai.google.dev" or "docs" in named
    if named <= _SURE_WORDS | _SIDE_WORDS and named & (_DOC_WORDS if manual else _SURE_WORDS) or re.fullmatch(
            rf"explore/(?:{'|'.join(_PLANS)})", path):
        return _PAGE
    return _HELP if desk or path in ("login", "contact", "contact-sales", "support", "help") else ""


def _link_end(m: re.Match[str]) -> int:
    """End of an address that names a provider's plan or account page, else 0."""
    link = m[0].rstrip(").,;:!*]")
    return m.start() + len(link) if _page_kind(link) == _PAGE else 0


def _known_words(sentence: str) -> bool:
    """True when a line speaks of usage and every word of it is a placeholder or a word of _WORDS."""
    words = [word.strip(".-_'") for word in re.findall(r"[^\s,():;*\[\]+]+", sentence)]
    return bool(re.search(r"\b(?:usage|limits?|cap|quota|credits?|spend(?:ing)?)\b", sentence)) and all(
        word in _WORDS or not any(c.isalnum() for c in word) for word in words)


def _spoken(masked: str) -> str:
    """A masked sentence in lower case with single blanks; each run of one placeholder becomes one."""
    return re.sub(r"([\ue001-\ue00b])\1+", r"\1", " ".join(masked.lower().split()).strip(" -*_()[]"))


def _is_advice(masked: str) -> bool:
    """Does one masked sentence, in all its parts, tell the user what to do with the plan or tool,
    or say that this run stopped? Walks the sentence, keeping the best points for each place."""
    text = _spoken(masked)
    if len(text) > 2 * _S:
        return False  # not one short sentence (D1)
    text = re.sub(r"\b\w+ing\b", lambda m: _GERUNDS.get(m[0], m[0]), text)
    if _STOPPED.fullmatch(text):
        return True
    best = {(0, "next"): 0}
    for at in range(len(text)):
        for mode, moves in _MOVES.items():
            if (points := best.get((at, mode))) is not None:
                for rx, gain, after in moves:
                    if (m := rx.match(text, at)) and m.end() > at:
                        best[m.end(), after] = max(points + gain, best.get((m.end(), after), 0))
    return any(best.get((len(text), mode), 0) >= 2 for mode in _MOVES if mode not in ("next", "then", "aim", "report", "restart"))


def _advice_end(masked: str, pos: int, limit: int) -> int:
    """End of the advice that begins at pos of a masked line, else 0."""
    first = _SENTENCE_STOP.search(masked, pos, limit)
    if first[0][:1] == "?":
        return 0
    if _is_advice(masked[pos:first.start()]):
        return first.start()
    if first.start() - pos <= _S and _CLOSED.fullmatch(_spoken(masked[pos:first.start()])):
        after = _SENTENCE_STOP.search(masked, first.end(), limit)
        if after[0][:1] != "?" and _is_advice(masked[first.end():after.start()]):
            return after.start()
    return 0


def _is_cut(text: str, head: int, pos: int, codex: bool) -> bool:
    """Does the text break off at its end inside one of the wordings that follow a notice (D6)?"""
    if len(text) - pos > URL_CHARS or "\n" in text[pos:]:
        return False
    rest, before = " ".join(text[pos:].lower().split()), text[max(head - 1, pos - URL_CHARS):pos]
    return any((codex or not only_codex) and gap.search(before) and any(words.startswith(rest) for words in options)
               for gap, options, only_codex in _CUT_AFTER) or bool(
        _CUT_COUNTER.fullmatch(rest) or _CUT_MODEL.fullmatch(rest))


def _zone_like(words: str) -> bool:
    """A bracket after a clock time must hold a zone, not a remark."""
    return all(_ZONE_SHAPE.fullmatch(zone.strip()) for zone in re.findall(r"\(([^()]*)\)", words))


def _same_length(text: str) -> str:
    return _ANSI.sub(lambda m: " " * len(m[0]), text.translate(_SAME_LENGTH))


def _is_foreign(text: str, start: int, end: int) -> bool:
    """True when a generic phrase is really about ads, spending or another account (C9)."""
    head = text[start:end]
    if _ONLY_AI.search(head):
        return False
    # Only AI plans talk of a "usage limit", so there just the same sentence can overrule it.
    edge = _SENTENCE_END if re.search("usage", head, re.IGNORECASE) else _BLANK_LINE
    before = edge.split(text[max(0, start - NEARBY):start])[-1]
    after = edge.split(text[end:end + NEARBY])[0]
    if _SPEND.search(head):  # the phrase itself says "spend"; judge it by its company
        return not _OWN_LINK.search(after) and bool(_FOREIGN.search(f"{before} . {after}"))
    return bool(_FOREIGN.search(f"{before} {head} {after}"))


def _notices(text: str) -> list[tuple[int, int]]:
    """Every refusal phrase in the text. Both public questions rest on this one list."""
    size, found = len(text), []
    edges = [(0, size)] if size <= 2 * READ_EDGE else [(0, READ_EDGE), (size - READ_EDGE, size)]
    for low, high in edges:
        for m in _NOTICE.finditer(text, low, high):
            start, end = m.span()
            conditional = _CONDITIONAL.search(text[max(0, start - 10):start])
            if not conditional and not _is_foreign(text, start, end):
                found.append((start, end))
                if len(found) >= MAX_NOTICES:
                    return found
    starts, marked = [span[0] for span in found], []
    at = text.find(_CLAUDE_LINK)
    while at >= 0 and len(found) + len(marked) < MAX_NOTICES:
        link = text.rfind("http", max(0, at - URL_CHARS), at)
        link = at if link < 0 or text[link:at].split() != [text[link:at]] else link
        floor = max(0, link - SENTENCE_CHARS)  # the reworded sentence stands before its address
        start = max(floor, text.rfind("\n", floor, link) + 1)
        end = _URL_REST.match(text, at).end()
        known = bisect.bisect_left(starts, end) - 1  # a notice already read on this line
        if known < 0 or found[known][1] <= start:
            marked.append((start, end))
        at = text.find(_CLAUDE_LINK, end)
    return sorted(found + marked)


def _gap_is_reminder(rest: str) -> bool:
    """True when only labels, symbols or a short plan reminder stand between a notice and its
    time. read() uses this to decide how far the notice's span reaches."""
    words = 0
    for piece in _PIECES.split(_LABEL.sub(" ", _URL.sub(" ", rest))):
        if not any(c.isalnum() for c in piece) or _CONNECTIVE.fullmatch(piece[:47]):
            continue
        words += len(piece.split())
        if words > REMINDER_WORDS or not (_REMINDER.match(piece) and _PLAN_WORD.search(piece)):
            return False
    return True


def _engine_named(text: str) -> str:
    named = [engine for engine, rx in _ENGINE_NAMES if rx.search(text)]
    return named[0] if len(named) == 1 else ""


def _engine_code(engine: Any) -> str:
    name = engine.strip().lower() if isinstance(engine, str) else ""
    return ENGINE_OF_PROVIDER.get(name, name)


def _match_day(text: str, pos: int) -> tuple[Any, int]:
    """Parse a day at pos: (year or 0, month, day), ("in", n), ("weekday", n) or None."""
    weekday = _WEEKDAY.match(text, pos)
    at = _GLUE.match(text, weekday.end()).end() if weekday else pos
    for rx in _DATES:
        if m := rx.match(text, at):
            mon = m["mon"].lower()
            month = int(mon) if mon.isdigit() else _MONTHS.index(mon) + 1
            return (int(m["y"] or 0), month, int(m["d"])), m.end()
    if weekday:
        return ("weekday", _DAYS.index(weekday[1].lower())), weekday.end()
    if m := _RELATIVE.match(text, pos):
        return ("in", 1 if m[2] else 0), m.end()
    return None, pos


def _clock_parts(m: re.Match[str]) -> tuple[int, int, int] | None:
    if m["word"]:
        return (12 if m["word"].lower().endswith("noon") else 0), 0, 0
    hour, minute, second = int(m["h"]), int(m["mi"] or 0), int(m["s"] or 0)
    half = (m["ap"] or m["ap2"] or "").lower()
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == "p" else 0)
    return (hour, minute, second) if hour < 24 and minute < 60 and second < 60 else None


def _candidate_days(day: Any, today: date) -> list[date]:
    if day is None:
        return [today, today + timedelta(days=1)]
    if day[0] == "in":
        return [today + timedelta(days=day[1])]
    if day[0] == "weekday":
        ahead = (day[1] - today.weekday()) % 7
        return [today + timedelta(days=ahead), today + timedelta(days=ahead + 7)]
    year, month, number = day
    days = []
    for y in ([year] if year else [today.year, today.year + 1]):
        try:
            days.append(date(y, month, number))
        except ValueError:
            continue  # 29 February exists only in some of the years tried
    return days


class PlanReader:
    """Reads plan refusals. Clock, zone and zone lookup are injectable: local_zone=None is the
    machine's own zone, and find_zone may raise for unknown names."""

    def __init__(self, clock: Callable[[], float] = time.time, local_zone: tzinfo | None = None,
                 find_zone: Callable[[str], tzinfo] = ZoneInfo):
        self._clock, self._local, self._find_zone = clock, local_zone, find_zone

    def read(self, text: Any, engine: str = "", now: Any = None) -> PlanLimit | None:
        """Return the limit this text reports, or None. The caller's engine always wins."""
        clean = _same_length(_as_text(text))
        original, moment = _as_text(text), self._now(now)
        first: PlanLimit | None = None
        for start, end in _notices(clean):
            resets_at, phrase = self._reset_after(clean, end, moment)
            stop = end
            if phrase and _gap_is_reminder(clean[end:phrase[0]]):
                stop = phrase[1]
            head = clean[start:end]
            limit = PlanLimit(
                engine=_engine_code(engine) or _engine_named(head) or _engine_named(_around(clean, start, stop)),
                window=next((name for name, rx in _WINDOW_WORDS if rx.search(head)), ""),
                resets_at=resets_at, reset_phrase=_phrase(original, phrase), span=(start, stop))
            if resets_at:
                return limit  # a notice that knows its time beats an earlier one that does not
            first = first or limit
        return first

    def is_only_notice(self, text: Any) -> bool:
        """Is this whole text the refusal itself, rather than content quoting one?"""
        return self._all_known(text) or self._notice_with_footer(text)

    def _notice_with_footer(self, text: Any) -> bool:
        """The notice first, then only remarks of the tool about the plan, in words not listed here."""
        clean = _same_length(_as_text(text)).strip()
        if len(clean) > 2 * SENTENCE_CHARS + limit_footer.LONGEST:
            return False
        notices = _notices(clean)
        if not notices or notices[0][0] != 0 or not _NOTICE.match(clean):
            return False
        return limit_footer.is_footer(clean[self._tail(clean, notices[0][1], self._now(None)):])

    def _all_known(self, text: Any) -> bool:
        """Walks left to right:
        each piece must be the notice with its own tail, machine print or provider advice (D1), and
        the first piece of unknown origin says no (D2)."""
        clean = _same_length(_as_text(text)).replace("\u2139", "*").strip()  # the "i" sign counts as a letter
        notices, size = dict(_notices(clean)), len(clean)
        if not notices or size > 2 * READ_EDGE or len(notices) >= MAX_NOTICES:
            return False  # not read in full, so not known to be only a notice (D2)
        starts, now, pos, seen = sorted(notices), self._now(None), 0, False
        fresh = blank = True  # a sentence may begin here; nothing but blanks on this line so far
        base, stop, masked = 0, -1, ""  # the line at hand
        company, company_to = False, -1  # does that line hold more than a time or a tool's name?
        while pos < size:
            c, end = clean[pos], 0
            at = bisect.bisect_left(starts, pos)
            ahead = starts[at] if at < len(starts) else 2 * size  # 2 * size: no more notices
            if pos == ahead:
                if not _NOTICE.match(clean, pos) and not _known_words(self._mask(clean[pos:notices[pos]], now).lower()):
                    return False  # reworded beside Claude Code's mark: the words must still be known
                end, seen = self._tail(clean, notices[pos], now), True
            elif c.isalnum() or c == "/":
                if stop < pos:
                    base, stop = pos, clean.find("\n", pos)
                    stop = size if stop < 0 else stop
                    masked = self._mask(clean[pos:stop], now)
                m = _COMMAND_LIST.match(clean, pos)
                if m and (not m["label"] or _COMMAND_LABEL.fullmatch(" ".join(m["label"].lower().split()))):
                    end = m.end()
                elif (m := _BRAINS.match(clean, pos)) and ahead <= m.end() + 1 and "\n" not in clean[pos:ahead]:
                    end = ahead  # the model named right before "limit reached"
                elif m := _LINK.match(clean, pos):
                    end = _link_end(m)
                if not end and (m := _MACHINE.match(clean, pos)):
                    if not m["alone"] and company_to < pos:
                        line, company_to = clean.rfind("\n", 0, pos) + 1, stop
                        first = bisect.bisect_left(starts, line)
                        company = first < len(starts) and starts[first] < stop or bool(_COMPANY.search(clean, line, stop))
                    end = m.end() if m["alone"] or company else 0
                if fresh and (not end or clean[end:end + 3].lstrip()[:1].isalnum()):  # goes on in words: a sentence?
                    if advice := _advice_end(masked, pos - base, min(ahead, stop) - base):
                        end = base + advice
                    elif not end and seen:
                        end = self._reset_at(clean, pos, now)
                if not end or end < size and clean[end].isalnum() and end != ahead:
                    return False
            elif c in _QUOTING or c == "?" or c in ">|" and blank or clean.startswith("~~~", pos):
                return False  # quoted, asked, a table row or a code block
            fresh = c == "\n" or not end and (fresh or not c.isspace() and c not in "-_")
            blank = c == "\n" or blank and c.isspace()
            pos = end or pos + 1
        return seen

    def _tail(self, text: str, end: int, now: float) -> int:
        """Where the notice's own print ends: counter, model, time, address and offer (6.1)."""
        codex = bool(_CODEX_NOTICE.search(text, max(0, end - NEARBY), end))
        if m := _PIPE_END.match(text, end):
            digits = text[m.end():m.end() + 13]  # the longest stamp; shorter ones only when cut off
            if stamp := _EPOCH.match(text, m.end()):
                end = stamp.end()
            elif not digits.strip("0123456789") and m.end() + len(digits) == len(text):
                end = len(text)
        if text[end:end + 1] == " " and (m := _TAIL_OF.match(text, end + 1)):
            end = m.end()
        if _CUT_COUNTER.match(text, max(0, end - len("quota metric"))):
            return len(text)
        same_line, head, whole = True, end, end  # whole: the last sentence end, in case the next one is advice
        while end < len(text):
            whole = whole if _RUNS_ON.match(text, end) else end
            pos = _SEP.match(text, end).end()
            if pos == len(text):
                return end
            same_line = same_line and "\n" not in text[end:pos]
            m = _TAIL_OFFER.match(text, pos) or _TAIL_COUNTER.match(text, pos)
            m = m or (_CODEX_OFFER.match(text, pos) if codex and same_line and end == head else None)
            stop = m.end() if m else 0
            if not stop and (m := _LINK.match(text, pos)):
                stop = _link_end(m)
            stop = stop or self._reset_at(text, pos, now)
            if not stop and same_line and _is_cut(text, head, pos, codex):
                stop = len(text)
            if not stop or (stop < len(text) and text[stop].isalnum()):
                return whole
            end = stop
        return end

    def _reset_at(self, text: str, pos: int, now: float) -> int:
        """End of "[your limit] resets <time>" standing at pos, also when cut short; else 0."""
        window = _TAIL_WINDOW.match(text, pos)
        intro = _INTRO.match(text, window.end() if window else pos)
        if not intro:
            return 0
        prep, stop = intro["prep"].lower().split(), text.find("\n", intro.end())
        rest = text[intro.end():min(len(text) if stop < 0 else stop, intro.end() + SENTENCE_CHARS)]
        when = self._when(rest, 0, prep, now)
        if when and not _zone_like(rest[:when[1]]):
            return 0
        end = intro.end() + when[1] if when else 0
        if end == len(text) or intro.end() + len(rest) < len(text):
            return end
        if not rest:
            return len(text)
        # The text ends inside the time (D6): try to finish what is being typed.
        word = re.search(r"[a-z.]*$", rest.lower())[0]
        fills = [name[len(word):] for name in _TIME_WORDS if word and name.startswith(word)] or [""]
        head, opened, zone = rest.partition("(")
        if opened and ")" not in zone:
            when = self._when(head, 0, prep, now)
            return len(text) if when and not head[when[1]:].strip() and _ZONE_SHAPE.fullmatch(zone) else end
        wholes = (rest + fill + more for fill in fills for more in _TIME_ENDS)
        if any((when := self._when(whole, 0, prep, now)) and when[1] == len(whole) for whole in wholes):
            return len(text)
        return end

    def _mask(self, line: str, now: float) -> str:
        """Replace what is recognised (pages, commands, times, models, plans) by placeholders."""
        def fill(mark: str) -> Callable[[re.Match[str]], str]:
            return lambda m: mark * len(m[0])

        def page(m: re.Match[str]) -> str:
            link = m[0].rstrip(").,;:!*]")
            return (_page_kind(link) * len(link) or link) + m[0][len(link):]

        def brain(m: re.Match[str]) -> str:
            is_model = _ONE_MODEL.fullmatch(m[0]) and m[0].lower() not in ("gemini", "grok", "grok code")
            return (_MODELS if is_model else _TOOLS) * len(m[0])
        line = _CLI.sub(fill(_RUN), _LINK.sub(page, _MAIL.sub(fill(_PAGE), line.replace("\u2013", "-"))))
        out, at = [], 0
        for m in _TIMED.finditer(line):
            when = self._when(line, m.end(), (m["prep"] or "").lower().split(), now) if m.start() >= at else None
            if when and _zone_like(line[m.end():when[1]]) and (when[0] or not m["until"]):
                spoken = m.start() if m["until"] else m.start() + len(re.match(r"\w+(?: again)?", m[0])[0])
                out += [line[at:spoken], " " * (spoken > m.start()) + _AT * (when[1] - spoken - (spoken > m.start()))]
                at = when[1]
        line = "".join(out) + line[at:]
        for rx, mark in ((_NEW_COMMAND, _ODD_RUN), (_PLAN_NAME, _PLAN), (_TEAM_PLAN, _SOFT_PLAN)):
            line = rx.sub(fill(mark), line)
        return _LENGTH.sub(fill(_SPAN), _BARE_NAME.sub(fill(_NAME), _AI.sub(brain, line)))

    def reset_time(self, text: Any, now: Any = None) -> tuple[int, str]:
        """When does this text say the plan reopens, notice or not: (epoch or 0, exact words)."""
        original = _as_text(text)
        if len(original) > 2 * READ_EDGE:
            original = original[:READ_EDGE] + "\n" + original[-READ_EDGE:]
        clean = _same_length(original)
        resets_at, span = self._first_time(clean, [(0, len(clean))], self._now(now))
        return resets_at, _phrase(original, span)

    def known_limit(self, engine: str, window: str = "", resets_at: Any = 0, now: Any = None) -> PlanLimit:
        """Build the same result when the limit is already known and there is no text (C11)."""
        return PlanLimit(engine=_engine_code(engine), window=window if window in WINDOWS else "",
                         resets_at=_future(resets_at, self._now(now)))

    def _now(self, now: Any) -> float:
        if isinstance(now, datetime):
            now = now.timestamp()
        good = isinstance(now, (int, float)) and not isinstance(now, bool) and math.isfinite(now)
        return float(now) if good else float(self._clock())

    def _reset_after(self, text: str, end: int, now: float) -> tuple[int, tuple[int, int] | None]:
        """Find the reopening time after a notice: (epoch or 0, span of the exact words)."""
        pipe = _PIPE.match(text, end)
        if pipe and (m := _EPOCH.match(text, pipe.end())):
            return _future(_epoch(m[1]), now), m.span()
        return self._first_time(text, _gaps(text, end), now)

    def _first_time(self, text: str, stretches: Any, now: float) -> tuple[int, tuple[int, int] | None]:
        unreadable = None
        for low, high in stretches:
            for intro in _INTRO.finditer(text, low, high):
                if _OTHER_RESET.search(text[max(0, intro.start() - 11):intro.start()]):
                    continue
                when = self._when(text, intro.end(), intro["prep"].lower().split(), now)
                if when:
                    span = (intro.start(), when[1])
                    if when[0]:
                        return when[0], span
                    unreadable = unreadable or span
        return 0, unreadable

    def _when(self, text: str, pos: int, prep: list[str], now: float) -> tuple[int, int] | None:
        """Read a time at pos as (epoch or 0, end offset); None if no time stands there."""
        if "in" in prep or "after" in prep:
            if m := _AFTER_SPAN.match(text, pos):
                ahead = _seconds(m[0])
                return (math.ceil(now + ahead) if ahead <= MAX_AHEAD_SECONDS else 0), m.end()
            if "in" in prep:
                return None
        if m := _EPOCH.match(text, pos):
            return _future(_epoch(m[1]), now), m.end()
        day, end = _match_day(text, pos)
        at = _GLUE.match(text, end).end() if day else pos
        clock = _CLOCK.match(text, at)
        if not clock:
            return (0, end) if day else None
        zone, end = self._zone(text, clock.end())
        if day is None:
            day, after = _match_day(text, _GLUE.match(text, end).end())
            if day:
                end = after
                if zone is None:
                    zone, end = self._zone(text, end)
        parts = _clock_parts(clock)
        return (self._epoch_of(day, parts, zone or self._local, now) if parts else 0), end

    def _zone(self, text: str, pos: int) -> tuple[tzinfo | None, int]:
        """Read a zone at pos. None means machine time: absent, or a name we cannot resolve."""
        m = _ZONE.match(text, pos)
        if not m:
            return None, pos
        name = (m["paren"] or m["bare"] or "Z").strip()
        offset = _OFFSET.fullmatch(name)
        if name and offset:
            if not offset[1]:
                return timezone.utc, m.end()
            shift = timedelta(hours=int(offset[2]), minutes=int(offset[3] or 0))
            if shift <= timedelta(hours=14) and int(offset[3] or 0) < 60:
                return timezone(-shift if offset[1] == "-" else shift), m.end()
            return None, m.end()
        for spelling in (name, name.title()):
            try:
                return self._find_zone(spelling), m.end()
            except Exception:  # lookups fail in many ways: no data, bad path, a folder name
                continue
        return None, m.end()

    @staticmethod
    def _epoch_of(day: Any, parts: tuple[int, int, int], zone: tzinfo | None, now: float) -> int:
        """First moment from now on that this wall clock shows, going through real dates (DST)."""
        try:
            for when in _candidate_days(day, datetime.fromtimestamp(now, zone).date()):
                for fold in (0, 1):  # a repeated autumn hour may still have its second pass ahead
                    stamp = datetime.combine(when, clock_time(*parts, fold=fold), tzinfo=zone).timestamp()
                    if stamp >= now:
                        return int(stamp)
        except (ValueError, OverflowError, OSError):
            pass
        return 0


def _gaps(text: str, end: int) -> Any:
    """The stretches after a notice where its time may stand. Web addresses sit between the
    notice and the time in real messages (E2), so they are stepped over and do not count."""
    left, pos, size = RESET_REACH, end, len(text)
    for _ in range(MAX_LINKS):
        link = _URL.search(text, pos, min(size, pos + left + URL_CHARS))
        if not link or link.start() >= pos + left:
            break
        yield pos, link.start()
        left -= link.start() - pos
        pos = link.end()
    yield pos, min(size, pos + left)


def _around(text: str, start: int, stop: int) -> str:
    """The paragraph around a notice, near enough to tell whose notice it is."""
    before = _BLANK_LINE.split(text[max(0, start - NEARBY):start])[-1]
    after = _BLANK_LINE.split(text[stop:stop + NEARBY])[0]
    return before + text[start:stop] + after


def _phrase(original: str, span: tuple[int, int] | None) -> str:
    """The words about the reopening time. Customers read them, so a time given as raw epoch
    seconds leaves them empty (C14); the epoch itself is still returned beside them."""
    words = original[span[0]:span[1]] if span else ""
    return "" if _EPOCH.search(words) else words


def _epoch(digits: str) -> int:
    return int(digits) // 1000 if len(digits) == 13 else int(digits)


def _future(stamp: Any, now: float) -> int:
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or not math.isfinite(stamp):
        return 0
    return int(stamp) if int(stamp) >= now else 0
