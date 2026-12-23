"""The Settings page: GET /settings sends the stored settings with every secret masked, and
POST /settings saves one section at a time.

Split out of main.py under the rules in `routes/__init__.py`. The model helpers this page leans
on (provider table, routing order, pin limits...) stay in main.py, where the chat path uses them
as well; `SettingsDeps` passes them in as lambdas, so a test that replaces `main.<name>` is seen
here too.

Some lines keep double quotes where the rest of the file uses single ones: tests look for their
exact text, and the voice writer is checked for `"<key>"` of every box the Voice card saves.
"""

import asyncio
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from fastapi import APIRouter, Form
from fastapi.responses import JSONResponse

import adv_keys
import aux_engine
import avatar_upload
import claude_auth
import claude_update
import codex_update
import config as cfgmod
import connect_health
import engine
import grok_cli
import lang_registry
import localefmt
import model_routing
import muse
import nghe_sua
import owner_channels
import plan_accounts
import push_policy
import voice_brain
import voice_call
import voice_ear
import voice_live
from telegram_bot import parse_chat_ids

router = APIRouter()


class SettingsDeps(NamedTuple):
    """What the page needs from main.py. Every entry is called when needed, never cached."""

    dashboard_dir: Callable[[], Path]
    provider_key_fields: Callable[[], tuple]
    routing_key_fields: Callable[[], dict]
    single_key_providers: Callable[[], tuple]
    plan_providers: Callable[[], tuple]
    provider_def: Callable[[Any], Any]
    providers_view: Callable[[dict], list]
    effective_main: Callable[[dict], dict]
    route_ready: Callable[[dict, str], bool]
    pin_limited_until: Callable[[str], float]
    clear_pin_limit: Callable[[str], Any]
    set_main_model: Callable[[dict, str, str], Any]
    owner_chose_main: Callable[[dict, str], None]
    sync_legacy_engine: Callable[[dict], None]
    key_saved: Callable[[dict, str, str], None]
    codex_safe_model: Callable[[str], str]
    forget_provider_models: Callable[[str], None]
    reseed_language: Callable[[str], Any]
    fix_main_route: Callable[[], Any]
    restart_telegram: Callable[[], Any]
    restart_zalo_bot: Callable[[], Any]


_DEPS: SettingsDeps | None = None


def register(app, deps: SettingsDeps) -> None:
    """Mount GET and POST /settings at the spot main.py calls this from."""
    global _DEPS
    _DEPS = deps
    app.include_router(router)


def _clear_pin_limit(provider: str):
    return _DEPS.clear_pin_limit(provider)


# ---- GET /settings ----

def _masked_tail(secret) -> str:
    """What the browser may see of a stored secret: four dots and its last four characters."""
    return '••••' + secret[-4:] if secret else ''


def _mask_secret_fields(view: dict, section: str, stored: dict, fields) -> None:
    """Put the masked tail and a `<field>_set` flag in place of each secret of one section."""
    shown = view.setdefault(section, {})
    for field in fields:
        secret = str(stored.get(field, '') or '')
        shown[field] = _masked_tail(secret)
        shown[field + '_set'] = bool(secret)


def _language_lists(view: dict) -> None:
    """The language pickers and the time/currency bundle that travel with the settings."""
    # The server registry is the one source of languages. A copy kept in the dashboard would have
    # to change in step with it, and would quietly break the day someone forgot.
    view['lang_list'] = lang_registry.cho_giao_dien()
    # The interface picker may add dictionaries found only in the dashboard (a community xx.json).
    # `lang_list` keeps to what the server speaks, because reply language and voice pick from it.
    extra = lang_registry.dashboard_only_languages(_DEPS.dashboard_dir() / 'i18n')
    view['ui_lang_list'] = view['lang_list'] + extra
    # Time zone, currency and number format do not follow the reading language: someone reading
    # English in UTC+7 is nothing unusual.
    view['locale_fmt'] = localefmt.cho_giao_dien()


def _pooled_keys(stored_model: dict) -> dict:
    """Each multi-key card's accounts, every key cut down to its masked tail."""
    pools = {}
    for pid, key_field in _DEPS.routing_key_fields().items():
        listed = model_routing.accounts(stored_model, pid, key_field)
        if listed:
            pools[pid] = [{"id": acct["id"], "label": acct["label"], "enabled": acct["enabled"],
                           'key': _masked_tail(acct['key']),
                           'resting_until': model_routing.resting_until(pid, acct['id'])}
                          for acct in listed]
    return pools


def _account_lists(stored_model: dict) -> dict:
    """Accounts of every card: pooled API keys, gateway lists, then plan accounts."""
    accounts = _pooled_keys(stored_model)
    # Advanced API key and Claude Compatible gateways come with their keys already cut short.
    for kind in adv_keys.PROVIDERS:
        if adv_keys.gateways(stored_model, kind):
            accounts[kind] = adv_keys.view(stored_model, kind)
    # A plan card lists account 1 and any extra one. A folder that cannot be read costs only
    # that card its list.
    for pid in plan_accounts.KIND:
        try:
            accounts[pid] = plan_accounts.view(stored_model, pid)
        except Exception as exc:  # noqa: BLE001
            print(f"[plan accounts] view {pid}: {type(exc).__name__}: {exc}", file=sys.stderr)
    return accounts


