"""Goals for the tests that drive permission, lessons, trials and the server wiring.

Those tests want a goal at a certain point: made by a message, revised, worked on by a scripted
engine, looked at after a while. `install()` gives `resonance` and `GoalStore` a few short names that
do exactly that through the real units (goal_host.Units), and some plain reads of the store file."""

import asyncio
import contextlib
import json
import os
import threading
import time
from types import SimpleNamespace

import goal_frame
import goal_host
import goal_lend
import goal_policy
import goal_store
import goal_work
import localefmt
import resonance as R
import resonance_store as RS
from goal_frame import FrameError
from goal_intake import Refused

HOLD = 900
_real_time = time.time


@contextlib.contextmanager
def at(moment):
    """Everything inside happens at `moment` (None: now)."""
    if moment is None:
        yield
        return
    time.time = lambda: float(moment)
    try:
        yield
    finally:
        time.time = _real_time


def units_of(deps):
    units, server = R._units(deps), goal_host.server_units().service
    # The tool events of a chat turn are kept in memory: one memory for the test's units and the server's.
    units.ports.process_mark = R.BOOT_ID
    units.service.writes = units.service.handoff.writes = server.writes
    return units


def _raise(error):
    if isinstance(error.__cause__, (R.GoalRejected, RS.ConflictError, RS.ScopeError, PermissionError)):
        raise error.__cause__
    if error.code == 'not_owner':
        raise PermissionError(str(error)) from error
    kinds = {'stale': RS.ConflictError, 'not_found': RS.ScopeError, 'closed': R.GoalRejected}
    if error.code in kinds:
        raise kinds[error.code](error.code) from error
    if error.code.startswith('agent_') or error.code == 'unassigned':
        raise RS.AgentStateError(error.code) from error
    raise R.GoalRejected(str(error)) from error


def _turn_of(ref, context):
    session, _, message = ref[len('msg:'):].rpartition(':')
    who = context['principal']
    return {
        'brain_id': who.brain_id,
        'session_id': context.get('session_id') or session,
        'message_id': int(context.get('message_id') or message),
        'agent_key': context.get('agent_key') or '',
        'version': context.get('agent_version'),
        'order_mark': context.get('authority_seq'),
        'constraints': context.get('constraints') or (),
        'ref': ref,
        'text': context.get('user_text') or '',
        'by': who.by,
        'live': bool(context.get('hold_until')),
    }


class _Ownerless(goal_lend.Switch):
    """Lets a goal be made without an assistant, as releases before the assistants had their own switch did."""

    def check(self, conn, brain_id, agent_key, version, goal_id=''):
        return ''

    def bind(self, conn, brain_id, agent_key, version, goal_id):
        return ''


async def form_goal(ref, context, deps):
    intake, turn = units_of(deps).service.intake, _turn_of(ref, context)
    if not turn['agent_key']:
        given, intake.p.switch = intake.p.switch, _Ownerless(units_of(deps))
        try:
            args = dict(context.get('proposal') or await intake._frame(turn))
            goal = intake._create(turn, args, turn['by'])[0]
        except Refused as error:
            _raise(error)
        except FrameError as error:
            raise R.GoalRejected(str(error)) from error
        finally:
            intake.p.switch = given
        return deps.store.get(context['principal'], goal['id'])
    args = context.get('proposal')
    try:
        if args is None:
            args = await intake._frame(turn)
        args = dict(args, user_unsure=bool(context.get('user_unsure') or args.get('user_unsure')))
        with at(getattr(deps, 'clock', _real_time)()):
            goal, created, _notes = intake._create(turn, args, turn['by'])
        if created and 'budget_calls' in context:
            with deps.store._Tx(deps.store) as c:
                c.execute('UPDATE goals SET budget_calls=? WHERE id=?', (context['budget_calls'], goal['id']))
    except Refused as error:
        _raise(error)
    except FrameError as error:
        raise R.GoalRejected(str(error)) from error
    if created and deps.store.attach_reviewer_teams:
        with deps.store._Tx(deps.store) as c:
            deps.store._attach_team(c, goal['id'], goal['brain_id'], turn['agent_key'], time.time())
    with contextlib.suppress(OSError):
        os.makedirs(goal['output_root'], exist_ok=True)
    return deps.store.get(context['principal'], goal['id'])


