"""HTTP side of team chats (T1) for the dashboard; see section 15.1 of the team-chat spec.

The dashboard has a single account and main.py's auth and CSRF middleware run first, so any
request that gets here comes from the owner. Every route checks that the team belongs to the
brain in use; another brain's team id is answered as missing (404).

Messages go out through `POST /teams/{id}/messages` (decision R2 of the T1 plan). Replies and
queue state come back over the shared WebSocket as `team_message` / `team_state` packets; member
turns and the dispatcher run in the background (`deps.spawn`), so routes answer at once.

`team.sqlite3` is opened lazily: until someone uses a team the file does not exist, and the
dispatch loop and restart recovery return immediately.
"""

from __future__ import annotations

import asyncio, contextlib, itertools, re, sys, threading, time  # noqa: E401
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import Request
from fastapi.responses import JSONResponse

import avatar_upload, localefmt, resonance_store as RS, task_store, team_store  # noqa: E401
from team_runner import TeamRunner, run_io
from team_store import TeamError

# Dispatcher beat: the same 5 seconds as the Kanban loop (spec 8.3).
LOOP_EVERY_S = 5.0
# How often jobs blocked for over a day get a reminder.
REMIND_EVERY_S = 3600.0
# How often the shared turn ledger is reconciled with team_turns (T2, design 9.1).
RECONCILE_EVERY_S = 60.0
# Finished jobs listed on a team's Jobs tab.
FINISHED_SHOWN = 30
# The archive has no ceiling the owner would notice (Jobs tab redesign, 2026-11-16), so it is
# listed light (title, who, when) up to this many rows and paged in the browser; a job's report
# loads only when it is opened.
ARCHIVE_SHOWN = 500
# A step's brief on a job card is cut to a line or two, never the full instruction.
STEP_BRIEF_MAX = 240
# Pinned messages shown in the strip above the chat, like the decision log of a turn.
PINNED_SHOWN = 20
# Files, and separately links, accepted by the create box (team_docs.MAX_PER_SEND).
CREATE_DOCS_MAX = 10
# Per-job caps a brand-new team starts without (see TeamOps.create).
NEW_TEAM_UNCAPPED = ('task_turns', 'task_steps')
# A picture attached to a team message is described before the member turns; past this the turns
# run anyway, without the description.
DESCRIBE_TIMEOUT_S = 120.0

_CARD_STEP_LIMIT = 20


def _step_cards(steps: list) -> list:
    """Per step of a job card: member, kind, status and the opening words of the brief."""

    def card(step: dict) -> dict:
        shown = {name: step.get(name) or '' for name in ('agent_key', 'kind', 'status')}
        shown['brief'] = ' '.join(str(step.get('brief') or '').split())[:STEP_BRIEF_MAX]
        return shown

    return [card(step) for step in steps[:_CARD_STEP_LIMIT]]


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


# Shapes of the host callbacks, named once so the field list below reads as a table.
_Getter = Callable[[], Any]
_Hook = Optional[Callable[..., Any]]


@dataclass
class TeamApiDeps:
    """What the host (main.py) lends the team routes. Built with keywords only, so the order here is
    free: the required lookups first, then optional hooks grouped by the part of the team that
    uses them."""

    # -- required: where things live and who the members are
    brain_key: Callable[[str], str]  # dashboard brain name -> resolved path
    session_store: _Getter  # the SessionStore
    task_store: _Getter  # the Kanban TaskStore (kanban.sqlite3)
    resonance_store: _Getter  # GoalStore, the agent identity registry
    agents_meta: Callable[[str], list]  # root -> [{slug, name, ...}]
    agent_info: Callable[[str, str], Optional[dict]]  # (root, agent_key) -> {slug, name, system} | None
    engine_for: Callable[[dict, str, str], tuple]  # (team, agent_key, role) -> (engine, model, async fn)

    # -- plumbing
    spawn: Callable[[Any], Any] = field(default=asyncio.ensure_future)
    store_path: Optional[Path] = None  # None = STATE_DIR/team.sqlite3
    owner_name: Optional[Callable[[], str]] = None  # machine owner's login, shown as team creator
    admin: Any = None  # host operations behind the leader's full-authority commands (T3)

    # -- talking back to the owner
    broadcast: _Hook = None  # async (packet) -> every open tab
    notify: _Hook = None  # async (team session_id, text) -> owner's inbox
    notice_done: _Hook = None  # (ref) -> mark notices filed under it read (answered approval, 2026-11-18)
    # (owner_chat, text, *, kind, label, source, ngan, brain, dedup) -> (ok, error), sync or async;
    # where a job Naota Core handed the team is reported back (main._notify_owner)
    report: _Hook = None

    # -- shared ledgers and learning (T2 to T4); each a () -> object getter, or None
    ceiling: _Hook = None  # agent_ledger.TeamCeiling, the shared turn ceiling
    projector: _Hook = None  # feedback_projector.FeedbackProjector
    judge: _Hook = None  # agent_judge.Judge (T3 part J)
    learning: _Hook = None  # agent_lessons.TeamLearning (T3 part L)
    contrib_reader: _Hook = None  # result_ref -> pulse_contrib rows still in force (T4)

    # -- what a member turn is given to read
    attach: _Hook = None  # (team, attachments) -> [{name, path, image}]
    docs_block: _Hook = None  # team -> documents/folder block
    recall_block: _Hook = None  # (brain_id, agent_key, query) -> matching long-term memory
    skill_block: _Hook = None  # (team, slugs) -> the skills named with /skill
    # (team, files, caption) -> awaitable pinning a text description of the pictures, awaited
    # before the member turns of that message (team turns read text only)
    describe: _Hook = None

    # -- acceptance and mandates
    # parts a department mandate needs (team_mandate.MandateEngine deps): brain_root,
    # kanban_failures, mcp_status, run_test, open_job. None = mandates stored, never observed.
    mandate_deps: _Hook = None
    check_command: _Hook = None  # (command, cwd) -> {ran, exit, output, error} for `command_ok`
    brain_root: _Hook = None  # team -> Path of its brain, for acceptance product paths
    work_dir: _Hook = None  # team -> pinned working folder, '' when none
    job_done: _Hook = None  # (team, task) once a job closed as done


async def _json_body(request: Request) -> dict:
    parsed = None
    with contextlib.suppress(Exception):
        parsed = await request.json()
    return parsed if isinstance(parsed, dict) else {}


def _refusal(code: int, vi: str, en: str, **extra) -> JSONResponse:
    return JSONResponse({'ok': False, 'error': localefmt.chu(vi, en), **extra}, status_code=code)


def _store_refusal(ex: Exception, code: int = 400) -> JSONResponse:
    return JSONResponse({'ok': False, 'error': str(ex)}, status_code=code)


def _regs_of(rs, root: str, members) -> dict:
    """Registry rows of `members` keyed by agent_key: one query via agents_by_keys when the store
    has it, otherwise a lookup per member."""
    keys = [member['agent_key'] for member in members or []]
    batch = getattr(rs, 'agents_by_keys', None)
    if callable(batch):
        return batch(root, keys)
    return {key: rs.agent_by_key(root, key) for key in keys}


def _queue_counts(queue: dict) -> dict:
    return {name: len(queue[name]) for name in ('running', 'waiting', 'blocked')}


def _notify_with_ref(notify, session_id: str, text: str, ref: str):
    """The host's notify, passing `ref` only when there is one and the host takes it."""
    try:
        return notify(session_id, text, ref=ref) if ref else notify(session_id, text)
    except TypeError:  # a host notify that takes no `ref` (older hosts, tests)
        return notify(session_id, text)


async def _settled(outcome):
    """`outcome`, awaited first when a host callback handed back a coroutine."""
    return await outcome if asyncio.iscoroutine(outcome) else outcome


def _mandate_module():
    """team_mandate, imported on first use (it is only needed once a team has a mandate)."""
    import team_mandate

    return team_mandate


def _warn(message: str) -> None:
    print(message, file=sys.stderr)


@contextlib.contextmanager
def _logged(label: str):
    """Swallow an Exception raised inside, noting `label Type: message` on stderr."""
    try:
        yield
    except Exception as ex:  # noqa: BLE001
        _warn(f'{label} {type(ex).__name__}: {ex}')


