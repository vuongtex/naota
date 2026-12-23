"""Department mandates on the real team stores and TeamRunner: jobs, approval cards, chat, old data.

    python tests/python/test_mandate_wiring.py

The engine itself is covered by test_mandate.py on fakes. Here mandate_host.py joins it to the real
team room, with a fake clock, fake sources and no model. fixtures/mandates_1_177_0.json was written by the
mandate code of NAOTA 1.177.0.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, itertools, json, os, sqlite3, tempfile, threading, time  # noqa: E401
from pathlib import Path
from types import SimpleNamespace

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-mandate-wiring-')
HOME = Path(os.environ['NAOTA_STATE_DIR'])

import mandate_host, sessions, task_store  # noqa: E402,E401
import _team_harness as team_runner, _team_harness as team_store  # noqa: E402,E401
from mandate_engine import MandateEngine  # noqa: E402
from said_error import SaidError  # noqa: E402

failures = []
HOUR, DAY = 3600, 86400
START = 2_000_019_600.0  # 09:00 UTC


def check(name, ok, extra=''):
    print(('ok   ' if ok else 'FAIL ') + name + (f'  {str(extra)[:600]}' if extra and not ok else ''))
    if not ok:
        failures.append(name)


def member(_brain, key):
    return {'slug': key, 'name': {'ag_lan': 'Lan', 'ag_minh': 'Minh'}[key], 'system': ''}


def engine_for(_team, key, role):
    async def reply(_request):
        return {'text': f'{key} {role}: xong', 'tokens_in': 1, 'tokens_out': 1}

    return 'fake', 'fake', reply


numbers = itertools.count(1)


class World:
    """One team, its brain with bao-cao/, and the engine on the real glue."""

    def __init__(self, observing=True, team_id=''):
        folder = HOME / f'w{next(numbers)}'
        self.brain = folder / 'brain'
        (self.brain / 'bao-cao').mkdir(parents=True)
        self.now = START
        self.failed, self.connections, self.commands, self.boom = [], {}, {}, False
        self.kicks = 0
        self.chats = sessions.SessionStore(db_path=folder / 's.db')
        self.tasks = task_store.TaskStore(folder / 'kanban.sqlite3')
        self.teams = team_store.TeamStore(folder / 'team.sqlite3')
        self.runner = team_runner.TeamRunner(teams=self.teams, tasks=self.tasks, sessions=self.chats,
                                             engine_for=engine_for, agent_info=member, clock=lambda: self.now)
        self.id = self.add_team('Phòng nội dung', team_id)
        host = SimpleNamespace(_brain_root=lambda _b: str(self.brain), tasks_feature=SimpleNamespace(store=self.tasks),
                               _TEAM_API=SimpleNamespace(teams=lambda: self.teams))
        senses = mandate_host.Senses(host)
        senses.failed_jobs = lambda _brain, since: [f for f in self.failed if f['at'] >= since]
        senses.connection = lambda ref: self.connections.get(ref, {'known': False})
        senses.run_command = lambda command, _folder: self.commands.get(command, {'ran': False, 'error': 'no such command'})
        opens = senses.open_job

        def open_job(*args, **kwargs):
            if self.boom:
                raise RuntimeError('database is locked')
            return opens(*args, **kwargs)

        senses.open_job = open_job
        api = SimpleNamespace(teams=lambda: self.teams, runner=lambda: self.runner.rest, kick=self.kick, acceptance=self.runner.api.acceptance,
                              deps=SimpleNamespace(mandate_deps=(lambda: senses) if observing else None))
        ports = {**mandate_host.ports_for(api), 'now': lambda: self.now, 'midnight': lambda: self.now - self.now % DAY}
        self.engine = MandateEngine(mandate_host.database(api), **ports)

    def add_team(self, name, team_id=''):
        team_id = team_id or team_store.new_team_id()
        sid = self.chats.create_session(brain=str(self.brain), channel=f'team:{team_id}')
        self.teams.create_team(str(self.brain), name, '', sid, team_id=team_id)
        for key in ('ag_lan', 'ag_minh'):
            self.teams.add_member(team_id, key, key)
        self.teams.set_leader(team_id, 'ag_lan')
        return team_id

    def kick(self):
        self.kicks += 1

    def write(self, name, text='x'):
        path = self.brain / 'bao-cao' / name
        path.write_text(text, encoding='utf-8')
        os.utime(path, (self.now, self.now))

    def mandate(self, team_id='', **changes):
        body = {'outcome': 'Báo cáo tuần đúng hạn', 'sources': ['folder:bao-cao'], 'scope': 'Chỉ bao-cao',
                'cadence_min': 60, 'budget': {'observe_per_day': 100, 'jobs_per_day': 3}, 'status': 'active',
                'autonomy': {'act': ['file_changed']}}
        return self.engine.save(team_id or self.id, {**body, **changes})

    def look(self, after=HOUR + 60):
        self.now += after
        before = {o['opp_id'] for o in self.opportunities()}
        self.engine.tick()
        self.engine.wait(20)
        self.engine.wait(20)
        return [o for o in self.opportunities() if o['opp_id'] not in before]

    def opportunities(self, team_id=''):
        return self.engine.view(team_id or self.id)['opportunities']

    def task(self, task_id):
        return self.tasks.get_task(task_id)

    def lines(self, kind):
        rows = self.chats.team_messages_after(self.teams.get(self.id)['session_id'], 0, 500)
        return [(row['content'], row['meta']) for row in rows if (row.get('meta') or {}).get('kind') == kind]


# ---- act: a real job on the team queue, run by the team
w = World()
w.write('a.md')
w.mandate()
check('the first look is a baseline', w.look() == [])
w.write('b.md')
found = w.look()
job = w.task(found[0]['task_id']) if found else {}
check('act opens a team job that can run', len(found) == 1 and found[0]['status'] == 'enqueued'
      and job['status'] == 'team_queued' and job['source_ref'] == f"mandate:{found[0]['opp_id']}"
      and job['created_by'] == f'mandate:{w.id}' and w.kicks == 1, (found, job))
asyncio.run(w.runner.dispatch_once(wait=True))
trace = w.engine.trace(w.id, found[0]['opp_id'])
check('the trace follows it to the finished steps', trace['job']['status'] == 'done' and trace['steps']
      and trace['mandate']['version'] == 1 and trace['observation']['ok'] is True and trace['approvals'] == [], trace)
check('the chat has one line about the job', len(w.lines('mandate_job')) == 1)

# ---- approve: born stopped, one approval card, the owner's answer lets it start
w = World()
w.write('a.md')
w.mandate(autonomy={'approve': ['file_changed']})
w.look()
w.write('b.md')
found = w.look()
asked = found[0]
job = w.task(asked['task_id'])
check('approve: the job waits for the owner', asked['status'] == 'asked' and job['status'] == 'team_blocked'
      and job['block_kind'] == 'waiting_user', job)
asyncio.run(w.runner.dispatch_once(wait=True))
check('approve: nothing ran before the answer', not w.teams.steps(asked['task_id']))
cards = w.runner.approvals_view(w.id, asked['task_id'])
check('approve: one card, from the mandate version', len(cards) == 1 and cards[0]['requested_by'] == 'mandate:v1'
      and cards[0]['approval_id'] == asked['approval_id'], cards)
w.runner.decide_approval(w.id, asked['approval_id'], 'approve', by='owner', decision_key='k')
check('approve: the answer lets it run', w.task(asked['task_id'])['status'] == 'team_queued')

# ---- approve, then revoke: job cancelled, card closed, chat told
w.write('c.md')
second = w.look()[0]
out = w.engine.set_status(w.id, 'revoked')
check('revoke cancels what never started', second['task_id'] in out['cancelled']
      and w.task(second['task_id'])['status'] == 'cancelled'
      and w.runner.approvals_view(w.id, second['task_id'])[0]['status'] == 'cancelled', out['cancelled'])
check('revoke is final', w.look() == [] and out['mandate']['status'] == 'revoked')

# ---- propose: card, accept, reject, and the page sees the card change
w = World()
w.write('a.md')
w.mandate(autonomy={'propose': ['file_changed']})
w.look()
w.write('b.md')
card = w.look()[0]
check('propose: a card in the chat, no job', card['status'] == 'proposed' and not card['task_id']
      and w.lines('mandate_opportunity')[0][1]['opportunity']['opp_id'] == card['opp_id'])
w.boom = True
try:
    w.engine.decide(w.id, card['opp_id'], 'accept')
    raised = False
except SaidError as err:
    raised = err.status == 500
check('a job that cannot open leaves the card on the table', raised and w.opportunities()[0]['status'] == 'proposed')
w.boom = False
accepted = w.engine.decide(w.id, card['opp_id'], 'accept')
check('accept opens the job', accepted['status'] == 'enqueued' and w.task(accepted['task_id'])['status'] == 'team_queued')
check('the card in the chat says so', w.lines('mandate_opportunity')[0][1]['opportunity']['status'] == 'enqueued')
w.write('c.md')
card = w.look()[0]
w.engine.decide(w.id, card['opp_id'], 'reject')
check('reject closes the card', w.lines('mandate_opportunity')[1][1]['opportunity']['status'] == 'rejected')

# ---- an archived team is left alone; a server without sources still keeps mandates
w = World()
w.write('a.md')
w.mandate()
w.look()
w.write('b.md')
w.teams.update(w.id, status='archived')
check('an archived team is not observed', w.look() == [])
w = World(observing=False)
check('no sources wired: saved, and the page is told', w.mandate()['observing'] is False and w.look() == [])

# ---- revoking while the owner's command runs: answered at once, nothing opened afterwards
w = World()
w.mandate(sources=['test:slow'], autonomy={'act': ['test_failing']})
started, finish = threading.Event(), threading.Event()


def slow(_command, _folder):
    started.set()
    finish.wait(20)
    return {'ran': True, 'exit': 1, 'output': 'boom', 'error': ''}


w.engine.ports['run_command'] = slow
w.now += 5
w.engine.tick()
check('the command started', started.wait(10))
begun = time.monotonic()
w.engine.set_status(w.id, 'revoked')
took = time.monotonic() - begun
finish.set()
w.engine.wait(20)
check('revoke does not wait for the command', took < 2, took)
check('nothing is opened after the revoke', w.opportunities() == [])

# ---- the data NAOTA 1.177.0 left behind
old = json.loads((Path(__file__).parent / 'fixtures' / 'mandates_1_177_0.json').read_text(encoding='utf-8'))
w = World(team_id='tm_cu')
with sqlite3.connect(w.teams.path) as db:
    for sql in old['schema']:
        db.execute(sql)
    for table, rows in old['tables'].items():
        for row in rows:
            names = ', '.join(f'"{n}"' for n in row)
            db.execute(f"INSERT INTO {table} ({names}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
w.now = old['now']
for name, (size, at) in old['files'].items():
    path = w.brain / 'bao-cao' / name
    path.write_bytes(b'x' * size)
    os.utime(path, (at, at))
w.failed = [{'id': 't_hong1', 'title': 'Đăng bài', 'error': 'token hết hạn', 'at': START - 600}]
w.connections = {'pos': {'known': True, 'ok': False, 'label': 'POS', 'error': 'timeout'},
                 'web': {'known': True, 'ok': True, 'label': 'Web', 'error': ''}}
w.commands = {'python kiem.py': {'ran': True, 'exit': 1, 'output': 'AssertionError: 2 != 3', 'error': ''}}
view = w.engine.view('tm_cu')
check('old data: the mandate, its versions and its opportunities read back', view['mandate']['version'] == 2
      and len(view['versions']) == 2 and len(view['opportunities']) == 4
      and view['mandate']['autonomy']['approve'] == ['test_failing'], view)
check('old data: how each source is', [s['state'] for s in view['sources']] == ['ok', 'missing', 'ok', 'ok', 'ok', 'ok'],
      view['sources'])
trace = w.engine.trace('tm_cu', next(o['opp_id'] for o in view['opportunities'] if o['status'] == 'asked'))
check('old data: an old opportunity can still be traced', trace['mandate']['version'] == 1 and trace['observation']['source'] == 'test')
check('old data: the very first look after the update raises nothing old', w.look(after=400) == [], w.opportunities()[:2])
fresh = w.look(after=HOUR)
check('old data: the file held back by the hourly rest comes out, and only it',
      len(fresh) == 1 and fresh[0]['kind'] == 'file_changed' and any('tuan-3.md' in line for line in fresh[0]['evidence']), fresh)
proposed = next(o for o in w.opportunities() if o['status'] == 'proposed')
check('old data: an old card can be rejected', w.engine.decide('tm_cu', proposed['opp_id'], 'reject')['status'] == 'rejected')
w.connections['pos'] = {'known': True, 'ok': True, 'label': 'POS', 'error': ''}
w.look()
w.connections['pos'] = {'known': True, 'ok': False, 'label': 'POS', 'error': 'timeout'}
check('old data: healthy, then down with the same words, is news', [o['kind'] for o in w.look()] == ['connection_down'])
out = w.engine.set_status('tm_cu', 'revoked')
check('old data: revoke closes the old opportunities', not [o for o in w.opportunities() if o['status'] in ('proposed', 'open')])

# ---- the owner's command, for real
import sys  # noqa: E402

done = mandate_host.run_owner_command(f'"{sys.executable}" -c "raise SystemExit(3)"', HOME)
check('a real command gives its exit code', done['ran'] and done['exit'] == 3, done)
check('a command that does not exist is missing, not failing', not mandate_host.run_owner_command('khong-co-lenh-nay-dau', HOME)['ran'])

print()
print(f'FAIL {failures}' if failures else 'PASS')
raise SystemExit(1 if failures else 0)
