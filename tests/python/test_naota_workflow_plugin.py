"""Bundled plugin naota-workflow: every engine can look up past workflow runs of the current brain.

    python tests/run.py naota_workflow_plugin

What is pinned here:
- the tool is `naota_workflow`, read only, and answers op=runs (newest first, filter by slug) and op=show;
- an unknown run id, an unknown op and a missing brain all come back as a clear ERROR;
- the system prompt line about the latest run, and its clock follows localefmt (Docker runs on UTC);
- a run with many long failing steps, or many long failing runs, never grows past the output cap.
"""

from _paths import ROOT, main_family_source  # noqa: E402,F401
import asyncio
import importlib.util
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-wf-tool-')

import plugins_host  # noqa: E402
import workflow_runs  # noqa: E402

OUTPUT_CAP = 7600
PLUGIN_DIR = ROOT / 'system' / 'plugins' / 'naota-workflow'
red = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        red.append(label)


def load_plugin():
    spec = importlib.util.spec_from_file_location('wf_tool_under_test', PLUGIN_DIR / 'plugin.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ask(args, context):
    return asyncio.run(handler(args, context))


def local_clock(stamp):
    zone = localefmt.now().tzinfo
    return datetime.fromtimestamp(float(stamp), tz=zone).strftime('%H:%M %d/%m')


plugin = load_plugin()
vault_dir = tempfile.mkdtemp(prefix='naota-wf-vault-')
brain = str(Path(vault_dir).resolve())
context = plugins_host.PluginContext('naota-workflow', 'bundled', PLUGIN_DIR, vault_dir)
plugin.register(context)
spec_of_tool = context._tools[0]
handler = spec_of_tool['handler']
check(
    'the plugin registers naota_workflow as a read-only tool',
    spec_of_tool['name'] == 'naota_workflow' and spec_of_tool['min_mode'] == 'readonly',
)

# Two runs: a finished article run, then a newsletter run that crashed.
runs = workflow_runs.get_store()
article = runs.bat_dau(
    brain=brain, slug='viet-bai', name='Viết bài', input='A', source='web', session_id='s'
)
runs.ghi_buoc(article, 0, agent='Người viết', task='viết', output='xong A')
runs.ket_thuc(article, 'done', output='BÀI A')
newsletter = runs.bat_dau(brain=brain, slug='ban-tin', name='Bản tin', input='', source='kanban')
runs.ket_thuc(newsletter, 'error', error='engine chết')

listing = ask({'op': 'runs'}, context)
newest_first = listing.index('Bản tin') < listing.index('Viết bài')
both_states = 'lỗi' in listing and 'xong' in listing
both_ids = article in listing and newsletter in listing
check(
    'op=runs puts the newest run on top with name, state and id',
    newest_first and both_states and both_ids,
)

only_articles = ask({'op': 'runs', 'slug': 'viet-bai'}, context)
check(
    'op=runs with a slug keeps only that workflow',
    'Viết bài' in only_articles and 'Bản tin' not in only_articles,
)

detail = ask({'op': 'show', 'id': article}, context)
check(
    'op=show prints the input, the step agent and the final output',
    all(piece in detail for piece in ('A', 'Người viết', 'BÀI A')),
)
check(
    'op=show for a run that does not exist is an ERROR',
    'ERROR' in ask({'op': 'show', 'id': 'xxx'}, context),
)
check('an op the tool does not know is an ERROR', 'ERROR' in ask({'op': 'bay'}, context))
brainless = plugins_host.PluginContext('naota-workflow', 'bundled', PLUGIN_DIR, None)
check(
    'no vault root means an ERROR, not some default brain',
    'ERROR' in ask({'op': 'runs'}, brainless),
)

# The line main adds to the system prompt.
import main  # noqa: E402
import localefmt  # noqa: E402  - server/ is already on sys.path through _paths

latest_line = main._dong_lan_chay_gan_nhat(brain)
check(
    'the prompt line names the latest run, its failure and the tool to dig in',
    latest_line.startswith('Lần chạy quy trình gần nhất: Bản tin')
    and 'lỗi' in latest_line
    and 'naota_workflow' in latest_line,
)
check('a brain with no runs gives an empty line', main._dong_lan_chay_gan_nhat('/khong-co') == '')
family = main_family_source()
summary_body = family[
    family.index('def _naota_capability_summary(') : family.index('def _skill_router_block(')
]
check('the capability summary builds that line', '_dong_lan_chay_gan_nhat(' in summary_body)

article_row = runs.lay(article)
check(
    "the tool's clock uses the localefmt time zone",
    plugin._gio(article_row['started_at']) == local_clock(article_row['started_at']),
)
check(
    'the prompt line shows the start time in the localefmt time zone',
    local_clock(runs.lay(newsletter)['started_at']) in latest_line,
)

# Fifteen steps, each with a 3000-character error: op=show must cut and say how many were left out.
long_run = runs.bat_dau(brain=brain, slug='dai-buoc', name='Dài bước', input='X', source='web')
for step in range(15):
    runs.ghi_buoc(
        long_run, step, agent=f'Tác nhân {step}', task=f'làm bước {step}', error='E' * 3000
    )
runs.ket_thuc(long_run, 'error', error='tổng lỗi')
long_detail = ask({'op': 'show', 'id': long_run}, context)
check(
    'op=show on a run with many long errors stays under the cap and counts the hidden steps',
    len(long_detail) <= OUTPUT_CAP and 'bước nữa' in long_detail,
)

# Ten failed runs with long errors: the list shares one budget.
for n in range(10):
    failed = runs.bat_dau(brain=brain, slug=f'loi-{n}', name=f'Lỗi {n}', input='', source='kanban')
    runs.ket_thuc(failed, 'error', error='L' * 3000)
check(
    'op=runs over many long failures stays under the shared cap',
    len(ask({'op': 'runs', 'limit': 20}, context)) <= OUTPUT_CAP,
)

if red:
    print('\nFAIL:', red)
else:
    print('\nOK - naota_workflow_plugin')
sys.exit(1 if red else 0)