def revise_goal(store, p, goal_id, expected_revision, proposal, context):
    """(goal, relation, parts not applied): the tool's update, with the turn handed in."""
    intake = store.units.service.intake
    turn = _turn_of(context['message_ref'], dict(context, principal=p))
    before = store.get(p, goal_id)
    if before is None:
        raise RS.ScopeError('goal_unknown')
    turn['agent_key'] = turn['agent_key'] or before.agent_key
    if turn['version'] is None and turn['agent_key']:
        turn['version'] = store.agent_by_key(p.brain_id, before.agent_key)['config_version']
    given, intake.turn = intake.turn, lambda: turn
    switch = intake.p.switch
    if not turn['agent_key']:
        intake.p.switch = _Ownerless(store.units)
    try:
        args = dict(proposal, goal_id=goal_id, expected_revision=int(expected_revision),
                    reason=context.get('reason') or '')
        _, goal, refused, notes, changed = intake.update(args)
    except Refused as error:
        _raise(error)
    except FrameError as error:
        raise R.GoalRejected(str(error)) from error
    finally:
        intake.turn, intake.p.switch = given, switch
    return store.get(p, goal['id']), 'amend' if changed else 'none', refused + notes


def assessment(store, goal_id, why=''):
    with store._reader() as c:
        goal = store.units.service.store.load(c, goal_id)
        import goal_check

        last = goal_check.last_assessment(c, goal) if goal else {}
    return SimpleNamespace(
        goal_id=goal_id, revision=goal['revision'] if goal else 0, verdict=last.get('verdict', 'unknown'),
        criterion_results=last.get('criterion_results') or (), rationale=why or last.get('rationale', ''),
        evidence_ids=last.get('evidence_ids') or (), guards=last.get('guards') or ())


async def advance(goal_id, event, deps):
    """One wake of a goal at the deps' own time, whether or not something is due."""
    units, kind = units_of(deps), (event or {}).get('kind') or 'due'
    with at(deps.clock()):
        now = time.time()
        if kind == 'user_schedule':
            units.service.step.receive(goal_id, {
                'type': kind, 'at': float(event['at']), 'source': event.get('ref') or f'us:{int(event["at"])}'})
            return assessment(deps.store, goal_id, 'scheduled')
        lane = {'observe': 'observe', 'settle': 'settle'}.get(kind, 'work')
        with deps.store._Tx(deps.store) as c:
            goal = units.book._goal(c, goal_id)
            if goal is None:
                return assessment(deps.store, goal_id, 'gone')
            reasons = [r for r in units.book._pending(c, goal_id, lane) if r['due_at'] <= now]
            units.book._put(c, goal, lane, now + 900, 'running:test', now)
            last = c.execute('SELECT MAX(id) FROM wake_reasons').fetchone()[0] or 0
        wake = {'goal_id': goal_id, 'brain_id': goal['brain_id'], 'kind': lane,
                'revision': goal['revision'], 'reasons': reasons, 'token': 'test', 'last_id': last,
                'logged': False}
        await units.heart._run(wake, now)
    return assessment(deps.store, goal_id)


async def tick(store, now, deps_for, limit=20):
    """One beat, with the engine and the evidence the brain's own deps bring."""
    with store._reader() as c:
        brains = [r[0] for r in c.execute('SELECT DISTINCT brain_id FROM goals')]
    ran = 0
    for brain in brains:
        deps = deps_for(brain)
        if deps is None:
            continue
        with at(now):
            units = units_of(deps)
            seen = set()
            for _ in range(limit):
                wake = units.book.claim(now, 900, lambda b, own=brain: b == own, frozenset(seen))
                if wake is None:
                    break
                seen.add((wake['goal_id'], wake['kind']))
                ran += 1
                await units.heart._run(wake, now)
    return ran


def handoff_after_turn(goal_id, ref, deps, receipts=None):
    return units_of(deps).service.handoff.finish(goal_id, ref)


