"""Self-contained checks: python test_limit_reader.py. Codes in case names match mo-ta.md."""
import faulthandler
import json
import sys
import threading
import time  # process_time only: CPU time does not grow when other programs keep the machine busy
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path

from _paths import SERVER  # noqa: F401  (puts server/ on sys.path)
import limit_reader as lr
from limit_reader import CeilingMemory, PlanReader, read_api_limit, retry_token_target

VN = timezone(timedelta(hours=7))
NOW = datetime(2027, 3, 14, 9, 0, tzinfo=VN).timestamp()
CASES = []


class Eastern(tzinfo):
    """US Eastern for 2027 only, so the daylight cases need no zone data on the machine."""

    def dst(self, when):
        wall = when.replace(tzinfo=None)
        start, stop = datetime(2027, 3, 14, 2), datetime(2027, 11, 7, 2)
        summer = start <= wall < stop
        if datetime(2027, 11, 7, 1) <= wall < stop and when.fold:
            summer = False
        if datetime(2027, 3, 14, 2) <= wall < datetime(2027, 3, 14, 3) and not when.fold:
            summer = False
        return timedelta(hours=1 if summer else 0)

    def utcoffset(self, when):
        return timedelta(hours=-5) + self.dst(when)

    def fromutc(self, when):
        utc = when.replace(tzinfo=None)
        summer = datetime(2027, 3, 14, 7) <= utc < datetime(2027, 11, 7, 6)
        repeated = datetime(2027, 11, 7, 6) <= utc < datetime(2027, 11, 7, 7)
        return (when + timedelta(hours=-4 if summer else -5)).replace(fold=int(repeated))


def find_zone(name):
    zones = {"Asia/Bangkok": VN, "America/New_York": Eastern()}
    return zones[name]


def no_zone_data(name):
    raise LookupError(name)


READER = PlanReader(clock=lambda: NOW, local_zone=VN, find_zone=find_zone)


def case(name):
    def keep(fn):
        CASES.append((name, fn))
        return fn
    return keep


def eq(got, want, note=""):
    assert got == want, f"{note}: got {got!r}, want {want!r}"


def vn(*parts):
    return int(datetime(*parts, tzinfo=VN).timestamp())


def resets(words, now=None, reader=READER):
    got = reader.read("You've hit your limit \u00b7 " + words, now=now)
    assert got, words
    return got.resets_at


def api(text, status=None):
    got = read_api_limit(text, status)
    assert got, f"not seen as a limit: {text}"
    return got


# --- API key -------------------------------------------------------------------------
@case("A1 example 2: a minute filled by earlier calls means wait")
def _():
    got = api("on tokens per minute (TPM): Limit 8000, Used 7100, Requested 2300. Please try again in 4.2s")
    eq((got.kind, got.action, got.unit), ("tpm", "wait", "tokens"))
    eq((got.ceiling, got.used, got.requested, got.wait_seconds), (8000, 7100, 2300, 4.2))


@case("A1 example 3: one call above the ceiling means shrink")
def _():
    got = api("on tokens per minute (TPM): Limit 8000, Requested 21000")
    eq((got.kind, got.action, got.used), ("tpm", "shrink", 0))
    assert 0 < retry_token_target(got) < 8000


@case("A1 shapes: thousands separators, lower case, short names, JSON body")
def _():
    got = api(json.dumps({"error": {"message": "RATE LIMIT REACHED for `m` on Tokens Per Min (TPM): Limit 12,000, "
                                    "Requested 13,500. Try again in 350ms", "code": "rate_limit_exceeded"}}), 413)
    eq((got.kind, got.ceiling, got.requested, got.wait_seconds), ("tpm", 12000, 13500, 0.35))


@case("A2 example 1: daily counters wait for tomorrow, calls per minute wait a little")
def _():
    got = api("on requests per day (RPD): Limit 900, Used 900, Requested 1")
    eq((got.kind, got.action, got.unit), ("rpd", "wait_long", "requests"))
    got = api("Rate limit reached on tokens per day (TPD): Limit 5000, Used 10, Requested 9000")
    eq((got.kind, got.action, got.unit), ("tpd", "wait_long", "tokens"))
    got = api("Rate limit reached on requests per minute (RPM): Limit 30, Used 30, Requested 1")
    eq((got.kind, got.action, got.unit), ("rpm", "wait", "requests"))


@case("A3 surely too long without numbers")
def _():
    for text in ("request too large", "context_length_exceeded", "too many tokens", "Prompt is too long"):
        got = api(text, 400)
        eq((got.kind, got.action, got.ceiling), ("context", "shrink", 0), text)
    eq(retry_token_target(api("request too large")), 0)


@case("A4 throttled but unclear is never called too long")
def _():
    for text in ("rate_limit_exceeded", "Too many requests", "Rate limit reached"):
        got = api(text, 429)
        eq((got.kind, got.action, got.unit), ("rate", "unknown", ""), text)
    got = api("Too many requests, retry after 20 seconds")
    eq((got.kind, got.action, got.wait_seconds), ("rate", "wait", 20.0))
    eq(api("Too many tokens, please wait before trying again.").kind, "rate")
    got = api("Rate limit hit for org. Limit 500, Requested 700")
    eq((got.kind, got.ceiling, got.requested, got.action), ("rate", 500, 700, "unknown"))


@case("A5 example 5: outages, bad keys and bad models are not limits")
def _():
    for text, status in (("Service unavailable, limit 3 retries", 503), ("Overloaded", 529),
                         ("Service unavailable, limit 3 retries", 429), ("Internal server error", 500),
                         ("Incorrect API key provided: abc", 401), ("The model `x-1` does not exist", 404),
                         ('{"error":{"type":"overloaded_error","message":"Overloaded"}}', 429), ("ok", 200)):
        eq(read_api_limit(text, status), None, text)


@case("A6 a number near the word limit is not a ceiling")
def _():
    for text in ("rate_limit_exceeded, limit 3 retries", "tokens per minute: limit 3 retries, rate limit reached",
                 "Rate limit reached. Limit 99", "Rate limit reached on tokens per minute (TPM): Limit 1.5x",
                 "Too many requests (limit applies to 20 projects)"):
        eq(api(text).ceiling, 0, text)


@case("A7 example 4: either order of asked and ceiling")
def _():
    for text, cap, ask in (
            ("prompt is too long: 260000 tokens > 200000 maximum", 200000, 260000),
            ("This model's maximum context length is 8192 tokens, however you requested 9100 tokens", 8192, 9100),
            ("The input token count (70000) exceeds the maximum number of tokens allowed (32768).", 32768, 70000),
            ("Rate limit reached on TPM: Requested 21000, Limit 8000", 8000, 21000)):
        got = api(text, 400)
        eq((got.ceiling, got.requested, got.action, got.unit), (cap, ask, "shrink", "tokens"), text)


@case("A8 a real wait is passed on exactly, minutes included; only an absurd one is dropped")
def _():
    for words, want in (("0m45.5s", 45.5), ("7m12s", 432.0), ("90m", 5400.0), ("350ms", 0.35), ("23h", 82800.0)):
        got = api(f"Too many requests. Please try again in {words}")
        eq((got.wait_seconds, got.wait_cut, got.action), (want, False, "wait"), words)
    minute = "Rate limit reached on tokens per minute (TPM): Limit 8000, Used 7100, Requested 2300. Please try again in "
    eq(api(minute + "12m30s").wait_seconds, 750.0)
    eq(api(minute.replace("minute", "hour") + "59m").wait_seconds, 3540.0)
    got = api(minute + "26h")
    eq((got.wait_seconds, got.wait_cut, got.action), (0.0, True, "wait"), "a day's wait in a minute window")
    got = api("Too many requests. Try again in 900h")
    eq((got.wait_seconds, got.wait_cut, got.action), (0.0, True, "unknown"))


@case("A9 hourly counters sit with the minute and wait")
def _():
    got = api("Rate limit reached on tokens per hour: Limit 50000, Used 49000, Requested 2000")
    eq((got.kind, got.action), ("tpm", "wait"))
    got = api("Rate limit reached on requests per hour: Limit 60, Used 60, Requested 1")
    eq((got.kind, got.action), ("rpm", "wait"))


@case("A quote: the provider's own words, short and on one line")
def _():
    eq(api('{"error":{"message":"Too many\\nrequests"}}').quote, "Too many requests")
    assert len(api("too many requests " * 200).quote) <= lr.QUOTE_CHARS


# --- memory --------------------------------------------------------------------------
def remember(*texts, clock=lambda: 0.0):
    memory = CeilingMemory(clock=clock)
    for text in texts:
        memory.learn("p", "m", read_api_limit(text))
    return memory


TPM = "tokens per minute (TPM): Limit 8000, Requested 21000"
RPD = "requests per day (RPD): Limit 900, Used 900, Requested 1"


@case("B1 remembers per pair, only with a number, latest wins")
def _():
    memory = remember(TPM, TPM.replace("8000", "9000"))
    eq(memory.recall("p", "m").ceiling, 9000)
    eq(memory.learn("p", "m", read_api_limit("request too large")), False)
    eq(memory.learn("p", "m", None), False)
    eq((memory.recall("p", "m").ceiling, memory.recall("p", "other")), (9000, None))


@case("B2 stale ceilings are forgotten")
def _():
    now = [0.0]
    memory = remember(TPM, clock=lambda: now[0])
    now[0] = lr.CEILING_TTL_SECONDS - 1
    assert memory.recall("p", "m")
    now[0] += 2
    eq((memory.recall("p", "m"), memory.snapshot()), (None, []))


@case("B3 only per-minute tokens and call length may cut a call")
def _():
    eq(remember(TPM).single_call_ceiling("p", "m"), 8000)
    eq(remember("prompt is too long: 260000 tokens > 200000 maximum").single_call_ceiling("p", "m"), 200000)
    for text in (RPD, RPD.replace("requests", "tokens"), RPD.replace("day", "minute")):
        eq(remember(text).single_call_ceiling("p", "m"), 0, text)


