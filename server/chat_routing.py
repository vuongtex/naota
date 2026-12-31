"""Which card and model a chat turn runs on, and what happens when a card cannot run.

Moved out of main.py. In here: the credential a card chats with and whether it is ready, MAIN
and the cards that stand in for it, the effort level of a turn, the model a new assistant gets,
the out-of-quota and signed-out marks of plan cards, Claude Code stepping off MAIN while it is
not signed in, where a refused turn goes next, the pins of a chat, an assistant, Naota Core and a
Telegram chat, and what the composer's model chip shows.

main.py runs ``bind(globals())`` and imports these names back under their old names. Every
main.py name used here, and every name of this module that tests replace on ``main``, is read
through ``host`` at call time, so a patched ``main.<name>`` is the one that runs.
"""
import asyncio
import contextlib
import sys
import time
from pathlib import Path

import adv_keys
import agent_model_pick
import antigravity_cli
import aux_engine
import claude_auth
import claude_cli
import config as cfgmod
import connect_health
import engine
import inbox
import localefmt
import model_routing
import muse
import naota_core
import plan_accounts
import plan_ban
import plan_limits
import signin_loss
import workflow_chat


class MainGlobals:
    """main.py's module globals as attributes. Nothing is cached: each access reads the dict."""

    def __init__(self):
        self.table = {}

    def __getattr__(self, name):
        table = self.__dict__.get('table') or {}
        if name not in table:
            raise AttributeError(f'main.py has no {name!r}')
        return table[name]


host = MainGlobals()


def bind(namespace):
    """Hand this module (and engine_streams) main.py's globals."""
    host.table = namespace


def _warn(label, exc):
    print(f'{label}: {type(exc).__name__}: {exc}', file=sys.stderr)


def _model_settings():
    return cfgmod.read_settings().get('model') or {}


@contextlib.contextmanager
def _locked_settings():
    """The saved settings, read while the settings lock is held for the whole block."""
    with cfgmod._SETTINGS_LOCK:
        yield cfgmod.read_settings()


def _at(now):
    """`now`, or this moment when the caller gave no time."""
    return time.time() if now is None else now


def _other_account_runs(card, now):
    """True when plan `card` has extra accounts and one of them can run at `now`."""
    if not plan_accounts.in_use(card):
        return False
    settings = _model_settings()
    return plan_accounts.has_extra(settings, card) and plan_accounts.usable(settings, card, now)


# ================================================================ model ids and credentials

# Ids Naota dropped that an old settings file can still carry. `chatgpt-web` steered chatgpt.com in
# a browser until Cloudflare began refusing rented-server IPs. It has to read as INVALID below, even
# when an old saved catalog still lists it: that is what makes the Codex branch heal such a user on
# the next turn (switch to a real Codex model, save it, say so in one line).
REMOVED_MODELS = frozenset({'chatgpt-web'})


def _saved_catalog(provider):
    """Model ids the settings catalog keeps for `provider`, possibly none."""
    catalog = cfgmod.read_settings().get('model', {}).get('catalog', {})
    return list(catalog.get(provider) or [])


def _codex_safe_model(model):
    """`model` when Codex on a ChatGPT account can run it, otherwise a fallback.

    Plain API ids (gpt-5-mini, gpt-4o, o3...) fail through Codex. An id is fine when the
    openai-oauth catalog has it or it ends in '-codex', and never when REMOVED_MODELS has it. The
    fallback is the first catalog entry, or '' (no -m at all) so Codex picks its own current
    default instead of a guess that goes stale."""
    wanted = (model or '').strip()
    # Removed ids leave the catalog first, or an old catalog would vouch for them.
    offered = [name for name in _saved_catalog('openai-oauth') if name not in REMOVED_MODELS]
    if wanted and wanted not in REMOVED_MODELS and (wanted in offered or wanted.endswith('-codex')):
        return wanted
    return offered[0] if offered else ''


def _is_codex_model(model):
    """True for a model that runs on Codex (gpt*, *-codex, an openai-oauth catalog id), False for
    Claude names (sonnet, opus, haiku, fable, claude-*)."""
    name = (model or '').strip().lower()
    if name.startswith('gpt') or name.endswith('-codex'):
        return True
    return bool(name) and name in {known.lower() for known in _saved_catalog('openai-oauth')}


# Cards identified by an ADDRESS (or a gateway) rather than a key:
# id -> (address setting, optional key setting, stand-in key once the address is set).
ADDRESS_CREDENTIALS = {
    'ollama-local': ('ollama_local_endpoint', 'ollama_local_key', 'local'),
    'openai-compat': ('openai_compat_base', 'openai_compat_key', 'none'),
    'anthropic-compat': ('anthropic_compat_base', 'anthropic_compat_key', 'none'),
}


def _provider_key(mcfg, d):
    """The credential provider definition `d` chats with; '' while it cannot run yet.

    Home Ollama has no key field: an address names it and bare Ollama needs no auth. Routing asks
    for "an api kind with a key", so an always-empty key once sent its turns past every API branch
    into the `claude` binary with an Ollama model name ("There's an issue with the selected
    model"); aux_engine stopped checking empty keys for this provider long ago. Address cards
    therefore answer with their own key (only behind an authenticating proxy) or a stand-in the
    server ignores, and with a real '' when no address is set, so a pin falls back to the shared
    default. Muse uses the gateway admin key (Models page, MUSE_ADMIN_KEY
    or the gateway's own config.json). A key card (groq, openai...) can hold several keys, tried
    top-down; one
    resting after a quota error is skipped."""
    card_id = d.get('id')
    by_address = ADDRESS_CREDENTIALS.get(card_id)
    if by_address is not None:
        address_field, own_key_field, stand_in = by_address
        if not (mcfg.get(address_field) or '').strip():
            return ''
        return (mcfg.get(own_key_field) or '').strip() or stand_in
    if card_id == muse.PROVIDER:
        return (muse.admin_key(mcfg) or 'none') if muse.connected(mcfg) else ''
    field = d.get('key_field')
    if not field:
        return ''
    current = model_routing.active_account(mcfg, d['id'], field)
    return current['key'] if current else (mcfg.get(field, '') or '')


def _route_ready(mcfg, prov):
    """Can card `prov` take a chat turn right now? Unknown counts as yes (the turn then shows the
    provider's own error). A plan card is blocked while marked out of quota or signed out
    (`_SIGNED_OUT`), and with several accounts one must be pickable; an API card needs a key that
    is not resting."""
    spec = host._provider_def(prov)
    if not spec:
        return False
    if spec.get('kind') != 'api':
        # Out of quota, signed out, or (Claude Code) its CLI says it is not signed in.
        if _pin_limited_until(prov) or _signed_out_until(prov) \
                or (prov == 'anthropic-cli' and _claude_not_signed_in(mcfg)):
            return False
        several = plan_accounts.in_use(prov) and plan_accounts.has_extra(mcfg, prov)
        # Every account of the plan may be switched off, resting or signed out.
        return plan_accounts.pick(mcfg, prov) is not None if several else True
    if prov == muse.PROVIDER:
        return muse.connected(mcfg)
    if prov in adv_keys.PROVIDERS and adv_keys.gateways(mcfg, prov):
        return adv_keys.active(mcfg, prov) is not None
    field = spec.get('key_field')
    if field and spec['id'] not in host._ROUTING_SINGLE_KEY:
        return bool(model_routing.usable_accounts(mcfg, prov, field))
    return bool(_provider_key(mcfg, spec))


# ================================================================ MAIN and its stand-ins


def _chat_provider(mcfg):
    """(id, kind, key, model) of the card a chat turn is running on.

    That is MAIN, the head of the usage order. When MAIN cannot run now (keys resting, plan out of
    quota) the next card that can takes the turn with its own model. Nothing is saved: the next
    turn tries MAIN again."""
    head = host._effective_main({'model': mcfg})
    prov, model = head['provider'], head['model']
    if not host._route_ready(mcfg, prov):
        prov, model = _first_ready_card(mcfg, prov, model)
    spec = host._provider_def(prov) or {}
    if prov == 'openrouter':
        model = model or mcfg.get('openrouter_model')
    return prov, spec.get('kind', 'cli'), _provider_key(mcfg, spec), model


def _signed_in_cards():
    """(list, set) of the cards still signed in, or (None, None) when that cannot be worked out."""
    try:
        cards = host._routing_connected_ids(cfgmod.read_settings())
        return cards, set(cards)
    except Exception:  # noqa: BLE001 - unknown, so no filter
        return None, None


