"""Checks for call_route. Run: python test_call_route.py"""
import copy
import itertools
import time
import unittest
from unittest import mock

import _paths  # noqa: F401  (puts server/ on sys.path)
from call_route import CALL_ENGINES, READY, Machine, choose_route, settings_for_route

# Section 3 of the spec, row by row: call_engine, mode, live_provider, keys,
# machines | engine, live_provider, setting, reason. The other three outputs
# follow the same rule in every row (see expected()).
CONTRACT = """
api any any none T,K,H,L basic - api chosen_unavailable
api any any G T,K,H,L api gemini api chosen
api any gemini,openai,other O T,K,H,L api openai api chosen
api any gpt-live O T,K,H,L api gpt-live api chosen
api any gemini,other G+O T,K,H,L api gemini api chosen
api any gpt-live G+O T,K,H,L api gpt-live api chosen
api any openai G+O T,K,H,L api openai api chosen
auto any any any T chatgpt chatgpt auto auto
auto any any none K,H,L basic - auto auto_basic
auto any any G K,H,L api gemini auto auto_api
auto any gemini,openai,other O K,H,L api openai auto auto_api
auto any gpt-live O K,H,L api gpt-live auto auto_api
auto any gemini,other G+O K,H,L api gemini auto auto_api
auto any gpt-live G+O K,H,L api gpt-live auto auto_api
auto any openai G+O K,H,L api openai auto auto_api
basic any any any T,K,H,L basic - basic chosen
chatgpt any any any T,K chatgpt chatgpt chatgpt chosen
chatgpt any any none H,L basic - chatgpt chosen_unavailable
chatgpt any any G H,L api gemini chatgpt chosen_unavailable
chatgpt any gemini,openai,other O H,L api openai chatgpt chosen_unavailable
chatgpt any gpt-live O H,L api gpt-live chatgpt chosen_unavailable
chatgpt any gemini,other G+O H,L api gemini chatgpt chosen_unavailable
chatgpt any gpt-live G+O H,L api gpt-live chatgpt chosen_unavailable
chatgpt any openai G+O H,L api openai chatgpt chosen_unavailable
unset live chatgpt any T,K chatgpt chatgpt chatgpt chosen
unset notlive any any T chatgpt chatgpt auto auto
unset live odd any T chatgpt chatgpt auto auto
unset live chatgpt none H,L basic - chatgpt chosen_unavailable
unset live gemini,openai,gpt-live none T,K,H,L basic - api chosen_unavailable
unset notlive any none K,H,L basic - auto auto_basic
unset live odd none K,H,L basic - auto auto_basic
unset live chatgpt G H,L api gemini chatgpt chosen_unavailable
unset live gemini,openai,gpt-live G T,K,H,L api gemini api chosen
unset notlive any G K,H,L api gemini auto auto_api
unset live odd G K,H,L api gemini auto auto_api
unset live chatgpt O H,L api openai chatgpt chosen_unavailable
unset live gemini,openai O T,K,H,L api openai api chosen
unset notlive gemini,openai,other O K,H,L api openai auto auto_api
unset live gpt-live O T,K,H,L api gpt-live api chosen
unset notlive gpt-live O K,H,L api gpt-live auto auto_api
unset live odd O K,H,L api openai auto auto_api
unset live chatgpt G+O H,L api gemini chatgpt chosen_unavailable
unset live gemini G+O T,K,H,L api gemini api chosen
unset notlive gemini,other G+O K,H,L api gemini auto auto_api
unset live gpt-live G+O T,K,H,L api gpt-live api chosen
unset notlive gpt-live G+O K,H,L api gpt-live auto auto_api
unset live openai G+O T,K,H,L api openai api chosen
unset notlive openai G+O K,H,L api openai auto auto_api
unset live odd G+O K,H,L api gemini auto auto_api
"""
ROWS = [line.split() for line in CONTRACT.split("\n") if line]
MISSING = object()
UNSET = [MISSING, "", None, "phone", 7, ["api"]]
MODES = ["live", "standard", "fast", MISSING, "", None, "odd", {}]
ODD = [MISSING, "", None, "siri", ["gemini"]]
PROVIDERS = ["gemini", "openai", "gpt-live", "chatgpt", *ODD]
KEYS = {
    "none": {"gemini_api_key": "  ", "openai_api_key": ""},
    "G": {"gemini_api_key": "g"},
    "O": {"openai_api_key": "o", "gemini_api_key": None},
    "G+O": {"gemini_api_key": "g", "openai_api_key": "o"},
}
CODES = ("no_cli", "old_cli", "no_login", "locked")
# letter, live status, an account is usable, owner connected ChatGPT
MACHINES = [("T", READY, True, True), ("K", READY, True, False)]
MACHINES += [("H", READY, False, linked) for linked in (True, False)]
MACHINES += [("L", *rest) for rest in itertools.product(CODES, (True, False), (True, False))]


