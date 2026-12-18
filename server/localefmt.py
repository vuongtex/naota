"""Where the owner is (timezone, currency, number style), kept apart from which language they read.

The two get mixed up all the time, yet they move independently: someone can run the whole interface
in English and still live in Vietnam on UTC+7 paying in VND. Tying one to the other would force a
choice between readable text and correct clock times.

Do not rename this module to `locale.py`. Modules under `server/` are imported flat (`import config`),
so a file with that name would shadow the standard library `locale` for every importer.

This module replaced a dozen hand-written `timezone(timedelta(hours=7))` scattered around the code.
"""

from __future__ import annotations

import contextvars
from datetime import datetime, timedelta, timezone, tzinfo

import config as cfgmod
import lang_registry

# Safety net when the configured zone is empty or cannot be loaded. Vietnam has no daylight saving,
# so a fixed UTC+7 offset is exact and does not depend on the host tz database.
TZ_MAC_DINH = timezone(timedelta(hours=7))
TEN_TZ_MAC_DINH = 'Asia/Ho_Chi_Minh'

# Loaded zones by name: ZoneInfo reads from disk and `now()` runs on every chat turn.
_CACHE: dict[str, tzinfo] = {}


def _load_zone(zone_name: str):
    """ZoneInfo for the name, or None when the name or the host tz data is unusable."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(zone_name)
    except Exception:
        return None


def _tu_ten(ten: str) -> tzinfo:
    key = str(ten or '').strip() or TEN_TZ_MAC_DINH
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    # A slim Docker image without tzdata, or a typo in settings, must not break a reply: use UTC+7.
    zone = _load_zone(key)
    if zone is None:
        zone = TZ_MAC_DINH
    _CACHE[key] = zone
    return zone


def _cau_hinh() -> dict:
    try:
        section = cfgmod.read_settings().get('locale')
    except Exception:
        return {}
    return section or {}


# Interface language of the device making the current request (the `naota_lang` cookie, set per
# request by middleware in main.py). Settings hold one `ui_lang` for the whole machine, but each
# browser may read a different language. Empty outside a request (Telegram, background work).
_UI_YEU_CAU: contextvars.ContextVar = contextvars.ContextVar('naota_ui_lang', default='')


def dat_ngon_ngu_yeu_cau(ma: str):
    """Pin the interface language for this request; hand the token to `bo_ngon_ngu_yeu_cau`."""
    normalized = lang_registry.chuan_hoa(ma or '')
    return _UI_YEU_CAU.set(normalized)


def bo_ngon_ngu_yeu_cau(token) -> None:
    try:
        _UI_YEU_CAU.reset(token)
    except Exception:
        # Token created in another context (a child task): that context expires by itself.
        return


def _settings_lang(field: str) -> str:
    return lang_registry.chuan_hoa(_cau_hinh().get(field) or '')


def ngon_ngu_giao_dien() -> str:
    """Language of the words on screen (skill lists, buttons, error notices).

    Order: the calling device (cookie), then the machine-wide `ui_lang`, then the default."""
    device_lang = _UI_YEU_CAU.get()
    if device_lang:
        return device_lang
    return _settings_lang('ui_lang') or lang_registry.MAC_DINH


def chu(vi: str, en: str, **bien) -> str:
    """Pick the on-screen text for whoever is looking, e.g. `chu('Đã lưu {n} mục', 'Saved {n} items', n=3)`.

    Both versions sit at the call site on purpose: server strings are used once each, and seeing the
    pair together keeps them in step. Other languages fall back to English via
    `lang_registry.chon_ban_dich`. Placeholders are filled only when keywords are given, so literal
    braces in plain text are safe.
    """
    text = lang_registry.chon_ban_dich(ngon_ngu_giao_dien(), {'vi': vi, 'en': en})
    if not bien:
        return text
    try:
        return text.format(**bien)
    except (KeyError, IndexError, ValueError):
        return text


def ngon_ngu_tra_loi() -> str:
    """Language Naota answers in according to settings alone, ignoring what the user just typed.

    `reply_lang` defaults to "auto", which is not a language, so it falls through to `ui_lang`;
    without that step an English machine would describe tools and pick voices in Vietnamese.
    When the turn's text is at hand, `lang.resolve()` is the better choice.
    """
    for field in ('reply_lang', 'ui_lang'):
        picked = _settings_lang(field)
        if picked:
            return picked
    return lang_registry.MAC_DINH


def valid_tz(name) -> str:
    """Return the IANA name if the local tz database can load it, otherwise "".

    Used when saving: `_tu_ten` silently swaps an unknown name for UTC+7, so a misspelt zone would
    look accepted while being ignored. Rejecting it up front is clearer.
    """
    candidate = str(name or '').strip()
    if not candidate or len(candidate) > 64:
        return ''
    return candidate if _load_zone(candidate) is not None else ''


def ten_tz() -> str:
    return str(_cau_hinh().get('tz') or TEN_TZ_MAC_DINH)


def tz() -> tzinfo:
    """The configured timezone; never raises."""
    return _tu_ten(ten_tz())


def tz_of(name: str = '') -> tzinfo:
    """Timezone for an IANA `name`, or the configured one when `name` is blank. Never raises."""
    if not str(name or '').strip():
        return tz()
    return _tu_ten(name)


def now() -> datetime:
    """Current time in the owner's chosen timezone."""
    return datetime.now(tz())


