"""A long report on Zalo says it was cut, and the notes around a report follow the owner's language.

Run:
    python tests/python/test_report_cut_and_language.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, os, tempfile
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-report-cut-state-')

import improvement_loops as reports, localefmt  # noqa: E402,E401

failures = []
sent = []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


async def record_post(_url, body, **_kw):
    sent.append(body['text'])
    return True, ''


async def push(_sid, text):
    sent.append(text)
    return True


reports._post_to_bot = record_post
reports.cfgmod.read_settings = lambda: {'zalo_bot': {'enabled': True, 'token': 't', 'chat_id': '7'}}
reports._deps = SimpleNamespace(
    push_to_chat=push, agents_index=lambda *_a, **_k: [{'slug': 'lan', 'name': 'Lan'}]
)
tongue = {'now': 'vi'}
localefmt.ngon_ngu_giao_dien = lambda: tongue['now']


def zalo(text):
    asyncio.run(reports.zalo_send_to('7', text))
    return sent[-1]


long_report = 'báo cáo ' * 600
got = zalo(long_report)
expect('a long report says there is more and where', 'còn nữa' in got and 'hòm thư' in got, got[-60:])
expect('and still fits one Zalo message', len(got) <= 2000, len(got))
expect('a short one is sent as it is', zalo('xong') == 'xong')

tongue['now'] = 'en'
expect('the note is in English on an English machine', 'còn nữa' not in zalo(long_report) and 'more' in sent[-1])
expect('Telegram too', 'còn nữa' not in reports.fit_telegram(long_report) and len(reports.fit_telegram(long_report)) <= 4096)
asyncio.run(reports.report_back_to_origin('s1', 'b', 'agent', 'lan', 's2', 'done ' * 600))
expect('and so is the note in the chat that sent the work', 'vừa chạy xong' not in sent[-1] and '**Assistant Lan**' in sent[-1] and '(#cs=agent:lan:s2)' in sent[-1], sent[-1][:120])

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
