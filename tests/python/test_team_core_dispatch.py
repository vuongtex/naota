"""Naota Core hands a job to an existing team, and the result comes back to the chat that asked.

    python tests/run.py team_core_dispatch

The real host is used (`main` plus `team_api.current()`) but no model: job states are moved by
hand through the Kanban store, the same way the team runner moves them. The issue's acceptance
points all have a check: exactly one job, a resend never makes a second one, wrong rights or a
team of another brain are refused BEFORE any job exists, the report lands in the right chat,
DONE is not PASSED, and the approval gate still belongs to the owner.
"""

from _paths import ROOT, main_family_source  # noqa: E402,F401
import asyncio, importlib.util, json, os, tempfile, threading, time
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-core-dispatch-')
BRAIN = Path(tempfile.mkdtemp(prefix='naota-core-dispatch-brain-'))
OTHER_BRAIN = Path(tempfile.mkdtemp(prefix='naota-core-dispatch-brain2-'))
AGENT_SLUGS = {BRAIN: ('lan', 'minh'), OTHER_BRAIN: ('xa',)}
for brain_root, slugs in AGENT_SLUGS.items():
    agents_dir = brain_root / 'agents'
    agents_dir.mkdir()
    for slug in slugs:
        card = f'---\nname: {slug}\nrole: Thành viên\n---\nBạn là {slug}.\n'
        (agents_dir / f'{slug}.md').write_text(card, encoding='utf-8', newline='\n')

import main, turn_context  # noqa: E402
from _team_harness import install  # noqa: E402

failures = []


def check(name, cond, extra=''):
    note = f'  [{extra}]' if extra and not cond else ''
    print(f"{'ok   ' if cond else 'FAIL '}{name}{note}")
    if not cond:
        failures.append(name)


async def drop_event(event):
    return None


main._CHAT_RUNTIME.publish = drop_event
team_api_host = main._TEAM_API
turns_opened = []


def forbid_team_turn(team, key, role):
    turns_opened.append((key, role))
    raise AssertionError('giao việc không được tự mở lượt nhóm trong test')


install(team_api_host, forbid_team_turn)
team_api_host.room.kit.ports.judge = None  # who may speak up unasked is not part of this test
# The server's event loop, without its beats: no waiting job starts and no report goes out unless asked below.
server_loop = asyncio.new_event_loop()
threading.Thread(target=server_loop.run_forever, daemon=True).start()
team_api_host.main.bind(server_loop)
REPORTS = []
CHANNEL_WORKS = [True]


def record_report(owner_chat, text, **fields):
    """Stand-in for the owner notifier: keep the message, answer ok unless the channel is 'broken'."""
    REPORTS.append({'to': owner_chat, 'text': text, **fields})
    works = CHANNEL_WORKS[0]
    return (works, '' if works else 'kênh hỏng')


team_api_host.deps.report = record_report

plugin_spec = importlib.util.spec_from_file_location(
    'naota_team_plugin', ROOT / 'system' / 'plugins' / 'naota-team' / '__init__.py'
)
team_plugin = importlib.util.module_from_spec(plugin_spec)
plugin_spec.loader.exec_module(team_plugin)
registered = []


class PluginContext:
    """Just enough of the plugin host for naota-team to register its tool."""

    def __init__(self, vault_root):
        self.vault_root = vault_root
        self.slug = 'naota-team'

    def register_tool(self, **tool):
        registered.append(tool)

    def register_hook(self, *args, **options):
        pass


team_plugin.register(PluginContext(str(BRAIN)))
team_tool = registered[0]['handler']
tool_description = registered[0]['description']
tool_schema = registered[0]['schema']


def call_tool(args, turn=None, root=BRAIN):
    """Run the team tool as if called during `turn` (None means no turn at all)."""

    async def during_turn():
        context_token = turn_context.bind(turn)
        try:
            return await team_tool(args, PluginContext(str(root)))
        finally:
            turn_context.reset(context_token)

    return asyncio.run_coroutine_threadsafe(during_turn(), server_loop).result(60)


