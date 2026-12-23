"""What the team room is handed from the rest of the server: one small class per port of `team_kit.Ports`.

Every method here is called on a worker thread. Stores are reached through `api` (`team_api.TeamApi`), which opens
them on first use, so building the room touches no file.
"""

from __future__ import annotations

import json
import logging
import time
from contextlib import contextmanager

import team_approval
import team_gate
import turn_context
from reaction_values import AXIS_LABEL, REACTION_EMOJI
from team_job_views import JobViews

log = logging.getLogger('naota.team')

PROFILE_TTL_S = 1.0  # one turn asks for the same profile several times in a row
FOLDER_TTL_S = 5.0
FEEDBACK_READ = 15
NOTE_CODES = ('team_paused', 'no_leader', 'daily_cap')
EXCERPT = 160
UNREVIEWED = ('pending_review', 'reviewing', 'waiting_quota')
REASON_LABEL = dict(
    on_point='Đúng ý', wrong_facts='Sai dữ kiện', missing='Thiếu ý', too_long='Quá dài', unclear='Khó hiểu',
    off_topic='Lạc đề',
)


def _whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


class Kept:
    """Answers of a lookup, kept for a moment."""

    def __init__(self, ttl_s, look):
        self.ttl_s, self.look, self.rows = ttl_s, look, {}

    def get(self, key):
        at, value = self.rows.get(key, (None, None))
        if at is None or time.monotonic() - at >= self.ttl_s:
            value = self.look(key)
            if len(self.rows) > 500:
                self.rows.clear()
            self.rows[key] = (time.monotonic(), value)
        return value


class Teams:
    """Teams, members, limits and the log."""

    def __init__(self, api):
        self.api = api
        self._folders = Kept(FOLDER_TTL_S, self._folder)

    def _folder(self, team_id):
        look = self.api.deps.work_dir
        try:
            return str(look(self.api.team_row(team_id)) or '') if look else ''
        except Exception:  # noqa: BLE001 - unreadable folder link: work in the brain instead
            return ''

    def get(self, team_id):
        row = self.api.team_row(team_id)
        if not row:
            return None
        policy = self.api.quality.policy(team_id)
        return {
            'id': row['team_id'], 'name': row['name'], 'description': row['description'], 'brain': row['brain_id'],
            'session_id': row['session_id'], 'leader_key': row['leader_key'], 'status': row['status'],
            'authority': row['work_mode'], 'notify': not row['muted'], 'folder': self._folders.get(team_id),
            'quality': {
                'enabled': policy['enabled'], 'mode': policy['limit_migration'],
                'chosen_at': policy.get('limit_migrated_event') or 0,
            },
        }

    def members(self, team_id):
        rows = self.api.teams().members(team_id)
        return [{'agent_key': row['agent_key'], 'slug': row['slug_at_join']} for row in rows]

    def is_member(self, team_id, key):
        return self.api.teams().is_active_member(team_id, key)

    def limits(self, team_id, key=''):
        runner = self.api.runner()
        return runner._caps(runner._team(team_id), key or None)

    def raise_limit(self, team_id, name, value):
        """Raise the limit that was hit: in the leader's grant when the grant is what sets it."""
        teams = self.api.teams()
        live = teams.active_authority(team_id)
        grant = (live or {}).get('grant') or {}
        if live and _whole((grant.get('caps') or {}).get(name)):
            ceiling = (grant.get('ceilings') or {}).get(name)
            lift = {name: value} if _whole(ceiling) and ceiling < value else None
            teams.update_authority_caps(live['id'], {name: value}, 'owner', ceilings=lift)
        else:
            self.api.service.set_caps(team_id, {name: value})

    def caps_reset_since(self, team_id, event_id):
        return set(self.api.service.store.owner_caps(team_id, event_id))

    def authority_cap(self, team_id, name):
        grant = (self.api.teams().active_authority(team_id) or {}).get('grant') or {}
        set_to = [(grant.get(box) or {}).get(name) for box in ('caps', 'ceilings')]
        return min((value for value in set_to if _whole(value)), default=None)

    def touch(self, team_id):
        self.api.service.store.touch(team_id)

    def owner_seen(self, team_id, message_id):
        self.api.service.opened(team_id)

    def archive(self, team_id):
        with self.api.service.store.write() as con:
            con.execute("UPDATE teams SET status='archived', updated_at=? WHERE team_id=?", (time.time(), team_id))
        self.log(team_id, 'updated', 'host', {'status': 'active'}, {'status': 'archived'})

    def open_ids(self):
        return [row['team_id'] for row in self.api.service.store.all_open()]

    def log(self, team_id, kind, by, before, after):
        self.api.service.store.add_event(team_id, kind, by, before, after)

    def events(self, team_id, kind, task_id='', limit=None):
        found = []
        for row in self._lines(team_id, kind, ' ORDER BY id DESC'):
            try:
                after = json.loads(row['after_json'] or '{}')
            except ValueError:
                continue
            if not task_id or after.get('task_id') == task_id:
                found.append({'after': after, 'created_at': row['created_at']})
                if limit and len(found) >= limit:
                    break
        return found

    def count_events(self, team_id, kind, by_prefix='', since=0.0):
        rows = self._lines(team_id, kind, ' AND created_at >= ?', since)
        return sum(1 for row in rows if str(row['by']).startswith(by_prefix))

    def _lines(self, team_id, kind, more, *args):
        return self.api.teams()._read(
            f'SELECT * FROM team_events WHERE team_id=? AND kind=?{more}', (team_id, kind, *args)
        )