def machine(status=READY, account=True, main=False, extra=False, fast=False):
    """Fake answers; an exception instance is raised instead of returned."""
    def answer(value):
        return mock.Mock(side_effect=value) if isinstance(value, Exception) else lambda: value
    return Machine(*map(answer, (status, account, main, extra, fast)))


def stored(engine=MISSING, mode=MISSING, provider=MISSING, **model):
    voice = {"call_engine": engine, "mode": mode, "live_provider": provider, "voice_id": "v1"}
    return {"voice": {k: v for k, v in voice.items() if v is not MISSING}, "model": model}


def matches(row, engine, mode, provider, keys, letter):
    is_name = isinstance(provider, str) and provider in PROVIDERS[:4]
    names = {"any", provider if is_name else "odd"}
    if not is_name or provider == "chatgpt":
        names.add("other")
    return (
        row[0] == (engine if engine in CALL_ENGINES else "unset")
        and row[1] in ("any", "live" if mode == "live" else "notlive")
        and bool(names & set(row[2].split(",")))
        and row[3] in ("any", keys)
        and letter in row[4].split(",")
    )


def expected(row, mode, letter, status, fast):
    engine, provider, setting, reason = row[5:]
    basic = "fast" if fast and mode != "standard" else "standard"
    detail = {"T": "", "K": "no_login" if setting == "auto" else "", "H": "quota", "L": status}
    return {
        "engine": engine, "live_provider": provider.strip("-"),
        "voice_mode": basic if engine == "basic" else "live", "basic_mode": basic,
        "setting": setting, "reason": reason, "detail": detail[letter],
    }


