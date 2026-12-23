"""Run: python test_provider_ledger.py. Codes in the names point at the spec."""
import copy
import json
import os
import stat
import sys
import tempfile
import threading
import traceback
from pathlib import Path

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
from provider_ledger import CLAUDE_CODE as CLAUDE, LABEL_MAX, Ledger, RestBook, nearest_level

KEYS = {"groq": "groq_api_key", "deepseek": "deepseek_api_key", "openrouter": "openrouter_api_key"}
START = {CLAUDE: {"model": "sonnet", "reasoning": "high"}, "chatgpt": {"model": "gpt", "reasoning": "high"},
         "groq": {"model": "llama", "reasoning": "low"}}
CASES = []


def case(func):
    CASES.append(func)
    return func


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def ledger(model=None, clock=None, rests=None, **more):
    return Ledger({} if model is None else model, rests or RestBook(None, clock or Clock()), KEYS, **more)


def eq(got, want):
    assert got == want, f"\n   got  {got!r}\n   want {want!r}"


def prof(model, reasoning="high"):
    return {"model": model, "reasoning": reasoning}


def three():
    return {"order": [CLAUDE, "chatgpt", "groq"], "main": {"provider": CLAUDE, "model": "opus"},
            "reasoning": "xhigh", "profiles": {"chatgpt": prof("gpt-big", "off")},
            "defaults": copy.deepcopy(START), "future": {"keep": 1}}


def tries(plan):
    return [(t["provider"], t["model"], t["role"]) for t in plan]


# Order

@case
def T1_keeps_signed_in_cards_then_appends_newcomers():
    book = ledger({"order": ["chatgpt", CLAUDE]})
    eq(book.order([CLAUDE, "deepseek"]), [CLAUDE, "deepseek"])
    eq(book.order(), ["chatgpt", CLAUDE])
    eq(book.order([]), [])
    eq(book.primary([]), "chatgpt")
    eq(book.primary(["deepseek"]), "deepseek")


@case
def T2_no_book_derives_main_from_old_fields():
    for model, main, name in [
            ({}, CLAUDE, ""),
            ({"engine": "cli", "claude_model": "opus"}, CLAUDE, "opus"),
            ({"claude_model": "opus"}, CLAUDE, "opus"),
            ({"engine": "anthropic-api", "claude_model": "opus"}, "anthropic-api", "opus"),
            ({"engine": "openrouter", "openrouter_model": "x/y"}, "openrouter", "x/y"),
            ({"engine": "groq", "claude_model": "opus"}, "groq", ""),
            ({"engine": "groq", "main": {"provider": "chatgpt", "model": "gpt"}}, "chatgpt", "gpt")]:
        book = ledger(model)
        eq(book.order(), [main])
        eq(book.profile(main), prof(name))
    eq(ledger({"engine": "groq"}).order([CLAUDE, "groq"]), ["groq", CLAUDE])


@case
def T3_T10_reorder_keeps_every_profile():
    model = three()
    book = ledger(model)
    before = {p: book.profile(p) for p in model["order"]}
    eq(before[CLAUDE], prof("opus", "xhigh"))
    assert book.save_order(["groq", CLAUDE, "chatgpt", "groq"])
    eq(book.order(), ["groq", CLAUDE, "chatgpt"])
    eq({p: book.profile(p) for p in before}, before)
    eq(model["main"], {"provider": "groq", "model": "llama"})
    eq(model["reasoning"], "low")
    eq(model["future"], {"keep": 1})
    kept = copy.deepcopy(model)
    assert not book.save_order([])
    assert not book.save_order(["", None, 4])
    eq(model, kept)


@case
def T3_old_main_missing_from_new_order_keeps_profile():
    book = ledger(three())
    book.save_order(["groq"])
    eq(book.profile(CLAUDE), prof("opus", "xhigh"))


