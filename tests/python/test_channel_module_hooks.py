"""Pack channels plug into the core through optional module hooks, with no per-channel `if` there.

    python tests/run.py channel_module_hooks

Offline. A throwaway pack adds a channel called `demo` to a temp state dir and is approved in the
pack ledger. The real routes then exercise each hook: `prepare_token` (it can rewrite the token or
refuse it, and runs before verify), the `meta` and `code` that verify passes back, `PUBLIC_META`,
`clean_settings` on a channel whose key is not generated, and `webhook_info`. On the
bot side a live bot on that channel pins `webhook_active`, `naota_bot_id` and `_defer_delivery`.
"""

from _paths import ROOT, SERVER, DASHBOARD  # noqa: E402,F401
import asyncio, json, os, tempfile  # noqa: E401
from pathlib import Path

STATE = tempfile.mkdtemp(prefix='naota-chan-hooks-')
os.environ['NAOTA_STATE_DIR'] = STATE

import main, packs, channels, channel_accounts, chatbot_store, conversations  # noqa: E401,E402
import _bot_harness as chatbot_runtime  # noqa: E402
from plugins_host import _digest_thu_muc  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

failed_checks = []


def check(name, cond, extra=''):
    line = ('ok   ' if cond else 'FAIL ') + name
    if extra and not cond:
        line += '  [' + str(extra)[:400] + ']'
    print(line)
    if not cond:
        failed_checks.append(name)


# The channel module the pack ships. Tokens are "prepared" into the form "P:<id>"; the old token's
# id must match the new one on edit; "bad" and "reject" trigger the two refusal paths.
DEMO_MODULE = """import json
from channels import KenhSpec

SPEC = KenhSpec(kind='bot', id='demo', nhan='Demo')
PUBLIC_META = ('platform', 'who')
SETTINGS_FORM = [{'key': 'pause', 'nhan': 'Pause', 'min': 1, 'max': 60, 'default': 1}]


class Transport:
    pass


def _refuse(message, code):
    return {'ok': False, 'error': message, 'code': code}


def prepare_token(sent, stored=None):
    if sent == 'bad':
        return _refuse('no good', 'missing_api_key')
    if stored is not None and stored.split(':')[1] != sent.split(':')[0]:
        return _refuse('other id', 'provider_identity_changed')
    return {'ok': True, 'token': sent if sent.startswith('P') else 'P:' + sent}


async def verify_token(prepared):
    if prepared[:2] != 'P:':
        return _refuse('not prepared', 'not_prepared')
    who = prepared[2:]
    if who == 'reject':
        return _refuse('provider said no', 'provider_no')
    meta = {'platform': 'x', 'who': who, 'secret_note': 'hide'}
    return {'ok': True, 'username': who, 'meta': meta}


def account_settings_spec():
    return SETTINGS_FORM


def clean_settings(raw):
    pause = json.loads(raw or '{}').get('pause', 1)
    if isinstance(pause, int):
        return {'pause': pause}, ''
    return None, 'pause must be a number'


async def webhook_info(base_url, query):
    if query.get('fail'):
        return {'ok': False, 'error': 'upstream', 'status': 502}
    return {'webhook_url': f'{base_url}/ext/demo/webhook', 'ws': query.get('ws', '')}
"""

PACK_MANIFEST = (
    'format: naota-pack\nspec: 1\nid: demo-pack\nversion: 1.0.0\nname: {vi: D, en: D}\n'
    'description: {vi: D}\ncompat: {app: ">=0.1.0"}\nprovides:\n  channels: [channels/demo.py]\n'
)


def install_demo_pack():
    pack_dir = Path(STATE) / 'packs' / 'demo-pack'
    (pack_dir / 'channels').mkdir(parents=True)
    (pack_dir / 'naota-pack.yaml').write_text(PACK_MANIFEST, encoding='utf-8')
    (pack_dir / 'channels' / 'demo.py').write_text(DEMO_MODULE, encoding='utf-8')
    ledger = {'demo-pack': {'enabled': True, 'code_digest': _digest_thu_muc(pack_dir)}}
    packs.LEDGER.write_text(json.dumps(ledger))
    packs.invalidate()
    channels.reload_registry()


def refused_with(resp, code):
    return resp.status_code == 400 and resp.json().get('code') == code


install_demo_pack()
check('demo pack channel loaded', channels.spec('demo') is not None, channels.ids())

client = TestClient(main.app, base_url='http://127.0.0.1:8080')


def add_account(**form):
    return client.post('/channels/accounts', data=form)


def update_account(account_id, **form):
    return client.post(f'/channels/accounts/{account_id}/update', data=form)


# --- creating accounts: prepare_token, verify meta, PUBLIC_META
resp = add_account(channel='demo', token='bad', label='x')
check(
    'prepare_token refusal is a 400 with its code', refused_with(resp, 'missing_api_key'), resp.text
)
resp = add_account(channel='demo', token='reject', label='x', bot_username='forged')
check(
    "verify refusal keeps the module's code, even with a username sent",
    refused_with(resp, 'provider_no'),
    resp.text,
)
resp = add_account(channel='DEMO', token='alice', label='A')
created = resp.json()
check(
    'account created through prepare + verify',
    resp.status_code == 200 and created.get('ok'),
    resp.text,
)
account_id = created.get('id', '')
stored_token = channel_accounts.get_token(account_id)
check('stored token is the prepared one', stored_token == 'P:alice', stored_token)
public_meta = (created.get('account') or {}).get('meta')
check(
    'verify meta stored, but only PUBLIC_META leaves',
    public_meta == {'platform': 'x', 'who': 'alice'},
    public_meta,
)

