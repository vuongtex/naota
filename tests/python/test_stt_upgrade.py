"""Tests for stt_upgrade, through its public surface only. Run: python test_stt_upgrade.py

No network: the vendor, the voice service, the clock and the pauses are fakes.
Each case carries the behaviour code of mo-ta.md in its name.
"""
import asyncio
import hashlib
import inspect
import io
import json
import os
import re
import sys
import tempfile
import threading
import traceback
from pathlib import Path

import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import stt_upgrade as su

T0 = 1_800_000_000
DAY, MONTH, RETRY = 86400, 30 * 86400, 6413
V3, V4, V5 = "whisper-large-v3", "whisper-large-v4", "whisper-large-v5"
REFS = [sample[0] for sample in su.BUILTIN_SAMPLES]
WORDS = [len(su.normalize(ref)) for ref in REFS]
EN1, EN2 = 11, 12  # the two all-English sentences
PAD = b"\0" * 4000


def exact(ref):
    return {"ok": True, "text": ref}


def refused(ref):
    return {"ok": False, "text": "", "ly_do": "loi"}


def garble(count, *at):
    """Hears sentences `at` (default: the first) with their first `count` words wrong."""
    def hear(ref):
        words = ref.split()
        wrong = ["zzz"] * min(count, len(words)) + words[count:]
        return exact(" ".join(wrong) if REFS.index(ref) in (at or (0,)) else ref)
    return hear


def lose(*terms):
    """Hears everything but the given key terms."""
    def hear(ref):
        for term in terms:
            ref = ref.replace(term, "zzz")
        return exact(ref)
    return hear


def refuse_first(count):
    return lambda ref: refused(ref) if ref in REFS[:count] else exact(ref)


class World:
    """Fake vendor, voice service and clock around one state folder."""

    def __init__(self, folder, lists=None, models=None):
        self.dir, self.now = Path(folder), T0
        self.dir.mkdir(parents=True, exist_ok=True)
        self.lists = lists or {}    # provider or (provider, key) -> ids | (status, body) | Exception
        self.models = models or {}  # model -> hear(reference)
        self.mute = set()           # sentences the voice service cannot make
        self.http, self.heard, self.spoken, self.pauses = [], [], [], []
        self.on_hear = None

    def make(self, **extra):
        extra.setdefault("transcribe", self.transcribe)
        return su.ModelUpgrader(self.dir, http_get=self.http_get, synthesize=self.synthesize,
                                clock=lambda: self.now, sleep=self.sleep, **extra)

    async def http_get(self, url, headers, params, timeout):
        self.http.append((url, headers, params, timeout))
        provider = next(name for name, base in su.LIST_URLS.items() if base == url)
        key = headers.get("x-goog-api-key") or headers.get("Authorization", "")[len("Bearer "):]
        reply = self.lists.get((provider, key), self.lists.get(provider, []))
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, tuple):
            return reply
        if provider == "gemini":
            body = {"models": [{"name": "models/" + m, "supportedGenerationMethods": ["generateContent"]}
                               for m in reply]}
        else:
            body = {"data": [{"id": m, "created": 1} for m in reply]}
        return 200, json.dumps(body)

    async def synthesize(self, text, voice, timeout):
        self.spoken.append((text, voice, timeout))
        if text in self.mute:
            raise OSError("voice service unreachable")
        return text.encode("utf-8") + PAD

    async def transcribe(self, provider, audio, file_name, api_key, model, language):
        self.heard.append((provider, audio, file_name, api_key, model, language))
        if self.on_hear:
            self.on_hear()
        return self.models.get(model, exact)(audio.split(b"\0")[0].decode("utf-8"))

    async def sleep(self, seconds):
        self.pauses.append(seconds)

    def stored(self):
        return json.loads((self.dir / su.STATE_FILE).read_text(encoding="utf-8"))

    def store(self, data):
        text = data if isinstance(data, str) else json.dumps(data)
        (self.dir / su.STATE_FILE).write_text(text, encoding="utf-8")


async def use(up, provider="groq", key="key-one"):
    model = up.current_model(provider, key)
    await up.wait_idle()
    return model


async def gate(folder, current=exact, candidate=exact):
    """One full check on Groq where v4 shows up next to v3."""
    world = World(folder, {"groq": [V3, V4]}, {V3: current, V4: candidate})
    up = world.make()
    await use(up)
    return world, up


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def ids(*names, **extra):
    return [dict({"id": name, "name": "models/" + name}, **extra) for name in names]


# ------------------------------------------------------------ picking models

@case
def test_H01_starting_models_readable_at_import(_):
    assert su.DEFAULT_MODELS == {"groq": "whisper-large-v3", "openai": "gpt-4o-transcribe",
                                 "gemini": "gemini-2.5-flash"}


@case
def test_H02_groq_full_then_newer_multilingual(_):
    listed = ids(V3, "whisper-large-v3-turbo", V4, "whisper-large-v4-en", "llama-9-70b")
    assert su.pick_candidate("groq", listed) == V4  # example 1


