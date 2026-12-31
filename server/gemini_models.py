"""Google's default Gemini model, the stand-ins for Gemini models Google has switched off, and the
thinking level a short helper call may ask for.

Sources, read 2026-12-31: https://aistudio.google.com/docs/deprecations and
https://aistudio.google.com/docs/thinking. On Google's own API an old id is still forwarded to its
replacement; OpenRouter answers 404 to it. As with OpenAI only the request changes: the owner's
saved choice is never rewritten.
"""

import re
from datetime import date

DEFAULT = 'gemini-3.5-flash-lite'  # Google's replacement for 2.5 Flash, at the same price
PRO_DEFAULT = 'gemini-3.8-flash'  # Google's replacement for 2.5 Pro

_SWITCH_OFF = date(2026, 12, 1)
_2_0_SWITCH_OFF = date(2026, 6, 1)

# model id -> (first day it is gone, model that answers instead)
RETIRED = {
    'gemini-2.5-flash': (_SWITCH_OFF, DEFAULT),
    'gemini-2.5-flash-preview-09-2025': (date(2026, 2, 17), DEFAULT),
    'gemini-2.5-pro': (_SWITCH_OFF, PRO_DEFAULT),
    'gemini-2.5-pro-preview': (date(2025, 12, 2), PRO_DEFAULT),
    'gemini-2.5-pro-preview-05-06': (date(2025, 12, 2), PRO_DEFAULT),
    'gemini-2.5-pro-preview-06-05': (date(2025, 12, 2), PRO_DEFAULT),
    # Google names gemini-3.6-flash and gemini-3.1-flash-lite for the 2.0 models. Both are on
    # their way out themselves, and the default costs less than the first.
    'gemini-2.0-flash': (_2_0_SWITCH_OFF, DEFAULT),
    'gemini-2.0-flash-001': (_2_0_SWITCH_OFF, DEFAULT),
    'gemini-2.0-flash-lite': (_2_0_SWITCH_OFF, DEFAULT),
    'gemini-2.0-flash-lite-001': (_2_0_SWITCH_OFF, DEFAULT),
    'gemini-3-pro-preview': (date(2026, 3, 9), 'gemini-3.1-pro-preview'),
    'gemini-3.1-flash-lite-preview': (date(2026, 5, 25), DEFAULT),
    'gemini-4-argon': (date(2026, 12, 15), 'gemini-4-carbon'),
}
OPENROUTER_RETIRED = {
    f'google/{old}': (day, f'google/{new}') for old, (day, new) in RETIRED.items()
}
OPENROUTER_DEFAULT = f'google/{DEFAULT}'

_VERSION = re.compile(r'gemini-(\d+)(?:\.(\d+))?(?![\d.])')
# The models that go down to "minimal"; the others answer 400 to it and start at "low".
_KNOWS_MINIMAL = ('flash-lite', 'gemini-3-flash', 'gemini-3.5-flash', 'gemini-3.6-flash', 'helium')


def _version(model) -> tuple:
    """(major, minor); names without a number (gemini-helium, gemini-flash-latest) are current."""
    name = str(model or '').lower()
    found = _VERSION.search(name)
    if found:
        return int(found.group(1)), int(found.group(2) or 0)
    current = 'gemini-helium' in name or ('gemini-' in name and name.endswith('-latest'))
    return (99, 0) if current else (0, 0)


def quiet_effort(model) -> str:
    """The least thinking `model` accepts: 'none' (2.5 Flash only), 'minimal' or 'low'; '' when
    it does not think or is not known, so nothing is sent."""
    name = str(model or '').lower()
    version = _version(name)
    if version < (2, 5):
        return 'low' if 'thinking' in name else ''
    if version == (2, 5):
        return 'none' if 'flash' in name else 'low'
    return 'minimal' if any(part in name for part in _KNOWS_MINIMAL) else 'low'


def quiet_thinking_config(model) -> dict:
    """The same for Google's native API: a named level from Gemini 3 on, a budget before."""
    if _version(model) >= (3, 0):
        return {'thinkingLevel': quiet_effort(model)}
    return {'thinkingBudget': 0}