class Agents:
    def __init__(self, api):
        self.api = api
        self._profiles = Kept(PROFILE_TTL_S, self._profile)

    def get(self, key):
        found = self._profiles.get(key) if key else None
        return dict(found) if found else None

    def _profile(self, key):
        brain = self.api.brain_of_agent(key)
        info = self.api.deps.agent_info(brain, key) if brain else None
        return info and {
            'key': key, 'slug': info.get('slug'), 'name': info.get('name'),
            'system_prompt': info.get('system') or '', 'model': info.get('model') or '',
            'provider': info.get('model_provider') or '', 'effort': info.get('reasoning') or None,
        }


class Sessions:
    """The conversation store, by message id."""

    def __init__(self, api):
        self.api = api

    @property
    def store(self):
        return self.api.deps.session_store()

    def exists(self, sid):
        return self.store.get_session(sid) is not None

    def add(self, sid, role, content, author_kind, author_ref='', reply_to=None, task_id=None, step_id=None,
            meta=None, client_msg_id=None):
        if author_kind == 'owner' and meta:
            # Codes are for the page that sent the message; only sentences are shown under it.
            meta = {**meta, 'notes': [note for note in meta.get('notes') or [] if note not in NOTE_CODES]}
        return self.store.append_team_message(
            sid, role, content, author_kind=author_kind, author_ref=author_ref or '', reply_to=reply_to,
            task_id=task_id, step_id=step_id, meta=meta, client_msg_id=client_msg_id or None)

    def get(self, message_id):
        return next(iter(self.many([message_id])), None)

    def many(self, message_ids):
        return self.store.team_messages_by_id(message_ids)

    def by_client(self, sid, client_id):
        return self.store.message_by_client_id(sid, client_id)

    def page(self, sid, before_ts=None, before_id=None, limit=30):
        before = None if before_ts is None or before_id is None else (before_ts, before_id)
        return self.store.team_messages_before(sid, before, limit)

    def count(self, sid):
        return self.store.team_message_count(sid)

    def pinned(self, sid, limit):
        return self.store.team_decisions(sid, limit)

    def last_by(self, sid, key):
        found = self.store.last_message_id_by(sid, key)
        return {'id': found} if found else None

    def of_task(self, task_id, after_id=0):
        job = self.api.deps.task_store().get_task(task_id) or {}
        team = self.api.team_row(job.get('team_id') or '')
        rows = self.store.team_messages_of_task(team['session_id'], task_id, 500) if team else []
        return [row for row in rows if row['id'] > (after_id or 0)]

    def patch_meta(self, message_id, patch):
        message = self.get(message_id)
        if message:
            self.store.update_team_message_meta(message['session_id'], message_id, patch)


