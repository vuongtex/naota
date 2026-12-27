"""The provider cards of the Models page and the model settings built on them.

`PROVIDER_DEFS` lists every brain Naota can run on, in the order the cards are drawn. Around
it: which cards count as signed in (`_providers_view`), the usage order of the cards
(`_routing_*`), MAIN and its legacy mirror fields (`_set_main_model`), and the hooks that hand
background work to the side model (`_aux_swap`, `_side_work_paused`).

main.py imports every name back under its old name; tests replace some of them on main, so
calls between them go through `ProviderCardsDeps` instead of straight to the function here."""

import sys
from collections.abc import Callable
from typing import Any, NamedTuple

import adv_keys
import antigravity_cli
import aux_engine
import claude_auth
import claude_setup_token
import cli_autoinstall
import deploy_info
import grok_cli
import localefmt
import routing_book
import muse
import plan_limits
import usage_glue
from claude_cli import find_codex_cli
from telegram_bot import parse_chat_ids as tg_parse_ids


class ProviderCardsDeps(NamedTuple):
    """Names that live in main.py (or that tests swap there), read at call time."""

    providers_view: Callable[[dict], list]
    routing_connected_ids: Callable[[dict], list]
    set_main_model: Callable[..., None]
    find_claude_cli: Callable[[], Any]
    write_codex_profile: Callable[..., Any]
    agent_providers: Callable[[], tuple]
    telegram_sessions: Callable[[], dict]


_wiring: dict = {}


def configure(deps: ProviderCardsDeps) -> None:
    _wiring['deps'] = deps


def _main() -> ProviderCardsDeps:
    return _wiring['deps']


def find_claude_cli():
    return _main().find_claude_cli()


def _write_codex_profile(*args, **kwargs):
    return _main().write_codex_profile(*args, **kwargs)


# ---- The cards ----------------------------------------------------------------------------------
# Every provider gets the same Naota toolkit (hub MCP, brain file tools, skills). They differ in
# the road a turn takes and in whether machine commands are allowed:
#   kind "cli"    plan binaries (Claude Code, Grok Build, Antigravity): native MCP plus a shell
#   kind "oauth"  ChatGPT through Codex: native MCP, Codex's own MCP store, a shell
#   kind "api"    key-based endpoints: MCP through the hub in the tool loop (_api_stream_mcp)
# `kind` names a capability, not a vendor. Code asking "plan brain with real tools?" checks
# `kind in ("cli", "oauth")` (fast path, context budget, plan labels); code that wants one
# exact engine compares the provider id, as the chat branch does for openai-oauth.
def _provider_card(pid, label, kind, key_field=None, catalog_key=None, models=()):
    """One row of PROVIDER_DEFS.

    The catalog key is the provider id unless given; `models` is the list used offline."""
    card = dict(id=pid, label=label, kind=kind, key_field=key_field)
    card.update(catalog_key=catalog_key or pid, default_models=list(models))
    return card


# The newest Claude ids. The plan card lists them after its aliases, the API card on their own.
_CLAUDE_FULL_IDS = (
    'claude-fable-5-2', 'claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5',
    'claude-fable-5-1', 'claude-opus-5', 'claude-sonnet-5',
    'claude-opus-4-8', 'claude-sonnet-4-6', 'claude-haiku-4-5',
)

