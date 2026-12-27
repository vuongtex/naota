"""The owner's locale (clock zone, currency, number style), kept apart from the UI language.

The two are easy to confuse but change independently. Someone can read every screen in English
while living in Vietnam on UTC+7 and paying in VND; tying locale to language would force a choice
between readable text and correct clock times. This module also replaced roughly a dozen
hard-coded UTC+7 offsets that used to be scattered over the server.

Do not rename the file. Server modules are imported by bare name (`import config`), so a file
called `locale.py` would shadow the standard `locale` module everywhere it is imported.
"""

from __future__ import annotations

import contextlib
import contextvars
import zoneinfo
from datetime import datetime, timedelta, timezone, tzinfo
from typing import NamedTuple

import config as cfgmod
import lang_registry

DEFAULT_ZONE_NAME = 'Asia/Ho_Chi_Minh'
# Taken when no zone is configured or it fails to load. Vietnam has no daylight saving, so a
# fixed +07:00 is exact and does not need the host's tz database.
FALLBACK_ZONE = timezone(timedelta(hours=7))

# Zones built so far, by name. Building one reads tz files from disk, and `now()` runs every turn.
_CACHE: dict[str, tzinfo] = {}

# UI language of the device making the current request, set from the `naota_lang` cookie by a
# middleware in main.py. Settings hold one `ui_lang` for the whole machine, yet every browser may
# want its own. Outside a request (Telegram, background jobs) the value stays empty.
_UI_YEU_CAU: contextvars.ContextVar = contextvars.ContextVar('naota_ui_lang', default='')


class _MoneyStyle(NamedTuple):
    symbol: str
    symbol_after: bool  # 150,000đ rather than đ150,000
    decimals: int


# How each currency code is written. Only the currencies Naota really handles are here; any other
# code is printed after a two-decimal amount, plain but correct.
_MONEY_STYLES = dict(
    VND=_MoneyStyle('đ', True, 0),
    USD=_MoneyStyle('$', False, 2),
    EUR=_MoneyStyle('€', False, 2),
)


def _load_zone(zone_name: str) -> tzinfo | None:
    """The IANA zone object, or None if the name or the host's tz data is not usable."""
    with contextlib.suppress(Exception):
        return zoneinfo.ZoneInfo(zone_name)
    return None


def _tu_ten(ten: str) -> tzinfo:
    """Zone for a name (blank is the default zone); this never raises."""
    # A name that will not load becomes the fixed +07:00 zone: a typo in settings, or a slim image
    # shipped without tzdata, must not be able to break a reply.
    key = str(ten or '').strip() or DEFAULT_ZONE_NAME
    zone = _CACHE.get(key)
    if zone is None:
        zone = _CACHE[key] = _load_zone(key) or FALLBACK_ZONE
    return zone


def _cau_hinh() -> dict:
    """The `locale` section of settings, or {} if settings cannot be read."""
    section = None
    with contextlib.suppress(Exception):
        section = cfgmod.read_settings().get('locale')
    return section or {}


def _setting_language(key: str) -> str:
    chosen = _cau_hinh().get(key) or ''
    return lang_registry.chuan_hoa(chosen)


def dat_ngon_ngu_yeu_cau(ma: str) -> contextvars.Token:
    """Pin the UI language for the request in progress; give the token to `bo_ngon_ngu_yeu_cau`."""
    return _UI_YEU_CAU.set(lang_registry.chuan_hoa(ma or ''))


def bo_ngon_ngu_yeu_cau(token: contextvars.Token) -> None:
    # Resetting fails for a token made in another context (a child task, say). That context is
    # thrown away anyway, so the failure is harmless.
    with contextlib.suppress(Exception):
        _UI_YEU_CAU.reset(token)


def ngon_ngu_giao_dien() -> str:
    """Language for on-screen words: requesting device, then machine setting, then default."""
    requested = _UI_YEU_CAU.get()
    return requested or _setting_language('ui_lang') or lang_registry.MAC_DINH