def send_reports():
    """One beat of the reports, to its end; how many were delivered."""
    said_before = [task['metadata'].get('core_said') for task in kanban.team_core_watch()]
    watched = [task['id'] for task in kanban.team_core_watch()]
    team_api_host.reports.tick()
    for _ in range(2000):
        if not team_api_host.reports._sending:
            break
        time.sleep(0.005)
    said_now = [(kanban.get_task(task_id).get('metadata') or {}).get('core_said') for task_id in watched]
    return sum(1 for old, new in zip(said_before, said_now) if old != new)


teams = team_api_host.service
kanban = main.tasks_feature.store
HOME_KEY, OTHER_KEY = main._brain_key(str(BRAIN)), main._brain_key(str(OTHER_BRAIN))
content_team = teams.create(HOME_KEY, 'Phòng nội dung', ['lan', 'minh'], 'lan')['team']
leaderless_team = teams.create(HOME_KEY, 'Nhóm không trưởng', ['lan', 'minh'])['team']
archived_team = teams.create(HOME_KEY, 'Nhóm cũ', ['lan'], 'lan')['team']
teams.update(archived_team['team_id'], {'status': 'archived'})
foreign_team = teams.create(OTHER_KEY, 'Nhóm brain khác', ['xa'], 'xa')['team']


def job_count(team):
    """Jobs of the team in any state: waiting, running, blocked or finished."""
    queue = kanban.team_queue(team['team_id'])
    finished = kanban.team_history(team['team_id'], 50)
    return len(queue['waiting']) + len(finished) + len(queue['blocked']) + len(queue['running'])


OWNER = turn_context.make(
    'dashboard', chat_id='sess_web_1', la_chu=True, session_id='sess_web_1', message_id=41
)

# Part 1: rights are checked BEFORE a job is created.
check(
    'tool mô tả op dispatch và job, schema có objective/assignee/request_id/task',
    'dispatch' in tool_description
    and 'job (' in tool_description
    and {'dispatch', 'job'} <= set(tool_schema['properties']['op']['enum'])
    and all(
        field in tool_schema['properties']
        for field in ('objective', 'assignee', 'request_id', 'task')
    ),
)
reply = call_tool(
    {'op': 'dispatch', 'team': 'Phòng nội dung', 'objective': 'Viết 3 bài'}, turn=None
)
check(
    'không có lượt (không rõ ai giao): từ chối',
    reply.startswith('ERROR') and job_count(content_team) == 0,
    reply,
)
reply = call_tool(
    {'op': 'dispatch', 'team': 'Phòng nội dung', 'objective': 'Viết 3 bài'},
    turn=turn_context.make('team', chat_id=content_team['team_id'], team_gate='g1'),
)
check(
    'một bước việc nhóm không được giao việc sang nhóm',
    reply.startswith('ERROR') and job_count(content_team) == 0,
    reply,
)
reply = call_tool(
    {'op': 'dispatch', 'team': 'Phòng nội dung', 'objective': 'Viết 3 bài'},
    turn=turn_context.make('telegram', sender_id='99', chat_id='99', la_chu=False),
)
check(
    'người không phải chủ (bot chăm khách): từ chối',
    reply.startswith('ERROR') and job_count(content_team) == 0,
    reply,
)
reply = call_tool(
    {'op': 'dispatch', 'team': foreign_team['team_id'], 'objective': 'Lấy dữ liệu'}, turn=OWNER
)
check(
    'nhóm của brain khác (theo mã): coi như không có, không tạo việc',
    reply.startswith('ERROR') and job_count(foreign_team) == 0,
    reply,
)
reply = call_tool({'op': 'dispatch', 'team': 'Nhóm cũ', 'objective': 'Viết 3 bài'}, turn=OWNER)
check(
    'nhóm đã lưu trữ: từ chối, không tự mở lại',
    reply.startswith('ERROR') and 'lưu trữ' in reply and job_count(archived_team) == 0,
    reply,
)
reply = call_tool(
    {'op': 'dispatch', 'team': 'Nhóm không trưởng', 'objective': 'Viết 3 bài'}, turn=OWNER
)
check(
    'nhóm chưa có trưởng nhóm và không chỉ người nhận: từ chối, nói cách sửa',
    reply.startswith('ERROR') and 'assignee' in reply and job_count(leaderless_team) == 0,
    reply,
)
reply = call_tool(
    {'op': 'dispatch', 'team': 'Phòng nội dung', 'objective': 'Viết 3 bài', 'assignee': 'khong-co'},
    turn=OWNER,
)
check(
    'người nhận không có trong nhóm: từ chối',
    reply.startswith('ERROR') and job_count(content_team) == 0,
    reply,
)
reply = call_tool({'op': 'dispatch', 'team': 'Phòng nội dung', 'objective': '  '}, turn=OWNER)
check('thiếu objective: từ chối', reply.startswith('ERROR') and job_count(content_team) == 0, reply)