# Cards appear on the Models page in this order.
PROVIDER_DEFS = [
    # Claude Code. The list only matters when the `claude` binary's catalog cannot be read and
    # no API key is set: aliases first (each follows the newest model of its line), then full
    # ids, so `_claude_api_model` can turn an alias into a real name.
    _provider_card("anthropic-cli", "Claude Code", "cli", catalog_key='claude',
                   models=('fable', 'opus', 'sonnet', 'haiku') + _CLAUDE_FULL_IDS),
    # ChatGPT plan: model/list of the Codex app-server is the truth, nothing is pinned here.
    _provider_card('openai-oauth', 'OpenAI OAuth (ChatGPT)', 'oauth'),
    # Grok Build uses an existing SuperGrok / X Premium+ plan and signs in from the dashboard,
    # a VPS included (`grok login --device-auth` prints a link and a code), so its card has a
    # real sign-in button. Antigravity replaces the retired Gemini CLI and offers the
    # Antigravity IDE lineup, Claude among it. Both lists are empty on purpose: the CLI is asked
    # through /provider/models, as a copied table of model names goes stale unnoticed.
    _provider_card("grok-cli", 'xAI Grok Build CLI', 'cli'),
    _provider_card("antigravity-cli", 'Google Antigravity CLI', 'cli'),
    _provider_card('openrouter', 'OpenRouter', 'api', 'openrouter_key',
                   models=('openai/gpt-4o-mini',)),
    _provider_card('anthropic-api', 'Anthropic (API)', 'api', 'anthropic_api_key',
                   models=_CLAUDE_FULL_IDS),
    _provider_card('openai', 'OpenAI (ChatGPT API)', 'api', 'openai_api_key',
                   models=('gpt-4o', 'gpt-4o-mini', 'o3-mini')),
    _provider_card('gemini', 'Google Gemini (API)', 'api', 'gemini_api_key',
                   models=('gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.0-flash')),
    _provider_card('groq', 'Groq (API)', 'api', 'groq_api_key',
                   models=('openai/gpt-oss-120b', 'qwen3-32b')),
    # Speaks the OpenAI API. This list is for offline use; /provider/models asks DeepSeek.
    _provider_card('deepseek', 'DeepSeek (API)', 'api', 'deepseek_api_key',
                   models=('deepseek-flash', 'deepseek-v4-pro')),
    # Ollama Cloud. Its catalogue keeps changing, so the list comes from /provider/models.
    _provider_card('ollama', 'Ollama Cloud', 'api', 'ollama_key'),
    # Ollama on the owner's machine. It needs an address (`model.ollama_local_endpoint`)
    # rather than a key, and its card sits on the Local Model tab, not in the cloud grid.
    _provider_card('ollama-local', 'Ollama (Local)', 'api'),
    # Any OpenAI Chat Completions endpoint (LiteLLM, vLLM, key-rotating proxies). Address in
    # `model.openai_compat_base`, the key may be empty, models come live from {base}/models.
    _provider_card('openai-compat', 'OpenAI Compatible', 'api', 'openai_compat_key'),
    # Gateways that speak the Anthropic Messages API (Claude resellers, the "anthropic"
    # endpoints of DeepSeek, Kimi, MiniMax). Same code as anthropic-api, sent to
    # `model.anthropic_compat_base`. The list holds what /models returned or what the owner
    # typed, since many gateways have no /v1/models.
    _provider_card('anthropic-compat', 'Anthropic Compatible', 'api', 'anthropic_compat_key'),
    # Muse (Meta, muse.ai), connected by pasting an account cookie. Requests go through Muse
    # Gateway (server/muse.py), which holds the accounts; Naota keeps its address and admin key.
    _provider_card('muse', 'Muse', 'api', 'muse_key', models=(muse.MODEL,)),
]

_PROVIDER_KEY_FIELDS = tuple(c['key_field'] for c in PROVIDER_DEFS if c.get('key_field'))
# Cards reached through one endpoint, not an account: one key at most, never an account list.
_ROUTING_SINGLE_KEY = ('openai-compat', 'anthropic-compat', 'ollama-local', 'muse')
# Subscription plans. The quota belongs to the account, so the background order names each
# plan once (aux_engine applies the same rule).
_ROUTING_PLAN_PROVIDERS = ('anthropic-cli', 'openai-oauth', 'grok-cli', 'antigravity-cli')


def _card_label(p: dict) -> str:
    """Title of a card on the Models page.

    The Anthropic-compatible gateway reads "Claude Compatible"; every other card, the
    OpenAI-compatible one too, shows its own label."""
    if p.get('id') != adv_keys.ANTHROPIC:
        return p.get('label') or p.get('id') or ''
    return 'Claude Compatible'


def _provider_def(pid):
    return next((card for card in PROVIDER_DEFS if card['id'] == pid), None)


# ---- Usage order of the cards (routing_book.py) ----------------------------------------------------
def _routing_key_fields() -> dict:
    """Provider id -> legacy key field, for API cards that keep a list of keys."""
    return {card['id']: card['key_field'] for card in PROVIDER_DEFS
            if card.get('key_field') and card['id'] not in _ROUTING_SINGLE_KEY}