def _chatgpt_sign_in(stored_model: dict) -> dict:
    """Whether the ChatGPT plan is signed in, and as whom. The tokens never leave the server."""
    login = stored_model.get('openai_oauth') or {}
    return {'connected': bool(login.get('access_token') or login.get('refresh_token')),
            'account_id': login.get('account_id', ''), 'plan': login.get('plan', '')}


def _model_section(cfg: dict, view: dict) -> None:
    """The Models page part of the answer, with keys masked and token fields left out."""
    stored_model, shown_model = cfg["model"], view["model"]
    # Every key_field of PROVIDER_DEFS is masked. The list comes from that table: a list kept by
    # hand once forgot ollama_key and sent the Ollama Cloud key to the browser in clear.
    _mask_secret_fields(view, "model", stored_model, _DEPS.provider_key_fields())
    # Pooled keys and the long-lived Claude token stay here; each card reads its own view.
    shown_model.pop("account_keys", None)
    shown_model.pop('claude_oauth_token', None)
    accounts = _account_lists(stored_model)
    for gateway_kind in adv_keys.PROVIDERS:
        shown_model.pop(adv_keys.field(gateway_kind), None)
    shown_model['accounts'] = accounts
    shown_model['openai_oauth'] = _chatgpt_sign_in(stored_model)


def _channel_secrets(cfg: dict, view: dict) -> None:
    """Mask the tokens of the bot channels, the voice key and the backup token."""
    _mask_secret_fields(view, 'telegram', cfg['telegram'], ('token',))
    _mask_secret_fields(view, 'zalo_bot', cfg.get('zalo_bot', {}) or {}, ('token',))
    for channel in owner_channels.ALL:
        _mask_secret_fields(view, channel.key, cfg.get(channel.key, {}) or {}, channel.secret_fields)
    _mask_secret_fields(view, 'voice', cfg.get('voice', {}) or {}, ('elevenlabs_key',))
    # The tunnel has its own status call (/remote-access/status) and its token is never sent.
    view.pop('remote_tunnel', None)
    _mask_secret_fields(view, 'backup', cfg.get('backup', {}) or {}, ('token',))


@router.get('/settings')  # a plain def on purpose, same reason as list_agents
def settings_get():
    cfg = cfgmod.read_settings()
    view = json.loads(json.dumps(cfg))
    sign_in = cfg['auth']
    view['auth'] = {'username': sign_in.get('username', ''),
                    'has_password': bool(sign_in.get('password_hash'))}
    _language_lists(view)
    _model_section(cfg, view)
    _channel_secrets(cfg, view)
    shown_model = view["model"]
    shown_model['providers'] = _DEPS.providers_view(cfg)  # every card with its state and model
    shown_model['main'] = _DEPS.effective_main(cfg)  # MAIN as it works now, old fields included
    shown_model["routing"] = _routing_view(cfg["model"], shown_model["providers"])
    _mask_what_is_left(view)
    return view


def _mask_what_is_left(view: dict) -> None:
    """No stored secret leaves readable: the sections above mask what they know, this covers every
    path config encrypts, so a new channel cannot be forgotten."""
    for dotted in cfgmod._SECRET_PATHS:
        for holder, name in cfgmod._secret_keys(view, dotted):
            if _fresh_secret(holder.get(name)) and isinstance(holder[name], str):
                holder[name] = _masked_tail(holder[name])


def _model_from_cli_home(prov: str) -> str:
    """The model a signed-in CLI keeps in its own config, '' when it keeps none."""
    home = plan_accounts.default_home(prov)
    if prov == "anthropic-cli":
        settings_file = home / 'settings.json'
        if not settings_file.is_file():
            return ''
        return str((json.loads(settings_file.read_text(encoding="utf-8")) or {}).get("model") or "")
    toml = grok_cli._doc_toml(home / 'config.toml')
    if prov == "grok-cli":
        return str((toml.get('models') or {}).get('default') or '')
    return str(toml.get("model") or "")


def _default_model_name(mcfg, prov: str) -> str:
    """The model a card really runs while its own setting just says "default".

    "" when only the CLI could tell, because it picks by plan and that choice cannot be read;
    the page then shows plain "default"."""
    try:
        if prov == "openrouter" and (mcfg.get("openrouter_model") or "").strip():
            return mcfg['openrouter_model'].strip()
        if prov in engine.DEFAULT_MODELS:
            return engine.DEFAULT_MODELS[prov]
        if prov == "openai-oauth":
            return _DEPS.codex_safe_model('') or _model_from_cli_home(prov).strip()
        if prov == "anthropic-cli" and (mcfg.get("claude_model") or "").strip():
            return mcfg['claude_model'].strip()
        if prov in ("anthropic-cli", "grok-cli"):
            return _model_from_cli_home(prov).strip()
    except Exception:  # noqa: BLE001 - a config that cannot be read leaves the plain "default"
        pass
    return ''


