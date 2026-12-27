"""How well skills fit a sentence: text to ideas, ideas to a score. No disk, no memory of the past."""
import functools
import math
import re
import threading
import unicodedata
from collections import namedtuple

from skill_words import (BEFORE_WORK, CHAT, FIXED, IDEAS, LOOK, MADE, MADE_ALREADY, NOTES, NOTES_WRONG, SENT, SHAPES, STATE, STATE_ASKED, STOP,
                         STOP_ENGLISH, TALK, WORK)

PHRASE_MAX = 5
HEAD, TAIL = 800, 400       # a long paste: the request stands at its beginning or its end
BODY_MAX = 2_000            # steps say little about when to use a skill; the section that does gets more room
WHEN_MAX = 4_000

# Every number below: quyet-dinh.md says where it comes from, thu_con_so.py tries the others.
# How much each part of a skill says about its job.
TITLE, SPOKEN, LIST, REST, MARGIN, BODY = 3.0, 2.0, 1.0, 0.6, 0.2, 0.1
LEAD_LEAST = 8              # letters in the shortest job name: a verb and an object
LEAD_CHARS = 160            # the opening of a description; what follows its first comma or "for" is LIST
INSIDE = 0.6                # a word inside a longer phrase, against the same word alone
SMALL_BRAIN = 16            # with fewer skills than this, rare and common cannot be told apart by counting
COMMON_POWER = 2            # a skill that mentions a word in passing hardly makes the word common
WEAK, SINGLE, SYLLABLE_WORTH = 0.4, 0.85, 0.5  # a unit made of: a common idea, a one-syllable idea, a free syllable
ASIDE = 0.7                 # what stands after "for", "from", "about" is not the job itself
BOND_MIN = 0.3              # two neighbours are a phrase of this brain when they mostly stand together
ALONE_BARE = 0.4            # one syllable typed without accents may be many words
OWN_WORD = 0.9              # so rare that hardly any other skill has it
UNKNOWN = 0.5               # a word no skill has, when asking how much of the sentence was understood
FULL = 0.8                  # what a skill made for the job reaches, so that counts as understood
MAIN_JOB = 0.1              # added for what stands in the slug, the name or the opening words
NEAR_NAME = 0.75            # share of the words of a half-remembered slug that must be in the real one
OFTEN = 4                   # saying a word more often than this proves nothing more
SAID_WHOLE = 4              # words of an example that, met as they stand, settle it
ALIKE, ALIKE_WORTH = 0.5, 0.6  # share a sentence must have with an example in quotes; what that adds

CONTEXT = 0.5               # "for new customers" beside the thing to be made
FOREIGN = 0.9               # an English phrase inside a Vietnamese sentence, met as it stands: at least this strong
FOREIGN_WEIGHT = 1.5        # nobody drops an English phrase into a sentence by chance
SOFT, FAINT = 0.5, 0.25     # one ordinary word of the main job is half a proof; one from elsewhere hardly any
RUN_LEAST, RUN_SHARE, RUN_WORTH = 4, 0.7, 0.8  # words of the sentence, in its order, that stand in a description
PASSING = 0.8               # work handed over, but this skill only mentions the thing: it is not what the skill makes
SHAPE_WEIGHT = 1.5          # three or four words of a sentence in the order of a pattern: no accident either
QUESTION = 0.4              # "còn đủ không, lập bảng giúp": the clause that asks, beside the one that hands over work
NOTES_LEAST = 0.35          # how strongly a skill must speak of the owner's notes to be one of those that work on them
NOTES_WORTH, NOT_NOTES = 1.0, 0.5  # the one that does what the verb says; what the other skills keep
RUN_AMONG, RUN_WORDS = 8, 40  # looked for in this many skills, in sentences up to this long

# solid: score without the common ideas; said: how many things in the sentence this skill answers;
# core: how much of that is its main job; proof: how many things only work talks about; named: see _named
Hit = namedtuple("Hit", "slug score coverage solid said core proof named")
Unit = namedtuple("Unit", "weight share ideas tokens pairs local kind")  # one thing a sentence talks about; kind: a mark of the table

# --- Letters ---------------------------------------------------------------------------------

_OLD_TONES = {new: old for new, old in zip("oá oà oả oã oạ oé oè oẻ oẽ oẹ uý uỳ uỷ uỹ uỵ".split(),
                                           "óa òa ỏa õa ọa óe òe ỏe õe ọe úy ùy ủy ũy ụy".split())}
_TONE = re.compile("|".join(_OLD_TONES))
_FINAL_Y = re.compile(r"\b([hklmst])([yýỳỷỹỵ])\b")
_WORD = re.compile(r"[^\W_]+")
_NO_SPACES = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]+")
_SYLLABLE = re.compile(r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?(?:[iyu]?[aeiouy]{1,2}|uye)"
                       r"(?:ch|ng|nh|[cmnptiouy])?")


def normal(text):
    if text.isascii():
        text = text.lower()
    else:
        text = _TONE.sub(lambda m: _OLD_TONES[m.group()], unicodedata.normalize("NFC", text).lower())
    return _FINAL_Y.sub(lambda m: m.group(1) + "iíìỉĩị"["yýỳỷỹỵ".index(m.group(2))], text)


class _Bare(dict):
    """Each letter without its marks, worked out the first time it is met."""

    def __missing__(self, code):
        bare = "".join(char for char in unicodedata.normalize("NFD", chr(code)) if not unicodedata.combining(char))
        if len(self) < 20_000:
            self[code] = bare
        return bare


_BARE = _Bare({ord("đ"): "d", ord("Đ"): "D"})