class TeamApi:
    def __init__(self, deps: TeamApiDeps):
        self.deps = deps
        # Nothing is opened up front. The store and runner appear on first use; the loop task, the
        # event loop and its thread are noted once the dispatcher (or a route) starts running.
        self._teams: Optional[team_store.TeamStore] = None
        self._runner: Optional[TeamRunner] = None
        self._loop_task: Optional[asyncio.Future] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._loop_thread: Optional[int] = None
        self._init_lock = threading.RLock()  # re-entrant: building the runner opens the store
        self._bg: set = set()  # background futures kept alive until they finish

    def path(self) -> Path:
        chosen = self.deps.store_path
        if not chosen:
            import config as cfgmod

            chosen = Path(cfgmod.STATE_DIR) / 'team.sqlite3'
        return Path(chosen)

    def exists(self) -> bool:
        if self._teams is not None:
            return True
        return self.path().is_file()

    def teams(self) -> team_store.TeamStore:
        # Created lazily from worker threads (routes run through run_io): the lock keeps it to one
        # store, one runner and one accept_lock.
        with self._init_lock:
            built = self._teams
            if built is None:
                built = team_store.TeamStore(self.path())
                self._teams = built
        return built

    def _spawn(self, value: Any) -> None:
        if not asyncio.iscoroutine(value):
            return
        # A route body runs on a worker thread (`io` -> run_io) where ensure_future finds no event
        # loop; a recheck scheduled there never ran and the job sat in acceptance_checking. Such
        # work is handed over to the main loop instead.
        loop = self._loop
        elsewhere = threading.get_ident() != self._loop_thread
        if loop is not None and elsewhere and not loop.is_closed():
            # Closed in the meantime (RuntimeError): schedule it here and report below.
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._spawn, value)
                return
        try:
            started = self.deps.spawn(value)
        except Exception as ex:  # noqa: BLE001
            value.close()
            _warn(f'[team] không tạo được việc nền: {type(ex).__name__}: {ex}')
        else:
            if isinstance(started, asyncio.Future):
                self._hold(started)

    def _hold(self, future: asyncio.Future) -> None:
        """The loop keeps only weak references; hold background work (reply turns, WS packets,
        inbox messages) until it finishes so it cannot be garbage collected halfway."""
        self._bg.add(future)
        future.add_done_callback(self._bg.discard)

    def runner(self) -> TeamRunner:
        with self._init_lock:
            return self._make_runner()

    def _publish_packet(self, packet: dict) -> None:
        if self.deps.broadcast is not None:
            self._spawn(self.deps.broadcast(packet))

    def _notify_owner(self, team_id: str, text: str, ref: str = '') -> None:
        if self.deps.notify is None:
            return

        async def deliver():
            team = await asyncio.to_thread(self.teams().get, team_id)
            # A muted team never reaches the owner's inbox or devices, even when it tags the owner.
            if team and not team.get('muted'):
                await _settled(_notify_with_ref(self.deps.notify, team['session_id'], text, ref))

        self._spawn(deliver())

    def _notice_handled(self, ref: str) -> None:
        # The request a notice was about got handled (an approval answered): stop the bell.
        if self.deps.notice_done is not None:
            outcome = self.deps.notice_done(ref)
            if asyncio.iscoroutine(outcome):
                self._spawn(outcome)

    def _optional(self, factory):
        return None if factory is None else factory()

    def _make_runner(self) -> TeamRunner:
        if self._runner is not None:
            return self._runner
        deps = self.deps
        built = TeamRunner(
            teams=self.teams(),
            tasks=deps.task_store(),
            sessions=deps.session_store(),
            engine_for=lambda team, key, role: deps.engine_for(team, key, role),
            agent_info=lambda root, key: deps.agent_info(root, key),
            publish=self._publish_packet,
            notify=self._notify_owner,
            worker_id='team-runner',
            admin=deps.admin,
            ceiling=self._optional(deps.ceiling),
            projector=self._optional(deps.projector),
            judge=self._optional(deps.judge),
            learning=self._optional(deps.learning),
            contrib_reader=deps.contrib_reader,
            docs_block=deps.docs_block,
            recall_block=deps.recall_block,
            check_command=deps.check_command,
            brain_root=deps.brain_root,
            work_dir=deps.work_dir,
            job_done=deps.job_done,
            skill_block=deps.skill_block,
        )
        self._runner = built
        built.notice_done = self._notice_handled
        if self._loop is not None:
            built._loop = self._loop
            built._loop_thread = self._loop_thread
        return built

    def mandates(self):
        """The department mandate store, kept in the team store's file."""
        store = getattr(self, '_mandates', None)
        if store is None:
            store = self._mandates = _mandate_module().MandateStore(self.teams().path)
        return store

    def mandate_engine(self):
        """The engine that observes mandates, built once; None when the host gave no mandate deps."""
        wiring = self.deps.mandate_deps
        if wiring is not None and getattr(self, '_mandate_engine', None) is None:
            self._mandate_engine = _mandate_module().MandateEngine(
                self.mandates(), self.runner(), wiring()
            )
        return None if wiring is None else self._mandate_engine

    def kick(self) -> None:
        """Wake the dispatcher now instead of at the next 5-second beat. Safe from any thread."""
        runner = self.runner()
        runner._on_loop(lambda: self._spawn(runner.dispatch_once(wait=False)))

    def guard(self):
        """The runner's output-acceptance lock (R3), for outside changes that invalidate team output
        (deleting an agent). With no team store there are no team turns, so nothing to lock."""
        if not self.exists():
            return contextlib.nullcontext()
        return self.runner().accept_lock

    async def io(self, fn: Callable, *args, **kwargs) -> Any:
        """Run a writing route's body on a worker thread (R5), cancelled the same way as the runner.
        Notes the calling loop and thread first, so work spawned from the worker finds its way home."""
        self._loop = asyncio.get_running_loop()
        self._loop_thread = threading.get_ident()
        rebind = getattr(self._runner, '_bind_loop', None)  # only a runner that exists already
        if rebind is not None:
            rebind()
        return await run_io(fn, *args, **kwargs)

    # ---- views ----

    def _identity(self, team: dict, m: dict, reg: dict, by_slug: dict) -> dict:
        """{slug, name, avatar} of a member, tied to its agent_key (review 4f6268bd #1).

        The current assistant file counts only while the key's registry row is `active`: a retired
        key (assistant deleted) or one `missing` awaiting the owner may share its slug with a
        DIFFERENT assistant. A confirmed identity is snapshotted into the team store. Otherwise the
        last snapshot of this very key is used; records too old to have one fall back to the key
        itself (slug at join time, avatar seeded from the key), never to a newcomer with that slug.
        """
        slug = reg.get('slug') or m['slug_at_join']
        confirmed = by_slug.get(slug) if reg.get('status') == 'active' else None
        snapshot = m.get('identity')
        if not confirmed:
            if snapshot:
                return dict(snapshot)
            name = m['slug_at_join'] or slug
            return dict(slug=slug, name=name, avatar=None, avatar_seed=m['agent_key'])
        live = dict(slug=slug, name=confirmed.get('name') or slug, avatar=confirmed.get('avatar'))
        if snapshot != live:
            self.teams().set_identity(team['team_id'], m['agent_key'], live)
        return live

    @staticmethod
    def _model_badge(info: dict) -> Optional[dict]:
        label = info.get('model_label')
        if not label:
            return None
        return dict(
            model=str(info.get('model') or ''), label=str(label), main=bool(info.get('model_main'))
        )

    def member_views(
        self,
        team: dict,
        meta: Optional[list] = None,
        members: Optional[list] = None,
        regs: Optional[dict] = None,
    ) -> list:
        """Active members with their name and the avatar their assistant file uses right now (with
        none chosen the dashboard derives one from the slug, as on the Partners page). Identity
        follows the agent_key (`_identity`)."""
        root = team['brain_id']
        by_slug = self._files_by_slug(root, meta)
        rs = self.deps.resonance_store()
        # The Teams list passes `members` and `regs` already read for many teams at once.
        members = self.teams().members(team['team_id']) if members is None else members
        regs = _regs_of(rs, root, members) if regs is None else regs

        def view_of(m: dict) -> dict:
            reg = regs.get(m['agent_key']) or {}
            ident = self._identity(team, m, reg, by_slug)
            # The member's model and title come from its file only while that file is confirmed.
            info = {}
            if reg.get('status') == 'active':
                info = by_slug.get(ident.get('slug')) or {}
            extra = {
                'agent_key': m['agent_key'],
                'model': self._model_badge(info),
                'title': str(info.get('title') or ''),
                'role': m['role'],
                'status': m['status'],
                'agent_status': reg.get('status') or '',
                'resonance_enabled': bool(reg.get('enabled')),
                'joined_at': m['joined_at'],
                'managed': bool(m.get('managed_by_team')),
            }
            return {**ident, **extra}

        return [view_of(m) for m in members]

    def _files_by_slug(self, root: str, meta: Optional[list]) -> dict:
        """Assistant files of a brain keyed by slug (`meta` when the caller read them already)."""
        listed = self.deps.agents_meta(root) if meta is None else meta
        return {entry['slug']: entry for entry in (listed or [])}

    def authors(self, team: dict, meta: Optional[list] = None) -> dict:
        """{agent_key: {slug, name, avatar}} for EVERY assistant ever in the team, departed ones too,
        so old messages keep their writer's name and picture (review b93c46bd #2), keyed by
        agent_key rather than slug (review 4f6268bd #1). The team picture and @ suggestions use
        only active members, not this."""
        root = team['brain_id']
        by_slug = self._files_by_slug(root, meta)
        rs = self.deps.resonance_store()
        everyone = self.teams().members(team['team_id'], include_removed=True)
        regs = _regs_of(rs, root, everyone)
        return {
            m['agent_key']: self._identity(team, m, regs.get(m['agent_key']) or {}, by_slug)
            for m in everyone
        }

    def faces(
        self, team: dict, meta: list, members: Optional[list] = None, regs: Optional[dict] = None
    ) -> dict:
        """List picture of a team: up to four active faces, leader first, plus the head count."""
        leader = team.get('leader_key')
        active = sorted(
            (
                one
                for one in self.member_views(team, meta, members, regs)
                if one['status'] == 'active'
            ),
            key=lambda one: (one['agent_key'] != leader, one['joined_at']),
        )
        faces = [{key: one[key] for key in ('slug', 'name', 'avatar')} for one in active[:4]]
        return {'faces': faces, 'member_count': len(active)}

    def counts(self, team_id: str) -> dict:
        return _queue_counts(self.deps.task_store().team_queue(team_id))

    def last_message(self, team: dict) -> Optional[dict]:
        """Preview line of the team list (T5): sender kind, name, first 120 characters, time."""
        page = self.deps.session_store().get_team_messages_page(team['session_id'], limit=1)
        newest = (page.get('messages') or [None])[-1]
        if newest is None:
            return None
        kind, ref = newest.get('author_kind'), newest.get('author_ref')
        return {
            'author_kind': kind or '',
            'author': self.runner()._name(team, ref) if kind == 'agent' and ref else '',
            'text': ' '.join(str(newest.get('content') or '').split())[:120],
            'ts': newest.get('ts') or 0,
        }

    def unread(self, team: dict) -> dict:
        """Assistant and system messages since the owner last read the team (`n`, at most 99) and how
        many of them call the owner (`at`): the badge and @ mark of the team list."""
        read_at = team.get('read_at') or 0
        return self.deps.session_store().team_unread(team['session_id'], read_at)

    def view(self, team: dict) -> dict:
        team_id = team['team_id']
        queue = self.deps.task_store().team_queue(team_id)
        meta = self.deps.agents_meta(team['brain_id']) or []
        runner = self.runner
        return dict(
            team,
            members=self.member_views(team, meta),
            authors=self.authors(team, meta),
            creator=self.creator(team),
            counts=_queue_counts(queue),
            running=[{'id': job['id'], 'title': job['title']} for job in queue['running']],
            busy=runner().busy_view(team_id),
            authority=runner().authority_view(team_id),
            usage=runner().usage(team_id),
            quality_policy=runner().quality.policy(team_id),
            acceptance_template=runner().quality.template(team_id),
            mandate=self.mandate_summary(team_id),
        )

    def mandate_summary(self, team_id: str) -> Optional[dict]:
        """The team's mandate for its Team tab, with each source's last state; None without one."""
        mandates_mod = _mandate_module()
        store = self.mandates()
        found = store.get(team_id)
        if found:
            return {
                **found,
                'sources_state': mandates_mod.sources_view(store, found),
                'observing': self.deps.mandate_deps is not None,
            }
        return None

    def creator(self, team: dict) -> dict:
        """Who made and runs the team: a person, not an assistant. Naota has a single owner account,
        so every team, older ones included, belongs to it; the name comes from the server's login
        settings, never from the client."""
        login = ''
        if self.deps.owner_name is not None:
            with contextlib.suppress(Exception):
                login = str(self.deps.owner_name() or '')[:80]
        return {'kind': str(team.get('created_by') or 'owner'), 'you': True, 'name': login}

    def register_agent(self, root: str, slug: str) -> dict:
        owner = RS.Principal('owner', 'owner', root)
        return self.deps.resonance_store().agent_register(owner, slug)

    # ---- background ----

    def prime(self) -> None:
        """At startup, recovery is needed only for a team store that existed already. On a fresh
        install there is nothing to recover, and recovering a store created a moment ago would
        wrongly block running jobs and refund turns that are holding seats."""
        self._recovered = not self.exists()
        self._last_remind = self._last_reconcile = 0.0

    async def _recover_once(self, runner) -> None:
        self._recovered = True
        await runner._io(runner.archive_orphans)
        found = await runner._io(runner.recover)
        resumed, cut = found['resumed'], found.get('replies')
        if resumed:
            self._spawn(runner.resume_jobs(resumed))
        if cut:
            self._spawn(runner.retry_cut_replies(cut))
        for job in found.get('rechecks') or ():
            self._spawn(runner.recheck(job))

    def _start_mandate_watch(self, runner) -> None:
        # Mandates look at their granted sources when due (plain code, no model), in the background
        # and never twice at once: a slow check command must not hold up team dispatch. A run stuck
        # for 15 minutes no longer blocks the next one.
        engine = self.mandate_engine()
        if engine is None:
            return
        now = asyncio.get_running_loop().time()
        still_busy = getattr(self, '_mandate_busy', False)
        if still_busy and now - getattr(self, '_mandate_busy_at', 0.0) <= 900:
            return
        self._mandate_busy, self._mandate_busy_at = True, now

        async def watch():
            try:
                # One broken source must not stop the team loop.
                with _logged('[team mandate]'):
                    if await runner._io(engine.tick):
                        self.kick()
            finally:
                self._mandate_busy = False

        self._spawn(watch())

    async def tick(self) -> None:
        """One beat: recover (once, if needed), start the next queued jobs, and hourly remind about
        jobs blocked for over a day."""
        if not hasattr(self, '_recovered'):
            self.prime()
        if not self.exists():
            # Private chats only, no team store yet: proactive waits still expire on time.
            return await self._judge_tick_without_teams()
        runner = self.runner()
        if not self._recovered:
            await self._recover_once(runner)
        # Approval requests past their deadline close first, so their jobs stay stopped with a reason.
        await runner._io(runner.expire_approvals)
        self._start_mandate_watch(runner)
        # Jobs blocked by a passing error whose retry time came go back in the queue before dispatch.
        with _logged('[team retry]'):  # one broken retry must not stop the team loop
            await runner._io(runner.retry_due)
        await runner.dispatch_once(wait=False)
        # T3 part J: judge waits older than 30 minutes expire (teams and private chats), in the background.
        await runner._io(runner.judge_tick)
        beat = asyncio.get_running_loop().time()
        since_reconcile = beat - getattr(self, '_last_reconcile', 0.0)
        if runner.ceiling is not None and since_reconcile >= RECONCILE_EVERY_S:
            self._last_reconcile = beat
            await runner._io(runner.reconcile_ceiling)
        if beat - self._last_remind >= REMIND_EVERY_S:
            self._last_remind = beat
            await runner._io(runner.remind_blocked)
        await self.core_reports()

    async def core_reports(self) -> int:
        """Report jobs Naota Core handed a team back to the chat that asked, once per state worth
        telling (done, cancelled, stopped for the owner). A failed send is tried again next beat;
        the inbox copy is deduplicated."""
        reporter = self.deps.report
        if reporter is None:
            return 0
        import team_dispatch

        delivered = 0
        for item in await self.io(team_dispatch.due_reports, self):
            accepted = False
            with _logged('[team core report]'):  # one bad channel never stops the team loop
                said = await _settled(
                    reporter(
                        item['report_to'],
                        item['text'],
                        kind='report',
                        label=localefmt.chu('Team', 'Team'),
                        source='team',
                        ngan=item['short'],
                        brain=item['brain'],
                        dedup=item['dedup'],
                    )
                )
                # A host answering (False, why) refused it: tried again next beat.
                accepted = not (isinstance(said, tuple) and said and not said[0])
            if accepted:
                store = self.deps.task_store()
                await self.io(store.team_core_said, item['task_id'], item['key'], item['closed'])
                delivered += 1
        return delivered

    async def _judge_tick_without_teams(self) -> None:
        """No team store yet (private chats only): still expire proactive-message waits on time."""
        judge = self._optional(self.deps.judge)
        released = await asyncio.to_thread(judge.tick) if judge is not None else None
        if released:
            self._spawn(judge.process_released(released))

    async def loop(self) -> None:
        """The dispatch loop, every 5 seconds (spec 8.3)."""
        pause = LOOP_EVERY_S
        while True:
            # A cancelled loop stops here: CancelledError is no Exception, _logged lets it through.
            with _logged('[team loop]'):
                await self.tick()
            await asyncio.sleep(pause)


