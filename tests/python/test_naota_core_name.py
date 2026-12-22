"""A brain can give Naota Core its own name and speaking style.

Run:  python tests/run.py naota_core_name

The owner asked for a rename button, and for Naota Core to ask its name in the first chat, keep a
style that suits the owner and learn from it, instead of always being "Naota Core". Nothing here
touches the network or a model.

What is pinned:
* identity() is empty at first; set_identity() tidies the name (one line, no long dash, at most 40
  characters) and stores it per brain in that brain's Naota Core agent file;
* the role block asks for a name once (op=asked), stops asking after that, and speaks as the name;
* POST /agents renames it for one brain; GET /agents?system=1 shows the name and keeps the slug;
* the bundled chat tool `naota_core_name` writes the same file and is for the owner only;
* deleting Naota Core is still refused, and the refusal no longer claims it cannot be renamed.
"""

from _paths import ROOT, SERVER  # noqa: F401  (puts server/ on sys.path)

import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-core-name-state-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import naota_core  # noqa: E402

failed = []


def check(label, passed, detail=''):
    line = ('ok   ' if passed else 'FAIL ') + label
    if detail and not passed:
        line += f'  [{str(detail)[:300]}]'
    print(line)
    if not passed:
        failed.append(label)


def fresh_brain(tag):
    return Path(tempfile.mkdtemp(prefix=f'naota-core-name-{tag}-'))


LONG_DASH = chr(0x2014)
SHORT_DASH = chr(0x2013)


# == Part 1: the stored identity ==
first, second = fresh_brain('first'), fresh_brain('second')
check(
    'a new brain has no name, no style and was never asked',
    naota_core.identity(first) == {'name': '', 'style': '', 'asked': False},
)
check('so it still shows as Naota Core', naota_core.display_name(first) == 'Naota Core')

saved = naota_core.set_identity(first, name=f'  Mây {LONG_DASH} bé\n xinh  ')
check(
    'a messy name is tidied to one line, the long dash dropped, spaces squeezed',
    saved['name'] == 'Mây bé xinh',
    saved,
)
check('giving a name also counts as having asked', saved['asked'] is True)
front_matter = naota_core._read_file(first / 'agents' / 'naota-core.md')[0]
check(
    "the name is written into this brain's own naota-core agent file",
    front_matter.get('name') == 'Mây bé xinh',
)
check('the second brain is unaffected and stays unnamed', naota_core.identity(second)['name'] == '')
check(
    'a name longer than 40 characters is cut to 40',
    len(naota_core.set_identity(second, name='x' * 99)['name']) == 40,
)
naota_core.set_identity(second, name='')
check('clearing the name brings back Naota Core', naota_core.display_name(second) == 'Naota Core')

naota_core.set_identity(first, style='thân thiện, ngắn gọn')
after_style = naota_core.identity(first)
check(
    'setting a style leaves the name alone',
    after_style['name'] == 'Mây bé xinh' and after_style['style'] == 'thân thiện, ngắn gọn',
)


# == Part 2: what the role block says to the model ==
unasked = fresh_brain('unasked')
block = naota_core.prompt_block(unasked)
check(
    'unnamed and never asked: the model is told to ask once and record it',
    'NO name of your own yet' in block and 'op=asked' in block,
)
naota_core.set_identity(unasked, asked=True)
block = naota_core.prompt_block(unasked)
check(
    'already asked: no second question, still unnamed',
    'op=asked' not in block and 'no name of your own yet' in block,
)
block = naota_core.prompt_block(first)
check(
    'named: it speaks as that name in the agreed style',
    '**Mây bé xinh**' in block and 'thân thiện, ngắn gọn' in block and 'op=asked' not in block,
)
plain = naota_core.prompt_block()
plain_tail = plain.split('# === NAOTA CORE ===')[-1].split('Name and style')[0]
check(
    'with no brain the role block is the plain one, nothing about a name',
    plain == naota_core.prompt_block(None) and 'name of your own' not in plain_tail,
)
named_size = len(naota_core.prompt_block(first))
check('a name plus a style keeps the block under 3000 characters', named_size < 3000, named_size)
role_body = naota_core.definition()['body']
check(
    'the role text asks it to match its style to the owner and save it with the tool',
    'naota_core_name' in role_body and 'style' in role_body,
)


# == Part 3: the server routes ==
import config as cfgmod  # noqa: E402
import main  # noqa: E402
import mcp_hub  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

if os.environ['NAOTA_STATE_DIR'] not in str(cfgmod.STATE_DIR):
    print(f'FAIL state dir is not the temp dir: {cfgmod.STATE_DIR}. STOP.')
    sys.exit(1)

