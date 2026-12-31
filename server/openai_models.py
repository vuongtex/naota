"""OpenAI's default chat model, the stand-ins for models a vendor switches off, and the request
fields OpenAI's thinking models need.

Sources: https://developers.openai.com/api/docs/deprecations (read 2026-12-28), and for thinking
the model pages next to it plus https://developers.openai.com/api/docs/guides/reasoning (read
2026-12-31). From the shutdown day on, a request naming a retired model goes out with its
replacement. Only the request changes: the owner's saved choice is never rewritten, and any id not
listed here passes through untouched. Google's own list lives in gemini_models.
"""

import re
from datetime import date, datetime, timezone

import gemini_models

DEFAULT = 'gpt-6-luna'
OPENROUTER_DEFAULT = f'openai/{DEFAULT}'

_GPT4_SHUTDOWN = date(2027, 1, 14)
_GPT4_IDS = (
    'gpt-4o',
    'gpt-4o-2024-08-06',
    'gpt-4o-2024-11-20',
    'gpt-4o-mini',
    'gpt-4o-mini-2024-07-18',
    'gpt-4.1',
    'gpt-4.1-2025-04-14',
    'gpt-4.1-mini',
    'gpt-4.1-mini-2025-04-14',
)
# OpenRouter keeps gpt-4o and gpt-4.1 on a second host that takes tools. The ids below end with
# OpenAI's own endpoint: either no other host lists them, or the other host refuses tools.
_OPENROUTER_IDS = (
    'openai/gpt-4o-2024-11-20',
    'openai/gpt-4o-mini',
    'openai/gpt-4o-mini-2024-07-18',
    'openai/gpt-4.1-mini',
)

# provider -> {model id: (first day it is gone, model that answers instead)}
_RETIRED = {
    'openai': {
        # Naota used to offer o3-mini. OpenAI suggests gpt-5.6-sol, about five times its price;
        # the default is cheaper and works with Naota's tools.
        'o3-mini': (date(2026, 10, 23), DEFAULT),
        'o3-mini-2025-01-31': (date(2026, 10, 23), DEFAULT),
        **{model_id: (_GPT4_SHUTDOWN, DEFAULT) for model_id in _GPT4_IDS},
    },
    'openrouter': {
        **{model_id: (_GPT4_SHUTDOWN, OPENROUTER_DEFAULT) for model_id in _OPENROUTER_IDS},
        **gemini_models.OPENROUTER_RETIRED,
    },
    'gemini': gemini_models.RETIRED,
}
_DEFAULTS = {
    'openai': DEFAULT,
    'openrouter': OPENROUTER_DEFAULT,
    'gemini': gemini_models.DEFAULT,
}


def _today() -> date:
    return datetime.now(timezone.utc).date()


def live_model(provider, model):
    """The id to send now: `model`, its replacement once retired, the default when empty."""
    if not model:
        return _DEFAULTS.get(provider, model)
    gone_from, replacement = _RETIRED.get(provider, {}).get(
        str(model).strip().lower(), (None, None)
    )
    return replacement if gone_from and _today() >= gone_from else model


def _bare(provider, model) -> str:
    """OpenAI's own id of `model`: lower case, without a fine-tune's "ft:" or OpenRouter's
    "openai/" and ":nitro" parts; '' when it belongs to another vendor."""
    name = str(model or '').strip().lower()
    if provider == 'openai':
        return name.removeprefix('ft:').split(':', 1)[0]
    if provider != 'openrouter':
        return ''
    name = name.lstrip('~').split(':', 1)[0]
    return name[len('openai/') :] if name.startswith('openai/') else ''


