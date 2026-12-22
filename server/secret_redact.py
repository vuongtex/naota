"""Che bí mật (API key, token bot, JWT, mật khẩu trong chuỗi kết nối) trước khi chữ rời máy chủ.

Nhật ký hội thoại và terminal của engine API (`coding_terminal`) cùng gọi vào đây, nên chỉ có
một bộ mẫu để sửa khi thêm nhà cung cấp mới; giữ hai bản thì sớm muộn một bản bị quên.
Module này không được import main, vì chính main import nó.
"""

from __future__ import annotations

import re
import string

# How NAOTA hides credentials, in two stages:
#   1. Shape rules: a value that gives itself away by its look (a vendor prefix, a JWT, a bot
#      token, an Authorization header, a password inside a link).
#   2. Name rules: a value with no telltale look that sits under a field called *_password,
#      *_token, api_key and so on (see redact_secret_fields further down).
# Chat logs under brain/memory/conversations/ are often pushed to git, so whatever slips past
# here stays public for good.

_ASCII_LOWER = frozenset(string.ascii_lowercase)
_ASCII_UPPER = frozenset(string.ascii_uppercase)
_ASCII_DIGITS = frozenset(string.digits)
_ASCII_LETTERS = _ASCII_LOWER | _ASCII_UPPER
_ASCII_ALNUM = _ASCII_LETTERS | _ASCII_DIGITS

# A secret that is long enough keeps a short head and tail so the owner can still tell which
# key it was; anything shorter is replaced outright, because a few visible characters of a short
# token are most of the token.
_SHOW_HEAD = 6
_SHOW_TAIL = 4
_SHORTEST_SHOWN = 18


def _shorten_secret(token: str) -> str:
    """'abcdef...wxyz' for a long secret, '***' for a short or empty one."""
    if token and len(token) >= _SHORTEST_SHOWN:
        return token[:_SHOW_HEAD] + '...' + token[-_SHOW_TAIL:]
    return '***'


# ---------------------------------------------------------------------------
# Stage 1a: vendor keys recognised by their prefix.
# ---------------------------------------------------------------------------

# Each row: prefix, characters the body may hold besides ASCII letters and digits, and the
# shortest body that still counts. The key must be a whole "word" of URL-safe characters: when
# the prefix sits in the middle of a longer word, or the word goes on with a character the body
# may not hold, it is left alone.
_VENDOR_KEY_SHAPES = (
    ('AIza', '_-', 30),  # Google
    ('github_pat_', '_', 10),  # GitHub fine-grained token
    ('ghp_', '', 10),  # GitHub classic token
    ('gho_', '', 10),  # GitHub OAuth token
    ('gsk_', '', 10),  # Groq
    ('hf_', '', 10),  # Hugging Face
    ('sk-', '_-', 10),  # OpenAI, Anthropic (sk-ant-...), OpenRouter (sk-or-...)
    ('tvly-', '', 10),  # Tavily
    ('xai-', '', 20),  # xAI
)
_URLSAFE_CHARS = _ASCII_ALNUM | frozenset('_-')
_VENDOR_PREFIXES = tuple(row[0] for row in _VENDOR_KEY_SHAPES)
# Finds a prefix and the rest of its word; the word-boundary and body checks happen in Python.
_VENDOR_WORD_RE = re.compile(
    '(?:' + '|'.join(re.escape(p) for p in _VENDOR_PREFIXES) + ')[A-Za-z0-9_-]*'
)


def _vendor_key_ok(word: str) -> bool:
    for prefix, extra, shortest in _VENDOR_KEY_SHAPES:
        if word.startswith(prefix):
            body = word[len(prefix):]
            allowed = _ASCII_ALNUM | frozenset(extra)
            return len(body) >= shortest and set(body) <= allowed
    return False


def _mask_vendor_keys(text: str) -> str:
    def replace(m: re.Match) -> str:
        at = m.start()
        if at and text[at - 1] in _URLSAFE_CHARS:
            return m.group(0)  # the prefix is only the tail of a longer word
        word = m.group(0)
        return _shorten_secret(word) if _vendor_key_ok(word) else word

    return _VENDOR_WORD_RE.sub(replace, text)


# ---------------------------------------------------------------------------
# Stage 1b: JWTs, Telegram bot tokens, Authorization headers, connection strings.
# ---------------------------------------------------------------------------

_URLSAFE_RUN = re.compile(r'[A-Za-z0-9_-]*')
_JWT_SEGMENT_RUN = re.compile(r'[A-Za-z0-9_=-]*')
_JWT_MARK = 'eyJ'  # base64 of '{"', the start of every JWT header
_JWT_HEAD_MIN = 10
_JWT_SEGMENT_MIN = 4
_JWT_EXTRA_SEGMENTS = 2


