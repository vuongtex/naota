"""naota_schedule: the list shows paused schedules, and a script job made in a chat belongs to it.

Run:
    python tests/python/test_schedule_tool_list_and_script_owner.py
"""

from _paths import ROOT  # noqa: E402
import asyncio, importlib.util, os, tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-schedule-list-state-')

import memory_layout, reminders, turn_context  # noqa: E402,E401

failures = []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


where = ROOT / 'system/plugins/naota-schedule/plugin.py'
spec = importlib.util.spec_from_file_location('naota_schedule_plugin', where)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

brain = Path(tempfile.mkdtemp(prefix='naota-schedule-list-brain-'))
(brain / 'Naota' / 'scripts').mkdir(parents=True)
(brain / 'Naota' / 'scripts' / 'canh.py').write_text('print(1)', encoding='utf-8')
store = reminders.RemindersFeature(
    reminders.RemindersDeps(
        brain_root=lambda _b: str(brain),
        atomic_write_text=memory_layout.atomic_write_text,
        send_telegram=None,
        build_system_prompt=lambda _b: '',
        aux_model=lambda: None,
        readonly_tools=[],
        safe_tools=[],
        scheduler_brains=lambda: ['b'],
    )
)


async def call_store(method, path, json=None, params=None, data=None):
    endpoint = next(
        r.endpoint for r in store.router.routes if r.path == path and method in r.methods
    )
    if json is not None:
        return await endpoint(json), None
    return endpoint(**(params or data)), None


tool._store_call = call_store

running = store._create('b', 'gửi báo cáo', cron='0 7 * * *', label='Báo cáo')
paused = store._create('b', 'soi giá', cron='0 9 * * *', label='Soi giá')
store.pause('b', paused['id'], True)
listed = asyncio.run(tool._do_list(str(brain)))
row = next((line for line in listed.splitlines() if paused['id'] in line), '')
expect('a paused schedule is listed', bool(row), listed)
expect('and is marked as paused', 'TẠM NGHỈ' in row, row)
expect('a running one is not', 'TẠM NGHỈ' not in next(l for l in listed.splitlines() if running['id'] in l))


async def make_in_chat():
    token = turn_context.bind(
        {'kenh': 'dashboard', 'session_id': 's1', 'assistant': 'lan', 'bot_id': 'bot_vu'}
    )
    try:
        return await tool._do_create(str(brain), {'name': 'Canh', 'script': 'canh.py', 'schedule': '5m'})
    finally:
        turn_context.reset(token)


reply = asyncio.run(make_in_chat())
job = next(r for r in store._load('b')['reminders'] if r['mode'] == 'script')
expect('a script job is filed under the assistant and the chatbot of its chat', (job.get('agent'), job.get('bot_id')) == ('lan', 'bot_vu'), job)
expect('its results come back to the chat that asked', job['chat_id'] == 'web:s1', job['chat_id'])
expect('the reply does not claim a model runs it', 'vai trợ lý' not in reply and 'lan' in reply, reply)

folder = brain / 'Naota' / 'loops'
folder.mkdir()
(folder / 'tin.md').write_text('---\nname: Tin\nenabled: true\n---\nđọc tin\n', encoding='utf-8-sig')
expect('a loop file saved by Notepad (BOM) is listed', '[tin]' in asyncio.run(tool._do_list(str(brain))))
expect('and can be edited', 'ERROR' not in tool._update_loop_file(str(brain), 'tin', {'name': 'Tin mới'}))

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
