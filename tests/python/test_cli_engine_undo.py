"""Undo has a restore point when Claude Code, Codex, Grok or Antigravity edited the files.

    python tests/run.py cli_engine_undo
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, sys, tempfile, types  # noqa: E401
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-cliundo-'))
os.environ['NAOTA_STATE_DIR'] = str(scratch / 'state')
os.environ['BRAINS_DIR'] = str(scratch / 'brains')
(scratch / 'state').mkdir()
brain = scratch / 'brains' / 'shop'
brain.mkdir(parents=True)

import main  # noqa: E402,F401
import coding_checkpoint as marks  # noqa: E402
from routes import web_chat  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


note = brain / 'gia.md'
note.write_text('áo 100k\n', encoding='utf-8')
LANES = {
    'grok-cli': '_turn_lane_grok', 'antigravity-cli': '_turn_lane_antigravity',
    'openai-oauth': '_turn_lane_codex', 'claude-code': '_turn_lane_claude',
}


async def nothing(*_args):
    return None


web_chat.host._schedule_cancel_action = nothing
web_chat._turn_subscription_fast_plan = nothing


async def turn(prov, sid, steps, message='sửa bảng giá', wait=1.5):
    """One owner turn on `prov`; `steps` is [(tool name, what the tool does to the disk)]."""
    frames = types.SimpleNamespace(send_text=nothing)
    chat = web_chat._ChatTurn(frames, None, sid, str(brain), message, 'chat', None)
    chat.row, chat.prov, chat.kind = {'id': sid}, prov, 'cli'

    async def lane(t):
        await asyncio.sleep(wait)  # the CLI starts and the model thinks
        for name, act in steps:
            await t.tool_step({'name': name})
            act()

    setattr(web_chat, LANES[prov], lane)
    await web_chat._turn_run_engine(chat)
    rest = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
    await asyncio.gather(*rest, return_exceptions=True)


def edit():
    note.write_text('áo 1k\n', encoding='utf-8')
    (brain / 'moi.md').write_text('mới\n', encoding='utf-8')


looked = ('Read', lambda: None)
for prov in LANES:
    note.write_text('áo 100k\n', encoding='utf-8')
    (brain / 'moi.md').unlink(missing_ok=True)
    asyncio.run(turn(prov, prov, [looked, ('Edit', edit)]))
    points = marks.danh_sach(prov)
    check(f'{prov}: a turn that edits files has one point', len(points) == 1)
    if points:
        done = marks.khoi_phuc(prov, points[0]['id'])
        back = note.read_text(encoding='utf-8') == 'áo 100k\n' and not (brain / 'moi.md').exists()
        check(f'{prov}: Undo puts the files back', back and 'gia.md' in done['da_tra'])

asyncio.run(turn('claude-code', 'talk', [looked]))
check('a turn that only reads leaves no point', marks.danh_sach('talk') == [])
asyncio.run(turn('claude-code', 'talk', [('Bash', lambda: None)]))
check('nor does a command that changed nothing', marks.danh_sach('talk') == [])
asyncio.run(turn('claude-code', 'early', [('Edit', edit)], wait=0))
check('a point that came too late is not offered', marks.danh_sach('early') == [])

note.write_text('áo 100k\n', encoding='utf-8')
for number in range(3):
    asyncio.run(turn('claude-code', 'days', [('Edit', lambda n=number: note.write_text(f'{n}\n'))]))
kept = [point['id'] for point in marks.danh_sach('days')]
marks.GIU_MOC, before = 3, marks.GIU_MOC
asyncio.run(turn('claude-code', 'days', [looked]))
marks.GIU_MOC = before
check('talking pushes no older point off the list', len(kept) == 3 and [p['id'] for p in marks.danh_sach('days')] == kept)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