@case
def test_H02_openai_dedicated_full_new_undated(_):
    listed = ids("gpt-6-transcribe-2027-01-05", "gpt-6-mini-transcribe", "gpt-6-transcribe",
                 "gpt-6-transcribe-diarize", "gpt-4o-transcribe", "whisper-1", "gpt-7")
    assert su.pick_candidate("openai", listed) == "gpt-6-transcribe"  # example 2
    assert su.pick_candidate("openai", ids("whisper-1", "gpt-4o-mini-transcribe")) == "gpt-4o-mini-transcribe"
    assert su.pick_candidate("openai", ids("gpt-7-mini-transcribe", "gpt-6-transcribe")) == "gpt-6-transcribe"


@case
def test_H02_gemini_stable_full_flash_that_writes_text(_):
    listed = ids("gemini-4.0-flash-preview", "gemini-3.0-flash", "gemini-2.5-flash", "gemini-9.0-pro")
    assert su.pick_candidate("gemini", listed) == "gemini-3.0-flash"  # example 3
    embed_only = ids("gemini-9.0-flash", supportedGenerationMethods=["embedContent"])
    assert su.pick_candidate("gemini", embed_only + ids("gemini-2.5-flash")) == "gemini-2.5-flash"


@case
def test_H03_never_picks_english_translation_trial_or_other_shapes(_):
    banned = {
        "groq": ["whisper-large-v9-en", "whisper-large-v9-translate", "whisper-large-v9-preview",
                 "whisper-large-v9-beta", "whisper-large-v9-diarize", "whisper-realtime-v9",
                 "whisper-large-v9-tts"],
        "openai": ["gpt-9-transcribe-diarize", "gpt-9-realtime-transcribe", "gpt-9-transcribe-preview",
                   "gpt-9-transcribe-en", "gpt-9-mini-tts", "gpt-image-9", "gpt-9-translate"],
        "gemini": ["gemini-9.0-flash-preview", "gemini-9.0-flash-exp", "gemini-9.0-flash-preview-tts",
                   "gemini-9.0-flash-image", "gemini-9.0-flash-experimental"],
    }
    for provider, names in banned.items():
        for name in names:
            assert su.pick_candidate(provider, ids(name)) is None, name
            start = su.DEFAULT_MODELS[provider]
            assert su.pick_candidate(provider, ids(name, start)) == start, name


@case
def test_H04_generation_is_not_a_date_or_revision(_):
    dated = "gpt-4o-transcribe-2025-08-01"
    assert su.pick_candidate("openai", ids(dated, "gpt-5-transcribe")) == "gpt-5-transcribe"
    assert su.pick_candidate("openai", ids(dated, "gpt-4o-transcribe")) == "gpt-4o-transcribe"
    assert su.pick_candidate("openai", ids("gpt-4o-transcribe-20250801", "gpt-5-transcribe")) == "gpt-5-transcribe"
    assert su.pick_candidate("gemini", ids("gemini-2.0-flash-001", "gemini-2.5-flash")) == "gemini-2.5-flash"
    assert su.pick_candidate("gemini", ids("gemini-2.9-flash", "gemini-2.10-flash")) == "gemini-2.10-flash"


@case
async def test_H05_empty_or_useless_list_keeps_the_model(folder):
    assert su.pick_candidate("groq", []) is None
    assert su.pick_candidate("groq", ids("llama-9", "whisper-large-v9-en")) is None
    world = World(folder, {"groq": ["llama-9", "whisper-large-v9-en"]})
    world.store({"groq": {"accepted": V4}})
    up = world.make()
    await use(up)
    assert await use(up) == V4 and not world.heard and len(world.http) == 1


@case
def test_H22_light_builds_rank_last_but_are_allowed(_):
    assert su.pick_candidate("groq", ids("whisper-large-v7-turbo", "whisper-large-v6")) == "whisper-large-v6"
    assert su.pick_candidate("groq", ids("whisper-large-v3-turbo")) == "whisper-large-v3-turbo"
    assert su.pick_candidate("openai", ids("whisper-1", "gpt-9")) == "whisper-1"


@case
def test_H23_more_kinds_never_picked(_):
    assert su.pick_candidate("groq", ids("distil-whisper-large-v9", V3)) == V3
    assert su.pick_candidate("groq", ids(V4, active=False) + ids(V3, active=True)) == V3
    assert su.pick_candidate("groq", [{"id": V4}, {"id": V3, "active": True}]) == V4  # no flag: running
    for tail in ("lite", "8b", "live-001", "tts", "image", "native-audio-dialog", "thinking"):
        assert su.pick_candidate("gemini", ids("gemini-9.0-flash-" + tail)) is None, tail
    assert su.pick_candidate("gemini", ids("gemini-flash-latest")) is None
    assert su.pick_candidate("gemini", [{"name": "models/gemini-3.0-flash"}]) == "gemini-3.0-flash"


@case
def test_H24_plain_name_then_later_created(_):
    assert su.pick_candidate("gemini", ids("gemini-5.1-flash-002", "gemini-5.1-flash")) == "gemini-5.1-flash"
    older = {"id": "whisper-large-v5", "created": 10}
    newer = {"id": "whisper-big-v5", "created": 11}
    assert su.pick_candidate("groq", [older, newer]) == "whisper-big-v5"
    assert su.pick_candidate("groq", [newer, older]) == "whisper-big-v5"


# ------------------------------------------------------ when the list is read