def _first_ready_card(mcfg, skip, model):
    """The first card of the usage order other than `skip` that is signed in and ready, with its
    own model; (skip, model) when none is. A saved order can still hold a card that lost its
    login until the Models page is saved again, hence the signed-in filter (rare path only)."""
    listed, signed_in = _signed_in_cards()
    for card in host._routing_order(mcfg, listed):
        if card == skip or (signed_in is not None and card not in signed_in):
            continue
        if host._route_ready(mcfg, card):
            return card, model_routing.profile(mcfg, card)['model']
    return skip, model


# ================================================================ effort level of a turn


def _chat_reasoning(mcfg, prov):
    """Effort of card `prov` in a chat turn. Each card keeps its own level; MAIN's is mirrored in
    `model.reasoning`, and settings without that mirror use the card's own level."""
    if prov == model_routing.main_provider(mcfg):
        mirror = (mcfg or {}).get('reasoning')
        if mirror in engine.REASONING_LEVELS:
            return mirror
    return model_routing.level_or_default(model_routing.profile(mcfg, prov).get('reasoning'))


def _session_reasoning(mcfg, row, prov):
    """Effort of one dashboard chat turn that runs on `prov`, first match wins:

    1. `prov` is not the card this chat chose (that one cannot run): the answering card's level.
    2. The chat's own pick (`pinned_reasoning`, its effort chip): windows never touch each other,
       and an assistant's chat never rewrites the assistant's setting.
    3. An assistant's chat: the level pinned for chatting with it, else the assistant's own
       (default high). A Naota Core chat: Naota Core's level.
    4. The level of the card the turn runs on."""
    row = row or {}
    settings = mcfg or {}
    prov = str(prov or '')
    if prov and prov != _chat_selected(mcfg, row)['provider']:
        return _chat_reasoning(settings, prov)
    own = str(row.get('pinned_reasoning') or '').strip()
    if own in engine.REASONING_LEVELS:
        return own
    who = workflow_chat.persona_cua_phien(row) if row else None
    if who and who[0] == 'agent':
        return _agent_chat_level(mcfg, row) or _assistant_file_reasoning(row.get('brain') or 'brain', who[1])
    if naota_core.is_core_channel(row.get('channel')):
        return host._core_reasoning(mcfg or {})
    return _chat_reasoning(settings, prov) if prov else 'off'


def _assistant_file_reasoning(brain, slug):
    """Level written in an assistant's file, or the assistant default when it cannot be read."""
    try:
        meta = host._read_md(host._agents_dir(brain) / f'{slug}.md')[0]
        return host._agent_reasoning(meta)
    except Exception:  # noqa: BLE001 - an unreadable file means the default
        return host.AGENT_REASONING_DEFAULT


# ================================================================ the model of an assistant

# Cards an ASSISTANT can really run on: aux_engine builds engines only for these (_build_codex,
# _build_gemini, _build_api). Listing another card in the Studio picker would be an empty promise,
# the assistant quietly running on Claude. Self-hosted models are here too, so a model installed at
# home can take background work, not only hand-typed chat. A card aux_engine learns to build only
# needs its id added.
AGENT_PROVIDERS = (
    'anthropic-cli', 'openai-oauth', 'grok-cli', 'antigravity-cli',
    'openrouter', 'anthropic-api', 'openai', 'gemini', 'groq', 'deepseek', 'ollama',
    'ollama-local', 'openai-compat', 'anthropic-compat', 'muse',
)


def _agent_model_provider(model, provider=''):
    """Card that runs an assistant set to `model`.

    A stored provider wins: one model name can live on two vendors (`claude-*` on Claude Code and
    the Anthropic API, `gemini-2.5-pro` on two Google paths), and a wrong guess means the wrong
    vendor and the wrong bill for the user. Older files without it keep the old guess: Codex for gpt* and
    *-codex, Claude for everything else."""
    stored = (provider or '').strip()
    if stored in AGENT_PROVIDERS:
        return stored
    return 'openai-oauth' if _is_codex_model(model) else 'anthropic-cli'


def _card_model(model_cfg, prov, head):
    """Model card `prov` runs for a new assistant: MAIN's for MAIN, else the card's own setting,
    else its default name (OpenRouter: the openrouter_model setting as a last resort)."""
    if prov == head.get('provider'):
        chosen = head.get('model')
    else:
        chosen = model_routing.profile(model_cfg, prov).get('model')
    chosen = str(chosen or '').strip() or host._default_model_name(model_cfg, prov)
    if prov == 'openrouter' and not chosen:
        chosen = str(model_cfg.get('openrouter_model') or '').strip()
    return chosen or ''


def _agent_model_cards(cfg=None):
    """Cards a NEW assistant may get a model on, in usage order: signed in and in AGENT_PROVIDERS.
    Each comes with the model it runs, its known models and the light/mid picks the main brain
    chose from that account's list (`model.auto_background`). Reads only."""
    cfg = cfgmod.read_settings() if cfg is None else cfg
    model_cfg = cfg.get('model') or {}
    usable = {card['id']: card for card in host._providers_view(cfg)
              if card.get('configured') and card.get('cli_found') is not False}
    head = host._effective_main(cfg)
    picked = []
    for prov in host._routing_order(model_cfg, list(usable)):
        if prov not in usable or prov not in AGENT_PROVIDERS:
            continue
        if prov == 'antigravity-cli' and antigravity_cli.naota_off():
            continue
        picked.append(dict(
            provider=prov,
            model=_card_model(model_cfg, prov, head),
            models=list(usable[prov].get('models') or []),
            picks=dict(model_routing.background_picks(model_cfg, prov)),
        ))
    return picked


def _auto_agent_model(meta, body='', cfg=None):
    """{model, model_provider[, reasoning]} for a NEW assistant that has no model yet; {} when it
    has one, is Naota Core, or no card can run it (agent_model_pick). Never raises: creating the
    assistant matters more than its model."""
    meta = meta or {}
    if meta.get('system') or naota_core.is_core_slug(str(meta.get('slug') or '')):
        return {}
    try:
        return agent_model_pick.choose(meta, body, _agent_model_cards(cfg))
    except Exception as exc:  # noqa: BLE001
        _warn('[agent model pick]', exc)
        return {}


def _apply_auto_agent_model(path, keep=None):
    """Give the assistant file at `path` a model when it has none: `keep` (its model before a Store
    update put the pack's copy back) or the `_auto_agent_model` pick. Only those keys change.
    Returns what was written, {} when nothing was."""
    target = Path(path)

    def without_model():
        # (meta, body) while the file exists and still lacks a model, else None.
        if not target.is_file():
            return None
        meta, body = host._read_md(target)
        meta = dict(meta or {})
        return None if str(meta.get('model') or '').strip() else (meta, body)

    with host._AGENT_META_LOCK:
        found = without_model()
    if found is None:
        return {}
    # The pick reads settings and cards, so it runs unlocked; the file is read again before writing.
    kept = {name: value for name, value in (keep or {}).items()
            if name in ('model', 'model_provider', 'reasoning') and value}
    choice = kept if kept.get('model') else _auto_agent_model(*found)
    with host._AGENT_META_LOCK:
        found = without_model()
        if found is None or not choice:
            return {}
        meta, body = found
        meta.update(choice)
        host._write_md(target, meta, body)
    return choice


# ================================================================ plans out of quota

# provider -> epoch until which a chat PINNED to that plan runs on the main chat's model. Set when an
# engine reports the plan ran out (reset time given, else one hour). Only the pin falls back; the main
# model never changes.
_PIN_LIMITED = {}
# Engine hint of a refusal -> plan card. Antigravity joined on 05/11/2026; before, an out-of-quota
# `agy` turn marked nothing and a chat pinned to it failed every turn.
_LIMIT_ENGINE_PROVIDER = {'claude-code': 'anthropic-cli', 'codex': 'openai-oauth',
                          'grok-cli': 'grok-cli', 'antigravity-cli': 'antigravity-cli'}
PIN_LIMIT_DEFAULT_S = 3600
# provider -> plan account the latest chat engine of that card was pointed at (plan_accounts); the
# one put to rest when that turn reports it ran out.
_PLAN_ACCOUNT_LAST = {}


