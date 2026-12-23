"""The picture tools wired to this app's ChatGPT accounts, settings and brains.

`drawer` is the one ImageDrawer of the process: the route, the bundled plugin and the tests all use
it. Every function below reads its module when called, so importing this file touches nothing.
"""

import os
from pathlib import Path

import localefmt
from chatgpt_gateway import host_models
from image_draw import ImageDrawer
from image_reference import MAX_BYTES, MAX_IMAGES, data_url, read_image  # noqa: F401  (shared with image_vision)
from vault_paths import attachments_dir

CARD = 'openai-oauth'
MAIN = 'main'
PINNED_MODEL = os.getenv('NAOTA_IMAGE_HOST_MODEL', '').strip()
LOOKING_TRIES = 4  # a refused model costs about two seconds before the next one is asked
_saw_with = ['']  # the model of the last successful look


def _model_settings() -> dict:
    import config

    return config.read_settings().get('model') or {}


def accounts() -> tuple:
    """(accounts free to draw, in the owner's order; the resting one to ask when none is free)."""
    import plan_accounts

    settings = _model_settings()
    if not plan_accounts.has_extra(settings, CARD):
        only = [row['id'] for row in plan_accounts.accounts(settings, CARD) if row['enabled'] and row['id'] == MAIN]
        return only, None
    free = [row['id'] for row in plan_accounts.usable(settings, CARD)]
    spare = None if free else plan_accounts.fallback(settings, CARD)
    return free, spare['id'] if spare else None


def session(account):
    """{access_token, account_id, dead} of one account, or None. May take seconds: tokens are renewed."""
    import openai_oauth

    main = account in ('', MAIN, None)
    creds = openai_oauth.valid_creds() if main else openai_oauth.valid_creds_for(account)
    if not creds:
        return None
    return {'access_token': creds.get('access_token') or '', 'account_id': creds.get('account_id') or '',
            'dead': bool(creds.get('stale'))}


def rest(account, seconds) -> None:
    import routing_book

    routing_book.rest(CARD, account or MAIN, seconds=seconds)


def blocked() -> str:
    import plan_pause

    return plan_pause.refusal(CARD) or ''


def is_lockout(error) -> bool:
    import plan_pause

    return plan_pause.is_ban(str(error))


def report_lockout(account, error) -> None:
    import plan_pause

    plan_pause.report(CARD, account or MAIN, str(error))


def known_models() -> list:
    """The ChatGPT models the Models page last saved for this machine."""
    return list((_model_settings().get('catalog') or {}).get(CARD) or [])


def looking_models() -> list:
    """Models to ask to look at a picture, best first: the one that worked last time leads."""
    if PINNED_MODEL:
        return [PINNED_MODEL]
    offered = host_models(known_models())
    last = [_saw_with[0]] if _saw_with[0] in offered else []
    return list(dict.fromkeys(last + offered))[:LOOKING_TRIES]


def saw_with(model) -> None:
    _saw_with[0] = model


def fresh_models(account) -> list:
    import openai_oauth

    return openai_oauth.list_models(account or MAIN) or []


def connected() -> bool:
    import openai_oauth

    return bool(openai_oauth.status().get('connected'))


def default_brain_folder() -> str:
    import default_brain

    return str(default_brain.path(default_brain.brains_dir_from_env()))


drawer = ImageDrawer(accounts=accounts, session=session, rest=rest, blocked=blocked, is_lockout=is_lockout,
                     report_lockout=report_lockout, known_models=known_models, fresh_models=fresh_models,
                     connected=connected, default_brain=default_brain_folder, pick=localefmt.chu)


def picture_url(path, vault_root=None, allow=None) -> str:
    """One picture as a data URL for ChatGPT to look at. Raises SaidError naming the picture."""
    root = vault_root if vault_root and Path(vault_root).is_dir() else default_brain_folder()
    return data_url(read_image(path, root, allow))


def attachments_folder(brain_folder) -> Path:
    """The brain's attachments folder, in the owner's spelling, made when there is none."""
    return Path(attachments_dir(str(brain_folder)))
