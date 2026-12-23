"""Text helpers: accent folding, word splitting, safe clipping."""
import os
import re
import unicodedata

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_WORD = re.compile(r"[a-z0-9]+")
_RAW = re.compile(r"[^\W_]+")
_LETTER = re.compile(r"[^\W_]")
_ROW_END = re.compile("[\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]")       # what str.splitlines() breaks at
KEY_FORM = 12        # the most characters one character of a key takes when written; see quyet-dinh.md
_ES_ENDINGS = ("ses", "xes", "zes", "ches", "shes")
_ENDINGS = ("ation", "ating", "ated", "ate", "ing", "ment", "ion", "ed", "al")
# What may stay when an ending goes: not "th"(ing), "ne"(ed). Both patterns name the first vowel: words may be 8,000 long.
_BASE = re.compile(r"[^aeiouy]*[aeiouy].*[^aeio]")
_DOUBLED = re.compile(r"(?<=[a-z][a-z])([^aeiou])\1$")
_SILENT_E = re.compile(r"(?<=[^aeio])e$")
_LOOSE_E = re.compile(r"^([^aeiouy]*[aeiouy].*(?:[sxz]|[cs]h))e$")        # many of 'purchase' or of 'purchas'?
_FINAL_Y = re.compile(r"(?<=[^aeiou])y$")
_LOGIN = re.compile(r"^((?:[A-Za-z][A-Za-z0-9+.-]*:)?//)[^/?#]*@")
_FILLERS = frozenset("""
    a an the this that these those it its i me my we our us you your he him his she her they their
    am is are was were be been being do does did have has had can could will would shall should may might must
    want need like please help let tell just also there here some any all as if then than so but and or because
    of to in on at by for from with without into about how what which who whom whose when where why
    s t d m ll re ve not yet still since
    tôi muốn mình em cho của với này đó kia thì là mà làm sao thế nào như để được cách hãy giúp xin nhờ cần và
    hoặc các những một mọi có không ở trong theo từ đi nhé ạ gì bị đã đang sẽ cái việc bằng về tại rồi nữa phải nếu khi vì
    toi muon minh voi nay nhung duoc giup lam sao nao cac mot""".split())


WHOLE = "\0all"          # stands in a question for "the whole list of"; no map has this word


def fold(text) -> str:
    """Lower-case and strip Vietnamese accents so 'Khách' equals 'khach'."""
    plain = str(text)
    if not plain.isascii():
        plain = "".join(ch for ch in unicodedata.normalize("NFD", plain) if not unicodedata.combining(ch))
    return plain.replace("\u0111", "d").replace("\u0110", "D").lower()


def stem(word: str) -> str:
    """Make singular and plural meet; applied to both query and map."""
    if word.endswith("ies") and len(word) > len("ies"):
        return word[: -len("ies")] + "y"
    if word.endswith(_ES_ENDINGS):
        return word[: -len("es")]
    if word.endswith("s") and (not word.endswith("ss") or word.endswith("sss")) and len(word) > len("s"):
        return word[: -len("s")]
    return _LOOSE_E.sub(r"\1", word) if word.endswith("e") else word


def root(word: str) -> str:
    """An English word without its ending: deleted, deleting, deletion and delete meet."""
    for ending in _ENDINGS if word.endswith(_ENDINGS) else ():
        rest = word[: -len(ending)]
        if word.endswith(ending) and _BASE.fullmatch(rest):
            word = rest
            break
    word = _DOUBLED.sub(r"\1", word) if word[-2:-1] == word[-1:] else word       # cancell(ed), shipp(ing); not 'add'
    if word.endswith(("e", "y")) and _BASE.match(word):
        word = _FINAL_Y.sub("i", _SILENT_E.sub("", word))
    return word


# Verbs that ask for the same operation, under the word the matching HTTP method gets in the index.
_SAME = {root(word): root(name) for name, others in {
    "delete": "remove erase destroy xoa", "create": "add insert tao them", "update": "edit modify change sua",
    "get": "show view fetch read xem"}.items() for word in others.split()}
ACTIONS = frozenset(_SAME.values()) | {root("list")}


def meaning(word: str) -> str:
    """One name for words of the same root or the same request; applied to both query and map."""
    base = root(word)
    return _SAME.get(base, base)