def _background_in_use(mcfg, signed_in) -> dict | None:
    """The first step of the background chain whose card is signed in and ready, or None."""
    chain = model_routing.background_chain(mcfg, signed_in, once=_DEPS.plan_providers())
    for step in chain:
        if step['provider'] in signed_in and _DEPS.route_ready(mcfg, step['provider']):
            return {"provider": step["provider"], "model": step["model"], "step": step["step"]}
    return None


def _routing_view(mcfg, providers) -> dict:
    """What the Models page draws (spec 2.1-2.4): card order, each card's model and effort, the
    background model, and the card that serves chat and the one that serves background work now.

    It works from the provider list this response already holds, so no CLI is asked again."""
    signed_in = [card['id'] for card in providers
                 if card.get('configured') and card.get('cli_found') is not False]
    ordered = model_routing.order(mcfg, signed_in)
    chat_card = next((pid for pid in ordered if _DEPS.route_ready(mcfg, pid)), '')
    try:
        background_card = _background_in_use(mcfg, signed_in)
    except Exception as exc:  # noqa: BLE001 - the Settings page still loads without this part
        print(f"[routing] view: {type(exc).__name__}: {exc}", file=sys.stderr)
        background_card = None
    resting = {}
    for pid in ordered:
        until = _DEPS.pin_limited_until(pid)
        if until:
            resting[pid] = int(until)
    background = model_routing.background_spec(mcfg)
    if background.get("auto"):
        # Automatic shows two models: one for Naota's own work, a light one for handed-over jobs.
        background["light"] = model_routing.background_spec(mcfg, "light")["model"]
    defaults = {}
    for card in providers:
        shown = _default_model_name(mcfg, card['id'])
        if shown:
            defaults[card['id']] = shown
    return {
        'order': ordered,
        'profiles': {pid: model_routing.profile(mcfg, pid) for pid in ordered},
        'limited': resting,
        'background': background,
        'chat_in_use': chat_card,
        'bg_in_use': background_card,
        'multi_key': list(_DEPS.routing_key_fields()),
        'multi_plan': [pid for pid in plan_accounts.KIND if plan_accounts.available(pid)],
        'defaults': defaults,
    }


# ---- POST /settings: one writer per section ----
# A writer copies only the keys it names and drops the rest without a word, while the answer
# still says ok. So a new setting needs its line in its section's writer, or the page says
# "Saved" and the value is gone after a reload. Writers change `cfg` in place; they return a
# response only to refuse the save.

def _settings_refusal(vi: str, en: str, **fields) -> JSONResponse:
    """A 400 answer for POST /settings, worded in the owner's language."""
    return JSONResponse({'ok': False, 'error': localefmt.chu(vi, en, **fields)}, status_code=400)


def _fresh_secret(value) -> bool:
    """True for a newly typed secret; False for nothing, or for the masked tail sent out earlier."""
    return bool(value) and not str(value).startswith('••••')


def _effort(value) -> str:
    """An effort level from the page, or "off" when it is not one engine.REASONING_LEVELS knows."""
    return value if value in engine.REASONING_LEVELS else 'off'


def _save_locale_settings(cfg, patch):
    locale = cfg.setdefault('locale', {})
    if 'reply_lang' in patch:
        # The owner settled it on 2026-11-15: only the interface has a language, replies follow
        # whoever writes. An old cached page may still send a fixed language, which is dropped.
        locale["reply_lang"] = "auto"
    if 'ui_lang' in patch:
        locale['ui_lang'] = lang_registry.chuan_hoa(patch['ui_lang']) or lang_registry.MAC_DINH
        # "tu_dong": written by the dashboard from the first browser that came by; "chon": picked
        # by the owner. console.js copies only a picked value to the other devices.
        locale['ui_lang_nguon'] = 'tu_dong' if patch.get('tu_dong') else 'chon'
        _DEPS.reseed_language(locale['ui_lang'])
    if 'tz' in patch:
        typed = str(patch['tz'] or '').strip()
        zone = localefmt.valid_tz(typed) if typed else 'Asia/Ho_Chi_Minh'
        if not zone:
            # Saving it would make localefmt fall back to UTC+7 in silence while the picker still
            # showed the name.
            return _settings_refusal("Máy chủ không nhận ra múi giờ \"{tz}\"",
                                     "The server does not recognise the timezone \"{tz}\"",
                                     tz=typed[:64])
        locale['tz'] = zone
    if 'currency' in patch:
        locale['currency'] = str(patch['currency'] or '').strip().upper() or 'VND'
    return None


