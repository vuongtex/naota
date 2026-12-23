"""Two connection cards of the Models page that are typed in by hand.

- `/ollama-local/status` and `/ollama-local/endpoint`: an Ollama server on a machine the owner
  runs (this computer, the Docker host, or a box elsewhere on the network). The rest of the
  Ollama card (specs, installed models, catalog, pull, delete) lives in routes/runtime_page.py.
- `/provider/openai-compat/connect`: one gateway that speaks the OpenAI format, checked before
  it is saved.

The small helpers that both "Compatible" cards share (refusal text, form reading, the one token
probe, saving a gateway) sit here too; routes/runtime_page.py borrows them through main.py for
the Anthropic flavour of the card.

What main.py lends is in `HomeOllamaDeps`. Each field is a wrapper that looks the name up in
main when it runs, so a test patching `main.<name>` still reaches the code here.
"""

import re
from typing import Callable, NamedTuple

from fastapi import APIRouter, Form, Request
from fastapi.responses import JSONResponse

import adv_keys
import config as cfgmod
import deploy_info
import localefmt
import ollama_local
from routes.provider_models import is_web_page, openai_list_models


class HomeOllamaDeps(NamedTuple):
    """The pieces of main.py this module calls."""

    deploy_mode: Callable[[], str]
    host_platform: Callable[[], str]
    models_cache: Callable[[], dict]
    merge_keep_order: Callable[..., list]


router = APIRouter()
_deps: HomeOllamaDeps = None


def register(app, deps: HomeOllamaDeps):
    """Attach the routes; main.py calls this exactly where the route block used to sit."""
    global _deps
    _deps = deps
    app.include_router(router)
    return router


# ---- Ollama on a machine of the owner ----------------------------------------------------------
# Address and key come from settings only. Putting an internal address into a query string would
# leave it in the access log of every proxy between the browser and Naota.

def _model_settings() -> dict:
    return cfgmod.read_settings().get('model', {}) or {}


def connection() -> tuple:
    """The saved (address, key) pair of the owner's Ollama, whitespace trimmed."""
    section = _model_settings()
    address = str(section.get('ollama_local_endpoint') or '').strip()
    secret = str(section.get('ollama_local_key') or '').strip()
    return address, secret


def save_fields(changes: dict) -> None:
    """Fold `changes` into the `model` block of settings and write the file back."""
    whole = cfgmod.read_settings()
    merged = dict(whole.get('model') or {})
    merged.update(changes)
    whole['model'] = merged
    cfgmod.write_settings(whole)


def typed_specs() -> dict:
    """The machine figures the owner typed on the card, {} when none were saved. main.py turns them
    into the profile the model suggestions use."""
    kept = _model_settings().get('ollama_local_specs') or {}
    if not isinstance(kept, dict):
        return {}
    return dict(kept)


def effective_specs(endpoint: str) -> dict:
    """The RAM and GPU profile the model suggestions start from.

    Figures the owner typed win when they name some RAM: they may know of a container cap or
    memory kept free that no probe can see. Failing that the hardware is probed, but only for an
    address that is surely this machine, since Ollama never reports its host's hardware. Anything
    else is an unknown machine."""
    typed = typed_specs()
    if typed.get('source') == 'manual' and (typed.get('ram_gb') or 0) > 0:
        return typed
    if not ollama_local.same_host(endpoint):
        return {'source': 'unknown', 'ram_gb': 0, 'has_gpu': False, 'vram_gb': 0}
    return ollama_local.detect_specs()


def suggested_endpoint(gateway: str) -> str:
    """The address prefilled in the connect box, worked out for where Naota runs.

    Inside Docker it is the bridge gateway that was actually found (the classic 172.17.0.1 is
    wrong on most compose setups), run natively it is 127.0.0.1, and in Docker without a known
    gateway it is empty so the page asks rather than offering an address bound to fail."""
    if gateway:
        return f'http://{gateway}:{ollama_local.CONG_MAC_DINH}'
    if _deps.deploy_mode() == 'docker':
        return ''
    return ollama_local.GOI_Y_ENDPOINT


@router.get('/ollama-local/status')
async def ollama_local_status():
    endpoint, secret = connection()
    bridge = deploy_info.docker_gateway()
    status = dict(
        endpoint=endpoint,
        deploy_mode=_deps.deploy_mode(),
        host_platform=_deps.host_platform(),
        same_host=ollama_local.same_host(endpoint),
        goi_y_endpoint=suggested_endpoint(bridge),
        docker_gateway=bridge,
        reachable=False,
        error=None,
        installed_count=0,
    )
    if not endpoint:
        return status
    found = await ollama_local.probe(endpoint, secret)
    status.update(
        reachable=found['reachable'],
        error=found['error'],
        installed_count=len(found['models']),
    )
    return status


