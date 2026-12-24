"""Model lists, read live from each provider so a new model needs no Naota release.

One reader per provider turns that provider's list reply into plain model ids, or None, which
tells main.py to fall back to the catalog. Around the readers sit the pieces the Models page needs
when a list comes back empty: a sentence telling the owner what to fix, and the catalog kept in
settings.json for the day the network or a sign-in is down.

The list one card shows (`models_index`, with its in-memory cache) lives here too. main.py
re-exports it as `provider_models_index`, and the reader it calls goes through
`ModelIndexDeps`, because tests replace `_fetch_provider_models` on main.

Routes: GET /openrouter/models and GET /provider/models.
"""

import asyncio
import re
import sys
import time
from collections.abc import Awaitable, Callable
from typing import NamedTuple

from fastapi import APIRouter, Query

import adv_keys          # gateway cards: Advanced API key (OpenAI route) and Claude Compatible
import antigravity_cli   # `agy models`
import claude_cli        # catalog built into the `claude` binary
import claude_models     # /v1/models of the Anthropic API, asked with a key when there is one
import config
import engine
import grok_cli          # `grok models`
import localefmt         # picks the Vietnamese or English sentence for the device
import muse
import ollama_local      # Ollama on the owner's own machine
import openai_oauth      # the ChatGPT plan, whose list comes from Codex
import plan_accounts     # which account of a plan card a run would use now
import secret_redact     # keeps keys out of the error text the page shows

router = APIRouter()


class ProviderModelsDeps(NamedTuple):
    """Helpers that still live in main.py, each looked up there when called."""

    provider_def: Callable[[str], dict | None]
    card_label: Callable[[dict], str]
    merge_unique: Callable[..., list]
    models_index: Callable[..., Awaitable[dict]]
    find_codex_cli: Callable[[], str | None]


_deps: ProviderModelsDeps | None = None

# OpenAI and Gemini lists are cut down by what a model is FOR (embeddings, speech, images...),
# never by a list of familiar name prefixes. Such an allow-list once hid every newly named family
# from the picker without a word (the Fable 5.1 lesson). Purpose words stay the same from one model
# release to the next, so this rule does not go stale.
OPENAI_NON_CHAT_WORDS = (
    'embed', 'whisper', 'tts', 'dall-e', 'moderation', 'image',
    'audio', 'realtime', 'transcribe', 'sora', 'davinci', 'babbage',
)
# Gemini says itself which models generate content (`supportedGenerationMethods`). These words only
# catch the few that claim generateContent and still cannot hold a chat.
GEMINI_NON_CHAT_WORDS = ('embed', 'aqa', 'imagen', 'veo', 'tts')
# Groq serves speech-to-text, guard and embedding models from its chat endpoint as well.
_GROQ_NON_CHAT_WORDS = ('whisper', 'tts', 'guard', 'embed')

# How long main.py trusts a list it already read.
MODEL_LIST_TTL_S = 600

# Requests for a list wait this long, except OpenRouter's public list, which is quick.
_LIST_TIMEOUT_S = 20
_OPENROUTER_TIMEOUT_S = 15
_OPENROUTER_URL = 'https://openrouter.ai/api/v1/models'
_OPENROUTER_TTL_S = 3600
_openrouter_cache = {'data': None, 'ts': 0.0}

# A base URL ending in a version segment such as /v1 or /v1beta.
_ENDS_IN_VERSION = re.compile(r'/v\d+[a-z0-9]*$', re.I)

# Catalogs of these cards keep every model: a proxy may offer more than any cap would allow.
_UNCAPPED_CATALOGS = ('openai-compat', 'anthropic-compat')
_CATALOG_CAP = 50


class NoModelListError(Exception):
    """A gateway replied but gave no model list. The message is the short reason for the owner."""


def _http(timeout):
    """An httpx client. httpx is imported on first use so that importing main stays light."""
    import httpx

    return httpx.AsyncClient(timeout=timeout)


def chat_capable(ids, banned_words):
    """Keep the ids that can chat: none of `banned_words` inside, case ignored. Empty ids go too."""
    kept = []
    for model_id in ids:
        if model_id and not any(word in model_id.lower() for word in banned_words):
            kept.append(model_id)
    return kept


def _list_rows(body):
    """The rows of a list reply: under "data", under "models", or the reply itself."""
    if not isinstance(body, dict):
        return body
    data = body.get('data')
    return data if isinstance(data, list) else body.get('models')


