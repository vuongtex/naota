"""Walk one sample pack through its whole life: inspect, install, call the tool, uninstall, then
install again and uninstall a copy nobody edited.

Run it as `python tests/run.py goi_mau`. It is a plain script: no pytest, no network, no real brain.

`test_goi_chay_ma.py` already installs a pack, so this file earns its place another way. The pack
here carries BOTH kinds of capability, and they are created and removed by different code:

  - the plugin lives inside the pack folder, so deleting that folder removes it and loses nothing;
  - the skill is copied into the owner's BRAIN, where they go on editing it. Throwing their edits
    away on uninstall is the worst thing an installer can do: the pack reinstalls in seconds, the
    owner's own writing never comes back.

The pack is built in memory. Real packs live in the separate store repo (`vuongtex/naota-store`),
and a NAOTA test should depend neither on another repo's files nor on the network.
"""

import _paths  # noqa: F401  (puts server/ on sys.path, private temp dir)
import asyncio
import io
import json
import shutil
import sys
import tempfile
import zipfile
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

import yaml

import pack_install
import pack_vault
import packs
import plugins_host

PACK_ID = 'naota.tinh-gia'
TOOL = 'naota_tinh_gia_ban'
ZIP_NAME = 'naota-tinh-gia.zip'
SKILL_SLUG = 'dat-gia-ban'
PLUGIN_SLUG = 'tinh-gia'
VERSION = '1.0.2'


def as_yaml(data):
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


PACK_MANIFEST = {
    'format': 'naota-pack',
    'spec': 1,
    'id': PACK_ID,
    'version': VERSION,
    'name': {'vi': 'Tính giá bán'},
    'description': {'vi': 'Từ giá vốn ra giá niêm yết.'},
    'compat': {'app': '>=0.55.25'},
    'provides': {
        'plugins': [f'plugins/{PLUGIN_SLUG}'],
        'skills': [f'skills/{SKILL_SLUG}'],
    },
}

PLUGIN_MANIFEST = {
    'slug': PLUGIN_SLUG,
    'name': 'Tính giá bán',
    'version': VERSION,
    'min_mode': 'readonly',
    'enabled': True,
    'hooks': [],
    'tools': [TOOL],
}

# The pricing rule of the store pack: gross the cost up for the wanted margin and for VAT, round UP
# to the step, then report the margin that the rounded price really gives. The numbers expected in
# check_tool_call follow from this rule.
PLUGIN_SOURCE = """import json
import math


def _as_float(args, key, fallback=None):
    return float(args.get(key, fallback))


def _quote(args, ctx):
    args = dict(args or {})
    try:
        cost = _as_float(args, "gia_von")
    except (TypeError, ValueError):
        return "ERROR: gia_von must be a number."
    if cost <= 0:
        return "ERROR: gia_von must be above zero."
    margin_pct = _as_float(args, "bien_loi_nhuan", 30)
    if margin_pct >= 100:
        return "ERROR: bien_loi_nhuan must stay below 100."
    with_vat = 1 + _as_float(args, "vat", 0) / 100.0
    step = _as_float(args, "lam_tron", 1000)
    wanted = cost * with_vat / (1 - margin_pct / 100.0)
    listed = math.ceil(wanted / step) * step if step > 0 else wanted
    before_vat = listed / with_vat
    real_margin = (before_vat - cost) / before_vat * 100.0
    return json.dumps(
        {"gia_niem_yet": round(listed, 2), "bien_loi_nhuan_thuc": round(real_margin, 2)},
        ensure_ascii=False,
    )


def register(ctx):
    ctx.register_tool(
        name="naota_tinh_gia_ban",
        description="Tinh gia ban tu gia von",
        handler=_quote,
        min_mode="readonly",
        schema={
            "type": "object",
            "required": ["gia_von"],
            "properties": {"gia_von": {"type": "number"}},
        },
    )
"""

SKILL_FRONTMATTER = {
    'name': 'Cách đặt giá bán',
    'group': 'Bán hàng',
    'description': 'Biên lợi nhuận và markup khác nhau thế nào khi đặt giá.',
}
SKILL_BODY = (
    '# Cách đặt giá bán\n\n'
    'Markup chia trên giá VỐN, biên lợi nhuận chia trên giá BÁN. Chưa rõ thì hỏi lại rồi mới tính.\n'
)

PACK_FILES = {
    'naota-pack.yaml': as_yaml(PACK_MANIFEST),
    f'plugins/{PLUGIN_SLUG}/plugin.yaml': as_yaml(PLUGIN_MANIFEST),
    f'plugins/{PLUGIN_SLUG}/plugin.py': PLUGIN_SOURCE,
    f'skills/{SKILL_SLUG}/SKILL.md': f'---\n{as_yaml(SKILL_FRONTMATTER)}---\n\n{SKILL_BODY}',
}

# Every module level path the installer writes to, sent into the scratch folder for the run.
SCRATCH_TARGETS = (
    (packs, 'PACKS_DIR', 'packs'),
    (packs, 'LEDGER', 'packs.json'),
    (pack_install, 'LEDGER', 'packs.json'),
    (pack_install, 'STAGING', 'packs-staging'),
    (plugins_host, '_STATE_PATH', 'plugins.json'),
    (pack_vault, 'HIEU_UNG_DIR', 'packs-state'),
)

failures = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def build_zip():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for member, text in PACK_FILES.items():
            archive.writestr(member, text)
    return buffer.getvalue()


