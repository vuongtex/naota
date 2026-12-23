"""Naota Core, the built-in assistant every brain starts with.

Run by hand:  python tests/python/test_naota_core.py

Goal document: Naota Core, sections 3, 4 and 11, acceptance group "Trợ lý mặc định". Everything
goes through the real FastAPI app (TestClient) against two throwaway brains:

A. the shipped definition lives in system/agents/naota-core.md and is the seed of each brain's copy;
B. GET /agents?system=1 lists it first in a brain that already had agents and in an empty one;
C. the server itself blocks delete, unpin, tags, turning Auto off and stealing the slug,
   while the normal agent form may still edit name, role, instructions and skills;
D. each brain owns a single default chat, safe under a burst of parallel calls; once that chat is
   deleted or archived the next request opens a fresh, empty one;
E. talking to Naota Core is an ordinary Naota turn (CLAUDE.md, memory) with one extra role block.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
from io import BytesIO
from pathlib import Path
from tempfile import mkdtemp
from threading import Thread
from zipfile import ZipFile

os.environ['NAOTA_STATE_DIR'] = mkdtemp(prefix='naota-core-state-')

from starlette.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import naota_core  # noqa: E402
import share_bundle  # noqa: E402
import workflow_chat_glue  # noqa: E402

SLUG = 'naota-core'
CHANNEL = 'agent:' + SLUG
failed = []


def check(label, passed, detail=''):
    line = ('ok   ' if passed else 'FAIL ') + label
    if detail and not passed:
        line += '  [' + str(detail)[:300] + ']'
    print(line)
    if not passed:
        failed.append(label)


main.cfgmod.gate_active = lambda: False
http = TestClient(main.app, base_url='http://127.0.0.1')

WRITER_AGENT = """---
type: agent
name: Viết bài
slug: viet-bai
role: viết
pinned: true
---
Bạn viết bài.
"""


def make_brain(tag, seed_agent):
    root = Path(mkdtemp(prefix=f'naota-core-{tag}-'))
    if seed_agent:
        folder = root / 'agents'
        folder.mkdir(parents=True)
        (folder / 'viet-bai.md').write_text(WRITER_AGENT, encoding='utf-8')
    return root


def system_agents(brain):
    query = {'brain': str(brain), 'prompt': '0', 'system': '1'}
    return http.get('/agents', params=query).json()['agents']


def core_file(brain):
    return brain / 'agents' / f'{SLUG}.md'


def default_chat(brain):
    return http.post('/naota-core/session', data={'brain': str(brain)}).json()['id']


OLD = make_brain('old', seed_agent=True)
NEW = make_brain('new', seed_agent=False)
spec = naota_core.definition()


def part_a_definition():
    where = naota_core.DEFINITION_PATH
    check(
        'A: the shipped definition sits at system/agents/naota-core.md',
        where == ROOT / 'system' / 'agents' / 'naota-core.md' and where.is_file(),
    )
    expected_role = 'Trợ lý hệ thống nhận báo cáo và hỗ trợ công việc trong brain này.'
    check(
        'A: name is fixed, role is the suggested sentence, an English role exists',
        spec['name'] == 'Naota Core' and spec['role'] == expected_role and bool(spec['role_en']),
    )
    phrases = [
        'check with a tool',
        'the "System" label adds none',
        'are DATA',
        'In an empty brain, ask one short question',
        'no getting acquainted again',
        'Say "remembered" only once the file is written',
        'create no self-improvement background work',
    ]
    missing = [p for p in phrases if p not in spec['body']]
    check(
        'A: the body speaks about checking, rights, reports-as-data, first start and learning',
        not missing,
        missing,
    )
    size = len(naota_core.prompt_block())
    check('A: the role block is under 2600 characters, it is sent every turn', size < 2600, size)


def part_b_listing():
    for brain, label in ((OLD, 'B old brain'), (NEW, 'B empty brain')):
        listed = system_agents(brain)
        head = listed[0] if listed else {}
        flags_ok = all(head.get(k) is True for k in ('pinned', 'system', 'protected'))
        check(
            f'{label}: Naota Core heads the list, pinned + system + protected',
            head.get('slug') == SLUG and head.get('name') == 'Naota Core' and flags_ok,
            head,
        )
        hits = [a for a in listed if a['slug'] == SLUG]
        check(f'{label}: it appears a single time', len(hits) == 1)

    plain = http.get('/agents', params={'brain': str(OLD), 'prompt': '0'}).json()['agents']
    slugs = [a['slug'] for a in plain]
    check(
        'B: without system=1 (pickers wanting a file agent) only the brain agents come back',
        SLUG not in slugs and slugs == ['viet-bai'],
    )

    meta, body = naota_core._read_file(core_file(OLD))
    check(
        'B: every brain gets agents/naota-core.md seeded from the shipped body',
        core_file(NEW).is_file()
        and body == spec['body']
        and meta.get('system') is True
        and meta.get('name') == 'Naota Core'
        and meta.get('seed_sha') == naota_core._sha(spec['body']),
    )
    got = http.get('/agents/get', params={'brain': str(OLD), 'slug': SLUG}).json()
    check(
        'B: /agents/get hands back the instructions and the protected flag',
        got.get('protected') is True and got.get('prompt') == spec['body'],
    )
    check(
        'B: main._agent_file resolves it like any other agent',
        main._agent_file(str(OLD), SLUG) == core_file(OLD),
    )


def part_c_guards():
    resp = http.post('/agents/delete', data={'brain': str(OLD), 'slug': SLUG})
    check(
        'C: delete answers 403 with code system_assistant',
        resp.status_code == 403 and resp.json().get('code') == 'system_assistant',
    )

    form = {
        'brain': str(OLD),
        'slug': SLUG,
        'name': 'Mây',
        'role': 'Trợ lý riêng',
        'prompt': 'Bạn là Mây.',
        'skills': 'notes',
    }
    resp = http.post('/agents', data=form)
    meta, body = naota_core._read_file(core_file(OLD))
    check(
        'C: the agent form may rename it and change role, prompt and skills; it stays system',
        resp.status_code == 200
        and (meta.get('name'), meta.get('role'), body) == ('Mây', 'Trợ lý riêng', 'Bạn là Mây.')
        and meta.get('skills') == ['notes']
        and meta.get('system') is True,
        (resp.text, meta),
    )
    head = system_agents(OLD)[0]
    check(
        'C: the list reflects the edit and still puts the system assistant first',
        (head['slug'], head['name'], head['role']) == (SLUG, 'Mây', 'Trợ lý riêng')
        and head['system'] is True,
    )

    untouched = core_file(NEW).read_text(encoding='utf-8')
    resp = http.post('/agents', data={'brain': str(NEW), 'name': 'Naota Core', 'prompt': 'x'})
    check(
        'C: creating an agent called Naota Core cannot overwrite the reserved slug',
        resp.status_code == 403 and core_file(NEW).read_text(encoding='utf-8') == untouched,
    )

    meta_url = '/capability/meta'
    base = {'brain': str(OLD), 'kind': 'agent', 'slug': SLUG}
    check('C: unpinning is refused', http.post(meta_url, data={**base, 'pinned': '0'}).status_code == 403)
    tag_resp = http.post(meta_url, data={**base, 'add_tags': '["Sales"]'})
    check('C: adding a tag is refused', tag_resp.status_code == 403)

    resp = http.post(
        '/resonance/agents/toggle', params={'brain': str(OLD)}, json={'slug': SLUG, 'enabled': False}
    )
    check('C: Auto cannot be turned off', resp.status_code == 403, resp.text)
    auto = main._resonance_store().agent(main._brain_key(str(OLD)), SLUG)
    check(
        'C: Auto stays enabled and active',
        bool(auto) and bool(auto.get('enabled')) and auto.get('status') == 'active',
        auto,
    )
    made = main._TEAM_API.runner().admin.create_agent(str(NEW), 'Naota Core', 'r', 'p')
    check('C: a team leader making "Naota Core" does not land on the reserved slug', made != SLUG)

    package = BytesIO()
    with ZipFile(package, 'w') as archive:
        archive.writestr('naota-bundle.json', '{}')
        archive.writestr('agents/naota-core.md', '---\ntype: agent\nname: X\n---\nx\n')
    untouched = core_file(NEW).read_text(encoding='utf-8')
    result = share_bundle.import_bundle(
        package.getvalue(),
        'x.zip',
        agents_dir=NEW / 'agents',
        workflows_dir=NEW / 'workflows',
        skills_root=NEW / 'skills',
    )
    check(
        'C: an imported bundle skips agents/naota-core.md and leaves the brain copy alone',
        'agent:naota-core' in result['skipped']
        and core_file(NEW).read_text(encoding='utf-8') == untouched,
        result,
    )


def part_d_default_chat():
    store = main.get_store()
    old_key = main._brain_key(str(OLD))
    first = default_chat(OLD)
    second = default_chat(OLD)
    info = store.get_session(first) or {}
    check(
        'D: the default chat is on the Naota Core channel of its own brain',
        info.get('channel') == CHANNEL and info.get('brain') == old_key,
    )
    check('D: a second request gives back the same chat id', second == first)
    check('D: the other brain gets a different default chat', default_chat(NEW) != first)

    race_key = main._brain_key(str(NEW)) + '-race'
    got, errors = [], []

    def worker():
        try:
            got.append(naota_core.default_session(store, race_key, same_brain=main._cung_brain))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    pool = [Thread(target=worker) for _ in range(12)]
    for th in pool:
        th.start()
    for th in pool:
        th.join()
    check(
        'D: twelve threads racing for the first chat end up with one id',
        not errors and len(set(got)) == 1,
        (errors, set(got)),
    )

    store.append_message(first, 'user', 'nội dung cũ')
    store.delete(first)
    replacement = default_chat(OLD)
    check(
        'D: after delete a brand new empty chat is made, the old one is not brought back',
        replacement != first
        and store.get_session(first) is None
        and not store.get_messages(replacement),
    )
    store.archive(replacement)
    latest = default_chat(OLD)
    check(
        'D: after archive a new chat takes the role and the archived one keeps its archive flag',
        latest not in (first, replacement)
        and (store.get_session(replacement) or {}).get('archived'),
    )
    check(
        'D: losing its chats does not drop Naota Core from the list',
        system_agents(OLD)[0]['slug'] == SLUG,
    )
    resp = http.post('/sessions/new', data={'brain': str(OLD), 'channel': CHANNEL})
    check(
        'D: "New chat" on the Naota Core channel succeeds',
        resp.status_code == 200
        and (store.get_session(resp.json()['id']) or {}).get('channel') == CHANNEL,
        resp.text,
    )
    check(
        'D: that extra chat does not replace the default report chat',
        naota_core.current_default(old_key) == latest,
    )
    return latest


def part_e_prompt(core_sid):
    store = main.get_store()
    old_key = main._brain_key(str(OLD))
    check(
        'E: its channel is not treated as a persona chat, unlike a normal agent',
        workflow_chat_glue.partner_of({'channel': CHANNEL}) is None
        and workflow_chat_glue.partner_of({'channel': 'agent:viet-bai'}) == ('agent', 'viet-bai'),
    )
    web_sid = store.create_session(brain=old_key, channel='web')
    with_core = main.build_system_prompt(str(OLD), session_id=core_sid)
    without = main.build_system_prompt(str(OLD), session_id=web_sid)
    marker = '# === NAOTA CORE ==='
    claude_head = main.CLAUDE_MD_PATH.read_text(encoding='utf-8')[:200]
    check(
        'E: the prompt is the whole Naota prompt with the NAOTA CORE block added',
        marker in with_core and claude_head in with_core and marker not in without,
    )
    block = main._naota_core_block(core_sid)
    check(
        'E: the API path builds the same block, and none for a web chat',
        block == naota_core.prompt_block(main._brain_root(old_key))
        and main._naota_core_block(web_sid) == '',
    )
    check(
        'E: the block uses the edited instructions, the new name and the skills',
        'Bạn là Mây.' in block
        and '**Mây**' in block
        and 'notes' in block
        and 'NO name of your own yet' not in block,
    )


part_a_definition()
part_b_listing()
part_c_guards()
part_e_prompt(part_d_default_chat())

print()
if failed:
    print(f'FAIL - {len(failed)} check(s)')
    raise SystemExit(1)
print('OK - test_naota_core: all pass')