@case
def T4_promote_moves_one_card():
    book = ledger(three())
    book.promote("groq")
    eq(book.order(), ["groq", CLAUDE, "chatgpt"])
    book.promote("chatgpt", model="gpt-new")
    eq(book.order(), ["chatgpt", "groq", CLAUDE])
    eq(book.profile("chatgpt"), prof("gpt-new", "off"))
    eq(book.model["main"], {"provider": "chatgpt", "model": "gpt-new"})
    eq(book.model["reasoning"], "off")
    eq(book.profile(CLAUDE), prof("opus", "xhigh"))


@case
def T5_new_provider_goes_last():
    book = ledger(three())
    book.connect("deepseek")
    eq(book.order(), [CLAUDE, "chatgpt", "groq", "deepseek"])
    book.connect("chatgpt")
    eq(book.order(), [CLAUDE, "chatgpt", "groq", "deepseek"])
    fresh = ledger({"engine": "cli"})
    fresh.connect("deepseek", signed_in=[CLAUDE, "deepseek", "groq"])
    eq(fresh.order(), [CLAUDE, "groq", "deepseek"])


@case
def T6_remove_never_leaves_an_empty_order():
    book = ledger(three())
    book.remove("nobody")
    book.remove(CLAUDE)
    eq(book.order(), ["chatgpt", "groq"])
    eq(book.model["main"], {"provider": "chatgpt", "model": "gpt-big"})
    eq(book.model["reasoning"], "off")
    book.remove("chatgpt")
    book.remove("groq")
    eq(book.order(), ["groq"])
    book.remove("groq", signed_in=["groq", "deepseek"])
    eq(book.order(), ["deepseek"])
    book.connect(CLAUDE)
    eq(book.profile(CLAUDE), prof("opus", "xhigh"))


# Profiles

@case
def T7_profile_sources():
    book = ledger(three())
    eq(book.profile("chatgpt"), prof("gpt-big", "off"))
    eq(book.profile(CLAUDE), prof("opus", "xhigh"))
    eq(book.profile("groq"), prof("llama", "low"))
    eq(book.profile("deepseek"), prof(""))
    eq(ledger({"defaults": START}).profile(CLAUDE), prof("sonnet"))


@case
def T8_T10_edit_one_part():
    book = ledger(three())
    book.set_profile(CLAUDE, reasoning="off")
    eq(book.profile(CLAUDE), prof("opus", "off"))
    eq(book.model["reasoning"], "off")
    book.set_profile(CLAUDE, model="haiku")
    eq(book.model["main"], {"provider": CLAUDE, "model": "haiku"})
    eq(book.profile(CLAUDE), prof("haiku", "off"))
    main = copy.deepcopy(book.model["main"])
    book.set_profile("groq", model="")
    eq(book.profile("groq"), prof("", "low"))
    book.set_profile("groq", reasoning="extreme")
    eq(book.profile("groq"), prof("", "high"))
    eq(book.model["main"], main)
    eq(book.model["reasoning"], "off")


@case
def T9_nearest_level():
    for choice, has, want in [("ultra", ["low", "high"], "high"), ("medium", ["low", "high"], "low"),
                              ("high", ["high"], "high"), ("off", ["medium", "high"], "off"),
                              ("low", ["medium", "off"], "off"), ("ultra", [], "off"), ("high", None, "off"),
                              ("odd", ["low", "high"], "high"), ("xhigh", ["max", 3, "low"], "low")]:
        eq(nearest_level(choice, has), want)


@case
def T9_off_stays_off_whatever_the_model_lists():
    for has in (["low", "high"], ["low"], ["ultra"], ["off", "low"], [], None):
        eq(nearest_level("off", has), "off")
    eq(nearest_level("low", ["high"]), "high")  # only the exact choice "off" is special


# Accounts

def groq3(clock=None, rests=None):
    book = ledger({}, clock, rests)
    book.save_accounts("groq", [{"label": n, "key": "k" + n} for n in "ABC"])
    return book, [a.id for a in book.accounts("groq")]