def _plan_account_apply(engine, provider, mcfg=None):
    """Point chat engine `engine` at the plan account that should run now (account 1 when alone)."""
    try:
        settings = _model_settings() if mcfg is None else mcfg
        account = plan_accounts.apply(engine, provider, settings)
    except Exception as exc:  # noqa: BLE001 - picking an account never blocks a turn
        _warn(f'[plan accounts] {provider}', exc)
        account = plan_accounts.MAIN
    _PLAN_ACCOUNT_LAST[provider] = account
    return account


def _note_pin_limit(engine_hint, reset_epoch=0.0, now=None, account=None):
    """A turn of the plan behind `engine_hint` ran out of quota: rest the account that ran out and,
    unless another account of the plan can still run, mark the plan out of quota."""
    card = _LIMIT_ENGINE_PROVIDER.get(str(engine_hint or ''))
    if not card:
        return
    now = _at(now)
    until = float(reset_epoch) if reset_epoch and reset_epoch > now else now + PIN_LIMIT_DEFAULT_S
    # `account` is the failing turn's; without it the last account any turn used stands in.
    try:
        tired = account or _PLAN_ACCOUNT_LAST.get(card, plan_accounts.MAIN)
        model_routing.mark_rest(card, tired, until=until, persist=True)
        # (Claude on an API key has no second account to switch to.)
        if _other_account_runs(card, now):
            return
    except Exception as exc:  # noqa: BLE001
        _warn(f'[plan accounts] rest {card}', exc)
    _PIN_LIMITED[card] = until


def _plan_main_signed_in(provider):
    """Account 1 of a plan card has just signed in.

    The owner may have moved to ANOTHER account after the old one ran dry, so its rest and the
    plan's out-of-quota and signed-out marks go (signing in the same empty account again costs one
    quick refusal, spec 6.4), and the next loss is worth telling again. Then Claude Code may take
    back MAIN, or a Claude Code that cannot run may step down."""
    try:
        model_routing.clear_rest(provider, plan_accounts.MAIN)
    except Exception as exc:  # noqa: BLE001 - a sign-in never fails over this
        _warn(f'[plan accounts] clear rest {provider}', exc)
    for marks in (_PIN_LIMITED, _SIGNED_OUT, _SIGNED_OUT_TOLD):
        marks.pop(provider, None)
    host._routing_main_fix(signed_in=provider == 'anthropic-cli')


def _clear_pin_limit(provider, lift_lock=True):
    """The owner chose this card on purpose (made it MAIN, pinned a chat, pressed "Use again now"):
    lift its marks so the next turn tries it. A plan still empty refuses before writing and the
    turn moves on (spec 6.4), so trying costs one quick refusal. Marks used to outlive the quota
    that ran out, and every turn skipped the card just chosen as if it were still blocked. True
    when any mark was lifted."""
    key = str(provider or '')
    lifted = _PIN_LIMITED.pop(key, None) is not None
    try:
        # The usage ring's "ran out" mark too: it stayed red for up to an hour after the owner
        # moved to a model the plan still served (Team plan at 66%).
        plan_limits.clear_het(key)
    except Exception as exc:  # noqa: BLE001
        _warn(f'[routing] clear ring mark {key}', exc)
    try:
        settings = _model_settings()
        if not (plan_accounts.in_use(key) and plan_accounts.has_extra(settings, key)):
            # A single account: its rest is the card's rest.
            model_routing.clear_rest(key, plan_accounts.MAIN)
    except Exception as exc:  # noqa: BLE001 - lifting a mark never fails the owner's click
        _warn(f'[routing] clear limit {key}', exc)
    if lift_lock and plan_ban.clear(key):  # seen the lock notice and chose the card anyway
        lifted = True
    return (_SIGNED_OUT.pop(key, None) is not None) or lifted


def _pin_limited_until(provider, now=None):
    """Epoch until which `provider` is out of quota for pinned chats; 0 when it can be used.

    The mark is set once no account of the plan could run. An account signed in or switched on
    since (added right after account 1 ran dry) lifts it at once rather than at account 1's reset;
    before, chats stayed blocked from the plan and ran on a backup card that was not signed in."""
    card = str(provider or '')
    now = _at(now)
    until = float(_PIN_LIMITED.get(card, 0) or 0)
    if until <= now:
        return 0.0
    try:
        if _other_account_runs(card, now):
            _PIN_LIMITED.pop(card, None)
            return 0.0
    except Exception as exc:  # noqa: BLE001 - an unreadable account list keeps the mark
        _warn(f'[plan accounts] pin {card}', exc)
    return until


# ================================================================ plans that lost their sign-in

# provider -> epoch until which turns skip a plan card that lost its SIGN-IN, like one out of quota
# (owner's report 12/11/2026: a customer's bot on an assistant set to ChatGPT refused every turn
# although another model was signed in). Separate from `_PIN_LIMITED` so the page never says "out
# of quota until 12:40" for a card that needs a sign-in. Memory only: after a restart one quick
# refusal finds out again. Cleared by signing in, by choosing the card (`_clear_pin_limit`), or
# after `signin_loss.RETRY_S` when a turn tries it again.
_SIGNED_OUT = {}
# provider -> when the owner was last told; a card that stays signed out rings once a day.
_SIGNED_OUT_TOLD = {}
SIGNED_OUT_NOTICE_EVERY_S = 24 * 3600


def _signed_out_until(provider, now=None):
    """Epoch until which `provider` counts as signed out; 0 when it does not.

    A card whose account the provider locked counts too (plan_ban), until the owner switches that
    account off or picks the card again; and since 2026-12-03 Claude Code while its CLI reports
    account 1 not signed in, so every kind of turn skips it up front."""
    card = str(provider or '')
    now = _at(now)
    if plan_ban.paused(card):
        return now + signin_loss.RETRY_S
    until = float(_SIGNED_OUT.get(card, 0) or 0)
    if until > now:
        return until
    _SIGNED_OUT.pop(card, None)  # a stale mark goes
    if card == 'anthropic-cli' and _claude_not_signed_in():
        return now + signin_loss.RETRY_S
    return 0.0


def _claude_not_signed_in(mcfg=None):
    """True when Claude Code's latest own word (`claude auth status`) is that account 1 is not
    signed in.

    Case behind it: only OpenRouter connected and a `claude` installed but never signed in. The
    server kept Claude Code MAIN (no key to inspect) while the Models page, which asks the CLI,
    showed OpenRouter; every turn ran `claude`, got "Not logged in", then fell over to OpenRouter
    with a lost-sign-in line. Claude Code on an API key or a long-lived token is exempt, and a card
    with extra accounts is left to plan_accounts. A Claude Code that stepped aside keeps counting
    as not signed in after the CLI's word goes stale, until the CLI says otherwise (apiKeyHelper
    and own-config keys mean only the CLI knows); otherwise pinned assistants, team turns and
    workflow steps would drift back onto `claude` every half hour."""
    word = claude_cli.last_signed_in()
    if word is True:
        return False
    try:
        settings = cfgmod.read_settings()
        saved = settings.get('model') or {}
        model_cfg = saved if mcfg is None else mcfg
        aside = 'anthropic-cli' in (model_cfg.get('main_stood_aside'), saved.get('main_stood_aside'))
        return (not _claude_own_credential(settings)
                and (word is not None or aside)
                and not (plan_accounts.in_use('anthropic-cli')
                         and plan_accounts.has_extra(model_cfg, 'anthropic-cli')))
    except Exception:  # noqa: BLE001 - when unsure the card is tried as before
        return False


def _claude_own_credential(settings):
    """True when Claude Code runs on a credential Naota keeps (API key, long-lived token)."""
    mode = claude_auth.che_do(settings)
    if mode == claude_auth.API_KEY:
        return bool(claude_auth.api_key(settings))
    return mode == claude_auth.TOKEN and bool(claude_auth.oauth_token(settings))


# ================================================================ Claude Code off and back on MAIN


