"""Hides credentials in text before NAOTA stores it, shows it or hands it to a model.

NAOTA keeps a daily chat log in a folder that owners often push to git, lets models read terminal
output, and reports failed connections in chat and in the server log. All of that text passes
through `redact_secrets`, which replaces passwords, tokens and keys and leaves the rest untouched.
A missed secret may become public for good; a hidden ordinary value makes a log or a piece of code
useless, so every rule here looks at the value as well as at its label.

How it works: each scanner finds an anchor (a field name, a header, `://`, a vendor prefix...),
reads the value next to it, and returns edits `(start, end, new text)`. Scanners only move forward,
and the places where a value may end are remembered, so time grows linearly with the text.
"""

import base64
import binascii
import collections
import math
import re
import unicodedata

_HIDDEN = '***'
_SHORT_VIEW_FROM = 20  # shorter values would show half of themselves or more
_SAMPLE = 400  # characters looked at when judging a value; the whole value is still masked
_MAX_ROUNDS = 5

# Strength of a field name, see secret_key_strength().
_PASSWORD = 'password'  # any value is a secret and never shown, not even in part
_SECRET = 'secret'  # any value is a secret
_OPAQUE = 'opaque'  # a secret only when the value looks machine-made


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------


def _apply(text, edits):
    """`text` with the edits made. Edits are in order and do not overlap."""
    if not edits:
        return text
    parts = []
    last = 0
    for start, end, new in edits:
        parts.append(text[last:start])
        parts.append(new)
        last = end
    parts.append(text[last:])
    return ''.join(parts)


class _NextStop:
    """Where the next match of a pattern begins.

    Thousands of labels may share one far-away stop; remembering it keeps the scan linear. A few
    answers are kept, since a scanner looks at the word behind a value and then goes back."""

    def __init__(self, pattern, text):
        self._pattern = pattern
        self._text = text
        self._known = collections.deque(maxlen=4)  # (asked, found)
        self._trimmed = {}

    def after(self, pos):
        for asked, found in self._known:
            if asked <= pos <= found:
                return found
        match = self._pattern.search(self._text, pos)
        found = match.start() if match else len(self._text)
        self._known.appendleft((pos, found))
        return found

    def after_trimmed(self, pos, punctuation):
        """The same without the punctuation that ends a sentence, but not before `pos`."""
        end = self.after(pos)
        if end not in self._trimmed:
            kept = end
            while kept and self._text[kept - 1] in punctuation:
                kept -= 1
            self._trimmed[end] = kept
        return max(pos, self._trimmed[end])


# Blanks looked at behind a value. Many values may end at the same long run of blanks, so it is
# read only so far; nobody aligns text more than this.
_NEAR_BLANKS = r'[ \t]{0,200}'

_ESCAPED_OR_QUOTE = re.compile(r'\\.|"', re.S)


class _Line:
    """Follows a scanner: where the current line starts, and whether a "..." string is open.

    A log line inside a JSON string must be masked without eating the end of that string."""

    def __init__(self, text):
        self._text = text
        self._at = 0
        self.start = 0
        self.in_string = False

    def move(self, pos):
        if pos <= self._at:
            return
        newline = max(
            self._text.rfind('\n', self._at, pos),
            self._text.rfind('\r', self._at, pos),
        )
        if newline >= 0:
            self.start = self._at = newline + 1
            self.in_string = False
        if _ESCAPED_OR_QUOTE.findall(self._text, self._at, pos).count('"') % 2:
            self.in_string = not self.in_string
        self._at = pos


_OPENING = re.compile(r'(\\*)(["\'])')
# The quote after `password=` may end the string that the name stands in: ("password=" + pw).
_CLOSING_QUOTE = re.compile(
    r'\\*["\'](?:[ \t]|\\+[nr]|\+ ?\w+ ?\+|[,)\]}]+(?=[\s"\'\\;]|$))'
)
_AFTER_A_STRING = re.compile(r'(?:[ \t]|\\+[nrt]){0,200}[,:\]}]')
_QUOTE_MARKS = {
    '"': re.compile(r'\\+|"|[\r\n]'),
    "'": re.compile(r'\\+|\'|[\r\n]'),
    # The value sits in '...' inside a "..." string: the outer quote ends it as well.
    "'inside": re.compile(r'\\+|["\']|[\r\n]'),
}


def _quoted_value(text, pos, in_string=False):
    """Reads the quoted value whose opening quote is at `pos`: (start, end, closed), or None.

    JSON may be encoded several times, which puts 1, 3, 7... backslashes before each quote. With
    `depth` of them before the opening quote, the closing one has the same number, plus pairs that
    belong to the value. Fewer means that an outer string ends. A value never leaves its line."""
    opening = _OPENING.match(text, pos)
    if not opening:
        return None
    depth = len(opening.group(1))
    quote = opening.group(2)
    marks = _QUOTE_MARKS["'inside" if in_string and quote == "'" else quote]
    start = opening.end()
    slashes = 0
    slashes_end = -1
    string_end = None  # where a string of a JSON text inside this JSON text may end
    for mark in marks.finditer(text, start):
        found = mark.group()
        at = mark.start()
        if found[0] == '\\':
            slashes = len(found)
            slashes_end = mark.end()
            continue
        if found in '\r\n':
            return start, at, False
        before = slashes if slashes_end == at else 0
        if found != quote and before % 2 and string_end is None:
            if _AFTER_A_STRING.match(text, at + 1):
                string_end = at - before
        if before < depth:
            return start, at - before, False
        if (before - depth) % (2 * (depth + 1)) == 0:
            if found != quote and string_end is not None:
                return start, string_end, False
            return start, at - depth, found == quote
    return start, len(text), False


# ---------------------------------------------------------------------------
# Judging a value
# ---------------------------------------------------------------------------

_MASKED = re.compile(
    r'\*+|[xX]{3,}|[\u2022\u25cf]+.{0,4}|[\[<(](?:redacted|hidden|masked)[\])>]'
    r'|[^\r\n]{6}\.\.\.[^\r\n]{4}|\d{6,}:\*{3}',
    re.I,
)
_TEMPLATE = re.compile(
    r'\$\w+|\$\{+[^{}]*\}*|\$\([^()]*\)?|%\w+%|%\(\w+\)s|%[sdr]|\{+[^{}]*\}*|<[^<>]*>?|\?'
)
_NOT_TEMPLATE = re.compile(r'[^\W_]|[!#^*~]')
_EXAMPLE = re.compile(r'your(?:[_\-][a-z]+)+', re.I)  # your-strong-password
_BIND_NAME = re.compile(r':[A-Za-z_]\w*')
_WORD_CHAR = re.compile(r'[^\W_]')
_PLAIN_NAME = re.compile(r'[A-Za-z_]+')
_DOTTED_NAME = re.compile(r'[A-Za-z_$][\w$]*(?:(?:\.|\?\.|->)[A-Za-z_$][\w$]*)+')
_CALL_OR_INDEX = re.compile(r'[A-Za-z_$][\w$]*(?:(?:\.|\?\.|->|::)[A-Za-z_$][\w$]*)*[(\[]')
_LINK = re.compile(r'[A-Za-z][A-Za-z0-9+.\-]*:/')
_LETTER = re.compile(r'[^\W\d_]')
_DIGIT = re.compile(r'\d')
_PASSWORD_SYMBOL = re.compile(r'[!@#$%^&*+=~]')

# No value at all, wherever it stands.
_NO_VALUE = frozenset('true false !0 !1 yes no on off none null nil undefined nan'.split())
# Type names, rules and results. In DB_PASSWORD=pass or in a link they would be real passwords.
_SETTINGS = _NO_VALUE | frozenset(
    'str string bytes byte int integer float bool boolean number text any object char varchar '
    'required optional secretstr ok pass passed include omit same-origin'.split()
)
# Words that follow a label in an ordinary sentence. Folded: lower case, no accents.
_ORDINARY = frozenset(
    'a an and are as at auth authentication authorization await be been bearer before below by '
    'can cannot changed correct default disabled do does empty enabled example expired failed '
    'field flag for forgot from function has have header here hidden if in incorrect input '
    'invalid is it local match may mismatch missing must new not nothing of ok only option or '
    'parameter please private protected public removed reset scheme should strong switch that '
    'the then this to too unchanged unknown unset updated use used value variable was weak when '
    'will with wrong you your '
    'khong chua anh chi em ban trong duoc sai dung thieu bat buoc giong truoc nguoi'.split()
)
# One unaccented Vietnamese syllable (`truong`, `nghieng`) is a word, not a password.
_SYLLABLE = re.compile(
    r'(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?[aeiouy]{1,3}(?:ch|ng|nh|[cmnpt])?'
)


def _fold(text):
    """Lower case without accents, for looking a word up. Never returned to the caller."""
    parts = unicodedata.normalize('NFD', text.lower())
    return ''.join(c for c in parts if not unicodedata.combining(c)).replace('\u0111', 'd')


def _is_placeholder(value, words=_SETTINGS):
    """Nothing, one of `words`, a template or an existing mask: there is no secret to hide."""
    if not _WORD_CHAR.search(value) or _MASKED.fullmatch(value):
        return True
    if value.lower() in words or _BIND_NAME.fullmatch(value) or _EXAMPLE.fullmatch(value):
        return True
    # `${USER}:${PW}` is made of templates only, `$ecretPassw0rd!` is not.
    return value[0] in '${%<?' and not _NOT_TEMPLATE.search(_TEMPLATE.sub('', value))


def _is_mixed(value):
    return bool(_LETTER.search(value) and _DIGIT.search(value))


def _looks_like_password(value):
    """A letter with a digit, or a letter with a symbol inside the word (`anh!yeu`)."""
    if _is_mixed(value):
        return True
    if not value.isascii() or not _LETTER.search(value):
        return False
    return bool(_PASSWORD_SYMBOL.search(value, 1, len(value) - 1))


