"""Read a repeating schedule said in Vietnamese ("mỗi thứ hai lúc 7 rưỡi sáng") or refuse it.

The sentence is taken apart: how often, on which days, at which hour. Whatever is left over must be
plain words; a number, an hour or a day this module did not understand makes the whole sentence
UNCLEAR, and so does a schedule that neither an interval nor a cron line can hold. Naota then asks the
owner. A wrong guess would run the job at the wrong hour for weeks before anybody notices.

`read` gives None for a sentence that does not speak of repeating ("8h30", "30 phút nữa").
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

CRON, EVERY, UNCLEAR = 'cron', 'every', 'unclear'


@dataclass(frozen=True)
class Reading:
    kind: str
    cron: str = ''
    minutes: float = 0.0
    why: str = ''  # what to ask the owner, Vietnamese like the other tool answers


class _Unclear(Exception):
    pass


# ------------------------------------------------------------------ words to plain tokens
_ONES = 'mot hai ba bon nam sau bay tam chin'.split()
_TAILS = {'mot': 1, 'hai': 2, 'ba': 3, 'bon': 4, 'tu': 4, 'lam': 5, 'nam': 5, 'sau': 6, 'bay': 7, 'tam': 8, 'chin': 9}
_UNIT_WORDS = 'phut|tieng|gio|ngay|tuan|thang|lan'


def _number_words() -> dict:
    words = {word: value for value, word in enumerate(_ONES, 1)}
    words['muoi'] = 10
    words.update({f'muoi {tail}': 10 + value for tail, value in _TAILS.items()})
    for tens in range(2, 6):
        head = f'{_ONES[tens - 1]} muoi'
        words[head] = tens * 10
        words.update({f'{head} {tail}': tens * 10 + value for tail, value in _TAILS.items()})
    return words


_NUMBERS = _number_words()
_NUMBER_RE = re.compile(
    r'\b(' + '|'.join(sorted(_NUMBERS, key=len, reverse=True)) + rf')(?=\s+(?:{_UNIT_WORDS})\b)'
)
# Dates of the past or present: what the job is about, not when it runs.
_ABOUT = re.compile(
    r'\b(?:ngay|tuan|thang|nam|hom|quy|bay gio|gio)\s+(?:nay|qua|truoc)\b|\bbay gio\b'
    r'|\b(?:bat dau\s+)?(?:tu\s+)?(?:ngay\s+)?mai\b(?!\s*\d)|\btu hom nay\b'
    r'|\b(?:doanh thu|bao cao|tong ket)(?:\s+(?:theo\s+)?(?:ngay|tuan|thang)\b(?!\s*\d))?'
)


def _plain(text: str) -> str:
    said = unicodedata.normalize('NFC', str(text or '')).lower()
    if any(unicodedata.decomposition(ch) or ch == 'đ' for ch in said):
        said = re.sub(r'\bngay\b', ' ', said)  # "at once"; the day is written "ngày"
        said = re.sub(r'((?:phút|tiếng|giờ|ngày|tuần|tháng)\s+)tới\b(?!\s*\d)', r'\1nữa', said)
        said = re.sub(r'\btới\b', ' den ', said)  # "until", not "tối"
        said = re.sub(r'\b(?:mới|cũ)\b', ' ', said)  # "new", "old", not "mỗi", "cứ"
    flat = unicodedata.normalize('NFD', said.replace('đ', 'd'))
    flat = ''.join(ch for ch in flat if not unicodedata.combining(ch))
    flat = re.sub(r'(?<=[\dha-z])\s*[-–]\s*(?=[\dt])', ' den ', flat)
    flat = re.sub(r'[^\w:.,/<>]+', ' ', flat)
    flat = re.sub(r'(?<!\d)[.,]|[.,](?!\d)', ' , ', flat)
    flat = _NUMBER_RE.sub(lambda m: str(_NUMBERS[m.group(1)]), flat)
    return re.sub(r'\s+', ' ', flat).strip()


# ------------------------------------------------------------------ clock times
_PART = r'(?:rang sang|sang som|sang|trua|chieu|toi|dem khuya|dem|khuya)'
_EVERY = r'(?:moi|hang|tung|cac)'
_CLOCK_RE = re.compile(
    rf'\b(?:(?:buoi\s+)?(?P<before>{_PART})\s+)?(?:(?:luc|vao)\s+)?'
    r'(?P<hour>\d{1,2})\s*(?P<mark>h|g|gio|:)(?![a-z])\s*'
    r'(?:(?P<half>ruoi)\b|kem\s+(?P<less>\d{1,2})(?:\s*(?:phut|p)\b)?|(?P<minute>\d{2})(?!\d)(?:\s*(?:phut|p)\b)?)?'
    rf'(?:\s*(?:buoi\s+)?(?P<after>{_PART})\b)?'
)
_MIDNIGHT = re.compile(r'\b(?:luc\s+)?(?:nua dem)\b')
_NOON = re.compile(r'\b(?:luc\s+)?(?:giua trua|dung trua)\b')


@dataclass(frozen=True)
class _Clock:
    hour: int
    minute: int
    late: bool = False  # said as night although the calendar day has changed: which day is meant?


def _hour_of(hour: int, part: str, spoken: bool) -> tuple:
    """(hour on the 24 hour clock, night after midnight) or _Unclear."""
    if hour > 23:
        raise _Unclear(f'không có {hour} giờ')
    night = part.startswith(('dem', 'khuya'))
    if not part:
        if spoken and 1 <= hour <= 12:
            raise _Unclear(f'{hour} giờ sáng hay {hour} giờ tối')
        return hour, False
    fits = {
        'sang': (range(0, 12), range(0)),
        'rang sang': (range(0, 7), range(0)),
        'sang som': (range(3, 9), range(0)),
        'trua': ((10, 11, 12, 13, 14), (1, 2)),
        'chieu': (range(12, 20), range(1, 8)),
        'toi': (range(17, 24), range(5, 12)),
    }
    as_said, add_twelve = fits.get(part, ((0, 1, 2, 3, 4, *range(20, 24)), range(8, 12)))
    if hour == 12 and (night or part == 'toi'):
        return 0, True
    if hour in as_said and not (part == 'chieu' and hour == 12):
        return hour, night and hour < 5
    if hour in add_twelve:
        return hour + 12, False
    raise _Unclear(f'giờ "{hour}" không khớp với buổi đã nói')


def _clock_from(found, spare_part: str) -> _Clock:
    part = found['after'] or found['before'] or spare_part
    hour, late = _hour_of(int(found['hour']), part or '', found['mark'] == 'gio')
    minute = 30 if found['half'] else int(found['minute'] or 0)
    if minute > 59 or int(found['less'] or 0) > 59:
        raise _Unclear('số phút')
    if found['less']:
        hour, minute = (hour - 1) % 24, (60 - int(found['less'])) % 60
    return _Clock(hour, minute, late)


# ------------------------------------------------------------------ how often
_UNIT_MINUTES = {
    'phut': 1, 'p': 1, 'm': 1, 'min': 1, 'minute': 1, 'minutes': 1,
    'h': 60, 'gio': 60, 'tieng': 60, 'hour': 60, 'hours': 60,
    'ngay': 1440, 'tuan': 7 * 1440, 'thang': 30 * 1440,
}
_UNIT = '|'.join(sorted(_UNIT_MINUTES, key=len, reverse=True))
_AMOUNT = (
    rf'(?P<n>\d+(?:[.,]\d+)?|nua)\s*(?P<unit>{_UNIT})(?![a-z])'
    r'(?:\s*(?P<half>ruoi)\b|\s*(?P<rest>\d{1,2}(?=\s*(?:phut|p|m)\b)|\d{2}(?!\d|\s*(?:lan|h|g|gio|:)))(?:\s*(?:phut|p|m)\b)?)?'
)
_ONCE = r'(?:\s*(?:moi|1|mot)\s+lan)'
_INTERVALS = (
    re.compile(rf'\b(?:(?:moi|cu|cach)\s+)+{_AMOUNT}(?!\s*(?:sang|trua|chieu|toi|dem|khuya)\b)(?:\s+(?:thi|lai)\b)?{_ONCE}?'),
    re.compile(rf'(?<![\d:]){_AMOUNT}{_ONCE}'),
)
_EVERY_UNIT = re.compile(rf'\b(?:moi|hang|tung|cu)\s+(?P<unit>phut|tieng|gio)(?![a-z])(?!\s+\d){_ONCE}?')


def _amount(found) -> float:
    unit = found['unit']
    count = 0.5 if found['n'] == 'nua' else float(found['n'].replace(',', '.'))
    if found['half']:
        count += 0.5
    minutes = count * _UNIT_MINUTES[unit]
    if found['rest']:
        if _UNIT_MINUTES[unit] != 60:
            raise _Unclear('khoảng cách giữa hai lần')
        minutes += int(found['rest'])
    if minutes <= 0:
        raise _Unclear('khoảng cách giữa hai lần')
    return minutes


# ------------------------------------------------------------------ which days
_DAY = r'(?:thu\s*(?:[2-7]|hai|ba|tu|nam|sau|bay)\b|t[2-7]\b|chu nhat|cn\b)'
_DAY_LIST = re.compile(
    rf'\b(?:(?:vao|tu)\s+)?(?:{_EVERY}\s+(?:tuan\s+)?(?:vao\s+)?(?:ngay\s+)?)?{_DAY}'
    rf'(?:\s*(?:,|va|den|den het)?\s*(?:{_DAY}|(?:[2-7]|hai|ba|tu|nam|sau|bay)\b(?!\s*(?:h|g|gio|:|phut|tieng)(?![a-z]))))*'
    r'(?:\s+(?:nao|hang tuan|moi tuan))?'
)
_DAY_TOKEN = re.compile(r'chu nhat|\bcn\b|\bden\b|\b(?:hai|ba|tu|nam|sau|bay)\b|[2-7]')
_DAY_NUMBERS = {'hai': 1, 'ba': 2, 'tu': 3, 'nam': 4, 'sau': 5, 'bay': 6}
_MONTH_DAY = re.compile(
    r'\b(?:(?:vao\s+)?(?:moi|hang)\s+thang\s+(?:vao\s+)?ngay\s+(?P<a>\d{1,2}(?:\s*(?:,|va|ngay)\s*\d{1,2}\b(?!\s*(?:h|g|gio|:)))*)'
    r'|ngay\s+(?P<b>\d{1,2}(?:\s*(?:,|va|ngay)\s*\d{1,2}\b)*)\s+(?:cua\s+)?(?:moi|hang)\s+thang)(?![\d/:])'
)
_DAILY = re.compile(
    rf'\b(?:moi|hang|tung)\s+(?:ngay|(?:buoi\s+)?(?P<part>{_PART})(?!\s+(?:thu\b|chu nhat|cn\b)))\b'
    r'|\bngay nao\b(?:\s+cung\b)?|\bmoi ngay\b'
)
_PART_EVERY = re.compile(rf'\b(?P<part>{_PART})\s+nao\b(?:\s+cung\b)?|\b(?P<part2>{_PART})\s+(?=(?:hang|moi)\s+ngay\b)')
_PERIOD = re.compile(r'\b(?:moi|hang)\s+(?P<unit>tuan|thang)\b')


def _weekdays(text: str) -> str:
    """'1-5' or '1,3,5' for cron, from a run of day names."""
    days: list = []
    until = False
    for token in _DAY_TOKEN.findall(re.sub(r'\bhang tuan\b|\btu\s+(?=thu|t[2-7]|chu|cn)', ' ', text)):
        if token == 'den':
            until = True
            continue
        day = 0 if token in ('chu nhat', 'cn') else _DAY_NUMBERS.get(token)
        day = int(token) - 1 if day is None else day
        if until:
            first, last = days[-1], day or 7
            if last <= first:
                raise _Unclear('các thứ trong tuần')
            days += [number % 7 for number in range(first + 1, last + 1)]
        else:
            days.append(day)
        until = False
    return ','.join(str(day) for day in dict.fromkeys(days))


# Left over, these still say something about WHEN.
_STILL_TIME = re.compile(
    r'\d|\blam viec\b|\bhanh chinh\b|<daily>\s+(?:thuong|chan|le|nghi)\b|<at>\s*(?:den|tu)|\b(?:den|tu|truoc|sau|tru|ngoai)\s*<|\b(?:gio|tieng|phut|ngay|tuan|thang|ruoi|kem|'
    r'cuoi|dau tien|giua|mung|mong|ram|am lich|nghi|le|tet|sang|trua|chieu|toi|dem|khuya|chu nhat|cn)\b|\bthu\s+\w+\s+(?:dau|cuoi)|'
    r'\btru\s+(?:thu|chu|ngay)|\b(?:hai|ba|bon|may|vai|nhieu)\s+lan\b'
)
_REPEATS = re.compile(
    rf'\b(?:moi|tung)\b|\bnao cung\b|\bcach\s+\d|'
    rf'\b(?:hang|cu)\s+(?:\d|nua\b|{_UNIT}|{_PART}|thu\b|nam\b|quy\b)|\b(?:1|mot|moi) lan\b|\bcac (?:ngay|thu)\b|{_DAY}\s*(?:den|,|va)\s*{_DAY}'
)
_BARE = re.compile(rf'(?P<n>\d+(?:[.,]\d+)?)\s*(?P<unit>{_UNIT})')


class _Sentence:
    """The words of one schedule; `take` cuts a piece out and leaves its mark."""

    def __init__(self, text: str):
        self.words = text

    def take(self, pattern, mark: str) -> list:
        found = list(pattern.finditer(self.words))
        self.words = pattern.sub(f' {mark} ', self.words)
        return found


def _step(minutes: float, clocks: list, days: str, is_range: bool) -> str:
    """Cron for "every N" that starts at an hour, ends at one or keeps to some days."""
    whole = int(minutes)
    hours, rest = divmod(whole, 60)
    if whole != minutes or whole >= 1440:
        raise _Unclear('lịch này không đặt được bằng một dòng, cần tách ra')
    if rest and hours:
        raise _Unclear('lịch này không đặt được bằng một dòng, cần tách ra')
    if is_range:
        first, last = clocks
        if not hours or first.minute != last.minute or last.hour <= first.hour:
            raise _Unclear('lần cuối trong ngày là mấy giờ')
        listed = range(first.hour, last.hour + 1, hours)
        return f'{first.minute} {",".join(map(str, listed))} * * {days}'
    if 1440 % whole:
        raise _Unclear('khoảng cách này không chia đều một ngày')
    start = clocks[0] if clocks else _Clock(0, 0)
    if hours:
        listed = sorted((start.hour + hours * turn) % 24 for turn in range(24 // hours))
        return f'{start.minute} {",".join(map(str, listed))} * * {days}'
    if 60 % whole:
        raise _Unclear('khoảng cách này không chia đều một giờ')
    listed = range(start.minute % whole, 60, whole)
    return f'{",".join(map(str, listed))} * * * {days}'


def _understand(text: str) -> Reading:
    said = _Sentence(_ABOUT.sub(' ', text))
    midnight, noon = said.take(_MIDNIGHT, '<at>'), said.take(_NOON, '<at>')
    intervals = [_amount(found) for pattern in _INTERVALS for found in said.take(pattern, '<every>')]
    intervals += [float(_UNIT_MINUTES[found['unit']]) for found in said.take(_EVERY_UNIT, '<every>')]
    month_days = [found['a'] or found['b'] for found in said.take(_MONTH_DAY, '<days>')]
    week_days = [found.group(0) for found in said.take(_DAY_LIST, '<days>')]
    parts = [found['part'] or found['part2'] for found in said.take(_PART_EVERY, '<daily>')]
    # "mỗi tối 9 giờ": the part of the day belongs to the hour, the word before it makes it daily.
    daily = said.take(_DAILY, '<daily>')
    parts += [found['part'] for found in daily if found['part']]
    periods = [found['unit'] for found in said.take(_PERIOD, '<period>')]
    raw_clocks = said.take(_CLOCK_RE, '<at>')
    said.take(re.compile(r'\bmoi\s+(?=<at>)'), '<daily>')  # "mỗi 7 giờ sáng"
    loose = re.findall(rf'\b(?:buoi\s+)?({_PART})\b', said.words)
    said.take(re.compile(rf'\b(?:buoi\s+)?{_PART}\b'), ' ')
    parts += [part for part in loose if part not in parts]
    is_daily = bool(daily) or '<daily>' in said.words
    if len(parts) > 1:
        raise _Unclear('buổi nào trong ngày')
    clocks = [_clock_from(found, parts[0] if parts else '') for found in raw_clocks]
    clocks += [_Clock(0, 0, True) for _ in midnight]
    clocks += [_Clock(12, 0) for _ in noon]
    is_range = bool(re.search(r'<at>\s*(?:den|cho den)(?: het)?\s*<at>', said.words)) and len(clocks) == 2
    if is_range:
        said.take(re.compile(r'(?:\btu\s+)?<at>\s*(?:den|cho den)(?: het)?\s*<at>'), ' ')
    said.take(re.compile(r'\b(?:bat dau|ke tu|tu|luc|vao)(?:\s+(?:luc|tu|vao))*\s*<at>'), '<from>')
    said.take(re.compile(r'\b(?:1|mot) lan\b'), ' ')
    if len(intervals) > 1 or len(month_days) + len(week_days) > 1:
        raise _Unclear('nhiều lịch trong một câu')
    left = _STILL_TIME.search(said.words)
    if left:
        raise _Unclear('phần còn lại của câu có giờ hoặc ngày chưa rõ')

    if month_days:
        numbers = [int(number) for number in re.findall(r'\d+', month_days[0])]
        if not all(1 <= number <= 28 for number in numbers):
            raise _Unclear('tháng thiếu ngày đó thì làm sao')
        on = f'{",".join(map(str, sorted(set(numbers))))} * *'
    else:
        on = f'* * {_weekdays(week_days[0]) if week_days else "*"}'
    if (month_days or week_days) and any(clock.late for clock in clocks):
        raise _Unclear('đêm hôm đó hay đêm hôm trước')

    if intervals:
        minutes = intervals[0]
        days = on.split()[2]
        if month_days or periods:
            raise _Unclear('nhiều lịch trong một câu')
        if minutes == 1440 and clocks and not is_range:
            intervals = []
        elif clocks or week_days:
            if len(clocks) > 1 and not is_range:
                raise _Unclear('nhiều lịch trong một câu')
            return Reading(CRON, cron=_step(minutes, clocks, days, is_range))
        elif parts:
            raise _Unclear('từ mấy giờ đến mấy giờ')
        else:
            return Reading(EVERY, minutes=minutes)
    if is_range:
        raise _Unclear('trong khoảng đó cách bao lâu một lần')
    if not (is_daily or month_days or week_days or intervals or not periods):
        if clocks or parts:
            raise _Unclear('vào ngày nào')
        return Reading(EVERY, minutes=float(_UNIT_MINUTES[periods[0]]))
    if not clocks:
        if is_daily and not parts and not month_days and not week_days:
            return Reading(EVERY, minutes=1440.0)
        raise _Unclear('lúc mấy giờ')
    if not (is_daily or month_days or week_days or not intervals):
        raise _Unclear('bao lâu một lần')
    if not (is_daily or month_days or week_days) and '<every>' not in said.words:
        raise _Unclear('bao lâu một lần')
    if len({clock.minute for clock in clocks}) > 1:
        raise _Unclear('các giờ lẻ phút khác nhau, cần tách thành nhiều lịch')
    hours = ','.join(map(str, sorted({clock.hour for clock in clocks})))
    return Reading(CRON, cron=f'{clocks[0].minute} {hours} {on}')


def read(schedule: str) -> Reading | None:
    """The repeating schedule in `schedule`, an UNCLEAR reading, or None when it repeats nothing."""
    text = _plain(schedule)
    bare = _BARE.fullmatch(text)
    if bare:
        # "120m", "2 tiếng" with nothing else.
        minutes = float(bare['n'].replace(',', '.')) * _UNIT_MINUTES[bare['unit']]
        return Reading(EVERY, minutes=minutes) if minutes > 0 else Reading(UNCLEAR, why='bao lâu một lần')
    if not _REPEATS.search(text):
        return None
    try:
        return _understand(text)
    except _Unclear as problem:
        return Reading(UNCLEAR, why=str(problem))