def _routing_main_stand_aside(cfg):
    """Move Claude Code off MAIN while its CLI reports no sign-in and another card can run. True
    when `cfg` changed.

    Claude Code is MAIN by default, so a newcomer who connects only OpenRouter has it on top
    without choosing it, while the Models page lists only signed-in cards. Here the first runnable
    card goes on top and `model.main_stood_aside` (plus the full old order, so nothing shifts when
    it returns) records who stepped down. No runnable card: nothing moves and the turn shows
    Claude Code's own error. Other plan cards are MAIN by the owner's choice only and keep the
    reroute of a refused turn (`_chat_next_route`)."""
    model_cfg = cfg.setdefault('model', {})
    top = model_routing.main_provider(model_cfg)
    if top != 'anthropic-cli' or not _claude_not_signed_in(model_cfg):
        return False
    signed_in = host._routing_connected_ids(cfg)
    stand_in = next((card for card in host._routing_order(model_cfg, signed_in)
                     if card != top and card in signed_in and host._route_ready(model_cfg, card)), None)
    if stand_in is None:
        return False
    old_order = model_routing.stored_order(model_cfg)
    model_routing.promote(model_cfg, stand_in)
    host._sync_legacy_engine(model_cfg)
    model_cfg['main_stood_aside'] = top
    model_cfg['main_stood_aside_order'] = old_order
    print(f'[routing] {top} is not signed in: {stand_in} is MAIN until it is', file=sys.stderr)
    return True


def _restored_order(model_cfg, order, stepped):
    """The order kept at stepping aside, when nothing was reordered since (cards may only have left
    or been appended) and `stepped` led it; else None."""
    kept = [card for card in (model_cfg.get('main_stood_aside_order') or []) if card in order]
    if not kept or kept[0] != stepped:
        return None
    lead = order[0]
    if [card for card in order if card in kept] != [lead, *(c for c in kept if c != lead)]:
        return None
    return kept + [card for card in order if card not in kept]


def _routing_main_return(cfg, signed_in=False):
    """Put Claude Code back on MAIN once signed in after `_routing_main_stand_aside` moved it.
    `signed_in` (account 1 just signed in on the Models page) is proof enough; otherwise the CLI
    must confirm. A card the owner took out of the order meanwhile is just forgotten. True when
    `cfg` changed."""
    model_cfg = cfg.setdefault('model', {})
    stepped = str(model_cfg.get('main_stood_aside') or '')
    if not stepped:
        return False
    if stepped not in model_routing.stored_order(model_cfg):
        _routing_forget_stood_aside(model_cfg)
        return True
    try:
        back = signed_in or claude_cli.last_signed_in() is True or _claude_own_credential(cfg)
    except Exception:  # noqa: BLE001 - unsure: Claude Code stays aside
        back = False
    if not back:
        return False
    whole = _restored_order(model_cfg, model_routing.stored_order(model_cfg), stepped)
    if whole is not None:
        model_routing.set_order(model_cfg, whole)
        host._sync_legacy_engine(model_cfg)
    elif model_routing.main_provider(model_cfg) != stepped:
        model_routing.promote(model_cfg, stepped)
        host._sync_legacy_engine(model_cfg)
    _routing_forget_stood_aside(model_cfg)
    print(f'[routing] {stepped} is signed in: it is MAIN again', file=sys.stderr)
    return True


def _routing_forget_stood_aside(m):
    m.pop('main_stood_aside', None)
    m.pop('main_stood_aside_order', None)


def _routing_owner_chose_main(m, provider):
    """The owner put `provider` on top by hand (MAIN picker, new head of the order; saving MAIN's
    model or effort does not count), so a card that stepped aside stops reclaiming the top."""
    stepped = m.get('main_stood_aside')
    if stepped and stepped != provider:
        _routing_forget_stood_aside(m)


def _claude_word_worth_asking():
    """Is running `claude auth status` worth it now, for `_routing_main_fix(ask_claude=True)`?"""
    settings = cfgmod.read_settings()
    model_cfg = settings.get('model') or {}
    aside = model_cfg.get('main_stood_aside') == 'anthropic-cli'
    if not aside and model_routing.main_provider(model_cfg) != 'anthropic-cli':
        return False
    if _claude_own_credential(settings) or not host.find_claude_cli() \
            or claude_cli.last_signed_in(max_age=claude_cli.SIGNIN_WORD_MAX_AGE / 3) is not None:
        return False
    has_file = connect_health.probe_claude_credentials()[0]
    # Ask when the login file hints the answer flipped: an aside Claude now has one, a MAIN lost it.
    return has_file if aside else not has_file


def _routing_main_fix(ask_claude=False, signed_in=False):
    """`_routing_main_return`, then `_routing_main_stand_aside`, on the saved settings; saved when
    either changed something. Never raises.

    `ask_claude` (worker thread only, it can take seconds): ask the CLI first when its word is
    missing or stale and the login file suggests the answer changed. The file never decides alone
    (an API key in Claude Code's own config, an apiKeyHelper); it only spares a signed-in machine a
    CLI call each round. The health round runs this every 10 minutes. `signed_in`: account 1 just
    signed in, and the CLI's word may predate it, so nothing is demoted on it."""
    try:
        if ask_claude and _claude_word_worth_asking():
            claude_cli.auth_status(bo_qua_cache=True)
        with _locked_settings() as settings:
            changed = _routing_main_return(settings, signed_in=signed_in)
            if not signed_in and _routing_main_stand_aside(settings):
                changed = True
            if changed:
                cfgmod.write_settings(settings)
            return changed
    except Exception as exc:  # noqa: BLE001 - turns still skip the card one by one
        _warn('[routing] main stand-aside', exc)
        return False


# ================================================================ telling a lost sign-in


class _ModelText(str):
    """A refusal the MODEL wrote as its answer, passed on as an error string (`_tg_signin_answer`).
    A customer may have put the words there, so it never counts as a locked account (plan_ban)."""


def _lock_text(text):
    """True when an engine's own error says the provider locked the plan account (plan_ban)."""
    return not isinstance(text, _ModelText) and plan_ban.is_ban_error(text)


def _signin_lost_text(provider, text, answer=False):
    """True when an engine error (with `answer`: its whole answer) says plan card `provider` lost
    its sign-in. Only the plan cards can; a quota message never counts."""
    card = str(provider or '')
    if card not in host._ROUTING_PLAN_PROVIDERS or not str(text or '').strip():
        return False
    if not answer and _lock_text(text):
        return True  # a locked account: `_note_signin_lost` pauses the card (plan_ban)
    try:
        quota = host._subscription_limit_event(str(text), host._NHA_SANG_ENGINE.get(card, ''))[0]
    except Exception:  # noqa: BLE001 - the detector below decides
        quota = False
    return False if quota else signin_loss.is_signin_error(text, answer=answer)


def _signin_lost_message(provider, raw=''):
    """The owner's line when a plan card lost its sign-in and no other route ran the turn."""
    name = _route_name(provider)
    detail = ' '.join(str(raw or '').split())[:200]
    if plan_ban.paused(provider):
        return localefmt.chu(
            f'⚠ {name}: tài khoản đang dùng bị nhà cung cấp khoá nên lượt này chưa chạy. '
            f'Naota đã tạm ngắt {name}, không tự chuyển sang tài khoản khác; xem thông báo ở '
            f'chuông để biết cách làm tiếp. (Chi tiết: {detail})',
            f'⚠ {name}: the account in use was locked by its provider, so this turn did not run. '
            f'Naota paused {name} and will not move to another account of it; the bell notice '
            f'says what to do next. (Details: {detail})')
    vi_detail = f' (Chi tiết: {detail})' if detail else ''
    en_detail = f' (Details: {detail})' if detail else ''
    return localefmt.chu(
        f'⚠ {name} mất đăng nhập nên lượt này chưa chạy. Vào trang Models đăng nhập lại '
        f'{name}, hoặc chọn model khác.{vi_detail}',
        f'⚠ {name} lost its sign-in, so this turn did not run. Sign in to {name} again on the '
        f'Models page, or pick another model.{en_detail}')