@case
async def test_H06_list_read_once_a_day_and_only_when_used(folder):
    world = World(folder, {"groq": [V3]})
    up = world.make()
    assert up.models_in_use()["groq"] == V3 and not world.http  # nobody is using the ear
    await use(up)
    world.now = T0 + DAY - 1
    await use(up)
    assert len(world.http) == 1
    world.now = T0 + DAY
    await use(up)
    assert len(world.http) == 2 and {call[0] for call in world.http} == {su.LIST_URLS["groq"]}


@case
async def test_H07_answer_never_waits_for_the_list(folder):
    world = World(folder, {"groq": [V3, V4]})
    up = world.make()
    assert not inspect.iscoroutinefunction(up.current_model)
    assert up.current_model("groq", "key-one") == V3 and not world.http  # fallback first, list later
    await up.wait_idle()
    assert up.current_model("groq", "key-one") == V4  # example 1: the next utterance uses it


@case
async def test_H08_H25_unreadable_list_keeps_model_and_retries_within_the_day(folder):
    for reply in ((500, "{}"), (200, "<html>busy</html>"), (200, "[1]"), asyncio.TimeoutError()):
        world = World(folder, {"groq": reply})
        up = world.make()
        assert await use(up) == V3 and await use(up) == V3 and not world.heard
        assert world.http[0][3] == su.NETWORK_TIMEOUT_S == 17
        world.now = T0 + RETRY - 1
        await use(up)
        assert len(world.http) == 1, reply
        world.now = T0 + RETRY
        await use(up)
        assert len(world.http) == 2 and su.RETRY_AFTER_S == RETRY < DAY, reply


@case
async def test_H09_keys_keep_their_own_list_and_schedule_and_stay_secret(folder):
    world = World(folder, {("groq", "key-AAA"): [V3, V4], ("groq", "key-BBB"): [V3]})
    up = world.make()
    await use(up, key="key-AAA")
    assert up.models_in_use()["groq"] == V4 and len(world.heard) == 26
    await use(up, key="key-BBB")
    assert [call[1]["Authorization"] for call in world.http] == ["Bearer key-AAA", "Bearer key-BBB"]
    assert up.models_in_use()["groq"] == V3  # key B cannot see v4; the fallback needs no benchmark
    world.lists["groq", "key-BBB"] = [V3, V4]
    world.now = T0 + DAY
    await use(up, key="key-BBB")
    assert up.models_in_use()["groq"] == V4 and len(world.heard) == 26  # a past winner is not paid twice
    on_disk = b"".join(p.read_bytes() for p in Path(folder).rglob("*") if p.is_file())
    assert b"key-AAA" not in on_disk and b"key-BBB" not in on_disk
    assert "key-AAA" not in repr(vars(up)) and "key-BBB" not in repr(vars(up))


@case
async def test_H26_no_key_or_unknown_vendor(folder):
    world = World(folder, {"groq": [V3, V4]})
    world.store({"groq": {"accepted": V4}})
    up = world.make()
    assert await use(up, key="") == V3 and not world.http
    seen = []

    async def listen_with(model):
        seen.append(model)
        return {"ok": True, "text": "hi"}

    result = await up.listen("azure", "key-one", "", listen_with)
    assert result == {"ok": True, "text": "hi"} and seen == [""] and not world.http
    assert up.current_model("azure", "key-one") == ""


@case
async def test_H27_accepted_model_belongs_to_the_vendor(folder):
    world, up = await gate(folder, candidate=garble(3))  # v4 loses with key one
    assert up.current_model("groq", "key-two") == V3
    await up.wait_idle()
    assert len(world.http) == 2 and len(world.heard) == 26  # listed again, not benchmarked again
    world2, up2 = await gate(Path(folder) / "second")
    assert up2.current_model("groq", "key-two") == V4  # at once, before key two has seen any list
    await up2.wait_idle()
    assert len(world2.heard) == 26


@case
async def test_H28_env_switch_stops_discovery_but_keeps_accepted_and_retry(folder):
    world = World(folder, {"groq": [V3, V5]})
    world.store({"groq": {"accepted": V4}})
    up = world.make()
    try:
        os.environ[su.DISABLE_ENV] = "1"
        assert su.DISABLE_ENV == "NAOTA_NO_STT_MODEL_DISCOVERY"
        assert await use(up) == V4 and not world.http and not world.heard
        calls = []

        async def listen_with(model):
            calls.append(model)
            return exact("ok") if model == V3 else refused("")

        assert (await up.listen("groq", "key-one", "", listen_with))["ok"] and calls == [V4, V3]
        assert not world.http
        os.environ[su.DISABLE_ENV] = "true"  # only the exact value 1 switches it off
        await use(up)
        assert len(world.http) == 1
    finally:
        os.environ.pop(su.DISABLE_ENV, None)


@case
def test_H29_sync_caller_gets_a_model_and_starts_nothing(folder):
    world = World(folder, {"groq": [V3, V4]})
    up = world.make()
    assert up.current_model("groq", "key-one") == V3 and not world.http
    asyncio.run(use(up))
    assert len(world.http) == 1 and up.current_model("groq", "key-one") == V4


