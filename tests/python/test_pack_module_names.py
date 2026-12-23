"""A pack may not take the name of one of the server's own modules, wherever the data folder is.

    python tests/run.py pack_module_names      (no network, own state folder)

On Docker the data folder is a volume of its own, away from the code; on a plain install it is the
server folder itself. The rule has to give the same answer on both.
"""

import _paths  # noqa: F401
import os, sys, tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-pack-names-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)  # apart from the code, like the Docker volume

import packs  # noqa: E402

failures = []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


def put(pack_id):
    folder = packs.PACKS_DIR / pack_id
    folder.mkdir(parents=True)
    (folder / 'naota-pack.yaml').write_text(
        f'format: naota-pack\nspec: 1\nid: {pack_id}\nversion: 1.0.0\n'
        f'name: {{vi: "{pack_id}"}}\ndescription: {{vi: "x"}}\n',
        encoding='utf-8',
    )


for name in ('config', 'mcp_hub', 'routes', 'acme.shop', 'my-config'):
    put(name)
(STATE / 'notes.py').write_text('', encoding='utf-8')  # a stray file among the data
put('notes')
packs.invalidate()
found = {pack['id']: pack for pack in packs.installed()}
for name in ('config', 'mcp_hub', 'routes'):
    row = found.get(name) or {}
    expect(f'{name} is refused', bool(row) and not row['ok'] and 'module' in row['error'], row)
for name in ('acme.shop', 'my-config', 'notes'):
    row = found.get(name) or {}
    expect(f'{name} loads', bool(row.get('ok')), row)

if failures:
    print(f'\nFAIL - test_pack_module_names: {failures}')
    sys.exit(1)
print('\nOK - test_pack_module_names')