@case
def T11_old_single_key_shows_as_first_account():
    model = {"groq_api_key": "old"}
    first, = ledger(model).accounts("groq")
    again, = ledger(model).accounts("groq")
    eq((first.id, first.key, first.enabled), (again.id, "old", True))
    eq(model, {"groq_api_key": "old"})
    eq(first.title, "Khoá 1")
    assert "old" not in repr(first)


@case
def T24_empty_list_beside_an_old_key_shows_that_key():
    clock = Clock()
    model = {"accounts": {"groq": []}, "groq_api_key": "old"}
    never_listed, = ledger({"groq_api_key": "old"}).accounts("groq")
    first, = ledger(model, clock).accounts("groq")
    eq((first.id, first.key, first.enabled), (never_listed.id, "old", True))
    eq(ledger(model).accounts("groq"), [first])
    eq(model, {"accounts": {"groq": []}, "groq_api_key": "old"})  # reading writes nothing
    book = ledger(model, clock)
    eq(book.current_account("groq"), first)  # T13
    eq(book.rest_key("old", seconds=60), [("groq", first.id)])  # T16
    eq(book.accounts("groq")[0].rest_until, clock.now + 60)
    eq(ledger({"accounts": {"groq": []}, "groq_api_key": "  "}).accounts("groq"), [])
    eq(ledger({"accounts": {CLAUDE: []}, "groq_api_key": "old"}).accounts(CLAUDE), [])  # plans have no old key
    eq(book.save_accounts("groq", []), [])  # T12 unchanged: a save through the unit removes for real
    eq((model["groq_api_key"], model["account_keys"]), ("", {}))
    eq(ledger(json.loads(json.dumps(model))).accounts("groq"), [])


@case
def T25_wording_comes_from_the_callers_picker():
    model = {"groq_api_key": "old", "accounts": {CLAUDE: [{"id": "home"}]}}
    seen = []

    def third_language(vi, en):
        seen.append((vi, en))
        return "<" + en + ">"  # e.g. a word book that translates from the English

    book = ledger(model, pick=third_language)
    eq([book.accounts(p)[0].title for p in ("groq", CLAUDE)], ["<Key 1>", "<Account 1>"])
    eq(seen, [("Khoá 1", "Key 1"), ("Tài khoản 1", "Account 1")])
    eq(ledger(model, pick=lambda vi, en: en).accounts("groq")[0].title, "Key 1")
    eq(ledger(model).accounts(CLAUDE)[0].title, "Tài khoản 1")  # no picker given: Vietnamese
    try:
        Ledger(model, RestBook(None, Clock()), KEYS, lang=lambda: "en")
    except TypeError:
        return
    raise AssertionError("a language code must not be accepted")


@case
def T11_plan_accounts_and_missing_enabled():
    book = ledger({"accounts": {CLAUDE: [{"id": "home"}, {"id": "shop", "label": "Shop", "enabled": False}]}})
    eq([(a.id, a.title, a.enabled) for a in book.accounts(CLAUDE)],
       [("home", "Tài khoản 1", True), ("shop", "Shop", False)])
    eq(book.current_account(CLAUDE).id, "home")


@case
def T12_save_reorders_renames_and_keeps_unsent_keys():
    book, (a, b, c) = groq3()
    book.rests.rest("groq", c, seconds=50)
    book.save_accounts("groq", [{"id": b, "label": "Second", "enabled": False}, {"id": a, "key": ""}, {"key": "new"}])
    rows = book.accounts("groq")
    eq([(r.label, r.enabled, r.key) for r in rows], [("Second", False, "kB"), ("A", True, "kA"), ("", True, "new")])
    eq(book.model["groq_api_key"], "kA")
    assert c not in book.model["account_keys"]
    eq(book.rests.until("groq", c), 0.0)
    eq(len({r.id for r in rows} | {c}), 4)