def _save_chat_settings(cfg, patch):
    # All four are switches in the composer's "+" menu or the channel settings: suggest_next is the
    # suggested next message (next_prompt.py), plan_tool gives API brains naota_plan
    # (plan_tool.py), tool_trace shows the tool trail under answers on Telegram, Zalo and the
    # other owner channels, auto_project files a chat into the project it clearly belongs to
    # (off by default).
    for switch in ("suggest_next", "plan_tool", "tool_trace", "auto_project"):
        if switch in patch:
            cfg.setdefault('chat', {})[switch] = bool(patch[switch])
    return None


def _save_general_settings(cfg, patch):
    if 'workspace_name' in patch:
        cfg['workspace_name'] = patch['workspace_name'] or 'NAOTA'
    if 'setup_done' in patch:
        cfg['setup_done'] = bool(patch['setup_done'])
    return None


def _model_pick_main(cfg, mcfg, choice) -> None:
    """The Models page named a provider and model as MAIN."""
    provider, model = choice.get("provider"), choice.get("model")
    if not (_DEPS.provider_def(provider) and model):
        return
    before = model_routing.main_provider(mcfg)
    _DEPS.set_main_model(cfg, provider, model)
    _clear_pin_limit(provider)
    if provider != before:
        _DEPS.owner_chose_main(mcfg, provider)


def _model_disconnect(cfg, mcfg, target) -> None:
    """Disconnect one card. If it was MAIN, chat moves to Claude Code so it keeps working."""
    if target == muse.PROVIDER:
        # Muse only leaves the usage order. Its accounts, gateway address and key stay, so
        # connecting again takes one paste at most (see /provider/muse/connect).
        mcfg['muse_on'] = False
        model_routing.drop_from_order(mcfg, muse.PROVIDER)
    else:
        card = _DEPS.provider_def(target)
        if not (card and card.get('key_field')):
            return
        key_field, pid = card['key_field'], card['id']
        mcfg[key_field] = ''
        # Every key of the card goes and the card leaves the order, so the next one becomes MAIN.
        if pid not in _DEPS.single_key_providers():
            model_routing.save_accounts(mcfg, pid, [], key_field)
        model_routing.drop_from_order(mcfg, pid)
        if target in adv_keys.PROVIDERS:
            adv_keys.forget(mcfg, target)  # with every gateway the card held
            if target == 'openai-compat':
                mcfg.setdefault('catalog', {}).pop('openai-compat', None)
            _DEPS.forget_provider_models(target)
    if _DEPS.effective_main(cfg).get('provider') == target:
        _DEPS.set_main_model(cfg, 'anthropic-cli', mcfg.get('claude_model') or 'opus')


def _model_save_auxiliary(mcfg, request) -> None:
    """The background model: a hand-picked provider and model, back to Automatic, its effort."""
    aux = mcfg.setdefault('auxiliary', {})
    if "model" in request or "provider" in request:
        aux["model"] = request.get("model", "")
        # Old clients send no provider; back then the only provider was Claude.
        wanted = request.get('provider') or aux_engine.CLAUDE
        aux["provider"] = wanted if _DEPS.provider_def(wanted) else aux_engine.CLAUDE
        aux["auto"] = False  # Automatic never replaces a model picked by hand
    if request.get("auto") is True:
        aux["auto"] = True  # back to Automatic (model_routing.background_spec)
    if 'reasoning' in request:
        aux['reasoning'] = _effort(request['reasoning'])


def _model_reorder(mcfg, requested) -> None:
    """Store the usage order the Models page sent."""
    order = [pid for pid in requested if _DEPS.provider_def(str(pid or ''))]
    if not order:
        return
    before = model_routing.main_provider(mcfg)
    aside = mcfg.get('main_stood_aside')
    stored = model_routing.stored_order(mcfg)
    if aside and aside not in order and order[0] == before and aside in stored:
        # The page leaves out a Claude Code that is signed out. Moving the lower cards must not
        # drop it, so that it can take the top again once it is signed back in.
        order.insert(min(stored.index(aside), len(order)), aside)
    model_routing.set_order(mcfg, order)
    _DEPS.sync_legacy_engine(mcfg)
    if order[0] != before:
        _clear_pin_limit(order[0])  # a card moved to the top on purpose gets tried, not skipped
        _DEPS.owner_chose_main(mcfg, order[0])


def _model_save_profile(mcfg, request) -> None:
    """One card's own model and effort."""
    pid = str(request.get('provider') or '')
    if not _DEPS.provider_def(pid):
        return
    model = request.get("model") if "model" in request else None
    effort = _effort(request.get('reasoning')) if 'reasoning' in request else None
    model_routing.set_profile(mcfg, pid, model=model, reasoning=effort)
    if model_routing.main_provider(mcfg) == pid:
        _DEPS.sync_legacy_engine(mcfg)


def _kept_key_accounts(entries: list, known: dict) -> list:
    """The key accounts worth saving from a list the page sent, old keys kept where masked."""
    kept = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        account_id = str(entry.get('id') or '') or model_routing.new_account_id()
        key = str(entry.get('key') or '').strip()
        if not _fresh_secret(key):
            key = ''  # the masked tail stands for the key saved before
        if not key and account_id not in known:
            continue  # a new account is no use without a key
        kept.append({"id": account_id, "label": str(entry.get("label") or ""),
                     'enabled': entry.get('enabled') is not False,
                     'key': key or known.get(account_id, {}).get('key', '')})
    return kept