def _starting_model(card) -> str:
    # Plan and CLI cards keep the vendor default (""), OpenRouter its free auto-pick ("").
    if card['kind'] == 'api' and card['id'] != 'openrouter':
        return (card.get('default_models') or [''])[0]
    return ''


def _routing_defaults() -> dict:
    """The settings every card starts with (spec 2.4.2).

    An API card starts on the first model shipped for it. All start at
    routing_book.DEFAULT_LEVEL; a model without reasoning levels still runs as "off"."""
    defaults = {}
    for card in PROVIDER_DEFS:
        defaults[card['id']] = {"model": _starting_model(card),
                                "reasoning": routing_book.DEFAULT_LEVEL}
    return defaults


def _routing_connected_ids(cfg) -> list:
    """Ids of the signed-in cards in PROVIDER_DEFS order, by the flags the Models page shows.

    A plan card whose binary is not installed is left out: it could not run a turn."""
    try:
        cards = _main().providers_view(cfg)
    except Exception as exc:  # noqa: BLE001 - startup must survive a broken check
        print(f'[routing] connected providers: {type(exc).__name__}: {exc}', file=sys.stderr)
        return []
    return [c['id'] for c in cards if c.get('configured') and c.get('cli_found') is not False]


def _routing_order(mcfg, connected=None) -> list:
    """The cards a turn tries one after another until one can run.

    That is the saved order plus every card signed in after it was saved, exactly as the
    Models page draws it (`_routing_view`). The tail matters: with Claude Code and ChatGPT
    signed out and only Antigravity signed in, bots and background jobs never reached
    Antigravity, because only adding an API key grows the saved order and `agy` signs in
    outside Naota. Without a known signed-in list the saved order is used as it is."""
    return routing_book.cards(mcfg or {}, connected or None)


def _routing_telegram_chat_keys(cfg) -> list:
    """The owner's Telegram chats: the configured ids, then each chat the bot remembers.

    Chats of customer bots ("bot:..." or with an "@") are left out."""
    listed = [str(chat) for chat in tg_parse_ids((cfg.get('telegram') or {}).get('chat_id', ''))]
    for key in list(_main().telegram_sessions().keys()):
        key = str(key)
        if not key.startswith('bot:') and '@' not in key:
            listed.append(key)
    return listed


def _routing_migrate(cfg) -> bool:
    """Move old settings to the current routing layout once; True when cfg changed."""
    mcfg = cfg.setdefault('model', {})
    if routing_book.moved(mcfg):
        return False
    return routing_book.move_old(mcfg, signed_in=_main().routing_connected_ids(cfg),
                                 defaults=_routing_defaults(), key_fields=_routing_key_fields(),
                                 known_chats=_routing_telegram_chat_keys(cfg))


def _effective_main(cfg):
    """The MAIN model in force: `model.main`, or else one derived from the legacy engine field.

    The fallback keeps an older config without `main` on the right provider."""
    mcfg = cfg.get('model', {})
    picked = mcfg.get('main') or {}
    # A provider removed since then counts as unset. config fixes that on read already, but
    # cfg may also come from tests, dedicated bots or a hand edit; the default brain is better
    # than giving one vendor's model name to another vendor's engine and failing silently.
    if picked.get('provider') and _provider_def(picked['provider']):
        return {"provider": picked['provider'], "model": picked.get('model') or ''}
    engine = mcfg.get('engine')
    if engine in ('openrouter', 'anthropic-api'):
        field = 'openrouter_model' if engine == 'openrouter' else 'claude_model'
        return {"provider": engine, "model": mcfg.get(field) or ''}
    return {"provider": 'anthropic-cli', "model": mcfg.get('claude_model') or 'opus'}