@case
def T12_empty_list_really_removes_all():
    book = ledger({"groq_api_key": "old", "engine": "groq"})
    eq(book.save_accounts("groq", []), [])
    eq(book.model["groq_api_key"], "")
    eq(book.model["account_keys"], {})
    reopened = ledger(json.loads(json.dumps(book.model)))
    reopened.upgrade_routing(signed_in=[], defaults=START, known_chats=[])
    eq(reopened.accounts("groq"), [])
    eq(reopened.current_account("groq"), None)


@case
def T12_label_lengths():
    long = "x" * (LABEL_MAX + 40)
    book = ledger({"accounts": {"groq": [{"id": "g", "label": long, "note": 7}]}, "account_keys": {"g": "k"}})
    eq(book.accounts("groq")[0].label, long)
    book.save_accounts("groq", [{"id": "g", "label": long}, {"label": long, "key": "k2"}])
    eq([len(a.label) for a in book.accounts("groq")], [len(long), LABEL_MAX])
    eq(book.model["accounts"]["groq"][0]["note"], 7)
    email = "a" * 64 + "@vuong-shop.com"
    eq(book.save_accounts("groq", [{"label": email, "key": "k"}])[0].label, email)


@case
def T12_ids_cannot_cross_providers():
    book, (a, _, _) = groq3()
    stolen, = book.save_accounts("deepseek", [{"id": a, "label": "sneaky"}])
    assert stolen.id != a
    eq(stolen.key, "")
    book.save_accounts("deepseek", [])
    eq(book.accounts("groq")[0].key, "kA")
    eq([x.id for x in book.save_accounts(CLAUDE, [{"id": a}, {"id": a}, "junk"])], [a])
    book.save_accounts(CLAUDE, [])
    eq(book.accounts("groq")[0].key, "kA")


@case
def T12_new_key_ends_rest_and_junk_list_is_refused():
    book, (a, b, c) = groq3()
    book.rests.rest("groq", a, seconds=50)
    book.save_accounts("groq", [{"id": a}, {"id": b}])
    assert book.accounts("groq")[0].rest_until
    book.save_accounts("groq", [{"id": a, "key": "fresh"}, {"id": b}])
    eq(book.current_account("groq").key, "fresh")
    try:
        book.save_accounts("groq", None)
    except TypeError:
        eq(len(book.accounts("groq")), 2)
    else:
        raise AssertionError("None was accepted")


@case
def T13_T14_turns_follow_the_list():
    clock = Clock(1420)
    book, (a, b, c) = groq3(clock)
    book.rests.rest("groq", a, until=1500)
    eq(book.current_account("groq").id, b)
    clock.now = 1500
    eq(book.current_account("groq").id, a)
    clock.now = 1420
    book.save_accounts("groq", [{"id": a}, {"id": b, "enabled": False}, {"id": c}])
    eq(book.current_account("groq").id, c)
    book.rests.rest("groq", c, seconds=5)
    eq(book.current_account("groq").id, a)
    book.rests.clear("groq", a)
    eq(book.rests.until("groq", a), 0.0)
    book.save_accounts("groq", [{"id": a, "enabled": False}, {"label": "no key"}])
    eq(book.current_account("groq"), None)
    eq(book.current_account("deepseek"), None)


@case
def T14_useless_times_change_nothing():
    rests = RestBook(None, Clock())
    for bad in ({}, {"seconds": -1}, {"until": 999}, {"until": float("nan")}, {"until": float("inf")},
                {"until": 10 ** 400}, {"seconds": "soon"}, {"seconds": True}):
        assert not rests.rest("groq", "a", **bad), bad
    eq(rests.until("groq", "a"), 0.0)


@case
def T15_only_stated_rests_survive_a_restart():
    with tempfile.TemporaryDirectory() as folder:
        state, clock = Path(folder) / "state", Clock()
        rests = RestBook(state, clock)
        rests.rest("groq", "a", until=2000, stated=True)
        rests.rest("groq", "b", until=2000)
        rests.rest(CLAUDE, None, seconds=700, stated=True)
        assert rests.flush(10)
        path = state / "account_rest.json"
        eq(json.loads(path.read_text()), {"groq:a": 2000, f"{CLAUDE}:-": 1700})
        eq([p.name for p in state.iterdir()], ["account_rest.json"])
        if os.name == "posix":
            eq(stat.S_IMODE(path.stat().st_mode), 0o600)
        again = RestBook(state, clock)
        eq([again.until("groq", "a"), again.until("groq", "b"), again.until(CLAUDE)], [2000, 0, 1700])
        clock.now = 1800
        again.clear("groq", "a")
        again.flush(10)
        eq(json.loads(path.read_text()), {})


