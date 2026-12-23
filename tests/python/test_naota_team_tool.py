"""Kiểm tool `naota_team`: từ chat, Naota lập nhóm, đổi thành viên, lưu trữ, xoá nhóm và tạo trợ lý dùng model riêng.

    python tests/run.py naota_team_tool

Dùng host thật (`main.app` đang chạy, `team_api.current()`). Không có tin nào gửi vào nhóm, nên không lượt nhóm
nào được mở và không model nào bị gọi: nếu có, `_forbid_turn` bên dưới sẽ ghi lại và ca cuối báo lỗi.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, runpy, tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-teamtool-state-')


def new_brain(tag, people=()):
    root = Path(tempfile.mkdtemp(prefix=f'naota-teamtool-{tag}-'))
    folder = root / 'agents'
    folder.mkdir()
    for slug in people:
        name = slug.capitalize()
        body = f'---\nname: {name}\nrole: Thành viên\n---\nBạn là {name}.\n'
        (folder / f'{slug}.md').write_text(body, encoding='utf-8', newline='\n')
    return root


HOME = new_brain('home', ('lan', 'minh', 'hoa'))
OTHER = new_brain('other')

import main, mcp_hub, team_api  # noqa: E402
import _team_harness as TR  # noqa: E402

bad = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok or not detail else f'  {detail}'))
    if not ok:
        bad.append(label)


async def _swallow(_packet):
    return None


turns_opened = []


def _forbid_turn(team, key, role):
    turns_opened.append((key, role))
    raise AssertionError('naota_team mở một lượt nhóm, việc này không được xảy ra')


main._CHAT_RUNTIME.publish = _swallow
host = TR.LiveHost(main, _forbid_turn)
host.__enter__()

# Nạp plugin như host làm, rồi lấy ra đúng cái handler nó đăng ký.
registered = []


def make_ctx(root):
    return SimpleNamespace(
        vault_root=root,
        slug='naota-team',
        register_tool=lambda **kw: registered.append(kw),
        register_hook=lambda *a, **kw: None,
    )


plugin_file = ROOT / 'system' / 'plugins' / 'naota-team' / '__init__.py'
runpy.run_path(str(plugin_file), run_name='naota_team_plugin')['register'](make_ctx(str(HOME)))
spec = registered[0] if registered else {}
check(
    'plugin chỉ đăng ký một tool tên naota_team, cấp quyền safe',
    len(registered) == 1 and spec.get('name') == 'naota_team' and spec.get('min_mode') == 'safe',
    registered,
)
handler = spec['handler']
check('naota_team nằm trong nhóm tool riêng của chủ', 'naota_team' in mcp_hub.OWNER_ONLY_TOOLS)


def tool(root=HOME, **args):
    where = str(root) if root else ''
    return host.run(handler, args, make_ctx(where))


check('host đã gắn tool vào phần team của máy chủ', not tool(op='list_agents').startswith('ERROR'))
store = team_api.current().teams


def home_teams():
    return store().list_teams(main._brain_key(str(HOME)))


def leader_slug(team_id):
    leader = store().get(team_id)['leader_key']
    return next((m['slug_at_join'] for m in store().members(team_id) if m['agent_key'] == leader), None)


def leader_is(team_id, slug):
    return leader_slug(team_id) == slug


def agent_text(slug):
    return (HOME / 'agents' / f'{slug}.md').read_text(encoding='utf-8')


# -- hỏi han, lỗi đầu vào --
seen = tool(op='list_agents')
check(
    'list_agents kể đủ lan, minh, hoa và ghi là dùng model chính',
    all(s in seen for s in ('lan', 'minh', 'hoa')) and 'model chính' in seen,
    seen,
)
check('không có brain thì báo lỗi, không tự đoán brain', tool(root=None, op='list').startswith('ERROR'))
check('op không có thật: câu lỗi kể các op dùng được', 'create_agent' in tool(op='bay'))

# -- lập nhóm: một trợ lý có sẵn + hai trợ lý mới có model riêng --
said = tool(
    op='create',
    name='Phòng thử 3 AI',
    members=['lan'],
    leader='lan',
    new_agents=[
        {
            'name': 'Người phản biện',
            'role': 'Tìm điểm yếu, đưa cách sửa',
            'model': 'sonnet',
            'model_provider': 'anthropic-cli',
        },
        {'name': 'Người tóm tắt', 'role': 'Tóm tắt sau thảo luận', 'model': 'haiku'},
    ],
)
check('create trả lời đã tạo nhóm và nêu trợ lý mới', said.startswith('Đã lập team') and 'nguoi-phan-bien' in said, said)
critic, summer = agent_text('nguoi-phan-bien'), agent_text('nguoi-tom-tat')
check(
    'file trợ lý mới mang model và provider như đã xin',
    all(x in critic for x in ('model: sonnet', 'model_provider: anthropic-cli'))
    and 'model: haiku' in summer
    and 'model_provider' not in summer,
    (critic, summer),
)
listed = home_teams()
first = listed[0] if listed else {}
check(
    'brain có một nhóm, ba người, Lan cầm trịch',
    len(listed) == 1
    and len(store().members(first['team_id'])) == 3
    and leader_is(first['team_id'], 'lan'),
    listed,
)
team_id = first.get('team_id')
check('nhóm có phiên chat thật, nên hiện được trên trang Nhóm', main.get_store().get_session(first.get('session_id')) is not None)

said = tool(op='create', name='Nhóm lỗi', members=['khong-co'])
check(
    'thành viên không tồn tại: báo lỗi có tên đó, không thêm nhóm nào',
    said.startswith('ERROR') and 'khong-co' in said and len(home_teams()) == 1,
    said,
)

# -- tìm và đổi nhóm --
check('get tìm được nhóm bằng tên, không phân biệt hoa thường', 'Phòng thử 3 AI' in tool(op='get', team='phòng thử 3 ai'))
check('list hiện model riêng của thành viên', 'model sonnet' in tool(op='list'))
check('brain khác không lấy được nhóm này', tool(root=OTHER, op='get', team=team_id).startswith('ERROR'))

said = tool(op='update', team=team_id, name='Phòng thử')
check('update đổi được tên nhóm', '"Phòng thử"' in said and store().get(team_id)['name'] == 'Phòng thử', said)
said = tool(op='add_member', team=team_id, slug='hoa')
check('add_member đưa Hoa vào, nhóm thành bốn người', 'hoa' in said and len(store().members(team_id)) == 4, said)
said = tool(op='remove_member', team=team_id, member='hoa')
check('remove_member bằng slug bỏ Hoa ra, còn ba', len(store().members(team_id)) == 3, said)
said = tool(op='set_leader', team=team_id, member='nguoi-phan-bien')
check('set_leader bằng slug đổi trưởng nhóm', leader_is(team_id, 'nguoi-phan-bien'), said)
said = tool(
    op='create_agent',
    name='Người viết',
    role='Viết bản nháp',
    model='gpt-5.5',
    model_provider='openai-oauth',
    team=team_id,
    leader=True,
)
check(
    'create_agent vừa tạo trợ lý, vừa xếp vào nhóm, vừa cho làm trưởng nhóm',
    'nguoi-viet' in said and 'trưởng nhóm' in said and leader_is(team_id, 'nguoi-viet'),
    said,
)

# -- model riêng của một trợ lý có sẵn --
check(
    'set_agent_model từ chối provider không biết',
    tool(op='set_agent_model', slug='minh', model='opus', model_provider='xyz').startswith('ERROR'),
)
tool(op='set_agent_model', slug='minh', model='opus', model_provider='anthropic-cli')
minh = agent_text('minh')
check(
    'set_agent_model ghi model mới mà không mất tên và lời dặn',
    all(x in minh for x in ('model: opus', 'name: Minh', 'Bạn là Minh.')),
    minh,
)
said = tool(op='set_agent_model', slug='minh', model='')
check(
    'model rỗng đưa trợ lý về model chính và gỡ provider',
    'model chính' in said and 'model_provider' not in agent_text('minh'),
    said,
)

# -- xoá: cần lưu trữ trước và cần confirm=true --
check('delete không kèm confirm thì bị từ chối', tool(op='delete', team=team_id).startswith('ERROR'))
check(
    'nhóm còn hoạt động thì có confirm cũng chưa xoá, câu trả lời nhắc lưu trữ',
    'lưu trữ' in tool(op='delete', team=team_id, confirm=True) and store().get(team_id) is not None,
)
check(
    'archive chuyển nhóm sang archived',
    'lưu trữ' in tool(op='archive', team=team_id) and store().get(team_id)['status'] == 'archived',
)
reopened = tool(op='unarchive', team=team_id)
status_after_reopen = store().get(team_id)['status']
check(
    'unarchive mở lại nhóm, sau đó archive lại được',
    'mở lại' in reopened and status_after_reopen == 'active' and 'lưu trữ' in tool(op='archive', team=team_id),
)
session_id = store().get(team_id)['session_id']
said = tool(op='delete', team=team_id, confirm=True)
check(
    'nhóm đã lưu trữ thì xoá hẳn: nhóm, danh sách thành viên và phiên chat đều mất',
    said.startswith('Đã xoá')
    and store().get(team_id) is None
    and store().members(team_id, include_removed=True) == []
    and main.get_store().get_session(session_id) is None,
    said,
)
check('xoá nhóm không xoá file trợ lý', (HOME / 'agents' / 'nguoi-phan-bien.md').is_file())

# -- trang Nhóm đi qua cùng phần quản lý team --
web = host.client
q = {'brain': str(HOME)}
made = web.post('/teams', params=q, json={'name': 'Nhóm route', 'members': ['lan', 'minh'], 'leader_slug': 'lan'}).json()
route_id = made['team']['team_id']
resp = web.delete(f'/teams/{route_id}', params=q)
check(
    'DELETE /teams với nhóm chưa lưu trữ trả 400 và giữ nhóm',
    resp.status_code == 400 and store().get(route_id) is not None,
    resp.text,
)
web.patch(f'/teams/{route_id}', params=q, json={'status': 'archived'})
resp = web.delete(f'/teams/{route_id}', params=q)
check('DELETE /teams với nhóm đã lưu trữ trả 200 và nhóm mất', resp.status_code == 200 and store().get(route_id) is None, resp.text)
check('GET nhóm vừa xoá trả 404', web.get(f'/teams/{route_id}', params=q).status_code == 404)

again = {'name': 'Nhóm gửi lại', 'members': ['lan'], 'client_req_id': 'req-1'}
one = web.post('/teams', params=q, json=again).json()
two = web.post('/teams', params=q, json=again).json()
check(
    'POST /teams lặp cùng client_req_id: lần hai trả lại nhóm cũ, đánh dấu duplicate',
    two.get('duplicate') is True and 'duplicate' not in one and one['team']['team_id'] == two['team']['team_id'],
    (one, two),
)

# -- qua hub thật: chủ dùng được, bot chăm khách không thấy --
import plugins_host  # noqa: E402

card = next((p for p in plugins_host.describe(None) if p.get('slug') == 'naota-team'), None) or {}
check(
    'plugin naota-team đi kèm app, bật sẵn, nạp không lỗi, khai đúng một tool và min_mode safe',
    not card.get('error')
    and (card.get('enabled'), card.get('source'), card.get('min_mode')) == (True, 'bundled', 'safe')
    and card.get('tools') == ['naota_team'],
    card,
)

FIND = {'query': 'tạo nhóm chat trợ lý'}


async def visible(tools, routes):
    names = [t.get('fn') or t.get('name') for t in tools]
    if 'naota_search_tools' not in names:
        return 'naota_team' in names, names
    found = await routes['naota_search_tools']['call'](FIND)
    return 'naota_team' in found, names


async def through_hub():
    tools, routes = await mcp_hub.discover_all('full', vault_root=str(HOME))
    owner_sees, names = await visible(tools, routes)
    if 'naota_search_tools' in names:
        reply = await routes['naota_run_tool']['call']({'name': 'naota_team', 'args': {'op': 'list_agents'}})
    else:
        reply = await routes['naota_team']['call']({'op': 'list_agents'})
    check('gọi naota_team qua route của hub chạy thật (list_agents có lan)', 'lan' in str(reply), reply)
    bot_tools, bot_routes = await mcp_hub.discover_all('full', vault_root=str(HOME), for_bot=True)
    bot_sees, _ = await visible(bot_tools, bot_routes)
    return owner_sees, bot_sees


owner_sees, bot_sees = asyncio.run(through_hub())
check('hub: phiên của chủ tìm được naota_team', owner_sees)
check('hub: bot chăm khách KHÔNG thấy naota_team', not bot_sees)

host.idle()
check('không lượt nhóm nào được mở', turns_opened == [], turns_opened)
host.__exit__(None, None, None)
raise SystemExit(1 if bad else 0)