def _jwt_end(text: str, at: int) -> int:
    """End index of a JWT starting at `at` (where 'eyJ' is), or 0 when it is too short.

    A header of 10+ URL-safe characters after the mark, then up to two '.segment' parts of 4+
    characters each (padding '=' allowed there)."""
    pos = _URLSAFE_RUN.match(text, at + len(_JWT_MARK)).end()
    if pos - at - len(_JWT_MARK) < _JWT_HEAD_MIN:
        return 0
    for _ in range(_JWT_EXTRA_SEGMENTS):
        if not text.startswith('.', pos):
            break
        seg_end = _JWT_SEGMENT_RUN.match(text, pos + 1).end()
        if seg_end - pos - 1 < _JWT_SEGMENT_MIN:
            break
        pos = seg_end
    return pos


def _mask_jwts(text: str) -> str:
    pieces, copied = [], 0
    at = text.find(_JWT_MARK)
    while at != -1:
        end = _jwt_end(text, at)
        if not end:
            at = text.find(_JWT_MARK, at + 1)
            continue
        pieces += [text[copied:at], _shorten_secret(text[at:end])]
        copied = end
        at = text.find(_JWT_MARK, end)
    pieces.append(text[copied:])
    return ''.join(pieces)


_BOT_ID_MIN = 8
_BOT_SECRET_MIN = 30


def _mask_bot_tokens(text: str) -> str:
    """`123456789:AA...` (an optional 'bot' before it): keep the numeric bot id, hide the secret.

    Walks the colons: one with 8+ digits right before it and 30+ URL-safe characters right after
    it is a bot token. Digits already swallowed by the previous token are not reused."""
    pieces, copied = [], 0
    colon = text.find(':')
    while colon != -1:
        digits_from = colon
        while digits_from > copied and text[digits_from - 1].isdecimal():
            digits_from -= 1
        if colon - digits_from >= _BOT_ID_MIN:
            secret_end = _URLSAFE_RUN.match(text, colon + 1).end()
            if secret_end - colon - 1 >= _BOT_SECRET_MIN:
                pieces += [text[copied:colon + 1], '***']
                copied = secret_end
                colon = text.find(':', secret_end)
                continue
        colon = text.find(':', colon + 1)
    pieces.append(text[copied:])
    return ''.join(pieces)


# The header name is matched in any case; the cheap pre-check in redact_secrets looks for its
# lower-case tail.
_AUTH_HINT = 'uthorization'
_AUTH_LABEL_RE = re.compile(r'authorization\s*:', re.IGNORECASE)
_BLANK_RUN = re.compile(r'\s*')
_WORD_RUN = re.compile(r'\S+')
_SCHEME_FIRST_RE = re.compile(r'[A-Za-z]', re.IGNORECASE)
_SCHEME_EXTRA = frozenset('_.+-')


def _is_auth_scheme(word: str) -> bool:
    """`Bearer`, `Basic`, `token`...: a letter, then word characters or . + -."""
    if not _SCHEME_FIRST_RE.match(word):
        return False
    return all(ch.isalnum() or ch in _SCHEME_EXTRA for ch in word[1:])


def _mask_auth_headers(text: str) -> str:
    """`Authorization: Bearer XYZ` keeps the scheme word and hides XYZ; with no scheme the first
    word after the colon is the credential."""
    pieces, copied = [], 0
    label = _AUTH_LABEL_RE.search(text)
    while label:
        first = _WORD_RUN.match(text, _BLANK_RUN.match(text, label.end()).end())
        if first is None:
            break  # nothing but blanks until the end
        credential = first
        if _is_auth_scheme(first.group()):
            gap_end = _BLANK_RUN.match(text, first.end()).end()
            following = _WORD_RUN.match(text, gap_end) if gap_end > first.end() else None
            if following is not None:
                credential = following
        pieces += [text[copied:credential.start()], _shorten_secret(credential.group())]
        copied = credential.end()
        label = _AUTH_LABEL_RE.search(text, copied)
    pieces.append(text[copied:])
    return ''.join(pieces)


# Database and queue links: `scheme://user:PASSWORD@host`. The password goes, the user stays.
_DSN_SCHEMES = (
    'amqp',
    'amqps',
    'mongodb',
    'mongodb+srv',
    'mysql',
    'postgres',
    'postgresql',
    'redis',
    'rediss',
)


