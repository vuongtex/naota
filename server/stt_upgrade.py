"""Keep each speech-to-text provider on its best model.

Follows the provider's own model list once a day and switches to a newer
model only after it scores no worse than the current one on a short spoken
benchmark. Works on Python 3.10+.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

# Starting model per provider; also the fallback when a discovered model breaks.
DEFAULT_MODELS = {
    "groq": "whisper-large-v3",
    "openai": "gpt-4o-transcribe",
    "gemini": "gemini-2.5-flash",
}
LIST_URLS = {
    "groq": "https://api.groq.com/openai/v1/models",
    "openai": "https://api.openai.com/v1/models",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/models",
}
DISABLE_ENV = "NAOTA_NO_STT_MODEL_DISCOVERY"
STATE_FILE = "stt_models.json"
AUDIO_DIR = "stt_gate"
REAL_DIR = ("stt_bench", "real")
REFS_FILE = "refs.tsv"

GEMINI_PAGE_SIZE = 1000      # largest page the vendor allows
CHECK_EVERY_S = 86400        # customer docs: the list is read once a day
BENCH_FOR_S = 86400          # customer docs: a refused model rests one day
REJECT_FOR_S = 30 * 86400    # customer docs: a losing candidate waits a month
RETRY_AFTER_S = 6413         # failed listing or no verdict: least busy time plus delay
GROQ_GAP_S = 3.03125         # 20 calls a minute, plus two ticks of the Windows clock
NETWORK_TIMEOUT_S = 17       # listing and one synthesized sentence
MIN_AUDIO_BYTES = 3256       # shortest sentence at the lowest MP3 bitrate: less is cut
SLACK_WORDS = 2              # word errors of pure noise on the built-in set
SLACK_TERMS = 2              # key terms those two wrong words can take away
GENERATION_DIGITS = 2        # longer numbers in a name are dates or revisions
MAX_FAILED = 2               # refused sentences of pure noise on the set
HINT_LANGUAGE = "vi"         # most real speech of the customers is Vietnamese

# A Vietnamese voice reads every sentence with Vietnamese in it, English words
# too, as the customers do. Native speakers read the all-English sentences: some
# owners speak English. Two voices, so losing one leaves an English sentence.
VOICE = "vi-VN-HoaiMyNeural"
NATIVE_VOICES = ("en-US-GuyNeural", "en-GB-RyanNeural")
# (sentence, key terms, voice). Key terms are the words a command dies on. How the set
# was chosen: thu_con_so.py.
BUILTIN_SAMPLES = (
    ("Sáng mai nhắc tôi gọi cho anh Tuấn lúc chín giờ để bàn về hợp đồng thuê kho.",
     ("Tuấn", "chín giờ"), VOICE),
    ("Kiểm tra xem kho Bình Dương còn đủ hàng để giao cho khách trong bốn ngày tới không.",
     ("Bình Dương", "bốn ngày"), VOICE),
    ("Check giúp tôi inbox của fanpage xem có khách nào hỏi giá mà chưa được trả lời không.",
     ("Check", "inbox", "fanpage"), VOICE),
    ("Tạo một task mới trên Kanban, deadline là thứ sáu tuần này, giao cho team marketing.",
     ("task", "Kanban", "deadline", "thứ sáu", "team marketing"), VOICE),
    ("Ngân sách Facebook Ads hôm nay đã tiêu hết bao nhiêu, chỉ số ROAS có ổn không?",
     ("Facebook Ads", "ROAS"), VOICE),
    ("Đặt lịch họp online trên Google Meet với đối tác vào ba giờ chiều ngày mai.",
     ("online", "Google Meet", "ba giờ"), VOICE),
    ("Viết một email follow up cho những khách đã đăng ký webinar nhưng chưa thanh toán.",
     ("email follow up", "webinar"), VOICE),
    ("Cập nhật file Google Sheets tồn kho, thêm hai mươi lăm đơn hàng mới từ Shopee.",
     ("file Google Sheets", "hai mươi lăm đơn", "Shopee"), VOICE),
    ("Lên lịch livestream tối nay, nhớ gắn voucher giảm giá vào phần comment đầu tiên.",
     ("livestream", "voucher", "comment"), VOICE),
    ("Soạn caption cho video mới, thêm hashtag của shop rồi đăng lên Instagram.",
     ("caption", "video", "hashtag", "shop", "Instagram"), VOICE),
    ("Xem insight của mười bài gần nhất trên YouTube, bài nào có traffic cao thì báo tôi.",
     ("insight", "mười bài", "YouTube", "traffic"), VOICE),
    ("Please send the July sales report to Linda before nine o'clock tomorrow morning.",
     ("July", "Linda", "nine o'clock"), NATIVE_VOICES[0]),
    ("Remind me to call David about the warehouse contract at three o'clock this afternoon.",
     ("David", "three o'clock"), NATIVE_VOICES[1]),
)


# ---------------------------------------------------------------- scoring

_DIGITS = {
    "không": 0, "một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6,
    "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9, "zero": 0, "one": 1, "two": 2,
    "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
}
# Units that only mean a digit right after tens ("hai mươi lăm", "mười mốt").
_TAIL_DIGITS = {"mốt": 1, "tư": 4, "lăm": 5}
_ADDS = {
    "mười": 10, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_TIMES = {"mươi": 10, "trăm": 100, "hundred": 100}
_SCALES = {
    "nghìn": 10**3, "ngàn": 10**3, "thousand": 10**3, "triệu": 10**6,
    "million": 10**6, "tỷ": 10**9, "tỉ": 10**9, "billion": 10**9,
}
_FILLERS = {"linh", "lẻ", "and"}
_THOUSANDS_SEP = re.compile(r"(?<=\d)[.,](?=\d{3}(?!\d))")
_WORD = re.compile(r"[^\W_]+")


def _fold_numbers(words):
    """Rewrite runs of spelled-out numbers as digits, so "chín" equals "9"."""
    out = []
    total = tens = 0
    unit = None
    open_run = False

    def close():
        nonlocal total, tens, unit, open_run
        if open_run:
            out.append(str(total + tens + (unit or 0)))
        total = tens = 0
        unit = None
        open_run = False

    for word in words:
        after_tens = open_run and tens > 0 and unit is None
        if word in _DIGITS or (word in _TAIL_DIGITS and after_tens):
            if unit is not None:
                close()
            unit = _DIGITS.get(word, _TAIL_DIGITS.get(word))
            open_run = True
        elif word in _ADDS:
            if unit is not None:
                close()
            tens += _ADDS[word]
            open_run = True
        elif word in _TIMES and unit is not None:
            tens += unit * _TIMES[word]
            unit = None
        elif word in _SCALES and open_run and (tens or unit):
            total += (tens + (unit or 0)) * _SCALES[word]
            tens, unit = 0, None
        elif word in _FILLERS and open_run and unit is None:
            continue
        else:
            close()
            out.append(word)
    close()
    return out


def normalize(text):
    """Words as compared by the benchmark: no case, no punctuation, numbers as digits."""
    text = unicodedata.normalize("NFC", str(text or "")).lower()
    text = _THOUSANDS_SEP.sub("", text).replace("'", "").replace("\u2019", "")
    return _fold_numbers(_WORD.findall(text))


def _edit_distance(ref, hyp):
    row = list(range(len(hyp) + 1))
    for i, ref_word in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, hyp_word in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ref_word != hyp_word))
    return row[-1]


def score_sample(reference, terms, heard):
    """Return (word errors, reference words, key terms still right)."""
    ref, hyp = normalize(reference), normalize(heard)
    glued = "".join(hyp)  # spacing of a term may differ: "Zalo OA" vs "ZaloOA"
    kept = sum(1 for term in terms if "".join(normalize(term)) in glued)
    return _edit_distance(ref, hyp), len(ref), kept


def _usable_terms(terms):
    return tuple(t for t in terms if normalize(t))


BUILTIN_WORDS = sum(len(normalize(text)) for text, _, _ in BUILTIN_SAMPLES)
BUILTIN_TERMS = sum(len(_usable_terms(terms)) for _, terms, _ in BUILTIN_SAMPLES)


def enough_samples(words):
    """With fewer words the scaled slack is under one word: one slip would decide."""
    return words * SLACK_WORDS >= BUILTIN_WORDS


def _deaf_to(errors, words):
    """Missed outright: most words wrong. Hearing nothing gets every word wrong."""
    return errors is not None and errors * 2 > words


def _lost_english(current, candidate):
    """True when the candidate misses a native sentence the current model hears right."""
    return any(old is not None and old <= SLACK_WORDS and _deaf_to(new, words)
               for (old, words), (new, _) in zip(current["english"], candidate["english"]))


def decide(current, candidate):
    """True when the candidate may replace the current model.

    Scores are dicts with samples, words, errors, terms, terms_kept, failed and
    english: (word errors or None when refused, words) per native sentence.
    Integer cross-multiplication keeps the boundaries exact.
    """
    def broken(score):
        return score["failed"] * len(BUILTIN_SAMPLES) > MAX_FAILED * score["samples"]

    if broken(candidate):
        return False
    if broken(current):
        return True
    if _lost_english(current, candidate):
        return False  # good Vietnamese must not hide it
    worse_words = candidate["errors"] - current["errors"]
    lost_terms = current["terms_kept"] - candidate["terms_kept"]
    return (worse_words * BUILTIN_WORDS <= SLACK_WORDS * candidate["words"]
            and lost_terms * BUILTIN_TERMS <= SLACK_TERMS * candidate["terms"])


# ------------------------------------------------------- reading model names

_DATE = re.compile(r"[-_]\d{4}-\d{2}-\d{2}(?!\d)")
_GENERATION = re.compile(
    rf"v?([1-9]\d{{0,{GENERATION_DIGITS - 1}}})(?:\.(\d{{1,{GENERATION_DIGITS}}}))?[a-z]?")
# Never chosen: English-only, translation, trial builds, other output shapes,
# speech or image generation, moving aliases.
_BANNED = {
    "en", "english", "translate", "translation", "preview", "exp",
    "experimental", "beta", "alpha", "diarize", "diarization", "realtime",
    "live", "tts", "image", "latest",
}
_GEMINI_BANNED = {"lite", "8b", "thinking", "native", "audio"}
_LIGHT = {"turbo", "mini", "tiny", "small", "base", "medium", "nano", "lite", "fast"}


def _model_id(provider, item):
    if not isinstance(item, dict):
        return ""
    raw = item.get("name") if provider == "gemini" else item.get("id")
    if not isinstance(raw, str):
        return ""
    return raw[len("models/"):] if raw.startswith("models/") else raw


def _listed_ids(provider, items):
    """Models the vendor still serves to this key."""
    return {_model_id(provider, it) for it in items
            if _model_id(provider, it) and it.get("active") is not False}


def _rank(provider, item):
    """Sort key of a usable model (higher is better), or None when unusable."""
    model = _model_id(provider, item)
    if not model or item.get("active") is False:
        return None
    name = model.lower().split("/")[-1]
    plain = not _DATE.search(name)
    tokens = [t for t in re.split(r"[-_:]", _DATE.sub("", name)) if t]
    if any(t in _BANNED or t.startswith("distil") for t in tokens):
        return None
    if provider == "gemini":
        methods = item.get("supportedGenerationMethods")
        if tokens[:1] != ["gemini"] or "flash" not in tokens or _GEMINI_BANNED & set(tokens):
            return None
        if methods is not None and "generateContent" not in methods:
            return None
    elif not {"whisper", "transcribe"} & set(tokens):
        return None
    generation = None
    for token in tokens:
        match = _GENERATION.fullmatch(token)
        if match and generation is None:
            generation = (int(match.group(1)), int(match.group(2) or 0))
        elif token.isdigit():
            plain = False  # a date or a revision number, never a generation
    created = item.get("created")
    created = created if isinstance(created, (int, float)) and not isinstance(created, bool) else 0
    dedicated = provider == "openai" and "transcribe" in tokens
    full = not _LIGHT & set(tokens)
    return (dedicated, full, generation or (0, 0), plain, created)


def pick_candidate(provider, items):
    """Best transcription model in a vendor's raw model list, or None."""
    best_rank, best = None, None
    for item in items if isinstance(items, list) else []:
        rank = _rank(provider, item) if provider in DEFAULT_MODELS else None
        if rank is not None and (best_rank is None or rank > best_rank):
            best_rank, best = rank, _model_id(provider, item)
    return best


