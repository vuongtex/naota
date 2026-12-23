"""GitHub in chat, wired into the app: the web addresses, the turn hook, the tool, teams of parts working together.

    python tests/run.py github_wiring      (offline: a local fake GitHub with bare repositories; needs git and a shell)

The parts have their own tests (test_github_account, _repos, _checks, _guard, _work, _review). This one goes through
main.py as a browser, a chat turn and the AI tool do.
"""
import _paths  # noqa: F401
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

STATE = Path(tempfile.mkdtemp(prefix='naota-ghw-'))
BRAIN = Path(tempfile.mkdtemp(prefix='naota-ghwb-'))
os.environ.update(NAOTA_STATE_DIR=str(STATE), NAOTA_ADMIN_PASSWORD='')
for name in ('NAOTA_BACKUP_TOKEN', 'NAOTA_GITHUB_CLIENT_ID'):
    os.environ.pop(name, None)

from _fake_github import FakeGitHub, GOOD_TOKEN, git  # noqa: E402

gh = FakeGitHub()
os.environ['NAOTA_GITHUB_API'] = gh.url

# What NAOTA 1.177.0 itself wrote (run on this fake): the tables of the job ledger with their NOT NULL columns.
OLD_LEDGER = (_paths.ROOT / 'tests/fixtures/github_ledger_1_177.sql').read_text(encoding='utf-8') + """
INSERT INTO queue VALUES (1,'old-chat','Việc sau','waiting',1798038488.8,0.0);
INSERT INTO steps VALUES ('notify:pushed:old-chat:acme/old:3d60afbe6df17fa27f98ea84d9d1d514aa894717',1798038488.8,'');
INSERT INTO metrics (sid, full_name, engine, model, first_push_green, fix_rounds, seconds, outcome, at)
  VALUES ('m','acme/old','codex','gpt',1,0,120.0,'merged',1798038488.8);
INSERT INTO work VALUES ('old-chat','acme/old','%(brain)s','naota/viec-old-chat-oldcha','','main',
  '3d60afbe6df17fa27f98ea84d9d1d514aa894717',1798038488.8,1,'https://github.com/acme/old/pull/1','PR_1','done','green',
  'ready','',0,0,'[]','{"diff_lines": 1, "too_big": false, "skipped": []}','[]','','','Việc cũ','codex','gpt','',
  1798038487.9,1798038488.8);
"""
with sqlite3.connect(STATE / 'github_work.db') as old:
    old.executescript(OLD_LEDGER % {'brain': str(BRAIN).replace("'", "''")})
old.close()

import main  # noqa: E402
import coding_store, config, github_app, github_repos, security_log  # noqa: E401,E402
from fastapi.testclient import TestClient  # noqa: E402

main.cfgmod.gate_active = lambda: False
web = TestClient(main.app, base_url='http://127.0.0.1')          # no `with`: the follower is driven by hand below
HEAD = {'origin': 'http://127.0.0.1'}
B = str(BRAIN)
failures, told, turns = [], [], []


def check(label, passed, seen=None):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed or seen is None else f'  [{str(seen)[:900]}]'))
    if not passed:
        failures.append(label)


async def _notify_owner(chat, text, **more):
    told.append((chat, text, more.get('quiet')))
    return True, ''


main._notify_owner = _notify_owner


def opener(sid):
    async def start(text, _delay):
        turns.append((sid, text))
    return start


def get(path, **query):
    return web.get(path, params=query, headers=HEAD).json()


def post(path, **form):
    reply = web.post(path, data=form, headers=HEAD)
    return {'http': reply.status_code, **reply.json()}


hub = github_repos.hub()


def run(*jobs):
    async def go():
        for job in jobs:
            await job
        await hub.jobs.settle()
        for _ in range(3):
            await asyncio.sleep(0)
    asyncio.run(go())


def follow(times=1):
    for _ in range(times):
        hub.jobs._due.clear()
        run(hub.jobs.tick())


