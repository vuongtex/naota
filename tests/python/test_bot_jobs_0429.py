"""A job a chatbot created belongs to that bot.

The case: the Tasks page listed every job under Naota Core, although most were created by the
owner's Zalo assistant bot. Expected:
  - a dedicated bot's turn carries `bot_id` in turn_context (a string, so no hook can change it for
    the next reader);
  - naota_schedule stamps the bot on a reminder (bot_id in POST /reminders) and on a loop (bot_id:
    in the frontmatter), naota_task stamps a Kanban job created_by "bot:<id>", and the owner's own
    turns stamp nothing;
  - reminders keep and show bot_id, loops keep it across a save, repeat hints still see bot jobs;

Which bot an unmarked job goes to, and how the stats count it: test_bot_jobs.py and
test_bot_job_sources.py.

Run:
    python tests/python/test_bot_jobs_0429.py
"""

from _paths import ROOT  # noqa: E402  (also puts server/ on sys.path)
import asyncio, importlib.util, tempfile, time  # noqa: E401
from pathlib import Path
from types import SimpleNamespace

import reminders, self_improve, turn_context  # noqa: E401,E402
from task_store import TaskStore  # noqa: E402

failed = []


def check(label, passed, detail=''):
    print(
        ('ok   ' if passed else 'FAIL ') + label + ('' if passed or not detail else f'  [{detail}]')
    )
    if not passed:
        failed.append(label)


def load_system_plugin(name):
    module_name = 'plugin_' + name.replace('-', '_')
    spec = importlib.util.spec_from_file_location(
        module_name, ROOT / 'system' / 'plugins' / name / 'plugin.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_text(path, text):
    Path(path).write_text(text, encoding='utf-8')


BOT_ID = 'bot_vu'

# ---- the turn context ----
bot_turn = turn_context.from_meta('zalo_personal', {'chat_id': 'c1', 'user_id': 'u1'}, la_chu=False)
bot_turn['bot_id'] = BOT_ID
context_token = turn_context.bind(bot_turn)
reader_copy = turn_context.current()
reader_copy['bot_id'] = 'bot_evil'
check(
    'the bot of the turn can be read, and a reader cannot change it',
    turn_context.current()['bot_id'] == BOT_ID,
)

# ---- naota_schedule ----
schedule_plugin = load_system_plugin('naota-schedule')
check('naota_schedule reads the bot of the turn', schedule_plugin._turn_bot() == BOT_ID)
posted = {}


async def capture_post(payload, brain_name=''):
    posted.update(payload)
    return 'ok'


schedule_plugin._post_reminder = capture_post
vault = Path(tempfile.mkdtemp(prefix='naota-botjobs-'))


def schedule(spec):
    asyncio.run(schedule_plugin._do_create(str(vault), spec))


schedule({'name': 'Báo cáo', 'prompt': 'Gửi báo cáo', 'schedule': '0 7 * * *'})
check('a reminder made in a bot turn carries bot_id', posted.get('bot_id') == BOT_ID, posted)
schedule({'name': 'Soi đơn', 'prompt': 'Soi đơn mới', 'schedule': '2 tiếng', 'chat_id': 'zalo:c1'})
loop_file_text = (vault / 'Naota' / 'loops' / 'soi-don.md').read_text(encoding='utf-8')
check(
    'a loop made in a bot turn carries bot_id in its frontmatter',
    'bot_id: "bot_vu"' in loop_file_text,
    loop_file_text,
)

# ---- naota_task ----
task_plugin = load_system_plugin('naota-task')
enqueued = {}


class RecordingTasks:
    deps = SimpleNamespace(workflows_dir=lambda v: str(vault / 'workflows'))
    store = SimpleNamespace(get_task=lambda tid: {'created_at': time.time(), 'status': 'triage'})

    def enqueue(self, *args):
        enqueued['created_by'] = args[7]
        return 't_1'

    def board_view(self, v):
        return {'orchestration': 'auto'}


task_plugin._feature = lambda: (RecordingTasks(), '')
TOOL_CONTEXT = SimpleNamespace(vault_root=str(vault))
task_plugin._them({'title': 'Gom đơn', 'chat_id': 'c1'}, TOOL_CONTEXT)
check(
    'a Kanban job made in a bot turn is created by bot:<id>',
    enqueued.get('created_by') == 'bot:bot_vu',
    enqueued,
)
turn_context.reset(context_token)
posted.clear()
schedule({'name': 'Nhắc chủ', 'prompt': 'Nhắc', 'schedule': '0 8 * * *'})
task_plugin._them({'title': 'Việc của chủ', 'chat_id': 'c9'}, TOOL_CONTEXT)
check(
    "the owner's own turn stamps nothing",
    'bot_id' not in posted and enqueued.get('created_by') == 'chat',
    (posted, enqueued),
)

# ---- the reminders store ----
reminder_feature = reminders.RemindersFeature.__new__(reminders.RemindersFeature)
reminder_feature.deps = SimpleNamespace(
    brain_root=lambda b: str(vault), atomic_write_text=write_text
)
reminder_feature._dang_chay = set()
reminder_feature._load = lambda brain: {'reminders': []}
stored = {}
reminder_feature._save = lambda brain, data: stored.update(data)
reminder_feature._register = lambda brain: None
reminder_feature.notify_status = lambda: (True, '')
made = reminder_feature._create(
    'b', 'Gửi báo cáo', delay_min=5, created_by='naota_schedule', bot_id=BOT_ID
)
malformed = reminder_feature._create('b', 'x', delay_min=5, bot_id='../../etc')
shown = reminder_feature._view(made)
check(
    'a reminder keeps its bot and shows who made it',
    shown['bot_id'] == BOT_ID and shown['created_by'] == 'naota_schedule',
)
check('a malformed bot id is dropped', 'bot_id' not in malformed)

# ---- a loop keeps bot_id across a save ----
LOOPS_DIR = vault / 'Naota' / 'loops'
loop_feature = self_improve.LoopFeature.__new__(self_improve.LoopFeature)
loop_feature.deps = SimpleNamespace(atomic_write_text=write_text)
loop_feature._loops_dir = lambda brain: LOOPS_DIR
loop_feature._loop_path = lambda brain, slug: LOOPS_DIR / f'{slug}.md'
loop = loop_feature._norm_loop(
    {'name': 'Soi đơn', 'bot_id': BOT_ID, 'goal': 'custom'}, 'Soi đơn mới', 'soi-don'
)
check('a loop file is read together with its bot', loop['bot_id'] == BOT_ID)
loop['enabled'] = True
loop_feature.save_loop('b', loop)
check(
    'a loop keeps its bot when saved again (toggle, edit)',
    ('bot_id: bot_vu' in (LOOPS_DIR / 'soi-don.md').read_text(encoding='utf-8')) is True,
)
hint_store = TaskStore(Path(tempfile.mkdtemp()) / 'k.sqlite3')
hint_brain = str(Path(tempfile.mkdtemp()).resolve())
for _ in range(3):
    hint_store.enqueue(
        hint_brain, 'Tổng hợp đơn Zalo', 'x', created_by='bot:bot_vu', dedupe_title=False
    )
check(
    'repeat hints still see the jobs a bot made',
    bool(hint_store.repeat_hints(hint_brain)),
    hint_store.repeat_hints(hint_brain),
)

print(f'\n{len(failed)} failed' if failed else '\nall passed')
raise SystemExit(1 if failed else 0)