# Part 2: one dispatch, one job; sending again never adds another.
reply = call_tool(
    {
        'op': 'dispatch',
        'team': 'phòng nội dung',
        'objective': 'Viết 3 bài về nước mắm\n\nMỗi bài 500 chữ',
    },
    turn=OWNER,
)
check(
    'chủ giao trong web chat: tạo 1 việc nhóm',
    reply.startswith('Đã giao cho team "Phòng nội dung"') and job_count(content_team) == 1,
    reply,
)
first_job = kanban.team_queue(content_team['team_id'])['waiting'][0]
core_meta = (first_job.get('metadata') or {}).get('core') or {}
check(
    'việc nhớ nơi báo là đúng khung chat web đang hỏi',
    core_meta.get('report_to') == 'web:sess_web_1' and core_meta.get('kenh') == 'dashboard',
    core_meta,
)
check(
    'tiêu đề là đoạn đầu của mục tiêu, cả mục tiêu là yêu cầu',
    first_job['title'] == 'Viết 3 bài về nước mắm' and '500 chữ' in first_job['intent'],
    first_job,
)
check(
    'trả về mã việc và mã đối chiếu',
    first_job['id'] in reply and core_meta.get('correlation_id', 'x') in reply,
    reply,
)
check('lời trả không hứa sẽ chờ: kết quả tự báo về', 'tự báo về' in reply, reply)
dispatch_message = (
    main.get_store().message_by_client_id(
        content_team['session_id'], 'core:' + core_meta['correlation_id']
    )
    or {}
)
check(
    'tin giao việc nằm trong khung chat nhóm, của chủ, ghi rõ qua Naota Core',
    first_job['source_ref'] == f"msg:{content_team['session_id']}:{dispatch_message.get('id')}"
    and (dispatch_message.get('meta') or {}).get('via_core', {}).get('correlation_id')
    == core_meta['correlation_id'],
    dispatch_message,
)
retry_reply = call_tool(
    {
        'op': 'dispatch',
        'team': 'Phòng nội dung',
        'objective': 'Viết 3 bài về nước mắm\n\nMỗi bài 500 chữ',
    },
    turn=OWNER,
)
check(
    'gọi lại y hệt trong cùng lượt (thử lại): KHÔNG tạo việc thứ hai, trả đúng việc cũ',
    'không tạo việc thứ hai' in retry_reply
    and first_job['id'] in retry_reply
    and job_count(content_team) == 1,
    retry_reply,
)
keyed_reply = call_tool(
    {
        'op': 'dispatch',
        'team': 'Phòng nội dung',
        'objective': 'Một việc khác hẳn',
        'request_id': 'kh-001',
    },
    turn=OWNER,
)
keyed_again = call_tool(
    {
        'op': 'dispatch',
        'team': 'Phòng nội dung',
        'objective': 'Một việc khác hẳn',
        'request_id': 'kh-001',
    },
    turn=turn_context.make(
        'dashboard', chat_id='sess_web_2', la_chu=True, session_id='sess_web_2', message_id=3
    ),
)
check(
    'cùng request_id từ lượt khác: vẫn một việc, nơi báo giữ nơi giao đầu',
    'Đã giao' in keyed_reply
    and 'không tạo việc thứ hai' in keyed_again
    and job_count(content_team) == 2
    and (
        kanban.team_core_find(content_team['team_id'], 'kh-001')['metadata']['core']['report_to']
        == 'web:sess_web_1'
    ),
    (keyed_reply, keyed_again),
)
reply = call_tool(
    {
        'op': 'dispatch',
        'team': 'Nhóm không trưởng',
        'objective': 'Soát lỗi chính tả',
        'assignee': 'minh',
    },
    turn=OWNER,
)
check(
    'nhóm không trưởng nhưng chỉ đích danh người nhận: giao được',
    reply.startswith('Đã giao') and job_count(leaderless_team) == 1,
    reply,
)