def chu(vi: str, en: str, **bien) -> str:
    """Screen text for the reader, e.g. `chu('Đã lưu {n} mục', 'Saved {n} items', n=3)`."""
    # The two versions are written side by side where the text is used. Each server string has one
    # call site, and keeping the pair in one place stops them from drifting apart. Languages other
    # than these two get the English text through `lang_registry.chon_ban_dich`. Placeholders are
    # only filled when keyword values come in, so text with literal braces passes through as is.
    text = lang_registry.chon_ban_dich(ngon_ngu_giao_dien(), {'vi': vi, 'en': en})
    if not bien:
        return text
    with contextlib.suppress(KeyError, IndexError, ValueError):
        text = text.format(**bien)
    return text


def ngon_ngu_tra_loi() -> str:
    """Reply language from settings alone; use `lang.resolve()` when the turn's text is known."""
    # `reply_lang` is "auto" by default, which names no language, hence `ui_lang` next. Without
    # that fallback, English machines described tools and chose voices in Vietnamese.
    for key in ('reply_lang', 'ui_lang'):
        found = _setting_language(key)
        if found:
            return found
    return lang_registry.MAC_DINH


def valid_tz(name: object) -> str:
    """The IANA name if the local tz database loads it, otherwise ""."""
    # Validated when saving, because `_tu_ten` falls back to +07:00 without a word: a misspelled
    # zone would look accepted and then do nothing.
    candidate = str(name or '').strip()
    if not candidate or len(candidate) > 64:
        return ''
    return candidate if _load_zone(candidate) is not None else ''


def ten_tz() -> str:
    return str(_cau_hinh().get('tz') or DEFAULT_ZONE_NAME)


def tz() -> tzinfo:
    """The configured zone; never raises."""
    return _tu_ten(ten_tz())


def tz_of(name: str = '') -> tzinfo:
    """Zone for the IANA `name`, or the configured one when `name` is blank; never raises."""
    if str(name or '').strip():
        return _tu_ten(name)
    return tz()


def now() -> datetime:
    """This moment on the owner's clock."""
    return datetime.now(tz=tz())


def today_str() -> str:
    return format(now(), '%Y-%m-%d')


def format_ts(ts: float | str | None, fmt: str) -> str:
    """An epoch time written on the owner's clock, not the server's; "" for bad input."""
    # Servers usually run on UTC: a bare `fromtimestamp` once printed 14:47 on a notice read at
    # 21:47 in Vietnam. A bad timestamp must never make a notice fail.
    moment = None
    with contextlib.suppress(TypeError, ValueError, OverflowError, OSError):
        moment = datetime.fromtimestamp(float(ts), tz())
    return '' if moment is None else moment.strftime(fmt)


def doi_mui(moc: datetime) -> datetime:
    """Shift a datetime into the configured zone; a naive one is read as UTC (as usage_common.parse_ts)."""
    aware = moc if moc.tzinfo is not None else moc.replace(tzinfo=timezone.utc)
    return aware.astimezone(tz())


# Money


def ma_tien() -> str:
    return str(_cau_hinh().get('currency') or 'VND').upper()


def _as_amount(so) -> float:
    # Anything that is not a number counts as zero, so a bad amount still prints.
    with contextlib.suppress(TypeError, ValueError):
        return float(so)
    return 0.0


def fmt_tien(so: float, ma: str = '') -> str:
    """An amount written in its currency; blank `ma` means the configured currency."""
    # There is deliberately no conversion between currencies, which would need a real daily rate.
    # A fixed USD rate on the Limits page was removed because its numbers matched no actual bill.
    code = (ma or ma_tien()).upper()
    amount = _as_amount(so)
    style = _MONEY_STYLES.get(code)
    if style is None:
        return f'{amount:,.2f} {code}'
    digits = f'{amount:,.{style.decimals}f}'
    if style.symbol_after:
        return digits + style.symbol
    return style.symbol + digits


# Dashboard


def cho_giao_dien() -> dict:
    """Locale facts sent with /settings, so the dashboard writes numbers and dates for the owner."""
    # Locale is never guessed from language on the dashboard either (see the module docstring).
    ui_lang = _cau_hinh().get('ui_lang') or lang_registry.MAC_DINH
    offset_minutes = int(now().utcoffset().total_seconds() // 60)
    return dict(
        tz=ten_tz(),
        currency=ma_tien(),
        number_locale=lang_registry.get(ui_lang).number_locale,
        utc_offset_minutes=offset_minutes,
    )