_WHOLE_NUMBER = re.compile(r'\d{6,}')
_UUID = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', re.I)
_DATE = re.compile(r'\d{4}-\d\d-\d\d(?:[T_ ][\d:.\-+]*Z?)?')
_ALNUM_RUN = re.compile(r'[A-Za-z0-9]+')
# The parts a reader sees in a name: `shopConfig2026` is shop, Config, 2026.
_PIECE = re.compile(r'[A-Z]?[a-z]+|[A-Z]+(?![a-z])|[A-Z]|\d+')
# Letters that often follow each letter in English and unaccented Vietnamese words, counted over
# NAOTA's own documentation. They cover nine of ten letter pairs there, but only three of ten in
# random text, so a dozen letters are enough to tell a word from a key.
_FOLLOWERS = {
    'a': 'bcdgiklmnoprstuvy',
    'b': 'aeilou',
    'c': 'aehklortu',
    'd': 'aeiosu',
    'e': 'acdeflmnoprstuvwx',
    'f': 'aeio',
    'g': 'aehioru',
    'h': 'aeiou',
    'i': 'acdeglmnorstuv',
    'k': 'ehis',
    'l': 'adeilosuy',
    'm': 'aeiopu',
    'n': 'acdeghinostu',
    'o': 'acdiklmnoprstuvw',
    'p': 'aehiloprstu',
    'q': 'u',
    'r': 'adeikmnorstuy',
    's': 'acehikostu',
    't': 'acehiorstu',
    'u': 'aceilnoprsty',
    'v': 'aeiou',
    'w': 'aehio',
    'y': 'e',
}
_LONG_ENOUGH_TO_READ = 14
_NEVER_IN_A_KEY = re.compile(r'[=:?&()\[\]{}<>\\]+')


def _is_word(piece):
    """Whether letters read like a word; short pieces must do so in every pair."""
    piece = piece.lower()
    pairs = sum(after in _FOLLOWERS.get(letter, '') for letter, after in zip(piece, piece[1:]))
    return len(piece) >= 3 and pairs >= 0.7 * (len(piece) - 1)


def _reads_like_words(runs):
    """At least half of a long value is made of words, or of numbers between separators."""
    read = 0
    for run in runs:
        if run.isdigit() or len(run) < 3:
            read += len(run)
        else:
            read += sum(len(piece) for piece in _PIECE.findall(run) if _is_word(piece))
    return 2 * read >= sum(map(len, runs))


def _is_random_run(run):
    """A short run without a break: names have long pieces, random text changes all the time."""
    size = len(run)
    if size < 8 or run.isdigit():
        return False
    pieces = _PIECE.findall(run)
    average = size / len(pieces)
    if sum(piece.isdigit() for piece in pieces) >= 2:
        return average <= 2 or size >= 10 and average <= 2.6
    return len(pieces) > 2 and size >= 12 and average <= 2.2


def _looks_opaque(value):
    """Produced by a machine rather than written by a person: a key, not a word, path or date."""
    value = value[:256]
    if value.isdigit():
        return bool(_WHOLE_NUMBER.fullmatch(value))
    if len(value) < 8 or not value.isascii() or re.search(r'\s|://', value):
        return False
    if _MASKED.fullmatch(value) or _DATE.fullmatch(value):
        return False
    if _UUID.fullmatch(value):
        return True
    if _PLAIN_NAME.fullmatch(value) and secret_key_strength(value):
        return False  # verify_token=page_verify_token passes a variable on
    # A key has no brackets or colon, and `=` only at its end: `f(KEY)`, `x=KEY` are judged by part.
    return any(_is_opaque_part(part) for part in _NEVER_IN_A_KEY.split(value, 2)[:2])


def _is_opaque_part(value):
    if len(value) < 8:
        return False
    runs = _ALNUM_RUN.findall(value)
    # Groups of one size, as in a licence key: 4F7K2-9QX3M-...
    if len(runs) >= 3 and len(set(map(len, runs))) == 1 and any(map(_is_mixed, runs)):
        return True
    if sum(map(len, runs)) >= _LONG_ENOUGH_TO_READ:
        return not _reads_like_words(runs)
    # Too short for that: the letters of a real name and of a key look much the same.
    if any(_is_random_run(run) for run in runs):
        return True
    joined = ''.join(runs)
    mixed = sum(_is_mixed(run) for run in runs)
    return len(joined) >= 12 and mixed >= 2 and len(joined) / len(_PIECE.findall(joined)) <= 2


_SAFE_HEAD = re.compile(r'[A-Za-z0-9_\-./+$]{6}')
_SAFE_TAIL = re.compile(r'[A-Za-z0-9_\-./+$=]{4}')
# A Telegram bot token is the number of the bot, a colon and 35 characters. Text that was cut may
# have lost up to a quarter of them.
_TELEGRAM_SECRET = re.compile(r'[A-Za-z0-9_\-]{26,}')
_TELEGRAM = re.compile(r'(\d{6,}):' + _TELEGRAM_SECRET.pattern)


def _mask(value, strength=_OPAQUE):
    """What is printed instead of `value`: the short view for long keys, `***` for the rest."""
    if strength == _PASSWORD:
        return _HIDDEN
    telegram = _TELEGRAM.fullmatch(value)
    if telegram:
        return f'{telegram.group(1)}:{_HIDDEN}'
    if len(value) < _SHORT_VIEW_FROM or value.isdigit() or re.search(r'\s', value):
        return _HIDDEN
    # Odd characters at the ends could be read as syntax when the text is masked again.
    if not (_SAFE_HEAD.match(value) and _SAFE_TAIL.fullmatch(value[-4:])):
        return _HIDDEN
    return f'{value[:6]}...{value[-4:]}'


# ---------------------------------------------------------------------------
# Field names
# ---------------------------------------------------------------------------

