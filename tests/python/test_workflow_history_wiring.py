"""naota-workflow as Naota loads it: real loader, real run store, rows of an older release.

    python tests/run.py workflow_history_wiring
"""

from _paths import ROOT, main_family_source  # noqa: E402,F401
import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-wf-wiring-')

import localefmt  # noqa: E402
import plugins_host  # noqa: E402
import workflow_runs  # noqa: E402

FOLDER = ROOT / 'system' / 'plugins' / 'naota-workflow'
VAULT = tempfile.mkdtemp(prefix='naota-wf-vault-')
BRAIN = str(Path(VAULT).resolve())
STORE = workflow_runs.get_store()


def tool():
    module = plugins_host._import_entry('naota-workflow', 'bundled', FOLDER / 'plugin.py')
    context = plugins_host.PluginContext('naota-workflow', 'bundled', FOLDER, VAULT)
    module.register(context)
    return context._tools[0], context


TOOL, CONTEXT = tool()


def ask(context=CONTEXT, **args):
    return asyncio.run(TOOL['handler'](args, context))


def finished(slug, output='', error='', **step):
    run_id = STORE.bat_dau(brain=BRAIN, slug=slug, name=f'Quy trình {slug}', input='đề', source='web')
    if step:
        STORE.ghi_buoc(run_id, 0, **step)
    STORE.ket_thuc(run_id, 'error' if error else 'done', output=output, error=error)
    return run_id


def clock(run_id, form):
    return datetime.fromtimestamp(STORE.lay(run_id)['started_at'], localefmt.tz()).strftime(form)


class Wiring(unittest.TestCase):
    def test_the_app_lists_the_tool_switched_on(self):
        self.assertEqual((TOOL['name'], TOOL['min_mode']), ('naota_workflow', 'readonly'))
        shown = next(p for p in plugins_host.describe(VAULT) if p['slug'] == 'naota-workflow')
        self.assertTrue(shown['enabled'])

    def test_runs_and_show_read_the_real_store(self):
        first = finished('tra', output='Bài về trà', agent='Người viết', task='viết')
        second = finished('ban-tin', error='máy AI không trả lời')
        listing = ask(op='runs')
        self.assertLess(listing.index(second), listing.index(first))
        self.assertIn('máy AI không trả lời', listing)
        self.assertNotIn(second, ask(op='runs', slug='tra'))
        detail = ask(op='show', id=first)
        for part in ('Người viết', 'Bài về trà', clock(first, '%d/%m/%Y %H:%M')):
            self.assertIn(part, detail)

    def test_asked_for_no_number_the_tool_tells_the_ten_latest_runs(self):
        made = [finished('muoi', output=f'bài {n}') for n in range(12)]  # release 1.176.0 told ten
        listing = ask(op='runs', slug='muoi')
        self.assertEqual([run_id in listing for run_id in made], [False] * 2 + [True] * 10)
        self.assertIn('default 10,', TOOL['schema']['properties']['limit']['description'])

    def test_no_brain_and_another_brain(self):
        nowhere = plugins_host.PluginContext('naota-workflow', 'bundled', FOLDER, None)
        self.assertTrue(ask(nowhere, op='runs').startswith('ERROR:'))
        other = STORE.bat_dau(brain='/khac', slug='x', name='x', input='', source='web')
        self.assertTrue(ask(op='show', id=other).startswith('ERROR:'))

    def test_a_row_written_by_an_older_release(self):
        steps = [{'i': 0, 'agent': 'Trợ lý cũ', 'task': 'giao cũ', 'output': 'ra cũ', 'verified': None}, {}]
        with sqlite3.connect(STORE.path) as db:
            db.execute(
                'INSERT INTO workflow_runs (id, brain, slug, name, input, status, started_at, steps_json) '
                "VALUES ('cu', ?, 'cu', '', '', 'done', 1700000000, ?)",
                (BRAIN, json.dumps(steps)),
            )
        text = ask(op='show', id='cu')
        for part in ('Trợ lý cũ', 'ra cũ', 'Bước 2'):
            self.assertIn(part, text)
        self.assertIn('cu', ask(op='runs', slug='cu'))

    def test_the_prompt_names_the_latest_run_and_the_tool(self):
        import main

        run_id = finished('moi-nhat', error='hỏng')
        line = main._dong_lan_chay_gan_nhat(BRAIN)
        for part in ('Quy trình moi-nhat', 'lỗi', 'naota_workflow', clock(run_id, '%H:%M %d/%m')):
            self.assertIn(part, line)
        self.assertEqual(main._dong_lan_chay_gan_nhat('/khong-co'), '')
        self.assertIn('Quy trình moi-nhat', main._naota_capability_summary(BRAIN))


if __name__ == '__main__':
    unittest.main()