def fold(text):
    return text if text.isascii() else text.translate(_BARE)


@functools.lru_cache(20_000)
def stem(word):
    """English endings, applied to every plain word on both sides alike."""
    if len(word) > 3 and word.isascii() and word.isalpha():
        if word.endswith("ies"):
            word = word[:-3] + "y"
        elif re.search(r"(?:x|ch|sh|ss|z)es$", word):
            word = word[:-2]
        elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        for end in ("ing", "ed"):
            if word.endswith(end) and len(word) - len(end) > 2 and re.search("[aeiouy]", word[:-len(end)]):
                word = word[:-len(end)]
                if word[-1] == word[-2] and word[-1] not in "ls":
                    word = word[:-1]
                break
        if word.endswith("e") and len(word) > 4:
            word = word[:-1]
    elif len(word) > 6 and "\u0400" <= word[0] <= "\u04ff":
        word = word[:6]  # Russian and its neighbours change word endings
    return word


def words(text, folded=False):
    """Words in order; scripts written without spaces give overlapping pairs."""
    text = fold(normal(text)) if folded else normal(text)
    if not _NO_SPACES.search(text):
        return list(map(stem, _WORD.findall(text)))
    out = []
    for word in _WORD.findall(text):
        at = 0
        for run in _NO_SPACES.finditer(word):
            if run.start() > at:
                out.append(stem(word[at:run.start()]))
            run_text = run.group()
            out += [run_text[i:i + 2] for i in range(max(1, len(run_text) - 1))]
            at = run.end()
        if at < len(word):
            out.append(stem(word[at:]))
    return out


# --- The word table, read once -----------------------------------------------------------------

_ASIDE = set("cho về từ theo của bằng để trong với ve tu cua bang de voi for from about of with in".split())
_TURN = {"thì", "thi"}
_FAVOUR = set("giúp giùm dùm hộ giup gium dum".split())
_ERRAND = set("bật tắt mở gọi kêu nhắn đóng khoá lấy đem vặn bat tat mo goi keu nhan dong khoa lay dem van".split())
_TELLING = set("đã vừa mới đang bị lỡ định quên hết da vua moi dang bi lo dinh quen het".split())
_ASKING = _FAVOUR | set("sao gì nào không chưa mấy bao ai đâu gi nao khong chua may dau what which who how".split())
_CHAT = -1  # the idea of small talk: no skill has it


def _load():
    small = {stem(word) for word in STOP_ENGLISH.split()}
    stop = {normal(word) for word in STOP.split()} | small
    stop_folded = {stem(fold(word)) for word in stop} | small
    exact, folded, marks = {}, {}, {}
    lines = [line for line in IDEAS.splitlines() if line.strip() and not line.startswith("#")]
    for number, line in enumerate(lines):
        if line[0] in "~=-":
            marks[number], line = line[0], line[1:]
        local, _, english = line.partition("|")
        for phrases, tables in ((local, (exact,)), (english, (exact, folded))):
            for phrase in filter(None, map(str.strip, phrases.split(","))):
                key = words(phrase)
                if all(word in small for word in key):  # "to do" says nothing
                    continue
                for table in tables:
                    table.setdefault(" ".join(key), set()).add(number)
                plain = words(phrase, True)
                if tables == (exact,) and (len(plain) > 1 or plain == key and not _SYLLABLE.fullmatch(plain[0])) and not all(word in small for word in plain):
                    folded.setdefault(" ".join(plain), set()).add(number)
    for phrases, ideas in ((FIXED, set()), (CHAT, {_CHAT})):
        for phrase in phrases.replace("\n", " ").split(","):
            for table, key in ((exact, words(phrase)), (folded, words(phrase, True))):
                table[" ".join(key)] = table.get(" ".join(key), set()) | ideas if ideas else table.get(" ".join(key), ideas)
    return exact, folded, marks, stop, stop_folded, *(_both(text) for text in (TALK, WORK, BEFORE_WORK))


def _both(text):
    found = {stem(normal(word)) for word in text.split()}
    return found | {fold(word) for word in found} - {"nhan", "goi"}  # bare, these are "nhắn" and "gọi" more often


def _longest(table):
    """First word, or first two words, of a phrase: how many words its longest phrase has."""
    out = {}
    for phrase in table:
        parts = phrase.split(" ")
        for start in {parts[0], " ".join(parts[:2])}:
            out[start] = max(out.get(start, 0), min(PHRASE_MAX, len(parts)))
    return out


_EXACT, _FOLDED, _MARKS, _STOP, _STOP_FOLDED, _TALK, _WORK, _BEFORE_WORK = _load()
_EXACT_LONGEST, _FOLDED_LONGEST = _longest(_EXACT), _longest(_FOLDED)


def is_plain(text):
    """No accents at all: English, or Vietnamese typed without them."""
    return normal(text).isascii()


def is_talk(text):
    found = words(text)
    return bool(found) and all(word in _TALK for word in found)