def chat(sid, brain=B):
    main._NOI_TIEP_WEB[sid] = opener(sid)
    main.get_store().create_session(brain=brain, title='Sửa trang chủ', session_id=sid)


def row(sid, repo):
    return next((w for w in get(f'/github/session/{sid}', brain=B)['work'] if w['full_name'] == repo), {})


def edit(sid, repo, name, text, ask='Đổi màu nút Mua ngay'):
    import github_work

    tree = next(r['worktree'] for r in get(f'/github/session/{sid}', brain=B)['repos'] if r['full_name'] == repo)
    Path(tree, name).write_text(text, encoding='utf-8')
    run(github_work.after_turn(sid, B, ask))
    return row(sid, repo)


def green(sha):
    gh.set_checks(sha, [('test', 'completed', 'success')])


def sent(needle, sid=''):
    return [t for t in told if needle in t[1] and (not sid or t[0] == f'web:{sid}')]


# ---- 1. the account, with the security log
check('nothing is connected at first', get('/github/status')['connected'] is False)
reply = post('/github/connect', token='ghp_wrong')
check('a wrong token is refused with a sentence', reply['http'] == 400 and reply['error'] and not reply['ok'], reply)
reply = post('/github/connect', token=GOOD_TOKEN)
check('a good token connects', reply['ok'] and reply['login'] == 'tester' and reply['source'] == 'own', reply)
check('the token is nowhere in the answer', GOOD_TOKEN not in json.dumps(reply))
check('nor in clear on disk', GOOD_TOKEN not in (STATE / 'settings.json').read_text(encoding='utf-8'))
events = [e for e in security_log.log.recent(20) if e['event'].startswith('github_')]
check('the security log says who connected', len(events) == 1 and events[0]['event'] == 'github_connected'
      and 'tester' in events[0]['detail'] and events[0].get('ua') and GOOD_TOKEN not in json.dumps(events), events)
check('git has its own two addresses', get('/github/git')['has_git'] is True)

# ---- 2. what the older version left behind
old = get('/github/session/old-chat', brain=B)
check('a job of the older version shows', old['work'] and old['work'][0]['branch'] == 'naota/viec-old-chat-oldcha', old)
check('with its icon', old['icon']['state'] == 'ready', old['icon'])
check('and its lined up job', old['queue'] == [{'id': 1, 'text': 'Việc sau'}], old['queue'])
reply = post('/github/session/old-chat/next', cancel=1)
check('that job can be dropped', reply['ok'] and reply['queue'] == [], reply)
check('old numbers still count', get('/github/local/metrics', full_name='acme/old')['rows'][0]['jobs'] == 1)

# ---- 3. repositories of a chat
gh.add_repo('acme/app', files={'README.md': 'x\n', 'a.txt': 'one\n'})
gh.add_repo('acme/lib')
gh.add_branch('acme/app', 'dev')
listed = get('/github/repos', brain=B, q='ACME')
check('the account list can be searched', {i['full_name'] for i in listed['items']} == {'acme/app', 'acme/lib'}, listed)
chat('one')
reply = post('/github/session/one/repos', brain=B, add='acme/app')
check('a repository joins a chat', reply['ok'] and reply['repos'][0]['full_name'] == 'acme/app', reply)
tree = Path(reply['repos'][0]['worktree'])
check('with its own folder outside the brain', (tree / 'a.txt').is_file() and BRAIN not in tree.parents)
check('the chat works in that folder', Path(coding_store.cwd_cua_phien('one')) == tree)
reply = post('/github/session/one/repos', brain=B, add='acme/lib')
check('a second one keeps the first', [r['full_name'] for r in reply['repos']] == ['acme/app', 'acme/lib'], reply)
branches = get('/github/branches', full_name='acme/app')
check('branches, default first', branches['default'] == 'main' and branches['items'] == ['main', 'dev'], branches)
reply = post('/github/session/one/base', brain=B, full_name='acme/lib', branch='nope')
check('an unknown branch is refused', reply['http'] == 400 and reply['error'], reply)
(tree / 'draft.txt').write_text('unsaved', encoding='utf-8')
reply = post('/github/session/one/detach', brain=B, full_name='acme/app')
check('unsaved work is asked about', reply.get('code') == 'work_at_risk' and reply['risk'] == 'dirty' and reply['count'] == 1
      and reply['full_name'] == 'acme/app', reply)
