"""The X and "Send now" next to a message sent while Naota is still working.

X takes the message back as long as no turn has read it: it leaves the inbox and the chat history.
Once a turn has it, the page is told it is too late. "Send now" cuts the running turn; the next one
starts by itself with the message, the request that was left half done, what was written and the
steps already called. Stop keeps its old meaning.

Run: python tests/run.py steer_recall
"""

from _paths import SERVER, main_family_source  # noqa: E402,F401
import ast
import asyncio
import os
import sys
import tempfile
import time
import types
import uuid
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix='naota-recall-'))
os.environ['NAOTA_STATE_DIR'] = str(TMP)

import chat_runtime  # noqa: E402
import chat_socket  # noqa: E402
import localefmt  # noqa: E402
import luot_dang_chay  # noqa: E402
import nghe_sua  # noqa: E402
import sessions  # noqa: E402
import steer_inbox  # noqa: E402
import turn_context  # noqa: E402

failed = []
INBOX = steer_inbox.INBOX
Stub = types.SimpleNamespace


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  [{detail}]'))
    if not passed:
        failed.append(label)


def nothing(*_a, **_k):
    return None


async def nothing_async(*_a, **_k):
    return None


TREE = ast.parse(main_family_source())
TURN_FNS = [
    node
    for name in ('run_turn', '_start_steer_turn')
    for node in ast.walk(TREE)
    if isinstance(node, ast.AsyncFunctionDef) and node.name == name
]


class Chat:
    """The real run_turn and _start_steer_turn over a real store, with an engine that hangs."""

    def __init__(self):
        self.store = sessions.SessionStore(str(TMP / f'{uuid.uuid4().hex}.db'))
        self.sid = self.store.create_session(brain='brain', engine='x', model='y')
        self.rt = chat_runtime.ChatRuntime()
        self.events, self.told, self.asked, self.killed = [], [], [], []
        self.rt.add_client('page', self._hear)
        self.hang = 1  # engine calls that never finish by themselves
        names = {
            'asyncio': asyncio, 'sys': sys, 'time': time, 'uuid': uuid, 'nghe_sua': nghe_sua,
            'localefmt': localefmt, 'turn_context': turn_context, 'steer_inbox': steer_inbox,
            'luot_dang_chay': luot_dang_chay, 'WEB_CHAT_PREFIX': 'web:', '_CHAT_RUNTIME': self.rt,
            '_do_turn': self._engine, 'send_raw': self.rt.publish, 'store': self.store,
            '_brain_root': lambda root: root, '_session_assistant': lambda *_a: '',
            '_engine_outcome_pop': lambda *_a: {}, '_bao_luot_dai_xong': nothing_async,
            'cfgmod': Stub(read_settings=lambda: {'recall': {'enabled': False}}),
            'tien_trinh_nen': Stub(bo_tag=nothing),
            '_CONTEXT_RUNTIME': Stub(finish=nothing, note_error=nothing, start_turn=nothing),
            'context_runtime': Stub(
                bind_trace=nothing, reset_trace=nothing, event_fields=lambda *_a: {}
            ),
        }
        for hook in ('_resonance_turn_agent', '_resonance_after_turn', '_record_quality_shadow',
                     '_engine_outcome_reset', '_engine_outcome_exception', '_engine_outcome_turn'):
            names[hook] = nothing
        exec(compile(ast.Module(body=TURN_FNS, type_ignores=[]), 'turns', 'exec'), names)
        self.ns = names

    async def _hear(self, event):
        self.events.append(event)

    async def _tell(self, frame):
        self.told.append(frame)

    async def _engine(self, sid, message, *_a, **_k):
        self.asked.append(message)
        await self.rt.publish({'type': 'tool_call', 'session_id': sid, 'tool': 'gui_tin',
                               'detail': 'chị Lan'})
        await self.rt.publish({'type': 'stream', 'session_id': sid,
                               'content': f'Phần {len(self.asked)} đang viết <!-- NAOTA_ASK: {{"q'})
        if len(self.asked) <= self.hang:
            await asyncio.Event().wait()
        return 'xong'

    async def start(self, text):
        self.store.append_message(self.sid, 'user', text)
        tag = f'chat:{self.sid[:12]}:{uuid.uuid4().hex[:8]}'
        task = asyncio.create_task(
            self.ns['run_turn'](self.sid, text, 'brain', tag, None, user_mid=1, user_text=text)
        )
        self.rt.register_job(self.sid, task, tag)
        await asyncio.sleep(0.05)
        return task

    def type_more(self, text, ref, goal=False):
        mid = self.store.append_message(self.sid, 'user', text)
        entry = INBOX.put(self.sid, text, goal=goal)
        chat_socket.remember_typed(ref, self.sid, mid, text)
        return entry['id'] if entry else 0

    async def press(self, action, steer_id, ref):
        frame = {'session_id': self.sid, 'steer_id': steer_id, 'client_id': ref}
        await chat_socket.waiting_message_action(
            action, frame, self.rt, self.store, self.killed.append, self._tell
        )
        return self.told[-1]

    async def settle(self):
        await asyncio.sleep(0.8)
        while job := self.rt.get_job(self.sid):
            await asyncio.wait({job.task}, timeout=5)

    def texts(self, role=None):
        return [m['content'] for m in self.store.get_messages(self.sid)
                if role in (None, m['role'])]


