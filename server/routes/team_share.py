"""Sharing a team as one file, reactions in private chats, and an assistant's Jobs tab.

- `/teams/{team_id}/export` and `/teams/import`: a whole team in one `.naota.zip` (team_bundle.py).
- `/sessions/{session_id}/messages/{message_id}/reaction`: the owner's emoji on a private-chat
  reply, handed to the feedback projector, plus the startup tick that finishes reactions left
  pending.
- `/jobs/marks` and the `/agents/...` routes: unread counts and mute of partner chats, and the
  Jobs tab of an assistant (work gathered by durable key from teams, private chats and Auto),
  with the Assign button.
- The persona and model a Kanban job takes when it is given to an assistant (main.py plugs these
  into the task runner).

main.py hands its helpers over as `TeamShareDeps`. Every entry is a callable resolved when used,
so a test that swaps `main.<name>` (`_dm_reaction_author`, `_agent_persona`, `_read_md`...) is
seen here too.
"""

import asyncio
import contextlib
import re
import sys
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response

import agent_jobs
import agent_notify
import aux_engine
import config as cfgmod
import inbox
import job_marks
import localefmt
import naota_core
import notify_policy
import resonance_store
import sessions
import system_sync
import team_api
import workflow_chat_glue
from team_host import failure_logged, report_failure, resonance_db_present

router = APIRouter()


def partner_notices():
    """The unread counts and mute of private partner chats (agent_notify.py), kept in the state
    folder as it is when they are read; main.py keeps the one it makes as `_AGENT_NOTIFY`."""
    return agent_notify.AgentNotify(lambda: cfgmod.STATE_DIR)


def open_job_marks():
    """Keep the owner's marks on finished jobs (job_marks.py) in the state folder."""
    job_marks.configure(Path(cfgmod.STATE_DIR) / 'job_marks.sqlite3')


class TeamShareDeps(NamedTuple):
    """main.py's functions and objects, each behind a callable looked up at call time. The last
    three are modules main.py imported; reading them through main keeps a swapped
    `main.<module>` in effect, as when this code lived there."""

    get_store: Callable[[], Any]
    team_api: Callable[[], Any]
    chat_runtime: Callable[[], Any]
    tasks_feature: Callable[[], Any]
    loop_feature: Callable[[], Any]
    reminders_feature: Callable[[], Any]
    resonance_store: Callable[[], Any]
    feedback_projector: Callable[[], Any]
    pulse_store: Callable[[], Any]
    brain_key: Callable[..., Any]
    brain_keys: Callable[..., Any]
    brain_root: Callable[..., Any]
    agents_dir: Callable[..., Path]
    workflows_dir: Callable[..., Path]
    skills_dir: Callable[..., Path]
    agent_md_path: Callable[..., Any]
    read_md: Callable[..., Any]
    agents_index: Callable[..., list]
    workflow_agent_helpers: Callable[..., Any]
    agent_model_provider: Callable[..., Any]
    agent_reasoning: Callable[..., Any]
    agent_own_reasoning: Callable[..., Any]
    app_version: Callable[[], str]
    rebuild_index: Callable[..., Any]
    partner_unread: Callable[..., dict]
    unread_skip: Callable[..., Any]
    core_say: Callable[..., Any]
    dm_reaction_author: Callable[..., tuple]
    agent_persona: Callable[..., str]
    agent_notify: Callable[[], Any]
    share_bundle: Callable[[], Any]
    team_bundle: Callable[[], Any]
    reaction_values: Callable[[], Any]


_wired: list = []


def _deps() -> TeamShareDeps:
    return _wired[-1]


def _refusal(status: int, vi: str, en: str) -> JSONResponse:
    return JSONResponse({'ok': False, 'error': localefmt.chu(vi, en)}, status_code=status)


def _owner(root) -> resonance_store.Principal:
    return resonance_store.Principal('owner', 'owner', root)


# ---- A team in one file ---------------------------------------------------------------------

PINNED_INSTRUCTIONS = 20  # pinned team messages that travel along as instructions
MAX_TEAM_FILE = 25 * 1024 * 1024


def _bundles():
    """(share_bundle, team_bundle) as main.py has them."""
    return _deps().share_bundle(), _deps().team_bundle()


def _not_ready():
    return _refusal(503, 'Team chưa sẵn sàng', 'Teams are not ready')


def _op_refusal(error):
    return _refusal(error.code, error.vi, error.en)


def _team_zip(ops, brain, team_id):
    """(zip bytes, download name) of one team: partners, their skills, `naota-team.json`."""
    deps = _deps()
    share_bundle, team_bundle = _bundles()
    api = deps.team_api()
    row = ops.team(ops.root(brain), team_id)
    members = [m for m in api.teams().members(team_id) if m.get('slug_at_join')]
    slugs = [m['slug_at_join'] for m in members]
    leader = next((m['slug_at_join'] for m in members if m['agent_key'] == row.get('leader_key')), '')
    pins = api.deps.session_store().team_decisions(row['session_id'], PINNED_INSTRUCTIONS)
    notes = [str(pin.get('content') or '') for pin in pins]
    archive, _ = share_bundle.build_bundle(
        'agent', slugs, agents_dir=deps.agents_dir(brain), workflows_dir=deps.workflows_dir(brain),
        skills_root=deps.skills_dir(brain), include_deps=True,
        system_slugs=system_sync.system_skill_slugs(), app_version=deps.app_version())
    if not archive:
        raise team_api.OpError(400, 'Team chưa có cộng sự nào để chia sẻ', 'The team has no partners to share')
    manifest = team_bundle.team_manifest(row, slugs, leader, notes)
    filename = share_bundle._safe_name(row.get('name') or 'team') + TEAM_FILE_SUFFIX
    return team_bundle.add_team_entry(archive, manifest), filename


