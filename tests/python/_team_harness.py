"""A whole team side over temporary stores and scripted engines, for tests of the parts around the team room
(approval cards, the judge, full authority, reactions, mandates).

`TeamStore` adds the few writes a test needs to set a team up, `TeamRunner` builds a real `team_api.TeamApi` from
fakes and offers the owner's actions as plain calls: a test sends, then runs everything that follows to its end.
An engine is `engine_for(team, agent_key, role) -> (provider, model, async fn(request) -> {"text": ...})`.
"""

import asyncio
import secrets
import time

import sys

from _paths import ROOT  # also puts server/ on sys.path

import team_api
import team_caps
import team_links
import team_records
from team_kit import Refused
from team_records import NonceConflict, TeamRefusal  # noqa: F401 - read by tests as TS.NonceConflict
from team_runner import (  # noqa: F401
    APPROVAL_HINT, CAP_MAX, DEFAULT_CAPS, GATED_APPROVED_NOTE, GATED_NOTE, OWNER_CAPS, PROVIDERS_GRANT_V, UNLIMITED_CAPS,
)
from team_texts import TeamError  # noqa: F401
from team_turn_store import StepStore  # noqa: F401

sys.path.insert(0, str(ROOT / 'tools'))
from team_fake_engines import (  # noqa: E402,F401
    EngineOutcomeError, EngineUnavailable, ScriptedEngines, ScriptedLessons, install,
)

FIXED_CAPS = team_caps.FIXED


def new_team_id():
    return 'tm_' + secrets.token_hex(8)


class TeamStore(team_records.TeamRecords):
    def _change(self, sql, *args):
        with self.book.write() as con:
            con.execute(sql, args)

    def create_team(self, brain_id, name, description, session_id, by='owner', team_id=None, members=(),
                    leader_key=None, client_req_id=None):
        team_id, now = team_id or new_team_id(), time.time()
        self._change(
            'INSERT INTO teams(team_id, brain_id, name, description, session_id, created_at, updated_at, created_by,'
            ' read_at, client_req_id) VALUES(?,?,?,?,?,?,?,?,?,?)',
            team_id, brain_id, name, description or '', session_id, now, now, by, now, client_req_id)
        self.log_event(team_id, 'created', by, None, {'name': name})
        for key, slug in members or ():
            self.add_member(team_id, key, slug)
        if leader_key:
            self.set_leader(team_id, leader_key)
        return self.get(team_id)

    def add_member(self, team_id, key, slug, by='owner'):
        with self.book.write() as con:
            team_api.TeamService._join(con, team_id, key, slug, time.time())
        self.log_event(team_id, 'member_added', by, None, {'agent_key': key, 'slug': slug})
        return self.member(team_id, key)

    def remove_member(self, team_id, key, by='owner'):
        was = self.is_active_member(team_id, key)
        with self.book.write() as con:
            con.execute("UPDATE team_members SET status='removed', role='member', managed_by_team=0, left_at=?"
                        ' WHERE team_id=? AND agent_key=?', (time.time(), team_id, key))
            if self.get(team_id)['leader_key'] == key:
                self._lead(con, team_id, None, by, 'leader_removed')
        return was

    def set_leader(self, team_id, key, by='owner'):
        if key and not self.is_active_member(team_id, key):
            raise TeamRefusal('trưởng nhóm phải là thành viên đang hoạt động của nhóm')
        with self.book.write() as con:
            if self.get(team_id)['leader_key'] != key:
                self._lead(con, team_id, key, by, 'leader_changed')
        return self.get(team_id)

    def _lead(self, con, team_id, key, by, reason):
        self._revoke_in(con, team_id, by, reason)
        con.execute("UPDATE team_members SET role=CASE WHEN agent_key=? THEN 'leader' ELSE 'member' END"
                    ' WHERE team_id=?', (key or '', team_id))
        con.execute("UPDATE teams SET leader_key=?, leader_mode='limited' WHERE team_id=?", (key, team_id))

    def set_caps(self, team_id, caps, by='owner'):
        import json

        merged = {**team_caps.stored(json.dumps(self._saved(team_id))), **team_caps.clean(caps)}
        self._change('UPDATE teams SET caps_json=? WHERE team_id=?', json.dumps(merged), team_id)
        return self.get(team_id)

    def _saved(self, team_id):
        import json

        return json.loads(self._read_one('SELECT caps_json FROM teams WHERE team_id=?', (team_id,))[0] or '{}')

    def set_work_mode(self, team_id, mode, by='owner'):
        self._change('UPDATE teams SET work_mode=? WHERE team_id=?', mode, team_id)

    def update(self, team_id, by='owner', **fields):
        for name, value in fields.items():
            self._change(f'UPDATE teams SET {name}=? WHERE team_id=?', value, team_id)
        return self.get(team_id)

    def add_step(self, task, team_id, kind=None, agent_key='', job_revision=1, brief='', input_refs=(),
                 parent_step=None, held=False, part='', after=None):
        """A step written straight into the table: (job id, team id, kind, assistant, revision, brief, inputs)."""
        if isinstance(task, dict):
            return super().add_step(task, team_id)
        spec = {'kind': kind, 'agent': agent_key, 'brief': brief, 'inputs': list(input_refs), 'parent': parent_step,
                'held': held or bool(after), 'part': part, 'after': after}
        return super().add_step({'id': task, 'team_id': team_id, 'team_rev': job_revision}, spec)

    def finish_step(self, step_id, status, result_msg_id=None, applied=False, note=''):
        self.step_table.update(step_id, status=status, result_msg_id=result_msg_id, applied=int(applied), note=note)

    def claim_step(self, step_id):
        return self.step_table.update(step_id, only=('queued',), status='running')

    def reserve_turn(self, team_id, task_id, step_id, agent_key, role, *, daily_cap=None, day_start=0.0,
                     task_cap=None, leader_key=None, turn_id=None):
        turn_id = turn_id or 'tu_' + secrets.token_hex(8)
        blocked, _ = self.turn_table.reserve(turn_id, team_id, agent_key, role, task_id, step_id, task_cap, daily_cap,
                                             day_start, leader=True)
        if blocked:
            raise TeamRefusal(blocked)
        return turn_id

    def mark_engine(self, turn_id, engine, model):
        self.turn_table.start(turn_id, engine, model)

    def settle_turn(self, turn_id, status, tokens_in=None, tokens_out=None, cost_usd=None):
        self.turn_table.settle(turn_id, status, tokens_in, tokens_out, cost_usd)

    def set_pinned(self, team_id, on):
        self._change('UPDATE teams SET pinned_at=? WHERE team_id=?', time.time() if on else None, team_id)

    def count_team_turns(self, team_id, since=0.0):
        return self.turn_table.used_today(team_id, since)

    def __init__(self, path=None, *args, **kwargs):
        import config

        super().__init__(path or config.STATE_DIR / 'team.sqlite3', *args, **kwargs)

    def turns(self, team_id, since=0, limit=500):
        return self.turn_table.recent(team_id, since, limit)

    def count_task_turns(self, task_id):
        return self.turn_table.used_by_task(task_id)

    def replies_of(self, team_id, message_id):
        rows = self._read('SELECT * FROM team_replies WHERE team_id=? AND message_id=? ORDER BY seq',
                          (team_id, int(message_id)))
        return [dict(row) for row in rows]

    def reply(self, team_id, message_id, key):
        return next((row for row in self.replies_of(team_id, message_id) if row['agent_key'] == key), None)


