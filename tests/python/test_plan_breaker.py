"""Run with: python test_plan_breaker.py"""
import json
import logging
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
from plan_breaker import PlanBreaker, ban_words

logging.disable(logging.CRITICAL)
GOOGLE = ("Antigravity has been disabled in this account for violation of Terms of Service. "
          "Please submit an appeal to continue using this product: https://forms.example/appeal")
OPENAI = "Your OpenAI account has been deactivated, please check your email."
CLAUDE = "API Error: 400 This organization has been disabled."
SENTENCES = ["disabled in this account for violation of Terms of Service",
             "submit an appeal to continue using this product", "account_deactivated",
             "account has been deactivated", "organization has been disabled"]
ORDINARY = ["usage limit reached", "You've hit your limit, resets 3pm", "401 Unauthorized", "Please log in again",
            "Incorrect API key provided", "invalid_api_key", "503 server overloaded", "account rate limited", ""]
AG, GPT, CC = "antigravity-cli", "openai-oauth", "anthropic-cli"


def acc(id, label="", enabled=True):
    return {"id": id, "label": label, "enabled": enabled}


class Shop:
    """The rest of the app: account lists, an inbox that drops repeated keys, a clock."""

    def __init__(self, folder):
        self.dir, self.time, self.lang, self.inbox, self.tries = Path(folder), 1000.0, "vi", {}, []
        self.accounts = {AG: [acc("main", "Shop chính"), acc("p2", "Phụ 2")],
                         GPT: [acc("main"), acc("b")], CC: [acc("main")]}
        self.restart()

    def restart(self):
        self.file = self.dir / "plan_bans.json"
        self.b = PlanBreaker(self.dir, lambda plan: self.accounts[plan], self.send, lambda: self.lang, lambda: self.time)

    def send(self, text, key):
        self.tries.append(key)
        if self.lang == "inbox down":
            raise RuntimeError("inbox down")
        self.inbox.setdefault(key, text)

    def ban(self, plan=AG, account="p2", error=GOOGLE):
        return self.b.report_engine_error(plan, account, engine_error=error)

    def last(self):
        return list(self.inbox.values())[-1]


def K1_every_provider_sentence_any_case(s):
    for text in SENTENCES:
        for line in (text, text.upper(), f"Error 403: {text}. More."):
            assert text.lower() in ban_words(line).lower(), line


def K2_ordinary_trouble_is_not_a_ban(s):
    for text in ORDINARY + [None]:
        assert ban_words(text) == "" and not s.ban(error=text), text
    assert not s.b.is_paused(AG) and not s.inbox


def K3_MCP_lines_are_skipped_other_lines_still_count_example_6(s):
    assert not s.ban(error="mcp server crm: account_deactivated\nusage limit reached")
    for line in ("12:01 ERROR MCP client `crm`: ", "rmcp::transport: ", "tool mcp__crm__list: ", "mcpServers.crm: "):
        assert ban_words(line + "account_deactivated") == "", line
    assert s.ban(error="mcp server crm: connection refused\r\n" + CLAUDE)


def K4_the_error_must_be_named_by_the_caller(s):
    try:
        s.b.report_engine_error(CC, "main", CLAUDE)
    except TypeError:
        pass
    else:
        raise AssertionError("a bare text was accepted")
    assert not s.b.is_paused(CC) and not s.file.exists()


def K5_only_the_banned_plan_pauses_example_1(s):
    assert s.ban() is True
    assert [s.b.is_paused(p) for p in (AG, GPT, CC, "grok-cli")] == [True, False, False, False]
    assert len(s.inbox) == 1 and "Phụ 2" in s.last()
    assert not s.ban(plan="some-api-key") and not s.b.is_paused("some-api-key")


def K6_survives_a_restart_example_2_without_a_second_notice(s):
    s.ban()
    s.restart()
    assert s.b.is_paused(AG) and s.b.bans(AG)[0].account == "p2"
    s.ban()
    assert len(s.tries) == 1


def K7_one_notice(s):
    s.ban(), s.ban(), s.ban(account="main")
    assert len(s.tries) == 1 and {b.account for b in s.b.bans(AG)} == {"main", "p2"}


def K8_an_account_the_owner_turned_off_cannot_pause_the_rest_example_4(s):
    s.accounts[GPT][0]["enabled"] = False
    assert not s.ban(GPT, "main", OPENAI) and not s.b.is_paused(GPT) and not s.inbox
    s.accounts[GPT][1]["enabled"] = False
    assert s.ban(GPT, "main", OPENAI), "no other account is on, so there is nobody to spare"


