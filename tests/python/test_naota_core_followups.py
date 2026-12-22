"""Four follow-up fixes around Naota Core, checked together.

    python tests/python/test_naota_core_followups.py

1. A chat belongs to one brain: a turn sent while another brain is picked still runs on the chat's
   brain, and the dashboard is told so it can switch.
2. Naota Core stays quiet: runs that went fine and colleagues' Telegram reports are not copied in.
3. With learning switched off, Claude Code turns get hard deny rules for the memory folder.
4. Every memory written during a turn gets a `source:` line if it had none.
"""

from _paths import ROOT, SERVER, main_family_source  # noqa: E402,F401
import json
import os
import tempfile
import time
from pathlib import Path

STATE_DIR = tempfile.mkdtemp(prefix='naota-core-fixes-')
os.environ['NAOTA_STATE_DIR'] = STATE_DIR

# Imported only after NAOTA_STATE_DIR points at the temp folder.
import claude_sdk_engine, inbox, main  # noqa: E401,E402
import memory_control as memctl  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

failed = []


def expect(label, ok, detail=''):
    tail = f'  [{str(detail)[:300]}]' if detail and not ok else ''
    print(('ok   ' if ok else 'FAIL ') + label + tail)
    if not ok:
        failed.append(label)


def dashboard_file(name):
    return (ROOT / 'dashboard' / name).read_text(encoding='utf-8')


main.cfgmod.gate_active = lambda: False
api = TestClient(main.app, base_url='http://127.0.0.1')
sessions = main.get_store()
SECOND = Path(tempfile.mkdtemp(prefix='naota-core-fixes-b-'))
SECOND_KEY = main._brain_key(str(SECOND))
SECOND_UI = f'path:{SECOND_KEY}'


def ws_turn(session_id, picked_brain, limit_s=20):
    """Send one chat turn over the real /ws socket; stop at the first decisive packet."""
    packets = []
    hdrs = {'host': '127.0.0.1:7777', 'origin': 'http://127.0.0.1:7777'}
    stop_on = {'brain_follow', 'response', 'turn_done', 'error'}
    with api.websocket_connect('/ws', headers=hdrs) as sock:
        sock.send_text(json.dumps({'message': 'chào', 'brain': picked_brain, 'session_id': session_id}))
        deadline = time.time() + limit_s
        while time.time() < deadline:
            pkt = json.loads(sock.receive_text())
            packets.append(pkt)
            if pkt.get('type') in stop_on:
                break
    return packets


def part_1_chat_brain_wins():
    expect(
        "the default brain shows up as 'brain' in the picker",
        main._brain_ui_value(main._brain_key('brain')) == 'brain',
    )
    expect(
        'any other brain shows up as path:<dir>',
        main._brain_ui_value(SECOND_KEY) == SECOND_UI,
    )

    sid = sessions.create_session(brain=SECOND_KEY, channel='web')
    info = api.get(f'/sessions/{sid}', params={'limit': 5}).json()
    expect(
        'GET /sessions/<id> names the brain (picker value plus folder name)',
        info.get('brain_ui') == SECOND_UI and info.get('brain_name') == SECOND.name,
        info,
    )

    inbox.add('Báo cáo tồn kho của brain thứ hai', kind='report', session_id=sid, brain=SECOND_KEY)
    bell = api.get('/inbox').json()['items'][0]
    expect('a bell item carries its brain as a picker value', bell.get('brain_ui') == SECOND_UI, bell)

    packets = ws_turn(sid, 'brain')
    follow = [p for p in packets if p.get('type') == 'brain_follow']
    moved = (
        bool(follow)
        and follow[0]['session_id'] == sid
        and follow[0]['brain_ui'] == SECOND_UI
        and sessions.get_session(sid)['brain'] == SECOND_KEY
    )
    expect(
        "a turn sent with the default brain picked runs in the chat's own brain and says so on /ws",
        moved,
        [p.get('type') for p in packets],
    )

    app_js = dashboard_file('app.js')
    expect(
        'the chat header names its brain and offers a switch',
        all(
            s in app_js
            for s in (
                'function drawBrainLabel(nameKey, uiValue)',
                "pkt.type === 'brain_follow'",
                'session.brain_ui !== graphSource.value',
            )
        ),
    )
    noti_js = dashboard_file('notifications.js')
    expect(
        "a click on another brain's bell item switches brain first, and only on that click",
        all(
            s in noti_js
            for s in (
                'afterBrainSwitch(item, () => openInboxChat(item));',
                'if (switchBrainFor(item)) setTimeout(fn, BRAIN_SWITCH_WAIT_MS);',
                'var BRAIN_SWITCH_WAIT_MS = 450;',
                "picker.dispatchEvent(new Event('change'))",
            )
        ),
    )