def _row_id(row) -> str:
    """The id of one row of a list reply, whatever shape the gateway chose for it."""
    if isinstance(row, dict):
        row = row.get('id') or row.get('name') or row.get('model')
    # Google's OpenAI-style endpoint names every model "models/<id>".
    return str(row or '').strip().removeprefix('models/')


def model_ids(body) -> list:
    """Model ids from a gateway's list reply, kept in its order, each one once.

    Gateways wrap the list in different ways: OpenAI sends {"data": [...]}, some proxies a bare
    list, others {"models": [...]}. A row can be {"id"}, {"name"}, {"model"} or a plain string.
    Reading just one of those shapes once left the picker empty although the gateway had sent
    every model it had."""
    rows = _list_rows(body)
    if not isinstance(rows, list):
        return []
    named = (_row_id(row) for row in rows)
    return list(dict.fromkeys(model_id for model_id in named if model_id))


def openai_list_urls(base: str) -> list:
    """Where an OpenAI-style model list may live: pairs of (list URL, API base it implies).

    {base}/models is tried first. Owners often type a base with no version
    ("https://api.example.com"); for such a base {base}/v1/models is tried next, and a list found
    there means the API itself lives under /v1."""
    root = (base or '').rstrip('/')
    places = [(f'{root}/models', root)]
    if root and not _ENDS_IN_VERSION.search(root):
        places.append((f'{root}/v1/models', f'{root}/v1'))
    return places


def _note_reason(outcome: dict, text: str) -> None:
    # Only the first problem met is reported; a later attempt must not hide it.
    outcome['why'] = outcome['why'] or text


async def _ask_list_place(client, url: str, api_base: str, headers: dict, outcome: dict) -> bool:
    """Ask one place for the list and record the answer in `outcome`.

    True means stop: a list was found, the host is down, or the key was refused (it is never
    offered to the next place). False means the next place is worth a try."""
    try:
        reply = await client.get(url, headers=headers)
    except Exception as exc:  # noqa: BLE001 - any network failure is reported the same way
        # The host itself did not answer, so another path on it would not either.
        _note_reason(outcome, type(exc).__name__)
        return True
    status = reply.status_code
    if status in (401, 403):
        outcome.update(status=status, why=f'HTTP {status}')
        return True
    outcome['status'] = outcome['status'] or status
    if status != 200:
        _note_reason(outcome, f'HTTP {status}')
        return False
    try:
        found = model_ids(reply.json())
    except Exception:  # noqa: BLE001 - a body that is not JSON holds no list
        found = []
    if not found:
        _note_reason(outcome, localefmt.chu('không có danh sách model', 'no model list'))
        return False
    outcome.update(ids=found, base=api_base, why='')
    return True


async def openai_list_models(base: str, key: str, timeout: float = 20) -> dict:
    """Ask an OpenAI-style gateway for its models.

    Returns {"ids", "base", "status", "why"}. `base` is where the list really was (it differs
    from the given base when only {base}/v1/models answered). `status` is the HTTP status of the
    first reply that came back, 0 when nothing did. `why` is a short reason for the owner when no
    ids were found."""
    outcome = {'ids': [], 'base': base, 'status': 0, 'why': ''}
    headers = {'Authorization': f"Bearer {key or 'none'}"}
    async with _http(timeout) as client:
        for url, api_base in openai_list_urls(base):
            if await _ask_list_place(client, url, api_base, headers, outcome):
                break
    return outcome


def _move_gateway_to(prov: str, old_base: str, new_base: str) -> None:
    """Give a gateway saved without its version the address where its list was found.

    Gateways connected before Naota checked addresses can lack the /v1, and chat has to go where
    the list was. Only a gateway with no saved models is changed: one that passed the connect
    check already has the right address."""
    with config._SETTINGS_LOCK:
        stored = config.read_settings()
        model_cfg = stored.setdefault('model', {})
        candidates = adv_keys.gateways(model_cfg, prov)
        gateway = next((gw for gw in candidates if gw['base'] == old_base and not gw['models']), None)
        if gateway is None:
            return
        listed = model_cfg.get(adv_keys.field(prov))
        if isinstance(listed, list) and listed:
            adv_keys.update(model_cfg, prov, gateway['id'], base=new_base, key=gateway['key'])
        else:
            # One gateway still stored in the three old fields, never turned into a list.
            model_cfg[adv_keys._SPEC[prov]['legacy'] + '_base'] = new_base
        config.write_settings(stored)