# ---- What one card shows ----------------------------------------------------------------------------
def _card_signed_in(card, mcfg, oauth_on) -> bool:
    """Whether a card counts as connected. Never waits on a CLI."""
    pid = card['id']
    if card['kind'] == 'oauth':
        return oauth_on
    if pid == 'grok-cli':
        # ~/.grok/auth.json is an ordinary file (mode 0600), cheap to read.
        return bool(grok_cli.auth_status().get('connected'))
    if pid == 'antigravity-cli':
        # `agy` keeps its session in the OS keyring, so only the CLI knows. This runs inside the
        # async GET /settings handler, and an unsigned `agy` sits waiting on a keyboard menu:
        # asking it here once froze the whole dashboard. auth_status_nen answers from a cache
        # and refreshes it in a worker thread.
        return bool(antigravity_cli.auth_status_nen().get('connected'))
    if pid == 'ollama-local':
        # Connected means an address is saved; treating "no key field" as connected would list
        # an empty card.
        return bool((mcfg.get('ollama_local_endpoint') or '').strip())
    if pid in adv_keys.PROVIDERS:
        return bool(adv_keys.gateways(mcfg, pid))
    if pid == muse.PROVIDER:
        # An account was connected on this page and not disconnected since. `muse_key` proves
        # nothing: the admin key may come from the gateway's own config.json.
        return muse.connected(mcfg)
    field = card['key_field']
    return True if field is None else bool(mcfg.get(field))


def _install_hint(binary_found, install_cmd, env_name) -> dict:
    """The fields a plan card uses to say its binary is missing and how to install it."""
    return {"cli_found": bool(binary_found), "cai_lenh": install_cmd, "cli_env": env_name,
            "docker": deploy_info.deploy_mode() == "docker"}


def _grok_fields() -> dict:
    grok = grok_cli.auth_status()
    return {
        'cli_found': bool(grok_cli.find_grok_cli()),
        'auth_method': grok.get('method', ''),
        'account': grok.get('account', ''),
        "plan": plan_limits.ten_goi(grok.get("plan", ""), "grok"),
        'auth_error': grok.get('error', ''),
        'cai_lenh': grok_cli.lenh_cai(),
        'tu_cai': cli_autoinstall.state('grok'),   # the Docker image installs it at start
        'dang_nhap': grok_cli.login_huong_dan(),
        # The CLI owns ~/.grok/auth.json, but `grok logout` exists, so Disconnect stays.
        'auth_by_naota': False,
    }


def _antigravity_fields() -> dict:
    agy = antigravity_cli.auth_status_nen()   # the cached answer, see _card_signed_in
    return {
        'cli_found': bool(antigravity_cli.find_antigravity_cli()),
        'auth_method': agy.get('method', ''),
        'auth_error': agy.get('error', ''),
        'cai_lenh': antigravity_cli.lenh_cai(),
        'tu_cai': cli_autoinstall.state('agy'),
        # The token sits in the OS keyring, out of Naota's reach. Since 05/11/2026 Disconnect
        # runs the CLI's own sign-out where there is one, otherwise it turns the card off
        # inside Naota (`naota_off`).
        'auth_by_naota': False,
        'naota_off': bool(agy.get('naota_off')),
        # Sign-in happens in a terminal (antigravity_cli.login_huong_dan); the card shows how.
        'dang_nhap': antigravity_cli.login_huong_dan(),
    }