@router.get('/teams/{team_id}/export')
async def teams_export(team_id: str, brain: str = 'brain'):
    ops = team_api.current()
    if ops is None:
        return _not_ready()
    try:
        data, filename = await asyncio.to_thread(_team_zip, ops, brain, team_id)
    except team_api.OpError as error:
        return _op_refusal(error)
    return Response(content=data, media_type='application/zip',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"'})


def _imported_description(manifest):
    """The file's own description, then its pinned instructions as a bullet list."""
    about = manifest.get('description') or ''
    pinned = manifest.get('instructions')
    if not pinned:
        return about
    bullets = '\n'.join(f'- {line}' for line in pinned)
    return f'{about}\n\n{bullets}' if about else bullets


def _bring_team_in(ops, brain, data, filename, manifest):
    deps = _deps()
    share_bundle, team_bundle = _bundles()
    root = ops.root(brain)
    result = share_bundle.import_bundle(data, filename, agents_dir=deps.agents_dir(brain),
                                        workflows_dir=deps.workflows_dir(brain),
                                        skills_root=deps.skills_dir(brain), overwrite=False)
    added, kept = result.get('imported', []), result.get('skipped', [])
    if any(str(item).startswith('skill:') for item in added):
        with contextlib.suppress(Exception):
            system_sync.mirror_skills(deps.brain_root(brain))
    members, missing = team_bundle.resolve_members(manifest, added, kept, ops.slugs(root))
    if not members:
        raise team_api.OpError(400, 'Không cộng sự nào của team nhập được',
                               "None of the team's partners could be added")
    leader = manifest.get('leader')
    if leader not in members:
        leader = ''
    made = ops.create(brain, root, manifest['name'], members, leader,
                      _imported_description(manifest)[:2000], '')
    with contextlib.suppress(Exception):
        deps.rebuild_index(deps.brain_root(brain))
    return {'ok': True, 'team': deps.team_api().view(made['team']), 'imported': added, 'kept': kept,
            'missing': missing, 'errors': result.get('errors', [])}


@router.post('/teams/import')
async def teams_import(file: UploadFile = File(...), brain: str = Form('brain'), preview: str = Form('0')):
    team_bundle = _deps().team_bundle()
    data = await file.read()
    if not data or len(data) > MAX_TEAM_FILE:
        return _refusal(400, 'File rỗng hoặc quá lớn', 'Empty or too large file')
    summary = team_bundle.preview(data)
    if not summary.get('ok'):
        return _refusal(400, 'Đây không phải file team của Naota', 'This is not a Naota team file')
    if preview in ('1', 'true'):
        return summary
    ops = team_api.current()
    if ops is None:
        return _not_ready()
    manifest = team_bundle.read_team_entry(data)
    try:
        return await asyncio.to_thread(_bring_team_in, ops, brain, data, file.filename, manifest)
    except team_api.OpError as error:
        return _op_refusal(error)


_CONTRIB_QUERY = ('SELECT agent_key, share, role FROM pulse_contrib '
                  "WHERE result_ref=? AND status='live' ORDER BY share DESC, id LIMIT 8")
_CONTRIB_INDEX_MADE = [False]


def team_contrib_reader(result_ref):
    """Live credit shares of one `step:<id>` synthesis (long team history, T4), read from the
    pulse store's `pulse_contrib`. With no store nothing is created just to read; one indexed
    query (the index is made once per process), eight rows at most."""
    pulse = _deps().pulse_store()
    if pulse is None:
        return []
    with contextlib.closing(pulse._conn()) as conn:
        if not _CONTRIB_INDEX_MADE[0]:
            table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pulse_contrib'")
            if not table.fetchone():
                return []
            conn.execute('CREATE INDEX IF NOT EXISTS pulse_contrib_result ON pulse_contrib(result_ref, status)')
            conn.commit()
            _CONTRIB_INDEX_MADE[0] = True
        rows = conn.execute(_CONTRIB_QUERY, (str(result_ref),)).fetchall()
    return [dict(row) for row in rows]


# ---- Reactions on private-chat replies -------------------------------------------------------

def dm_reaction_author(sess: dict) -> tuple:
    """(agent_key, config_version) of whoever wrote the replies of `sess`.

    A chat on channel `agent:<slug>` belongs to that assistant. Its key comes from the session pin;
    without one the assistant gets a durable key (Auto stays off) and the session is pinned to it,
    as a team does for its members. Naota's main chat, a missing assistant file or a session of an
    old key give ("", 0)."""
    persona = workflow_chat_glue.partner_of(sess or {})
    if not persona or persona[0] != 'agent':
        return '', 0
    deps = _deps()
    slug = persona[1]
    brain = deps.brain_key(sess.get('brain'))
    sid = str(sess.get('id') or '')
    store = deps.resonance_store()

    def key_and_version(row):
        return (row['agent_key'], int(row['config_version'])) if row else ('', 0)

    pin = store.session_pin(sid)
    if pin:
        key = pin['agent_key']
        return key, int((store.agent_any(key) or {}).get('config_version') or 0)
    if not (deps.agents_dir(sess.get('brain')) / f'{slug}.md').is_file():
        return key_and_version(store.agent(brain, slug))
    try:
        store.agent_register(_owner(brain), slug)
    except Exception as exc:  # noqa: BLE001
        print(f'[dm reaction register] {slug}: {type(exc).__name__}: {exc}', file=sys.stderr)
    return key_and_version(store.session_agent(brain, sid, slug, float(sess.get('created_at') or 0), pin=True))


# A bell notice opened in Naota Core's chat carries this marker naming the bell item.
_INBOX_MARKER = re.compile(r'<!-- naota-cite:inbox:([0-9a-f]{6,32}) -->')
# On a notice, the chat's speak/silent axis reads as "should have rung" / "should have stayed quiet".
_NOTICE_AXIS = {'should_speak': 'needed', 'should_silent': 'not_needed'}


def _store_reaction(session_id, mid, sent):
    """Validate and save one reaction, off the event loop: (stored, current reaction).

    The body, the message and a repeated nonce are all checked BEFORE the author lookup, so a
    refused or repeated request never hands out an assistant key, pins a session or creates the
    resonance store."""
    reaction_values = _deps().reaction_values()
    chats = _deps().get_store()
    sess = chats.get_session(session_id)
    if not sess:
        raise sessions.DmReactionError(404, 'Không có phiên này', 'No such session')
    try:
        value = reaction_values.normalize(sent.get('value'), sent.get('reasons'), sent.get('axis'),
                                          sent.get('comment'), sent.get('nonce'))
    except reaction_values.ReactionInputError as bad:
        raise sessions.DmReactionError(400, bad.vi, bad.en)
    row = chats.message_row(session_id, mid)
    if row is None:
        raise sessions.DmReactionError(404, 'không có tin này trong phiên', 'no such message in this session')
    if row.get('role') != 'assistant':
        raise sessions.DmReactionError(409, 'chỉ câu trả lời mới nhận reaction', 'only replies take reactions')
    first_use = chats.dm_nonce_owner(value['nonce'])
    if first_use is not None:
        if first_use != (session_id, mid, 'owner'):
            raise sessions.DmReactionError(409, 'nonce đã dùng cho một tin khác',
                                           'this nonce was used for another message')
        return {'replayed': True}, chats.dm_reaction_of(session_id, mid)
    deferred = {}
    try:
        author, version = _deps().dm_reaction_author(sess)
    except Exception as exc:  # noqa: BLE001 - a failing resonance store must not lose the reaction
        report_failure('dm reaction author', exc)
        author, version = '', 0
        deferred = {'effect_state': 'pending_author', 'status': 'received',
                    'status_reason': localefmt.chu('Đã lưu, sẽ chuyển cho trợ lý sau',
                                                   'Saved; it reaches the assistant shortly')}
    goal = (chats.report_receipt_by_message(session_id, mid) or {}).get('goal_id') or ''
    stored = chats.set_dm_reaction(session_id, mid, value=value['value'], reasons=value['reasons'],
                                   axis=value['axis'], comment=value['comment'], nonce=value['nonce'],
                                   seen_sha=sent.get('seen_sha') or None, agent_key=author,
                                   agent_config_version=version, goal_id=str(goal), **deferred)
    if not stored['replayed']:
        if not deferred:
            _deps().feedback_projector().project('dm', stored['log_id'])
        if naota_core.is_core_channel(sess.get('channel')):
            # An emoji on a bell notice inside Naota Core's chat is feedback on that notice
            # (`notify_policy.react`).
            marker = _INBOX_MARKER.search(str(row.get('content') or ''))
            if marker:
                stored = {**stored, 'notice': marker.group(1), 'notice_value': value['value'] or '',
                          'notice_axis': value['axis'] or ''}
    return stored, chats.dm_reaction_of(session_id, mid)


async def _notice_feedback(item_id: str, value: str, axis: str) -> None:
    """Hand an emoji (and speak/silent axis) put on a notice in Naota Core's chat to Naota Core's
    judge, exactly like the bell's own buttons. Taking a reaction off changes nothing. Never
    raises."""
    rung = _NOTICE_AXIS.get(axis, '')
    if not value and not rung:
        return
    try:
        notice = inbox.lay(item_id)
        steps = notify_policy.react(notice, value, rung) if notice else None
        if steps:
            text = '\n'.join(notify_policy.describe(step) for step in steps)
            await _deps().core_say(notice.get('brain') or '', text)
    except Exception as exc:  # noqa: BLE001 - feedback never costs the reaction
        print(f'[notify policy] chat feedback: {type(exc).__name__}: {exc}', file=sys.stderr)


@router.post('/sessions/{session_id}/messages/{message_id}/reaction')
async def sessions_message_reaction(session_id: str, message_id: int, request: Request, brain: str = Query('')):
    try:
        sent = await request.json()
    except Exception:  # noqa: BLE001
        sent = None
    if not isinstance(sent, dict):
        return _refusal(400, 'Thân yêu cầu không hợp lệ', 'Invalid request body')
    mid = int(message_id)
    try:
        stored, current = await asyncio.to_thread(_store_reaction, session_id, mid, sent)
    except sessions.DmReactionError as error:
        return _refusal(error.code, error.vi, error.en)
    shown = _deps().reaction_values().public(current)
    if stored.get('notice'):
        await _notice_feedback(stored['notice'], stored.get('notice_value') or '', stored.get('notice_axis') or '')
    if not stored['replayed']:
        with failure_logged('chat_reaction'):
            await _deps().chat_runtime().publish({'type': 'chat_reaction', 'session_id': session_id,
                                                  'message_id': mid, 'reaction': shown})
    return {'ok': True, 'reaction': shown}


def dm_resolve_pending_authors(limit: int = 200) -> int:
    """Reactions saved while the resonance store was failing (`pending_author`): look the author up
    again and put the row back in the projection queue. Rows that still fail wait for the next
    tick. Returns how many rows got their author."""
    chats = _deps().get_store()
    resolved = failures_in_a_row = 0
    for log in chats.pending_author_dm_logs(limit):
        sess = chats.get_session(log['session_id'])
        if not sess:
            continue
        try:
            author, version = _deps().dm_reaction_author(sess)
        except Exception as exc:  # noqa: BLE001
            # One row that always fails must not hold up the others: skip it, and give up on this
            # tick only after three failures in a row, when the store itself is likely down.
            report_failure('dm reaction author retry', exc)
            failures_in_a_row += 1
            if failures_in_a_row == 3:
                break
            continue
        failures_in_a_row = 0
        chats.set_dm_reaction_author(log['id'], author, version)
        resolved += 1
    return resolved


_TICK_RUNNING = [False]


async def feedback_pulse_tick():
    """Feedback projector tick (T2, design 3.5): project every reaction row still `pending` (a
    failed write, a process that died between the two stores), write the display state back and
    push one WS event per change. Runs at startup and on every scheduler tick; code only."""
    if _TICK_RUNNING[0]:
        return
    _TICK_RUNNING[0] = True
    try:
        await asyncio.to_thread(dm_resolve_pending_authors)
        changes = await asyncio.to_thread(_deps().feedback_projector().project_pending)
        for change in changes or ():
            with contextlib.suppress(Exception):
                await _deps().chat_runtime().publish(change)
    except Exception as exc:  # noqa: BLE001
        report_failure('feedback pulse', exc)
    finally:
        _TICK_RUNNING[0] = False


async def _feedback_pulse_startup():
    asyncio.create_task(feedback_pulse_tick())


# ---- Jobs of an assistant ---------------------------------------------------------------------

async def json_dict_or_empty(request):
    """The request body as a dict; {} when it is missing, not JSON or not an object."""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return {}
    return body if isinstance(body, dict) else {}


@router.post('/jobs/marks')
async def jobs_marks(request: Request):
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    ids = body.get('ids')
    ids = ids if isinstance(ids, list) else []
    state = str(body.get('state') or '')
    if not ids or state not in {'', *job_marks.STATES}:
        return _refusal(400, 'Yêu cầu không hợp lệ', 'Invalid request')
    brain = _deps().brain_key(str(body.get('brain') or 'brain'))
    # One write per call, in a thread; the reply says how many rows it changed.
    return {'ok': True, 'changed': await asyncio.to_thread(job_marks.set_state, brain, ids, state)}


def _key_still_on(root, slug, agent_key) -> bool:
    """True while the durable key is still the active assistant on `slug`; a store error is a no."""
    try:
        row = _deps().resonance_store().agent_by_key(root, agent_key) if resonance_db_present() else None
    except Exception:  # noqa: BLE001
        return False
    return bool(row) and row.get('slug') == slug and row.get('status') == 'active'


def agent_persona(root, slug, agent_key=None):
    """Role prompt of a Kanban job given out with the Assign button: the prompt the assistant uses
    in a workflow (role, file body, skills, own memory). Engine, permissions and limits stay
    Kanban's.

    With `agent_key` (from the job's key) the slug must still belong to that very key. When the
    slug was reused for a new assistant (deleted and created again), the old one's job does not
    borrow the new role: the result is empty and the job runs as plain Kanban."""
    deps = _deps()
    if not deps.agent_md_path(root, slug):
        return ''
    if agent_key is not None and not _key_still_on(root, slug, agent_key):
        return ''
    role_of = deps.workflow_agent_helpers(root, None)[1]
    name, prompt_text, _model, _provider = role_of(slug, 'kanban', agent_key)
    header = (f'# VAI CỦA VIỆC NÀY\nViệc này được giao cho trợ lý "{name}". Làm đúng vai dưới đây, '
              'báo kết quả bằng giọng của trợ lý đó.\n\n')
    return header + str(prompt_text)


def agent_job_spec(root, slug, agent_key=None, tag='kanban'):
    """{provider, model, reasoning} of a Kanban job given to an assistant, the way it works on its
    own: its own model at its own level (default high); on the "Default" model it keeps the
    background model, at its own level when it set one. None means plain Kanban (no such
    assistant, the slug belongs to someone else now, or nothing to change).

    Reminders and loops created in an assistant's chat use it too, with the `tag` of the
    background model they would use otherwise."""
    deps = _deps()
    if not deps.agent_persona(root, slug, agent_key):
        return None
    try:
        front = deps.read_md(deps.agent_md_path(root, slug))[0] or {}
    except Exception:  # noqa: BLE001
        return None
    model = str(front.get('model') or '').strip()
    if model:
        card = deps.agent_model_provider(model, str(front.get('model_provider') or '').strip())
        return {'provider': card, 'model': model, 'reasoning': deps.agent_reasoning(front)}
    level = deps.agent_own_reasoning(front)
    if not level:
        return None
    background = aux_engine.read_spec(tag=tag)
    return {'provider': background.get('provider') or aux_engine.CLAUDE, 'model': background.get('model') or '',
            'reasoning': level}


def agent_keys(root):
    """{slug: agent_key or ""} for every assistant of the brain, from one read of the identity
    table (no key is issued)."""
    deps = _deps()
    active = {}
    if resonance_db_present():
        active = {row['slug']: row['agent_key'] for row in deps.resonance_store().agents(root)
                  if row.get('status') == 'active'}
    return {row['slug']: active.get(row['slug'], '') for row in deps.agents_index(root, kem_prompt=False)}


def agent_roster(root):
    """Assistants the Kanban specifier may route a job to: slug, name, role and durable key."""
    keys = agent_keys(root)
    return [{'slug': row['slug'], 'name': row.get('name') or row['slug'], 'role': row.get('role') or '',
             'key': keys.get(row['slug'], '')} for row in _deps().agents_index(root, kem_prompt=False)]


def agent_jobs_key(root, slug, register=False):
    """Durable key of the assistant now on `slug`; with `register` one is issued when missing
    (Auto stays off)."""
    if register:
        return _deps().team_api().register_agent(root, slug)['agent_key']
    row = _deps().resonance_store().agent(root, slug) if resonance_db_present() else None
    if row and row.get('status') == 'active':
        return row['agent_key']
    return None


def _workflow_runs_store():
    """The workflow run history (workflow_runs.sqlite3), or None when it does not open (the tab
    then has no Workflow source instead of failing)."""
    try:
        import workflow_runs
        return workflow_runs.get_store()
    except Exception as exc:  # noqa: BLE001
        print(f'[agents] workflow runs: {type(exc).__name__}: {exc}', file=sys.stderr)
    return None


def _step_counter(root):
    """slug -> number of steps of that workflow (the "2/4 steps" of a run card); each file is read
    at most once."""
    known = {}

    def count(slug):
        if slug in known:
            return known[slug]
        steps = None
        with contextlib.suppress(Exception):
            path = _deps().workflows_dir(root) / f'{slug}.md'
            if path.is_file():
                steps = len(_deps().read_md(path)[0].get('steps') or []) or None
        known[slug] = steps
        return steps

    return count


def _result_teams(key, root):
    """Active teams of this brain where the assistant is an active member: places an assigned
    job's result can go to."""
    api = _deps().team_api()
    if not key or not api.exists():
        return []
    registry = api.teams()
    member_of = registry.active_team_ids(key)  # one read, not one per team ever joined
    return [{'team_id': row['team_id'], 'name': row.get('name') or ''}
            for row in registry.teams_of_agent(key)
            if row.get('brain_id') == root and row.get('status') == 'active' and row['team_id'] in member_of]


def _sources(root, key):
    """(goal store, team registry, asker) the readers use; no stores at all without a key."""
    if not key:
        return None, None, _owner(root)
    api = _deps().team_api()
    goals = _deps().resonance_store()
    return goals, (api.teams() if api.exists() else None), _owner(root)


def _reader_args(root, brain, key):
    """Keyword arguments every agent_jobs reader takes: where the work lives and who asks."""
    goals, teams, asker = _sources(root, key)
    deps = _deps()
    return {'brain_keys': deps.brain_keys(brain), 'teams': teams, 'tasks': deps.tasks_feature().store,
            'sessions': deps.get_store(), 'goals': goals, 'principal': asker}


def _schedules(root: str) -> dict:
    """Reminders and loops of one brain as the Tasks page lists them, so the Jobs tab agrees with
    it on which assistant runs what and whether it runs."""
    loops = _deps().loop_feature()
    states = loops.read_state(root)
    views = [loops.loop_view(root, entry, states) for entry in loops.list_loops(root)]
    return {'reminders': _deps().reminders_feature().live_views(root), 'loops': views}


@router.get('/agents/unread')
async def agents_unread(brain: str = 'brain', skip: str = ''):
    deps = _deps()
    root = deps.brain_key(brain)

    def count():
        chats = deps.get_store()
        keys = deps.brain_keys(brain)
        partners = [channel.split(':', 1)[1] for channel in chats.moc_cap_nhat_theo_kenh(keys, 'agent:')]
        mutes = deps.agent_notify().records(root, partners)
        latest = chats.agent_activity(keys, dict.fromkeys(partners, 0), count=False)
        dots = deps.partner_unread(brain, deps.unread_skip(skip))
        rows = {}
        for slug in partners:
            mine = dots['agents'].get(slug) or {}
            rows[slug] = {'n': int(mine.get('n') or 0), 'chats': int(mine.get('chats') or 0),
                          'last_at': latest.get(slug, {}).get('last_at', 0),
                          'muted_until': mutes[slug]['muted_until']}
        return {'ok': True, 'agents': rows, 'workflows': dots['workflows']}

    return await asyncio.to_thread(count)


def _usable_slug(slug) -> bool:
    return bool(slug) and '|' not in slug


async def _tell_tabs_read(slug, brain):
    try:
        await _deps().chat_runtime().publish({'type': 'agent_read', 'slug': slug,
                                              'brain': _deps().brain_key(brain)})
    except Exception as exc:
        print(f'[agents] agent_read WebSocket: {type(exc).__name__}: {exc}', file=sys.stderr)


@router.post('/agents/opened')
async def agents_opened(brain: str = Form('brain'), slug: str = Form(...)):
    partner = str(slug or '').strip()
    if not _usable_slug(partner):
        return {'ok': False, 'error': 'slug'}
    read_at = await asyncio.to_thread(_deps().agent_notify().mark_read, _deps().brain_key(brain), partner)
    await _tell_tabs_read(partner, brain)
    return {'ok': True, 'read_at': read_at}


@router.post('/agents/mute')
async def agents_mute(brain: str = Form('brain'), slug: str = Form(...), choice: str = Form(...)):
    partner = str(slug or '').strip()
    if not _usable_slug(partner):
        return {'ok': False, 'error': 'slug'}
    try:
        until = agent_notify.mute_until(choice, localefmt.now())
    except ValueError as bad:
        return {'ok': False, 'error': str(bad)}
    await asyncio.to_thread(_deps().agent_notify().set_mute, _deps().brain_key(brain), partner, until)
    await _tell_tabs_read(partner, brain)
    return {'ok': True, 'muted_until': until}


def partner_muted(session_row) -> bool:
    """A report bound for a muted partner's chat is filed as read and not pushed."""
    try:
        row = session_row or {}
        channel = str(row.get('channel') or '')
        if channel.startswith('agent:'):
            return _deps().agent_notify().muted(_deps().brain_key(row.get('brain') or 'brain'), channel.split(':', 1)[1])
    except Exception:
        pass
    return False


def _no_assistant():
    return _refusal(404, 'Không tìm thấy trợ lý', 'Assistant not found')


@router.get('/agents/jobs/counts')
async def agent_jobs_counts(brain: str = 'brain'):
    root = _deps().brain_key(brain)

    def count():
        keys = agent_keys(root)
        ctx = _reader_args(root, brain, any(keys.values()))
        counts = agent_jobs.active_counts(keys, root, marks=job_marks.marks(root),
                                          runs=_workflow_runs_store(), schedules=lambda: _schedules(root), **ctx)
        return {'ok': True, 'counts': counts}

    return await asyncio.to_thread(count)


@router.get('/agents/{slug}/jobs/verify-targets')
async def agent_jobs_verify_targets(slug: str, brain: str = 'brain'):
    deps = _deps()
    root = deps.brain_key(brain)
    if not deps.agent_md_path(root, slug):
        return _no_assistant()

    def collect():
        keys = agent_keys(root)
        names = {row['slug']: row.get('name') or row['slug'] for row in deps.agents_index(root, kem_prompt=False)}
        ctx = _reader_args(root, brain, any(keys.values()))
        return {'ok': True, 'items': agent_jobs.verify_targets(keys, slug, root, names=names, **ctx)}

    return await asyncio.to_thread(collect)


@router.get('/agents/{slug}/jobs')
async def agent_jobs_list(slug: str, brain: str = 'brain', source: str = 'all', bucket: str = '',
                          cursor: str = '', limit: int = agent_jobs.PAGE):
    deps = _deps()
    root = deps.brain_key(brain)
    # Naota Core has its own file and Auto now, so its tab lists work like any assistant's.
    if not deps.agent_md_path(root, slug):
        return _no_assistant()

    def page():
        key = agent_jobs_key(root, slug)
        ctx = _reader_args(root, brain, key)
        found = agent_jobs.collect(key or '', slug, root, source=source, bucket=bucket, cursor=cursor,
                                   limit=limit, marks=job_marks.marks(root), runs=_workflow_runs_store(),
                                   steps_of=_step_counter(root), schedules=lambda: _schedules(root), **ctx)
        board = deps.tasks_feature()
        found.update(board=board.store.board_mode(root), max_workers=board.max_workers,
                     teams=_result_teams(key, root))
        return {**found, 'ok': True, 'agent_key': key}

    return await asyncio.to_thread(page)


def _assign_refusal(body):
    """The first thing wrong with an Assign request, as its error response; None when fine."""
    def text(name, default=''):
        return str(body.get(name) or default).strip()

    verifying = body.get('kind') == 'verify'
    if not text('text'):
        return _refusal(400, 'Chưa nhập việc cần làm', 'Describe the job first')
    # Checked after cleaning: a nonce of odd characters only would collapse into one key shared by
    # every assignment.
    if not agent_jobs.clean_nonce(text('nonce')):
        return _refusal(400, 'Thiếu mã chống gửi trùng, tải lại trang rồi giao lại',
                        'Missing the duplicate-guard code; reload the page and assign again')
    if verifying and not text('criteria')[:2000]:
        # Nothing to check a verification job against until the done criteria are written.
        return _refusal(400, 'Việc kiểm chứng cần tiêu chí xong', 'A verification job needs done criteria')
    link = text('link')
    if verifying and link and not agent_jobs.clean_link(link):
        return _refusal(400, 'Mục cần kiểm chứng không hợp lệ', 'Invalid item to verify')
    target = text('target', 'chat') or 'chat'
    if target != 'chat' and not target.startswith('team:'):
        return _refusal(400, 'Nơi nhận kết quả không hợp lệ', 'Invalid result destination')
    return None


class _Assignment:
    """One press of the Assign button, already validated by `_assign_refusal`."""

    def __init__(self, root, brain, slug, body, md_file):
        def text(name):
            return str(body.get(name) or '').strip()

        self.root, self.brain, self.slug, self.md_file = root, brain, slug, md_file
        self.task = text('text')
        self.criteria = text('criteria')[:2000]
        self.nonce = text('nonce')
        self.kind = 'verify' if body.get('kind') == 'verify' else 'task'
        self.target = text('target') or 'chat'
        wanted_link = text('link')
        # Only a verification job points at another item; a plain job ignores a link sent along.
        self.link = agent_jobs.clean_link(wanted_link) if self.kind == 'verify' and wanted_link else ''

    def _checked_item(self, key):
        """(item, None) or (None, error response) for what a verification job checks."""
        goals, _teams, asker = _sources(self.root, key)
        item = agent_jobs.resolve_link(self.link, self.root, tasks=_deps().tasks_feature().store,
                                       goals=goals, principal=asker)
        if item is None:
            return None, _refusal(404, 'Không tìm thấy mục cần kiểm chứng trong brain này',
                                  'The item to verify was not found in this brain')
        # An assistant never signs off on its own work.
        if item.get('owner_key') and item.get('owner_key') == key:
            return None, _refusal(400, 'Hãy chọn trợ lý khác để kiểm chứng việc của chính nó',
                                  'Pick a different assistant to verify its own work')
        return item, None

    def facts(self):
        """({key, name, content}, None) or (None, error response)."""
        key = agent_jobs_key(self.root, self.slug, register=True)
        name = str((_deps().read_md(self.md_file)[0] or {}).get('name') or self.slug)
        item, problem = self._checked_item(key) if self.link else (None, None)
        if problem is not None:
            return None, problem
        return {'key': key, 'name': name,
                'content': agent_jobs.brief(self.task, self.criteria, self.kind, item)}, None

    def _team_refusal(self, team_id, key):
        api = _deps().team_api()
        absent = ('Không có nhóm này', 'Team not found')
        if not api.exists():
            return _refusal(404, *absent)
        registry = api.teams()
        row = registry.get(team_id)
        if not row or row.get('brain_id') != self.root:
            return _refusal(404, *absent)
        if row.get('status') != 'active':
            return _refusal(409, 'Nhóm đang không hoạt động', 'The team is not active')
        if not registry.is_active_member(team_id, key):
            return _refusal(409, 'Trợ lý không còn trong nhóm này', 'The assistant is not in this team')
        return None

    def to_team(self, team_id):
        found, problem = self.facts()
        if problem:
            return problem
        blocked = self._team_refusal(team_id, found['key'])
        if blocked is not None:
            return blocked
        api = _deps().team_api()
        # The very path of a job message posted in the team with an @-mention: team job, team
        # queue, idempotent on client_msg_id. No new permission path.
        try:
            posted = api.runner().submit(team_id, found['content'], mentions=[found['key']], as_job=True,
                                         client_msg_id='aj-' + agent_jobs.clean_nonce(self.nonce))
        except Exception as exc:  # noqa: BLE001 - a TeamError carries text the owner can read
            return JSONResponse({'ok': False, 'error': str(exc)}, status_code=400)
        created, task_id = bool(posted.get('created')), posted.get('task_id')
        if created and task_id:
            api.kick()
        return {'ok': True, 'task_id': task_id, 'team_id': team_id, 'kind': self.kind, 'created': created,
                'board': _deps().tasks_feature().store.board_mode(self.root)}

    def to_chat(self):
        found, problem = self.facts()
        if problem:
            return problem
        deps = _deps()
        chats = deps.get_store()
        # The report goes to a private chat of THIS key: a chat pinned to an older assistant on the
        # same slug (deleted and created again) never gets the new one's reports. Unarchived chats with messages come first;
        # with none a new chat is opened.
        sid = agent_jobs.report_session(found['key'], self.slug, deps.brain_keys(self.brain), chats,
                                        deps.resonance_store())
        if not sid:
            sid = chats.create_session(brain=self.brain, channel=f'agent:{self.slug}',
                                       title=found['name'][:120])
        guard = agent_jobs.assign_key(found['key'], self.slug, self.nonce, self.kind, self.link)
        board = deps.tasks_feature()
        task_id = board.enqueue(self.brain, agent_jobs.assign_title(found['name'], self.task), found['content'],
                                chat_id=f'web:{sid}', idempotency_key=guard, dedupe_title=False)
        return {'ok': True, 'task_id': task_id, 'session_id': sid, 'kind': self.kind,
                'board': board.store.board_mode(self.root)}


@router.post('/agents/{slug}/jobs')
async def agent_jobs_assign(slug: str, request: Request, brain: str = 'brain'):
    deps = _deps()
    root = deps.brain_key(brain)
    body = await json_dict_or_empty(request)
    refused = _assign_refusal(body)
    if refused is not None:
        return refused
    job = _Assignment(root, brain, slug, body, deps.agent_md_path(root, slug))
    if not job.md_file:
        return _no_assistant()
    if job.target.startswith('team:'):
        team_id = job.target.partition(':')[2]
        return await deps.team_api().io(lambda: job.to_team(team_id))
    return await asyncio.to_thread(job.to_chat)


_ABOUT = {
    'teams_export': (
        "A single `.naota.zip`: the members' partner files (model fields and Auto "
        'dropped, secrets scrubbed), their\n'
        'skills, and `naota-team.json` (name, description, tags, leader, members, '
        'pinned team messages as\n'
        'instructions).'
    ),
    'teams_import': (
        'Bring a team file into this brain. `preview=1` only reports what the file '
        'holds (the review step). Partners\n'
        'already here under the same slug stay untouched and the new team uses them.'
    ),
    'sessions_message_reaction': (
        'Set, change or clear the reaction on one private-chat reply (main chat page '
        'and Partners page). It only\n'
        'writes the store and projects the effect (feedback projector): no turn, no '
        'model, no job or goal change. The\n'
        'same `nonce` again returns the current state; a nonce used on another message, '
        'or a message that is not a\n'
        'reply, gets 409.'
    ),
    'jobs_marks': (
        'Done (archive), delete from the archive, and back to the list, for finished '
        'jobs on the Jobs tabs (an\n'
        'assistant\'s and a team\'s). Body: {brain, ids, state: "archived" | "deleted" | '
        '""}.'
    ),
    'agents_unread': (
        'For each partner of this brain that has a chat: {n, chats, last_at, '
        'muted_until}, i.e. the unread replies on\n'
        'its row, how many of its chats show a red dot, its newest message time (the '
        'list sorts on it, so a partner\n'
        'just written to moves up) and its mute. `workflows`: {slug: {n, chats}} for '
        'the workflow list.\n'
        '\n'
        "Counts come from each chat's own read mark, the one behind the history "
        "column's dots (_partner_unread); the\n"
        'older per-partner mark (agent_notify.py) cleared everything as soon as any one '
        'chat was opened. `skip`: chats\n'
        'running or open on screen.'
    ),
    'agents_opened': (
        "Still called by dashboards when a partner's chat opens. It no longer drives "
        "the unread count (each chat's own\n"
        'read mark does, see agents_unread); other open tabs just read again.'
    ),
    'agents_mute': (
        "Mute one partner's notifications for 1h, 4h, until 8am (the next 08:00 in the "
        "owner's time zone), forever,\n"
        'or turn the mute off.'
    ),
    'agent_jobs_counts': (
        'Badges and status dots on the assistant cards (Partners page): {slug: '
        '{running, needs_you, waiting, done,\n'
        'failed}}, done and failed over the last 24 hours, only for assistants with '
        'work. A light read: no history,\n'
        'the Kanban board read once for the whole brain. Independent of Auto: with Auto '
        'off a job may still be running.'
    ),
    'agent_jobs_verify_targets': (
        'Recent work of the OTHER assistants of the brain, to pick what a Verify job '
        'given to `slug` should check.\n'
        'Read only.'
    ),
    'agent_jobs_list': (
        "One assistant's work, read straight from the source records (no copies): team "
        'jobs (sub-steps and help\n'
        'included), jobs from its private chat, Auto goals. Filter by source and '
        'bucket, page with `cursor`. Read only,\n'
        'creates nothing.'
    ),
    'agent_jobs_assign': (
        'The Assign button.\n'
        '\n'
        '- `target` = "chat" (default): a Kanban job carrying the assistant\'s key, run '
        "in the assistant's role, reporting\n"
        '  back to its private chat (opened if missing). The queue is honest: with '
        '"AI tự vận hành" off for the brain\n'
        '  the job only waits, and the reply says so.\n'
        '- `target` = "team:<team_id>": a TEAM job for the assistant through the team\'s '
        'own machinery (a job message\n'
        '  @-mentioning the assistant, `client_msg_id` derived from the nonce so a '
        'resend never doubles). The team must\n'
        '  be active, in this brain, with the assistant as an active member.\n'
        '- `kind` = "verify": a verification job, criteria required; the optional '
        "`link` points at another assistant's\n"
        '  item (`goal:<id>`, `team:<id>`, `kanban:<id>`). Kind and linked item are '
        'part of the durable idempotency key.\n'
        '`nonce` guards against double sends; the done criteria go into the job text.'
    ),
}


def register(app, deps: TeamShareDeps) -> None:
    """Mount the routes here in the table and add the startup tick."""
    _wired.append(deps)
    for route in router.routes:
        if route.name in _ABOUT:
            route.description = _ABOUT[route.name]
    app.include_router(router)
    app.on_event('startup')(_feedback_pulse_startup)


# What an exported team file's name ends with (read when a team is exported).
TEAM_FILE_SUFFIX = '.team.naota.zip'
