"""A single Store pack can live in more than one brain (owner decision, 16/11/2026).

    python tests/run.py pack_multi_brain      (no network)

From the community: after installing a pack in brain A, brain B showed it as "Installed" with
only Turn off and Uninstall, so its assistants and skills had no way into B. Now the ledger
holds one entry per brain. Installing from B adds B, an update reaches every brain, uninstall
empties every brain, and a ledger written in the old single-brain shape still loads.

The ledger scenarios of this file now run in test_pack_content_wiring.py; what stays here are the
checks on the Store routes, screens and translations.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-pack-multi-'))

failures = []


def check(label, passed, detail=None):
    suffix = '' if passed or detail is None else f'  [{detail}]'
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failures.append(label)


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding='utf-8')


routes = read('server', 'routes', 'packs.py')
check(
    'add-to-brain copies from the pack folder already on disk, no download',
    "@router.post('/packs/add-to-brain')" in routes
    and 'place = _vault().content().install' in routes
    and 'asyncio.to_thread(place, pid, pack_dir, root)' in routes,
)
check('uninstall informs the Auto registry for each brain', 'for root in roots:' in routes)
installer = read('server', 'pack_install.py')
check(
    'install and update both go through the step that refreshes every brain',
    'pack_content_glue.content().install(pack_id, pack_dir, brain_root)' in installer,
)
store_js = read('dashboard', 'packs.js')
check(
    'the card has an Install in this brain action',
    "act: 'addbrain'" in store_js and "'/packs/add-to-brain'" in store_js,
)
for lang in ('vi', 'en'):
    strings = json.loads(read('dashboard', 'i18n', f'{lang}.json'))
    check(
        f'{lang}.json defines the button and the failure message',
        all(strings.get(key) for key in ('store.btn.add_to_brain', 'store.add_to_brain_failed')),
    )

print()
if failures:
    print(f'FAIL - test_pack_multi_brain: {len(failures)}: ' + ', '.join(failures))
    raise SystemExit(1)
print('OK - test_pack_multi_brain: all pass')