def _longest_first(words) -> str:
    """Regex alternation of literal words, longer ones tried first."""
    return '|'.join(re.escape(w) for w in sorted(words, key=len, reverse=True))


_DSN_RE = re.compile(
    '(?:' + _longest_first(_DSN_SCHEMES) + r')://[^:\s]+:(?P<pw>[^@\s]+)@',
    re.IGNORECASE,
)


def _mask_dsn_passwords(text: str) -> str:
    return _DSN_RE.sub(lambda m: text[m.start():m.start('pw')] + '***@', text)


# ---------------------------------------------------------------------------
# Stage 1c: credentials inside any other link's userinfo.
# A proxy (`http://user:pass@proxy:3128`), a git remote or an internal service link printed by a
# command keeps its username and host for debugging; only the password or bare token goes.
# ---------------------------------------------------------------------------

_TEMPLATE_WORDS = frozenset({'pass', 'passwd', 'password', 'pw', 'pwd'}) | frozenset(
    {'secret', 'token'}
)
_IDENT_FIRST = _ASCII_LETTERS | {'_'}
_IDENT_REST = _IDENT_FIRST | _ASCII_DIGITS
_UPPER_IDENT_FIRST = _ASCII_UPPER | {'_'}
_UPPER_IDENT_REST = _UPPER_IDENT_FIRST | _ASCII_DIGITS


def _is_ident(word: str, first: frozenset, rest: frozenset) -> bool:
    return bool(word) and word[0] in first and set(word[1:]) <= rest


def _is_stand_in(value: str) -> bool:
    """True for something that only stands in for a secret: a template (`{pw}`, `<password>`,
    `$TOKEN`, `${TOKEN}`, `%TOKEN%`), an existing mask (`***`, `xxxx`) or the word for the field
    itself (`password`). Those are left as written."""
    if value.casefold() in _TEMPLATE_WORDS:
        return True
    if not value:
        return False
    head, tail, inner = value[0], value[-1], value[1:-1]
    if len(value) >= 2 and head == '{' and tail == '}':
        return '\n' not in inner
    if len(value) >= 3 and head == '<' and tail == '>' and '<' not in inner and '>' not in inner:
        return True
    if head == '$':
        name = value[1:]
        if name.startswith('{'):
            name = name[1:]
        if name.endswith('}'):
            name = name[:-1]
        if _is_ident(name, _IDENT_FIRST, _IDENT_REST):
            return True
    if (
        len(value) >= 3
        and head == '%'
        and tail == '%'
        and _is_ident(inner, _UPPER_IDENT_FIRST, _UPPER_IDENT_REST)
    ):
        return True
    return set(value) in ({'*'}, {'x'})


# Characters that end the userinfo part of `//userinfo@`.
_USERINFO_RUN = re.compile('[^\\s' + re.escape('/?#@"\'') + ']*')
# `https://TOKEN@host`: one opaque credential and no colon (`git remote set-url origin
# https://<token>@github.com/...`). It needs 8+ characters so a short login such as
# `ssh://git@host` is kept.
_TOKEN_URL_SCHEMES = ('ftp', 'ftps', 'git', 'http', 'https', 'sftp', 'ssh', 'ws', 'wss')
_TOKEN_URL_HEAD_RE = re.compile('(?:' + _longest_first(_TOKEN_URL_SCHEMES) + ')://', re.I)
_BARE_TOKEN_RUN = re.compile('[^\\s' + re.escape(':@/"\'') + ']*')
_BARE_TOKEN_MIN = 8
_NON_BLANK_RUN = re.compile(r'\S*')


def _mask_bare_url_tokens(text: str) -> str:
    pieces, copied, n = [], 0, len(text)
    head = _TOKEN_URL_HEAD_RE.search(text)
    while head:
        token_from = head.end()
        token_to = _BARE_TOKEN_RUN.match(text, token_from).end()
        host_from = token_to + 1
        if (
            token_to - token_from >= _BARE_TOKEN_MIN
            and text.startswith('@', token_to)
            and host_from < n
            and not text[host_from].isspace()
        ):
            token = text[token_from:token_to]
            if not _is_stand_in(token):
                pieces += [text[copied:token_from], _shorten_secret(token)]
                copied = token_to
            # The rest of the link (up to the next blank) belongs to this match.
            head = _TOKEN_URL_HEAD_RE.search(text, _NON_BLANK_RUN.match(text, host_from).end())
        else:
            head = _TOKEN_URL_HEAD_RE.search(text, head.start() + 1)
    pieces.append(text[copied:])
    return ''.join(pieces)