async def _advanced_gateway_models(m):
    """Models of the OpenAI-style gateway in use, as (ids or None, reason).

    Names saved with the gateway come first (typed by the owner, or listed when it was
    connected), then what it lists today. When names are saved, an empty live list is fine."""
    gateway_url = engine.openai_compat_base()
    if not gateway_url:
        return None, ''
    in_use = next((gw for gw in adv_keys.gateways(m, adv_keys.OPENAI) if gw['base'] == gateway_url), None)
    saved = list(in_use['models']) if in_use else []
    key = (m.get('openai_compat_key') or '').strip() or 'none'
    listing = await openai_list_models(gateway_url, key)
    if listing['ids'] and not saved and listing['base'] != gateway_url:
        _move_gateway_to(adv_keys.OPENAI, gateway_url, listing['base'])
    merged = _deps.merge_unique(saved, sorted(listing['ids']))
    return merged or None, listing['why']


def _typed_compatible_names(m) -> list:
    """Model names the owner typed for the Anthropic-compatible gateway, blanks left out."""
    stripped = (str(raw).strip() for raw in m.get('anthropic_compat_models') or [])
    return [name for name in stripped if name]


async def _claude_compatible_models(m, base=None, key=None):
    """Models of an Anthropic-compatible gateway: the typed names, then whatever /v1/models lists.

    Many such gateways have no /v1/models at all (DeepSeek's and Kimi's "anthropic" endpoints,
    most resellers). A failed list is therefore an error only when nothing was typed. None means
    that no model is known at all."""
    typed = _typed_compatible_names(m)
    gateway_url = engine.anthropic_compat_base() if base is None else base
    if not gateway_url:
        return None
    if key is None:
        key = (m.get('anthropic_compat_key') or '').strip() or 'none'
    listed = []
    try:
        async with _http(_LIST_TIMEOUT_S) as client:
            sent = engine.anthropic_headers(key, compat=True)
            reply = await client.get(gateway_url + '/v1/models', headers=sent)
        if reply.status_code == 200:
            try:
                listed = model_ids(reply.json())
            except Exception:  # noqa: BLE001 - a web page where the list should be is no list
                listed = []
        elif not typed:
            reply.raise_for_status()
    except Exception:  # noqa: BLE001 - typed names are enough to carry on without the list
        if not typed:
            raise
    return _deps.merge_unique(typed, listed) or None


def is_web_page(r) -> bool:
    """True when an HTTP reply is a web page (the gateway's own site) instead of its API."""
    try:
        content_type = (getattr(r, 'headers', None) or {}).get('content-type') or ''
        if 'html' in str(content_type).lower():
            return True
        body = str(getattr(r, 'text', '') or '')
        return body.lstrip().startswith('<')
    except Exception:  # noqa: BLE001 - when it cannot be told, the old rule (a 200 is fine) holds
        return False


async def _get_listing(url: str, **request):
    """GET a provider's list URL and return the JSON body. HTTP errors are raised."""
    async with _http(_LIST_TIMEOUT_S) as client:
        reply = await client.get(url, **request)
        reply.raise_for_status()
        return reply.json()


def _bearer(key) -> dict:
    return {'Authorization': f'Bearer {key}'}


def _data_ids(body) -> list:
    """The non-empty "id" of each row under "data"."""
    return [row.get('id') for row in body.get('data', []) if row.get('id')]


async def openrouter_models_index():
    """OpenRouter's public model list (it needs no key), remembered for an hour.

    Serves GET /openrouter/models and the OpenRouter reader below."""
    asked_at = time.time()
    remembered = _openrouter_cache['data']
    if remembered and asked_at - _openrouter_cache['ts'] < _OPENROUTER_TTL_S:
        return {'models': remembered, 'cached': True}
    try:
        async with _http(_OPENROUTER_TIMEOUT_S) as client:
            reply = await client.get(_OPENROUTER_URL)
            reply.raise_for_status()
            rows = reply.json().get('data', [])
        entries = [
            {'id': row.get('id'), 'name': row.get('name') or row.get('id')}
            for row in rows if row.get('id')
        ]
        entries.sort(key=lambda entry: entry['name'].lower())
        _openrouter_cache.update(data=entries, ts=asked_at)
        return {'models': entries}
    except Exception as exc:  # noqa: BLE001 - the picker shows the reason and stays usable
        return {'models': [], 'error': f'{type(exc).__name__}: {exc}'}


