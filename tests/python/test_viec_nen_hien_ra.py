"""Regression: background work has to SHOW, and an empty promise has to be corrected.

The real report, from the chat box: with super saving mode on, Naota often answered with a
promise and then never reported back. With an agent running in the background there was no way
to tell whether it was really running. Claude shows background work at the top of the
conversation; here nothing showed, and nothing ran either.

What Naota had said: "Em đang dò code để xem trong nhóm bot có lọc tin nhắn (theo mention,
reply, hay AI tự quyết định) trước khi trả lời hay không, có kết quả em báo ngay." Then silence.

Three root causes, all guarded here:

  1. **Nobody caught the empty promise.** The old rule banned one sample sentence ("em sẽ đợi
     các agent chạy xong rồi tổng hợp"), so "working on it, will report" slipped straight
     through. The server now spots promises, compares them with REAL background work, and when
     there is none it adds a correction right under the answer.

  2. **Nothing visible was running.** The chat box said not a word about background work. There
     is now a `/background` endpoint and a status strip in the chat box.

  3. **Nothing ran.** Kanban orchestration defaults to `off`, so work handed out from chat sat
     still forever. The `naota-task` plugin had a warning line for this, but its gate was wrong
     (`not view.get("orchestration")`, while the value is the string "off", always truthy), so
     it NEVER printed, and `op=add` even promised "Việc chạy nền. Kết quả tự về".

Run:
    python tests/python/test_viec_nen_hien_ra.py
"""

import json
import os
import re
import tempfile

from _paths import ROOT, DASHBOARD, SYSTEM, main_family_source  # noqa: E402,F401

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-bgstatus-test-'))

from _chat_frame import run_case  # noqa: E402
import channel_context  # noqa: E402

fails = []


def check(name: str, condition: bool) -> None:
    if condition:
        print('PASS: ' + name)
    else:
        print('FAIL: ' + name)
        fails.append(name)


def read(folder, *parts):
    return folder.joinpath(*parts).read_text(encoding='utf-8')


# Sections 1, 2 and 2b (recognising a promise, comparing it with real background work, the
# level of the strip) moved with the rules themselves: test_background_promise.py holds the
# rules, test_background_promise_wiring.py the sentences from real chats and the glue.


# --- 3. server: endpoint and hooks ---
MAIN = main_family_source()
check('main.py has the /background endpoint', '@app.get("/background")' in MAIN)
check(
    '/background takes chat_id to mark the work of the right chat box',
    re.search(r'def background_active\(.*?chat_id: str = Query', MAIN, re.S) is not None,
)
check(
    'dashboard: when a turn ends the promise is checked and the correction goes to the right session',
    '_canh_bao_hua_suong(' in MAIN and 'await push_to_chat(t.sid, warning)' in MAIN,
)
TELEGRAM_HOOK = (
    '_append_note(out, await _canh_bao_hua_suong(brain, str(chat_id or ""), '
    'out.get("text") or "", runtime_trace))'
)
check('telegram: the correction is appended to the message (not yet sent)', TELEGRAM_HOOK in MAIN)
check(
    'dedicated bots do NOT get the internal correction pasted on',
    'if not bot:\n        await _owner_turn_notes(out, brain, chat_id, channel, runtime_trace)' in MAIN,
)
check(
    'if the task store cannot be read it stays quiet instead of warning at random',
    re.search(r'except Exception:\s*\n\s*return \"\"\s*# không đọc được kho việc', MAIN),
)


# --- 4. prompt: empty promises are banned on EVERY channel ---
blocks = {
    'web': channel_context.build_channel_block('dashboard', {'session_id': 's1'}),
    'telegram': channel_context.build_channel_block('telegram', {'chat_id': '42'}),
    'cli': channel_context.build_channel_block('cli', {}),
}
for channel, text in blocks.items():
    # The prompt has been English since 2026-11-15 with English sample promises; the rule says it
    # covers every language and form of address, and section 1's detector still catches em/anh/chị/tôi.
    check(
        f"{channel}: prompt bans 'I'll report as soon as I have the result'",
        "I'll report as soon as I have the result" in text
        and 'DO NOT PROMISE WHAT YOU CANNOT DO' in text,
    )
    check(
        f'{channel}: prompt says the rule covers EVERY form of address',
        'in any language and any form of address' in text,
    )
    check(
        f'{channel}: prompt requires relaying the tool result when orchestration is off',
        'says orchestration is OFF' in text,
    )
check(
    'web: prompt says the server checks promises itself',
    'the server paste a correction line' in blocks['web'],
)