_LOOK, _STATE, _STATE_ASKED, _MADE_ALREADY = map(_both, (LOOK, STATE, STATE_ASKED, MADE_ALREADY))
_MADE = {tuple(words(phrase, True)) for phrase in MADE.replace("\n", " ").split(",")}
_SENT = frozenset().union(*(_EXACT[" ".join(words(phrase))] for phrase in SENT.split(",")))
_SEND = set("gửi gởi nhắn gọi gui goi nhan send".split())
_NOT_SENT = _WORK | _ASKING - _FAVOUR | _TELLING | set("là rằng la rang that hỏi hoi".split())  # after these comes what is said, not what is sent
_SHAPES = [(re.compile(shape), tuple(sorted(_FOLDED[" ".join(words(idea))]))) for shape, idea in SHAPES]
_SHAPE_WORDS = _both("khách customer client lead nay mai today tomorrow thực brain hỏi xem giá")  # every pattern needs one of these
_NOTES = [_both(verbs) for verbs in NOTES]
_NOTES_WRONG = [" %s " % fold(normal(phrase.strip())) for phrase in NOTES_WRONG.split(",")]
_NOTES_IDEA, _CHECK_IDEA = next(iter(_FOLDED["wiki"])), next(iter(_EXACT["kiểm tra"]))
_EITHER = re.compile(r"\b(?:nen|chon|should)\b[^.?!\n]*?\b(?:hay|hoac|or)\s+(?!hon\b|ho\b|nhat\b|qua\b|khong\b|cho\b|the\b|la\b|sao\b)([^.?!\n]+)"
                     r"|\b(?:hay|hoac|or)\s+(?!hon\b)([^.?!\n]+?)\s(?:thi (?:hon|tot|hop|on|loi)|better|truoc)\b")


def _first_verb(tokens):
    return next((word for word in tokens if word not in _BEFORE_WORK), "")


def _orders(tokens):
    word = _first_verb(tokens)
    return word in _WORK and word not in _LOOK


def _names_a_thing(text):
    """"lịch trình đi Huế 3 ngày": nothing but what is to be made; False for one that is there already, None for other sentences."""
    tokens = words(text)
    at = next((at for at, word in enumerate(tokens) if word not in _BEFORE_WORK and not word.isdigit()), len(tokens))
    plain = tuple(map(fold, tokens[at:at + 3]))
    if len(tokens) - at < 3 or not any(plain[:size] in _MADE for size in (1, 2, 3)):
        return None
    return (_ASKING | _TELLING | _MADE_ALREADY).isdisjoint(tokens)


def doubt(text):
    """2: the owner weighs two things or asks about the state of one, so no skill is meant for sure; 1: unless checking is its job."""
    either = _EITHER.search(fold(normal(text)))
    if either:
        other = units(either.group(1) or either.group(2), True)
        if any(unit.ideas and unit.kind != "~" for unit in other) or len(other) > 1:
            return 2
    if _names_a_thing(text) is False and not _MADE_ALREADY.isdisjoint(words(text)) and not hands_over(text):  # "báo cáo xong rồi nha"
        return 2
    for clause in _CLAUSE.split(text):
        tokens = words(clause)
        if _first_verb(tokens) in _LOOK:
            return 2 if not _STATE.isdisjoint(tokens) else int(not _STATE_ASKED.isdisjoint(tokens))
        if _first_verb(tokens):
            return 0
    return 0


def shapes(text, tokens):
    """Ideas whose words do not stand side by side."""
    return () if _SHAPE_WORDS.isdisjoint(tokens) else _shapes(" ".join(_WORD.findall(fold(normal(text)))))


@functools.lru_cache(20_000)
def _shapes(flat):
    return [ideas for shape, ideas in _SHAPES if shape.search(flat)]


def _notes_verb(text):
    """What is to be done with the notes: 0 look up, 1 put in, 2 keep in order, None when that is not what is asked."""
    tokens = words(text)
    verb = _first_verb(tokens)
    if verb in _NOTES[1]:
        return 1
    if verb in _NOTES[2] or any(wrong in " %s " % " ".join(map(fold, tokens)) for wrong in _NOTES_WRONG) and not _orders(tokens):
        return 2
    return 0 if verb in _NOTES[0] or not _orders(tokens) and not _ASKING.isdisjoint(tokens) else None


def sends(text):
    """Ideas of the thing to be sent: "gửi báo giá cho mẹ anh", but none in "nhắn cho Nam là thư tới rồi"."""
    out = set()
    for clause in _CLAUSE.split(text):
        tokens = words(clause)
        start = next((at for at, word in enumerate(tokens) if word not in _BEFORE_WORK), len(tokens))
        if start < len(tokens) and tokens[start] in _SEND:
            end = next((at for at in range(start + 1, len(tokens)) if tokens[at] in _NOT_SENT), len(tokens))
            out.update(*(ideas for at, _, ideas in _phrases(tokens, is_plain(text)) if at < end))
    return out & _SENT


def hands_over(text):
    """Work is asked for: "tính lương tháng này"; not told ("chị kế toán nghỉ rồi"), not of a phone ("đặt báo thức")."""
    favour, chat = False, False
    for clause in _CLAUSE.split(text):
        tokens, plain = words(clause), is_plain(text)
        home = {i for at, size, ideas in _phrases(tokens, plain) if _CHAT in ideas for i in range(at, at + size)}
        for at, word in enumerate(tokens):
            if word in _WORK:
                return at not in home and at + 1 not in home
            if word not in _BEFORE_WORK:
                chat = chat or word in _ERRAND
                break
        favour, chat = favour or not _FAVOUR.isdisjoint(tokens), chat or bool(home)
    return favour and not chat or not chat and bool(_names_a_thing(text))


def tells(text):
    """Somebody only says what happened to them: "anh mới bán chiếc xe cũ"."""
    tokens = words(text)
    at = next((at for at, word in enumerate(tokens) if word not in _BEFORE_WORK), len(tokens))
    return 0 < at < len(tokens) and tokens[at] in _TELLING and _ASKING.isdisjoint(tokens)


_CLAUSE = re.compile(r"[,;:!?()\[\]{}|\"\u201c\u201d\u2022\n]+|\.(?=\s|$)|\s[-\u2013\u2014]+\s")


