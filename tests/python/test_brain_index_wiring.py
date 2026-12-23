"""Naota/index.md joined to the app: real brains folder, real skills, workflows, loops and plugins.

What this pins down:
  - a brain with no loop gets a fresh index, only a changed brain is rebuilt, a plain folder that
    is not a brain is left alone;
  - every kind of change an owner makes on disk reaches the index at the next pass;
  - the index an earlier release (1.176.0) wrote is replaced once, then the file stays still;
  - text saved into the index in an unreadable encoding is copied aside before the rebuild;
  - a plugin that is blocked, or that failed to load, is named as such; a part that cannot be
    read is not reported as empty;
  - GET /naota/index and GET /lint keep their address, their names and what `brain` may be.

Run:
    python tests/python/test_brain_index_wiring.py
"""

import _paths  # noqa: F401  - puts server/ on sys.path
import asyncio
import contextlib
import itertools
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

ROOM = Path(tempfile.mkdtemp(prefix='naota-index-wiring-')).resolve()
for variable, folder in (('NAOTA_STATE_DIR', 'state'), ('BRAINS_DIR', 'brains')):
    (ROOM / folder).mkdir()
    os.environ[variable] = str(ROOM / folder)
os.environ.pop('NAOTA_ENABLE_USER_PLUGINS', None)

from fastapi.testclient import TestClient  # noqa: E402

import claude_cli  # noqa: E402
import main  # noqa: E402
import plugin_authoring  # noqa: E402
import plugins_host  # noqa: E402

failures = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail != '' and not passed else ''))
    if not passed:
        failures.append(label)


# Each write lands a second after the one before, so file systems with coarse times see it too.
_later = itertools.count(1)


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    stamp = time.time() + next(_later)
    os.utime(path, (stamp, stamp))


def named(name, **more):
    return '---\n' + ''.join(f'{k}: {v}\n' for k, v in {'name': name, **more}.items()) + '---\nbody\n'


feature = main.naota_index_feature
BRAINS = ROOM / 'brains'
shop = BRAINS / 'Tiệm Hoa'
main._ensure_brain_scaffold(shop)
(BRAINS / 'just photos').mkdir()
index_file = shop / 'Naota' / 'index.md'


def settle():
    for _ in range(4):
        main._ops_index_sweep()


def swept() -> list:
    return [Path(brain).name for brain in main._ops_index_sweep()]


def section(kind):
    return index_file.read_text(encoding='utf-8').split(f'\n## {kind}\n', 1)[1].split('\n## ', 1)[0]


# ---- 1. The watch, end to end ----
settle()
check('a brain with no loop has an index', index_file.is_file())
check('it reads in Vietnamese on a machine nobody switched', '\nTổng quan: ' in index_file.read_text(encoding='utf-8'))
before = section('Agents').count('\n- ')
for n in range(18):
    write(shop / 'agents' / f'agent-{n}.md', named(f'Agent {n}', role='helper'))
check('only the brain that changed is rebuilt', swept() == ['Tiệm Hoa'])
check('the next pass lists all 18', section('Agents').count('\n- ') == before + 18)
check('a pass with nothing changed rebuilds nothing', swept() == [])
check('a folder that is not a brain gets nothing', list((BRAINS / 'just photos').iterdir()) == [])

home = Path(main._brain_root('brain'))
home.mkdir(parents=True, exist_ok=True)
shutil.rmtree(home / 'Naota', ignore_errors=True)
settle()
check('the default brain gets its index back even with the Naota folder gone', (home / 'Naota' / 'index.md').is_file())
with mock.patch.object(main.loop_feature, 'scheduler_brains', side_effect=RuntimeError('loops are down')):
    check('the watch survives a broken loop side', swept() == [])

# ---- 2. Every kind of change on disk ----
skill = shop / 'skills' / 'viet-thu' / 'SKILL.md'
loop_text = named('Canh đơn', slug='canh-don', enabled='true', mode='auto', interval_min='30', goal='custom')