# The last words of the name decide; the longest match wins.
_NAME_ENDINGS = {
    ('access', 'key'): _OPAQUE,
    ('access', 'token'): _OPAQUE,
    ('accesstoken',): _OPAQUE,
    ('account', 'key'): _OPAQUE,
    ('api', 'key'): _OPAQUE,
    ('apikey',): _OPAQUE,
    ('app', 'key'): _OPAQUE,
    ('auth', 'key'): _OPAQUE,
    ('auth', 'token'): _OPAQUE,
    ('authtoken',): _OPAQUE,
    ('client', 'key'): _OPAQUE,
    ('credential',): _SECRET,
    ('credentials',): _SECRET,
    ('encryption', 'key'): _SECRET,
    ('hmac', 'key'): _SECRET,
    ('khoa', 'api'): _OPAQUE,
    ('license', 'key'): _OPAQUE,
    ('ma', 'bi', 'mat'): _SECRET,
    ('ma', 'truy', 'cap'): _OPAQUE,
    ('master', 'key'): _SECRET,
    ('mat', 'khau'): _PASSWORD,
    ('mat', 'khau', 'cu'): _PASSWORD,
    ('mat', 'khau', 'moi'): _PASSWORD,
    ('matkhau',): _PASSWORD,
    ('matkhau', 'cu'): _PASSWORD,
    ('matkhau', 'moi'): _PASSWORD,
    ('partner', 'key'): _OPAQUE,
    ('passphrase',): _PASSWORD,
    ('private', 'key'): _SECRET,
    ('pwd',): _PASSWORD,
    ('secret',): _SECRET,
    ('secret', 'access', 'key'): _SECRET,
    ('secret', 'key'): _SECRET,
    ('signing', 'key'): _SECRET,
    ('subscription', 'key'): _OPAQUE,
    ('token',): _OPAQUE,
}
_GLUED_ENDINGS = ('password', 'passwd')  # PGPASSWORD
_AFTER_A_WORD = ('pass', 'pw')  # DB_PASS, but not `pass` alone
_NAME_ROOT = re.compile(r'api|cap|credential|key|khau|mat|pass|pw|secret|token', re.I)
_NAME_WORD = re.compile(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+')
_PAGING_FIRST = frozenset('next prev previous'.split())
_PAGING_SECOND = frozenset('page sync'.split())
_COUNTING = frozenset(
    'input output prompt completion cached reasoning total max min num per'.split()
)


def _name_words(name):
    """The lower-case words of a field name, however it joins them. Only the end matters."""
    words = [word.lower() for word in _NAME_WORD.findall(name[-100:])]
    while words and words[-1].isdigit():  # API_KEY_2
        words.pop()
    return words


def secret_key_strength(key):
    """How strongly a field name says that its value is a credential.

    '' for an ordinary name; 'password' or 'secret' when any value is one; 'opaque' when the word
    also has harmless uses, so the value has to look machine-made."""
    if not isinstance(key, str) or not _NAME_ROOT.search(key):
        return ''
    words = _name_words(key)
    if not words:
        return ''
    if words[-1] == 'token' and len(words) >= 3:
        if words[-3] in _PAGING_FIRST and words[-2] in _PAGING_SECOND:
            return ''  # next_page_token only marks a place in a list
    for size in (3, 2, 1):
        strength = _NAME_ENDINGS.get(tuple(words[-size:]))
        if strength:
            return strength
    if words[-1].endswith(_GLUED_ENDINGS) or len(words) > 1 and words[-1] in _AFTER_A_WORD:
        return _PASSWORD
    return ''


def _is_counter(name):
    """`total_token`, `price_per_token`: usage figures, whatever their size."""
    return not _COUNTING.isdisjoint(_name_words(name))


# Names that mean a credential only inside a link.
_QUERY_OPAQUE = frozenset('auth code jwt key session'.split())
_QUERY_SIGNATURES = frozenset('sig signature x-amz-signature x-goog-signature'.split())
_QUERY_PASSWORDS = frozenset('pass pw mk'.split())
_AWS_SESSION_TOKEN = 'x-amz-security-token'
_QUERY_NAMES = _QUERY_OPAQUE | _QUERY_SIGNATURES | _QUERY_PASSWORDS | {_AWS_SESSION_TOKEN}


def _query_value_is_secret(name, value):
    name = name.lower()
    if name in _QUERY_OPAQUE:
        if not _looks_opaque(value) or _is_placeholder(value):
            return False
        # A shorter code in one letter case is a voucher: FREESHIP50K.
        one_case = value.islower() or value.isupper() or value.isdigit()
        return name != 'code' or not one_case or len(value) >= _SHORT_VIEW_FROM
    if _is_placeholder(value):
        return False
    if name == _AWS_SESSION_TOKEN:
        return True
    if name in _QUERY_SIGNATURES:
        return len(value) >= 8
    return name in _QUERY_PASSWORDS and len(value) >= 6 and _looks_like_password(value)


# ---------------------------------------------------------------------------
# Fields: KEY=value, "key": "value", key: value, --key value, ?key=value
# ---------------------------------------------------------------------------

_NAME = re.compile(r'[A-Za-z0-9_.\-]+')
_SEPARATOR = re.compile(
    r'(?P<quote>\\*["\'])?(?:\]|\*\*|`)?(?P<gap>[ \t\r\n]*)(?P<sep>=>|:=|[:=](?![:=~>])|,)'
)
_BLANKS = re.compile(r'[ \t]*')
_BLANKS_NEAR = re.compile(_NEAR_BLANKS)
_ANY_BLANKS = re.compile(r'[ \t\r\n]*')
_STRING_PREFIX = re.compile(r'[bBrRuUfF]{1,2}(?=["\'])')
_ANNOTATED_DEFAULT = re.compile(
    r'(\w{1,40})(?:\[[\w., ]{0,40}\])?(?:[ \t]?\|[ \t]?None)?[ \t]*=[ \t]*(?=["\'])'
)
_NUMBER = re.compile(r'-?\d[\d.eE+\-]*(?=[\s,;}\])\\"\']|$)')
_LINE_PREFIX = re.compile(
    r'[ \t]*(?:- )?(?P<shell>(?:export|declare -x|set|setx|env|arg)[ \t]+|\$env:)?', re.I
)
_WORDS_FOLLOW = re.compile(r'[ \t]{1,200}[^\W\d_]')
_LINE_REST = re.compile(_NEAR_BLANKS + r'(?:#|//|[\r\n]|$)')
_CODE_ARGUMENT = re.compile(r'[A-Za-z_][\w.]*[,;]')
_TERNARY = re.compile(r'\?[ "\']*$')
_CODE_FOLLOWS = re.compile(_NEAR_BLANKS + r'[,)]')

# A literal \n in JSON text ends an unquoted value like a real line break does.
_ESCAPE_STOP = r'(?<!\\)\\+(?:[nrt]|u0026)'
_QUOTE_STOP = r'(?<!\\)\\*["\'`]'
_LINE_VALUE_STOP = re.compile(rf'\s|{_ESCAPE_STOP}')
_INLINE_VALUE_STOP = re.compile(
    rf'\s|{_ESCAPE_STOP}|{_QUOTE_STOP}|[)\]}}](?![A-Za-z0-9])'
    r'|[,;](?=[\s"\'\\)\]}]|$|[\w.\-]{1,60}[ \t]?[=:])|&(?=(?:amp;)?[\w.\-]{1,60}=)'
)
# DB_PASSWORD=Tr0ng&Nghia=1: a settings name never stands in a form body.
_SETTINGS_VALUE_STOP = re.compile(_INLINE_VALUE_STOP.pattern.rpartition('|&')[0])
_MARKUP = re.compile(r'(?:\*\*|__)(?=[ \t])[ \t]*')  # **Password:** value
_SHELL_WITHOUT_SIGN = re.compile(r'[ \t]*(?:env|setx)[ \t]+', re.I)  # ENV DB_PASSWORD value
_SETTER = re.compile(r'(?:define|set|setdefault|setItem|setenv)\([ \t]*\\*["\']$')
_QUERY_VALUE_STOP = re.compile(rf'[\s&#<>)\]}}]|{_ESCAPE_STOP}|{_QUOTE_STOP}')


class _Place:
    """What surrounds an unquoted value. Code and settings files use the same words."""

    def __init__(self, sign, tight=True):
        self.sign = sign  # the separator, '' for `--password value`
        self.tight = tight  # no blank around the separator
        self.whole_line = False  # nothing else on the line
        self.settings_name = False  # DB_PASSWORD, or `export name`
        self.call = False  # an argument: connect(password=pw)
        self.query = False  # inside a link
        self.followed = False  # more words on the same line
        self.in_code = False  # between backticks

    @property
    def settings_line(self):
        """A line of a .env file or shell script, where a plain word is a value, not a variable."""
        return self.tight and self.sign == '=' and self.whole_line and self.settings_name


def _unquoted_is_secret(value, name, place):
    """Whether an unquoted value of a password-like field is a value rather than code or prose."""
    if value[0] in '[{':
        # A list, an object or a template, unless a generated password happens to begin that way.
        open_ended = value.rstrip(',;')[-1] not in ']}' and not re.search(r'["\',:]', value)
        return place.settings_line and open_ended and _is_mixed(value)
    words = _NO_VALUE if place.settings_line else _SETTINGS
    if _is_placeholder(value.lstrip('&*'), words) or _LINK.match(value):
        return False
    if name.lower() == 'pwd' and re.match(r'[/~\\]|[A-Za-z]:[/\\]', value):
        return False  # the current folder
    if value in ('0', '1'):
        return False  # a flag: `{type: 'text', secret: 1}`
    if _NUMBER.fullmatch(value):
        # `Password: 8 characters` is a rule, `password: 482913` is a password.
        rule = place.sign == ':' and place.followed or _is_counter(name)
        return not (rule and len(value) < 6)
    if _CALL_OR_INDEX.match(value):
        return place.settings_line and value.rstrip(',;')[-1] not in ')]'
    if _DOTTED_NAME.fullmatch(value):
        if not _DIGIT.search(value) or secret_key_strength(value):
            return False
    if _PLAIN_NAME.fullmatch(value):
        return _plain_word_is_secret(value, place)
    if place.tight and place.sign == '=':
        return True
    if _looks_like_password(value):
        # `password = md5_hex` is a variable: code puts blanks around the sign.
        return not (place.sign != ':' and '_' in value and value.isidentifier())
    # `password: open-sesame`
    return place.sign == ':' and place.whole_line and value.isascii()


def _plain_word_is_secret(word, place):
    """`matkhau` may be a password or a variable; only the surroundings tell."""
    if place.query or place.settings_line:
        return True
    # `password=db_password` passes a variable on; `matkhau` is a favourite password as well.
    names_a_secret = secret_key_strength(word) and word.lower() != 'matkhau'
    if names_a_secret or word.lower() in _AFTER_A_WORD:
        return False
    if place.sign == ':':
        if not place.whole_line or word.lower() in _ORDINARY:
            return False
        return len(word) >= 4 and not re.search(r'[a-z][A-Z]|_', word)
    if place.tight:
        return not place.call
    return place.whole_line and place.settings_name


_OWN_LABEL = re.compile(r'\b(?:passwords?|passphrase|mat khau|secret|credentials?|private key)\b')


def _quoted_is_secret(value):
    """Between quotes everything is a value, except settings, templates and labels of a form."""
    if _is_placeholder(value) or _CALL_OR_INDEX.match(value) and value[-1] == ')':
        return False
    if _PEM_MARK.match(value):
        return False  # its lines are hidden already, the BEGIN line says what it was
    if re.fullmatch(r'[A-Za-z]+(?:[_.][A-Za-z]+)+', value) and secret_key_strength(value):
        return False  # "client_secret": "GOOGLE_CLIENT_SECRET" names the variable to read
    if any(_looks_like_password(word) for word in value.split()) or _DIGIT.search(value):
        return True
    if _OWN_LABEL.search(_fold(value)):
        return ' ' not in value and not value.rstrip('.:?!*').isalpha()
    # Accented words in a row explain something: "Nhập lại lần nữa" in a translation file.
    return value.isascii() or ' ' not in value and not _SYLLABLE.fullmatch(_fold(value))


def _clipped_is_opaque(value):
    """Text cut in the middle of a key: too short to be sure, but the closing quote is missing."""
    value = value.rstrip('.')
    return len(value) >= 6 and _is_mixed(value) and bool(re.fullmatch(r'[\w\-./+=]+', value, re.A))


def _find_fields(text):
    edits = []
    line = _Line(text)
    stops = [
        _NextStop(pattern, text)
        for pattern in (
            _LINE_VALUE_STOP,
            _INLINE_VALUE_STOP,
            _SETTINGS_VALUE_STOP,
            _QUERY_VALUE_STOP,
        )
    ]
    strengths = {}  # the same few names turn up again and again
    pos = 0
    while True:
        found = _NAME.search(text, pos)
        if not found:
            return edits
        pos = found.end()
        name = found.group()
        at = found.start()
        before = text[at - 1] if at else ''
        in_link = before in ('?', '&', '#') or before == ';' and text.startswith('&amp', at - 5)
        strength = strengths.get(name)
        if strength is None:
            strength = strengths[name] = secret_key_strength(name)
        if not strength and before == '\\' and name[0] in 'nrt':
            strength = secret_key_strength(name[1:])  # the letter belongs to a literal \n
        if name.lower() in ('--pass', '_auth'):  # npm keeps user:password in _auth
            strength = _PASSWORD
        if strength or in_link and name.lower() in _QUERY_NAMES:
            edit = _field_edit(text, at, pos, name, strength, in_link, line, stops)
            if edit:
                edits.append(edit)
                pos = edit[1]


def _field_edit(text, at, name_end, name, strength, in_link, line, stops):
    """The edit that hides the value of the field `text[at:name_end]`, or None."""
    option = name.startswith('--')
    in_code = False
    sign = quote = ''
    sep = _SEPARATOR.match(text, name_end)
    if sep:
        sign = sep.group('sep')
        quote = sep.group('quote') or ''
        if sign == ',':
            # ["--password", "x"] or define("DB_PASSWORD", "x"), but no other list of words.
            if not quote or not (option or _SETTER.search(text[max(0, at - 40) : at])):
                return None
        elif not quote and sep.group('gap').strip(' \t'):
            return None
        start = (_ANY_BLANKS if quote else _BLANKS).match(text, sep.end()).end()
        if sign == ':' and sep.group('gap') and _TERNARY.search(text[max(0, at - 4) : at]):
            return None  # condition ? name : other
    else:
        start = _BLANKS.match(text, name_end).end()
        if start == name_end:
            return None
        if not option:
            line.move(at)
            if not _SHELL_WITHOUT_SIGN.fullmatch(text, max(line.start, at - 40), at):
                return None
            sign = '='
    if not quote and _CLOSING_QUOTE.match(text, start):
        return None  # print("password:", ...)
    in_link = in_link and sign == '='
    if in_link and name.lower() == _AWS_SESSION_TOKEN:
        strength = ''  # judged as a query parameter: hidden whatever it looks like
    if not strength and not in_link:
        return None

    prefix = _STRING_PREFIX.match(text, start)
    if prefix:
        start = prefix.end()
    elif sign == ':':
        default = _ANNOTATED_DEFAULT.match(text, start)
        if default and default.group(1).lower() in _SETTINGS:
            start = default.end()  # password: str = "..."
        markup = _MARKUP.match(text, start)
        if markup:
            start = markup.end()
        if text.startswith('`', start):
            start += 1
            in_code = True

    line.move(at)
    line_start = line.start
    line.move(start)
    quoted = _quoted_value(text, start, line.in_string)
    if quoted:
        start, end, closed = quoted
        value = text[start : min(end, start + _SAMPLE)].strip()
        if not value or sign == ',' and re.match(r'--|-\w$', value):
            return None
        if not strength:
            hide = _query_value_is_secret(name, value)
        elif strength == _OPAQUE:
            hide = _looks_opaque(value) and not (value.isdigit() and _is_counter(name))
            hide = hide or not closed and not _is_placeholder(value) and _clipped_is_opaque(value)
        else:
            hide = _quoted_is_secret(value)
        if not hide:
            return None
        whole = text[start:end]
        return start, end, _mask(whole if closed else whole.rstrip('.'), strength)

    if sign == ',':
        return None  # add_argument("--password", type=str)
    tight = start == sep.end() and not sep.group('gap') if sep else sign == '='
    place = _Place(sign, tight)
    place.query = in_link
    place.in_code = in_code
    end = _survey(text, at, start, name, strength, bool(quote), line_start, place, stops)
    value = text[start : min(end, start + _SAMPLE)]
    if not value:
        return None
    if strength == _OPAQUE:
        hide = _looks_opaque(value) and not _CALL_OR_INDEX.match(value)
        hide = hide and not _is_placeholder(value) and not (value.isdigit() and _is_counter(name))
    elif not strength:
        hide = _query_value_is_secret(name, value)
    elif option and not sep:
        # `Use --password to sign in.` is a sentence.
        hide = value[0] != '-' and not _is_placeholder(value)
        hide = hide and value.strip('.,;:').lower() not in _ORDINARY
    else:
        hide = _unquoted_is_secret(value, name, place)
    if not hide:
        return None
    # A bare number in JSON becomes a string, or the document would not parse any more.
    return start, end, f'{quote}{_mask(text[start:end], strength)}{quote}'


def _survey(text, at, start, name, strength, named_in_quotes, line_start, place, stops):
    """Notes in `place` what surrounds the unquoted value at `start`; returns where it ends."""
    whole_line, inline, settings, query = stops
    if place.query:
        return query.after_trimmed(start, '.,;')
    prefix = _LINE_PREFIX.fullmatch(text, line_start, at) if at - line_start < 80 else None
    place.settings_name = name.isupper() or bool(prefix and prefix.group('shell'))
    if place.settings_name:
        inline = settings
    if prefix and place.sign and not named_in_quotes and not place.in_code:
        end = whole_line.after(start)
        argument = end > start and text[end - 1] in ',;'
        if argument and place.settings_name:
            # `PWD=self.folder,` stands in a call; a generated password may end in a comma as well.
            argument = bool(_CODE_ARGUMENT.fullmatch(text, start, end))
        if end > start and not argument and _LINE_REST.match(text, end):
            place.whole_line = True
            return end
    end = inline.after(start)
    if end == len(text) or text[end].isspace():
        end = inline.after_trimmed(start, '.,;')
    if strength == _OPAQUE:
        return end  # the value alone decides
    place.followed = bool(_WORDS_FOLLOW.match(text, end))
    before = text[max(line_start, at - 300) : at]
    place.call = (
        before.rfind('(') > before.rfind(')')
        or bool(at > line_start and not before.strip() and _CODE_FOLLOWS.match(text, end))
        or name.startswith(('self.', 'this.'))
    )
    return end


# {"name": "DB_PASSWORD", "value": "x"}, <add key="ApiKey" value="x"/>, `- name: X` + `value: x`
_NAME_AND_VALUE = re.compile(
    r'\b(?:name|key)\\{0,15}["\']?\s{0,50}[:=]\s{0,50}\\{0,15}["\']?([\w.\-]{1,100})'
    r'\\{0,15}["\']?(?:,|\s|\\n){1,200}(?P<quote>\\{0,15}["\'])?value\\{0,15}["\']?'
    r'\s{0,50}[:=]\s{0,200}',
    re.I,
)
_ELEMENT = re.compile(r'<([\w.:\-]{1,100})(?:[ \t][^<>]{0,200})?>([^<>\r\n]+)</')
_ELEMENT_STOP = re.compile(r'[\s<>]')


def _named_value_is_secret(value, name):
    strength = secret_key_strength(name)
    if strength == _OPAQUE:
        return _looks_opaque(value) and not _is_placeholder(value)
    return bool(strength) and _quoted_is_secret(value)


def _find_named_values(text):
    """Fields whose name is itself a value."""
    edits = []
    line = _Line(text)
    stop = _NextStop(_ELEMENT_STOP, text)
    pos = 0
    while True:
        found = _NAME_AND_VALUE.search(text, pos)
        if not found:
            return edits
        start = pos = found.end()
        name = found.group(1)
        if not secret_key_strength(name):
            continue
        line.move(start)
        quoted = _quoted_value(text, start, line.in_string)
        start, end, _ = quoted or (start, stop.after(start), True)
        number = None if quoted else _NUMBER.match(text, start)
        if number:
            end = number.end()
        if _named_value_is_secret(text[start : min(end, start + _SAMPLE)], name):
            # A bare number in JSON becomes a string.
            quote = found.group('quote') or '' if number else ''
            new = _mask(text[start:end], secret_key_strength(name))
            edits.append((start, end, f'{quote}{new}{quote}'))
            pos = end


def _find_elements(text):
    """XML: <password>value</password>."""
    return [
        (*found.span(2), _mask(found.group(2), secret_key_strength(found.group(1))))
        for found in _ELEMENT.finditer(text)
        if _named_value_is_secret(found.group(2)[:_SAMPLE], found.group(1))
    ]


# ---------------------------------------------------------------------------
# HTTP headers and cookies
# ---------------------------------------------------------------------------

_AUTH_NAME = re.compile(r'(?:proxy-)?authorization', re.I)
_CONTINUATION = re.compile(_NEAR_BLANKS + r'(?:\r?\n|\r)[ \t]{1,200}(?=\S)')
_HEADER_LINE_STOP = re.compile(r'[\r\n]|(?<!\\)\\+[nr]')
_HEADER_WORD_STOP = re.compile(r'[\s"\'`<>\\]|[,;)\]}](?![A-Za-z0-9])')
_OUTER_QUOTE = re.compile(r'(?<!\\)(?:\\\\)*"')
_SCHEMES = frozenset(
    'bearer basic token digest negotiate ntlm apikey api-key oauth hawk hmac signature key jwt bot '
    'aws4-hmac-sha256'.split()
)
_SCHEME_PARAMETER = re.compile(r'[A-Za-z][\w\-]*=(?=[^=\s"\'\\]|\\*["\'])')


def _find_authorization(text):
    edits = []
    line = _Line(text)
    line_stop = _NextStop(_HEADER_LINE_STOP, text)
    word_stop = _NextStop(_HEADER_WORD_STOP, text)
    outer_quote = _NextStop(_OUTER_QUOTE, text)
    pos = 0
    while True:
        found = _AUTH_NAME.search(text, pos)
        if not found:
            return edits
        pos = found.end()
        sep = _SEPARATOR.match(text, pos)
        if not sep:
            continue
        if sep.group('quote'):
            start = _ANY_BLANKS.match(text, sep.end()).end()
        elif sep.group('sep') == ',' or sep.group('gap').strip(' \t'):
            continue
        else:
            start = _BLANKS.match(text, sep.end()).end()
            folded_line = _CONTINUATION.match(text, start)
            if folded_line:
                start = folded_line.end()
        prefix = _STRING_PREFIX.match(text, start)
        if prefix:
            start = prefix.end()
        line.move(start)
        quoted = _quoted_value(text, start, line.in_string)
        if quoted:
            edit = _credential_edit(text, quoted[0], quoted[1], True, word_stop)
            if edit and sep.group('sep') == ',' and not _DIGIT.search(text, edit[0], edit[1]):
                edit = None  # a list of words, not ("Authorization", "Bearer ...")
        elif sep.group('sep') == ',':
            continue
        else:
            end = line_stop.after(start)
            if line.in_string:
                end = min(end, outer_quote.after(start))
            elif text[found.start() - 1 : found.start()] == "'":
                # curl -H 'Authorization: ...': the quote before the name closes the header.
                closing = text.find("'", start, end)
                end = closing if closing >= 0 else end
            edit = _credential_edit(text, start, end, False, word_stop)
            word_end = min(word_stop.after(start), end)
            folded_line = _CONTINUATION.match(text, word_end)
            if folded_line and text[start : min(word_end, start + 40)].lower() in _SCHEMES:
                basic = text[start:word_end].lower() == 'basic'
                start = folded_line.end()
                edit = _scheme_edit(text, start, line_stop.after(start), False, word_stop, basic)
        if edit:
            start, pos, new = edit
            quote = '' if quoted else sep.group('quote') or ''
            edits.append((start, pos, f'{quote}{new}{quote}'))  # a bare JSON number gets quotes


def _credential_edit(text, start, end, quoted, word_stop):
    """The edit for one Authorization value, from its scheme word on; None if nothing is secret."""
    word_end = min(word_stop.after(start), end)
    word = text[start : min(word_end, start + _SAMPLE)]
    scheme = word.lower()
    second = _BLANKS_NEAR.match(text, word_end, end).end()
    has_second = word_end < second < end
    if scheme in _SCHEMES:
        if not has_second:
            return None
        return _scheme_edit(text, second, end, quoted, word_stop, scheme == 'basic')
    if has_second:
        # Either a vendor scheme or a sentence about the header: the second word tells.
        parameter = _SCHEME_PARAMETER.match(text, second, end)
        credential = parameter.end() if parameter else second
        while credential < end and text[credential] in '"\\':
            credential += 1
        stop = min(word_stop.after(credential), end, credential + _SAMPLE)
        if _looks_opaque(text[credential:stop]):
            return _scheme_edit(text, second, end, quoted, word_stop, False)
    if not word or _is_placeholder(word) or _CALL_OR_INDEX.match(word):
        return None
    if not _looks_opaque(word) and (not _is_mixed(word) or _DOTTED_NAME.fullmatch(word)):
        return None
    if quoted:
        word_end = end
    return start, word_end, _mask(text[start:word_end])


def _scheme_edit(text, start, end, quoted, word_stop, basic):
    """The edit for the credential that follows a scheme word."""
    if _SCHEME_PARAMETER.match(text, start, end):
        while end > start and text[end - 1] in ' \t':
            end -= 1
        return start, end, _HIDDEN
    word_end = min(word_stop.after(start), end)
    word = text[start : min(word_end, start + _SAMPLE)].rstrip('.')
    if _is_placeholder(word) or word[0] == '(' or _CALL_OR_INDEX.match(word):
        return None
    if word_end - start - len(word) == 3 and len(word) <= 4:
        return None  # `Bearer ntc_...` shows the beginning of a key only
    if _PLAIN_NAME.fullmatch(word) and (secret_key_strength(word) or word.lower() in _ORDINARY):
        return None
    if quoted:
        word_end = end
    while word_end > start and text[word_end - 1] == '.':
        word_end -= 1
    return start, word_end, _HIDDEN if basic else _mask(text[start:word_end])


_COOKIE_NAME = re.compile(r'(set-)?cookie', re.I)
_COOKIE_PAIR = re.compile(r'[ \t]*([\w!#$%&*+\-.^|~]+)=(?!=)', re.A)
_COOKIE_VALUE_STOP = re.compile(r'[;\s"\'\\]')
_COOKIE_ATTRIBUTE = re.compile(r'[ \t]*[\w\-]*(?:=[^;"\'\\\r\n]*)?', re.A)
_COOKIE_ATTRIBUTES = frozenset('path domain expires max-age samesite priority version'.split())


def _cookie_edits(text, pos, setting, value_stop):
    """Edits for the `name=value; name=value` list at `pos`, and where that list ends.

    `setting` is for Set-Cookie, where attributes of the cookie follow the first pair."""
    edits = []
    while True:
        pair = _COOKIE_PAIR.match(text, pos)
        if pair and not (setting and pair.group(1).lower() in _COOKIE_ATTRIBUTES):
            start = pair.end()
            pos = end = value_stop.after(start)
            if end == start and text.startswith('"', start):
                closing = value_stop.after(start + 1)
                if text.startswith('"', closing) and closing > start + 1:
                    start, end, pos = start + 1, closing, closing + 1
            if not _is_placeholder(text[start : min(end, start + _SAMPLE)]):
                edits.append((start, end, _HIDDEN))
        elif setting and edits:
            pos = _COOKIE_ATTRIBUTE.match(text, pos).end()
        else:
            return edits, pos
        if not text.startswith(';', pos):
            return edits, pos
        pos += 1


def _find_cookies(text):
    edits = []
    value_stop = _NextStop(_COOKIE_VALUE_STOP, text)
    pos = 0
    while True:
        found = _COOKIE_NAME.search(text, pos)
        if not found:
            return edits
        pos = found.end()
        sep = _SEPARATOR.match(text, pos)
        if not sep or not sep.group('quote') and sep.group('gap').strip(' \t'):
            continue
        start = (_ANY_BLANKS if sep.group('quote') else _BLANKS).match(text, sep.end()).end()
        prefix = _STRING_PREFIX.match(text, start)
        opening = _OPENING.match(text, prefix.end() if prefix else start)
        if sep.group('sep') == ',' and not (opening and sep.group('quote')):
            continue
        new, end = _cookie_edits(
            text, opening.end() if opening else start, bool(found.group(1)), value_stop
        )
        if new:
            edits.extend(new)
            pos = end


# ---------------------------------------------------------------------------
# Command options
# ---------------------------------------------------------------------------

# `-b`, `-u` and `-p` mean something else to other programs, so the command has to come first.
_COMMAND = (
    r'\b(?:(?P<curl>curl)'
    r'|(?P<login>(?:docker|podman|buildah|skopeo|nerdctl)[ \t]{1,20}login))\b'
)
_ANY_COMMAND = re.compile(_COMMAND)
_COMMAND_TOKEN = re.compile(
    rf'{_COMMAND}|(?P<new_line>(?<!\\)(?:\r?\n|\\+n))'
    r'|(?P<end>;(?=\s|$)|(?<=[ \t])(?:&&|\|\|?)(?=[ \t]))'
    r'|(?<=[ \t"\'])(?:(?P<cookie>--cookie\b|-b)|(?P<password>-p)'
    r'|--(?:proxy-)?user\b|-[A-Za-z]{0,6}[uU](?=[ \t])|-[uU])(?:=|[ \t]*)'
)
_NOT_IN_A_USER_NAME = re.compile(r'["\\,\[\]]')


def _find_command_options(text):
    """curl -u user:password, curl -b name=value, docker login -p password."""
    edits = []
    line = _Line(text)
    value_stop = _NextStop(_INLINE_VALUE_STOP, text)
    cookie_stop = _NextStop(_COOKIE_VALUE_STOP, text)
    command = ''
    pos = counted = double = single = 0
    while True:
        found = (_COMMAND_TOKEN if command else _ANY_COMMAND).search(text, pos)
        if not found:
            return edits
        pos = found.end()
        option = found.groupdict()
        if option['curl'] or option['login']:
            command = 'curl' if option['curl'] else 'login'
            counted = pos
            double = single = 0
            continue
        double += text.count('"', counted, found.start())
        single += text.count("'", counted, found.start())
        counted = found.start()
        if option['new_line'] or option['end']:
            # The `;` in -H "Accept: a; q=1" does not end the command.
            if option['new_line'] or double % 2 == single % 2 == 0:
                command = ''
        elif command == 'curl' and option['cookie']:
            opening = _OPENING.match(text, pos)
            new, end = _cookie_edits(text, opening.end() if opening else pos, False, cookie_stop)
            if new:
                edits.extend(new)
                pos = end
        elif not option['cookie'] and bool(option['password']) == (command == 'login'):
            line.move(pos)
            quoted = _quoted_value(text, pos, line.in_string)
            start, end, _ = quoted or (pos, value_stop.after(pos), True)
            if command == 'curl':
                colon = text.find(':', start, min(end, start + _SAMPLE))
                if colon < 0 or _NOT_IN_A_USER_NAME.search(text, start, colon):
                    continue
                start = colon + 1
            value = text[start : min(end, start + _SAMPLE)]
            if not _is_placeholder(value) and value[0] != '-':
                edits.append((start, end, _HIDDEN))
                pos = end


# ---------------------------------------------------------------------------
# Links with a user part
# ---------------------------------------------------------------------------

_LINK_START = re.compile(r':(?:\\{0,8}/){2}')
_LINK_STOP = re.compile(r'[\s"\'`<>]|(?<!\\)\\+(?:[nrt"\']|$)|:(?:\\{0,8}/){2}')
_AUTHORITY_END = re.compile(r'(?<!\\)\\*[/?#]')
_PORT = re.compile(r'\d{1,5}')
# In these links a password such as `password` is really in use, elsewhere it is an example.
_SERVICE_LINK = re.compile(
    r'(?<![A-Za-z0-9])(?:amqps?|mariadb|mongodb|mysql|postgres|postgresql|rediss?)'
    r'(?:\+[A-Za-z0-9.\-]+)?$',
    re.I,
)


def _find_link_passwords(text):
    edits = []
    pos = 0
    while True:
        found = _LINK_START.search(text, pos)
        if not found:
            return edits
        start = pos = found.end()
        stop = _LINK_STOP.search(text, start)
        end = stop.start() if stop else len(text)
        slash = _AUTHORITY_END.search(text, start, end)
        slash = slash.start() if slash else end
        at = text.rfind('@', start, slash)
        colon = text.find(':', start, at if at >= 0 else slash)
        if colon < 0:
            if at >= 0 and _looks_opaque(text[start:at]):
                edits.append((start, at, _mask(text[start:at])))  # https://TOKEN@host
            continue
        if at < 0:
            # A `/` in the password hides the `@`, but `host:8080/...` is a port.
            at = text.find('@', slash, end)
            if at < 0 or colon + 1 == slash or _PORT.fullmatch(text, colon + 1, slash):
                continue
        if text[start] == '[':
            continue  # an IPv6 address
        at = _last_password_at(text, at, end)
        user = text[start:colon]
        password = text[colon + 1 : at]
        if password in ('', 'x-oauth-basic', _HIDDEN) and _looks_opaque(user):
            edits.append((start, colon, _mask(user)))  # https://TOKEN:x-oauth-basic@host
        if _is_placeholder(password, words=()):
            continue
        if _names_a_password(password[:40]):
            if not _SERVICE_LINK.search(text[max(0, found.start() - 40) : found.start()]):
                continue
        edits.append((colon + 1, at, _HIDDEN))


def _names_a_password(word):
    """`user:password@host`, `user:mat-khau@host`: an example says what belongs there."""
    word = _fold(word)
    return not _DIGIT.search(word) and bool(word in _AFTER_A_WORD or secret_key_strength(word))


def _last_password_at(text, at, end):
    """The `@` before the real host: a password may contain `@` and `/` itself.

    What follows the wrong `@` rarely looks like a host: it has neither a dot nor a port."""
    while True:
        following = text.find('@', at + 1, end)
        if following < 0:
            return at
        host_end = _AUTHORITY_END.search(text, at + 1, following)
        if host_end:
            host = text[at + 1 : host_end.start()]
            if re.search(r'[.:\]]', host) or host == 'localhost' or text[following - 1] == '/':
                return at
        at = following


# ---------------------------------------------------------------------------
# Keys known by their look
# ---------------------------------------------------------------------------


def _has_digit(body):
    return bool(_DIGIT.search(body))


def _has_digit_or_both_cases(body):
    return _has_digit(body) or not (body.islower() or body.isupper())


def _has_digit_and_both_cases(body):
    return _has_digit(body) and not (body.islower() or body.isupper())


def _is_sk_body(body):
    # Help texts name the beginning of a key alone: "it starts with sk-ant-oat01-".
    return _has_digit(body) and (len(body) >= 20 or not body.endswith('-'))


_WORD = r'[A-Za-z0-9]+'
_WORD_DASH = r'[A-Za-z0-9\-]+'
_URL_SAFE = r'[A-Za-z0-9_\-]+'
_URL_SAFE_DOT = r'[A-Za-z0-9_\-.]+'

# prefix: (characters of the body, length of the body in keys the vendor hands out, condition).
# Where the length varies, the shortest one in use is given.
_VENDOR_KEYS = {
    'AIza': (_URL_SAFE, 35, None),
    'AKIA': (r'[A-Z0-9]{16}', 16, None),
    'ASIA': (r'[A-Z0-9]{16}', 16, None),
    'EAA': (_WORD, 90, _has_digit_and_both_cases),
    'GOCSPX-': (_URL_SAFE, 28, None),
    'gho_': (_WORD, 36, None),
    'ghp_': (_WORD, 36, None),
    'ghr_': (_WORD, 36, None),
    'ghs_': (_WORD, 36, None),
    'ghu_': (_WORD, 36, None),
    'github_pat_': (r'[A-Za-z0-9_]+', 82, None),
    'glpat-': (_URL_SAFE_DOT, 20, None),
    'gsk_': (_WORD, 52, None),
    'hf_': (_WORD, 34, _has_digit_or_both_cases),
    'npm_': (_WORD, 36, _has_digit),
    'nvapi-': (_URL_SAFE, 64, None),
    'rk_live_': (_WORD, 24, None),
    'rk_test_': (_WORD, 24, None),
    'shpat_': (_WORD, 32, _has_digit),
    'shpca_': (_WORD, 32, _has_digit),
    'shppa_': (_WORD, 32, _has_digit),
    'shpss_': (_WORD, 32, _has_digit),
    'sk-': (_URL_SAFE, 48, _is_sk_body),
    'sk_live_': (_WORD, 24, None),
    'sk_test_': (_WORD, 24, None),
    'tvly-': (_URL_SAFE, 32, None),
    'whsec_': (r'[A-Za-z0-9+/=]+', 32, None),
    'xai-': (_WORD, 80, None),
    'xapp-': (_WORD_DASH, 90, None),
    'xoxa-': (_WORD_DASH, 50, None),
    'xoxb-': (_WORD_DASH, 50, None),
    'xoxp-': (_WORD_DASH, 50, None),
    'xoxr-': (_WORD_DASH, 50, None),
    'xoxs-': (_WORD_DASH, 50, None),
    'ya29.': (_URL_SAFE_DOT, 100, None),
}


def _shortest_clipped(length):
    """How much of a key must be there: a quarter, since logs cut keys, but more than a word."""
    return max(8, math.ceil(length / 4))


# A JSON Web Token is JSON in base64url: its text begins with `{"`, `{ "` or a line break.
_JWT_START = '(?:eyJ|eyA|ewo)'
_JWT_PART = re.compile(r'[A-Za-z0-9_\-]*')
_JWT_REST = re.compile(r'(?:\.[A-Za-z0-9_\-]+=*)*')
_JWT_HEADER = re.compile(rb'\{\s*"(?s:.*?)(?<=")(?:alg|typ)"')


def _is_jwt_header(header):
    """The first part of a token is a JSON object that names its algorithm or its type.

    Looking for the name instead of parsing also recognises a header that was cut off after it."""
    header = header[:2000]
    data = base64.urlsafe_b64decode(header[: len(header) // 4 * 4])
    return bool(_JWT_HEADER.match(data))


_VENDOR_BODIES = {prefix: re.compile(rule[0]) for prefix, rule in _VENDOR_KEYS.items()}
_ANY_VENDOR = '|'.join(re.escape(p) for p in sorted(_VENDOR_KEYS, key=len, reverse=True))
# These could also turn up by chance inside a long base64 text.
_BASE64_PREFIXES = ('AIza', 'AKIA', 'ASIA', 'EAA')

# A key starts a word; the letter of a literal \n in front of it is not part of that word.
_KNOWN_LOOK = re.compile(
    r'(?:(?<![A-Za-z0-9_\-])|(?<=\\[nrt]))'
    rf'(?:(?P<vendor>{_ANY_VENDOR})|(?P<jwt>{_JWT_START})|(?P<scheme>(?i:bearer|basic))[ \t]+)'
    r'|(?:(?<![A-Za-z0-9_])|(?<=bot)|(?<=\\[nrt]))\d{6,}:'
)
_WORD_GOES_ON = re.compile(r'[A-Za-z0-9_\-]')
_CREDENTIAL_WORD = re.compile(r'[A-Za-z0-9._~+/=\-]+')
_BASE64_BEFORE = re.compile(r'[A-Za-z0-9+/]*$')
_BASE64_AFTER = re.compile(r'[A-Za-z0-9+/]{0,200}')
_PUBLIC_MARK = re.compile(
    r'-----(BEGIN|END) (?:CERTIFICATE|[A-Z0-9 ]{0,40}PUBLIC KEY)[A-Z ]{0,20}-----'
)


def _public_blocks(text):
    """Certificates and public keys: chance letters in them must not be read as a vendor key."""
    blocks = []
    opened = None
    for mark in _PUBLIC_MARK.finditer(text):
        if mark.group(1) == 'BEGIN':
            opened = mark.end()
        elif opened is not None:
            blocks.append((opened, mark.start()))
            opened = None
    return blocks


def _is_part_of_blob(text, start, end):
    """An image in base64 may contain `EAA` or `eyJ` next to a `/` by chance."""
    if text.endswith('base64,', 0, start):
        return True
    before = _BASE64_BEFORE.search(text[max(0, start - 200) : start]).group()
    after = _BASE64_AFTER.match(text, end).group()
    return len(before) + len(after) >= 40


def _is_basic_data(value):
    """base64 of `user:password`, possibly clipped."""
    whole = value.rstrip('=')[:_SAMPLE]
    if len(value) < 12:
        return False
    try:
        return b':' in base64.b64decode(whole[: len(whole) // 4 * 4], validate=True)
    except (binascii.Error, ValueError):
        return False


def _vendor_key_end(text, prefix, start, body_start):
    """Where the vendor key ends, or None when the word only begins like one."""
    _, length, condition = _VENDOR_KEYS[prefix]
    body = _VENDOR_BODIES[prefix].match(text, body_start)
    if not body:
        return None
    end = body.end()
    while text[end - 1] == '.':
        end -= 1  # the full stop of the sentence
    if end - body_start < _shortest_clipped(length) or _WORD_GOES_ON.match(text, end):
        return None
    if condition and not condition(text[body_start:end]):
        return None
    if prefix in _BASE64_PREFIXES and _is_part_of_blob(text, start, end):
        return None
    return end


def _find_known_looks(text):
    edits = []
    blocks = None
    block = 0
    pos = 0
    while True:
        found = _KNOWN_LOOK.search(text, pos)
        if not found:
            return edits
        start = found.start()
        pos = found.end()
        scheme = found.group('scheme')
        if not scheme and text[pos - 1] != ':':
            if found.group('jwt'):
                pos = _JWT_PART.match(text, pos).end()
                if not _is_jwt_header(text[start:pos]):
                    continue
                pos = end = _JWT_REST.match(text, pos).end()
                if _is_part_of_blob(text, start, end):
                    continue
            else:
                end = _vendor_key_end(text, found.group('vendor'), start, pos)
            if not end:
                continue
            blocks = _public_blocks(text) if blocks is None else blocks
            while block < len(blocks) and blocks[block][1] <= start:
                block += 1
            if block < len(blocks) and blocks[block][0] <= start:
                continue
            new = _mask(text[start:end])
        elif scheme:
            word = _CREDENTIAL_WORD.match(text, pos)
            value = word.group().rstrip('.') if word else ''
            basic = scheme.lower() == 'basic'
            if not (_looks_opaque(value) or basic and _is_basic_data(value)):
                continue
            start = pos
            end = start + len(value)
            new = _HIDDEN if basic else _mask(value)
        else:
            secret = _TELEGRAM_SECRET.match(text, pos)
            if not secret:
                continue
            start, end = secret.span()
            new = _HIDDEN
        edits.append((start, end, new))
        pos = end


# Whoever has the link of a Slack or Discord webhook can post to the channel.
_WEBHOOK_LINK = re.compile(
    r'((?i:hooks\.slack\.com)\\{0,8}/(?:services|triggers|workflows)\\{0,8}/'
    r'|(?i:discord(?:app)?\.com)\\{0,8}/api(?:\\{0,8}/v\d{1,2})?\\{0,8}/webhooks'
    r'\\{0,8}/\d{1,25}\\{0,8}/)'
    r'((?:[A-Za-z0-9_\-]|\\{0,8}/)+)'
)


def _find_webhook_links(text):
    return [(*found.span(2), _HIDDEN) for found in _WEBHOOK_LINK.finditer(text)]


# ---------------------------------------------------------------------------
# Private keys (PEM)
# ---------------------------------------------------------------------------

_PEM_MARK = re.compile(r'-{4,5} ?(BEGIN|END) [A-Z0-9 ]{0,40}PRIVATE KEY(?: BLOCK)? ?-{4,5}')
_PEM_GAP = re.compile(r'(?:[ \t\r\n]+|\\+[nrt])*')
_PEM_CHUNK = re.compile(r'(?:[A-Za-z0-9+/=]|\\+/)+|\*{3}')
_PEM_HEADER = re.compile(r'[A-Za-z][A-Za-z0-9\-]{1,40}: ?[^\r\n\\"]*')
_PEM_LONG_CHUNK = re.compile(r'[A-Za-z0-9+/=]{40}')
_PEM_LINE = re.compile(r'(?:(?<![\\A-Za-z0-9+/=])|(?<=\\[nrt]))[A-Za-z0-9+/=]{16,}')
_END_OF_STRING = re.compile(r'["\']\s*[,:+\]})]')
_BASE64_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/='
_PEM_LOOSE_LIMIT = 16000  # longer than any key with stray characters in it


def _find_private_keys(text):
    edits = []
    marks = list(_PEM_MARK.finditer(text)) if 'PRIVATE KEY' in text else []
    done = 0  # everything before this position is settled
    for index, mark in enumerate(marks):
        if mark.group(1) == 'BEGIN':
            following = marks[index + 1] if index + 1 < len(marks) else None
            limit = following.start() if following else len(text)
            start = _PEM_GAP.match(text, mark.end(), limit).end()
            end = _pem_body_end(text, start, limit)
            if following and following.group(1) == 'END':
                whole = _gap_start(text, limit, start)
                long_line = _PEM_LONG_CHUNK.search(text, start, min(limit, start + 200))
                if end < whole and long_line and limit - start < _PEM_LOOSE_LIMIT:
                    if _END_OF_STRING.search(text, start, whole):
                        # Lines as strings of a list or a program: hide each, keep the syntax.
                        lines = _PEM_LINE.finditer(text, start, whole)
                        edits.extend((*line.span(), _HIDDEN) for line in lines)
                        done = mark.end()
                        continue
                    end = whole  # stray characters inside a key
        else:
            # A log that keeps only its end shows a key without the BEGIN line.
            end = _gap_start(text, mark.start(), done)
            start = _pem_tail_start(text, end, done)
        if start < end and text[start:end] != _HIDDEN:
            edits.append((start, end, _HIDDEN))
        done = max(end, mark.end())
    return edits


def _gap_start(text, end, low):
    """Where the white space before `end` begins, literal \\n included."""
    while end > low:
        if text[end - 1] in ' \t\r\n':
            end -= 1
        elif text[end - 1] in 'nrt' and end - 2 >= low and text[end - 2] == '\\':
            end -= 2
            while end > low and text[end - 1] == '\\':
                end -= 1
        else:
            break
    return end


def _pem_body_end(text, start, limit):
    """The end of the key lines that begin at `start`; `start` itself when there are none."""
    end = pos = start
    seen_long = False
    while pos < limit:
        chunk = _PEM_CHUNK.match(text, pos, limit)
        header = None if seen_long else _PEM_HEADER.match(text, pos, limit)
        if header:
            pos = header.end()
        elif chunk:
            size = chunk.end() - pos
            last = _PEM_GAP.match(text, chunk.end(), limit).end() == limit
            keylike = re.search(r'[0-9A-Z+/=*]', chunk.group())
            if size < 16 and not ((seen_long or last) and keylike or last and limit < len(text)):
                break
            seen_long = seen_long or size >= 40
            pos = chunk.end()
        else:
            break
        end = pos
        pos = _PEM_GAP.match(text, pos, limit).end()
        if pos == end:
            break
    return end


def _pem_tail_start(text, end, low):
    """The start of the key lines that stop at `end`, read backwards."""
    start = pos = end
    while pos > low:
        line_start = _base64_start(text, pos, low)
        size = pos - line_start
        above = text[max(low, line_start - 90) : line_start]
        if not size or size < 40 and not (
            line_start == 0  # the log begins in the middle of this line
            or pos == end and (size >= 16 or _PEM_LONG_CHUNK.search(above))
        ):
            break
        start = line_start
        pos = _gap_start(text, line_start, low)
        if pos == line_start:
            break
    return start


def _base64_start(text, end, low):
    """Where the base64 characters that stop at `end` begin."""
    start = end
    while start > low:
        window = text[max(low, start - 4096) : start]
        kept = window.rstrip(_BASE64_CHARS)
        start -= len(window) - len(kept)
        if not kept:
            continue
        if kept[-1] == '\\' and start < end:
            if text[start] == '/':  # some JSON writers put a backslash before every slash
                start = max(low, start - len(kept) + len(kept.rstrip('\\')))
                continue
            # The letter of an escape such as \n or \u00e0 is not part of the line.
            start = min(end, start + (5 if text[start] == 'u' else 1))
        break
    return start


# ---------------------------------------------------------------------------
# Vietnamese and chat-style labels
# ---------------------------------------------------------------------------

_MARKS = r'\u0300-\u036f'  # combining accents of decomposed (NFD) text


def _accented_letters():
    """Every accented Latin vowel by its plain letter, as the inside of a character class."""
    letters = {vowel: vowel for vowel in 'aeiouy'}
    for code in (*range(0xC0, 0x1B1), *range(0x1EA0, 0x1EFA)):
        letter = chr(code)
        plain = unicodedata.normalize('NFD', letter)[0]
        if plain in letters:
            letters[plain] += letter
    return letters


_ACCENTED = _accented_letters()


def _loose(words):
    """A pattern for `words` with or without accents, composed or not, any blanks between them."""
    pattern = ''
    for char in words:
        if char == ' ':
            pattern += r'[ \t\u00a0]+'
        elif char == 'd':
            pattern += r'[d\u0111]'
        elif char in _ACCENTED:
            pattern += f'[{_ACCENTED[char]}][{_MARKS}]*'
        else:
            pattern += char
    return pattern


def _any_of(phrases):
    return '|'.join(_loose(phrase) for phrase in sorted(phrases, key=len, reverse=True))


_STRICT = 'strict'  # everyday words: only an obvious password counts
_LABELS = {
    'api key': _OPAQUE,
    'khoa api': _OPAQUE,
    'khoa bi mat': _PASSWORD,
    'ma bi mat': _PASSWORD,
    'ma truy cap': _PASSWORD,
    'mat khau': _PASSWORD,
    'mk': _STRICT,
    'pass': _STRICT,
    'password': _PASSWORD,
    'pw': _STRICT,
    'token': _OPAQUE,
}
# Which account, or whose. Verbs are left out on purpose.
_QUALIFIERS = (
    'admin|anh|app|ban|chi|cu|cua|dang nhap|em|email|facebook|fb|gmail|hien tai|khach|may tinh|minh'
    '|moi|shop|shopee|tai khoan|tam|tiktok|toi|trang|trang web|web|wifi|zalo'
).split('|')
_LABEL = re.compile(
    rf'(?:(?<![\w\-{_MARKS}])|(?<=\\[nrt]))({_any_of(_LABELS)})(?![\w\-{_MARKS}])', re.I
)
_QUALIFIER = re.compile(rf'[ \t\u00a0]+(?:{_any_of(_QUALIFIERS)})(?![\w\-{_MARKS}])', re.I)
# `**` may stand on either side: chat answers write **Label:** value.
_LABEL_SEPARATOR = re.compile(
    r'(?P<quote>\\*["\'])?(?:\*\*|__|`)?'
    r'(?:[ \t\u00a0]*(?P<sign>=>|[:=](?![:=]))'
    rf'|[ \t\u00a0]+(?:{_any_of(("la", "thanh"))}|(?P<english>is))(?![\w{_MARKS}])[ \t]*:?)'
    r'(?:(?:\*\*|__)(?=[ \t]))?[ \t\u00a0]*',
    re.I,
)
# `mật khẩu của tài khoản shop01 là x`
_ACCOUNT_NAME = re.compile(
    rf'[ \t]{{1,20}}[\w.@+\-]{{2,60}}(?=[ \t]{{0,20}}[:=]|[ \t]{{1,20}}{_loose("la")}[ \t:])', re.I
)
# `| Mật khẩu | x |`
_CELL_BEFORE = re.compile(r'\|[ \t]*(?:\*\*)?$')
_NEXT_CELL = re.compile(r'(?:\*\*)?' + _NEAR_BLANKS + r'\|[ \t]*')
# `Mật khẩu:` with the value alone on the next line
_NEXT_LINE = re.compile(
    _NEAR_BLANKS + r'(?:\r?\n|\\r\\n|\\n)[ \t]{0,40}(?=\S{1,300}[ \t]{0,40}(?:[\r\n\\"]|$))'
)
# `tk admin mk x`, and a netrc line, where the login name stands before the password
_ACCOUNT_BEFORE = re.compile(
    rf'(?:^|[\s(,;|])(?:tk|acc|account|{_loose("tai khoan")}|user|username|login)[ \t:=]{{1,5}}'
    r'\S{1,60}[\s,/|\-]{1,20}$',
    re.I,
)
_LABEL_VALUE_STOP = re.compile(
    rf'\s|{_ESCAPE_STOP}|{_QUOTE_STOP}|[)\]}}<\u201d\u2019\u00bb]|[,;](?=\s|\\|["\']|$)'
)
_SENTENCE_END = re.compile(_NEAR_BLANKS + r'(?:[.,;!?)\]}"\'`\u201d\u2019\u00bb<\\]|[\r\n]|$)')
_EMAIL = re.compile(r'[^\s@]+@[\w\-]+(?:\.[A-Za-z][\w\-]*)+')
_LENGTH_RULE = re.compile(r'\d{1,2}\+?(?:k[yi\u00fd\u00ed]|s[o\u1ed1]|ch|digit)', re.I)
_TEST_OR_FILE = re.compile(
    r'test|spec|.*(?:[/\\]|::|\.[a-z]{1,4}$)|[a-z]+(?:_[a-z0-9]+){2,}$', re.I
)
# 250.000đ, 500k/lần
_PRICE = re.compile(r'(?:[\d.,]+(?:đ|vnd|vnđ|usd|\$)|\d{1,4}(?:k|tr))(?:/\S*)?', re.I)
_VERSION = re.compile(r'v?\d+(?:[.\-/:]\d+)+[a-z]?\d*', re.I)
_COUNTED_THINGS = re.compile(r'\b(?:k[yi] tu|chu so|so|characters?|chars|digits?)\b')


def _label_value_is_secret(value, strength, ends_phrase):
    """Whether the first word after a label is a credential and not part of a sentence."""
    if _is_placeholder(value) or _LINK.match(value) or _EMAIL.fullmatch(value):
        return False
    if strength == _OPAQUE:
        return _looks_opaque(value) and not _CALL_OR_INDEX.match(value)
    if value.isdigit():
        return len(value) >= 6 or len(value) >= 4 and ends_phrase and strength != _STRICT
    if _LENGTH_RULE.match(value) or _VERSION.fullmatch(value) or _PRICE.fullmatch(value):
        return False
    if _looks_like_password(value):
        return strength != _STRICT or len(value) >= 6 and not _TEST_OR_FILE.match(value)
    if strength == _STRICT or not ends_phrase:
        return False
    word = value.lower()
    if not re.fullmatch(r'[a-z]{6,}', word) or _SYLLABLE.fullmatch(word):
        return False
    return word not in _ORDINARY and word not in _SETTINGS


def _quoted_label_value_is_secret(value, strength):
    """"hoa hong 2026" is a password; "Enter it here" and "At least 8 characters" explain one."""
    words = value.split()
    if len(words) == 1 or strength == _OPAQUE:
        return _label_value_is_secret(value, strength, True)
    if _is_placeholder(value):
        return False
    if any(_looks_like_password(word) for word in words):
        return True
    return bool(_DIGIT.search(value)) and not _COUNTED_THINGS.search(_fold(value))


def _bare_value_is_secret(value, label, before):
    """`mật khẩu hunter2`: with no sign in between, only an obvious credential counts.

    `before` is the text in front of the label. The short labels need an account there."""
    if _is_placeholder(value) or _LABELS[label] == _OPAQUE:
        return False
    if label != 'mat khau':
        if not _ACCOUNT_BEFORE.search(before):
            return False
        if label == 'password' and re.search(r'\bmachine\s+\S+\s+login\s+\S+\s+$', before):
            return True
    if len(value) < 6 or not value.isascii() or not _is_mixed(value):
        return False
    return _label_value_is_secret(value, _STRICT, False)


def _find_labels(text):
    edits = []
    line = _Line(text)
    stop = _NextStop(_LABEL_VALUE_STOP, text)
    pos = 0
    while True:
        found = _LABEL.search(text, pos)
        if not found:
            return edits
        pos = found.end()
        last = ''
        qualifier = _QUALIFIER.match(text, pos)
        while qualifier:
            pos = qualifier.end()
            last = qualifier.group()
            qualifier = _QUALIFIER.match(text, pos)
        if _fold(last).endswith('khoan'):
            account = _ACCOUNT_NAME.match(text, pos)
            pos = account.end() if account else pos
        edit = _label_edit(text, found, pos, line, stop)
        if edit:
            edits.append(edit)
            pos = edit[1]


def _label_edit(text, found, pos, line, stop):
    """The edit for the label `found`; `pos` is behind the words that belong to the label."""
    label = ' '.join(_fold(found.group(1)).split())
    strength = _LABELS[label]
    shown = _PASSWORD if strength == _STRICT else strength
    before = text[max(0, found.start() - 120) : found.start()]
    quote = ''
    in_sentence = True  # a plain word or a short number may be the value too
    sep = _LABEL_SEPARATOR.match(text, pos)
    next_line = _NEXT_LINE.match(text, sep.end()) if sep and sep.group('sign') == ':' else None
    cell = _NEXT_CELL.match(text, pos) if not sep and _CELL_BEFORE.search(before[-20:]) else None
    if next_line or cell:
        start = (next_line or cell).end()
        in_sentence = False
    elif sep:
        if label in ('password', 'token') and pos == found.end() and sep.group('sign'):
            return None  # the field rules have judged it, with an eye on code
        quote = sep.group('quote') or ''
        start = _ANY_BLANKS.match(text, sep.end()).end() if quote else sep.end()
        if not quote and _CLOSING_QUOTE.match(text, start):
            return None
        in_sentence = not sep.group('english')  # `The password is encrypted`
    else:
        start = _BLANKS.match(text, pos).end()
        end = stop.after_trimmed(start, '.,;:?*\u2026')
        value = text[start : min(end, start + _SAMPLE)]
        if start > pos and value and _bare_value_is_secret(value, label, before):
            return start, end, _HIDDEN
        return None

    line.move(start)
    quoted = _quoted_value(text, start, line.in_string)
    if quoted:
        start, end, _ = quoted
        value = text[start : min(end, start + _SAMPLE)].strip()
        if value and _quoted_label_value_is_secret(value, strength):
            return start, end, _mask(text[start:end], shown)
        return None
    while start < len(text) and text[start] in '`(\u201c\u2018\u00ab':
        start += 1
    end = stop.after_trimmed(start, '.,;:?*\u2026')
    value = text[start : min(end, start + _SAMPLE)]
    ends_phrase = in_sentence and bool(_SENTENCE_END.match(text, end))
    if not value or not _label_value_is_secret(value, strength, ends_phrase):
        return None
    return start, end, f'{quote}{_mask(text[start:end], shown)}{quote}'


# ---------------------------------------------------------------------------

# Private keys come first: their lines must not be taken for something else. Keys known by their
# look come last, so that a password field or a cookie hides such a key completely.
_SCANNERS = (
    _find_private_keys,
    _find_authorization,
    _find_cookies,
    _find_command_options,
    _find_link_passwords,
    _find_named_values,
    _find_elements,
    _find_named_values,
    _find_elements,
    _find_fields,
    _find_labels,
    _find_webhook_links,
    _find_known_looks,
)


def redact_secrets(text):
    """`text` with every credential masked; anything that is not a non-empty str comes back as is.

    The scanners run until nothing changes. A mask may alter how its neighbours are read, and text
    that is masked again later (a log quoted in another log) has to stay the same."""
    if not isinstance(text, str) or not text:
        return text
    for _ in range(_MAX_ROUNDS):
        before = text
        for find in _SCANNERS:
            text = _apply(text, find(text))
        if text == before:
            break
    return text


# ---------------------------------------------------------------------------
# Error texts: the keys NAOTA itself holds, whatever they look like.
# ---------------------------------------------------------------------------

_KEY_FIELD = re.compile(r'(?:^|_)(?:key|keys|token|secret|password)$', re.I)
_SHORTEST_KEY = 8  # below this a value could be an ordinary word of the message


def _held_keys(node, under_key: bool = False):
    """Every text value kept under a field named like a key, at any depth."""
    if isinstance(node, dict):
        for name, value in node.items():
            yield from _held_keys(value, under_key or bool(_KEY_FIELD.search(str(name))))
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from _held_keys(value, under_key)
    elif under_key and isinstance(node, str) and len(node.strip()) >= _SHORTEST_KEY:
        yield node.strip()


def without_settings_keys(text: str, settings) -> str:
    """`text` with every key found in `settings` replaced by ***, then the usual rules applied.

    The rules above know a key by its look; an error may quote a key no rule recognises, as is or
    percent-encoded inside an address, so the values themselves are searched for as well."""
    from urllib.parse import quote

    said = str(text or '')
    for held in sorted(set(_held_keys(settings)), key=len, reverse=True):
        for spelling in {held, quote(held, safe=''), quote(held)}:
            said = said.replace(spelling, '***')
    return redact_secrets(said)
