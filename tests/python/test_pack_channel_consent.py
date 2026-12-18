"""The install screen says what a pack's inbox channel may do before the owner
agrees.

    python tests/run.py pack_channel_consent

No network. Builds a pack zip in memory, runs the real `pack_install.soi` (the
/packs/inspect step) on it, then checks the dashboard draws the four powers from
i18n.

Guarded here:
1. `soi` returns `channels` for a pack declaring `provides.channels`, and an empty list for one that does not.
2. packs.js draws the channel block from `d.channels`, with the four lines the maintainer listed.
3. Every string of the block exists in vi.json and en.json."""

from _paths import ROOT, SERVER, DASHBOARD  # noqa: E402,F401
import io
import json
import os
import tempfile
import zipfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-pack-consent-')

import pack_install  # noqa: E402

failures = []


def expect(label, passed, note=''):
    print(
        ('ok   ' if passed else 'FAIL ')
        + label
        + (('  [' + str(note)[:400] + ']') if note and not passed else '')
    )
    if not passed:
        failures.append(label)


def make_zip(pid: str, channels: list) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        prov = f"provides:\n  channels: [{', '.join(channels)}]\n" if channels else ''
        z.writestr(
            f'{pid}/naota-pack.yaml',
            f'format: naota-pack\nspec: 1\nid: {pid}\nversion: 1.0.0\n'
            f'name: {{vi: "{pid}", en: "{pid}"}}\ndescription: {{vi: "Thử"}}\n'
            f'compat: {{app: ">=0.1.0"}}\n' + prov,
        )
        for rel in channels:
            z.writestr(
                f'{pid}/{rel}',
                "from channels import KenhSpec\nSPEC = KenhSpec(id='demo', nhan='Demo', kind='bot')\n",
            )
    return buf.getvalue()


r = pack_install.soi(make_zip('demo-chan', ['channels/demo.py']), 'demo-chan.zip')
expect('inspect succeeds', r.get('ok'), r)
expect(
    "inspect lists the pack's channels",
    r.get('channels') == ['channels/demo.py'],
    r.get('channels'),
)
r2 = pack_install.soi(make_zip('plain-pack', []), 'plain-pack.zip')
expect('a pack without channels lists none', r2.get('ok') and r2.get('channels') == [], r2)

js = (DASHBOARD / 'packs.js').read_text(encoding='utf-8')
expect('consent screen reads d.channels', '(d.channels || [])' in js)
expect(
    'consent screen lists the four powers',
    all(
        f'tw("store.inspect.channel.{k}")' in js for k in ('inbox', 'customers', 'webhook', 'code')
    ),
)

keys = ['store.inspect.channel.' + k for k in ('title', 'inbox', 'customers', 'webhook', 'code')]
for lang in ('vi', 'en'):
    d = json.loads((DASHBOARD / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
    miss = [k for k in keys if not d.get(k)]
    expect(f'{lang}.json has every channel consent string', not miss, miss)
    expect(f'{lang}.json title keeps the {{name}} slot', '{name}' in d.get(keys[0], ''))

print()
print('FAILED: ' + ', '.join(failures) if failures else 'all ok')
raise SystemExit(1 if failures else 0)