# What the words of a question do. Vietnamese pairs are written without accents.
_READS = frozenset("get show view fetch see read find display give retrieve xem lay".split())
_EVERY = frozenset("all every each any which what everything anything mọi các những cac nhung mấy hết het gì gi".split())
_WHEN = frozenset("new newest latest recent recently oldest last next today yesterday tonight week month year".split())
# Said without one of these before it, a Vietnamese name may mean one thing or many: a time or a state says many.
_WHEN_VI = frozenset("hom ngay tuan thang nam moi cu chua dang da bi duoc sap xep".split())
_PAIRS = {("tat", "ca"): "all", ("toan", "bo"): "all", ("liet", "ke"): "all", ("danh", "sach"): "list", ("moi", "thu"): "all",
          ("bao", "nhieu"): "all", ("how", "many"): "all", ("chi", "tiet"): "one"}
_ONE = frozenset("this that a an one about the of một mot về".split())
_THIS = frozenset("này nay đó kia ấy".split())       # follow the name they point at
_TOLD = frozenset("duoc bi da vua".split())          # 'được tạo': what follows has happened, nobody asks for it


def words(text, trim=stem) -> list:
    """Search words: camelCase split, accents folded, plurals trimmed (by a `stem` that remembers, for a whole map)."""
    return [trim(w) for w in _WORD.findall(fold(_CAMEL.sub(" ", str(text))))]


def _paired(raw: list, is_name) -> list:
    """(word as typed, folded, its job): a Vietnamese pair such as 'tất cả' does its job with its first word."""
    out, bare = [], [fold(w) for w in raw]
    for i, word in enumerate(raw):
        low, job = word.lower(), _PAIRS.get(tuple(bare[i:i + 2]))
        if out and out[-1][2] in _PAIRS.values() and tuple(bare[i - 1:i + 1]) in _PAIRS:
            job = "rest"
        elif not job:
            job = ("read" if bare[i] in _READS else "all" if low in _EVERY
                   else "list" if low == "list" and not (i and is_name(stem(bare[i - 1])))
                   else "filler" if low in _FILLERS else "when" if bare[i] in _WHEN | _WHEN_VI else "")
        out.append((low, bare[i], job))
    return out


def action_free(text) -> tuple:
    """The words of a path segment that name data: none for 'create', 'order' for 'getOrders'."""
    raw = _WORD.findall(fold(_CAMEL.sub(" ", text)))
    return tuple(stem(w) for w in raw if root(w) not in ACTIONS)


def name_places(text, names) -> dict:
    """Names said in full, every word in its order -> where. The longest wins: 'purchase order' is no 'order'.
    A name of one word is not found in a filler: 'the' is no 'thẻ'."""
    raw = _RAW.findall(_CAMEL.sub(" ", unicodedata.normalize("NFC", str(text))))
    bare, sizes, found, at = [stem(fold(w)) for w in raw], sorted(set(map(len, names)), reverse=True), {}, 0
    while at < len(raw):
        size = next((n for n in sizes if tuple(bare[at:at + n]) in names
                     and (n > 1 or raw[at].lower() not in _FILLERS)), 0)
        if size:
            found.setdefault(tuple(bare[at:at + size]), at)
        at += size or 1
    return found


def nouns_of(text) -> list:                              # 'Danh sách lịch khám' is about 'lich' and 'kham'
    return [stem(bare) for _, bare, job in _paired(_RAW.findall(str(text)), lambda before: True) if not job]


def asked_words(query, nouns=frozenset(), verbs=frozenset(), is_name=lambda before: False) -> tuple:
    """(words of a question without those that only make it a sentence, the same when it wants to see many or none).
    Fillers are recognised with their accents: 'của' is one, the 'cửa' of 'cửa hàng' is not. The map tells the nouns
    of what it can show, the verbs of what it can do, and with is_name(word) whether it calls something '<word> list'."""
    raw = _RAW.findall(_CAMEL.sub(" ", unicodedata.normalize("NFC", str(query))))
    kept = [w for w in raw if w.lower() not in _FILLERS]
    usual = list(dict.fromkeys(words(" ".join(kept or raw))))
    rest = _many_of(_paired(raw, is_name), nouns, verbs)
    return usual, [WHOLE, *dict.fromkeys(rest)] if rest else []


