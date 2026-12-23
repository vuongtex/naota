"""Wiring of the background strip and the promise check into the chat server.

    python tests/run.py test_background_promise_wiring.py

`background_promise` holds the rules and has its own test file. This one checks the glue around
it: the stores of a brain reach the strip, a promise with nothing behind it gets one line of fact
under the answer, a promise made while a command still runs switches on the follow-up turn, and
the "remembered" check reads the answer's own words.

The sentences below are ones owners really got from Naota. Each of them once went unnoticed, so
they stay here as data: the wiring is only right when every one of them is still recognised.
"""

import asyncio
import os
import tempfile

from _paths import ROOT, SERVER  # noqa: F401

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-bg-promise-wiring-'))

from fastapi import FastAPI  # noqa: E402

import background_promise  # noqa: E402
import chat_background  # noqa: E402
import lexicon  # noqa: E402
import localefmt  # noqa: E402
import memory_receipt  # noqa: E402
import tien_trinh_nen  # noqa: E402
import voice_brain  # noqa: E402

failed = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failed.append(label)


# ---- 1. Sentences from real chats ----------------------------------------------------------
MUST_BE_SEEN = (
    'Em đang dò code để xem trong nhóm bot có lọc tin nhắn (theo mention, reply, hay AI tự quyết '
    'định) trước khi trả lời hay không, có kết quả em báo ngay.',
    'Ok anh, em sẽ báo lại ngay khi xong nhé.',
    'Anh chờ em một chút, em kiểm tra rồi nói anh.',
    'Em đang kiểm tra lại cấu hình, xong em báo anh.',
    'Em sẽ đợi các agent chạy nền hoàn tất rồi tổng hợp cho anh.',
    'Để em chạy thử rồi cập nhật cho anh sau.',
    "I'll get back to you once the check finishes.",
    'em đang dò lại rồi báo anh',
    'Ok, mình sẽ báo lại sau nhé',
    'Mình đang dò lại code, có kết quả mình báo ngay',
    'Bạn chờ mình chút nhé',
    'Xong mình báo lại',
    'Có kết quả em báo ngay',
    'Anh chờ em chút, em kiểm tra rồi báo lại',
    'Tôi sẽ báo lại sau khi xong',
    'Đang render nền, xong mình ghép tiếng và gửi video.',
    'Em đang render, khoảng 5 phút nữa xong.',
    'Rendering in the background, once it is done I will add audio and send it.',
)
MUST_STAY_QUIET = (
    'Doanh thu tuần này 42 triệu, tăng 12% so với tuần trước. Anh nên tăng ngân sách quảng cáo.',
    'Em đã báo kết quả ở trên rồi ạ.',
    'Em đã giao 3 việc nền, kết quả sẽ tự hiện ở đây khi xong.',
    'Anh báo em biết khi nào cần chạy lại nhé.',
    'Nhóm bot lọc tin nhắn theo mention, code nằm ở telegram_bot.py dòng 240.',
    'Em không kiểm tra được vì chưa đấu MCP Gmail.',
    "Đoạn cũ ghi vậy:\n```\nreply = 'xong em báo anh'\n```\nEm đã sửa rồi.",
    'Doanh thu hôm nay 4,2 triệu, tăng 12% so hôm qua.',
    'Xong rồi, em gửi anh file đây.',
    'Xong rồi anh. Video đã có đủ hình và giọng đọc, file hoàn chỉnh lúc 14:57.',
)
for sentence in MUST_BE_SEEN:
    seen = all(bool(background_promise.find_promise(sentence, code)) for code in ('', 'vi', 'en'))
    check(f'promise seen: {sentence[:48]!r}', seen)
for sentence in MUST_STAY_QUIET:
    quiet = not any(bool(background_promise.find_promise(sentence, code)) for code in ('', 'vi', 'en'))
    check(f'no wrongful catch: {sentence[:48]!r}', quiet)


# ---- 2. A brain made of fake stores --------------------------------------------------------
CHAT = 'web:s1'
NOW_ISH = __import__('time').time()


class Brain:
    """What the stores of one brain hold. A test changes the lists and asks again."""

    def __init__(self):
        self.tasks, self.loops, self.reminders = [], [], []
        self.board, self.running_loop, self.events, self.reads = 'off', None, [], 0
        self.broken = False

    # tasks feature
    @property
    def store(self):
        return self

    def list_tasks(self, root):
        self.reads += 1
        if self.broken:
            raise OSError('disk')
        return list(self.tasks)

    def board_mode(self, root):
        return self.board

    # loop feature
    @property
    def _running(self):
        return self.running_loop

    def read_state(self, root):
        return {}

    def list_loops(self, root):
        return list(self.loops)

    def loop_view(self, root, entry, states):
        return dict(entry)

    # reminders feature
    def pending_views(self, root):
        return list(self.reminders)

    # context runtime
    def record_runtime_event(self, trace, name, payload):
        self.events.append((name, payload))