class Jobs:
    """The team lane of the job store."""

    def __init__(self, api):
        self.api = api

    @property
    def store(self):
        return self.api.deps.task_store()

    def enqueue(self, team, title, intent, source_ref, assignee_key='', coordinator_key='', created_by='owner'):
        return self.store.enqueue_team(
            team['brain'], team['id'], title, intent, source_ref=source_ref, assignee_key=assignee_key,
            coordinator_key=coordinator_key, chat_id=f"team:{team['id']}", created_by=created_by)

    def get(self, task_id):
        job = self.store.get_task(task_id) if task_id else None
        return job if job and job.get('lane') == 'team' else None

    def titles(self, team_id, task_ids):
        jobs = (self.get(task_id) for task_id in task_ids)
        return {job['id']: job.get('title') or '' for job in jobs if job and job['team_id'] == team_id}

    def queue(self, team_id):
        return self.store.team_queue(team_id)

    def waiting_teams(self):
        return self.store.teams_with_waiting()

    def by_status(self, status, team_id=None):
        rows = self.store.team_tasks_by_status(status)
        return [row for row in rows if team_id is None or row['team_id'] == team_id]

    def claim(self, task_id, owner, lease_s, max_teams=None, max_jobs=None, alone=False, version=None):
        job = self.get(task_id)
        return job and self.store.claim_team_next(
            job['team_id'], owner, lease_s, max_running=1 if alone else max_jobs, task_id=task_id,
            max_teams=max_teams, expected_version=version)

    def renew(self, task_id, owner, lease_s):
        return self.store.team_heartbeat(task_id, owner, lease_s)

    def owns(self, task_id, owner):
        job = self.get(task_id) or {}
        return job.get('status') == 'team_running' and job.get('claimed_by') == owner

    def _held_by(self, task_id, owner):
        job = self.get(task_id) or {}
        return job if owner is None or (job.get('claimed_by') or '') == owner else {}

    def release(self, task_id, owner):
        return bool(self._held_by(task_id, owner)) and self.store.team_requeue(task_id) is not None

    def block(self, task_id, kind, reason, owner=None, not_before=0):
        job = self._held_by(task_id, owner)
        if not job:
            return False
        if kind == 'waiting_user':
            card = self.api.runner().approvals.pending_for_task(task_id)
            reason = 'Chờ chủ nhóm duyệt: ' + str(card['title']) if card else reason
        move = self.store.team_reblock if job['status'] == 'team_blocked' else self.store.team_block
        done = move(task_id, kind, reason) is not None
        if done:
            self.store.team_set_retry_at(task_id, not_before or 0)
        return done

    def unblock(self, task_id, kinds=None):
        job = self.get(task_id) or {}
        if job.get('status') != 'team_blocked' or (kinds is not None and job.get('block_kind') not in kinds):
            return False
        return self.store.team_unblock(task_id) is not None

    def finish(self, task_id, revision, result, owner):
        job = self._held_by(task_id, owner)
        return bool(job) and self.store.team_finish(task_id, result, expected_rev=revision) is not None

    def cancel(self, task_id):
        return self.store.team_cancel(task_id, 'chủ nhóm huỷ')

    def amend(self, task_id, text):
        return self.store.team_amend(task_id, text)

    def set_coordinator(self, task_id, key):
        self.store.team_set_coordinator(task_id, key)

    def prioritize(self, team_id, task_id, on, version):
        import task_store

        try:
            self.store.team_priority(task_id, on, int(version or 0))
        except task_store.QueueConflict:
            return 'changed'
        except task_store.QueueError:
            return 'gone'
        return 'ok'

    def due_retries(self, now):
        return self.store.team_retry_due('auto_retry', now)

    def unfinished(self, team_id, limit):
        return self.store.team_open_brief(team_id, limit)

    def ended(self, team_id, limit):
        return self.store.team_history(team_id, limit)


class Ledger:
    """The call ledger the whole server shares (`agent_ledger.TeamCeiling`), booked next to `team_turns`."""

    def __init__(self, api):
        self.api = api
        self._book = None

    @property
    def book(self):
        if self._book is None:
            self._book = self.api.deps.ceiling()
        return self._book

    def _turn(self, turn_id):
        return self.api.teams().turn(turn_id) or {}

    def capped(self):
        return bool(self.book.enabled())

    def reserve(self, turn_id, team_id, key, at):
        brain = (self.api.team_row(team_id) or {}).get('brain_id') or ''
        entry = dict(self._turn(turn_id), turn_id=turn_id, team_id=team_id, agent_key=key, brain_id=brain)
        return self.book.reserve(entry)

    def mark(self, turn_id, at):
        turn = self._turn(turn_id)
        self.book.mark(turn_id, turn.get('engine') or '', turn.get('model') or '')

    def settle(self, turn_id, status):
        turn = self._turn(turn_id)
        self.book.settle(turn_id, status, turn.get('tokens_in'), turn.get('tokens_out'), turn.get('cost_usd'))

    def refund(self, turn_id):
        self.book.refund(turn_id)

    def reconcile(self, store):
        self.book.reconcile(self.api.teams())