def _card_extras(item, card, cfg, mcfg, oauth) -> None:
    """Add the fields that only one provider has to `item`, in place."""
    pid = card['id']
    if card['kind'] == 'oauth':
        # naota-store's plan-name catalog names the plan code (no table in this code). Naota
        # runs the ChatGPT sign-in itself (device code into ~/.codex), so being connected does
        # not prove the `codex` binary exists: a new install once showed a green card while
        # every chat failed.
        item['account'] = oauth.get('account_id', '')
        item.update({"plan": plan_limits.ten_goi(oauth.get("plan", ""), "codex")})
        item.update(_install_hint(find_codex_cli(), "npm install -g @openai/codex", "NAOTA_CODEX_BIN"))
    if pid == muse.PROVIDER:
        # From a short-lived copy, never the network: this runs inside the request that draws
        # the page, which asks /provider/muse/status afterwards. muse_base is the address
        # saved here ("" means the default).
        item['muse'] = muse.cached_view(mcfg)
        item['muse_base'] = str(mcfg.get('muse_base') or '')
        item['muse_models'] = muse.typed_models(mcfg)
    if pid == 'grok-cli':
        item.update(_grok_fields())
    if pid == 'antigravity-cli':
        item.update(_antigravity_fields())
    if pid == 'anthropic-cli':
        # How the Claude Code plan signs in and whether it carries background work. Only the
        # server knows where the background model points, so the warning is made here.
        # auth_token describes the long-lived token without ever containing it.
        item.update({
            "auth_mode": claude_auth.che_do(cfg),
            'auth_api_key_set': bool(claude_auth.api_key(cfg)),
            'auth_token': claude_auth.token_info(cfg),
            'auth_token_auto': claude_setup_token.supported(),
            "auth_warning": claude_auth.canh_bao_neu_can(cfg),
        })
        # The same trap as Codex: without the `claude` binary the first chat turn dies.
        item.update(_install_hint(find_claude_cli(), "npm install -g @anthropic-ai/claude-code", "NAOTA_CLAUDE_BIN"))
        # The Docker image no longer carries Claude Code (Anthropic's terms do not allow passing it
        # on): docker/entrypoint.sh installs it at start, so the card reports that install, and
        # the manual command has to target a folder the server's user may write.
        item['tu_cai'] = cli_autoinstall.state('claude')
        item['tu_cai_ly_do'] = cli_autoinstall.reason('claude')
        item['tu_cai_nguon'] = cli_autoinstall.blocked_hosts('claude')
        item['tu_cai_cho_trong'] = cli_autoinstall.space('claude')
        if item.get('docker'):
            item['cai_lenh'] = 'npm install -g --prefix ~/.local @anthropic-ai/claude-code'


def _providers_view(cfg):
    mcfg = cfg.get('model', {})
    catalog = mcfg.get('catalog', {}) or {}
    main_provider = _effective_main(cfg).get('provider')
    oauth = mcfg.get('openai_oauth') or {}
    oauth_on = bool(oauth.get('access_token') or oauth.get('refresh_token'))
    runnable = _main().agent_providers()
    view = []
    for card in PROVIDER_DEFS:
        pid = card['id']
        item = {
            'id': pid,
            'kind': card['kind'],
            'label': _card_label(card),
            'needs_key': card['key_field'] is not None,
            'configured': _card_signed_in(card, mcfg, oauth_on),
            'models': catalog.get(card['catalog_key']) or card.get('default_models', []),
            'is_main': main_provider == pid,
            # The Studio page only offers providers an assistant can really run on
            # (AGENT_PROVIDERS), never a choice the server would silently turn into Claude.
            'agent_ok': pid in runnable,
        }
        _card_extras(item, card, cfg, mcfg, oauth)
        view.append(item)
    return view


# ---- MAIN and the per-channel pins ---------------------------------------------------------------------
def _set_telegram_model(cfg, provider, model):
    """Pin the model of the Telegram channel. MAIN and the legacy fields are left alone."""
    cfg['model']['telegram'] = dict(provider=provider, model=model or '')


def _tg_dat_model(cfg, provider, model, chat_key):
    """A model picked inside Telegram pins that one chat (spec 2.5).

    MAIN, the web and every other Telegram chat keep following MAIN."""
    routing_book.pin_chat(cfg['model'], chat_key, provider, model)


# Providers whose legacy `engine` value is their own id. The rest (Claude Code, and anything
# unknown) are stored as "cli".
_SAME_NAME_ENGINES = (
    "openrouter", "anthropic-api", "openai", "openai-oauth", "gemini", "antigravity-cli",
    "grok-cli", "groq", "deepseek", "ollama", "openai-compat", "anthropic-compat", "muse",
)


def _set_main_model(cfg, provider, model):
    """Make `provider`/`model` MAIN and keep the legacy fields in step.

    The older chat and Telegram code still reads engine, claude_model and openrouter_model."""
    mcfg = cfg['model']
    # Every change of MAIN passes here, so the usage log gets its milestone here: swapping the
    # brain is the sharpest bend in the token chart and needs a label a month later.
    was = mcfg.get('main') or {}
    if (was.get('provider'), was.get('model')) != (provider, model):
        old_name = f"{was.get('provider') or ''}/{was.get('model') or ''}"
        usage_glue.note_change("model", old_name, f'{provider}/{model}',
                               f'Đổi bộ não sang {model or provider}')
    # MAIN is the first card of the usage order: choosing a provider anywhere (composer chip,
    # Telegram fallbacks, disconnects) lifts its card to the top, the rest keep their order.
    routing_book.lift(mcfg, provider, model)
    mcfg['main'] = {'provider': provider, 'model': model}
    engine = provider if provider in _SAME_NAME_ENGINES else 'cli'
    mcfg['engine'] = engine
    if provider == 'openrouter':
        mcfg['openrouter_model'] = model
    elif engine == 'cli' or provider == 'anthropic-api':
        mcfg['claude_model'] = model


