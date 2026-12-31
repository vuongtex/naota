"""After a restart the bot still steps aside for the rest of the minutes the owner set.

    python tests/run.py kept_times

Each half runs in its own process, as a real restart does: staff answer in the first one, the second
one starts fresh and must still keep out (and speak again once the minutes are over).
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, os, subprocess, sys, tempfile

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

BEFORE = """
import time, chatbot_runtime as rt, zalo_personal_channel as zc
bot = {'id': 'b1', 'channel': 'messenger', 'nhuong_tay_phut': 10, 'accounts': [{'id': 'p1'}]}
now = time.time()
def meta(chat): return {'chat_id': chat, 'chat_type': 'private', 'account_id': 'p1'}
rt.note_staff_message(bot, meta('fresh'), now - 120, now - 500)
rt.note_staff_message(bot, meta('over'), now - 700, now - 900)
rt.note_staff_message(bot, meta('auto'), now - 100, now - 300)
rt._STAFF_AT.pop(rt._staff_key(bot, meta('auto')), None)
zc._TAY[('nick', 'u1')] = now - 60
"""
AFTER = """
import json, time, chatbot_runtime as rt, zalo_personal_channel as zc
bot = {'id': 'b1', 'channel': 'messenger', 'nhuong_tay_phut': 10, 'accounts': [{'id': 'p1'}]}
def meta(chat): return {'chat_id': chat, 'chat_type': 'private', 'account_id': 'p1'}
print(json.dumps({
    'fresh': rt.staff_yielding(bot, meta('fresh')),
    'later': rt.staff_yielding(bot, meta('fresh'), time.time() + 500),
    'over': rt.staff_yielding(bot, meta('over')),
    'auto': rt.staff_yielding(bot, meta('auto')),
    'zalo': zc.chu_vua_nhan_tay('nick', 'u1'),
    'zalo_later': zc.chu_vua_nhan_tay('nick', 'u1', time.time() + 600),
}))
"""

env = dict(os.environ, NAOTA_STATE_DIR=tempfile.mkdtemp(prefix='naota-kept-'), PYTHONPATH=str(SERVER),
           PYTHONUTF8='1')


def process(code):
    done = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True,
                          encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if done.returncode:
        sys.exit('FAIL ' + done.stderr[-1500:])
    return done.stdout


process(BEFORE)
seen = json.loads(process(AFTER).strip().splitlines()[-1])
expected = {'fresh': True, 'later': False, 'over': False, 'auto': False, 'zalo': True, 'zalo_later': False}
for name, value in expected.items():
    print(('ok   ' if seen[name] == value else 'FAIL ') + name)
sys.exit(0 if seen == expected else 1)