def _mask_userinfo_passwords(text: str) -> str:
    """`//user:PASSWORD@` becomes `//user:***@`; the user part (empty for `redis://:pw@`) stays."""
    pieces, copied = [], 0
    slashes = text.find('//')
    while slashes != -1:
        info_from = slashes + 2
        info_to = _USERINFO_RUN.match(text, info_from).end()
        if info_to == info_from or not text.startswith('@', info_to):
            slashes = text.find('//', slashes + 1)
            continue
        user, colon, password = text[info_from:info_to].partition(':')
        if colon and password and not _is_stand_in(password):
            pieces += [text[copied:info_from], user + ':***']
            copied = info_to
        slashes = text.find('//', info_to + 1)
    pieces.append(text[copied:])
    return ''.join(pieces)


def _redact_url_userinfo(text: str) -> str:
    """Bare tokens first, then user:password pairs; scheme, user and host stay readable."""
    return _mask_userinfo_passwords(_mask_bare_url_tokens(text))


def redact_secrets(text: str) -> str:
    """Trả lại `text` với khoá API, token bot Telegram, JWT, mật khẩu kết nối DB đã bị che.

    Mỗi regex chỉ chạy khi trong chữ có dấu hiệu rẻ của nó (vd 'eyJ', '://'), nên dòng chữ
    thường gần như không tốn gì.
    """
    if not text or not isinstance(text, str):
        return text
    if _JWT_MARK in text:
        text = _mask_jwts(text)
    if any(prefix in text for prefix in _VENDOR_PREFIXES):
        text = _mask_vendor_keys(text)
    if ':' in text:
        text = _mask_bot_tokens(text)
    if _AUTH_HINT in text:
        text = _mask_auth_headers(text)
    if '://' in text:
        text = _mask_dsn_passwords(text)
    if '@' in text and '//' in text:
        text = _redact_url_userinfo(text)
    return redact_secret_fields(text)


# ---------------------------------------------------------------------------
# Stage 2: credentials found by the NAME of the field that holds them.
#
# A shop's POS, shipping or marketplace key has no vendor prefix, so `GHN_API_KEY=7c41...` from
# `cat .env`, a config dump `{"api_key": "..."}` or a key made only of digits
# (`"api_key": 730194628815503927`: YAML reads it as a number and json.dumps writes it without
# quotes) would pass stage 1 untouched. Here the field name decides.
# ---------------------------------------------------------------------------

# Last word of a key that always names a credential, whatever the value looks like.
_STRONG_LAST_WORDS = frozenset(
    {'password', 'passwd', 'pwd', 'passphrase', 'secret', 'credential', 'credentials'}
)
# Last word that names a credential only when the value also looks like one (`TOKEN=local` is not).
_WEAK_LAST_WORDS = frozenset({'token', 'apikey'})
# `<qualifier>_key`: these qualifiers make the key a credential whatever the value...
_HARD_KEY_QUALIFIERS = frozenset({'encryption', 'hmac', 'master', 'private', 'secret', 'signing'})
# ...and these only when the value looks like one. A bare `key` (cache key, sort key) is neither.
_SOFT_KEY_QUALIFIERS = frozenset({'access', 'api', 'app', 'auth', 'client', 'license', 'partner'})
_KEY_QUALIFIERS = _HARD_KEY_QUALIFIERS | _SOFT_KEY_QUALIFIERS
# `DB_PASS`, `SMTP_PW`: short forms count only after a qualifier word.
_SHORT_PASSWORD_WORDS = frozenset({'pass', 'pw'})
# Fields whose value is a password: it is dropped whole, never shown as head...tail.
_PASSWORD_WORDS = (_STRONG_LAST_WORDS - {'credential', 'credentials'}) | _SHORT_PASSWORD_WORDS

# Setting values that are never a secret (`PASSWORD_AUTH=yes`, `token: null`).
_PLAIN_SETTING_WORDS = frozenset({'true', 'yes', 'on', 'false', 'no', 'off'}) | frozenset(
    {'none', 'null', 'nil', 'undefined'}
)
# A value that reads the secret from somewhere else instead of holding it.
_LOOKUP_STARTS = ('$', '<', '{{', '%(', 'process.env', 'os.getenv', 'os.environ')
_KEY_SEPARATORS = str.maketrans({'.': '_', '-': '_'})