def finishes(coro_fn, seconds=10):
    """Run on a thread of its own: a loop that spins cannot time itself out."""
    done = []
    thread = threading.Thread(target=lambda: done.append(asyncio.run(coro_fn())), daemon=True)
    thread.start()
    thread.join(seconds)
    return bool(done)


@case
def test_wait_idle_returns_when_the_check_ended_in_the_same_tick(folder):
    world = World(folder, {"groq": [V3]})
    up = world.make()

    async def scenario():
        last_clock_read = asyncio.Event()

        def clock():
            if world.http:  # the list is read, so this is the last read of the check
                last_clock_read.set()
            return world.now

        up._clock = clock

        async def waiter():
            await last_clock_read.wait()
            assert all(task.done() for task in up._tasks) and up._tasks  # ended, not cleaned up yet
            await up.wait_idle()

        waiting = asyncio.create_task(waiter())
        await asyncio.sleep(0)
        up.current_model("groq", "key-one")
        await waiting
        await up.wait_idle()  # nothing left: returns at once

    assert finishes(scenario)


@case
def test_wait_idle_lets_other_tasks_run_and_waits_to_the_end(folder):
    world = World(folder, {"groq": [V3, V4]})
    real_get = world.http_get

    async def scenario():
        release = asyncio.Event()

        async def slow_get(*args):
            await release.wait()
            return await real_get(*args)

        world.http_get = slow_get
        up = world.make()
        up.current_model("groq", "key-one")
        waiting = asyncio.create_task(up.wait_idle())
        for _ in range(5):
            await asyncio.sleep(0)
        assert not waiting.done()
        release.set()  # only reachable when the wait yields
        await waiting
        assert up.models_in_use()["groq"] == V4

    assert finishes(scenario)


# --------------------------------------------------------------- benchmarking

@case
async def test_H10_tie_or_better_switches(folder):
    world, up = await gate(folder)
    assert up.models_in_use()["groq"] == V4 and world.stored()["groq"]["accepted"] == V4
    world, up = await gate(Path(folder) / "better", current=garble(3))  # example 1
    assert up.models_in_use()["groq"] == V4


@case
async def test_H11_thirteen_sentences_voiced_once_and_cached_in_state_dir(folder):
    assert len(su.BUILTIN_SAMPLES) == 13 and len(set(REFS)) == 13
    assert all(terms and all(term in ref for term in terms) for ref, terms, _ in su.BUILTIN_SAMPLES)
    mixed = [ref for ref in REFS if re.search(r"[àáảãạăâđêôơưếệộờứ]", ref) and re.search(
        r"\b(inbox|task|Ads|Meet|email|Sheets|livestream|hashtag|insight)\b", ref)]
    assert len(mixed) == 9  # most sentences are Vietnamese with English work words
    legacy = Path(folder) / su.AUDIO_DIR / "a1.mp3"
    legacy.parent.mkdir()
    legacy.write_bytes(b"old set" + PAD)
    world, up = await gate(folder)
    files = sorted(p.name for p in legacy.parent.iterdir())
    assert len(world.spoken) == 13 and len(files) == 14 and "a1.mp3" in files
    assert legacy.read_bytes() == b"old set" + PAD and all(b"old set" not in call[1] for call in world.heard)
    assert [voice for _, voice, _ in world.spoken] == ["vi-VN-HoaiMyNeural"] * 11 + list(su.NATIVE_VOICES)
    names = {su.audio_file_name(ref, voice) for ref, _, voice in su.BUILTIN_SAMPLES}
    assert all(re.fullmatch(r"[0-9a-f]{64}\.mp3", name) for name in names)
    assert names | {"a1.mp3"} == set(files) and not any(re.fullmatch(r"[a-z]\d+\.mp3", n) for n in names)
    assert su.audio_file_name("a", "v1") != su.audio_file_name("a", "v2") != su.audio_file_name("b", "v2")
    world.lists["groq"] = [V3, V4, V5]
    world.now = T0 + DAY
    await use(up)
    assert len(world.spoken) == 13 and len(world.heard) == 52  # audio made once, then reused


@case
def test_H12_scoring_ignores_case_punctuation_and_number_spelling(_):
    assert su.score_sample("Gọi anh Tuấn, lúc chín giờ!", ("Tuấn", "chín giờ"), "gọi anh tuấn lúc 9 giờ") == (0, 6, 2)
    assert su.score_sample("thêm 25 đơn", ("25",), "Thêm hai mươi lăm đơn.") == (0, 3, 1)
    assert su.score_sample("giá 1.500.000 đồng", (), "giá một triệu năm trăm nghìn đồng") == (0, 3, 0)
    assert su.normalize("một nghìn không trăm linh năm") == ["1005"] == su.normalize("một ngàn lẻ năm")
    assert su.score_sample("one hundred and five items", (), "105 items") == (0, 2, 0)
    assert su.score_sample("mười lăm phút nữa gọi anh Tuấn", ("Tuấn",), "15 phút nữa gọi anh Tuân") == (1, 6, 0)
    assert su.score_sample("a b c d", (), "a x c") == (2, 4, 0)
    assert su.score_sample("a b", (), "") == (2, 2, 0)