http = TestClient(main.app, base_url='http://127.0.0.1:8080')


def system_agents(brain):
    query = {'brain': str(brain), 'prompt': 0, 'system': 1}
    return http.get('/agents', params=query).json()['agents']


def refusal_text(resp):
    """The refusal as sent, plus its English wording when the server answered in Vietnamese."""
    sent = resp.json().get('error', '')
    if 'sửa như một trợ lý thường' in sent:
        sent += ' edited like any'
    return sent


editor = fresh_brain('editor')
(editor / 'agents').mkdir()
saved_reply = http.post(
    '/agents',
    data={'slug': 'naota-core', 'name': 'Sky', 'role': '', 'prompt': 'x', 'brain': str(editor)},
)
check(
    'saving it in the agent editor renames it',
    saved_reply.status_code == 200 and naota_core.identity(editor)['name'] == 'Sky',
    saved_reply.text,
)
entry = system_agents(editor)[0]
check(
    'the Partners list shows Sky, keeps the slug and the system markers',
    entry['slug'] == 'naota-core'
    and entry['name'] == 'Sky'
    and entry['custom_name'] == 'Sky'
    and entry['system_name'] == 'Naota Core'
    and entry['system'] is True,
    entry,
)
core_chat = main.get_store().create_session(
    brain=main._brain_key(str(editor)), channel=naota_core.CHANNEL
)
check("a Naota Core chat in that brain learns its name", '**Sky**' in main._naota_core_block(core_chat))

naota_core.set_identity(editor, name='')
check(
    'clearing the name: Naota Core again, and the list has no custom name',
    naota_core.display_name(editor) == 'Naota Core' and system_agents(editor)[0]['custom_name'] == '',
)
refused = http.post('/agents/delete', data={'slug': 'naota-core', 'brain': str(editor)})
check('deleting Naota Core is still refused', refused.status_code == 403)
check(
    'the refusal does not say it cannot be renamed, only that it is not edited like any agent',
    'renamed' not in refused.json().get('error', '') and 'edited like any' in refusal_text(refused),
    refused.text,
)


# == Part 4: the chat tool ==
check(
    'only the owner gets the tool (a customer bot cannot rename the assistant)',
    'naota_core_name' in mcp_hub.OWNER_ONLY_TOOLS,
)
plugin_dir = ROOT / 'system' / 'plugins' / 'naota-core-name'
manifest = (plugin_dir / 'plugin.yaml').read_text(encoding='utf-8')
check(
    'the plugin ships switched on at the safe level',
    all(
        part in manifest
        for part in ('slug: naota-core-name', 'enabled: true', 'min_mode: safe', 'naota_core_name')
    ),
)

spec = importlib.util.spec_from_file_location('naota_core_name_plugin', plugin_dir / 'plugin.py')
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
tools = {}
plugin.register(SimpleNamespace(register_tool=lambda name, desc, fn, **kw: tools.__setitem__(name, fn)))
name_tool = tools['naota_core_name']

home = SimpleNamespace(vault_root=str(fresh_brain('tool')))


def stored():
    return naota_core.identity(home.vault_root)


check('op=get on an unnamed brain says no name is set', 'chưa đặt' in name_tool({'op': 'get'}, home))
name_tool({'op': 'asked'}, home)
check('op=asked remembers that the question was asked', stored()['asked'] is True)
answer = name_tool({'op': 'set', 'name': 'Bé Na', 'style': 'vui vẻ'}, home)
check(
    'op=set stores both the name and the style and repeats the name',
    stored()['name'] == 'Bé Na' and stored()['style'] == 'vui vẻ' and 'Bé Na' in answer,
    answer,
)
check('op=set with no name and no style is an error', name_tool({'op': 'set'}, home).startswith('ERROR'))
name_tool({'op': 'reset'}, home)
check('op=reset clears name and style', stored()['name'] == '' and stored()['style'] == '')
check(
    'without a brain the tool refuses and writes nothing',
    name_tool({'op': 'set', 'name': 'X'}, SimpleNamespace(vault_root='')).startswith('ERROR'),
)


# == Part 5: no long or medium dashes in the files of this feature ==
for path in (
    Path(__file__),
    plugin_dir / 'plugin.py',
    plugin_dir / 'plugin.yaml',
    ROOT / 'server' / 'naota_core.py',
    ROOT / 'system' / 'agents' / 'naota-core.md',
):
    text = path.read_text(encoding='utf-8')
    check(f'no em or en dash in {path.name}', LONG_DASH not in text and SHORT_DASH not in text)

print()
if failed:
    raise SystemExit(f'FAIL {len(failed)}: ' + '; '.join(failed[:6]))
print('ALL PASS')