class OpError(Exception):
    """A failed team operation with its HTTP code and a message in both languages (routes answer
    JSON, the `naota_team` tool answers text)."""

    def __init__(self, code: int, vi: str, en: str, **extra):
        super().__init__(vi)
        self.code = code  # HTTP status the route answers with
        self.vi = vi
        self.en = en
        self.extra = extra  # more JSON fields for the refusal body


_ARCHIVED_REASON = 'nhóm đã lưu trữ'
_EDITABLE_TEAM_FIELDS = ('name', 'description', 'status', 'avatar_image', 'tags')


class TeamOps:
    """Team management shared by the `/teams/*` routes and the `naota_team` tool, so the rules
    live in one place (the assistant must exist, `accept_lock` is held, archiving cancels work,
    reopening resumes it) and the web page and chat behave alike. Everything runs on a worker
    thread (routes via `api.io`, the tool via `asyncio.to_thread`). Raises `OpError` or the
    store's `TeamError`."""

    def __init__(self, api: 'TeamApi'):
        self.api, self.deps = api, api.deps

    def _locked(self):
        """The runner's accept_lock, held around changes that invalidate team output (R3)."""
        return self.api.runner().accept_lock

    # ---- lookups ----

    def root(self, brain: str) -> str:
        resolved = self.deps.brain_key(brain or '')
        if resolved and Path(resolved).is_dir():
            return resolved
        raise OpError(404, 'Không tìm thấy brain', 'Brain not found')

    def team(self, root: str, team_id: str) -> dict:
        found = self.api.teams().get(team_id) if self.api.exists() else None
        if found and found['brain_id'] == root:
            return found
        raise OpError(404, 'Không có nhóm này', 'Team not found')

    def slugs(self, root: str) -> set:
        return {entry['slug'] for entry in (self.deps.agents_meta(root) or [])}

    def member_key(self, team: dict, who: str) -> str:
        """agent_key of a current or former member named by agent_key or by slug."""
        wanted = str(who or '').strip()
        everyone = self.api.teams().members(team['team_id'], include_removed=True)
        hit = next((m for m in everyone if wanted in (m['agent_key'], m.get('slug_at_join'))), None)
        if hit is None and wanted:
            hit = self.deps.resonance_store().agent(team['brain_id'], wanted) or None
        if hit is None:
            raise OpError(404, f'Không có thành viên: {wanted}', f'No such member: {wanted}')
        return hit['agent_key']

    # ---- changes ----

    def create(
        self,
        brain: str,
        root: str,
        name: str,
        members: list,
        leader: str = '',
        description: str = '',
        client_req_id: str = '',
    ) -> dict:
        """Make a team. Returns {"team": the team row, "duplicate": bool}."""
        title = str(name or '').strip()
        picked = [str(slug) for slug in (members or []) if str(slug or '').strip()]
        lead = str(leader or '').strip()
        if not title:
            raise OpError(400, 'Thiếu tên nhóm', 'Team name is required')
        if lead and lead not in picked:
            picked.append(lead)
        # A team needs at least one assistant; its creator is a person, not an AI member.
        if not picked:
            raise OpError(400, 'Chọn ít nhất một trợ lý', 'Pick at least one assistant')
        known = self.slugs(root)
        unknown = ', '.join(slug for slug in picked if slug not in known)
        if unknown:
            raise OpError(400, f'Không có trợ lý: {unknown}', f'No such assistant: {unknown}')
        store = self.api.teams()
        # A double click or a slow network resending the same request id gets the team already
        # made, never a second session or team.
        request_id = str(client_req_id or '').strip()[:80]
        earlier = store.find_by_request(root, request_id) if request_id else None
        if earlier is not None:
            return {'team': earlier, 'duplicate': True}
        keys = {
            slug: self.api.register_agent(root, slug)['agent_key'] for slug in dict.fromkeys(picked)
        }
        team_id = team_store.new_team_id()
        session_id = self.deps.session_store().create_session(
            brain=brain, channel=f'team:{team_id}', title=title[:120]
        )
        # The creator is always the owner who passed the server's login (Naota has one account).
        try:
            made = store.create_team(
                root,
                title,
                str(description or ''),
                session_id,
                team_id=team_id,
                members=[(key, slug) for slug, key in keys.items()],
                leader_key=keys[lead] if lead else None,
                client_req_id=request_id or None,
                by='owner',
            )
        except Exception:
            # The team could not be made (store busy too long...): drop the orphan session.
            self._drop_session(session_id)
            raise
        if made['team_id'] != team_id:
            # Two requests with one id raced and the other won: this session belongs to nothing.
            self._drop_session(session_id)
            return {'team': made, 'duplicate': True}
        # Owner decision 2026-11-12, after a customer: a team exists to get the job done, a few more
        # tokens are fine. A NEW team has no cap on the replies and steps of one job, so a job runs
        # to its end instead of pausing at 12 replies or 8 steps for "Cho thêm lượt". The daily team
        # cap, the stop after two identical results and the engine limits still apply; older teams
        # keep their caps, and the owner can set numbers under Advanced.
        try:
            made = store.set_caps(team_id, dict.fromkeys(NEW_TEAM_UNCAPPED), by='host')
        except Exception as ex:  # noqa: BLE001 - the team exists, it just keeps the default caps
            _warn(
                f'[team] new team {team_id}: per-job caps kept at their defaults '
                f'({type(ex).__name__}: {ex})'
            )
        return {'team': made, 'duplicate': False}

    def update(self, root: str, team_id: str, **fields) -> dict:
        """Rename, describe, change the picture or the status (`active`/`paused`/`archived`).
        Archiving cancels waiting and blocked jobs; reopening resumes. Returns the updated row."""
        before = self.team(root, team_id)
        changes = {
            name: value
            for name, value in fields.items()
            if value is not None and name in _EDITABLE_TEAM_FIELDS
        }
        if changes:
            runner = self.api.runner()
            with runner.accept_lock:
                updated = self.api.teams().update(team_id, **changes)
            self._after_status(runner, team_id, changes.get('status'), before)
            runner._state(team_id)
            return updated
        return before

    def _after_status(self, runner, team_id: str, status: Optional[str], before: dict) -> None:
        """Archiving cancels the team's open work; reopening a team that was not active resumes."""
        if status == 'archived':
            open_jobs = self.deps.task_store().team_queue(team_id)
            for job in [*open_jobs['waiting'], *open_jobs['blocked']]:
                runner.cancel_job(job['id'], _ARCHIVED_REASON)
            runner.cancel_idle_running(team_id, _ARCHIVED_REASON)
        elif status == 'active' and before['status'] != 'active':
            runner._on_loop(lambda: self.api._spawn(runner.resume_team(team_id)))
            self.api.kick()

    def add_member(self, root: str, team_id: str, slug: str) -> dict:
        self.team(root, team_id)
        chosen = str(slug or '').strip()
        if chosen not in self.slugs(root):
            raise OpError(400, f'Không có trợ lý: {chosen}', f'No such assistant: {chosen}')
        key = self.api.register_agent(root, chosen)['agent_key']
        self.api.teams().add_member(team_id, key, chosen)
        return self._refreshed(team_id)

    def remove_member(self, root: str, team_id: str, agent_key: str) -> dict:
        self.team(root, team_id)
        with self._locked():
            removed = self.api.teams().remove_member(team_id, agent_key)
        if removed:
            return self._refreshed(team_id)
        raise OpError(404, 'Không phải thành viên đang hoạt động', 'Not an active member')

    def _refreshed(self, team_id: str) -> dict:
        """Tell open pages the team changed, then the row as it is now."""
        runner = self.api.runner()
        runner._state(team_id)
        return self.api.teams().get(team_id)

    def set_leader(self, root: str, team_id: str, agent_key: Optional[str]) -> dict:
        self.team(root, team_id)
        with self._locked():
            row = self.api.teams().set_leader(team_id, str(agent_key) if agent_key else None)
        if row['leader_key']:
            # A job that stopped for want of a leader can go on now.
            self.api.runner().resume_no_leader(team_id)
            self.api.kick()
        self.api.runner()._state(team_id)
        return row

    def delete(self, root: str, team_id: str) -> dict:
        """Remove an ARCHIVED team for good: its row in the team store and its chat session. Returns
        the removed row."""
        self.team(root, team_id)
        with self._locked():
            row = self.api.teams().delete_team(team_id)
        self._drop_session(row['session_id'])
        self.api.runner()._publish({'type': 'team_state', 'team_id': team_id, 'deleted': True})
        return row

    def _drop_session(self, sid: str) -> None:
        def forget_github() -> None:
            from github_repos import forget_session
            from github_store import store

            forget_session(sid)
            store().delete_session(sid)

        # The chat's GitHub worktrees go too, except one still holding unsaved or unpushed work.
        # Cleanup is best effort: each part may fail on its own.
        for cleanup in (lambda: self.deps.session_store().delete(sid), forget_github):
            with contextlib.suppress(Exception):
                cleanup()


