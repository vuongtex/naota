"""How words sound to a Vietnamese ear, and which words must never be changed.

Vietnamese spelling and English spelling are both brought to one coarse string of sounds, where
tones and the pairs people mix up (d/gi, s/x, tr/ch) are already the same letter. Two strings are
then compared with an edit distance in which vowels and commonly confused consonants cost little.
"""
import re
import unicodedata
from functools import lru_cache

_TONES = "\u0300\u0301\u0303\u0309\u0323"
VOWELS = "aeiou"
SYLLABLES = 8192  # Vietnamese writes some seven thousand: a cache of this size holds them all
# Price of hearing one sound for another, or of losing one; anything unlisted costs a full 1.
SOUND_SLIP = .2
SOUND_CLOSE = .3
SOUND_LOOSE = .4
_COST = {pair: price for price, pairs in (
    (SOUND_SLIP, "ln dr nN ou ei ae"), (SOUND_CLOSE, "mn mN bp gk dt dv fv ao eo iu"),
    (SOUND_LOOSE, "kt pt kp Cs Ct Cd hk ai au io eu")) for a, b in pairs.split() for pair in ((a, b), (b, a))}
_VOWEL_WEIGHT = .5
_MISMATCH = .7
_LETTER_NAMES = dict(zip("abcdefghijklmnopqrstuvwxyz", (
    "ei bi si di i ep di ech ai dei kei eo em en o pi kiu a et ti iu vi dapliu ich uai det").split()))

_SPELLINGS = [(re.compile(pattern), sound) for pattern, sound in (
    (r"ge$", "d"), (r"ce$", "s"), (r"er$", "o"), (r"(?<=[^aeiou])e$", ""), (r"tion$", "sun"), (r"ph", "f"), (r"^wh|w", "u"), (r"tch|tr|ch", "C"), (r"sh", "s"),
    (r"th", "t"), (r"ck", "k"), (r"ngh|ng", "N"), (r"nh", "n"), (r"gh", "G"), (r"kh", "k"), (r"qu", "ku"),
    (r"ee|ea", "i"), (r"oo", "u"), (r"gi(?=[aeou])", "d"), (r"g(?=[ei])|[jz]", "d"), (r"c(?=[ei])", "s"),
    (r"[cq]", "k"), (r"^x", "s"), (r"x", "ks"), (r"y", "i"), (r"G", "g"))]
_HARD_G = re.compile(r"\bg(?=[ei][tfgkv]|e[ae][rk])", re.IGNORECASE)
_SYLLABLE = re.compile(r"(?:ngh|ng|nh|gh|gi|kh|ph|th|tr|ch|qu|[bcdghklmnprstvx])?[aeiouy]{1,3}(?:ng|nh|ch|[cmnpt])?")

PROTECTED_WORDS = """
không chẳng chả chưa đừng chớ bật tắt mở đóng dừng xoá huỷ gửi chuyển đặt mua bán đọc ghi lưu sửa xong thêm bớt
tăng giảm chỉ trừ trước sau một hai ba bốn năm sáu bảy tám chín mười mươi mốt lăm tư trăm nghìn ngàn triệu tỷ tỉ vạn
rưỡi nửa vài đồng đô hủy xóa ngưng ngừng hoãn duyệt trả thanh toán nộp rút
no not never none don't dont doesn't didn't won't can't cannot isn't aren't wasn't shouldn't without on off open close
stop start pause delete remove cancel send transfer move order buy sell read write save edit done add plus minus increase
decrease only except before after pay approve zero one two three four five six seven eight nine ten eleven twelve
twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion half dong dollar dollars usd vnd
percent phần""".split()


def is_syllable(bare):
    """Could this mark-free word be written as one Vietnamese syllable?"""
    return bool(_SYLLABLE.fullmatch(bare))


def strip_marks(text):
    """Vietnamese text without any mark: 'Đặt hàng' -> 'Dat hang'. Length in letters is kept."""
    bare = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return bare.replace("đ", "d").replace("Đ", "D")


@lru_cache(maxsize=SYLLABLES)
def spelling_key(word):
    """One key for all ways to write the same word: case, joined or loose marks, 'xoá' or 'xóa'."""
    loose = unicodedata.normalize("NFD", word.casefold().replace("’", "'"))
    tones = "".join(c for c in loose if c in _TONES)
    return unicodedata.normalize("NFC", "".join(c for c in loose if c not in _TONES)) + tones


_PROTECTED = {spelling_key(w) for w in PROTECTED_WORDS}
# Typed or heard without marks: only the ones that hardly ever are another word or part of a name.
_PROTECTED |= set("khong chua dung huy xoa gui chuyen dat doc luu sua trieu nghin ngan tram muoi".split())


def is_protected(word):
    """Negations, commands, numbers and money words: nothing may ever replace or absorb them."""
    return spelling_key(word.strip()) in _PROTECTED


@lru_cache(maxsize=SYLLABLES)
def _word_sounds(word):
    bare = strip_marks(word.casefold())
    # 'gờ', 'cờ', 'đờ': how a Vietnamese speaker says a lone consonant, as in 'gờ rốc' for Grok.
    lone = spelling_key(word)
    if len(lone) > 2 and lone.endswith("ơ\u0300") and bare[:-1].strip("aeiouy") == bare[:-1]:
        bare = bare[:-1]
    elif len(bare) < 4 or bare != word.casefold() or is_syllable(bare):
        if bare != word.casefold() and bare.endswith("ch"):
            bare = bare[:-2] + "k"  # 'xích' ends like 'seek'
        bare += "\0"  # not English: a final 'e' is spoken
    for pattern, sound in _SPELLINGS:
        bare = pattern.sub(sound, bare)
    return "".join(c for c in bare if c.isalnum())


