"""The parts of a team that do not have a unit of their own yet, on top of the team room.

The room (`team_room.Room`) runs chats, turns and jobs; `team_service` manages teams; `acceptance_service`
checks results. What is left here: the owner's approval cards, the per-assistant judge, a leader's full
authority, reactions and remarks between teammates. `TeamRunner` reaches the room and the stores through the
short adapters at its top, and the room reaches these parts through `team_links`.
"""

from __future__ import annotations

import contextlib, hashlib, json, logging, math, time  # noqa: E401
from typing import Any

import localefmt  # two-language strings (chu)
import reaction_values as RV  # reaction scores and labels
import resonance_store  # Resonance call ceiling
import team_approval  # approval cards
import team_caps  # the limits of a team
import team_gate  # tool gate of gated tool steps
from team_directives import ADMIN_MAX, REPLY_ROLES, find_agent
from team_jobs import job_limits
from team_kit import LEADER_ROW as LEADER_SLOT, Refused
from team_records import TeamRefusal
from team_texts import TeamError

log = logging.getLogger('naota.team_runner')

# Caps the owner may change, in the order the table shows them, and which of them may be unlimited.
OWNER_CAPS = (
    'task_turns', 'task_steps', 'help_depth', 'mentions', 'busy_wait_s', 'judge_daily', 'volunteer_k',
    'judge_off_batch', 'reply_parallel', 'auto_jobs', 'react_k',
)
DEFAULT_CAPS = {name: spec[0] for name, spec in team_caps.CAPS.items()}
UNLIMITED_CAPS = tuple(name for name, spec in team_caps.CAPS.items() if spec[1])
CAP_MAX = {name: spec[2] for name, spec in team_caps.CAPS.items() if spec[2] < team_caps.MAX_SAFE}
ADMIN_OPS_PER_TURN = ADMIN_MAX

PEER_HINT = (
    'Góp ý cho một tin của đồng đội (tuỳ chọn, tối đa 3 mỗi lượt): <!-- NAOTA_TEAM: {"op": '
    '"peer_feedback", "message_id": <mã tin của đồng đội>, "note": "..."} -->. Góp ý chỉ '
    'là tham khảo cho người nhận, không phải yêu cầu của chủ nhóm.'
)

APPROVAL_HINT = (
    'Cần chủ nhóm quyết trước khi làm tiếp (phương án, hành động ra ngoài, chi tiêu) thì '
    'KHÔNG hỏi bằng lời mà xin duyệt bằng một khối: <!-- NAOTA_TEAM: {"op": '
    '"ask_approval", "title": "<xin gì, một dòng>", "action": "<sẽ làm chính xác gì>", '
    '"scope": "<phạm vi>", "impact": "<ảnh hưởng, chi phí>", "evidence": ["<dữ kiện hay '
    'đường dẫn>"]} -->. Bước sẽ dừng chờ chủ bấm Duyệt, Từ chối hay Yêu cầu sửa; chưa được '
    'duyệt thì chưa làm.'
)

GATED_NOTE = (
    '# QUYỀN CỦA NHÓM: CẦN DUYỆT\n'
    "Nhóm này đang ở quyền 'cần duyệt'. Trong phạm vi bước bạn làm tự do: đọc, tìm, ghi "
    'file trong bộ não và thư mục của nhóm, đọc kết nối, chạy lệnh chỉ đọc (ls, cat, grep, '
    'git status...). Hành động ra ngoài (gửi tin, đăng bài, thanh toán, đặt hàng, xoá dữ '
    'liệu, lệnh máy khác) sẽ bị chặn TRƯỚC khi chạy và Naota ghi đúng lời gọi đó thành yêu '
    'cầu duyệt cho chủ nhóm. Gặp chặn thì đừng tìm đường khác để làm cùng việc: làm xong '
    'phần trong phạm vi rồi kết thúc bước. Muốn xin trước thì dùng khối ask_approval.'
)

GATED_APPROVED_NOTE = (
    'Chủ nhóm ĐÃ DUYỆT đúng các lời gọi dưới đây cho bước này. Gọi lại ĐÚNG công cụ và '
    'ĐÚNG tham số (khác một chữ là hành động khác, sẽ bị chặn lại). Mỗi lời gọi chỉ chạy '
    'được một lần:'
)

AUTH_CAPS = ('task_turns', 'task_steps', 'help_depth', 'judge_daily', 'volunteer_k')

MODEL_TURN_CAPS = ('task_turns', 'judge_daily')

CAP_LABEL = dict(
    task_turns='lượt mỗi việc',
    task_steps='bước mỗi việc',
    help_depth='độ sâu nhờ hỗ trợ',
    daily_turns='lượt mỗi ngày của nhóm',
    judge_daily='lượt phán xử mỗi ngày của nhóm',
    volunteer_k='số người tự lên tiếng mỗi tin (K)',
)

FIXED_LIMITS = dict(
    server_call_ceiling='NAOTA_RESONANCE_CALL_CEILING do máy chủ đặt (mục tiêu Auto và lượt nhóm)',
    provider_quota='Hạn mức của gói thuê bao hay của nhà cung cấp model',
    account='Quyền của tài khoản model đang dùng',
    technical=(
        'Giới hạn kỹ thuật: lượt trò chuyện chỉ chữ (lượt Làm, Hỗ trợ của việc có '
        'công cụ), một lượt mỗi agent cùng lúc, hạn khoá bận'
    ),
)

CAP_PLAIN = dict(
    task_turns='số lần trả lời tối đa mỗi việc',
    task_steps='số bước tối đa mỗi việc',
    help_depth='số lần nhờ nhau lồng nhau',
    daily_turns='số lần trả lời tối đa mỗi ngày',
    judge_daily='số lần phán xử tối đa mỗi ngày',
    volunteer_k='số người tự lên tiếng mỗi tin',
)

PROVIDERS_GRANT_V = 2  # bumped when that meaning changes

# Names for the plain dict rows and string ids this module passes around, only as annotations.
TeamRow = JobRow = StepRow = MessageRow = ApprovalRow = TurnOutcome = dict
TeamId = JobId = AgentKey = TurnId = str
# "The caller pinned no authority row": the live grant is read instead.
_UNPINNED = object()


def _sha(text: str) -> str:  # short content fingerprint
    return hashlib.sha256(str(text or '').encode('utf-8')).hexdigest()


@contextlib.contextmanager
def _logged(label: str):
    """Run a best-effort side step: an error is logged as "<label>: <type>: <error>" and swallowed."""
    try:
        yield
    except Exception as exc:  # noqa: BLE001
        log.warning('%s: %s: %s', label, type(exc).__name__, exc)


def _skip_op(notes: list, why: str) -> None:
    """Note why one op of a turn was dropped; returns None so a handler can `return _skip_op(...)`."""
    notes.append(why)


def _refused(code: str, **extra: Any) -> dict:
    """The {"ok": False, "error": code, ...} answer the approval actions give."""
    return {'ok': False, 'error': code, **extra}


def _opt_int(value: Any) -> int | None:
    return None if value is None else int(value)


def _message_ref(op: dict) -> int | None:
    """The `message_id` an op points at, or None when it is missing or not a number."""
    try:
        return int(op.get('message_id'))
    except (TypeError, ValueError):
        return None