@case
def T15_estimate_never_shortens_a_stated_time():
    rests = RestBook(None, Clock())
    rests.rest("groq", "a", until=2000, stated=True)
    rests.rest("groq", "a", until=1100)
    eq(rests.until("groq", "a"), 2000)
    rests.rest("groq", "a", until=5000)
    rests.rest("groq", "a", until=1500, stated=True)
    eq(rests.until("groq", "a"), 1500)


@case
def T16_rest_by_key():
    book, (a, b, _) = groq3()
    book.save_accounts("deepseek", [{"key": "kB"}])
    eq(book.rest_key("kA", seconds=60), [("groq", a)])
    eq(book.rest_key("kB", "groq", seconds=60, stated=True), [("groq", b)])
    eq(book.current_account("deepseek").rest_until, 0.0)
    eq(book.rest_key("gone", seconds=60) + book.rest_key("", seconds=60), [])
    old = ledger({"groq_api_key": "old"})
    eq(old.rest_key("old", seconds=60), [("groq", old.accounts("groq")[0].id)])


# Background

@case
def T17_auto_follows_the_main_card():
    model = {**three(), "auto_background": {CLAUDE: {"light": "haiku", "mid": "sonnet", "seen": 3}, "groq": 5},
             "auxiliary": {"auto": True, "provider": "x", "model": "y", "reasoning": "low"}}
    book = ledger(model)
    eq(book.background(), {"provider": CLAUDE, "model": "haiku", "reasoning": "low", "auto": True})
    eq(book.background("mid")["model"], "sonnet")
    eq(book.background(signed_in=["chatgpt"])["provider"], "chatgpt")
    book.promote("chatgpt")
    eq(book.background(), {"provider": "chatgpt", "model": "gpt-big", "reasoning": "low", "auto": True})
    book.set_auto_models(CLAUDE, light="haiku-2")
    eq(model["auto_background"][CLAUDE], {"light": "haiku-2", "mid": "sonnet", "seen": 3})


@case
def T17_hand_picked():
    book = ledger({**three(), "auxiliary": {"auto": False, "model": "haiku"}})
    eq(book.background("mid"), {"provider": CLAUDE, "model": "haiku", "reasoning": "high", "auto": False})
    book.set_background(provider="groq", model="tiny")
    eq(book.background()["model"], "tiny")
    book.set_background(reasoning="off")
    eq(book.background(), {"provider": "groq", "model": "tiny", "reasoning": "off", "auto": False})
    book.set_background(auto=True)
    eq(book.background()["provider"], CLAUDE)
    book.set_background(auto=False)
    eq(book.background()["model"], "tiny")
    book.set_background(provider="deepseek")
    eq(book.background()["model"], "")


@case
def T18_unmarked_mode():
    def auto(aux):
        return ledger({**three(), "auxiliary": aux}).background()["auto"]
    eq([auto(None), auto({}), auto({"reasoning": "low"}), auto({"provider": CLAUDE, "model": "sonnet"})], [True] * 4)
    eq([auto({"provider": CLAUDE, "model": "haiku"}), auto({"provider": "groq", "model": "llama"})], [False] * 2)
    # The mode read before a drag is still the mode after it.
    for aux in ({"provider": CLAUDE, "model": "sonnet"}, {"provider": "groq", "model": "llama"}):
        book = ledger({**three(), "auxiliary": dict(aux)})
        before = book.background()["auto"]
        book.promote("groq")
        eq(book.background()["auto"], before)
    book = ledger({**three(), "auxiliary": {"provider": CLAUDE, "model": "haiku"}})
    book.set_background(reasoning="low")
    eq(book.background(), {"provider": CLAUDE, "model": "haiku", "reasoning": "low", "auto": False})