def _model_save_accounts(mcfg, request) -> None:
    """One card's account list: plan accounts (no keys) or pooled API keys."""
    pid = str(request.get('provider') or '')
    key_field = _DEPS.routing_key_fields().get(pid)
    entries = request.get('items')
    if not isinstance(entries, list):
        return
    if pid in plan_accounts.KIND:
        # A plan account has no key, only its place, label and switch. Removing one deletes its
        # login folder; account 1, this machine's own login, stays. Every plan card comes here,
        # even without extra accounts on this machine (Antigravity off Linux), so account 1 can
        # still be given a name.
        plan_accounts.save(mcfg, pid, entries, removed=request.get("removed"))
    if not key_field:
        return
    known = {acct['id']: acct for acct in model_routing.accounts(mcfg, pid, key_field)}
    kept = _kept_key_accounts(entries, known)
    if entries and not kept:
        return  # a list with nothing usable in it must never wipe the card
    model_routing.save_accounts(mcfg, pid, kept, key_field)
    if kept:
        model_routing.add_to_order(mcfg, pid)
    else:
        model_routing.drop_from_order(mcfg, pid)


def _model_save_keys(mcfg, patch) -> None:
    """Provider keys and the two custom endpoints."""
    # The key fields come from PROVIDER_DEFS and change only for a newly typed value, never for
    # the masked tail. (A list kept by hand once missed ollama_key: an Ollama Cloud key was
    # reported saved and nothing was stored.)
    for key_field in _DEPS.provider_key_fields():
        if _fresh_secret(patch.get(key_field)):
            mcfg[key_field] = str(patch[key_field]).strip()
            _DEPS.key_saved(mcfg, key_field, patch.get('key_label') or '')
    # A saved key belongs to the address it was saved with. A new address clears it, unless the
    # same save brings a fresh key. Each endpoint has its own way to normalize the address.
    endpoints = (
        ('openai_compat', 'openai-compat', lambda typed: typed.strip().rstrip('/')),
        ('anthropic_compat', 'anthropic-compat', engine.normalize_anthropic_compat_base),
    )
    for prefix, provider, normalize in endpoints:
        base_field, key_field = prefix + '_base', prefix + '_key'
        if base_field not in patch:
            continue
        address = normalize(str(patch[base_field] or ''))
        if address != (mcfg.get(base_field) or '') and not _fresh_secret(patch.get(key_field)):
            mcfg[key_field] = ''
        mcfg[base_field] = address
        _DEPS.forget_provider_models(provider)


def _model_save_telegram(mcfg, wanted) -> None:
    """The Telegram channel's own model; no provider means "the same as MAIN"."""
    channel = mcfg.setdefault('telegram', {})
    provider = (wanted.get('provider') or '').strip()
    channel['provider'] = provider if (provider and _DEPS.provider_def(provider)) else ''
    channel["model"] = (wanted.get("model") or "").strip() if channel["provider"] else ""


def _model_save_gateways(mcfg, gateways) -> None:
    """A card's gateway list: order, switches, names and removals. Old pages name no provider."""
    kind = str(gateways.get('provider') or adv_keys.ANTHROPIC)
    if kind in adv_keys.PROVIDERS:
        adv_keys.save_list(mcfg, kind, gateways.get("items") or [], removed=gateways.get("removed") or [])
        _DEPS.forget_provider_models(kind)


def _save_model_settings(cfg, patch):
    mcfg = cfg["model"]
    if patch.get('main'):
        _model_pick_main(cfg, mcfg, patch['main'])
    _model_save_keys(mcfg, patch)
    if patch.get('clear_key'):
        _model_disconnect(cfg, mcfg, patch['clear_key'])
    # Claude Code signs in either with the plan already paid for or with its own API key. Anything
    # else falls back to the plan, which costs the owner nothing and keeps chat working.
    if "claude_auth" in patch:
        mode = str(patch['claude_auth'] or '').strip().lower()
        mcfg['claude_auth'] = mode if mode in claude_auth.MODES else claude_auth.SUBSCRIPTION
    if 'auxiliary' in patch:
        _model_save_auxiliary(mcfg, patch['auxiliary'] or {})
    if 'telegram' in patch:
        _model_save_telegram(mcfg, patch['telegram'] or {})
    if 'reasoning' in patch:
        # One list for writing and reading (engine.REASONING_LEVELS, see _reasoning_level):
        # with two, the page could offer a level the server quietly turns into "off". The
        # composer's effort chip is the effort of MAIN's card.
        level = patch['reasoning']
        mcfg['reasoning'] = level if level in engine.REASONING_LEVELS else 'off'
        model_routing.set_profile(mcfg, model_routing.main_provider(mcfg), reasoning=mcfg['reasoning'])
    if isinstance(patch.get('order'), list):
        _model_reorder(mcfg, patch['order'])
    if isinstance(patch.get('adv_keys'), dict):
        _model_save_gateways(mcfg, patch['adv_keys'])
    if isinstance(patch.get('profile'), dict):
        _model_save_profile(mcfg, patch['profile'])
    if isinstance(patch.get('accounts'), dict):
        _model_save_accounts(mcfg, patch['accounts'])
    # Switches with keys of their own: fast mode (the bolt in the composer) and the daily
    # Claude Code and Codex updates.
    for switch in ("fast", claude_update.SETTING_KEY, codex_update.SETTING_KEY):
        if switch in patch:
            mcfg[switch] = patch[switch] is True
    # Fields older clients still write directly.
    for legacy in ('engine', 'claude_model', 'openrouter_model'):
        if legacy in patch:
            mcfg[legacy] = patch[legacy]
    return None