@case("B4 retry target: below the ceiling, still useful, 0 without grounds")
def _():
    for cap in (1000, 8000, 200000):
        target = retry_token_target(api(f"prompt is too long: 999999 tokens > {cap} maximum"))
        assert cap / 2 < target < cap, (cap, target)
    shared = retry_token_target(api("on tokens per minute (TPM): Limit 8000, Used 2000, Requested 9000"))
    assert 0 < shared < 6000, shared
    for text in (RPD, "too many requests", "tokens per minute (TPM): Limit 8000, Used 7100, Requested 2300",
                 "prompt is too long: 900 tokens > 100 maximum"):
        eq(retry_token_target(api(text)), 0, text)
    eq(retry_token_target(None), 0)


@case("B5 snapshot carries age, unit and advice")
def _():
    now = [0.0]
    memory = remember(RPD, clock=lambda: now[0])
    now[0] = 60.0
    eq(memory.snapshot(), [{"provider": "p", "model": "m", "kind": "rpd", "ceiling": 900, "unit": "requests",
                            "action": "wait_long", "age_seconds": 60.0}])


@case("B7 example 20: a provider's name is one name in any case, with or without outer blanks")
def _():
    now = [0.0]
    memory = CeilingMemory(clock=lambda: now[0])
    assert memory.learn(" Groq ", "m-nhanh", read_api_limit("on tokens per minute (TPM): Limit 8000, Requested 21000"))
    for name in ("groq", "GROQ", "Groq", " groq\t", "\nGROQ  "):
        eq((memory.recall(name, "m-nhanh").ceiling, memory.single_call_ceiling(name, "m-nhanh")), (8000, 8000), repr(name))
    eq(len(memory.snapshot()), 1, "one line for the pair")
    now[0] = 30.0
    assert memory.learn("GROQ", "m-nhanh", read_api_limit(TPM.replace("8000", "9000")))
    eq([(row["ceiling"], row["age_seconds"]) for row in memory.snapshot()], [(9000, 0.0)], "the same line, learned anew")
    eq(memory.recall(" groq ", "m-nhanh").ceiling, 9000)
    for name, model in (("groq", "M-NHANH"), ("groq", "m-nhanh "), ("gr oq", "m-nhanh"), ("groq2", "m-nhanh")):
        eq((memory.recall(name, model), memory.single_call_ceiling(name, model)), (None, 0), "another pair: " + name + model)


@case("B6 many threads at once")
def _():
    memory, limit, faults = CeilingMemory(), read_api_limit(TPM), []

    def work(n):
        try:
            for i in range(200):
                memory.learn(f"p{n}", f"m{i}", limit)
                memory.snapshot()
                memory.single_call_ceiling("p0", "m0")
        except Exception as exc:
            faults.append(exc)
    threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    eq((faults, len(memory.snapshot())), ([], 1200))


# --- monthly plan ----------------------------------------------------------------------
PLAN_SENTENCES = (
    ("Claude AI usage limit reached|1805005000", ""), ("Weekly limit reached", "tuần"),
    ("5-hour limit reached", "5 giờ"), ("You've reached your weekly limit", "tuần"),
    ("YOU'VE HIT YOUR WEEKLY LIMIT", "tuần"), ("You've hit your session limit \u00b7 resets 4pm (UTC)", "5 giờ"),
    ("You've hit your 5-hour limit \u00b7 resets 16:35 (UTC)", "5 giờ"),
    ("You're out of extra usage \u00b7 resets 4pm (UTC)", ""), ("You've hit your usage limit", ""),
    ("usage limit reached", ""), ("quota exceeded for your plan", ""),
    ("You have exhausted your daily quota", "ngày"), ("daily limit reached", "ngày"),
    ("Quota exceeded for quota metric 'Requests per day'", "ngày"),
    ("Resource has been exhausted (e.g. check quota).", ""), ("RESOURCE_EXHAUSTED", ""))


@case("6.1 every listed plan sentence is seen, with its window")
def _():
    for text, window in PLAN_SENTENCES:
        got = READER.read(text)
        assert got, text
        eq(got.window, window, text)
        assert READER.is_only_notice(text), text
    eq(READER.read("Claude AI usage limit reached|1805005000").resets_at, 1805005000)


SPEND = ("You've hit your monthly spend limit \u00b7 raise it at "
         "https://claude.ai/settings/usage?from=cc_cli_limit_message \u00b7 or wait for your plan to reset")


@case("6.1 the Claude Code spend limit is recognised by its own address")
def _():
    eq((READER.read(SPEND).engine, READER.is_only_notice(SPEND)), ("claude-code", True))


@case("C1 the caller's engine wins, silence stays blank")
def _():
    eq(READER.read("Claude AI usage limit reached", "codex").engine, "codex")
    eq(READER.read("Weekly limit reached", "anthropic-cli").engine, "claude-code")
    eq(READER.read("Claude AI usage limit reached").engine, "claude-code")
    eq(READER.read("Codex: You've hit your usage limit").engine, "codex")
    for text in ("Weekly limit reached", "You've hit your usage limit", "Claude or Codex? Usage limit reached"):
        eq(READER.read(text).engine, "", text)
    eq(lr.ENGINE_OF_PROVIDER["openai-oauth"], "codex")


@case("C2 all the ways of giving a time")
def _():
    for words, want in (
            ("resets 4pm", (2027, 3, 14, 16)), ("resets 4:35pm", (2027, 3, 14, 16, 35)),
            ("resets at 16:35", (2027, 3, 14, 16, 35)), ("resets noon", (2027, 3, 14, 12)),
            ("resets at midnight", (2027, 3, 15)), ("resets 12am", (2027, 3, 15)), ("resets 12 pm", (2027, 3, 14, 12)),
            ("resets Apr 9, 4pm", (2027, 4, 9, 16)), ("resets 4 p.m. on Apr 9", (2027, 4, 9, 16)),
            ("try again at Mar 19th, 2027 9:05 PM", (2027, 3, 19, 21, 5)),
            ("try again at 9:05 PM", (2027, 3, 14, 21, 5)), ("resets 9 April 2027 at 16:00", (2027, 4, 9, 16)),
            ("resets 2027-04-09T16:00:00Z", (2027, 4, 9, 23)), ("try again in 3 hours 40 minutes", (2027, 3, 14, 12, 40)),
            ("resets in 2 days, 1 hour and 5 min", (2027, 3, 16, 10, 5)), ("reset after 3h40m12s", (2027, 3, 14, 12, 40, 12)),
            ("resets tomorrow at 8am", (2027, 3, 15, 8)), ("resets Tue 8am", (2027, 3, 16, 8)),
            (f"resets at {vn(2027, 3, 15)}", (2027, 3, 15)),
            ("Resets in 167h59m59s.", (2027, 3, 21, 8, 59, 59)), ("try again in 120 hours 5 minutes", (2027, 3, 19, 9, 5)),
            ("try again at Jan 9 2028 9:05 PM", (2028, 1, 9, 21, 5)), ("resets Apr 9 at 4 PM", (2027, 4, 9, 16)),
            ("resets 4 P.M.", (2027, 3, 14, 16)), ("resets 4PM", (2027, 3, 14, 16)), ("RESETS 4:35 pm", (2027, 3, 14, 16, 35)),
            ("resets Apr 9th at 16:00", (2027, 4, 9, 16))):
        eq(resets(words), vn(*want), words)
    for mark in ("\u00b7", "\u2219", "\u2022", "\u22c5", ".", ",", "-"):
        text = f"You've hit your limit {mark} resets 4pm (UTC)"
        eq((READER.read(text).resets_at, READER.is_only_notice(text)), (vn(2027, 3, 14, 23), True), mark)


@case("C2 Codex example 7, and a time behind an upgrade offer")
def _():
    got = READER.read("You've hit your usage limit. Try again in 1 hour 20 minutes.", "codex")
    eq((got.engine, got.resets_at, got.reset_phrase),
       ("codex", vn(2027, 3, 14, 10, 20), "Try again in 1 hour 20 minutes"))
    text = ("You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), "
            "or try again at Mar 19th, 2027 9:05 PM.")
    got = READER.read(text)
    eq((got.engine, got.resets_at, READER.is_only_notice(text)), ("codex", vn(2027, 3, 19, 21, 5), True))
    eq(got.reset_phrase, "try again at Mar 19th, 2027 9:05 PM", "no trailing full stop")


@case("C3 examples 6 and 8: zones in brackets, unknown ones use machine time")
def _():
    for words, want in (("resets 7am (UTC)", (14, 0)), ("resets 7am (GMT)", (14, 0)), ("resets 4pm (GMT+7)", (16, 0)),
                        ("resets 4pm (UTC+05:30)", (17, 30)), ("resets 4pm (asia/bangkok)", (16, 0)),
                        ("resets 6:30pm (Mars/Base)", (18, 30)), ("resets 6:30pm (GMT+99)", (18, 30)),
                        ("resets 7am UTC", (14, 0))):
        eq(resets(words), vn(2027, 3, 14, *want), words)
    eq(READER.read("You've hit your limit \u00b7 resets 7am (UTC)").reset_phrase, "resets 7am (UTC)")


@case("C4 passed times roll forward, passed explicit years do not")
def _():
    eq(resets("resets 7am (UTC)", now=vn(2027, 3, 14, 15)), vn(2027, 3, 15, 14))
    eq(resets("resets 8am"), vn(2027, 3, 15, 8))
    eq(resets("resets Jan 9, 4pm"), vn(2028, 1, 9, 16))
    eq(resets("resets Jan 9, 2027 4pm"), 0)
    eq(resets("resets 9am"), int(NOW), "exactly now")


@case("C5 impossible times are unknown and keep their words")
def _():
    for words in ("resets 25:00", "resets 13pm", "resets 0am", "resets 4:75pm", "resets Feb 30, 4pm",
                  "resets Feb 30, 2028 4pm", "resets 2027-13-01 10:00"):
        eq(resets(words), 0, words)
    eq(READER.read("You've hit your limit \u00b7 resets 25:00").reset_phrase, "resets 25:00")