(tree / 'draft.txt').unlink()
reply = post('/github/session/one/detach', brain=B, full_name='acme/lib')
check('a clean one leaves', reply['ok'] and [r['full_name'] for r in get('/github/session/one', brain=B)['repos']] == ['acme/app'])
text = main._coding_prompt_block({'id': 'one', 'channel': 'web'}, B) if hasattr(main, '_coding_prompt_block') else \
    github_repos.prompt_block('one', B)
check('the AI is told folder and branch', str(tree) in text and 'naota/one' in text, text)

# ---- 4. turn, push, pull request, CI, merge, next job
post('/github/local/checks', brain=B, full_name='acme/app', commands='')
check('an empty command list is a choice', get('/github/local/checks', brain=B, full_name='acme/app')['custom'] is True)
job = edit('one', 'acme/app', 'a.txt', 'two\n')
check('a turn that changed code opens a draft pull request', job.get('pr_number') and gh.pulls['acme/app'][0]['draft'], job)
check('the ledger of the older version takes the new job', job.get('ci') == 'pending' and job['exec'] == 'done', job)
check('the owner hears of it once', len(sent(job['branch'], 'one')) == 1, told)
author = git(['log', '-1', '--format=%an|%ae', job['head_sha']], gh.repos['acme/app']['bare']).stdout.strip()
check('committed as the connected account', author == 'tester|4242+tester@users.noreply.github.com', author)
icons = get('/github/icons', sids='one,ghost')['icons']
check('the chat list gets an icon', set(icons) == {'one'} and icons['one']['state'] == 'working', icons)
reply = post('/github/session/one/next', text='Thêm trang đăng ký')
check('a next job is lined up', reply['ok'] and reply['queue'][0]['text'] == 'Thêm trang đăng ký', reply)
reply = post('/github/local/remove', brain=B, full_name='acme/app')
check('a repository in use is not removed', reply['http'] == 400 and reply.get('code') == 'work_at_risk', reply)
green(job['head_sha'])
follow(2)
job = row('one', 'acme/app')
check('green CI merges', job['integ'] == 'merged' and gh.pulls['acme/app'][0]['merged'], (job, told[-3:]))
check('the next job waits for the base branch', turns == [], turns)
green(git(['rev-parse', 'main'], gh.repos['acme/app']['bare']).stdout.strip())
follow(2)
check('then starts once, in the words given', len(turns) == 1 and 'Thêm trang đăng ký' in turns[0][1]
      and turns[0][1].startswith('[Naota GitHub]'), turns)
job = edit('one', 'acme/app', 'b.txt', 'later\n', ask='Việc nữa')
check('later work gets its own pull request', job['pr_number'] == 2 and job['integ'] == 'pr_open', job)

# ---- 5. red CI, then a person decides
gh.set_checks(job['head_sha'], [('test', 'completed', 'failure', 501)])
gh.logs[501] = f'AssertionError: 1 != 2 with {GOOD_TOKEN}\n'
turns.clear()
follow(3)
check('red CI opens one fix turn with the log', len(turns) == 1 and 'AssertionError' in turns[0][1], turns)
check('no token inside it', all(GOOD_TOKEN not in t[1] for t in turns + told))
post('/github/local/automerge', brain=B, full_name='acme/app', on=0)
job = edit('one', 'acme/app', 'b.txt', 'fixed\n', ask=turns[0][1])
check('the fix goes to the same pull request', job['pr_number'] == 2 and job['fix_rounds'] == 1, job)
green(job['head_sha'])
follow(2)
job = row('one', 'acme/app')
check('switched off, it waits for a person', job['integ'] == 'ready' and not gh.pulls['acme/app'][1]['merged'], job)
reply = post('/github/session/one/merge', full_name='acme/app')
check('the button merges', reply['ok'] and reply['row']['integ'] == 'merged', reply)