def note_turn_event(ref, brain, event):
    goal_host.server_units().service.see_tool(brain, ref, event)


def reconcile(goal, deps, now):
    """What the next wake does first about work a dead process left running."""
    units = units_of(deps)
    with at(now):
        live = units.service.store.get(goal.id)
        units.service.work.recover(live)
        units.method.recover(live)
        units.scope.adopt_leftovers(live)


def route_after_turn(store, p, ref, tasks, chat_id, t0):
    service, given = store.units.service, goal_host.HOST.tasks
    session, _, message = ref[len('msg:'):].rpartition(':')
    goal_host.HOST.tasks = lambda brain: tasks
    try:
        with store._reader() as c:
            touched = service.store.touched_by(c, ref)
        route = service.intake._route(
            {'brain_id': p.brain_id, 'session_id': session, 'started_at': t0}, ref, touched)
    finally:
        goal_host.HOST.tasks = given
    return SimpleNamespace(kind=route['route'], goal_id=route['goal_id'], reason=route['reason'])


def finish_handoff(self, p, goal_id, revision, ref, adopt=None, release=True):
    return self.units.service.handoff.finish(goal_id, ref)


def revise(self, p, goal_id, expected_revision, frame, reason='', intent_id=None, message_ref='', **more):
    """A new revision with this very frame, whoever's words are behind it."""
    service = self.units.service
    turn = None
    if more.get('handoff_owner'):
        session, _, message = message_ref[len('msg:'):].rpartition(':')
        turn = {'ref': message_ref, 'session_id': session, 'message_id': int(message or 0),
                'agent_key': more.get('agent_key'), 'version': more.get('agent_version'),
                'order_mark': more.get('turn_seq'), 'live': True}
    with self._Tx(self) as c:
        goal = service.store.load(c, goal_id, p.brain_id)
        if goal is None:
            raise RS.ScopeError('goal_unknown')
        if goal['revision'] != int(expected_revision):
            raise RS.ConflictError('stale')
        service.intake.next_revision(c, goal, dict(goal['frame'], **frame), goal['user_constraints'],
                                     intent_id or goal['intent_id'], p.by, {'diff': {}}, reason, turn,
                                     message_ref)
    return self.get(p, goal_id)


def add_intent(self, p, session_id, message_id, text, constraints=(), prev_intent_id=None, relation=''):
    intent_id = goal_store.new_id('in')
    with self._Tx(self) as c:
        goal_store.insert(c, 'intents', id=intent_id, brain_id=p.brain_id, session_id=session_id,
                          message_id=message_id, text=text, constraints_json=json.dumps(list(constraints)),
                          prev_intent_id=prev_intent_id, relation=relation, created_at=time.time())
    return get_intent(self, p, intent_id)


def get_intent(self, p, intent_id):
    found = _rows(self, 'SELECT * FROM intents WHERE id=? AND brain_id=?', intent_id, p.brain_id)
    return dict(found[0], constraints=json.loads(found[0]['constraints_json'] or '[]')) if found else None


def set_run_state(self, p, goal_id, run_state, reason=''):
    with self._Tx(self) as c:
        store = self.units.service.store
        store.set_state(c, store.load(c, goal_id), run_state, reason, p.by)
        self.units.book.refresh(goal_id, c)


def clear_block(self, p, goal_id, reason, wake='resumed'):
    if self.run_state(p, goal_id).get('block_reason') != reason:
        return False
    set_run_state(self, p, goal_id, 'ready')
    return True


def notice_text(goal, kind, payload, presentation=None):
    return RS.shared().units.notices.compose(goal.id, kind, payload, (presentation or {}).get('detail', 'full'))


def close_stuck(self, now=None):
    before = _rows(self, "SELECT id FROM goals WHERE status='active' ORDER BY created_at")
    self.units.heart.close_stuck(now)
    gone = {r['id'] for r in _rows(self, "SELECT id FROM goals WHERE status='cancelled'")}
    return [r['id'] for r in before if r['id'] in gone]