def _clauses(text, folded):
    """[(clause, its words)]; letters are prepared once for the whole text, which is most of the work on a long one."""
    text = fold(normal(text)) if folded else normal(text)
    if _NO_SPACES.search(text):
        return [(clause, words(clause, folded)) for clause in _CLAUSE.split(text)]
    return [(clause, tokens) for clause in _CLAUSE.split(text) if (tokens := list(map(stem, _WORD.findall(clause))))]


def _phrases(tokens, folded):
    """[(start, size, ideas)]: the longest known phrases, none inside another."""
    table, longest = (_FOLDED, _FOLDED_LONGEST) if folded else (_EXACT, _EXACT_LONGEST)
    out, covered = [], 0
    for at in [at for at, word in enumerate(tokens) if word in longest]:
        word = tokens[at]
        most = min(longest[word], len(tokens) - at)
        if most > 1:  # nearly always the next word already shows that no phrase starts here
            most = min(longest.get(word + " " + tokens[at + 1], 1), most)
        for size in range(most, 0, -1):
            ideas = table.get(" ".join(tokens[at:at + size]))
            if ideas is not None:
                if at + size > covered:  # "hàng" inside "khách hàng" is not a phrase of its own
                    out.append((at, size, ideas))
                    covered = at + size
                break
    return out


def units(text, folded, bond=None):
    """What a sentence talks about, one Unit per known phrase or free word. `bond(a, b)` tells how firmly
    this brain ties two neighbours together, so its own phrases count as phrases without any table."""
    stop, out, sides = _STOP_FOLDED if folded else _STOP, [], []
    everything = words(text, folded)
    mixed = bond and 2 * sum(map(is_local, everything)) >= len(everything)  # Vietnamese, so English words in it are names of things
    for clause in _CLAUSE.split(text):
        tokens = words(clause, folded)
        spans = {at: (size, ideas) for at, size, ideas in _phrases(tokens, folded)}
        taken = {i for at, (size, _) in spans.items() if size > 1 for i in range(at, at + size)}
        free = [i not in taken and word not in stop and not word.isdigit() for i, word in enumerate(tokens)]
        ties = sorted(((bond(tokens[i], tokens[i + 1]), -i) for i in range(len(tokens) - 1) if free[i] and free[i + 1]),
                      reverse=True) if bond else ()
        joined, foreign = set(), set()
        for i in range(len(tokens) - 1) if mixed else ():
            if (free[i] or free[i + 1]) and all(_foreign(tokens[j]) and j not in taken and spans.get(j, (1, 1))[1] for j in (i, i + 1)):
                free[i] = free[i + 1] = False
                foreign.add(i)
        joined |= foreign
        for tie, i in ties:
            if tie >= BOND_MIN and free[-i] and free[1 - i]:
                free[-i] = free[1 - i] = False
                joined.add(-i)
        first, share = len(out), 1.0
        sides.append((first, _orders(tokens), not _ASKING.isdisjoint(tokens)))
        for at, word in enumerate(tokens):
            if at and word in _ASIDE and at not in taken:
                share = ASIDE
            elif word in _TURN and at not in taken and len(out) > first:  # "khi A thì B": the request is B
                out[first:] = [unit._replace(weight=unit.weight * ASIDE, share=unit.share * ASIDE) for unit in out[first:]]
                share = 1.0
            size, ideas = spans.get(at, (1, None))
            if at in joined:
                ideas = tuple(sorted({*(ideas or ()), *(spans.get(at + 1, (1, ()))[1] or ())}))
                part, kind, local = tokens[at:at + 2], "en" if at in foreign else "", False
            elif size > 1 or free[at]:
                if ideas is not None and not ideas:  # "hôm nay": means nothing here
                    continue
                part, local = tokens[at:at + size], size == 1 and is_local(word)
                kinds = {_MARKS.get(idea, "") for idea in ideas or ()}
                kind = kinds.pop() if len(kinds) == 1 else ""
            else:
                continue
            pairs = tuple(map(" ".join, zip(part, part[1:]))) or tuple(
                " ".join(tokens[i:i + 2]) for i in (at - 1, at) if 0 <= i < len(tokens) - 1)
            weight = WEAK if kind == "~" else FOREIGN_WEIGHT if kind == "en" else 1.0 if not local and not _NO_SPACES.match(word) else SINGLE if ideas else SYLLABLE_WORTH
            out.append(Unit(weight * share, share, ideas and tuple(sorted(ideas)), tuple(part), pairs, local, kind))
    ends = [start for start, _, _ in sides[1:]] + [len(out)]
    if any(orders and any(unit.ideas and unit.kind != "~" for unit in out[start:end]) for (start, orders, _), end in zip(sides, ends)):
        for (start, orders, asks), end in zip(sides, ends):
            if asks and not orders:  # "còn hàng không, viết bài đẩy bớt đi": the second half is the request
                out[start:end] = [unit._replace(weight=unit.weight * QUESTION, share=unit.share * QUESTION) for unit in out[start:end]]
    return out + [Unit(SHAPE_WEIGHT, 1.0, ideas, ("shape %d" % ideas[0],), (), False, "") for ideas in shapes(text, everything)]


def _foreign(word):
    return len(word) > 2 and word.isascii() and word.isalpha() and not _SYLLABLE.fullmatch(word)


def is_local(word):
    """Looks like one Vietnamese syllable, which alone may mean many things."""
    return bool(not word.isascii() and not _NO_SPACES.match(word) and _SYLLABLE.fullmatch(fold(word))
                or word.isascii() and _SYLLABLE.fullmatch(word))


