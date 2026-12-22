"""Decide which project a chat belongs to. Pure computation: no disk, no network.

Evidence is added up in three tiers: the project's name, the owner's own terms,
and topic words. Every chat word counts once, for its strongest use.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Iterable

SURE = "sure"
MAYBE = "maybe"

SURE_SCORE = 3.0
MAYBE_SCORE = 1.0
TOPIC_SURE_SCORE = 4.5      # bar when neither name nor term is mentioned
TOPIC_SURE_HITS = 4
TOPIC_SURE_COVER = 0.4
RIVAL_SHARE = 0.5           # a runner-up above this share makes us ask
CROWD_SHARE = 0.8           # this close to the best counts as level with it
FULL_COVER = 0.2            # topic words below this share of the chat are damped
LOOSE_CAP = 0.5             # lone syllables can only ever tip a balance
MAX_TERM_WORDS = 6
OWNER_MESSAGES = 10
MESSAGE_CHARS = 600
REASON_PHRASES = 5

# All lists are accent-free, because comparison is.

# Function words whose accent-free form is also part of real nouns ("cho" is a dog too).
_FAINT = frozenset("an cho la co ma qua dau".split())

_STOP = frozenset("""
a ah ak ai alo and any are as at am be been being but by bi biet boi bao
cac cai cang chac chang chinh chua chung cua cung cu cuoc
da dang de den deu di dieu do day dc did does doing dung duoc duoi du
em for from gi giup go goi ha hay hey hello hi ho hoac hon how he her him his
i if in into is it its just k khi khong ko kia lai lam len lieu luc luon me
minh moi mot muon my nao nay nen neu nhe nhi nhu nhung nhieu no noi not now
o of ok on only or our out phai please ra rat roi sao se so such sau
ta tai tat tao than that the them their then there these they theo thi this those thu to toi trong tren tu tung
us va van vao vay ve vi viec voi vua was we were what when where which while who whose why will with within would
xin you your yes yeu truoc khac can could should have has had about also than some more most very too
hoi nua thoi xong duong uh um oi ay nhat ngay tuan thang nam
""".split())

# Pronouns and prefixes that are half of many real words: "anh cuoi", "ca phe".
_SEMI = frozenset("anh ban ca chi con may bang tieng nha nguoi".split())

# Words any business or any chat uses, so sharing them says nothing.
_GENERIC = frozenset("""
khach hang gia tien don san pham dich vu shop quan cong ty nhan vien viet bai cau tra loi
doc tim sua tom lap ke hoach cao danh sach mau tin hop dong dung y tuong
gui mua dat lich hen video post chat email mail web website app facebook zalo google tiktok
youtube instagram shopee github drive doc sheet excel word pdf file link http https www com net org
marketing content online offline ads page fanpage admin data team user code bot
customer client order price product service business company report plan planning idea help make create
write writing need want give get use using show tell check find list draft reply answer question message
new good best nice great simple short quick fun free first last next week weekly day daily month
monthly year today tomorrow tonight time thing people work working project task note example text title
image photo picture name number way start end change update add edit fix learn know look like love say
think hour minute morning evening home kid small big full high low open close test sample review sale
sell buy shopping store place many much every each other another same different line tone friendly
startup info information detail step guide tip story version english vietnamese translate
summarize summary explain compare between before after during through without
hoc cach chuyen tot nhanh dep re lon nho hieu nghi thich gap tham khao
""".split())

_GENERIC_PAIRS = frozenset(
    tuple(pair.split())
    for pair in """khach hang|hom nay|hom qua|ngay mai|gia dinh|thoi gian|cuoi tuan|cuoi thang|cuoi nam