class Contract(unittest.TestCase):
    def brief(self, settings, box):
        got = choose_route(settings, box)
        return tuple(got[k] for k in ("engine", "live_provider", "reason", "detail"))

    def test_H1_H2_H5_H6_H7_H8_every_row_of_section_3(self):
        hits, spent = [0] * len(ROWS), 0.0
        space = itertools.product([*CALL_ENGINES, *UNSET], MODES, PROVIDERS, KEYS, MACHINES, (True, False))
        for engine, mode, provider, keys, (letter, status, account, linked), fast in space:
            found = [i for i, r in enumerate(ROWS) if matches(r, engine, mode, provider, keys, letter)]
            case = (engine, mode, provider, keys, letter, status, fast)
            self.assertEqual(len(found), 1, case)
            hits[found[0]] += 1
            settings = stored(engine, mode, provider, **KEYS[keys])
            box = machine(status, account, main=linked, fast=fast)
            start = time.perf_counter()
            got = choose_route(settings, box)
            spent += time.perf_counter() - start
            self.assertEqual(got, expected(ROWS[found[0]], mode, letter, status, fast), case)
        self.assertTrue(all(hits), hits)
        # H9: "a few milliseconds" read at its strictest, on average.
        self.assertLess(spent / sum(hits), 0.003)

    def test_section_6_examples(self):
        login = {"openai_oauth": {"access_token": "t"}}
        g, o = KEYS["G"], KEYS["O"]
        cases = [
            (stored("auto", **login), machine(), ("chatgpt", "chatgpt", "auto", "")),
            (stored("auto", **g), machine("no_login"), ("api", "gemini", "auto_api", "no_login")),
            (stored("auto"), machine("no_cli", fast=True), ("basic", "", "auto_basic", "no_cli")),
            (stored("chatgpt", **o), machine("old_cli"), ("api", "openai", "chosen_unavailable", "old_cli")),
            (stored("auto", **login), machine(account="second"), ("chatgpt", "chatgpt", "auto", "")),
            (stored("auto", **login), machine(account=None), ("basic", "", "auto_basic", "quota")),
            (stored("api"), machine(main=True), ("basic", "", "chosen_unavailable", "")),
            (stored("api", provider="gpt-live", **g), machine(), ("api", "gemini", "chosen", "")),
            (stored("api"), machine(account=None), ("basic", "", "chosen_unavailable", "quota")),
            (stored("basic"), machine("no_cli"), ("basic", "", "chosen", "no_cli")),
            (stored("api", **g), machine(), ("api", "gemini", "chosen", "")),
        ]
        for number, (settings, box, want) in enumerate(cases):
            with self.subTest(number):
                self.assertEqual(self.brief(settings, box), want)
        self.assertEqual(choose_route(*cases[2][:2])["voice_mode"], "fast")

    def test_H1_legal_values(self):
        self.assertEqual(set(CALL_ENGINES), {"auto", "chatgpt", "api", "basic"})

    def test_H3_each_way_of_being_connected(self):
        links = [
            (stored(openai_oauth={"access_token": "t"}), machine()),
            (stored(openai_oauth={"refresh_token": "t"}), machine()),
            (stored(), machine(main=True)),
            (stored(), machine(extra=True)),
        ]
        for settings, box in links:
            self.assertEqual(self.brief(settings, box)[0], "chatgpt")
        for login in (None, {}, "t", {"access_token": None, "refresh_token": " "}):
            got = self.brief(stored(openai_oauth=login), machine())
            self.assertEqual(got, ("basic", "", "auto_basic", "no_login"))

    def test_H4_returns_by_itself_when_quota_is_back(self):
        answers = iter([None, "main"])
        box = Machine(lambda: READY, lambda: next(answers), lambda: True, lambda: False, lambda: False)
        self.assertEqual([choose_route(stored(), box)["detail"] for _ in range(2)], ["quota", ""])

    def test_H9_no_network_and_each_question_once(self):
        asked = [mock.Mock(return_value=v) for v in (READY, True, False, True, True)]
        with mock.patch("socket.socket") as net:
            choose_route(stored(), Machine(*asked))
        net.assert_not_called()
        self.assertTrue(all(q.call_count <= 1 for q in asked))

    def test_H10_broken_settings(self):
        whole = [None, {}, [], "x", 3, {"voice": None, "model": None}, {"voice": [], "model": "x"}]
        for settings in whole:
            with self.subTest(settings=settings):
                self.assertEqual(self.brief(settings, machine("no_cli")), ("basic", "", "auto_basic", "no_cli"))
        got = self.brief(stored("api", gemini_api_key=5, openai_api_key=["k"]), machine())
        self.assertEqual(got, ("basic", "", "chosen_unavailable", ""))

    def test_H10_broken_questions(self):
        bad = RuntimeError("boom")
        self.assertEqual(self.brief(stored("chatgpt"), machine(account=bad))[0], "chatgpt")
        self.assertEqual(self.brief(stored(), machine(extra=bad))[3], "no_login")
        self.assertEqual(self.brief(stored(), machine(main=bad))[3], "no_login")
        self.assertEqual(self.brief(stored(), machine(main=bad, extra=True))[0], "chatgpt")
        self.assertEqual(choose_route(stored(), machine(fast=bad))["basic_mode"], "standard")
        for status in (bad, "quota", "weird", "", None, True, ["no_cli"]):
            with self.subTest(status=status):
                got = self.brief(stored("chatgpt", **KEYS["G"]), machine(status))
                self.assertEqual(got, ("api", "gemini", "chosen_unavailable", "no_cli"))
        everything = choose_route(None, machine(bad, bad, bad, bad, bad))
        self.assertEqual((everything["voice_mode"], everything["detail"]), ("standard", "no_cli"))

    def test_section_4_settings_for_the_call_opener(self):
        real = stored("auto", "fast", "gemini", **KEYS["G+O"])
        real["other"] = {"kept": 1}
        before = copy.deepcopy(real)
        result = settings_for_route(real, choose_route(real, machine(main=True)))
        self.assertEqual(result["voice"].pop("live_provider"), "chatgpt")
        self.assertEqual(real, before)
        del before["voice"]["live_provider"]
        self.assertEqual(result, before)
        for broken in (None, {"voice": None}):
            made = settings_for_route(broken, {"live_provider": "gemini"})
            self.assertEqual(made, {"voice": {"live_provider": "gemini"}})


if __name__ == "__main__":
    unittest.main()