def _key_words(key: str) -> list:
    """`shopApiKey` / `SHOP_API_KEY` / `shop.api-key` -> ['shop', 'api', 'key']."""
    marked = []
    before = ''
    for ch in key:
        if ch in _ASCII_UPPER and (before in _ASCII_LOWER or before in _ASCII_DIGITS):
            marked.append('_')
        marked.append(ch)
        before = ch
    flat = ''.join(marked).lower().translate(_KEY_SEPARATORS)
    return [word for word in flat.split('_') if word]


def secret_key_strength(key: str) -> str:
    """'strong' when the key names a credential outright, 'weak' when it does only for an opaque value,
    '' otherwise. Judged on the LAST word so `token_count`, `max_tokens`, `password_policy` stay readable."""
    words = _key_words(key or '')
    if not words:
        return ''
    last = words[-1]
    prev = words[-2] if len(words) > 1 else ''
    if last in _STRONG_LAST_WORDS or (last in _SHORT_PASSWORD_WORDS and prev):
        return 'strong'
    if last in _WEAK_LAST_WORDS:
        return 'weak'
    if last == 'key':
        if prev in _HARD_KEY_QUALIFIERS:
            return 'strong'
        if prev in _SOFT_KEY_QUALIFIERS:
            return 'weak'
    return ''


_HEX_CHARS = frozenset(string.hexdigits)
_TOKEN_CHARS = _ASCII_ALNUM | frozenset('_./+=:-')


def looks_like_opaque_credential(value: str) -> bool:
    """Credential-like shape, so short technical values (`local`, `CPU`) are not masked for their key name."""
    size = len(value)
    if size < 12:
        return False
    chars = set(value)
    if size >= 16 and chars <= _HEX_CHARS:
        return True  # a hex digest or hex key
    if size >= 20 and chars <= _TOKEN_CHARS:
        return True  # a long base64 / URL-safe token
    if ' ' in chars:
        return False
    # Otherwise it must mix at least two of: lower-case letters, upper-case letters, digits.
    mixes = (chars & _ASCII_LOWER, chars & _ASCII_UPPER, chars & _ASCII_DIGITS)
    return sum(1 for kind in mixes if kind) >= 2


def _is_lookup(value: str) -> bool:
    return value.startswith(_LOOKUP_STARTS)


def _is_masked_already(value: str) -> bool:
    """Our own output (`***`, `abcdef...wxyz`) must not be masked a second time."""
    if '***' in value:
        return True
    # head of 1 to 6 characters, '...', exactly 4 characters, no blanks anywhere
    return (
        8 <= len(value) <= 13
        and value[-7:-4] == '...'
        and not any(ch.isspace() for ch in value)
    )


def _is_working_dir(key: str, value: str) -> bool:
    """`PWD=/srv/shop` in an environment dump is the current folder, not a password."""
    return _key_words(key)[-1] == 'pwd' and value.startswith(('/', '~'))


def _should_mask(key: str, value: str, *, quoted: bool = True) -> bool:
    strength = secret_key_strength(key)
    v = (value or '').strip()
    if not strength or not v or v.lower() in _PLAIN_SETTING_WORDS:
        return False
    if _is_lookup(v) or _is_masked_already(v):
        return False
    if strength == 'strong' and quoted:
        return True
    return looks_like_opaque_credential(v) or (v.isdigit() and len(v) >= 6)


def _mask_value(value: str) -> str:
    """head...tail keeps the vendor shape for long keys; an all-digit key keeps nothing (6+4 of 18 digits is
    most of it)."""
    return '***' if value.isdigit() else _shorten_secret(value)


# KEY=value with an upper-case key (an all-caps name is almost never prose). `==` is a comparison.
_UPPER_ENV_LINE_RE = re.compile(
    r'(?<![A-Za-z0-9_$])([A-Z][A-Z0-9_]{0,80})([ \t]*=(?!=)[ \t]*)'
    r"(?:\"([^\"\n]*)\"|'([^'\n]*)'|([^\s'\"]+))"
)
# YAML / object-literal line: `  api_key: 730194628815503927` or `apiKey: "abc...",`.
_YAML_LINE_RE = re.compile(
    r"^([ \t]*(?:-[ \t]+)?)([A-Za-z_][A-Za-z0-9_.\-]{0,80})(:[ \t]+)(?:\"([^\"\n]*)\"|'([^'\n]*)'|([^\s'\"#,]+))"
    r'(?=[ \t]*,?[ \t]*(?:#.*)?\r?$)',
    re.MULTILINE,
)
_FIELD_HINTS = ('key', 'token', 'secret', 'pass', 'pw', 'credential')


