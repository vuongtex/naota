"""Bundled plugin naota-mine: the owner adds and ticks their own tasks and habits from chat, on any engine.

Pinned behaviour:
  - op=add stores a task, or a habit with a weekday repeat, in the Mine store of the current brain;
  - op=list shows what is due today, habits with their streak;
  - op=check ticks ONE matching item, marked by="naota"; a name that fits several asks back and ticks nothing;
  - every writing op needs `safe`, so a read-only (suggest) reminder can list but never change;
  - no brain gives a clear error instead of falling back to the default brain.

Run:
    python tests/python/test_naota_mine_plugin.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import importlib.util
import tempfile
from datetime import date
from pathlib import Path

import my_tasks  # noqa: E402
import plugins_host  # noqa: E402

PLUGIN_DIR = ROOT / 'system' / 'plugins' / 'naota-mine'
WRITE_OPS = ('add', 'update', 'delete', 'skip', 'check', 'uncheck')
broken = []


def check(label, passed, shown=''):
    tail = f'  {shown}' if shown and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + tail)
    if not passed:
        broken.append(label)


def write_file(path, text):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')


brain_dir = Path(tempfile.mkdtemp(prefix='naota-mine-'))
store = my_tasks.MyTasks(
    my_tasks.MyTasksDeps(brain_root=lambda key: str(key), atomic_write_text=write_file)
)
my_tasks._FEATURE = store


def saved_tasks():
    return store.load(str(brain_dir)).get('tasks') or []


def by_title(predicate):
    return next(item for item in saved_tasks() if predicate(item['title']))


loader = importlib.util.spec_from_file_location('mine_tool_under_test', PLUGIN_DIR / 'plugin.py')
plugin = importlib.util.module_from_spec(loader)
loader.loader.exec_module(plugin)
context = plugins_host.PluginContext('naota-mine', 'bundled', PLUGIN_DIR, str(brain_dir))
plugin.register(context)
tool = context._tools[0]


def call(args, ctx=context):
    return asyncio.run(tool['handler'](args, ctx))


check(
    'the tool is naota_mytask and its floor is readonly (so list works everywhere)',
    tool['name'] == 'naota_mytask' and tool['min_mode'] == 'readonly',
)

# ---- permission level per op ----
for op in WRITE_OPS:
    level = plugins_host._required_mode(tool, {'op': op})
    check(
        f'op={op}: needs safe, so a suggest-level run cannot do it',
        level == 'safe' and not plugins_host._min_mode_ok(level, 'suggest'),
    )
list_level = plugins_host._required_mode(tool, {'op': 'list', 'scope': 'all'})
check(
    'op=list only needs readonly and passes at suggest',
    list_level == 'readonly' and plugins_host._min_mode_ok(list_level, 'suggest'),
)
check(
    'a missing or unknown op is treated as a write (safe)',
    plugins_host._required_mode(tool, {}) == 'safe'
    and plugins_host._required_mode(tool, {'op': 'nope'}) == 'safe',
)
at_suggest = plugins_host._make_call(tool, context, 'suggest')
refused = asyncio.run(at_suggest({'op': 'add', 'title': 'Must not be created'}))
check(
    'op=add through a suggest-level call is refused and the store stays empty',
    refused.startswith('ERROR') and not saved_tasks(),
    refused,
)
listed = asyncio.run(at_suggest({'op': 'list', 'scope': 'all'}))
check('op=list through a suggest-level call answers', not listed.startswith('ERROR'), listed)

# ---- adding ----
today = date.today().isoformat()
reply = call({'op': 'add', 'title': 'Gọi chị Lan chốt đơn sỉ', 'date': today, 'time': '14:00'})
check('a dated task is added', reply.startswith('OK') and 'Gọi chị Lan' in reply, reply)
reply = call({'op': 'add', 'title': 'Đọc sách 30 phút', 'repeat': 'day', 'habit': True})
check('a daily habit is added and called a habit', reply.startswith('OK') and 'thói quen' in reply, reply)
call({'op': 'add', 'title': 'Đi bơi', 'repeat': 'week', 'days': 'T3, T5, thứ bảy', 'habit': True})
swimming = by_title(lambda t: t == 'Đi bơi')
check(
    'Vietnamese day names (T3, T5, thứ bảy) turn into weekday numbers',
    swimming['repeat'] == {'unit': 'week', 'n': 1, 'days': [2, 4, 6]},
    swimming['repeat'],
)
call({'op': 'add', 'title': 'Đọc báo cáo tuần', 'date': today})

today_view = call({'op': 'list'})
check(
    "op=list shows today's task and the daily habit with a streak",
    all(word in today_view for word in ('Gọi chị Lan', 'Đọc sách', 'chuỗi')),
    today_view,
)

# ---- ticking ----
reply = call({'op': 'check', 'name': 'đọc'})
nothing_ticked = not any(item.get('done_dates') for item in saved_tasks())
check('"đọc" fits two items: ask back, tick nothing', 'HỎI LẠI' in reply and nothing_ticked, reply)

reply = call({'op': 'check', 'name': 'doc sach'})
book = by_title(lambda t: t == 'Đọc sách 30 phút')
check(
    'a single match typed without diacritics ticks the habit for today, by naota',
    reply.startswith('OK') and book['done_dates'].get(today, {}).get('by') == 'naota',
    reply,
)
check('the tick reply tells the streak', 'Chuỗi giữ lửa: 1' in reply, reply)

reply = call({'op': 'check', 'name': 'chị Lan'})
call_lan = by_title(lambda t: t.startswith('Gọi chị Lan'))
check(
    'ticking a one-off task closes it, done by naota',
    reply.startswith('OK') and call_lan['status'] == 'done' and call_lan.get('done_by') == 'naota',
    reply,
)
check('a name that matches nothing says it was not found', 'Không thấy' in call({'op': 'check', 'name': 'zzzz'}))

# ---- errors ----
no_brain = plugins_host.PluginContext('naota-mine', 'bundled', PLUGIN_DIR, '')
check('no brain: an ERROR, never the default brain', call({'op': 'add', 'title': 'x'}, no_brain).startswith('ERROR'))
check('an op the tool does not know: an ERROR', call({'op': 'fly'}).startswith('ERROR'))

print(f'\n{len(broken)} failed' if broken else '\nall passed')
raise SystemExit(1 if broken else 0)