dau tuan|dau thang|dau nam|cong viec|kinh doanh|ban hang|mua hang|dat hang|giao hang|dat lich|lich hen|xin loi
cam on|bao gia|bang gia|gia ca|chu quan|cua hang|doanh thu|loi nhuan|chi phi|nhan su|quang cao|hinh anh
thong tin|chat luong|so luong|van de|giai phap|huong dan|chi tiet|vi du|dien thoai|may tinh|dia chi
tro chuyen|cuoc chat|chat moi|du an|ghi chu|tai lieu|ket qua|muc tieu|quy trinh|bat dau|ket thuc
su dung|thuc hien|chuan bi|kiem tra|ho tro|tu van|cham soc|phuc vu|suc khoe|cuoc song|viet nam|ha noi
sai gon|ho chi|chi minh|da nang|nguoi dung|nhan vien|cong ty|tuan nay|thang nay|nam nay|buoi sang|buoi toi
xay dung|phat trien|quan ly|theo doi|tong hop|phan tich|danh gia|so sanh|lua chon|quyet dinh|yeu cau
trinh bay|ngon ngu|tieng viet|ngan gon|don gian|de hieu|than thien|chuyen nghiep|lich su|nhe nhang
quan trong|can thiet|phu hop|thuong xuyen|tiet kiem|mien phi|khuyen mai|giam gia|thanh toan|chuyen khoan
gui mail|tin nhan|binh luan|bai viet|tieu de|noi dung|mang xa|xa hoi|con cai|ban be|an uong|nau an
""".strip().replace("\n", "|").split("|")
)

_PLACEHOLDER = frozenset({
    "chat moi", "new chat", "cuoc chat moi", "cuoc tro chuyen moi", "tro chuyen moi",
    "untitled", "khong ten", "chua dat ten", "new conversation", "doan chat moi",
})

# Accent-free shape of one Vietnamese syllable; anything else is a whole word by itself.
_SYLLABLE = re.compile(
    r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?[aeiouy]{1,3}(?:ch|ng|nh|[cmnpt])?"
)
_CJK = "\u3040-\u30ff\u3400-\u9fff"
_WORD = re.compile(rf"[{_CJK}]|[^\W_{_CJK}]+")
_SOFT_GAP = re.compile(r"[\s\-_'\u2019]*")
_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
_URL = re.compile(r"https?://([^\s/?#<>\"')\]]+)[^\s<>\"')\]]*", re.I)
_HOST_NOISE = frozenset("www com net org vn io co edu gov info".split())

_STOPPED, _FAINT_K, _NUMBER, _COMMON, _HALF, _SYL, _FULL = range(7)
_INFO = {_STOPPED: 0.0, _FAINT_K: 0.3, _NUMBER: 0.0, _COMMON: 0.3, _HALF: 0.5, _SYL: 1.0, _FULL: 1.5}


@dataclass(frozen=True, slots=True)
class _Tok:
    key: str      # accent-free, lower case, singular
    marks: str    # accents it was typed with; empty matches anything
    raw: str
    kind: int
    joined: bool  # no punctuation between this word and the previous one


def as_text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _strip_accents(word: str) -> tuple[str, str]:
    base, marks = [], []
    for ch in unicodedata.normalize("NFD", word.lower()):
        if unicodedata.combining(ch):
            marks.append(ch)
        elif ch == "\u0111":
            base.append("d")
            marks.append(ch)
        else:
            base.append(ch)
    # Sorted, so both ways of placing a tone (on the o or the a of "hoa") agree.
    return "".join(base), "".join(sorted(marks))


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 5 and word.endswith(("sses", "ches", "shes", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


@lru_cache(maxsize=8192)
def _word(raw: str) -> tuple[str, str, int]:
    key, marks = _strip_accents(raw)
    if key.isdigit():
        return key, marks, _NUMBER
    if key in _STOP:
        return key, marks, _STOPPED
    if key in _FAINT:
        return key, marks, _FAINT_K
    if key in _SEMI:
        return key, marks, _HALF
    syllable = _SYLLABLE.fullmatch(key) is not None
    if not syllable:
        key = _singular(key)
    if key in _GENERIC:
        return key, marks, _COMMON
    if key in _STOP:
        return key, marks, _STOPPED
    if len(key) == 1 and key.isascii():
        return key, marks, _NUMBER
    return key, marks, _SYL if syllable or len(key) <= 2 else _FULL


def _clean(text: str) -> str:
    text = _COMMENT.sub(" . ", _FENCE.sub(" . ", text))

    def host(match: re.Match) -> str:
        parts = [p for p in match.group(1).split(".") if p.lower() not in _HOST_NOISE]
        return " . " + " ".join(parts) + " . "

    return _URL.sub(host, text)


def _tokens(text: str) -> list[_Tok]:
    text = unicodedata.normalize("NFC", text)
    out: list[_Tok] = []
    last = 0
    for match in _WORD.finditer(text):
        key, marks, kind = _word(match.group())
        joined = bool(out) and _SOFT_GAP.fullmatch(text, last, match.start()) is not None
        out.append(_Tok(key, marks, match.group(), kind, joined))
        last = match.end()
    return out


def _agree(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    return all(not x or not y or x == y for x, y in zip(a, b))


def _pair_value(a: _Tok, b: _Tok) -> float:
    kinds = {a.kind, b.kind}
    if kinds & {_STOPPED, _NUMBER, _FULL} or (a.key, b.key) in _GENERIC_PAIRS:
        return 0.0
    if _FAINT_K in kinds:
        return 0.4 if _SYL in kinds else 0.0
    if _SYL not in kinds:
        return 0.3 if kinds == {_HALF} else 0.0
    return 0.5 if _COMMON in kinds else 1.0


def _plain_words(tokens: list[_Tok]) -> set[str]:
    """Halves of an everyday compound ("cham soc") tell no more than a common word."""
    return {k for a, b in zip(tokens, tokens[1:]) if (a.key, b.key) in _GENERIC_PAIRS
            for k in (a.key, b.key)}


def _info(tokens: list[_Tok]) -> float:
    plain = _plain_words(tokens)
    return sum(min(_INFO[t.kind], _INFO[_COMMON]) if t.key in plain else _INFO[t.kind] for t in tokens)


def _topics(tokens: list[_Tok]) -> Iterable[tuple[tuple[str, ...], tuple[str, ...], float, int]]:
    """Yield (key, marks, value, position) for every topic word in a text."""
    for i, tok in enumerate(tokens):
        if tok.kind == _FULL:
            yield (tok.key,), (tok.marks,), 1.0, i
        elif tok.kind == _SYL:
            yield (tok.key,), (tok.marks,), 0.25, i
        if tok.joined:
            prev = tokens[i - 1]
            value = _pair_value(prev, tok)
            if value:
                yield (prev.key, tok.key), (prev.marks, tok.marks), value, i - 1
            if prev.joined:
                # Three words in the same order are rarely an accident.
                three = tokens[i - 2:i + 1]
                info = _info(three)
                if info >= 2:
                    yield tuple(t.key for t in three), tuple(t.marks for t in three), min(1.5, info / 2), i - 2


@lru_cache(maxsize=4096)
def _source(text: str) -> frozenset:
    """Topic words of one project text. Keyed by the text itself, so never stale."""
    return frozenset((key, marks) for key, marks, _, _ in _topics(_tokens(_clean(text))))


@dataclass(frozen=True, slots=True)
class _Phrase:
    keys: tuple[str, ...]
    marks: tuple[str, ...]
    value: float


@dataclass(slots=True)
class _Topic:
    owner: int = 0
    machine: int = 0
    marks: set = field(default_factory=set)

    def strength(self) -> float:
        if self.owner:
            return 1.2 if self.owner + self.machine > 1 else 1.0
        # One earlier chat is a coincidence, several are a habit.
        return 0.6 if self.machine < 2 else 1.3 if self.machine < 4 else 1.5


@dataclass(slots=True)
class _Profile:
    pid: str
    name: str
    full: list[_Phrase]
    parts: list[_Phrase]
    terms: list[_Phrase]
    topics: dict


def _phrase(tokens: list[_Tok], value: float) -> _Phrase:
    return _Phrase(tuple(t.key for t in tokens), tuple(t.marks for t in tokens), value)


def _name_phrases(name: str) -> tuple[list[_Phrase], list[_Phrase]]:
    tokens = _tokens(name)
    if [t.key for t in tokens[:2]] == ["du", "an"] and len(tokens) > 2:
        tokens = tokens[2:]
    elif len(tokens) > 1 and tokens[0].key == "project":
        tokens = tokens[1:]
    if not tokens:
        return [], []
    plain, info = _plain_words(tokens), _info(tokens)
    solid = [t for t in tokens if t.kind in (_HALF, _SYL, _FULL) and t.key not in plain]
    telling = [t for t in tokens if _INFO[t.kind]]
    if len(tokens) == 1:
        value = {_FULL: 1.0, _SYL: 0.6, _STOPPED: 0.0}.get(tokens[0].kind, 0.3)
    elif all(t.kind in (_STOPPED, _NUMBER, _FAINT_K) for t in tokens):
        value = 0.4
    elif len(solid) >= 2 and info >= 3:
        value = 3.0
    elif solid and len(telling) >= 2 and info >= 1.5:
        value = 2.0
    else:
        value = 1.0
    full = [_phrase(tokens, value)]

    parts = []
    for a, b in zip(tokens, tokens[1:]):
        if (a.key, b.key) in _GENERIC_PAIRS or {a.kind, b.kind} & {_STOPPED, _NUMBER}:
            continue
        pair = _INFO[a.kind] + _INFO[b.kind]
        if pair >= 1.3:
            parts.append(_phrase([a, b], 1.5 if pair >= 2 else 1.0))
    for tok in tokens:
        if tok.kind == _FULL:
            parts.append(_phrase([tok], 1.0))
        elif tok.kind == _SYL:
            parts.append(_phrase([tok], 0.6 if len(solid) == 1 else 0.4))
    return full, parts


_TERM_SPLIT = re.compile(
    r"[,;|\n/:=()\"\u201c\u201d]|\s-\s|\s(?:l\u00e0|la|is|means|ngh\u0129a l\u00e0)\s", re.I)


def _term_phrases(text: str, trust: float) -> list[_Phrase]:
    """A term note may be the bare term, a list of terms, or 'term: meaning'."""
    text = unicodedata.normalize("NFC", text)
    out = {}
    for piece in sorted({text, *_TERM_SPLIT.split(text)}):
        tokens = _tokens(piece)
        if not 1 <= len(tokens) <= MAX_TERM_WORDS:
            continue
        info = sum(_INFO[t.kind] for t in tokens)
        if all(t.kind in (_STOPPED, _FAINT_K) for t in tokens):
            value = 0.6
        elif all(t.kind == _NUMBER for t in tokens):
            value = 1.0 if len("".join(t.key for t in tokens)) >= 3 else 0.5
        elif info >= 2 and len(tokens) > 1:
            value = 2.0
        elif info >= 1.5:
            value = 1.5
        else:
            value = 1.0
        # A term exists to be noticed, so doubt about its author never drops it below a question.
        phrase = _phrase(tokens, max(value * trust, min(value, 1.0)))
        out[phrase.keys, phrase.marks] = phrase
    return list(out.values())


def _dicts(value: Any) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, (list, tuple)) else []


def _profile(project: dict, chats: list[dict]) -> _Profile:
    name = as_text(project.get("name"))
    owner, machine, terms = [as_text(project.get("instructions"))], [], []
    for note in _dicts(project.get("notes")):
        text = as_text(note.get("text"))
        by_machine = note.get("source") == "naota"
        (machine if by_machine else owner).append(text)
        if note.get("kind") == "term":
            terms += _term_phrases(text, 0.75 if by_machine else 1.0)
    for item in _dicts(project.get("files")):
        stem = re.sub(r"\.\w{1,5}$", "", as_text(item.get("name")))
        owner.append(f"{stem}\n. {as_text(item.get('description'))}")
    for item in _dicts(project.get("links")):
        owner.append(" . ".join(as_text(item.get(k)) for k in ("label", "url", "description")))
    repos = project.get("repos")
    for item in repos if isinstance(repos, (list, tuple)) else []:
        if isinstance(item, dict):
            item = next((item[k] for k in ("name", "full_name", "repo", "url") if as_text(item.get(k))), "")
        owner.append(re.sub(r"\.git$", "", as_text(item).rstrip("/")).rsplit("/", 1)[-1])
    for chat in chats:
        machine.append(f"{as_text(chat.get('title'))}\n. {as_text(chat.get('preview'))}")

    topics: dict = defaultdict(_Topic)
    for texts, by in ((owner, "owner"), (machine, "machine")):
        for text in texts:
            if not text.strip():
                continue
            seen = set()
            for key, marks in _source(text):
                topic = topics[key]
                topic.marks.add(marks)
                if key not in seen:
                    seen.add(key)
                    setattr(topic, by, getattr(topic, by) + 1)
    full, parts = _name_phrases(name)
    return _Profile(as_text(project.get("id")), name, full, parts, terms, dict(topics))


@dataclass(frozen=True)
class Verdict:
    project_id: str
    project_name: str
    level: str
    strength: float           # raw, for ordering
    words: tuple[str, ...]    # phrases of the chat that matched

    @property
    def score(self) -> int:
        """0 to 99, higher is a better fit."""
        return min(99, round(100 * self.strength / (self.strength + 2)))


class ChatText:
    """The words of one chat, ready to be compared with projects."""

    def __init__(self, title: Any, messages: Iterable[Any]):
        texts: list[str] = []
        for message in messages:
            text = as_text(message)
            if text.strip():
                # Cut before cleaning too: a pasted megabyte must not reach the regexes.
                texts.append(_clean(text[:MESSAGE_CHARS * 10])[:MESSAGE_CHARS])
            if len(texts) == OWNER_MESSAGES:
                break
        head = _tokens(_clean(as_text(title)[:300]))
        body = _tokens("\n. ".join(texts))
        keys = [t.key for t in head]
        if " ".join(keys) in _PLACEHOLDER:
            head = keys = []
        # A title cut from the first message is no summary, so it proves nothing extra.
        # Its last word may be cut in half, hence the shorter comparison.
        if len(body) >= len(keys) > 1 and keys[:-1] == [t.key for t in body[:len(keys) - 1]]:
            head = []
        if body:
            first = body[0]
            body[0] = _Tok(first.key, first.marks, first.raw, first.kind, False)
        self.tokens = head + body
        self.where = defaultdict(list)
        for i, tok in enumerate(self.tokens):
            self.where[tok.key].append(i)
        self.solid = {t.key for t in self.tokens if t.kind in (_HALF, _SYL, _FULL)}

        # key -> [value, spellings, first position, count]
        self.topics: dict = {}
        for key, marks, value, at in _topics(self.tokens):
            entry = self.topics.setdefault(key, [value, [], at, 0])
            entry[1].append(marks)
            entry[3] += 1
        self.loose = {key for key, entry in self.topics.items() if entry[0] <= 0.25}
        self.firm = self.topics.keys() - self.loose
        for key, entry in self.topics.items():
            central = (entry[2] < len(head) or entry[3] > 1
                       or len(key) / max(1, len(self.solid)) >= 0.25)
            if not central and entry[0] > 0.25:
                entry[0] *= 0.7

    def __bool__(self) -> bool:
        return bool(self.tokens)

    def find(self, phrase: _Phrase) -> list[int]:
        size, hits = len(phrase.keys), []
        for i in self.where.get(phrase.keys[0], ()):
            window = self.tokens[i:i + size]
            if tuple(t.key for t in window) == phrase.keys and _agree(
                    tuple(t.marks for t in window), phrase.marks):
                hits.append(i)
        return hits


@dataclass(slots=True)
class _Weighing:
    profile: _Profile
    score: float
    anchor: float     # strongest name or term match
    hits: int         # separate topic matches
    cover: float      # share of the chat's meaningful words that matched
    taken: dict       # chat position -> matched by a name or term


class ProjectIndex:
    """Profiles of one brain's projects. Never mix brains in one index."""

    def __init__(self, projects: Iterable[tuple[dict, list[dict]]]):
        profiles = [_profile(project, chats) for project, chats in projects]
        # Sorted, so the order the store returns projects in cannot change an answer.
        self.profiles = sorted((p for p in profiles if p.pid), key=lambda p: p.pid)
        self._spread: dict = defaultdict(int)
        self._claims: dict = defaultdict(int)
        for profile in self.profiles:
            for key in profile.topics:
                self._spread[key] += 1
            for keys in {ph.keys for ph in profile.parts + profile.terms}:
                self._claims[keys] += 1

    def judge(self, chat: ChatText) -> Verdict | None:
        """The best project for this chat, or None when nobody would think of one."""
        if not chat:
            return None
        spans = [(at, at + len(phrase.keys))
                 for profile in self.profiles for phrase in profile.full
                 for at in chat.find(phrase)]
        results = [self._weigh(profile, chat, spans) for profile in self.profiles]
        results.sort(key=lambda r: (-round(r.score, 6), r.profile.pid))
        if not results or results[0].score < MAYBE_SCORE - 1e-9:
            return None
        best, rivals = results[0], results[1:]
        if best.anchor < 1.5 and sum(r.score >= CROWD_SHARE * best.score for r in rivals) >= 2:
            return None
        clear = all(r.score <= RIVAL_SHARE * best.score and not self._also_named(r, best)
                    for r in rivals)
        by_name = best.anchor >= 1.5 and best.score >= SURE_SCORE
        by_topic = (best.score >= TOPIC_SURE_SCORE and best.hits >= TOPIC_SURE_HITS
                    and best.cover >= TOPIC_SURE_COVER)
        level = SURE if clear and (by_name or by_topic) else MAYBE
        return Verdict(best.profile.pid, best.profile.name, level, round(best.score, 4),
                       self._words(chat, best.taken))

    @staticmethod
    def _also_named(rival: _Weighing, best: _Weighing) -> bool:
        # A rival sharing only words the winner was named with is not a second subject.
        named = {i for i, strong in rival.taken.items() if strong}
        return rival.anchor >= 1.0 and bool(
            named - {i for i, strong in best.taken.items() if strong})

    def _weigh(self, profile: _Profile, chat: ChatText, spans: list) -> _Weighing:
        found = []  # (value, keys, position, tier); tier 0 is name or term, 1 is topic
        for phrase in profile.full:
            size = len(phrase.keys)
            for at in chat.find(phrase):
                if any(e - s > size and s <= at and e >= at + size for s, e in spans):
                    continue  # "Shop Ao" inside a mention of "Shop Ao Cuoi"
                value = phrase.value
                before = [t.key for t in chat.tokens[max(0, at - 2):at]]
                if before == ["du", "an"] or before[-1:] == ["project"]:
                    value = max(value, 1.5)
                found.append((value, phrase.keys, at, 0))
        for phrase in profile.parts + profile.terms:
            places = chat.find(phrase)
            if places:
                found.append((phrase.value / self._claims[phrase.keys], phrase.keys, places[0], 0))

        def add_topics(keys: set) -> None:
            for key in profile.topics.keys() & keys:
                topic, (value, marks, at, _) = profile.topics[key], chat.topics[key]
                if any(_agree(m, own) for m in marks for own in topic.marks):
                    strength = topic.strength() if len(key) < 3 else max(1.0, topic.strength())
                    found.append((value * strength / self._spread[key], key, at, 1))

        add_topics(chat.firm)
        if sum(f[0] for f in found) < MAYBE_SCORE - LOOSE_CAP:
            # Lone syllables could not lift this one far enough, and most pairs end here.
            return _Weighing(profile, 0.0, 0.0, 0, 0.0, {})
        add_topics(chat.loose)

        found.sort(key=lambda f: (-f[0], f[3], -len(f[1]), f[2], f[1]))
        used: set[str] = set()
        taken: dict[int, bool] = {}
        named = topical = loose = anchor = 0.0
        hits = 0
        for value, keys, at, tier in found:
            fresh = {k for k in keys if k not in used}
            if not fresh or value <= 0:
                continue
            gain = value * len(fresh) / len(set(keys))
            used.update(keys)
            if tier == 0:
                named += gain
                anchor = max(anchor, gain)
            elif keys in chat.loose:
                loose += gain
            else:
                topical += gain
                hits += 1
            for i in range(at, at + len(keys)):
                taken[i] = taken.get(i, False) or (tier == 0 and value >= 1.0)
        cover = len(used & chat.solid) / max(1, len(chat.solid))
        topical = (topical + min(loose, LOOSE_CAP)) * min(1.0, cover / FULL_COVER)
        return _Weighing(profile, named + topical, anchor, hits, cover, taken)

    @staticmethod
    def _words(chat: ChatText, taken: dict) -> tuple[str, ...]:
        """Join neighbouring matches into phrases a person can read."""
        runs: list[list[int]] = []
        for i in sorted(taken):
            if runs and runs[-1][-1] == i - 1 and chat.tokens[i].joined and len(runs[-1]) < 6:
                runs[-1].append(i)
            else:
                runs.append([i])
        # Name and term matches lead, longer phrases before single words.
        runs.sort(key=lambda r: (not any(taken[i] for i in r), -len(r), r[0]))
        words, seen = [], set()
        for run in runs:
            key = tuple(chat.tokens[i].key for i in run)
            if key not in seen:
                seen.add(key)
                words.append(" ".join(chat.tokens[i].raw for i in run)[:60])
        return tuple(words[:REASON_PHRASES])