def _save_bot_chats(bot: dict, patch: dict) -> None:
    """The on/off switch and the allowed chats of a bot section, stored as "id1,id2"."""
    if 'enabled' in patch:
        bot['enabled'] = bool(patch['enabled'])
    if 'chat_id' in patch:
        # One id or several ("id1, id2" or a list). Zalo ids are hex, not numbers, but the parser
        # only splits and removes repeats.
        bot['chat_id'] = ','.join(parse_chat_ids(patch['chat_id']))


def _save_telegram_settings(cfg, patch):
    bot = cfg['telegram']
    _save_bot_chats(bot, patch)
    if 'owner_chat_id' in patch:
        # The owner's own chat, where reports with no chat of their own go (_owner_telegram_id).
        # It has to be on the allowed list; anything else clears it instead of pointing at a
        # stranger.
        own = str(patch.get('owner_chat_id') or '').strip()
        bot['owner_chat_id'] = own if own in parse_chat_ids(bot.get('chat_id')) else ''
    if _fresh_secret(patch.get('token')):  # the masked tail sent back means "keep it"
        bot['token'] = patch['token']
    return None


def _save_push_settings(cfg, patch):
    changes = {}
    if 'preview' in patch:
        # "hidden": the notice says something came in without showing its text.
        changes['preview'] = 'hidden' if patch.get('preview') == 'hidden' else 'full'
    if "turn_done" in patch:
        # Since 2026-11-17 "all" rings for every dashboard answer while the owner is not looking
        # at that chat.
        changes["turn_done"] = "all" if patch.get("turn_done") == "all" else "long"
    if 'daily_budget' in patch:
        # Buzzes a day before anything not urgent waits for the digest (push_policy.py); 0 means
        # no limit.
        try:
            changes["daily_budget"] = max(0, min(push_policy.BUDGET_MAX, int(patch["daily_budget"])))
        except (TypeError, ValueError):
            pass
    if 'digest' in patch:
        changes["digest"] = "off" if patch.get("digest") == "off" else "on"
    if changes:
        # The section appears only once a valid value is saved in it: a bad budget alone leaves
        # no section behind.
        cfg.setdefault('push', {}).update(changes)
    return None


def _save_zalo_bot_settings(cfg, patch):
    bot = cfg.setdefault('zalo_bot', {'enabled': False, 'token': '', 'chat_id': ''})
    _save_bot_chats(bot, patch)
    if _fresh_secret(patch.get('token')):  # the masked tail sent back means "keep it"
        bot['token'] = patch['token']
    return None


def _save_owner_channel_settings(cfg, patch, channel) -> None:
    """Slack, WhatsApp, Discord, Lark: each channel lists its plain and its secret fields.

    A secret changes only when a new value comes in: the form shows the masked tail, and an
    empty box means "keep what is there"."""
    stored = cfg.setdefault(channel.key, {})
    if 'enabled' in patch:
        stored['enabled'] = bool(patch['enabled'])
    if 'allow' in patch:
        stored['allow'] = ', '.join(parse_chat_ids(patch['allow']))
    for field, normalize in channel.plain.items():
        if field in patch:
            stored[field] = normalize(patch[field])
    for field in channel.secret_fields:
        typed = str(patch.get(field) or '').strip()
        if _fresh_secret(typed):
            stored[field] = typed


_PET_WORD_FIELDS = ("shape", "palette", "side", "size", "eye", "eyeSize")


def _pet_number(field: str, value):
    """A slider value clamped to what dashboard/pet.js draws, or None for a field without one."""
    if field == 'size':
        return int(max(44, min(150, round(value))))  # body size in px
    if field == 'eyeSize':
        return round(max(0.8, min(1.5, float(value))), 2)  # a scale factor
    return None


def _pet_word_fields(pet: dict, incoming: dict) -> None:
    for field in _PET_WORD_FIELDS:
        value = incoming.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            number = _pet_number(field, value)
            if number is not None:
                pet[field] = number
                continue
        # Named steps, including the old size names "vua" and "to". An underscore is allowed:
        # "rat_lon" was once turned away without a word and the size was gone after a reload.
        if isinstance(value, str) and 0 < len(value) <= 24 and value.replace("-", "").replace("_", "").isalnum():
            pet[field] = value