@case("C6 lengths of time are not clock times")
def _():
    for words in ("resets every 5 hours", "resets 5", "resets in 5", "resets 3:40 hours", "try again in 3:40",
                  "resets 12 hours", "try again in 3 months", "try again in 99999999 hours"):
        eq(resets(words), 0, words)


@case("C7 resetting something else is not a reopening time")
def _():
    for words in ("reset your password at 5pm", "password reset 5pm", "API key resets at 17:00"):
        got = READER.read("Weekly limit reached. " + words)
        eq((got.resets_at, got.reset_phrase), (0, ""), words)
    eq(READER.read("Please reset your password at 5pm"), None)
    eq(resets("password reset 5pm. Resets 6pm"), vn(2027, 3, 14, 18))


@case("C8 curly and straight apostrophes")
def _():
    a, b = (READER.read(f"You{mark}ve hit your session limit \u00b7 resets 4pm") for mark in "'\u2019")
    eq(a, b)
    assert a.resets_at and READER.is_only_notice("You\u2019re out of extra usage")


@case("C9 ad and spending caps of other accounts")
def _():
    for text in ("Ad account 123: daily limit reached, campaign paused", "Tài khoản quảng cáo: daily limit reached",
                 "You've hit your limit for Facebook ads", "Your ad account has reached its spending limit",
                 "Ad account 9: You've hit your monthly spend limit", "Google Ads API: RESOURCE_EXHAUSTED",
                 "Chiến dịch tạm dừng. You've hit your monthly spend limit for this campaign",
                 "Ad account usage limit reached", "disk usage limit reached"):
        eq((READER.read(text), READER.is_only_notice(text)), (None, False), text)
    assert READER.read("Đã xong báo cáo quảng cáo.\nYou've hit your session limit \u00b7 resets 4pm")


@case("C10 nothing returned is in the past")
def _():
    eq(READER.read(f"Claude AI usage limit reached|{int(NOW) - 60}").resets_at, 0)
    for hour in range(24):
        for minute in (0, 59):
            assert resets(f"resets {hour}:{minute:02d}", now=NOW + 0.5) >= NOW


@case("C11 build a result without any text")
def _():
    got = READER.known_limit("openai-oauth", "tuần", NOW + 60)
    eq((got.engine, got.window, got.resets_at, got.span), ("codex", "tuần", int(NOW) + 60, None))
    for bad in (NOW - 60, None, "soon", float("nan"), float("inf")):
        eq(READER.known_limit("codex", "century", bad), lr.PlanLimit(engine="codex"), str(bad))


@case("D3 span points into the original text")
def _():
    text = "\u26a0 x You\u2019ve hit your session limit \u00b7 resets 11am (Asia/Bangkok) end"
    start, end = READER.read(text).span
    eq(text[start:end], "You\u2019ve hit your session limit \u00b7 resets 11am (Asia/Bangkok)")
    text = "Weekly limit reached. Áo đỏ còn 5 cái. Try again at 5pm"
    start, end = READER.read(text).span
    eq(text[start:end], "Weekly limit reached", "content in between is not swallowed")


@case("D agreement: a whole-text notice is always readable too")
def _():
    parts = ["Error:", "Weekly limit reached", "resets 4pm", "Áo đỏ", "ad account", "daily limit reached", "\n"]
    for a in parts:
        for b in parts:
            for c in parts:
                text = f"{a} {b} {c}"
                assert not READER.is_only_notice(text) or READER.read(text), text


# --- real sizes (mo-ta 5A) ---------------------------------------------------------------
LONG_URL = "https://claude.ai/settings/usage?from=cc_cli_limit_message&" + "&".join(f"utm_k{i}=v{i:06d}" for i in range(60))
SPEND_LONG = f"You've hit your monthly spend limit \u00b7 raise it at {LONG_URL} \u00b7 your 5-hour limit resets 2pm (UTC)"
CHATGPT = ("You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro{}), visit "
           "https://chatgpt.com/settings/usage{} to purchase more credits or try again at 9:05 PM.")
WEEKLY = "You've hit your weekly limit \u00b7 resets Mar 16, 8am (UTC)"
GROQ = ("Rate limit reached for model `llama-3.3-70b-versatile` in organization `org_01hxa7q2m9k4t8w3z6b5c0d1ef` "
        "service tier `on_demand` on tokens per minute (TPM): Limit 6000, Used 5200, Requested 1900. "
        "Please try again in 9s. Need more tokens? Upgrade to Dev Tier today at https://console.example.com/settings/billing")
TOOL_SAYS = ["Công cụ dòng lệnh thoát bất thường nên câu trả lời chưa xong.",
             "NAOTA chép lại vài dòng cuối của nhật ký lỗi để anh chị tiện xem.", "Mã thoát là 1."]


GUIDE = ("Hướng dẫn nhân viên. Khi máy hiện câu \"You've hit your usage limit\" nghĩa là gói đã hết lượt. "
         "Bạn đợi tới giờ mở lại rồi làm tiếp, đừng bấm nhiều lần. ") * 6


# --- notice or quotation: every piece needs a known origin ---------------------------------
CLAUDE_7AM = "You've hit your session limit \u00b7 resets 7am (UTC)"  # <notice> of examples 22 to 33


def whole(code, name, want, *texts):
    """One case: is each text only a notice? A yes must be readable as a plan limit too (D7)."""
    @case(f"{code} {name}")
    def _():
        for text in texts:
            eq(READER.is_only_notice(text), want, text[:160])
            assert not want or READER.read(text), f"D7: {text[:80]}"


def beside(*lines):
    """Each line under, after and above a notice."""
    return [text for line in lines for text in (
        f"{CLAUDE_7AM}\n{line}", f"Usage limit reached. {line}", f"{line}\n{CLAUDE_7AM}")]


whole("D1", "type 1: a notice with its own tail", True,
      "Quota exceeded for quota metric 'Tokens a day' and limit 'FreeTokensPerDay' of service 'ai.example.com'",
      "You've hit your usage limit for gpt-6-mini. Try again at 7:15 AM.", "Error: You've hit your weekly limit for Opus",
      "You have exhausted your capacity on this model. Your quota will reset after 3h10m.", "GPT-6.1 weekly limit reached",
      "You've hit your limit (resets 5 p.m. (Asia/Bangkok))", "Daily limit reached\r\n\r\nYou've hit your limit \u00b7 resets noon",
      "Usage limit reached. Upgrade to Plus (https://chatgpt.com/explore/plus) or try again at 5:00 PM.")
whole("D1", "type 2: machine print before, after, between", True, *(
    text for line in ("ERROR", "[warn] [codex]", "API Error: 429", "HTTP 429:", "Tool execution failed", "command failure:", "stderr:",
                      "Process exited with code 1", "(exit status 2)", "[exit code: 1]", "Codex failed with exit code 1:", "\u274c",
                      "/usage, /model", "/login or /upgrade",
                      "Change the model: /model", "https://status.openai.com", "https://claude.ai/settings/usage")
    for text in beside(line)), f"{CLAUDE_7AM} \u00b7 /upgrade", f"2027-03-14 09:10:05 ERROR claude-code: {CLAUDE_7AM} (exit code 1)")
whole("D1", "type 3: told what to do with the plan, or that the run stopped", True, *beside(
    "Upgrade to Max for higher limits.", "Please wait until the limit resets.", "You can buy more credits in your account settings.",
    "Use a smaller model until the reset.", "Log in with a different account to continue.",
    "If you believe this is an error, contact support.",
    "Ask your workspace admin to raise the limit.", "See https://help.openai.com/en/articles/12-usage for details.",
    "Come back once your limit resets.", "Once your quota resets, send the prompt again.", "/model to switch to Haiku",
    "Run codex login to switch accounts.",
    "This session was stopped.", "Your request could not be completed.", "Execution halted.", "Upgrade or wait for the reset."))
whole("D2", "one piece of unknown origin keeps the text, however short or long", False, *beside(
    "Dạ.", "Paris.", "42", "OK", "Yes, later today.", "Wait for the driver.", "Add two eggs.", "Use the blue one.", "Upgrade is ready.",
    "Change the message.", "Switch to the red box to continue.", "Try again without sugar."),
      CLAUDE_7AM + "\nPlease wait until the limit resets." * 9 + "\nLan", GUIDE, "Xin chào", "")
whole("D4", "another language", False, *beside("Vui lòng thử lại sau.", "Bitte warten.", "\u5f85\u3063\u3066", "Đợi mở lại nhé."))
whole("D4", "goods, codes, prices, phones, names, files, stray numbers", False, *beside(
    "Two lamps left.", "Order A-77 is packed.", "Total $45", "0900 000 000", "Ask Lan to upgrade the plan.", "notes.md",
    "Raise the limit to 500.",
    "Code 1234", "Page 12", "404", "5%", "You have 5 credits left."))
whole("D4", "links to someone's own things", False, *beside(
    "https://chatgpt.com/share/ab-1", "https://claude.ai/chat/9f", "https://drive.google.com/drive/my-drive", "exports/a.png", "/banggia",
    "https://shop.example/upgrade", "https://claude.ai.shop.example/upgrade", "https://chatgpt.com/codex/tasks/t_1", "[list](a/list.pdf)"))
whole("D4", "the voice of someone answering", False, *beside(
    "I upgraded your plan.", "Will retry later.", "Hello!", "Which plan do you want?", "In short, usage doubled.", "Message sent.",
    "1. Check your plan", "Switched to Sonnet.", "The request was completed.", "We can wait until tomorrow."))