# --- 5. naota-task plugin: the orchestration gate must be RIGHT ---
PLUGIN = read(SYSTEM, 'plugins', 'naota-task', 'plugin.py')
check(
    'the wrong gate `not view.get("orchestration")` is gone (the string \'off\' is always truthy)',
    'not view.get("orchestration")' not in PLUGIN,
)
check("the new gate compares with 'auto'", '== "auto"' in PLUGIN)
check(
    "op=add only promises 'kết quả tự về' when orchestration REALLY runs",
    re.search(r'if _dieu_phoi_chay\(muc\):\s*\n\s*ra\.append\(\"Việc chạy nền', PLUGIN) is not None,
)
check('op=add warns when orchestration is off', '_CANH_BAO_DIEU_PHOI.format(muc=muc)' in PLUGIN)
check(
    'the warning tells the model not to promise the work is running',
    'đừng hứa là việc đang chạy' in PLUGIN,
)


# --- 6. dashboard: the status strip ---
HTML = read(DASHBOARD, 'index.html')
STRIP = read(DASHBOARD, 'background-strip.js')
CONSOLE = read(DASHBOARD, 'console.js')
CSS = read(DASHBOARD, 'style.css')
# The strip's Vietnamese sentences moved into the i18n dictionary and the .js only calls keys,
# so both halves are checked: the strip calls the right key, and that key in vi.json says it.
VI = json.loads(read(DASHBOARD, 'i18n', 'vi.json'))

check(
    'index.html has the background strip slot, hidden by default',
    'id="nenStrip"' in HTML and re.search(r'id="nenStrip"[^>]*hidden', HTML) is not None,
)
check(
    'index.html loads background-strip.js AFTER app.js',
    HTML.index('background-strip.js') > HTML.index('app.js?v='),
)
# The strip sits in the header status line on every page, so the chat page no longer borrows it.
check(
    'the strip sits in the top status line, visible on every page',
    re.search(r'id="statusLine"[\s\S]{0,300}id="nenStrip"', HTML) is not None
    and '"nenStrip"' not in CONSOLE,
)
strip_pins = [
    ('the strip asks /background with brain + chat_id', ["'/background?brain='", 'chat_id=']),
    ('the strip uses the web: prefix just as _notify_owner expects', ["'web:' + session"]),
    ('the strip hides fully when there is no work', ['return clearStrip();', 'box.hidden = true']),
    (
        'the strip also hides when only work waiting for its time is left (level idle)',
        [
            "const visibleLevel = level === 'run' || level === 'stall';",
            '!items.length || !visibleLevel',
        ],
    ),
    (
        'the strip draws only the work behind that level, not the whole queue',
        ["isRun ? item.status === 'running' : !!item.stalled"],
    ),
    ('the strip has a chip ceiling', ['MAX_CHIP']),
    (
        'the deciding part is a pure function, testable in node (tests/js/test_dai_viec_nen.js)',
        ['module.exports = { quyetDinh: quyetDinh'],
    ),
]
for label, needles in strip_pins:
    check(label, all(n in STRIP for n in needles))
check(
    'the strip says plainly when work will NOT run by itself',
    'bgs.dau_stall' in STRIP
    and 'KHÔNG tự chạy' in VI.get('bgs.dau_stall', '')
    and 'bgs.warn_xep_hang' in STRIP
    and 'AI tự vận hành' in VI.get('bgs.warn_xep_hang', ''),
)
check(
    'the strip does not redraw the DOM when nothing changed (less flicker)',
    'lastKey' in STRIP and 'if (stateKey === lastKey) return refreshAges();' in STRIP,
)
STRIP_KIT = """
const told = [];
const tab = await wiredTab({ use: ['misc'], parts: { NaotaBackground: { refresh: () => told.push('refresh'), reset: () => told.push('reset') } } });
tab.server.seed('a', 2);
tab.server.seed('b', 2);
await tab.win.NaotaSessions.open('a');
told.length = 0;
"""
for label, steps in (
    (
        'the strip is asked again when a turn ends',
        """
tab.server.start('a');
eq(told, []);
tab.server.answer('a', 'em đã giao 3 việc');
eq(told, ['refresh']);
""",
    ),
    (
        'the strip is asked again when background work reports',
        """
tab.server.all({ type: 'push', session_id: 'a', content: 'việc xong', message_id: 77 });
eq(told, ['refresh']);
""",
    ),
    (
        'the strip is cleared when switching or opening another conversation',
        """
await tab.win.NaotaSessions.open('b');
eq(told[0], 'reset');
told.length = 0;
tab.win.NaotaSessions.new();
eq(told[0], 'reset');
""",
    ),
):
    wrong = run_case(STRIP_KIT + steps)
    check(label + wrong, not wrong)
check('CSS has the two tones run/stall', '.bg-run' in CSS and '.bg-stall' in CSS)


if fails:
    raise SystemExit(f'\nFAIL - test_viec_nen_hien_ra: {len(fails)} lỗi')
print('\nOK - test_viec_nen_hien_ra: tất cả pass')