class Gate:
    """The tool gate of a step whose team asks before acting outside (`team_gate`)."""

    def __init__(self, api, support, usable):
        self.api, self._support, self._usable = api, support, usable

    def can_gate(self, provider):
        answer = self._support(provider)
        return bool(answer['ok']), answer.get('reason') or ''

    def usable(self):
        return self._usable()

    def open(self, team, task, step, turn_id):
        store = self.api.runner().approvals
        return team_gate.open_gate(store, team['id'], task['id'], (step or {}).get('step_id') or '').gate_id

    def close(self, gate_id):
        return team_gate.close_gate(gate_id)


class Context:
    """Extra reading of a turn: documents, skills, memories, lessons."""

    def __init__(self, api):
        self.api = api

    def documents(self, team_id, with_tools):
        look, team = self.api.deps.docs_block, self.api.team_row(team_id)
        if not look or not team:
            return ''
        return (look(team, tools=True) if with_tools else look(team)) or ''

    def skill(self, team_id, name):
        look, team = self.api.deps.skill_block, self.api.team_row(team_id)
        return (look(team, [name]) if look and team else '') or ''

    def recall(self, key, query):
        look = self.api.deps.recall_block
        return (look(self.api.brain_of_agent(key), key, query) if look and query.strip() else '') or ''

    def team_lessons(self, key, team_id):
        import agent_lessons as lessons

        learning = self.api.runner().learning
        if learning is None:
            return ''
        lines = learning.lesson_lines(team_id, key)
        head = [lessons.LESSON_HEADER_TEAM, *lines, lessons.LESSON_NOTE] if lines else []
        return '\n'.join([*head, lessons.TEAM_LESSON_RULE])

    def peer_notes(self, key, team_id):
        import agent_lessons as lessons

        runner = self.api.runner()
        if runner.learning is None:
            return '', []
        lines, ids = runner.learning.peer_lines(team_id, key, runner.room.kit.name_or_gone)
        return '\n'.join([*lines, lessons.PEER_NOTE]) if lines else '', ids

    def notes_delivered(self, key, team_id, ids, turn_id):
        self.api.runner().learning.delivered(ids, f'turn:{turn_id}')

    def credit(self, message_id):
        """Whose work the owner's reactions credited in a merged result."""
        reader = self.api.deps.contrib_reader
        found = self.api.teams()._read_one('SELECT step_id FROM team_steps WHERE result_msg_id=?', (message_id,))
        rows = reader(f"step:{found['step_id']}") if reader and found else []
        name = self.api.room.kit.name_or_gone
        return ', '.join(f"{name(row['agent_key'])} {round(float(row.get('share') or 0) * 100)}%" for row in rows or [])