def forget_models(drop_catalog: bool) -> None:
    """Throw away what Naota remembers about the models of the Ollama machine just left.

    The picker keeps the live list for ten minutes (the provider model cache) and the catalog
    keeps the last list so that a brief network drop still leaves models to choose. A new or
    cleared address is a different machine, or none, and its old models would only open chats
    that cannot run. A new address needs just the cache cleared, since the next fetch rewrites the
    catalog; a cleared one also loses its catalog entry."""
    _deps.models_cache().pop('ollama-local', None)
    if not drop_catalog:
        return
    whole = cfgmod.read_settings()
    catalog = (whole.get('model') or {}).get('catalog') or {}
    if 'ollama-local' not in catalog:
        return
    catalog.pop('ollama-local')
    cfgmod.write_settings(whole)


@router.post('/ollama-local/endpoint')
async def ollama_local_set_endpoint(
    endpoint: str = Form(""),
    key: str = Form(None),
):
    """Save the address and probe it straight away. An empty string disconnects."""
    wanted = (endpoint or '').strip()
    if not wanted:
        save_fields({'ollama_local_endpoint': '', 'ollama_local_key': ''})
        forget_models(drop_catalog=True)
        return {'ok': True, 'endpoint': '', 'reachable': False}
    try:
        address = ollama_local.chuan_hoa_endpoint(wanted)
    except ollama_local.LoiEndpoint as problem:
        return JSONResponse({'error': str(problem)}, status_code=400)
    changes = {'ollama_local_endpoint': address}
    if key is not None:
        changes['ollama_local_key'] = key.strip()
    save_fields(changes)
    forget_models(drop_catalog=False)
    secret = (key or '').strip() or connection()[1]
    found = await ollama_local.probe(address, secret)
    # Ollama has no password. Pointing at a public IP is allowed (a server across the Internet),
    # but then anyone may use that model, so the warning travels with the result of connecting
    # instead of hiding in a help text.
    return {
        'ok': True,
        'endpoint': address,
        'reachable': found['reachable'],
        'error': found['error'],
        'canh_bao_cong_khai': ollama_local.la_ip_cong_khai(address),
    }


# ---- Pieces shared by both Compatible cards ----------------------------------------------------

def refusal(vi: str, en: str) -> dict:
    """The `{ok: False, error}` answer, worded in the owner's language."""
    return {'ok': False, 'error': localefmt.chu(vi, en)}


def bad_key(status) -> dict:
    return refusal(
        f'API key không hợp lệ (HTTP {status}). Chưa lưu gì.',
        f'Invalid API key (HTTP {status}). Nothing was saved.',
    )


async def try_model(url: str, headers: dict, model: str, missing_hint: tuple):
    """Probe a gateway that has no model list with a single 1-token call for `model`.

    Returns None when key and model were both accepted, or the refusal to send back.
    `missing_hint` is the (vi, en) advice added after "No API found" when the address answers
    with a 404 or with a web page."""
    import httpx

    payload = {'model': model, 'max_tokens': 1, 'messages': [{'role': 'user', 'content': 'ping'}]}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=15)) as client:
            answer = await client.post(url, headers=headers, json=payload)
    except Exception as exc:
        failure = type(exc).__name__
        return refusal(
            f'Không gọi được {url} ({failure}). Kiểm tra lại Base URL.',
            f'Could not reach {url} ({failure}). Check the Base URL.',
        )
    status = answer.status_code
    if status in (401, 403):
        return bad_key(status)
    # A gateway may serve its home page with a 200 for any path it does not know, and only JSON
    # means the API answered. Accepting such a page once reported "Connected" for an address no
    # turn could ever use.
    if status == 404 or (status == 200 and is_web_page(answer)):
        vi_hint, en_hint = missing_hint
        return refusal(f'Không thấy API ở {url}. ' + vi_hint, f'No API found at {url}. ' + en_hint)
    # 429 and 529 mean busy, which still says the key and the model were accepted.
    if status in (200, 429, 529):
        return None
    snippet = answer.text[:160]
    return refusal(
        f'Cổng trả HTTP {status} khi thử model {model}: {snippet}',
        f'The gateway returned HTTP {status} for model {model}: {snippet}',
    )


def _typed_models(form: dict) -> list:
    raw = form.get('models')
    if isinstance(raw, str):
        raw = re.split(r'[,\n]+', raw)
    names = [str(item).strip() for item in raw or []]
    return _deps.merge_keep_order([name for name in names if name])