def _many_of(said: list, nouns, verbs) -> list:
    """What a question wants to see many of, in its words, the most telling first; empty when it is about one
    thing or asks to do something. Only then may a verb be a filter: 'orders created today' creates nothing."""
    named = [not job and stem(bare) in nouns for _, bare, job in said] + [False]
    names = [(i, named.index(False, i)) for i, yes in enumerate(named) if yes and not (i and named[i - 1])]    # 'lịch khám' is one
    said = said + [("", "", "")]                         # so that every name has a word after it
    timed = [name for name in names[:1] if said[name[1]][0] not in _THIS and any(
        bare in _WHEN_VI and job in ("when", "filler") for _, bare, job in said)]
    start, end = next((name for name in names if _opened(said, *name)), (timed or [(0, 0)])[0])
    for i, (_, bare, job) in enumerate(said[:start]):
        if job in ("read", "all", "list"):
            break
        told = i and said[i - 1][1] in _TOLD or bare.endswith("ed") and root(bare) != bare       # 'created': it has happened
        if not told and (meaning(stem(bare)) in ACTIONS or not job and stem(bare) in verbs):
            return []
    return [stem(bare) for _, bare, _ in said[start:end]] + [stem(bare) for i, (_, bare, job) in enumerate(said) if (
        end and bare and not start <= i < end and job in ("", "when"))]


def _opened(said: list, start: int, end: int) -> bool:
    """Whether a name stands for many: by its form, by what follows it, or by what leads up to it."""
    before = [job for low, _, job in said[:start] if job in ("read", "all", "list") or low in _ONE]
    return (any(bare.endswith("s") and stem(bare) != bare and not bare.endswith(("us", "is")) for _, bare, _ in said[start:end])
            or said[end][1] == "nao" or said[end][2] == "list" or before[-1:] in (["all"], ["list"]))


def text_of(value) -> str:
    """Strangers write the spec: accept numbers as text, drop containers."""
    return "" if isinstance(value, (bool, dict, list)) or value is None else str(value)


def clip(value, limit: int) -> str:
    return text_of(value).strip()[:limit]


def line(value, limit: int) -> str:
    """Free text squeezed onto one line; splits off no more words than can be kept."""
    return " ".join(text_of(value).split(None, limit))[:limit]


def first_line(value, limit: int) -> str:
    """The first line that says something, squeezed; millions of blank lines before it are jumped over."""
    text = text_of(value)
    found = _LETTER.search(text)
    if not found:
        return ""
    start = max(text.rfind(end, 0, found.start()) for end in _ROW_END.pattern[1:-1]) + 1
    stop = _ROW_END.search(text, found.start())
    return line(text[start:stop.start() if stop else len(text)], limit)


class Cutter:
    """Cuts texts to `limit` characters. A long text that thousands of operations share is worked on once,
    and a key lying across the cut goes as a whole: `hide` cannot recognise the piece that would stay."""

    def __init__(self, limit: int, hide=None, longest_key: int = 0):
        self.limit, self.hide = limit, hide
        self.reach = limit + (longest_key * KEY_FORM if hide else 0)
        self.done = {}

    def __call__(self, shape, value) -> str:
        """shape is clip, line or first_line."""
        text = text_of(value)
        if len(text) <= self.limit:
            return shape(text, self.limit)
        if (shape, text) not in self.done:           # Python hashes a text once and finds the same object at once
            self.done[shape, text] = self._cut(shape(text, self.reach))
        return self.done[shape, text]

    def _cut(self, text: str) -> str:
        kept = text[:self.limit]
        if len(text) <= self.limit or not self.hide:
            return kept
        short, long = self.hide(kept), self.hide(text)
        if long.startswith(short):
            return kept
        return (os.path.commonprefix([short, long]) + "***")[:self.limit]


def without_login(url: str) -> str:
    """An address without its 'name:password@' part."""
    return _LOGIN.sub(r"\1", url)


def plain(value) -> str:
    """A stored or typed text field, trimmed; anything else counts as empty."""
    return value.strip() if isinstance(value, str) else ""


def as_dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def as_list(value) -> list:
    return value if isinstance(value, list) else []