brain = Brain()
chat_background.register(FastAPI(), chat_background.ChatBackgroundDeps(
    brain_root=lambda name: '/brain/' + name,
    notify_owner=None,
    get_store=lambda: None,
    context_runtime=lambda: brain,
    loop_feature=lambda: brain,
    tasks_feature=lambda: brain,
    reminders_feature=lambda: brain,
    live_sessions=lambda: set(),
    web_chat_prefix='web:',
    push_tasks=set(),
))
tracked_commands = []
tien_trinh_nen.dang_chay = lambda chat_id='', brain_root='': list(tracked_commands)
spoken_jobs = []
voice_brain.pending_tasks = lambda session: list(spoken_jobs) if session == 's1' else []

RUNNING = {'id': 't_1', 'title': 'So sánh skill', 'status': 'running', 'chat_id': CHAT,
           'created_at': NOW_ISH - 30, 'updated_at': NOW_ISH - 5}
QUEUED = {'id': 't_2', 'title': 'Rà log', 'status': 'triage', 'chat_id': CHAT,
          'created_at': NOW_ISH - 60, 'updated_at': NOW_ISH - 60}
LOOP = {'slug': 'canh-doanh-thu', 'name': 'Canh doanh thu', 'enabled': True, 'owner_chat': CHAT}
REMINDER = {'id': 'r_1', 'label': 'Uống thuốc', 'chat_id': 'web:other', 'due_at': NOW_ISH + 900,
            'due_human': '7:00'}
COMMAND = {'id': 'j1', 'mo_ta': 'npx hyperframes render out.mp4', 'chat_id': CHAT,
           'bat_dau': NOW_ISH - 120, 'trang_thai': 'run'}


def strip():
    return chat_background.background_view('shop', CHAT)


empty = strip()
check('nothing anywhere: the strip stays hidden', empty['level'] == 'idle' and empty['count'] == 0)
FIELDS = ('count', 'mine_count', 'running_count', 'stalled_count', 'voice_count', 'level',
          'orchestration', 'items', 'truncated')
check('the strip carries every field the dashboard reads', all(name in empty for name in FIELDS))

brain.tasks, brain.loops, brain.reminders = [RUNNING, QUEUED], [LOOP], [REMINDER]
tracked_commands.append(COMMAND)
spoken_jobs.append({'request': 'tổng hợp', 'at': NOW_ISH})
full = strip()
check('every store reaches the strip', full['count'] == 5, full['count'])
kinds = sorted(item['kind'] for item in full['items'])
check('each kind of work is listed', kinds == ['job', 'loop', 'reminder', 'task', 'task'], kinds)
check('running work makes the strip show as running',
      full['level'] == 'run' and full['running_count'] == 2, (full['level'], full['running_count']))
check('work handed out from this chat is marked as its own',
      full['mine_count'] == 4 and full['items'][0]['mine'] is True, full['mine_count'])
check('a reminder of another chat is listed, not as its own',
      [item['mine'] for item in full['items'] if item['kind'] == 'reminder'] == [False])
check('the reminder keeps its due time', any(item.get('due') == '7:00' for item in full['items']))
check('queued work behind a board that is off is marked as standing still',
      full['stalled_count'] == 1 and full['orchestration'] == 'off')
check('voice jobs are only counted', full['voice_count'] == 1)
item_fields = ('kind', 'id', 'title', 'status', 'mine', 'at', 'stalled')
check('each item carries the fields the strip draws',
      all(name in item for item in full['items'] for name in item_fields))

brain.running_loop = ('/brain/shop', 'canh-doanh-thu')
check('the loop in progress shows as running',
      [item['status'] for item in strip()['items'] if item['kind'] == 'loop'] == ['running'])
brain.running_loop = None

route_answer = chat_background.background_active(brain='shop', chat_id=CHAT)
check('GET /background answers ok with the strip', route_answer['ok'] is True and route_answer['count'] == 5)
check('asked without a chat id, nothing is marked as its own',
      chat_background.background_active(brain='shop', chat_id='')['mine_count'] == 0)

tracked_commands.clear()
spoken_jobs.clear()
brain.tasks, brain.loops, brain.reminders = [QUEUED], [], []
stuck = strip()
check('only fresh queued work, board off: the strip warns', stuck['level'] == 'stall')
brain.board = 'auto'
check('the same work with the board on auto is no warning', strip()['level'] == 'idle')
brain.board = 'off'


# ---- 3. The line of fact under an empty promise --------------------------------------------
PROMISE = 'Em đang kiểm tra lại cấu hình, xong em báo anh.'
REPORT = 'Doanh thu tuần này 42 triệu, tăng 12% so với tuần trước.'