def K8_the_owner_turning_it_off_while_the_report_is_running(s):
    rows, calls = s.accounts[GPT], []

    def slow_list(plan):
        seen = [dict(r) for r in rows]
        if not calls:
            calls.append(1)
            rows[0]["enabled"] = False
            b.account_turned_off(GPT, "main")
        return seen
    b = PlanBreaker(s.dir, slow_list, s.send, lambda: "vi")
    assert not b.report_engine_error(GPT, "main", engine_error=OPENAI)
    assert not b.is_paused(GPT) and not s.inbox


def K9_an_unreadable_account_list_still_pauses(s):
    for bad in (None, 5, [{"id": "main"}], ["x"]):
        s.accounts[GPT] = bad
        assert s.ban(GPT, "main", OPENAI), bad
        s.b.plan_chosen(GPT)
    del s.accounts[GPT]
    assert s.ban(GPT, "main", OPENAI)
    assert "tài khoản số 1" in s.last() and "chọn lại thẻ ChatGPT" in s.last()


def K10_an_unknown_account_means_account_1(s):
    for unknown in (None, "", "  "):
        s.ban(account=unknown)
        assert [b.account for b in s.b.bans(AG)] == ["main"]
        s.b.account_turned_off(AG, unknown)
        assert not s.b.is_paused(AG)


def K11_K12_the_owner_reopens_by_turning_accounts_off_or_choosing_the_plan_example_3(s):
    s.ban(), s.ban(account="main"), s.ban(CC, "main", CLAUDE)
    s.b.account_turned_off(AG, "p2")
    assert s.b.is_paused(AG)
    s.b.account_turned_off(AG, "main")
    assert not s.b.is_paused(AG) and s.b.is_paused(CC)
    s.ban(GPT, "main", OPENAI), s.ban(GPT, "b", OPENAI)
    s.b.plan_chosen(GPT)
    s.restart()
    assert [s.b.is_paused(p) for p in (AG, GPT, CC)] == [False, False, True]


def K13_K13b_time_restarts_other_plans_and_healthy_accounts_reopen_nothing(s):
    s.ban()
    s.time += 10 * 365 * 86400
    s.b.account_turned_off(AG, "main"), s.b.plan_chosen(GPT)
    assert s.b.is_paused(AG)
    s.restart()
    assert s.b.is_paused(AG)


def K14_who_since_when_and_the_provider_s_words(s):
    s.ban(account="main")
    s.time = 2000.0
    s.ban(), s.ban(account="main", error=CLAUDE)
    first, second = s.b.bans(AG)
    assert (first.account, first.since, first.words) == ("main", 1000.0, GOOGLE) and second.since == 2000.0
    assert s.b.bans(GPT) == []
    raw = '{"error":{"message":"%s","code":"account_deactivated"}}' % OPENAI
    assert ban_words(raw) == OPENAI
    long = ban_words("x" * 500 + GOOGLE + "y" * 500)
    assert SENTENCES[0] in long and "https://forms.example/appeal" in long and len(long) < 260
    assert ban_words("\x1b[31m" + CLAUDE + "\x1b[0m\ud800") == CLAUDE


def K15_a_ready_refusal_that_triggers_nothing(s):
    assert s.b.refusal(GPT) == ""
    s.ban(GPT, "main", OPENAI)
    for lang, word in (("vi", "tạm ngắt"), ("en", "paused")):
        s.lang = lang
        text = s.b.refusal(GPT)
        assert word in text and "ChatGPT" in text and not ban_words(text)
        assert not any(bad in text.lower() for bad in ("đăng nhập", "log in", "sign in", "login", "401", "auth", "khoá")), text


def K16_edits_from_outside_are_seen(s):
    s.ban()
    s.file.write_text("{}", encoding="utf-8")
    assert not s.b.is_paused(AG)
    entry = {GPT: {"main": {"at": 1.5, "text": "gone"}}}
    s.file.write_bytes(b"\xef\xbb\xbf" + json.dumps(entry).encode())
    assert s.b.bans(GPT) == [("main", 1.5, "gone")]
    began = time.perf_counter()
    for _ in range(1000):
        s.b.is_paused(GPT)
    each = (time.perf_counter() - began) * 1000
    print(f"     one status question: {each:.0f} microseconds")
    assert each < 2000
    s.file.unlink()
    assert not s.b.is_paused(GPT)