def switch_skill_off():
    (shop / 'skills' / '.disabled').mkdir(exist_ok=True)
    skill.parent.rename(shop / 'skills' / '.disabled' / 'viet-thu')


def add_plugin(slug, code):
    write(shop / 'plugins' / slug / 'plugin.py', code)
    write(shop / 'plugins' / slug / 'plugin.yaml', f'name: {slug}\nslug: {slug}\nenabled: true\ndescription: d\n')


CHANGES = [
    ('an edited assistant', lambda: write(shop / 'agents' / 'agent-3.md', named('Hạ', role='x')), 'Agents', '**Hạ**'),
    ('a new workflow', lambda: write(shop / 'workflows' / 'giao-tet.md', named('Giao Tết')), 'Workflows', '`giao-tet`'),
    ('a new skill', lambda: write(skill, named('Viết thư', description='soạn thư')), 'Skills', '`viet-thu`'),
    ('a skill switched off', switch_skill_off, 'Skills', '[ĐANG TẮT]'),
    ('a skill of .agents', lambda: write(shop / '.agents' / 'goi-qua' / 'SKILL.md', named('Gói quà', description='g')), 'Skills', '`goi-qua`'),
    ('a new loop', lambda: write(shop / 'Naota' / 'loops' / 'canh-don.md', loop_text), 'Loops', '`canh-don`'),
    ('a loop that paused itself', lambda: write(shop / 'Naota' / 'loop-state.json',
     '{"canh-don": {"auto_paused_reason": "3 errors"}}'), 'Loops', 'tự tạm dừng'),
    ('a plugin of this brain', lambda: add_plugin('tinh-tien', 'def register(ctx):\n    pass\n'), 'Plugins', '`tinh-tien`'),
]
for label, change, kind, sign in CHANGES:
    change()
    check(f'{label}: the pass sees it', 'Tiệm Hoa' in swept())
    check(f'{label}: the index shows it', sign in section(kind), section(kind)[:300])

fresh = index_file.read_text(encoding='utf-8')
for label, change in (
    ('typed into by hand', lambda: write(index_file, fresh.replace('## Skills', 'my note\n\n## Skills'))),
    ('text added at the end', lambda: write(index_file, fresh + '\nmy note\n')),
    ('deleted', index_file.unlink),
    ('emptied', lambda: write(index_file, '')),
):
    change()
    swept()
    check(f'an index {label} is whole again', index_file.read_text(encoding='utf-8') == fresh)
settle()
stamp = index_file.stat().st_mtime_ns
index_file.write_bytes(fresh.replace('\n', '\r\n').encode('utf-8'))  # what Git does on Windows
crlf = index_file.read_bytes()
settle()
check('line endings alone do not rewrite the file', index_file.read_bytes() == crlf)

# ---- 3. What an earlier release or another program left there ----
OLD_INDEX = '''# Naota Index (tầng vận hành)

> Tự sinh từ file - ĐỪNG sửa tay. Chỉ mục mọi năng lực của Naota trong brain này để bất kỳ AI/engine đọc 1 chỗ là hiểu Naota làm được gì. Song song `wiki/index.md` (tri thức).

**Tổng quan:** 1 agents · 0 skills · 0 workflows (0 bật) · 0 loops (0 bật) · 0 plugins (0 chạy)

## Agents
- **Hạ** (`ha`) - bán hoa · tags: Bán hàng

## Skills
_(chưa có)_

## Workflows
_(chưa có)_

## Loops
_(chưa có)_

## Cờ sức khoẻ
- Agent chưa workflow nào dùng: ha
'''
write(index_file, OLD_INDEX)
swept()
check('the index of 1.176.0 is replaced whole', index_file.read_text(encoding='utf-8') == fresh)
check('and then left alone', swept() == [])
check('no copy is made of a readable file', list(index_file.parent.glob('index.md.*')) == [])
typed = 'ghi chú của chủ: gọi cô Tư thứ Ba'.encode('utf-16')
index_file.write_bytes(typed)
settle()
check('an unreadable index is rebuilt', index_file.read_text(encoding='utf-8') == fresh)
spares = list(index_file.parent.glob('index.md.*.bak'))
check('its old bytes are kept next to it', [s.read_bytes() for s in spares] == [typed])
index_file.write_bytes(typed)
with mock.patch.object(main, '_atomic_write_text', side_effect=PermissionError('disk is read-only')):
    refused = [main.rebuild_naota_index(str(shop)).status for _ in range(3)]
