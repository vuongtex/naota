"""The AI's search and edit tools never print the lines of a file that holds keys.

    python tests/run.py search_keeps_secrets
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, sys, tempfile  # noqa: E401
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-searchsecret-'))
brain, state = scratch / 'brain', scratch / 'brain' / 'state'
state.mkdir(parents=True)
os.environ['NAOTA_STATE_DIR'] = str(state)

import coding_files, mcp_hub  # noqa: E401,E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


KEY = 'sk-live-ONLYFORTEST'
(brain / 'shop').mkdir()
(brain / 'shop' / 'app.py').write_text('API_KEY = read_env()\n', encoding='utf-8')
(brain / 'shop' / '.env').write_text(f'A=1\nAPI_KEY={KEY}\nB={KEY}2\n', encoding='utf-8')
(brain / 'shop' / 'prod.env').write_text(f'API_KEY={KEY}\n', encoding='utf-8')
(brain / 'shop' / '.env.example').write_text('API_KEY=your-key\n', encoding='utf-8')
(brain / 'environment.md').write_text('API_KEY is a name\n', encoding='utf-8')
(state / 'settings.json').write_text(f'{{"API_KEY": "{KEY}"}}', encoding='utf-8')
(state / '.api_tokens.json').write_text(f'{{"API_KEY": "{KEY}"}}', encoding='utf-8')

tools, routes = mcp_hub._builtin_tools('full', str(brain))


def call(tool, **args):
    return asyncio.run(routes[tool]['call'](args))


answer = call('naota_search_files', pattern='API_KEY')
check('a folder search prints no key', KEY not in answer)
check('ordinary files are still found', 'shop/app.py:1:' in answer and 'environment.md:1:' in answer)
check('the sample env file is still found', '.env.example:1:' in answer)
check('the files left out are named', 'shop/.env' in answer and 'prod.env' in answer)

ALIKE = ('.envrc', '.env~', '.env-prod', '.env_backup', '.ENV.old', 'env.local', '.env (bản 2).txt')
for name in ALIKE:
    (brain / 'giong').mkdir(exist_ok=True)
    (brain / 'giong' / name).write_text(f'API_KEY={KEY}\n', encoding='utf-8')
(brain / 'giong' / '.env-sample').write_text('API_KEY=your-key\n', encoding='utf-8')
(brain / 'giong' / 'env-test-notes.md').write_text('API_KEY is a name\n', encoding='utf-8')
import secret_guard  # noqa: E402

found = call('naota_search_files', pattern='API_KEY', path='giong')
check('files named close to .env print no key', KEY not in found)
check('samples and notes with env in the name are still found', '.env-sample:1:' in found and 'env-test-notes.md:1:' in found)
check('names close to .env count as env files', all(secret_guard.is_env_file(name) for name in ALIKE))
ordinary = ('.env.example', '.env-sample', 'environment.md', 'env.py', 'envelope.md', '.environment', 'my.envoy.yaml')
check('ordinary names do not', not any(secret_guard.is_env_file(name) for name in ordinary))
check('a search in the env file prints no key', KEY not in call('naota_search_files', pattern='KEY', path='shop/.env'))
check('env files are still found by name', 'shop/.env' in call('naota_search_files', pattern='*.env', target='files'))
check('a clean search carries no note', 'bí mật' not in call('naota_search_files', pattern='read_env', path='shop/app.py'))
direct = call('naota_search_files', pattern='KEY', path='state/settings.json')
check("a search in Naota's own secret file is refused", KEY not in direct and 'CHẶN' in direct)

done = call('naota_edit_file', path='shop/.env', old_string='A=1', new_string='A=2')
check('an env file can be edited', (brain / 'shop' / '.env').read_text(encoding='utf-8').startswith('A=2\n'))
check('the report of that edit prints no neighbouring key', KEY not in done and done.startswith('Đã sửa'))
missed = call('naota_edit_file', path='shop/.env', old_string='API_KEY=wrong', new_string='API_KEY=x')
check('a missed edit prints no key either', missed.startswith('ERROR') and KEY not in missed)
before = (state / 'settings.json').read_text(encoding='utf-8')
for tool, args in (
    ('naota_edit_file', dict(old_string='API_KEY', new_string='X')),
    ('naota_write_file', dict(content='{}')),
):
    reply = call(tool, path='state/settings.json', **args)
    check(f'{tool} is refused on a secret file', 'CHẶN' in reply and KEY not in reply)
check('and that file is unchanged', (state / 'settings.json').read_text(encoding='utf-8') == before)

# ripgrep prints `path NUL number:text`; it may not be installed here, so its output is fed in.
printed = '\n'.join(
    [f'./shop/.env\x002:API_KEY={KEY}', f'./shop/.env\x003-B={KEY}', '--', './shop/a:b.py\x001:x = API_KEY', './shop/a:b.py\x002-y']
)
rows = coding_files._rg_rows(printed, lambda rel: rel.endswith('.env')) if hasattr(coding_files, '_rg_rows') else [KEY]
check('ripgrep results drop the same files', not any(KEY in row for row in rows))
check('and keep path, number and text apart', rows[-2:] == ['shop/a:b.py:1:x = API_KEY', 'shop/a:b.py-2-y'])

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