def artifact_ref_of(store, p, goal, brain_root=''):
    return store.units.service.cards.get(p.brain_id, goal.id)['artifact_ref'] or ''


def link_evidence(self, p, goal_id, revision, evidence_id, kind, content_hash='', action_id=''):
    with self._Tx(self) as c:
        self.units.service.store.link_evidence(c, {'id': goal_id}, revision, evidence_id, kind, content_hash,
                                               action_id)


def add_calls_used(self, p, goal_id, n=1):
    with self._Tx(self) as c:
        c.execute('UPDATE goals SET calls_used=calls_used+? WHERE id=?', (n, goal_id))


def fit_status(self, p, goal_id, revision=None):
    return goal_view(self, p, goal_id)['fit']


def publish_latest(goal, deps, now):
    units = units_of(deps)
    live = units.service.store.get(goal.id)
    with deps.store._reader() as c:
        ready = units.scope.republishable(c, live)
    return units.scope.publish(live, ready, lambda: '') if ready else {'status': 'none'}


def evaluate(goal, refs, deps):
    """How the goal's product stands right now, judged and thrown away."""
    import goal_check

    service = units_of(deps).service
    with deps.store._reader() as c:
        live = service.store.load(c, goal.id)
        report = goal_check.judge(service.p, c, live, goal_check.Files(live['brain_id']))
    return SimpleNamespace(verdict=report['verdict'], criterion_results=report['results'])


def observe(goal, deps):
    service = units_of(deps).service
    return tuple(service.guards(service.store.get(goal.id)))


def validate_proposal(args, text, user_unsure=False, prior=None, notes=None, source_ref=''):
    """The frame a proposal gives, or GoalRejected."""
    args = dict(args, user_unsure=bool(user_unsure or args.get('user_unsure')))
    said = notes if notes is not None else []
    try:
        if prior is None:
            return goal_frame.build(args, text, source_ref, localefmt.tz(), goal_host.say)[0]
        old = {k: getattr(prior, k) for k in ('understanding', 'stage', 'mode', 'horizon', 'relevant_quote')}
        old.update({k: list(getattr(prior, k)) for k in (
            'criteria', 'targets', 'constraints', 'assumptions', 'open_questions', 'guards')})
        frame, refused, more = goal_frame.revise(
            dict(old, guard_seq=len(old['guards'])), args, text, source_ref, localefmt.tz(), goal_host.say)
        said.extend(refused + more)
        return frame
    except FrameError as error:
        raise R.GoalRejected(str(error)) from error


def source_observations(self, p, goal_id):
    return _rows(self, 'SELECT * FROM source_observations WHERE goal_id=? ORDER BY rowid', goal_id)


def drop_directive(self, p, goal_id, revision, field, key):
    return apply_command(self, p, goal_id, 'drop_directive',
                         {'expected_revision': revision, 'field': field, 'key': key})


def clear_wake(self, p, goal_id, kind):
    with self._Tx(self) as c:
        c.execute('DELETE FROM wakeups WHERE goal_id=? AND kind=?', (goal_id, kind))


def supersede_timers(self, p, goal_id, slots, revision=None):
    self.units.book.cancel(goal_id, slots)


def set_wake(self, p, goal_id, kind, due_at, reason=''):
    with self._Tx(self) as c:
        self._wake(c, goal_id, p.brain_id, kind, due_at, reason)


def due_wakeups(self, now, limit=20):
    return _rows(self, 'SELECT * FROM wakeups WHERE due_at<=? ORDER BY due_at, rowid LIMIT ?', now, limit)


def claim_wake(self, p, goal_id, kind, due_at, until):
    with self._Tx(self) as c:
        return c.execute("UPDATE wakeups SET due_at=?, reason='running:gone' WHERE goal_id=? AND kind=? AND due_at=?",
                         (until, goal_id, kind, due_at)).rowcount == 1


def mark_engine(self, p, action_id, now=None):
    goal_id = _rows(self, 'SELECT goal_id FROM actions WHERE id=?', action_id)[0]['goal_id']
    self.units.service.work.note(action_id, model_called=True) if hasattr(
        self.units.service.work, 'note') else None
    return goal_id