# ------------------------------------------------------------ files on disk

def audio_file_name(text, voice):
    """Cache name tied to sentence and voice; cannot match the legacy short names."""
    return hashlib.sha256(f"{voice}\n{text}".encode("utf-8")).hexdigest() + ".mp3"


def _read_bytes(path):
    try:
        return Path(path).read_bytes()
    except OSError:
        return b""


def _write_atomic(path, data):
    """Write through a temp file so a crash never leaves a half file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def _load_state(path):
    """Read stt_models.json, including files written by 1.175 and 1.176."""
    state = {name: {"accepted": "", "rejected": {}, "passed": [], "last": None} for name in DEFAULT_MODELS}
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return state
    for name, entry in (raw.items() if isinstance(raw, dict) else ()):
        if name not in state or not isinstance(entry, dict):
            continue
        if isinstance(entry.get("accepted"), str):
            state[name]["accepted"] = entry["accepted"].strip()
        rejected = entry.get("rejected")
        for model, until in (rejected.items() if isinstance(rejected, dict) else ()):
            if isinstance(until, (int, float)) and not isinstance(until, bool):
                state[name]["rejected"][str(model)] = int(until)
        if isinstance(entry.get("last"), dict):
            state[name]["last"] = entry["last"]
        passed = entry.get("passed")
        state[name]["passed"] = [m for m in (passed if isinstance(passed, list) else ()) if isinstance(m, str)]
    return state


def _dump_state(state):
    out = {}
    for name, entry in state.items():
        kept = {"rejected": dict(entry["rejected"])}
        if entry["accepted"]:
            kept["accepted"] = entry["accepted"]
        if entry["passed"]:
            kept["passed"] = list(entry["passed"])
        if entry["last"]:
            kept["last"] = entry["last"]
        out[name] = kept
    return json.dumps(out, ensure_ascii=False, indent=2).encode("utf-8")


def read_real_samples(state_dir):
    """The owner's own recordings: (reference, terms, audio, file name, False). Read only."""
    folder = Path(state_dir).joinpath(*REAL_DIR)
    try:
        lines = (folder / REFS_FILE).read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return []
    samples = []
    for line in lines:
        if line.lstrip().startswith("#"):
            continue
        cols = [col.strip() for col in line.split("\t")]
        if len(cols) < 2 or not cols[0] or "/" in cols[0] or "\\" in cols[0]:
            continue
        if not normalize(cols[1]):
            continue
        audio = _read_bytes(folder / cols[0])
        if not audio:
            continue
        terms = _usable_terms(cols[2].split("|")) if len(cols) > 2 else ()
        samples.append((cols[1], tuple(t.strip() for t in terms), audio, cols[0], False))
    return samples