def _sub_env(m: re.Match) -> str:
    key = m.group(1)
    value = next(g for g in (m.group(3), m.group(4), m.group(5)) if g is not None)
    # An unquoted call (`SECRET = os.urandom(16)`) is code, not a leaked value.
    if m.group(5) is not None and '(' in value:
        return m.group(0)
    if _is_working_dir(key, value) or not _should_mask(key, value):
        return m.group(0)
    masked = _mask_value(value)
    if m.group(3) is not None:
        masked = f'"{masked}"'
    elif m.group(4) is not None:
        masked = f"'{masked}'"
    return f'{key}{m.group(2)}{masked}'


def _sub_yaml(m: re.Match) -> str:
    quoted = m.group(4) is not None or m.group(5) is not None
    value = next(g for g in (m.group(4), m.group(5), m.group(6)) if g is not None)
    if not _should_mask(m.group(2), value, quoted=quoted):
        return m.group(0)
    masked = _mask_value(value)
    if m.group(4) is not None:
        masked = f'"{masked}"'
    elif m.group(5) is not None:
        masked = f"'{masked}'"
    return f'{m.group(1)}{m.group(2)}{m.group(3)}{masked}'


# --- Quoted fields: "name": value, also inside a JSON string that was encoded again ------------
# When JSON is embedded in another JSON string, every quote picks up backslashes (`\"name\":`).
# The reader takes the backslash run in front of the opening quote and expects the very same run
# in front of every other quote of that field, so one, two or more levels of encoding all work.

_FIELD_NAME_RUN = re.compile(r'[A-Za-z0-9_.\-]*')
_FIELD_NAME_MAX = 128
_FIELD_VALUE_MAX = 4096
_STRING_BODY_RUN = {q: re.compile('[^' + re.escape(q) + '\\\\\\n]*') for q in ('"', "'")}
_NUMBER_RUN = re.compile(r'[\d.eE+\-]*')


def _field_name_at(text: str, quote_at: int, floor: int):
    """Read `<esc>"name<esc>"  :  ` from the quote at `quote_at`.

    Returns (start, esc, name, value_at) or None. `start` is where the backslash run begins; it may
    not reach back before `floor`, the end of the previous field."""
    start = quote_at
    while start and text[start - 1] == '\\':
        start -= 1
    if start < floor:
        return None
    esc = text[start:quote_at]
    name_from = quote_at + 1
    name_to = _FIELD_NAME_RUN.match(text, name_from).end()
    if not 0 < name_to - name_from <= _FIELD_NAME_MAX:
        return None
    closing = esc + text[quote_at]
    if not text.startswith(closing, name_to):
        return None
    colon = _BLANK_RUN.match(text, name_to + len(closing)).end()
    if not text.startswith(':', colon):
        return None
    value_at = _BLANK_RUN.match(text, colon + 1).end()
    return start, esc, text[name_from:name_to], value_at


def _string_field_value(text: str, value_at: int, wrap: str):
    """A quoted string value wrapped by `wrap` (escapes + quote) on both sides: (from, to, end)."""
    if not text.startswith(wrap, value_at):
        return None
    body_from = value_at + len(wrap)
    body_to = _STRING_BODY_RUN[wrap[-1]].match(text, body_from).end()
    if not 0 < body_to - body_from <= _FIELD_VALUE_MAX or not text.startswith(wrap, body_to):
        return None
    return body_from, body_to, body_to + len(wrap)


def _number_end(text: str, value_at: int):
    """End of a bare number at `value_at`, or None.

    The number may not run straight into a letter, digit, '_' or '.'; when it does, it is cut
    back to its last '+' or '-' (so `12+ab` still yields `12`)."""
    first = value_at + 1 if text.startswith('-', value_at) else value_at
    if first >= len(text) or not text[first].isdecimal():
        return None
    end = _NUMBER_RUN.match(text, first + 1).end()
    while end < len(text) and (text[end].isalnum() or text[end] in '_.'):
        end = max(text.rfind('+', first + 1, end), text.rfind('-', first + 1, end))
        if end == -1:
            return None
    return end


def _rewrite_fields(text: str, quotes: str, rewrite) -> str:
    """Visit every quoted field whose name starts at one of `quotes`.

    `rewrite(text, field)` returns (end, replacement_or_None) when a value follows, None otherwise.
    A field that is read but kept still counts as read: scanning resumes after it."""
    finder = re.compile('[' + re.escape(quotes) + ']')
    pieces, copied, floor = [], 0, 0
    hit = finder.search(text)
    while hit:
        field = _field_name_at(text, hit.start(), floor)
        outcome = rewrite(text, field) if field else None
        if outcome is None:
            hit = finder.search(text, hit.start() + 1)
            continue
        end, replacement = outcome
        if replacement is not None:
            pieces += [text[copied:replacement[0]], replacement[1]]
            copied = replacement[2]
        floor = end
        hit = finder.search(text, end)
    pieces.append(text[copied:])
    return ''.join(pieces)


