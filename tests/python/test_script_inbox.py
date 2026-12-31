"""Scripts read customer chats and bot logs: their own brain always, other brains only with the owner's tick.

    python tests/run.py script_inbox      (no network)

A real script job runs as a child process and calls a real server on a free loopback port.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, json, os, socket, sys, tempfile, threading, time  # noqa: E401
from pathlib import Path

BASE = Path(tempfile.mkdtemp(prefix='naota-script-inbox-'))
HOME, SHOP_B = BASE / 'brains' / 'Shop A', BASE / 'brains' / 'Shop B'
for folder in (HOME / 'Naota' / 'scripts', SHOP_B):
    folder.mkdir(parents=True)
with socket.socket() as probe:
    probe.bind(('127.0.0.1', 0))
    PORT = probe.getsockname()[1]
os.environ.update(NAOTA_STATE_DIR=str(BASE / 'state'), BRAINS_DIR=str(BASE / 'brains'), NAOTA_PORT=str(PORT))
os.environ['NAOTA_ALLOWED_HOSTS'] = 'testserver'
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402

import app_guards, brain_ident, channel_accounts, chatbot_log, chatbot_store, conversations  # noqa: E402,E401
import reminders, script_inbox  # noqa: E402,E401

failures = []


def check(name, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + name + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(name)


brain_ident.set_default_dir(lambda: HOME)
accounts = [
    {'id': 'a1', 'channel': 'telegram', 'brain': str(HOME)},
    {'id': 'b1', 'channel': 'telegram', 'brain': str(SHOP_B)},
]
channel_accounts.list_accounts = lambda *a, **k: accounts
channel_accounts.keys_of_other_brains = lambda brain: [
    f'telegram:{a["id"]}' for a in accounts if not brain_ident.same_brain(a['brain'], brain)
]
chatbot_store.list_bots = lambda: [
    {'id': 'bot_a', 'name': 'Bot A', 'brain': str(HOME)},
    {'id': 'bot_b', 'name': 'Bot B', 'brain': str(SHOP_B)},
]
for account, words in (('a1', 'khách của A'), ('b1', 'khách của B')):
    conversations.ghi_su_kien({'channel': 'telegram', 'account_id': account, 'external_chat_id': 'c' + account,
                               'chat_type': 'private', 'sender_type': 'customer', 'sender_id': 'u',
                               'sender_name': words, 'text': words, 'external_message_id': 'm' + account})
chatbot_log.ghi('bot_a', {'hoi': 'hỏi A', 'dap': 'đáp A'})
chatbot_log.ghi('bot_b', {'hoi': 'hỏi B', 'dap': 'đáp B'})

app = FastAPI()
script_inbox.register(app, lambda request: request.client.host == '127.0.0.1')
server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=PORT, log_level='error'))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.05)

(HOME / 'Naota' / 'scripts' / 'doc.py').write_text(
    '''import json, os, urllib.error, urllib.parse, urllib.request
def ask(method="GET", **q):
    url = os.environ["NAOTA_INBOX_URL"] + "?" + urllib.parse.urlencode(q)
    r = urllib.request.Request(url, method=method, headers={"Authorization": "Bearer " + os.environ["NAOTA_INBOX_KEY"]})
    try:
        return json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r))
    except urllib.error.HTTPError as e:
        return {"code": e.code}
mine = ask()
print(json.dumps({
    "mine": mine, "log": ask(op="bot_log", bot="Bot A"), "read": ask(op="messages", id=mine["chats"][0]["id"]),
    "b": ask(brain="Shop B"), "all": ask(brain="*"), "b_log": ask(op="bot_log", bot="bot_b", brain="Shop B"),
    "b_by_id": ask(op="messages", id=%d), "b_log_home": ask(op="bot_log", bot="bot_b"),
    "post": ask("POST"), "key": os.environ["NAOTA_INBOX_KEY"], "bots_b": ask(op="bots", brain="Shop B")}))
'''
    % next(row['id'] for row in conversations.danh_sach(account_id='telegram:b1')),
    encoding='utf-8',
)
jobs = reminders.ReminderService.__new__(reminders.ReminderService) if hasattr(reminders, 'ReminderService') else None
if jobs is None:
    owner = next(v for v in vars(reminders).values() if isinstance(v, type) and '_run_script' in vars(v))
    jobs = owner.__new__(owner)
jobs.deps = type('Deps', (), {'brain_root': staticmethod(lambda brain: str(HOME))})()


def run():
    out, err, code = asyncio.run(jobs._run_script('brain', 'doc.py'))
    if code:
        print(err)
    return json.loads(out)


closed = run()
check('a script reads its own brain', [c['customer'] for c in closed['mine']['chats']] == ['khách của A'], closed['mine'])
check('and one chat of it', closed['read']['messages'][0]['text'] == 'khách của A', closed['read'])
check("and its own bots' log", closed['log']['turns'][0]['dap'] == 'đáp A', closed['log'])
check('the box is off by default', not script_inbox.may_read_others(HOME))
check('box off: every way to another brain is shut',
      [closed[k].get('code') for k in ('b', 'all', 'b_log', 'bots_b')] == [403] * 4, closed)
check('box off: not by chat or bot id either', [closed[k].get('code') for k in ('b_by_id', 'b_log_home')] == [404] * 2)
check('nothing can be written', closed['post'].get('code') == 405, closed['post'])
check('the key dies with the script', closed['key'] not in script_inbox._runs and not script_inbox._runs)

script_inbox.set_read_others('brain', True)  # the dashboard's name for the default brain
opened = run()
check('box on: the other brain, and only it', [c['customer'] for c in opened['b']['chats']] == ['khách của B'], opened['b'])
check('box on: all brains', len(opened['all']['chats']) == 2)
check("box on: the other brain's bot log", opened['b_log']['turns'][0]['dap'] == 'đáp B', opened['b_log'])
check('still nothing can be written', opened['post'].get('code') == 405)
check('the box belongs to one brain', not script_inbox.may_read_others(SHOP_B))
key = script_inbox.open_run(HOME)
script_inbox.set_read_others(str(HOME), False)
try:
    script_inbox.read(script_inbox._runs[key['NAOTA_INBOX_KEY']], 'chats', {'brain': '*'})
    shut = False
except script_inbox.Refused as refusal:
    shut = refusal.status == 403
check('unticked during a run: shut on the next call', shut)
check('the switch itself needs a session',
      script_inbox.PATH in app_guards._AUTH_PUBLIC_EXACT and script_inbox.PATH + '/allow' not in app_guards._AUTH_PUBLIC_EXACT)

server.should_exit = True
time.sleep(0.3)
print(f'\n{"HỎNG " + str(failures) if failures else "Đạt hết"}')
sys.exit(1 if failures else 0)