@router.get('/openrouter/models')
async def openrouter_models():
    return await openrouter_models_index()


def _needs_key(field: str, read):
    """Wrap a reader that cannot run without an API key: the wrapped one answers None (use the
    catalog) while settings hold no `field`, and otherwise hands the key to `read`."""
    async def reader(mcfg):
        api_key = mcfg.get(field)
        return await read(api_key) if api_key else None

    return reader


async def _read_openai(api_key):
    body = await _get_listing('https://api.openai.com/v1/models', headers=_bearer(api_key))
    # Filtered by purpose words (OPENAI_NON_CHAT_WORDS). An allow-list of gpt/o1/o3/o4/chatgpt
    # prefixes used to drop any OpenAI family with another name.
    return chat_capable(sorted(_data_ids(body)), OPENAI_NON_CHAT_WORDS) or None


async def _read_anthropic_api(api_key):
    headers = {'x-api-key': api_key, 'anthropic-version': '2023-06-01'}
    body = await _get_listing('https://api.anthropic.com/v1/models', headers=headers)
    return _data_ids(body) or None


async def _read_gemini(api_key):
    url = 'https://generativelanguage.googleapis.com/v1beta/models'
    # In a header, never in the address: httpx copies the address into the text of an HTTP error.
    body = await _get_listing(url, headers={'x-goog-api-key': api_key})
    # Rows are named "models/gemini-2.5-flash" and the last part is the id. Google's own
    # `supportedGenerationMethods` decides what can generate; also demanding a "gemini" prefix only
    # hid other families a key can reach (gemma, learnlm, or whatever comes next).
    generating = [
        (row.get('name') or '').split('/')[-1]
        for row in body.get('models', [])
        if 'generateContent' in (row.get('supportedGenerationMethods') or [])
    ]
    return sorted(chat_capable(generating, GEMINI_NON_CHAT_WORDS)) or None


async def _read_groq(api_key):
    body = await _get_listing('https://api.groq.com/openai/v1/models', headers=_bearer(api_key))
    # Filtered like OpenAI's list, by what each model is for.
    chat_ids = chat_capable(_data_ids(body), _GROQ_NON_CHAT_WORDS)
    return sorted(chat_ids) or None


async def _read_deepseek(api_key):
    body = await _get_listing(engine.DEEPSEEK_MODELS_URL, headers=_bearer(api_key))
    rows = body.get('data') or []
    return sorted(row.get('id') for row in rows if isinstance(row, dict) and row.get('id')) or None


async def _read_advanced_gateway(m):
    found, reason = await _advanced_gateway_models(m)
    if reason and not found:
        raise NoModelListError(reason)
    return found


async def _read_claude_compatible(m):
    return await _claude_compatible_models(m)


async def read_muse_models(m):
    # The gateway's /v1/models, its default model first; only the default when that list fails.
    if muse.connected(m):
        return await asyncio.to_thread(muse.models, m)
    return [muse.MODEL]


async def _ollama_v1_ids(client, headers) -> list:
    """Ids from Ollama's OpenAI-style /v1/models; [] when that path fails or lists nothing."""
    try:
        reply = await client.get(engine.OLLAMA_BASE + '/v1/models', headers=headers)
        reply.raise_for_status()
        return sorted(row.get('id') for row in (reply.json().get('data') or []) if row.get('id'))
    except Exception:  # noqa: BLE001 - /api/tags is still to be tried
        return []


async def _read_ollama_cloud(api_key):
    # Ollama answers both the OpenAI-style /v1/models and its own /api/tags, and its docs do not
    # say which one Cloud prefers. The standard path goes first. Only an error of the fallback is
    # raised, because that is the one worth showing; one extra request is cheaper than "no models
    # yet" on a key that works.
    headers = _bearer(api_key)
    async with _http(_LIST_TIMEOUT_S) as client:
        standard = await _ollama_v1_ids(client, headers)
        if standard:
            return standard
        reply = await client.get(engine.OLLAMA_BASE + '/api/tags', headers=headers)
        reply.raise_for_status()
        tags = reply.json().get('models', [])
    # `name` carries the tag too (gpt-oss:120b-cloud), which is exactly what a chat must send.
    return sorted(row.get('name') for row in tags if row.get('name')) or None


