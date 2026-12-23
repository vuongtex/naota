"""The Health page says when a ledger cannot be read, survives odd old rows and prints no key.

    python tests/run.py health_scan_honest
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, json, sqlite3, sys, tempfile, time  # noqa: E401
from pathlib import Path
from types import SimpleNamespace

import scheduler_glue as glue  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


def fresh():
    base = Path(tempfile.mkdtemp(prefix='naota-honest-'))
    (base / 'state').mkdir()
    (base / 'shop' / 'Naota').mkdir(parents=True)
    return base / 'state', base / 'shop'


def page(state, shop):
    glue.cfgmod = SimpleNamespace(STATE_DIR=state)
    glue._deps = SimpleNamespace(list_brains=lambda: {'brains': [{'path': str(shop)}]})
    return asyncio.run(glue.scan_stores())


now = time.time()
state, shop = fresh()
check('missing ledgers are not a fault', page(state, shop)['issues'] == [])

(state / 'kanban.sqlite3').write_bytes(b'not a database at all, ' * 60)
(state / 'webhooks.json').write_text('{"hooks": [', encoding='utf-8')
(state / 'incidents.json').write_text('[]', encoding='utf-8')
(shop / 'Naota' / 'reminders.json').write_text('', encoding='utf-8')
shown = [issue for issue in page(state, shop)['issues'] if issue['sources'] == ['store']]
named = {sample['title'] for issue in shown for sample in issue['examples'] if sample['source'] == 'store'}
check('every broken ledger is named', named == {'kanban.sqlite3', 'webhooks.json', 'incidents.json', 'reminders.json'})

state, shop = fresh()
KEY = 'sk-ant-api03-' + 'aB3dE5gH7jK9' * 6
rows = [
    {'id': 'r1', 'label': f'call with {KEY}', 'error': f'401 for x-api-key {KEY}', 'fired_at': now - 5},
    {'id': 'r2', 'label': 'old kind', 'error': 'x', 'fired_at': 'yesterday'},
    'a stray line',
]
(shop / 'Naota' / 'reminders.json').write_text(json.dumps({'reminders': rows}), encoding='utf-8')
loops = {'a': {'fail_streak': '2', 'last_run': '2026-01-02 03:04', 'last_summary': 'broke'}}
(shop / 'Naota' / 'loop-state.json').write_text(json.dumps(loops), encoding='utf-8')
history = [{'at': None, 'status': 'failed'}, None, {'at': now, 'status': 'failed', 'result': 'boom'}]
(state / 'webhooks.json').write_text(json.dumps({'hooks': [{'id': 'w', 'history': history}]}), encoding='utf-8')
with sqlite3.connect(state / 'kanban.sqlite3') as db:
    db.execute('CREATE TABLE tasks (id, brain_root, title, status, block_kind, block_reason, updated_at)')
db.close()
report = page(state, shop)
check('odd old rows do not stop the scan', report['counts'] == {'reminder': 1, 'loop': 1, 'webhook': 1})
text = json.dumps(report)
check('no key is printed', KEY not in text and 'aB3dE5gH7jK9aB3d' not in text and bool(report['issues']))
check('the reason is still readable', '401 for' in text)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