whole("D4", "quoted, cited, in a code block or table, led in, part of a sentence", False,
      f'"{CLAUDE_7AM}"', f"> {CLAUDE_7AM}", f"```\n{CLAUDE_7AM}\n```", f"~~~\n{CLAUDE_7AM}\n~~~", f"| {CLAUDE_7AM} |", f"`{CLAUDE_7AM}`",
      f"The log says: {CLAUDE_7AM}", f"{CLAUDE_7AM} is what you will see", f"Both {CLAUDE_7AM} and a blank page", "Weekly limit reached?",
      "You've hit your limit \u00b7 resets 5pm (call Nam)")
whole("D4", "the same words about something else", False, "Weekly limit reached for free repairs.", "Daily limit reached at this ATM.",
      "You've hit your limit of three free edits.", "You've reached your weekly limit of cash withdrawals",
      "Usage limit reached for voucher A1.")
whole("D4", "words about plans that tell nobody to do anything", False, *beside(
    "Opus is slower than Haiku.", "Both plans include support.", "A session lasts five hours.", "The limit is per account."))
whole("D5", "a notice someone may have asked for is still only a notice", True, CLAUDE_7AM, "Weekly limit reached", "RESOURCE_EXHAUSTED")
whole("example 22", "label with exit code", True, f"Codex error (exit code 1):\n{CLAUDE_7AM}")
whole("example 23", "two pieces of advice", True, f"{CLAUDE_7AM}\nTop up your plan, or pick a smaller model with /model.")
whole("example 24", "a parcel", False, f"{CLAUDE_7AM}\nYour parcel leaves on Friday.")
whole("example 25", "a comparison of models", False, f"{CLAUDE_7AM}\nThe bigger model writes better, the smaller one is faster.")
whole("example 26", "the shop's own invitation", False, f"{CLAUDE_7AM}\nPlease contact us at 0900 000 000 to change the size.")
whole("example 27", "an answer before the notice", False, f"Dạ cửa hàng mở tới 9 giờ tối ạ.\n{CLAUDE_7AM}")
whole("example 28", "the notice is mentioned", False, f'If the screen says "{CLAUDE_7AM}", wait and try again.')
whole("example 29", "goods sold out", False, "Weekly limit reached on the blue jacket, new stock on Monday.")
whole("example 32", "the user's spreadsheet", False, f"{CLAUDE_7AM}\nhttps://docs.google.com/spreadsheets/d/x1")
whole("example 33", "cut inside the offer", True,
      "You've hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chat")


whole("D1", "a time or a tool's name is machine print only in company on its line", True, *(
    text for mark in ("17:00", "[09:14:22,501]", "2027-03-14T09:10:05.123+07:00", "Claude", "Grok Build", "Codex:")
    for text in (f"{mark} {CLAUDE_7AM}", f"Usage limit reached. {mark}", f"{mark} error\n{CLAUDE_7AM}",
                 f"{CLAUDE_7AM}\nHTTP 429 {mark}")))
whole("D1 D2 T", "a time or a tool's name alone on its line is an answer, and so are opening hours", False, *(
    text for line in ("17:00", "08:00", "08:00 - 17:00", "07:30-18:00", "08:00 to 17:00", "2027-03-14 09:10", "Claude", "Google.", "Codex",
                      "- Grok Build", "Claude, Codex", "Antigravity\n17:00")
    for text in (f"{CLAUDE_7AM}\n{line}", f"{line}\n{CLAUDE_7AM}")), "Usage limit reached. 08:00 - 17:00")
whole("D1 D4 T", "home, product, manual and other products' pages, bare or with a verb in front", False, *beside(*(
    lead + page for lead in ("", "Open ", "Head to ") for page in (
        "https://www.anthropic.com", "https://chat.openai.com", "https://gemini.google.com/app", "https://claude.com/product/claude-code",
        "https://chatgpt.com/codex", "https://support.google.com/mail/answer/123", "https://support.google.com/youtube/answer/9",
        "https://docs.claude.com/en/docs/claude-code/setup", "https://docs.anthropic.com/en/docs/claude-code/settings",
        "https://platform.openai.com/docs/api-reference/usage", "https://ads.google.com/billing", "https://one.google.com/about/plans",
        "https://support.claude.com/en/articles/55-plan-a-trip", "https://help.openai.com/en/articles/7-connect-your-gmail-account"))),
      "You've hit your usage limit. Visit https://www.anthropic.com", "You've hit your weekly limit. Visit https://chatgpt.com",
      "You've hit your usage limit.\nVisit https://chatgpt.com")
whole("D1 M", "pages about plan, account, limits, price and status", True, *beside(
    "https://claude.ai/upgrade", "https://platform.openai.com/settings/organization/limits",
    "https://console.anthropic.com/settings/billing",
    "https://openai.com/chatgpt/pricing", "https://status.anthropic.com", "https://x.ai/pricing", "https://claude.ai/settings/usage?tab=2",
    "https://support.claude.com/en/articles/11-understanding-usage-and-length-limits",
    "https://platform.openai.com/docs/guides/rate-limits"))


# --- a sentence counts as advice only when all of it is about the plan (D1, second half) --------
def around(code, name, want, lines):
    """Sentences, one per line, each below, after and above a notice."""
    whole(code, name, want, *beside(*(line.strip() for line in lines.strip().splitlines())))


for kind, answers in {
    "a label that reports work, pages or goods": """Redirect now points to: /help
        Checked on mobile: /billing\nFooter links: /help, /support\nMoved the form to: /account\nLinked from: /account\nSteps done: /login
        Blue shirt options: /new\nPayment options: /billing\nThe plan: /plans\nButton goes to: /upgrade\nUse /plans in the menu.
        Enter /order to buy shoes\n/size - switch to a smaller size\n/help is fixed\n/khuyen-mai - see the plan\n/help to /support""",
    "waiting for something in daily life": """Wait 15 minutes, then rinse.\nRest for 1 minute between rounds.\nWait 10 minutes.
        Wait until 5 pm to continue.\nPause for 30 seconds and continue.\nTake a break and come back later.\nCome back tomorrow.
        Come back when the window opens.\nWait until the shop reopens.\nWait for the reset, then hold the button.\nStart again tomorrow.
        Leave it for 20 minutes.\nWait for your access card.\nOnce the limit resets, water the plants.
        Resume the session after the break.""",
    "a plan for a day, a trip, a project": """Go over the travel plan tonight.\nShorten the plan by a day.\nChange your plan if it rains.
        Pick another plan for Sunday.\nTo avoid delays, change your plan.\nCheck your plan to continue.\nCompare plan options.
        Extend the plan to 5 days.\nUpgrade the plan with a second stop.\nGet the business plan ready.
        Once your plan is approved, book the flight.""",
    "money of the user": """Carry the balance over to June.\nCut spending in the second quarter.\nCheck your balance.\nTop up the account.
        Add funds to your savings account.\nRaise your credit limit.\nAsk your bank for a higher limit.
        Raise the monthly spend limit for the campaign.
        Spend your credits before May.\nLoad funds to your card to continue.\nReduce water usage.
        Turn on automatic top-ups for your SIM.""",
    "limits of mathematics, law and health": """Work out the left limit, then the right one.\nStay under the limit.\nKnow your limits.
        Check the daily limit for salt.\nFind the limit as x goes to zero.\nRead how limits work in chapter 2.
        Wait until the limit passes to infinity.
        Raise your limit by 10 kg.\nCheck the usage limit on the ladder.""",
    "which model for which job": """Use Sonnet for drafts and Opus for the final check.\nUse Sonnet.\nUse Opus instead.
        Switch to Opus when the task is hard.\nMove to Sonnet once the outline is done.\nStart with Haiku, then use Opus.
        Use Haiku to continue the story.
        Use Sonnet for now, and Opus for the last page.\nSwitch to Haiku after the outline is done.\nYou may use Sonnet or Opus.""",
    "goods with a model or an upgrade": """Upgrade the kitchen lights in spring.\nTake the compact model for a small flat.
        Upgrade to a bigger room.
        Upgrade to Pro lenses.\nUpgrade to Business for extra room.\nPick a cheaper model for now.\nSwitch to a smaller model.
        Get Pro for the big prints.
        Change the model and try again.\nUpgrade now and save 20%.\nSwitch to a different model with a longer strap.""",
    "other accounts and other sign-ins": """Create a separate mail account for invoices.\nClock in by 7, log out around 3 pm.
        Log out at 5 pm.
        Sign in at the front desk.\nLog in to your account to continue.\nLog in again to see the order.\nSign in with a Google account.
        Use a different account for refunds.\nLog in again after the shift.\nSwitch accounts before you post.
        Sign out before you leave.""",
    "asking someone for something else": """Ask sales to post the invoice.\nContact the admin for a parking badge.
        Contact support about the parcel.
        Ask the admin for access.\nAsk your admin to reset the printer.\nAsk your admin to raise the desk.
        Contact support if the parcel is late.
        Contact sales to upgrade the kitchen.\nOpen a ticket for the broken lamp.\nTalk to the team manager about the roster.""",
    "another session, request or attempt": """The session was cut short because the teacher was ill.\nRetry, this time using a dry cloth.
        The session ended early.\nThe request was stopped by the bank.\nThe task was stopped because the client changed the brief.
        The agent quit before the job was finished.\nCodex stopped because the disk is full.\nTry again after the paint dries.
        Stopped by the police.
        Send the message again tomorrow.\nThe run was cut short because of the heat.\nTry again when the shop opens.
        Your request was rejected.""",
    "a promise to send or take no more": """No further reminders or messages will go out.\nNo more prompts will be accepted today.
        No more messages will be sent.\nNo further messages will be sent until Monday.\nNo new requests will be processed.
        No more messages will be sent while the shop is closed.""",
    "something stopped at the owner's word": """Halted the agent.\nEnding the task now.\nYour agent is on pause now.\nThat task was paused.
        The process was stopped.\nThe command was cut off.\nStopped.\nStopping now.\nThe agent stopped.\nThe task ended.
        The run was stopped.
        ChatGPT quit.\nCodex stopped.\nPaused the agent until your limit resets.\nStopped the task before it finished.\nRequest canceled.
        The agent was paused midway.\nThe conversation has ended.\nSession closed.\nUnable to continue.\nThe job was terminated.""",
    "software told to start again or to update": """Relaunch Codex to load the new settings.\nRestart Grok Build.\nRestart Codex.
        Update Codex.
        Reopen Claude Code to continue.\nRestart Codex and run /config.\nUpdate Claude Code to the latest version.\nRun codex update.
        Start a new session.\nRun /clear.\nUse /config to change settings.""",
    "which tool to use": """Use ChatGPT for now.\nSwitch to Codex.\nTry Opus for now.\nAsk Claude.\nUse Grok to continue the draft.""",
    "two things joined by or": """Come back later or pick a cheaper model.\nCome back tomorrow or upgrade the room.
        Wait here or call the shop.
        Request canceled. Your table is free again.\nSession closed. See you on Monday.\nHave your manager lift the box.
        Have your admin raise the desk.\nWait until your access is restored.""",
    "the Codex offers away from their notice": """To get more access now, send a request to your admin.\nSwitch to another model now.""",
}.items():
    around("D1 D2 D4 T", kind, False, answers)