def hub_tools(fresh=True):
    """The plugin tools a full access engine is offered; the plugin cache is rebuilt unless told."""
    if fresh:
        plugins_host.invalidate()
    return plugins_host.plugin_tools('full', None)[1]


def on_hub(name):
    return name in hub_tools()


def vault_field(result, group, field):
    entries = (result.get('vault') or {}).get(group) or []
    return [entry[field] for entry in entries]


def uninstall():
    return asyncio.run(pack_install.go(PACK_ID))


def check_inspect(archive):
    """Inspecting alone must describe the full pack while nothing is installed yet."""
    report = pack_install.soi(archive, ZIP_NAME)
    expect('this Naota build can read the pack', report.get('ok') is True)
    expect('the id matches the manifest', report.get('id') == PACK_ID)
    expect('a .py file puts it in the code tier', report.get('tier') == 'code')
    expect('the plugin is listed', report.get('plugins') == [PLUGIN_SLUG])
    vault_skills = (report.get('vault') or {}).get('skills')
    expect('the skill that will go into the brain is listed', vault_skills == [SKILL_SLUG])
    expect('no part of the pack was dropped for an error', not report.get('error'))
    expect('inspecting does not create the tool', not on_hub(TOOL))
    return report


def check_install(report, brain, skill_md):
    """Once installed, the tool is on the hub and the skill file is inside the brain."""
    outcome = pack_install.cai(
        report['staging_id'], report['sha256'], enable=True, brain_root=str(brain)
    )
    expect('install succeeds', outcome.get('ok') is True)
    added = vault_field(outcome, 'them', 'khoa')
    expect('the skill is added to the open brain', added == [f'skills/{SKILL_SLUG}'])
    expect('and the file really exists', skill_md.is_file())

    card = next((p for p in plugins_host.describe() if p['slug'] == PLUGIN_SLUG), {})
    expect("the plugin card names 'pack' as its source", card.get('source') == 'pack')
    expect("and it is truly loaded, not 'on (not loaded)'", card.get('loaded') is True)
    expect('the tool reaches the hub for every engine', on_hub(TOOL))


def check_tool_call():
    """Being listed is not enough: the tool has to give back the right numbers."""
    handler = hub_tools(fresh=False)[TOOL]['call']
    quote = json.loads(asyncio.run(handler({'gia_von': 120000, 'vat': 8})))
    expect('the listed price is rounded and includes VAT', quote['gia_niem_yet'] == 186000.0)
    real = quote['bien_loi_nhuan_thuc']
    expect(
        'it reports the REAL margin after rounding, not the margin it was given',
        real != 30.0 and 30.0 < real < 31.0,
    )
    answer = asyncio.run(handler({'gia_von': 100, 'bien_loi_nhuan': 120}))
    expect(
        'bad input gives a readable ERROR line instead of raising',
        isinstance(answer, str) and answer.startswith('ERROR:'),
    )


def check_uninstall_keeps_edit(skill_md):
    """An edited skill now belongs to the owner: uninstall warns first and leaves it in place."""
    owner_note = '\n\nGhi chú riêng của tôi.\n'
    skill_md.write_bytes((skill_md.read_text(encoding='utf-8') + owner_note).encode('utf-8'))
    plan = pack_install.ke_hoach_go(PACK_ID)
    expect(
        'the uninstall dialog warns AHEAD that the edited item stays',
        vault_field(plan, 'giu', 'slug') == [SKILL_SLUG],
    )

    outcome = uninstall()
    expect('uninstall succeeds', outcome.get('ok') is True)
    expect('the tool is gone from every engine', not on_hub(TOOL))
    expect('the pack folder is gone', not (packs.PACKS_DIR / PACK_ID).exists())
    expect('the edited skill is KEPT', skill_md.is_file())


def check_clean_reinstall(archive, brain, skill_md):
    """A skill left untouched since install disappears completely on uninstall."""
    folder = skill_md.parent
    shutil.rmtree(folder)
    report = pack_install.soi(archive, ZIP_NAME)
    pack_install.cai(report['staging_id'], report['sha256'], enable=True, brain_root=str(brain))
    expect('a second install works', skill_md.is_file())
    uninstall()
    expect('an untouched skill is wiped on uninstall', not folder.exists())
    ledger = pack_vault.HIEU_UNG_DIR / f'{PACK_ID}.json'
    expect('the effects ledger is cleaned up as well', not ledger.exists())


def run_pack_life(scratch):
    brain = scratch / 'brain'
    skill_md = brain / 'skills' / SKILL_SLUG / 'SKILL.md'
    packs.PACKS_DIR.mkdir()
    skill_md.parent.parent.mkdir(parents=True)
    # Begin with empty caches so nothing loaded at import time leaks into the run.
    packs.invalidate()
    plugins_host.invalidate()
    plugins_host._STATE_CACHE.update(sig=None, data=None)
    archive = build_zip()

    report = check_inspect(archive)
    check_install(report, brain, skill_md)
    check_tool_call()
    check_uninstall_keeps_edit(skill_md)
    check_clean_reinstall(archive, brain, skill_md)


with tempfile.TemporaryDirectory() as tempdir, ExitStack() as patches:
    scratch = Path(tempdir)
    for module, attr, relative in SCRATCH_TARGETS:
        patches.enter_context(mock.patch.object(module, attr, scratch / relative))
    run_pack_life(scratch)

print()
if failures:
    print(f'{len(failures)} kiểm tra ĐỎ: ' + '; '.join(failures))
    sys.exit(1)
print('Gói mẫu: tất cả xanh.')