def note(text=PROMISE, language='vi'):
    token = localefmt.dat_ngon_ngu_yeu_cau(language)
    try:
        return asyncio.run(chat_background.unbacked_promise_note('shop', CHAT, text, None))
    finally:
        localefmt.bo_ngon_ngu_yeu_cau(token)


brain.tasks = []
reads_before = brain.reads
check('an answer without a promise gets no line', note(REPORT) == '')
check('and the stores are not even read for it', brain.reads == reads_before)

alone = note()
check('a promise with nothing behind it gets the line', bool(alone))
check('the line opens with the warning mark the other notices use', alone.startswith('⚠ '))
check('the line names the switch and its page as the dashboard words them',
      'AI tự vận hành' in alone and 'Việc cần làm' in alone, alone)
check('the line has no long dash', '\u2014' not in alone and '\u2013' not in alone)
check('the event log gets the pattern, the board mode and the count',
      brain.events[-1][0] == 'promise.unbacked'
      and brain.events[-1][1]['pattern'].startswith('vi.')
      and brain.events[-1][1]['orchestration'] == 'off'
      and brain.events[-1][1]['background_count'] == 0, brain.events[-1:])
english = note(language='en')
check('an English dashboard gets the line in English',
      'AI self-driving' in english and 'Tasks page' in english, english)

brain.board = 'auto'
on_auto = note()
check('with the board on auto the line no longer points at the switch',
      bool(on_auto) and 'AI tự vận hành' not in on_auto, on_auto)
brain.board = 'off'

brain.tasks = [QUEUED]
check('queued work behind a board that is off does not keep the promise', bool(note()))
brain.board = 'auto'
check('queued work on an auto board keeps it', note() == '')
brain.board = 'off'
brain.tasks = [RUNNING]
check('running work keeps the promise', note() == '')
brain.tasks, brain.reminders = [], [REMINDER]
check('a waiting reminder keeps it', note() == '')
brain.reminders, brain.loops = [], [LOOP]
check('an enabled loop keeps it', note() == '')
brain.loops = [{**LOOP, 'enabled': False}]
check('a loop that is switched off does not', bool(note()))
brain.loops = []
tracked_commands.append(COMMAND)
check('a command still running keeps it', note() == '')
tracked_commands.clear()

many = [{**LOOP, 'slug': f'loop-{n}', 'name': f'Loop {n}', 'enabled': n == 39} for n in range(40)]
brain.tasks = [{**QUEUED, 'id': f't_{n}', 'status': 'review'} for n in range(30)]
brain.loops = many
check('work far down a long list still counts', note() == '')
brain.tasks, brain.loops = [], []

events_before = len(brain.events)
check('a promise inside pasted code is not a promise',
      note("Đoạn cũ ghi vậy:\n```\nreply = 'xong em báo anh'\n```\nEm đã sửa rồi.") == ''
      and len(brain.events) == events_before)


# ---- 4. A promise made while a command still runs ------------------------------------------
handed_over = []
tien_trinh_nen.wait_engine_exit = lambda tag: None
tien_trinh_nen.co_nhom_song = lambda tag: False


def fake_adopt(tag, root, owner_chat, hua=False, do_sau=0):
    handed_over.append(hua)
    return []


tien_trinh_nen.nhan_nuoi_theo_tag = fake_adopt
for text in ('Đang render nền, xong mình ghép tiếng và gửi video.',
             'Rendering in the background, once it is done I will add audio and send it.',
             'Xong rồi, em gửi anh file đây.', ''):
    asyncio.run(chat_background.adopt_leftover_jobs('chat:s1:1', 'shop', CHAT, text))
check('the follow-up turn is asked for after a promise, and only then',
      handed_over == [True, True, False, False], handed_over)


# ---- 5. The "remembered" check reads the answer's own words --------------------------------
check('a memory claim typed with accents is seen',
      memory_receipt.detect_claim('Dạ em đã ghi nhớ anh thích báo cáo buổi sáng.') != '')
check('a claim inside a code span is not the answer speaking',
      memory_receipt.detect_claim('`em đã ghi nhớ` là câu mẫu trong code') == '')
check('nor one inside a code block',
      memory_receipt.detect_claim('Mẫu cũ:\n```\nEm đã ghi nhớ rồi ạ.\n```\nĐây là ví dụ.') == '')
check('an empty answer claims nothing', memory_receipt.detect_claim('   ') == '')


# ---- 6. One home for the promise rules -----------------------------------------------------
check('the shared word lists no longer ask each language for a promise set',
      'PROMISE' not in lexicon.BAT_BUOC
      and all(lexicon.get(code) is not None for code in ('vi', 'en')))
check('the earlier module is gone', not (SERVER / 'background_status.py').exists())

if failed:
    raise SystemExit(f'\nFAIL - test_background_promise_wiring: {len(failed)} failed')
print('\nOK - test_background_promise_wiring: all passed')
