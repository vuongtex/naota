"""OpenAI's default chat model, the stand-ins for models OpenAI switches off, and the request
fields that default needs.

Source: https://developers.openai.com/api/docs/deprecations (read 2026-12-28). From the shutdown
day on, a request naming a retired model goes out with its replacement. Only the request changes:
the owner's saved choice is never rewritten, and any id not listed here passes through untouched.
"""

from datetime import date, datetime, timezone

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
        model_id: (_GPT4_SHUTDOWN, OPENROUTER_DEFAULT) for model_id in _OPENROUTER_IDS
    },
}
_DEFAULTS = {'openai': DEFAULT, 'openrouter': OPENROUTER_DEFAULT}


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


def _is_default_family(provider, model) -> bool:
    return bool(model) and str(model).strip().lower() == _DEFAULTS.get(provider)


def thinking_off(provider, model, reasoning='off', with_tools=False) -> dict:
    """Fields that state "no thinking" for the default model, {} when nothing must be stated.

    It thinks at medium when the field is missing, so 'off' is written out. On OpenAI's Chat
    Completions it also refuses tools at any other level; OpenRouter has no such limit."""
    if not _is_default_family(provider, model):
        return {}
    if provider == 'openrouter':
        return {'reasoning': {'effort': 'none'}} if reasoning in (None, '', 'off') else {}
    if with_tools or reasoning in (None, '', 'off'):
        return {'reasoning_effort': 'none'}
    return {}


def fit_short_request(provider, body) -> dict:
    """A short chat/completions body adjusted for the default model: no `temperature`, no
    thinking, and on OpenAI `max_completion_tokens` in place of `max_tokens`. Any other model's
    body comes back as it is."""
    extra = thinking_off(provider, body.get('model'))
    if not extra:
        return body
    fitted = {name: value for name, value in body.items() if name != 'temperature'}
    if provider == 'openai' and 'max_tokens' in fitted:
        fitted['max_completion_tokens'] = fitted.pop('max_tokens')
    return {**fitted, **extra}