# ---- 6. a push GitHub refuses is owed, and goes through later
chat('owed')
post('/github/session/owed/repos', brain=B, add='acme/lib')
post('/github/local/checks', brain=B, full_name='acme/lib', commands='')
post('/github/disconnect')
job = edit('owed', 'acme/lib', 'x.txt', '1\n')
check('signed out: stuck, with the reason and the debt', job['exec'] == 'stuck' and job['gate']['ship_failed']['kind'] == 'auth', job)
post('/github/connect', token=GOOD_TOKEN)
follow(1)
job = row('owed', 'acme/lib')
check('signed in again: pushed by itself', job['pr_number'] and job['exec'] == 'done' and 'ship_failed' not in job['gate'], job)

# ---- 7. the tool of the AI
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location('gh_plugin', _paths.ROOT / 'system/plugins/naota-github/plugin.py')
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
tools = {}
plugin.register(SimpleNamespace(register_tool=lambda name, about, call, **more: tools.update({name: (about, call, more)})))
about, call, more = tools['naota_github']
check('one tool, at the level it had', list(tools) == ['naota_github'] and more['min_mode'] == 'safe')


def ask(**args):
    return asyncio.run(call(args, SimpleNamespace(vault_root=B)))


check('status names repository and pull request', 'acme/lib' in ask(op='status', chat_id='web:owed'), ask(op='status', chat_id='web:owed'))
check('outside a web chat it says how', 'web:' in ask(op='status'), ask(op='status'))
other = Path(tempfile.mkdtemp(prefix='naota-ghwc-'))
stolen = asyncio.run(call({'op': 'status', 'chat_id': 'web:owed'}, SimpleNamespace(vault_root=str(other))))
check('a call from another brain gets nothing of this chat', 'acme/lib' not in stolen, stolen)
ask(op='next', chat_id='web:owed', text='Việc từ trợ lý')
waiting = get('/github/session/owed', brain=B)['queue']
check('next lines a job up', [q['text'] for q in waiting] == ['Việc từ trợ lý'], waiting)
ask(op='cancel', chat_id='web:owed', id=waiting[0]['id'])
check('cancel drops it', get('/github/session/owed', brain=B)['queue'] == [])

# ---- 8. cross review through the model cards
cards = [{'provider': 'groq', 'label': 'groq', 'model': 'm1', 'effort': 'off', 'usable': True, 'why': '', 'limited': False,
          'toolless': True, 'background': False}]
asked = []


async def answer(prompt, engine, model, effort, folder):
    asked.append((prompt, engine, model))
    return json.dumps({'findings': [{'file': 'x.txt', 'line': 1, 'problem': 'sai số', 'scenario': 'mở trang'}]})


hub.reviewer._cards, hub.reviewer._ask = (lambda: cards), answer
check('the card is offered', get('/github/reviewers')['items'] == [{'provider': 'groq', 'label': 'groq (m1)'}])
started = {}


async def review():
    started.update(await hub.reviewer.start('owed', 'acme/lib', 'groq'))
    while hub.reviewer._running:
        await asyncio.sleep(0.02)
run(review())
job = row('owed', 'acme/lib')
check('findings show and hold the merge', started['reviewer'] == 'groq (m1)' and job['review_open'][0]['problem'] == 'sai số', job)
check('the change is quoted, the token is not', '+1' in asked[0][0] and GOOD_TOKEN not in asked[0][0])
green(job['head_sha'])
follow(2)
check('still held when green', row('owed', 'acme/lib')['integ'] != 'merged')
reply = post('/github/session/owed/review/skip', full_name='acme/lib')
check('skip merges it', reply['ok'] and reply['row']['integ'] == 'merged', reply)