def _merged_pet(current, incoming) -> dict:
    """The corner mascot's look (dashboard/pet.js) after a save from the browser.

    Only known keys with sane values are copied. Taking the object as it came would let anything
    the browser sends settle in settings.json for good."""
    pet = dict(current)
    if not isinstance(incoming, dict):
        incoming = {}
    if 'enabled' in incoming:
        pet['enabled'] = bool(incoming['enabled'])
    _pet_word_fields(pet, incoming)
    # Body and eye colours go straight into a style attribute, so only an exact "#rrggbb" passes.
    for field in ('color', 'eyeColor'):
        value = incoming.get(field)
        if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            pet[field] = value.lower()
    if 'pos' in incoming:
        try:
            pet['pos'] = max(0.0, min(1.0, float(incoming['pos'])))
        except (TypeError, ValueError):
            pass
    # A picture is a name in the /avatars store (POST /avatars/upload), never a path. "" removes
    # it and an unknown name is ignored, so settings.json never points at a stray file.
    if 'image' in incoming:
        picture = incoming.get('image')
        if picture in ('', None):
            pet['image'] = ''
        elif avatar_upload.hop_le(picture):
            pet['image'] = picture
    # The same picture as the tab icon, so several Naota tabs can be told apart at a glance.
    if 'favicon' in incoming:
        pet['favicon'] = bool(incoming['favicon'])
    # Which generation of defaults this look has already seen (pet.js LOOK): a small whole number.
    generation = incoming.get('look')
    if isinstance(generation, int) and not isinstance(generation, bool) and 0 <= generation <= 99:
        pet['look'] = generation
    return pet


def _save_dashboard_settings(cfg, patch):
    board = cfg.setdefault('dashboard', {})
    for switch in ('graph_enabled', 'auto_resume'):
        if switch in patch:
            board[switch] = bool(patch[switch])
    if 'pet' in patch:
        board['pet'] = _merged_pet(board.get('pet') or {}, patch.get('pet') or {})
    return None


def _save_image_settings(cfg, patch):
    section = cfg.setdefault('image', {})
    if 'strip_c2pa' in patch:
        section['strip_c2pa'] = bool(patch['strip_c2pa'])
    return None


def _save_voice_brain_model(voice: dict, patch: dict, model_for: str) -> None:
    """The voice brain's model, kept per brain ({brain: model}); "" means the vendor's default."""
    per_brain = dict(voice['brain_models']) if isinstance(voice.get('brain_models'), dict) else {}
    chosen = str(patch['brain_model'] or '').strip()
    if chosen:
        per_brain[model_for] = chosen
    else:
        per_brain.pop(model_for, None)
    voice['brain_models'] = per_brain


def _save_voice_settings(cfg, patch):
    """Every box of the voice card. test_luu_cai_dat_giong.py checks that each key console.js
    saves is named in this function, so a new box needs its line here."""
    import tts_eleven
    import voice_note

    voice = cfg.setdefault("voice", {})
    # Each picker takes only a value from its own list, so a stray one cannot break a spoken turn.
    pickers = {
        "tts_provider": ("edge", "openai", "elevenlabs"),
        "mode": voice_brain.MODES,
        "stt_provider": voice_brain.STT_PROVIDERS,
        "ear": voice_ear.CHOICES,  # the listener that replaced stt_provider: auto|groq|openai|off
        "chatgpt_voice": voice_live.CHATGPT_VOICES,  # realtime v3: nine voices, juniper first
        "call_engine": voice_call.ENGINES,  # where the mic button goes: auto|chatgpt|api|basic
        "live_provider": voice_live.PROVIDERS,
        "live_turn": voice_live.TURN_PRESETS,  # how fast Live answers over an API key
    }
    for field, allowed in pickers.items():
        if patch.get(field) in allowed:
            voice[field] = patch[field]
    for field in ("openai_tts_voice", "openai_tts_model", "elevenlabs_voice"):
        if patch.get(field):
            voice[field] = str(patch[field]).strip()
    # The Edge voice lives on the server too, so a voice picked on one device reaches the others
    # and the voice notes.
    if "edge_voice" in patch and voice_note.valid_edge_voice(patch.get("edge_voice")):
        voice["edge_voice"] = str(patch["edge_voice"]).strip()
    eleven_model = str(patch.get("elevenlabs_model") or "").strip()
    if eleven_model in tts_eleven.MODELS:  # only a model the page offers
        voice["elevenlabs_model"] = eleven_model
    # A client posting back the whole GET /settings object sends "••••abcd", and saving that would
    # lose the real key.
    typed_key = patch.get("elevenlabs_key")
    if typed_key and not typed_key.strip().startswith("••••"):
        voice["elevenlabs_key"] = patch["elevenlabs_key"].strip()
    if "brain_provider" in patch and str(patch["brain_provider"] or "") in voice_brain.BRAIN_PROVIDERS:
        voice["brain_provider"] = str(patch["brain_provider"] or "")
    # Switches: let Live skip speech not meant for Naota (live_proactive), the old focus filter
    # older clients still send (loc_tap_am), and the browser's attention gate (focus_mode).
    for switch in ("live_proactive", "loc_tap_am", "focus_mode"):
        if switch in patch:
            voice[switch] = bool(patch[switch])
    # A page that says which brain the model is for ("brain_model_for") stores it per brain. An
    # older page without it still writes the shared brain_model key, which runtime now ignores
    # (voice_brain.brain_model_for).
    model_for = str(patch.get("brain_model_for") or "")
    per_brain = bool(model_for) and model_for in voice_brain.BRAIN_PROVIDERS
    if "brain_model" in patch and per_brain:
        _save_voice_brain_model(voice, patch, model_for)
    # Free text boxes accept "" as well: an empty box is a real choice (no voice brain, the
    # vendor's default name).
    for field in ("brain_model", "stt_model", "live_model", "live_voice"):
        if field in patch and not (field == "brain_model" and model_for):
            voice[field] = str(patch[field] or "").strip()
    # Words often misheard (hotwords), cleaned up by nghe_sua. Empty drops the owner's list; the
    # assistant's own name is always in it and needs no saving.
    if "hotwords" in patch:
        voice["hotwords"] = ", ".join(nghe_sua.split_vocabulary(patch.get("hotwords")))
    return None