class Feedback:
    """Reactions of the owner and of teammates, and remarks between teammates."""

    def __init__(self, api):
        self.api = api

    def _items(self, rows):
        messages = {m['id']: m for m in Sessions(self.api).many([row['message_id'] for row in rows])}
        items = []
        for row in rows:
            message = messages.get(row['message_id'])
            if message is None:
                continue  # the message is gone: the feedback has no context left
            by = 'owner' if row['reactor'] == 'owner' else str(row['reactor'])[6:]
            value = f"{REACTION_EMOJI.get(row['value'], '')} ({row['value']})" if row['value'] else ''
            reasons = [REASON_LABEL.get(code, code) for code in row['reasons']]
            if row.get('axis'):
                reasons.append(AXIS_LABEL.get(row['axis'], row['axis']))
            items.append({
                'id': f"{row['message_id']}:{row['reactor']}", 'by': by, 'at': row['updated_at'],
                'message_id': row['message_id'], 'excerpt': str(message.get('content') or '')[:EXCERPT],
                'value': value, 'reasons': reasons, 'comment': row['comment'],
            })
        return items

    def about(self, team_id, key, since):
        teams = self.api.teams()
        rows = teams.recent_feedback(team_id, key, since, FEEDBACK_READ)
        # A bare emoji of an assistant is a gesture, never something to learn from.
        rows += teams.recent_feedback(team_id, key, since, FEEDBACK_READ, reactor='agent:%', feedback_only=True)
        return self._items(rows)

    def unseen(self, team_id, limit):
        return self._items(self.api.teams().unconsumed_feedback(team_id, UNREVIEWED, limit))

    def on_messages(self, message_ids):
        runner, found, by_session = self.api.runner(), {}, {}
        for message in Sessions(self.api).many(message_ids):
            by_session.setdefault(message['session_id'], []).append(message['id'])
        for sid, ids in by_session.items():
            mine, theirs = self.api.teams().reactions_for(sid, ids), self.api.teams().agent_reactions_for(sid, ids)
            for mid in ids:
                chips = runner.agent_reactions_view({}, theirs.get(mid))
                found[mid] = {'reaction': mine.get(mid), 'agent_reactions': chips}
        return found

    def react(self, facts, value, reasons, comment):
        runner, notes = self.api.runner(), []
        op = {'message_id': facts['message_id'], 'value': value, 'reasons': reasons, 'comment': comment}
        done = runner._agent_react(facts['team_id'], facts['agent_key'], op, notes, facts['nonce'])
        if done is None:
            raise ValueError(' '.join(notes))
        team = runner._team(facts['team_id'])
        message = runner.sessions.team_message(team['session_id'], facts['message_id'])
        runner._push_message(facts['team_id'], runner.message_view(team, message))

    def peer_note(self, facts, note, deliver):
        notes, held = [], ''
        if not deliver:
            still = self.api.teams().is_active_member(facts['team_id'], facts['agent_key'])
            held = 'late' if still else 'member_left'
        op = {'message_id': facts['message_id'], 'note': note}
        self.api.runner()._peer_feedback_op(
            facts['team_id'], facts['agent_key'], '', op, notes, facts['nonce'], facts['turn_id'], held)
        if notes:
            raise ValueError(' '.join(notes))


class LeaderOps:
    """What a leader the owner trusts with full authority may read and do."""

    def __init__(self, api):
        self.api = api

    def describe(self, team_id, authority_id):
        runner = self.api.runner()
        live = runner.teams.active_authority(team_id)
        if not live or live['id'] != authority_id:
            return ''
        return '\n'.join(runner._authority_lines(runner._team(team_id), live, live['leader_key']))

    def run(self, team_id, key, turn_id, authority_id, ops):
        runner, notes = self.api.runner(), []
        for op in ops:
            runner._apply_admin(team_id, key, op, notes, op.get('nonce') or turn_id, authority_pin=authority_id)
        runner._state(team_id)
        self.api.room.jobs.wake()
        return notes


class Judge:
    """The per-assistant judge: who may speak up unasked, and what lifts a wait."""

    EVENTS = {'owner_message': 'owner_message', 'turn_done': 'speaker_done', 'job_changed': 'job_change'}

    def __init__(self, api):
        self.api = api

    def _sent(self, team_id, message_id):
        runner = self.api.runner()
        team = runner._team(team_id)
        message = runner.sessions.team_message(team['session_id'], message_id) or {}
        return runner, team, message.get('content') or ''

    def hint(self, team_id, text, called):
        runner = self.api.runner()
        return runner._judge_hint(runner._team(team_id), text, list(called))

    def addressed(self, team_id, message_id, keys):
        runner, team, text = self._sent(team_id, message_id)
        runner._judge_direct(team, message_id, text, keys)

    def consider(self, team_id, message_id):
        runner, _team, text = self._sent(team_id, message_id)
        rows = self.api.room.replies.store.of(team_id, [message_id]).get(message_id, [])
        runner._spawn_bg(self._consider(runner, {
            'team_id': team_id, 'message_id': message_id, 'text': text,
            'addressed': [row['agent_key'] for row in rows],
        }))

    @staticmethod
    async def _consider(runner, sent):
        try:
            await runner.run_judge(sent)
        except Exception as exc:  # noqa: BLE001 - a judge failure leaves the direct answers alone
            log.warning('team judge failed for %s: %s: %s', sent['message_id'], type(exc).__name__, exc)

    def event(self, team_id, kind, facts):
        self.api.runner()._judge_release(team_id, dict(facts, kind=self.EVENTS[kind]))

    def posted(self, facts):
        runner = self.api.runner()
        task = runner.tasks.get_task(facts['task_id']) if facts['task_id'] else None
        step = runner.teams.step(facts['step_id']) if facts['step_id'] else None
        out = {'message_id': facts['message_id'], 'applied': facts['applied'], 'ask_peer': facts['asks']}
        runner._judge_after_accept(
            facts['team_id'], facts['agent_key'], facts['role'], task, step, facts['reply_to'], out,
            {'agent_key': facts['agent_key']})

    def volunteer_info(self, team_id, message_id, key):
        found = self.api.runner()._volunteer_decision(team_id, message_id, key)
        if not found:
            return None
        asks = found.get('kind') == 'clarify'
        return {'clarify': asks, 'missing': str(found.get('ask_clarify') or '') if asks else ''}

    def outcome(self, team_id, message_id, key, result_id):
        runner = self.api.runner()
        found = runner._volunteer_decision(team_id, message_id, key)
        if found and result_id:
            # A turn that failed before had been written down as silence; this one did speak.
            silent = found.get('verdict') == 'silent'
            write = runner.judge.restore_volunteer if silent else runner.judge.note_message
            write(found['decision_id'], f'msg:{int(result_id)}')
        elif found:
            runner.judge.demote(found['decision_id'], 'turn_blocked')