@case
async def test_H36_eleven_sentences_keep_their_audio_and_english_is_voiced_anew(folder):
    names = [su.audio_file_name(ref, "vi-VN-HoaiMyNeural") for ref in REFS]
    # Digest of the 13 names of the previous set: no wording has changed.
    assert hashlib.sha256("".join(names).encode()).hexdigest()[:16] == "1f9de3c0197f278d"
    (Path(folder) / su.AUDIO_DIR).mkdir()
    for name, ref in zip(names, REFS):  # a customer folder where one voice read all 13
        (Path(folder) / su.AUDIO_DIR / name).write_bytes(ref.encode("utf-8") + PAD)
    world, up = await gate(folder)
    assert [text for text, _, _ in world.spoken] == [REFS[EN1], REFS[EN2]]
    assert all(re.fullmatch(r"en-[A-Z]{2}-[A-Za-z]+Neural", voice) for _, voice, _ in world.spoken)
    assert not {call[2] for call in world.heard} & set(names[11:])


def full_score(errors=0, kept=su.BUILTIN_TERMS, failed=0, english=()):
    return {"samples": 13, "words": su.BUILTIN_WORDS, "errors": errors, "terms": su.BUILTIN_TERMS,
            "terms_kept": kept, "failed": failed, "english": english}


@case
async def test_H13_slack_two_words_and_two_terms_on_the_set(folder):
    assert (su.SLACK_WORDS, su.SLACK_TERMS) == (2, 2)
    assert su.decide(full_score(10), full_score(12)) and not su.decide(full_score(10), full_score(13))
    assert su.decide(full_score(kept=20), full_score(kept=18))
    assert not su.decide(full_score(kept=20), full_score(kept=17))
    for name, hear, expected in (("w2", garble(2), V4), ("w3", garble(3), V3),
                                 ("t2", lose("Kanban", "Shopee"), V4),
                                 ("t3", lose("Kanban", "Shopee", "Linda"), V3)):
        world, up = await gate(Path(folder) / name, candidate=hear)
        assert up.models_in_use()["groq"] == expected, name


@case
async def test_H14_too_many_refused_sentences(folder):
    assert su.MAX_FAILED == 2
    two, three = WORDS[0] + WORDS[1], WORDS[0] + WORDS[1] + WORDS[2]
    assert su.decide(full_score(two, failed=2), full_score(two, failed=2))
    assert not su.decide(full_score(three, failed=3), full_score(three, failed=3))
    assert su.decide(full_score(three, failed=3), full_score(two, failed=2))
    world, up = await gate(folder, current=refused)  # the current model is the broken one
    assert up.models_in_use()["groq"] == V4
    world, up = await gate(Path(folder) / "both", current=refuse_first(3), candidate=refuse_first(3))
    assert up.models_in_use()["groq"] == V3 and V4 in world.stored()["groq"]["rejected"]


@case
async def test_H37_missing_one_native_english_sentence_keeps_the_model(folder):
    weak = garble(99, 0, 1, 2, 3)  # worse Vietnamese: the totals alone would switch

    def on_second(reply):
        return lambda ref: reply if ref == REFS[EN2] else exact(ref)

    for name, current, candidate, expected in (
            ("one", exact, garble(99, EN1), V3), ("two", exact, garble(99, EN2), V3),
            ("both", exact, garble(99, EN1, EN2), V3),
            ("shared", garble(99, EN1), garble(99, EN1), V4),
            ("7 of 13", weak, garble(7, EN1), V3), ("6 of 13", weak, garble(6, EN1), V4),
            ("8 of 14", weak, garble(8, EN2), V3), ("7 of 14", weak, garble(7, EN2), V4),
            ("silence", weak, on_second(SILENCE), V3), ("empty", weak, on_second(exact("")), V3),
            ("refused", weak, on_second(VENDOR_ERROR), V4),  # H14 and H31 only
            ("vietnamese", weak, garble(99, 4), V4)):
        world, up = await gate(Path(folder) / name, current=current, candidate=candidate)
        assert up.models_in_use()["groq"] == expected, name
        assert (V4 in world.stored()["groq"]["rejected"]) == (expected == V3), name
    deaf = full_score(english=((13, 13),))
    for errors, switch in ((2, False), (3, True), (None, True)):  # up to two wrong words is noise
        assert su.decide(full_score(20, english=((errors, 13),)), deaf) is switch
    assert su.decide(full_score(60, failed=3, english=((0, 13),)), deaf)  # H14: current one is broken


@case
async def test_H15_H35_owner_recordings_join_the_set_and_are_never_touched(folder):
    real = Path(folder).joinpath(*su.REAL_DIR)
    real.mkdir(parents=True)
    (real / "me 1.m4a").write_bytes("chốt đơn cho chị Lan".encode("utf-8") + PAD)
    (real / "note.wav").write_bytes("gọi lại sau".encode("utf-8") + PAD)
    (real / su.REFS_FILE).write_text(
        "# my own voice\n"
        "me 1.m4a\tchốt đơn cho chị Lan\tchị Lan|chốt đơn\n"
        "note.wav\tgọi lại sau\n"
        "only-one-column\n"
        "gone.wav\tfile is not there\n"
        "../stt_models.json\tescapes the folder\n"
        "\n", encoding="utf-8")
    assert su.REAL_DIR == ("stt_bench", "real") and su.REFS_FILE == "refs.tsv"
    before = {p.name: p.read_bytes() for p in real.iterdir()}
    world, up = await gate(folder)
    assert {p.name: p.read_bytes() for p in real.iterdir()} == before
    assert len(world.heard) == 2 * (13 + 2)
    own = [call for call in world.heard if call[2] == "me 1.m4a"]
    assert len(own) == 2 and own[0][1] == before["me 1.m4a"]
    score = world.stored()["groq"]["last"]["candidate_score"]
    assert score["terms"] == su.BUILTIN_TERMS + 2 and score["words"] == su.BUILTIN_WORDS + 5 + 3


