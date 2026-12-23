"""Pictures joined to the app: ChatGPT accounts, the plan breaker, the route, the plugin, the attachments folder.

    python tests/python/test_image_wiring.py

test_image.py covers the drawing itself on fakes. Here image_host.py meets the real settings shape and
plan_accounts, plan_pause and routing_book. No network.
"""

from _paths import ROOT  # noqa: E402  (also puts server/ on sys.path)
import asyncio, base64, importlib.util, json, os, struct, tempfile, types, zlib  # noqa: E401
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-image-wiring-')

import httpx  # noqa: E402
import anh_codex, config, default_brain, image_host, main, openai_oauth, plan_accounts, plan_pause, routing_book  # noqa: E402,E401
from fastapi.testclient import TestClient  # noqa: E402

failures = []


def check(name, ok, extra=''):
    print(('ok   ' if ok else 'FAIL ') + name + (f'  {str(extra)[:500]}' if extra != '' and not ok else ''))
    if not ok:
        failures.append(name)


def chunk(kind, body):
    return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))


def png(extra=b''):
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)) + extra
            + chunk(b'IDAT', zlib.compress(b'\0\1\2\3')) + chunk(b'IEND', b''))


SIGNED = png(chunk(b'caBX', b'signed manifest'))
settings = {'model': {'accounts': {'openai-oauth': []}, 'catalog': {'openai-oauth': ['gpt-5.5', 'chatgpt-web']}},
            'image': {'strip_c2pa': True}}  # the switch of an old version
config.read_settings = lambda: settings
rested, seen, answers = [], [], {}
routing_book.rest = lambda card, account, seconds=None, **more: rested.append((card, account, seconds))
openai_oauth.valid_creds = lambda: {'access_token': 't-main', 'account_id': 'main'}
openai_oauth.valid_creds_for = lambda account: {'access_token': f't-{account}', 'account_id': account}
openai_oauth.list_models = lambda account=None: []
openai_oauth.status = lambda: {'connected': True}


def vendor(request):
    account = request.headers['chatgpt-account-id']
    seen.append((account, json.loads(request.content)))
    status, body = answers.get(account, (200, None))
    if status != 200:
        return httpx.Response(status, content=body)
    item = {'type': 'image_generation_call', 'status': 'completed', 'result': base64.b64encode(SIGNED).decode()}
    return httpx.Response(200, content=f"data: {json.dumps({'type': 'response.output_item.done', 'item': item})}\n\ndata: [DONE]\n\n")


image_host.drawer._client = lambda: httpx.AsyncClient(transport=httpx.MockTransport(vendor))


def accounts(*rows, fallback=None):
    """The Models page: (id, switched on). Everything switched on is free unless `fallback` is given."""
    settings['model']['accounts']['openai-oauth'] = [{'id': i, 'enabled': on} for i, on in rows]
    free = [] if fallback is not None else [{'id': i} for i, on in rows if on]
    plan_accounts.usable = lambda _settings, _card: free
    plan_accounts.fallback = lambda _settings, _card: {'id': fallback} if fallback else None
    rested.clear()
    seen.clear()
    answers.clear()


brain = Path(tempfile.mkdtemp(prefix='naota-image-brain-'))
(brain / '05 - Attachments').mkdir()


def draw(prompt='bánh trung thu', **more):
    from said_error import SaidError

    try:
        return asyncio.run(image_host.drawer.draw(prompt, vault_root=str(brain), **more))
    except SaidError as refused:
        return {'ok': False, 'error': refused.vi}


# ---- accounts, as the Models page keeps them
QUOTA = (429, b'{"error": {"message": "usage limit", "code": "usage_limit_reached"}}')
accounts(('main', True), ('a2', True))
answers['main'] = QUOTA
made = draw()
check('out of quota: the next account draws, only the empty one rests',
      made['ok'] and [a for a, _ in seen] == ['main', 'a2'] and rested == [('openai-oauth', 'main', 300)], (made, rested))
