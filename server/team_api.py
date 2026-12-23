"""The team side of the server, put together once: stores, units, the room, and the `/teams/*` addresses.

`register` mounts the addresses after the last route of main.py and starts the background work. The dashboard has a
single account and main.py's auth and CSRF middleware run first, so any request that gets here comes from the owner.
Until someone uses a team, `team.sqlite3` does not exist and nothing here creates it.

Management, acceptance and chat bring their own addresses (`routes/team_routes.py`, `acceptance_routes.py`,
`team_room_routes.py`); the ones of reactions, files, authority, approvals, usage and mandates are at the end of this
file.
"""

from __future__ import annotations

import asyncio, contextlib, inspect, re, threading, time  # noqa: E401
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import localefmt
import mandate_host
import resonance_store as RS
import team_links
import team_tool
from acceptance_quality import QualitySettings
from acceptance_service import Acceptance
from acceptance_store import AcceptanceStore
from agent_profiles import AgentProfiles
from mandate_engine import MandateEngine
from routes import acceptance_routes, team_room_routes, team_routes
from routes.mandate_routes import make_mandate_router
from said_error import SaidError
from team_background import MainLoop
from team_desk_links import DOCUMENTS_MAX, DeskPorts, LeaderHost, ProfilePorts
from team_dispatch import Dispatcher
from team_http import TeamFrame, flag
from team_kit import Ports, Refused
from team_records import NonceConflict, TeamRecords, TeamRefusal
from team_report import TeamReports
from team_room import Room
from team_runner import TeamRunner
from team_service import TeamService
from team_store import TeamStore
from team_texts import TeamError
from team_tool import TeamTool
from team_views import TeamViews

BEAT_S = 5  # how often results are reported back and quiet judge waits are looked at

# ---- Usage figures of a team ----
# The usage block sums every model call a team has ever made, reading the usage index, its event
# log and two more databases, so its cost grows with the team's age. It feeds a side panel where a
# few seconds of staleness is invisible. Two rules keep one old busy team from dragging the server
# down (customer report 2026-11-13: pages dropped their connection):
# - a single call sums a team at a time; others arriving meanwhile get the last figures at once,
#   or the first time wait for that call, instead of repeating the work on another thread;
# - figures that were slow to sum stay fresh longer (_USAGE_COST_FACTOR times the time spent, up
#   to _USAGE_TTL_MAX_S), so the work never takes more than a small share of one core.
# Since 2026-11-18 GET /teams/{id} no longer includes it (the chat waited on it before drawing a
# message); only GET /teams/{id}/usage reads it, through this cache.
_USAGE_TTL_S = 15.0  # shortest freshness, for figures that were quick to sum
_USAGE_COST_FACTOR = 20.0
_USAGE_TTL_MAX_S = 600.0  # longest freshness, however slow the sum was
_USAGE_FIRST_WAIT_S = 60.0  # a first caller waits this long for a sum already running
_USAGE_CACHE_CAP = 256
_usage_cache: Dict[str, tuple] = {}  # team_id -> (computed at, figures, seconds they stay fresh)
_usage_flights: Dict[str, threading.Event] = {}  # team_id -> set once the summing call finishes
_usage_lock = threading.Lock()


