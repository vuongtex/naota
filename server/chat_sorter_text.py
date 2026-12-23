"""Decide which project a chat belongs to. Pure computation: no disk, no network.

Evidence is counted in words. One telling word is worth 1, a Vietnamese syllable half
of that because most Vietnamese words have two. See the number table in quyet-dinh.md.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable, NamedTuple

SURE = "sure"
MAYBE = "maybe"

ASK = 1.0            # one telling word is worth a question
FILE = 3.0           # a three-word name typed in full
HALF = 0.5           # one syllable, or a word seen in a single earlier chat
TERM_CAP = 2.0       # a term names something in the project, not the project
FULL_COVER = 0.15    # topic words below this share of the chat are damped
OWNER_MESSAGES = 12
MESSAGE_CHARS = 600
REASON_PHRASES = 3

# All lists are accent-free, because comparison is.
_STOP = frozenset("""
a ah ak ai alo and any are as at am be been being but by bi biet boi bao
cac cai cang chac chang chinh chua chung cua cung cu cuoc
da dang de den deu di dieu do day dc did does doing dung duoc duoi du
em for from gi giup go goi ha hay hey hello hi ho hoac hon how he her him his
i if in into is it its just k khi khong ko kia lai lam len lieu luc luon me
minh moi mot muon my nao nay neu nhe nhi nhu nhung nhieu no noi not now
o of ok on only or our out phai please ra rat roi sao se such sau
ta tai tat tao than that the them their then there these they theo thi this those thu to toi trong tren tu tung
us va van vao vay ve vi viec voi vua was we were what when where which while who whose why will with within would
xin you your yes yeu truoc khac can could should have has had about also than some more most very too
untitled conversation hoi nua thoi xong duong uh um oi ay nhat ngay tuan thang nam
""".split())

# Pronouns and prefixes that are half of many real words: "anh cuoi", "ca phe".
_SEMI = frozenset("anh ban ca chi con may bang tieng nha nguoi".split())

# Words any business or any chat uses, so sharing them says nothing.
_GENERIC = frozenset("""
khach hang gia tien don san pham dich vu shop quan cong ty nhan vien viet bai cau loi an cho la co ma qua dau so nen
doc tim tom lap ke hoach cao danh sach mau tin hop dong dung y tuong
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
tra loi|sua loi|viet bai|ke hoach|bao cao|dich vu|hang ngay|san pham|sua chua
""".strip().replace("\n", "|").split("|")
)

# Accent-free shape of one Vietnamese syllable; anything else is a whole word by itself.
_SYLLABLE = re.compile(
    r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?[aeiouy]{1,3}(?:ch|ng|nh|[cmnpt])?"
)
_CJK = "\u3040-\u30ff\u3400-\u9fff"
_WORD = re.compile(rf"[{_CJK}]|[^\W_{_CJK}]+")
_SOFT_GAP = re.compile(r"[\s\-_'\u2019]*")
_HIDDEN = re.compile(r"```.*?(?:```|\Z)|<!--.*?(?:-->|\Z)", re.S)
_URL = re.compile(r"https?://(?:www\.)?([^\s/?#.]+)\S*", re.I)

_PLAIN, _COMMON, _SYL, _WHOLE = range(4)   # says nothing, everyday, syllable, whole word
_WORTH = (0.0, 0.0, HALF, 1.0)


class _Tok(NamedTuple):
    key: str      # accent-free, lower case, singular
    marks: str    # accents it was typed with; empty matches anything
    raw: str
    kind: int
    joined: bool  # no punctuation between this word and the previous one


class _Phrase(NamedTuple):
    toks: tuple[_Tok, ...]
    value: float


def as_text(value: Any) -> str:
    return value if isinstance(value, str) else ""


@lru_cache(maxsize=8192)
def _word(raw: str) -> tuple[str, str, int]:
    letters = unicodedata.normalize("NFD", raw.lower())
    key = "".join(c for c in letters if not unicodedata.combining(c)).replace("\u0111", "d")
    # Sorted, so both ways of placing a tone (on the o or the a of "hoa") agree.
    marks = "".join(sorted(c for c in letters if unicodedata.combining(c) or c == "\u0111"))
    if key in _STOP or key.isdigit() or (len(key) == 1 and key.isascii()):
        return key, marks, _PLAIN
    if _SYLLABLE.fullmatch(key):
        return key, marks, _COMMON if key in _GENERIC else _SYL
    # English plurals; "class" and "status" stay as they are.
    key = re.sub(r"(?<=\w\w)(?:ies$|(?<=ss|ch|sh)es$|(?<=[^su])s$)", lambda m: "y" * (m[0] == "ies"), key)
    return key, marks, _COMMON if key in _GENERIC else _WHOLE


def _tokens(text: str) -> tuple[_Tok, ...]:
    """Words of a text. Code, hidden comments and all of a link but its site are left out."""
    text = _URL.sub(r" . \1 . ", _HIDDEN.sub(" . ", unicodedata.normalize("NFC", text)))
    out, last = [], 0
    for match in _WORD.finditer(text):
        key, marks, kind = _word(match.group())
        joined = bool(out) and _SOFT_GAP.fullmatch(text, last, match.start()) is not None
        out.append(_Tok(key, marks, match.group(), kind, joined))
        last = match.end()
    return tuple(out)


def _agree(a: Iterable[str], b: Iterable[str]) -> bool:
    return all(not x or not y or x == y for x, y in zip(a, b))


def _compounds(toks: tuple[_Tok, ...]) -> list[bool]:
    """For each word, whether it ends an everyday compound such as "khach hang"."""
    return [False] + [(a.key, b.key) in _GENERIC_PAIRS for a, b in zip(toks, toks[1:])]


def _topics(toks: tuple[_Tok, ...]) -> Iterable[tuple[tuple[str, ...], tuple[str, ...], float, int]]:
    """Yield (keys, marks, value, position): whole words, and runs of two or three syllables."""
    ends = _compounds(toks)
    for i, tok in enumerate(toks):
        if tok.kind == _WHOLE:
            yield (tok.key,), (tok.marks,), 1.0, i
            continue
        if not tok.joined or toks[i - 1].kind == _WHOLE:
            continue
        prev = toks[i - 1]
        if not (ends[i] or _PLAIN in (prev.kind, tok.kind) or prev.key in _SEMI and tok.key in _SEMI):
            value = _WORTH[prev.kind] + _WORTH[tok.kind]
            if value:
                yield (prev.key, tok.key), (prev.marks, tok.marks), value, i - 1
        if prev.joined and toks[i - 2].kind != _WHOLE:
            first = toks[i - 2]
            value = (_WORTH[first.kind] * (not ends[i - 1]) + _WORTH[tok.kind] * (not ends[i])
                     + _WORTH[prev.kind] * (not ends[i - 1] and not ends[i]))
            if value >= ASK:
                yield (first.key, prev.key, tok.key), (first.marks, prev.marks, tok.marks), value, i - 2


@lru_cache(maxsize=4096)
def _source(text: str) -> frozenset:
    """Topic words of one project text. Keyed by the text itself, so never stale."""
    return frozenset((keys, marks) for keys, marks, _, _ in _topics(_tokens(text)))


def _name(name: str) -> _Phrase:
    toks = _tokens(name)
    lead = " ".join(t.key for t in toks[:2])
    toks = toks[2 if lead == "du an" else 1 if lead.startswith("project ") else 0:] or toks
    ends = _compounds(toks) + [False]
    dull = all(t.kind < _SYL or ends[i] or ends[i + 1] for i, t in enumerate(toks))
    if len(toks) > 1:
        return _Phrase(toks, ASK if dull else len(toks))
    # One syllable or everyday word turns up everywhere, so alone it stays below a question.
    lone = [ASK if t.kind == _WHOLE or len(t.key) > 2 and t.key.isdigit() else HALF * (t.key not in _STOP)
            for t in toks]
    return _Phrase(toks, sum(lone))


_TERM_SPLIT = re.compile(
    r"[,;|\n/:=()\"\u201c\u201d]|\s-\s|\s(?:l\u00e0|la|is|means|ngh\u0129a l\u00e0)\s", re.I)


def _terms(text: str, by_owner: bool) -> Iterable[_Phrase]:
    """A term note may be the bare term, a list of terms, or "term: meaning"."""
    text = unicodedata.normalize("NFC", text)
    for piece in {text, *_TERM_SPLIT.split(text)}:
        toks = _tokens(piece)
        if any(t.key not in _STOP for t in toks):
            yield _Phrase(toks, min(TERM_CAP, len(toks)) if by_owner else ASK)


def _dicts(value: Any) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, (list, tuple)) else []


def _join(record: dict, *fields: str) -> str:
    return "\n. ".join(as_text(record.get(f)) for f in fields)


class _Profile:
    def __init__(self, project: dict, chats: list[dict]):
        self.pid, self.title = as_text(project.get("id")), as_text(project.get("name"))
        self.name = _name(self.title)
        self.phrases = [self.name]
        owner, machine = [self.title, as_text(project.get("instructions"))], []
        for note in _dicts(project.get("notes")):
            by_owner, text = note.get("source") != "naota", as_text(note.get("text"))
            (owner if by_owner else machine).append(text)
            if note.get("kind") == "term":
                self.phrases += _terms(text, by_owner)
        for item in _dicts(project.get("files")):
            owner.append(re.sub(r"\.\w+$", "", as_text(item.get("name"))))
            owner.append(as_text(item.get("description")))
        owner += [_join(item, "label", "url", "description") for item in _dicts(project.get("links"))]
        repos = project.get("repos")
        for item in repos if isinstance(repos, (list, tuple)) else []:
            if isinstance(item, dict):
                item = item.get("name") or item.get("full_name") or item.get("url")
            owner.append(as_text(item).rstrip("/").rsplit("/", 1)[-1].removesuffix(".git"))
        machine += [_join(chat, "title", "preview") for chat in chats]

        self.marks, seen_in = defaultdict(set), Counter()
        for texts, weight in ((owner, 1.0), (machine, HALF)):
            for text in filter(None, texts):
                topics = _source(text)
                seen_in.update(dict.fromkeys((keys for keys, _ in topics), weight))
                for keys, marks in topics:
                    self.marks[keys].add(marks)
        # Once in an earlier chat may be a coincidence; twice, or three words in a row, is not.
        self.weight = {k: ASK if len(k) == 3 else min(ASK, n) for k, n in seen_in.items()}


@dataclass(frozen=True)
class Verdict:
    project_id: str
    project_name: str
    level: str
    strength: float           # in words, for ordering
    words: tuple[str, ...]    # phrases of the chat that matched

    @property
    def score(self) -> int:
        """10 per matching word: 10 is worth a question, 30 is enough to file."""
        return round(10 * self.strength)


class ChatText:
    """The words of one chat, ready to be compared with projects."""

    def __init__(self, title: Any, messages: Iterable[Any]):
        said = [t for t in map(as_text, messages) if t.strip()][:OWNER_MESSAGES]
        # Hidden parts go first, or a long code block would push the question out of reach.
        said = [_HIDDEN.sub(" . ", t)[:MESSAGE_CHARS] for t in said]
        self.toks = _tokens("\n. ".join([as_text(title), *said]))
        self.telling = {t.key for t in self.toks if t.kind >= _SYL}
        self.topics = list(_topics(self.toks))

    def __bool__(self) -> bool:
        return bool(self.toks)

    def has(self, phrase: _Phrase, at: int) -> bool:
        there = self.toks[at:at + len(phrase.toks)]
        return len(there) == len(phrase.toks) and all(
            a.key == b.key and _agree((a.marks,), (b.marks,)) and (n == 0 or a.joined or not b.joined)
            for n, (a, b) in enumerate(zip(there, phrase.toks)))


class ProjectIndex:
    """Profiles of one brain's projects. Never mix brains in one index."""

    def __init__(self, projects: Iterable[tuple[dict, list[dict]]]):
        # Sorted, so the order the store returns projects in cannot change an answer.
        self.profiles = sorted((_Profile(*pair) for pair in projects), key=lambda p: p.pid)
        # Looked up from the chat's side: most projects share nothing with most chats.
        self.phrases, self.topics = defaultdict(list), defaultdict(list)
        for profile in self.profiles:
            for phrase in profile.phrases:
                if phrase.toks:
                    self.phrases[tuple(t.key for t in phrase.toks[:2])].append((profile, phrase))
            for keys, weight in profile.weight.items():
                self.topics[keys].append((profile, weight))

    def judge(self, chat: ChatText) -> Verdict | None:
        """The best project for this chat, or None when nobody would think of one."""
        words = [t.key for t in chat.toks]
        phrases = [(profile, phrase, at) for at in range(len(words)) for size in (1, 2)
                   for profile, phrase in self.phrases.get(tuple(words[at:at + size]), ())
                   if at + size <= len(words) and chat.has(phrase, at)]
        spans = [(at, at + len(phrase.toks)) for profile, phrase, at in phrases if phrase is profile.name]

        def free(at: int, size: int) -> bool:
            # "Shop Ao" inside a mention of "Shop Ao Cuoi" says nothing about "Shop Ao".
            return not any(start <= at and at + size <= end and size < end - start for start, end in spans)

        found = defaultdict(list)   # profile -> (value, is a name or term, keys, position)
        for profile, phrase, at in phrases:
            if free(at, len(phrase.toks)):
                before = " ".join(t.key for t in chat.toks[max(0, at - 2):at])
                told = phrase is profile.name and before.endswith(("du an", "project"))
                found[profile].append((max(phrase.value, ASK * told), True, tuple(t.key for t in phrase.toks), at))
        for keys, marks, value, at in chat.topics:
            owners = self.topics.get(keys, ())
            for profile, weight in owners:
                if free(at, len(keys)) and any(_agree(marks, own) for own in profile.marks[keys]):
                    found[profile].append((value * weight / len(owners), False, keys, at))

        ranked = sorted((self._weigh(chat, matches) + (profile,) for profile, matches in found.items()),
                        key=lambda r: (-r[0], r[3].pid))
        if not ranked or ranked[0][0] < ASK:
            return None
        points, named, taken, profile = ranked[0]
        alone = len(ranked) == 1 or ranked[1][0] < ASK
        level = SURE if points >= FILE and named >= ASK and alone else MAYBE
        return Verdict(profile.pid, profile.title, level, points, self._words(chat, taken))

    @staticmethod
    def _weigh(chat: ChatText, found: list) -> tuple[float, float, dict[int, float]]:
        """(points, the part from names and terms, chat positions used with their value)."""
        # Strongest first, and no word of the chat counts twice.
        found.sort(key=lambda f: (-f[0], not f[1], -len(f[2]), f[3]))
        used: set[str] = set()
        taken: dict[int, float] = {}
        points = {True: 0.0, False: 0.0}
        for value, is_name, keys, at in found:
            gain = value * len(set(keys) - used) / len(set(keys))
            if gain:
                points[is_name] += gain
                used.update(keys)
                for i in range(at, at + len(keys)):
                    taken.setdefault(i, value)
        cover = len(used & chat.telling) / max(1, len(chat.telling))
        total = points[True] + points[False] * min(1.0, cover / FULL_COVER)
        return round(total, 6), points[True], taken

    @staticmethod
    def _words(chat: ChatText, taken: dict[int, float]) -> tuple[str, ...]:
        """Join neighbouring matches into phrases a person can read, strongest first."""
        runs: list[list[int]] = []
        for i in sorted(taken):
            if runs and runs[-1][-1] == i - 1 and chat.toks[i].joined:
                runs[-1].append(i)
            else:
                runs.append([i])
        runs.sort(key=lambda run: -max(taken[i] for i in run))
        return tuple(" ".join(chat.toks[i].raw for i in run) for run in runs[:REASON_PHRASES])