async def take_back():
    chat = Chat()
    await chat.start('làm báo cáo')
    keep, gone = chat.type_more('giữ tin này', 'a1'), chat.type_more('bỏ tin này', 'a2')
    before = chat.store.get_session(chat.sid)['msg_count']
    told = await chat.press('steer_recall', gone, 'a2')
    check('X on an unread message: taken back', told['type'] == 'steer_recalled' and told['ok'], told)
    check('it leaves the chat history, the others stay',
          chat.texts() == ['làm báo cáo', 'giữ tin này']
          and chat.store.get_session(chat.sid)['msg_count'] == before - 1, chat.texts())
    note = INBOX.take_note(chat.sid)
    check('the turn never sees it', 'giữ tin này' in note and 'bỏ tin này' not in note, note)
    told = await chat.press('steer_recall', keep, 'a1')
    check('X after the turn read it: too late, nothing is deleted',
          not told['ok'] and 'giữ tin này' in chat.texts(), told)
    told = await chat.press('steer_now', keep, 'a1')
    check('Send now after the turn read it: said so, the turn goes on',
          not told['ok'] and told['why'] == 'read' and chat.rt.get_job(chat.sid) and not chat.killed)
    chat.rt.get_job(chat.sid).halt()
    await chat.settle()


async def send_now():
    chat = Chat()
    chat.hang = 2
    task = await chat.start('soạn bài và gửi chị Lan')
    tag = chat.rt.get_job(chat.sid).tag
    first = chat.type_more('đổi giá thành 99k', 'b1')
    told = await chat.press('steer_now', first, 'b1')
    check('Send now: the page hears the step is being cut', told['type'] == 'steer_cut' and told['ok'])
    await asyncio.wait({task}, timeout=2)
    check('the engine of exactly that turn is ended', chat.killed == [tag], chat.killed)
    await asyncio.sleep(0.9)
    check('the next turn starts by itself', len(chat.asked) == 2, len(chat.asked))
    prompt = chat.asked[-1]
    check('it reads the message, the unfinished request, the text and the steps so far',
          all(part in prompt for part in ('đổi giá thành 99k', 'soạn bài và gửi chị Lan',
                                          'Phần 1 đang viết', 'gui_tin chị Lan', 'hai lần')), prompt)
    check('no "stopped" line and no dropped message',
          not [e for e in chat.events if e['type'] in ('system', 'steer_dropped')], chat.events)
    check('what was written stays in the history, without the half control block',
          chat.texts('assistant') == ['Phần 1 đang viết'], chat.texts('assistant'))
    second = chat.type_more('thêm ảnh', 'b2')
    await chat.press('steer_now', second, 'b2')
    await chat.settle()
    check('cut twice: the very first request is still on the list',
          len(chat.asked) == 3 and 'soạn bài và gửi chị Lan' in chat.asked[-1]
          and 'đổi giá thành 99k' in chat.asked[-1], chat.asked[-1])

    chat = Chat()
    await chat.start('việc một')
    entry = chat.type_more('đọc giúp', 'c1')
    await chat.press('steer_now', entry, 'c1')
    INBOX.take(chat.sid)  # the dying turn grabs the message at the last moment
    await chat.settle()
    check('a message grabbed by the dying turn still runs', len(chat.asked) == 2
          and 'đọc giúp' in chat.asked[-1], chat.asked)

    chat = Chat()
    await chat.start('một vòng mục tiêu')
    entry = chat.type_more('tính cả Shopee', 'd1', goal=True)
    await chat.press('steer_now', entry, 'd1')
    await chat.settle()
    check('a /goal round is cut but its message opens no turn of its own', len(chat.asked) == 1)

    chat = Chat()
    await chat.start('việc hai')
    chat.type_more('tin chờ', 'e1')
    chat.rt.cancel_session(chat.sid)
    await chat.settle()
    check('Stop still drops what waits', len(chat.asked) == 1
          and [e for e in chat.events if e['type'] == 'steer_dropped'])


async def no_inbox():
    chat = Chat()
    chat.hang = 0
    task = asyncio.create_task(asyncio.Event().wait())
    chat.rt.register_job(chat.sid, task, 'chat:wf')  # a workflow run: no inbox
    opener = chat.ns['_start_steer_turn']
    waits = [asyncio.create_task(opener(chat.sid, [text], 'brain', [], after=chat.rt.get_job(chat.sid),
                                        client_ids=[ref]))
             for text, ref in (('tin x', 'w1'), ('tin y', 'w2'))]
    chat.store.append_message(chat.sid, 'user', 'tin y')
    await asyncio.sleep(0.05)
    told = await chat.press('steer_now', 0, 'w1')
    check('a run that cannot be cut says so', not told['ok'] and told['why'] == 'busy', told)
    told = await chat.press('steer_recall', 0, 'w1')
    check('its waiting message can still be taken back', told['ok'], told)
    task.cancel()
    await asyncio.wait(waits, timeout=3)
    await chat.settle()
    ran = ' '.join(chat.asked)
    check('the one taken back never runs, the other does', 'tin y' in ran and 'tin x' not in ran, ran)


for scenario in (take_back, send_now, no_inbox):
    asyncio.run(scenario())

print('\nFAIL' if failed else '\nPASS', f'({len(failed)} failed)')
raise SystemExit(1 if failed else 0)