# Part 3: reading a job's state back.
reply = call_tool({'op': 'job', 'team': 'Phòng nội dung', 'task': first_job['id']}, turn=OWNER)
check(
    'job theo mã việc: trạng thái chờ, nghiệm thu nói rõ nhóm không bật',
    'team_queued' in reply and 'team không bật' in reply,
    reply,
)
reply = call_tool({'op': 'job', 'team': 'Phòng nội dung', 'task': 'kh-001'}, turn=OWNER)
check('job theo mã đối chiếu', 'Một việc khác hẳn' in reply, reply)
reply = call_tool({'op': 'job', 'team': 'Nhóm không trưởng', 'task': first_job['id']}, turn=OWNER)
check('job của nhóm khác: không lộ việc', reply.startswith('ERROR'), reply)

# Part 4: reporting back to the chat that dispatched.
check(
    'việc còn chờ: chưa báo gì',
    send_reports() == 0 and not REPORTS,
    REPORTS,
)
claimed = kanban.claim_team_next(content_team['team_id'], 'test-worker')
check('nhận đúng việc đầu hàng', claimed and claimed['id'] == first_job['id'], claimed)
check('đang làm: chưa báo', send_reports() == 0 and not REPORTS, REPORTS)
kanban.team_finish(first_job['id'], 'Đây là 3 bài viết KẾT-QUẢ-ABC')
reported = send_reports()
check(
    'xong: báo đúng một tin về đúng khung chat web',
    reported == 1 and len(REPORTS) == 1 and REPORTS[0]['to'] == 'web:sess_web_1',
    REPORTS,
)
check(
    'tin báo có kết quả, nói XONG nhưng chưa ai xác nhận ĐẠT',
    'KẾT-QUẢ-ABC' in REPORTS[0]['text']
    and 'không bật nghiệm thu' in REPORTS[0]['text']
    and 'KẾT-QUẢ-ABC' in REPORTS[0]['ngan'],
    REPORTS[0],
)
check(
    'tin báo đi vào hòm thư với khoá chống trùng và đúng brain',
    REPORTS[0]['dedup'].startswith(f"teamcore:{first_job['id']}:")
    and REPORTS[0]['brain'] == HOME_KEY,
    REPORTS[0],
)
check(
    'báo một lần: vòng sau không báo lại',
    send_reports() == 0 and len(REPORTS) == 1,
    REPORTS,
)
check(
    'việc đã báo lần cuối thôi được theo dõi',
    all(t['id'] != first_job['id'] for t in kanban.team_core_watch()),
)