def _sync_legacy_engine(m) -> None:
    """Rewrite the legacy engine fields from MAIN after the order or MAIN's card changed."""
    current = m.get('main') or {}
    pid = current.get('provider')
    if pid and _provider_def(pid):
        _main().set_main_model({'model': m}, pid, current.get('model') or '')


def _routing_key_saved(m, key_field, label: str = '') -> None:
    """A key typed into a card's single key box becomes that card's first account.

    That covers connecting and changing the key. A card connected for the first time joins
    the end of the usage order (spec 2.1.5). `label` is the name typed beside the key on first
    connect, so the account is not left as a bare "Key 1"."""
    card = next((c for c in PROVIDER_DEFS if c.get('key_field') == key_field), None)
    if card is None:
        return
    pid = card['id']
    name = str(label or '').strip()[:60]
    if pid not in _ROUTING_SINGLE_KEY:
        key = m[key_field]
        first_key = not (m.get('accounts') or {}).get(pid)  # no list saved yet for this card
        accounts = routing_book.keys(m, pid, key_field)
        if not accounts:
            first = {'id': routing_book.new_id(), 'label': 'Key 1',
                     'enabled': True, 'key': key}
            accounts = [first]
        elif accounts[0]['key'] != key:
            accounts[0] = {**accounts[0], 'key': key, 'enabled': True}
        if name or (first_key and not accounts[0]['label']):
            accounts[0] = {**accounts[0], 'label': name or 'Key 1'}
        routing_book.save_keys(m, pid, accounts, key_field)
    routing_book.join(m, pid)


# ---- Background work on the side model -------------------------------------------------------------
def _aux_model(tag: str = ''):
    """The background model's name when the background provider is Claude, else "".

    "" keeps the CLI default. A non-Claude name is never a Claude alias, so handing it back
    would push it into the Claude engine; picking the right engine is _aux_swap's job. `tag`
    names the job, so an Automatic background model answers with the matching tier
    (aux_engine.tier_for_tag)."""
    spec = aux_engine.read_spec(tag=tag)
    return spec['model'] if aux_engine.is_claude(spec) else ''


def _aux_swap(cli, mode=None, tag=None):
    """Turn the Claude engine built for a background job into the chosen side model's engine.

    A missing or broken setting gives the same Claude engine back, so background work never
    dies on it."""
    return aux_engine.swap(cli, mode=mode, tag=tag, codex_profile=_write_codex_profile)


def _aux_swap_spec(cli, mode, tag, spec):
    """`_aux_swap` with the first link given: model and effort of the assistant the job runs as."""
    return aux_engine.swap(cli, mode=mode, tag=tag, spec=spec,
                           codex_profile=_write_codex_profile)


def _side_work_paused() -> str:
    """Why the work Naota starts by itself has to wait, or "" when it may run.

    That work is self-learning, next-message hints and auto-learning. It waits while the plan
    it would use has spent most of its 5-hour allowance (plan_limits.side_pause) and resumes
    by itself after the reset. Never raises."""
    try:
        spec = aux_engine.read_spec(tag='learn')
        state = plan_limits.side_pause(spec.get('provider'), model=str(spec.get('model') or ''))
    except Exception:   # noqa: BLE001 - a broken meter must not hold that work forever
        return ''
    if not state.get('paused'):
        return ''
    return localefmt.chu(
        'hạn mức 5 giờ của gói đã dùng {pct}%, việc Naota tự làm nghỉ tới lúc hạn mức mở lại',
        "the plan's 5-hour allowance is {pct}% used, Naota's own background work waits for the "
        'reset',
        pct=state.get('pct') or 0)