def features(text, folded):
    """{key: how often}: ideas are numbers, words and neighbouring pairs are strings."""
    stop, out = _STOP_FOLDED if folded else _STOP, {}
    for clause, tokens in _clauses(text, folded):
        inside = set()
        for at, size, ideas in _phrases(tokens, folded):
            if size > 1:
                inside.update(range(at, at + size))
            for idea in ideas:
                out[idea] = out.get(idea, 0) + 1
        last, last_stops = "", True
        for at, word in enumerate(tokens):
            stops = word in stop
            if not stops:
                out[word] = out.get(word, 0) + (INSIDE if at in inside else 1)
            if at and not (stops and last_stops):
                pair = last + " " + word
                out[pair] = out.get(pair, 0) + 1
            last, last_stops = word, stops
        for idea in (idea for ideas in shapes(clause, tokens) for idea in ideas):
            out[idea] = out.get(idea, 0) + 1
    return out


def content(text, folded):
    """The set of words that carry a subject."""
    return frozenset(words(text, folded)) - (_STOP_FOLDED if folded else _STOP)


def topics(text, folded):
    """{what a sentence is about: 1, or less when it is not the job itself}."""
    return {" ".join(unit.tokens): unit.share for unit in units(text, folded) if unit.ideas != (_CHAT,)}


def _sample(text, folded):
    spoken = words(text, folded)
    return topics(text, folded), " %s " % " ".join(spoken) if len(spoken) >= SAID_WHOLE else "\0"


# --- What a skill says about itself -------------------------------------------------------------

_WHEN = re.compile(r"when (?:to|should|you).{0,12}use|use (?:this|it|when|cases?)|triggers?\b|khi nào|lúc nào dùng|dùng khi|kích hoạt|trường hợp dùng"
                   r"|cuándo|casos de uso|quand|quando|wann|когда|何时|何時|什么时候|使用场景|適用|いつ|使う場面|언제|เมื่อ", re.I)
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*)")


def parts_of_body(body):
    """(the section on when to use it, other headings, the rest), code blocks left out of the first two."""
    when, headings, rest = [], [], []
    fence, level = "", 0
    for line in body.splitlines():
        mark = _FENCE.match(line)
        if mark:
            if not fence:
                fence = mark.group(1)
            elif mark.group(1).startswith(fence) and not line.strip().strip(fence[0]):
                fence = ""
            continue
        if fence:
            rest.append(line)
            continue
        heading = _HEADING.match(line)
        if heading:
            depth = len(heading.group(1))
            if _WHEN.search(heading.group(2)):
                level = level if level and depth > level else depth
            else:
                level = level if level and depth > level else 0
                headings.append(heading.group(2))
        elif level:
            when.append(line)
        else:
            rest.append(line)
    return "\n".join(when)[:WHEN_MAX], "\n".join(headings)[:WHEN_MAX], "\n".join(rest)[:BODY_MAX]


_NOT_FOR = re.compile(r"(?:(?:không|đừng|chớ)\s+(?:nên\s+)?(?:dùng|áp dụng|sử dụng|kích hoạt)(?:\s+(?:skill|kỹ năng)(?:\s+này)?)?\s+(?:cho|khi|để|vào|với)\b"
                      r"|\b(?:do not|don't|never)\s+(?:use|trigger)\b|\bnot\s+(?:for|intended|meant)\b|\bskip\s+(?:when|if)\b)"
                      r".*?(?:\.(?=\s|$)|\n|$)", re.I | re.S)
_QUOTED = re.compile(r'"([^"\n]{2,160})"|\u201c([^\u201d\n]{2,160})\u201d|\u00ab([^\u00bb\n]{2,160})\u00bb')


# The job itself ends where a list, a purpose or a "for whom" begins.
_LEAD_END = re.compile(r"[,:;(]|\s(?:cho|về|từ|theo|của|bằng|để|trong|với|for|from|about|of|with|in|to|by)\s", re.I)


def parts_of_description(text, others):
    """(the opening words, the rest of the opening, sentences given as examples, the rest), without what belongs to other skills."""
    text = _NOT_FOR.sub(" ", text)
    if others:
        text = others.sub(" ", text)
    samples = [next(filter(None, found)) for found in _QUOTED.findall(text)]
    text = _QUOTED.sub(" , ", text)
    end = re.search(r"\.(?=\s|$)|\n", text[:LEAD_CHARS])
    cut = end.start() if end and end.start() >= LEAD_LEAST else LEAD_CHARS
    if cut == LEAD_CHARS and len(text) > cut:
        cut = text.rfind(" ", 0, cut) + 1 or cut
    core = _LEAD_END.search(text, LEAD_LEAST, cut)
    core = core.start() if core else cut
    return text[:core], text[core:cut], samples, text[cut:]


@functools.lru_cache(20_000)
def _fold_word(word):
    return stem(fold(word))


def _fold_key(key):
    """A key of `features` as somebody types it without accents."""
    if isinstance(key, int) or key.isascii():
        return key
    one, _, two = key.partition(" ")
    return _fold_word(one) + " " + _fold_word(two) if two else _fold_word(one)


def _notes_verb_of(skill):
    """The same three kinds for a skill: by its slug, else by the first such verb of its description."""
    for text in (skill["slug"].replace("-", " ").replace("_", " "), skill["description"][:LEAD_CHARS]):
        for word in words(text):
            for kind, verbs in enumerate(_NOTES):
                if word in verbs:
                    return kind
    return None


def _strength(value):
    return value / (value + 1)