def agent_intent(goal, deps):
    pin = deps.store.agent_by_key(goal.brain_id, goal.agent_key)
    return {'agent_key': goal.agent_key, 'agent_config_version': pin['config_version']}


def handoff_agent(self, p, goal_id, revision):
    found = _rows(self, 'SELECT agent_key, agent_config_version FROM handoff_agents WHERE goal_id=? '
                        'AND revision=?', goal_id, revision)
    return found[0] if found else None


def cancel(self, p, goal_id, seen_revision=None):
    if p.kind != 'owner':
        raise PermissionError('owner only')
    return apply_command(self, p, goal_id, 'cancel', {'expected_revision': seen_revision})['ok']


async def drain_outbox(store, notify, limit=50, already=None):
    """Deliver what waits through `notify(goal, kind, text, card=, quiet=)`."""
    from goal_heart import call

    async def send(message):
        goal = store.units._record_of(message['goal_id'])
        more = {'quiet': True} if message['quiet'] else {}
        return await notify(goal, message['kind'], message['text'], card=message['card'], **more)

    return await store.units.notices.deliver(send, call)


def notice(self, p, goal_id, kind, payload, idem):
    return self.units.notices.post(goal_id, kind, payload, idem)


# ---- plain reads of the store file ----------------------------------------------------------

def _rows(self, sql, *args):
    with self._reader() as c:
        return [dict(r) for r in c.execute(sql, args)]


def _visible(self, p, goal_id):
    return self.get(p, goal_id) is not None


def find_by_key(self, p, key):
    found = _rows(self, 'SELECT id FROM goals WHERE brain_id=? AND idempotency_key=?', p.brain_id, key)
    return self.get(p, found[0]['id']) if found else None


def events(self, p, goal_id, limit=500):
    if not _visible(self, p, goal_id):
        return []
    return [dict(r, payload=json.loads(r['payload_json'] or '{}')) for r in _rows(
        self, 'SELECT * FROM goal_events WHERE goal_id=? ORDER BY id LIMIT ?', goal_id, limit)]


def evidence_for(self, p, goal_id, revision, kind=None):
    return [r for r in _rows(self, 'SELECT * FROM evidence_links WHERE goal_id=? AND revision=? '
                                   'ORDER BY created_at, rowid', goal_id, revision)
            if kind in (None, r['kind']) and _visible(self, p, goal_id)]


def actions(self, p, goal_id):
    return [self._action(r) for r in _rows(
        self, 'SELECT * FROM actions WHERE goal_id=? ORDER BY created_at, rowid', goal_id)]


def get_action(self, p, action_id):
    found = _rows(self, 'SELECT * FROM actions WHERE id=?', action_id)
    return self._action(found[0]) if found else None


def handoff(self, p, goal_id, revision):
    found = _rows(self, 'SELECT * FROM handoffs WHERE goal_id=? AND revision=?', goal_id, revision)
    return found[0] if found else None


def wakes(self, p, goal_id):
    return self.units.book.schedule(p.brain_id, goal_id)


def wake_log(self, p, goal_id, limit=200):
    return [dict(r, codes=json.loads(r['codes_json'] or '[]'))
            for r in self.units.book.log(p.brain_id, goal_id, limit)]


def assessments(self, p, goal_id):
    return [dict(json.loads(r['payload_json']), id=r['id'], verdict=r['verdict']) for r in _rows(
        self, 'SELECT * FROM assessments WHERE goal_id=? ORDER BY id', goal_id)]


def outbox_pending(self, limit=50):
    return [dict(r, payload=json.loads(r['payload_json'])) for r in _rows(
        self, 'SELECT * FROM outbox WHERE delivered_at IS NULL ORDER BY id LIMIT ?', limit)]


def get_revision(self, p, goal_id, revision):
    found = self.revision_record(p, goal_id, revision)
    return found['frame'] if found else None


def chain_state(self, p, goal_id, revision):
    return SimpleNamespace(**self.units.book.ledger.progress(goal_id, revision))