@case
async def test_H16_too_few_samples_means_no_verdict(folder):
    keep_enough, keep_short = {0, 1, 2, 3, 4, 5}, {0, 1, 2, 3, 4, 8}
    assert su.BUILTIN_WORDS == 205 and sum(WORDS[i] for i in keep_enough) == 103  # just over half
    assert sum(WORDS[i] for i in keep_short) == 102
    world = World(Path(folder) / "short", {"groq": [V3, V4]})
    world.mute = {ref for i, ref in enumerate(REFS) if i not in keep_short}
    up = world.make()
    assert await use(up) == V3 and await use(up) == V3  # example 5: utterances go on
    assert not world.heard and not world.stored()["groq"]["rejected"]
    assert "accepted" not in world.stored()["groq"]
    world.now = T0 + RETRY - 1
    await use(up)
    assert len(world.http) == 1
    world.now = T0 + RETRY
    world.mute = set()
    await use(up)
    assert len(world.http) == 2 and up.models_in_use()["groq"] == V4  # retried and concluded
    world = World(Path(folder) / "enough", {"groq": [V3, V4]})
    world.mute = {ref for i, ref in enumerate(REFS) if i not in keep_enough}
    await use(world.make())
    assert len(world.heard) == 12 and world.stored()["groq"]["accepted"] == V4


@case
async def test_H16_dropped_current_model_switches_without_measuring(folder):
    for listed, expected in (([V3, V5], V5), ([V3, V4, V5], V4)):
        world = World(Path(folder) / expected, {"groq": listed})
        world.store({"groq": {"accepted": V4}})
        world.mute = set(REFS)
        up = world.make()
        await use(up)
        assert up.models_in_use()["groq"] == expected and not world.heard


@case
async def test_H17_loser_waits_a_month_across_restarts(folder):
    world, up = await gate(folder, candidate=garble(10))  # example 4
    assert world.stored()["groq"]["rejected"] == {V4: T0 + MONTH} and su.REJECT_FOR_S == MONTH
    for moment, calls in ((T0 + MONTH - 1, 26), (T0 + MONTH, 52)):
        world.now = moment
        await use(world.make())  # a fresh instance is a restart
        assert len(world.heard) == calls, moment


@case
async def test_H18_benchmark_runs_behind_and_only_once(folder):
    world = World(folder, {"groq": [V3, V4]})
    up = world.make()
    world.on_hear = lambda: up.current_model("groq", "key-one")  # utterances during the benchmark
    assert up.current_model("groq", "key-one") == V3 and up.current_model("groq", "key-one") == V3
    assert not world.heard  # nothing ran inside the calls
    await up.wait_idle()
    assert len(world.http) == 1 and len(world.heard) == 26 and len(world.spoken) == 13


@case
async def test_H31_refused_sentence_counts_all_wrong_and_both_models_hear_the_same(folder):
    def unclear(ref):
        return {"ok": False, "text": "", "ly_do": "khong_nghe_ro"} if ref == REFS[1] else exact(ref)

    world, up = await gate(folder, current=unclear, candidate=refuse_first(1))
    last = world.stored()["groq"]["last"]
    assert (last["candidate_score"]["errors"], last["candidate_score"]["failed"]) == (WORDS[0], 1)
    assert (last["current_score"]["errors"], last["current_score"]["failed"]) == (WORDS[1], 0)
    assert {call[5] for call in world.heard} == {"vi"} == {su.HINT_LANGUAGE}
    for old, new in zip(world.heard[0::2], world.heard[1::2]):
        assert (old[4], new[4]) == (V3, V4) and old[:4] == new[:4] and old[3] == "key-one"


@case
def test_H32_key_term_survives_different_spacing(_):
    assert su.score_sample("Gửi qua Zalo OA", ("Zalo OA",), "gửi qua ZaloOA")[2] == 1
    assert su.score_sample("Mở TikTokShop", ("TikTokShop",), "mở tik tok shop")[2] == 1
    assert su.score_sample("Gửi qua Zalo OA", ("Zalo OA",), "gửi qua da lô")[2] == 0


@case
async def test_H33_crashing_benchmark_concludes_nothing(folder):
    def crash(ref):
        raise RuntimeError("boom")

    world, up = await gate(folder, candidate=crash)
    assert up.models_in_use()["groq"] == V3 and not (world.dir / su.STATE_FILE).exists()
    assert "[stt gate]" in sys.stderr.getvalue()
    world.models[V4] = exact
    world.now = T0 + RETRY - 1
    assert await use(up) == V3 and len(world.http) == 1
    world.now = T0 + RETRY
    await use(up)
    assert up.models_in_use()["groq"] == V4