keyed_job = kanban.team_core_find(content_team['team_id'], 'kh-001')
kanban.claim_team_next(content_team['team_id'], 'test-worker')
kanban.team_block(keyed_job['id'], 'waiting_user', 'cần chủ duyệt đăng bài')
CHANNEL_WORKS[0] = False
REPORTS.clear()
check(
    'kênh hỏng: không đánh dấu đã báo',
    send_reports() == 0 and len(REPORTS) == 1,
)
CHANNEL_WORKS[0] = True
REPORTS.clear()
reported = send_reports()
check(
    'chờ chủ quyết: báo về, nói rõ Naota không tự duyệt',
    reported == 1
    and 'Naota không tự duyệt' in REPORTS[0]['text']
    and 'cần chủ duyệt đăng bài' in REPORTS[0]['text'],
    REPORTS,
)
check(
    'cổng duyệt vẫn là của chủ: việc vẫn bị chặn sau khi báo',
    kanban.get_task(keyed_job['id'])['status'] == 'team_blocked',
)
check(
    'việc còn chờ chủ: vẫn theo dõi tiếp',
    any(t['id'] == keyed_job['id'] for t in kanban.team_core_watch()),
)
kanban.team_cancel(keyed_job['id'], 'chủ huỷ')
REPORTS.clear()
reported = send_reports()
check(
    'huỷ: báo một tin rồi thôi theo dõi',
    reported == 1
    and 'huỷ' in REPORTS[0]['text'].lower()
    and all(t['id'] != keyed_job['id'] for t in kanban.team_core_watch()),
    REPORTS,
)

# Part 5: other channels and scheduled background jobs report back to where they came from.
def report_place_of(turn, request_id):
    """Where a job handed over during `turn` will be reported, or the refusal."""
    job_args = {'objective': 'Soát bảng giá', 'assignee': 'minh', 'request_id': request_id}
    said = call_tool({'op': 'dispatch', 'team': 'Nhóm không trưởng', **job_args}, turn=turn)
    job = kanban.team_core_find(leaderless_team['team_id'], request_id)
    return job['metadata']['core']['report_to'] if job else said


telegram_turn = turn_context.make('telegram', sender_id='123', chat_id='123', la_chu=True)
place = report_place_of(telegram_turn, 'tele-1')
check('Telegram của chủ: báo về đúng chat Telegram đó', place == '123', place)
zalo_turn = turn_context.make('zalo', sender_id='a', chat_id='zalo:abc', la_chu=True)
place = report_place_of(zalo_turn, 'zalo-1')
check('Zalo của chủ: giữ tiền tố zalo:', place == 'zalo:abc', place)
kanban_turn = turn_context.make('kanban', chat_id='web:sess_9', job='kanban:t_1')
place = report_place_of(kanban_turn, 'nen-1')
check('việc nền chủ đã lên lịch: được giao, báo về nơi của việc nền', place == 'web:sess_9', place)

# Part 6: the dashboard side.
TEAMS_JS = (ROOT / 'dashboard' / 'teams.js').read_text(encoding='utf-8')
VI_STRINGS = json.loads((ROOT / 'dashboard' / 'i18n' / 'vi.json').read_text(encoding='utf-8'))
EN_STRINGS = json.loads((ROOT / 'dashboard' / 'i18n' / 'en.json').read_text(encoding='utf-8'))
check(
    "khung chat nhóm ghi 'qua Naota Core' trên tin Core gửi",
    'metaObj.via_core' in TEAMS_JS
    and VI_STRINGS.get('teams.via_core') == 'qua Naota Core'
    and EN_STRINGS.get('teams.via_core') == 'via Naota Core',
)
check(
    'host nối báo về bằng _notify_owner',
    team_api_host.deps.report is record_report
    and "'report': '_notify_owner'" in main_family_source(),
)

check('giao việc và báo về không mở lượt nào của nhóm', turns_opened == [], turns_opened)
print()
if failures:
    print('FAILED: ' + ', '.join(failures))
    raise SystemExit(1)
print('All passed')
