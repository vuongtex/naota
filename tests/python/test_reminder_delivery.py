"""Guard: a mode=task reminder sends the owner its result, never its own instruction."""

# Run it with `python tests/run.py reminder_delivery`.

import _paths  # noqa: F401  - puts server/ on sys.path (see _paths.py)
import asyncio
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-reminder-delivery-state-')

from reminders import RemindersDeps, RemindersFeature  # noqa: E402

OWNER_CHAT = '123'
BRAIN_DIR = tempfile.mkdtemp(prefix='naota-reminder-delivery-brain-')

# The brief a task reminder hands the engine. Only the engine should ever read it.
HIDDEN_INSTRUCTION = (
    'Bạn là Coach Mục Tiêu. Mở/tạo Daily Log rồi hỏi user trọng tâm '
    'quan trọng nhất hôm nay và Big 3.'
)
ENGINE_REPLY = (
    'Hôm nay 27/07/2026, việc quan trọng nhất anh muốn chốt là gì? '
    'Và Big 3 hôm nay của anh là gì?'
)

failed_labels = []
sent_messages = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failed_labels.append(label)


def write_text_file(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


async def capture_message(chat_id, text):
    sent_messages.append((chat_id, text))
    return True, ''


def no_system_prompt(_brain):
    return ''


def no_aux_model():
    return None


def no_scheduler_brains():
    return []


def build_feature():
    """A RemindersFeature wired to the temp brain, with Telegram replaced by a recorder."""
    return RemindersFeature(
        RemindersDeps(
            brain_root=lambda _brain: BRAIN_DIR,
            atomic_write_text=write_text_file,
            send_telegram=capture_message,
            build_system_prompt=no_system_prompt,
            aux_model=no_aux_model,
            safe_tools=[],
            readonly_tools=[],
            scheduler_brains=no_scheduler_brains,
        )
    )


feature = build_feature()


def engine_answering(answer, error):
    """A stand-in for `_run_task` that always returns the given (answer, error) pair.

    Reminders share the three permission levels loops have, so `_run_task` also gets a level
    argument; the stand-in accepts it, keeping this test about delivery and not the signature.
    """

    async def run(_brain, _text, _muc_quyen=''):
        return answer, error

    return run


async def fire_task_reminder(reminder_id, engine):
    """Fire a mode=task reminder through `engine`, return the last (chat, text) sent."""
    feature._run_task = engine
    await feature._fire(
        BRAIN_DIR,
        {
            'id': reminder_id,
            'mode': 'task',
            'text': HIDDEN_INSTRUCTION,
            'label': 'Coach buổi sáng',
            'chat_id': OWNER_CHAT,
        },
    )
    return sent_messages[-1]


async def scenario():
    chat, text = await fire_task_reminder('r_test_ok', engine_answering(ENGINE_REPLY, ''))
    check('task chạy xong thì chỉ gửi kết quả', (chat, text) == (OWNER_CHAT, ENGINE_REPLY))
    check('task chạy xong không để lộ lời dặn nội bộ', HIDDEN_INSTRUCTION not in text)
    check("task chạy xong không còn chữ 'Naota đã làm' ở đầu", 'Naota đã làm' not in text)

    _chat, text = await fire_task_reminder('r_test_error', engine_answering('', 'engine timeout'))
    check('task lỗi thì báo lỗi gọn', 'engine timeout' in text)
    check('task lỗi cũng không để lộ lời dặn nội bộ', HIDDEN_INSTRUCTION not in text)

    # An ordinary notify reminder still sends the words it was given.
    notify = {'id': 'r_test_notify', 'mode': 'notify', 'text': 'Uống thuốc', 'chat_id': OWNER_CHAT}
    await feature._fire(BRAIN_DIR, notify)
    last_text = sent_messages[-1][1]
    check('nhắc kiểu notify vẫn gửi nguyên lời nhắc', last_text == '⏰ Nhắc bạn: Uống thuốc')


asyncio.run(scenario())

if failed_labels:
    print(f'\nFAIL - test_reminder_delivery: {len(failed_labels)} lỗi: {failed_labels}')
    sys.exit(1)
print('\nOK - test_reminder_delivery: tất cả pass')