def today_str() -> str:
    return now().strftime('%Y-%m-%d')


def format_ts(ts, fmt: str) -> str:
    """Render an epoch timestamp in the owner's timezone rather than the server clock.

    Servers usually run on UTC, so a naive `fromtimestamp` once printed 14:47 on a notice read at
    21:47 in Vietnam. Bad or empty input gives "" so a notice never fails because of its time.
    """
    try:
        moment = datetime.fromtimestamp(float(ts), tz())
    except (TypeError, ValueError, OverflowError, OSError):
        return ''
    return moment.strftime(fmt)


def doi_mui(moc: datetime) -> datetime:
    """Convert a datetime into the configured zone; a naive value is read as UTC (as in `usage_parsers`)."""
    aware = moc if moc.tzinfo is not None else moc.replace(tzinfo=timezone.utc)
    return aware.astimezone(tz())


# ---------------------------------------------------------------- money

# (symbol, symbol goes after the number, decimal places). Only currencies Naota actually handles;
# any other code is printed after the amount, which is plain but never wrong.
_CURRENCIES = {
    'VND': ('đ', True, 0),
    'USD': ('$', False, 2),
    'EUR': ('€', False, 2),
}


def ma_tien() -> str:
    return str(_cau_hinh().get('currency') or 'VND').upper()


def fmt_tien(so: float, ma: str = '') -> str:
    """Format an amount in its currency (the configured one when `ma` is empty).

    No conversion between currencies, deliberately: that needs a real daily rate, and an old
    hard-coded USD rate on the Limits page was removed because it showed numbers nobody paid.
    """
    code = (ma or ma_tien()).upper()
    try:
        amount = float(so)
    except (TypeError, ValueError):
        amount = 0.0
    spec = _CURRENCIES.get(code)
    if spec is None:
        return f'{amount:,.2f} {code}'
    symbol, suffix, decimals = spec
    digits = f'{amount:,.{decimals}f}'
    return f'{digits}{symbol}' if suffix else f'{symbol}{digits}'


# ---------------------------------------------------------------- dashboard


def cho_giao_dien() -> dict:
    """Locale bundle sent with /settings so the dashboard formats numbers and dates correctly.

    The dashboard must not guess locale from language; they are separate (see the module docstring).
    """
    settings = _cau_hinh()
    offset = now().utcoffset()
    return {
        'tz': ten_tz(),
        'currency': ma_tien(),
        'number_locale': lang_registry.get(
            settings.get('ui_lang') or lang_registry.MAC_DINH
        ).number_locale,
        'utc_offset_minutes': int(offset.total_seconds() // 60),
    }
