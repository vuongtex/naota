"""Putting another bot on duty that cannot take the account leaves the old bot serving it.

    python tests/run.py change_duty_bot_keeps_old
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile  # noqa: E401
from pathlib import Path

base = Path(tempfile.mkdtemp(prefix='naota-duty-'))
os.environ.update(NAOTA_STATE_DIR=str(base / 'state'), BRAINS_DIR=str(base / 'brains'))
agents = base / 'brains' / 'shop' / 'agents'
agents.mkdir(parents=True)
(base / 'state').mkdir()
(agents / 'lan.md').write_text('---\nname: Lan\n---\nx\n', encoding='utf-8')

from fastapi.testclient import TestClient  # noqa: E402
import chatbot_store, main  # noqa: E401,E402
import routes.channels as page  # noqa: E402

failed = []


def check(name, passed, seen=''):
    print(('ok   ' if passed else 'FAIL ') + name, '' if passed else seen)
    if not passed:
        failed.append(name)


restarted = []
page._restart = restarted.append
web = TestClient(main.app, base_url='http://localhost')


def new_bot(name, token):
    spec = dict(name=name, agent_slug='lan', agent_brain=str(agents.parent), brain=str(agents.parent), channel='telegram', token=token)
    bot_id, problem = chatbot_store.create_bot(spec)
    assert bot_id, problem
    return bot_id


old, other = new_bot('Cũ', '111:' + 'a' * 35), new_bot('Mới', '222:' + 'b' * 35)
account = chatbot_store.account_ids_of(chatbot_store.get_bot(old))[0]
chatbot_store.set_enabled(old, True)

real = chatbot_store.update_bot
chatbot_store.update_bot = lambda bot_id, patch: (False, 'refused') if bot_id == other else real(bot_id, patch)
answer = web.post(f'/channels/accounts/{account}/bot', data={'bot_id': other})
chatbot_store.update_bot = real
now = chatbot_store.get_bot(old)
check('the refusal is reported', answer.status_code == 400, answer.text)
check('the old bot still has the account', chatbot_store.account_ids_of(now) == [account], now)
check('and is still on', bool(now.get('enabled')) and restarted[-1:] == [old], (now.get('enabled'), restarted))

answer = web.post(f'/channels/accounts/{account}/bot', data={'bot_id': other})
check('a change that works moves it', answer.status_code == 200 and account in chatbot_store.account_ids_of(chatbot_store.get_bot(other)), answer.text)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