# --- editing: the identity guard, and settings on a channel without a generated key
resp = update_account(account_id, token='bob')
check(
    'edit to another provider id is refused',
    refused_with(resp, 'provider_identity_changed'),
    resp.text,
)
check('refused edit keeps the old token', channel_accounts.get_token(account_id) == 'P:alice')
resp = update_account(account_id, settings=json.dumps({'pause': 7}))
saved_meta = channel_accounts.get_account(account_id).get('meta') or {}
check(
    'clean_settings applies to a non-generated channel',
    resp.status_code == 200 and saved_meta.get('pause') == 7,
    resp.text,
)
resp = update_account(account_id, settings=json.dumps({'pause': 'x'}))
check('bad settings are a 400', resp.status_code == 400, resp.text)


# --- the webhook_info hook
def webhook_info(**params):
    return client.get('/channels/webhook-info', params=params)


resp = webhook_info(channel='demo', ws='w1')
body = resp.json()
check(
    'webhook_info hook answers',
    resp.status_code == 200
    and body.get('webhook_url', '').endswith('/ext/demo/webhook')
    and body.get('ws') == 'w1'
    and body.get('ok') is True,
    resp.text,
)
resp = webhook_info(channel='demo', fail='1')
check(
    'webhook_info error keeps its status',
    resp.status_code == 502 and 'status' not in resp.json(),
    resp.text,
)
resp = webhook_info(channel='telegram')
check('a channel without the hook still says no webhook', resp.status_code == 400, resp.text)


# --- what a bot expects from a transport
class WebhookTransport:
    """A connector fed by a webhook: no polling task, and an id of its own at the provider."""

    made = []

    def __init__(self, token, allowed, answer_fn, command_fn=None, **options):
        self.token, self.answer_fn, self.options = token, answer_fn, options
        self.status, self.last_error, self.webhook_active = 'off', '', False
        self.bot_id = 'provider-id'
        self.made.append(self)

    def start(self):
        self.status, self.webhook_active = 'polling', True

    def stop(self):
        self.status, self.webhook_active = 'stopped', False


async def short_answer(text, meta=None, progress=None, channel='', bot=None, **_options):
    return {'text': 'Dạ còn ạ', 'files': []}


chatbot_runtime.wire(
    answer=short_answer,
    brain_root=lambda _brain: STATE,
    read_agent=lambda _brain, _slug: ({'name': 'Lan'}, 'Trả lời ngắn.'),
)
os.environ['NAOTA_NO_REPLY_DELAY'] = '1'
channels.module('demo').Transport = WebhookTransport
bot_id, problem = chatbot_store.create_bot(
    {'name': 'Demo bot', 'agent_slug': 'lan', 'brain': 'b', 'account_ids': [account_id]}
)
check('(setup) a bot on the pack channel', bool(bot_id) and not problem, problem)
started, problem = chatbot_runtime.start_bot(bot_id)
state = chatbot_runtime.status(bot_id)
check(
    'webhook transport with no task counts as running',
    started and state.get('state') == 'running' and state.get('running') is True,
    (problem, state),
)
transport = WebhookTransport.made[-1] if WebhookTransport.made else None
check(
    'the bot id arrives as naota_bot_id, and the provider id in bot_id is left alone',
    transport is not None
    and transport.naota_bot_id == bot_id
    and transport.bot_id == 'provider-id'
    and transport.account_id == account_id,
    transport and vars(transport),
)


def bot_rows(chat_id):
    conversation = conversations.conversation_id_of('demo', account_id, chat_id)
    rows = conversations.tin_nhan(conversation, 20) if conversation else []
    return [row['text'] for row in rows if row['sender_type'] == 'ai']


def customer_turn(chat_id, **more):
    meta = {'chat_id': chat_id, 'chat_type': 'private', 'user_id': chat_id, 'message_id': 'd1'}
    return asyncio.run(transport.answer_fn('còn hàng không', {**meta, **more}))


out = customer_turn('c1')
check(
    'a normal turn files the reply in the inbox',
    out.get('text') == 'Dạ còn ạ' and bot_rows('c1') == ['Dạ còn ạ'],
    (out, bot_rows('c1')),
)
out = customer_turn('c2', _defer_delivery=True)
check(
    'a transport that files its own receipt gets the reply and no second row is written',
    out.get('text') == 'Dạ còn ạ' and bot_rows('c2') == [],
    (out, bot_rows('c2')),
)
transport.webhook_active = False
check(
    'a webhook that dropped out is not shown as running',
    chatbot_runtime.status(bot_id).get('running') is False,
    chatbot_runtime.status(bot_id),
)
chatbot_runtime.stop_bot(bot_id)

core_source = ''.join(
    path.read_text(encoding='utf-8')
    for path in [
        *SERVER.glob('bot_*.py'),
        SERVER / 'chatbot_runtime.py',
        SERVER / 'routes' / 'channels.py',
    ]
)
check(
    'no channel-specific branch left for zernio in the core',
    'zernio' not in core_source.lower(),
)

print()
print('FAILED: ' + ', '.join(failed_checks) if failed_checks else 'all ok')
raise SystemExit(1 if failed_checks else 0)
