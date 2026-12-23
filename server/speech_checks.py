"""May a model's rewriting replace what the owner said? Decided by code, never by trusting the model."""
import difflib
import re
import unicodedata

from speech_sounds import is_protected, is_syllable, spelling_key, strip_marks

_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_NUMBER = re.compile(r"(?P<minus>(?<![\w.,/:])[-−]|(?<!\w)(?:âm|minus)\s+)?(?P<digits>\d+(?:[.,:/h]\d+)*)"
                     r"(?P<percent>\s*(?:%|phần trăm|percent))?", re.IGNORECASE)
_NEGATIVE = {spelling_key(w) for w in "không khong chẳng chả chưa đừng chớ no not never none cannot without".split()}
_VI_NUMBERS = {spelling_key(a): b for a, b in zip(
    "một hai ba bốn năm sáu bảy tám chín mười mươi trăm nghìn ngàn triệu tỷ tỉ".split(),
    "1 2 3 4 5 6 7 8 9 10 x10 x100 k k tr ty ty".split())}
_NUMBER_WORDS = set(_VI_NUMBERS) | {spelling_key(w) for w in (
    "mốt lăm tư rưỡi nửa vài chục tá one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand "
    "million billion half dozen percent").split()}
_OPPOSITES = [tuple(map(spelling_key, pair.split())) for pair in (
    "bật tắt", "mở đóng", "thêm bớt", "tăng giảm", "mua bán", "trước sau", "gửi huỷ", "on off", "open close",
    "add remove", "increase decrease", "buy sell", "before after", "send cancel")]
_ASKING = {spelling_key(w) for w in "gì đâu sao mấy nhiêu".split()}
# Unmarked words that are Vietnamese and not English: how a short plain sentence gives itself away.
VI_PLAIN = set("anh em cho xem mai hai ba nha nhe khi trong ngay cao khong nay thu tu nghe ghi mua theo minh sang vui ta "
                "tin giao nhau thi nhanh sao vay chi cung hay thay ra len qua bao tay kia voi cua mang".split())
EN_GLUE = set("the a an to is are was were be of for with and or in on at this that it you we they he she my your our please "
               "will would can could should have has had do does did not from by as if but so i me him her them".split())
_VI_MARKS = re.compile("[đ\u0300\u0301\u0302\u0303\u0306\u0309\u031b\u0323]")

LENGTH_LOW, LENGTH_HIGH = .5, 1.2
LENGTH_SLACK = 12  # one word heard short may be the longest built-in name and a full stop
OWN_WORDS_MIN = .33
STUTTER_WORDS = 4
VIETNAMESE_MIN = .3


def _words(text):
    return _WORD.findall(unicodedata.normalize("NFC", text))


def is_vietnamese(text):
    """By its words, not its marks alone: an English sentence may hold a Vietnamese name."""
    words, vi, glue = _words(text), 0, 0
    counted = [w for i, w in enumerate(words) if i == 0 or not w[0].isupper()] or words
    for word in map(str.lower, counted):
        marked = _VI_MARKS.search(unicodedata.normalize("NFD", word))
        vi += bool((marked or word in VI_PLAIN) and is_syllable(strip_marks(word)))
        glue += word in EN_GLUE
    return vi > glue and vi >= VIETNAMESE_MIN * len(counted)


def drop_repeats(text):
    """The words with stutters removed: 'không không gửi' -> ['không', 'gửi']. Up to STUTTER_WORDS at a time."""
    words = [w for w in re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.casefold())]
    for size in range(1, STUTTER_WORDS + 1):
        kept = []
        for word in words:
            kept.append(word)
            while len(kept) >= 2 * size and kept[-size:] == kept[-2 * size:-size]:
                del kept[-size:]
        words = kept
    return words