def sounds(text):
    """The coarse sounds of a word or phrase; a sound repeated in a row counts once."""
    joined = "".join(_word_sounds(w) for w in re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text)))
    return re.sub(r"(.)\1+", r"\1", joined)


@lru_cache(maxsize=SYLLABLES)
def spoken_forms(term):
    """The sound strings a written name may have: as spelled, and with its capitals read letter by letter."""
    parts = re.findall(r"[A-ZĐ]{2,}(?![a-zà-ỹ])|[A-ZĐ]?[^\WA-ZĐ_]+|[A-ZĐ]", unicodedata.normalize("NFC", term))
    spelled = " ".join(" ".join(_LETTER_NAMES.get(c, c) for c in strip_marks(p).lower())
                       if len(p) > 1 and p.isupper() else p for p in parts)
    # Git, Get, Gift, Gear: English says a hard g there, unlike Gemini. Both ways stay possible.
    hard = _HARD_G.sub("gh", spelled)
    return tuple(dict.fromkeys(filter(None, map(sounds, (term, " ".join(parts), spelled, hard)))))


def weight(sound):
    return sum(_VOWEL_WEIGHT if c in VOWELS else 1 for c in sound)


def _drop(sound, i):
    """Price of losing sound[i]: small for what Vietnamese speakers swallow."""
    c = sound[i]
    if c in VOWELS:
        return SOUND_CLOSE
    if (c in "rl" and i and sound[i - 1] not in VOWELS) or c in "sh" or (
            c in "ktp" and (i + 1 == len(sound) or sound[i + 1] not in VOWELS)):
        return SOUND_LOOSE  # gram -> gam, face -> fay, tik -> ti
    return 1


@lru_cache(maxsize=SYLLABLES)
def _drops(sound):
    return [_drop(sound, i) for i in range(len(sound))]


def distance(a, b, limit=float("inf")):
    """Edit distance of two sound strings; anything above `limit` may come back as infinity."""
    prices = list(zip(b, _drops(b)))
    row = [0.0]
    for _, price in prices:
        row.append(row[-1] + price)
    for x, lost in zip(a, _drops(a)):
        slant, last = row[0], row[0] + lost
        new, least = [last], last
        for j, (y, price) in enumerate(prices, 1):
            up = row[j]
            best = slant if x == y else slant + _COST.get((x, y), 1)
            if up + lost < best:
                best = up + lost
            if last + price < best:
                best = last + price
            new.append(best)
            slant, last = up, best
            if best < least:
                least = best
        if least > limit:
            return float("inf")
        row = new
    return row[-1]


def onset_gap(a, b):
    """How far apart the first sounds are: 0 same, 1 unrelated."""
    return 0 if a[0] == b[0] else _COST.get((a[0], b[0]), 1)


def _beats(sound):
    """How many vowels in a row the sound holds: its syllables."""
    return len(re.findall(f"[{VOWELS}]+", sound))


def _likeness(a, b, one_word):
    """one_word: is a, is b, written as a single word?"""
    score = 1 - distance(a, b) / max(weight(a), weight(b))
    beats = _beats(a), _beats(b)
    # People mishear endings, rarely the first consonant: 'giao hàng' is not 'trả hàng'. In a phrase of
    # three syllables or more one consonant says little: 'đan va cô đi' is still Canva Code.
    if (min(beats) < 3 and onset_gap(a, b) > SOUND_CLOSE) or (
            # 'cành' is a whole word of its own, not Canva with its second half lost.
            min(beats) == 1 < max(beats) and one_word[beats.index(1)]):
        score *= _MISMATCH
    return max(0.0, score)


def similarity(a, b):
    """0..1, the same both ways: 1 when they sound the same, 0 when one is empty."""
    left, right = spoken_forms(str(a or "")), spoken_forms(str(b or ""))
    one_word = [len(str(t or "").split()) == 1 for t in (a, b)]
    return max((_likeness(x, y, one_word) for x in left for y in right), default=0.0)


def too_short(word):
    """Fewer than four sounds: too many real words sound alike for a comparison to mean anything."""
    return max(map(len, spoken_forms(str(word or ""))), default=0) < 4


_VERBATIM = re.compile((
    r"[a-z][a-z0-9+.-]*://\S+|www\.\S+|[W.+-]+@[W-]+(?:\.[W-]+)+|(?<!\w)@[W]+"
    r"|\b[a-z]:[\\/]\S*|(?<!\S)[~.]{0,2}[\\/][W.-]\S*|[W.-]+(?:[\\/][W.-]+)+[\\/]?"
    # A file name: any letters, marks included, then an ending in small Latin letters.
    r"|(?-i:(?<![W])[W-]+(?:\.[W-]+)*\.[a-z][a-z0-9]+(?![W]))").replace("[W", r"[\w\u0300-\u036f"), re.IGNORECASE)


def verbatim_spans(text):
    """(start, end) of every path, file name, web or mail address, in order."""
    spans = []
    for match in _VERBATIM.finditer(text):
        end = match.start() + len(match.group().rstrip(".,;:!?)]}\"'…"))
        if end > match.start():
            spans.append((match.start(), end))
    return spans


def verbatim_pieces(text):
    return [text[a:b] for a, b in verbatim_spans(text)]
