"""The bundled naota_schedule tool: one call that files a job in the right store.

    python tests/run.py naota_schedule

Why the tool exists: a chat that wanted a recurring job used to hand-type YAML frontmatter into
Naota/loops/<slug>.md, or shell out to curl POST /reminders. The tool does either for it and picks
the store itself: reminders, cron lines and one-off times go to the reminder store, a lasting
repeat becomes a loop .md file.

Nothing here touches the network: pure functions, files in temp folders, and fakes standing in for
the three HTTP helpers.

Covered, in order:
  A. which store a schedule string is routed to;
  B. Vietnamese names to ascii slugs;
  C. a loop file: where it lands, its frontmatter, defaults (off, full access), lighter levels;
  D. a second loop with the same slug is refused;
  E. names and owner ids with YAML indicator characters still read back exactly;
  F. the tool registers once, under the right name, schema and min_mode;
  G. the handler and its HTTP helpers stay coroutines (a sync call into the own server deadlocks it);
  H. the loop runner really reads the new file as a custom loop with its body;
  I. notify_only picks the reminder mode;
  J. day/week/month units, fixed clock times as cron, vague schedules refused;
  K. dispatcher errors: no vault, unknown op;
  L. op=update passes muc_quyen/chat_id/speak and refuses what a loop cannot take;
  M. op=update moves a job to another assistant or back to Naota.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  (puts server/ on sys.path, see tests/python/_paths.py)
import asyncio, inspect, os, sys, tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-schedtest-'))
sys.path.insert(0, str(ROOT / 'system' / 'plugins' / 'naota-schedule'))

import yaml, plugin as sched, self_improve  # noqa: E402 (the real loop reader, used in part H)

broken = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        broken.append(label)


def new_vault(tag):
    return tempfile.mkdtemp(prefix=f'naota-sched-{tag}-')


def loops_in(vault):
    return sorted((Path(vault) / 'Naota' / 'loops').glob('*.md'))


def frontmatter(path):
    """Parse the block between the first two '---' lines; raises yaml.YAMLError when it is broken."""
    text = Path(path).read_text(encoding='utf-8')
    return yaml.safe_load(text.split('---')[1]) or {}


def make_loop(vault, name, schedule='120m', prompt='x', **extra):
    return sched._create_loop_file(vault, name=name, prompt=prompt, schedule=schedule, **extra)


def is_error(result):
    return str(result).startswith('ERROR')


class ToolHost:
    """Just what register() and the handler touch on a PluginContext (its data_dir is a property)."""

    slug = 'naota-schedule'

    def __init__(self, vault_root):
        self.vault_root = vault_root
        self.tools = []

    def register_tool(self, **spec):
        self.tools.append(spec)

    def register_hook(self, *args, **kwargs):
        pass


class Swap:
    """Replace one attribute of the plugin for the length of a with-block."""

    def __init__(self, attr, fake):
        self.attr, self.fake = attr, fake

    def __enter__(self):
        self.real = getattr(sched, self.attr)
        setattr(sched, self.attr, self.fake)

    def __exit__(self, *exc):
        setattr(sched, self.attr, self.real)


# ---------------------------------------------------------------- A. routing
for schedule, notify_only, store in (
    ('120m', False, 'loop'),
    ('mỗi 2 tiếng', False, 'loop'),
    ('0 7 * * *', False, 'reminder'),
    ('30 phút nữa', False, 'reminder'),
    ('120m', True, 'reminder'),
):
    why = ' (notify_only wins over a repeat)' if notify_only else ''
    check(f'route {schedule!r} -> {store}{why}', sched._route_kind(schedule, notify_only) == store)

# ---------------------------------------------------------------- B. slugs
check('slug drops Vietnamese marks', sched._slugify_vn('Đọc source mỗi 2 tiếng') == 'doc-source-moi-2-tieng')
check('slug of punctuation only is still something', sched._slugify_vn('!!!') != '')

# ---------------------------------------------------------------- C. loop file
MAIN_VAULT = new_vault('main')
made = make_loop(
    MAIN_VAULT,
    'Quét đơn mỗi 2 tiếng',
    prompt='Mỗi vòng đọc số đơn hôm nay qua MCP POS rồi ghi nháp.',
    owner_chat='123',
)
loop_file = Path(MAIN_VAULT) / 'Naota' / 'loops' / 'quet-don-moi-2-tieng.md'
check('loop file written at <vault>/Naota/loops/<slug>.md', loop_file.is_file())
text = loop_file.read_text(encoding='utf-8') if loop_file.is_file() else ''
for needle, label in (
    ('type: loop', 'frontmatter says type: loop'),
    ('enabled: false', 'a new loop starts switched off (the owner turns it on in Tasks)'),
    ('mode: full', 'a loop from chat gets full access by default'),
):
    check(f'loop: {label}', needle in text)
check('loop: the answer names the access level', 'toàn quyền' in str(made))

make_loop(MAIN_VAULT, 'Chỉ đọc rồi báo', schedule='60m', prompt='Mỗi vòng đọc số đơn rồi đề xuất.', mode='suggest')
light = Path(MAIN_VAULT) / 'Naota' / 'loops' / 'chi-doc-roi-bao.md'
check('loop: muc_quyen suggest is written as mode: suggest', light.is_file() and 'mode: suggest' in light.read_text(encoding='utf-8'))
make_loop(MAIN_VAULT, 'Mode lạ', schedule='60m', mode='sieu-cap')
odd = Path(MAIN_VAULT) / 'Naota' / 'loops' / 'mode-la.md'
check('loop: an unknown level falls back to full without crashing', odd.is_file() and 'mode: full' in odd.read_text(encoding='utf-8'))

check("loop: '120m' becomes interval_min: 120", 'interval_min: 120' in text)
check('loop: owner_chat kept so the report finds its way back', 'owner_chat: "123"' in text)
check('loop: the body is the whole prompt, readable without the chat', 'MCP POS' in text)
check('loop: the answer tells the model which file it wrote', 'quet-don-moi-2-tieng' in str(made))

# ---------------------------------------------------------------- D. same slug twice
# The loop runner keys a loop by its file name, so a second "create" must not fork a copy.
again = make_loop(MAIN_VAULT, 'Quét đơn mỗi 2 tiếng', schedule='60m', prompt='khác')
check('a second loop with the same slug is refused out loud', is_error(again) or 'đã có' in str(again).lower())

# ---------------------------------------------------------------- E. YAML-hostile names
# Regression: names starting with '-' or holding '@', '*', '!', '%', ':' or quotes once produced a
# frontmatter yaml could not load; the loop list swallowed the error and the "created" loop vanished.
# So the check is a real yaml.safe_load plus an exact name, not a substring search in the file.
for awkward in ('- rm -rf test', '@weird', '!weird', '*sao', '%phantram', 'tên: có hai chấm', 'tên "có nháy"'):
    vault = new_vault('yaml')  # one vault each: '@weird' and '!weird' share a slug
    result = make_loop(vault, awkward)
    check(f'name {awkward!r}: created without error', not is_error(result))
    files = loops_in(vault)
    check(f'name {awkward!r}: exactly one file', len(files) == 1)
    if not files:
        continue
    try:
        fm, parsed = frontmatter(files[0]), True
    except (yaml.YAMLError, IndexError):
        fm, parsed = {}, False
    check(f'name {awkward!r}: frontmatter loads with yaml.safe_load', parsed)
    check(f'name {awkward!r}: name reads back exactly', isinstance(fm, dict) and fm.get('name') == awkward)

# owner_chat used to be pasted in by hand as well, so a double quote in it broke the file the same way.
vault = new_vault('owner')
make_loop(vault, 'Việc test owner', owner_chat='chat"tiem-an-loi')
files = loops_in(vault)
if not files:
    check('owner_chat with a double quote: the file was written', False)
else:
    try:
        owner = frontmatter(files[0]).get('owner_chat')
    except yaml.YAMLError:
        owner = None
    check('owner_chat with a double quote: reads back exactly', owner == 'chat"tiem-an-loi')

# ---------------------------------------------------------------- F. registration
HOST = ToolHost(MAIN_VAULT)
sched.register(HOST)
spec = HOST.tools[0] if HOST.tools else {}
check('register: one tool', len(HOST.tools) == 1)
check('register: called naota_schedule', spec.get('name') == 'naota_schedule')
check('register: min_mode safe, since creating a job writes', spec.get('min_mode') == 'safe')
description = spec.get('description') or ''
check('register: the description explains when to call it', len(description) > 60 and 'op' in description)
fields = set(((spec.get('schema') or {}).get('properties') or {}))
check('register: schema offers op, name, schedule, prompt', {'op', 'name', 'schedule', 'prompt'} <= fields)

# ---------------------------------------------------------------- G. stays async
# A plain `def` that called httpx synchronously into the very server running it blocked the single
# uvicorn worker until timeout. These pins stop anyone from going back to that.
for fn_name in ('naota_schedule', '_post_reminder', '_get_reminders', '_cancel_reminder'):
    check(f'async: {fn_name} is a coroutine function', inspect.iscoroutinefunction(getattr(sched, fn_name)))
check(
    'async: _do_create, _do_list and _do_cancel are coroutines too',
    all(inspect.iscoroutinefunction(getattr(sched, n)) for n in ('_do_create', '_do_list', '_do_cancel')),
)


# ---------------------------------------------------------------- H. the runner reads it
# Finding "MCP POS" in the file only proves it was written. Without 'goal: custom' the loop runner
# treats a loop as the default business goal and never reads its body, so the new file is pushed
# through the runner's own reader (LoopFeature.get_loop -> _norm_loop).
def _runner_write(path, content):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(content, encoding='utf-8')


runner = self_improve.LoopFeature(
    self_improve.LoopDeps(
        build_system_prompt=lambda brain: 'SYS',
        brain_root=lambda brain: brain,  # the vault path doubles as the brain name here
        aux_model=lambda: None,
        atomic_write_text=_runner_write,
        project_root=Path('.'),
        state_dir=Path(os.environ['NAOTA_STATE_DIR']),
        safe_tools=[],
        readonly_tools=[],
    )
)
RUNNER_VAULT = new_vault('runner')
created = make_loop(RUNNER_VAULT, 'Doc source moi vong', prompt='Moi vong doc 1 source unprocessed roi de xuat wiki.')
check('runner: the tool created the loop', not is_error(created))
seen = runner.get_loop(RUNNER_VAULT, 'doc-source-moi-vong')
check('runner: get_loop finds the new loop', bool(seen))
check("runner: its goal is 'custom', not the default 'business'", bool(seen) and seen.get('goal') == 'custom')
check('runner: the prompt reaches the runner as the loop body', bool(seen) and 'de xuat wiki' in seen.get('body', ''))

# ---------------------------------------------------------------- I. notify_only -> mode
sent = {}


async def fake_post(payload, brain_name=''):
    sent.clear()
    sent.update(payload)
    return 'Đã đặt nhắc hẹn lúc ? (id fake).'


with Swap('_post_reminder', fake_post):
    for flag, mode, label in (
        (True, 'notify', 'a plain reminder, no model run'),
        (False, 'task', 'a real job that reads MCP and writes drafts'),
    ):
        asyncio.run(
            sched._do_create(
                RUNNER_VAULT,
                {'name': f'Goi khach {mode}', 'prompt': 'Nhac goi khach', 'schedule': '30 phut nua', 'notify_only': flag},
            )
        )
        check(f"notify_only={flag}: payload mode '{mode}' ({label})", sent.get('mode') == mode)

# ---------------------------------------------------------------- J. units, clock times, vague text
# Before the fix 'mỗi tuần', 'mỗi ngày', 'mỗi tháng' all fell to the 5 minute floor and
# 'mỗi sáng 7h' was read as "every 7 hours".
for schedule, minutes in (('mỗi tuần', 10080), ('mỗi ngày', 1440), ('mỗi tháng', 43200), ('120m', 120), ('2 tiếng', 120)):
    check(f'interval {schedule!r} = {minutes} minutes', sched._interval_min(schedule) == minutes)
for vague in ('mỗi sáng', 'mỗi khi rảnh'):
    check(f'interval {vague!r} has no number or unit: None, never 5', sched._interval_min(vague) is None)

VAGUE_VAULT = new_vault('vague')
refusal = make_loop(VAGUE_VAULT, 'Việc mơ hồ', schedule='mỗi sáng')
check('a loop with a vague schedule is refused', is_error(refusal))
check('the refusal says how to fix it (number + unit, or cron)', 'cron' in refusal.lower() or 'đơn vị' in refusal)
check('and no loop file is left behind', not loops_in(VAGUE_VAULT))

check("'mỗi sáng 7h' is a daily clock time: reminder store, not a 420 minute loop", sched._route_kind('mỗi sáng 7h', False) == 'reminder')
for schedule, cron in (('mỗi sáng 7h', '0 7 * * *'), ('mỗi ngày lúc 8h', '0 8 * * *'), ('7h sáng hằng ngày', '0 7 * * *')):
    check(f'{schedule!r} becomes cron {cron!r}', sched._reminder_time_payload(schedule) == {'cron': cron})
for said, cron in (
    ('mỗi ngày lúc 7 giờ sáng', '0 7 * * *'),
    ('7h sáng nào cũng', '0 7 * * *'),
    ('ngày nào cũng 8 giờ 30 tối', '30 20 * * *'),
):
    check(
        f'{said!r} runs once a day at that hour',
        sched._route_kind(said, False) == 'reminder' and sched._reminder_time_payload(said) == {'cron': cron},
    )
check(
    "'mỗi ngày 2 giờ một lần' may be two o'clock or every two hours: sent back, never guessed",
    sched._schedule_problem('mỗi ngày 2 giờ một lần').startswith('ERROR') and sched._interval_min('mỗi ngày 2 tiếng một lần') == 120,
)
check("'mỗi 2 tiếng' names no part of the day, so it stays a loop", sched._route_kind('mỗi 2 tiếng', False) == 'loop')
check(
    "'mỗi 7h' without morning/evening is a 420 minute loop, not cron",
    sched._route_kind('mỗi 7h', False) == 'loop' and sched._interval_min('mỗi 7h') == 420,
)

# ---------------------------------------------------------------- K. dispatcher
no_vault = asyncio.run(sched.naota_schedule({'op': 'list'}, ToolHost('')))
check('dispatcher: an empty vault_root is an error, no quiet fallback to Brain Default', is_error(no_vault))
bad_op = asyncio.run(sched.naota_schedule({'op': 'khong-ton-tai'}, HOST))
check('dispatcher: an unknown op is an error that names the op', is_error(bad_op) and 'khong-ton-tai' in bad_op)

# ---------------------------------------------------------------- L. op=update fields
changed = {}


async def fake_update(vault_root, rid, fields):
    changed.clear()
    changed.update(fields)
    return f'Đã sửa lịch {rid}.'


UPDATE_VAULT = new_vault('update')
with Swap('_update_reminder', fake_update):
    answer = asyncio.run(sched._do_update(UPDATE_VAULT, {'id': 'r1', 'muc_quyen': 'auto'}))
    check('update: muc_quyen on its own reaches the reminder store', changed == {'muc_quyen': 'auto'} and answer.startswith('Đã sửa'))

    asyncio.run(sched._do_update(UPDATE_VAULT, {'id': 'r1', 'name': 'X', 'chat_id': 'web:abc', 'speak': True}))
    check(
        'update: chat_id and speak travel with the other fields',
        (changed.get('chat_id'), changed.get('speak'), changed.get('label')) == ('web:abc', 'true', 'X'),
    )

    changed.clear()
    answer = asyncio.run(sched._do_update(UPDATE_VAULT, {'id': 'r1', 'muc_quyen': 'root'}))
    check('update: an unknown level is an error and nothing goes out', is_error(answer) and not changed)
    check('update: no field at all is an error', is_error(asyncio.run(sched._do_update(UPDATE_VAULT, {'id': 'r1'}))))

    make_loop(UPDATE_VAULT, 'Vong quet', owner_chat='1')
    target = loops_in(UPDATE_VAULT)[0]
    before = target.read_text(encoding='utf-8')
    answer = asyncio.run(sched._do_update(UPDATE_VAULT, {'id': target.stem, 'name': 'Moi', 'muc_quyen': 'suggest'}))
    check(
        'update: a loop refuses muc_quyen, says so, and its file stays as it was',
        is_error(answer) and 'muc_quyen' in answer and target.read_text(encoding='utf-8') == before,
    )

# ---------------------------------------------------------------- M. handing a job to an assistant
TEAM_VAULT = new_vault('agent')
team = Path(TEAM_VAULT) / 'agents'
team.mkdir()


def hire(stem, display, body='x'):
    (team / f'{stem}.md').write_text(f'---\nname: {display}\n---\n{body}\n', encoding='utf-8')


hire('sales-helper', 'Mai', 'Sales.')
hire('twin-a', 'Lan', 'A.')
hire('twin-b', 'Lan', 'B.')
hire('naota-core', 'Naota Core', 'Core.')
CLEAR = sched._AGENT_CLEAR

check('assistant: a slug resolves to itself', sched._resolve_agent(TEAM_VAULT, 'sales-helper') == ('sales-helper', ''))
check('assistant: a unique display name resolves to its slug', sched._resolve_agent(TEAM_VAULT, 'mai')[0] == 'sales-helper')
slug, err = sched._resolve_agent(TEAM_VAULT, 'Lan')
check('assistant: two with one name -> error listing both slugs, no guess', not slug and err.startswith('ERROR') and 'twin-a' in err and 'twin-b' in err)
slug, err = sched._resolve_agent(TEAM_VAULT, 'khong-co')
check('assistant: an unknown one -> error listing the real ones', not slug and 'sales-helper' in err)

hire('Sales Mai', 'Sales Mai')
hire('none', 'Nobody')
check('assistant: a file stem the runners would drop is not offered', not sched._resolve_agent(TEAM_VAULT, 'Sales Mai')[0])
check("assistant: one whose slug is 'none' can still be picked", sched._resolve_agent(TEAM_VAULT, 'none') == ('none', '') and CLEAR != 'none')
check(
    'assistant: the note is English and says a notify job only moves on the Tasks page',
    'Tasks page' in sched._agent_note('sales-helper', 'notify')
    and 'prompt, memory' in sched._agent_note('sales-helper', 'task')
    and 'Naota itself' in sched._agent_note(CLEAR),
)
check(
    "assistant: 'naota' and Naota Core's own file both mean back to Naota",
    sched._resolve_agent(TEAM_VAULT, 'naota')[0] == CLEAR and sched._resolve_agent(TEAM_VAULT, 'naota-core')[0] == CLEAR,
)

with Swap('_update_reminder', fake_update):
    answer = asyncio.run(sched._do_update(TEAM_VAULT, {'id': 'r9', 'agent': 'Mai'}))
    check('assistant: a reminder gets the slug, nothing else', changed == {'agent': 'sales-helper'} and answer.startswith('Đã sửa'))
    changed.clear()
    answer = asyncio.run(sched._do_update(TEAM_VAULT, {'id': 'r9', 'agent': 'Lan'}))
    check('assistant: an ambiguous name sends nothing', is_error(answer) and not changed)
    asyncio.run(sched._do_update(TEAM_VAULT, {'id': 'r9', 'agent': 'naota'}))
    check("assistant: 'naota' sends the clear value", changed == {'agent': CLEAR})

make_loop(TEAM_VAULT, 'Vong cham soc', owner_chat='1')
care = loops_in(TEAM_VAULT)[0]
answer = asyncio.run(sched._do_update(TEAM_VAULT, {'id': care.stem, 'agent': 'sales-helper'}))
check('assistant: a loop gets `agent` in its frontmatter', frontmatter(care).get('agent') == 'sales-helper' and answer.startswith('Đã sửa'))
listing = '\n'.join(f"{lp['id']} assistant {lp['agent']}" for lp in sched._list_loops(TEAM_VAULT))
check('assistant: op=list shows who runs the loop', 'assistant sales-helper' in listing)
asyncio.run(sched._do_update(TEAM_VAULT, {'id': care.stem, 'agent': 'naota'}))
after = frontmatter(care)
check("assistant: 'naota' removes `agent` from the loop and it stays off", 'agent' not in after and after.get('enabled') is False)
check('assistant: the clear value matches what the reminder store reads', CLEAR == __import__('reminders').AGENT_CLEAR)


if broken:
    print(f'\nFAIL - test_naota_schedule: {len(broken)} red: {broken}')
    sys.exit(1)
print('\nOK - test_naota_schedule: all green')
