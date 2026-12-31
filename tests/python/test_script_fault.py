"""A scheduled script that keeps failing: a plain reason first, one report, one card, closed when it works again.

Run alone: python tests/python/test_script_fault.py
"""

from _paths import ROOT  # noqa: E402,F401
import asyncio, os, sys, tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-script-fault-')

import inbox  # noqa: E402
import reminders  # noqa: E402
import script_fault  # noqa: E402
import sessions  # noqa: E402

failures = []


def check(label, passed, detail=''):
    print(f'{"ok  " if passed else "FAIL"} {label}' + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


# ---- the sentence ----
TRACE = 'Traceback (most recent call last):\n  File "x.py", line 3, in <module>\n'
for said, stderr in {
    'Script thiếu thư viện requests': TRACE + "ModuleNotFoundError: No module named 'requests'",
    'Script không tìm thấy file don.csv': TRACE
    + "FileNotFoundError: [Errno 2] No such file or directory: 'don.csv'",
    'Script không kết nối được ra mạng': TRACE + 'requests.exceptions.ConnectionError: HTTPSConnectionPool',
    'Mã trong script viết sai': '  File "x.py", line 1\n    if\n     ^\nSyntaxError: invalid syntax',
    'Script báo lỗi: chua co don nao': TRACE + 'ValueError: chua co don nao',
    'Script dừng giữa chừng mà không nói lý do (mã 3)': '',
}.items():
    got = script_fault.explain('', stderr, 3)
    check(f'reason: {said}', got == said, got)

# ---- a real script, the real store of chats and the real bell ----
brain = Path(tempfile.mkdtemp(prefix='naota-script-fault-brain-'))
folder = brain / 'Naota' / 'scripts'
folder.mkdir(parents=True)
script = folder / 'canh_don.py'
store = sessions.SessionStore(Path(os.environ['NAOTA_STATE_DIR']) / 's.db')
sid = store.create_session(brain=str(brain))
sid = sid['id'] if isinstance(sid, dict) else sid
clock = [reminders.time.time() - 10 * 86400]  # the chat store stamps real time
reminders._now = lambda: clock[0]
sent, frames = [], []


class Runtime:
    async def publish(self, frame):
        frames.append(frame)


async def send(chat, text, viec=None, web='', brain='', dedup='', notice=None, fault=''):
    import json

    sent.append({'text': text, 'web': web, 'notice': notice})
    card = json.dumps({'kind': viec['kind'], 'status': viec['status'], 'title': 'x', 'id': viec['id']})
    store.append_message(sid, 'assistant', f'<!-- NAOTA_VIEC: {card} -->\n{web}')
    inbox.add(text, title=notice['title'], dedup=dedup, fault=fault if viec['status'] == 'failed' else '')
    return True, ''


def write(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding='utf-8')


feature = reminders.RemindersFeature(
    reminders.RemindersDeps(
        brain_root=lambda _b: str(brain), atomic_write_text=write, send_telegram=send,
        build_system_prompt=lambda _b: '', aux_model=lambda: None, safe_tools=[], readonly_tools=[],
        scheduler_brains=lambda: [str(brain)],
        script_fixed=lambda rid, name, since: script_fault.settle(rid, name, since, store, Runtime()),
    )
)  # fmt: skip
script.write_text('raise ValueError("thieu gia san pham")\n', encoding='utf-8')
job = feature._create(str(brain), f'web:{sid}', mode='script', script='canh_don.py', repeat_min=5, delay_min=5)
rid = job['id']


def record():
    return next(r for r in feature._load(str(brain))['reminders'] if r['id'] == rid)


async def fire(after=300.0, by_hand=False):
    clock[0] += after
    before = len(sent)
    if by_hand:
        await feature.run_now(str(brain), rid)
        await feature.cho_viec_nen()
    else:
        await feature._fire(str(brain), {**record(), 'due_at': clock[0]})
    return len(sent) - before


def bell():
    return [note for note in inbox.danh_sach(200) if (note.get('dedup') or '').startswith(f'rem:{rid}:')]


async def story():
    check('the first failure is reported', await fire() == 1)
    first = sent[-1]
    check('it opens with the reason', first['text'].startswith('⚠ Script báo lỗi: thieu gia san pham.'), first)
    check('it says the fault is in the script', 'Lỗi nằm ở script canh_don.py' in first['text'])
    check('a plain channel gets no traceback', 'Traceback' not in first['text'])
    check('the web copy keeps it in a block to fold', '```text\n' in first['web'] and 'Traceback' in first['web'])
    check('the same failure again stays quiet', [await fire(), await fire()] == [0, 0])
    check('one card in the bell, counted', len(bell()) == 1 and bell()[0].get('count') == 3, bell())
    check('nearly a day later it is mentioned again', await fire(23 * 3600) == 1)
    check('and then quiet again', await fire() == 0)
    check('run by hand: told at once', await fire(1, by_hand=True) == 1)
    script.write_text('open("khong-co.csv")\n', encoding='utf-8')
    check('another cause: told at once', await fire() == 1 and 'khong-co.csv' in sent[-1]['text'], sent[-1])
    script.write_text('open("khong-co.csv")\n# da sua\n', encoding='utf-8')
    check('the script was edited and still fails: told at once', await fire() == 1)
    check('still one card in the bell', len(bell()) == 1, len(bell()))

    script.write_text('pass\n', encoding='utf-8')
    check('it works again and has nothing to say: no message', await fire() == 0)
    note = bell()[0]
    check('the bell card says it works again', note['title'].startswith('Đã chạy lại được') and note['read'], note)
    texts = [m['content'] for m in store.get_messages(sid)]
    check('no failed card is left in the chat', not any('"status": "failed"' in t for t in texts))
    check('they read as fixed and keep their words', all('"status": "fixed"' in t and 'script' in t for t in texts))
    check('the open chat hears of it', any(f.get('type') == 'job_fixed' and f['job_id'] == rid for f in frames))
    check('nothing is kept on the job', 'script_fault' not in record())
    frames.clear()
    await fire()
    check('later good runs touch nothing', not frames)

    script.write_text('raise ValueError("lai hong")\n', encoding='utf-8')
    check('a new failure is news, on a new card', await fire() == 1 and len(bell()) == 2)


asyncio.run(story())
print('PASS' if not failures else 'FAIL', f'({len(failures)} failed)')
sys.exit(1 if failures else 0)
