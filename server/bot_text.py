"""Small text and error helpers shared by every part of the customer bot."""
import asyncio
import inspect
import logging
import re
import secrets
import unicodedata

log = logging.getLogger("naota.bot")

# Zero width, bidi controls, soft hyphen, tag characters. A joiner between
# emoji stays, otherwise family emoji fall apart.
_INVISIBLE = re.compile(
    "[\u00ad\u061c\u180e\u200b\u200c\u200e\u200f\u202a-\u202e\u2060-\u2064"
    "\u2066-\u206f\ufeff\U000e0000-\U000e007f]|(?<=\\w)\u200d|\u200d(?=\\w)")
_TAG = "shop_data"
CUT_MARK = "[\u2026]"  # the prompt explains exactly this mark, so there is no other
# Anything that could be read as our frame, however it is spelled.
_TAG_LOOKALIKE = re.compile(r"[<\uff1c\u2039](?=[\W_]{0,12}shop[\W_]{0,4}data)", re.I)


def default_pick(vi, en):
    return vi


def as_text(value):
    """Stored fields can have a wrong type; anything but text or a number is nothing."""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return ""


def as_list(value):
    return list(value) if isinstance(value, (list, tuple)) else []


def as_dict(value):
    return value if isinstance(value, dict) else {}


def plain_copy(value):
    """A copy of nested data, without anything that can be called."""
    if isinstance(value, dict):
        return {k: plain_copy(v) for k, v in value.items() if not callable(v)}
    if type(value) in (list, tuple):
        return type(value)(plain_copy(v) for v in value if not callable(v))
    return set(value) if type(value) is set else value


def as_number(value, default=0.0):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return number if number == number and abs(number) != float("inf") else default


def strip_invisible(text):
    return _INVISIBLE.sub("", as_text(text))


def one_line(text, limit=0):
    line = " ".join(as_text(text).split())
    return line[:limit].rstrip() if limit and len(line) > limit else line


def short_name(text, limit=40):
    """A name typed by a stranger: one short line that cannot close a bracket."""
    return one_line(re.sub(r"[\[\](){}<>\uff1c\uff1e\u3010\u3011:\uff1a|`]", " ", strip_invisible(text)), limit)


def fold(text):
    """Lower case without Vietnamese accents; other scripts stay readable."""
    flat = unicodedata.normalize("NFD", as_text(text).casefold())
    flat = re.sub("[\u0300-\u036f]", "", flat).replace("\u0111", "d")
    return unicodedata.normalize("NFC", flat)


def squash(text):
    """Letters and digits only: equal when two texts say the same words."""
    return " ".join(re.sub(r"[\W_]+", " ", fold(text)).split())


def cut(text, limit, mark=CUT_MARK):
    return text if len(text) <= limit else text[:limit] + mark


def disarm(text):
    return _TAG_LOOKALIKE.sub("(", as_text(text))


def frame(kind, text, secret=False):
    """Wrap text as data. secret adds a part nobody can guess, new every call."""
    tag = _TAG + ("_" + secrets.token_hex(6) if secret else "")
    return f'<{tag} kind="{kind}">\n{disarm(text).strip()}\n</{tag}>'


def attempt_now(label, fn, *args, default=None, **kwargs):
    """Run a side job; when it is missing or fails, log and use the default."""
    if fn is None:
        return default
    try:
        return fn(*args, **kwargs)
    except Exception as exc:  # cancellation is not an Exception, it passes through
        log.warning("bot: %s failed: %s", label, type(exc).__name__)
        return default


async def attempt(label, fn, *args, default=None, heavy=False, **kwargs):
    """Same for plain and async jobs. heavy moves a plain job off the loop."""
    if fn is None:
        return default
    try:
        call = getattr(fn, "__call__", fn)
        if heavy and not (inspect.iscoroutinefunction(fn) or inspect.iscoroutinefunction(call)):
            result = await asyncio.to_thread(fn, *args, **kwargs)
        else:
            result = fn(*args, **kwargs)
        return await result if inspect.isawaitable(result) else result
    except Exception as exc:
        log.warning("bot: %s failed: %s", label, type(exc).__name__)
        return default


class Parts:
    """What the rest of the app hands in. A missing optional part reads as None."""

    NAMES = ()
    REQUIRED = ()

    def __init__(self, **given):
        unknown = set(given) - set(self.NAMES)
        missing = [name for name in self.REQUIRED if given.get(name) is None]
        if unknown or missing:
            raise TypeError(f"unknown parts {sorted(unknown)}, missing parts {missing}")
        for name in self.NAMES:
            setattr(self, name, given.get(name))
        if "pick" in self.NAMES and self.pick is None:
            self.pick = default_pick
