"""Model cards that need their own wiring, and the token saving controls behind the Usage page.

Four groups of routes left main.py together because they share one theme, "how a turn reaches a
model and what it costs":

- `/provider/muse/*`: the Muse card. Muse Gateway (server/muse.py) owns the accounts and their
  cookies; these routes forward the owner's clicks to its admin API and remember in settings only
  whether the card is on plus, for a gateway living elsewhere, its address and admin key.
- `/provider/anthropic-compat/connect`: one Anthropic-compatible gateway, verified before saving.
- `/ollama-local/*`: an Ollama on the owner's own machine (machine specs, installed models,
  catalog, download stream, delete).
- `/runtime/*`: the saving levels, canary allocations, quota profiles, diagnostics and the two
  Phase 7 task endpoints.

Next to them sit the plain helpers that word quota errors and price saved tokens, which the chat
code in main.py imports back.

`quota_dominates`, the shortcut miss ranking and `_ctx_frame` live here too, imported back
into main.py under their old names. What stays in main.py on purpose: `_uoc_tinh_tiet_kiem`
and the `_GIA_INPUT_1M` price table, whose Vietnamese names tests read as written. The plan quota
event (`_subscription_limit_event`) is defined here; main imports it back and lends it to the
rest of this module through `RuntimePageDeps` like everything else main owns, as callables looked
up at call time, so a test that patches `main.<name>` still takes effect here.

Every write to settings goes through config (cfgmod) under its lock, and a user's choice of level
is stamped, so a Naota update never overrides it. The routes guarantee nothing about turns that
already ran: they only change what the next turn transmits.
"""

import asyncio
import contextlib
import itertools
import json
import sys
from datetime import datetime, timezone
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

import adv_keys
import config as cfgmod
import engine
import limit_learner
import localefmt
import model_limits
import model_routing
import muse
import ollama_catalog
import ollama_local
import quota_scheduler
import usage_saving
import usage_store


class RuntimePageDeps(NamedTuple):
    """What main.py lends this module. Objects come as zero-argument getters, functions as thin
    wrappers, so both are resolved in main's namespace on every call."""

    # live objects and tables owned by main
    context_runtime: Callable[[], Any]
    chat_runtime: Callable[[], Any]
    capability_registry: Callable[[], Any]
    models_cache: Callable[[], dict]
    provider_defs: Callable[[], list]
    limit_engine_provider: Callable[[], dict]
    engine_hint_by_provider: Callable[[], dict]
    input_price_table: Callable[[], dict]
    api_stream: Callable[[], Callable]
    # model cards and routing
    chat_provider: Callable[[dict], tuple]
    provider_def: Callable[[str], dict]
    effective_main: Callable[[dict], dict]
    set_main_model: Callable[..., Any]
    connected_cards: Callable[[dict], list]
    # the "compatible gateway" form helpers shared with OpenAI Compatible
    compat_refusal: Callable[[str, str], dict]
    compat_form: Callable[..., tuple]
    compat_try_model: Callable[..., Any]
    compat_store_gateway: Callable[..., str]
    bad_key_refusal: Callable[[int], dict]
    model_ids: Callable[[Any], list]
    merge_keep_order: Callable[[list, list], list]
    # Ollama on the owner's machine
    ollama_conn: Callable[[], tuple]
    ollama_specs: Callable[[str], dict]
    ollama_save: Callable[[dict], Any]
    form_flag_on: Callable[[Any], bool]
    # prompt size, estimates and quota notices that stay in main
    prompt_breakdown: Callable[[str], dict]
    estimate_savings: Callable[[str], Any]
    shortcut_misses: Callable[[list], dict]
    subscription_limit_event: Callable[[str, str], tuple]
    quota_dominates: Callable[[str], bool]
    # chat storage and the Phase 7 orchestrator
    session_store: Callable[[], Any]
    readonly_orchestrator: Callable[[], Any]


router = APIRouter()
_deps: RuntimePageDeps = None


def register(app, deps: RuntimePageDeps):
    """Mount the routes. main.py calls this at the exact spot the routes used to be defined."""
    global _deps
    _deps = deps
    app.include_router(router)
    return router