class Signals:
    """Evidence of usefulness for the assistants' pulse (`feedback_projector`)."""

    def __init__(self, api):
        self.api = api

    def emit(self, good, shares, source, team_id):
        runner = self.api.runner()
        kind, _, rest = source.partition(':')
        if kind == 'job':
            task_id = rest.rpartition(':')[0]
            job = runner.tasks.get_task(task_id) or {}
            if job.get('status') == 'cancelled':
                runner.pulse_task_event('cancel', team_id, [], f'cancel:{task_id}', shares=shares)
            else:
                runner.pulse_task_event('revise', team_id, [], f"revise:{task_id}:{job.get('team_rev')}", shares=shares)
            return
        message_id = int(rest)
        sid = (runner.teams.get(team_id) or {}).get('session_id')
        event = 'decision' if kind == 'decision' else 'accept' if good else 'reject'
        runner.pulse_task_event(
            event, team_id, [], f'{event}:{team_id}:{message_id}', f'team:{sid}:{message_id}',
            wake_why='new_job' if event == 'accept' else '', shares=shares)
        if event != 'decision':
            message = runner.sessions.team_message(sid, message_id) or {}
            made = (message.get('meta') or {}).get('proposal_task') or ''
            decided = ('accepted', made) if good else ('rejected',)
            runner._pulse('pulse_proposal_decided', f'team:{team_id}', message_id, *decided)

    def retract(self, source):
        message_id = int(source.rpartition(':')[2])
        message = Sessions(self.api).get(message_id) or {}
        team = self.api.teams().by_session(message.get('session_id') or '')
        if team:
            self.api.runner()._pulse('void_task_event', f"decision:{team['team_id']}:{message_id}")

    def wake(self, key, team_id, as_job):
        why = 'new_job' if as_job else 'direct_call'
        self.api.runner()._pulse('pulse_wake', key, f'team:{team_id}', why)


class Docs:
    def __init__(self, api):
        self.api = api

    def take(self, team, files, message_id):
        look = self.api.deps.attach
        return look(self.api.team_row(team['id']), [f for f in files if isinstance(f, dict)]) if look else []

    def room(self, team_id):
        import sessions

        sid = (self.api.team_row(team_id) or {}).get('session_id') or ''
        return {'max': sessions.SESSION_ASSETS_MAX, 'used': len(self.api.deps.session_store().list_session_files(sid))}

    def describe(self, team_id, files, caption):
        look = self.api.deps.describe
        if look:
            self.api.main.wait(look(self.api.team_row(team_id), files, caption))