def _claude_login_to_token(account=None, now=None):
    """Claude Code account 1 ran on the machine login with the long-lived token as backup
    (claude_auth.login_first) and the login expired: the token takes over and the card is NOT
    marked signed out. True when that happened. Turns go on, but claude.ai connectors (Gmail,
    Calendar, Drive...) need a new sign-in, which Naota tells the owner once a day."""
    try:
        ran_on = account or _PLAN_ACCOUNT_LAST.get('anthropic-cli', plan_accounts.MAIN)
        if ran_on != plan_accounts.MAIN or not claude_auth.note_login_failed(now):
            return False
    except Exception as exc:  # noqa: BLE001 - mark the card as before
        _warn('[claude auth] login to token', exc)
        return False
    # The warm pool keys a `claude` process on its start credentials (claude_warm `auth_env`), so
    # token turns never reuse one started on the login; nothing to flush.
    claude_cli.auth_quen_cache()
    print('[claude auth] the login is gone: Claude Code runs on the long-lived token, '
          'claude.ai connectors are off', file=sys.stderr)
    stamp = time.strftime('%Y-%m-%d', time.localtime(time.time() if now is None else now))
    try:
        inbox.add(localefmt.chu(
            'Phiên đăng nhập claude.ai của Claude Code trên máy này đã hết, Naota chuyển sang '
            'token dài hạn nên bot và việc nền vẫn chạy. Riêng các kết nối thêm trên claude.ai '
            '(Gmail, Lịch, Drive...) tạm tắt. Muốn dùng lại, vào trang Models, thẻ Claude Code, '
            'bấm Bật kết nối claude.ai.',
            "Claude Code's claude.ai sign-in on this machine has ended. Naota switched to the "
            'long-lived token, so bots and background work keep running. Only the connectors '
            'added on claude.ai (Gmail, Calendar, Drive...) are off for now. To use them again, '
            'open the Models page, Claude Code card, and click Turn on claude.ai connectors.'),
            dedup=f'claude-login-to-token:{stamp}', kind='system', source='engine',
            fault='claude-login-to-token')
    except Exception as exc:  # noqa: BLE001 - a lost notice never fails the turn
        _warn('[claude auth] login to token notice', exc)
    return True


def _note_signin_lost(provider, account=None, now=None, text=''):
    """A turn of plan card `provider` was refused for a lost sign-in: turns skip the card for
    `signin_loss.RETRY_S`, and the owner gets one inbox notice a day. Never raises.

    With several accounts only the refused one rests, and the card is marked only when no other
    can run (as `_note_pin_limit` does for quota). A refusal saying the provider LOCKED the account
    pauses the whole card instead, without trying its other accounts (plan_ban)."""
    card = str(provider or '')
    if card not in host._ROUTING_PLAN_PROVIDERS:
        return
    now = _at(now)
    refused = account or _PLAN_ACCOUNT_LAST.get(card, plan_accounts.MAIN)
    if text and _lock_text(text):
        plan_ban.trip(card, refused, text, now=now)
        return
    if card == 'anthropic-cli' and _claude_login_to_token(account, now):
        return
    until = now + signin_loss.RETRY_S
    try:
        if plan_accounts.in_use(card):
            settings = _model_settings()
            if plan_accounts.has_extra(settings, card):
                model_routing.mark_rest(card, refused, until=until)
                if plan_accounts.usable(settings, card, now):
                    return
    except Exception as exc:  # noqa: BLE001
        _warn(f'[routing] signed out {card}', exc)
    first_time = not _signed_out_until(card, now)
    _SIGNED_OUT[card] = until
    if first_time:
        print(f'[routing] {card} lost its sign-in: turns use the next card for '
              f'{int(signin_loss.RETRY_S)} s', file=sys.stderr)
    if now - float(_SIGNED_OUT_TOLD.get(card, 0) or 0) < SIGNED_OUT_NOTICE_EVERY_S:
        return
    _SIGNED_OUT_TOLD[card] = now
    try:
        name = _route_name(card)
        stamp = time.strftime('%Y-%m-%d', time.localtime(now))
        inbox.add(localefmt.chu(
            f'{name} mất đăng nhập. Naota đang chạy bằng model khác đã kết nối (nếu có). '
            f'Vào trang Models đăng nhập lại {name} để dùng lại model này.',
            f'{name} lost its sign-in. Naota is running on another connected model (if there is '
            f'one). Sign in to {name} again on the Models page to use this model again.'),
            dedup=f'signed-out:{card}:{stamp}', kind='system', fault=f'signed-out:{card}')
    except Exception as exc:  # noqa: BLE001 - a lost notice never fails the turn
        _warn(f'[routing] signed-out notice {card}', exc)


def _note_api_limit(mcfg, prov, key, raw='', seconds=0.0):
    """An API key ran out of quota in a chat turn: rest it, so this turn and later ones take the
    card's next key, or the next card when it has none."""
    try:
        rest_for = seconds or aux_engine.cooldown_for(raw) or aux_engine.COOLDOWN_QUOTA_S
        if prov in adv_keys.PROVIDERS:
            with _locked_settings() as settings:
                if adv_keys.rest_and_rotate(settings['model'], prov, key, rest_for):
                    cfgmod.write_settings(settings)
                    host._PROV_MODELS_CACHE.pop(prov, None)
            return
        field = (host._provider_def(prov) or {}).get('key_field') or ''
        found = model_routing.account_for_key(mcfg or {}, prov, key, field)
        if found:
            model_routing.mark_rest(prov, found['id'], seconds=rest_for)
    except Exception as exc:  # noqa: BLE001
        _warn(f'[routing] rest {prov}', exc)


# ================================================================ where a refused turn goes next

# Spec 6.4: a turn out of quota before its first word or tool call is rerun at once on the next
# route (another account of the card, then the next card of the order), at most this many hops.
REROUTE_MAX_HOPS = 3
# Step-list (status) lines Naota writes itself; they are not tool calls of the model.
_REROUTE_QUIET_TOOLS = ('naota_nen_mach', 'naota_autoshrink', 'naota_undo')
_ROUTE_SHORT = {'anthropic-cli': 'Claude Code', 'openai-oauth': 'ChatGPT',
                'grok-cli': 'Grok Build', 'antigravity-cli': 'Antigravity'}


class _RerouteText(str):
    """What `_do_turn` returns when Naota must run the turn again elsewhere: the next route, no
    answer."""
    reroute = None


def _route_name(prov):
    """Short name of a card for status lines."""
    label = _ROUTE_SHORT.get(prov) or host._api_label(prov)
    if label != prov:
        return label
    return (host._provider_def(prov) or {}).get('label') or prov


def _index_where(entries, wanted):
    return next((i for i, entry in enumerate(entries) if wanted(entry)), None)


def _route_account_no(mcfg, prov, key=''):
    """(1-based number, label) of the account a route uses: the plan account picked now, or the
    given API key. (0, '') when it cannot be found (the status line is just shorter)."""
    try:
        if prov in adv_keys.PROVIDERS:
            return adv_keys.account_no(mcfg, prov, key)
        if plan_accounts.supported(prov):
            entries = plan_accounts.accounts(mcfg, prov)
            ref = key if key != '' else (plan_accounts.pick(mcfg, prov) or {}).get('id')
            at = _index_where(entries, lambda entry: entry['id'] == ref)
            return (0, '') if at is None else (at + 1, entries[at]['label'])
        field = (host._provider_def(prov) or {}).get('key_field') or ''
        entries = model_routing.accounts(mcfg, prov, field)
        at = _index_where(entries, lambda entry: bool(key) and entry.get('key') == key)
        return (0, '') if at is None else (at + 1, entries[at].get('label') or '')
    except Exception:  # noqa: BLE001 - no number, a shorter status line
        return 0, ''


def _route_model(mcfg, prov):
    """Model a rerun uses on `prov` once another route ran out: MAIN's for MAIN, else the card's
    own (OpenRouter's fallback)."""
    model = model_routing.profile(mcfg, prov).get('model') or ''
    if prov == model_routing.main_provider(mcfg):
        model = host._effective_main({'model': mcfg}).get('model') or model
    if prov == 'openrouter':
        model = model or mcfg.get('openrouter_model')
    return model


def _same_card_route(mcfg, failed, spec, failed_key, failed_account, reason):
    """Another account or key of the card that just ran out, as ((prov, kind, key, ref), mcfg), else
    (None, mcfg). The settings returned are fresher than `mcfg` when a gateway rotated on disk."""
    if reason in ('overload', 'outdated'):
        return None, mcfg  # every account of a card hits the same busy servers, or the same CLI
    if plan_accounts.in_use(failed) and plan_accounts.has_extra(mcfg, failed) \
            and host._route_ready(mcfg, failed):
        other = plan_accounts.pick(mcfg, failed)
        used = failed_account or _PLAN_ACCOUNT_LAST.get(failed, plan_accounts.MAIN)
        if other and other['id'] != used:
            return (failed, spec.get('kind', 'cli'), '', other['id']), mcfg
        return None, mcfg
    if failed in adv_keys.PROVIDERS:
        fresh = _model_settings()  # _note_api_limit has just rotated the gateway on disk
        nxt = _provider_key(fresh, spec) if host._route_ready(fresh, failed) else ''
        if nxt and nxt != failed_key:
            return (failed, 'api', nxt, nxt), fresh
        return None, mcfg
    if spec.get('kind') == 'api' and failed not in host._ROUTING_SINGLE_KEY \
            and host._route_ready(mcfg, failed):
        nxt = _provider_key(mcfg, spec)
        if nxt and nxt != failed_key:
            return (failed, 'api', nxt, nxt), mcfg
    return None, mcfg