def _tr(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def _model_section() -> dict:
    return cfgmod.read_settings().get('model') or {}


def _runtime_section() -> dict:
    return cfgmod.read_settings().get('context_runtime') or {}


def _forget_models(provider: str) -> None:
    _deps.models_cache().pop(provider, None)


# ---- Muse card -------------------------------------------------------------------------------

def _save_model_fields(**fields) -> dict:
    """Write `model.<field>` values under the settings lock and hand back a copy of the section."""
    with cfgmod._SETTINGS_LOCK:
        whole = cfgmod.read_settings()
        model = whole.setdefault('model', {})
        model.update(fields)
        cfgmod.write_settings(whole)
        return dict(model)


def _checked_muse_models(raw, saved: dict):
    """Model names typed on the card, or None when they match what is saved. Bad input raises
    muse.GatewayError with a sentence for the owner."""
    names, rejected = muse.parse_models(raw)
    invalid = [name for name in rejected if not muse.valid_model_name(name)]
    if invalid:
        shown = ', '.join(invalid)
        raise muse.GatewayError(_tr(f'Tên model không hợp lệ: {shown}',
                                    f'Not a valid model name: {shown}'))
    if rejected:
        limit, shown = muse.MAX_TYPED_MODELS, ', '.join(rejected)
        raise muse.GatewayError(_tr(f'Chỉ lưu được tối đa {limit} model, hãy bớt: {shown}',
                                    f'At most {limit} models can be saved, remove: {shown}'))
    if names == muse.typed_models(saved):
        return None
    return names


def _gateway_changes(form: dict) -> dict:
    """The gateway fields of a form that differ from settings; {} when nothing changes.

    Typing a new address wipes the stored key: an empty key box only keeps the old key for the
    old address, never for an address the owner has just entered."""
    saved = _model_section()
    changes = {}
    if 'base' in form:
        typed = str(form.get('base') or '').strip()
        address = muse.clean_base(typed) if typed else ''
        if address != str(saved.get('muse_base') or ''):
            changes['muse_base'] = address
            changes['muse_key'] = ''
    secret = str(form.get('key') or '').strip()
    if secret and not secret.startswith('••••'):
        changes['muse_key'] = secret
    if 'models' in form:
        models = _checked_muse_models(form.get('models'), saved)
        if models is not None:
            changes['muse_models'] = models
    return changes


def _muse_section_after(changes: dict) -> dict:
    """Persist `changes` if any; either way return the section the gateway calls should use."""
    if not changes:
        return _model_section()
    return _save_model_fields(**changes)


def _turn_muse_card_off() -> None:
    """No Muse account is left: switch the card off, take it out of the fallback order and, if
    Muse was the main brain, fall back to Claude Code."""
    with cfgmod._SETTINGS_LOCK:
        whole = cfgmod.read_settings()
        model = whole.setdefault('model', {})
        model['muse_on'] = False
        model_routing.drop_from_order(model, muse.PROVIDER)
        if _deps.effective_main(whole).get('provider') == muse.PROVIDER:
            _deps.set_main_model(whole, 'anthropic-cli', model.get('claude_model') or 'opus')
        cfgmod.write_settings(whole)


def _failed(error) -> dict:
    return {'ok': False, 'error': str(error)}


@router.get('/provider/muse/status')
async def muse_status():
    """Fresh view of the gateway: its accounts and whether it answers (the card first draws a cached copy)."""
    return await asyncio.to_thread(muse.view, _model_section())


@router.post('/provider/muse/gateway')
async def muse_gateway(request: Request):
    """Store the gateway's address and admin key (for one in another container, e.g. http://muse:8080), then check it."""
    form = await request.json()
    if form.get('reset'):
        section = _save_model_fields(muse_base='', muse_key='')
    else:
        try:
            changes = _gateway_changes(form)
        except muse.GatewayError as problem:
            return _failed(problem)
        section = _muse_section_after(changes)
        if 'muse_models' in changes:
            _forget_models(muse.PROVIDER)   # the model picker shows the new names right away
    state = await asyncio.to_thread(muse.view, section)
    return {field: state[field] for field in ('ok', 'error', 'base', 'key_from')}


@router.post('/provider/muse/connect')
async def muse_connect(request: Request):
    """Turn the Muse card on with one account from a pasted cookie, saving the gateway address and key first when the
    form has them. With no cookie it reconnects the accounts the gateway already holds (after a Disconnect)."""
    form = await request.json()
    name = str(form.get('label') or '').strip()[:60]
    cookie = str(form.get('cookie') or '').strip()
    try:
        section = _muse_section_after(_gateway_changes(form))
        if cookie:
            outcome = await asyncio.to_thread(muse.add_account, section, name, cookie)
        elif await asyncio.to_thread(muse.accounts, section):
            outcome = {'ok': True, 'error': ''}
        else:
            return _failed(_tr('Dán cookie của một tài khoản Muse.',
                               'Paste the cookie of a Muse account.'))
    except muse.GatewayError as problem:
        return _failed(problem)
    _save_model_fields(muse_on=True)
    _forget_models(muse.PROVIDER)   # a cached "no models" must not outlive the new connection
    if outcome['ok']:
        return {'ok': True, 'error': ''}
    reason = outcome['error']
    return {'ok': True, 'warn': _tr(f'Đã thêm, nhưng tài khoản chưa chạy được: {reason}',
                                    f'Added, but the account does not work yet: {reason}')}


def _account_problem(outcome: dict) -> str:
    return '' if outcome['ok'] else outcome['error']


async def _muse_add(section, account, form) -> str:
    label, cookie = str(form.get('label') or ''), str(form.get('cookie') or '')
    done = await asyncio.to_thread(muse.add_account, section, label, cookie)
    return _account_problem(done)


async def _muse_switch(section, account, form, enabled) -> str:
    await asyncio.to_thread(muse.set_enabled, section, account, enabled)
    return ''


async def _muse_new_cookie(section, account, form) -> str:
    cookie = str(form.get('cookie') or '')
    done = await asyncio.to_thread(muse.replace_cookie, section, account, cookie)
    return _account_problem(done)


async def _muse_remove(section, account, form) -> str:
    await asyncio.to_thread(muse.remove_account, section, account)
    if not await asyncio.to_thread(muse.accounts, section):
        _turn_muse_card_off()
    return ''


async def _muse_enable(section, account, form) -> str:
    return await _muse_switch(section, account, form, True)


async def _muse_disable(section, account, form) -> str:
    return await _muse_switch(section, account, form, False)


# op -> (needs an account id, action). "add" is the only one that works without an id.
_MUSE_ACCOUNT_OPS = {
    'add': (False, _muse_add),
    'on': (True, _muse_enable),
    'off': (True, _muse_disable),
    "cookie": (True, _muse_new_cookie),
    'remove': (True, _muse_remove),
}


@router.post('/provider/muse/account')
async def muse_account(request: Request):
    """Act on one account of the Muse card. op: add (label, cookie), on, off, cookie (replace it) or remove. Removing
    the last account disconnects the card, like any other card on the page."""
    form = await request.json()
    op = str(form.get('op') or '').strip().lower()
    account = str(form.get('id') or '').strip()
    section = _model_section()
    needs_id, action = _MUSE_ACCOUNT_OPS.get(op, (True, None))
    if action is None or (needs_id and not account):
        return _failed(_tr('Thao tác không hợp lệ.', 'Unknown action.'))
    try:
        problem = await action(section, account, form)
    except muse.GatewayError as error:
        return _failed(error)
    answer = {'ok': True, 'error': ''}
    if problem:
        answer['warn'] = _tr(f'Tài khoản chưa chạy được: {problem}',
                             f'The account does not work yet: {problem}')
    return answer


# ---- Anthropic-compatible gateway ------------------------------------------------------------

async def _gateway_model_list(base: str, headers: dict):
    """(model ids, refusal) read from {base}/v1/models. Few such gateways publish a list, so any
    failure simply means an empty list."""
    import httpx
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(f'{base}/v1/models', headers=headers)
        code = response.status_code
        if code in (401, 403):
            return [], _deps.bad_key_refusal(code)
        if code == 200:
            return _deps.model_ids(response.json()), None
    except Exception:  # noqa: BLE001 - see docstring
        pass
    return [], None


def _ask_for_model_names() -> dict:
    """The answer for a gateway without a model list: it reveals the (hidden) model box and
    suggests the usual Claude names, while any other name can still be typed."""
    return {
        'ok': False,
        'need_models': True,
        'suggest': list(_deps.provider_def('anthropic-api')['default_models']),
        'error': _tr(
            'Cổng này không tự báo danh sách model. Chọn hoặc gõ model bên bán cho dùng ở '
            'ô vừa hiện ra, rồi bấm Nối vào lần nữa.',
            'This gateway does not list its models. Pick or type the model the seller gave '
            'you in the box that just appeared, then press Link up again.',
        ),
    }


_BASE_URL_HINT = (
    'Kiểm tra Base URL bên bán đưa, thường có dạng https://ten-mien.com hoặc '
    'https://ten-mien.com/anthropic.',
    'Check the Base URL the seller gave you, usually https://domain.com or '
    'https://domain.com/anthropic.',
)


@router.post('/provider/anthropic-compat/connect')
async def anthropic_compat_connect(request: Request):
    """Verify the base URL, key and model names of one Anthropic-compatible gateway, then save.

    Just like OpenAI Compatible, the URL is typed by the owner, so nothing is stored unverified.
    The check differs because most of these gateways have no /v1/models: when there is no list,
    Naota makes one tiny /v1/messages call (max_tokens 1) with the first typed model. A blank key
    reuses the stored one, and only for the same URL."""
    form = await request.json()
    base = engine.normalize_anthropic_compat_base(str(form.get('base') or '').strip())
    if not base.lower().startswith(('http://', 'https://')):
        return _deps.compat_refusal('Base URL phải bắt đầu bằng http:// hoặc https://',
                                    'Base URL must start with http:// or https://')
    refusal, typed, editing, key = _deps.compat_form(form, adv_keys.ANTHROPIC, base)
    if refusal:
        return refusal
    if not key:
        return _deps.compat_refusal('Cần API key bên bán đưa cho bạn.',
                                    'Enter the API key the seller gave you.')
    headers = engine.anthropic_headers(key, compat=True)
    listed, refusal = await _gateway_model_list(base, headers)
    if refusal:
        return refusal
    if not listed:
        if not typed:
            return _ask_for_model_names()
        refusal = await _deps.compat_try_model(f'{base}/v1/messages', headers, typed[0],
                                               _BASE_URL_HINT)
        if refusal:
            return refusal
    # A gateway keeps its own names: the seller's list, or what was typed when there is none.
    models = _deps.merge_keep_order(typed, listed)
    label = str(form.get('label') or '').strip()
    saved_as = _deps.compat_store_gateway(adv_keys.ANTHROPIC, editing, label, base, key, models)
    _forget_models('anthropic-compat')
    return {'ok': True, 'models': len(models), 'listed': bool(listed), 'id': saved_as}


# ---- Ollama on the owner's machine -----------------------------------------------------------

def _no_ollama_address() -> str:
    return _tr('Chưa đặt địa chỉ Ollama', 'Ollama address is not set')


def _positive(value) -> float:
    return max(0.0, float(value or 0))


@router.get('/ollama-local/specs')
async def ollama_local_get_specs():
    address = _deps.ollama_conn()[0]
    return {'specs': _deps.ollama_specs(address), 'same_host': ollama_local.same_host(address)}


@router.post('/ollama-local/specs')
async def ollama_local_set_specs(ram_gb: float = Form(0), has_gpu: str = Form('0'),
                                 vram_gb: float = Form(0)):
    specs = {
        'source': 'manual',
        'ram_gb': _positive(ram_gb),
        'has_gpu': _deps.form_flag_on(has_gpu),
        'vram_gb': _positive(vram_gb),
    }
    # On Apple silicon there is no separate VRAM: the page sends has_gpu=0 and VRAM 0, and typing
    # the RAM alone would drop the GPU. When this machine runs Ollama on an Apple chip, keep it.
    address = _deps.ollama_conn()[0]
    if not specs['vram_gb'] and ollama_local.same_host(address):
        probed = await asyncio.to_thread(ollama_local.detect_specs)
        if probed.get("gpu_name") == ollama_local.APPLE_GPU:
            specs["has_gpu"] = True
            specs["gpu_name"] = probed["gpu_name"]
    _deps.ollama_save({'ollama_local_specs': specs})
    return {'ok': True, 'specs': specs}


def _installed_row(entry: dict, name: str, found, loaded: set) -> dict:
    gigabytes = float(entry.get('size') or 0) / 1024 ** 3
    abilities = found if isinstance(found, list) else []
    return {
        'name': name,
        'size_gb': round(gigabytes, 1),
        'modified_at': entry.get('modified_at') or '',
        # Only the server sees Ollama's answer, so it decides; the page could not.
        'chat_duoc': ollama_local.chat_duoc(name, abilities),
        'loaded': name in loaded,
    }


@router.get('/ollama-local/installed')
async def ollama_local_installed():
    address, secret = _deps.ollama_conn()
    if not address:
        return {'ok': False, 'models': [], 'error': _no_ollama_address()}
    probe = await ollama_local.probe(address, secret)
    if not probe['reachable']:
        return {'ok': False, 'models': [], 'error': probe['error']}
    running = await ollama_local.running_models(address, secret)
    loaded = {(item.get('name') or '') for item in running}
    listed = probe['models']
    names = [(item.get('name') or item.get('model') or '') for item in listed]
    # Each model needs its own `/api/show` call; fired together the page waits for the slowest one
    # instead of the sum. A failure counts as [] and chat_duoc then guesses from the name.
    abilities = await asyncio.gather(
        *[ollama_local.kha_nang(address, name, secret) for name in names], return_exceptions=True)
    rows = [_installed_row(entry, name, found, loaded)
            for entry, name, found in zip(listed, names, abilities)]
    rows.sort(key=lambda row: row['name'])
    return {'ok': True, 'models': rows}


async def _installed_names() -> set:
    """Model names the configured Ollama holds; empty while no address is set."""
    address, secret = _deps.ollama_conn()
    if not address:
        return set()
    probe = await ollama_local.probe(address, secret)
    return {(item.get('name') or '') for item in probe['models']}


def _catalog_answer(models: list, installed: set, **extra) -> dict:
    """Flag each catalog entry as installed or not and say where the catalog came from."""
    for entry in models:
        entry['installed'] = entry['name'] in installed
    library = ollama_catalog.thu_vien()
    answer = {'ok': True, **extra, 'models': models}
    answer['catalog_source'] = library.get('source')
    answer['fetched_at'] = library.get('fetched_at')
    return answer


@router.get('/ollama-local/recommended')
async def ollama_local_recommended():
    specs = _deps.ollama_specs(_deps.ollama_conn()[0])
    installed = await _installed_names()
    return _catalog_answer(ollama_catalog.goi_y(specs), installed, specs=specs)


@router.get('/ollama-local/search')
async def ollama_local_search(q: str = Query(''), capability: str = Query(''),
                              sort: str = Query('pho-bien'), limit: int = Query(40)):
    installed = await _installed_names()
    wanted = max(1, min(int(limit), 200))
    hits = itertools.islice(ollama_catalog.tim(q, capability, sort), wanted)
    return _catalog_answer([dict(entry) for entry in hits], installed)


def _event(payload: dict) -> str:
    return f'data: {json.dumps(payload, ensure_ascii=False)}\n\n'


async def _pull_events(address: str, name: str, secret):
    try:
        async for step in ollama_local.pull_stream(address, name, secret):
            yield _event(step)
    except Exception as exc:  # noqa: BLE001 - reported to the page as the last progress line
        yield _event({'status': 'error', 'error': str(exc)[:200]})
    yield _event({'status': '__done__'})


@router.post('/ollama-local/pull')
async def ollama_local_pull(model: str = Form(...)):
    """Download a model, streaming progress to the dashboard as server-sent events.

    Cancelling is the dashboard closing its EventSource. Ollama has no cancel call and a later pull resumes from the
    same digest, so nothing needs cleaning and nothing downloaded is lost; a /pull/cancel route that did nothing
    would only be an empty promise in the API."""
    address, secret = _deps.ollama_conn()
    name = (model or '').strip()
    if not address or not name:
        message = _tr('Thiếu địa chỉ Ollama hoặc tên model', 'Missing Ollama address or model name')
        return JSONResponse({'error': message}, status_code=400)
    no_buffering = {'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'}
    return StreamingResponse(_pull_events(address, name, secret), media_type='text/event-stream',
                             headers=no_buffering)


@router.post('/ollama-local/delete')
async def ollama_local_delete(model: str = Form(...)):
    address, secret = _deps.ollama_conn()
    if not address:
        return JSONResponse({'error': _no_ollama_address()}, status_code=400)
    outcome = await ollama_local.delete_model(address, (model or '').strip(), secret)
    return outcome if outcome.get('ok') else JSONResponse(outcome, status_code=502)


# ---- Saving levels: estimates and measurements -----------------------------------------------

def saving_level_notes(kind: str, fast_hop: bool) -> tuple:
    """(note for the saving level, note for the max level) of the estimate table, worded for the
    kind of brain in use."""
    if kind == 'api':
        saving = _tr(
            'Thay bộ luật dài bằng bản rút gọn, vẫn giữ luật của kênh chat; nhớ và skill chỉ nạp '
            'phần liên quan.',
            'Replaces the long rules with a short version and keeps the chat channel rules; memory '
            'and skills load only what is relevant.',
        )
    else:
        saving = _tr(
            'Gói thuê bao không tính tiền theo token nên giữ nguyên bộ luật; mức này chỉ nạp phần '
            'liên quan của bộ nhớ và skill. Brain càng nhiều ghi nhớ và skill thì càng bớt.',
            'A subscription plan is not billed per token, so the full rules stay; this level loads '
            'only the relevant memory and skills. The more memories and skills a brain has, the '
            'more it saves.',
        )
    if fast_hop:
        top = _tr(
            'Như trên, và câu hỏi đơn giản đi thẳng không kèm mô tả công cụ. Câu cần tra cứu vẫn đi '
            'đường đầy đủ, nên không phải lượt nào cũng thấy khác.',
            'As above, and simple questions go straight through without tool descriptions. Questions '
            'that need a lookup still take the full route, so not every turn looks different.',
        )
    else:
        top = _tr(
            'Đường tắt cho câu hỏi đơn giản chưa mở cho loại bộ não đang chạy, nên bấm mức này '
            'cũng chỉ bằng mức Tối ưu.',
            'The shortcut for simple questions is not open for the kind of brain in use, so this '
            'level is the same as Optimized.',
        )
    return saving, top


# Unknown model: a common mid-range price. All money on the Usage page is in USD, the currency
# providers publish; an older conversion with a fixed exchange rate only added a third figure to
# get wrong.
INPUT_PRICE_FALLBACK_USD = 3.0


def main_model_name(mcfg: dict) -> str:
    """The name of the main model in use, read from where it actually lives.

    The model section has no plain `"model"` key: the name is in `main.model`, or in
    `claude_model` / `openrouter_model` on old installs. Reading the wrong key gave "" and every
    price fell to $3, Opus and Haiku alike."""
    section = mcfg or {}
    # Sources from most to least specific:
    #   1. `main.model`, what the Models page writes;
    #   2. a flat `model`, never in real settings but how callers ask for one model's price;
    #   3. `_chat_provider`, the same resolver chat uses, which knows old `engine` setups;
    #   4. the legacy keys. `openrouter_model` ships as "openai/gpt-4o-mini" even under Claude
    #      Code on Opus, so asking it any earlier priced $15 as $0.15.
    pinned = ((section.get('main') or {}).get('model') or '').strip()
    if pinned:
        return pinned
    flat = str(section.get('model') or '').strip()
    if flat:
        return flat
    try:
        resolved = str(_deps.chat_provider(section)[3] or '').strip()
    except Exception:  # noqa: BLE001 - informational only, fall back to the legacy keys
        resolved = ''
    if resolved:
        return resolved
    legacy = (str(section.get(key) or '').strip() for key in ('claude_model', 'openrouter_model'))
    return next((name for name in legacy if name), '')


def _owner_price(settings_model) -> float:
    try:
        return float((settings_model or {}).get('gia_input_1m') or 0)
    except (TypeError, ValueError):
        return 0


def input_price(model: str, settings_model: dict = None) -> tuple:
    """(USD per million input tokens, origin of the figure): "tay" when the owner typed it, "bang"
    from the reference table in main.py, "mac_dinh" for the fallback."""
    typed = _owner_price(settings_model)
    if typed > 0:
        return typed, 'tay'
    table = _deps.input_price_table()
    name = str(model or '').lower()
    # Longest key first, so "claude-opus-5" finds "opus-5" before the bare "opus".
    for key in sorted(table, key=len, reverse=True):
        if key in name:
            return table[key], 'bang'
    return INPUT_PRICE_FALLBACK_USD, 'mac_dinh'


def _mean(values: list) -> int:
    return round(sum(values) / len(values)) if values else 0


def _billed_inputs(tasks: list) -> tuple:
    """Input tokens per turn, split into (old path turns, saving path turns)."""
    old, new = [], []
    for turn in tasks or []:
        spent = int(turn.get('actual_input_tokens') or turn.get('estimated_input_tokens') or 0)
        if spent <= 0:
            continue
        taken = str(turn.get('execution_path') or '')
        if taken in ('legacy', 'unassigned'):
            old.append(spent)
        elif taken in ('sources', 'fast'):
            new.append(spent)
    return old, new


def measured_savings(tasks: list, window_hours: float = 24.0, settings_model: dict = None) -> dict:
    """The saving MEASURED on turns that already ran, in tokens the provider really billed.

    It only means something once both paths ran in the window, so the page has to show "not
    enough data" rather than a hollow 0%. Beyond the percentage it gives the tokens saved and
    their price, the owner's real question ("what is this switch worth?"): every turn on the new
    path would otherwise have cost the old path's average, and the gap times the new turns is what
    was not paid."""
    old, new = _billed_inputs(tasks)
    old_avg, new_avg = _mean(old), _mean(new)
    report = {
        'so_luot_cu': len(old), 'so_luot_moi': len(new), 'tb_cu': old_avg, 'tb_moi': new_avg,
        'phan_tram': 0, 'du_du_lieu': bool(old and new), 'token_tiet_kiem': 0,
        'gio_do': round(float(window_hours or 24), 1), 'token_thang': 0, 'tien': {},
    }
    if not report['du_du_lieu'] or old_avg <= 0:
        return report
    saved = max(0, old_avg - new_avg) * len(new)
    # A month at the pace of the window, not a fact: the page says "at this pace", never a bill.
    monthly = round(saved * (24 * 30 / max(1.0, float(report['gio_do']))))
    rate, origin = input_price(main_model_name(settings_model or {}), settings_model)
    report.update(
        phan_tram=max(0, min(99, round((1 - new_avg / old_avg) * 100))),
        token_tiet_kiem=saved,
        token_thang=monthly,
        tien={
            'gia_1m_usd': rate,
            'nguon_gia': origin,
            'usd': round(saved / 1_000_000 * rate, 4),
            'usd_thang': round(monthly / 1_000_000 * rate, 2),
        },
    )
    return report


def _paths_sentence(label: str, fitting: list, other: list) -> str:
    """One sentence on which saving paths the running brain gets something from."""
    if not fitting and not other:
        return _tr('Chưa bật mảng nào, nên mọi lượt vẫn đi đường cũ. Chọn một mức ở trên.',
                   'No saving path is on, so every turn still takes the old route. '
                   'Pick a level above.')
    if not fitting:
        return _tr(f'Đã bật {len(other)} mảng nhưng không mảng nào áp cho {label}, '
                   'nên thực tế chưa tiết kiệm được gì.',
                   f'{len(other)} path(s) on, but none applies to {label}, '
                   'so nothing is actually being saved yet.')
    sentence = _tr(f'{label} đang ăn được {len(fitting)} mảng tiết kiệm.',
                   f'{label} benefits from {len(fitting)} saving path(s).')
    if other:
        sentence += _tr(f' {len(other)} mảng khác không áp cho loại bộ não này.',
                        f' {len(other)} other path(s) do not apply to this kind of brain.')
    return sentence


def _is_canary(entry) -> bool:
    return isinstance(entry, dict) and 'allocation_basis_points' in entry


def _share(entry) -> int:
    return int((entry or {}).get('allocation_basis_points') or 0)


_UNKNOWN_ENGINE = {'provider': '', 'nhan': '', 'kind': '', 'model': '', 'loai': '', 'thue_bao': False}


def engine_runtime_view(settings: dict) -> dict:
    """Which saving paths the brain in use can profit from, for the token saving page. Any error
    gives an "unknown" block: this is a diagnostics detail and must never take the page down."""
    try:
        provider, kind, _secret, model = _deps.chat_provider(_model_section())
        label = (_deps.provider_def(provider) or {}).get('label') or provider
        plan = kind in ('cli', 'oauth')
        fitting, other = [], []
        for path_name, entry in (settings or {}).items():
            if not _is_canary(entry) or _share(entry) <= 0:
                continue
            kinds = [str(item) for item in (entry.get('provider_kinds') or ['api'])]
            (fitting if kind in kinds else other).append(path_name)
        return {
            'provider': provider, 'nhan': label, 'kind': kind, 'model': model or '',
            'loai': _tr('Gói thuê bao', 'Subscription plan') if plan else 'API key',
            # The machine-readable twin of `loai`, a translated label the page must not compare.
            'thue_bao': bool(plan),
            'duong_hop': sorted(fitting), 'duong_khong_hop': sorted(other),
            'giai_thich': _paths_sentence(label, fitting, other),
        }
    except Exception:  # noqa: BLE001 - see docstring
        return {**_UNKNOWN_ENGINE,
                'duong_hop': [], 'duong_khong_hop': [],
                'giai_thich': _tr('Chưa đọc được cấu hình bộ não.',
                                  'Could not read the brain configuration.')}


# ---- Quota errors, worded for the owner ------------------------------------------------------

_SHRUNK_MARK = '\n[... đã rút gọn để vừa hạn mức ...]'


def shrink_messages(messages: list, target_tokens: int) -> list:
    """Bring a message list under `target_tokens`, giving up the least needed things first: older
    history, then the tail of the system prompt. The current question always stays; an answer
    without it is useless.

    target_tokens <= 0 means the limit is unknown: history still goes, the one cut that surely
    helps and costs the answer nothing."""
    if not messages:
        return messages
    system = [msg for msg in messages if msg.get('role') == 'system']
    question = [msg for msg in messages if msg.get('role') != 'system'][-1:]
    kept = system + question
    if target_tokens <= 0:
        return kept
    # Still too long: cut from the end of the system prompt. A rough size is fine on this path.
    budget = max(1000, int(target_tokens) * 3)
    overflow = sum(len(str(msg.get('content') or '')) for msg in kept) - budget
    if overflow <= 0 or not system:
        return kept
    trimmed = []
    for msg in kept:
        if msg.get('role') != 'system' or overflow <= 0:
            trimmed.append(msg)
            continue
        body = str(msg.get('content') or '')
        cut = min(overflow, max(0, len(body) - 500))
        if cut > 0:
            overflow -= cut
            body = body[:len(body) - cut] + _SHRUNK_MARK
        trimmed.append({**msg, 'content': body})
    return trimmed


# Limit kinds a provider reports, in the Vietnamese of the chat answer (it lands in the history).
LIMIT_KIND_LABELS = {
    'tpm': 'token mỗi phút',
    'tpd': 'token mỗi ngày',
    'rpm': 'số lượt mỗi phút',
    'rpd': 'số lượt mỗi ngày',
    'context': 'cửa sổ ngữ cảnh',
    'rate': 'nhịp gọi',
}
# The same kinds in English, for the on-screen status line (the `naota_autoshrink` frame).
LIMIT_KIND_LABELS_EN = {
    'tpm': 'tokens per minute',
    'tpd': 'tokens per day',
    'rpm': 'requests per minute',
    'rpd': 'requests per day',
    'context': 'context window',
    'rate': 'request rate',
}


def _unread_limit_message(provider: str, hit: dict, remedy: str, wait_seconds: float) -> str:
    """No figure could be read from the refusal: say only that, plus the provider's own words."""
    quoted = str(hit.get('raw') or '').strip()
    tail = f'\n\n{provider} nói nguyên văn: "{quoted}"' if quoted else ''
    if remedy == 'wait' and wait_seconds:
        return (f'{provider} đang chặn nhịp gọi, bảo chờ {wait_seconds:.0f} giây. Bạn hỏi lại '
                f'sau chừng đó là được.{tail}')
    return (f'{provider} từ chối lượt này vì hạn mức, nhưng không nói rõ hạn mức nào nên Naota '
            f'chưa biết phải làm gì để qua.{tail}')


def limit_autoshrink_message(provider: str, model: str, hit: dict) -> str:
    """The owner's note when a provider turns a turn away over a limit, with advice that fits
    THAT kind of limit.

    A single "request too large, shorten it" was wrong for three of Groq's four limits (each one
    opens with "Rate limit reached"), and once printed "needs about 0 tokens" next to a limit taken
    from a built-in table rather than from Groq: confident, wrong, and hiding the evidence. Now it
    states only what is known and, when nothing could be read, repeats the provider's words."""
    limit, used, requested = (int(hit.get(field) or 0) for field in ('limit', 'used', 'requested'))
    remedy = str(hit.get('remedy') or '')
    wait_seconds = float(hit.get('retry_after') or 0)
    if not limit:
        return _unread_limit_message(provider, hit, remedy, wait_seconds)
    kind = LIMIT_KIND_LABELS.get(str(hit.get('kind') or ''), 'hạn mức')
    head = f'{provider} báo vượt {kind}: hạn mức {limit:,}'
    if used:
        head += f', đã dùng {used:,}'
    if requested:
        head += f', lượt này xin thêm {requested:,}'
    head += '. '
    if remedy == 'wait_long':
        # A daily window: no shorter question helps, and the note says so plainly.
        return head + ('Đây là hạn mức theo NGÀY nên rút gọn câu hỏi không giúp gì cả. Phải chờ '
                       'sang ngày mới, hoặc đổi tạm sang bộ não khác ở trang Chọn Models, hoặc nâng gói '
                       'với nhà cung cấp.')
    if remedy == 'wait':
        retry_in = f' khoảng {wait_seconds:.0f} giây nữa' if wait_seconds else ' một lát'
        return head + (f'Cửa sổ hiện tại đã đầy vì các lượt trước, hỏi lại{retry_in} là được. '
                       'Rút gọn câu hỏi không giúp vì hạn mức này đếm theo thời gian.')
    hint = model_limits.blocked_hint(provider, model, requested or limit,
                                     _configured_api_providers())
    return head + 'Naota đã tự rút gọn ngữ cảnh và thử lại một lần nhưng vẫn không vừa. ' + hint


def _configured_api_providers() -> tuple:
    """Labels of the API providers that have a key filled in, so a suggested fallback exists.

    Only the presence of a key is checked, never its value. Part of an error message, so any
    failure yields ()."""
    try:
        section = (cfgmod.read_settings() or {}).get('model') or {}
    except Exception:  # noqa: BLE001 - see docstring
        return ()
    labels = []
    for spec in _deps.provider_defs():
        field = spec.get('key_field')
        if field and str(section.get(field) or '').strip():
            labels.append(spec['label'])
    return tuple(labels)


def _fallback_brain_labels(engine_hint: str = '') -> tuple:
    """Every other card a turn could move to while one plan is out of quota, API keys and signed-in
    plans alike.

    Listing API keys only once told an owner with ChatGPT signed in that "no other brain is
    connected" when Antigravity ran out. The plan that just ran out is left out. If this check
    breaks, the API list still comes back: it only words an error message."""
    labels = list(_configured_api_providers())
    try:
        spent = _deps.limit_engine_provider().get(str(engine_hint or ''), '')
        for card in _deps.connected_cards(cfgmod.read_settings()):
            if card == spent:
                continue
            spec = _deps.provider_def(card) or {}
            name = spec.get('label')
            if name and spec.get('kind') != 'api' and name not in labels:
                labels.append(name)
    except Exception:  # noqa: BLE001 - see docstring
        pass
    return tuple(labels)


def _subscription_limit_event(raw: str, engine_hint: str):
    """For an "out of plan quota" error: the sentence the owner reads and the parsed
    SubscriptionLimit, whose reset time lets the chat plan a retry. ("", None) for any other text.

    Wording an error must never raise one, so any failure inside counts as "not a quota error"."""
    with contextlib.suppress(Exception):
        hit = limit_learner.parse_subscription_limit(raw, engine_hint=engine_hint)
        if hit:
            spare = _fallback_brain_labels(getattr(hit, 'engine', '') or engine_hint)
            return model_limits.subscription_blocked_hint(hit, spare), hit
    return '', None

def _texts_to_check(out: str, error: str):
    """Texts of a workflow step worth scanning for a plan quota notice: the answer only when the
    notice dominates it (`_het_luot_ap_dao` in main.py), the error text always."""
    if _deps.quota_dominates(out or ''):
        yield out or ''
    yield error or ''


def _engine_hint(provider) -> str:
    return _deps.engine_hint_by_provider().get(str(provider or '').strip(), '')


def _step_subscription_limit(out: str, error: str, provider: str) -> dict:
    """Reset details of a workflow step that stopped on a spent plan, for the Kanban queue; {}
    otherwise.

    The step's `error` event carries only the translated sentence, which the queue cannot parse,
    so a `wf:` job used to retry at once and burn its three attempts in seconds instead of
    waiting. Detection is shared with `step_quota_notice`, so both agree on what a spent plan
    is."""
    hint = _engine_hint(provider)
    for text in _texts_to_check(out, error):
        reached = _deps.subscription_limit_event(text, hint)[1]
        if reached:
            return {
                'engine': str(getattr(reached, 'engine', '') or hint),
                'reset_epoch': float(getattr(reached, 'reset_epoch', 0) or 0),
                'reset_text': str(getattr(reached, 'reset_text', '') or ''),
                'scope': str(getattr(reached, 'scope', '') or ''),
            }
    return {}


def step_quota_notice(out: str, error: str, provider: str, agent_name: str) -> str:
    """The sentence shown when a workflow STEP stopped because its plan ran out; "" otherwise.

    The answer is scanned as well as the error: providers often print the notice where the answer
    belongs ("You've hit your session limit - resets 12pm (UTC)") instead of failing, and the step
    then looked done with that English line as the workflow's result. The chat's own detector is
    reused, so a new notice pattern is added in one place only."""
    hint = _engine_hint(provider)
    for text in _texts_to_check(out, error):
        sentence = _deps.subscription_limit_event(text, hint)[0]
        if not sentence:
            continue
        helper = str(agent_name or '').strip()
        if helper:
            sentence += (f' Bước này chạy bằng trợ lý "{helper}", nên muốn chạy tiếp ngay thì trỏ '
                         'riêng trợ lý đó sang model khác ở trang Chọn Models.')
        return sentence
    return ''


def _subscription_limit_message(raw: str, engine_hint: str) -> str:
    """A raw "plan out of quota" error as a sentence the owner understands; "" for other errors.

    Claude Code and Codex print the provider's English line untouched, sometimes in machine form
    ("Claude AI usage limit reached|1730000000"), which tells the owner nothing. This never swaps
    the engine on its own: another brain spends another account's quota, maybe real money, and
    that choice belongs to the owner. It only says until when the plan is out and which brains are
    ready."""
    return _deps.subscription_limit_event(raw, engine_hint)[0]


def quota_dominates(raw: str) -> bool:
    """True when a quota notice IS this output, rather than being quoted inside some writing.

    An agent may well write 'when you see "You have reached your session limit", wait'. Reading
    that as a real notice would discard a finished article (no step_done, so nothing reaches
    {{prev}}) and tell the owner the plan ran out when it did not. The test itself (short output,
    the notice opening its line or filling most of it) sits in
    `limit_learner.subscription_dominates`, which the Kanban code shares since it cannot import
    main."""
    return limit_learner.subscription_dominates(raw or '')


def shortcut_misses(tasks: list) -> dict:
    """Why turns did NOT take the shortcut: each reason with its count, the three most frequent.

    The recent turns table shows a reason per row, but the same reason on 18 of 20 turns is a
    fault while twice is normal, and a row by row table cannot show that difference."""
    counts: dict[str, int] = {}
    for task in tasks or []:
        if str(task.get('execution_path') or '') == 'fast':
            continue
        reason = str(task.get('ly_do') or '').strip()
        if reason:
            counts[reason] = counts.get(reason, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    top = [{'ma': reason, 'so_lan': times} for reason, times in ranked[:3]]
    return {'tong': sum(counts.values()), 'top': top}


def _ctx_frame(trace, tokens_in, tokens_cache=0) -> dict:
    """The small line under an answer: the context path the turn took and the input tokens spent.

    Without it no one could tell whether a turn went the saving way or quietly fell back to the
    old one, until the provider complained about limits. With no trace the turn ran the old way
    (the runtime was not wired in), so the line says "legacy" rather than an unhelpful
    "unknown"."""
    try:
        path = str(getattr(trace, 'execution_path', '') or '')
    except Exception:  # noqa: BLE001 - only for display, must never break a chat turn
        path = ''
    spent = max(0, int(tokens_in or 0))
    frame = {'ctx_path': path if path not in ('', 'unassigned') else 'legacy', 'ctx_in': spent}
    # `ctx_in` sums every model call of the turn, cached reads too, so a plain greeting on Claude
    # Code read "60k" as if 60k new tokens went out. The cached part is shown on its own and can
    # never exceed the total.
    cached = min(max(0, int(tokens_cache or 0)), spent)
    if cached:
        frame['ctx_cache'] = cached
    return frame


# ---- Canary paths and saving levels ----------------------------------------------------------

def _canary_keys() -> set:
    """Names of the real canary paths, read from config._DEFAULT itself so a new phase never needs
    a second list (a hand-kept one would make the endpoint reject a real path as unknown)."""
    defaults = cfgmod._DEFAULT.get('context_runtime') or {}
    return {name for name, entry in defaults.items() if _is_canary(entry)}


def _declared_but_empty(entry: dict, *fields) -> bool:
    """The path has one of these fields (so it uses them) yet every one of them is empty."""
    return any(field in entry for field in fields) and not any(entry.get(f) for f in fields)


def _canary_inert_reason(entry: dict) -> str:
    """Why switching this path on (allocation above 0) would do NOTHING; "" when it would work.

    Paths fail closed: with no quota profile or an empty allowlist every task drops to legacy,
    silently by design, and an operator would wait for something that never comes. Only fields
    the path really has are checked. The fast path calls no tools, so it has no
    `capability_profiles`; the three Phase 8 canaries (memory, lazy_skill, conversation_state)
    borrow their quota from `context_sources`/`canary`. Demanding a missing field would turn down
    a valid setup with the wrong reason."""
    if _declared_but_empty(entry, 'quota_profiles', 'models'):
        return _tr('chưa khai quota profile (rolling_tpm, context_window, giá) nên fail-closed '
                   'sẽ cho mọi task rơi về legacy',
                   'no quota profile declared (rolling_tpm, context_window, price), so '
                   'fail-closed will send every task to legacy')
    if _declared_but_empty(entry, 'capability_profiles', 'allowed_slugs'):
        return _tr('allowlist rỗng nên fail-closed sẽ cho mọi task rơi về legacy',
                   'the allowlist is empty, so fail-closed will send every task to legacy')
    return ''


def _refusal(status: int, **fields) -> tuple:
    return status, {'ok': False, **fields}


def _parse_share(raw):
    """(basis points, refusal); exactly one of the two is None."""
    try:
        share = int(raw)
    except (TypeError, ValueError):
        return None, _refusal(400, error=_tr('allocation_basis_points phải là số',
                                             'allocation_basis_points must be a number'))
    if 0 <= share <= 10000:
        return share, None
    return None, _refusal(400, error=_tr(
        'allocation_basis_points phải trong khoảng 0..10000 (10000 = 100 phần trăm)',
        'allocation_basis_points must be between 0 and 10000 (10000 = 100 percent)'))


def _wrong_mode_refusal(mode) -> tuple:
    return _refusal(
        409,
        can_force=True,
        error=_tr(f"context_runtime.mode đang là '{mode}', mọi canary chỉ chạy khi mode là "
                  "'canary' hoặc 'on'",
                  f"context_runtime.mode is '{mode}', and every canary only runs when mode is "
                  "'canary' or 'on'"),
        goi_y=_tr('đổi mode sang canary trước (POST /runtime/mode), hoặc gửi lại với '
                  'allow_inert=true nếu cố ý',
                  'switch mode to canary first (POST /runtime/mode), or resend with '
                  'allow_inert=true if intended'),
    )


def canary_set_decision(
    path: str, allocation_basis_points, entry: dict, allow_inert: bool, mode: str = 'canary'
):
    """Judge a POST /runtime/canary request without changing anything: (status_code, payload),
    where status 0 lets the write go ahead.

    It sits outside the endpoint because it is the one guard against switching on a path that
    cannot work, and a guard needs tests; a test that calls the FastAPI handler directly still
    receives the `Form(...)` defaults."""
    known = _canary_keys()
    if path not in known:
        return _refusal(400, error=_tr(f"đường canary '{path}' không tồn tại",
                                       f"canary path '{path}' does not exist"),
                        hop_le=sorted(known))
    share, refused = _parse_share(allocation_basis_points)
    if refused:
        return refused
    accepted = (0, {'ok': True, 'allocation_basis_points': share})
    # Going back to 0 never needs a reason: if undoing cost more than trying, nobody would try.
    if share == 0 or allow_inert:
        return accepted
    # Mode comes before quotas. A canary only acts under mode canary or on, so under shadow every
    # allocation is dead weight; an early version looked at quotas alone and let through exactly
    # the case it was written for.
    if str(mode or '').strip().casefold() not in ('canary', 'on'):
        return _wrong_mode_refusal(mode)
    reason = _canary_inert_reason(entry)
    if not reason:
        return accepted
    # Like POST /reminders: name the problem and offer can_force instead of acting quietly.
    return _refusal(409, can_force=True, error=reason, goi_y=_tr(
        'khai quota profile trước, hoặc gửi lại với allow_inert=true nếu cố ý bật để '
        'quan sát',
        'declare a quota profile first, or resend with allow_inert=true if you mean to '
        'turn it on just to observe'))


_RUNTIME_MODES = cfgmod.RUNTIME_MODES

# Where each canary path reads its quota: its own entry, except for the three Phase 8 paths, which
# have no `quota_profiles` and borrow those of `context_sources` (AdaptiveContextCanary._quota). It
# is a table because /runtime/preset fills quotas by path NAME and skips any path without a
# `quota_profiles` key, which once skipped exactly these three: the Saving level switched mode and
# allocation on while _quota() stayed None and every turn went legacy.
QUOTA_OWNER_OF = {
    'conversation_state_canary': 'context_sources',
    'memory_canary': 'context_sources',
    'lazy_skill_canary': 'context_sources',
}

# The three saving LEVELS, so the owner picks "how much to save" instead of ten paths in basis
# points. Each tuple: Vietnamese label and description (kept in the milestone log, see
# `usage_saving.ghi_moc`), then the English pair. Only paths that work with default settings take
# part (readonly, orchestrator, write... need an allowlist that starts empty). `mode` and `duong`
# come from `cfgmod.PRESET_DUONG`: config needs that table too and cannot import this module, and
# a copy would drift the next time a path joins a level. The Off text names "Đầy đủ" (Full), the
# label shown under each answer: the button turns saving off, and what then runs is called Full.
_LEVEL_TEXT = {
    'off': ('Tắt',
            'Chế độ Đầy đủ: gửi mọi thứ cho model mỗi lượt. '
            'An toàn nhất, tốn token nhất.',
            'Off',
            'Full mode: sends everything to the model every turn. '
            'Safest, uses the most tokens.'),
    'saving': ('Tối ưu',
               'Chỉ gửi phần liên quan tới câu hỏi: nhớ có chọn lọc, skill nạp khi cần. '
               'Giảm mạnh token mỗi lượt, hợp với model bị siết hạn mức.',
               'Optimized',
               'Sends only what is relevant to the question: selective memory, '
               'skills loaded when needed. Cuts tokens per turn sharply, good for '
               'models with tight limits.'),
    'max': ('Siêu tiết kiệm',
            'Như mức Tiết kiệm, cộng thêm đường tắt cho câu hỏi đơn giản không cần '
            'tra cứu gì. Nhanh và rẻ nhất, nhưng mới nhất nên ít được thử nhất.',
            'Max saving',
            'Like the Saving level, plus a shortcut for simple questions that need '
            'no lookup. Fastest and cheapest, but newest, so the least tested.'),
}


def _build_level(level: str) -> dict:
    label, summary = _LEVEL_TEXT[level][:2]
    paths = cfgmod.PRESET_DUONG[level]
    return {'nhan': label, 'mo_ta': summary, 'mode': paths['mode'], 'duong': dict(paths['duong'])}


RUNTIME_PRESETS = {level: _build_level(level) for level in _LEVEL_TEXT}


def _preset_text(level: str, preset: dict) -> dict:
    """Label and description of a level in the reader's language. RUNTIME_PRESETS is built at
    import time, before any request tells the language, so the choice happens here."""
    known = _LEVEL_TEXT.get(level)
    label_en, summary_en = known[2:] if known else (preset['nhan'], preset['mo_ta'])
    return {'nhan': _tr(preset['nhan'], label_en), 'mo_ta': _tr(preset['mo_ta'], summary_en)}


def _level_list() -> list:
    return [{'id': level, **_preset_text(level, preset)} for level, preset in RUNTIME_PRESETS.items()]


def _stamp_preset_choice(runtime_cfg: dict, level: str) -> dict:
    """Note in the config that the OWNER picked this level.

    Only this tells "chose Off on purpose" apart from "nobody chose, an old default frozen in
    settings.json"; without it every later default change would either override the owner or
    never reach existing installs (see `config._ap_muc_mac_dinh`). Every endpoint that changes the
    saving level calls it, including manual edits of a single path: whoever opens Advanced has an
    opinion of their own."""
    moment = datetime.now(timezone.utc).isoformat(timespec='seconds')
    stamp = {'level': str(level or ''), 'source': 'user', 'at': moment}
    runtime_cfg['preset_choice'] = stamp
    return stamp


def current_preset(runtime_cfg: dict) -> str:
    """The level the config matches, or "custom" when manual edits fit none of them."""
    section = runtime_cfg or {}
    mode = str(section.get('mode') or '').casefold()
    live = {name for name, entry in section.items() if _is_canary(entry) and _share(entry) > 0}
    for level, preset in RUNTIME_PRESETS.items():
        # Off ignores the mode: with nothing switched on, the mode means nothing.
        if live == set(preset['duong']) and (level == 'off' or mode in ('canary', 'on')):
            return level
    return 'custom'


def _chosen_source(runtime_cfg: dict) -> str:
    return str((runtime_cfg.get('preset_choice') or {}).get('source') or '')


def _canary_digest(runtime_cfg: dict) -> dict:
    """Per canary path: allocation, policy version and rule COUNTS only. The rules themselves hold
    real account limits and stay off the page."""
    digest = {}
    for path_name, entry in runtime_cfg.items():
        if _is_canary(entry):
            rules = entry.get('quota_profiles') or entry.get('models') or []
            digest[path_name] = {
                'allocation_basis_points': entry.get('allocation_basis_points', 0),
                'policy_version': entry.get('policy_version', ''),
                'quota_rules': len(rules),
                'allowlist': len(entry.get('capability_profiles') or entry.get('allowed_slugs') or []),
            }
    return digest


@router.get('/runtime/prompt-size')
async def runtime_prompt_size(brain: str = Query('brain')):
    """How the system prompt of this brain splits into characters per block (see `do_phan_bo_prompt`).

    Kept apart from `/runtime/diagnostics` so it can be called alone: it rebuilds the real prompt, the heaviest thing on
    the diagnostics page, and someone trimming a prompt wants to measure again and again without the whole snapshot."""
    return _deps.prompt_breakdown(brain)


def _registry_check() -> dict:
    try:
        return _deps.capability_registry().integrity_check()
    except Exception as exc:  # noqa: BLE001 - shown on the page instead
        return {'error': type(exc).__name__}


def _prompt_size_or_error(brain: str) -> dict:
    try:
        return _deps.prompt_breakdown(brain)
    except Exception as exc:  # noqa: BLE001 - one broken block must not take the whole page down
        return {'loi': type(exc).__name__}


@router.get('/runtime/diagnostics')
async def runtime_diagnostics(hours: float = Query(24.0), limit: int = Query(200),
                              brain: str = Query('brain')):
    """The admin diagnostics page (spec section 27): where the tokens go.

    Only metadata already in runtime.db comes back: no objective (it is encrypted), no actor hash, no evidence
    excerpts, no arguments. This page answers "where did the tokens go", it is not a way to reread conversations."""
    snapshot = _deps.context_runtime().diagnostics_snapshot(limit=limit, hours=hours)
    runtime_cfg = _runtime_section()
    registry = _registry_check()
    prompt_size = _prompt_size_or_error(brain)
    turns = snapshot.get('tasks') or []
    estimate = await _deps.estimate_savings(brain)
    measured = measured_savings(turns, snapshot.get('window_hours') or 24, _model_section())
    # Keys in double quotes on purpose: tests look for the quoted names in the source.
    return {
        **snapshot,
        "canaries": _canary_digest(runtime_cfg),
        "registry": registry,
        # Characters that ride along with every chat turn, per block: the steadiest token cost.
        "prompt_size": prompt_size,
        # Providers with known suggested limits, so the page offers a list instead of memory.
        "quota_presets": model_limits.known_providers(),
        # Tokens spent in the last 60 s from every source: why a canary was blocked while nobody
        # chatted (a background loop ate the quota).
        "tpm_window": quota_scheduler.snapshot(60),
        # Limits learnt from provider errors: this account's real numbers, unlike the presets.
        "learned_limits": limit_learner.snapshot(),
        # The level in use and the list of levels: three buttons rather than ten paths in basis
        # points.
        "preset": current_preset(runtime_cfg),
        "presets": _level_list(),
        # Picked by the owner or only the installed default? They look alike, but the default
        # moves with updates while a pick stays, so the page tells which.
        "preset_nguon": _chosen_source(runtime_cfg),
        "preset_mac_dinh": cfgmod.PRESET_MAC_DINH,
        # Whether the running engine can use these savings at all, the first question here.
        "engine_hien_tai": engine_runtime_view(runtime_cfg),
        # Estimated percent saved per level, so the three buttons mean something.
        "uoc_tinh": estimate,
        # The saving measured on turns that really ran, more trustworthy than the estimate.
        "do_duoc": measured,
        # The commonest reason turns missed the shortcut ("why do I never see Instant").
        "vi_sao": _deps.shortcut_misses(turns),
    }


@router.get('/runtime/muc', name='runtime_muc')
async def runtime_level(brain: str = Query('brain')):
    """Exactly what the Usage page needs to draw the saving level picker, and nothing more.

    Separate from `/runtime/diagnostics` on purpose: that one serves operators (canary tables in basis points, the
    60 second token window, learnt limits, task lists, the registry check), none of which tells an owner which level to
    press, and each costs a runtime.db read or a registry scan. The owner needs four things: the levels, the current
    one, what each saves and what was measured in the last 24 hours. The page calls this after every change, so it
    must stay cheap."""
    runtime_cfg = _runtime_section()
    try:
        snapshot = _deps.context_runtime().diagnostics_snapshot(limit=200, hours=24.0) or {}
        turns = snapshot.get('tasks') or []
    except Exception as exc:  # noqa: BLE001 - the buttons must still draw without traces
        print(f'[runtime/muc] đọc trace hỏng: {type(exc).__name__}: {exc}', file=sys.stderr)
        turns = []
    # Double-quoted keys, as in runtime_diagnostics.
    return {
        "muc": current_preset(runtime_cfg),
        "danh_sach": _level_list(),
        # The owner's pick, or only the installed default that still moves with updates?
        "tu_chon": _chosen_source(runtime_cfg) == 'user',
        "uoc_tinh": await _deps.estimate_savings(brain),
        "do_duoc": measured_savings(turns, 24.0, _model_section()),
        # Needed to word the money part: a plan is not billed per token, so for it the amount is
        # a conversion, not cash saved.
        "engine": engine_runtime_view(runtime_cfg),
    }


def _no_limit_table_warning(provider: str) -> str:
    return _tr(
        f"Chưa có bảng hạn mức sẵn cho '{provider}', nên Naota biên soạn ngữ cảnh theo trần "
        'mặc định (context_runtime.api_context). Vẫn tiết kiệm được ngay; sau lần đầu '
        'nhà cung cấp báo vượt hạn mức, Naota dùng đúng con số thật của họ.',
        f"There is no built-in limit table for '{provider}' yet, so Naota builds the context "
        'under the default ceiling (context_runtime.api_context). It still saves right '
        'away; the first time the provider reports a limit hit, Naota uses their real '
        'numbers.')


def _preset_fill_quotas(runtime_cfg: dict, preset: dict, provider: str, kind: str, model) -> list:
    """Give every quota-reading path of the level the suggested profiles of the provider in use,
    and return warnings for paths still left without any. Without it, picking a level switched on
    a path that fails closed: the knob moved and nothing happened."""
    profiles = [model_limits.as_quota_profile(row)
                for row in model_limits.suggest_profiles(provider, model or '')]
    warnings = []
    owners = sorted({QUOTA_OWNER_OF.get(path, path) for path in preset['duong']})
    for owner in owners:
        entry = dict(runtime_cfg.get(owner) or {})
        if 'quota_profiles' not in entry:
            continue
        # Add what is missing instead of "only fill when empty": after a brain switch the old
        # brain's profiles matched nothing (`_quota` filters by provider), and the level quietly
        # stopped while the page claimed it ran.
        current = [row for row in (entry.get('quota_profiles') or []) if isinstance(row, dict)]
        have = {str(row.get('id') or '') for row in current}
        extra = [row for row in profiles if str(row.get('id') or '') not in have]
        if extra:
            entry['quota_profiles'] = current + extra
            runtime_cfg[owner] = entry
        elif not (current or profiles or kind in ('cli', 'oauth')):
            # Plans declare no token quota (Phase 8 reads context_runtime.subscription_context),
            # so a warning for them would be false and teach the owner to ignore warnings.
            warnings.append(_no_limit_table_warning(provider))
    return warnings


def _apply_level_shares(runtime_cfg: dict, preset: dict) -> tuple:
    """Set every canary path to the level's allocation; returns (switched on, switched off)."""
    switched_on, switched_off = [], []
    for path in _canary_keys():
        entry = dict(runtime_cfg.get(path) or {})
        before, after = _share(entry), int(preset['duong'].get(path, 0))
        entry['allocation_basis_points'] = after
        runtime_cfg[path] = entry
        if after > 0 and before == 0:
            switched_on.append(path)
        elif after == 0 and before > 0:
            switched_off.append(path)
    return switched_on, switched_off


@router.post('/runtime/preset')
async def runtime_preset_set(level: str = Form(...)):
    """Set the token saving level: one action instead of the mode plus ten allocations. The answer lists exactly what
    changed, so the page can say what was switched on."""
    chosen = str(level or '').strip().casefold()
    preset = RUNTIME_PRESETS.get(chosen)
    if not preset:
        error = _tr(f"mức '{level}' không có", f"level '{level}' does not exist")
        return JSONResponse({'ok': False, 'error': error, 'hop_le': list(RUNTIME_PRESETS)},
                            status_code=400)
    settings = cfgmod.read_settings()
    runtime_cfg = settings.setdefault('context_runtime', {})
    # The milestone goes in BEFORE anything changes, while the old level is known: it is what lets
    # a period with a switch in the middle be counted right, instead of crediting a whole month to
    # a level turned on yesterday.
    previous = current_preset(runtime_cfg)
    if previous != chosen:
        usage_saving.ghi_moc("muc", chosen, previous, f"Đổi chế độ tiết kiệm sang {preset['nhan']}")
    runtime_cfg['mode'] = preset['mode']
    # Stamped before writing: from here on the level is the owner's and no update moves it.
    _stamp_preset_choice(runtime_cfg, chosen)
    provider, kind, _secret, model = _deps.chat_provider(settings.get('model', {}) or {})
    warnings = _preset_fill_quotas(runtime_cfg, preset, provider, kind, model)
    switched_on, switched_off = _apply_level_shares(runtime_cfg, preset)
    cfgmod.write_settings(settings)
    return {'ok': True, 'level': chosen, 'nhan': _preset_text(chosen, preset)['nhan'],
            'mode': preset['mode'], 'da_bat': switched_on, 'da_tat': switched_off,
            'dang_bat': sorted(preset['duong']), 'canh_bao': warnings,
            'co_hieu_luc_ngay': True}


@router.post('/runtime/mode')
async def runtime_mode_set(mode: str = Form(...)):
    """Change `context_runtime.mode`, the MASTER switch of every canary path (they all need canary or on; in shadow no
    allocation does anything). Before this button, editing settings.json over SSH was the only way."""
    wanted = str(mode or '').strip().casefold()
    if wanted not in _RUNTIME_MODES:
        error = _tr(f"mode '{mode}' không hợp lệ", f"invalid mode '{mode}'")
        return JSONResponse({'ok': False, 'error': error, 'hop_le': list(_RUNTIME_MODES)},
                            status_code=400)
    settings = cfgmod.read_settings()
    runtime_cfg = settings.setdefault('context_runtime', {})
    runtime_cfg['mode'] = wanted
    # The master switch is a saving decision too (shadow means everything off), so it is stamped,
    # or the next default change would pull the mode back to canary behind the owner's back.
    _stamp_preset_choice(runtime_cfg, current_preset(runtime_cfg))
    cfgmod.write_settings(settings)
    live = [path for path, entry in _runtime_section().items()
            if isinstance(entry, dict) and _share(entry) > 0]
    note = ''
    if wanted in ('canary', 'on') and not live:
        note = _tr('Mode đã sang canary nhưng chưa đường nào có allocation > 0, '
                   'nên vẫn chưa có gì đổi.',
                   'Mode is now canary but no path has allocation > 0, '
                   'so nothing has changed yet.')
    return {'ok': True, 'mode': wanted, 'duong_dang_bat': live, 'luu_y': note}


def _no_suggested_limits(provider: str, model: str) -> JSONResponse:
    which = f" model '{model}'" if model else ''
    body = {
        'ok': False,
        'error': _tr(f"chưa có hạn mức gợi ý cho provider '{provider}'",
                     f"no suggested limits for provider '{provider}'") + which,
        'provider_da_biet': model_limits.known_providers(),
        'goi_y': _tr('khai tay quota_profiles cho đường canary, hoặc bổ sung mục vào '
                     'server/model_limits.py nếu đã tra được hạn mức chính thức',
                     'declare quota_profiles for the canary path by hand, or add an '
                     'entry to server/model_limits.py once you have the official limits'),
    }
    return JSONResponse(body, status_code=404)


@router.post('/runtime/quota')
async def runtime_quota_apply(
    provider: str = Form(...), model: str = Form(''), paths: str = Form('')
):
    """Write quota profiles for canary paths, taken from the suggested limits in model_limits.

    A path with no profile fails closed, so turning its canary on used to do nothing unless
    someone typed three levels of JSON into settings.json. Leaving `paths` empty covers every
    canary path that has a quota_profiles field. The figures are SUGGESTIONS read from public
    documentation: the operator still has to compare them with the account's real plan."""
    suggested = model_limits.suggest_profiles(provider, model)
    if not suggested:
        return _no_suggested_limits(provider, model)
    quota_rules = [model_limits.as_quota_profile(row) for row in suggested]
    asked = {part.strip() for part in (paths or '').split(',') if part.strip()}
    known = _canary_keys()
    unknown = asked - known
    if unknown:
        body = {'ok': False, 'error': _tr('có đường canary không tồn tại',
                                          'some canary paths do not exist'),
                'sai': sorted(unknown), 'hop_le': sorted(known)}
        return JSONResponse(body, status_code=400)
    settings = cfgmod.read_settings()
    runtime_cfg = settings.setdefault('context_runtime', {})
    filled = []
    for name in sorted(asked or known):
        rule = dict(runtime_cfg.get(name) or {})
        # A path steered by 'models' (the model router) keeps rules of another shape: leave it.
        if 'quota_profiles' in rule:
            rule['quota_profiles'] = quota_rules
            runtime_cfg[name] = rule
            filled.append(name)
    cfgmod.write_settings(settings)
    return {
        'ok': True,
        'provider': provider,
        'model': model or '(mọi model)',
        'so_rule': len(quota_rules),
        'da_ap_cho': filled,
        'can_doi_chieu': [row.get('source') for row in suggested if row.get('verify')],
        'luu_y': _tr('Đây là hạn mức GỢI Ý theo tài liệu công khai. Đối chiếu với gói cước thật '
                     'của tài khoản trước khi tin vào nó.',
                     'These are SUGGESTED limits from public documentation. Check them against '
                     "your account's real plan before relying on them."),
    }


@router.post('/runtime/canary')
async def runtime_canary_set(
    path: str = Form(...),
    allocation_basis_points: int = Form(...),
    allow_inert: bool = Form(False),
):
    """Set the allocation of ONE canary path, safer than editing settings.json by hand: the whole config is read,
    changed and written so no sibling field is lost, and a path that cannot work is refused first
    (`_canary_inert_reason`)."""
    settings = cfgmod.read_settings()
    section = settings.get('context_runtime') or {}
    entry = dict(section.get(path) or {})
    status, verdict = canary_set_decision(path, allocation_basis_points, entry, bool(allow_inert),
                                          str(section.get('mode') or 'off'))
    if status:
        return JSONResponse(verdict, status_code=status)
    entry['allocation_basis_points'] = verdict['allocation_basis_points']
    runtime_cfg = settings.setdefault('context_runtime', {})
    runtime_cfg[path] = entry
    # Tuning one path in Advanced is an opinion of its own: stamp it so later defaults keep away.
    _stamp_preset_choice(runtime_cfg, current_preset(runtime_cfg))
    cfgmod.write_settings(settings)
    # No restart: read_settings caches by mtime, so the next turn already sees the new value.
    stored = _runtime_section().get(path) or {}
    return {'ok': True, 'path': path,
            'allocation_basis_points': stored.get('allocation_basis_points'),
            'quota_rules': len(stored.get('quota_profiles') or stored.get('models') or []),
            'allowlist': len(stored.get('capability_profiles') or stored.get('allowed_slugs') or []),
            'co_hieu_luc_ngay': True}


# ---- Phase 7 tasks ---------------------------------------------------------------------------

_TASK_FIELDS = (
    ('orchestration_status', 'orchestration_status'),
    ('execution_path', 'execution_path'),
    ('runtime_version', 'runtime_version'),
    ('registry_revision', 'registry_revision'),
    ('policy_version', 'canary_policy_version'),
)

# Copied from the orchestrator result under the same names, except that `content` is read from
# `text` (the dashboard reads the answer as content).
_RESULT_FIELDS = ('task_id', 'status', 'stop_reason', 'content', 'model', 'model_rounds',
                  'tokens_in', 'tokens_out', 'cost_usd')


def _task_missing() -> JSONResponse:
    return JSONResponse({'error': 'task_not_found'}, status_code=404)


def _conflict(reason: str) -> JSONResponse:
    return JSONResponse({'error': reason}, status_code=409)


@router.get('/runtime/tasks/{task_id}')
async def runtime_task_status(task_id: str):
    """Minimal Phase 7 status. Never returns the objective, checkpoint ciphertext or actor hash."""
    task = _deps.context_runtime().get_task(task_id)
    if not task:
        return _task_missing()
    status = {'task_id': task['id'], 'session_id': task['session_id'], 'status': task['status']}
    status.update((shown, task.get(stored) or '') for shown, stored in _TASK_FIELDS)
    status['updated_at'] = task.get('updated_at')
    return status


@router.post('/runtime/tasks/{task_id}/resume')
async def runtime_task_resume(task_id: str):
    """Restart a task by hand after a server restart; the OCC claim stops a double run."""
    tracker = _deps.context_runtime()
    task = tracker.get_task(task_id)
    if not task:
        return _task_missing()
    if task.get('execution_path') != 'orchestrator' or task.get('status') != 'RUNNING':
        return _conflict('task_not_resumable')
    if _deps.chat_runtime().get_job(str(task.get('session_id') or '')):
        return _conflict('session_is_running')
    section = cfgmod.read_settings().get('model', {})
    provider, kind, api_key, model = _deps.chat_provider(section)
    if kind != 'api' or not api_key:
        return _conflict('api_provider_required')
    session = str(task['session_id'])
    effort = str(section.get('reasoning') or 'off')
    worker = _deps.readonly_orchestrator()
    try:
        result = await worker.resume(task_id, session, provider, model or '?', api_key, effort,
                                     None, _deps.api_stream())
    except (ValueError, PermissionError, RuntimeError) as exc:
        return _conflict(str(exc)[:160])
    if result.tokens_in or result.tokens_out:
        usage_store.record(provider, result.model or model or '?', result.tokens_in,
                           result.tokens_out, result.cost_usd)
    if result.text:
        _deps.session_store().append_message(session, 'assistant', result.text)
    done = result.status == 'COMPLETED'
    final_status = 'COMPLETED' if done else 'COMPLETED_WITH_ERROR'
    tracker.finish(tracker.resume_trace(task_id), final_status, '' if done else result.stop_reason)
    payload = {'ok': done}
    for field in _RESULT_FIELDS:
        payload[field] = getattr(result, 'text' if field == 'content' else field)
    payload['evidence_refs'] = list(result.evidence_refs)
    return payload