class TeamRunner:
    def __init__(
        self,
        *,
        teams,
        tasks,
        sessions,
        room,
        service,
        agent_info,
        acceptance=None,
        clock=time.time,
        admin: Any = None,
        projector: Any = None,
        judge: Any = None,
        learning: Any = None,
        approvals: Any = None,
    ):
        # teams: team_records.TeamRecords; service: team_service.TeamService; admin: what a leader's admin ops do
        # on the host; projector (feedback_projector) mirrors feedback; judge None: nobody speaks up unasked;
        # learning (agent_lessons.TeamLearning): scoped lessons and teammates' remarks.
        self.teams, self.tasks, self.sessions = teams, tasks, sessions
        self.room, self.service, self.acceptance = room, service, acceptance
        self.agent_info, self.admin, self.clock = agent_info, admin, clock
        self.projector, self.judge, self.learning = projector, judge, learning
        self.approvals = approvals or team_approval.ApprovalStore(teams.path, clock=clock)
        # One lock for the whole team side: accepting an output, and every change that makes outputs void.
        self.accept_lock = room.kit.lock
        self._peer_shown: dict = {}
        self._woken_by: dict = {}  # (team, message, member) -> who made the judge wake that member
        register = None if judge is None else getattr(judge, 'register_team_handler', None)
        if register is not None:
            register(self._judge_team_waits)

    # ---- the room and the stores, under short names -----------------------------------------------------

    async def _io(self, fn, *args, **kwargs) -> Any:
        return await self.room.kit.io(fn, *args, **kwargs)

    def _spawn_bg(self, coro) -> None:
        """Start background judge work from any thread."""
        kit = self.room.kit
        if kit.loop is None or kit.loop.is_closed():
            coro.close()
            log.warning('team judge: no event loop for background work')
            return
        kit.spawn(coro, 'team-judge')

    def _publish(self, event: dict[str, Any]) -> None:
        self.room.kit.push(event)

    def _push_message(self, team_id: TeamId, message: Any) -> None:
        self._publish({'type': 'team_message', 'team_id': team_id, 'message': message})

    def _state(self, team_id: TeamId) -> None:
        self.room.kit.push_state(team_id)

    def _notify(self, team_id: TeamId, text: str, ref: str = '') -> None:
        """A letter that waits for the owner, filed under `ref` until it is answered."""
        self.service.notify_owner(team_id, text, True, ref or None)

    def _notice_done(self, ref: str) -> None:
        self.service.settle_notices(ref)

    def _team(self, team_id: TeamId) -> dict:
        found = self.teams.get(team_id)
        if found:
            return found
        raise TeamRefusal('không có nhóm này', 404)

    def _name(self, team: TeamRow, agent_key: AgentKey) -> str:
        return self.room.kit.name_or_gone(agent_key)

    def _resolve(self, team: TeamRow, ref: Any) -> str | None:
        """Key of an active member for whatever the model wrote: key, slug or display name."""
        profiles = self.room.kit.ports.agents

        def told(key, what):
            return (profiles.get(key) or {}).get(what)

        members = [
            {'agent_key': row['agent_key'], 'slug': row['slug_at_join']}
            for row in self.teams.members(team['team_id'])
        ]
        return find_agent(members, told, ref)

    def _post(
        self, team: TeamRow, text: str, *, author_kind: str, author_ref: str = '', reply_to=None, task_id=None,
        step_id=None, meta=None, client_msg_id=None,
    ) -> int:
        return self.room.post(
            team['team_id'], author_kind, str(text or ''), author_ref, reply_to, task_id, step_id, meta,
            client_msg_id,
        )

    def _system(self, team: TeamRow, text: str, kind: str) -> None:
        self._post(team, text, author_kind='system', meta={'kind': kind})

    def _assignees(self, task: JobRow) -> list:
        return self.room.jobs.assignees(task)

    def _source_id(self, task: JobRow) -> tuple:
        source = self.room.jobs.source_message(task)
        return (source['id'],) if source else ()

    def _add_step(self, task: JobRow, step: StepRow, brief: str, inputs: list) -> dict:
        """One more step like `step`, past the step limit: the owner asked for it."""
        spec = dict(
            kind=step['kind'], agent=step['agent_key'], brief=brief, inputs=inputs, parent=step.get('parent_step'),
            part=step.get('part') or '', after=[],
        )
        return self.teams.add_step(task, spec)

    def cancel_job(self, task_id: JobId, reason: str = 'chủ nhóm huỷ') -> str | None:
        """Cancel a job for someone other than the owner; the status it had, or None when it had ended."""
        job = self.tasks.get_task(task_id) or {}
        try:
            answer, _run = self.room.control.cancel_now(job.get('team_id'), task_id, by_owner=False)
        except Refused:
            return None
        return answer['previous']

    def acceptance_view(self, team: TeamRow, task_id: JobId) -> dict | None:
        return self.acceptance.shape(task_id) if self.acceptance else None

    def _resting(self, task_id: JobId) -> None:
        """The card a running job was about to stop for is answered: let the job look again."""
        run = self.room.jobs.runs.get(task_id)
        if run and run.halt and run.halt.kind == 'waiting_user':
            run.halt = None

    async def _run_volunteers(
        self, team_id: TeamId, source_mid: int, decisions: list, *, kind: str, via_key: str = ''
    ) -> None:
        """Let the members the judge picked speak, one after another."""
        picks = []
        for decision in decisions or []:
            if not decision or not (decision.get('volunteer') or decision.get('kind') == 'clarify'):
                continue
            asks = decision.get('kind') == 'clarify'
            self._woken_by[(team_id, int(source_mid), decision['agent_key'])] = via_key
            missing = str(decision.get('ask_clarify') or '') if asks else ''
            picks.append(dict(agent_key=decision['agent_key'], clarify=asks, missing=missing))
        if picks:
            self.room.replies.run_volunteers(team_id, int(source_mid), picks)

    def _provider(self, team: TeamRow, agent_key: AgentKey | None) -> str:
        """The provider a job turn of this member would run on; any failure counts as the background model."""
        if not agent_key:
            return 'aux'
        try:
            profile = self.room.kit.ports.agents.get(agent_key) or {}
            label = self.room.turns.runner.choose(profile, True).provider
        except Exception:  # noqa: BLE001 - no engine resolved: count it as auxiliary
            return 'aux'
        return str(label or 'aux')

    def _server_limits(self) -> list:
        # The same function the turn ledger enforces: unset is None (no shared ceiling), broken is 0.
        shared = resonance_store.call_ceiling()
        real, jobs = self.room.turns.limits(), job_limits()
        return [
            ('running_jobs', jobs['jobs'], 'count'),
            ('max_parallel_teams', jobs['teams'], 'count'),
            ('agent_one_turn', 1, 'count'),
            ('engine_slots_cli', real['slots']['cli'], 'count'),
            ('engine_slots_api', real['slots']['api'], 'count'),
            ('job_parallel', jobs['steps'], 'count'),
            ('tool_slots', real['slots']['tools'], 'count'),
            ('busy_lease', int(real['lease_s']), 'seconds'),
            ('no_progress', team_caps.FIXED['no_progress'], 'count'),
            # time caps: None means none, shown as "Không giới hạn"
            ('turn_timeout', real['turn_timeout_s'], 'seconds'),
            ('step_timeout', real['step_timeout_s'], 'seconds'),
            ('admin_ops_per_turn', real['admin_ops'], 'count'),
            ('history_window', real['history'], 'count'),
            ('text_only', None, 'rule'),
            ('server_call_ceiling', shared, 'rule' if shared is None else 'count'),
            # self-started turns only use 80% of the shared ceiling; the last 20% stays for obligations
            ('autonomous_reserve', 20, 'percent'),
        ]

    # ---- per-assistant judge -----------------------------------------------------------------------

    def _judge_caps(self, team: TeamRow) -> dict:
        """Judge settings of a team: `judge_daily` (None = unlimited), `k`, `off_batch` (batch while Resonance is
        off) and `react_k`. Full authority overrides through the ceilings of the grant."""
        caps = self._caps(team, None)
        raw = team['caps']
        volunteers = caps.get('volunteer_k', DEFAULT_CAPS.get('volunteer_k', 1))
        reactors = raw.get('react_k', DEFAULT_CAPS.get('react_k', 2))
        return dict(
            judge_daily=caps.get('judge_daily', DEFAULT_CAPS.get('judge_daily', 40)),
            k=1 if volunteers is None else int(volunteers),
            off_batch=bool(int(raw.get('judge_off_batch', 1) or 0)),
            react_k=int(reactors or 0),
        )

    def _judge_hint(self, team: TeamRow, text: str, mentions: list) -> dict | None:
        found = None
        if self.judge is not None:
            only = mentions[0] if len(mentions) == 1 else None
            with contextlib.suppress(Exception):  # a hint is optional
                found = self.judge.hint('team:' + team['team_id'], text, only)
        return (
            dict(decision_id=found['decision_id'], agent_key=found['agent_key']) if found else None
        )

    def _judge_direct(self, team: TeamRow, mid: int, text: str, keys: list) -> None:
        """Direct calls (mentions, coordinator slot, handed-over job) are recorded as `address=certain`, no model."""
        judge = self.judge
        if judge is None:
            return
        chat, source = 'team:' + team['team_id'], f'msg:{int(mid)}'
        # a broken judge log must never hold up the owner's message
        with _logged('judge record_direct failed'):
            for member in (key for key in keys if key and key != LEADER_SLOT):
                judge.record_direct(member, chat, source, root_ref=source, excerpt=text)
            judge.set_chain(chat, int(mid), source, 0, '', '')

    def _judge_release(self, team_id: TeamId, event: dict) -> None:
        """Release the waits a team event lifts (owner message, speaker done, job change), then re-judge them in
        the background."""
        lifted = None
        if self.judge is not None:
            with _logged('judge release_waits failed'):
                lifted = self.judge.release_waits('team:' + team_id, event)
        if lifted:
            self._spawn_bg(self._judge_team_waits(lifted))

    def _judge_job_changed(self, task_id: JobId, team_id: TeamId) -> None:
        self._judge_release(team_id, dict(kind='job_change', task_id=str(task_id)))

    def judge_tick(self) -> list:  # waits that expired on this tick
        """Five-second beat (team_api): waits older than 30 minutes expire; private chats and teams are both
        handled in the background."""
        lapsed: list = []
        if self.judge is not None:
            with _logged('judge tick failed'):
                lapsed = self.judge.tick()
        if lapsed:
            self._spawn_bg(self.judge.process_released(lapsed))
        return lapsed

    def _volunteered(self, team_id: TeamId, mid: int, agent_key: AgentKey) -> bool:
        """Whether the judge picked this member to speak up on message `mid` (Retry keeps that role)."""
        found = self._volunteer_decision(team_id, mid, agent_key)
        return found is not None

    def _volunteer_decision(self, team_id: TeamId, mid: int, agent_key: AgentKey) -> dict | None:
        """Latest volunteer (or clarify) decision of the member for message `mid`, even after its turn was demoted
        (`features.volunteer_origin`, review T3 J P2-4), as `public_decision`; None when there is none."""
        store = self.judge.store(False) if self.judge is not None else None
        rows = store.decisions(agent_key, 'team:' + team_id, 100) if store is not None else []
        for row in rows:
            seen = row.get('features') or {}
            spoke_up = (
                row.get('volunteer') or row.get('kind') == 'clarify' or seen.get('volunteer_origin')
            )
            if seen.get('reply_to') == int(mid) and spoke_up:
                import agent_judge

                return agent_judge.public_decision(row)
        return None

    def _judge_history(self, team: TeamRow) -> list:
        """Recent messages of THIS team only, for the judge prompt."""
        history = []
        for row in self.sessions.team_messages_after(team['session_id'], 0, 12):
            author = row['author_kind']
            if author == 'owner':
                who = 'Chủ nhóm'
            elif author == 'agent':
                who = self._name(team, row['author_ref'])
            else:
                who = 'Hệ thống'
            history.append({'who': who, 'text': row['content']})
        return history

    def _judge_members(
        self, team: TeamRow, only: set | None = None, exclude: set | None = None
    ) -> list:
        """Active members with the signals of the code gate: open jobs they receive or coordinate, and what they
        wrote in the last 30 minutes."""
        queue = self.tasks.team_queue(team['team_id'])
        open_jobs = [
            job for lane in ('running', 'waiting', 'blocked') for job in (queue.get(lane) or [])
        ]
        recent = self.sessions.team_messages_after(team['session_id'], 0, 20)
        since = self.clock() - 1800.0
        rows = []
        for order, member in enumerate(self.teams.members(team['team_id'])):
            key = member['agent_key']
            if only is not None and key not in only:
                continue
            if exclude and key in exclude:
                continue
            info = self.agent_info(team['brain_id'], key)
            if not info:
                continue
            role_text = str(info.get('role') or '').strip()
            if not role_text:
                role_text = str(info.get('system') or '').strip().split('\n', 1)[0][:200]
            mine = [
                {'id': job['id'], 'title': job.get('title') or ''}
                for job in open_jobs
                if key in (job.get('assignee_key'), job.get('coordinator_key'))
            ]
            said = [
                msg['content']
                for msg in recent
                if msg.get('author_kind') == 'agent'
                and msg.get('author_ref') == key
                and float(msg.get('created_at') or 0) >= since
            ]
            rows.append(
                dict(
                    agent_key=key,
                    name=info.get('name') or info.get('slug') or key,
                    role_text=role_text,
                    order=order,
                    open_jobs=mine,
                    recent_texts=said[-3:],
                )
            )
        return rows

    def _judge_frame(
        self, team: TeamRow, kind: str, reply_to: int, message: dict, members: list
    ) -> dict:
        """Fields every judge context shares."""
        return {
            'team_id': team['team_id'],
            'team_name': team['name'],
            'context_ref': 'team:' + team['team_id'],
            'kind': kind,
            'reply_to': reply_to,
            'message': message,
            'members': members,
            'caps': self._judge_caps(team),
            'history': self._judge_history(team),
        }

    def _active_team(self, team_id: TeamId) -> dict | None:
        found = self.teams.get(team_id)
        return found if found and found['status'] == 'active' else None

    def _judge_message_ctx(
        self, team_id: TeamId, mid: int, text: str, addressed: list
    ) -> dict | None:
        team = self._active_team(team_id)
        if team is None:
            return None
        self._judge_direct(team, mid, text, addressed)
        mid = int(mid)
        stored = self.sessions.team_message(team['session_id'], mid) or {}
        tagged = list((stored.get('meta') or {}).get('mentions') or [])
        ctx = self._judge_frame(
            team,
            'message',
            mid,
            {'id': mid, 'text': text, 'author_kind': 'owner', 'mentions': tagged},
            self._judge_members(team, exclude=set(addressed)),
        )
        ctx['source_event'] = ctx['root_ref'] = 'msg:%d' % mid
        ctx['addressed_names'] = [self._name(team, k) for k in addressed if k and k != LEADER_SLOT]
        return ctx

    async def run_judge(self, submitted: dict[str, Any]) -> list:
        """One judge batch for an owner message (7.2 steps 2 to 5), then the turns of whoever was picked."""
        team_id = submitted['team_id']
        mid = int(submitted['message_id'])
        addressed = submitted.get('addressed')
        if addressed is None:
            addressed = submitted.get('replies') or []
        text = str(submitted.get('text') or '')
        ctx = await self._io(self._judge_message_ctx, team_id, mid, text, list(addressed))
        if ctx is None:
            return []
        return await self._judge_and_speak(team_id, mid, ctx, kind='message')

    async def _judge_and_speak(
        self, team_id: TeamId, mid: int, ctx: dict, *, kind: str, via_key: str = ''
    ) -> list:
        decisions = await self.judge.judge_team_message(ctx)
        await self._io(self._judge_reactions, team_id, mid, decisions)
        await self._run_volunteers(team_id, mid, decisions, kind=kind, via_key=via_key)
        return decisions

    def _judge_reactions(self, team_id: TeamId, mid: int, decisions: list) -> list:
        """Put the emoji each judged member chose on message `mid`; the judge decides, members react themselves.

        At most `react_k` members' emoji per message, counting those already there; higher judge score first, ties
        in member order. Never on the member's own message, never over a reaction it already left there (emoji or
        teammate review), never on a system line. An assistant's emoji teaches nothing: the projector stores it as
        an agent reaction with no label, no wake reason and no pulse signal. Returns the keys that reacted; a store
        error never touches the batch or the turns after it.
        """
        wanted = [d for d in decisions or [] if d and d.get('react') and not d.get('reacted')]
        if not wanted:
            return []
        try:
            return self._judge_reactions_apply(team_id, int(mid), wanted)
        except Exception as exc:  # noqa: BLE001 - an emoji must never cost the message its answers
            log.warning(
                'judge reactions failed for %s#%s: %s: %s', team_id, mid, type(exc).__name__, exc
            )
            return []

    def _reaction_skip(
        self, msg: MessageRow, key: str, present: set, room: int, team_id: TeamId
    ) -> str:
        """Why a judged member may not react to `msg` ('' when it may)."""
        if msg.get('author_kind') == 'agent' and msg.get('author_ref') == key:
            return 'own_message'
        if 'agent:' + key in present:
            return 'already'
        if room <= 0:
            return 'react_cap'
        if not self.teams.is_active_member(team_id, key):
            return 'not_member'
        return ''

    def _judge_reactions_apply(self, team_id: TeamId, mid: int, picks: list) -> list:
        team = self._active_team(team_id)
        limit = int(self._judge_caps(team).get('react_k') or 0) if team else 0
        target = self.sessions.team_message(team['session_id'], mid) if limit > 0 else None
        kind = (target or {}).get('author_kind')
        if kind not in ('owner', 'agent') or (kind == 'agent' and not target.get('author_ref')):
            return []
        before = self.teams.agent_reactions_for(team['session_id'], [mid]).get(mid) or []
        present = {str(row.get('reactor') or '') for row in before}
        room = limit - sum(1 for row in before if row.get('value'))
        reacted: list = []
        for pick in sorted(picks, key=lambda d: float(d.get('score') or 0.0), reverse=True):
            member, decision = pick['agent_key'], pick['decision_id']
            why = self._reaction_skip(target, member, present, room, team_id)
            if not why:
                try:
                    self._put_agent_reaction(
                        team, member, target, pick['react'], f'judge:{int(decision)}'
                    )
                except TeamError as exc:
                    log.warning('judge reaction %s on %s#%s refused: %s', member, team_id, mid, exc)
                    why = 'refused'
            if why:
                self.judge.note_reaction(decision, skipped=why)
                continue
            room -= 1
            present.add('agent:' + member)
            reacted.append(member)
            self.judge.note_reaction(decision, value=pick['react'])
        if reacted:
            self._push_message(team_id, self.message_view(team, target))
        return reacted

    def _judge_after_accept(
        self,
        team_id: TeamId,
        agent_key: AgentKey,
        role: str,
        task: JobRow | None,
        step: StepRow | None,
        reply_to: Any,
        out: TurnOutcome,
        meta: dict,
    ) -> None:
        """After `_accept` posted member X's message (worker thread): record the message chain (owner's root
        message, depth, who woke X), then open related reviews ONLY for structured relations (7.5). A message
        that no longer counts wakes nobody."""
        chat = 'team:' + team_id
        mid = int(out['message_id'])
        root, depth, via = self._chain_link(chat, mid, role, task, reply_to, meta)
        self.judge.set_chain(chat, mid, root, depth, agent_key, via)
        if out.get('applied'):
            asks = out.get('ask_peer') or []
            targets = self._related_receivers(self._team(team_id), agent_key, task, step, mid, asks)
            woken = []
            if targets:
                woken = self.judge.plan_related(
                    chat, mid, agent_key, targets, root_ref=root, depth=depth, via_key=via
                )[0]
            if woken:
                self._spawn_bg(self._run_related(team_id, mid, agent_key, woken, root))

    def _chain_link(self, chat: str, mid: int, role: str, task, reply_to, meta: dict) -> tuple:
        """(root ref, depth, via) of a posted member message in the judge's message chain."""
        if role not in REPLY_ROLES and role != 'member_volunteer':
            if not task:
                return f'msg:{mid}', 1, ''
            origin = self._source_id(task)
            return (f'msg:{origin[0]}' if origin else f"task:{task['id']}"), 1, ''
        parent = int(reply_to) if str(reply_to or '').isdigit() else None
        above = self.judge.chain(chat, parent) if parent else None
        via = self._woken_by.pop((chat[5:], parent, meta.get('agent_key')), '')
        if not above:
            return f'msg:{parent or mid}', 1, via
        return above['root_ref'], int(above['depth']) + 1, via

    def _related_receivers(
        self,
        team: TeamRow,
        agent_key: AgentKey,
        task: JobRow | None,
        step: StepRow | None,
        mid: int,
        ask_peer: list,
    ) -> dict:
        """Members with a STRUCTURED relation to `agent_key`'s message `mid`: assignee/coordinator of its job,
        steps whose `input_refs` point at it, whoever asked for help (a `help` step), and members asked through
        `ask_peer` (already checked by the host). An `@` in text or a quote never makes a relation."""
        relation: dict = {}
        if task:
            owners = self._assignees(task) + [
                task.get('coordinator_key') or team.get('leader_key') or ''
            ]
            for key in filter(None, owners):
                relation.setdefault(key, 'job')
            wanted = str(mid)
            for row in self.teams.steps(task['id']):
                if wanted in {str(ref) for ref in (row.get('input_refs') or [])}:
                    relation.setdefault(row['agent_key'], 'input_ref')
        if step and step.get('kind') == 'help' and step.get('parent_step'):
            asker = self.teams.step(step['parent_step'])
            if asker:
                relation.setdefault(asker['agent_key'], 'help')
        for key in ask_peer or []:
            relation.setdefault(key, 'ask_peer')
        roster = set(row['agent_key'] for row in self.teams.members(team['team_id']))
        return {key: why for key, why in relation.items() if key in roster}

    def _judge_related_ctx(
        self, team_id: TeamId, mid: int, author_key: str, allowed: list, root: str
    ) -> dict | None:
        team = self._active_team(team_id)
        if team is None:
            return None
        mid = int(mid)
        stored = self.sessions.team_message(team['session_id'], mid) or {}
        by_key = {row['agent_key']: row for row in allowed}
        members = [
            dict(
                member,
                relation=by_key[member['agent_key']].get('relation') or '',
                reason_id=by_key[member['agent_key']].get('reason_id'),
            )
            for member in self._judge_members(team, only=set(by_key))
        ]
        message = {
            'id': mid,
            'text': str(stored.get('content') or ''),
            'author_kind': 'agent',
            'author_key': author_key,
            'author_name': self._name(team, author_key),
        }
        ctx = self._judge_frame(team, 'related', mid, message, members)
        ctx['source_event'] = 'related:%d' % mid
        ctx['root_ref'] = root
        return ctx

    async def _run_related(
        self, team_id: TeamId, mid: int, author_key: str, allowed: list, root: str
    ) -> list:
        ctx = await self._io(self._judge_related_ctx, team_id, mid, author_key, allowed, root)
        if ctx is not None:
            return await self._judge_and_speak(
                team_id, mid, ctx, kind='related', via_key=author_key
            )
        # the team stopped: close the related_review reasons instead of leaving them pending (review T3 J P3)
        reason_ids = [row.get('reason_id') for row in allowed]
        await self._io(self.judge._close_reasons, reason_ids, self.clock())
        return []

    def _cancel_waits(self, store: Any, waits: list, reason_of: dict) -> None:
        """Cancel released waits that cannot be re-judged. Each closes its wait_unblocked reason (review T3 J P3)
        and leaves a visible `silent/wait_cancelled` decision (round 2 P2-1): a wait never vanishes quietly."""
        for wait in waits:
            if not store.move_wait(wait['id'], 'cancelled', frm='released'):
                continue
            first = store.get_decision(int(wait['decision_id'])) or {}
            replied = int((wait.get('payload') or {}).get('message_id') or 0)
            store.add_decision(
                {
                    'agent_key': wait['agent_key'],
                    'context_ref': wait['context_ref'],
                    'source_event': wait.get('source_event') or '',
                    'root_ref': wait.get('root_ref') or '',
                    'kind': 'wait',
                    'verdict': 'silent',
                    'address': 'none',
                    'silence_code': 'wait_cancelled',
                    'excerpt': first.get('excerpt') or '',
                    'features': {'cancelled_wait': wait['id'], 'reply_to': replied},
                }
            )
        self.judge._close_reasons([reason_of.get(wait['id']) for wait in waits], self.clock())

    def _judge_wait_ctx(self, team_id: TeamId, items: list) -> dict | None:
        team = self.teams.get(team_id)
        store = self.judge.store(True)
        waits = [item['wait'] for item in items]
        reason_of = {wait['id']: item.get('reason_id') for wait, item in zip(waits, items)}
        if not team or team['status'] != 'active':
            self._cancel_waits(store, waits, reason_of)
            return None
        head = waits[0]
        mid = int((head.get('payload') or {}).get('message_id') or 0)
        msg = self.sessions.team_message(team['session_id'], mid) if mid else None
        if not msg:
            self._cancel_waits(store, waits, reason_of)
            return None
        by_key = {
            wait['agent_key']: (wait, item.get('reason_id')) for wait, item in zip(waits, items)
        }
        members = []
        for member in self._judge_members(team, only=set(by_key)):
            wait, reason_id = by_key[member['agent_key']]
            members.append(dict(member, relation='wait', reason_id=reason_id, wait_id=wait['id']))
        kept = {member['agent_key'] for member in members}
        dropped = [wait for key, (wait, _rid) in by_key.items() if key not in kept]
        if dropped:
            self._cancel_waits(store, dropped, reason_of)
        author = msg.get('author_ref') if msg.get('author_kind') == 'agent' else ''
        message = {
            'id': mid,
            'text': str(msg.get('content') or ''),
            'author_kind': msg.get('author_kind'),
            'author_key': author or '',
            'author_name': self._name(team, author) if author else '',
        }
        ctx = self._judge_frame(team, 'wait', mid, message, members)
        ctx['source_event'] = 'rejudge:' + '-'.join(str(wait['id']) for wait in waits)
        ctx['root_ref'] = head['root_ref']
        ctx['via'] = author or ''
        return ctx

    async def _judge_team_waits(self, items: list[dict]) -> list:
        """Re-judge (exactly once) the team waits just released; an expired wait ends silent with a reason or as
        one clarifying question."""
        results: list = []
        batches: dict = {}
        for item in items or []:
            wait = item.get('wait') or {}
            if not str(wait.get('context_ref') or '').startswith('team:'):
                continue
            action = item.get('action')
            if action == 'released':
                batch_key = (wait['context_ref'], wait.get('source_event') or '')
                batches.setdefault(batch_key, []).append(item)
            elif action == 'expired':
                results += await self._judge_wait_expired(wait)
        for (context, _source), batch in batches.items():
            team_id = context.split(':', 1)[1]
            ctx = await self._io(self._judge_wait_ctx, team_id, batch)
            if ctx is None:
                continue
            results += await self._judge_and_speak(
                team_id, ctx['reply_to'], ctx, kind='wait', via_key=ctx.get('via') or ''
            )
        return results

    async def _judge_wait_expired(self, w: dict[str, Any]) -> list[dict]:
        from agent_judge import public_decision as as_public

        context = w['context_ref']
        team_id = context.split(':', 1)[1]
        store = await self._io(self.judge.store, True)
        first = await self._io(store.get_decision, int(w['decision_id'])) or {}
        mid = int((w.get('payload') or {}).get('message_id') or 0)
        team = await self._io(self.teams.get, team_id)
        question = str(first.get('ask_clarify') or '')
        earlier = await self._io(
            store.root_decisions, context, w.get('root_ref') or '', ['clarify']
        )
        already_asked = any(row['agent_key'] == w['agent_key'] for row in earlier)
        alive = bool(
            team
            and team.get('status') == 'active'
            and mid
            and await self._io(self.teams.is_active_member, team_id, w['agent_key'])
        )
        common = {
            'agent_key': w['agent_key'],
            'context_ref': context,
            'source_event': w.get('source_event') or '',
            'root_ref': w.get('root_ref') or '',
            'address': 'none',
            'features': {'reply_to': mid, 'expired_wait': w['id']},
            'excerpt': first.get('excerpt') or '',
        }
        if question and alive and not already_asked:
            new_id = await self._io(
                store.add_decision,
                dict(common, kind='clarify', verdict='speak', ask_clarify=question, volunteer=True),
            )
            asked = as_public(dict(await self._io(store.get_decision, new_id)))
            await self._run_volunteers(team_id, mid, [asked], kind='clarify')
            return [asked]
        new_id = await self._io(
            store.add_decision,
            dict(common, kind='wait', verdict='silent', silence_code='wait_expired'),
        )
        return [as_public(await self._io(store.get_decision, new_id))]

    # ---- full authority ----------------------------------------------------------------------------

    def effective_caps(
        self, team_id: TeamId, provider: str = 'aux', team: TeamRow | None = None
    ) -> dict:
        """Caps in force for the team (spec 13.2).

        Limited authority: the team caps the owner set, each a number or None for "Không giới hạn" (GOAL T1 item 9,
        for EVERY provider). Under a live full-authority grant its caps override; an "unlimited" there becomes None
        (never a big number), but for model-turn caps only on providers the owner ticked (D6); other providers keep
        the team cap, which may itself be the owner's None.
        """
        in_force = dict((team or self._team(team_id))['caps'])
        live = self.teams.active_authority(team_id)
        grant = (live['grant'] or {}) if live else {}
        # A grant without the current `providers_v` was written when "anthropic-cli" meant only an assistant with
        # its own Claude model. Team turns now run the main model when an assistant sets none, so reading an old
        # grant with today's rule would stretch "unlimited" to turns the owner never agreed to: old grants make no
        # provider unlimited until the owner grants again.
        current = grant.get('providers_v') == PROVIDERS_GRANT_V
        ticked = set(grant.get('providers_unlimited') or []) if current else set()
        for name, setting in (grant.get('caps') or {}).items():
            if name not in AUTH_CAPS or isinstance(setting, bool):
                continue
            if isinstance(setting, dict) and setting.get('unlimited'):
                if provider in ticked or name not in MODEL_TURN_CAPS:
                    in_force[name] = None
            elif isinstance(setting, (int, float)):
                in_force[name] = int(setting)
        return in_force

    def _caps(self, team: TeamRow, agent_key: AgentKey | None = None) -> dict:
        # Limited authority (most teams) does not depend on the provider, so engine_for is not even built.
        if self.teams.active_authority(team['team_id']) is None:
            return dict(team['caps'])
        return self.effective_caps(team['team_id'], self._provider(team, agent_key), team)

    @staticmethod
    def _cap_value(v: object) -> Any:
        """Normalise one cap of a grant: a number >= 0, or {"unlimited": True}; anything else is an error."""
        if isinstance(v, dict) and v.get('unlimited') is True:
            return {'unlimited': True}
        numeric = isinstance(v, (int, float)) and not isinstance(v, bool)
        # NaN and infinity would make int() fail with a 500 (review T1 #7), so they are refused first
        if not numeric or not math.isfinite(v) or int(v) < 0:
            raise TeamRefusal('trần phải là số không âm hay Không giới hạn')
        return int(v)

    @staticmethod
    def _within(value: object, ceiling: object) -> bool:
        if ceiling is None:
            return False
        if isinstance(ceiling, dict) and ceiling.get('unlimited'):
            return True
        return not isinstance(value, dict) and int(value) <= int(ceiling)

    def _clean_grant(self, grant: dict[str, Any]) -> dict[str, Any]:
        source = dict(grant or {})

        def normalised(field: str) -> dict:
            raw = source.get(field) or {}
            return {name: self._cap_value(val) for name, val in raw.items() if name in AUTH_CAPS}

        ceilings, caps = normalised('ceilings'), normalised('caps')
        top = CAP_MAX['volunteer_k']
        for box in (ceilings, caps):
            # K has no "unlimited" and stops at 5 people, like the owner's own cap (team_caps.CAPS)
            k = box.get('volunteer_k')
            if 'volunteer_k' in box and (isinstance(k, dict) or int(k) > top):
                raise TeamRefusal(f'trần volunteer_k phải là số từ 0 tới {top}')
        for name, val in caps.items():
            # a cap without a ceiling is fixed by the owner; the leader cannot move it (checked in `set_cap`)
            if name in ceilings and not self._within(val, ceilings[name]):
                raise TeamRefusal(f'trần {name} vượt trần trần')
        ticked = [str(p) for p in (source.get('providers_unlimited') or []) if str(p).strip()]
        return dict(
            caps=caps,
            ceilings=ceilings,
            can_interrupt=bool(source.get('can_interrupt')),
            providers_unlimited=ticked,
            providers_v=PROVIDERS_GRANT_V,
            billing=str(source.get('billing') or '')[:40],
        )

    def grant_authority(self, team_id: TeamId, grant: dict, by: str = 'owner') -> dict:
        """The owner turns full authority on or edits it (no path from the leader reaches here)."""
        cleaned = self._clean_grant(grant)
        with self.accept_lock:
            granted = self.teams.grant_authority(team_id, cleaned, by=by)
        team = self._team(team_id=team_id)
        leader_name = self._name(team, granted['leader_key'])
        self._system(
            team,
            f'Chủ nhóm đã cho phó nhóm {leader_name} tự quyết trong nhóm.',
            'authority_granted',
        )
        self._state(team_id=team_id)
        return granted

    def revoke_authority(self, team_id: TeamId, by: str = 'owner', reason: str = '') -> bool:
        """Take full authority back (spec 13.5): stamps `revoked_at`, and admin ops after it are refused (checked
        under `accept_lock`)."""
        with self.accept_lock:
            revoked = self.teams.revoke_authority(team_id, by=by, reason=reason or 'chủ thu hồi')
        if not revoked:
            return revoked
        self._system(
            self._team(team_id),
            'Chủ nhóm đã thu lại quyền tự quyết. Trưởng nhóm chỉ đề xuất, chủ nhóm quyết.',
            'authority_revoked',
        )
        self._state(team_id=team_id)
        return revoked

    def set_managed(
        self, team_id: TeamId, agent_key: AgentKey, on: bool, by: str = 'owner'
    ) -> None:
        with self.accept_lock:
            self.teams.set_managed(team_id, agent_key, on, by=by)
        self._state(team_id=team_id)

    def authority_view(self, team_id: TeamId) -> dict:
        team = self._team(team_id=team_id)
        live = self.teams.active_authority(team_id)
        return dict(
            authority=live,
            effective_caps=self.effective_caps(team_id, 'aux', team),
            fixed_limits=dict(FIXED_LIMITS),
            limits=self.limits_table(team_id, team, live),
        )

    def limits_table(
        self, team_id: TeamId, team: TeamRow | None = None, auth: Any = _UNPINNED
    ) -> list:
        """Every limit of the team (GOAL T1 item 9), read from the very constants and caps the code enforces.

        Each row: `key`; `category` ("owner": the owner can change it, "leader": the leader can change it under full
        authority inside the owner's ceiling, "server": fixed by the server, "provider": decided by the model
        provider); `value` (a number, None for unlimited, or None with unit "rule" for a rule without a number);
        `unit` ("count", "seconds", "rule", ...); `unlimited_ok`. Leader rows also carry `granted` (full authority
        on) and `editable` (a ceiling exists for that cap). No row ever says "every limit lifted": server and
        provider rows always apply.
        """
        import agent_pulse, auto_budget  # noqa: E401

        caps = (team or self._team(team_id))['caps']
        grant = self.teams.active_authority(team_id) if auth is _UNPINNED else auth
        table = [self._owner_limit_row(caps, key) for key in OWNER_CAPS]
        # Fastest proactive beat of an assistant (T3 design 9): the owner tunes it per assistant on the Pulse
        # table (down to B0, 15 minutes); no leader can raise it. The value here is the default (B1, one hour).
        beat = agent_pulse.DEFAULT_MAX_TIER
        table.append(
            dict(
                key='max_tier',
                category='owner',
                value=beat,
                unit='tier',
                unlimited_ok=False,
                seconds=agent_pulse.TIERS[beat],
            )
        )
        # Self-started turns per assistant per day (T3 part L design 9), tuned per assistant by the owner.
        table.append(auto_budget.team_limit_row())
        table.extend(self._leader_limit_rows(grant))
        table.extend(
            dict(key=key, category='server', value=value, unit=unit, unlimited_ok=False)
            for key, value, unit in self._server_limits()
        )
        table.extend(
            dict(key=key, category='provider', value=None, unit='rule', unlimited_ok=False)
            for key in ('provider_quota', 'account')
        )
        return table

    @staticmethod
    def _leader_limit_rows(grant: dict | None) -> list:
        """Rows of the caps a leader may set under full authority, each bounded by the owner's ceiling."""
        tops = ((grant or {}).get('grant') or {}).get('ceilings') or {}
        out = []
        for key in AUTH_CAPS:
            top = tops.get(key)
            open_ended = top is None or (isinstance(top, dict) and top.get('unlimited'))
            out.append(
                dict(
                    key=key,
                    category='leader',
                    value=None if open_ended else int(top),
                    unit='count',
                    unlimited_ok=True,
                    granted=bool(grant),
                    editable=bool(grant) and top is not None,
                    model_turns=key in MODEL_TURN_CAPS,
                )
            )
        return out

    @staticmethod
    def _owner_limit_row(caps: dict, key: str) -> dict:
        if key == 'busy_wait_s':
            unit = 'seconds'
        elif key in ('judge_off_batch', 'reply_parallel'):
            unit = 'mode'
        else:
            unit = 'count'
        return dict(
            key=key,
            category='owner',
            value=caps.get(key, DEFAULT_CAPS.get(key)),
            unit=unit,
            unlimited_ok=key in UNLIMITED_CAPS,
        )

    _ADMIN_SYNTAX = tuple(json.dumps(spec, ensure_ascii=False) for spec in (
        {'op': 'open_job', 'title': '...', 'brief': '...', 'agent': '<thành viên, tuỳ chọn>'},
        {'op': 'reprioritize', 'task_id': '...', 'on': True},
        {'op': 'add_member', 'slug': '<slug trợ lý có sẵn>'},
        {'op': 'remove_member', 'agent': '<thành viên>'},
        {'op': 'create_agent', 'name': '...', 'role': '...', 'prompt': '...'},
        {'op': 'set_cap', 'cap': '<task_turns|task_steps|help_depth>', 'value': 10},
        {'op': 'edit_agent', 'agent': '<trợ lý do nhóm quản lý>', 'prompt': '...'},
        {'op': 'set_resonance', 'agent': '<trợ lý do nhóm quản lý>', 'on': True},
    ))

    def _authority_lines(self, team: TeamRow, auth: dict, agent_key: AgentKey) -> list:
        """The "Toàn quyền" block of the leader's prompt: caps in force, usable admin ops (exact NAOTA_TEAM
        syntax), limits that cannot be lifted. Interrupting a job only shows when the owner allowed it."""
        caps = self.effective_caps(team['team_id'], self._provider(team, agent_key), team)

        def shown(name):
            value = caps.get(name)
            return 'Không giới hạn' if value is None else value

        syntax = list(self._ADMIN_SYNTAX)
        if (auth.get('grant') or {}).get('can_interrupt'):
            syntax.append('{"op": "interrupt", "task_id": "...", "reason": "..."}')
        block = [
            '\n## Toàn quyền (chủ nhóm cấp cho bạn, thu hồi được bất cứ lúc nào)',
            'Trần đang áp: '
            + '; '.join('%s: %s' % (CAP_LABEL[n], shown(n)) for n in AUTH_CAPS)
            + '.',
            'Lệnh quản trị, mỗi lệnh một khối ở cuối câu trả lời: <!-- NAOTA_TEAM: {...} -->',
        ]
        block.extend('- ' + line for line in syntax)
        block.append(
            'Chỉ sửa được trợ lý do nhóm này quản lý. Không vượt được: hạn mức gói thuê bao hay '
            'nhà cung cấp, lượt trò chuyện chỉ chữ, một lượt mỗi trợ lý cùng lúc. Lệnh của chủ '
            'nhóm luôn thắng.'
        )
        return block

    def _apply_admin(
        self,
        team_id: TeamId,
        leader_key: str,
        op: dict,
        notes: list,
        source: str,
        authority_pin: Any = _UNPINNED,
    ) -> None:
        """Apply one admin op of a leader under full authority (spec 13, 15.2). The caller holds `accept_lock`;
        failures become notes on the message, never exceptions.

        An old turn never benefits from a newer grant (GOAL T1 item 9): the op only applies under EXACTLY the grant
        row live when the turn reserved its place (`authority_pin`, stored as `team_turns.authority_id` in the same
        transaction). Revoke and re-grant, a new or edited grant (each is a new row), or a grant made while the turn
        started under limited authority (pin None) all refuse the running turn's ops with a note. A leader moving a
        cap inside the row (`set_cap`) keeps the id. Without a pin (`_UNPINNED`) only the live row is checked.
        """
        team = self._team(team_id=team_id)
        live = self.teams.active_authority(team_id)
        name = op.get('op')
        if not live or live['leader_key'] != leader_key:
            return _skip_op(notes, f"Lệnh '{name}' cần quyền tự quyết, đã bỏ")
        if authority_pin is not _UNPINNED and live['id'] != authority_pin:
            return _skip_op(
                notes,
                f"Lệnh '{name}' bị bỏ: quyền tự quyết của nhóm đã đổi sau khi lượt này bắt đầu; "
                'lượt cũ không dùng quyền mới được cấp',
            )
        handler = {
            'open_job': self._admin_open_job,
            'reprioritize': self._admin_reprioritize,
            'add_member': self._admin_add_member,
            'remove_member': self._admin_remove_member,
            'create_agent': self._admin_create_agent,
            'set_resonance': self._admin_agent_setting,
            'edit_agent': self._admin_agent_setting,
            'set_cap': self._admin_set_cap,
            'interrupt': self._admin_interrupt,
        }.get(name)
        ctx = dict(
            team=team,
            team_id=team_id,
            auth=live,
            grant=live['grant'] or {},
            by='leader:' + leader_key,
            root=team['brain_id'],
            lead=self._name(team, leader_key),
            leader_key=leader_key,
            source=source,
            notes=notes,
            kind=name,
        )
        try:
            if handler is None:
                raise TeamRefusal(f"không có lệnh '{name}'")
            handler(op, ctx)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"Lệnh '{name}' không áp dụng được: {exc}")

    def _admin_open_job(self, op: dict, ctx: dict) -> None:
        title = ' '.join(str(op.get('title') or '').split())[:120]
        if not title:
            raise TeamRefusal('mở việc cần tiêu đề')
        team, team_id = ctx['team'], ctx['team_id']
        assignee = self._resolve(team, op.get('agent')) if op.get('agent') else None
        tid, created = self.tasks.enqueue_team(
            ctx['root'],
            team_id,
            title,
            str(op.get('brief') or title)[:4000],
            source_ref='leader:' + ctx['source'],
            assignee_key=assignee or '',
            coordinator_key=team['leader_key'] or '',
            chat_id='team:' + team_id,
            created_by='agent:' + ctx['by'],
        )
        if created:
            self.teams.log_event(
                team_id, 'job_opened', ctx['by'], None, {'task_id': tid, 'title': title}
            )
            self._system(team, f'Trưởng nhóm {ctx["lead"]} đã mở việc "{title}".', 'job_opened')

    def _admin_reprioritize(self, op: dict, ctx: dict) -> None:
        team_id = ctx['team_id']
        job = self.tasks.get_task(str(op.get('task_id') or ''))
        if not job or job.get('team_id') != team_id or job.get('lane') != 'team':
            raise TeamRefusal('không có việc này trong nhóm')
        raise_it = bool(op.get('on', True))
        self.tasks.team_priority(job['id'], raise_it, self.tasks.team_queue(team_id)['version'])
        self.teams.log_event(
            team_id, 'job_reprioritized', ctx['by'], None, {'task_id': job['id'], 'on': raise_it}
        )
        verb = 'ưu tiên' if op.get('on', True) else 'bỏ ưu tiên'
        self._system(
            ctx['team'],
            f'Trưởng nhóm {ctx["lead"]} đã {verb} việc "{job["title"]}".',
            'job_reprioritized',
        )

    def _admin_add_member(self, op: dict, ctx: dict) -> None:
        host = self.admin
        slug = str(op.get('slug') or '').strip()
        if not (host and slug and host.exists(ctx['root'], slug)):
            raise TeamRefusal(f"không có trợ lý '{slug}'")
        joined = host.register(ctx['root'], slug)
        self.service.add_member(ctx['team_id'], slug, by=ctx['by'])
        who = self._name(ctx['team'], joined['agent_key'])
        self._system(
            ctx['team'], f'Trưởng nhóm {ctx["lead"]} đã thêm {who} vào nhóm.', 'member_added'
        )

    def _admin_remove_member(self, op: dict, ctx: dict) -> None:
        key = self._resolve(ctx['team'], op.get('agent'))
        if not key or key == ctx['leader_key']:
            raise TeamRefusal('không bỏ được thành viên này')
        who = self._name(ctx['team'], key)
        self.service.remove_member(ctx['team_id'], key, by=ctx['by'])
        self.room.control.member_left(ctx['team_id'], key)
        self._system(
            ctx['team'], f'Trưởng nhóm {ctx["lead"]} đã bỏ {who} khỏi nhóm.', 'member_removed'
        )

    def _admin_create_agent(self, op: dict, ctx: dict) -> None:
        host = self.admin
        label = str(op.get('name') or '').strip()[:80]
        if not host or not label:
            raise TeamRefusal('tạo trợ lý cần tên')
        root, team_id, by = ctx['root'], ctx['team_id'], ctx['by']
        slug = host.create_agent(
            root, label, str(op.get('role') or '')[:200], str(op.get('prompt') or '')[:8000]
        )
        key = host.register(root, slug)['agent_key']
        self.service.add_member(team_id, slug, by=by)
        self.teams.set_managed(team_id, key, True, by=by)
        self.teams.log_event(team_id, 'agent_created', by, None, {'agent_key': key, 'slug': slug})
        self._system(
            ctx['team'],
            f'Trưởng nhóm {ctx["lead"]} đã tạo trợ lý {label} (do nhóm quản lý) và thêm vào nhóm.',
            'agent_created',
        )

    def _admin_agent_setting(self, op: dict, ctx: dict) -> None:
        """`set_resonance` / `edit_agent` (GOAL T1 items 4.3 and 9). Only on an assistant THIS team manages
        (`managed_by_team`, at most one team per assistant) and only under the turn's pinned grant (full authority
        covers managing the team's own assistants, spec 13.3). An assistant the owner switched off and the team
        does not manage cannot be switched back on by the leader; no reaction, @ or wake schedule can do it either.
        This is an explicit admin op, logged in team_events (`agent_set_resonance`) and resonance_agent_events
        (by=leader:<key>); switching Auto on wakes the assistant's goals like the owner's own route."""
        kind, team_id, root = ctx['kind'], ctx['team_id'], ctx['root']
        key = self._resolve(ctx['team'], op.get('agent'))
        member = self.teams.member(team_id, key) if key else None
        if not member or not member.get('managed_by_team'):
            raise TeamRefusal('chỉ sửa được trợ lý do nhóm này quản lý')
        info = self.agent_info(root, key) or {}
        slug = info.get('slug') or member['slug_at_join']
        label = info.get('name') or slug
        elsewhere = [
            row['name'] for row in self.teams.teams_with_member(key) if row['team_id'] != team_id
        ]
        wake_error = ''
        if kind == 'set_resonance':
            switched_on = bool(op.get('on'))
            reply = self.admin.set_resonance(root, slug, switched_on, ctx['by'])
            if isinstance(reply, dict):
                wake_error = str((reply or {}).get('wake_error') or '')
            what = '%s Auto cho %s' % ('bật' if op.get('on') else 'tắt', label)
        else:
            new_prompt = str(op.get('prompt') or '').strip()
            if not new_prompt:
                raise TeamRefusal('sửa trợ lý cần lời nhắc mới')
            self.admin.edit_prompt(root, slug, new_prompt[:8000])
            what = 'sửa lời nhắc của ' + label
        event = 'agent_' + kind
        self.teams.log_event(
            team_id, event, ctx['by'], None, {'agent_key': key, 'other_teams': elsewhere}
        )
        tail = ' Thay đổi này cũng áp cho nhóm: %s.' % ', '.join(elsewhere) if elsewhere else ''
        self._system(ctx['team'], f'Trưởng nhóm {ctx["lead"]} đã {what}.{tail}', event)
        if not wake_error:
            return
        # Auto is really on; only waking its goals right now failed. Say exactly that.
        self.teams.log_event(
            team_id, 'agent_wake_failed', ctx['by'], None, {'agent_key': key, 'error': wake_error}
        )
        ctx['notes'].append(
            f'Auto đã bật nhưng chưa đánh thức được mục tiêu ngay ({wake_error[:120]}); '
            'lần kiểm lại định kỳ sẽ đánh thức'
        )

    def _admin_set_cap(self, op: dict, ctx: dict) -> None:
        cap = str(op.get('cap') or '')
        if cap not in AUTH_CAPS:
            raise TeamRefusal(f"không có trần '{cap}'")
        value = {'unlimited': True} if op.get('unlimited') else self._cap_value(op.get('value'))
        if cap in CAP_MAX and (isinstance(value, dict) or int(value) > CAP_MAX[cap]):
            raise TeamRefusal(f'trần {cap} phải là số từ 0 tới {CAP_MAX[cap]}')
        if not self._within(value, (ctx['grant'].get('ceilings') or {}).get(cap)):
            raise TeamRefusal(f'trần {cap} vượt trần trần chủ đặt')
        if not self.teams.update_authority_caps(ctx['auth']['id'], {cap: value}, ctx['by']):
            raise TeamRefusal('Quyền tự quyết vừa bị thu hồi')
        label = 'Không giới hạn' if isinstance(value, dict) else str(value)
        self._system(
            ctx['team'],
            f'Trưởng nhóm {ctx["lead"]} đã đặt {CAP_PLAIN.get(cap, cap)}: {label}.',
            'caps_changed',
        )

    def _admin_interrupt(self, op: dict, ctx: dict) -> None:
        if not ctx['grant'].get('can_interrupt'):
            raise TeamRefusal('chưa được chủ cho quyền ngắt việc đang chạy')
        team_id = ctx['team_id']
        job = self.tasks.get_task(str(op.get('task_id') or ''))
        if not job or job.get('team_id') != team_id or job['status'] != 'team_running':
            raise TeamRefusal('không có việc đang chạy này trong nhóm')
        why = str(op.get('reason') or '').strip()[:300] or 'không nêu lý do'
        self.cancel_job(job['id'], 'phó nhóm ngắt: ' + why)
        self.teams.log_event(
            team_id, 'job_interrupted', ctx['by'], None, {'task_id': job['id'], 'reason': why}
        )
        self._system(
            ctx['team'],
            f'Trưởng nhóm {ctx["lead"]} đã ngắt việc "{job["title"]}": {why}.',
            'job_interrupted',
        )

    # ---- reactions and signals ---------------------------------------------------------------------

    def react(
        self,
        team_id: TeamId,
        message_id: int,
        value: str | None,
        *,
        reasons: list | None = None,
        comment: str = '',
        nonce: str,
        axis: str = '',
        seen_sha: str | None = None,
    ) -> dict | None:
        """The owner reacts on an assistant's message: emoji, reasons, speak/silent axis, a written remark.

        Stores it (outbox), projects its effect (the feedback projector opens or merges a review reason when the
        assistant has Resonance on) and pushes the WS packet. Changes no job, goal or queue, opens no turn, calls
        no model (spec 14.4 item 2; design 4.3).
        """
        team = self._team(team_id=team_id)
        sid = team['session_id']
        mid = int(message_id)
        msg = self.sessions.team_message(sid, mid)
        if not msg or msg.get('author_kind') != 'agent' or not msg.get('author_ref'):
            raise TeamRefusal('chỉ thả cảm xúc được trên tin của trợ lý trong nhóm này')
        stored = self.teams.set_reaction_ex(
            team_id=team_id,
            session_id=sid,
            message_id=mid,
            agent_key=msg['author_ref'],
            task_id=msg.get('task_id'),
            content_sha=_sha(msg.get('content') or ''),
            value=value,
            reasons=reasons,
            comment=comment,
            nonce=nonce,
            axis=axis,
            seen_sha=seen_sha,
        )
        if not stored['replayed']:
            self._project('team', stored['log_id'])
        current = self.teams.reaction_of(sid, mid)
        view = self.message_view(team, msg, reaction=current)
        self._push_message(team_id, view)
        return current

    def _project(self, kind: str, log_id: int | None) -> None:
        """Project one reaction log row right after it is written. A failure is swallowed (the projector logs it)
        and the row stays `pending` for the next beat; an effect error never spoils a stored reaction."""
        if log_id is None or self.projector is None:
            return
        try:
            self.projector.project(kind, int(log_id))
        except Exception as exc:  # noqa: BLE001
            log.warning('team reaction projector failed for log %s: %s', log_id, exc)

    def _pulse(self, method: str, *args: Any, **kwargs: Any) -> Any:
        """Call the projector without ever failing the owner's action: no projector, no method or an error all
        end as None."""
        target = None if self.projector is None else getattr(self.projector, method, None)
        if target is None:
            return None
        try:
            return target(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            log.warning('pulse %s failed: %s', method, exc)
            return None

    def pulse_task_event(
        self,
        event: str,
        team_id: TeamId,
        authors: list,
        source: str,
        subject: str = '',
        wake_why: str = '',
        shares: dict | None = None,
    ) -> None:
        weights = {
            key: float(part) for key, part in (shares or {}).items() if key and float(part) > 0
        }
        if not weights:
            people = list(filter(None, dict.fromkeys(authors or [])))
            weights = dict.fromkeys(people, 1.0 / len(people)) if people else {}
        if not weights:
            return
        self._pulse(
            'record_task_event',
            event,
            context_ref='team:' + team_id,
            agents=weights,
            source_ref_=source,
            subject_ref=subject,
            wake_why=wake_why,
        )

    def message_view(self, team: TeamRow, msg: MessageRow, reaction: Any = _UNPINNED) -> dict:
        """A team message for WS packets and the message page: the owner's reaction, the assistants' reactions
        (own read-only chips) and `content_sha`."""
        sid = team['session_id']
        mid = int(msg['id'])
        view = dict(msg)
        view['reaction'] = (
            reaction if reaction is not _UNPINNED else self.teams.reaction_of(sid, mid)
        )
        agent_rows = self.teams.agent_reactions_for(sid, [mid]).get(mid)
        view['agent_reactions'] = self.agent_reactions_view(team, agent_rows)
        if 'content_sha' not in view:
            view['content_sha'] = _sha(msg.get('content') or '')
        return view

    def agent_reactions_view(self, team: TeamRow, rows: list | None) -> list:
        chips = []
        for row in rows or []:
            key = str(row.get('reactor') or '')[6:]  # drop the "agent:" prefix
            chips.append(
                dict(
                    agent_key=key,
                    name=self._name(team, key),
                    source_kind=row.get('source_kind') or 'member',
                    value=row.get('value'),
                    reasons=list(row.get('reasons') or []),
                    comment=row.get('comment') or '',
                )
            )
        return chips

    def team_message_view(self, team_id: TeamId, session_id: str, message_id: int) -> dict | None:
        """A team message with its reactions (the feedback projector pushes it again after the host changes it)."""
        team = self.teams.get(team_id)
        if not team or team['session_id'] != session_id:
            return None
        msg = self.sessions.team_message(session_id, int(message_id))
        if not msg:
            return None
        return self.message_view(team, msg)

    @staticmethod
    def _not_reactable(msg: MessageRow | None) -> bool:
        """A message no assistant may react to: missing, a system line, or an agent line without an author."""
        if not msg:
            return True
        author = msg.get('author_kind')
        return author not in ('owner', 'agent') or (author == 'agent' and not msg.get('author_ref'))

    def _agent_react(
        self, team_id: TeamId, agent_key: AgentKey, op: dict, notes: list, nonce: str
    ) -> int | None:
        """An assistant's `react` op in a team turn (design 4.1).

        The identity comes from the turn: source `leader` when the assistant leads the team at the time its output
        is accepted, else `member`. Never on its own message; only on an assistant's or the owner's message in THIS
        team (the owner's message keeps only the emoji, and none at all while the team's `react_k` is 0). Returns
        the message id reacted to, or None when dropped with a note.
        """
        team = self._team(team_id=team_id)
        mid = _message_ref(op)
        if mid is None:
            return _skip_op(notes, "Lệnh 'react' thiếu message_id hợp lệ, đã bỏ")
        msg = self.sessions.team_message(team['session_id'], mid)
        if self._not_reactable(msg):
            return _skip_op(
                notes,
                localefmt.chu(
                    f"Lệnh 'react' trỏ tới tin #{mid} không phải tin của trợ lý hay của chủ trong "
                    'nhóm này, đã bỏ',
                    f"The 'react' command points at #{mid}, not a message of an assistant or the "
                    'owner in this team; skipped',
                ),
            )
        author = msg.get('author_kind')
        if author == 'owner' and int(self._judge_caps(team).get('react_k') or 0) <= 0:
            return _skip_op(
                notes,
                localefmt.chu(
                    "Team đang tắt thả cảm xúc lên tin của chủ, đã bỏ lệnh 'react'",
                    "The team has emoji on the owner's messages off; the 'react' command was skipped",
                ),
            )
        if author == 'agent' and msg['author_ref'] == agent_key:
            return _skip_op(notes, 'Không thả reaction lên tin của chính mình, đã bỏ')
        reasons = op.get('reasons')
        if not (reasons is None or isinstance(reasons, list)):
            return _skip_op(notes, "Lệnh 'react' có lý do không phải danh sách, đã bỏ")
        remark = str(op.get('comment') or '')[: RV.COMMENT_MAX]
        try:
            stored = self._put_agent_reaction(
                team, agent_key, msg, op.get('value'), nonce, reasons=reasons, comment=remark
            )
        except TeamError as exc:
            return _skip_op(notes, f"Lệnh 'react' không hợp lệ ({exc}), đã bỏ")
        return None if stored is None else mid

    def _put_agent_reaction(
        self,
        team: TeamRow,
        agent_key: AgentKey,
        msg: MessageRow,
        value: Any,
        nonce: str,
        *,
        reasons: list | None = None,
        comment: str = '',
    ) -> dict | None:
        """Store one assistant's reaction on a team message (shared by the `react` op and the judge's emoji).

        Source `leader` when the assistant leads the team, else `member`; reactor `agent:<key>`. On the owner's
        message only the emoji stays (an assistant reviewing the owner is of no use) and the reaction concerns no
        assistant (empty `agent_key`). The projector files it as an agent reaction: stored and shown, never learned
        from. Raises TeamError on a bad value; returns the store result.
        """
        on_owner = msg.get('author_kind') == 'owner'
        stored = self.teams.set_reaction_ex(
            team_id=team['team_id'],
            session_id=team['session_id'],
            message_id=int(msg['id']),
            agent_key='' if on_owner else msg['author_ref'],
            task_id=msg.get('task_id'),
            content_sha=_sha(msg.get('content') or ''),
            value=value,
            reasons=None if on_owner else reasons,
            comment='' if on_owner else comment,
            nonce=nonce,
            reactor='agent:' + agent_key,
            source_kind='leader' if team.get('leader_key') == agent_key else 'member',
        )
        if not stored['replayed']:
            self._project('team', stored['log_id'])
        return stored

    # ---- remarks between teammates -----------------------------------------------------------------

    def _learning_lines(self, team: TeamRow, agent_key: AgentKey) -> list:
        """T3 part L: lessons scoped to THIS team plus the general ones (`team:<id>` and `*`, never another scope)
        and teammates' written remarks not yet delivered (8.2). The remark ids shown are remembered per (team,
        member) so they can be marked delivered once the turn is accepted. A store error never spoils the turn."""
        if self.learning is None:
            return []
        block: list = []
        tid = team['team_id']
        try:
            import agent_lessons as lessons

            scoped = self.learning.lesson_lines(tid, agent_key)
            if scoped:
                block += ['\n' + lessons.LESSON_HEADER_TEAM, *scoped, lessons.LESSON_NOTE]
            block.append(lessons.TEAM_LESSON_RULE)
            remarks, remark_ids = self.learning.peer_lines(
                tid, agent_key, lambda key: self._name(team, key)
            )
            self._peer_shown[(tid, agent_key)] = remark_ids
            if remarks:
                block += ['\n' + lessons.PEER_HEADER, *remarks, lessons.PEER_NOTE]
            block.append(PEER_HINT)
        except Exception as exc:  # noqa: BLE001
            log.warning('team learning block: %s: %s', type(exc).__name__, exc)
        return block

    def _peer_feedback_op(
        self,
        team_id: TeamId,
        agent_key: AgentKey,
        role: str,
        op: dict,
        notes: list,
        nonce: str,
        turn_id: TurnId,
        evidence: str,
    ) -> int | None:
        """A turn's `peer_feedback` op. The host stamps the source (leader or teammate) from the turn and ties the
        remark to the message, job and revision. A non-empty `evidence` (the output no longer counts) keeps it as
        evidence only, never delivered to the receiver."""
        if self.learning is None:
            return _skip_op(notes, "Lệnh 'peer_feedback' chưa dùng được, đã bỏ")
        team = self._team(team_id=team_id)
        mid = _message_ref(op)
        if mid is None:
            return _skip_op(notes, "Lệnh 'peer_feedback' thiếu message_id hợp lệ, đã bỏ")
        msg = self.sessions.team_message(team['session_id'], mid)
        receiver = (msg or {}).get('author_ref')
        if not msg or msg.get('author_kind') != 'agent' or not receiver or receiver == agent_key:
            return _skip_op(
                notes,
                f"Lệnh 'peer_feedback' trỏ tới tin #{mid} không phải tin của đồng đội trong nhóm "
                'này, đã bỏ',
            )
        remark = op.get('note')
        if not (isinstance(remark, str) and remark.strip()):
            return _skip_op(notes, "Lệnh 'peer_feedback' thiếu góp ý, đã bỏ")
        gone = not evidence and not self.teams.is_active_member(team_id, receiver)
        record = dict(
            team_id=team_id,
            receiver_key=receiver,
            author_key=agent_key,
            author_role='teammate' if team.get('leader_key') != agent_key else 'leader',
            message_id=mid,
            note=remark,
            nonce=nonce,
            task_id=str(msg.get('task_id') or ''),
            revision=_opt_int((msg.get('meta') or {}).get('revision')),
            turn_ref=f'turn:{turn_id}',
            evidence_reason='receiver_left' if gone else evidence,
        )
        try:
            return self.learning.peer_feedback(**record)
        except Exception as exc:  # noqa: BLE001
            notes.append(f"Lệnh 'peer_feedback' không ghi được ({type(exc).__name__}), đã bỏ")
            return None

    # ---- the owner decides first -------------------------------------------------------------------

    @staticmethod
    def approval_ref(approval_id: str) -> str:  # inbox key of one approval card
        return 'team-approval:' + str(approval_id)

    def approval_answered(self, team_id: TeamId, approval_id: str) -> bool:
        """The owner answered an approval card with a question, so they have seen it: its notice stops ringing
        while the card keeps waiting for a decision."""
        card = None if self.approvals is None else self.approvals.get(approval_id)
        if not card or card.get('team_id') != team_id:
            return False
        self._notice_done(self.approval_ref(approval_id))
        return True

    def _approved_block(self, step: StepRow) -> str:
        """The exact calls the owner approved for this step, so the agent repeats them to the letter."""
        granted = (
            None if self.approvals is None else self.approvals.approved_for_step(step['step_id'])
        )
        if not granted:
            return ''
        out = ['\n\n# ĐÃ ĐƯỢC DUYỆT: ' + str(granted['title'])]
        if granted.get('decision_note'):
            out.append('Lời chủ nhóm: ' + str(granted['decision_note']))
        unused = [fp for fp in granted.get('fingerprints') or [] if not fp.get('used_at')]
        if not unused:
            out.append('Được làm: ' + str(granted['action']))
        else:
            out.append(GATED_APPROVED_NOTE)
            out += ['- %s' % (fp.get('call') or fp.get('label')) for fp in unused]
        return '\n'.join(out)

    def _release_approval(
        self, team: TeamRow, task_id: JobId, aid: str, step_id: str, reason: str
    ) -> None:
        """The approved step `step_id` is over: close what it left unused, unless another step of the job still
        holds the same approval (a step that joined the card and has not run yet). The card is refreshed either
        way; it used to keep saying "approved, waiting for the assistant" after the approval was used or closed."""
        marker = 'approval:' + aid
        sharing = any(
            row['step_id'] != step_id
            and row.get('note') == marker
            and row['status'] in ('queued', 'running')
            for row in self.teams.steps(task_id)
        )
        if not sharing:
            self.approvals.consume(aid, reason)
        self._refresh_card(team, ap=self.approvals.get(aid))

    @staticmethod
    def _call_text(kind: str, name: str, args: object) -> str:
        try:
            shown = json.dumps(args, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError):
            shown = str(args)
        joiner = ' ' if kind == 'hub' else ': '
        return (name + joiner + shown)[:1500]

    def _fingerprint_entry(self, kind: str, name: str, args: Any, label: Any, fp: str) -> dict:
        # a plain read (team_gate.job_wide_read) is marked so its approval holds for the whole job
        return dict(
            fp=fp,
            label=label,
            call=self._call_text(kind, name, args),
            job_wide=team_gate.job_wide_read(kind, name, args),
        )

    def _declared_fingerprints(self, request: dict, known: list) -> None:
        """Add the calls a structured request declares, fingerprinted with the same kind, name and argument shape
        the gate uses at call time (a hub route name, or a native tool through team_gate._native_args), so a
        declared call matches the real one. PowerShell (Claude Code's shell on Windows) is native too; it used to be
        fingerprinted as a hub tool, so an approved command never matched and was blocked again."""
        prefix = 'mcp__naota__'
        for action in request.get('actions') or []:
            name = action['tool']
            given = action.get('args') or {}
            if name.startswith(prefix):
                kind, name, args = 'hub', name[len(prefix) :], given
            elif team_gate.is_native(name):
                kind, args = 'native', team_gate._native_args(name, given)
            else:
                kind, args = 'hub', given
            fp = team_approval.fingerprint(kind, name, args)
            if all(entry['fp'] != fp for entry in known):
                label = team_gate.native_label(name, given) if kind == 'native' else name
                known.append(self._fingerprint_entry(kind, name, args, label, fp))

    def _approval_need(
        self, team: TeamRow, task: JobRow, step: StepRow, out: TurnOutcome
    ) -> dict | None:
        """The question this applied step puts to the owner, None when it asks nothing. The host-observed refusals
        and the structured request come first; a bare prose question with no request is caught last (`question`)."""
        if self.approvals is None:
            return None
        text = str(out.get('text') or '')
        request = (out.get('extra') or {}).get('approval_request')
        prints = []
        for hit in ((out.get('gate') or {}).get('blocked')) or []:
            kind, name = hit.get('kind') or 'hub', hit.get('name') or ''
            label = hit.get('label') or hit.get('name')
            prints.append(self._fingerprint_entry(kind, name, hit.get('args'), label, hit['fp']))
        who = self._name(team, step['agent_key'])
        if request:
            self._declared_fingerprints(request, prints)
            return dict(
                kind='action' if prints else 'plan',
                title=request['title'],
                action=request['action'],
                scope=request.get('scope', ''),
                impact=request.get('impact', ''),
                evidence=request.get('evidence', []),
                deadline_at=request.get('deadline_at'),
                fingerprints=prints[: team_gate.MAX_BLOCKED],
            )
        if prints:
            labels = '; '.join(entry['label'] for entry in prints)
            return dict(
                kind='action',
                title=f'{who} cần làm {len(prints)} hành động ra ngoài phạm vi',
                action='Naota đã chặn trước khi chạy: ' + labels,
                scope=task.get('title') or '',
                impact='',
                evidence=[team_approval.excerpt(text, 600)] if text.strip() else [],
                deadline_at=None,
                fingerprints=prints,
            )
        # The prose net: gated teams only, and never on the step the owner just approved (its rerun may repeat the
        # question the owner already answered, so the result is taken). Review, P2.
        mode = self._team(team['team_id']).get('work_mode') or team_gate.GATED
        rerun = str(step.get('note') or '').startswith('approval:')
        if mode == team_gate.FULL or rerun or not team_approval.asks_decision(text):
            return None
        return dict(
            kind='question',
            title=f'{who} hỏi chủ nhóm quyết định',
            action=team_approval.excerpt(text, 800),
            scope='Trợ lý hỏi bằng lời, chưa nêu phương án có cấu trúc',
            impact='',
            evidence=[],
            deadline_at=None,
            fingerprints=[],
        )

    def _request_approval(
        self, team: TeamRow, task: JobRow, step: StepRow, mid: int, need: dict, held: list
    ) -> str:
        """Open the card of a step that must wait, and give back its id. `held`: the parts a plan wants to hand
        out, kept exactly as the room made them so that approving loses no order between them."""
        sid, jid = step['step_id'], task['id']
        earlier = str(step.get('note') or '')
        if earlier.startswith('approval:'):
            # an approved step asks again: whatever it left unused of the earlier approval closes here
            self._release_approval(team, jid, earlier.split(':', 1)[1], sid, 'asked_again')
        fields = {
            name: need[name]
            for name in ('kind', 'title', 'action', 'scope', 'impact', 'evidence', 'deadline_at')
        }
        card = self.approvals.create(
            team_id=team['team_id'],
            task_id=jid,
            step_id=sid,
            team_rev=int(step['job_revision']),
            requested_by=step['agent_key'],
            fingerprints=need['fingerprints'],
            held_ops=held,
            **fields,
        )
        self._approval_card(team, jid, sid, mid, card)
        return card['approval_id']

    def review_step(self, team: TeamRow, task: JobRow, step: StepRow, out: TurnOutcome, held: list) -> str | None:
        """What a finished step puts to the owner: the id of its card, or None when it asks nothing. Several steps
        of one job share one card."""
        need = self._approval_need(team, task, step, out)
        if need is None:
            return None
        waiting = self.approvals.pending_for_task(task['id'])
        if waiting and waiting.get('step_id') not in (None, '', step['step_id']) and not held:
            merged = self.approvals.join(
                waiting['approval_id'],
                step_id=step['step_id'],
                requested_by=step['agent_key'],
                who=self._name(team, step['agent_key']),
                action=need['action'] or need['title'],
                fingerprints=need['fingerprints'],
            )
            if merged is not None:
                self._refresh_card(team, merged)
                return waiting['approval_id']
        return self._request_approval(team, task, step, out['message_id'], need, held)

    def close_cards(self, task_id: JobId) -> None:
        """The job was changed or cancelled: every request made for it is void."""
        job = self.tasks.get_task(task_id) or {}
        over = job.get('status') == 'cancelled'
        status, why = ('cancelled', 'việc đã huỷ') if over else ('superseded', 'yêu cầu của việc đã sửa')
        closed = self.approvals.close_task(task_id, status, why)
        team = self.teams.get(job.get('team_id') or '')
        for aid in closed if team else ():
            self._refresh_card(team, ap=self.approvals.get(aid))

    def _approval_card(
        self, team: TeamRow, task_id: JobId, step_id: str | None, reply_to, ap: ApprovalRow
    ) -> None:
        fresh = self._team(team['team_id'])
        posted = self._post(
            fresh,
            'Xin duyệt: ' + str(ap['title']),
            author_kind='system',
            task_id=task_id,
            step_id=step_id,
            reply_to=reply_to,
            meta={'kind': 'approval_request', 'approval': team_approval.view(ap)},
        )
        self.approvals.set_message(ap['approval_id'], posted)
        notice = localefmt.chu(
            'Nhóm "{nhom}" xin duyệt: {t}',
            'Team "{nhom}" asks for approval: {t}',
            nhom=fresh.get('name') or '',
            t=ap['title'],
        )
        self._notify(team['team_id'], notice, ref=self.approval_ref(ap['approval_id']))

    def mandate_job_needs_approval(
        self, team: TeamRow, task_id: JobId, title: str, opp: dict, mandate: dict
    ) -> str | None:
        """A job the department mandate opens at the `approve` level waits for the owner before its first step. The
        request is an ordinary card (kind plan) from `mandate:v<version>`. Called with the pool lock held, before
        the dispatcher can claim the job."""
        if self.approvals is None:
            return None
        revision = int((self.tasks.get_task(task_id) or {}).get('team_rev') or 1)
        card = self.approvals.create(
            team_id=team['team_id'],
            task_id=task_id,
            step_id='',
            team_rev=revision,
            requested_by='mandate:v%s' % mandate['version'],
            kind='plan',
            title='Mở việc theo mục tiêu: ' + str(title),
            action=opp['reason'],
            scope=mandate.get('scope') or '',
            impact=opp.get('benefit') or '',
            evidence=list(opp.get('evidence') or []),
        )
        self.tasks.team_block(task_id, 'waiting_user', 'Chờ chủ nhóm duyệt: ' + str(card['title']))
        self._approval_card(team, task_id, None, None, card)
        return card['approval_id']

    def _refresh_card(self, team: TeamRow, ap: ApprovalRow) -> None:
        if ap and ap.get('status') not in (None, '', 'pending'):
            # Decided, expired, superseded or cancelled: the request needs nobody any more, so its notice goes away
            # (the owner asked on 18/11/2026 that an answered request clear its own notice).
            self._notice_done(self.approval_ref(ap.get('approval_id') or ''))
        card = (ap or {}).get('message_id')
        if not card:
            return
        sid = team['session_id']
        self.sessions.update_team_message_meta(sid, int(card), {'approval': team_approval.view(ap)})
        msg = self.sessions.team_message(sid, int(card))
        if msg:
            self._push_message(team['team_id'], self.message_view(team, msg))

    def approvals_view(self, team_id: TeamId, task_id: JobId | None = None) -> list:
        store = self.approvals
        if store is None:
            return []
        rows = store.for_task(task_id) if task_id else store.for_team(team_id)
        return [team_approval.view(row) for row in rows if row['team_id'] == team_id]

    def _close_stale_card(
        self, team: TeamRow, ap: ApprovalRow, status: str, why: str, error: str
    ) -> dict:
        self.approvals.close_task(ap['task_id'], status, why, ('pending',))
        fresh = self.approvals.get(ap['approval_id'])
        self._refresh_card(team, fresh)
        return _refused(error, approval=team_approval.view(fresh))

    def decide_approval(
        self,
        team_id: TeamId,
        approval_id: str,
        decision: str,
        *,
        note: str = '',
        decision_key: str = '',
        expected_rev: int | None = None,
        by: str = 'owner',
    ) -> dict:
        """The owner's click on an approval card (route POST /teams/{id}/approvals/{aid}/decide), the ONLY way a
        request gets decided.

        `approve` opens the exact request as a new step of the same member, `reject` keeps the job stopped with the
        owner's reason, `changes` returns the owner's note to the member for a new proposal, `revoke` takes back an
        approval not used yet. All under `accept_lock`, so a decision never interleaves with an edit, a cancel or a
        step being applied. Returns {"ok", "status", "error", "approval", "replay"}.
        """
        if self.approvals is None:
            return _refused('no_store')
        choice = str(decision or '').strip().lower()
        remark = note.strip()
        with self.accept_lock:
            card = self.approvals.get(approval_id)
            if card is None or card['team_id'] != team_id:
                return _refused('not_found')
            team = self._team(team_id=team_id)
            if choice == 'revoke':
                return self._revoke_locked(team, card, by, note)
            job = self.tasks.get_task(card['task_id']) or {}
            if not job.get('id'):
                return _refused('job_ended', approval=team_approval.view(card))
            if expected_rev is not None and int(expected_rev) != int(card['team_rev']):
                return _refused('stale', approval=team_approval.view(card))
            pending = card['status'] == 'pending'
            waiting = (
                job.get('status') == 'team_blocked' and job.get('block_kind') == 'waiting_user'
            )
            if pending and not waiting and job.get('status') in ('cancelled', 'done'):
                # the job moved on without the owner (cancelled, edited, recovered): the card is out of date
                return self._close_stale_card(
                    team, card, 'cancelled', 'việc đã kết thúc', 'job_ended'
                )
            asker = str(card['requested_by'])
            if (
                pending
                and not asker.startswith('mandate:')
                and not self.teams.is_active_member(team_id, asker)
            ):
                return self._close_stale_card(
                    team, card, 'superseded', 'người xin đã rời nhóm', 'member_left'
                )
            res = self.approvals.decide(
                approval_id,
                choice,
                by=by,
                note=note,
                decision_key=decision_key,
                current_rev=int(job.get('team_rev') or card['team_rev']),
            )
            if res.get('replay') or not res.get('ok'):
                res = {
                    **res,
                    'approval': team_approval.view(
                        res.get('approval') or self.approvals.get(approval_id)
                    ),
                }
                if res.get('error') in ('expired', 'stale'):
                    self._after_dead_request(team, job, self.approvals.get(approval_id))
                return res
            card = res['approval']
            step = self.teams.step(card['step_id']) or {}
            self._resting(job['id'])
            outcome = res['status']
            if outcome == 'approved':
                self._open_approved(team, job, step, card)
            elif outcome == 'rejected':
                self.teams.set_step_status(card['step_id'], 'cancelled', 'rejected:' + approval_id)
                self._stop_job(job, 'rejected', 'Chủ nhóm từ chối: ' + (remark or card['title']))
            else:  # changes_requested
                self._changes_requested(team, job, step, card, remark)
            card = self.approvals.get(approval_id)
            self._refresh_card(team, card)
            label = {
                'approved': 'đã duyệt',
                'rejected': 'đã từ chối',
                'changes_requested': 'yêu cầu sửa',
            }[outcome]
            suffix = f'. Ghi chú: {remark}' if remark else ''
            self._post(
                team,
                f"Chủ nhóm {label}: {card['title']}" + suffix,
                author_kind='system',
                task_id=job.get('id'),
                meta={'kind': 'approval_decided', 'approval_id': approval_id, 'decision': outcome},
            )
        self._judge_job_changed(job.get('id') or '', team_id)
        self._state(team_id=team_id)
        return {**res, 'approval': team_approval.view(card)}

    def _stop_job(self, job: JobRow, kind: str, reason: str) -> None:
        """Park a job for a decision the owner made; one still finishing other steps parks when they are back."""
        now = self.tasks.get_task(job['id']) or {}
        if now.get('status') == 'team_blocked':
            self.tasks.team_reblock(job['id'], kind, reason)
        elif now:
            self.room.control.block_job(job['id'], kind, reason, line=False, letter=False)

    def _changes_requested(
        self, team: TeamRow, job: dict, step: StepRow, card: dict, remark: str
    ) -> None:
        team_id, jid = team['team_id'], job['id']
        self.teams.set_step_status(
            card['step_id'], 'cancelled', 'changes:' + str(card['approval_id'])
        )
        if step:
            brief = (
                f"Chủ nhóm yêu cầu sửa đề xuất \"{card['title']}\": {remark or '(không ghi chú)'}"
                f"\n\n{step['brief']}"
            )
            self._add_step(job, step, brief, list(step.get('input_refs') or []))
            self._free_joined(jid, card['approval_id'])
            self.tasks.team_unblock(jid)
            return
        # A mandate job waiting before its first step: the owner's note joins the job's request and the amended
        # job asks again (review: "changes" is not an approval).
        revision = self.tasks.team_amend(jid, remark or card['title'])
        again = self.approvals.create(
            team_id=team_id,
            task_id=jid,
            step_id='',
            team_rev=int(revision or 1),
            requested_by=card['requested_by'],
            kind='plan',
            title=card['title'],
            action=f"{card['action']}\n\nĐã sửa theo góp ý: {remark}",
            scope=card['scope'],
            impact=card['impact'],
            evidence=card['evidence'],
        )
        self._approval_card(team, jid, None, None, again)

    def _open_approved(self, team: TeamRow, task: JobRow, step: StepRow, ap: ApprovalRow) -> None:
        """Approve = a NEW step (the asking step stays as the record of the request). A plan's held assignments
        become work steps; any other step runs again for the same member with the exact approved calls in its
        brief. Then the job returns to the queue. Called under `accept_lock`."""
        aid, jid = ap['approval_id'], task['id']
        marker = 'approval:' + str(aid)
        held = list(ap.get('held_ops') or [])
        self.teams.set_step_status(
            ap['step_id'], 'done' if held else 'continued', 'approved:' + str(aid)
        )
        if held:
            # Through the step cap like any plan: over it, the job stops at cap_reached with these steps recorded
            # for "Give more turns". Unblocked first so that stop can apply; the room waits for this lock, so
            # nothing runs in between.
            self.approvals.consume(aid, 'assigned')
            self.tasks.team_unblock(jid)
            self.room.control.add_steps(jid, held)
            return
        if not step:
            # a mandate job waited before its first step: the approval simply lets it start
            self.approvals.consume(aid, 'job_opened')
            self.tasks.team_unblock(jid)
            return
        sources = list(step.get('input_refs') or [])
        if step.get('result_msg_id'):
            sources.append(step['result_msg_id'])
        fresh = self._add_step(task, step, step['brief'], sources)
        self.teams.set_step_status(fresh['step_id'], 'queued', marker)
        self.approvals.granted_step(aid, fresh['step_id'])
        # steps of the same job whose request joined this card run with it
        for joined in self._free_joined(jid, aid, marker):
            self.approvals.granted_step(aid, joined)
        self.tasks.team_unblock(jid)

    def _free_joined(self, task_id: JobId, approval_id: str, note: str = '') -> list:
        """Steps that joined a card run again now that it is answered; their ids."""
        freed = []
        for joined in self.approvals.joined_steps(approval_id):
            row = self.teams.step(joined)
            if row and row['task_id'] == task_id and row['status'] in ('queued', 'waiting_owner'):
                self.teams.set_step_status(joined, 'queued', note)
                freed.append(joined)
        return freed

    def _after_dead_request(self, team: TeamRow, task: JobRow, ap: ApprovalRow | None) -> None:
        """A request that expired or went stale while the job waited on it: the job stays stopped with that reason."""
        if not ap:
            return
        self._refresh_card(team, ap)
        if task.get('status') != 'team_blocked' or task.get('block_kind') != 'waiting_user':
            return
        if ap['status'] == 'expired':
            why = 'Yêu cầu duyệt đã hết hạn'
        else:
            why = 'Yêu cầu duyệt không còn hợp lệ'
        self.tasks.team_reblock(task['id'], 'approval_expired', f"{why}: {ap['title']}")

    def _revoke_locked(self, team: TeamRow, ap: ApprovalRow, by: str, note: str) -> dict:
        if ap['status'] != 'approved':
            return _refused('not_revocable', approval=team_approval.view(ap))
        aid = ap['approval_id']
        self.approvals.close_one(aid, 'revoked', note.strip() or 'chủ nhóm thu hồi', ('approved',))
        card = self.approvals.get(aid)
        job = self.tasks.get_task(card['task_id']) or {}
        marker = 'approval:' + str(card['approval_id'])
        for row in self.teams.steps(card['task_id']):
            if row['status'] != 'queued' or row.get('note') != marker:
                continue
            self.teams.set_step_status(
                row['step_id'], 'cancelled', 'revoked:' + str(card['approval_id'])
            )
            if job.get('status') == 'team_queued':
                self.tasks.team_block(
                    job['id'], 'rejected', 'Chủ nhóm thu hồi duyệt: ' + card['title']
                )
        self._refresh_card(team, card)
        self._post(
            team,
            'Chủ nhóm thu hồi duyệt: ' + str(card['title']),
            author_kind='system',
            task_id=card['task_id'],
            meta={
                'kind': 'approval_decided',
                'approval_id': card['approval_id'],
                'decision': 'revoked',
            },
        )
        self._state(team['team_id'])
        return {'ok': True, 'status': 'revoked', 'approval': team_approval.view(card)}

    def expire_approvals(self) -> int:  # how many cards expired
        """Requests past their deadline (tick): closed as `expired`; the job stays stopped with that reason."""
        count = 0
        if self.approvals is None:
            return count
        with self.accept_lock:
            for card in self.approvals.expire_due():
                count += 1
                team = self.teams.get(card['team_id'])
                if not team:
                    continue
                job = self.tasks.get_task(card['task_id']) or {}
                self._after_dead_request(team, job, self.approvals.get(card['approval_id']))
                self._state(team['team_id'])
        return count