# Everything OpenAI sells from GPT-5 on thinks, and so do the o models.
_THINKS = re.compile(r'(?:gpt-(?:[5-9]|[1-9]\d)(?!\d)|o[134](?:-|$)|gpt-[a-z]+-latest$)')
_NO_THINKING = re.compile(r'gpt-5(?:\.\d)?-chat')
# Models that can be told not to think. A name missing here gets the lowest level instead, since
# a refused "none" fails the whole turn; GPT-6 Astra and everything from GPT-6.2 on refuse it.
_TAKES_NONE = re.compile(
    r'(?:gpt-5\.[12]|gpt-5\.3-codex|gpt-5\.4(?:-mini|-nano)?|gpt-5\.5'
    r'|gpt-5\.6-(?:sol|terra|luna)(?:-pro)?|gpt-6-(?:sol|luna)(?:-pro)?|gpt-6\.1-terra'
    r'|gpt-(?:luna|terra|mini)-latest)(?:-\d{4}-\d{2}-\d{2})?'
)


def thinks(provider, model) -> bool:
    """Whether `model` is an OpenAI model that thinks before it answers."""
    name = _bare(provider, model)
    return bool(_THINKS.match(name)) and not _NO_THINKING.match(name)


def quiet_effort(provider, model) -> str:
    """The least thinking an OpenAI model accepts: 'none', 'low', or '' when nothing may be sent
    (it does not think, is another vendor's, or only thinks hard)."""
    if not thinks(provider, model):
        return ''
    name = _bare(provider, model)
    if _TAKES_NONE.fullmatch(name):
        return 'none'
    return '' if '-pro' in name else 'low'


def needs_responses(model, reasoning) -> bool:
    """Whether a request with tools must go to OpenAI's Responses API: Chat Completions takes
    tools from a thinking model only with the effort at "none"."""
    if not thinks('openai', model):
        return False
    return reasoning not in (None, '', 'off') or quiet_effort('openai', model) != 'none'


def thinking_off(provider, model, reasoning='off') -> dict:
    """Fields that state "no thinking" when the owner's level is off, {} when nothing must be
    stated. These models think at medium when the field is missing, so 'off' is written out."""
    effort = quiet_effort(provider, model) if reasoning in (None, '', 'off') else ''
    if not effort:
        return {}
    if provider == 'openrouter':
        return {'reasoning': {'effort': effort}}
    return {'reasoning_effort': effort}


# Tokens left for thinking that cannot be switched off, on top of the answer's own.
_THINKING_ROOM = 1000


def _short_effort(provider, model):
    """(least effort to ask for or '', whether thinking may still use up tokens) for a short
    request on any card."""
    name = str(model or '').strip().lower()
    if provider == 'groq':
        if 'gpt-oss' in name:
            return 'low', True
        return ('none', False) if 'qwen3' in name or 'qwen-3' in name else ('', False)
    google = ''
    if provider == 'gemini':
        google = name
    elif provider == 'openrouter':
        google = name.lstrip('~').removeprefix('google/') if 'google/' in name else ''
    if google:
        effort = gemini_models.quiet_effort(google)
        return effort, effort not in ('', 'none')
    effort = quiet_effort(provider, model)
    # OpenRouter also carries thinking models of vendors not listed here.
    return effort, effort != 'none' and (provider == 'openrouter' or thinks(provider, model))


def fit_short_request(provider, body) -> dict:
    """A short chat/completions body made to work with a model that thinks: thinking as low as
    the model goes, room for what is left of it, and for OpenAI's thinking models no
    `temperature` and, on their own API, `max_completion_tokens` in place of `max_tokens`.
    A body for a model that does not think comes back as it is."""
    model = body.get('model')
    effort, still_thinks = _short_effort(provider, model)
    fitted = dict(body)
    if still_thinks and 'max_tokens' in fitted:
        fitted['max_tokens'] += _THINKING_ROOM
    if thinks(provider, model):
        fitted.pop('temperature', None)
        if provider == 'openai' and 'max_tokens' in fitted:
            fitted['max_completion_tokens'] = fitted.pop('max_tokens')
    if provider == 'deepseek':
        fitted['thinking'] = {'type': 'disabled'}  # it thinks unless told not to
    elif effort and provider == 'openrouter':
        fitted['reasoning'] = {'effort': effort}
    elif effort:
        fitted['reasoning_effort'] = effort
    return fitted