def _rewrite_string_field(text: str, field):
    start, esc, name, value_at = field
    wrap = esc + text[start + len(esc)]
    found = _string_field_value(text, value_at, wrap)
    if found is None:
        return None
    body_from, body_to, end = found
    value = text[body_from:body_to]
    if not _should_mask(name, value):
        return end, None
    return end, (body_from, _mask_value(value), body_to)


def _rewrite_number_field(text: str, field):
    start, esc, name, value_at = field
    end = _number_end(text, value_at)
    if end is None:
        return None
    if not secret_key_strength(name):
        return end, None
    # The number becomes a quoted mask so the JSON stays valid at the same escape level.
    wrap = esc + text[start + len(esc)]
    return end, (value_at, f'{wrap}***{wrap}', end)


# --- Any-case `name=value` / `name: value` anywhere in a line ----------------------------------
# The upper-case env rule misses a token in an error link (`...?access_token=EAAG...`), a log line
# `login ok, db password=Tr0ub4dor` or a quoted password that contains the other quote mark. This
# reader starts from each '=' or ':' and walks back to the field name, then forward to the value.

_NAME_CHARS = _ASCII_ALNUM | frozenset('_.-')
# A name may not continue a word: these characters right before it rule the position out.
_NAME_BLOCKERS = _ASCII_ALNUM | frozenset('_$.')
_NAME_MAX = 81
_VALUE_MAX = 4096
_QUOTES = '"\''
_SEP_FINDER = re.compile('[=:]')
_QUOTED_BODY_RUN = {q: re.compile('[^' + re.escape(q) + '\\\\\\r\\n]*') for q in _QUOTES}
_PLAIN_VALUE_RUN = re.compile('[^\\s' + re.escape(',;&}]"\'<>()[') + ']*')
_LETTERS_UNDERSCORE = _ASCII_LETTERS | {'_'}


def _closing_quote(text: str, opening: int) -> int:
    """Index of the quote that closes the one at `opening`, or -1.

    Backslash escapes are honoured (`\\"` does not close), the value stays on one line, and it holds
    1 to 4096 characters, an escape pair counting as one."""
    quote, n = text[opening], len(text)
    body = _QUOTED_BODY_RUN[quote]
    pos, count = opening + 1, 0
    while True:
        stop = body.match(text, pos).end()
        count += stop - pos
        if count > _VALUE_MAX or stop >= n:
            return -1
        ch = text[stop]
        if ch == quote:
            return stop if count else -1
        if ch != '\\' or stop + 1 >= n or text[stop + 1] == '\n' or count == _VALUE_MAX:
            return -1
        count += 1
        pos = stop + 2


def _name_start(text: str, name_to: int, floor: int, quote: str):
    """Leftmost valid start of the name that ends at `name_to`, or None.

    An unquoted name normally starts at the beginning of its word, but may also start right after
    a '-' inside it; that matters when the whole word is too long (over 81 characters) or starts
    with a digit. A quoted name must start right after its quote."""
    lowest = max(0, name_to - _NAME_MAX - 1)
    run_from = name_to
    while run_from > lowest and text[run_from - 1] in _NAME_CHARS:
        run_from -= 1
    if quote:
        opener = run_from - 1
        if (
            opener < floor
            or name_to - run_from > _NAME_MAX
            or text[opener] != quote
            or text[run_from] not in _ASCII_LETTERS
            or (opener and text[opener - 1] in _NAME_BLOCKERS)
        ):
            return None
        return run_from
    for at in range(max(run_from, floor, name_to - _NAME_MAX), name_to):
        if text[at] in _ASCII_LETTERS and (at == 0 or text[at - 1] not in _NAME_BLOCKERS):
            return at
    return None