@case
async def test_H34_empty_or_cut_audio_is_remade_and_a_missing_voice_is_one_gap(folder):
    assert su.MIN_AUDIO_BYTES == 3256
    cache = Path(folder) / su.AUDIO_DIR
    cache.mkdir()
    paths = [cache / su.audio_file_name(ref, su.VOICE) for ref in REFS]
    paths[0].write_bytes(b"")
    paths[1].write_bytes(REFS[1].encode("utf-8").ljust(3255, b"\0"))
    paths[2].write_bytes(REFS[2].encode("utf-8").ljust(3256, b"\0"))
    world = World(folder, {"groq": [V3, V4]})
    world.mute = {REFS[3]}
    await use(world.make())
    made = [text for text, _, _ in world.spoken]
    assert REFS[0] in made and REFS[1] in made and REFS[2] not in made and len(made) == 12
    assert world.spoken[0][2] == su.NETWORK_TIMEOUT_S and world.spoken[0][1] == su.VOICE
    assert paths[0].stat().st_size > 3256 and paths[2].stat().st_size == 3256 and not paths[3].exists()
    assert len(world.heard) == 24 and world.stored()["groq"]["accepted"] == V4

    async def no_library(text, voice, timeout):
        raise ImportError("edge_tts")

    lonely = World(Path(folder) / "nolib", {"groq": [V3, V4]})
    up = su.ModelUpgrader(lonely.dir, lonely.transcribe, http_get=lonely.http_get, synthesize=no_library,
                          clock=lambda: lonely.now, sleep=lonely.sleep)
    assert await use(up) == V3 and await use(up) == V3 and not lonely.heard


# ------------------------------------------------------- a model breaks in use

def listener(calls, **replies):
    async def listen_with(model):
        calls.append(model)
        return replies.get(model.replace("-", "_"), {"ok": True, "text": "xin chào"})
    return listen_with


VENDOR_ERROR = {"ok": False, "text": "", "ly_do": "loi", "detail": "model_not_found"}
SILENCE = {"ok": False, "text": "", "ly_do": "khong_nghe_ro"}


@case
async def test_H19_refused_model_is_reheard_by_the_fallback_and_rests_a_day(folder):
    world = World(folder, {"groq": [V3, V4]})
    world.store({"groq": {"accepted": V4}})
    up = world.make()
    calls = []
    hear = listener(calls, whisper_large_v4=VENDOR_ERROR)
    result = await up.listen("groq", "key-one", "", hear)  # example 6
    assert result == {"ok": True, "text": "xin chào"} and calls == [V4, V3]
    world.now = T0 + DAY - 1
    await up.listen("groq", "key-one", "", hear)
    assert calls == [V4, V3, V3] and up.models_in_use()["groq"] == V3  # H30: no wasted call
    world.now = T0 + DAY
    await up.listen("groq", "key-one", "", hear)
    assert calls == [V4, V3, V3, V4, V3] and su.BENCH_FOR_S == DAY
    assert world.stored()["groq"]["accepted"] == V4  # benching is memory only


@case
async def test_H19_H38_vendor_wide_failure_benches_nothing_and_returns_the_first_result(folder):
    world = World(folder, {"groq": [V3, V4]})
    world.store({"groq": {"accepted": V4}})
    up = world.make()
    calls = []
    down = dict(VENDOR_ERROR, detail="rate_limited")
    hear = listener(calls, whisper_large_v4=VENDOR_ERROR, whisper_large_v3=down)
    assert await up.listen("groq", "key-one", "", hear) is VENDOR_ERROR
    await up.listen("groq", "key-one", "", hear)
    assert calls == [V4, V3, V4, V3]  # nothing was benched


@case
async def test_H30_when_the_second_listen_happens(folder):
    world = World(folder, {"groq": [V3, V4]})
    world.store({"groq": {"accepted": V4}})
    up, calls = world.make(), []
    assert await up.listen("groq", "key-one", "", listener(calls, whisper_large_v4=SILENCE)) is SILENCE
    assert calls == [V4]  # no human voice: the model is fine
    hear = listener(calls, whisper_large_v4=VENDOR_ERROR, whisper_large_v3=SILENCE)
    assert await up.listen("groq", "key-one", "", hear) is SILENCE  # the fallback did answer
    assert calls == [V4, V4, V3] and up.models_in_use()["groq"] == V3
    plain, calls = World(Path(folder) / "plain", {"groq": [V3]}).make(), []
    hear = listener(calls, whisper_large_v3=VENDOR_ERROR)
    assert await plain.listen("groq", "key-one", "", hear) is VENDOR_ERROR and calls == [V3]
    await plain.listen("groq", "key-one", "", hear)
    assert calls == [V3, V3] and plain.models_in_use()["groq"] == V3  # the fallback is never benched


@case
async def test_H20_pinned_model_is_used_as_is(folder):
    world = World(folder, {"groq": [V3, V4]})
    up, calls = world.make(), []
    hear = listener(calls, my_pin=VENDOR_ERROR)
    assert await up.listen("groq", "key-one", "my-pin", hear) is VENDOR_ERROR and calls == ["my-pin"]
    assert up.current_model("groq", "key-one", "my-pin") == "my-pin"
    await up.wait_idle()
    assert not world.http and not world.heard
    assert up.models_in_use({"groq": "my-pin"}) == dict(su.DEFAULT_MODELS, groq="my-pin")