async def _read_ollama_local(m):
    # Seen for real: Ollama was connected and the Local tab listed every model, yet the main
    # picker said "not connected or no models", because no reader existed for this provider and
    # no catalog had ever been stored for it.
    endpoint = (m.get('ollama_local_endpoint') or '').strip()
    if not endpoint:
        return None
    probe = await ollama_local.probe(endpoint, (m.get('ollama_local_key') or '').strip())
    if not probe['reachable']:
        return None
    names = sorted((row.get('name') or row.get('model') or '') for row in probe['models'])
    # An embedding model cannot chat. Offering one would fail the first turn with no reason given.
    return [name for name in names if name and 'embed' not in name.lower()] or None


async def _read_codex(m):
    # The Codex app-server is a blocking subprocess, so its catalog loads in a worker thread. It is
    # asked for the account a Codex run would use now, not always account 1.
    account = plan_accounts.current(m, 'openai-oauth')
    return await asyncio.to_thread(openai_oauth.list_models, account)


async def _read_grok(m):
    # May start `grok --help` to probe flags, then `grok models`: seconds, so a worker thread.
    return await asyncio.to_thread(grok_cli.list_models)


async def _read_antigravity(m):
    # `agy models` is the only source; no hand-kept table backs it up. It starts a process.
    return await asyncio.to_thread(antigravity_models, m)


async def _read_claude_cli(m):
    # Two sources, the official one first:
    #   1. /v1/models with the machine's `anthropic_api_key`, when it has one.
    #   2. The catalog built into the `claude` binary. It needs no key and nobody's credentials,
    #      and it moves with Claude Code itself. It replaced a borrowed OAuth token: without it a
    #      subscription had no live source, and a machine that once stored an old catalog never
    #      saw a new model again, not even after a Naota upgrade.
    from_api = await claude_models.fetch_models(m.get('anthropic_api_key') or '')
    if from_api:
        return from_api
    # The first scan of the ~200 MB binary takes about 0.3 s (later ones go by mtime): a worker.
    from_binary = await asyncio.to_thread(claude_cli.list_models)
    if not from_binary:
        return None
    # The binary only knows models as recent as the installed Claude Code. Adding the ones this
    # Naota release ships lets a new model reach a machine whose CLI has not updated yet
    # (Fable 5.2, 2026-11-10).
    shipped = (_deps.provider_def('anthropic-cli') or {}).get('default_models')
    return claude_cli.merge_models(from_binary, shipped)


async def _read_openrouter(m):
    index = await openrouter_models_index()
    return [entry['id'] for entry in index.get('models', []) if entry.get('id')] or None


# Provider id -> its live reader. Muse is handled apart in main.py (_fetch_provider_models).
LIVE_READERS = {
    'openrouter': _read_openrouter,
    'openai': _needs_key('openai_api_key', _read_openai),
    'anthropic-api': _needs_key('anthropic_api_key', _read_anthropic_api),
    'gemini': _needs_key('gemini_api_key', _read_gemini),
    'groq': _needs_key('groq_api_key', _read_groq),
    'deepseek': _needs_key('deepseek_api_key', _read_deepseek),
    'openai-compat': _read_advanced_gateway,
    'anthropic-compat': _read_claude_compatible,
    'ollama': _needs_key('ollama_key', _read_ollama_cloud),
    'ollama-local': _read_ollama_local,
    'openai-oauth': _read_codex,
    'grok-cli': _read_grok,
    'antigravity-cli': _read_antigravity,
    'anthropic-cli': _read_claude_cli,
}


def antigravity_models(m: dict):
    """`agy models` for the Antigravity account a run would use now (not always account 1). Blocks."""
    account_env = plan_accounts.run_env(m, 'antigravity-cli')[1]
    if not account_env:
        return antigravity_cli.list_models()
    return antigravity_cli.list_models(account_env)