def _read_assignment(text: str, sep_at: int, floor: int):
    """Parse the field around the separator at `sep_at`.

    Returns (name, sep_text, value_mark, value_from, value_to, end); value_mark is the value's
    quote, '' for a bare value."""
    n = len(text)
    after = text[sep_at + 1:sep_at + 2]
    if (text[sep_at] == '=' and after == '=') or (text[sep_at] == ':' and after in ('/', ':')):
        return None  # `==` compares, `://` and `::` are not assignments
    gap_from = sep_at
    while gap_from and text[gap_from - 1] in ' \t':
        gap_from -= 1
    if not gap_from:
        return None
    name_mark = text[gap_from - 1] if text[gap_from - 1] in _QUOTES else ''
    name_to = gap_from - len(name_mark)
    name_from = _name_start(text, name_to, floor, name_mark)
    if name_from is None:
        return None
    value_at = sep_at + 1
    while value_at < n and text[value_at] in ' \t':
        value_at += 1
    sep_text = text[name_to + len(name_mark):value_at]
    if value_at < n and text[value_at] in _QUOTES:
        closing = _closing_quote(text, value_at)
        if closing == -1:
            return None
        return text[name_from:name_to], sep_text, text[value_at], value_at + 1, closing, closing + 1
    value_to = min(_PLAIN_VALUE_RUN.match(text, value_at).end(), value_at + _VALUE_MAX)
    if value_to == value_at:
        return None
    return text[name_from:name_to], sep_text, '', value_at, value_to, value_to


def _is_code_reference(value: str) -> bool:
    """`self.password`, `user_token`: dotted names of letters and '_' only."""
    return all(part and set(part) <= _LETTERS_UNDERSCORE for part in value.split('.'))


def _assignment_mask(name: str, sep_text: str, value_mark: str, value: str):
    """The masked text for this value, or None to keep it."""
    v = (value or '').strip()
    strength = secret_key_strength(name)
    if not strength or not v or _is_masked_already(v) or _is_working_dir(name, v):
        return None
    quoted = bool(value_mark)
    mask = _should_mask(name, v, quoted=quoted)
    if not mask and strength == 'strong' and not quoted:
        # A plain word after `password=` in a log line is the password itself; a code reference is
        # not. After a colon the word must also hold a digit or a symbol, so a sentence such as
        # "secret: tôi thích" stays readable.
        mask = (
            v.lower() not in _PLAIN_SETTING_WORDS
            and not _is_lookup(v)
            and not _is_code_reference(v)
            and ('=' in sep_text or not v.isalpha())
        )
    if not mask:
        return None
    # A password's head and tail are part of the password: drop it whole. API keys keep their shape.
    return '***' if _key_words(name)[-1] in _PASSWORD_WORDS else _mask_value(v)


def _mask_assignments(text: str) -> str:
    pieces, copied, floor = [], 0, 0
    sep = _SEP_FINDER.search(text)
    while sep:
        found = _read_assignment(text, sep.start(), floor)
        if found is None:
            sep = _SEP_FINDER.search(text, sep.start() + 1)
            continue
        name, sep_text, value_mark, value_from, value_to, end = found
        masked = _assignment_mask(name, sep_text, value_mark, text[value_from:value_to])
        if masked is not None:
            # Only the value changes; the name, separator and quotes are copied as they were.
            pieces += [text[copied:value_from], masked]
            copied = value_to
        floor = end
        sep = _SEP_FINDER.search(text, end)
    pieces.append(text[copied:])
    return ''.join(pieces)


# Query parameters that carry a credential although their name alone does not say so to the rules
# above: plain keys and sessions, OAuth codes, and request signatures of pre-signed storage links.
_QUERY_SECRET_NAMES = (
    ('key', 'code', 'auth', 'session', 'jwt', 'usertoken')
    + ('sig', 'signature', 'x-amz-signature', 'x-goog-signature')
)
_QUERY_SECRET_RE = re.compile(
    '(?<=[?&])(' + _longest_first(_QUERY_SECRET_NAMES) + ')=([^&#\\s"\'<>]{8,})',
    re.IGNORECASE,
)


def redact_secret_fields(text: str) -> str:
    """Mask credential values found by their field name: KEY=value, JSON/repr fields (numbers included),
    YAML lines. Called by redact_secrets; safe on any text (code keeps env lookups and type hints)."""
    if not text or not isinstance(text, str):
        return text
    if '=' in text and ('?' in text or '&' in text):
        text = _QUERY_SECRET_RE.sub(lambda m: f'{m.group(1)}={_mask_value(m.group(2))}', text)
    low = text.lower()
    if not any(h in low for h in _FIELD_HINTS):
        return text
    if '=' in text:
        text = _UPPER_ENV_LINE_RE.sub(_sub_env, text)
    if ':' in text:
        text = _rewrite_fields(text, _QUOTES, _rewrite_number_field)
        for quote in _QUOTES:
            text = _rewrite_fields(text, quote, _rewrite_string_field)
        text = _YAML_LINE_RE.sub(_sub_yaml, text)
    if '=' in text or ':' in text:
        text = _mask_assignments(text)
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