def _sibling_status(mcfg, route, failed_key, failed_account, reason):
    """The status line of a rerun on another account or key of the same card, after one ran out
    or lost its sign-in."""
    prov, kind, _key, ref = route
    if kind == 'api':
        old_ref = failed_key
    else:
        old_ref = failed_account or _PLAN_ACCOUNT_LAST.get(prov, plan_accounts.MAIN)
    old_no, old_label = _route_account_no(mcfg, prov, old_ref)
    new_no, new_label = _route_account_no(mcfg, prov, ref)
    vi_why, en_why = ('mất đăng nhập', 'lost its sign-in') if reason == 'signin' \
        else ('hết lượt', 'is out of quota')
    card = _route_name(prov)
    if kind == 'api':
        now_on, was_on = new_label or f'key {new_no}', old_label or f'key {old_no}'
        return localefmt.chu(f'Đang dùng {card} ({now_on}) vì {was_on} {vi_why}.',
                             f'Using {card} ({now_on}) because {was_on} {en_why}.')
    return localefmt.chu(
        f"Đang dùng {card} ({new_label or f'tài khoản {new_no}'}) vì "
        f"{old_label or f'tài khoản {old_no}'} {vi_why}.",
        f"Using {card} ({new_label or f'account {new_no}'}) because "
        f"{old_label or f'account {old_no}'} {en_why}.")


def _next_card_status(to_name, from_name, reason):
    """The status line of a rerun on the next card of the order."""
    if reason == 'signin':
        return localefmt.chu(f'Đang dùng {to_name} vì {from_name} mất đăng nhập.',
                             f'Using {to_name} because {from_name} lost its sign-in.')
    if reason == 'overload':
        return localefmt.chu(f'Đang dùng {to_name} vì {from_name} đang quá tải.',
                             f'Using {to_name} because {from_name} is overloaded.')
    if reason == 'outdated':
        return localefmt.chu(f'Đang dùng {to_name} vì {from_name} trên máy đã cũ.',
                             f'Using {to_name} because {from_name} on this machine is too old.')
    return localefmt.chu(f'Đang dùng {to_name} vì {from_name} hết lượt.',
                         f'Using {to_name} because {from_name} is out of quota.')


def _chat_next_route(mcfg, failed, failed_key='', tried=(), failed_account=None, reason='quota'):
    """Where a chat turn that ran out of quota goes next; {} when nowhere is left.

    `reason='signin'` (2026-11-12): the card lost its sign-in (`_note_signin_lost` marked it); the
    route is chosen the same way, only the status line differs. `reason='overload'`: the provider
    stayed busy through the engine's retries, so only another CARD is tried; `reason='outdated'`
    (a CLI too old to answer customers safely) likewise. The failing account
    already rests, so `_route_ready` and the pickers pass it over: the same card first while it
    has a runnable account, then the usage order without the cards tried this turn. Returns
    {'route': (prov, kind, key, model), 'status': str, 'tried': [...]}. Naota changes nothing saved."""
    seen = tried or ()
    tried = list(seen)
    if failed and failed not in seen:
        tried.append(failed)
    spec = host._provider_def(failed) or {}
    # Claude Code's login just expired and the long-lived token took over (`_claude_login_to_token`):
    # rerun this very turn on the same card, once; a refusal on the token marks the card as usual.
    try:
        if reason == 'signin' and failed == 'anthropic-cli' and not _signed_out_until(failed) \
                and claude_auth.token_took_over():
            line = localefmt.chu('Đang dùng Claude Code bằng token dài hạn vì phiên đăng nhập '
                                 'claude.ai đã hết.',
                                 'Using Claude Code on the long-lived token because the claude.ai '
                                 'sign-in has ended.')
            return {'route': (failed, spec.get('kind', 'cli'), '', _route_model(mcfg, failed)),
                    'tried': tried, 'status': line}
    except Exception as exc:  # noqa: BLE001
        _warn('[routing] claude token takeover', exc)
    try:
        sibling, mcfg = _same_card_route(mcfg, failed, spec, failed_key, failed_account, reason)
    except Exception as exc:  # noqa: BLE001
        _warn(f'[routing] next account {failed}', exc)
        sibling = None
    if sibling:
        prov, kind, key, _ref = sibling
        line = _sibling_status(mcfg, sibling, failed_key, failed_account, reason)
        return {'route': (prov, kind, key, _route_model(mcfg, prov)), 'status': line, 'tried': tried}
    listed, signed_in = _signed_in_cards()
    for card in host._routing_order(mcfg, listed):
        if card in tried or (signed_in is not None and card not in signed_in):
            continue
        if not host._route_ready(mcfg, card):
            continue
        card_spec = host._provider_def(card) or {}
        line = _next_card_status(_route_name(card), _route_name(failed), reason)
        route = (card, card_spec.get('kind', 'cli'), _provider_key(mcfg, card_spec),
                 _route_model(mcfg, card))
        return {'route': route, 'status': line, 'tried': tried}
    return {}


# ================================================================ an assistant's chat pins


def _agent_chat_key(brain, slug):
    """Key of one assistant's chat pins in `model.agent_chats`: normalised brain plus slug."""
    return model_routing.agent_chat_key(host._brain_key(brain or 'brain'), slug)


def _agent_chat_pin(mcfg, brain, slug):
    """{'provider','model'} the owner pinned for chatting with this assistant, or {}."""
    return model_routing.agent_chat_pin(mcfg or {}, _agent_chat_key(brain, slug))


def _write_agent_chat(brain, slug, change, clearing):
    """Apply `change(model_section, key)` to one assistant's chat pins and save. Only
    `model.agent_chats` moves (not the assistant file, the Models page or background work).
    Blocking: call from a worker."""
    pin_key = _agent_chat_key(brain, slug)
    with _locked_settings() as settings:
        model_cfg = settings.setdefault('model', {})
        if clearing and pin_key not in (model_cfg.get('agent_chats') or {}):
            return  # nothing to clear, no write
        change(model_cfg, pin_key)
        cfgmod.write_settings(settings)


def _set_agent_chat_pin(brain, slug, provider, model):
    """Set (empty provider: clear) one assistant's chat model pin; its effort pin stays."""
    _write_agent_chat(
        brain, slug,
        lambda model_cfg, pin_key: model_routing.set_agent_chat_pin(model_cfg, pin_key, provider, model),
        clearing=not provider)


def _set_agent_chat_reasoning(brain, slug, level):
    """Set (empty: clear) one assistant's chat effort pin; its model pin stays."""
    _write_agent_chat(
        brain, slug,
        lambda model_cfg, pin_key: model_routing.set_agent_chat_reasoning(model_cfg, pin_key, level),
        clearing=not level)


def _clear_agent_chat_pins(brain, slug):
    """Drop both chat pins of an assistant so it follows its settings again (also on delete, so a
    recreated assistant starts clean)."""

    def wipe(model_cfg, pin_key):
        model_routing.set_agent_chat_pin(model_cfg, pin_key, '', '')
        model_routing.set_agent_chat_reasoning(model_cfg, pin_key, '')

    _write_agent_chat(brain, slug, wipe, clearing=True)


def _partner_slug(row):
    """Slug of the assistant whose chat `row` is; None for every other chat."""
    who = workflow_chat.persona_cua_phien(row or {})
    return who[1] if who and who[0] == 'agent' else None


def _agent_chat_level(mcfg, row):
    """Effort pinned for chatting with this chat's assistant; '' when none or not a partner chat."""
    slug = _partner_slug(row)
    if slug is None:
        return ''
    pin_key = _agent_chat_key((row or {}).get('brain') or 'brain', slug)
    return model_routing.agent_chat_reasoning(mcfg or {}, pin_key)


def _heal_agent_chat_pin(row, mcfg, brain, model):
    """Codex self-heal in a partner chat: when the chat runs on the assistant's chat pin and that
    ChatGPT model left the catalog, fix the pin too, or every turn reads the stale model again.
    Blocking (worker thread)."""
    slug = _partner_slug(row)
    if slug is None or _agent_chat_row(row, mcfg).get('pin_source') != 'agent_chat':
        return
    _set_agent_chat_pin((row or {}).get('brain') or brain, slug, 'openai-oauth', model)