def set_paused(self, p, goal_id, paused):
    goal = self.get(p, goal_id)
    if p.kind != 'owner':
        raise PermissionError('owner only')
    _wait_for(command(self, p, goal_id, 'pause' if paused else 'resume', {
        'expected_revision': goal.revision}))


def _wait_for(work):
    """Run a coroutine to its end, also from inside a scripted engine whose loop is running."""
    found = []

    def run():
        try:
            found.append((asyncio.run(work), None))
        except BaseException as error:
            found.append((None, error))

    runner = threading.Thread(target=run)
    runner.start()
    runner.join()
    answer, error = found[0]
    if error is not None:
        raise error
    return answer


async def command(store, p, goal_id, name, body, deps=None):
    units = units_of(deps) if deps else store.units
    return await units.service.owner.command(p.brain_id, goal_id, dict(body, command=name), p.by)


def apply_command(store, owner, goal_id, name, payload, brain_root='', engine_probe=None):
    given = goal_host.HOST.engine_factory
    if engine_probe is not None:
        ready = SimpleNamespace(is_available=lambda: True)
        goal_host.HOST.engine_factory = lambda system, tag='': (
            None if engine_probe() else ready, {'blocked': engine_probe()})
    try:
        answer = _wait_for(command(store, owner, goal_id, name, payload or {}))
        answer.pop('goal', None)
        return answer
    except Refused as error:
        _raise(error)
    finally:
        goal_host.HOST.engine_factory = given


def apply_feedback(store, owner, goal_id, kind, payload, brain_root=''):
    try:
        return store.units.service.owner.feedback(
            owner.brain_id, goal_id, dict(payload or {}, kind=kind), owner.by)
    except Refused as error:
        _raise(error)


def goal_view(store, p, goal_id, brain_root=''):
    return store.units.service.cards.get(p.brain_id, goal_id)


def record_feedback(self, p, goal_id, revision, kind, data=None, idempotency_key=None):
    body = dict(data or {}, expected_revision=revision)
    if idempotency_key:
        body['idempotency_key'] = idempotency_key
    return apply_feedback(self, p, goal_id, kind, body)


class CallBudget:
    """How many model calls a scripted goal former may spend; the units count for themselves."""

    def __init__(self, max_calls):
        self.max_calls = max_calls


def install():
    for name in ('find_by_key', 'events', 'evidence_for', 'actions', 'get_action', 'handoff', 'wakes',
                 'wake_log', 'assessments', 'outbox_pending', 'get_revision', 'chain_state', 'set_paused',
                 'record_feedback', 'finish_handoff', 'handoff_agent', 'notice',
                 'cancel', 'get_intent', 'set_run_state', 'clear_block',
                 'close_stuck', 'revise', 'add_intent',
                 'supersede_timers', 'set_wake', 'due_wakeups', 'claim_wake', 'mark_engine',
                 'source_observations', 'clear_wake', 'drop_directive',
                 'link_evidence', 'add_calls_used', 'fit_status'):
        setattr(RS.GoalStore, name, globals()[name])
    for name in ('form_goal', 'revise_goal', 'advance', 'tick', 'handoff_after_turn', 'apply_command',
                 'apply_feedback', 'goal_view', 'CallBudget', 'note_turn_event',
                 'route_after_turn', 'drain_outbox', 'notice_text',
                 'validate_proposal'):
        setattr(R, name, globals()[name])
    R._reconcile, R._artifact_ref_of = reconcile, artifact_ref_of
    R._publish_latest, R._agent_intent = publish_latest, agent_intent
    R._chain = lambda store, p, goal: chain_state(store, p, goal.id, goal.revision)
    R.HANDOFF_POLL_S, R.REVIEW_MIN_S, R.evaluate_artifact, R.observe_guards = 30, 6 * 3600, evaluate, observe
    R.HANDOFF_HOLD_S, R.BOOT_ID = HOLD, goal_host.PROCESS
    R.STALL_LIMIT, R.LEASE = goal_policy.STALL_LIMIT, goal_work.LEASE
    R.parse_goal_blocks, R.new_id = __import__('goal_text').markers, goal_store.new_id


install()