# --------------------------------------------------------- default transports

async def _httpx_get(url, headers, params, timeout):
    import httpx  # imported late so the module loads without it
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.get(url, headers=headers, params=params)
        return response.status_code, response.text


async def _edge_tts(text, voice, timeout):
    import edge_tts

    async def read_all():
        audio = bytearray()
        async for chunk in edge_tts.Communicate(text, voice).stream():
            if chunk.get("type") == "audio":
                audio += chunk["data"]
        return bytes(audio)

    return await asyncio.wait_for(read_all(), timeout)


def discovery_disabled():
    return os.environ.get(DISABLE_ENV) == "1"


def _blank_score():
    return {"samples": 0, "words": 0, "errors": 0, "terms": 0, "terms_kept": 0, "failed": 0,
            "english": []}


def _describe(model, score):
    if not score["samples"]:
        return f"{model} (not measured)"
    deaf = sum(_deaf_to(*pair) for pair in score["english"])
    return (f"{model} (wer {100 * score['errors'] / max(score['words'], 1):.1f}%, "
            f"terms {score['terms_kept']}/{score['terms']}, "
            f"native english missed {deaf}/{len(score['english'])}, "
            f"failed {score['failed']}/{score['samples']})")


# ------------------------------------------------------------- the upgrader

class ModelUpgrader:
    """Answers "which model now" at once and upgrades behind the scenes.

    transcribe: async (provider, audio, file_name, api_key, model, language)
        -> {"ok": bool, "text": str, "ly_do": "loi" | "khong_nghe_ro"}.
        It must carry its own timeout. Without it no discovery runs.
    http_get: async (url, headers, params, timeout) -> (status, body text).
    synthesize: async (text, voice, timeout) -> audio bytes.
    """

    def __init__(self, state_dir, transcribe=None, *, http_get=None,
                 synthesize=None, clock=time.time, sleep=asyncio.sleep):
        self._dir = Path(state_dir)
        self._transcribe = transcribe
        self._http_get = http_get or _httpx_get
        self._synthesize = synthesize or _edge_tts
        self._clock = clock
        self._sleep = sleep
        self._state = _load_state(self._dir / STATE_FILE)  # the only read of this file
        self._next_check = {}  # (provider, key digest) -> epoch seconds
        self._busy = set()     # providers with a background check in flight
        self._benched = {}     # provider -> (model, epoch seconds); memory only
        self._tasks = set()

    # -- public surface

    def current_model(self, provider, api_key, pinned=""):
        """Model to use for the next utterance. Never waits, never touches disk."""
        if pinned:
            return pinned
        if provider not in DEFAULT_MODELS:
            return ""
        if not api_key:
            return DEFAULT_MODELS[provider]
        self._start_check(provider, api_key)
        return self._active(provider)

    def models_in_use(self, pinned=None):
        """Model each provider would use now; pinned maps provider -> pinned name."""
        pinned = pinned or {}
        return {name: pinned.get(name) or self._active(name) for name in DEFAULT_MODELS}

    async def listen(self, provider, api_key, pinned, listen_with):
        """Run one utterance: listen_with(model) -> result dict, returned untouched."""
        if pinned or provider not in DEFAULT_MODELS:
            return await listen_with(pinned or "")
        model = self.current_model(provider, api_key)
        fallback = DEFAULT_MODELS[provider]
        first = await listen_with(model)
        if first.get("ok") or first.get("ly_do") != "loi" or model == fallback:
            return first
        second = await listen_with(fallback)
        if second.get("ok") or second.get("ly_do") == "khong_nghe_ro":
            # The fallback answered, so the model was at fault: rest it.
            self._benched[provider] = (model, self._clock() + BENCH_FOR_S)
            return second
        return first  # the vendor is down: customers know the error of the first try

    async def wait_idle(self):
        """Wait for background checks to finish (shutdown and tests).

        Tasks already done are skipped: they stay in the set until the loop
        runs their callback, and awaiting only them may never yield to it.
        """
        while pending := [task for task in self._tasks if not task.done()]:
            await asyncio.wait(pending)

    # -- choosing

    def _accepted(self, provider):
        return self._state[provider]["accepted"] or DEFAULT_MODELS[provider]

    def _active(self, provider):
        model = self._accepted(provider)
        benched, until = self._benched.get(provider, ("", 0))
        if benched == model and self._clock() < until:
            return DEFAULT_MODELS[provider]
        return model

    def _start_check(self, provider, api_key):
        if discovery_disabled() or self._transcribe is None or provider in self._busy:
            return
        # Only a digest of the key is kept, and only in memory.
        slot = (provider, hashlib.sha256(api_key.encode("utf-8")).hexdigest())
        if self._clock() < self._next_check.get(slot, 0):
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return  # sync caller: a later async call will start the check
        self._busy.add(provider)
        task = loop.create_task(self._check(provider, api_key, slot))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _check(self, provider, api_key, slot):
        wait = RETRY_AFTER_S
        try:
            items = await self._list_models(provider, api_key)
            if items is not None and await self._consider(provider, api_key, items):
                wait = CHECK_EVERY_S
        except Exception as error:  # a broken check must never reach the chat turn
            self._log(f"{provider}: check failed, model kept, will retry: {error!r}")
        finally:
            self._next_check[slot] = self._clock() + wait
            self._busy.discard(provider)

    async def _list_models(self, provider, api_key):
        """Raw model list of the vendor, or None when it could not be read."""
        if provider == "gemini":
            headers, params, field = {"x-goog-api-key": api_key}, {"pageSize": GEMINI_PAGE_SIZE}, "models"
        else:
            headers, params, field = {"Authorization": f"Bearer {api_key}"}, {}, "data"
        try:
            status, body = await self._http_get(LIST_URLS[provider], headers, params, NETWORK_TIMEOUT_S)
            payload = json.loads(body) if status == 200 else None
        except Exception:
            return None
        items = payload.get(field, []) if isinstance(payload, dict) else None
        return items if isinstance(items, list) else None

    async def _consider(self, provider, api_key, items):
        """Benchmark a new candidate if there is one. False means: retry soon."""
        entry = self._state[provider]
        current = self._accepted(provider)
        candidate = pick_candidate(provider, items)
        if not candidate or candidate == current:
            return True
        if self._clock() < entry["rejected"].get(candidate, 0):
            return True
        scores = {current: _blank_score(), candidate: _blank_score()}
        fallback = DEFAULT_MODELS[provider]
        samples = [] if candidate == fallback or candidate in entry["passed"] else await self._samples()
        if candidate == fallback or candidate in entry["passed"]:
            # Keys of one vendor may see different lists; a model that already
            # won is never paid for twice.
            switch, verdict = True, "switched, benchmarked earlier"
        elif enough_samples(sum(len(normalize(s[0])) for s in samples)):
            await self._benchmark(provider, api_key, samples, scores)
            switch = decide(scores[current], scores[candidate])
            verdict = "switched" if switch else "kept"
        else:
            # Standing still on a model the vendor dropped is certain failure.
            switch = current not in _listed_ids(provider, items)
            verdict = ("not enough samples, switched because the current model is no longer listed"
                       if switch else "not enough samples, kept, will retry")
        if switch:
            entry["accepted"] = candidate
            entry["rejected"].pop(candidate, None)
            entry["passed"] += [m for m in (current, candidate) if m != fallback and m not in entry["passed"]]
        elif verdict == "kept":
            entry["rejected"][candidate] = int(self._clock() + REJECT_FOR_S)
        now = self._clock()
        entry["last"] = {
            "at": int(now),
            "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "current": current, "candidate": candidate,
            "current_score": scores[current], "candidate_score": scores[candidate],
            "verdict": verdict,
        }
        await asyncio.to_thread(_write_atomic, self._dir / STATE_FILE, _dump_state(self._state))
        self._log(f"{provider}: current {_describe(current, scores[current])} vs "
                  f"candidate {_describe(candidate, scores[candidate])}: {verdict}")
        return switch or verdict == "kept"

    async def _benchmark(self, provider, api_key, samples, scores):
        """Both models hear every sample under the same conditions."""
        called = False
        for reference, terms, audio, file_name, native in samples:
            for model, score in scores.items():
                if called and provider == "groq":
                    await self._sleep(GROQ_GAP_S)
                called = True
                result = await self._transcribe(provider, audio, file_name, api_key, model, HINT_LANGUAGE)
                failed = not result.get("ok") and result.get("ly_do") != "khong_nghe_ro"
                heard = result.get("text") if result.get("ok") else ""
                errors, words, kept = score_sample(reference, terms, heard)
                score["samples"] += 1
                score["words"] += words
                score["errors"] += words if failed else errors
                score["terms"] += len(terms)
                score["terms_kept"] += kept
                score["failed"] += failed
                if native:
                    score["english"].append((None if failed else errors, words))

    async def _samples(self):
        samples = []
        for text, terms, voice in BUILTIN_SAMPLES:
            name = audio_file_name(text, voice)
            audio = await self._builtin_audio(self._dir / AUDIO_DIR / name, text, voice)
            if audio:
                samples.append((text, _usable_terms(terms), audio, name, voice in NATIVE_VOICES))
        return samples + await asyncio.to_thread(read_real_samples, self._dir)

    async def _builtin_audio(self, path, text, voice):
        """Cached speech for one sentence; made once, remade when empty or cut short."""
        audio = await asyncio.to_thread(_read_bytes, path)
        if len(audio) >= MIN_AUDIO_BYTES:
            return audio
        try:
            audio = await self._synthesize(text, voice, NETWORK_TIMEOUT_S)
        except Exception:
            return b""  # no library or no network: this sentence is missing
        if not isinstance(audio, (bytes, bytearray)) or len(audio) < MIN_AUDIO_BYTES:
            return b""
        try:
            await asyncio.to_thread(_write_atomic, path, bytes(audio))
        except OSError:
            pass  # still usable for this run
        return bytes(audio)

    @staticmethod
    def _log(message):
        # Customer docs tell owners to search the server log for this marker.
        # ASCII only, so a legacy console encoding cannot break the check.
        line = f"[stt gate] {message}".encode("ascii", "backslashreplace").decode("ascii")
        print(line, file=sys.stderr, flush=True)
