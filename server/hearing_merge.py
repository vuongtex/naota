"""Two hearings of one sentence put together, so no number and no "không" is lost.

The browser writes a draft while the owner speaks and an ear (ChatGPT, Groq, Gemini, the offline
one...) hears the recording afterwards. The ear spells better, so its text is used, but an ear can
skip a short word, and in an order to a shop assistant the short words decide: "đừng gửi" without
"đừng" is the opposite, "chuyển 5 triệu" without "5 triệu" is nothing. `merge` puts such a word back
where the draft had it. `keeps_facts` stops a rewrite that dropped one."""

import difflib
import re

_WORD = re.compile(r'[^\W_]+(?:[.,:][0-9]+)*%?', re.UNICODE)
_DIGIT = re.compile(r'\d')

# Every spelling of a refusal, folded to one word so "ko" and "không" compare equal.
_NEGATIONS = {
    'không': 'không', 'ko': 'không', 'kg': 'không', 'hông': 'không', 'hổng': 'không',
    'khỏi': 'khỏi', 'đừng': 'đừng', 'chưa': 'chưa', 'chẳng': 'chẳng', 'chả': 'chẳng',
    'not': 'not', 'never': 'never', 'don': 'not', 'no': 'no',
}  # fmt: skip
_NUMBER_WORDS = frozenset(
    'một hai ba bốn tư năm lăm sáu bảy bẩy tám chín mười mươi chục trăm nghìn ngàn vạn triệu tỷ tỉ rưỡi'
    ' phần'.split()
)
_MAGNITUDES = frozenset('nghìn ngàn triệu tỷ tỉ rưỡi k tr'.split())
MAX_GAP = 5  # words missing in one place; a longer gap is another piece of speech, not a slip
MIN_SHARE = 0.5  # the ear must have heard at least this share of the draft's words


def _tokens(text):
    """[(folded word, start, end)] of `text`."""
    found = []
    for match in _WORD.finditer(str(text or '')):
        word = match.group().casefold()
        found.append((_NEGATIONS.get(word, word), match.start(), match.end()))
    return found


def _is_number(word) -> bool:
    return bool(_DIGIT.search(word)) or word in _NUMBER_WORDS


def _matters(gap, before, after) -> bool:
    """Whether the missing words `gap` carry a refusal or an amount the ear really lost."""
    # A stammer the ear rightly wrote once.
    if gap == before[-len(gap) :] or gap == after[: len(gap)]:
        return False
    if any(word in _NEGATIONS for word in gap):
        return True
    if any(_DIGIT.search(word) for word in gap):
        return True
    beside_figure = any(_DIGIT.search(word) for word in before[-1:] + after[:1])
    if beside_figure:
        # "5 phần trăm" against "5%": already there. "5 triệu" against "5": the size is missing.
        said = before[-1] if before else ''
        return gap[0] in _MAGNITUDES and _DIGIT.search(said) is not None and len(said) <= 3
    return any(word in _NUMBER_WORDS for word in gap)


def merge(draft, heard) -> str:
    """`heard` with the numbers and refusals only `draft` holds put back in their place."""
    draft, heard = str(draft or ''), str(heard or '')
    mine, theirs = _tokens(draft), _tokens(heard)
    if not mine or len(theirs) < MIN_SHARE * len(mine):
        return heard
    left, right = [t[0] for t in mine], [t[0] for t in theirs]
    matcher = difflib.SequenceMatcher(None, left, right, autojunk=False)
    pieces, copied = [], 0
    for kind, a1, a2, b1, _b2 in matcher.get_opcodes():
        if kind != 'delete' or a2 - a1 > MAX_GAP:
            continue
        if not _matters(left[a1:a2], right[:b1], right[b1:]):
            continue
        words = draft[mine[a1][1] : mine[a2 - 1][2]]
        spot = theirs[b1 - 1][2] if b1 else theirs[0][1]
        pieces.append(heard[copied:spot])
        pieces.append(f" {words}" if b1 else f"{words[0].upper()}{words[1:]} ")
        copied = spot
    return ''.join(pieces) + heard[copied:]


def _refusals(text) -> int:
    words = [word for word, _start, _end in _tokens(text)]
    count = 0
    for index, word in enumerate(words):
        if word in _NEGATIONS and word != 'no' and words[index - 1 : index] != [word]:
            count += 1
    return count


def keeps_facts(before, after) -> bool:
    """False when a rewrite lost a figure or a refusal of the sentence it was given."""
    digits_after = ''.join(_DIGIT.findall(str(after or '')))
    for word, _start, _end in _tokens(before):
        figure = ''.join(_DIGIT.findall(word))
        if figure and figure not in digits_after:
            return False
    # "không chín" read as "09": the zeros are where the refusals went.
    zeros = digits_after.count('0') - ''.join(_DIGIT.findall(str(before or ''))).count('0')
    return _refusals(after) + max(0, zeros) >= _refusals(before)