check('a brain that cannot be written reports a failure, never an error', refused == ['failed'] * 3)
check('and does not pile up copies', len(list(index_file.parent.glob('index.md.*.bak'))) == 1)
settle()

# ---- 4. Plugins the machine blocks or that broke, parts that cannot be read ----
with mock.patch.dict(os.environ, {'NAOTA_ENABLE_USER_PLUGINS': 'false'}):
    main.rebuild_naota_index(str(shop))
    row = next(line for line in section('Plugins').splitlines() if '`tinh-tien`' in line)
    check('a plugin the machine blocks names the setting', 'NAOTA_ENABLE_USER_PLUGINS' in row, row)
    check('and is listed among what needs attention', 'tinh-tien' in section('Chỗ cần xem'))
add_plugin('hong', 'def register(ctx):\n    raise RuntimeError("missing key")\n')
plugins_host.invalidate()
main.rebuild_naota_index(str(shop))
row = next(line for line in section('Plugins').splitlines() if '`hong`' in line)
check('a plugin that failed to load is an error, not running', '[bị lỗi]' in row and 'missing key' in row, row)
check('and is listed among what needs attention', 'hong' in section('Chỗ cần xem'))
with mock.patch.object(main.loop_feature, 'list_loops', side_effect=OSError('drive is gone')):
    main.rebuild_naota_index(str(shop))
check('loops that cannot be read are not called none', 'Lần này không đọc được' in section('Loops') and '**Hạ**' in section('Agents'))
main.rebuild_naota_index(str(shop))
check('they are back once readable', '`canh-don`' in section('Loops'))

# ---- 5. One language for the file, whoever opens a page ----
write(shop / 'plugins' / 'tinh-tien' / 'plugin.yaml', 'name: Tính tiền\nname_en: Till\nslug: tinh-tien\nenabled: true\n'
      'description: Cộng đơn\ndescription_en: Adds up orders\n')
plugins_host.invalidate()
settle()
vietnamese = index_file.read_text(encoding='utf-8')
check('the file speaks the language of the machine', '**Tính tiền**' in vietnamese and '\n## Chỗ cần xem\n' in vietnamese)
visitor = TestClient(main.app, base_url='http://127.0.0.1:7777', client=('127.0.0.1', 50000), cookies={'naota_lang': 'en'})
stamp = index_file.stat().st_mtime_ns
answer = visitor.get('/naota/index', params={'brain': str(shop)}).json()
token = main.localefmt.dat_ngon_ngu_yeu_cau('en')
check('a rebuild asked for by an English page changes nothing', main.rebuild_naota_index(str(shop)).status == 'unchanged')
check('that page is still answered in English', main.localefmt.chu('vi', 'en') == 'en')
main.localefmt.bo_ngon_ngu_yeu_cau(token)
settle()
check('and the watch has nothing to put back', answer['content'] == vietnamese and index_file.stat().st_mtime_ns == stamp)
main.cfgmod.update_settings({'locale': {'ui_lang': 'en'}})
main.rebuild_naota_index(str(shop))
english = index_file.read_text(encoding='utf-8')
check('a machine set to English gets an English file', '**Till**' in english and '\n## Needs attention\n' in english)
check('and the owner\'s own words stay as typed', '**Hạ**' in english and 'soạn thư' in english)
main.cfgmod.update_settings({'locale': {'ui_lang': 'vi'}})
main.rebuild_naota_index(str(shop))
check('back to Vietnamese, the same file as before', index_file.read_text(encoding='utf-8') == vietnamese)