def remember_catalog(cfg, d, ids):
    """Save a list just read as the provider's catalog in settings.json.

    When the network fails later, or an OAuth token runs out, the fallback is then the newest list
    ever seen instead of the old aliases written into config.py."""
    catalog_key = d.get('catalog_key')
    if not catalog_key:
        return
    # OpenRouter lists hundreds of models, so a catalog holds 50 at most and settings.json stays
    # small. Custom endpoints keep them all: a card saying "50 models" would lie about a bigger proxy.
    kept = list(ids) if catalog_key in _UNCAPPED_CATALOGS else list(ids[:_CATALOG_CAP])
    known = ((cfg.get('model') or {}).get('catalog') or {}).get(catalog_key)
    if known == kept:
        return
    # `cfg` was read before the provider was asked, up to 20 seconds ago. Writing it back whole once
    # undid what was saved meanwhile (2026-11-13: a key connected during a list load vanished), so
    # only this one entry goes into the settings as they are now.
    try:
        with config._SETTINGS_LOCK:
            latest = config.read_settings()
            catalogs = latest.setdefault('model', {}).setdefault('catalog', {})
            if catalogs.get(catalog_key) != kept:
                catalogs[catalog_key] = kept
                config.write_settings(latest)
    except Exception as exc:  # noqa: BLE001 - a catalog that was not saved only costs freshness
        print(f'[models] could not save catalog {catalog_key}: {exc}', file=sys.stderr)


# The owner-facing sentences below, as (Vietnamese, English) pairs. localefmt.chu picks one at
# call time, because the language can differ from one device to the next.
_CHATGPT_SIGNED_OUT = (
    "Chưa kết nối ChatGPT (hoặc phiên đăng nhập đã hết hạn) - đăng nhập lại ở thẻ ChatGPT.",
    "ChatGPT is not connected (or the sign-in expired) - sign in again on the ChatGPT card.",
)
_CODEX_SILENT = (
    "Có Codex CLI nhưng nó chưa trả được danh sách model. Thường là bản Codex quá cũ: "
    "bấm Cập nhật Codex ngay trên thẻ này.",
    "Codex CLI is present but has not returned a model list yet. Usually Codex is too "
    "old: press Update Codex on this card.",
)
_CODEX_MISSING = (
    "Không thấy Codex CLI trên máy - danh sách model của gói ChatGPT do chính Codex cấp. "
    "Cài bằng `npm i -g @openai/codex` (macOS có thể dùng `brew install codex`) rồi bấm lại. "
    "Cài ở chỗ lạ thì trỏ thẳng bằng biến môi trường NAOTA_CODEX_BIN.",
    "Codex CLI was not found on this machine - the model list of the ChatGPT plan comes from "
    "Codex itself. Install it with `npm i -g @openai/codex` (on macOS you can use `brew "
    "install codex`), then click again. If it is installed somewhere unusual, point to it "
    "with the NAOTA_CODEX_BIN environment variable.",
)
_OLLAMA_CLOUD_DOWN = (
    "Không gọi được Ollama. Kiểm tra máy chủ Ollama còn chạy và key còn hạn.",
    "Could not reach Ollama. Check that the Ollama server is running and the key is "
    "still valid.",
)
_OLLAMA_LOCAL_UNSET = (
    "Chưa đặt địa chỉ Ollama - vào trang Chọn Models, tab Model trên máy để kết nối.",
    "No Ollama address set - go to the Models page, Local models tab, to connect.",
)
_OLLAMA_LOCAL_DOWN = (
    "Không gọi được Ollama ở địa chỉ đã lưu. Mở trang Chọn Models, tab Model trên máy để xem lỗi "
    "cụ thể.",
    "Could not reach Ollama at the saved address. Open the Models page, Local models tab, "
    "to see the exact error.",
)
_NO_API_KEY = ('Chưa có API key cho nhà cung cấp này.', 'No API key for this provider yet.')
# Gateway sentences are templates: {server}, {detail} (the cause in brackets) and {hint}, the
# words telling the owner where to edit the key.
_GATEWAY_EDIT_HINT = (
    "Mở trang Chọn Models, thẻ {card}, bấm dấu ba chấm cạnh key rồi chọn Sửa tên, địa chỉ hay key",
    "Open the Models page, {card} card, press the three dots next to the key and choose Edit name, address or key",
)
_GATEWAY_KEY_REFUSED = (
    "{server} từ chối API key{detail}. {hint}, dán lại key.",
    "{server} refused the API key{detail}. {hint}, then paste the key again.",
)
_GATEWAY_NO_LIST_OPENAI = (
    "{server} không trả danh sách model{detail}. {hint}: kiểm tra Base URL đã "
    "tính tới /v1 chưa, hoặc gõ tên model bên bán đưa.",
    "{server} did not return a model list{detail}. {hint}: check that the Base "
    "URL goes up to /v1, or type the model name the seller gave you.",
)
_GATEWAY_NO_LIST = (
    "{server} không trả danh sách model{detail}. {hint}, gõ tên model bên bán đưa.",
    "{server} did not return a model list{detail}. {hint}, then type the model "
    "name the seller gave you.",
)