def part_2_quiet_core():
    settings = main.cfgmod.read_settings()
    tg = settings.setdefault('telegram', {})
    tg.update(enabled=True, token='1:a', chat_id='111,222', owner_chat_id='111')
    main.cfgmod.write_settings(settings)
    brain = str(SECOND)

    calm = main._report_route('', brain, 'report', quiet=True)
    expect('a quiet, successful run does not land in Naota Core', calm['chat'] == '' and not calm.get('routing'))
    loud = main._report_route('', brain, 'report', quiet=False)
    expect('a report that needs the owner does land there', loud['chat'] != '')
    expect(
        "a Telegram report from a colleague's id is not mirrored into Naota Core",
        main._report_route('222', brain, 'answer')['chat'] == '',
    )
    expect(
        "the owner's own Telegram id is mirrored",
        main._report_route('111', brain, 'answer')['chat'] != '',
    )
    console_js = dashboard_file('console.js')
    expect(
        'the owner Telegram id is picked from a select of allowed ids',
        any(
            s in console_js
            for s in (
                '<select class="nhap-o" id="${id("owner")}">',
                '<select class="nhap-o" id="${id(\'owner\')}">',
            )
        ),
    )


def part_3_memory_lock():
    vault = Path(tempfile.mkdtemp(prefix='naota-core-fixes-vault-'))
    (vault / 'memory').mkdir()
    folder_rules = {'Write(memory/**)', 'Edit(memory/**)', 'MultiEdit(memory/**)', 'NotebookEdit(memory/**)'}

    on = memctl.claude_deny_rules(str(vault))
    expect(
        'learning on: just the switch file and the forgotten list are locked',
        'Write(memory/learning.json)' in on
        and 'Edit(memory/forgotten.json)' in on
        and not any('memory/**' in rule for rule in on),
    )

    memctl.set_learning(vault / 'memory', False)
    off = memctl.claude_deny_rules(str(vault))
    absolute = f"Write(//{vault.as_posix().lstrip('/')}/memory/**)"
    expect(
        'learning off: every edit tool is denied under memory/, by relative and absolute path',
        folder_rules <= set(off) and absolute in off,
        off,
    )

    engine = claude_sdk_engine.ClaudeSDK(system_prompt='x', cwd=str(vault))
    engine.naota_vault = str(vault)

    def denied():
        return engine._options().disallowed_tools or []

    expect(
        'the Claude Code options for that brain carry the denials (bypassPermissions honours them)',
        'Write(memory/**)' in denied(),
        denied(),
    )
    memctl.set_learning(vault / 'memory', True)
    now = denied()
    expect(
        'learning back on: memory/ is writable again, the two control files stay locked',
        'Write(memory/**)' not in now and 'Write(memory/learning.json)' in now,
    )
    return vault


def part_4_source_stamp(vault):
    facts = vault / 'memory' / 'facts'
    facts.mkdir(exist_ok=True)

    def fact(name, head, body):
        p = facts / f'{name}.md'
        p.write_text(f'---\n{head}\n---\n{body}\n', encoding='utf-8')
        return p

    fresh = fact('sang-som', 'type: preference\ncreated: 2026-10-16', 'Muốn nhận báo cáo lúc 7 giờ sáng.')
    sourced = fact('da-co-nguon', 'type: user\nsource: chat 2026-10-01', 'Chủ tiệm tên Vương.')
    stale = fact('lau-roi', 'type: user', 'Ghi chú cũ.')
    two_hours_ago = time.time() - 7200
    os.utime(stale, (two_hours_ago, two_hours_ago))

    stamp = 'chat 2026-10-16 (abcd1234)'
    changed = memctl.stamp_new_facts(vault / 'memory', source=stamp, since=time.time() - 1800)
    expect(
        'a fact written this turn with no source is given one',
        changed == ['sang-som'] and f'source: {stamp}' in fresh.read_text(encoding='utf-8'),
        changed,
    )
    expect(
        'an existing source is kept, and an older file is left alone',
        'source: chat 2026-10-01' in sourced.read_text(encoding='utf-8')
        and 'source:' not in stale.read_text(encoding='utf-8'),
    )
    expect(
        'saving a chat turn calls the stamp',
        'memory_control.stamp_new_facts(_brain_memory_dir(brain)' in main_family_source(),
    )


part_1_chat_brain_wins()
part_2_quiet_core()
part_4_source_stamp(part_3_memory_lock())

print()
if failed:
    print(f'FAIL - {len(failed)} check(s)')
    raise SystemExit(1)
print('OK - test_naota_core_followups: all pass')