class Approval:
    """Cards the owner answers before a step may go on."""

    def __init__(self, api):
        self.api = api

    def prompt(self, team, step):
        import team_runner

        notes = [team_runner.APPROVAL_HINT]
        if step['kind'] in ('work', 'help') and team['authority'] != team_gate.FULL:
            notes.insert(0, team_runner.GATED_NOTE)
        return '\n'.join(notes) + self.api.runner()._approved_block(step)

    def review(self, team, task, step, message_id, text, asks, gate_report, parts):
        runner = self.api.runner()
        wanted = [parsed for parsed in map(team_approval.parse_request, asks) if parsed]
        extra = {'approval_request': wanted[0]} if wanted else {}
        out = {'text': text, 'message_id': message_id, 'gate': gate_report, 'extra': extra}
        return runner.review_step(runner._team(team['id']), task, step, out, parts)

    def step_done(self, card_id, step):
        runner = self.api.runner()
        runner._release_approval(runner._team(step['team_id']), step['task_id'], card_id, step['step_id'], 'step_done')

    def carry(self, card_id, old_step_id, new_step_id):
        self.api.runner().approvals.granted_step(card_id, new_step_id)

    def expire(self, task_id):
        self.api.runner().close_cards(task_id)

    def asked(self, card_id, team_id):
        self.api.runner().approval_answered(team_id, str(card_id)[:80])


class AcceptanceDoor:
    def __init__(self, api):
        self.api = api

    def prepare(self, task):
        return self.api.acceptance.ensure(task['id'])

    def on_result(self, task, message_id, text):
        return None if self.api.acceptance.job_finished(task['id'], message_id) == 'done' else 'held'

    def expire(self, task_id):
        self.api.acceptance.revised(task_id)

    def resume(self):
        self.api.acceptance.sweep()

    def view(self, task_id):
        shape = self.api.acceptance.shape(task_id)
        return shape, bool(shape) and shape['completion_valid']


class Once:
    """Outside actions of a step whose end is not known (`once_ledger`)."""

    @staticmethod
    def unclear(key):
        import once_ledger

        return [str(row.get('target') or row.get('tool') or '').strip()[:160] for row in once_ledger.unknowns(key)]


class Marks:
    """What the owner archived or deleted from the lists of finished jobs."""

    def __init__(self, api):
        self.api = api

    def rows(self, team_id):
        import finished_marks

        brain = (self.api.team_row(team_id) or {}).get('brain_id')
        marks = finished_marks.of_brain(brain) if brain else {}
        return {key[5:]: mark for key, mark in marks.items() if key.startswith('team:')}

    def of_team(self, team_id):
        return {task_id: mark.get('state') for task_id, mark in self.rows(team_id).items()}


class ShownJobs(JobViews):
    """The Jobs tab, with the archive in the order the owner archived, as in an assistant's own tab."""

    def _ended(self, team_id):
        finished, archived = super()._ended(team_id)
        marks = self.kit.ports.marks.rows(team_id) if archived else {}
        dated = [dict(row, archived_at=(marks.get(row['task_id']) or {}).get('at')) for row in archived]
        return finished, sorted(dated, key=lambda row: row['archived_at'] or 0, reverse=True)


def split_shares(message_id, merger, makers):
    import agent_pulse

    return {key: part for key, part in agent_pulse.attribute(merger, makers).items() if key and part > 0}


@contextmanager
def tool_scope(facts):
    """The turn the hub and the tools of a step see: its gate, its do-once key, its place in the usage books."""
    import steer_inbox

    context = turn_context.make(
        'team', chat_id=facts['team_id'], team_gate=facts.get('gate_id') or '', job=facts.get('once_key') or '')
    token = turn_context.bind(context)
    # API engines find the owner's relayed words through this mark; Claude's hook uses the turn's tag.
    listening = steer_inbox._TURN_SID.set(f"team:{facts['team_id']}:{facts['agent_key']}")
    try:
        yield
    finally:
        steer_inbox._TURN_SID.reset(listening)
        turn_context.reset(token)


class Steer:
    """The owner's words reach a step while it runs (`steer_inbox`)."""

    def __init__(self, accepts):
        self.accepts = accepts

    def open(self, name, turn_id, on_read):
        import steer_inbox

        # `open` also marks the calling context; this thread is only borrowed, so take that back.
        steer_inbox._TURN_SID.reset(steer_inbox.INBOX.open(name, tag=turn_id))
        steer_inbox.INBOX.set_sink(name, on_read)

    def close(self, name, turn_id):
        import steer_inbox

        steer_inbox.INBOX.close(name, tag=turn_id)

    def send(self, name, text):
        import steer_inbox

        steer_inbox.INBOX.put(name, text)
