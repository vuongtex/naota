"""Attachments, the sign-in brake and the assistant of the staff groups, through the real routes.

    python tests/run.py people_api      (no network, no engine: the model is a stand-in that keeps its prompt)"""

from _paths import ROOT  # noqa: E402,F401
import os
import tempfile
import time
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-people-api-')
os.environ.pop('NAOTA_NO_REAL_JUDGE_ENGINE', None)

from anyio.from_thread import start_blocking_portal  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
import config as c  # noqa: E402
import main  # noqa: E402
import people_ai as ai  # noqa: E402
import people_api as api  # noqa: E402
import people_store as store  # noqa: E402

failures = []


def check(label, passed, detail=''):
    print(f'{"ok  " if passed else "FAIL"} {label}{f"  [{detail}]" if detail and not passed else ""}')
    if not passed:
        failures.append(label)


def browser(**cookies):
    return TestClient(main.app, base_url='http://localhost:7777', cookies=cookies)


settings = c.read_settings()
digest, salt = c.hash_password('matkhauchu1')
settings['auth'] = {'username': 'sep', 'password_hash': digest, 'salt': salt}
c.write_settings(settings)

# One event loop for all requests, so background answers finish. Not `with TestClient(...)`: that would run the
# app's whole startup (listeners, update checks).
with start_blocking_portal() as portal:
    owner = browser(naota_session=c.new_session())
    owner.portal = portal
    P, S = '/people/api', '/staff/api'

    def join(name):
        made = owner.post(P + '/users', json={'name': name}).json()
        tc = browser()
        tc.portal = portal
        path = S + '/link/' + made['link']['token']
        assert tc.get(path).json()['state'] == 'open'
        assert tc.post(path, json={'password': 'matkhau123'}).status_code == 200
        return tc, made['id']

    (lan, lan_id), (minh, minh_id) = join('Lan'), join('Minh')
    group = owner.post(P + '/groups', json={'name': 'Kho', 'users': [lan_id]}).json()['id']
    G = f'{S}/groups/{group}'

    # ---- Attachments
    png = b'\x89PNG\r\n\x1a\n' + b'0' * 40
    sent = lan.post(G + '/messages', data={'text': 'xem'}, files=[
        ('files', ('anh.png', png, 'image/png')), ('files', ('..\\..\\x.html', b'<script>1</script>', 'text/html'))])
    files = lan.get(G + '/messages').json()['messages'][-1]['files']
    check('files are attached', sent.status_code == 200 and [f['name'] for f in files] == ['anh.png', 'x.html'], sent.text)
    page = lan.get(f"{S}/files/{files[1]['id']}")
    check('a page sent as a file cannot run here', page.headers['content-disposition'].startswith('attachment')
          and page.headers['content-type'] == 'application/octet-stream' and 'sandbox' in page.headers['content-security-policy']
          and page.headers['x-content-type-options'] == 'nosniff')
    check('a picture shows', lan.get(f"{S}/files/{files[0]['id']}").headers['content-type'] == 'image/png')
    check('an outsider cannot open a file', minh.get(f"{S}/files/{files[0]['id']}").status_code == 404)
    owner.post(f'{P}/groups/{group}/members', json={'user_id': minh_id})
    check('nor a newcomer, when it is older than them', minh.get(f"{S}/files/{files[0]['id']}").status_code == 404)
    before = len(list(store.files_dir().iterdir()))
    kept, api.FILE_MAX = api.FILE_MAX, 10
    check('a file too large is refused and leaves nothing', lan.post(G + '/messages', files=[('files', ('a.bin', b'1' * 11, ''))]).status_code == 413
          and len(list(store.files_dir().iterdir())) == before)
    api.FILE_MAX = kept
    last = lan.get(G + '/messages').json()['messages']
    lan.delete(f"{G}/messages/{next(m['id'] for m in last if m['files'])}")
    check('taking a message back takes its files', lan.get(f"{S}/files/{files[0]['id']}").status_code == 404
          and not (store.files_dir() / files[0]['id']).exists())

    # ---- The assistant
    brain = Path(tempfile.mkdtemp(prefix='naota-people-brain-'))
    for name, text in (('Tài liệu/gia.md', 'Giá áo thun là 120 nghìn'), ('Tài liệu/.an/bi-mat.md', 'áo thun bí mật ẩn'),
                       ('memory/facts/luong.md', 'áo thun lương chủ'), ('Tài liệu/memory/x.md', 'áo thun trí nhớ'),
                       ('Tài liệu/CLAUDE.md', 'áo thun luật riêng'), ('Riêng/no.md', 'áo thun nợ')):
        (brain / name).parent.mkdir(parents=True, exist_ok=True)
        (brain / name).write_text(text, encoding='utf-8')
    # A link to the owner's memory inside the picked folder: a junction on Windows, a symlink elsewhere.
    if os.name == 'nt':
        import subprocess
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(brain / 'Tài liệu' / 'nối'), str(brain / 'memory')],
                       capture_output=True, creationflags=0x08000000)
    else:
        (brain / 'Tài liệu' / 'nối').symlink_to(brain / 'memory', target_is_directory=True)
    check('the link is there', (brain / 'Tài liệu' / 'nối' / 'facts' / 'luong.md').is_file())
    real = ai._wiring['deps']
    cards = {'providers': [{'provider': p, 'name': p, 'models': ['m1']} for p in
                           ('anthropic-cli', 'openrouter', 'grok-cli', 'antigravity-cli', 'openai-oauth')]}
    ai.configure(real._replace(models=lambda: cards, brain_roots=lambda: [brain]))
    prompts = []

    class Engine:
        def is_available(self):
            return True

        async def query(self, prompt):
            prompts.append(prompt)
            yield {'type': 'final', 'content': 'Áo thun 120 nghìn \u2014 nhé'}

    real_engine, ai._engine = ai._engine, lambda choice: Engine()
    view = owner.get(P + '/ai').json()
    check('off at first, tool-less models only', view['on'] is False and [m['id'] for m in view['choices']] == ['anthropic-cli|m1', 'openrouter|m1'], view)
    check('only document folders are offered', [f['name'].split(' / ')[1] for f in view['folders']] == ['Riêng', 'Tài liệu'], view['folders'])
    lan.post(G + '/messages', data={'text': '@troly giá áo thun?'})
    check('off means nothing is asked', not prompts)
    check('staff cannot reach its settings', lan.post(P + '/ai', json={'on': True}).status_code == 403)
    check('on needs a model', owner.post(P + '/ai', json={'on': True, 'models': ['grok-cli|m1']}).status_code == 400)
    owner.post(P + '/ai', json={'on': True, 'models': ['openrouter|m1']})
    for bad in (brain, brain / 'memory', brain / 'Tài liệu' / 'memory', brain.parent, brain / 'Tài liệu' / '..' / 'memory'):
        check(f'folder refused: {bad.name}', owner.post(f'{P}/groups/{group}/ai', json={'on': True, 'folder': str(bad)}).status_code == 400)
    nested = brain / 'Riêng' / 'Não khác'
    nested.mkdir()
    ai.configure(ai._wiring['deps']._replace(brain_roots=lambda: [brain, nested]))
    check('a brain inside a brain is refused, and so is what holds it', all(owner.post(
        f'{P}/groups/{group}/ai', json={'folder': str(at)}).status_code == 400 for at in (nested, nested.parent)))
    ai.configure(ai._wiring['deps']._replace(brain_roots=lambda: [brain]))
    nested.rmdir()
    check('folder accepted', owner.post(f'{P}/groups/{group}/ai', json={'on': True, 'folder': str(brain / 'Tài liệu')}).status_code == 200)
    rieng = owner.post(P + '/groups', json={'name': 'Riêng', 'users': [lan_id]}).json()['id']
    lan.post(f'{S}/groups/{rieng}/messages', data={'text': 'áo thun nhóm khác'})
    lan.post(S + '/tasks', json={'title': 'áo thun việc riêng', 'private': True})

    def asked(who, text, **more):
        prompts.clear()
        reply = who.post(G + '/messages', data={'text': text, **more}).json()
        until = time.time() + 10
        while time.time() < until:
            line = who.get(G + '/messages').json()['messages'][-1]
            if line['kind'] != 'ai' or line['meta'].get('state') != 'thinking':
                break
            time.sleep(0.05)
        return reply, line

    reply, line = asked(lan, '@troly giá áo thun bao nhiêu?')
    prompt = prompts[0] if prompts else ''
    check('it answers in the group', line['kind'] == 'ai' and line['text'] == 'Áo thun 120 nghìn - nhé', line)
    check('from the picked folder', 'Giá áo thun là 120 nghìn' in prompt)
    check('and from nothing private', not any(word in prompt for word in ('ẩn', 'lương', 'trí nhớ', 'luật riêng', 'nợ', 'nhóm khác', 'việc riêng')), prompt)
    check('nor from before the latest member came', 'xem' not in prompt.split('=== TIN NHÓM')[1], prompt)
    check('a model not allowed is refused, the message still goes out', asked(lan, '@troly hi', model='anthropic-cli|m1')[0].get('note'))
    ai.PER_DAY, kept = 1, ai.PER_DAY
    check('the daily limit holds', asked(lan, '@troly nữa')[0].get('note') and not prompts)
    ai.PER_DAY = kept
    ai._engine = real_engine
    os.environ['NAOTA_NO_REAL_JUDGE_ENGINE'] = '1'
    check('a failure says only that', asked(lan, '@troly lỗi')[1]['meta']['state'] == 'error')

    # An API engine is told nothing about tools it does not have.
    import aux_engine
    import engine as eng
    sent_to_model = []

    async def fake_stream(key, model, messages, reasoning):
        sent_to_model.extend(messages)
        yield {'type': 'text', 'content': 'ok'}

    kept_stream, eng.openrouter_stream = eng.openrouter_stream, fake_stream
    kept_key, aux_engine.api_key_for = aux_engine.api_key_for, lambda provider: 'k'
    ai.configure(real._replace(swap_spec=lambda engine, mode, tag, spec: aux_engine._ApiAuxEngine(
        'openrouter', 'm1', system_prompt=ai._PROMPT, mode=mode, tag=tag)))
    os.environ.pop('NAOTA_NO_REAL_JUDGE_ENGINE')
    check('an API model answers', portal.call(ai._ask, 'openrouter|m1', 'hỏi') == 'ok')
    os.environ['NAOTA_NO_REAL_JUDGE_ENGINE'] = '1'
    check('and its orders are ours alone, no word of web or vault', [m['content'] for m in sent_to_model] == [ai._PROMPT, 'hỏi'], sent_to_model)
    eng.openrouter_stream, aux_engine.api_key_for = kept_stream, kept_key

    # The real engine, built but never asked: no tool, and none of the owner's own files on disk.
    ai.configure(real)
    claude = ai._engine('anthropic-cli|sonnet')
    link = claude._all()[0] if hasattr(claude, '_all') else claude
    check('Claude has every tool refused', '*' in link.disallowed_tools and link.mcp_strict)
    check("and does not load the owner's CLAUDE.md", link._options().setting_sources == [], link._options().setting_sources)
    for provider in ('openai-oauth', 'grok-cli', 'antigravity-cli'):
        try:
            ai._engine(provider + '|x')
            check(f'{provider} is refused', False)
        except RuntimeError:
            check(f'{provider} is refused', True)

    # ---- The brake on guessing
    stranger = browser()
    api.time = type('T', (), {'time': staticmethod(time.time), 'sleep': staticmethod(lambda s: None)})
    codes = [stranger.post(S + '/login', json={'username': 'lan', 'password': 'sai'}).status_code for _ in range(9)]
    check('eight wrong tries rest the address', codes == [401] * 8 + [429], codes)
    api._by_address.tries.clear()
    # Many addresses against one name; and tries already under way when the rest begins (they fail after it).
    for turn in range(30):
        stranger.post(S + '/login', json={'username': 'minh', 'password': 'sai'}, headers={'x-forwarded-for': f'203.0.113.{turn}'})
        api._by_address.tries.clear()
    check('a name under attack stays at rest however often it is tried', api._by_name.resting('minh')
          and stranger.post(S + '/login', json={'username': 'minh', 'password': 'matkhau123'}).status_code == 401)
    brake = api._Brake(3)
    for _ in range(4):
        brake.fail('a')
    for turn in range(5002):
        brake.fail(f'x{turn}')
    check('a late failure or a flood of other names does not end a rest', brake.resting('a') and len(brake.tries) < 5000)
    api._by_address.tries.clear()
    check('the right password still works after', stranger.post(S + '/login', json={'username': 'lan', 'password': 'matkhau123'}).status_code == 200)

print('failed:', failures)
raise SystemExit(1 if failures else 0)
