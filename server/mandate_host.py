"""A department mandate wired to this app: the brain, the job board, the connections and the team room.

`Senses` is what a mandate may look at and the jobs it may open; main.py hands it to the team API, and a
server without it keeps mandates but never looks. `ports_for` turns one TeamApi into the functions
mandate_engine.py asks for. None of them calls back into the engine, which holds the team's lock.
"""

import time

import config as cfgmod
import localefmt

COMMAND_SECONDS = 120
TIMED_OUT_EXIT = 124
JOB_FIELDS = ('status', 'block_kind', 'title', 'result', 'team_rev')
STEP_FIELDS = ('step_id', 'kind', 'agent_key', 'status', 'note')


def run_owner_command(command, folder) -> dict:
    """The owner's own check command: {ran, exit, output, error}. Also behind `command_ok` in acceptance."""
    import coding_ctx
    import run_command

    where = str(folder)
    context = coding_ctx.CodingToolContext(session_id='mandate', workspace_root=where, workspace_roots=(where,),
                                           permission_mode='auto')
    result = run_command.chay(command, context, '.', timeout_s=COMMAND_SECONDS)
    if not result.da_chay:
        return {'ran': False, 'exit': None, 'output': '', 'error': result.error or result.output or ''}
    code = int(result.exit_code or 0)
    if not result.ok and code == 0:
        code = TIMED_OUT_EXIT  # cut off by the clock: that is a failure, never a pass
    return {'ran': True, 'exit': code, 'output': result.output or '', 'error': result.error or ''}


class Senses:
    """Plain look-ups over the granted sources, plus opening a job. `host` is main.py's names."""

    def __init__(self, host):
        self._host = host

    def brain_dir(self, brain) -> str:
        return str(self._host._brain_root(brain))

    def failed_jobs(self, brain, since) -> list:
        import health_scan

        return health_scan.failed_tasks(cfgmod.STATE_DIR, self.brain_dir(brain), since)

    def connection(self, ref) -> dict:
        import connect_health
        import mcp_store

        row = mcp_store.get_connection(ref)
        if not row:
            return {'known': False}
        health = connect_health.snapshot().get(ref) or {'ok': True}  # not checked yet is not broken
        return {'known': True, 'ok': bool(health.get('ok')), 'label': row.get('label') or ref,
                'error': str(health.get('message') or health.get('kind') or '')}

    def run_command(self, command, folder) -> dict:
        return run_owner_command(command, folder)

    def open_job(self, team, title, body, *, source_ref, created_by, waiting) -> dict:
        team_id = team['team_id']
        stopped = {'blocked_kind': 'waiting_user', 'blocked_reason': 'Chờ chủ nhóm duyệt'} if waiting else {}
        task_id, created = self._host.tasks_feature.store.enqueue_team(
            team['brain_id'], team_id, title, body, source_ref=source_ref, created_by=created_by,
            chat_id=f'team:{team_id}', **stopped)
        if created:
            self._host._TEAM_API.teams().log_event(team_id, 'job_opened', 'mandate', None, {
                'task_id': task_id, 'title': title, 'source_ref': source_ref, 'via': 'mandate'})
        return {'id': task_id, 'created': created}


def owner_midnight() -> float:
    """Start of today on the owner's clock, which is not always the server's."""
    return localefmt.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def ports_for(api) -> dict:
    """The functions of cach-noi for MandateEngine, over a TeamApi. Nothing is opened until one is called."""

    def row(team_id):
        return api.teams().get(team_id)

    def team(team_id):
        found = row(team_id)
        return found and {'name': found.get('name') or '', 'brain': found['brain_id'],
                          'active': found.get('status') == 'active'}

    def job(task_id):
        found = api.runner().tasks.get_task(task_id)
        return found and {name: found.get(name) for name in JOB_FIELDS}

    def cancel_job(task_id, reason):
        return api.runner().cancel_job(task_id, reason) is not None

    def ask_approval(team_id, task_id, title, *, reason, scope, benefit, evidence, requested_by):
        opportunity = {'reason': reason, 'benefit': benefit, 'evidence': evidence}
        mandate = {'version': requested_by.rpartition(':v')[2], 'scope': scope}
        return api.runner().mandate_job_needs_approval(row(team_id), task_id, title, opportunity, mandate) or ''

    def job_records(team_id, task_id):
        runner = api.runner()
        return {'approvals': runner.approvals_view(team_id, task_id),
                'steps': [{name: step.get(name) for name in STEP_FIELDS} for step in runner.teams.steps(task_id)],
                'acceptance': runner.acceptance_view(row(team_id), task_id)}

    def post(team_id, text, meta):
        return api.runner()._post(row(team_id), text, author_kind='system', meta=meta)

    def patch_message(team_id, message_id, changes):
        runner, found = api.runner(), row(team_id)
        runner.sessions.update_team_message_meta(found['session_id'], int(message_id), changes)
        message = runner.sessions.team_message(found['session_id'], int(message_id))
        if message:
            runner._push_message(team_id, runner.message_view(found, message))

    ports = {'team': team, 'job': job, 'cancel_job': cancel_job, 'ask_approval': ask_approval,
             'job_records': job_records, 'post': post, 'patch_message': patch_message,
             'team_changed': lambda team_id: api.runner()._state(team_id), 'kick': api.kick,
             'now': time.time, 'midnight': owner_midnight, 'pick': localefmt.chu}
    if api.deps.mandate_deps is not None:
        senses = api.deps.mandate_deps()
        ports.update({name: getattr(senses, name) for name in
                      ('brain_dir', 'failed_jobs', 'connection', 'run_command')})
        ports['open_job'] = lambda team_id, title, body, **how: senses.open_job(row(team_id), title, body, **how)
    return ports


def database(api):
    """Callable giving the path of team.sqlite3, once the team store has prepared the file."""
    return lambda: str(api.teams().path)