def _trim_usage_cache() -> None:
    """Drop the older half once the cache passes its cap. Caller holds _usage_lock."""
    if len(_usage_cache) > _USAGE_CACHE_CAP:
        oldest_first = sorted(_usage_cache.items(), key=lambda item: item[1][0])
        for team_key, _ in oldest_first[: _USAGE_CACHE_CAP // 2]:
            _usage_cache.pop(team_key, None)


def _usage_ttl(took_s: float) -> float:
    """How long figures that took `took_s` to sum stay fresh (see the rules above): the time spent
    stretched by the cost factor, never under the floor nor over the ceiling."""
    stretched = float(took_s) * _USAGE_COST_FACTOR
    return min(max(stretched, _USAGE_TTL_S), _USAGE_TTL_MAX_S)


def _team_usage_cached(team_id: str) -> dict:
    """The usage figures of a team through the cache, summing them at most once at a time."""
    import team_usage

    claimed, figures = _claim_usage(team_id)
    if claimed is None:
        return figures
    started = time.monotonic()
    try:
        figures = team_usage.team_usage(team_id)
        with _usage_lock:
            finished = time.monotonic()
            _usage_cache[team_id] = (finished, figures, _usage_ttl(finished - started))
            _trim_usage_cache()
        return figures
    finally:
        with _usage_lock:
            if _usage_flights.get(team_id) is claimed:
                _usage_flights.pop(team_id)
        claimed.set()


def _claim_usage(team_id: str):
    """(None, figures) when cached figures will do; otherwise (event, None) with this call now the
    one summing the team, the event set once it is done."""
    has_waited = False
    while True:
        with _usage_lock:
            cached = _usage_cache.get(team_id)
            if cached and time.monotonic() - cached[0] < cached[2]:
                return None, cached[1]
            other = _usage_flights.get(team_id)
            if other is None or has_waited:
                # Nobody is summing this team, or the call we waited for stored nothing: do it here.
                mine = _usage_flights[team_id] = threading.Event()
                return mine, None
            if cached:
                return None, cached[1]
        other.wait(_USAGE_FIRST_WAIT_S)
        has_waited = True


_Getter = Callable[[], Any]
_Hook = Optional[Callable[..., Any]]


@dataclass
class TeamApiDeps:
    """What the host (main.py) lends the team side; built with keywords only."""

    # required: where things live and who the members are
    brain_key: Callable[[str], str]  # dashboard brain name -> resolved path
    session_store: _Getter
    task_store: _Getter
    resonance_store: _Getter  # GoalStore, the agent identity registry
    agents_meta: Callable[[str], list]  # root -> [{slug, name, ...}]
    agent_info: Callable[[str, str], Optional[dict]]  # (root, agent_key) -> {slug, name, system, ...} | None
    room_ports: Callable[[Any], dict]  # (api) -> engines, accounts, usage, gate, steer, tool_scope, lessons

    store_path: Optional[Path] = None  # None = STATE_DIR/team.sqlite3
    owner_name: _Hook = None  # () -> machine owner's login, shown as team creator
    agent_files: Any = None  # team_host.AgentFiles: agent files, models and the Auto switch

    # talking to the owner
    broadcast: _Hook = None  # async (packet) -> every open tab
    letter: _Hook = None  # async (item) -> the owner's inbox
    phone: _Hook = None  # async (item) -> the owner's phone
    letter_read: _Hook = None  # (ref) -> letters under it marked read
    report: _Hook = None  # main._notify_owner: where a job given from another chat is reported back

    # shared ledgers and learning; each a () -> object getter, or None
    ceiling: _Hook = None  # agent_ledger.TeamCeiling, the shared turn ceiling
    projector: _Hook = None  # feedback_projector.FeedbackProjector
    judge: _Hook = None  # agent_judge.Judge
    learning: _Hook = None  # agent_lessons.TeamLearning
    contrib_reader: _Hook = None  # result_ref -> pulse_contrib rows still in force

    # what a member turn is given to read
    attach: _Hook = None  # (team, attachments) -> [{name, path, image}]
    docs_block: _Hook = None  # (team, tools=) -> documents/folder block
    recall_block: _Hook = None  # (brain_id, agent_key, query) -> matching long-term memory
    skill_block: _Hook = None  # (team, slugs) -> the skills named with /skill
    describe: _Hook = None  # (team, files, caption) -> awaitable pinning a text description of the pictures

    mandate_deps: _Hook = None  # what a mandate may look at (mandate_host.Senses); None = stored, never observed
    check_command: _Hook = None  # (command, cwd) -> {ran, exit, output, error} for `command_ok`
    work_dir: _Hook = None  # team -> pinned working folder, '' when none
    job_done: _Hook = None  # (team, task) once a job closed as done


class RouteRefusal(TeamRefusal):
    """A refusal of one of the addresses below, in both languages, with extra fields for the page."""

    def __init__(self, status, vi, en, **extra):
        super().__init__(vi, status)
        self.words, self.extra = (vi, en), extra

    def text(self, pick=None):
        return (pick or localefmt.chu)(*self.words)

    def payload(self, pick):
        return {'ok': False, 'error': self.text(pick), **self.extra}


class TeamApi:
    """Everything about teams, reached from the rest of the server through one object."""

    def __init__(self, deps: TeamApiDeps):
        self.deps = deps
        self.main = MainLoop()
        self._records = self._runner = self._mandates = None
        self._init_lock = threading.RLock()  # building the runner opens the store
        path = self.path()
        lock = threading.RLock()
        desk = DeskPorts(self, lock, getattr(deps.agent_files, 'lock', None))
        ProfilePorts.lend(desk, deps.agent_files)
        self.service = TeamService(TeamStore(path), desk)
        self.views = TeamViews(self.service)
        checks = AcceptanceStore(path)
        self.quality = QualitySettings(checks, self.service)
        self.acceptance = Acceptance(checks, self.quality, self.service)
        self.profiles = AgentProfiles(desk)
        self.room = room = Room(self._room_ports(path, lock))
        room.views = team_links.ShownJobs(room.kit, room.control, room.turns, room.chat)
        self.reports = TeamReports(self.service, self.acceptance.outcome)
        self.tool = TeamTool(
            self.service, self.views, self.profiles, Dispatcher(self.service), self.main, self.acceptance)
        self.room.loop.register('cards', BEAT_S, self._expire_cards, first=True)
        self.room.loop.register('acceptance', BEAT_S, self.acceptance.sweep, first=True)
        self.room.loop.register('judge', BEAT_S, self._judge_beat)
        self.room.loop.register('reports', BEAT_S, self.reports.tick)
        # The mandate engine looks at its sources on its own threads, so a slow check command holds nothing up.
        self.room.loop.register('mandates', BEAT_S, lambda: self.mandate_engine().tick(), beside=True)

    def _room_ports(self, path, lock):
        deps = self.deps
        return Ports(
            db_path=path, lock=lock, pick=localefmt.chu, push=lambda packet: self.main_push(packet),
            owner_tz=localefmt.tz, teams=team_links.Teams(self), agents=team_links.Agents(self),
            sessions=team_links.Sessions(self), jobs=team_links.Jobs(self),
            ledger=team_links.Ledger(self) if deps.ceiling else None, context=team_links.Context(self),
            feedback=team_links.Feedback(self), leader_ops=team_links.LeaderOps(self),
            judge=team_links.Judge(self) if deps.judge else None, signals=team_links.Signals(self),
            docs=team_links.Docs(self), notify=self._notify, approval=team_links.Approval(self),
            acceptance=team_links.AcceptanceDoor(self), once=team_links.Once(), marks=team_links.Marks(self),
            split_shares=team_links.split_shares, on_job_done=(self._job_done,), **deps.room_ports(self))

    # ---- stores, opened on first use

    def path(self) -> Path:
        chosen = self.deps.store_path
        if not chosen:
            import config as cfgmod

            chosen = Path(cfgmod.STATE_DIR) / 'team.sqlite3'
        return Path(chosen)

    def exists(self) -> bool:
        return self._records is not None or self.path().is_file()

    def teams(self) -> TeamRecords:
        with self._init_lock:
            if self._records is None:
                self._records = TeamRecords(self.path(), self.service.store)
            return self._records

    def team_row(self, team_id) -> Optional[dict]:
        return self.teams().get(team_id) if team_id and self.exists() else None

    def brain_of_agent(self, agent_key) -> str:
        """The brain an assistant lives in, by its lasting key."""
        row = self.deps.resonance_store().agent_any(agent_key) if agent_key else None
        return (row or {}).get('brain_id') or ''

    def runner(self) -> TeamRunner:
        with self._init_lock:
            if self._runner is None:
                deps = self.deps
                # Every new job, whoever opens it, gets the criteria its team asks for.
                deps.task_store().quality_prepare_task = self.acceptance.ensure

                def lent(get):
                    return get() if get else None

                self._runner = TeamRunner(
                    teams=self.teams(), tasks=deps.task_store(), sessions=deps.session_store(), room=self.room,
                    service=self.service, agent_info=lambda root, key: deps.agent_info(root, key),
                    acceptance=self.acceptance, admin=LeaderHost(self.profiles, self.register_agent),
                    projector=lent(deps.projector), judge=lent(deps.judge), learning=lent(deps.learning))
            return self._runner

    # ---- effects

    def push(self, packet):
        return self.deps.broadcast(packet) if self.deps.broadcast else None

    def main_push(self, packet) -> None:
        sent = self.push(packet)
        if inspect.isawaitable(sent):
            self.main.spawn(sent)

    def _notify(self, team, text, kind, key) -> None:
        # Only a letter that waits for an answer is filed under its key; each stop of a job is news of its own.
        waiting = kind == 'waiting'
        self.service.notify_owner(team['id'], text, waiting, key if waiting else None)

    def _job_done(self, job, message_id) -> None:
        hook, team = self.deps.job_done, self.team_row(job.get('team_id'))
        if hook and team:
            self.room.kit.on_loop(hook, team, job)  # it opens background work of its own

    def register_agent(self, root: str, slug: str) -> dict:
        return self.deps.resonance_store().agent_register(RS.Principal('owner', 'owner', root), slug)

    def kick(self) -> None:
        """Look for waiting jobs now instead of at the next beat. Safe from any thread."""
        self.room.jobs.wake()

    def guard(self):
        """The lock of accepting an output, for outside changes that make outputs void (deleting an assistant)."""
        return self.room.kit.lock if self.exists() else contextlib.nullcontext()

    async def io(self, fn: Callable, *args, **kwargs) -> Any:
        return await self.main.off_loop(lambda: fn(*args, **kwargs))

    def view(self, team: dict) -> dict:
        return self.views.detail(team['team_id'])

    def brain_root(self, brain: str) -> str:
        found = self.service.ports.brain_path(brain or '')
        if not found:
            raise TeamError('http.no_brain', 404)
        return found

    def known_brain(self, brain: str) -> str:
        """`brain_root` for the room's addresses, in the room's own kind of refusal."""
        try:
            return self.brain_root(brain)
        except TeamError as no:
            raise Refused(no.status, no.text(localefmt.chu)) from no

    def submit(self, team_id, text, *, mentions=(), as_job=False, client_msg_id='', via=None) -> dict:
        """The owner's message from another part of the server, on a worker thread."""
        try:
            return self.main.wait(self.room.chat.send(
                team_id, text, mentions=mentions, as_job=as_job, client_msg_id=client_msg_id, via=via))
        except Refused as no:
            raise TeamRefusal(no.text, no.status) from no

    def add_documents(self, team: dict, attachments: Any, links: Any) -> dict:
        """Files and links picked for a team outside a message; how many were asked for and how many went in."""
        files = [item for item in attachments or [] if isinstance(item, dict)][:DOCUMENTS_MAX]
        urls = list(dict.fromkeys(url for url in (str(one or '').strip() for one in links or []) if url))[:DOCUMENTS_MAX]
        kept = self.deps.attach(team, files) if files and self.deps.attach else []
        pictures = [item for item in kept if item.get('image')]
        if pictures and self.deps.describe:
            self.main.spawn(self.deps.describe(team, pictures, ''))
        chats, sid = self.deps.session_store(), team['session_id']
        # http and https only: nothing else becomes a link.
        linked = sum(1 for url in urls if re.match(r'^https?://', url, re.I) and chats.add_session_link(sid, url, ''))
        return {'files': kept, 'links': linked, 'failed': len(files) - len(kept) + len(urls) - linked}

    def mandate_engine(self) -> MandateEngine:
        """The one engine behind every team's department mandate. Building it opens no file."""
        with self._init_lock:
            if self._mandates is None:
                self._mandates = MandateEngine(mandate_host.database(self), **mandate_host.ports_for(self))
            return self._mandates

    # ---- background

    def _expire_cards(self):
        self.runner().expire_approvals()

    def _judge_beat(self):
        if self.deps.judge:
            self.runner().judge_tick()

    async def start(self) -> None:
        self.main.bind()
        if self.exists():
            await asyncio.to_thread(self.runner)  # copies and upgrades an older store before the room reads it
        self.room.start()
        if self.deps.judge:
            self.room.kit.spawn(self._judge_without_teams(), 'team-judge-beat')

    async def _judge_without_teams(self) -> None:
        """No team yet, private chats only: messages the judge holds back still run out of time."""
        while not self.exists():
            judge = self.deps.judge()
            released = await asyncio.to_thread(judge.tick)
            if released:
                self.room.kit.spawn(judge.process_released(released))
            await asyncio.sleep(BEAT_S)


_CURRENT: list = [None]


def current() -> Optional[TeamApi]:
    """This process's team side, set by `register`; None before."""
    return _CURRENT[0]


# error code of runner.decide_approval -> (vi, en)
_APPROVAL_ERRORS = {
    'not_found': ('Không có yêu cầu này', 'No such request'),
    'already_decided': ('Yêu cầu đã được quyết ở nơi khác', 'This request was already decided'),
    'stale': ('Việc đã sửa, yêu cầu này không còn hợp lệ', 'The job changed; this request is void'),
    'expired': ('Yêu cầu đã hết hạn', 'This request has expired'),
    'job_ended': ('Việc đã kết thúc', 'The job has already ended'),
    'member_left': ('Người xin đã rời nhóm', 'The member who asked left the team'),
    'not_revocable': (
        'Chỉ thu hồi được yêu cầu đã duyệt mà chưa dùng',
        'Only an approved, unused request can be revoked',
    ),
    'key_reused': ('Mã lần bấm đã dùng cho yêu cầu khác', 'This decision key was used elsewhere'),
}
_UNDECIDED = ('Không quyết được', 'Could not decide')


def _int_or_none(value):
    """int(value), or None for an empty or non-numeric value."""
    with contextlib.suppress(TypeError, ValueError):
        return None if value in (None, '') else int(value)
    return None


def register(app, deps: TeamApiDeps) -> TeamApi:
    """Mount the `/teams/*` addresses. Call AFTER main.py's last route so the older route table keeps its order."""
    api = _CURRENT[0] = TeamApi(deps)
    team_tool.install(api.tool)
    app.on_event('startup')(api.start)
    app.include_router(team_routes.build_router(api.service, api.views, api.main))
    app.include_router(acceptance_routes.build_router(api.service, api.acceptance, api.quality, api.main))
    app.include_router(team_room_routes.build_router(api.room, api.known_brain))
    _mount_rest(app.router, api)
    return api


def _mount_rest(router, api: TeamApi) -> None:
    frame = TeamFrame(api.service, api.main)
    team = '/teams/{team_id}'

    def add(method, path, call, scope='team'):
        frame.add(router, method, team + path, call, scope)

    def detail(ctx):
        return {'team': api.views.detail(ctx.team['team_id'])}

    def reaction(ctx):
        """A reaction, its reasons, the speak/quiet axis and a comment. Opens no turn and calls no model. The same
        `nonce` again returns the current state; one already used on another message is refused."""
        body, reasons = ctx.body, ctx.body.get('reasons')
        if not (reasons is None or isinstance(reasons, list)):
            raise RouteRefusal(400, 'Lý do phải là danh sách', 'Reasons must be a list')
        message_id = _int_or_none(ctx.path['message_id'])
        try:
            now = api.runner().react(
                ctx.team['team_id'], message_id or 0, body.get('value'), reasons=reasons,
                comment=str(body.get('comment') or ''), nonce=str(body.get('nonce') or ''),
                axis=str(body.get('axis') or ''), seen_sha=body.get('seen_sha') or None)
        except NonceConflict as used:
            raise TeamRefusal(used.text(), 409) from used
        return {'reaction': now}

    def files(ctx):
        """Documents added from the team's info panel, without a message."""
        if api.deps.attach is None:
            raise RouteRefusal(
                501, 'Máy chủ chưa hỗ trợ tài liệu nhóm', 'Team documents are not supported here')
        added = api.add_documents(ctx.team, ctx.body.get('attachments'), None)['files']
        if not added:
            raise RouteRefusal(400, 'Không thêm được file nào', 'No file could be added')
        return {'files': added, 'session_id': ctx.team['session_id']}

    def authority(ctx):
        """The owner grants, edits or revokes full authority for the leader: `{mode: "full"|"limited", grant}`. No
        NAOTA_TEAM directive reaches it, so a leader can never promote itself."""
        mode, grant = str(ctx.body.get('mode') or ''), ctx.body.get('grant')
        if mode not in ('full', 'limited'):
            raise RouteRefusal(400, 'Chế độ không hợp lệ', 'Invalid mode')
        if mode == 'full' and not isinstance(grant, dict):
            raise RouteRefusal(400, 'Thiếu hộp cấp quyền', 'Missing grant')
        if mode == 'full':
            api.runner().grant_authority(ctx.team['team_id'], grant, by='owner')
        else:
            why = str(ctx.body.get('reason') or 'chủ thu hồi')[:200]
            api.runner().revoke_authority(ctx.team['team_id'], by='owner', reason=why)
        return detail(ctx)

    def managed(ctx):
        """Marks (or unmarks) an assistant as "managed by this team"; at most one team manages it."""
        on = flag(ctx.body.get('on', True))
        try:
            api.runner().set_managed(ctx.team['team_id'], ctx.path['agent_key'], on, by='owner')
        except TeamRefusal as no:
            raise TeamRefusal(no.text(), 409) from no
        return detail(ctx)

    def approvals(ctx):
        return {'approvals': api.runner().approvals_view(ctx.team['team_id'], ctx.query.get('task_id') or None)}

    def decide(ctx):
        """The owner's answer on one approval card: `decision` approve | reject | changes | revoke, a `note`, a
        `decision_key` (one per click: a retry replays the first answer) and `expected_rev` (the job revision the
        card showed)."""
        body = ctx.body
        decision = str(body.get('decision') or '').strip().lower()
        note, key = str(body.get('note') or '')[:2000], str(body.get('decision_key') or '').strip()[:80]
        if decision not in ('approve', 'reject', 'changes', 'revoke'):
            raise RouteRefusal(400, 'Quyết định không hợp lệ', 'Invalid decision')
        if decision != 'revoke' and not key:
            raise RouteRefusal(400, 'Thiếu mã lần bấm', 'Missing decision key')
        if decision in ('reject', 'changes') and not note.strip():
            raise RouteRefusal(
                400, 'Ghi lý do để trợ lý biết hướng sửa',
                'Add a reason so the assistant knows what to change')
        done = api.runner().decide_approval(
            ctx.team['team_id'], ctx.path['approval_id'], decision, note=note, decision_key=key,
            expected_rev=_int_or_none(body.get('expected_rev')), by='owner')
        if done.get('ok'):
            api.kick()
            return {'status': done.get('status'), 'replay': bool(done.get('replay')), 'approval': done.get('approval')}
        why = done.get('error') or ''
        words = _APPROVAL_ERRORS.get(why, _UNDECIDED)
        raise RouteRefusal(
            404 if why == 'not_found' else 409, *words, error=why, message=localefmt.chu(*words),
            approval=done.get('approval'))

    def usage(ctx):
        return {'usage': _team_usage_cached(ctx.team['team_id'])}

    def task_usage(ctx):
        import team_usage

        return {'usage': team_usage.task_usage(ctx.team['team_id'], ctx.task['id'])}

    add('POST', '/messages/{message_id}/reaction', reaction)
    add('POST', '/files', files)
    add('POST', '/authority', authority)
    add('POST', '/members/{agent_key}/managed', managed)
    add('GET', '/approvals', approvals)
    add('POST', '/approvals/{approval_id}/decide', decide)
    add('GET', '/usage', usage)
    add('GET', '/tasks/{task_id}/usage', task_usage, 'task')

    async def mandate_work(team_id, brain, work):
        """`work()` off the loop once the team resolves. No team: the usual 404, raised."""

        def body():
            try:
                api.service.in_brain(api.brain_root(brain), team_id)
            except TeamError as no:
                raise SaidError(no.text(lambda vi, en: vi), no.text(lambda vi, en: en), status=no.status) from no
            return work()

        return await api.io(body)

    # Only these addresses write a mandate: no NAOTA_TEAM directive and no tool reaches the engine.
    router.include_router(make_mandate_router(api.mandate_engine(), mandate_work))
