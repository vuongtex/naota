"""Regression: a mode=task reminder whose answer starts or ends with [SILENT] posts nothing.

Script jobs already kept quiet on [SILENT]. Task reminders did not: a watcher firing every ten
minutes pushed its empty "[SILENT] ..." answer to Telegram or the web chat on each idle run.
The answer must still be written onto the reminder record, so every run can be looked at later.
"""

# Run it with `python tests/run.py reminder_task_silent`.

import _paths  # noqa: F401  - puts server/ on sys.path (see _paths.py)
import asyncio
import json
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-reminder-silent-state-')

from reminders import RemindersDeps, RemindersFeature, _now  # noqa: E402

BRAIN = tempfile.mkdtemp(prefix='naota-reminder-silent-brain-')
STORE_FILE = os.path.join(BRAIN, 'Naota', 'reminders.json')
CHAT = 'web:abc'
WATCH_CRON = '*/10 7-22 * * *'

failures = []
delivered = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def write_text_file(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text)


async def capture_message(chat_id, text):
    delivered.append((chat_id, text))
    return True, ''


def no_system_prompt(_brain):
    return ''


def no_aux_model():
    return None


def no_scheduler_brains():
    return []


feature = RemindersFeature(
    RemindersDeps(
        brain_root=lambda _brain: BRAIN,
        atomic_write_text=write_text_file,
        send_telegram=capture_message,
        build_system_prompt=no_system_prompt,
        aux_model=no_aux_model,
        safe_tools=[],
        readonly_tools=[],
        scheduler_brains=no_scheduler_brains,
    )
)


def stored_record(reminder_id):
    """Read the reminder straight from the JSON file the feature wrote."""
    with open(STORE_FILE, encoding='utf-8') as handle:
        records = json.load(handle)['reminders']
    return next(record for record in records if record['id'] == reminder_id)


def due_task(reminder_id, cron):
    """A task reminder that came due a second ago, optionally on a repeating schedule."""
    task = {
        'id': reminder_id,
        'mode': 'task',
        'text': 'watch the incident inbox',
        'label': 'Incident watcher',
        'chat_id': CHAT,
        'status': 'pending',
        'due_at': _now() - 1,
    }
    return {**task, 'cron': cron} if cron else task


async def fire_with_answer(reminder_id, engine_answer, cron=None):
    """Store a due task reminder, fire it with a fixed engine answer, return what got sent."""
    task = due_task(reminder_id, cron)
    store = feature._load(BRAIN)
    store['reminders'].append(dict(task))
    feature._save(BRAIN, store)

    async def fixed_engine(_brain, _text, _muc_quyen=''):
        return engine_answer, ''

    feature._run_task = fixed_engine
    sent_before = len(delivered)
    await feature._fire(BRAIN, task)
    return delivered[sent_before:]


async def flag_at_start():
    idle_answer = '[SILENT] no new incident tickets'
    sent = await fire_with_answer('r_silent', idle_answer, cron=WATCH_CRON)
    expect('task answering [SILENT] sends nothing', sent == [])
    record = stored_record('r_silent')
    expect('silent task result is still saved on the record', record.get('result') == idle_answer)
    expect('silent task records no error', record.get('error') == '')
    expect('silent cron task is rescheduled', record.get('status') == 'pending')

    sent = await fire_with_answer('r_silent_md', '  **[SILENT]** nothing to do')
    expect('[SILENT] wrapped in markdown emphasis also stays quiet', sent == [])


async def real_answers():
    # A real answer goes out, and so does one that only mentions the flag in passing.
    real_answer = 'Opened ticket su-co-42 and asked the staff group to confirm.'
    sent = await fire_with_answer('r_normal', real_answer)
    expect('ordinary task result is still sent', sent == [(CHAT, real_answer)])
    expect(
        'ordinary task result is saved on the record',
        stored_record('r_normal').get('result') == real_answer,
    )

    in_passing = 'Found 1 ticket. Idle runs answer [SILENT], this one did not.'
    sent = await fire_with_answer('r_mention', in_passing)
    expect('[SILENT] mentioned mid-answer does not mute the result', sent == [(CHAT, in_passing)])


async def flag_at_end():
    # Taken from a real run: the model wrote one sentence and put the flag LAST, so the bell got
    # "Tôi sẽ đọc quy trình và kiểm tra các lượt POSCake bị lỗi. [SILENT]".
    trailing = 'Tôi sẽ đọc quy trình và kiểm tra các lượt POSCake bị lỗi.\n\n[SILENT]'
    sent = await fire_with_answer('r_trailing', trailing)
    expect('[SILENT] closing the answer also stays quiet', sent == [])
    expect(
        'trailing-flag result is still saved on the record',
        stored_record('r_trailing').get('result') == trailing,
    )
    sent = await fire_with_answer('r_trailing_inline', 'Không có lượt lỗi mới. **[SILENT]**')
    expect('[SILENT] at the end of the last line stays quiet', sent == [])


async def run_all():
    await flag_at_start()
    await real_answers()
    await flag_at_end()


asyncio.run(run_all())

if failures:
    print(f'\nFAIL - test_reminder_task_silent: {len(failures)} failed: {failures}')
    sys.exit(1)
print('\nOK - test_reminder_task_silent: all pass')