class Registry:
    """The identity store, as far as the team side asks it: every member of a team is known."""

    def __init__(self, teams):
        self.teams = teams

    def agent_any(self, key):
        row = self.teams._read_one(
            'SELECT t.brain_id, m.slug_at_join FROM team_members m JOIN teams t USING(team_id) WHERE m.agent_key=?',
            (key,))
        return {'agent_key': key, 'brain_id': row[0], 'slug': row[1], 'status': 'active'} if row else None

    def agents_by_keys(self, brain, keys):
        rows = {key: self.agent_any(key) for key in keys}
        return {key: row for key, row in rows.items() if row}

    def agent_register(self, principal, slug):
        return {'agent_key': f'ag_{slug}', 'slug': slug, 'status': 'active'}


class TeamRunner:
    """`team_runner.TeamRunner` of a real `TeamApi`, plus the owner's actions as calls that can be waited for."""

    def __init__(self, *, teams, tasks, sessions, engine_for, agent_info, publish=None, notify=None, admin=None,
                 ceiling=None, projector=None, judge=None, learning=None, contrib_reader=None, docs_block=None,
                 check_command=None, brain_root=None, work_dir=None, job_done=None, skill_block=None,
                 recall_block=None, resonance=None, clock=None, steer=None, notice_done=None, agents_meta=None):
        self.teams, self._sent = teams, {}

        def ports(api):
            engines = self.engines = ScriptedEngines(api, engine_for)
            gate = team_links.Gate(api, lambda provider: {'ok': True}, lambda: [])
            return {'engines': engines, 'lessons': ScriptedLessons(engines), 'gate': gate,
                    'tool_scope': team_links.tool_scope, 'steer': steer}

        self._notify_fn = notify

        def letter(item):
            notify = self._notify_fn
            team = teams.by_session(item['chat'][4:])
            if notify and team:
                try:
                    notify(team['team_id'], item['text'], ref=item.get('ref') or '')
                except TypeError:
                    notify(team['team_id'], item['text'])

        def known_agents(root):
            host = getattr(admin, 'agents', None) or {}
            return [{'slug': slug, 'name': slug} for slug in host]

        def lent(value):
            return (lambda: value) if value is not None else None

        self.api = team_api.TeamApi(team_api.TeamApiDeps(
            brain_key=lambda brain: brain, session_store=lambda: sessions, task_store=lambda: tasks,
            resonance_store=lambda: resonance or Registry(teams), agents_meta=agents_meta or known_agents,
            agent_info=agent_info, room_ports=ports, store_path=teams.path, broadcast=publish, letter=letter,
            letter_read=(lambda ref: notice_done(ref) or 0) if notice_done else None, ceiling=lent(ceiling),
            projector=lent(projector), judge=lent(judge), learning=lent(learning), contrib_reader=contrib_reader,
            docs_block=docs_block, recall_block=recall_block, skill_block=skill_block, check_command=check_command,
            work_dir=work_dir, job_done=job_done))
        self.room = self.api.room
        self.rest = self.api.runner()
        if admin:
            self.rest.admin = admin
            if hasattr(admin, 'register'):
                self.api.service.ports.issue_key = admin.register
        if clock:
            self.room.kit.now = self.rest.clock = clock
        self.started, start = [], self.room.jobs.start
        self.room.jobs.start = lambda task: (self.started.append(task['id']), start(task))[1]

    def __getattr__(self, name):
        return getattr(self.__dict__['rest'], name)

    engine_for = property(lambda self: self.engines.engine_for, lambda self, fn: setattr(self.engines, 'engine_for', fn))

    # ---- the event loop: a test opens a new one for every asyncio.run

    def _bind_loop(self):
        self.api.main.bind()
        self.room.kit.bind()

    async def wait_background(self):
        await asyncio.sleep(0)
        await self.room.kit.idle()
        running = set(self.api.main._running) - {asyncio.current_task()}
        if running:
            await asyncio.wait(running)

    async def _to_end(self):
        """Run until no reply, job or background work is left."""
        for _ in range(400):
            await self.room.kit.io(self.room.loop._due_retries)
            await self.room.jobs.claim_ready()
            await self.wait_background()
            if not self.room.jobs.runs:
                waiting = await self.room.kit.io(self.room.kit.ports.jobs.waiting_teams)
                if not waiting or not await self._startable(waiting):
                    return
        raise AssertionError('team work does not come to an end')

    async def _startable(self, team_ids):
        await self.room.jobs.claim_ready()
        return bool(self.room.jobs.runs)

    def _call(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Refused as no:
            raise TeamRefusal(no.text, no.status) from no

    # ---- the owner's actions

    def submit(self, team_id, text, *, mentions=(), as_job=False, client_msg_id='', files=None, mention_all=False,
               via=None):
        chat = self.room.chat
        sent, run = self._call(
            chat._one_at_a_time, client_msg_id, chat._send, team_id, text, mentions, mention_all, as_job,
            client_msg_id, files or (), None, via, None)
        answer = dict(sent, judge=bool(run and run['consider'] and self.room.kit.ports.judge))
        self._sent[sent['message_id']] = run
        return answer

    async def run_replies(self, sent):
        self._bind_loop()
        if sent.get('live'):
            self.room.replies._go(sent['live'])
        else:
            run = self._sent.pop(sent['message_id'], None)
            if run:
                self.room.replies.launch(**run)
        await self.wait_background()
        return self.teams.replies_of(sent['team_id'], sent['message_id'])

    run_message = run_replies

    async def dispatch_once(self, wait=True):
        """Start every job that may run and, with `wait`, see all work to its end. Returns the jobs started."""
        self._bind_loop()
        self.started.clear()
        if wait:
            await self._to_end()
        else:
            await self.room.jobs.claim_ready()
        return list(self.started)

    async def wait_jobs(self, *_args, **_kwargs):
        await self._to_end()

    async def run_job(self, task_id):
        await self.dispatch_once()

    async def retry_due(self):
        await self.room.kit.io(self.room.loop._due_retries)

    def remind_blocked(self, *_args):
        self.room.loop.remind()

    async def recover(self):
        self._bind_loop()
        self.room.loop._recovered = False
        await self.room.loop.recover()

    def usage(self, team_id):
        return self.room.turns.usage_today(team_id)

    def retry_reply(self, team_id, message_id, key):
        done, live = self._call(self.room.replies._retry, team_id, message_id, key)
        return {'team_id': team_id, 'message_id': message_id, 'live': live} if live else None

    def accept_proposal(self, team_id, message_id):
        return self._call(self.room.chat.accept, team_id, message_id)['task_id']

    def reject_proposal(self, team_id, message_id):
        return self._call(self.room.chat.reject, team_id, message_id)['changed']

    def cancel_job(self, task_id, reason='', owner_cancel=False):
        if not owner_cancel:
            return self.rest.cancel_job(task_id, reason)
        team_id = self.rest.tasks.get_task(task_id)['team_id']
        try:
            return self.room.control.cancel_now(team_id, task_id, by_owner=True)[0]['previous']
        except Refused:
            return None

    def amend_job(self, task_id, text):
        team_id = self.rest.tasks.get_task(task_id)['team_id']
        return self._call(self.room.control.amend, team_id, task_id, text)['revision']

    def on_job_amended(self, task_id):
        """The rest of an edit, for a test that wrote the new revision itself."""
        job, ports = self.rest.tasks.get_task(task_id), self.room.kit.ports
        with self.room.kit.lock:
            self.room.jobs.steps.cancel_open(task_id, before_revision=job['team_rev'])
            ports.approval.expire(task_id)
            ports.acceptance.expire(task_id)
            ports.jobs.unblock(task_id)

    def unblock(self, task_id, action='resume'):
        team_id = (self.rest.tasks.get_task(task_id) or {}).get('team_id')
        try:
            return self.room.control.unblock(team_id, task_id, action)['ok']
        except Refused:
            return False

    def extend_job(self, task_id):
        team_id = (self.rest.tasks.get_task(task_id) or {}).get('team_id')
        try:
            return self.room.control.extend(team_id, task_id)
        except Refused:
            return None

    def answer_blocked(self, task_id, answer, *, text='', client_msg_id=''):
        team_id = (self.rest.tasks.get_task(task_id) or {}).get('team_id')
        try:
            return self.room.control.answer(team_id, task_id, answer, text, client_msg_id)
        except Refused:
            return None

    def search(self, team_id, query, limit=50):
        return self._call(self.room.chat.search, team_id, query, limit)['results']

    async def restart(self):
        """What a new process does with what the last one left."""
        self._bind_loop()
        self.room.loop._recovered = False
        await self.room.loop.recover()
        await self._to_end()


class LiveHost:
    """main.app behind a TestClient whose event loop stays alive, so what a request leaves behind really runs. Of the
    server's own start-up only the team side starts. Use as a context manager; `idle()` waits for all team work."""

    def __init__(self, main, engine_for):
        from fastapi.testclient import TestClient

        self.api = main._TEAM_API
        self.engines = install(self.api, engine_for)
        self.router = main.app.router
        self.client = TestClient(main.app, base_url='http://127.0.0.1:8080')

    def __enter__(self):
        self.kept = list(self.router.on_startup), list(self.router.on_shutdown)
        self.router.on_startup[:] = [self.api.start]
        self.router.on_shutdown[:] = []
        self.client.__enter__()
        return self

    def __exit__(self, *problem):
        self.run(self._close)
        self.client.__exit__(None, None, None)
        self.router.on_startup[:], self.router.on_shutdown[:] = self.kept

    async def _close(self):
        for task in list(self.api.room.kit._kept):
            task.cancel()

    def run(self, call, *args):
        """Await an async function on the server's loop, from the test."""
        return self.client.portal.call(call, *args)

    def idle(self, timeout_s=30):
        """Until no reply is being written, no job can run and nothing else is on its way."""
        end, quiet = time.time() + timeout_s, 0
        room, jobs = self.api.room, self.api.deps.task_store
        while time.time() < end:
            busy = room.replies._all or room.jobs.runs or (self.api.exists() and any(
                self.api.team_row(team)['status'] == 'active' for team in jobs().teams_with_waiting()))
            quiet = 0 if busy else quiet + 1
            if quiet == 4:
                return True
            time.sleep(0.05)
        return False


def __getattr__(name):
    """Names a test reads from the parts kept beside the room."""
    import team_runner

    for module in (team_runner, team_records):
        if hasattr(module, name):
            return getattr(module, name)
    raise AttributeError(name)