@case
def T19_plan_order_roles_and_duplicates():
    model = {**three(), "auxiliary": {"auto": False, "provider": CLAUDE, "model": "haiku"}}
    book = ledger(model)
    eq(tries(book.background_plan()), [(CLAUDE, "haiku", "background"), (CLAUDE, "opus", "primary"),
                                       ("chatgpt", "gpt-big", "fallback"), ("groq", "llama", "fallback")])
    eq([t["reasoning"] for t in book.background_plan()], ["high", "xhigh", "off", "low"])
    eq(tries(book.background_plan(plan_providers=[CLAUDE], signed_in=iter([CLAUDE, "deepseek"]))),
       [(CLAUDE, "haiku", "background"), ("deepseek", "", "fallback")])
    eq(tries(book.background_plan(agent_model={"provider": "groq", "model": "llama"}, signed_in=[CLAUDE, "groq"])),
       [("groq", "llama", "background"), (CLAUDE, "opus", "primary")])
    eq(tries(book.background_plan(agent_model={"provider": "", "model": ""}))[0][1], "haiku")


@case
def T19_blank_model_uses_starting_profile():
    model = {**three(), "profiles": {"groq": prof(""), "chatgpt": prof("")}, "main": {"provider": CLAUDE, "model": ""},
             "reasoning": "high", "auxiliary": {"auto": True}}
    plan = ledger(model).background_plan()
    eq(tries(plan), [(CLAUDE, "sonnet", "background"), ("chatgpt", "gpt", "fallback"), ("groq", "llama", "fallback")])
    eq(plan[2]["reasoning"], "low")


@case
def N1_blank_model_keeps_the_owners_level():
    model = {**three(), "profiles": {"groq": prof("", "ultra")}}
    eq(ledger(model).background_plan()[-1],
       {"provider": "groq", "model": "llama", "reasoning": "ultra", "role": "fallback"})


# Pins

@case
def T20_telegram_pin():
    book = ledger(three())
    book.pin_chat(-55, "groq", "tiny")
    eq(book.chat_model("-55"), {"provider": "groq", "model": "tiny", "reasoning": "low", "pinned": True})
    eq(book.chat_model(7)["model"], "opus")
    book.unpin_chat(-55)
    eq(book.chat_model(-55), {"provider": CLAUDE, "model": "opus", "reasoning": "xhigh", "pinned": False})


@case
def T21_agent_pins_are_independent():
    book = ledger(three())
    book.pin_agent_model("shop", "ke-toan", "groq", "tiny")
    book.pin_agent_reasoning("shop", "ke-toan", "off")
    eq(book.model["agent_chats"], {"shop|ke-toan": {"provider": "groq", "model": "tiny", "reasoning": "off"}})
    eq(book.agent_model("home", "ke-toan")["pinned"], False)
    book.pin_agent_model("shop", "ke-toan", "")
    eq(book.agent_model("shop", "ke-toan"), {"provider": CLAUDE, "model": "opus", "reasoning": "off",
                                             "pinned": False, "reasoning_pinned": True})
    book.pin_agent_model("shop", "ke-toan", "groq", "tiny")
    book.pin_agent_reasoning("shop", "ke-toan", "weird")
    eq(book.agent_model("shop", "ke-toan"), {"provider": "groq", "model": "tiny", "reasoning": "low",
                                             "pinned": True, "reasoning_pinned": False})
    eq(book.background_plan()[0]["provider"], CLAUDE)
    book.model["agent_chats"]["shop|x"] = {"reasoning": "weird"}
    eq(book.agent_model("shop", "x")["reasoning"], "xhigh")


# Upgrades

