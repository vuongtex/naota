"""Vietnamese repeating schedules, a short list of fixed forms and nothing else.

A sentence counts only when ALL of it is one of the forms in `_FORMS`. One word more ("bỏ chủ nhật",
"PM", a second hour) and it is refused, with the plain form to send instead: the model that calls the
tool can write a cron line, or split the wish into several jobs, far better than a parser can guess.
Only what nobody but the owner knows (seven in the morning or the evening) is a question for them.

`read` gives None for a sentence that does not speak of repeating ("8h30", "30 phút nữa").
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

CRON, EVERY, ASK, REWRITE = 'cron', 'every', 'ask', 'rewrite'


@dataclass(frozen=True)
class Reading:
    kind: str
    cron: str = ''
    minutes: float = 0.0
    why: str = ''  # ASK: the question for the owner
    start_dropped: bool = False  # EVERY: the sentence named an hour to start at, which a loop has not


class _AskOwner(Exception):
    pass


class _NotAForm(Exception):
    pass


_ONES = 'mot hai ba bon nam sau bay tam chin muoi'.split()
_NUMBERS = {word: str(value) for value, word in enumerate(_ONES, 1)}
_NUMBERS.update({'muoi mot': '11', 'muoi hai': '12', 'muoi lam': '15', 'hai muoi': '20', 'ba muoi': '30'})
_NUMBER_WORDS = re.compile(
    r'\b(' + '|'.join(sorted(_NUMBERS, key=len, reverse=True)) + r')(?= (?:phut|tieng|gio|ngay|tuan|lan)\b)'
)


def _plain(text: str) -> str:
    said = unicodedata.normalize('NFC', str(text or '')).lower().strip().rstrip('.!')
    # Without its marks "tới" (until) would read as "tối" (evening), "mới" as "mỗi", "cũ" as "cứ".
    said = re.sub(r'\b(tới|mới|cũ)\b', r'<\1>', said)
    said = said.replace('bây giờ', 'now')  # flat it would read "bảy giờ", seven o'clock
    flat = unicodedata.normalize('NFD', said.replace('đ', 'd'))
    flat = ''.join(ch for ch in flat if not unicodedata.combining(ch))
    flat = re.sub(r'\s*,\s+', ' , ', flat)
    flat = re.sub(r'(?<=[\w])\s*[-–]\s*(?=t?[2-7]\b|cn\b)', ' den ', flat) if 't2' in flat or 'thu' in flat else flat
    flat = re.sub(r'\s+', ' ', flat).strip()
    return _NUMBER_WORDS.sub(lambda m: _NUMBERS[m.group(1)], flat)


# ------------------------------------------------------------------ pieces
_PART = r'(?:sang|trua|chieu|toi|dem|khuya)'
_CLOCK = (
    r'(?:(?:vao )?(?:luc )?(?:'
    r'(?P<hour>\d{1,2}) ?(?P<mark>h|g|gio|:)(?: ?(?P<minute>\d{2})(?: ?(?:phut|p))?| (?P<half>ruoi)| kem (?P<less>\d{1,2})(?: ?(?:phut|p))?)?'
    rf'(?: (?:buoi )?(?P<part>{_PART}))?'
    r'|(?P<word>nua dem|giua trua)))'
)
_DAILY = r'(?:(?:moi|hang|tung) ngay(?: 1 lan)?|ngay nao cung|1 ngay 1 lan)'
_DAY = r'(?:thu ?(?:[2-7]|hai|ba|tu|nam|sau|bay)|t[2-7]|chu nhat|cn)'
_DAYS = rf'(?P<days>{_DAY}(?:(?: ,| va|,) ?(?:{_DAY}|[2-7]))*|(?:tu )?{_DAY} den {_DAY})'
_WEEKLY = rf'(?:(?:vao )?(?:moi |cac ){_DAYS}|moi tuan (?:1 lan )?(?:vao )?{_DAYS}|(?:vao )?{_DAYS} (?:hang|moi) tuan)'
_MONTHLY = (
    r'(?:(?:vao )?(?:moi|hang) thang (?:1 lan )?(?:vao )?ngay (?P<a>\d{1,2})|(?:vao )?ngay (?P<b>\d{1,2}) (?:hang|moi) thang)'
)
_UNIT_MINUTES = {
    'phut': 1, 'p': 1, 'm': 1, 'min': 1, 'minute': 1,
    'h': 60, 'gio': 60, 'tieng': 60, 'hour': 60,
    'ngay': 1440, 'tuan': 7 * 1440, 'thang': 30 * 1440,
}
_UNIT = '|'.join(sorted(_UNIT_MINUTES, key=len, reverse=True))
_AMOUNT = rf'(?P<n>\d+(?:[.,]\d+)?) ?(?P<unit>{_UNIT})(?: (?P<half>ruoi)|(?: ?(?P<rest>\d{{1,2}}) ?(?:phut|p)|(?<=\dh)(?P<rest2>\d{{2}})))?'
_ONCE = r'(?: 1 lan| moi lan)?'
_START = rf'(?: ,)? bat dau(?: tu| luc| vao)* (?P<start>now|{_CLOCK})'

# Each form is matched against the whole sentence.
_FORMS = {
    'daily': (
        rf'{_DAILY} {_CLOCK}',
        rf'{_CLOCK} {_DAILY}',
        rf'(?:moi|hang) (?:buoi )?(?P<each>{_PART}) {_CLOCK}',
        rf'(?P<each>{_PART}) nao cung {_CLOCK}',
        rf'{_CLOCK}(?P<nao> nao cung)',
        rf'{_CLOCK} moi (?P<each>{_PART})',
        rf'moi (?=\S.* {_PART}$)(?!.* buoi ){_CLOCK}',
    ),
    'weekly': (
        rf'{_WEEKLY} {_CLOCK}',
        rf'{_CLOCK} {_WEEKLY}',
        rf'moi (?P<each>{_PART}) (?P<days>{_DAY}) {_CLOCK}',
        rf'{_CLOCK} {_DAYS}(?P<range>)',
        rf'{_DAYS}(?P<range>) {_CLOCK}',
    ),
    'monthly': (rf'{_MONTHLY} {_CLOCK}', rf'{_CLOCK} {_MONTHLY}'),
    'every': (
        rf'(?P<n>\d+(?:[.,]\d+)?) ?(?P<unit>{_UNIT})',
        rf'(?:moi |cu(?! \d+ ?(?:h|gio)(?: ?\d\d?(?: ?(?:phut|p))?| ruoi)?$) |cach ){_AMOUNT}{_ONCE}',
        rf'{_AMOUNT} (?:1|moi) lan',
        # Not with "8h" or "8 gio": that is once a day at eight, not every eight hours.
        rf'(?:moi|hang) ngay (?=\d+(?:[.,]\d+)? ?(?:phut|p|tieng)\b){_AMOUNT} 1 lan',
        rf'(?:moi|hang|tung) (?P<unit>phut|gio|tieng|ngay|tuan|thang){_ONCE}',
        rf'(?:moi |cu )?(?P<nua>nua) (?:tieng|gio){_ONCE}',
        # A loop has no hour to start from: it runs every N from the moment the owner turns it on.
        rf'(?:moi |cu ){_AMOUNT}{_ONCE}{_START}',
    ),
    'no hour': (
        rf'(?:moi|hang) (?:buoi )?{_PART}',
        rf'{_PART} nao cung',
        rf'{_WEEKLY}',
        rf'{_MONTHLY}',
    ),
}


def _numbered(pattern: str) -> str:
    """Python refuses one group name twice in a pattern; the later one gets a mark at its end."""
    seen: dict = {}

    def rename(found):
        name = found.group(1)
        seen[name] = seen.get(name, 0) + 1
        return f'(?P<{name}{"_" * (seen[name] - 1)}>'

    return re.sub(r'\(\?P<(\w+)>', rename, pattern)


_COMPILED = {name: [re.compile(_numbered(form)) for form in forms] for name, forms in _FORMS.items()}

# Words that make a sentence speak of repeating, so what matches no form is refused, not passed on.
_REPEATS = re.compile(
    r'\b(?:every|hourly|daily|weekly|monthly)\b|^cu\b|/ ?lan\b|'
    rf'\b(?:moi|tung)\b|\bnao cung\b|\b(?:hang|cu|cach) (?:\d|nua\b|phut|gio|tieng|ngay|dem|sang|trua|chieu|toi|tuan|thang|thu|quy|nam)'
    rf'|\b\d+ lan\b|\bcac (?:ngay|thu)\b|\bcuoi tuan\b|\b{_DAY}\b'
)
# "8 giờ tối" once: the reminder store takes "20:00" only, and would read this as eight hours from now.
_ONE_CLOCK = re.compile(r'\d{1,2} ?(?:h|gio) ?toi')


def _hour_of(hour: int, part: str, spoken: bool) -> tuple:
    """(hour on the 24 hour clock, night after midnight)."""
    if hour > 23:
        raise _NotAForm
    if not part:
        if spoken and 1 <= hour <= 12:
            raise _AskOwner(f'{hour} giờ sáng hay {hour} giờ tối')
        return hour, False
    night = part in ('dem', 'khuya')
    if hour == 12 and (night or part == 'toi'):
        return 0, True
    as_said, add_twelve = {
        'sang': (range(0, 12), ()),
        'trua': ((10, 11, 12, 13, 14), (1, 2)),
        'chieu': (range(13, 20), range(1, 8)),
        'toi': (range(17, 24), range(6, 12)),
    }.get(part, ((0, 1, 2, 3, 4, *range(20, 24)), range(8, 12)))
    if hour in as_said:
        return hour, night and hour < 5
    if hour in add_twelve:
        return hour + 12, False
    raise _NotAForm


def _group(found, name: str) -> str:
    groups = found.groupdict()
    return next((groups[key] for key in groups if key.rstrip('_') == name and groups[key]), '')


def _time_of(found) -> tuple:
    """(minute, hour, night after midnight) of the one clock time in a form."""
    word = _group(found, 'word')
    if word:
        return (0, 0, True) if word == 'nua dem' else (0, 12, False)
    part, each = _group(found, 'part'), _group(found, 'each')
    if (part and each and part != each) or (_group(found, 'nao') or 'nao' in found.re.groupindex) and not part:
        raise _NotAForm
    hour, late = _hour_of(int(_group(found, 'hour')), part or each, _group(found, 'mark') == 'gio')
    minute, less = int(_group(found, 'minute') or 0), int(_group(found, 'less') or 0)
    if minute > 59 or less > 59 or (_group(found, 'mark') == ':' and not _group(found, 'minute')):
        raise _NotAForm
    if _group(found, 'half'):
        minute = 30
    if less:
        late = late or hour == 0  # back into the evening before: another day for a weekday
        hour, minute = (hour - 1) % 24, 60 - less
    return minute, hour, late


_DAY_NUMBERS = {'chu nhat': 0, 'cn': 0, 'hai': 1, 'ba': 2, 'tu': 3, 'nam': 4, 'sau': 5, 'bay': 6}


def _weekdays(text: str) -> str:
    text = re.sub(r'^tu (?=thu|t\d|chu|cn)', '', text)
    named = re.findall(r'chu nhat|\bcn\b|(?<=thu )\w+|(?<=thu)\d|(?<=t)\d|(?<![\w])[2-7]\b', text)
    days = [_DAY_NUMBERS[name] if name in _DAY_NUMBERS else int(name) - 1 for name in named]
    if ' den ' in text:
        first, last = days[0], days[-1] or 7
        if not 0 < first < last:
            raise _NotAForm
        days = [day % 7 for day in range(first, last + 1)]
    return ','.join(str(day) for day in dict.fromkeys(days))


def _minutes_of(found) -> float:
    if _group(found, 'nua'):
        return 30.0
    unit = _UNIT_MINUTES[_group(found, 'unit')]
    amount = _group(found, 'n')
    minutes = float(amount.replace(',', '.') if amount else 1) * unit
    rest = _group(found, 'rest') or _group(found, 'rest2')
    # "half" may belong to the hour a loop starts at; the amount's own group carries no mark.
    if found.groupdict().get('half') and amount:
        minutes += unit / 2
    if rest:
        if unit != 60:
            raise _NotAForm
        minutes += int(rest)
    if minutes <= 0:
        raise _NotAForm
    return minutes


def _reading(form: str, found) -> Reading:
    if form == 'no hour':
        raise _AskOwner('lúc mấy giờ')
    if form == 'every':
        minutes, starts = _minutes_of(found), _group(found, 'start') not in ('', 'now')
        if starts and minutes >= 1440:
            raise _NotAForm  # whole days at an hour: a cron line keeps that hour, a loop would not
        return Reading(EVERY, minutes=minutes, start_dropped=starts)
    minute, hour, late = _time_of(found)
    if form == 'daily':
        return Reading(CRON, cron=f'{minute} {hour} * * *')
    if late:
        raise _AskOwner('đêm hôm đó hay rạng sáng hôm sau')
    if form == 'weekly':
        days = _weekdays(_group(found, 'days'))
        if 'range' in found.re.groupindex and ',' not in days:
            raise _NotAForm  # one day and no word of repeating: maybe just this once
        return Reading(CRON, cron=f'{minute} {hour} * * {days}')
    day = int(_group(found, 'a') or _group(found, 'b'))
    if day > 31 or day < 1:
        raise _NotAForm
    if day > 28:
        raise _AskOwner(f'tháng không có ngày {day} thì làm sao')
    return Reading(CRON, cron=f'{minute} {hour} {day} * *')


def read(schedule: str) -> Reading | None:
    """The repeating schedule in `schedule`; ASK or REWRITE when it is none of the forms; None when
    it repeats nothing."""
    text = _plain(schedule)
    for form, patterns in _COMPILED.items():
        for pattern in patterns:
            found = pattern.fullmatch(text)
            if not found:
                continue
            try:
                return _reading(form, found)
            except _AskOwner as question:
                return Reading(ASK, why=str(question))
            except _NotAForm:
                return Reading(REWRITE)
    return Reading(REWRITE) if _REPEATS.search(text) or _ONE_CLOCK.fullmatch(text) else None
