"""Undo after a turn of Claude Code, Codex, Grok or Antigravity: only sure points, only Naota's edits.

    python tests/run.py cli_engine_undo

The engines are stand-ins; the events have the shapes the real adapters send (Codex goes through
`codex_steer`'s own translation, where an edit is an `item` that comes after the file changed).
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, sys, tempfile, time, types  # noqa: E401
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-cliundo-')).resolve()
os.environ['NAOTA_STATE_DIR'] = str(scratch / 'state')
os.environ['BRAINS_DIR'] = str(scratch / 'brains')
(scratch / 'state').mkdir()
brain, work = scratch / 'brains' / 'shop', scratch / 'work'
brain.mkdir(parents=True)
work.mkdir()

import main  # noqa: E402,F401
import cli_restore_point as cli, codex_steer, coding_checkpoint as marks, engine_streams  # noqa: E401,E402
from routes import web_chat  # noqa: E402

failed = []


def check(name, passed, seen=''):
    print(('ok   ' if passed else 'FAIL ') + name, '' if passed else seen)
    if not passed:
        failed.append(name)


LANES = {
    'grok-cli': '_turn_lane_grok', 'antigravity-cli': '_turn_lane_antigravity',
    'openai-oauth': '_turn_lane_codex', 'claude-code': '_turn_lane_claude',
}
pinned = {}
engine_streams._session_roots = lambda sid: list(pinned.get(sid, []))


async def nothing(*_args, **_named):
    return None


web_chat.host._schedule_cancel_action = nothing
web_chat._turn_subscription_fast_plan = nothing
note, mine, other = work / 'gia.md', work / 'cua-toi.md', work / 'phien-b.md'


def reset():
    for path, text in ((note, 'áo 100k\n'), (mine, 'gốc\n'), (other, 'gốc\n')):
        path.write_text(text, encoding='utf-8')
    for name in ('moi.md', 'xoa.md', 'a.txt'):
        (work / name).unlink(missing_ok=True)


def read(path):
    return path.read_text(encoding='utf-8').strip()


def turn(prov, sid, events, folder=work, message='sửa bảng giá'):
    """One owner turn; `events` is an async generator function. Gives the frames sent to the page."""
    if folder:
        pinned[sid] = [str(folder)]
    frames = []

    async def go():
        async def send_text(raw):
            frames.append(raw)

        chat = web_chat._ChatTurn(types.SimpleNamespace(send_text=send_text), None, sid, str(brain), message, 'chat', None)
        chat.row, chat.prov, chat.kind = {'id': sid}, prov, 'cli'

        async def lane(t):
            async for _event in web_chat._with_restore_notes(t, events()):
                pass

        setattr(web_chat, LANES[prov], lane)
        await web_chat._turn_run_engine(chat)
        rest = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        await asyncio.gather(*rest, return_exceptions=True)

    asyncio.run(go())
    return ''.join(frames)


def undo(sid):
    points = marks.danh_sach(sid)
    return marks.khoi_phuc(sid, points[0]['id']) if points else {'da_tra': [], 'giu_nguyen': []}


# ---- each engine, an edit right after the start
def edit(tool, **where):
    async def events():
        yield {'type': 'tool_call', 'name': 'Read', 'input': {'file_path': str(mine)}}
        yield {'type': 'tool_result', 'content': 'gốc'}
        yield {'type': 'tool_call', 'name': tool, 'input': where}
        note.write_text('áo 1k\n', encoding='utf-8')
        yield {'type': 'tool_result', 'content': 'ok'}
        yield {'type': 'tool_call', 'name': 'Bash', 'input': {'command': 'echo x > ./moi.md && rm cua-toi.md'}}
        (work / 'moi.md').write_text('x\n', encoding='utf-8')
        mine.unlink()
        yield {'type': 'final', 'content': 'xong'}

    return events


for prov, tool, where in (
    ('claude-code', 'Edit', {'file_path': str(note), 'old_string': 'a', 'new_string': 'b'}),
    ('grok-cli', 'str_replace', {'path': 'gia.md'}),
    ('antigravity-cli', 'replace_file_content', {'TargetFile': str(note)}),
):
    reset()
    turn(prov, prov, edit(tool, **where))
    points, done = marks.danh_sach(prov), undo(prov)
    check(f'{prov}: one point', len(points) == 1, points)
    back = read(note) == 'áo 100k' and read(mine) == 'gốc' and not (work / 'moi.md').exists()
    check(f'{prov}: Undo puts back the edit, the new file and the deleted one', back, done)

# ---- Codex: the edit is an `item`, sent once it is done
translator = next(v for v in vars(codex_steer).values() if isinstance(v, type) and hasattr(v, '_item_started'))


def codex(*items):
    async def events():
        talk = object.__new__(translator)
        talk.messages, talk.streamed = [], set()
        talk.tools_running, talk.ran_command, talk.shown_any = 0, False, False
        for item, act in items:
            for event in talk._item_started(item):
                yield event
            act()
            for event in talk._item_completed(item):
                yield event

    return events


patch = {'id': 'p1', 'type': 'fileChange', 'status': 'completed', 'changes': [{'path': str(note), 'kind': {'type': 'update'}, 'diff': ''}]}
command = {'id': 'c1', 'type': 'commandExecution', 'command': 'dir', 'status': 'completed'}
reset()
turn('openai-oauth', 'patch', codex((patch, lambda: note.write_text('áo 1k\n', encoding='utf-8'))))
undo('patch')
check('codex: a turn made of one patch can be undone', read(note) == 'áo 100k', read(note))

# ---- never a point that may be younger than the first edit
real, wait = marks._capture, cli.WAIT_S


def slow(ws, *args, **named):
    time.sleep(1.5)
    return real(ws, *args, **named)


for prov in LANES:
    reset()
    marks._capture, cli.WAIT_S = slow, 0.3
    said = turn(prov, 'late-' + prov, codex((patch, lambda: note.write_text('áo 1k\n', encoding='utf-8')), (command, lambda: time.sleep(1.6))))
    marks._capture, cli.WAIT_S = real, wait
    check(f'{prov}: a capture that is not ready in time gives no point', marks.danh_sach('late-' + prov) == [])
    check(f'{prov}: and the chat says so', 'naota_undo' in said, said)

# ---- what the owner or another chat did meanwhile stays
async def together():
    yield {'type': 'tool_call', 'name': 'Edit', 'input': {'file_path': str(note)}}
    note.write_text('áo 1k\n', encoding='utf-8')
    yield {'type': 'tool_result', 'content': 'ok'}
    mine.write_text('chủ gõ tay\n', encoding='utf-8')
    other.unlink()
    yield {'type': 'tool_call', 'name': 'Bash', 'input': {'command': 'npm run build'}}
    yield {'type': 'final', 'content': ''}


reset()
turn('claude-code', 'both', together)
marks._LAST_ACTIVE.clear(), marks._WRITTEN.clear(), marks._NOT_OURS.clear()  # a restart in between
done = undo('both')
check("Undo returns Naota's edit", read(note) == 'áo 100k', done)
check('and leaves what the owner typed', read(mine) == 'chủ gõ tay', done)
check('and what the owner deleted', not other.exists(), done)
check('both are named with the reason', sum('không chắc' in line or 'not certain' in line for line in done['giu_nguyen']) == 2, done)


async def same_file():
    yield {'type': 'tool_call', 'name': 'Edit', 'input': {'file_path': str(note)}}
    note.write_text('áo 1k\n', encoding='utf-8')
    yield {'type': 'tool_result', 'content': 'ok'}
    note.write_text('áo 1k, chủ gõ thêm\n', encoding='utf-8')
    yield {'type': 'final', 'content': ''}


reset()
turn('claude-code', 'same', same_file)
done = undo('same')
check('a file the owner went on editing is left alone', read(note) == 'áo 1k, chủ gõ thêm', done)

# ---- cost
captured = []


def counted(ws, *args, **named):
    captured.append(ws)
    return real(ws, *args, **named)


async def talk():
    yield {'type': 'final', 'content': 'chào'}


marks._capture = counted
turn('claude-code', 'plain', talk, folder=None)
check('an ordinary chat captures nothing', captured == [], captured)
marks._capture = real
turn('claude-code', 'talk', talk)
check('a turn that changed nothing leaves no point', marks.danh_sach('talk') == [])
heavy = scratch / 'heavy'
heavy.mkdir()
for number in range(3):
    (heavy / f'{number}.jpg').write_bytes(os.urandom(1 << 20))
cli.MAX_FOLDER_MB = 1
size = marks._store_mb()
said = turn('claude-code', 'heavy', talk, folder=heavy)
check('a heavy folder is refused before anything is copied', marks._store_mb() - size < 0.5 and 'naota_undo' in said, said)
again = turn('claude-code', 'heavy', talk, folder=heavy)
check('and that is said once in a chat, not under every message', 'naota_undo' not in again, again)
cli.MAX_FOLDER_MB = 300

for number in range(3):
    def write(n=number):
        async def events():
            yield {'type': 'tool_call', 'name': 'Edit', 'input': {'file_path': str(note)}}
            note.write_text(f'{n}\n', encoding='utf-8')
            yield {'type': 'tool_result', 'content': 'ok'}

        return events

    turn('claude-code', 'days', write())
kept = [point['id'] for point in marks.danh_sach('days')]
limits = marks.GIU_MOC, marks.KHO_TOI_DA_MB
marks.GIU_MOC = 3
turn('claude-code', 'days', talk)
check('talking pushes no older point off the list', len(kept) == 3 and [p['id'] for p in marks.danh_sach('days')] == kept)
pruned = []
make_room = marks._make_room
marks._make_room = lambda *a, **k: pruned.append(1) or True
marks.KHO_TOI_DA_MB = 0
said = turn('claude-code', 'days', talk)
check('a full store gives no point and says so', 'naota_undo' in said, said)
marks.GIU_MOC, marks.KHO_TOI_DA_MB = limits
marks._make_room = make_room
check('room is made after the turn, not before it', pruned == [1], pruned)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
