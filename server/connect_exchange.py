"""Connects credential_exchange.py to the Connect form (routes/connect.py).

credential_exchange.py imports nothing of the app. This file gives it the two things only the app
knows: the reader's language, and handlers added on top of the built-in ones.
"""

import credential_exchange
import lang_registry
import localefmt

# Handlers added or replaced by name. Empty in the app; tests put fakes here to stay offline.
# A connector template can only NAME a handler, so nothing a pack ships lands in this table.
EXTRA_HANDLERS = {}


def _sentence_picker():
    # The language is read here, once: the exchange runs its handler on a thread of its own, where
    # the language of the request (a context variable) is no longer visible.
    language = localefmt.ngon_ngu_giao_dien()
    return lambda vi, en: lang_registry.chon_ban_dich(language, {'vi': vi, 'en': en})


def exchange_fields(connector, fields) -> tuple:
    """(fields to save, error). With an error the caller saves nothing and shows it as it is.

    Blocks for up to credential_exchange.DEADLINE_SECONDS, so call it through asyncio.to_thread.
    """
    return credential_exchange.run_exchange(
        connector, fields, _sentence_picker(), handlers=EXTRA_HANDLERS
    )