def M3_the_notice_answers_the_owner_s_questions_in_both_languages(s):
    many = {"vi": ("Google", "Phụ 2", GOOGLE, "thẻ khác", "để yên", "kháng nghị", "tắt hoặc gỡ", "chọn lại thẻ"),
            "en": ("Google", "Phụ 2", GOOGLE, "another card", "left alone", "appeal", "turn off or remove", "main card")}
    for lang, words in many.items():
        s.lang = lang
        s.ban()
        assert all(w in s.last() for w in words), s.last()
        s.b.plan_chosen(AG)
        s.ban(GPT, "b", OPENAI)
        assert ("tài khoản số 2" if lang == "vi" else "account number 2") in s.last()
        s.b.plan_chosen(GPT)
        s.ban(CC, "main", CLAUDE)
        assert "tắt hoặc gỡ" not in s.last() and "turn off" not in s.last(), "a lone account has no switch"
        assert ("chọn lại thẻ" if lang == "vi" else "pick Claude Code") in s.last()
        s.b.plan_chosen(CC)
    s.accounts[AG][1]["label"] = "A" * 300 + "\n{x}"
    s.ban()
    assert "A" * 60 in s.last() and "A" * 61 not in s.last()
    s.b.plan_chosen(AG)
    s.ban(account="removed")
    assert '"removed"' in s.last() and "turn off" not in s.last(), "nothing left on the page to turn off"
    assert not any(c in t for t in s.inbox.values() for c in "\u2013\u2014")


def L1_N2_a_dead_disk_or_inbox_never_breaks_the_chat_and_the_pause_holds(s):
    (s.dir / "blocked").write_text("a file, not a folder")
    s.dir, s.lang = s.dir / "blocked", "inbox down"
    s.restart()
    assert s.ban() and s.b.is_paused(AG) and not s.inbox
    s.lang = "vi"
    s.ban(account="main")
    assert len(s.inbox) == 1 and s.tries[0] == s.tries[1] and len(s.b.bans(AG)) == 2
    s.b.plan_chosen(AG)
    assert not s.b.is_paused(AG)


def L2_a_damaged_file_means_nobody_is_banned_and_saving_works_again(s):
    for junk in (b"", b"{", b"[1]", b"\xff\xfe\x00", b"[" * 200_000, b'{"%s": [], "x": {"main": 3}}' % AG.encode()):
        s.file.write_bytes(junk)
        assert not s.b.is_paused(AG), junk[:20]
        s.ban()
        s.restart()
        assert s.b.is_paused(AG)
    s.file.write_text(json.dumps({AG: {"main": {"at": "?"}, "p2": 1}}))
    assert s.b.bans(AG) == [("main", 0, "")], "a record with a bad time is still a ban"


def L3_a_huge_error_is_quick_and_its_start_is_enough(s):
    for big in ("a" * 5_000_000, "account_deactivated " * 250_000, "mcp\n" * 1_000_000, '"' * 5_000_000):
        began = time.perf_counter()
        ban_words(big)
        took = (time.perf_counter() - began) * 1000
        print(f"     {took:.1f} ms")
        assert took < 100
    assert s.ban(error="at frame\n" * 1500 + CLAUDE + "\n" + "z" * 5_000_000)


def L4_N3_many_threads_one_notice_every_record_a_readable_file(s):
    s.accounts[AG] = [acc(f"a{i}") for i in range(12)]
    gate, stop, broken = threading.Barrier(12), threading.Event(), []

    def report(i):
        gate.wait()
        s.ban(account=f"a{i}"), s.ban(account="a0")

    def read():
        while not stop.is_set():
            s.b.is_paused(AG)
            try:
                json.loads(s.file.read_bytes())
            except OSError:
                pass  # missing at first, or being swapped on Windows
            except ValueError as error:
                broken.append(error)
    reader = threading.Thread(target=read)
    threads = [threading.Thread(target=report, args=(i,)) for i in range(12)]
    for t in [reader] + threads:
        t.start()
    for t in threads:
        t.join()
    stop.set(), reader.join()
    assert not broken and len(s.tries) == 1
    s.restart()
    assert len(s.b.bans(AG)) == 12
    assert [p.name for p in s.dir.iterdir()] == ["plan_bans.json"], "leftover temporary files"
    if os.name == "posix":
        assert s.file.stat().st_mode & 0o077 == 0


def N1_a_later_ban_of_the_same_account_is_announced_again(s):
    s.ban()
    s.b.account_turned_off(AG, "p2")
    s.ban()
    s.restart()
    s.b.plan_chosen(AG)
    s.ban()
    assert len(s.inbox) == 3


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    red, cases = 0, [(name, fn) for name, fn in list(globals().items()) if name[0] in "KLMN" and name[1].isdigit()]
    for name, run in cases:
        with tempfile.TemporaryDirectory() as folder:
            try:
                run(Shop(folder))
                print("ok  ", name)
            except Exception:
                red += 1
                print("FAIL", name)
                traceback.print_exc(file=sys.stdout)
    print(f"{len(cases) - red}/{len(cases)} passed")
    sys.exit(1 if red else 0)