def _say(pair, **fields) -> str:
    """The sentence of `pair` in the device's language, with any {fields} filled in."""
    vi_text, en_text = pair
    if fields:
        vi_text, en_text = vi_text.format(**fields), en_text.format(**fields)
    return localefmt.chu(vi_text, en_text)


def _why_no_codex_models(m: dict) -> str:
    """Why the ChatGPT card lists no models. The card has no built-in catalog (Codex owns the
    list and Naota pins no version), so right after sign-in an empty list looks like a failed
    sign-in unless the card names what is really missing."""
    # The sign-in that matters is the one of the account the list was read from.
    account = plan_accounts.current(m, 'openai-oauth')
    creds = openai_oauth.valid_creds_for(account) or {}
    if not creds.get('access_token'):
        return _say(_CHATGPT_SIGNED_OUT)
    if _deps.find_codex_cli():
        # Most often Codex is only out of date, and the card has its own update button for that
        # (codex_update).
        return _say(_CODEX_SILENT)
    return _say(_CODEX_MISSING)


def _why_no_gateway_models(provider: str, card: str, m: dict, cause: str) -> str:
    """Why an Advanced API key or Claude Compatible card has no models, put as the next step."""
    base_url = gateway_base(m, provider).strip()
    if not base_url:
        return localefmt.chu(f'Chưa đặt Base URL cho {card}.', f'No Base URL set for {card}.')
    fields = {
        'server': adv_keys.host(base_url),
        'detail': f' ({cause})' if cause else '',
        'hint': _say(_GATEWAY_EDIT_HINT, card=card),
    }
    if cause in ('HTTP 401', 'HTTP 403'):
        template = _GATEWAY_KEY_REFUSED
    elif provider == adv_keys.OPENAI:
        template = _GATEWAY_NO_LIST_OPENAI
    else:
        template = _GATEWAY_NO_LIST
    return _say(template, **fields)


def _why_no_cloud_ollama(m: dict) -> str:
    return _say(_OLLAMA_CLOUD_DOWN)


def _why_no_local_ollama(m: dict) -> str:
    if (m.get('ollama_local_endpoint') or '').strip():
        return _say(_OLLAMA_LOCAL_DOWN)
    return _say(_OLLAMA_LOCAL_UNSET)


# Providers whose empty list has a reason of its own, whatever their card says.
_OWN_REASONS = {
    'openai-oauth': _why_no_codex_models,
    'ollama': _why_no_cloud_ollama,
    'ollama-local': _why_no_local_ollama,
}


def why_no_models(provider: str, m: dict, cause: str = '') -> str:
    """A sentence for the owner (not the log) on why this provider listed no models; "" when
    there is nothing useful to say.

    Most readers fail quietly and return None. Without this the page could only say "no models",
    which is true and helps nobody."""
    own_reason = _OWN_REASONS.get(provider)
    if own_reason is not None:
        return own_reason(m)
    card = _deps.provider_def(provider) or {}
    if provider in adv_keys.PROVIDERS:
        return _why_no_gateway_models(provider, _deps.card_label(card), m, cause)
    key_field = card.get('key_field')
    if key_field and not m.get(key_field):
        return _say(_NO_API_KEY)
    return ''


def gateway_base(mcfg, provider) -> str:
    """The Base URL saved in the old single field of a gateway card ("" when unset)."""
    return mcfg.get(adv_keys._SPEC[provider]['legacy'] + '_base') or ''


# ---- The model list one card shows (GET /provider/models, Telegram's model menu) ----

# provider -> {'ids': [...], 'ts': float, 'account': str}. main.py re-exports this very dict as
# _PROV_MODELS_CACHE, and the Models page and tests clear entries there.
MODELS_CACHE = {}


class ModelIndexDeps(NamedTuple):
    """The reader `models_index` calls; main.py's `_fetch_provider_models`, which tests replace."""

    fetch_models: Callable[[str, dict], Awaitable[list | None]]


_index_deps: ModelIndexDeps | None = None


def configure_index(deps: ModelIndexDeps) -> None:
    """Called once by main.py, after the register call above it."""
    global _index_deps
    _index_deps = deps


