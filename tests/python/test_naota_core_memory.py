"""The owner decides what Naota keeps in memory.

Run by hand:  python tests/python/test_naota_core_memory.py

Goal document: Naota Core, sections 10, 12, 13, 14, acceptance groups "Cá nhân hoá" and "Tự học".
What this file pins down, step by step on a throwaway brain:

1. /memory/items shows each memory with its title, type, origin, source and dates;
2. /memory/edit rewrites one memory and stamps it as the owner's; bad slugs are refused;
3. /memory/forget deletes the file and its index line, keeps only a fingerprint, and the learning
   loop will not write the same memory again, whether under the old slug or a new one;
4. the per-brain learning switch: when off, nothing new reaches memory/ (learning queue, agent
   NAOTA_LESSON lines, the model's own file tool), the prompt says so, old memories still load,
   and the model can never flip the switch file itself;
5. a lesson revoked by the owner cannot be re-added by the agent, only by the owner;
6. the personal profile is global, comes before the brain memory, and survives lean prompts.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
from pathlib import Path
from tempfile import mkdtemp

STATE = mkdtemp(prefix='naota-core-mem-')
os.environ['NAOTA_STATE_DIR'] = STATE

from starlette.testclient import TestClient  # noqa: E402

import agent_lessons  # noqa: E402
import main  # noqa: E402
import mcp_hub  # noqa: E402
import memory_control  # noqa: E402
import resonance_store  # noqa: E402

failed = []
LOOP = asyncio.new_event_loop()


def check(label, passed, detail=''):
    line = ('ok   ' if passed else 'FAIL ') + label
    if detail and not passed:
        line += '  [' + str(detail)[:300] + ']'
    print(line)
    if not passed:
        failed.append(label)


def await_(coro):
    return LOOP.run_until_complete(coro)


def fact_file(slug, meta, text):
    head = '\n'.join(f'{k}: {v}' for k, v in meta.items())
    (FACTS / f'{slug}.md').write_text(f'---\n{head}\n---\n{text}\n', encoding='utf-8')


def fact_names():
    return sorted(p.name for p in FACTS.glob('*.md'))


main.cfgmod.gate_active = lambda: False
http = TestClient(main.app, base_url='http://127.0.0.1')

BRAIN = Path(mkdtemp(prefix='naota-mem-b-'))
OTHER = Path(mkdtemp(prefix='naota-mem-b2-'))
MEM = main._brain_memory_dir(str(BRAIN))
FACTS = MEM / 'facts'
FACTS.mkdir(parents=True, exist_ok=True)

SELLS = 'Bán nước mắm qua Facebook và Zalo.'
fact_file(
    'xung-ho',
    {
        'type': 'preference',
        'created': '2026-10-01',
        'updated': '2026-10-02',
        'source': 'chat 2026-10-02',
        'status': 'confirmed',
    },
    'Người dùng muốn được gọi là anh, trả lời ngắn.',
)
fact_file(
    'kenh-ban',
    {
        'type': 'business',
        'origin': 'naota-learned',
        'provenance': 'user',
        'created': '2026-10-03',
        'updated': '2026-10-03',
    },
    SELLS,
)
(MEM / 'MEMORY.md').write_text(
    '# Bộ nhớ\n'
    '- [Xưng hô](facts/xung-ho.md) - gọi anh\n'
    '- [Kênh bán](facts/kenh-ban.md) - FB, Zalo\n',
    encoding='utf-8',
)
brain_q = {'brain': str(BRAIN)}

# 1. what is remembered ---------------------------------------------------------------------
listing = http.get('/memory/items', params=brain_q).json()
items = {row['slug']: row for row in listing['items']}
pref = items.get('xung-ho', {})
check(
    '1 items: both memories, with title, type, source and origin',
    set(items) == {'xung-ho', 'kenh-ban'}
    and (pref.get('title'), pref.get('type'), pref.get('source'))
    == ('Xưng hô', 'preference', 'chat 2026-10-02')
    and items['kenh-ban'].get('origin') == 'naota-learned',
    listing,
)
check('1 items: a new brain learns unless told not to', listing['learning'] is True)

# 2. editing ---------------------------------------------------------------------------------
edited = http.post(
    '/memory/edit',
    json={**brain_q, 'slug': 'xung-ho', 'body': 'Gọi là anh Vương. Trả lời ngắn, có gạch đầu dòng.'},
)
on_disk = (FACTS / 'xung-ho.md').read_text(encoding='utf-8')
wanted = ('anh Vương', 'origin: owner-edited', 'status: confirmed', 'source: chat 2026-10-02')
check(
    '2 edit: new text saved, marked owner-edited and confirmed, source kept',
    edited.json()['ok'] and all(w in on_disk for w in wanted),
    on_disk,
)
missing = http.post('/memory/edit', json={**brain_q, 'slug': 'x', 'body': 'y'})
check('2 edit: a slug that does not exist gives 404', missing.status_code == 404)
escape = http.post('/memory/forget', json={**brain_q, 'slug': '../x'})
check('2 forget: a slug with ../ gives 400', escape.status_code == 400)

# 3. forgetting ------------------------------------------------------------------------------
store = main.get_store()
origin_chat = store.create_session(brain=main._brain_key(str(BRAIN)), channel='web')
said = 'Mình bán nước mắm qua Facebook và Zalo nhé'
store.append_message(origin_chat, 'user', said)

gone = http.post('/memory/forget', json={**brain_q, 'slug': 'kenh-ban'}).json()
index_text = (MEM / 'MEMORY.md').read_text(encoding='utf-8')
check(
    '3 forget: file deleted, its index line gone, the other line kept',
    gone['ok']
    and not (FACTS / 'kenh-ban.md').exists()
    and 'kenh-ban' not in index_text
    and 'xung-ho' in index_text,
)
tomb = json.loads((MEM / 'forgotten.json').read_text(encoding='utf-8'))['items']
check(
    '3 forget: forgotten.json holds slug and fingerprint but none of the words',
    bool(tomb)
    and tomb[0]['slug'] == 'kenh-ban'
    and bool(tomb[0]['fp'])
    and 'nước mắm' not in json.dumps(tomb, ensure_ascii=False),
    tomb,
)

learner = main.learn_feature
candidates = [
    ('kenh-ban', 'Kênh bán', 'Bán hàng qua Facebook.'),
    ('kenh-ban-2', 'Kênh bán', SELLS),
    ('gio-mo-cua', 'Giờ mở cửa', 'Cửa hàng mở 8h-21h.'),
]
manifest = {
    'facts': [{'slug': s, 'title': t, 'body': b, 'confidence': 3} for s, t, b in candidates]
}
report = learner._promote_sync(str(BRAIN), manifest, learner.read_config(), {'memory': True}, True)
refusals = [line for line in report['blocked'] if 'đã yêu cầu quên' in line]
check(
    '3 relearn: old slug and the same text under a new slug are both blocked, a fresh fact lands',
    not (FACTS / 'kenh-ban.md').exists()
    and not (FACTS / 'kenh-ban-2.md').exists()
    and (FACTS / 'gio-mo-cua.md').exists()
    and len(refusals) == 2,
    report,
)
check(
    '3 forget: the chat the memory came from is left as it was',
    [m['content'] for m in store.get_messages(origin_chat)] == [said],
)

# 4. the learning switch ---------------------------------------------------------------------
OFF_HEADER = 'GHI NHỚ MỚI ĐANG TẮT'
check(
    '4 switch on: no off-note in the prompt',
    memory_control.LEARNING_OFF_NOTE.strip() not in main.build_system_prompt(str(BRAIN)),
)
http.post('/memory/learning', json={**brain_q, 'enabled': False})
prompt_off = main.build_system_prompt(str(BRAIN))
check(
    '4 switch off: prompt warns the model and still carries the saved memories',
    OFF_HEADER in prompt_off and 'Xưng hô' in prompt_off,
)
check(
    '4 switch off: /memory/items reports learning false',
    http.get('/memory/items', params=brain_q).json()['learning'] is False,
)
check('4 switch off: only this brain', OFF_HEADER not in main.build_system_prompt(str(OTHER)))

snapshot = fact_names()
await_(learner.enqueue(str(BRAIN), 's1', 'nhớ giúp tôi giờ đóng cửa là 22h', 'Đã nhớ'))
queued = getattr(learner, '_queue', []) or []
check(
    '4 switch off: the turn never enters the learning queue and no fact appears',
    not any(str(BRAIN) in str(job) for job in queued) and fact_names() == snapshot,
)

recorded = []
real_record = agent_lessons.record_self_lessons
main.agent_lessons.record_self_lessons = lambda *a, **kw: recorded.append(kw)
try:
    answer = main._ket_luot_agent(
        str(BRAIN), 'viet-bai', 'viết lại', 'Bài đây.\nNAOTA_LESSON: Chủ thích câu ngắn.'
    )
finally:
    main.agent_lessons.record_self_lessons = real_record
check(
    '4 switch off: NAOTA_LESSON is cut from the reply and nothing is recorded',
    recorded == [] and 'NAOTA_LESSON' not in answer,
    (recorded, answer),
)

_tools, routes = mcp_hub._builtin_tools('full', str(BRAIN))
write_file = routes['naota_write_file']['call']
into_memory = await_(write_file({'path': 'memory/facts/moi.md', 'content': 'x'}))
check(
    '4 switch off: naota_write_file into memory/ returns ERROR and writes nothing',
    into_memory.startswith('ERROR') and not (FACTS / 'moi.md').exists(),
    into_memory,
)
into_notes = await_(write_file({'path': 'notes/ok.md', 'content': 'y'}))
check(
    '4 switch off: naota_write_file outside memory/ still works',
    not into_notes.startswith('ERROR') and (BRAIN / 'notes' / 'ok.md').exists(),
    into_notes,
)
flip = await_(write_file({'path': 'memory/learning.json', 'content': '{"enabled": true}'}))
check(
    '4 the model cannot rewrite memory/learning.json to turn learning back on',
    flip.startswith('ERROR') and memory_control.learning_enabled(MEM) is False,
    flip,
)
http.post('/memory/learning', json={**brain_q, 'enabled': True})
check('4 switch: turning it back on works', memory_control.learning_enabled(MEM) is True)

# 5. revoked lessons -------------------------------------------------------------------------
goals = resonance_store.GoalStore(Path(STATE) / 'resonance-test.sqlite3')
LESSON = 'Luôn gửi báo cáo lúc 7h.'


def teach(source):
    return agent_lessons.add(
        goals, agent_key='ag1', scope='dm:ag1', kind='method', text=LESSON, source=source
    )


first_id = teach('self')
agent_lessons.revoke(goals, first_id, by='owner')
retry_id = teach('self')
in_prompt = agent_lessons.for_prompt(goals, 'ag1', agent_lessons.scopes_for('dm:ag1', 'ag1'))
check(
    '5 lessons: the agent re-adding a revoked lesson gets the same revoked row, out of the prompt',
    retry_id == first_id
    and agent_lessons.get(goals, first_id)['status'] == 'revoked'
    and not [row for row in in_prompt if '7h' in row['text']],
)
owner_id = teach('owner')
check(
    '5 lessons: the owner adding it on purpose makes a new active lesson',
    owner_id != first_id and agent_lessons.get(goals, owner_id)['status'] == 'active',
)

# 6. the personal profile --------------------------------------------------------------------
PROFILE_HEAD = 'HỒ SƠ NGƯỜI DÙNG'
MEMORY_HEAD = 'BỘ NHỚ DÀI HẠN'
CALL_ME = 'Gọi tôi là anh'
http.post('/profile', json={'text': 'Gọi tôi là anh. Trả lời tiếng Việt, ngắn.'})
full = main.build_system_prompt(str(BRAIN))
check(
    '6 profile: present in this brain and in the other brain',
    CALL_ME in full and CALL_ME in main.build_system_prompt(str(OTHER)),
)
check(
    '6 profile: placed ahead of the brain memory, so the brain memory has the last word',
    full.index(PROFILE_HEAD) < full.index(MEMORY_HEAD),
)
check('6 profile: GET /profile reads it back', http.get('/profile').json()['text'].startswith(CALL_ME))

# Issue #1349: the token-saving prompt levels drop the memory index but must keep the profile.
no_index = main.build_system_prompt(str(BRAIN), include_memory=False)
check(
    '6 #1349: without the memory index the profile is still there',
    CALL_ME in no_index and MEMORY_HEAD not in no_index,
)
tiny = main.build_adaptive_source_prompt(str(BRAIN), include_memory=False, include_skills=False)
check('6 #1349: the small adaptive prompt has the profile', CALL_ME in tiny and PROFILE_HEAD in tiny)
tiny_mem = main.build_adaptive_source_prompt(str(BRAIN), include_memory=True, include_skills=False)
fallback = '# Memory fallback'
check(
    '6 #1349: on the small prompt the profile is before any memory fallback',
    CALL_ME in tiny_mem
    and (fallback not in tiny_mem or tiny_mem.index(PROFILE_HEAD) < tiny_mem.index(fallback)),
)
check(
    '6 #1349: the profile header shows up exactly once',
    no_index.count(PROFILE_HEAD) == 1 and tiny.count(PROFILE_HEAD) == 1,
)

http.post('/profile', json={'text': ''})
check('6 profile: blank profile, no header in the prompt', PROFILE_HEAD not in main.build_system_prompt(str(BRAIN)))
lean_prompts = (
    main.build_system_prompt(str(BRAIN), include_memory=False),
    main.build_adaptive_source_prompt(str(BRAIN), include_memory=False, include_skills=False),
)
check(
    '6 #1349: blank profile, no header in the lean prompts either',
    all(PROFILE_HEAD not in text for text in lean_prompts),
)
check(
    '6 profile: stored as user_profile.md in the state folder, so a model switch keeps it',
    Path(STATE, 'user_profile.md').exists(),
)

LOOP.close()
print()
if failed:
    print(f'FAIL - {len(failed)} check(s)')
    raise SystemExit(1)
print('OK - test_naota_core_memory: all pass')
