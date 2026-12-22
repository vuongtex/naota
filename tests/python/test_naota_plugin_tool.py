"""The naota_plugin tool: writing, reading, editing and removing user plugins from a chat.

    python tests/run.py naota_plugin_tool

Offline. Every call goes through plugins_host.plugin_tools, the very path an engine takes, so the
permission level of each op is checked where it is really enforced. The story runs in order: a
plugin is created, switched on by the owner, edited, refused bad input, then deleted.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-plugtool-state-')
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import mcp_hub  # noqa: E402
import plugin_authoring  # noqa: E402
import plugins_host  # noqa: E402

failed = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok or not detail else f'  [{detail}]'))
    if not ok:
        failed.append(label)


BRAIN = tempfile.mkdtemp(prefix='naota-plugtool-brain-')
USER_DIR = plugins_host.global_plugins_dir()
SLUG = 'vat-calc'
HOME = USER_DIR / SLUG
BACKUP = USER_DIR / plugin_authoring.STAGING / 'bak' / SLUG

MANIFEST = '\n'.join(
    [
        'name: Tinh VAT',
        f'slug: {SLUG}',
        'version: 1.0.0',
        'description: Tinh thue VAT 10 phan tram',
        'author: Naota',
        'enabled: true',
        'min_mode: readonly',
        'tools: [vat_calc]',
        'hooks: []',
        '',
    ]
)
CODE = '\n'.join(
    [
        'def register(ctx):',
        '    def handler(args, ctx):',
        "        return str(round(float(args.get('amount') or 0) * 1.1, 2))",
        "    ctx.register_tool(name='vat_calc', description='VAT', handler=handler, min_mode='readonly')",
        '',
    ]
)
BOTH = {'plugin.yaml': MANIFEST, 'plugin.py': CODE}


def renamed_tool(new_name):
    """The sample plugin with its single tool called something else."""
    return {k: v.replace('vat_calc', new_name) for k, v in BOTH.items()}


def raw(level, **args):
    """Text answer of naota_plugin when called at the given permission level."""
    route = plugins_host.plugin_tools(level, BRAIN)[1]
    return asyncio.run(route['naota_plugin']['call'](args))


def parsed(level, **args):
    text = raw(level, **args)
    try:
        return json.loads(text)
    except ValueError:
        return {'_raw': text}


def write(level='auto', **args):
    return parsed(level, op='write', **args)


def entry(slug):
    for item in plugins_host.describe(BRAIN):
        if item['slug'] == slug:
            return item
    return None


def served(level='full'):
    return {t['fn'] for t in plugins_host.plugin_tools(level, BRAIN)[0]}


def code_on_disk():
    return (HOME / 'plugin.py').read_text(encoding='utf-8')


# == who can see the tool, and at which level ==
listed, routes = plugins_host.plugin_tools('suggest', BRAIN)
check('read-only level still lists naota_plugin', 'naota_plugin' in {t['fn'] for t in listed})
meta = routes['naota_plugin']
check(
    'the route is marked as a write that needs safe',
    (meta['effect'], meta['required_mode']) == ('write', 'safe'),
)
check('customer bots never get naota_plugin', 'naota_plugin' in mcp_hub.OWNER_ONLY_TOOLS)

for level in ('suggest', 'auto', 'full'):
    answer = parsed(level, op='list')
    check(f'op=list answers at {level}', 'user_plugins' in answer, answer)
    locked = {x['slug'] for x in answer.get('system_and_pack_plugins_read_only', [])}
    check(
        f'op=list at {level} shows system plugins as read-only',
        {'datetime-vn', 'naota-plugin'} <= locked,
    )

text = raw('suggest', op='write', slug=SLUG, files=BOTH)
check('suggest is too weak to write', text.startswith('ERROR') and not HOME.exists(), text)
check('suggest is too weak to delete', raw('suggest', op='delete', slug=SLUG).startswith('ERROR'))
text = raw('suggest', op='bogus')
check('a misspelt op is held to the top level', text.startswith('ERROR') and 'safe' in text)

# == first write: installed in the user folder and always off ==
made = write(slug=SLUG, files=BOTH)
check(
    'first write succeeds and says created',
    made.get('ok') is True and made.get('created') is True,
    made,
)
check(
    'it is placed in the global user folder',
    Path(made.get('path', '')) == HOME and (HOME / 'plugin.py').is_file(),
)
check('enabled: true in the manifest is overridden to off', made.get('enabled') is False)
info = entry(SLUG)
check(
    'describe() lists it as a user plugin that is off and not loaded',
    bool(info) and (info['source'], info['enabled'], info['loaded']) == ('user', False, False),
    info,
)
check(
    'the saved manifest reads enabled: false',
    plugins_host._read_manifest(HOME)[0].get('enabled') is False,
)
check('the answer asks the owner to switch it on', bool(made.get('tell_owner')))
check('an off plugin does not serve its tool', 'vat_calc' not in served())
check(
    'temporary staging folders never show up as plugins',
    not any(x['slug'].startswith('.') for x in plugins_host.describe(BRAIN)),
)

import main  # noqa: E402

page = asyncio.run(main.plugins_list(brain=BRAIN))
check(
    'GET /plugins includes the new user plugin',
    any((p['slug'], p['source']) == (SLUG, 'user') for p in page['plugins']),
)
plugin_authoring.rebuild_index(BRAIN)
index_md = Path(BRAIN) / 'Naota' / 'index.md'
check(
    'the operations index mentions it',
    index_md.is_file() and SLUG in index_md.read_text(encoding='utf-8'),
)

# == reading ==
got = parsed('suggest', op='read', slug=SLUG)
files = got.get('files', {})
check(
    'op=read hands back both files',
    set(files) == {'plugin.yaml', 'plugin.py'} and 'def register' in files.get('plugin.py', ''),
    got,
)
check(
    'op=read will not open a system plugin',
    raw('suggest', op='read', slug='datetime-vn').startswith('ERROR'),
)

# == editing an enabled plugin: what keeps it on, what turns it off ==
check('the owner can switch it on', plugins_host.set_enabled(SLUG, True, BRAIN)['ok'])
check('once on, its tool is served', 'vat_calc' in served())

doc = write(slug=SLUG, files={'README.md': '# VAT\nHow to use it.\n'})
check(
    'adding a README leaves it on',
    bool(doc.get('ok')) and doc.get('enabled') is True and entry(SLUG)['enabled'],
    doc,
)

new_desc = MANIFEST.replace('Tinh thue VAT 10 phan tram', 'Tinh thue VAT (10%)')
edit = write(slug=SLUG, files={'plugin.yaml': new_desc})
check(
    'changing only the description leaves it on',
    edit.get('enabled') is True and edit.get('declarations_changed') is False,
    edit,
)

edit = write(slug=SLUG, files={'plugin.py': CODE.replace('1.1', '1.08')})
check(
    'new code switches it off',
    bool(edit.get('ok')) and edit.get('enabled') is False and edit.get('switched_off') is True,
    edit,
)
check('the off state is on disk too', entry(SLUG)['enabled'] is False)
check('the new code is what got written', '1.08' in code_on_disk())
check(
    'the old code is kept in the backup folder',
    '1.1' in (BACKUP / 'plugin.py').read_text(encoding='utf-8'),
)
check('the README survives a code edit', (HOME / 'README.md').is_file())

plugins_host.set_enabled(SLUG, True, BRAIN)
stricter = new_desc.replace('min_mode: readonly', 'min_mode: full')
edit = write(slug=SLUG, files={'plugin.yaml': stricter})
check(
    'raising min_mode switches it off',
    edit.get('enabled') is False and edit.get('declarations_changed') is True,
    edit,
)

plugins_host.set_enabled(SLUG, True, BRAIN)
edit = write(slug=SLUG, remove=['README.md'])
check(
    'removing a doc file leaves it on',
    bool(edit.get('ok')) and edit.get('enabled') is True and not (HOME / 'README.md').exists(),
    edit,
)

# == input that must be turned away without touching disk ==
untouched = code_on_disk()


def must_refuse(label, files, slug=SLUG, **more):
    text = raw('full', op='write', slug=slug, files=files, **more)
    check(label, text.startswith('ERROR'), text)
    return text


bad_paths = [
    ('a ../ path', '../evil.py'),
    ('a ../ hidden deeper in the path', 'lib/../../evil.py'),
    ('an absolute path', '/etc/evil.py'),
    ('a drive letter', 'C:/evil.py'),
    ('a backslash', 'lib\\evil.py'),
]
for what, name in bad_paths:
    must_refuse(f'write refuses {what}', {name: 'x = 1\n'})
must_refuse('write refuses a dot file', {'.env.txt': 'x'})
must_refuse('write refuses a shell script', {'run.sh': 'rm -rf /\n'})
must_refuse('write refuses a shared library name', {'blob.so': 'x'})
too_big = 'a' * (plugin_authoring.MAX_FILE_BYTES + 1)
must_refuse('write refuses a file over the size cap', {'big.txt': too_big})
fat_manifest = MANIFEST + '# ' + 'a' * plugin_authoring.MAX_MANIFEST_BYTES + '\n'
must_refuse('write refuses a manifest over its cap', {'plugin.yaml': fat_manifest})
for what, slug in (
    ('a slug that climbs folders', '../x'),
    ('a slug with capitals', 'VatCalc'),
    ('the slug of a system plugin', 'datetime-vn'),
    ('the slug of naota-plugin itself', 'naota-plugin'),
):
    must_refuse(f'write refuses {what}', BOTH, slug=slug)

answer = must_refuse(
    'write refuses code that does not parse', {'plugin.py': 'def register(ctx)\n    pass\n'}
)
check('the parse error points at the file and line', 'plugin.py' in answer and '1' in answer, answer)
check('after a parse error the working code is unchanged', code_on_disk() == untouched)
must_refuse('write refuses a helper module that does not parse', {'helpers.py': 'x = = 1\n'})


def variant(old, new):
    return {'plugin.yaml': MANIFEST.replace(old, new), 'plugin.py': CODE}


never_made = ['half', 'nomode', 'badmode', 'shadow1', 'shadow2', 'yamlbomb', 'scoped']
must_refuse('a new plugin needs plugin.py', {'plugin.yaml': MANIFEST}, slug='half')
must_refuse(
    'a manifest must state min_mode', variant('min_mode: readonly\n', ''), slug='nomode'
)
must_refuse(
    'min_mode must be a known level',
    variant('min_mode: readonly', 'min_mode: root'),
    slug='badmode',
)
must_refuse(
    'a plugin may not reuse a core tool name',
    variant('[vat_calc]', '[naota_read_file]'),
    slug='shadow1',
)
must_refuse(
    'a plugin may not reuse a system plugin tool name',
    variant('[vat_calc]', '[naota_task]'),
    slug='shadow2',
)
must_refuse(
    'python object tags in yaml are refused',
    {'plugin.yaml': "!!python/object/apply:os.system ['true']\n", 'plugin.py': CODE},
    slug='yamlbomb',
)
must_refuse(
    'a yaml list instead of a mapping is refused',
    {'plugin.yaml': '- a\n- b\n', 'plugin.py': CODE},
    slug='yamllist',
)
must_refuse('files given as a list are refused', ['plugin.py'], slug='notamap')
must_refuse('a number as file content is refused', {'plugin.py': 42}, slug='nottext')
crowd = {f'n{i}.txt': 'x' for i in range(plugin_authoring.MAX_FILES + 1)}
must_refuse('more files than allowed are refused', crowd)
must_refuse('an unknown scope is refused', BOTH, slug='scoped', scope='system')
must_refuse('plugin.py cannot be removed', {}, remove=['plugin.py'])
check(
    'refused new plugins leave no folder behind',
    not any((USER_DIR / s).exists() for s in never_made),
)

outside = Path(tempfile.mkdtemp(prefix='naota-plugtool-outside-'))
for name, body in BOTH.items():
    (outside / name).write_text(body, encoding='utf-8')
try:
    os.symlink(outside, USER_DIR / 'linked', target_is_directory=True)
except (OSError, NotImplementedError):
    print('skip symlink checks (no symlink support)')
else:
    must_refuse(
        'a plugin folder that is a symlink is refused',
        {'plugin.py': CODE + '\n# x\n'},
        slug='linked',
    )
    check(
        'the symlink target is not written',
        '# x' not in (outside / 'plugin.py').read_text(encoding='utf-8'),
    )

# == other ways to write ==
made = write(slug='brain-only', scope='brain', files=renamed_tool('brain_calc'))
check(
    'scope=brain puts it under <brain>/plugins',
    bool(made.get('ok')) and Path(made['path']) == Path(BRAIN) / 'plugins' / 'brain-only',
    made,
)
info = entry('brain-only') or {}
check(
    'a brain plugin is listed as vault and is off',
    info.get('source') == 'vault' and info.get('enabled') is False,
)

made = write(slug='as-text', files=json.dumps(renamed_tool('text_calc')))
check(
    'files may arrive as a JSON string',
    made.get('ok') is True and made.get('enabled') is False,
    made,
)

made = write(slug='mismatch', files=variant('[vat_calc]', '[other_tool]'))
check(
    'a manifest naming a tool the code never registers is saved with a warning',
    bool(made.get('ok')) and any('other_tool' in w for w in made.get('warnings', [])),
    made,
)

# == deleting ==
plugins_host.set_enabled(SLUG, True, BRAIN)
text = raw('auto', op='delete', slug=SLUG)
check('an enabled plugin cannot be deleted', text.startswith('ERROR'), text)
plugins_host.set_enabled(SLUG, False, BRAIN)
gone = parsed('auto', op='delete', slug=SLUG)
check(
    'an off plugin made by the tool is deleted',
    bool(gone.get('ok')) and not HOME.exists() and entry(SLUG) is None,
    gone,
)
check('the deleted plugin is still in the backup folder', (BACKUP / 'plugin.py').is_file())

by_hand = USER_DIR / 'hand-made'
by_hand.mkdir(parents=True)
for name, body in renamed_tool('hand_tool').items():
    (by_hand / name).write_text(body, encoding='utf-8')
plugins_host.set_enabled('hand-made', False, BRAIN)
text = raw('auto', op='delete', slug='hand-made')
check(
    'a plugin the owner copied in by hand is not deleted',
    text.startswith('ERROR') and by_hand.is_dir(),
    text,
)
check(
    'a system plugin is not deleted',
    raw('auto', op='delete', slug='datetime-vn').startswith('ERROR'),
)

# == the hub: owner chat yes, bot no ==
saved_lazy = mcp_hub._lazy_on
mcp_hub._lazy_on = lambda n, chars: False
try:
    owner_routes = asyncio.run(
        mcp_hub.discover_all('full', vault_root=BRAIN, force_refresh=True)
    )[1]
    bot_routes = asyncio.run(
        mcp_hub.discover_all('full', vault_root=BRAIN, force_refresh=True, for_bot=True)
    )[1]
finally:
    mcp_hub._lazy_on = saved_lazy
check('the owner session gets naota_plugin from the hub', 'naota_plugin' in owner_routes)
check('a bot session does not', 'naota_plugin' not in bot_routes)

# == wording rules in the shipped files ==
plugin_dir = ROOT / 'system' / 'plugins' / 'naota-plugin'
for path in (SERVER / 'plugin_authoring.py', plugin_dir / 'plugin.py', plugin_dir / 'plugin.yaml'):
    body = path.read_text(encoding='utf-8')
    check(f'{path.name} has no em or en dash', not any(ch in body for ch in ('\u2014', '\u2013')))
guide = (ROOT / '.claude' / 'skills' / 'naota-builder' / 'SKILL.md').read_text(encoding='utf-8')
check(
    'the naota-builder skill shows naota_plugin with op=write',
    'naota_plugin' in guide and 'op=write' in guide,
)

print()
if failed:
    print(f'FAILED {len(failed)}: ' + '; '.join(failed))
    sys.exit(1)
print('PASS')