_ACTIVE_OPS: list = [None]


def current() -> Optional[TeamOps]:
    """This process's `TeamOps` (set by `register`), so the `naota_team` plugin needs no main
    import. None until registered (tests without a host)."""
    return _ACTIVE_OPS[0]


async def _described_then(api: 'TeamApi', team: dict, pics: list, caption: str, then: Any) -> None:
    """Describe a team message's pictures, then run what follows (`then()`, its member turns). A
    slow or failed description never stops the turns; the documents block then says the picture
    could not be read."""
    try:
        describing = api.deps.describe(team, pics, caption)
        await asyncio.wait_for(describing, DESCRIBE_TIMEOUT_S)
    except Exception as ex:  # noqa: BLE001 - timeouts and engine errors alike
        _warn(f'[team] không tả được ảnh: {type(ex).__name__}: {str(ex)[:200]}')
    if then is None:
        return
    await then()


_BRAIN_MISSING = ('Không tìm thấy brain', 'Brain not found')
_TEAM_MISSING = ('Không có nhóm này', 'Team not found')
_JOB_MISSING = ('Không có việc này trong nhóm', 'No such job in this team')
_JOB_ENDED = ('Việc đã kết thúc', 'The job has already ended')

# error code of runner.decide_approval -> (vi, en)
_APPROVAL_ERRORS = {
    'not_found': ('Không có yêu cầu này', 'No such request'),
    'already_decided': ('Yêu cầu đã được quyết ở nơi khác', 'This request was already decided'),
    'stale': ('Việc đã sửa, yêu cầu này không còn hợp lệ', 'The job changed; this request is void'),
    'expired': ('Yêu cầu đã hết hạn', 'This request has expired'),
    'job_ended': _JOB_ENDED,
    'member_left': ('Người xin đã rời nhóm', 'The member who asked left the team'),
    'not_revocable': (
        'Chỉ thu hồi được yêu cầu đã duyệt mà chưa dùng',
        'Only an approved, unused request can be revoked',
    ),
    'key_reused': ('Mã lần bấm đã dùng cho yêu cầu khác', 'This decision key was used elsewhere'),
}
# error code of runner.decide_acceptance -> (vi, en)
_ACCEPTANCE_ERRORS = {
    'not_found': ('Việc này chưa có tiêu chí nghiệm thu', 'This job has no acceptance criteria'),
    'not_waiting': ('Việc không ở bước chờ nghiệm thu', 'The job is not waiting for acceptance'),
    'product_changed': (
        'Sản phẩm đã đổi sau lần kiểm, cần kiểm lại',
        'The product changed after the check',
    ),
    'note_required': ('Ghi điều cần sửa', 'Say what should change'),
    'stale_card': (
        'Thẻ này đã cũ, xem thẻ nghiệm thu mới nhất',
        'This card is out of date; see the latest one',
    ),
    'bad_decision': ('Quyết định không hợp lệ', 'Invalid decision'),
}
_UNDECIDED = ('Không quyết được', 'Could not decide')
# The system line posted when the owner switches a team's work mode.
_WORK_MODE_NOTICES = {
    'full': 'Chủ nhóm cho nhóm tự làm hành động ra ngoài, không cần hỏi từng bước.',
    'gated': 'Chủ nhóm đặt lại: hành động ra ngoài của nhóm phải chờ duyệt.',
}
_MANDATE_STATUS_WORDS = {'active': 'bật', 'paused': 'tạm dừng', 'off': 'tắt', 'revoked': 'thu hồi'}


def _int_or_none(value):
    """int(value), or None for an empty or non-numeric value."""
    with contextlib.suppress(TypeError, ValueError):
        return None if value in (None, '') else int(value)
    return None


def _dicts_only(items) -> list:
    return list(filter(lambda item: isinstance(item, dict), list(items or [])))