check('the retired model name is never asked', all(body['model'] == 'gpt-5.5' for _, body in seen))
accounts(('main', True), ('a2', False))
answers['main'] = QUOTA
check('an account switched off is never used', not draw()['ok'] and [a for a, _ in seen] == ['main'])
accounts(('main', False))
check('the only account switched off: nobody is asked', not draw()['ok'] and seen == [])
accounts(('main', True))
check('a single account', draw()['ok'] and [a for a, _ in seen] == ['main'])
accounts(('main', True), ('a2', True), fallback='main')
check('everybody resting: the first one is still asked', draw()['ok'] and [a for a, _ in seen] == ['main'])
accounts(('main', True), ('a2', True))
answers['main'] = (400, b'{"detail": "invalid_request"}')
check('any other refusal stops there', not draw()['ok'] and [a for a, _ in seen] == ['main'] and rested == [])

# ---- a ban pauses the card, and nobody else is asked
accounts(('main', True), ('a2', True))
answers['main'] = (401, b'Your OpenAI account has been deactivated, please check your email for more information.')
out = draw()
check('a ban: the card is paused, account 2 is not asked',
      not out['ok'] and [a for a, _ in seen] == ['main'] and plan_pause.banned('openai-oauth') == {'main'}, (out, seen))
seen.clear()
out = draw()
check('while paused: the reason, and no call', out['error'] == plan_pause.refusal('openai-oauth') and seen == [], out)
plan_pause.chosen('openai-oauth')

# ---- the file
accounts(('main', True))
made = draw()
check("the owner's own spelling of the attachments folder", made['rel_path'].startswith('05 - Attachments/naota-img-'), made)
check('a signed picture is kept byte for byte, whatever the old switch says', Path(made['abs_path']).read_bytes() == SIGNED)
plain = brain / 'codex.png'
plain.write_bytes(png())
check('pictures by Codex get the AI mark too', b'trainedAlgorithmicMedia' in anh_codex._prepared_bytes(plain))
check('other parts find the same folder', image_host.attachments_folder(brain).name == '05 - Attachments')
empty = Path(tempfile.mkdtemp())
check('and make one when there is none', image_host.attachments_folder(empty) == empty / 'attachments' and (empty / 'attachments').is_dir())

# ---- the route
main_brain = main.media_plugins_routes._deps().brain_root
web = TestClient(main.app, base_url='http://127.0.0.1')
main.media_plugins_routes._wiring.deps = main.media_plugins_routes._deps()._replace(brain_root=lambda _b: str(brain))
reply = web.post('/image/generate', data={'prompt': 'ly cà phê', 'aspect_ratio': 'landscape', 'images': ''})
fields = {'ok', 'rel_path', 'abs_path', 'file', 'size', 'quality', 'aspect', 'provider', 'prompt', 'refs', 'model'}
check('POST /image/generate', reply.status_code == 200 and set(reply.json()) == fields and reply.json()['size'] == '1536x1024', reply.text)
reply = web.post('/image/generate', data={'prompt': 'x', 'images': 'attachments/khong-co.png'})
check('a missing sample is a 400 naming it', reply.status_code == 400 and 'khong-co.png' in reply.json()['error'], reply.text)

# ---- the plugin
spec = importlib.util.spec_from_file_location('image_chatgpt_plugin', ROOT / 'system' / 'plugins' / 'image-chatgpt' / 'plugin.py')
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
tools = {}
plugin.register(types.SimpleNamespace(register_tool=lambda **tool: tools.update({tool['name']: tool})))
check('both picture tools, with their levels', {n: t['min_mode'] for n, t in tools.items()}
      == {'naota_generate_image': 'safe', 'naota_describe_image': 'readonly'})
tool = tools['naota_generate_image']
(brain / 'mau.png').write_bytes(png())
text = asyncio.run(tool['handler']({'prompt': 'đặt lên bàn [Tết]', 'image': 'mau.png'}, types.SimpleNamespace(vault_root=str(brain))))
check('the tool answers with a line that shows the picture', '](05 - Attachments/naota-img-' in text, text)
check('connected: the tool is offered', tool['check_fn']() is None)
openai_oauth.status = lambda: {'connected': False}
check('not connected: it says how', 'ChatGPT' in tool['check_fn']() and 'Models' in tool['check_fn'](), tool['check_fn']())

# ---- no brain named: the default one
default_brain.path = lambda _folder: brain
check('no brain: the default brain', image_host.default_brain_folder() == str(brain))

print()
print(f'FAIL {failures}' if failures else 'PASS')
raise SystemExit(1 if failures else 0)