def _refuse_password_settings(cfg, patch):
    # The password is changed at /auth/password now. This route never asked for the current
    # password, took an API token with `full` scope and accepted 4 characters, so a leaked token
    # could have locked the owner out.
    return _settings_refusal(
        'Đổi mật khẩu chuyển sang trang Tài khoản '
        '(phải nhập mật khẩu hiện tại). Tải lại trang '
        'nếu vẫn thấy form cũ.',
        'Changing the password moved to the Account page '
        '(the current password is required). Reload the page '
        'if you still see the old form.',
    )


_SETTINGS_WRITERS = {
    'locale': _save_locale_settings,
    'chat': _save_chat_settings,
    'general': _save_general_settings,
    "model": _save_model_settings,
    'telegram': _save_telegram_settings,
    'push': _save_push_settings,
    'zalo_bot': _save_zalo_bot_settings,
    'dashboard': _save_dashboard_settings,
    'image': _save_image_settings,
    'voice': _save_voice_settings,
    'password': _refuse_password_settings,
}


async def _after_model_saved(patch) -> None:
    """Bring routing and the engine light in line with a saved model section."""
    only_update_switches = bool(patch) and set(patch) <= {claude_update.SETTING_KEY,
                                                          codex_update.SETTING_KEY}
    if not only_update_switches:
        # A new order, key or sign-in mode can leave MAIN on a signed-out Claude Code. The fix
        # reads only the CLI answer cached when the page was drawn, so saving never waits on it.
        await asyncio.to_thread(_DEPS.fix_main_route)
    # The light should show the new setup at the next poll (90 s), not at the next 10-minute
    # probe. A new claude_auth changes how Claude signs in, so its old failures (a red light from
    # a turn included) are stale and cleared first; an update switch touches no engine at all.
    try:
        if "claude_auth" in patch:
            connect_health.engine_reconnected('claude')
        elif not only_update_switches:
            connect_health.probe_engines()
    except Exception as exc:
        print(f"[engine health] probe after a model change failed: {exc}", file=sys.stderr)


def _restart_after_save(label: str, restart) -> None:
    try:
        restart()  # the bot starts again with its new settings
    except Exception as exc:
        print(f"[{label} restart] {exc}", file=sys.stderr)


async def _after_save(section: str, settings: dict, patch: dict, channel) -> None:
    """What has to happen once a section is on disk."""
    if section == "model":
        await _after_model_saved(patch)
    elif section == 'telegram':
        _restart_after_save('telegram', _DEPS.restart_telegram)
    elif section == 'zalo_bot':
        _restart_after_save('zalo', _DEPS.restart_zalo_bot)
    elif section == 'voice':
        # Outside tools (video-use) pick up the ElevenLabs key without a restart.
        cfgmod.apply_tool_env(settings)
    if channel:
        _restart_after_save(section, channel.restart)


@router.post('/settings')
async def settings_set(section: str = Form(...), data: str = Form('{}')):
    settings = cfgmod.read_settings()
    try:
        patch = json.loads(data)
    except json.JSONDecodeError:
        return _settings_refusal('data không phải JSON', 'data is not JSON')
    writer = _SETTINGS_WRITERS.get(section)
    channel = None if writer else owner_channels.get(section)
    if writer:
        refusal = writer(settings, patch)
        if refusal is not None:
            return refusal
    elif channel:
        _save_owner_channel_settings(settings, patch, channel)
    else:
        return _settings_refusal('section không hợp lệ', 'invalid section')
    cfgmod.write_settings(settings)
    await _after_save(section, settings, patch, channel)
    return {'ok': True}
