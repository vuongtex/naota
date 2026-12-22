"""The Store tells the owner which brain a pack's assistants and skills were placed in.

    python tests/run.py pack_items_brain      (no network)

Installing a pack touches the whole machine (connector, plugin, the "Installed" badge), yet its
assistants, workflows and skills go into a single brain: whichever was open at install time.
Opened from a different brain, the card still read "Installed" with none of the items there,
and Uninstall deleted them from a brain the owner was not even looking at, behind a prompt that
listed the items but not their location.

The 10/11/2026 fix only named that brain. Then on 16/11/2026 a community member wrote that the
pack showed as installed in a second brain but could not be installed there, so the owner let a
pack live in several brains: the card gains "Install in this brain", an update reaches every
brain and uninstalling empties all of them (that half is in test_pack_multi_brain.py).

The ledger scenarios of this file now run in test_pack_content_wiring.py; what stays here are the
checks on the Store routes, screens and translations.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-pack-brain-'))

failures = []


def check(label, passed, detail=None):
    suffix = '' if passed or detail is None else f'  [{detail}]'
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failures.append(label)


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding='utf-8')


# ---- server route: uninstall plan and Store cards ------------------------------------------
routes = read('server', 'routes', 'packs.py')
check(
    'uninstall plan lists every brain and says when one is not the open brain',
    "vault['brain_name'] = ', '.join(names) or where['name']" in routes
    and "vault['other_brain']" in routes,
)
check(
    'a Store card flags items living in another brain and offers to add them here',
    "card['items_brain'] = where['name']" in routes and "card['add_to_brain'] = True" in routes,
)
removed_at = routes.index("card['removed_from_brain'] = True")
named_at = routes.index("card['items_brain'] = where['name']")
check(
    'a pack whose items were deleted keeps its own Install-again state first',
    removed_at < named_at and '    elif entry:' in routes,
)

# ---- dashboard script -----------------------------------------------------------------------
store_js = read('dashboard', 'packs.js')
check(
    'both routes receive the open brain from the dashboard',
    store_js.count('brainQuery(') >= 5
    and "`/packs/uninstall-plan?id=${encodeURIComponent(packId)}${brainQuery('&')}`" in store_js,
)
check(
    'the uninstall prompt names the brain and warns if it is another one',
    "tw('store.rm.vault_in', { count, brain: escapeHtml(brainName) })" in store_js
    and "tw('store.rm.vault_other')" in store_js
    and 'other_brain' in store_js,
)
check(
    'the card tells where the items are',
    "tw('store.items_other_brain', { brain: escapeHtml(pack.items_brain) })" in store_js,
)

# ---- translations ---------------------------------------------------------------------------
NEW_KEYS = ('store.items_other_brain', 'store.rm.vault_in', 'store.rm.vault_other')
for lang in ('vi', 'en'):
    strings = json.loads(read('dashboard', 'i18n', f'{lang}.json'))
    lengths_ok = all(0 < len(strings.get(key, '')) <= 100 for key in NEW_KEYS)
    check(
        f'{lang}.json carries the three keys, each short enough to show outside an (i)',
        lengths_ok
        and '{brain}' in strings['store.items_other_brain']
        and '{brain}' in strings['store.rm.vault_in'],
    )

print()
if failures:
    print(f'FAIL - test_pack_items_brain: {len(failures)}: ' + ', '.join(failures))
    raise SystemExit(1)
print('OK - test_pack_items_brain: all pass')