def numbers(text):
    """Numbers written in digits, each as (minus, digits around the decimal sign, percent)."""
    found = []
    for m in _NUMBER.finditer(text):
        digits = m["digits"]
        if re.fullmatch(r"\d{1,3}(?:([.,]))\d{3}(?:\1\d{3})*", digits):
            digits = re.sub(r"[.,]", "", digits)  # 1.000.000 and 1000000 are one number
        parts = re.split(r"[:/h]", digits)  # 9h30, 9:30 and "9 giờ 30" say the same
        for i, part in enumerate(parts):
            found.append((bool(m["minus"]) and i == 0, tuple(re.split(r"[.,]", part)),
                          bool(m["percent"]) and i == len(parts) - 1))
    return found


def _is_subsequence(short, long):
    rest = iter(long)
    return all(item in rest for item in short)


def _loses(source, result):
    """Is a negation, a number or the direction of an order gone or turned around?"""
    src_words, out_words = ([spelling_key(w) for w in drop_repeats(t)] for t in (source, result))

    def negatives(words):
        return sum(w in _NEGATIVE or w.endswith("n't") for w in words)
    if negatives(out_words) < negatives(src_words):
        return True
    src, out = numbers(source), numbers(result)
    if not _is_subsequence(src, out):
        # A number said twice may be written once, except inside a longer run such as a phone number.
        once = [n for i, n in enumerate(src) if i == 0 or n != src[i - 1]]
        if len(src) > 2 or not _is_subsequence(once, out):
            return True
    if any(n not in src for n in out) and _NUMBER_WORDS.isdisjoint(src_words):
        return True
    if is_vietnamese(result) and not any(n not in src for n in out):
        said, kept = ([_VI_NUMBERS[w] for w in words if w in _VI_NUMBERS] for words in (src_words, out_words))
        if not _is_subsequence(said, kept):
            return True
    return any((a in src_words) > (b in src_words) and (b in out_words) > (a in out_words)
               for pair in _OPPOSITES for a, b in (pair, pair[::-1]))


def acceptable(source, result):
    """'' when result may stand in for source, else a short reason for the log."""
    if not result.strip():
        return "empty"
    said, wrote = len(" ".join(drop_repeats(source))), len(" ".join(result.split()))
    if wrote < LENGTH_LOW * said or wrote > LENGTH_HIGH * said + LENGTH_SLACK:
        return "length"
    vietnamese = is_vietnamese(result)
    if vietnamese and not is_vietnamese(source):
        return "language"
    if _loses(source, result):
        return "meaning"
    if vietnamese:
        src, out = (set(strip_marks(w) for w in drop_repeats(t)) for t in (source, result))
        if len(src & out) < OWN_WORDS_MIN * len(out):
            return "answered"
        asked, kept = ({spelling_key(w) for w in _words(t)} & _ASKING for t in (source, result))
        if asked and not kept and "?" not in result:
            return "answered"
    return ""


def splice_words(source, result, most):
    """source with only the words the model replaced put in; None when it changed more than `most` words.

    Everything else, down to the last space, stays the owner's by construction.
    """
    spot = re.compile(r"[^\W_]+(?:['’.][^\W_]+)*")
    old = [(m.start(), m.end(), m.group()) for m in spot.finditer(source)]
    new = [(m.start(), m.end(), m.group()) for m in spot.finditer(result)]
    matcher = difflib.SequenceMatcher(None, [w[2].casefold() for w in old], [w[2].casefold() for w in new], False)
    edits = [op for op in matcher.get_opcodes() if op[0] != "equal"]
    if sum(max(b - a, d - c) for _, a, b, c, d in edits) > most:
        return None
    for tag, a, b, c, d in reversed(edits):
        touched = [w[2] for w in old[a:b] + new[c:d]]
        if tag == "replace" and not any(is_protected(w) or any(ch.isdigit() for ch in w) for w in touched):
            source = source[:old[a][0]] + result[new[c][0]:new[d - 1][1]] + source[old[b - 1][1]:]
    return source
