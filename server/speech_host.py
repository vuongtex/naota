"""Speech repair wired to this app: where the words, the keys and the main brain come from.

The rules live in speech_words.py, the model rewrite in speech_rewrite.py. Both are handed what they
need, so this file is the only place that knows the settings, the Models page and the connections.
"""

import asyncio

import aux_engine
import config as cfgmod
import routing_book
from speech_rewrite import Rewriter, fast_key
from speech_words import RULES_CHARS_MAX, fix_names, hint_text, hint_words

# Above this many characters the rules leave the event loop (about 50 ms of work).
ON_LOOP_CHARS = 2000
_slot = {'ask': None}


def wire(*, ask) -> None:
    """main.py's start-up hands over `async ask(prompt) -> str`: one text-only turn of the main brain."""
    _slot['ask'] = ask


def _model_settings(settings=None) -> dict:
    return (settings if settings is not None else cfgmod.read_settings()).get('model') or {}


def background_model(settings=None) -> dict:
    """{provider, model} the owner chose for background work."""
    chosen = routing_book.background(_model_settings(settings))
    return {'provider': chosen.get('provider') or '', 'model': chosen.get('model') or ''}


def main_brain() -> dict:
    """What answers as the main brain: a key that replies in a second, or a program to start."""
    chosen = aux_engine.main_spec(cfgmod.read_settings())
    provider = chosen.get('provider') or aux_engine.CLAUDE
    on_plan = provider in (aux_engine.CLAUDE, aux_engine.CODEX, aux_engine.GROK_CLI, aux_engine.ANTIGRAVITY)
    return {'kind': 'cli' if on_plan else 'api', 'name': f"{provider}/{chosen.get('model') or ''}"}


def connection_names() -> list:
    """Names of the owner's connections. They prime the ear and the model, never the rules."""
    try:
        import mcp_store

        labels = [str(row.get('label') or '').strip() for row in mcp_store.list_connections()]
    except Exception:  # noqa: BLE001 - an unreadable list only means a shorter hint
        return []
    return [label for label in labels if label]


async def _ask_main(prompt: str) -> str:
    if _slot['ask'] is None:
        raise RuntimeError('main brain not wired')
    return await _slot['ask'](prompt)


rewriter = Rewriter(cfgmod.read_settings, ask_main=_ask_main, main_brain=main_brain,
                    background=background_model, connections=connection_names)


def ear_hint(settings) -> str:
    """The spelling hint for the machine that listens."""
    return hint_text(hint_words(settings, connection_names()))


def quick_key(settings):
    """{provider, api_key, model, base_url} of the fastest API key here, or None."""
    settings = settings or {}
    return fast_key(settings, background_model(settings))


async def repaired(text, words) -> str:
    """fix_names without holding up everyone else when the text is long."""
    if isinstance(text, str) and ON_LOOP_CHARS < len(text) <= RULES_CHARS_MAX:
        return await asyncio.to_thread(fix_names, text, words)
    return fix_names(text, words)