def _agent_chat_row(row, mcfg=None):
    """`row` with the model an assistant's chat runs on, first match wins:

    1. a model the owner chose in THIS window (`pinned_by_owner`), so windows never drag each other;
    2. the assistant's chat pin (`model.agent_chats`): the last model picked in any chat with it,
       so a new chat opens on it (background work never reads this pin);
    3. the assistant's CURRENT model from its settings, or MAIN when it is on "Default".
    A pin only copied at creation, or stamped, is replaced. Assistant chats gain `pin_source`
    ('window', 'agent_chat', 'agent', or '' for MAIN) for the model chip; other chats pass as is."""
    row = row or {}
    slug = _partner_slug(row)
    if slug is None:
        return row
    if row.get('pinned_by_owner'):
        return dict(row, pin_source='window')
    brain = row.get('brain') or 'brain'
    model_cfg = _model_settings() if mcfg is None else mcfg
    chosen, origin = _agent_chat_pin(model_cfg, brain, slug), 'agent_chat'
    if not chosen:
        chosen = host._model_cua_agent(brain, slug)
        origin = 'agent' if chosen else ''
    chosen = chosen or {}
    return dict(row, pinned_provider=chosen.get('provider') or '',
                pinned_model=chosen.get('model') or '', pin_source=origin)


# ================================================================ the card of one chat


def _chat_provider_for_session(mcfg, row):
    """(id, kind, key, model) for ONE chat: its own model pin, else `_chat_provider`.

    Every tab reads the same settings.json, so a model change in one chat used to move them all;
    each chat now keeps the last model the user chose in it. A broken pin (card no longer set up, key
    removed) falls back to the shared default instead of killing the turn. Naota Core chats all
    run on Naota Core's own pin (`_core_pin`) or MAIN; a single Core chat's pin is ignored."""
    if naota_core.is_core_channel((row or {}).get('channel')):
        core = _core_pin(mcfg)
        row = {'pinned_provider': core.get('provider') or '', 'pinned_model': core.get('model') or ''}
    else:
        row = _agent_chat_row(row, mcfg) or {}
    pinned = (row.get('pinned_provider') or '').strip()
    spec = host._provider_def(pinned) if pinned else None
    if not spec or (pinned == 'antigravity-cli' and antigravity_cli.naota_off()):
        # No pin, or a card the owner disconnected on 05/11/2026: the pin must not keep using it.
        return host._chat_provider(mcfg)
    resting = (_pin_limited_until(pinned) or _signed_out_until(pinned)
               or (pinned == 'anthropic-cli' and _claude_not_signed_in(mcfg)))
    if resting:
        # Plan out of quota (since 2026-11-12 also signed out, or a Claude CLI with no sign-in):
        # the main chat model answers until it is back.
        stand_in = host._chat_provider(mcfg)
        if stand_in[0] != pinned:
            return stand_in
    kind = spec.get('kind', 'cli')
    key = _provider_key(mcfg, spec)
    if kind == 'api' and not key:
        return host._chat_provider(mcfg)  # key removed after pinning
    model = (row.get('pinned_model') or '').strip()
    if pinned == 'openrouter':
        model = model or mcfg.get('openrouter_model')
    return pinned, kind, key, model


def _chat_selected(mcfg, row):
    """{'provider','model'} the owner CHOSE for one chat before any fallback: the chat's pin (Naota
    Core's in a Core chat), else MAIN. `_chat_provider_for_session` tells where the turn really
    runs; the two differ while the chosen card cannot run (the composer chip shows both)."""
    row = _agent_chat_row(row or {}, mcfg)
    if naota_core.is_core_channel(row.get('channel')):
        chosen = _core_pin(mcfg)
    else:
        pinned = str(row.get('pinned_provider') or '').strip()
        chosen = {'provider': pinned, 'model': str(row.get('pinned_model') or '').strip()} if pinned else {}
    if not chosen.get('provider'):
        chosen = host._effective_main({'model': mcfg or {}})
    return {'provider': chosen['provider'], 'model': chosen.get('model') or ''}


def _card_broken(mcfg, prov):
    """True when `prov` cannot run at all (gone, key removed, disconnected), not merely resting out
    of quota or signed out (`_pin_health` cannot see a sign-out, so that reads as resting)."""
    usable, rest_until = _pin_health(mcfg, prov)
    return not usable and not rest_until


def _pin_to_stamp(mcfg, row, prov, model):
    """(provider, model) a dashboard turn should stamp as the chat's pin, or None to keep it.

    Stamping ties a chat to its model from the first turn (owner, 16/08): an unpinned chat gets
    the model it ran on, and a broken pin is replaced by the main model it fell back to. A fallback
    over a card that only RESTS is never stamped (that once overwrote the owner's pin and kept the
    chat on the fallback after the quota came back); the pin stays, and an unpinned chat is
    stamped on its first turn back on its own card."""
    prov, model = str(prov or ''), str(model or '')
    row = row or {}
    if str(row.get('pinned_provider') or '').strip() == prov and str(row.get('pinned_model') or '') == model:
        return None
    chosen = _chat_selected(mcfg, row)['provider']
    if prov == chosen:
        return prov, model
    if not _card_broken(mcfg, chosen):
        return None  # the chosen card (pin, or MAIN when unpinned) is only resting
    head = host._effective_main({'model': mcfg or {}})['provider']
    if prov != head and not _card_broken(mcfg, head):
        return None  # a broken pin falls back to MAIN, and MAIN is resting too
    return prov, model


def _route_rest_until(mcfg, prov, now=None):
    """Epoch when a card that ran out can run again; 0 when nothing rests or it is unknown (an
    unknown reset only shortens the chip tooltip). A plan marked out of quota gives its reset,
    otherwise the soonest of its accounts or keys to come back."""
    now = _at(now)
    try:
        marked = _pin_limited_until(prov, now)
        if marked:
            return float(marked)
        spec = host._provider_def(prov) or {}
        if spec.get('kind') == 'api':
            if prov in adv_keys.PROVIDERS:
                return 0.0
            entries = model_routing.accounts(mcfg or {}, prov, spec.get('key_field') or '')
        else:
            entries = plan_accounts.accounts(mcfg or {}, prov) if plan_accounts.supported(prov) else []
        ahead = [model_routing.resting_until(prov, entry.get('id'), now)
                 for entry in entries if entry.get('id')]
        ahead = [moment for moment in ahead if moment > now]
        return float(min(ahead)) if ahead else 0.0
    except Exception:  # noqa: BLE001 - unknown reset
        return 0.0


def _chip_line(chosen_name, running_name, reason, until, not_signed_in):
    """The chip's status text while the chosen card is not the one running."""
    if not_signed_in:
        # The CLI only says it is not signed in, maybe it never was: "lost" would be a guess.
        return localefmt.chu(f'{chosen_name} chưa đăng nhập → đang dùng {running_name}.',
                             f'{chosen_name} is not signed in → using {running_name}.')
    if reason == 'locked':
        return localefmt.chu(
            f'{chosen_name} tạm ngắt vì một tài khoản bị khoá → đang dùng {running_name}.',
            f'{chosen_name} is paused because an account was locked → using {running_name}.')
    if reason == 'signin':
        return localefmt.chu(f'{chosen_name} mất đăng nhập → đang dùng {running_name}.',
                             f'{chosen_name} lost its sign-in → using {running_name}.')
    if until:
        return localefmt.chu(f'{chosen_name} hết lượt → đang dùng {running_name}.',
                             f'{chosen_name} is out of quota → using {running_name}.')
    return localefmt.chu(f'{chosen_name} chưa chạy được → đang dùng {running_name}.',
                         f'{chosen_name} cannot run right now → using {running_name}.')


