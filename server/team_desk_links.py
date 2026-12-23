"""What team management, acceptance and the `naota_team` tool are handed from the rest of the server
(`team_ports.TeamPorts`), over the stores and hooks that `team_api.TeamApi` holds.
"""

from __future__ import annotations

import inspect
from pathlib import Path

import localefmt
import turn_context
from team_ports import TeamPorts

DOCUMENTS_MAX = 10  # files, and separately links, taken by the create box
COUNTED = ('running', 'waiting', 'blocked')


class DeskPorts(TeamPorts):
    def __init__(self, api, lock, profile_lock):
        super().__init__()
        self.api = api
        self.accept_lock = lock
        self.profile_lock = profile_lock or self.profile_lock
        self.spawn, self.wait = api.main.spawn, api.main.wait
        if api.deps.check_command is not None:
            self.run_command = self._run_command

    # ---- general

    def pick(self, vi, en):
        return localefmt.chu(vi, en)

    def broadcast(self, packet):
        return self.api.push(packet)

    # ---- brains and assistants

    def brain_path(self, name):
        found = self.api.deps.brain_key(name or '')
        return found if found and Path(found).is_dir() else None

    def agents(self, brain):
        return self.api.deps.agents_meta(brain) or []

    def issue_key(self, brain, slug):
        return self.api.register_agent(brain, slug)

    def lookup_keys(self, brain, keys):
        registry = self.api.deps.resonance_store()
        many = getattr(registry, 'agents_by_keys', None)
        if callable(many):
            return many(brain, list(keys))
        rows = {key: registry.agent_by_key(brain, key) for key in keys}
        return {key: row for key, row in rows.items() if row}

    def agent_name(self, brain, ref):
        return self.api.room.kit.name(ref) or ''

    def owner_name(self):
        look = self.api.deps.owner_name
        return str(look() or '')[:80] if look else ''

    def avatar_ok(self, name):
        import avatar_upload

        return bool(avatar_upload.hop_le(name))

    # ---- chat

    @property
    def chats(self):
        return self.api.deps.session_store()

    def create_session(self, brain, team_id, title, channel):
        self.api.teams()  # opens (and upgrades) the store before the team is written
        return self.chats.create_session(brain=brain, channel=channel, title=title)

    def delete_session(self, session_id):
        self.chats.delete(session_id)
        # The chat's GitHub worktrees go too, except one still holding unsaved or unpushed work.
        from github_repos import forget_session
        from github_store import store

        forget_session(session_id)
        store().delete_session(session_id)

    def last_messages(self, session_ids):
        return self.chats.team_last_messages(session_ids)

    def unread_counts(self, since):
        return {sid: self.chats.team_unread(sid, at or 0) for sid, at in since.items()}

    def pinned_messages(self, session_id, limit):
        return self.chats.team_decisions(session_id, limit)

    def post_system(self, session_id, text, meta, dedup=None, task_id=None):
        team = self.api.service.store.by_session(session_id)
        return self.api.room.post(
            team['team_id'], 'system', text, task_id=task_id, meta=meta, client_msg_id=dedup)

    def edit_meta(self, message_id, patch):
        message = self.message(message_id)
        team = self.api.service.store.by_session((message or {}).get('session_id') or '')
        if team:
            self.api.room.kit.patch_message(team['team_id'], message_id, patch)

    def message(self, message_id):
        return self.api.room.kit.ports.sessions.get(message_id)

    def send_job(self, team_id, text, assignee_key, message_id, via_core):
        sent = self.wait(self.api.room.chat.send(
            team_id, text, mentions=[assignee_key] if assignee_key else [], as_job=True, client_msg_id=message_id,
            via=via_core))
        return {'task_id': sent['task_id'], 'new': sent['created']}

    # ---- jobs

    @property
    def board(self):
        return self.api.deps.task_store()

    @staticmethod
    def _job(row):
        if not row or row.get('lane') != 'team':
            return None
        ready = bool(row.get('acceptance_ready')) and row.get('acceptance_revision') == row['team_rev']
        return {
            'id': row['id'], 'team_id': row['team_id'], 'title': row.get('title') or '', 'status': row['status'],
            'block_kind': row.get('block_kind') or '', 'revision': int(row['team_rev'] or 1), 'ready': ready,
            'contract_version': row.get('acceptance_contract_version') or 0, 'created_at': row['created_at'],
            'created_by': row.get('created_by') or '', 'source': row.get('source_ref') or '',
            'reason': row.get('block_reason') or '', 'result': row.get('result') or '', 'metadata': row.get('metadata') or {},
        }

    def task(self, task_id):
        return self._job(self.board.get_task(task_id) if task_id else None)

    def task_counts(self, team_ids):
        rows = self.board.team_live_rows(team_ids, float('inf'), 1)
        return {team: {lane: len(row['queue'][lane]) for lane in COUNTED} for team, row in rows.items()}

    def running_tasks(self, team_id):
        return [{'id': job['id'], 'title': job['title']} for job in self.board.team_queue(team_id)['running']]

    def waiting_tasks(self, team_id):
        queue = self.board.team_queue(team_id)
        return [job['id'] for job in [*queue['waiting'], *queue['blocked']]]

    def checking_tasks(self):
        blocked = self.board.team_tasks_by_status('team_blocked')
        return [job['id'] for job in blocked if job.get('block_kind') == 'acceptance_checking']

    def cancel_team_tasks(self, team_id):
        self.api.room.control.archive_jobs(team_id)

    def resume_team(self, team_id):
        self.api.room.control.team_changed(team_id)

    def requeue_leaderless(self, team_id):
        self.api.room.control.leader_changed(team_id)

    def wake_dispatcher(self):
        self.api.room.jobs.wake()

    def finish_task(self, task_id, result, revision, key):
        return self.board.team_finish_reviewed(task_id, result, expected_rev=revision, decision_key=key)

    def requeue_task(self, task_id, revision, key):
        done = self.board.team_unblock(task_id, decision_key=key, expected_rev=revision)
        self.wake_dispatcher()
        return done

    def block_task(self, task_id, kind, reason, revision, key):
        return self.board.team_block_decided(task_id, kind, reason, expected_rev=revision, decision_key=key)

    def decision_applied(self, task_id, key):
        return self.board.acceptance_decision_applied(task_id, key)

    def team_required(self, team_id):
        return self.board.quality_required(team_id)

    def set_team_required(self, team_id, enabled):
        self.board.set_quality_required(team_id, bool(enabled))

    def mark_ready(self, task_id, revision, contract_version, ready=True):
        self.board.set_acceptance_ready(task_id, revision, contract_version, ready)

    def task_closed(self, task_id):
        contract = self.api.acceptance.contract_of(task_id) or {}
        job = self.board.get_task(task_id)
        if job and contract.get('result_msg_id'):
            self.api.room.jobs.job_done(job, contract['result_msg_id'])

    def result_step(self, task_id, message_id):
        made = [row for row in self.api.teams().steps(task_id) if row['result_msg_id'] == message_id]
        if not made or message_id is None:
            return None
        step = made[-1]
        return {
            'step_id': step['step_id'], 'kind': step['kind'], 'agent': step['agent_key'], 'brief': step['brief'],
            'inputs': list(dict.fromkeys([*step['input_refs'], message_id])), 'parent': step['parent_step'],
        }

    def add_repair_step(self, con, task_id, old_step_id, new_step_id, repair):
        """The step that made the product is reopened as a new one, in the caller's own transaction."""
        if con.execute('SELECT 1 FROM team_steps WHERE step_id=?', (new_step_id,)).fetchone():
            return 'exists'
        job = self.board.get_task(task_id)
        team_id, table = job['team_id'], self.api.teams().step_table
        con.execute(
            "UPDATE team_steps SET status='continued', note=?, updated_at=? WHERE step_id=?",
            ('acceptance_rejected' if new_step_id.startswith('redo_') else 'acceptance_fix', self.now(), old_step_id))
        spec = dict(repair, after=[])
        limit = self.api.room.kit.ports.teams.limits(team_id).get('task_steps')
        used = con.execute(
            "SELECT COUNT(*) FROM team_steps WHERE task_id=? AND status NOT IN ('cancelled', 'interrupted')",
            (task_id,)).fetchone()[0]
        if limit is not None and used + 1 > limit:
            noted = con.execute(
                "SELECT 1 FROM team_events WHERE team_id=? AND kind='cap_blocked' AND after_json LIKE ?",
                (team_id, f'%"{new_step_id}"%')).fetchone()
            if not noted:
                self.api.service.store.add_event(team_id, 'cap_blocked', 'host', None, {
                    'task_id': task_id, 'cap': 'task_steps', 'specs': [spec], 'continues': None,
                    'decision_key': new_step_id})
            return 'cap'
        table.insert(con, new_step_id, task_id, team_id, spec, int(repair['rev']))
        return 'added'

    def task_steps(self, team_id, task_id):
        name = self.api.room.kit.name_or_gone
        return [{'agent': name(row['agent_key']), 'kind': row['kind'], 'status': row['status']}
                for row in self.api.teams().steps(task_id)]

    # ---- acceptance

    def _run_command(self, folder, command, timeout_s):
        done = self.api.deps.check_command(command, folder)
        late = done.get('exit') == 124
        return {'exit': done.get('exit') if done.get('ran') else None, 'output': done.get('output'),
                'error': done.get('error'), 'timed_out': late}

    def signal(self, team_id, task_id, kind, good, source_id):
        job = self.board.get_task(task_id)
        shares = self.api.room.control.contributors(job) if job else {}
        self.api.runner().pulse_task_event(kind, team_id, [], source_id, shares=shares)

    # ---- shown on the team page

    def busy(self, agent_keys):
        held = self.api.teams().turn_table.holds()
        return {key: row['team_id'] for key in agent_keys for row in held.get(key, ()) if row['whole']}

    def typing(self, team_id):
        return self.api.room.turns.typing(team_id)

    def authority(self, team_id):
        return self.api.runner().authority_view(team_id)

    def turns_today(self, team_id):
        return self.api.room.turns.usage_today(team_id)['today']

    def quality_policy(self, team_id):
        return self.api.quality.policy(team_id)

    def acceptance_template(self, team_id):
        return self.api.quality.template(team_id)

    def mandate(self, team_id):
        return self.api.mandate_engine().overview(team_id)

    # ---- other effects of team changes

    def revoke_authority(self, con, team_id, by, reason):
        self.api.teams()._revoke_in(con, team_id, by, reason)

    def add_documents(self, team_id, attachments, links):
        return self.api.add_documents(self.api.team_row(team_id), attachments, links)

    # ---- telling the owner

    def inbox(self, item):
        return self.api.deps.letter(item) if self.api.deps.letter else None

    def phone(self, item):
        return self.api.deps.phone(item) if self.api.deps.phone else None

    def mark_ref_read(self, ref):
        return self.api.deps.letter_read(ref) if self.api.deps.letter_read else 0

    def refresh_bell(self):
        return self.api.push({'type': 'inbox', 'session_id': '', 'cleared': True})

    # ---- the tool and the reports

    def current_turn(self):
        return turn_context.current() or {}

    def find_task(self, team_id, correlation_id):
        return self._job(self.board.team_core_find(team_id, correlation_id))

    def tracked_tasks(self, limit):
        return [self._job(row) for row in self.board.team_core_watch(limit)]

    def write_core(self, task_id, values):
        if 'core' in values:
            self.board.team_core_mark(task_id, values['core'])
        if 'core_said' in values:
            self.board.team_core_said(task_id, values['core_said'], closed=bool(values.get('core_closed')))

    def send_report(self, item):
        report = self.api.deps.report
        if report is None:
            return False, 'no channel'

        async def deliver():
            answer = report(
                item['to'], item['full'], kind=item['kind'], label=item['label'], source=item['source'],
                ngan=item['short'], brain=item['brain'], dedup=item['dedup'])
            return await answer if inspect.isawaitable(answer) else answer

        said = self.wait(deliver())
        return said if isinstance(said, tuple) else (said is not False, '')


class ProfilePorts:
    """The profile half of the ports: agent files, models and the Auto switch, lent by the host as `files`."""

    NAMES = ('agents_dir', 'read_profile', 'write_profile', 'make_slug', 'reserved_slugs', 'clean_tags', 'providers',
             'choose_model', 'today', 'set_auto', 'wake_goals')

    @classmethod
    def lend(cls, ports, files):
        for name in cls.NAMES if files else ():
            setattr(ports, name, getattr(files, name))
        return ports


class LeaderHost:
    """What a leader's own commands do to assistants (`TeamRunner.admin`), over the shared profile unit."""

    def __init__(self, profiles, register):
        self.profiles, self.register = profiles, register

    def exists(self, root, slug):
        return self.profiles.exists(root, slug)

    def create_agent(self, root, name, role, prompt, model='', model_provider='', tags=None):
        return self.profiles.create(root, name, role, prompt, model, model_provider, tags)

    def edit_prompt(self, root, slug, prompt):
        self.profiles.set_prompt(root, slug, prompt)

    def set_resonance(self, root, slug, on, by):
        done = self.profiles.set_auto(root, slug, on, by)
        return {'enabled': bool(done['on']), **({'wake_error': done['wake_error']} if done['wake_error'] else {})}