class Index:
    """The enabled skills of one brain, ready to be asked. `body(skill)` may be missing or fail."""

    def __init__(self, skills, body=None):
        self.skills, self.names, self.samples, self._core = {}, {}, {}, {}
        self._quoted, self._bare, self._rare, self._text = {}, {}, ({}, {}), {}
        self._raw, self._post, self._lock = {}, [None, None], threading.Lock()  # see _table
        for skill in skills:
            slug = str(skill.get("slug") or "")
            if slug and slug not in self.skills:
                self.skills[slug] = {key: str(skill.get(key) or "") for key in ("slug", "name", "group", "description")}
                self.skills[slug]["name"] = self.skills[slug]["name"] or slug
        many = [re.escape(slug) for slug in sorted(self.skills, key=len, reverse=True) if "-" in slug or "_" in slug]
        others = re.compile(r"(?<![\w-])(?:%s)(?![\w-])" % "|".join(many)) if many else None
        for skill in skills:
            own = self.skills.get(str(skill.get("slug") or ""))
            if own and own["slug"] not in self.samples:
                self._add(own, self._body(skill, body), others)
        self._longest_name = max((len(key) for _, key in self.names), default=0)
        self._slug_words = {slug: set(words(slug, True)) for slug in self.skills}
        self._called = {}  # words of a slug that are words of their own: "diều" in "tha-dieu", but not "bán" in "email-ban-hang"
        for slug in self.skills:
            tokens = words(slug, True)
            inside = {i for at, size, _ in _phrases(tokens, True) if size > 1 for i in range(at, at + size)}
            self._called[slug] = {token for i, token in enumerate(tokens) if i not in inside}
        self._keeps = {slug: _notes_verb_of(self.skills[slug]) for slug, raw in self._raw.items()
                       if _strength(raw.get(_NOTES_IDEA, 0)) >= NOTES_LEAST}
        self._size = max(SMALL_BRAIN, len(self.skills)) + 1

    @staticmethod
    def _body(skill, body):
        try:
            return parts_of_body(body(skill) or "") if body else ("", "", "")
        except Exception:  # an unreadable file: judge by what is known
            return "", "", ""

    def _add(self, skill, body, others):
        slug = skill["slug"]
        lead, more, samples, rest = parts_of_description(skill["description"], others)
        title = slug.replace("-", " ").replace("_", " ")
        title = _spell(title, _accents(" . ".join((skill["name"], skill["description"], body[0])), set(words(title, True))))
        name = "" if words(skill["name"], True) == words(slug, True) else skill["name"]
        raw, bare, core = {}, {}, set()
        parts = ((title, TITLE), (name, TITLE), (lead, TITLE), (more, LIST), (" . ".join(samples), SPOKEN), (body[0], SPOKEN),
                 (rest, REST), (skill["group"], MARGIN), (body[1], MARGIN), (body[2], BODY))
        for at, (text, worth) in enumerate(parts):
            if not text:
                continue
            plain = is_plain(text)
            found = features(text, plain)
            if at < 3:
                core.update(found)
            elif at == 4:  # an example the owner is quoted with
                self._quoted[slug] = {key for key in found if isinstance(key, int) or " " in key}
            for key, times in found.items():
                part = worth if times == 1 else worth * min(times, OFTEN) ** 0.5
                raw[key] = raw.get(key, 0) + part
                if plain and isinstance(key, str) and " " in key:
                    bare[key] = bare.get(key, 0) + part
        self._core[slug] = core | {_fold_key(key) for key in core}
        self._raw[slug] = raw
        for key, value in bare.items():
            self._bare.setdefault(key, {})[slug] = _strength(value)
        self.samples[slug] = [tuple(_sample(one, folded) for folded in (False, True)) for one in samples]
        for name in {slug.replace("-", " ").replace("_", " "), skill["name"]}:
            for folded in (False, True):
                key = tuple(words(name, folded))
                if key:
                    self.names.setdefault((folded, key), slug)

    def _table(self, folded):
        """{key: {slug: strength}} for sentences typed with accents or without. Each is built when the first such sentence comes:
        the first answer of a large brain waits for one table, not for two."""
        if self._post[folded] is None:
            with self._lock:
                if self._post[folded] is None:
                    table = {}
                    for slug, found in self._raw.items():
                        if folded:
                            raw, found = found, {}
                            for key, value in raw.items():
                                key = _fold_key(key)
                                found[key] = found.get(key, 0) + value
                        for key, value in found.items():
                            if key in table:
                                table[key][slug] = _strength(value)
                            elif key != _CHAT:
                                table[key] = {slug: _strength(value)}
                    self._post[folded] = table
                    if None not in self._post:
                        self._raw = {}
        return self._post[folded]

    def _rarity(self, key, folded):
        """1 for what one skill says, near 0 for what most of them say."""
        known = self._rare[folded]
        if key not in known:
            total = sum(value ** COMMON_POWER for value in self._table(folded).get(key, {}).values())
            known[key] = max(0.0, math.log(self._size / (total + 0.5)) / math.log(self._size)) if total else 0.0
        return min(1.0, known[key])

    def _evidence(self, unit, folded):
        """({slug: 0 to 1}, how much this unit can tell skills apart)."""
        post, out, top = self._table(folded), {}, 0.0

        def offer(found, worth):
            nonlocal top
            top = max(top, worth)
            for slug, strength in found.items() if worth else ():
                if out.get(slug, 0) < worth * strength:
                    out[slug] = worth * strength
        for idea in unit.ideas or ():
            offer(post.get(idea, {}), self._rarity(idea, folded))
        if len(unit.tokens) == 1:
            for pair in unit.pairs:
                if pair in post:
                    offer(post[pair], self._rarity(pair, folded))
                elif not folded and _fold_key(pair) in self._bare:
                    offer(self._bare[_fold_key(pair)], self._rarity(_fold_key(pair), True))
            word = unit.tokens[0]
            if word in post:
                alone = ALONE_BARE if folded and unit.local else 1.0
                offer(post[word], self._rarity(word, folded) * alone)
        else:
            found = [post.get(pair, {}) for pair in unit.pairs]
            least = FOREIGN if unit.kind == "en" else 0
            both = {slug: max(least, min(one[slug] for one in found)) for slug in found[0] if all(slug in one for one in found)}
            offer(both, max(self._rarity(pair, folded) for pair in unit.pairs))
            for word in unit.tokens:
                if not unit.ideas or not is_local(word):  # "email" in "viết email" is a whole word by itself
                    offer(post.get(word, {}), self._rarity(word, folded) * INSIDE)
        return out, top

    def _bond(self, folded):
        post = self._table(folded)

        def bond(one, two):
            both = post.get(one + " " + two)
            return len(both) / (1 + min(len(post.get(one, both)), len(post.get(two, both)))) if both else 0
        return bond

    def rank(self, text, skip=()):
        """Every skill with any evidence, best first."""
        if len(text) > HEAD + TAIL:
            text = text[:HEAD] + "\n" + text[-TAIL:]
        folded = is_plain(text)
        score, solid, said, core, proof, whole, done = {}, {}, {}, {}, {}, 0.0, set()
        subject = topics(text, folded)
        parts = units(text, folded, self._bond(folded))
        asked = hands_over(text)
        needs = 1 + (not asked and any(_CHAT in (unit.ideas or ()) for unit in parts) or tells(text))  # among everyday things one sign of work is not enough
        sent = sends(text)  # whoever it goes to, making it is work for the skill that makes such things
        thing = any(unit.ideas and not unit.kind and _CHAT not in unit.ideas for unit in parts)
        for unit in parts:
            if unit.tokens in done or _CHAT in (unit.ideas or ()):
                continue
            done.add(unit.tokens)
            weight = unit.weight * (CONTEXT if thing and (unit.kind == "-" or unit.tokens[0] in ("cho", "for")) else 1)
            found, top = self._evidence(unit, folded)
            whole += weight * (top if found else UNKNOWN)
            made = asked and unit.ideas and not unit.kind and any(not self._core[slug].isdisjoint(unit.ideas) for slug in found)
            for slug, part in found.items():
                part *= weight
                keys = () if unit.kind == "~" else self._core[slug].intersection(
                    (*(unit.ideas or ()), *unit.pairs, *(word for word in unit.tokens if len(unit.tokens) == 1 or not is_local(word))))
                own = max((self._rarity(key, folded) for key in keys), default=0)
                if asked and not own and unit.kind != "~" and slug in self._quoted:
                    said_so = self._quoted[slug].intersection((*(unit.ideas or ()), *unit.pairs))
                    own = max((rare for rare in (self._rarity(key, folded) for key in said_so) if rare >= OWN_WORD), default=0)
                if unit.ideas is None and unit.local and not folded and own >= OWN_WORD and fold(unit.tokens[0]) in self._called[slug]:
                    part /= SYLLABLE_WORTH  # a word only this skill has, and it is called by it
                if made and not own:
                    part *= PASSING
                score[slug] = score.get(slug, 0) + part
                said[slug] = said.get(slug, 0) + 1
                if unit.kind == "~":
                    continue
                proof[slug] = proof.get(slug, 0) + self._proof(unit, slug, own, asked, folded) / (1 if sent and not self._core[slug].isdisjoint(sent) else needs)
                own = own or unit.kind == "en" and top
                if own:
                    core[slug] = core.get(slug, 0) + weight * own
                solid[slug] = solid.get(slug, 0) + part
            if unit.kind == "en" and found or unit.tokens[0].startswith("shape "):  # nobody else can be meant for sure
                core = {slug: part for slug, part in core.items() if slug in found}
        for slug, part in core.items():
            score[slug] += MAIN_JOB * part
        if self._keeps and _notes_verb(text) is not None and any(_NOTES_IDEA in (unit.ideas or ()) for unit in parts):
            self._sort_notes(_notes_verb(text), (score, solid, core, proof), said)
        self._add_runs(words(text, folded), folded, (score, solid, core, proof))
        spoken = " %s " % " ".join(words(text, folded))
        for slug, samples in self.samples.items():
            alike = max((1.0 if one[folded][1] in spoken else self._alike(subject, one[folded][0], folded) for one in samples), default=0)
            if alike >= ALIKE:
                score[slug] = score.get(slug, 0) + ALIKE_WORTH * alike
                solid[slug] = solid.get(slug, 0) + ALIKE_WORTH * alike
                core[slug] = core.get(slug, 0) + alike
                proof[slug] = proof.get(slug, 0) + 1
        named, unsure = self._named(text, folded), doubt(text)
        for slug in said if unsure else ():
            if unsure == 2 or _CHECK_IDEA not in self._core[slug]:
                said[slug], core[slug] = 1, 0
        skip = {*skip, *(slug for slug, how in named.items() if how < 0)}
        subject = content(text, folded)
        if len(subject) == 1 and not folded and len(words(text)) > 1:
            # "anh notes lại rồi nhé": a one-word name inside a sentence calls nobody.
            skip = {*skip, self.names.get((False, tuple(subject)))}
        hits = [Hit(slug, round(score.get(slug, 0), 6), round(min(1, score.get(slug, 0) / (FULL * whole)), 6) if whole else 0.0,
                    round(solid.get(slug, 0), 6), said.get(slug, 0), round(core.get(slug, 0), 6),
                    round(proof.get(slug, 0), 6), named.get(slug, 0))
                for slug in self.skills if slug not in skip and (slug in score or slug in named)]
        hits.sort(key=lambda hit: (-hit.named, -hit.score, hit.slug))
        return hits

    def _sort_notes(self, verb, tables, said):
        """The owner's notes are meant: the verb chooses among the skills that work on them, other words draw nobody else in."""
        for slug in [slug for slug in tables[0] if slug not in self._keeps]:
            for table in tables:
                table[slug] = table.get(slug, 0) * NOT_NOTES
            tables[3][slug] = 0
        for slug, kind in self._keeps.items():
            if kind == verb:
                said[slug] = said.get(slug, 0) + 1
                for table in tables:
                    table[slug] = table.get(slug, 0) + NOTES_WORTH

    def _proof(self, unit, slug, own, asked, folded):
        """How far this one thing shows that work for the skill is meant: 1, half or nothing."""
        post = self._table(folded)
        if len(unit.tokens) == 1 and unit.ideas is None:
            if not unit.local or own >= OWN_WORD and fold(unit.tokens[0]) in self._called[slug]:
                return 1
            return SOFT if own else FAINT
        if unit.kind == "-" or unit.kind == "=" and not (own and asked):
            return SOFT
        return 1 if any(slug in post.get(key, ()) for key in (*(unit.ideas or ()), *unit.pairs)) else SOFT if own else FAINT

    def _add_runs(self, tokens, folded, tables):
        """The sentence itself, nearly whole and in its order, inside a description."""
        if not RUN_LEAST <= len(tokens) <= RUN_WORDS:
            return
        score = tables[0]
        for slug in sorted(score, key=lambda slug: (-score[slug], slug))[:RUN_AMONG]:
            text = self._text.get((slug, folded))
            if text is None:
                text = self._text[slug, folded] = " %s " % " ".join(words(self.skills[slug]["description"], folded))
            best = 0
            for at in range(len(tokens)):
                while at + best < len(tokens) and " %s " % " ".join(tokens[at:at + best + 1]) in text:
                    best += 1
            if best >= RUN_LEAST and best >= RUN_SHARE * len(tokens):
                for table, worth in zip(tables, (RUN_WORTH, RUN_WORTH, 1, 1)):
                    table[slug] = table.get(slug, 0) + worth * best / len(tokens)

    def _alike(self, one, other, folded):
        """`one`: topics of the sentence; how much of it and of an example is the same."""
        both = one.keys() & other.keys()
        if len(both) < 2:
            return 0
        worth = {word: self._rarity(word, folded) or (0 if word in both else UNKNOWN) for word in one.keys() | other.keys()}
        return round(sum(worth[word] * one[word] for word in both) / (sum(worth.values()) or 1), 6)

    def _named(self, text, folded):
        """{slug: 2 when typed as the slug or as the whole message, 1 when its words stand in the sentence, -1 when refused}."""
        tokens, found, at = words(text, folded), {}, 0
        if (folded, tuple(tokens)) in self.names:
            return {self.names[folded, tuple(tokens)]: 2}
        slugs = {tuple(words(run, True)) for run in re.findall(r"[^\W_]+(?:[-_][^\W_]+)+", text)}
        while at < len(tokens):
            for size in range(min(self._longest_name, len(tokens) - at), 1, -1):
                key = tuple(tokens[at:at + size])
                slug = self.names.get((folded, key)) or (self.names.get((True, key)) if key in slugs else None)
                if slug:
                    refused = set(tokens[max(0, at - 2):at]) & {"đừng", "không", "khỏi", "bỏ", "khong", "khoi", "don", "not"}
                    found[slug] = -1 if refused else 2 if tuple(map(fold, key)) in slugs else 1
                    at += size - 1
                    break
            at += 1
        for run in slugs if not found else ():
            near = self._nearest(set(run))
            if near:
                found[near] = 1
        return found

    def _nearest(self, wanted):
        """The slug somebody half remembers: "cam-on-khach" for "thu-cam-on-khach-si"."""
        best = min(((-len(wanted & own), len(own - wanted), slug) for slug, own in self._slug_words.items()), default=(0, 0, ""))
        return best[2] if -best[0] >= max(2, NEAR_NAME * len(wanted)) else ""