async def fetch_provider_models(provider, m):
    """Ids read live from the provider's API, or None: the caller then shows the catalog."""
    if provider == muse.PROVIDER:
        return await read_muse_models(m)
    reader = LIVE_READERS.get(provider)
    return None if reader is None else await reader(m)


def merge_in_order(*lists):
    """One list from several: empty items and repeats dropped, first appearance wins."""
    seen = {}
    for part in lists:
        for item in part or []:
            if item:
                seen.setdefault(item, None)
    return list(seen)


def _plan_account(mcfg, provider) -> str:
    """The plan account whose list this is. The ChatGPT and Antigravity lists belong to one
    account each, so a list read under another account is not reused after the owner switches
    or an account rests out of quota. Every other provider answers ''."""
    if provider in ('openai-oauth', 'antigravity-cli'):
        return plan_accounts.current(mcfg, provider)
    return ''


def _fresh_cache(provider, account, now):
    """The cached ids when they are recent, not empty and read under the same account."""
    entry = MODELS_CACHE.get(provider)
    if not entry or now - entry['ts'] >= MODEL_LIST_TTL_S or not entry.get('ids'):
        return None
    return entry['ids'] if entry.get('account', '') == account else None


async def _read_live(provider, mcfg):
    """(ids, failure, cause): the ids or None, the raw error text, and the short reason."""
    try:
        return await _index_deps.fetch_models(provider, mcfg), None, ''
    except NoModelListError as exc:
        return None, None, str(exc)
    except Exception as exc:
        code = getattr(getattr(exc, 'response', None), 'status_code', 0)
        said = secret_redact.without_settings_keys(f'{type(exc).__name__}: {exc}', mcfg)
        return None, said, f'HTTP {code}' if code else type(exc).__name__


async def models_index(provider: str, refresh: bool = False) -> dict:
    """The body of GET /provider/models, which Telegram's model menu reads as well."""
    cfg = config.read_settings()
    mcfg = cfg.get('model', {})
    card = _deps.provider_def(provider) or {}
    saved = (mcfg.get('catalog', {}) or {}).get(card.get('catalog_key', '')) or []
    # The fallback JOINS the shipped defaults with the remembered catalog. `remember_catalog`
    # stores the live list in settings.json, where config._deep_merge replaces lists instead of
    # joining them; letting the stored list win kept a model added to config.py away from that
    # owner for good ("upgraded Naota, still no new model"). A retired model left in costs one
    # wrong pick at worst, a new one that never shows needs settings.json edited by hand.
    fallback = merge_in_order(card.get('default_models', []), saved)
    now = time.time()
    account = _plan_account(mcfg, provider)
    if not refresh:
        cached = _fresh_cache(provider, account, now)
        if cached:
            return {'models': cached, 'live': True, 'cached': True}

    gateway = provider in adv_keys.PROVIDERS
    asked_base = gateway_base(mcfg, provider) if gateway else ''
    ids, failure, cause = await _read_live(provider, mcfg)

    def keep(listed):
        MODELS_CACHE[provider] = {'ids': listed, 'ts': now, 'account': account}
        remember_catalog(cfg, card, listed)

    if not gateway:
        if not ids:
            return {'models': fallback, 'live': False,
                    'error': failure or why_no_models(provider, mcfg)}
        keep(ids)
        return {'models': ids, 'live': True}
    # A gateway card always explains itself in a sentence saying what to do; a raw exception
    # tells the person choosing a model nothing. The card may also have moved to another gateway
    # while this one answered (key added, removed or rotated), and then the list must not be
    # stored under the new gateway's name.
    latest = config.read_settings().get('model', {})
    asked = {asked_base, *(base for _url, base in openai_list_urls(asked_base))}
    if ids and gateway_base(latest, provider) in asked:
        keep(ids)
    if ids:
        return {'models': ids, 'live': True}
    return {'models': fallback, 'live': False, 'error': why_no_models(provider, latest, cause)}


@router.get('/provider/models')
async def provider_models(provider: str = Query(...), refresh: bool = Query(False)):
    """Live models of one provider; ``refresh=1`` skips the cache so the picker asks Codex right away."""
    return await _deps.models_index(provider, refresh=refresh)


def register(app, deps: ProviderModelsDeps) -> None:
    """Keep the helpers main.py lends and mount both model-list routes."""
    global _deps
    _deps = deps
    app.include_router(router)