def _route_view(mcfg, row, run=None, now=None):
    """All the composer's model chip needs (its status text included): the model chosen, the one
    running this (or the next) turn,
    whether that is a fallback and why, and each usage-order card resting. Reads only, so the
    chosen model comes back by itself with its quota. `run`: the (prov, kind, key, model) a turn
    already picked; without it the next turn's route is worked out."""
    now = _at(now)
    chosen = _chat_selected(mcfg, row)
    run = run or host._chat_provider_for_session(mcfg, row)
    running = str(run[0] or '')
    view = {
        'provider': running,
        'model': str(run[3] or ''),
        'name': _route_name(running),
        'selected_provider': chosen['provider'],
        'selected_model': chosen['model'],
        'selected_name': _route_name(chosen['provider']),
        'fallback': running != chosen['provider'],
        # The effort of the card that runs, a fallback card too. Assistant and Naota Core chats
        # keep their own level whatever the card, and the composer shows it.
        'reasoning': host._session_reasoning(mcfg or {}, row, running) if running else 'off',
    }
    limited, signed_out, locked = {}, [], []
    for card in _uniq_ids([chosen['provider'], *model_routing.order(mcfg or {})]):
        if plan_ban.paused(card):
            locked.append(card)  # paused after a lock: a sign-in would not bring it back
        elif _signed_out_until(card, now):
            signed_out.append(card)  # needs a sign-in, never "out of quota until"
        else:
            back_at = _route_rest_until(mcfg, card, now)
            if back_at and not host._route_ready(mcfg, card):
                limited[card] = back_at
    view.update(limited=limited, signed_out=signed_out, locked=locked)
    if not view['fallback']:
        return view
    picked = chosen['provider']
    if picked in locked:
        reason, until = 'locked', 0
    elif picked in signed_out:
        reason, until = 'signin', 0
    else:
        until = limited.get(picked) or _pin_limited_until(picked, now)
        reason = 'quota' if until else 'unavailable'
    view['reason'] = reason
    view['until'] = float(until or 0)
    not_signed_in = (reason == 'signin' and picked == 'anthropic-cli' and _claude_not_signed_in(mcfg)
                     and not float(_SIGNED_OUT.get('anthropic-cli', 0) or 0) > now)
    view['content'] = _chip_line(view['selected_name'], view['name'], reason, until, not_signed_in)
    return view


def _uniq_ids(ids):
    """The non-empty ids, first-seen order, no repeats."""
    return list(dict.fromkeys(item for item in ids if item))


# ================================================================ Naota Core, Telegram, assistants


def _core_pin(mcfg):
    """{'provider','model'} Naota Core is pinned to, {} while it follows MAIN. Set from the model
    bar of any Core chat (`POST /sessions/{id}/model`); "Follow the main model" clears it."""
    settings = mcfg or {}
    prov = str(settings.get('core_provider') or '').strip()
    return {'provider': prov, 'model': str(settings.get('core_model') or '').strip()} if prov else {}


def _pin_health(mcfg, prov):
    """(usable, limited_until) of a pin on `prov`, judged the way `_chat_provider_for_session`
    routes it: a pin on a plan that ran out stays blocked while MAIN answers. Used by the chat
    model bar (`/sessions/{id}/meta`) and the Naota Core card."""
    spec = host._provider_def(prov)
    if not spec:
        return False, 0
    # The routing key lookup: a keyless home Ollama is not a broken pin.
    if spec.get('kind') == 'api' and not _provider_key(mcfg, spec):
        return False, 0
    if prov == 'antigravity-cli' and antigravity_cli.naota_off():
        return False, 0  # disconnected on the Models page: the chat uses MAIN
    until = _pin_limited_until(prov)
    if until and host._chat_provider(mcfg)[0] != prov:
        return False, until
    return True, 0


async def _set_core_pin(provider, model):
    """Pin Naota Core as a whole (empty provider: follow MAIN). The one writer of
    `model.core_provider` / `core_model`, for a Core chat's model bar and the Agents page card."""
    chosen_provider = (provider or '').strip()
    chosen_model = (model or '').strip() if chosen_provider else ''
    await asyncio.to_thread(
        cfgmod.update_settings, {'model': {'core_provider': chosen_provider, 'core_model': chosen_model}})
    return {'provider': chosen_provider, 'model': chosen_model}


def _core_model_view(mcfg):
    """The Naota Core card: its pin (if any) and whether it can run, the MAIN it otherwise follows,
    and the card and model the next Core turn really uses (`run_*`, after every fallback)."""
    pin = _core_pin(mcfg)
    head = host._effective_main({'model': mcfg})
    upcoming = host._chat_provider_for_session(mcfg, {'channel': naota_core.CHANNEL})
    view = dict(pinned=bool(pin), pinned_provider=pin.get('provider') or None,
                pinned_model=pin.get('model') or None, pin_ok=True,
                main_provider=head['provider'], main_model=head['model'] or '',
                run_provider=upcoming[0], run_model=upcoming[3] or '')
    if pin:
        view['pin_ok'], until = _pin_health(mcfg, pin['provider'])
        if until:
            view['pin_limited_until'] = until
    return view


def _telegram_pin(mcfg, chat_key=''):
    """{'provider','model'} pinned for ONE Telegram chat, {} while it follows MAIN. Old-layout
    settings carry one shared Telegram pin, which then holds for every chat."""
    if chat_key:
        own = model_routing.telegram_pin(mcfg, chat_key)
        if own:
            return own
    shared = (mcfg or {}).get('telegram') or {}
    return {'provider': shared['provider'], 'model': shared.get('model') or ''} if shared.get('provider') else {}


def _agent_file_model(brain, slug):
    """{'provider','model'} chosen in an assistant's own file; {} on "Default" or no such file.

    Older files keep only the model name; the vendor is then inferred from it
    (`_agent_model_provider`, as workflow steps do) rather than ignoring a model the user picked."""
    slug = (slug or '').strip()
    try:
        meta = host._read_md(host._agents_dir(brain or 'brain') / f'{slug}.md')[0] if slug else {}
    except Exception:  # noqa: BLE001 - deleted or renamed: no model chosen
        meta = {}
    model = (meta.get('model') or '').strip()
    if not model:
        return {}
    return {'provider': _agent_model_provider(model, (meta.get('model_provider') or '').strip()),
            'model': model}


def _own_chat_model(mcfg, row):
    """{'provider','model'} the next turn of chat `row` runs on when that chat has a model of its own
    (its pin, Naota Core's, its assistant's); None for a chat that follows MAIN."""
    if not (row and (str(row.get('pinned_provider') or '').strip()
                     or naota_core.is_core_channel(row.get('channel'))
                     or _partner_slug(row) is not None)):
        return None
    prov, _kind, _key, model = host._chat_provider_for_session(mcfg, row)
    return {'provider': prov, 'model': model or ''}


def _ear_brain_provider(cfg, row=None, agent=None):
    """Vendor whose speech-to-text hears a sentence (voice_ear.order tries it first).

    The ear follows the model in use (owner), and for an assistant its own model's vendor: `agent`
    {brain, slug} (a dedicated bot, a voice note to an assistant) uses that file's model; `row` (the
    chat dictated into) its pin, Naota Core's pin, or the partner's model; otherwise MAIN. Never
    raises: a missing file or session just means MAIN's ear."""
    try:
        model_cfg = (cfg or {}).get('model') or {}
        if str((agent or {}).get('slug') or '').strip():
            own = host._model_cua_agent(agent.get('brain') or 'brain', agent['slug'])
            if own:
                return own['provider']
        own = _own_chat_model(model_cfg, row)
        if own:
            return own['provider']
    except Exception as exc:  # noqa: BLE001 - picking an ear never loses the sentence
        _warn('[stt] ear vendor', exc)
    return host._effective_main(cfg or {}).get('provider', '')


def _route_pinned(mcfg, pin):
    """Route a turn pinned to `pin` by the session rules (a removed vendor or key means MAIN)."""
    return host._chat_provider_for_session(
        mcfg, {'pinned_provider': pin['provider'], 'pinned_model': pin['model']})


def _chat_provider_bot(mcfg, bot):
    """Card for one turn of a DEDICATED BOT (a chatbot for outside customers).

    The bot borrows an assistant's prompt, so it borrows its MODEL too: what the owner picks in the
    assistant's settings is what answers in public (it used to be MAIN, silently). "Default" means
    MAIN, as in dashboard chat. Fallback rules are the session router's: a removed vendor or key
    falls back to MAIN rather than leaving the bot mute in front of a customer."""
    agent = (bot or {}).get('agent') or {}
    own = host._model_cua_agent(agent.get('brain') or 'brain', agent.get('slug') or '')
    return _route_pinned(mcfg, own) if own else host._chat_provider(mcfg)


def _chat_provider_for_channel(mcfg, channel, chat_key=''):
    """Card for one turn by CHANNEL: a Telegram chat with its own pin (/model in it) runs on that
    pin, every other turn on MAIN, with the session fallback rules."""
    pin = _telegram_pin(mcfg, chat_key) if channel == 'telegram' else {}
    return _route_pinned(mcfg, pin) if pin else host._chat_provider(mcfg)