def register(app, deps: TeamApiDeps) -> TeamApi:
    """Mount the `/teams/*` routes. Call AFTER main.py's last route so the older route table keeps
    its order."""
    api = TeamApi(deps)
    api.ops = ops = TeamOps(api)
    _ACTIVE_OPS[0] = ops

    def _op_refusal(ex: Exception) -> JSONResponse:
        if isinstance(ex, OpError):
            return _refusal(ex.code, ex.vi, ex.en, **ex.extra)
        return _store_refusal(ex)

    @app.on_event('startup')
    async def _team_loop_start():
        api.prime()
        api._loop_task = asyncio.create_task(api.loop())

    def _brain_root(brain: str) -> Optional[str]:
        resolved = deps.brain_key(brain or '')
        if resolved and Path(resolved).is_dir():
            return resolved
        return None

    def _resolve_team(team_id: str, brain: str):
        """(team, None) or (None, refusal) for a team of the brain in use."""
        root = _brain_root(brain)
        if root is None:
            return None, _refusal(404, *_BRAIN_MISSING)
        found = api.teams().get(team_id) if api.exists() else None
        if found and found['brain_id'] == root:
            return found, None
        return None, _refusal(404, *_TEAM_MISSING)

    def _own_task(team_id: str, task_id: str) -> Optional[dict]:
        job = deps.task_store().get_task(task_id)
        ours = bool(job) and job.get('lane') == 'team' and job.get('team_id') == team_id
        return job if ours else None

    # Review T1, R5: the whole body of EVERY route (team lookup and every read of the session, task
    # and team stores or agent files included) runs on a worker thread through `api.io`; the event
    # loop only reads the request body. WS packets and background work created there are handed
    # back to the loop by the runner (call_soon_threadsafe). Changes that invalidate team output
    # (removing a member, changing the leader, amending a job, archiving) hold the runner's
    # `accept_lock` (R3).

    def _in_team(team_id: str, brain: str, work):
        """Run `work(team)` off the loop once the team resolves; otherwise answer the refusal."""

        def body():
            team, refusal = _resolve_team(team_id, brain)
            return work(team) if refusal is None else refusal

        return api.io(body)

    def _in_job(team_id: str, task_id: str, brain: str, work):
        """Like `_in_team`, for a job that must belong to the team: `work(team, task)`."""

        def per_team(team):
            job = _own_task(team_id, task_id)
            return work(team, job) if job else _refusal(404, *_JOB_MISSING)

        return _in_team(team_id, brain, per_team)

    def _attempt(action, code: int = 400):
        """(result, None) for a store call, or (None, refusal) when it raises TeamError."""
        try:
            result = action()
        except TeamError as ex:
            return None, _store_refusal(ex, code)
        return result, None

    def _op(action):
        """(result, None) for a team operation, or (None, refusal) when it raises OpError or the
        store's TeamError."""
        try:
            result = action()
        except (OpError, TeamError) as ex:
            return None, _op_refusal(ex)
        return result, None

    def _team_after(change) -> Any:
        """The team view after `change()`, or the refusal for a failed operation."""
        changed, refusal = _op(change)
        return refusal if refusal is not None else {'ok': True, 'team': api.view(changed)}

    def _pictures_of(files: list) -> list:
        described = api.deps.describe is not None
        return [item for item in files if item.get('image')] if described else []

    def _add_reactions(team: dict, message: dict, owner_marks: dict, agent_marks: dict) -> None:
        mid = int(message['id'])
        message['reaction'] = owner_marks.get(mid)
        message['agent_reactions'] = api.runner().agent_reactions_view(team, agent_marks.get(mid))

    def _mark_reactions(team: dict, sid: str, messages: list) -> None:
        """Owner and assistant reactions on each message of `messages` (one query each)."""
        ids = [m['id'] for m in messages]
        mine = api.teams().reactions_for(sid, ids)
        theirs = api.teams().agent_reactions_for(sid, ids)
        for message in messages:
            _add_reactions(team, message, mine, theirs)

    def _wake(team_id: str) -> None:
        """Start the dispatcher now and tell open pages the team changed."""
        api.kick()
        api.runner()._state(team_id)

    def _team_now(team_id: str) -> dict:
        return {'ok': True, 'team': api.view(api.teams().get(team_id))}

    def _job_steps(task_id: str) -> list:
        cards: list = []
        with contextlib.suppress(Exception):  # a broken step list never hides the job
            cards = _step_cards(api.teams().steps(task_id))
        return cards

    @app.get('/teams')
    async def teams_list(brain: str = 'brain', before: Optional[float] = None, limit: int = 50):
        def listing():
            root = _brain_root(brain)
            if root is None:
                return _refusal(404, *_BRAIN_MISSING)
            if not api.exists():
                return {'ok': True, 'teams': [], 'next': None}
            meta = deps.agents_meta(root) or []
            store = api.teams()
            listed = store.list_teams(root, limit=limit, before=before)
            # Members of every listed team, with all their registry rows read in ONE query rather
            # than a connection per member (225 for 15 teams, most of the list's time).
            roster = {row['team_id']: store.members(row['team_id']) for row in listed}
            regs = _regs_of(deps.resonance_store(), root, list(itertools.chain(*roster.values())))

            def list_row(row: dict) -> dict:
                own_members = roster[row['team_id']]
                return {
                    **row,
                    'counts': api.counts(row['team_id']),
                    'last': api.last_message(row),
                    'unread': api.unread(row),
                    **api.faces(row, meta, own_members, regs),
                }

            rows = [list_row(row) for row in listed]
            # Only unpinned teams move the cursor: pinned ones always sit on the first page.
            unpinned = [row for row in rows if not row.get('pinned_at')]
            full_page = len(unpinned) >= max(1, min(int(limit), 200))
            return {
                'ok': True,
                'teams': rows,
                'next': unpinned[-1]['updated_at'] if full_page else None,
            }

        return await api.io(listing)

    @app.get('/teams/unread')
    async def teams_unread(brain: str = 'brain'):
        """How many of the brain's teams hold messages the owner has not read (2026-11-19): the red
        dot on the rail's Team entry, instead of a bell notice for every team answer."""

        def tally():
            root = _brain_root(brain)
            if root is None or not api.exists():
                return {'ok': True, 'teams': 0}
            unread_teams = [
                row
                for row in api.teams().list_teams(root, limit=200)
                if (api.unread(row) or {}).get('n')
            ]
            return {'ok': True, 'teams': len(unread_teams)}

        return await api.io(tally)

    @app.post('/teams')
    async def teams_create(request: Request, brain: str = 'brain'):
        body = await _json_body(request)

        def make():
            made, refusal = _op(
                lambda: ops.create(
                    brain,
                    ops.root(brain),
                    body.get('name'),
                    list(body.get('members') or []),
                    body.get('leader_slug') or '',
                    body.get('description') or '',
                    body.get('client_req_id') or '',
                )
            )
            if refusal is not None:
                return refusal
            answer = {'ok': True, 'team': api.view(made['team'])}
            if made['duplicate']:
                answer['duplicate'] = True
            elif body.get('attachments') or body.get('links'):
                # Documents and links picked in the create box (2026-11-12). A resent request finds
                # the team made already and adds nothing twice; a document that fails never undoes
                # the team, the answer says how many were asked and how many went in.
                answer['documents'] = _add_documents(
                    made['team'], body.get('attachments'), body.get('links')
                )
            return answer

        return await api.io(make)

    def _left_out_note(team: dict, n: int) -> tuple:
        """(vi, en) about `n` attached files the team did not keep: its list is full, or the upload
        is gone."""
        import sessions as _sessions

        cap = _sessions.SESSION_ASSETS_MAX
        full = False
        with contextlib.suppress(Exception):  # the note must never fail the send
            full = len(deps.session_store().list_session_files(team.get('session_id') or '')) >= cap
        if full:
            return (
                f'{n} file chưa vào được team: team đã đủ {cap} tài liệu. '
                'Gỡ bớt tài liệu ở tab Thông tin rồi gửi lại.',
                f'{n} file(s) did not get into the team: it already holds {cap} documents. '
                'Remove some in the Info tab, then send again.',
            )
        return (
            f'{n} file chưa vào được team (file không còn ở chỗ tải lên). '
            'Chọn lại file rồi gửi lại.',
            f'{n} file(s) did not get into the team (the upload is no longer there). '
            'Pick the file again and resend.',
        )

    def _add_files(team: dict, attachments: Any) -> list:
        """Uploaded files, or files already in the brain, become team documents; pictures get
        described."""
        if api.deps.attach is None:
            return []
        kept = api.deps.attach(team, _dicts_only(attachments))
        pictures = _pictures_of(kept)
        if pictures:
            api.runner()._on_loop(
                lambda: api._spawn(_described_then(api, team, pictures, '', None))
            )
        return kept

    def _add_documents(team: dict, attachments: Any, links: Any) -> dict:
        wanted_files = _dicts_only(attachments)[:CREATE_DOCS_MAX]
        stripped = [str(url or '').strip() for url in list(links or [])]
        wanted_links = list(dict.fromkeys([url for url in stripped if url][:CREATE_DOCS_MAX]))
        kept = _add_files(team, wanted_files) if wanted_files else []
        sid = team.get('session_id') or ''
        # http and https only, as POST /sessions/{id}/assets/links: nothing else becomes a link.
        linked = sum(
            1
            for url in wanted_links
            if sid
            and re.match(r'^https?://', url, re.I)
            and deps.session_store().add_session_link(sid, url, '')
        )
        missed = len(wanted_files) - len(kept) + len(wanted_links) - linked
        return {'files': kept, 'links': linked, 'failed': missed}

    @app.get('/teams/{team_id}')
    async def teams_get(team_id: str, brain: str = 'brain'):
        def show(team):
            # Pinned messages for the strip above the chat (the list member turns follow).
            pins = deps.session_store().team_decisions(team['session_id'], PINNED_SHOWN)
            pinned = [
                {
                    **{key: pin[key] for key in ('id', 'ts', 'author_kind', 'author_ref')},
                    'content': str(pin.get('content') or '')[:400],
                }
                for pin in pins
            ]
            # No usage block (2026-11-18): nothing on the page reads it and summing it slowed every
            # open. `typing` feeds the "is typing" strip when the chat opens or reconnects.
            team_view = api.view(team)
            typing = api.teams().active_turns(team_id)
            return {'ok': True, 'team': team_view, 'typing': typing, 'pinned': pinned}

        return await _in_team(team_id, brain, show)

    @app.patch('/teams/{team_id}')
    async def teams_patch(team_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)

        def edit(team):
            fields = {key: body[key] for key in _EDITABLE_TEAM_FIELDS if key in body}
            # Team picture: '' removes it (back to the members' collage); a name must be one of the
            # uploaded pictures.
            picture = fields.get('avatar_image', '')
            if picture is None:
                fields['avatar_image'] = ''
            elif picture != '' and not avatar_upload.hop_le(picture):
                return _refusal(
                    400,
                    'Ảnh team không hợp lệ, tải lại ảnh.',
                    'Invalid team picture, upload it again.',
                )
            return _team_after(lambda: ops.update(team['brain_id'], team_id, **fields))

        return await _in_team(team_id, brain, edit)

    @app.delete('/teams/{team_id}')
    async def teams_delete(team_id: str, brain: str = 'brain'):
        """Delete an archived team for good. A team not archived yet: 400 asking to archive first."""

        def remove(team):
            gone, refusal = _op(lambda: ops.delete(team['brain_id'], team_id))
            return refusal if refusal is not None else {'ok': True, 'deleted': gone['team_id']}

        return await _in_team(team_id, brain, remove)

    @app.post('/teams/{team_id}/members')
    async def teams_member_add(team_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)
        slug = str(body.get('slug') or '').strip()
        return await _in_team(
            team_id,
            brain,
            lambda team: _team_after(lambda: ops.add_member(team['brain_id'], team_id, slug)),
        )

    @app.delete('/teams/{team_id}/members/{agent_key}')
    async def teams_member_remove(team_id: str, agent_key: str, brain: str = 'brain'):
        return await _in_team(
            team_id,
            brain,
            lambda team: _team_after(
                lambda: ops.remove_member(team['brain_id'], team_id, agent_key)
            ),
        )

    @app.post('/teams/{team_id}/leader')
    async def teams_leader(team_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)
        leader = body.get('agent_key')
        return await _in_team(
            team_id,
            brain,
            lambda team: _team_after(lambda: ops.set_leader(team['brain_id'], team_id, leader)),
        )

    @app.post('/teams/{team_id}/caps')
    async def teams_caps(team_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)
        caps = body.get('caps') or {}

        def set_caps(team):
            capped, refusal = _attempt(lambda: api.teams().set_caps(team_id, caps))
            return {'ok': True, 'team': api.view(capped)} if refusal is None else refusal

        return await _in_team(team_id, brain, set_caps)

    @app.get('/teams/{team_id}/queue')
    async def teams_queue(team_id: str, brain: str = 'brain'):
        def queue_view(team):
            queue = deps.task_store().team_queue(team_id)
            reply = {**queue, 'ok': True, 'busy': api.runner().busy_view(team_id)}
            # Owner, 2026-11-16: "anh cần biết các agent đang có những nhiệm vụ gì". Jobs running or
            # waiting for the owner carry their steps, so the card lists every member on the job.
            for job in [*reply['running'], *reply['blocked']]:
                job['steps'] = _job_steps(job['id'])
            return {**reply, **_finished(team)}

        return await _in_team(team_id, brain, queue_view)

    def _finished(team: dict) -> dict:
        """Finished jobs for the Jobs tab: `finished` (not yet marked Done by the owner, each with a
        short report: result and who did which step) and `archived` (marked Done); deleted ones
        are left out. The archive is a light list (title, who, when) of up to ARCHIVE_SHOWN jobs;
        the page loads one job's report from GET /teams/{id}/tasks/{task_id} when it is opened."""
        import finished_marks
        import job_marks

        history = deps.task_store().team_history(team['team_id'], ARCHIVE_SHOWN)
        results = {row['id']: str(row.get('result') or '')[:4000] for row in history}
        jobs = [
            {
                'id': f'team:{row["id"]}',
                'task_id': row['id'],
                'title': row.get('title') or '',
                'bucket': 'done',
                'status': row.get('status') or '',
                'cancelled': row.get('status') == 'cancelled',
                'created_at': row.get('created_at'),
                'updated_at': row.get('updated_at'),
            }
            for row in history
        ]
        split = (jobs, [])
        with contextlib.suppress(Exception):
            split = job_marks.split_jobs(
                jobs, finished_marks.of_brain(team['brain_id']), ARCHIVE_SHOWN
            )
        shown, archived = split[0][:FINISHED_SHOWN], split[1]
        for job in shown:
            job.update(result=results.get(job['task_id'], ''), steps=_job_steps(job['task_id']))
        who: dict = {}
        with contextlib.suppress(Exception):
            who = api.teams().step_agents([job['task_id'] for job in archived])
        for job in archived:
            job['agents'] = who.get(job['task_id'], [])
        return {'finished': shown, 'archived': archived}

    @app.post('/teams/{team_id}/queue/{task_id}/priority')
    async def teams_priority(team_id: str, task_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)

        def reorder(team, task):
            on = bool(body.get('on', True))
            try:
                order = deps.task_store().team_priority(
                    task_id, on, int(body.get('expected_queue_version') or 0)
                )
            except task_store.QueueConflict as ex:
                said = localefmt.chu('Hàng đợi vừa thay đổi', 'The queue just changed')
                return JSONResponse(
                    {'ok': False, 'code': 'queue_changed', 'queue': ex.queue, 'error': said},
                    status_code=409,
                )
            except task_store.QueueError:
                return _refusal(
                    409, 'Việc này không còn ở hàng chờ', 'This job is no longer waiting'
                )
            api.runner()._state(team_id)
            return {'ok': True, 'queue': order}

        return await _in_job(team_id, task_id, brain, reorder)

    @app.get('/teams/{team_id}/tasks/{task_id}')
    async def teams_task(team_id: str, task_id: str, brain: str = 'brain'):
        def detail(team, task):
            import team_usage

            sid = team['session_id']
            thread = deps.session_store().team_messages_of_task(sid, task_id)
            # The job filter uses this list: without the reactions, an emoji clicked there would wipe
            # the reason and the comment (review T2).
            _mark_reactions(team, sid, thread)
            check = api.runner().acceptance_view(team, task_id)
            return {
                'ok': True,
                'task': task,
                'steps': api.teams().steps(task_id),
                'messages': thread,
                'acceptance': check,
                'completion_valid': bool(check) and check.get('completion_valid', False),
                'usage': team_usage.task_usage(team_id, task_id),
            }

        return await _in_job(team_id, task_id, brain, detail)

    @app.post('/teams/{team_id}/tasks/{task_id}/cancel')
    async def teams_task_cancel(team_id: str, task_id: str, brain: str = 'brain'):
        def cancel(team, task):
            was = api.runner().cancel_job(task_id, owner_cancel=True)
            if was is not None:
                api.kick()
                return {'ok': True, 'previous': was}
            return _refusal(409, *_JOB_ENDED)

        return await _in_job(team_id, task_id, brain, cancel)

    @app.post('/teams/{team_id}/tasks/{task_id}/amend')
    async def teams_task_amend(team_id: str, task_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)
        change = str(body.get('text') or '').strip()

        def amend(team, task):
            if not change:
                return _refusal(400, 'Thiếu nội dung sửa', 'The change is empty')
            runner, store = api.runner(), deps.task_store()
            with runner.accept_lock:
                shares = runner.result_shares(store.get_task(task_id))
                rev = store.team_amend(task_id, change)
                ended = rev is None
                if not ended:
                    runner.on_job_amended(task_id)
            if ended:
                return _refusal(409, *_JOB_ENDED)
            runner._state(team_id)
            # T3 (6.1): amending AFTER a result exists costs its submitters -0.4, split per 6.5 when
            # there was a summary (review T3 P P3).
            runner.pulse_task_event(
                'revise', team_id, list(shares), f'revise:{task_id}:{rev}', shares=shares
            )
            return {'ok': True, 'revision': rev}

        return await _in_job(team_id, task_id, brain, amend)

    @app.post('/teams/{team_id}/tasks/{task_id}/answer')
    async def teams_task_answer(team_id: str, task_id: str, request: Request, brain: str = 'brain'):
        """The owner answers a job stopped on a step (the Reply box of a "Waiting for you" card,
        2026-11-19): the answer goes into the chat and the stopped step runs again with it."""
        body = await _json_body(request)
        answer = str(body.get('answer') or '').strip()
        text = str(body.get('text') or '').strip()
        client_msg_id = str(body.get('client_msg_id') or '').strip()[:120]

        def reply(team, task):
            if not answer:
                return _refusal(400, 'Gõ câu trả lời trước khi gửi', 'Type your answer first')
            runner = api.runner()
            outcome = runner.answer_blocked(task_id, answer, text=text, client_msg_id=client_msg_id)
            if outcome is not None:
                api.kick()
                runner._state(team_id)
                return {'ok': True, **outcome}
            return _refusal(
                409,
                'Việc này không còn chờ câu trả lời; tải lại để xem trạng thái mới',
                'This job no longer waits for an answer; reload to see where it stands',
            )

        return await _in_job(team_id, task_id, brain, reply)

    @app.post('/teams/{team_id}/tasks/{task_id}/unblock')
    async def teams_task_unblock(
        team_id: str, task_id: str, request: Request, brain: str = 'brain'
    ):
        body = await _json_body(request)
        action = str(body.get('action') or 'resume')

        def unblock(team, task):
            if action not in ('retry', 'resume'):
                return _refusal(400, 'Thao tác không hợp lệ', 'Invalid action')
            runner = api.runner()
            latest = deps.task_store().get_task(task_id) or {}
            if latest.get('block_kind') in runner.APPROVAL_BLOCKS:
                return _refusal(
                    409,
                    'Việc này đang chờ quyết định trên thẻ duyệt; hãy duyệt, sửa yêu cầu hay huỷ việc',
                    'This job waits for a decision on its approval card; decide, edit or cancel the job',
                )
            if runner.unblock(task_id, action):
                _wake(team_id)
                return {'ok': True}
            return _refusal(409, 'Việc không ở trạng thái bị chặn', 'The job is not blocked')

        return await _in_job(team_id, task_id, brain, unblock)

    @app.post('/teams/{team_id}/pin')
    async def teams_pin(team_id: str, request: Request, brain: str = 'brain'):
        """Pin (`on: true`) the team to the top of the list, or unpin it."""
        on = bool((await _json_body(request)).get('on'))

        def pin(team):
            api.teams().set_pinned(team_id, on)
            return dict(ok=True, pinned=on)

        return await _in_team(team_id, brain, pin)

    @app.post('/teams/{team_id}/tasks/{task_id}/extend')
    async def teams_task_extend(team_id: str, task_id: str, brain: str = 'brain'):
        """The "Cho thêm lượt" button (T5): raise the limit the job just hit by one notch and go on."""

        def extend(team, task):
            bumped = api.runner().extend_job(task_id)
            if bumped is not None:
                api.kick()
                return {**bumped, 'ok': True}
            return _refusal(
                409, 'Việc không bị chặn vì hết lượt', 'The job is not blocked by a limit'
            )

        return await _in_job(team_id, task_id, brain, extend)

    def _task_titles(team_id: str, messages: list) -> dict:
        """Titles of the jobs messages point at. Finished jobs left the queue, so after a reload the
        label would show only an id; read the records, for this team's jobs only."""
        pointed = {m.get('task_id') for m in messages if m.get('task_id')}
        records = ((job_id, deps.task_store().get_task(job_id)) for job_id in pointed)
        return {
            job_id: record.get('title') or ''
            for job_id, record in records
            if record and record.get('team_id') == team_id
        }

    @app.get('/teams/{team_id}/messages')
    async def teams_messages(
        team_id: str,
        brain: str = 'brain',
        before_ts: Optional[float] = None,
        before_id: Optional[int] = None,
        limit: int = 30,
    ):
        def history(team):
            both = before_ts is not None and before_id is not None
            sid = team['session_id']
            page = deps.session_store().get_team_messages_page(
                sid, limit, (before_ts, before_id) if both else None
            )
            shown = page['messages']
            # The owner's reactions (T2) ride along with each message, read once for the page.
            ids = [m['id'] for m in shown]
            mine = api.teams().reactions_for(sid, ids)
            theirs = api.teams().agent_reactions_for(sid, ids)
            # How the reply turns to the owner's messages ended, so a reload still shows waiting,
            # answering or failed.
            ended = api.teams().replies_for(team_id, ids)
            names = _task_titles(team_id, shown)
            for message in shown:
                job_id = message.get('task_id')
                if job_id in names:
                    message['task_title'] = names[job_id]
                _add_reactions(team, message, mine, theirs)
                turns = ended.get(int(message['id']))
                if turns:
                    message['replies'] = turns
            return {**page, 'ok': True}

        return await _in_team(team_id, brain, history)

    @app.post('/teams/{team_id}/messages/{message_id}/reaction')
    async def teams_reaction(team_id: str, message_id: int, request: Request, brain: str = 'brain'):
        """A reaction, its reasons, the speak/quiet axis and a comment (spec 14; T2 contract 5). Opens
        no turn and calls no model. The same `nonce` again returns the current state (200); a nonce
        already used on another message gets 409."""
        body = await _json_body(request)

        def react(team):
            reasons = body.get('reasons')
            if not (reasons is None or isinstance(reasons, list)):
                return _refusal(400, 'Lý do phải là danh sách', 'Reasons must be a list')
            try:
                now = api.runner().react(
                    team_id,
                    message_id,
                    body.get('value'),
                    reasons=reasons,
                    comment=str(body.get('comment') or ''),
                    nonce=str(body.get('nonce') or ''),
                    axis=str(body.get('axis') or ''),
                    seen_sha=body.get('seen_sha') or None,
                )
            except TeamError as ex:
                # A nonce already used on another message: 409; any other store refusal: 400.
                return _store_refusal(ex, 409 if isinstance(ex, team_store.NonceConflict) else 400)
            return {'ok': True, 'reaction': now}

        return await _in_team(team_id, brain, react)

    @app.post('/teams/{team_id}/messages')
    async def teams_send(team_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)

        def send(team):
            if team['status'] == 'archived':
                return _refusal(409, 'Nhóm đã lưu trữ, không gửi tin được', 'The team is archived')
            runner = api.runner()
            # The owner works here now: the Teams page opens this team next time, on any device.
            api.teams().mark_owner(team_id)
            text = str(body.get('text') or '').strip()
            files: list = []
            left_out = 0
            if body.get('attachments') and api.deps.attach is not None:
                # The files become team documents (text ones are read by every member turn); the
                # message lists their names so everyone in the chat sees what was sent.
                asked = _dicts_only(body.get('attachments'))
                files = api.deps.attach(team, asked)
                left_out = max(0, len(asked) - len(files))
                if files:
                    clip = '📎 ' + ', '.join(item['name'] for item in files)
                    text = f'{text}\n\n{clip}' if text else clip
                elif left_out and not text:
                    # Nothing left to send: say why instead of "the message is empty".
                    vi, en = _left_out_note(team, left_out)
                    return _refusal(400, vi, en)
            try:
                submitted = runner.submit(
                    team_id,
                    text,
                    mentions=list(body.get('mentions') or []),
                    as_job=bool(body.get('as_job')),
                    client_msg_id=str(body.get('client_msg_id') or ''),
                    files=files,
                    mention_all=bool(body.get('mention_all')),
                )
            except TeamError as ex:
                return _store_refusal(ex)
            approval = body.get('approval_id')
            if approval:
                # A Reply (Ask) on an approval card (2026-11-18): the owner has seen the request,
                # so its notice stops ringing.
                runner.approval_answered(team_id, str(approval or '')[:80])
            _start_turns(runner, team, submitted, files, text)
            if submitted.get('task_id') and submitted['created']:
                api.kick()
            answer = {**submitted, 'ok': True}
            if left_out:
                # A file the team could not keep used to vanish silently (a customer, 2026-11-12:
                # pictures stopped uploading after a while). The page shows a readable note.
                note = localefmt.chu(*_left_out_note(team, left_out))
                answer['notes'] = [*(answer.get('notes') or []), note]
            return answer

        return await _in_team(team_id, brain, send)

    def _start_turns(runner, team: dict, submitted: dict, files: list, text: str) -> None:
        """Turns for the @-mentioned members, then the judge for the others (T3 part J), all in the
        background. Attached pictures are described into text FIRST: member turns read text only."""
        wanted = bool(submitted['replies'] or submitted.get('judge'))

        def turns():
            return runner.run_message(submitted)

        pictures = _pictures_of(files)
        if pictures:
            then = turns if wanted else None
            runner._on_loop(lambda: api._spawn(_described_then(api, team, pictures, text, then)))
        elif wanted:
            runner._on_loop(lambda: api._spawn(turns()))

    @app.post('/teams/{team_id}/files')
    async def teams_add_files(team_id: str, request: Request, brain: str = 'brain'):
        """Add documents from the team's info panel, without a message; same rules as in chat."""
        body = await _json_body(request)

        def add(team):
            if api.deps.attach is None:
                return _refusal(
                    501,
                    'Máy chủ chưa hỗ trợ tài liệu nhóm',
                    'Team documents are not supported here',
                )
            added = _add_files(team, body.get('attachments'))
            if added:
                return {'ok': True, 'files': added, 'session_id': team['session_id']}
            return _refusal(400, 'Không thêm được file nào', 'No file could be added')

        return await _in_team(team_id, brain, add)

    @app.post('/teams/{team_id}/messages/{message_id}/replies/{agent_key}/retry')
    async def teams_reply_retry(
        team_id: str, message_id: int, agent_key: str, brain: str = 'brain'
    ):
        """Retry a failed reply turn. Clicking again, or after the turn finished, returns the current
        state without starting another turn."""

        def retry(team):
            runner = api.runner()
            restarted, refusal = _attempt(
                lambda: runner.retry_reply(team_id, message_id, agent_key), 409
            )
            if refusal is not None:
                return refusal
            started = restarted is not None
            if started:
                runner._on_loop(lambda: api._spawn(runner.run_replies(restarted)))
            return {
                'ok': True,
                'retried': started,
                'replies': api.teams().replies_of(team_id, message_id),
            }

        return await _in_team(team_id, brain, retry)

    @app.post('/teams/{team_id}/messages/{message_id}/accept')
    async def teams_accept(team_id: str, message_id: int, brain: str = 'brain'):
        def accept(team):
            if team['status'] == 'archived':
                return _refusal(
                    409, 'Nhóm đã lưu trữ, không tạo việc mới được', 'The team is archived'
                )
            made, refusal = _attempt(lambda: api.runner().accept_proposal(team_id, message_id))
            if refusal is None:
                api.kick()
                return {'ok': True, 'task_id': made}
            return refusal

        return await _in_team(team_id, brain, accept)

    @app.post('/teams/{team_id}/messages/{message_id}/reject')
    async def teams_reject(team_id: str, message_id: int, brain: str = 'brain'):
        """Turn down a job proposal card (T3, the Skip button): -0.4 for the proposing agent, and the
        card changes state in every tab."""

        def reject(team):
            flipped, refusal = _attempt(
                lambda: api.runner().reject_proposal(team_id, message_id), 409
            )
            return (
                refusal
                if refusal is not None
                else {'ok': True, 'rejected': True, 'changed': flipped}
            )

        return await _in_team(team_id, brain, reject)

    @app.post('/teams/{team_id}/messages/{message_id}/decision')
    async def teams_decision(team_id: str, message_id: int, request: Request, brain: str = 'brain'):
        on = bool((await _json_body(request)).get('on', True))

        def mark(team):
            store, sid = deps.session_store(), team['session_id']
            if not store.update_team_message_meta(sid, message_id, {'decision': on}):
                return _refusal(404, 'Không có tin này trong nhóm', 'No such message in this team')
            pinned = store.team_message(sid, message_id)
            runner = api.runner()
            runner._publish({'type': 'team_message', 'team_id': team_id, 'message': pinned})
            # T3 (6.1): pinning a decision on an agent's message counts as useful evidence (+0.6);
            # unpinning sends a `void` signal.
            mid = int(message_id)
            signal = f'decision:{team_id}:{mid}'
            if on and (pinned or {}).get('author_kind') == 'agent':
                writer = [pinned.get('author_ref') or '']
                runner.pulse_task_event('decision', team_id, writer, signal, f'team:{sid}:{mid}')
            elif not on:
                runner._pulse('void_task_event', signal)
            return {'ok': True}

        return await _in_team(team_id, brain, mark)

    @app.get('/teams/{team_id}/turns')
    async def teams_turns(team_id: str, brain: str = 'brain', since: float = 0, limit: int = 500):
        def turns(team):
            return {
                'ok': True,
                'turns': api.teams().turns(team_id, since, max(1, min(int(limit), 2000))),
            }

        return await _in_team(team_id, brain, turns)

    # ---- full authority (T3, spec 13 and 15.1) ----

    @app.post('/teams/{team_id}/authority')
    async def teams_authority(team_id: str, request: Request, brain: str = 'brain'):
        """The owner grants, edits or revokes full authority for the leader:
        `{mode: "full"|"limited", grant}`. A dashboard route (auth, CSRF); no NAOTA_TEAM directive
        reaches it, so a leader can never promote itself."""
        body = await _json_body(request)

        def authority(team):
            mode = str(body.get('mode') or '')
            runner = api.runner()
            if mode not in ('full', 'limited'):
                return _refusal(400, 'Chế độ không hợp lệ', 'Invalid mode')
            grant = body.get('grant')
            if mode == 'full' and not isinstance(grant, dict):
                return _refusal(400, 'Thiếu hộp cấp quyền', 'Missing grant')

            def apply_mode():
                if mode == 'full':
                    runner.grant_authority(team_id, grant, by='owner')
                else:
                    why = str(body.get('reason') or 'chủ thu hồi')[:200]
                    runner.revoke_authority(team_id, by='owner', reason=why)

            _, refusal = _attempt(apply_mode)
            return refusal if refusal is not None else _team_now(team_id)

        return await _in_team(team_id, brain, authority)

    @app.post('/teams/{team_id}/members/{agent_key}/managed')
    async def teams_member_managed(
        team_id: str, agent_key: str, request: Request, brain: str = 'brain'
    ):
        """The owner marks (or unmarks) an agent as "managed by this team" (spec 13.3). An agent has
        at most one managing team: 409."""
        on = bool((await _json_body(request)).get('on', True))

        def managed(team):
            _, refusal = _attempt(
                lambda: api.runner().set_managed(team_id, agent_key, on, by='owner'), 409
            )
            return refusal if refusal is not None else _team_now(team_id)

        return await _in_team(team_id, brain, managed)

    # ---- long history (T4, spec 19) ----

    @app.get('/teams/{team_id}/search')
    async def teams_search(team_id: str, q: str = '', limit: int = 50, brain: str = 'brain'):
        """Search messages of THIS team only: case and accent blind, newest first, with snippets."""

        def search(team):
            hits, refusal = _attempt(
                lambda: api.runner().search(team_id, q, max(1, min(int(limit), 200)))
            )
            return {'ok': True, 'results': hits} if refusal is None else refusal

        return await _in_team(team_id, brain, search)

    @app.post('/teams/{team_id}/opened')
    async def teams_opened(team_id: str, brain: str = 'brain'):
        """The owner opened this team. GET /teams returns `owner_at`, so the Teams page reopens the
        team worked in last, on any device. Not an edit: list order and history stay as they are."""

        def opened(team):
            api.teams().mark_owner(team_id)
            # Read now: other open pages and devices clear its unread badge.
            api.runner()._publish(dict(type='team_read', team_id=team_id))
            return dict(ok=True)

        return await _in_team(team_id, brain, opened)

    @app.get('/teams/{team_id}/approvals')
    async def teams_approvals(team_id: str, brain: str = 'brain', task_id: str = ''):
        """The team's approval requests to the owner, newest first, or one job's with `task_id`."""

        def approvals(team):
            listed = api.runner().approvals_view(team_id, task_id or None)
            return dict(ok=True, approvals=listed)

        return await _in_team(team_id, brain, approvals)

    @app.post('/teams/{team_id}/approvals/{approval_id}/decide')
    async def teams_approval_decide(
        team_id: str, approval_id: str, request: Request, brain: str = 'brain'
    ):
        """The owner's answer on one approval card: `decision` approve | reject | changes | revoke,
        a `note`, a `decision_key` (one per click: a retry replays the first answer, a second tab
        gets already_decided) and `expected_rev` (the job revision the card showed). Owner only by
        construction: login and CSRF guard this route, and no NAOTA_TEAM directive or chat text
        reaches it."""
        body = await _json_body(request)
        decision = str(body.get('decision') or '').strip().lower()
        note = str(body.get('note') or '')[:2000]
        decision_key = str(body.get('decision_key') or '').strip()[:80]
        expected_rev = _int_or_none(body.get('expected_rev'))

        def decide(team):
            if decision not in ('approve', 'reject', 'changes', 'revoke'):
                return _refusal(400, 'Quyết định không hợp lệ', 'Invalid decision')
            if decision != 'revoke' and not decision_key:
                return _refusal(400, 'Thiếu mã lần bấm', 'Missing decision key')
            if decision in ('reject', 'changes') and not note.strip():
                return _refusal(
                    400,
                    'Ghi lý do để trợ lý biết hướng sửa',
                    'Add a reason so the assistant knows what to change',
                )
            outcome = api.runner().decide_approval(
                team_id,
                approval_id,
                decision,
                note=note,
                decision_key=decision_key,
                expected_rev=expected_rev,
                by='owner',
            )
            card = outcome.get('approval')
            if outcome.get('ok'):
                api.kick()
                return {
                    'ok': True,
                    'status': outcome.get('status'),
                    'replay': bool(outcome.get('replay')),
                    'approval': card,
                }
            why = outcome.get('error')
            words = _APPROVAL_ERRORS.get(why or '', _UNDECIDED)
            return _refusal(404 if why == 'not_found' else 409, *words, error=why, approval=card)

        return await _in_team(team_id, brain, decide)

    @app.post('/teams/{team_id}/work_mode')
    async def teams_work_mode(team_id: str, request: Request, brain: str = 'brain'):
        """The owner's switch: `mode` gated (outside actions wait for approval, the default) or full
        (the team acts on its own). Applies from the next step; a running step keeps its level."""
        mode = str((await _json_body(request)).get('mode') or '').strip().lower()

        def switch(team):
            if mode not in ('gated', 'full'):
                return _refusal(400, 'Quyền làm việc không hợp lệ', 'Invalid work mode')
            was = team.get('work_mode') or 'gated'
            api.teams().set_work_mode(team_id, mode)
            if was != mode:
                runner = api.runner()
                runner._post(
                    api.teams().get(team_id),
                    _WORK_MODE_NOTICES[mode],
                    author_kind='system',
                    meta={'kind': 'work_mode', 'work_mode': mode},
                )
                runner._publish({'type': 'team_state', 'team_id': team_id})
            return {'ok': True, 'work_mode': mode}

        return await _in_team(team_id, brain, switch)

    # The quality policy and the default acceptance template are owner settings, never directives.
    def _quality_error(ex: ValueError) -> JSONResponse:
        code = getattr(ex, 'code', 'invalid_quality_setting')
        return _refusal(
            409 if code in ('version_conflict', 'stale_version') else 400,
            'Thiết lập chất lượng chưa hợp lệ',
            'The quality setting is invalid',
            quality_code=code,
            detail=str(ex),
        )

    def _save_quality(team_id: str, setter, payload: dict, key: str):
        try:
            stored = setter(team_id, payload)
        except ValueError as ex:
            return _quality_error(ex)
        api.runner()._state(team_id)
        return {'ok': True, key: stored}

    @app.get('/teams/{team_id}/quality-policy')
    async def teams_quality_policy_get(team_id: str, brain: str = 'brain'):
        return await _in_team(
            team_id,
            brain,
            lambda team: {'ok': True, 'policy': api.runner().quality.policy(team_id)},
        )

    @app.put('/teams/{team_id}/quality-policy')
    async def teams_quality_policy_put(team_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)
        return await _in_team(
            team_id,
            brain,
            lambda team: _save_quality(team_id, api.runner().quality.set_policy, body, 'policy'),
        )

    @app.get('/teams/{team_id}/acceptance-template')
    async def teams_acceptance_template_get(team_id: str, brain: str = 'brain'):
        return await _in_team(
            team_id,
            brain,
            lambda team: {'ok': True, 'template': api.runner().quality.template(team_id)},
        )

    @app.put('/teams/{team_id}/acceptance-template')
    async def teams_acceptance_template_put(team_id: str, request: Request, brain: str = 'brain'):
        body = await _json_body(request)
        return await _in_team(
            team_id,
            brain,
            lambda team: _save_quality(
                team_id, api.runner().quality.set_template, body, 'template'
            ),
        )

    @app.get('/teams/{team_id}/usage')
    async def teams_usage_get(team_id: str, brain: str = 'brain'):
        # Through the cache, so several readers of one busy team sum it once.
        return await _in_team(
            team_id, brain, lambda team: {'ok': True, 'usage': _team_usage_cached(team_id)}
        )

    @app.get('/teams/{team_id}/tasks/{task_id}/usage')
    async def teams_task_usage_get(team_id: str, task_id: str, brain: str = 'brain'):
        def usage(team, task):
            import team_usage

            return {'ok': True, 'usage': team_usage.task_usage(team_id, task_id)}

        return await _in_job(team_id, task_id, brain, usage)

    # ---- product acceptance ----

    @app.get('/teams/{team_id}/tasks/{task_id}/acceptance')
    async def teams_acceptance_get(team_id: str, task_id: str, brain: str = 'brain'):
        def acceptance(team, task):
            runner = api.runner()
            checks = [] if runner.acceptance is None else runner.acceptance.history(task_id)
            return dict(ok=True, acceptance=runner.acceptance_view(team, task_id), history=checks)

        return await _in_job(team_id, task_id, brain, acceptance)

    @app.put('/teams/{team_id}/tasks/{task_id}/acceptance')
    async def teams_acceptance_put(
        team_id: str, task_id: str, request: Request, brain: str = 'brain'
    ):
        """The owner sets a job's acceptance criteria (owner only: no NAOTA_TEAM directive gets here)."""
        body = await _json_body(request)

        def set_criteria(team, task):
            import team_acceptance

            try:
                stored = api.runner().set_acceptance(
                    team_id, task_id, body.get('criteria'), body.get('fix_rounds')
                )
                if stored.get('recheck'):
                    api._spawn(api.runner().recheck(task_id))
            except team_acceptance.AcceptanceError as ex:
                return _refusal(400, f'Tiêu chí chưa hợp lệ: {ex}', f'Criteria are not valid: {ex}')
            api.runner()._system(
                api.teams().get(team_id),
                'Chủ nhóm đã đặt tiêu chí nghiệm thu cho việc này.',
                'acceptance_set',
            )
            return {'ok': True, 'acceptance': api.runner().acceptance_view(team, task_id)}

        return await _in_job(team_id, task_id, brain, set_criteria)

    @app.post('/teams/{team_id}/tasks/{task_id}/acceptance/decide')
    async def teams_acceptance_decide(
        team_id: str, task_id: str, request: Request, brain: str = 'brain'
    ):
        body = await _json_body(request)

        def decide(team):
            manifest = body.get('output_manifest_hash')
            outcome = api.runner().decide_acceptance(
                team_id,
                task_id,
                str(body.get('decision') or '').lower(),
                note=str(body.get('note') or '')[:2000],
                revision=_int_or_none(body.get('revision')),
                round_=_int_or_none(body.get('round')),
                contract_version=_int_or_none(body.get('contract_version')),
                output_manifest_hash=str(manifest) if manifest is not None else None,
                decision_key=str(body.get('decision_key') or '')[:200],
            )
            if outcome.get('ok'):
                api.kick()
                return outcome
            why = outcome.get('error')
            words = _ACCEPTANCE_ERRORS.get(why or '', _UNDECIDED)
            return _refusal(404 if why == 'not_found' else 409, *words, error=why)

        return await _in_team(team_id, brain, decide)

    # ---- department mandate ----

    def _mandate_view(team_id: str) -> dict:
        mandates_mod = _mandate_module()
        store = api.mandates()
        current_mandate = store.get(team_id)
        spotted = store.opportunities(team_id, limit=30)
        edits = [
            {key: row[key] for key in ('version', 'by', 'at')} for row in store.versions(team_id)
        ]
        return dict(
            ok=True,
            mandate=current_mandate,
            sources=mandates_mod.sources_view(store, current_mandate),
            opportunities=list(map(mandates_mod.view, spotted)),
            versions=edits,
            observing=api.deps.mandate_deps is not None,
        )

    def _mandate_engine_any():
        """The observing engine, or a bare one (no host deps) for decisions and traces."""
        mandates_mod = _mandate_module()
        return api.mandate_engine() or mandates_mod.MandateEngine(
            api.mandates(), api.runner(), None
        )

    @app.get('/teams/{team_id}/mandate')
    async def teams_mandate_get(team_id: str, brain: str = 'brain'):
        return await _in_team(team_id, brain, lambda team: _mandate_view(team_id))

    @app.put('/teams/{team_id}/mandate')
    async def teams_mandate_put(team_id: str, request: Request, brain: str = 'brain'):
        """The owner writes or edits the mandate (a new version). No NAOTA_TEAM directive reaches it."""
        body = await _json_body(request)

        def write(team):
            mandates_mod = _mandate_module()
            try:
                api.mandates().put(team_id, body, by='owner', status=body.get('status') or None)
            except mandates_mod.MandateError as ex:
                return _refusal(
                    400, f'Mục tiêu chưa hợp lệ: {ex}', f'The mandate is not valid: {ex}'
                )
            edition = api.mandates().get(team_id)['version']
            api.runner()._system(
                api.teams().get(team_id),
                f'Chủ nhóm đã cập nhật mục tiêu phòng ban (bản {edition}).',
                'mandate_edited',
            )
            api.runner()._state(team_id)
            return _mandate_view(team_id)

        return await _in_team(team_id, brain, write)

    @app.post('/teams/{team_id}/mandate/status')
    async def teams_mandate_status(team_id: str, request: Request, brain: str = 'brain'):
        """`status` active | paused | off | revoked. Revoking cancels the mandate's jobs not yet started."""
        status = str((await _json_body(request)).get('status') or '').strip().lower()

        def set_status(team):
            mandates_mod = _mandate_module()
            if status not in mandates_mod.STATUSES:
                return _refusal(400, 'Trạng thái không hợp lệ', 'Invalid status')
            result: dict = {}
            try:
                if status != 'revoked':
                    api.mandates().set_status(team_id, status, by='owner')
                else:
                    result = _mandate_engine_any().revoke(team_id, by='owner')
            except mandates_mod.MandateError as ex:
                return _refusal(409, str(ex), str(ex))
            api.runner()._system(
                api.teams().get(team_id),
                f'Chủ nhóm đã {_MANDATE_STATUS_WORDS[status]} mục tiêu phòng ban.',
                'mandate_status',
            )
            api.runner()._state(team_id)
            return {**_mandate_view(team_id), 'cancelled': result.get('cancelled', [])}

        return await _in_team(team_id, brain, set_status)

    @app.post('/teams/{team_id}/mandate/opportunities/{opp_id}/decide')
    async def teams_mandate_decide(
        team_id: str, opp_id: str, request: Request, brain: str = 'brain'
    ):
        decision = str((await _json_body(request)).get('decision') or '').strip().lower()

        def decide(team):
            engine = _mandate_engine_any()
            if decision == 'accept' and engine.deps is None:
                return _refusal(
                    409, 'Máy chủ chưa bật quan sát mục tiêu', 'Mandate observation is not enabled'
                )
            verdict = engine.decide(team_id, opp_id, decision, by='owner')
            if verdict.get('ok'):
                api.kick()
                return verdict
            why = verdict.get('error')
            return _refusal(
                404 if why == 'not_found' else 409,
                'Không quyết được cơ hội này',
                'Could not decide this opportunity',
                error=why,
            )

        return await _in_team(team_id, brain, decide)

    @app.get('/teams/{team_id}/mandate/trace/{opp_id}')
    async def teams_mandate_trace(team_id: str, opp_id: str, brain: str = 'brain'):
        """mandate version -> observation -> opportunity -> decision -> approvals -> job -> steps
        (-> acceptance)."""

        def trace(team):
            steps = _mandate_engine_any().trace(team_id, opp_id)
            if steps is not None:
                return {'ok': True, 'trace': steps}
            return _refusal(404, 'Không có cơ hội này', 'No such opportunity')

        return await _in_team(team_id, brain, trace)

    @app.post('/teams/{team_id}/mute')
    async def teams_mute(team_id: str, request: Request, brain: str = 'brain'):
        """Switch this team's notifications off (`on: true`) or back on. While muted nothing from the
        team reaches the owner's inbox or devices, not even a message calling the owner; the list
        still shows the unread count."""
        on = bool((await _json_body(request)).get('on'))

        def mute(team):
            api.teams().set_muted(team_id, on)
            api.runner()._publish(dict(type='team_state', team_id=team_id))
            return dict(ok=True, muted=on)

        return await _in_team(team_id, brain, mute)

    return api