def weight_of(text):
    """How much a sentence says by itself; small means it needs the sentences before it."""
    return sum(unit.weight for unit in units(text, is_plain(text)))


def says_nothing(text):
    """"ok làm tiếp đi": words of every kind of work and no subject."""
    return all(unit.kind == "~" for unit in units(text, is_plain(text)))


def _accents(text, wanted):
    """How this skill spells the words of its slug: {folded pair or word: {spelling: times}}."""
    out = {}
    if is_plain(text):
        return out
    clauses = [tokens for _, tokens in _clauses(text, False)]
    known = {word: bare for word in {word for tokens in clauses for word in tokens} if (bare := _fold_key(word)) in wanted}
    for tokens in clauses:
        for at in [at for at, word in enumerate(tokens) if word in known]:
            for part in (tokens[at:at + 1], tokens[at:at + 2])[:len(tokens) - at]:
                if part[-1] in known:
                    counts = out.setdefault(tuple(known[word] for word in part), {})
                    counts[tuple(part)] = counts.get(tuple(part), 0) + 1
    return out


def _spell(title, spoken):
    """The slug with the accents its own description uses, so "bán" in it is not "bạn"."""
    tokens = words(title, True)
    out = list(tokens)
    for size in (1, 2):  # a pair is surer than a single word, so it speaks last
        for at in range(len(tokens) - size + 1):
            forms = spoken.get(tuple(tokens[at:at + size]))
            if forms:
                out[at:at + size] = max(sorted(forms), key=forms.get)
    return " ".join(out)
