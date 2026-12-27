"""The usage group is really connected to the app: addresses, budget brake, marks and background checks.

    python tests/run.py usage_glue     (no network, no model)
"""

from _paths import ROOT, main_family_source, moi_duong_dan  # noqa: E402,F401
import asyncio
import json
import os
import tempfile
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-usage-glue-')

import config  # noqa: E402
import main  # noqa: E402
import usage_glue  # noqa: E402
import usage_probe  # noqa: E402
import usage_store  # noqa: E402

failures = []


def check(label, passed, extra=''):
    print(('ok   ' if passed else f'FAIL {extra} ') + label)
    if not passed:
        failures.append(label)


def marks():
    return [(row['loai'], row['den']) for row in usage_store.service().marks.read()]


paths = set(moi_duong_dan(main.app))
wanted = {f'/usage/{name}' for name in
          ('summary', 'insights', 'refresh', 'tong-quan', 'ngan-sach', 'bao-cao', 'theo-gio')}
check('every address of the page is there', wanted <= paths, wanted - paths)
check('customers keep the way turns were counted before', usage_store.service().host.count_mode == 'lines')

usage_glue.note_change('muc', 'off', 'max', 'x')
usage_glue.note_change('model', 'a', 'b', 'y')
check('switches of level and model leave a mark', {('muc', 'max'), ('model', 'b')} <= set(marks()), marks())

# The budget: saved through the page's own service, spent through record(), told once, brake on.
told = []


async def notify(to, text, **about):
    told.append((text, about.get('level')))
    return {'ok': True}


service = usage_store.service()
service.money.save({'ngan_sach_thang_usd': '1', 'tu_phanh': '1'})
check('the budget lands in settings.json', config.read_settings()['model'].get('ngan_sach_thang_usd') == 1,
      config.read_settings().get('model'))
check('nothing is held back before the cap', usage_glue.paid_work_on_hold() is False)
usage_store.record('deepseek', 'deepseek-chat', 50_000_000, 1_000_000)
with patch.object(usage_store, 'hooks', {**usage_store.hooks, 'notify': lambda text, **about: told.append(
        (text, about['level']))}):
    asyncio.run(usage_glue.check_budget())
    asyncio.run(usage_glue.check_budget())
check('the owner hears about it once', len(told) == 1 and told[0][1] == 'urgent', told)
check('paid background work is on hold', usage_glue.paid_work_on_hold() is True)
main_source = main_family_source()
check('the background loop checks the budget and sends the weekly letter',
      'usage_glue.check_budget()' in main_source and 'usage_glue.weekly_report()' in main_source)
check('background engines ask before they spend',
      'usage_glue.paid_work_on_hold()' in (ROOT / 'server' / 'aux_engine.py').read_text(encoding='utf-8'))

view = service.reports.summary('today', provider='api')
asyncio.run(usage_glue.scan())
view = service.reports.summary('today', provider='api')
check('a scan brings the new turn into the page', view['kpi']['turns'] == 1, view['kpi'])
index = (ROOT / 'dashboard' / 'index.html').read_text(encoding='utf-8')
check('the dashboard loads the new page file', '/static/usage_page.js' in index and '/static/usage.js' not in index)
json.dumps(view)
usage_probe.restart()

print(f'\nFAILED {failures}' if failures else '\nALL OK')
raise SystemExit(bool(failures))