# which cards the app offers, and what it does when an engine keeps its tools
import aux_engine  # noqa: E402

kept_calls = (config.read_settings, aux_engine.availability, aux_engine._co_binary, main._route_ready)
CLIS, resting = ('openai-oauth', 'grok-cli', 'antigravity-cli'), {'gemini'}
config.read_settings = lambda: {'model': {
    'order': ['anthropic-cli', *CLIS, 'gemini', 'deepseek', 'groq'],
    'auxiliary': {'provider': 'groq', 'model': 'openai/gpt-oss-120b', 'reasoning': 'high'},
    'profiles': {'deepseek': {'model': 'deepseek-v4-pro', 'reasoning': 'medium'}, 'groq': {'model': 'qwen3-32b'}}}}
aux_engine.availability = lambda spec, settings=None: (True, '')
aux_engine._co_binary = lambda provider: ''
main._route_ready = lambda cards, provider: provider not in resting
try:
    offered = {c['provider']: c for c in github_app.HostApp.model_cards()}
finally:
    config.read_settings, aux_engine.availability, aux_engine._co_binary, main._route_ready = kept_calls
check('engines with native tools never count as toolless', all(not offered[c]['toolless'] for c in CLIS), offered)
check('the background card reviews with the background model', offered['groq']['model'] == 'openai/gpt-oss-120b'
      and offered['groq']['effort'] == 'high' and offered['groq']['background'] and next(iter(offered)) == 'groq')
check('another card with its own', offered['deepseek']['model'] == 'deepseek-v4-pro' and offered['deepseek']['usable'])
check('a card out of quota is marked', offered['gemini']['limited'] and not offered['deepseek']['limited'])
check('Claude without its program is not usable', not offered['anthropic-cli']['usable'])


class Tooled:
    async def query(self, prompt):
        yield {'type': 'final', 'content': 'must never run'}


built = aux_engine.swap
main._reply_policy_sandbox_engine, sandbox = (lambda *a, **k: Tooled()), main._reply_policy_sandbox_engine
aux_engine.swap = lambda *a, **k: Tooled()
try:
    said = asyncio.run(github_app.HostApp.ask_model('x', 'openai-oauth', 'gpt', 'off', ''))
except RuntimeError:
    said = 'refused'
finally:
    aux_engine.swap, main._reply_policy_sandbox_engine = built, sandbox
check('an engine that keeps its tools is refused, not asked', said == 'refused', said)
os.environ.update(DATABASE_URL='postgres://u:p@h/d', GITHUB_PAT='x', MYSQL_PWD='x', SENTRY_DSN='https://a@b/1', LINK='https://u:p@h/')
clean = github_app.HostApp.clean_env(dict(os.environ))
check('no password under an odd name reaches git or the checks',
      not {'DATABASE_URL', 'GITHUB_PAT', 'MYSQL_PWD', 'SENTRY_DSN', 'LINK'} & set(clean) and 'PATH' in {k.upper() for k in clean})

# ---- 9. leaving
kept = Path(get('/github/session/owed', brain=B)['repos'][0]['worktree'])
(kept / 'keep.txt').write_text('work', encoding='utf-8')
github_repos.forget_session('owed')
check('a deleted chat keeps a folder that holds work', (kept / 'keep.txt').is_file())
check('its jobs are gone', get('/github/session/owed', brain=B)['work'] == [])
clean = Path(get('/github/session/one', brain=B)['repos'][0]['worktree'])
github_repos.forget_session('one')
check('and drops a clean one', not clean.exists() and coding_store.thu_muc_cua_phien('one') == [])

asyncio.run(github_repos.close())
gh.close()
print('\n' + (f'FAIL {len(failures)}: ' + '; '.join(failures) if failures else 'ALL PASS'))
sys.exit(1 if failures else 0)
