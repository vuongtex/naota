"""Turn the arguments of an API model's tool call into a dict, or say why the tool did not run.

Models drop a comma or leave one too many. That is safe to repair, because every value is still
there. Anything else, above all a text that was cut off, is refused: running a tool with half a note
or no arguments at all does harm that the model never learns about.

The refusal is stored in the conversation, so it must not carry a password that arrived in the call.
"""

import json
import math
import re

import secret_redact

_MALFORMED = 'its JSON arguments are cut off or malformed'
_NOT_OBJECT = 'its arguments are not a JSON object'

_EXTRACT_LIMIT = 380
# secret_redact slows down on long texts, so it only ever gets the first part.
_REDACT_LIMIT = 16 * 1024
_HIDDEN = '"***"'

# One token with the whitespace before it. A number or word must end where a token can end, so
# `1-2`, `01` and `truefalse` match nothing. The string part is unrolled: an open string fails in
# linear time.
_TOKEN = re.compile(
    r'''[ \t\n\r]*
    (?: ( "[^"\\]* (?: \\ (?: ["\\/bfnrt] | u[0-9a-fA-F]{4} ) [^"\\]* )* " )
      | ( [{}\[\]:,] )
      | ( (?: -?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)? | true | false | null )
          (?= [ \t\n\r{}\[\]:,"] | \Z ) )
    )''',
    re.VERBOSE,
)
_JSON_SPACE = re.compile(r'[ \t\n\r]*')
_SURROGATE = re.compile('[\ud800-\udfff]')

# What the token reader yields.
_KEY, _VALUE, _OPEN, _CLOSE = 'key', 'value', 'open', 'close'
_CLOSES = {'}': '{', ']': '['}


class _Fault(Exception):
    """The text stops making sense. Carries no text, so nothing can leak through a traceback."""


def _tokens(text):
    """Read JSON that may lack commas or have one too many at the end of a list or object.

    Yields (role, start, end, follows); `follows` says that a complete neighbour stands before this
    one in the same container, so a comma belongs between them. Colons and commas are checked here
    and never yielded. Raises _Fault at the first thing that two misplaced commas cannot explain.
    """
    containers = []
    # 'value': one must come. 'first': a container was just opened. 'more': a neighbour is complete.
    # 'next': the same, and its comma was seen. 'colon': a key was read. 'end': all is closed.
    state = 'value'
    pos = 0
    while state != 'end':
        match = _TOKEN.match(text, pos)
        if match is None:
            raise _Fault
        start, end = match.span(match.lastindex)
        glued = start == pos
        pos = end
        char = text[start]

        if state == 'colon':
            if char != ':':
                raise _Fault
            state = 'value'
        elif char == ':':
            raise _Fault
        elif char == ',':
            if state != 'more':
                raise _Fault  # a doubled or leading comma: a value may be missing
            state = 'next'
        elif char in _CLOSES:
            if state == 'value' or containers.pop() != _CLOSES[char]:
                raise _Fault
            yield _CLOSE, start, end, False
            state = 'more' if containers else 'end'
        else:
            follows = state in ('more', 'next')
            if state != 'value' and containers[-1] == '{':
                if char != '"':
                    raise _Fault
                yield _KEY, start, end, follows
                state = 'colon'
                continue
            if state == 'more' and glued:
                raise _Fault  # `"x""y"` may as well be one text with an unescaped quote
            if char in '{[':
                yield _OPEN, start, end, follows
                containers.append(char)
                state = 'first'
            else:
                yield _VALUE, start, end, follows
                state = 'more' if containers else 'end'
    if _JSON_SPACE.match(text, pos).end() != len(text):
        raise _Fault


def _with_commas_fixed(text):
    """The same document with a comma exactly where one belongs. Strings are copied as they are.

    A repeated key is a _Fault: with two faults in one text it is unclear what was meant.
    """
    pieces = []
    keys_seen = []  # one set for each open container, to compare keys within one object only
    for role, start, end, follows in _tokens(text):
        token = text[start:end]
        if follows:
            pieces.append(',')
        pieces.append(token)
        if role is _KEY:
            pieces.append(':')
            # Decoded, because "\u0061" and "a" are the same key.
            key = json.loads(token, strict=False) if '\\' in token else token[1:-1]
            if key in keys_seen[-1]:
                raise _Fault
            keys_seen[-1].add(key)
        elif role is _OPEN:
            keys_seen.append(set())
        elif role is _CLOSE:
            keys_seen.pop()
    return ''.join(pieces)


def _finite(number):
    value = float(number)
    if not math.isfinite(value):
        raise ValueError('number too large')
    return value