def read_form(form: dict, kind: str, base: str):
    """What both Compatible cards post, as (refusal, typed models, gateway being edited, key).

    `id` names the gateway to edit and `add` asks for a fresh one; a page from an older release
    sends neither, which edits the gateway when exactly one exists. An empty key box only falls
    back to the saved secret while the URL stays the same, or the probe that follows would send
    that secret to a different host."""
    typed = _typed_models(form)
    saved = adv_keys.gateways(cfgmod.read_settings().get('model') or {}, kind)
    target = str(form.get('id') or '').strip()
    if not target and len(saved) == 1 and not form.get('add'):
        target = saved[0]['id']
    editing = next((gateway for gateway in saved if gateway['id'] == target), None)
    if target and editing is None:
        gone = refusal('Không tìm thấy key này nữa, tải lại trang.',
                       'This key is gone, reload the page.')
        return gone, typed, None, ''
    secret = str(form.get('key') or '').strip()
    if not secret and editing and editing['base'] == base:
        secret = editing['key']
    return None, typed, editing, secret


def store_gateway(kind: str, editing, label: str, base: str, key: str, models: list) -> str:
    """Write one Compatible gateway, changed in place or appended, and give back its id."""
    with cfgmod._SETTINGS_LOCK:
        whole = cfgmod.read_settings()
        section = whole.setdefault('model', {})
        changed = bool(editing) and adv_keys.update(
            section, kind, editing['id'], label=label or None, base=base, key=key, models=models,
        )
        if changed:
            saved_id = editing['id']
        else:
            saved_id = adv_keys.add(section, kind, label, base, key, models)['id']
        cfgmod.write_settings(whole)
    return saved_id


_V1_HINT = (
    'Base URL phải tính tới /v1, ví dụ https://api.example.com/v1.',
    'The Base URL must include /v1, for example https://api.example.com/v1.',
)


def _ask_for_names() -> dict:
    # Showing the model names box is the job of this answer: the box only opens once the seller
    # has turned out to publish no list (Claude Compatible behaves the same way).
    vi = ('Cổng này không tự báo danh sách model. Gõ tên model bên bán cho dùng ở ô vừa hiện '
          'ra, rồi bấm Nối vào lần nữa. Nếu bên bán có danh sách model, kiểm tra Base URL đã có '
          '/v1 chưa (ví dụ https://integrate.api.nvidia.com/v1).')
    en = ('This gateway does not list its models. Type the model the seller gave you in the '
          'box that just appeared, then press Link up again. If the seller does list models, '
          'check that the Base URL ends with /v1 (for example '
          'https://integrate.api.nvidia.com/v1).')
    return {'ok': False, 'need_models': True, 'suggest': [], 'error': localefmt.chu(vi, en)}


@router.post('/provider/openai-compat/connect')
async def openai_compat_connect(request: Request):
    """Verify one gateway of the Advanced API key card (the OpenAI-compatible route), then add it
    or edit it.

    The card talks the OpenAI format, so the seller's own {base}/models fills the picker and no
    one has to type model names. Because the owner types the URL, saving without a check could
    show "Connected" next to a wrong key: Naota asks {base}/models first, and when the seller
    lists nothing it makes one tiny /chat/completions call (max_tokens 1) with the model typed
    into the box that appears. `id` edits that gateway, `add` appends one, and an older page that
    sends neither edits the single gateway. A blank key reuses the stored one for the same
    gateway and URL only; a gateway may also need no key at all (a server on the owner's
    machine)."""
    form = await request.json()
    base = adv_keys.norm_base(adv_keys.OPENAI, form.get('base'))
    if not base.lower().startswith(('http://', 'https://')):
        return refusal('Base URL phải bắt đầu bằng http:// hoặc https://',
                       'Base URL must start with http:// or https://')
    problem, typed, editing, key = read_form(form, adv_keys.OPENAI, base)
    if problem:
        return problem
    listing = await openai_list_models(base, key)
    status = listing['status']
    if status in (401, 403):
        return bad_key(status)
    listed = sorted(listing['ids'])
    if listed:
        # The list was found under {base}/v1, and chat turns need that same address.
        base = listing['base']
    elif typed:
        auth = {'Authorization': f"Bearer {key or 'none'}"}
        problem = await try_model(base + '/chat/completions', auth, typed[0], _V1_HINT)
        if problem:
            return problem
    elif status:
        return _ask_for_names()
    else:
        why = listing['why']
        return refusal(f'Không gọi được {base}/models ({why}). Kiểm tra lại Base URL.',
                       f'Could not reach {base}/models ({why}). Check the Base URL.')
    models = _deps.merge_keep_order(typed, listed)
    label = str(form.get('label') or '').strip()
    saved_id = store_gateway(adv_keys.OPENAI, editing, label, base, key, models)
    _deps.models_cache().pop('openai-compat', None)
    return {'ok': True, 'models': len(models), 'listed': bool(listed), 'id': saved_id}