# ------------------------------------------------------------ log and storage

@case
async def test_H21_one_log_line_per_verdict_and_a_readable_last(folder):
    world, up = await gate(folder, candidate=garble(3))
    lines = [line for line in sys.stderr.getvalue().splitlines() if line.strip()]
    assert len(lines) == 1 and lines[0].startswith("[stt gate] groq:") and lines[0].endswith(": kept")
    assert V3 in lines[0] and V4 in lines[0] and "wer 0.0%" in lines[0] and "wer 1.5%" in lines[0]
    last = world.stored()["groq"]["last"]
    assert (last["at"], last["current"], last["candidate"], last["verdict"]) == (T0, V3, V4, "kept")
    assert last["candidate_score"]["errors"] == 3 and last["current_score"]["errors"] == 0 and last["time"]
    sys.stderr.truncate(0)
    sys.stderr.seek(0)
    await gate(Path(folder) / "win")
    lines = sys.stderr.getvalue().splitlines()
    assert len(lines) == 1 and "[stt gate]" in lines[0] and lines[0].endswith(": switched")


@case
async def test_contract_state_file_written_by_1_175_is_read_and_kept(folder):
    world = World(folder, {"groq": [V3, V4, V5]})
    world.store({
        "groq": {"accepted": V4, "rejected": {V5: T0 + 100},
                 "last": {"ts": T0 - 5, "kept": V4, "wer": [0.1, 0.2]}},
        "openai": "not a table",
        "azure": {"accepted": "whisper-x"},
        "gemini": {"accepted": "gemini-3.0-flash", "rejected": {"gemini-3.5-flash": "soon"}},
    })
    up = world.make()
    assert up.models_in_use() == {"groq": V4, "openai": "gpt-4o-transcribe", "gemini": "gemini-3.0-flash"}
    world.now = T0 + 99
    await use(up)
    assert len(world.http) == 1 and not world.heard  # the old rejection still holds
    world.now = T0 + 100
    world.models[V5] = garble(3)
    await use(world.make())
    assert len(world.heard) == 26
    stored = world.stored()
    assert stored["groq"]["accepted"] == V4 and stored["groq"]["rejected"] == {V5: T0 + 100 + MONTH}
    assert stored["gemini"] == {"accepted": "gemini-3.0-flash", "rejected": {}}
    assert set(stored) == {"groq", "openai", "gemini"} and isinstance(stored["groq"]["last"], dict)
    assert not [p.name for p in Path(folder).rglob("*") if p.name.startswith(".tmp-")]  # no half files


@case
async def test_contract_broken_state_file_counts_as_nothing(folder):
    world = World(folder, {"groq": [V3, V4]})
    for junk in ("{not json", "[1, 2]", ""):
        world.store(junk)
        assert world.make().models_in_use() == su.DEFAULT_MODELS
    await use(world.make())
    assert world.stored()["groq"]["accepted"] == V4 and su.STATE_FILE == "stt_models.json"


@case
async def test_contract_list_requests_per_vendor(folder):
    world = World(folder, {"gemini": ["gemini-2.5-flash", "gemini-3.0-flash"], "openai": ["gpt-4o-transcribe"]})
    up = world.make()
    for provider in ("groq", "openai", "gemini"):
        await use(up, provider, "key-" + provider)
    by_url = {call[0]: call for call in world.http}
    assert by_url["https://api.groq.com/openai/v1/models"][1] == {"Authorization": "Bearer key-groq"}
    assert by_url["https://api.openai.com/v1/models"][1] == {"Authorization": "Bearer key-openai"}
    gemini = by_url["https://generativelanguage.googleapis.com/v1beta/models"]
    assert gemini[1] == {"x-goog-api-key": "key-gemini"} and gemini[2] == {"pageSize": 1000}
    assert up.models_in_use()["gemini"] == "gemini-3.0-flash"  # "models/" prefix dropped
    assert {call[0] for call in world.heard} == {"gemini"} and not world.pauses  # only Groq is paced


@case
async def test_contract_groq_benchmark_calls_are_more_than_three_seconds_apart(folder):
    world, up = await gate(folder)
    assert len(world.heard) == 26 and len(world.pauses) == 25  # 13 sentences times two models
    assert set(world.pauses) == {su.GROQ_GAP_S} and su.GROQ_GAP_S == 3.03125


@case
async def test_no_transcriber_means_no_discovery(folder):
    world = World(folder, {"groq": [V3, V4]})
    up = world.make(transcribe=None)
    assert await use(up) == V3 and not world.http


def main():
    os.environ.pop(su.DISABLE_ENV, None)
    real_stderr, failed = sys.stderr, 0
    for fn in CASES:
        sys.stderr = io.StringIO()
        try:
            with tempfile.TemporaryDirectory() as folder:
                outcome = fn(Path(folder))
                if inspect.iscoroutine(outcome):
                    asyncio.run(outcome)
        except Exception:
            failed += 1
            print(f"FAIL {fn.__name__}\n{traceback.format_exc()}\n{sys.stderr.getvalue()}", file=real_stderr)
        finally:
            sys.stderr = real_stderr
    print(f"{len(CASES) - failed}/{len(CASES)} cases passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