def old_install():
    return {"engine": "groq", "groq_api_key": "old", "telegram": {"provider": CLAUDE, "model": "opus"},
            "telegram_chats": {"1": {"provider": "chatgpt", "model": "gpt"}}, "extra": [1]}


def upgrade(model):
    return ledger(model).upgrade_routing(signed_in=[CLAUDE, "groq"], defaults=START, known_chats=[1, 2])


@case
def T22_upgrade_once():
    model = old_install()
    assert upgrade(model)
    book = ledger(model)
    eq(book.order(), ["groq", CLAUDE])
    eq(model["main"], {"provider": "groq", "model": ""})
    eq([(a.key, a.enabled) for a in book.accounts("groq")], [("old", True)])
    eq(model["accounts"]["groq"][0]["id"], ledger(old_install()).accounts("groq")[0].id)
    eq(model["groq_api_key"], "old")
    eq(model["auxiliary"], {"provider": "groq", "model": "llama", "reasoning": "low"})
    eq(book.background()["auto"], True)
    eq(model["telegram_chats"], {"1": {"provider": "chatgpt", "model": "gpt"}, "2": {"provider": CLAUDE, "model": "opus"}})
    eq(model["telegram"], {"provider": "", "model": ""})
    eq(model["extra"], [1])
    kept = copy.deepcopy(model)
    assert not upgrade(model)
    eq(model, kept)


@case
def T22_does_not_override_choices():
    model = {**three(), "auxiliary": {"provider": "groq", "model": "tiny", "reasoning": "low"}}
    upgrade(model)
    eq(model["auxiliary"], {"provider": "groq", "model": "tiny", "reasoning": "low"})
    eq(model["profiles"], {"chatgpt": prof("gpt-big", "off")})
    eq(model["main"], {"provider": CLAUDE, "model": "opus"})
    blank = {}
    upgrade(blank)
    eq(blank["main"], {"provider": CLAUDE, "model": "sonnet"})


@case
def T23_lift_leftover_off():
    model = {"main": {"provider": CLAUDE, "model": "opus"}, "reasoning": "off", "core_reasoning": "off",
             "profiles": {"groq": prof("a", "off"), "chatgpt": prof("b", "low"), "deepseek": prof("c", "")},
             "defaults": {CLAUDE: prof("sonnet", "off")}, "auxiliary": {"provider": "groq", "model": "a", "reasoning": ""},
             "agent_chats": {"b|a": {"reasoning": "off"}}, "telegram_chats": {"1": {"provider": "groq", "model": "", "reasoning": "off"}}}
    untouched = copy.deepcopy([model["agent_chats"], model["telegram_chats"]])
    assert ledger(model).upgrade_reasoning()
    eq([model["reasoning"], model["core_reasoning"], model["auxiliary"]["reasoning"]], ["high"] * 3)
    eq([p["reasoning"] for p in model["profiles"].values()], ["high", "low", "high"])
    eq(model["defaults"][CLAUDE]["reasoning"], "high")
    eq([model["agent_chats"], model["telegram_chats"]], untouched)
    book = ledger(model)
    book.set_profile(CLAUDE, reasoning="off")
    assert not book.upgrade_reasoning()
    eq(book.profile(CLAUDE)["reasoning"], "off")
    blank = {}
    ledger(blank).upgrade_reasoning()
    assert "core_reasoning" not in blank
    eq(ledger(blank).core_reasoning(), None)
    ledger(blank).set_core_reasoning("low")
    eq(ledger(blank).core_reasoning(), "low")


# Trouble

