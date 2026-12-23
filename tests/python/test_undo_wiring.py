"""Undo and the file tools as the running server wires them: the four command-line engines, the
hub, the routes, and undo points left by 1.177.0.

    python tests/run.py undo_wiring

The engines are stand-ins; the events have the shapes the real adapters send (Codex goes through
`codex_steer`'s own translation, where an edit is an `item` that comes after the file changed).
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, base64, io, json, os, shutil, sys, tempfile, time, types, zipfile  # noqa: E401
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-undowire-')).resolve()
os.environ['NAOTA_STATE_DIR'] = str(scratch / 'state')
os.environ['BRAINS_DIR'] = str(scratch / 'brains')
(scratch / 'state').mkdir()
brain, work = scratch / 'brains' / 'shop', scratch / 'work'
brain.mkdir(parents=True)
work.mkdir()

import localefmt  # noqa: E402

localefmt.dat_ngon_ngu_yeu_cau('vi')

import main  # noqa: E402,F401
import codex_steer, engine_streams, mcp_hub, undo_cli, undo_desk  # noqa: E401,E402
from routes import web_chat  # noqa: E402

failed = []


def check(name, passed, seen=''):
    print(('ok   ' if passed else 'FAIL ') + name, '' if passed else str(seen)[:600])
    if not passed:
        failed.append(name)


desk = undo_desk.desk()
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
    for name in ('moi.md', 'a.txt'):
        (work / name).unlink(missing_ok=True)


def read(path):
    return path.read_text(encoding='utf-8').strip()


def points(sid):
    return desk.list_marks(sid)['moc']


def turn(prov, sid, events, folder=work, message='sửa bảng giá', stop=False):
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
        running = asyncio.create_task(web_chat._turn_run_engine(chat))
        if stop:
            await asyncio.sleep(0)
            running.cancel()
        await asyncio.gather(running, return_exceptions=True)
        await asyncio.to_thread(desk.cli_settle, sid)

    asyncio.run(go())
    return ' '.join(json.dumps(json.loads(raw), ensure_ascii=False) for raw in frames)


def undo(sid):
    marks = points(sid)
    return desk.restore(sid, marks[0]['id']) if marks else {'da_tra': [], 'giu_nguyen': []}


# ---- each engine: an edit, then a command that makes one file and deletes another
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
    marks, done = points(prov), undo(prov)
    check(f'{prov}: one point', len(marks) == 1 and marks[0]['ly_do'] == 'trước lượt này', marks)
    back = read(note) == 'áo 100k' and read(mine) == 'gốc' and not (work / 'moi.md').exists()
    check(f'{prov}: Undo puts back the edit, the new file and the deleted one', back, done)

# ---- Codex: the edit is an `item`, sent once it is done; a command starts and ends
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
command = {'id': 'c1', 'type': 'commandExecution', 'command': 'rm cua-toi.md', 'status': 'completed', 'aggregatedOutput': str(other)}
reset()


def both_gone():
    mine.unlink()
    other.write_text('chủ gõ tay\n', encoding='utf-8')


turn('openai-oauth', 'patch', codex((patch, lambda: note.write_text('áo 1k\n', encoding='utf-8')), (command, both_gone)))
done = undo('patch')
check('codex: a patch and a command go back', read(note) == 'áo 100k' and read(mine) == 'gốc', done)
check('codex: a file only named in the output of a command is not certain', read(other) == 'chủ gõ tay', done)


# ---- a turn stopped while the folder is being saved does not spoil the next one
async def talk():
    yield {'type': 'final', 'content': 'chào'}


reset()
turn('claude-code', 'stopped', talk, stop=True)
turn('claude-code', 'stopped', edit('Edit', file_path=str(note)))
check('the turn after a stopped one has its point', len(points('stopped')) == 1, points('stopped'))

# ---- never a point that may be younger than the first edit
real, wait = desk.store.snapshot, undo_cli.WAIT


def slow(*args, **named):
    time.sleep(1.5)
    return real(*args, **named)


for prov in LANES:
    reset()
    desk.store.snapshot, undo_cli.WAIT = slow, undo_cli.SPARE + 0.3
    said = turn(prov, 'late-' + prov, edit('Edit', file_path=str(note)))
    desk.store.snapshot, undo_cli.WAIT = real, wait
    check(f'{prov}: a copy that is not ready in time gives no point', points('late-' + prov) == [])
    check(f'{prov}: and the chat says so', 'naota_undo' in said and 'Lượt này không hoàn tác được' in said, said)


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
desk._records.clear()  # what a restart forgets
done = undo('both')
check("Undo returns Naota's edit", read(note) == 'áo 100k', done)
check('and leaves what the owner typed and deleted', read(mine) == 'chủ gõ tay' and not other.exists(), done)
check('both are named with the reason', sum('không chắc' in line for line in done['giu_nguyen']) == 2, done)

# ---- cost
seen = []
desk.store.snapshot = lambda *a, **k: seen.append(a) or real(*a, **k)
turn('claude-code', 'plain', talk, folder=None)
level, web_chat._muc_quyen_luot_chat = web_chat._muc_quyen_luot_chat, lambda *_: 'suggest'
turn('claude-code', 'plan', talk)
web_chat._muc_quyen_luot_chat = level
check('an ordinary chat and a read-only turn copy nothing', seen == [], seen)
desk.store.snapshot = real
turn('claude-code', 'talk', talk)
check('a turn that changed nothing leaves no point', points('talk') == [])
heavy = scratch / 'heavy'
heavy.mkdir()
(heavy / 'a.jpg').write_bytes(os.urandom(1 << 20))
cap, undo_cli.FOLDER_CAP = undo_cli.FOLDER_CAP, 1000
size = desk.store.size()
said = turn('claude-code', 'heavy', talk, folder=heavy)
again = turn('claude-code', 'heavy', talk, folder=heavy)
undo_cli.FOLDER_CAP = cap
check('a heavy folder is refused before anything is copied', desk.store.size() == size and 'quá nặng' in said, said)
check('and that is said once in a chat, not under every message', 'naota_undo' not in again, again)

# ---- the hub: one point per turn, for the pinned folder only, and the chat's record goes with it
from coding_ctx import CodingToolContext  # noqa: E402

context = CodingToolContext(session_id='hub', workspace_root=str(work), workspace_roots=(str(work), str(brain)), permission_mode='full')
_specs, routes = mcp_hub._builtin_tools('full', str(brain), workspace_root=[str(work), str(brain)], coding_ctx_cua_phien=context)


def call(tool, **args):
    return asyncio.run(routes[tool]['call'](args))


reset()
desk.new_turn('hub')
call('naota_write_file', path='nhap.md', content='x')
check('a note in the brain takes no point', (work / 'nhap.md').is_file() or points('hub') == [])
call('naota_read_file', path='gia.md')
reply = call('naota_edit_file', path='gia.md', old_string='áo 100k', new_string='áo 1k')
call('naota_write_file', path='moi.md', content='x')
marks = points('hub')
check('one point for the turn, named after the first change', len(marks) == 1, (marks, reply))
shown = desk.view('hub', marks[0]['id'], 'gia.md')['diff']
check('the difference is a plain unified diff', '--- mốc/gia.md' in shown and '-áo 100k' in shown and '+áo 1k' in shown, shown)
done = undo('hub')
check('Undo of the hub work', read(note) == 'áo 100k' and not (work / 'moi.md').exists(), done)

# ---- the three addresses the page asks
from fastapi.testclient import TestClient  # noqa: E402

page = TestClient(main.app, base_url='http://127.0.0.1:7777')
rows = page.get('/coding/session/hub/undo')
print(rows.status_code, rows.text[:200])
rows = rows.json()['moc']
check('the list address', rows and set(rows[0]) == {'id', 'ws', 'luc', 'luot', 'ly_do'}, rows)
one = page.get('/coding/session/hub/undo/' + rows[0]['id'])
check('the point address', one.status_code == 200 and {'file', 'ws'} <= set(one.json()), one.text)
bad = page.get('/coding/session/hub/undo/khong-co')
check('an unknown point is a 400 with words', bad.status_code == 400 and bad.json()['error'] == 'không có mốc đó trong phiên này', bad.text)
back = page.post('/coding/session/hub/undo/' + rows[0]['id'], data={})
check('the undo address', back.status_code == 200 and {'ok', 'da_tra', 'giu_nguyen', 'moc_truoc_khi_hoan_tac'} <= set(back.json()), back.text)
from routes import chat_sessions  # noqa: E402

asyncio.run(chat_sessions._forget_coding_state('hub'))
check('deleting the chat drops its points', points('hub') == [])

# ---- undo points written by 1.177.0 itself: the folder held a.txt (CRLF), gone.txt, `của tôi.txt` and a 21 MB file
OLD = (
    'P)h>@6aWAK2mq<QmtD^6L3XVG0083v001rk003cQbZK^Jba^i@G&5m0F*r9jG-EY4GGb&nVKOygWMXAvF=A$8WHn<hYIARHH'
    'O@I|LqQM((5r}vjp${TZb!O<11ADAOE)O_0(oQ^#J{`87>7j_k9vmM=jF@7>j8@j#K@>e1;{a_mqU2mE_2$p>Ss8;zn#wKdY'
    's>L<$&ld3pIlZ#5|HWQ7wely`xYW1P+7T$v~MA%xgyTUZpzru=qc6v&TQmWWuI2Vj2ZK>*%h7FlG@4E-'
    '6Jqkj&WDf@8EamfsXRV#+z}OWm&X<9fe+{=VM#A5cpJ1QY-'
    'O00;o7y_a3jX$j)I0000L0RR9A0001UZ!Iz|YIARHeT_{D!Y~kp_XY0|vbHwKq@Bc7@8H6Ph~%dMK@Hf7O7TdZz|(jW6QnNP'
    '%+GuCy%}c(p*>xaO&Z9U3!!_T1S*(lxDZeZkTu7WGZQSQ^Y6_yL$qD5+DSQgAxo+C)yc%cR0aT5<20DMbIR)Kf251Y<9^5)7'
    '(7_TC1Q|PO3QSjI@bja0z5R#KtM!4k%x;*7)Py`l)!PJRjsgYes;{Ud|K~2AM>03{dyW=7Q=0z*?Oe1ofVG{P)h>@6aWAK2m'
    'q<QmtC)!{aaK3003wJ000aC0047zZ*pZXV{dL|X=g>u!3}^Q5Jb^4RAC7=U?s-'
    'Gii_C@teHg<x)(2ceEE}^gMt_Dz^9s2MT?3|^=6o88Kz<ME=uC88+S!Y#@?-'
    'jR~1)>wVb3J_Gj5kzYS#H=mAhm0|XQR000O8slAt7wPR#g7XSbN6#xJL3IG5Ab98TVWiLoYK}0J`O|w!cN=+-'
    ')&qz&7Db~+T%*^8g08mQ<1QY-'
    'O00;o7y_a2qWm!}$0000k0000L0001UbZ>HHFKKROZ!ckVbaH88b#!HO(^AkaNv$YR&`rzCDM>9-'
    '(9KLq%>#1F^NX@G^U`%oic(W`Q}dGZQ-C}!08mQ<1QY-'
    'O00;o7y_a36;d6{|0001<0000I0001UbZ>HHFKKROZ!cwdV{CO~Wj&424TCTYME^ZXKawT70Rvc&m=+b{$Z;syz77@q+|${o'
    'yNAmyfO`%&C<}oLV|bGXx3%2xGKmiDs3&q$DtbSq&hu@Q57V8}Zuqi%REUZPMBC{ZL=RJ4*61NF#p)7A!i{5Hdrn7rkzM}{K'
    'Tt~p1QY-O00;o7y_a2nJs3O`0000I0000t0001UbZ>HHFK=RMWn*-6FEltWH8wV5Ha9e4F*q_dVl`xAG-'
    'PIBHZo;7H8NykW-((jG-NbmGdQbY^geacKgb}><Geo`gAgmT4ggR~0|XQR000O8slAt7ie&qBxc~qFv;Y7AHvj+tb98TVWiM'
    '}HYGq?|b1ye$FJv=fI59LgH)b?qG&Eu`IWaOaWn*P#IWsadWHUA}VKZhoH#cMfv;a&0cmb7;Q3`@U6h-@<RXqI7<T;M-'
    'sYJAbHV}P`I;Nlv<P(BuNv)vOw3E=F|Gw_!!nyZWei%9doun(dItR{iZOE`@sx{jtCFh6}OU$|~b&V-'
    'EX!1(gNm_q}gY{xzdzoe5`^xsMA7uwI=NTH4#0+a>L{%+A;{HI?(h4Jt@7L3UjpQck8*X~n$i`1nz&$9tb5wShpn&7-'
    'gAlYvjhIvT`+<2z2~$Rhr-'
    '%9g8b3(WP)h>@6aWAK2mq<QmtCE~?oAi~000#L001`t0047zZ*pZXZ(?d?V{~&bVq`BlH8y2oH#IqCGchq{Hez8lVm4+lV`D'
    'OAGc#g2Vl!efV=-beH>+UuK6TPR$ROF^$y1|8Pnj6RPcpRw08mQ<1QY-'
    'O00;o7y_a2mKzX+k0000G0000t0001UbZ>HHFK=RMWn*-'
    '6FJmz;VlX!|Fl8_?Gcz<aH)3IAV`gMDH)dopG&E&0H8eOdH)1e0WihK@^geacKgb|u1p@<*G*c!3P)h>@6aWAK2mq<Qmt78T'
    'c{+Fi0046U001`t0047zZ*pZXZ(?d?V{~&bWo0inWHdH3H!?RiWHL8lW;HftWi~f6VKz56GGbyfWH2>1W-'
    'v54V*zsjjQ@B6D=A7%RWLL(WH2-^Ff%bxNYpE-C}G$;HE((3XTfi~qVstUeYT!$Eh8-sRgnB}_wq!AlEYgv!74q%a?-'
    'se)VAL7{gw1G==R4$zCIREmFf9;sbDn+Hx%<R8oN}lJ%6SCqRXR@hHAEl0E84TjZjMi1QY-'
    'O00;o7y_a1800002000000000J0001UbZ>HHFK=RMWn*-'
    '6FKKROZ!ZG?P)h>@6aWAK2mq<Qmt6n=0006200000000vJ0047zZ*pZXZ(?d?V{~&baA9L>F9QHjO9KQH000080I9u~T>t<8'
    '00IC20000001*HH0CRM2a%C@aWoC0PXk}q!b1wq`P)h>@6aWAK2mq<QmtEGdFPkX<001cf001}u0047zZ*pZXa%E<7FK%IPb'
    'YU-HGcz|hHe)$6VKrrAIAS?3GB7eWF)}hUEiyASH8D3WF)(3fVlf55!4Uu;2m`Rc(*WhHj3Wa3k6^+n<WVQb(>*2BtY1&SP}'
    'p)YBx`+8O9KQH000080I9u~T>t<800IC20000001yBG0CRM2a%C@aWoC0PbYW+6F9QHjO928D02BZK00;o7y_a3i>_K*|000'
    '2v0000k00000000000001h0RR910AXWvX?AIJc`q<DGhsI|I5#&mV>LH2Vq`dBGBsgjVr616VrFAxHDfMnb8l`?O928D02BZ'
    'K00;o7y_a3jX$j)I0000L0RR9A00000000000001h0r>y`0CR6GGA?R!Z*EXa0Rj{N6aWAK2mq<QmtC)!{aaK3003wJ000aC'
    '0000000000004ji+yMXpb98TVWiMlIZf0p`P)h*<6aW+e000O8slAt7wPR#g7XSbN6#xJL3IG5A0000000000fB{+p0047zZ'
    '*pZXNJT+JP)h*<6aW+e000O8slAt7fn`}#EdT%jE&u=k6#xJL0000000000fB~5T0047zZ*pZXX>Mk3FJW|aa%p09bY*i;O9'
    '28D02BZK00;o7y_a36;d6{|0001<0000I00000000000001h0r>&|0CRM2a%C@RZf0*UWq4z3b!25wO928D02BZK00;o7y_a'
    '2nJs3O`0000I0000t00000000000001h0ht2;0CRM2a%C@XVrpe$baO8>I4?CeHe)t7G-'
    '5G0GB#p0WMedBW??omWjQr6WMXD9V=^>kG-ES3P)h*<6aW+e000O8slAt7ie&qBxc~qFv;Y7AHvj+t0000000000fB^yo004'
    '7zZ*pZXZ(?d?V{~&bH)bznGh#R~G&eV9G-5O~VlX)|GBRajWo9`uGBac|HZWl`W;ZuCWKc^10u%rg000080I9u~U7f-'
    '1O&9<G02KfL05<>t00000000000Du7y1pokZbZ>HHFK=RMWn*-6FJfdbIW;zAVK+57W-~D{W;SABHDWeqFk@pfW-'
    '~KlIbt(nF=H`eF*i_40Rj{N6aWAK2mq<QmtB28dAAY(000mG001`t0000000000004jieFXpjb98TVWiM}HYGq?|b1!2tFJd'
    'q^GcaW^F*7qXG&f>lWMgJzG&g2sF*Gz~GBq?fFgIc_Hf1qTO928D02BZK00;o7y_a1MZ+SX+0001U0000t00000000000001'
    'h0ptY$0CRM2a%C@XVrpe$baO9dWiK~mG&VFhGB-'
    'A4GB;snH8y2sHa9b2Ha9miVq!96Ff})3Ff=)1P)h*<6aW+e000O8slAt7000000ssI2000006951J00000000mG{Xww?0047'
    'zZ*pZXZ(?d?V{~&bX>Mk3FHlPX0u%rg000080I9u~T>t<800IC200000022TJ000000000G0R2Ja1^@tabZ>HHFK=RMWn*-'
    '6FK}UFYcEhs0Rj{N6aWAK2mq<Qmt6n=0006200000000pH00000000005CHu_7Y6_Ub98TVWiN7NW^*rSWnpA<FHlPX0u%rg'
    '000080I9u~UDmKKn<)SQ04V?f05|{u00000000000Du8V2LJ$bbZ>HHFLGsOb1!aTZ**ZVVKXx~I5uNBGhsDlV>n_tFETJPH'
    'Zd|XGc7VRG&M0dEio`*W@0f=O928D02BZK00;o7y_a1800002000000000G000000000001yEELB|IG0CRM2a%C@aWoC0PbY'
    'W+6FHlPb1^@s601yBW0OkY$0QUy~0000'
)
if shutil.which('git'):
    from undo import Undo

    old_state, old_work = scratch / 'old', scratch / 'old-work'
    old_work.mkdir()
    home = json.dumps(str(old_work))[1:-1].encode()
    with zipfile.ZipFile(io.BytesIO(base64.b85decode(OLD))) as pack:
        pack.extractall(old_state / 'checkpoints')
    for path in [old_state / 'checkpoints' / 'so-2.json', *(old_state / 'checkpoints' / 'activity').iterdir()]:
        data = path.read_bytes().replace(b'@WS@\\\\', home + json.dumps(os.sep)[1:-1].encode()).replace(b'@WS@', home)
        path.write_bytes(data)
    for name, text in {'a.txt': b'AI', 'new.txt': b'ai', 'của tôi.txt': b'chu sua'}.items():
        (old_work / name).write_bytes(text)
    (old_work / 'big.bin').write_bytes(b'0' * (21 << 20))
    later = time.time() + 9_000_000
    os.utime(old_work / 'của tôi.txt', (later, later))
    before = Undo(str(old_state), undo_desk.pick)
    marks = before.list_marks('s')['moc']
    check('a point of 1.177.0 is listed', len(marks) == 1 and marks[0]['ly_do'] == 'sửa a.txt', marks)
    done = before.restore('s', marks[0]['id'])
    left = {path.name: path.read_bytes() for path in old_work.iterdir() if path.name != 'big.bin'}
    check('and goes back, byte for byte', left == {'a.txt': b'1\r\n2\r\n', 'gone.txt': b'x', 'của tôi.txt': b'chu sua'}, (left, done))
    check("the owner's own edit is named", any(line.startswith('của tôi.txt') for line in done['giu_nguyen']), done)
else:
    print('skip: points of 1.177.0 need git to be read')

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.stdout.flush()
os._exit(1 if failed else 0)