def _no_constant(name):
    raise ValueError('NaN and Infinity are not JSON')


def _load(text, **options):
    """json.loads without its extensions. Raises _Fault for everything the parser cannot do."""
    try:
        return json.loads(text, parse_float=_finite, parse_constant=_no_constant, **options)
    except (ValueError, RecursionError, MemoryError):
        pass
    raise _Fault  # outside the except block: the original message can quote the input


def parse_tool_arguments(raw):
    """(dict, None) when the call can run, (None, text for the model) when it must not."""
    if raw is None:
        return {}, None
    if isinstance(raw, dict):
        return raw, None
    if not isinstance(raw, str):
        return None, _refusal(f'{_NOT_OBJECT} (got {type(raw).__name__[:40]})')
    text = raw.strip()
    if text in ('', 'None'):
        return {}, None
    try:
        try:
            # strict=False: models often put a real line break inside a string.
            value = _load(text, strict=False)
        except _Fault:
            value = _load(_with_commas_fixed(text), strict=False)
    except _Fault:
        return None, _refusal(_MALFORMED, text)
    if not isinstance(value, dict):
        return None, _refusal(_NOT_OBJECT, text)
    return value, None


def wire_arguments(raw, args) -> str:
    """The arguments text for the history: always a strict JSON object, unchanged if it was one."""
    if not isinstance(args, dict):
        return '{}'
    if isinstance(raw, str):
        try:
            if isinstance(_load(raw), dict):
                raw.encode('utf-8')
                return raw
        except (_Fault, UnicodeEncodeError):
            pass
    try:
        text = json.dumps(args, ensure_ascii=False, allow_nan=False)
    except Exception:  # odd types can raise anything, and the chat turn must go on
        return '{}'
    # Half of a surrogate pair cannot be sent as UTF-8, its escape can.
    return _SURROGATE.sub(lambda half: f'\\u{ord(half[0]):04x}', text)


def _refusal(reason, text=None):
    message = f'ERROR: the tool was NOT run, because {reason}.'
    if text is not None:
        message += f' Received: {_safe_extract(text)}'
    return message + '\nSend the whole tool call again with complete, valid JSON arguments.'


def _safe_extract(text):
    """The start of what arrived, up to the fault, with secrets hidden.

    Only complete tokens are shown. So a string that was cut off, or one in some other quoting, does
    not show up at all, and neither does anything behind the fault, where it is unclear what is a
    value.
    """
    shown, end = _readable_part(text)
    try:
        shown = secret_redact.redact_secrets(shown)
    except Exception:  # without redaction nothing may be shown
        shown = ''
    if len(shown) > _EXTRACT_LIMIT:
        return f'{shown[:_EXTRACT_LIMIT]}... [{len(text)} characters in total]'
    if end < len(text):
        return f'{shown}... [stopped here, {len(text) - end} more characters not shown]'
    return shown


def _readable_part(text):
    """(shown, end): the first complete tokens, with the values of credential fields hidden."""
    pieces = []
    end = 0
    depth = 0
    hidden_from = None  # depth of a hidden list or object while inside it
    hide_next = False  # a credential name was read, its value has not come yet
    named = False  # some field name was read
    try:
        for role, start, stop, _follows in _tokens(text):
            if stop > _REDACT_LIMIT:
                break
            if role is _CLOSE:
                depth -= 1
            if hidden_from is not None:
                if role is _OPEN:
                    depth += 1
                elif role is _CLOSE and depth == hidden_from:
                    hidden_from = None
                end = stop
                continue
            token = text[start:stop]
            is_text = token[0] == '"'
            named = named or role is _KEY
            if hide_next and role in (_VALUE, _OPEN):
                token = _HIDDEN
                hide_next = False
                if role is _OPEN:
                    hidden_from = depth
            elif is_text:
                hide_next = hide_next or _is_credential_name(token)
                # An escape can hide a secret from the redactor (JSON inside a string,
                # `\u0068unter2`), and a text without any field name gives it nothing to go by.
                if '\\u' in token or '\\"' in token or not named:
                    token = _HIDDEN
            if role is _OPEN:
                depth += 1
            # What stands between two tokens is only whitespace, a colon or a comma.
            pieces += (text[end:start], token)
            end = stop
    except _Fault:
        pass
    return ''.join(pieces), end


def _is_credential_name(token):
    # No field name is this long, and the check must stay cheap on long values.
    if len(token) > 200:
        return False
    try:
        name = json.loads(token, strict=False)
        # A lone `key` may name anything, but here hiding a harmless value costs nothing.
        return name.lower() == 'key' or bool(secret_redact.secret_key_strength(name))
    except Exception:  # cannot tell: hide
        return True