@case
def L1_damage_is_skipped_and_the_rest_survives():
    junk = [None, 5, "x", [], [None, {"a": 1}, [2]], {"groq": 5}, {"groq": [None, {"id": 3}]}, {"provider": 9}]
    fields = ["order", "profiles", "defaults", "accounts", "account_keys", "auxiliary", "auto_background",
              "telegram_chats", "telegram", "agent_chats", "main", "reasoning", "engine", "claude_model",
              "groq_api_key", "core_reasoning", "routing_version", "reasoning_default_version"]
    for name in fields:
        for bad in junk:
            model = {**three(), "groq_api_key": "old", name: copy.deepcopy(bad)}
            book = ledger(model)
            upgrade(model)
            book.upgrade_reasoning()
            book.background_plan("mid")
            book.current_account("groq")
            book.save_accounts("groq", [{"key": "k"}])
            book.promote("groq", "m")
            book.pin_chat(1, "groq")
            book.agent_model("a", "b")
            book.pin_agent_reasoning("a", "b", "low")
            book.set_background(reasoning="low")
            eq(book.order()[0], "groq")
            eq(model["future"], {"keep": 1})
    model = {"order": [None, "groq", 4, CLAUDE], "accounts": {"groq": [7, {"id": "g"}, {"id": "g"}, {}]},
             "account_keys": {"g": "k", "h": 5}}
    eq(ledger(model).order(), ["groq", CLAUDE])
    eq([a.key for a in ledger(model).accounts("groq")], ["k"])
    eq(ledger(None).order(), [CLAUDE])
    ledger(model).connect("chatgpt")
    eq(model["order"], ["groq", CLAUDE, "chatgpt"])


@case
def L2_bad_rest_file():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "account_rest.json"
        for text in (b"", b"{", b"[1]", b"\xff\xfe\x00", b"null"):
            path.write_bytes(text)
            eq(RestBook(folder, Clock()).until("groq", "a"), 0.0)
        path.write_text('{"groq:a": "x", "groq:b": 5000, "groq:c": true, "groq:d": 1e999}')
        rests = RestBook(folder, Clock())
        eq([rests.until("groq", x) for x in "abcd"], [0, 5000, 0, 0])
        blocked = Path(folder) / "file"
        blocked.write_text("not a folder")
        rests = RestBook(blocked, Clock())
        assert rests.rest("groq", "a", seconds=9, stated=True)
        assert rests.flush(10)
        eq(rests.until("groq", "a"), 1009.0)


@case
def L3_many_threads():
    with tempfile.TemporaryDirectory() as folder:
        rests, failures = RestBook(folder, Clock()), []

        def work(number):
            try:
                for step in range(60):
                    rests.rest("groq", f"{number}-{step}", seconds=100 + step, stated=True)
                    rests.until("groq", f"{number}-{step}")
                    if step % 2:
                        rests.clear("groq", f"{number}-{step}")
            except Exception as error:
                failures.append(error)
        threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert rests.flush(30)
        eq(failures, [])
        want = {f"groq:{n}-{s}": 1100.0 + s for n in range(8) for s in range(0, 60, 2)}
        eq(json.loads((Path(folder) / "account_rest.json").read_text()), want)


class PowerCut(Exception):
    pass


class Fragile(dict):
    """A settings object that loses power at the nth top-level write."""
    left = 0

    def __setitem__(self, name, value):
        if self.left == 0:
            raise PowerCut
        self.left -= 1
        super().__setitem__(name, value)


@case
def L4_upgrades_cut_short_finish_next_time():
    def both(model):
        upgrade(model)
        ledger(model).upgrade_reasoning()
    clean = old_install()
    both(clean)
    cuts = 0
    while True:
        model = Fragile(old_install())
        model.left = cuts
        try:
            both(model)
            break
        except PowerCut:
            cuts += 1
        saved = json.loads(json.dumps(model))
        both(saved)
        eq(saved, clean)
    assert cuts > 6, cuts
    model = old_install()
    model["accounts"] = {"groq": [{"id": ledger(model).accounts("groq")[0].id}]}  # list saved, key not yet
    both(model)
    eq([a.key for a in ledger(model).accounts("groq")], ["old"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    red = 0
    for test in CASES:
        try:
            test()
            print("ok  ", test.__name__)
        except Exception:
            red += 1
            print("FAIL", test.__name__)
            traceback.print_exc(file=sys.stdout)
    print(f"{len(CASES) - red}/{len(CASES)} green")
    sys.exit(1 if red else 0)