for kind, advice in {
    "the purpose first": """To avoid further delays, get the Max plan.\nTo keep going, switch to Haiku.
        To continue right away, purchase extra usage.
        To avoid being cut off again, move to the Max plan.\nTo keep coding today, buy additional credits.""",
    "waiting in other words": """Pick this up again when your allotment is renewed.\nTake a break and return once your quota refreshes.
        Resume once your 5-hour window reopens.\nWait for your usage to reset before you send another prompt.
        Hold off until your weekly allowance is restored.""",
    "an invitation that names a plan": """Get SuperGrok Heavy for extra room.\nUpgrade to ChatGPT Pro for more usage.
        Consider the Max plan if you need more usage.
        Get Claude Max for 5x more usage.\nSubscribe to Google AI Pro for more capacity.""",
    "signing in again, or a key": """Sign in once more if your plan was just upgraded.\nLog out and back in if you recently upgraded.
        Use an API key instead of your plan.\nRun /login again if you have just upgraded.\nRe-authenticate to refresh your credentials.""",
    "asking who has the say": """Speak with the account owner about a bigger allowance.\nContact support if the problem persists.
        Contact sales for higher limits.
        Contact your workspace owner to raise the limit.\nReach out to OpenAI support if this keeps happening.""",
    "a provider page to read": """Consult the pricing guide: https://openai.com/pricing
        Read about usage limits at https://support.claude.com/en/articles/11-limits
        See the rate limits documentation: https://ai.google.dev/gemini-api/docs/rate-limits
        Visit the help center to learn how usage limits work.""",
    "a command with its gloss, known or not": """Enter /quota-info to check what is left on your plan\n/extra-usage - turn on extra usage
        /limits-info - show how much usage is left\nType /credits: buy more usage\nUse /model to pick another model.""",
    "a tool or task that stopped": """Codex quit before the job was finished.\nThe agent stopped midway.
        The task was stopped before it was done.
        Claude Code stopped because the usage limit was reached.\nYour run was aborted because the limit was reached.""",
    "automatic top-up": """Switch on automatic top-ups for your usage credits.\nTurn on auto top-up in billing settings.
        Enable auto-reload for your usage credits.""",
    "a model to go on with": """Move to Sonnet while the limit is in force.\nUse a different model until your limit resets.
        Switch to Sonnet.""",
    "nothing more goes through because the limit is reached": """No more prompts can be sent while the weekly cap is reached.
        No further requests will be processed until your quota resets.\nThe task was stopped because you hit your usage limit.""",
    "this very run stopped": """This run was halted.\nThis session has ended.\nExecution was interrupted.\nThe task was cut off midway.""",
    "a restart that the plan asks for": """Restart Codex once you have upgraded your plan.\nRestart with --model haiku to continue.
        Relaunch Codex after your limit resets.\nRestart Claude Code and switch to Haiku.""",
    "waiting for the window, or a bigger plan": """You must pause until the five-hour window reopens.
        You need to wait before you send another prompt.\nCome back later or move to a bigger plan.
        Wait for the reset or switch to a higher tier.""",
    "the usage page, to learn when": """Open the usage dashboard to find out when your quota returns.
        Check https://claude.ai/settings/usage to see how much of your quota is left.""",
    "whoever can lift the cap": """Have your org owner lift the cap.\nGet your workspace admin to raise the limit.
        Contact OpenAI's sales team for higher limits.""",
    "a command and its gloss about the plan": """/quota: see what your plan has left\n/extra-usage: buy more usage
        /topup: buy more usage""",
    "two short sentences": """Request canceled. Ask your admin for a higher cap.\nSession closed. Upgrade your plan to continue.""",
}.items():
    around("D1 K", kind, True, advice)
whole("D1", "labels that introduce commands", True, *beside("Available commands: /login", "Try: /model", "Your options: /upgrade, /login",
                                                          "Check your usage: /usage", "Next steps: /upgrade", "Switch model: /model"))


@case("6.1 D6 the other Codex offers, whole and cut anywhere; provider pages named after a product")
def _():
    text = ("You've hit your usage limit. Upgrade to Plus to continue using Codex (https://openai.com/chatgpt/pricing), "
            "or try again at 9:05 PM.")
    got = READER.read(text)
    eq((got.engine, got.resets_at), ("codex", vn(2027, 3, 14, 21, 5)))
    for sample in (
            text, "You've hit your usage limit. To get more access now, send a request to your admin or try again at 9:05 PM.",
            "You've hit your usage limit for codex_other. Switch to another model now, or try again at 9:05 PM.",
            "You've hit your usage limit for GPT-6.1-Codex. Switch to another model now, or try again at 9:05 PM.",
            "You've hit your usage limit. Visit https://chatgpt.com/codex/settings/usage to purchase more credits "
            "or try again at 9:05 PM."):
        eq(READER.read(sample, "codex").resets_at, vn(2027, 3, 14, 21, 5))
        for n in range(len("You've hit your usage limit"), len(sample) + 1):
            eq(READER.is_only_notice(sample[:n]), True, sample[:n][-60:])
        eq(READER.is_only_notice(sample + " The red one is sold out."), False)
    eq(READER.is_only_notice("You've hit your usage limit. Switch to another model now, or pick blue."), False)
    for page in ("https://openai.com/chatgpt/pricing", "https://claude.com/pricing/max", "https://openai.com/business/chatgpt-pricing/"):
        eq(READER.is_only_notice(f"{CLAUDE_7AM}\n{page}"), True, page)
    for page in ("https://chatgpt.com/share/pricing", "https://openai.com/index/a-story", "https://shop.example/chatgpt/pricing"):
        eq(READER.is_only_notice(f"{CLAUDE_7AM}\n{page}"), False, page)


@case("D6 example 30: text still arriving, each question on its own")
def _():
    begun = "You've hit your session limit \u00b7 resets 7a"
    eq([READER.is_only_notice(text) for text in (begun, begun + "m (UTC)", begun + "m (UTC)\nI saved the first two pages.", begun)],
       [True, True, False, True])


@case("D6 long notices cut at every place after the first recognised words")
def _():
    samples = (CLAUDE_7AM, SPEND_LONG[:200] + SPEND_LONG[-50:], CHATGPT.format("", "").replace("9:05 PM", "Mar 19th, 2027 9:05 PM"),
               "Quota exceeded for quota metric 'Tokens a day' and limit 'PerDay' of service 'ai.example.com'",
               "You've hit your usage limit for GPT-6.1-Codex-Max. Try again in 3 hours 40 minutes.",
               "Claude AI usage limit reached|1805005800",
               "You've hit your limit \u00b7 resets Jan 9, 4:35pm (Asia/Ho_Chi_Minh)",
               "Weekly limit reached \u00b7 resets Tue 8 a.m. (GMT+7)")
    for text in samples:
        cuts = [text[:n] for n in range(12, len(text) + 1) if READER.read(text[:n])]
        assert len(cuts) > 10, text
        for cut in cuts:
            eq(READER.is_only_notice(cut), True, cut[-70:])
            eq(READER.is_only_notice(cut + "\nBánh còn 3 hộp."), False, cut[-70:])
    whole_answers = ("A", "B", "In", "To", "No", "Of", "Us")
    eq([a for a in whole_answers if READER.is_only_notice(f"{CLAUDE_7AM}\n{a}")], [], "a short answer is not a cut offer")


@case("D7 example 31: an error's own text goes to read(); no here may still be a limit there")
def _():
    eq(READER.read(CLAUDE_7AM, "claude-code").resets_at, vn(2027, 3, 14, 14))
    text = f"{CLAUDE_7AM}\nBánh còn 3 hộp."
    eq((READER.is_only_notice(text), READER.read(text).resets_at), (False, vn(2027, 3, 14, 14)))
    eq([READER.read(f"You've hit your {name} limit").window for name in ("GPT-6.1 weekly", "Gemini 4 Pro daily")], ["tuần", "ngày"])