# ---- 6. The addresses ----
client = TestClient(main.app, base_url='http://127.0.0.1:7777', client=('127.0.0.1', 50000))
KINDS = {'agents', 'skills', 'workflows', 'loops', 'plugins'}
answer = client.get('/naota/index', params={'brain': str(shop)}).json()
check('GET /naota/index takes a folder path', answer['content'] == index_file.read_text(encoding='utf-8'))
check('it counts each kind', set(answer['counts']) == KINDS and answer['counts']['agents'] == before + 18, answer['counts'])
elsewhere = ROOM / 'Another drive' / 'Kho riêng'
main._ensure_brain_scaffold(elsewhere)
answer = client.get('/naota/index', params={'brain': str(elsewhere)}).json()
check('a brain kept outside the brains folder works', answer['ok'] and (elsewhere / 'Naota' / 'index.md').is_file())
answer = client.get('/naota/index').json()
check('no brain given means the default one', answer['ok'] and answer['content'] == (home / 'Naota' / 'index.md').read_text(encoding='utf-8'))
with mock.patch.object(main, '_gather_capabilities', side_effect=RuntimeError('broken')):
    answer = client.get('/naota/index', params={'brain': str(shop)}).json()
check('a failed rebuild returns the file as it stands', answer['ok'] and '**Hạ**' in answer['content'] and set(answer['counts']) == KINDS)
check('plugin_authoring reaches the rebuild through main', (index_file.unlink(), plugin_authoring.rebuild_index(str(shop)),
                                                          index_file.is_file())[2])


class FakeClaude:
    """Stands in for the Claude engine: records how it was opened and which loop ran it."""

    made: list = []
    events: list = []
    installed = True

    def __init__(self, **options):
        self.options, self.mcp_config, self.mcp_strict, self.disallowed_tools = options, None, False, []
        FakeClaude.made.append(self)

    def is_available(self):
        return FakeClaude.installed

    async def query(self, prompt):
        self.prompt, self.loop = prompt, asyncio.get_running_loop()
        for event in FakeClaude.events:
            yield event


with mock.patch.object(main, 'claude_engine', lambda **options: FakeClaude(**options)):
    FakeClaude.events = [{'type': 'text', 'content': 'x'}, {'type': 'final', 'content': 'Kho wiki ổn.'}]
    answer = client.get('/lint', params={'brain': str(shop)}).json()
    check('GET /lint returns the report', answer == {'ok': True, 'report': 'Kho wiki ổn.'}, answer)
    engine = FakeClaude.made[-1]
    check('it runs inside the brain', Path(engine.options['cwd']) == shop, engine.options['cwd'])
    check('with reading tools only', set(engine.options['allowed_tools']) == set(main.READONLY_TOOLS))
    check('no shell, web or sub-agent', {'Bash', 'WebFetch', 'WebSearch', 'Task'} <= set(engine.disallowed_tools))
    check('and no connected service', bool(engine.mcp_config) and engine.mcp_strict is True)
    FakeClaude.events = [{'type': 'error', 'content': 'hết lượt ' * 200}]
    answer = client.get('/lint', params={'brain': str(shop)}).json()
    check('an error on the way comes back short', not answer['ok'] and answer['error'].startswith('hết lượt') and len(answer['error']) <= 400)

    async def same_loop():
        import httpx

        FakeClaude.events = [{'type': 'final', 'content': 'ok'}]
        transport = httpx.ASGITransport(app=main.app, client=('127.0.0.1', 50000))
        async with httpx.AsyncClient(transport=transport, base_url='http://127.0.0.1:7777') as web:
            await web.get('/lint', params={'brain': str(shop)})
        return FakeClaude.made[-1].loop is asyncio.get_running_loop()

    check('the engine runs on the event loop of the server', asyncio.run(same_loop()))
    FakeClaude.installed = False
    answer = client.get('/lint').json()
    check('no Claude Code: the app says so and how to get it', answer == {'ok': False, 'error': claude_cli.cau_thieu_cli('claude', 'Claude')}, answer)

print(f'\nFAIL {len(failures)}: ' + ', '.join(failures) if failures else '\nOK - test_brain_index_wiring: all pass')
with contextlib.suppress(Exception):
    plugins_host.invalidate()
sys.exit(1 if failures else 0)
