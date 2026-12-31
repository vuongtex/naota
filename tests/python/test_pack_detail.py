"""The "Details" window of a Store pack: what it adds and the level of each tool, with no code run.

    python tests/run.py pack_detail
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-pack-detail-')
sys.stdout.reconfigure(encoding='utf-8')

import mcp_catalog  # noqa: E402
import pack_detail  # noqa: E402
import packs  # noqa: E402
import packs_store  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:400]}]' if not cond else ''))
    if not cond:
        fails.append(name)


pack = packs.PACKS_DIR / 'demo.detail'
(pack / 'plugins' / 'demo-tool').mkdir(parents=True)
(pack / 'agents').mkdir()
(pack / 'connectors').mkdir()
(pack / 'agents' / 'tro-ly.md').write_text('---\nname: x\n---\nhi\n', encoding='utf-8')
(pack / 'naota-pack.yaml').write_text(
    'format: naota-pack\nspec: 1\nid: demo.detail\nversion: 1.0.0\nlicense: MIT\n'
    'provides: {connectors: [connectors/shop.json], channels: [channels/kenh.py], agents: [tro-ly]}\n',
    encoding='utf-8',
)
(pack / 'connectors' / 'shop.json').write_text(
    json.dumps(
        {
            'id': 'demo-shop',
            'name': 'Shop thử',
            'tool_meta': {'read': ['order_list'], 'write': ['note_add'], 'danger': ['order_create', '*delete*']},
        }
    ),
    encoding='utf-8',
)
marker = pack / 'da-chay'
(pack / 'plugins' / 'demo-tool' / 'plugin.yaml').write_text(
    'name: x\nmin_mode: safe\n', encoding='utf-8'
)
(pack / 'plugins' / 'demo-tool' / 'plugin.py').write_text(
    f'open({str(marker)!r}, "w").write("x")\n'
    'def register(ctx):\n'
    '    ctx.register_tool(name="xem", min_mode="readonly")\n'
    '    ctx.register_tool(name="ghi")\n'
    '    ctx.register_tool(name="gui", min_mode="full")\n'
    '    ctx.register_tool(name="nhieu", min_mode="readonly", op_modes={"xem": "readonly", "gui": "full"})\n',
    encoding='utf-8',
)

got = pack_detail.detail('demo.detail')
check('an installed pack is read from its files', got['ok'] and got['installed'], got)
adds = got['adds']
check(
    'everything it adds is named',
    adds['agents'] == ['tro-ly'] and adds['connectors'] == ['Shop thử']
    and adds['plugins'] == ['demo-tool'] and adds['channels'] == ['kenh'],
    adds,
)
levels = {tool['name']: tool['level'] for group in got['groups'] for tool in group['tools']}
check(
    'each tool has its level, patterns are left out',
    levels == {
        'order_list': 'readonly', 'note_add': 'safe', 'order_create': 'full',
        'xem': 'readonly', 'ghi': 'safe', 'gui': 'full', 'nhieu': 'full',
    },
    levels,
)
check('no pack code ran', not marker.exists())

cid = next(iter(mcp_catalog.tat_ca()))
check('a bundled connector has details too', pack_detail.detail(cid)['groups'][0]['name'], cid)
for odd in ('', '../secrets', 'khong.co', 'a/../..'):
    got = pack_detail.detail(odd)
    check(f'unknown id {odd!r}: nothing on this machine', got['ok'] and not got['installed'], got)

clean = packs_store._lam_sach(
    {'id': 'a', 'provides': {'agents': ['x', 'y'], 'skills': 'bad', 'connectors': ['c'], 'la': ['z']}}
)
check(
    'the published names of a pack survive the catalog filter',
    clean['provides'] == {'connectors': ['c'], 'agents': ['x', 'y']},
    clean['provides'],
)
check('a pack without provides is fine', packs_store._lam_sach({'id': 'a'})['provides'] == {'connectors': []})

if fails:
    print(f'\nFAIL - test_pack_detail: {len(fails)}')
    sys.exit(1)
print('\nOK - test_pack_detail')