@case("D1 D2 D4 sample file: T and M in full, K at least 3 in 4")
def _():
    path = Path(__file__).resolve().parent / "mau-doan.jsonl"
    if not path.exists():
        print("      skipped: mau-doan.jsonl is not beside this file")
        return
    wrong, tally = [], {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        got = READER.is_only_notice(row["text"])
        assert not got or READER.read(row["text"]), f"D7: {row['id']}"
        tally.setdefault(row["nhom"], []).append(got)
        if row["want"] is not None and got != row["want"]:
            wrong.append(row["id"])
    print("      yes per group:", {group: f"{sum(got)}/{len(got)}" for group, got in tally.items()}, "wrong:", wrong)
    eq([name for name in wrong if name[0] in "TM"], [])
    assert sum(tally["K"]) >= 0.75 * len(tally["K"]), "K"


def lines_of(kind, size):
    """Neutral filler shaped like one row of the 5A table, about `size` characters long."""
    makers = {
        "labels": lambda i: ("Error:", "\u26a0", "status: 429")[i % 3],
        "html": lambda i: f'<div class="row r{i}"><span>Dòng {i}</span><a href="/trang/{i}?tab=3">xem</a></div>',
        "log": lambda i: (f"[2027-03-14 09:00:{i % 60:02d}] debug: child pid={4000 + i} cwd=C:\\Users\\shop\\naota\\work "
                          + ("payload=" + "ab12" * 1250 if i == 7 else "state=closing")),
        "stack": lambda i: f"    at Object.step{i} "
                           f"(C:\\Users\\shop\\AppData\\Roaming\\npm\\node_modules\\cli\\dist\\run{i}.js:{1200 + i}:17)",
        "answer": lambda i: f"Ngày {i % 28 + 1}: shop bán {i % 40 + 3} đơn, khách hỏi nhiều về áo đỏ và giày trắng. | {i} | đã giao |",
    }
    out, total = [], 0
    while total < size:
        out.append(makers[kind](len(out)))
        total += len(out[-1]) + 1
    return (TOOL_SAYS if kind == "log" else []) + out


def placed(lines, notice, where):
    at = {"start": 0, "middle": len(lines) // 2, "end": len(lines)}[where]
    return "\n".join(lines[:at] + [notice] + lines[at:])


def json_body(notice, where, size=9_000):
    models = [{"id": f"model-{i:03d}-preview", "owned_by": "lab", "active": True} for i in range(size // 60)]
    half = len(models) // 2
    error = {"code": "rate_limit_exceeded", "details": [{"info": {"message": notice}}]}
    parts = {"start": [("error", error), ("data", models)], "end": [("data", models), ("error", error)],
             "middle": [("data", models[:half]), ("error", error), ("more", models[half:])]}[where]
    return json.dumps({"object": "list", "gateway": dict(parts)}, ensure_ascii=False)


# (row of the 5A table, filler kind, realistic large size, plan notice placed in it)
ROWS = (("bare provider sentence", "labels", 30, WEEKLY), ("API error JSON body", "json", 9_000, WEEKLY),
        ("HTTP body that is not JSON", "html", 90_000, WEEKLY), ("CLI error text", "log", 9_000, WEEKLY),
        ("stack trace", "stack", 9_000, WEEKLY), ("whole assistant answer", "answer", 900_000, WEEKLY),
        ("monthly spend notice", "log", 9_000, SPEND_LONG),
        ("notice with web addresses", "log", 9_000, CHATGPT.format("?" + "a=1&" * 150, "?" + "b=2&" * 150)))
SLOWEST = {}


def timed(row, size, fn):
    began = time.process_time()
    got = fn()
    spent = time.process_time() - began
    if spent > SLOWEST.get(row, (0, 0))[0]:
        SLOWEST[row] = (spent, size)
    return got


def plan_facts(text):
    got = READER.read(text)
    assert got, "notice not read"
    return got.engine, got.window, got.resets_at, got.reset_phrase, text[got.span[0]:got.span[1]]


def api_facts(text):
    got = read_api_limit(text)
    assert got, "limit not read"
    return got


@case("E1 E7 plan notice at the start, middle and end of every kind of real text")
def _():
    for row, kind, size, notice in ROWS:
        alone = plan_facts(notice)
        assert alone[2] > NOW, row
        for where in ("start", "middle", "end"):
            text = json_body(notice, where, size) if kind == "json" else placed(lines_of(kind, size), notice, where)
            assert len(text) >= size, (row, len(text))
            eq(timed(row, len(text), lambda: plan_facts(text)), alone, f"{row}, {where}")
            if kind != "labels":
                eq(timed(row, len(text), lambda: READER.is_only_notice(text)), False, f"{row}, {where}: has content")
            eq(timed(row, len(text), lambda: READER.reset_time(text))[0], alone[2], f"{row}, {where}: reset_time")


@case("E1 E7 API limit at the start, middle and end of every kind of real text")
def _():
    alone = api_facts(GROQ)
    eq((alone.kind, alone.action, alone.ceiling, alone.used, alone.requested, alone.wait_seconds),
       ("tpm", "wait", 6000, 5200, 1900, 9.0))
    for row, kind, size, _ in ROWS[:6]:
        for where in ("start", "middle", "end"):
            text = json_body(GROQ, where, size) if kind == "json" else placed(lines_of(kind, size), GROQ, where)
            eq(timed(row, len(text), lambda: api_facts(text)), alone, f"{row}, {where}")


@case("E1 reading stays unnoticeable at real sizes (prints the slowest read per row)")
def _():
    assert SLOWEST, "the two E1 cases run first"
    for row, (spent, size) in SLOWEST.items():
        print(f"      {row}: slowest read {spent * 1000:.1f} ms at {size} chars")
        assert spent < (0.5 if size <= 100_000 else 4), (row, spent)


@case("E2 parts of one notice stand far apart: long names, long addresses")
def _():
    far = GROQ.replace("llama-3.3-70b-versatile", "accounts/shop/models/" + "x" * 150).replace("org_01", "org_" + "9" * 60)
    got = api(far)
    eq((got.kind, got.ceiling, got.used, got.requested, got.wait_seconds), ("tpm", 6000, 5200, 1900, 9.0))
    got = api("This model's maximum context length is 8192 tokens for deployment " + "d" * 150 + ". However, you requested 9100 tokens")
    eq((got.ceiling, got.requested), (8192, 9100))
    for pad in (0, 150, 450):
        text = CHATGPT.format("?" + "a=1&" * pad, "?" + "b=2&" * pad)
        got = READER.read(text)
        eq((got.engine, got.resets_at, got.reset_phrase), ("codex", vn(2027, 3, 14, 21, 5), "try again at 9:05 PM"), pad)
        assert READER.is_only_notice(text), pad


@case("E3 example 12: nested JSON, JSON inside a JSON string, JSON cut short")
def _():
    said = "on tokens per minute (TPM): Limit 6000, Used 5200, Requested 1900. Please try again in 9s"
    deep = {"models": [f"model-{i:03d}" for i in range(250)], "error": {"cause": {"inner": {"message": said}}}}
    body = json.dumps(deep)
    assert len(body) > 3000
    wrapped = json.dumps({"status": 429, "upstream": {"body": json.dumps({"wrap": body})}})
    for text in (body, wrapped, body[:body.index("try again in 9s") + 15], wrapped[:wrapped.index("try again in 9s") + 15], deep):
        got = api(text)
        eq((got.kind, got.action, got.ceiling, got.used, got.requested, got.wait_seconds),
           ("tpm", "wait", 6000, 5200, 1900, 9.0), str(text)[:40])
    eq((api(body).quote, api(wrapped).quote), (said, said))
    plan = json.dumps({"a": {"b": {"c": json.dumps({"message": WEEKLY}, ensure_ascii=False)}}}, ensure_ascii=False)
    eq(READER.read(plan).resets_at, vn(2027, 3, 16, 15))


@case("E4 examples 13, 14: the longest real notice is a notice, an article of any size is not")
def _():
    for text in (SPEND_LONG, "\u26a0 " + SPEND_LONG, f"[stderr]\nAPI Error: 429\n{SPEND_LONG}\nProcess exited with code 1",
                 f"2027-03-14 09:00:01 error\n\u25cf {SPEND_LONG}\n", CHATGPT.format("", ""),
                 "Error: " + CHATGPT.format("?" + "a=1&" * 200, "?" + "b=2&" * 200) + "\nexit code 1"):
        assert READER.is_only_notice(text), text[:60]
    got = READER.read(SPEND_LONG)
    eq((got.engine, got.resets_at, got.reset_phrase), ("claude-code", vn(2027, 3, 14, 21), "resets 2pm (UTC)"))
    quote = "Khi hết lượt máy sẽ hiện dòng: You've hit your usage limit"
    for size in (40_000, 900_000):
        for where in ("start", "middle", "end"):
            text = placed(lines_of("answer", size), quote, where)
            eq(READER.is_only_notice(text), False, f"{size}, {where}")
            assert READER.read(text), "the quoted words are still seen"
    eq(READER.is_only_notice(placed(lines_of("answer", 900_000), SPEND_LONG, "end")), False)


@case("E5 the quote keeps ceiling, used, asked and the wait of the longest real sentence")
def _():
    far = GROQ.replace("llama-3.3-70b-versatile", "accounts/shop/models/" + "x" * 120)
    assert len(far) > 400
    inline = "debug " + "ab12" * 1200 + " " + far + " " + "cd34" * 1200
    for text in (GROQ, far, json.dumps({"error": {"message": far}}), placed(lines_of("log", 9_000), far, "end"), inline):
        quote = api(text).quote
        assert len(quote) <= lr.QUOTE_CHARS, len(quote)
        for part in ("Limit 6000", "Used 5200", "Requested 1900", "try again in 9s"):
            assert part in quote, (part, quote[:80])
    eq(api(GROQ).quote, GROQ)


@case("E6 far beyond every real size: no hang, no error, both ends still read")
def _():
    block = "\n".join(lines_of("answer", 100_000)) + "\n"
    huge = block * 51
    assert len(huge) > 5_000_000
    began = time.process_time()
    eq(plan_facts(WEEKLY + "\n" + huge), plan_facts(WEEKLY))
    eq(plan_facts(huge + WEEKLY)[:4], plan_facts(WEEKLY)[:4])
    eq(api_facts(huge + GROQ), api_facts(GROQ))
    eq(api_facts(GROQ + "\n" + huge), api_facts(GROQ))
    eq((READER.is_only_notice(huge + WEEKLY), READER.reset_time(huge + WEEKLY)[0]), (False, vn(2027, 3, 16, 15)))
    READER.read(huge), read_api_limit(huge), read_api_limit("[" + "1," * 2_000_000 + "1]")
    spent = time.process_time() - began
    print(f"      nine reads of 5 million chars: {spent:.2f}s")
    assert spent < 60, spent


@case("6.1 monthly spend: without the address, reworded with Claude Code's mark, time at the tail")
def _():
    bare = "You've hit your monthly spend limit"
    got = READER.read(bare)
    eq((got.engine, got.window, READER.is_only_notice(bare)), ("", "", True))
    eq(READER.read(bare + " \u00b7 your 5-hour limit resets 2pm (UTC)").resets_at, vn(2027, 3, 14, 21))
    for text in ("Monthly spending cap used up \u00b7 lift it at https://claude.ai/settings/usage?from=cc_cli_limit_message"
                 " \u00b7 your 5-hour limit resets 2pm (UTC)",
                 "\u26a0 Spend cap hit, see https://claude.ai/settings/usage?x=1&from=cc_cli_limit_message&y=2\nresets 2pm (UTC)"):
        got = READER.read(text)
        eq((got.engine, got.resets_at, READER.is_only_notice(text)), ("claude-code", vn(2027, 3, 14, 21), True), text[:30])
    eq(READER.read("Monthly cap used up (cc_cli_limit_message)", "codex").engine, "codex")
    article = "Báo cáo tháng 3: doanh thu 200 triệu. Xem thêm ở https://claude.ai/settings/usage?from=cc_cli_limit_message nhé."
    eq(READER.is_only_notice(article), False)


@case("6.1 the full ChatGPT sentence, two addresses before the time")
def _():
    text = CHATGPT.format("", "")
    got = READER.read(text)
    eq((got.engine, got.window, got.resets_at, got.reset_phrase), ("codex", "", vn(2027, 3, 14, 21, 5), "try again at 9:05 PM"))
    eq(got.span, (0, len(text) - 1))


@case("C14 example 21: a time given only as epoch seconds leaves the customer's phrase empty")
def _():
    text = "Claude AI usage limit reached|1805005800"
    got = READER.read(text)
    eq((got.engine, got.resets_at, got.reset_phrase, got.span), ("claude-code", vn(2027, 3, 14, 13, 30), "", (0, len(text))))
    assert READER.is_only_notice(text)
    for tail, want in (("|1805005800000", 1805005800), (" | 1805005800", 1805005800), (f"|{int(NOW) - 60}", 0),
                       (" \u00b7 resets at 1805005800", 1805005800)):
        got = READER.read("Claude AI usage limit reached" + tail)
        eq((got.resets_at, got.reset_phrase), (want, ""), tail)
    eq(READER.reset_time("Quota used up, resets at 1805005800"), (1805005800, ""))
    eq(READER.read("Claude AI usage limit reached \u00b7 resets 1:30pm").reset_phrase, "resets 1:30pm", "words stay words")


@case("C12 a reopening time is read from text that carries no notice we know")
def _():
    text = "Individual quota reached for this account. Resets in 167h59m59s."
    eq(READER.read(text), None)
    eq(READER.reset_time(text), (vn(2027, 3, 21, 8, 59, 59), "Resets in 167h59m59s"))
    eq(READER.reset_time("agy: " + text + "\n    at run (C:\\a\\b.js:1:2)", now=NOW + 60)[0], vn(2027, 3, 21, 9, 0, 59))
    eq(READER.reset_time("Quota used up, resets 7am (UTC)"), (vn(2027, 3, 14, 14), "resets 7am (UTC)"))
    eq(READER.reset_time("password reset 5pm. Quota resets 25:00"), (0, "resets 25:00"))
    for text in ("Individual quota reached for this account.", "Please reset your password at 5pm", "resets every 5 hours", "", None, 7):
        eq(READER.reset_time(text), (0, ""), str(text))


@case("C13 talk about limits in general is not a notice")
def _():
    for text in ("The 5-hour limit is a rolling window: it opens with your first message.",
                 "Weekly limits are soft limits, the monthly spend limit is a hard one.",
                 "How usage limits work: each plan has a session limit and a weekly limit.",
                 "Once you've hit your weekly limit you must wait; before you've reached your limit nothing changes.",
                 "Khung 5 giờ là gì? Hạn mức mềm (soft limit) khác hạn mức cứng (hard limit) ra sao?",
                 "What does a usage limit mean, and when is a daily quota exceeded for a plan?"):
        eq((READER.read(text), READER.is_only_notice(text)), (None, False), text)


@case("example 11: a weekly notice inside 1800 chars of tool error text")
def _():
    text = "\n".join(TOOL_SAYS + [WEEKLY] + lines_of("stack", 1_100))
    assert 1_300 < len(text) < 2_300, len(text)
    got = READER.read(text)
    eq((got.window, got.resets_at, got.reset_phrase), ("tuần", vn(2027, 3, 16, 15), "resets Mar 16, 8am (UTC)"))


# --- 2A: limit used up, or only too many calls right now ---------------------------------
STATUSES = (None, 429, "429", 400, 413, 503, 200)
KINDS, ACTIONS = {"tpm", "tpd", "rpm", "rpd", "context", "rate"}, {"shrink", "wait", "wait_long", "unknown"}
ANTHROPIC_BUSY = '{"type":"error","error":{"type":"rate_limit_error","message":"Error"},"request_id":"req_x1"}'
ANTHROPIC_ORG = ("This request would exceed your organization's rate limit of 80,000 input tokens per minute. For details, "
                 "refer to: https://docs.example.com/rate-limits; see the response headers for current usage.")
OPENAI_QUOTA = "You exceeded your current quota, please check your plan and billing details."
GEMINI_QUOTA = (OPENAI_QUOTA + " * Quota exceeded for metric: generativelanguage.example.com/{}, "
                "limit: 15 Please retry in 32.5s.")
UPSTREAM = ("m-free is temporarily rate-limited upstream. Please retry shortly, or add your own key to "
            "accumulate your rate limits: https://router.example.com/settings/integrations")


def not_limit(body, note=""):
    """"Not a limit error" under every status code, and nothing for the memory to keep."""
    for status in STATUSES:
        eq(read_api_limit(body, status), None, f"{note or repr(body)[:70]} with status {status}")
    eq(CeilingMemory().learn("p", "m", read_api_limit(body, 429)), False, "no ceiling is learned")


def wrap(message, **more):
    return json.dumps({"error": {"message": message, **more}})


# (provider family, [(limit body, kind, action, ceiling, used, requested, wait)], [bodies the caller resends])
TABLE_2A = (
    ("Groq and alike", [
        ("Rate limit reached for model m-nhanh in organization org_7k on requests per minute (RPM): Limit 30, "
         "Used 30, Requested 1. Please try again in 1.8s.", "rpm", "wait", 30, 30, 1, 1.8)],
     ["", "<html><head><title>gateway</title></head><body>\n<h1>slow down</h1>\n</body></html>"]),
    ("OpenAI", [
        ("This model's maximum context length is 128000 tokens. However, you requested 141250 tokens",
         "context", "shrink", 128000, 0, 141250, 0.0),
        ("Rate limit reached for m-lon in organization org-Q4 on tokens per min (TPM): Limit 60000, Used 58300, "
         "Requested 2900. Please try again in 1.2s.", "tpm", "wait", 60000, 58300, 2900, 1.2)],
     [OPENAI_QUOTA, wrap(OPENAI_QUOTA, type="insufficient_quota", code="insufficient_quota"), "insufficient_quota"]),
    ("Anthropic", [
        ("prompt is too long: 231500 tokens > 200000 maximum", "context", "shrink", 200000, 0, 231500, 0.0)],
     [ANTHROPIC_BUSY, ANTHROPIC_ORG, wrap(ANTHROPIC_ORG, type="rate_limit_error")]),
    ("Google Gemini", [
        ("The input token count (1310000) exceeds the maximum number of tokens allowed (1048576).",
         "context", "shrink", 1048576, 0, 1310000, 0.0)],
     ["Resource has been exhausted (e.g. check quota).", "RESOURCE_EXHAUSTED",
      wrap("Resource has been exhausted (e.g. check quota).", code=429, status="RESOURCE_EXHAUSTED"),
      GEMINI_QUOTA.format("generate_content_free_tier_requests"), GEMINI_QUOTA.format("generate_requests_per_minute"),
      wrap(GEMINI_QUOTA.format("input_tokens_per_minute"), code=429, status="RESOURCE_EXHAUSTED")]),
    ("OpenRouter", [
        (wrap("Provider returned error", code=429, metadata={"raw": "Rate limit reached for model m on tokens per minute "
              "(TPM): Limit 6000, Used 5400, Requested 1100. Please try again in 5s."}), "tpm", "wait", 6000, 5400, 1100, 5.0)],
     ["Rate limit exceeded: free-models-per-min", "Rate limit exceeded: free-models-per-day", UPSTREAM,
      wrap("Provider returned error", code=429, metadata={"raw": UPSTREAM, "provider_name": "lab"})]),
    ("DeepSeek", [
        ("This model's maximum context length is 65536 tokens. However, you requested 70210 tokens",
         "context", "shrink", 65536, 0, 70210, 0.0)],
     ["Insufficient Balance", wrap("Insufficient Balance", type="unknown_error", code="invalid_request_error")]),
    ("Ollama cloud (shape estimated)", [("too many requests", "rate", "unknown", 0, 0, 0, 0.0)],
     ["server busy, please try again later", wrap("the server is busy right now, please try again in a moment")]),
)


def table_cases(family, limits, resent):
    @case(f"2A table, {family}: the limit error is read with its numbers")
    def _():
        for body, *want in limits:
            got = api(body, 429)
            eq([got.kind, got.action, got.ceiling, got.used, got.requested, got.wait_seconds], want, body[:50])

    @case(f"2A table, {family}: congestion and account trouble are not limits (the caller resends)")
    def _():
        for body in resent:
            not_limit(body)


for row in TABLE_2A:
    table_cases(*row)


@case("A10 a result needs a full counter with numbers, an oversized call or a listed throttle phrase")
def _():
    eq(api("on tokens per day (TPD): Limit 5000, Used 4990, Requested 40").kind, "tpd", "(a)")
    for text in ("request too large", "context_length_exceeded", "too many tokens", "maximum context length is 8192 tokens"):
        eq(api(text).kind, "context", "(b) " + text)
    for text in ("Rate limit reached", "RATE LIMIT REACHED for model m", "too many requests", "rate_limit_exceeded",
                 wrap("Error", code="rate_limit_exceeded")):
        eq((api(text).kind, api(text).action), ("rate", "unknown"), "(c) " + text)
    for text in ("Rate limit exceeded", "You are being rate limited", "rate-limited", "Rate limits apply to this key",
                 "Request was throttled", "Quota exceeded", "Limit 30", "limit: 30, please slow down",
                 "You have reached your quota of 500 requests per day", "requests per minute (RPM): Limit 30",
                 "Request quota exhausted for requests per minute, limit 30", "too many calls", "rate limit will be reached"):
        not_limit(text)


@case("A10 example 16: a listed throttle phrase, with and without the wait")
def _():
    said = "Too many requests. Try again in 15s"
    got = api(said)
    eq((got.kind, got.action, got.wait_seconds, got.quote), ("rate", "wait", 15.0, said))
    got = api("Too many requests.")
    eq((got.kind, got.action, got.wait_seconds), ("rate", "unknown", 0.0))


@case("A11 example 17: a status code is never grounds, and never changes the answer")
def _():
    for body in ("<html><body>slow down</body></html>", "", None, b"\xff\xfe\x00", 12345, [], "zxcv qwer uiop", "Error"):
        not_limit(body)
    for body in ("Too many requests. Try again in 15s", GROQ, "prompt is too long: 260000 tokens > 200000 maximum"):
        answers = [read_api_limit(body, status) for status in STATUSES]
        assert answers[0] is not None and all(answer == answers[0] for answer in answers), body[:40]


@case("A12 example 15: a machine label without a sentence of the provider is not a limit")
def _():
    for body in (ANTHROPIC_BUSY, json.loads(ANTHROPIC_BUSY), "rate_limit_error", wrap("Error", type="rate_limit_error")):
        not_limit(body)
    eq(api(wrap("Error", type="rate_limit_exceeded")).kind, "rate", "the listed code is another word than this label")


@case("A13 example 19: general talk of quota or pacing is not a limit, and its number is not kept")
def _():
    memory = CeilingMemory()
    for text in ("Daily allowance is used up for this key, come back tomorrow", ANTHROPIC_ORG, OPENAI_QUOTA, UPSTREAM,
                 GEMINI_QUOTA.format("generate_requests_per_minute"), "Insufficient Balance",
                 "rate limit of 40,000 input tokens per minute exceeded", "Quota of 15 requests per minute exceeded"):
        not_limit(text)
        eq(memory.learn("lab", "m", read_api_limit(text, 429)), False, text[:40])
    eq((memory.recall("lab", "m"), memory.single_call_ceiling("lab", "m"), memory.snapshot()), (None, 0, []))


@case("A14 example 18: a plan notice is no API limit; the second question still reads it")
def _():
    eq(read_api_limit(WEEKLY, 429), None)
    got = READER.read(WEEKLY)
    eq((got.window, got.resets_at), ("tuần", vn(2027, 3, 16, 15)))
    more = (SPEND, SPEND_LONG, CHATGPT.format("", ""), "You've hit your usage limit. Try again in 3 hours 40 minutes.",
            "You've hit your limit \u00b7 resets 4pm (UTC)", "try again at Jan 9th, 2028 9:05 PM \u00b7 usage limit reached")
    for text in [text for text, _ in PLAN_SENTENCES] + list(more):
        not_limit(text)
        assert READER.read(text), text


@case("A15 'not a limit' is one yes/no test; a result's advice and wait say the rest")
def _():
    minute = "on tokens per minute (TPM): Limit 8000, Used 7100, Requested 2300"
    for text, action, waits in (("Too many requests. Try again in 15s", "wait", True), (minute + ". Try again in 4.2s", "wait", True),
                                (minute, "wait", False), (minute + ". Try again in 26h", "wait", False), (RPD, "wait_long", False),
                                (TPM, "shrink", False), ("too many requests", "unknown", False),
                                ("Too many requests. Try again in 900h", "unknown", False)):
        got = read_api_limit(text, 429)
        assert got is not None and isinstance(got, lr.ApiLimit), text
        assert got.kind in KINDS and got.action in ACTIONS, (got.kind, got.action)
        eq((got.action, got.wait_seconds > 0), (action, waits), text)
        assert got.kind != "rate" or got.action == ("wait" if got.wait_seconds else "unknown"), text
    eq(api("too many requests").quote, "too many requests", "unknown: the caller prints the provider's words")
    assert read_api_limit("Daily allowance is used up for this key, come back tomorrow", 429) is None


# --- failure cases ---------------------------------------------------------------------
@case("L1 junk never raises")
def _():
    loop = {}
    loop["error"] = loop
    for junk in (None, "", 5, 1.5, [], {}, loop, {"n": 10 ** 5000}, b"\xff\xfe", "\ud800 limit \x00", "{" * 5000, "[" * 9000,
                 '{"a":' * 5000, "\ufffd" * 99, object()):
        read_api_limit(junk, junk)
        READER.read(junk, junk, junk)
        eq(READER.is_only_notice(junk), False)
    eq(READER.read(b"Weekly limit reached").window, "tuần")
    eq(read_api_limit({"error": {"message": "too many requests"}}).kind, "rate")


HOSTILE = ("You've hit your limit resets ", "weekly ", "limit 1, ", "1h ", "limit ", "quota exceeded for quota metric '",
           "maximum context length is 1 ", "resets Jan 1 ", " ", "\n ", "exceeds ", "''", "tokens per minute (", "1,111",
           "{\"a\":", "if ", "https://", "model ", "try again in 1h 1h ", "error ", "[", "and please ", "\x1b[1",
           "usage limit reached ", "http://a/resource_exhausted/resource_exhausted ", "hit ", "exceed ", "cc_cli_limit_message ",
           "tokens per minute Limit 1, Used 2 ", "usage limit reached. ads ", "You've hit your limit " + "resets at " * 16,
           "exceeded your ", "limit 1 used 2 requested 3 x ", "{\"a\":\"{\"},", "resets ")


def hostile_seconds(seed, size):
    text = (seed * (size // len(seed) + 1))[:size]
    worst = 0.0
    for call in (lambda: read_api_limit(text), lambda: READER.read(text), lambda: READER.is_only_notice(text),
                 lambda: READER.reset_time(text)):
        began = time.process_time()
        call()
        worst = max(worst, time.process_time() - began)
    return worst


@case("L1 hostile text: time grows with length and no faster")
def _():
    costs = {seed: max(hostile_seconds(seed, 9_000), hostile_seconds(seed, 400_000)) for seed in HOSTILE}
    slowest = max(costs.values())
    print(f"      slowest hostile call at 400000 chars: {slowest:.3f}s")
    assert slowest < 5, slowest  # CPU time; a quadratic reader needs minutes here
    for seed in sorted(costs, key=costs.get)[-4:]:
        small, large = (min(hostile_seconds(seed, size) for _ in "12") for size in (250_000, 2_000_000))
        print(f"      {seed[:24]!r}: {small:.3f}s at 250000, {large:.3f}s at 2000000 (8 times the text)")
        assert large < max(small, 0.1) * 24, (seed, small, large)


@case("L1 hostile companions under a notice: is_only_notice grows with length and no faster")
def _():
    def seconds(text):
        runs = []
        for _ in range(3):
            began = time.process_time()
            READER.is_only_notice(text)
            runs.append(time.process_time() - began)
        return min(runs)
    for seed in ("[codex] ", "codex ", "error: ", "request error, ", "try again later. ", "wait or ", "/usage ", "- | ",
                 "https://claude.ai/ ",
                 "run (", "a", "a-", " until 5pm", "you can also ", "Weekly limit reached. Upgrade to ", "resets 5", "a: ", "to a, ",
                 "'a "):
        small, large = (seconds(CLAUDE_7AM + "\n" + seed * (size // len(seed))) for size in (20_000, 160_000))
        assert large < max(small, 0.05) * 24, (seed, small, large)


@case("L2 no zone data: UTC, GMT and offsets still work, names use machine time")
def _():
    bare = PlanReader(clock=lambda: NOW, local_zone=VN, find_zone=no_zone_data)
    for words, want in (("7am (UTC)", (14, 0)), ("7am (GMT)", (14, 0)), ("5pm (GMT+7)", (17, 0)),
                        ("5pm (America/New_York)", (17, 0))):
        eq(resets("resets " + words, reader=bare), vn(2027, 3, 14, *want), words)


@case("L3 daylight saving: local wall time gives the right epoch")
def _():
    def utc(*parts):
        return int(datetime(*parts, tzinfo=timezone.utc).timestamp())
    east = "(America/New_York)"
    eq(resets(f"resets 1am {east}", now=utc(2027, 3, 14, 5)), utc(2027, 3, 14, 6), "before the jump")
    eq(resets(f"resets 4am {east}", now=utc(2027, 3, 14, 5)), utc(2027, 3, 14, 8), "after the jump")
    eq(resets(f"resets 4pm {east}", now=utc(2027, 3, 13, 22)), utc(2027, 3, 14, 20), "a 23-hour day")
    eq(resets(f"resets 1:30am {east}", now=utc(2027, 11, 7, 6, 10)), utc(2027, 11, 7, 6, 30), "second pass")


@case("L3 default reader uses the machine's own clock and zone")
def _():
    now = datetime(2027, 6, 1, 9).timestamp()
    got = PlanReader().read("You've hit your limit \u00b7 resets 4pm", now=now)
    eq(got.resets_at, int(datetime(2027, 6, 1, 16).timestamp()))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    faulthandler.dump_traceback_later(900, exit=True)  # a hang ends the run with a failure
    failed = 0
    for name, fn in CASES:
        try:
            fn()
            print("ok   ", name)
        except Exception as exc:
            failed += 1
            print("FAIL ", name, "->", type(exc).__name__, exc)
    print(f"{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
