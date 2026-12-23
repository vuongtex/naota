"""NAOTA Resonance: goals with evidence, sitting between the chat and the existing engines.

Ground rules:
- The model only produces text. Every effect on disk (writing, renaming, hashing) is done by the
  host, which then reads the result back to build a receipt. A receipt never repeats what the
  model claims about itself.
- A text-only turn runs on the background engine picked on the Models page, with no tools, no MCP
  and no fallback chain. If that engine cannot run, the receipt says so; the host never quietly
  switches to another provider (which could be a paid API).
- Accepted engines: Claude behind the can_use_tool gate, API engines with no_tools, and Codex in
  text-only mode. Engines that keep native tools (Grok, for one) are refused before the call.

Further down: forming goals from chat, grading the deliverable, the heartbeat (advance/tick),
mid-turn handoff of the deliverable, independent review, and method trials."""

from __future__ import annotations

import asyncio, hashlib, json, os, secrets, sys, time  # noqa: E401
from dataclasses import asdict, dataclass, field, replace as dataclasses_replace
from pathlib import Path
from typing import Any, Callable, Optional

import goal_check, goal_prompt, resonance_grants as G, resonance_learning as L  # noqa: E401
from goal_intake import message_ref
from goal_policy import RESERVED_ROUNDS
from goal_text import marker, norm
from goal_words import say

_DASH = chr(0x2014)
# Marks "the call failed" where None is a legitimate answer.
_FAILED = object()


def _attempt(phase, *args, fallback=None):
    """Call `fn(*args)` and hand back `fallback` instead of raising: for best-effort reads and
    writes whose failure the caller already treats as "nothing there"."""
    try:
        return phase(*args)
    except Exception:  # noqa: BLE001 - every failure means the same thing to the caller
        return fallback


@dataclass(frozen=True)
class GoalRecord:
    """A snapshot of one goal as the host holds it; the model cannot edit it directly.

    First fields: what a single run needs. Middle: the SMART frame accepted by
    `validate_proposal`. Last: state that belongs to the goal itself (pause, call budget, method,
    owning agent), so a new revision of the understanding does not reset it."""

    id: str
    brain_id: str
    owner: str
    revision: int
    output_root: str
    request_ref: str = ''
    intent_id: str = ''
    session_id: str = ''
    understanding: str = ''
    criteria: tuple = ()  # each item: {description, evaluator, params}
    assumptions: tuple = ()
    constraints: tuple = ()  # the user's own limits; an agent may never drop one
    targets: tuple = ()  # each item: {text, quote}
    open_questions: tuple = ()  # at most 3, only when the answer changes a decision
    horizon: dict = field(default_factory=dict)  # kind, at/at_iso, from_user, quote, event, reason
    relevant_quote: str = ''
    guards: tuple = ()
    guard_seq: int = 0
    stage: str = 'discovery'
    mode: str = 'achieve'
    status: str = 'active'
    budget_calls: int = 0
    calls_used: int = 0
    paused: bool = False
    # Current method (see METHODS) plus the trail of the last method switch.
    method_ref: str = 'work.v1'
    method_prev_ref: str = ''
    method_revision: int = 0
    explore_used: int = 0
    method_prev_revision: int = 0
    # Owning agent. Empty means a legacy goal with no agent, which never runs.
    agent_key: str = ''


def _short(content: Any) -> str:
    flat = str(content or '').strip().replace('\n', ' ')
    return flat[:300]


class GoalRejected(Exception):
    """The owner's or the host's request about a goal cannot be carried out; the text says why."""


@dataclass
class GoalDeps:
    """Everything a Resonance turn borrows from the host.

    engine_factory(system_prompt, tag) -> (engine or None, info). The engine follows the
    aux_engine event contract: is_available() and an async query(prompt) yielding typed dicts."""

    engine_factory: Callable[[str, str], tuple]
    budget: Any = None
    tag: str = 'resonance'
    clock: Callable[[], float] = time.time
    # Wall time for one turn, then a grace period kept for an engine that overruns its own limit.
    max_wall_s: int = 600
    wall_grace_s: float = 30.0
    # Goal store (resonance_store.GoalStore).
    store: Any = None
    # principal: who is acting. evidence: put(goal, action_id, text, metadata) -> id (raises on
    # failure), valid(id) -> {'text', 'content_hash'} or None. notify: async (goal, kind, text) -> bool.
    principal: Any = None
    brain_root: str = ''
    evidence: Any = None
    notify: Any = None
    # The goal units this goal belongs to (goal_host.Units); made from the store when not given.
    units: Any = None


# ---------------------------------------------------------------------------------------------
# Routing and goal forming.
# Whether a chat turn becomes a goal is decided by the main brain itself, during the turn, through
# the `naota_goal` tool (plugin naota-goal), the same way it queues Kanban work with `naota_task`.
# No extra model call per message and no keyword sniffing. The host only does what code does
# better than a model:
#   - check the proposal against SMART (validate_proposal): the basis must be quoted from the
#     user, criteria must be checkable, there must be a horizon, and deadlines or targets without
#     a quote are not kept as such;
#   - after the turn, look at what the turn actually did (route_request) to classify it.
# ---------------------------------------------------------------------------------------------


# Block reason for each `GoalStore.scope_state` value when the revision has no live grant.
SCOPE_BLOCKS = dict(
    pending='scope_pending',
    denied='scope_denied',
    revoked='grant_revoked',
    missing='grant_missing',
    invalid='path_rejected',
)


def _agent_intent(goal: 'GoalRecord', deps: 'GoalDeps') -> dict:
    """Owning agent key and config version, stamped on an action intent."""
    row = None
    if goal.agent_key:
        row = deps.store.agent_by_key(deps.principal.brain_id, goal.agent_key)
    version = int(row['config_version']) if row else 0
    return dict(agent_key=goal.agent_key, agent_config_version=version)


# ---------------------------------------------------------------------------------------------
# Execution, evidence and the small scheduler.
# One wake survives a restart: take an event or a due schedule, check the agent gate, pause and
# guards, grade the evidence on hand, and only when needed take ONE step: record the action
# intent and reserve a call in one transaction -> run_once -> store the receipt -> evidence ->
# re-check authority right BEFORE publishing into the brain -> grade -> schedule the next wake.
# The scheduler tick does only cheap code work. Success is the host's verdict on the evidence
# against the criteria, never the model's own report.
# ---------------------------------------------------------------------------------------------

LEASE_EXTRA_S = 120
PUBLISH_SUFFIXES = ('.md', '.txt')
PUBLISH_MAX_BYTES = 1_000_000

# Methods are DECLARED configuration, never generated code: each one is a fixed paragraph added to
# the work prompt. Trials only choose among these entries; the model cannot add or edit any. None
# of them touches criteria, evaluators or trial cases, which the host grades in code.
DEFAULT_METHOD = 'work.v1'
METHODS = {
    DEFAULT_METHOD: dict(label_vi='Cách làm mặc định', label_en='Default method', addendum=''),
    'work.checklist.v1': dict(
        label_vi='Rà đủ ý trước khi trả',
        label_en='Check every point before answering',
        addendum=(
            'Trước khi trả, đọc lại lời người dùng và rà để sản phẩm có đủ MỌI việc, MỌI người phụ trách và '
            'MỌI mốc thời gian được nhắc tới; không bỏ sót ý nào.'
        ),
    ),
    'work.brief.v1': dict(
        label_vi='Viết thật gọn',
        label_en='Keep it very short',
        addendum='Viết thật gọn: tối đa ba dòng, bỏ mọi chi tiết phụ.',
    ),
}
# Share of the goal's own call budget that exploration may use (inside the budget, not on top).
EXPLORE_SHARE = 0.5
TRIAL_CASES_MAX = 6
TRIAL_SPLITS = ('tuning', 'holdout')


def effective_method(goal: 'GoalRecord') -> str:
    """Method in force for the CURRENT revision. A learned method only runs on the very revision it
    was tested on; any other revision gets the default (never the previous ref, which may itself be
    a candidate that only won on an old revision). method_prev_ref is a revert target, not a right
    to run."""
    chosen = str(getattr(goal, 'method_ref', '') or DEFAULT_METHOD)
    if chosen == DEFAULT_METHOD or chosen not in METHODS:
        return DEFAULT_METHOD
    tested_on = int(getattr(goal, 'method_revision', 0) or 0)
    return chosen if tested_on == int(goal.revision) else DEFAULT_METHOD


@dataclass(frozen=True)
class Assessment:
    """Grading of ONE revision. verdict is met / not_met / unknown; an evaluator error is unknown
    with a reason, never forced to not_met. `guards` holds guard observations."""

    goal_id: str
    revision: int
    verdict: str  # met | not_met | unknown
    criterion_results: tuple = ()  # dicts with id, evaluator, verdict, reason; a failed guard adds a row
    evidence_ids: tuple = ()
    guards: tuple = ()  # guard observations for this revision
    rationale: str = ''
    evaluated_at: float = 0.0
    evaluator: str = 'host-mvp-m3'

    def to_dict(self) -> dict:
        payload = asdict(self)
        for name in ('criterion_results', 'evidence_ids', 'guards'):
            payload[name] = list(payload[name])
        return payload


def _units(deps: 'GoalDeps'):
    if deps.units is None:
        from goal_host import Units

        deps.units = Units(
            lambda: deps.store, evidence=deps.evidence, engine_factory=deps.engine_factory
        )
    return deps.units


def agent_gate(store, brain_id: str, agent_key: str, version: Optional[int] = None) -> tuple:
    """(agent row or None, '' or the code of what stops it): the one question before acting by itself."""
    return store.units.registry.gate(brain_id, agent_key, version)


def _gate(goal_id: str, deps: 'GoalDeps', now: float) -> tuple:
    """(goal, guard readings, '' or why Naota may not act on it now)."""
    service, me = _units(deps).service, deps.principal
    goal = service.store.get(goal_id, me.brain_id)
    if goal is None:
        return None, (), 'gone'
    guards, code = service.guards(goal), service.may_act(goal_id)
    if code == 'guard':
        # A protective condition that no longer holds stops the goal for good, whoever noticed it.
        _units(deps)._stop(goal_id, me.brain_id, {'guards': guards})
    return deps.store.get(me, goal_id), tuple(guards), code


def _check_text(body: Any, params: dict) -> tuple:
    return goal_check.judge_text(str(body or ''), params, say)


def _t(vi_text: str, en_text: str) -> str:
    try:
        import localefmt

        return localefmt.chu(vi_text, en_text)
    except Exception:  # noqa: BLE001 - no locale helper: Vietnamese
        return vi_text


def _brain_file(brain_root: str, rel_path: Any) -> Optional[Path]:
    """Resolve a model-supplied relative path, accepted only when it lands INSIDE the brain (no ../,
    absolute paths or symlinks pointing out). Returns None otherwise."""
    rel_text = str(rel_path or '').strip()
    if not rel_text or not brain_root:
        return None
    if rel_text.startswith(('/', '\\')) or Path(rel_text).is_absolute():
        return None
    try:
        brain = Path(brain_root).resolve()
        resolved = brain.joinpath(rel_text).resolve()
        resolved.relative_to(brain)
    except Exception:  # noqa: BLE001 - outside the brain or invalid
        return None
    return resolved if resolved != brain else None


def _sha(blob: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(blob)
    return digest.hexdigest()


# main installs a per-brain deps builder at startup so in-process hub tools use the server's own
# evidence and goal stores instead of building private copies.
_DEPS_PROVIDER: Optional[Callable] = None


def set_deps_provider(fn: Optional[Callable]) -> None:
    """Install the server's per-brain deps builder; None removes it again."""
    if fn is not None and not callable(fn):
        raise TypeError('deps provider must be callable')
    global _DEPS_PROVIDER
    _DEPS_PROVIDER = fn


def deps_for(brain_id: str) -> Optional['GoalDeps']:
    builder = _DEPS_PROVIDER
    return None if builder is None else _attempt(builder, brain_id)


SUBMIT_CODES = (
    'no_turn',
    'not_agent_turn',
    'invalid_content',
    'path_rejected',
    'too_large',
    'no_open_handoff',
    'path_not_in_scope',
    'ambiguous_handoff',
    'submission_conflict',
    'turn_closed',
    'grant_revoked',
    'scope_decided',
    'revision_changed',
    'agent_changed',
    'storage_error',
)


def _refusal(code: str, **extra) -> dict:
    return {'ok': False, 'code': code, **extra}


def _submission_receipt(reason_row: dict, replay: bool) -> dict:
    return dict(
        ok=True,
        submission_id=reason_row['id'],
        sha256=reason_row['sha256'],
        size=reason_row['size'],
        status=reason_row['status'],
        goal_id=reason_row['goal_id'],
        revision=reason_row['revision'],
        replay=replay,
    )


def _closed_binding_code(binding: dict) -> str:
    if binding['status'] == 'dead':
        return 'grant_revoked'
    # A draft binding closes because the owner already decided its scope: say that, not "turn closed".
    if binding.get('authority') == 'draft' and binding['status'] == 'closed':
        return 'scope_decided'
    return 'turn_closed'


def _store_draft(
    goal, binding: dict, sub_id: str, blob: bytes, digest: str, deps
) -> Optional[tuple]:
    """Write the draft file and its evidence outside the transaction. None on any storage failure."""
    draft = Path(goal.output_root) / 'submissions' / f'{sub_id}.md'
    try:
        draft.parent.mkdir(parents=True, exist_ok=True)
        staging = draft.with_name(f'.{draft.name}.tmp')
        staging.write_bytes(blob)
        os.replace(staging, draft)
        if _sha(draft.read_bytes()) != digest:
            return None
        evidence_id = ''
        if deps.evidence is not None:
            meta = {'goal_id': goal.id, 'revision': int(binding['revision']), 'kind': 'submission'}
            evidence_id = deps.evidence.put(
                goal, f'submission:{sub_id}', blob.decode('utf-8'), meta
            )
    except Exception:  # noqa: BLE001 - any write failure drops the draft
        return None
    return draft, evidence_id


def submit_deliverable(turn: Optional[dict], args: dict, deps: 'GoalDeps') -> dict:
    """The `naota_submit_deliverable` tool. The model gives only a path, the full text, an optional
    key and the handoff id the host returned; goal, agent and authority come from the turn identity.

    Fixed order: turn identity, path key, the turn's own bindings (any state), content, earlier
    receipt lookup (a replay returns the receipt with its current status, even `stale`), and only
    then the gate for a new submission. Draft file and evidence are written outside the
    transaction; ONE transaction re-checks authority and inserts. The receipt never echoes content:
    {ok, code?, submission_id, sha256, size, status, goal_id, replay}."""
    store, owner = deps.store, deps.principal
    ident = turn or {}
    agent = ident.get('agent') or {}
    session = str(ident.get('session_id') or '')
    row_id = int(ident.get('message_id') or 0)
    if not ident:
        return _refusal('no_turn')
    if not agent.get('key'):
        return _refusal('not_agent_turn')
    if not session or row_id <= 0:
        return _refusal('no_turn')
    given = args or {}
    content = given.get('content')
    if not isinstance(content, str) or not content.strip():
        return _refusal('invalid_content')
    slot = G.path_key(deps.brain_root, given.get('path'))
    if not slot:
        return _refusal('path_rejected')
    bindings = store.turn_bindings(
        owner, message_ref(session, row_id), agent['key'], int(agent.get('config_version') or 0)
    )
    wanted = str(given.get('handoff') or '').strip()
    if wanted:
        bindings = [b for b in bindings if b['id'] == wanted]
    if not bindings:
        return _refusal('no_open_handoff')
    on_target = [b for b in bindings if b['target'] == slot]
    if not on_target:
        return _refusal('path_not_in_scope')
    if len(on_target) > 1:
        choices = [
            dict(handoff=b['id'], goal_id=b['goal_id'], revision=b['revision']) for b in on_target
        ]
        return _refusal('ambiguous_handoff', handoffs=choices)
    binding = on_target[0]
    data, dash_count = _norm_bytes(content)
    if len(data) > PUBLISH_MAX_BYTES:
        return _refusal('too_large')
    digest = _sha(data)
    caller_key = str(given.get('submission_key') or '').strip()[:120]
    idem = f'{binding["id"]}:{caller_key or slot}'
    fingerprint = G.fingerprint(binding['id'], slot, digest, 'submit_tool')
    earlier = store.submission_by_idem(owner, binding['goal_id'], idem)
    if earlier is not None:
        if earlier['fingerprint'] != fingerprint:
            return _refusal('submission_conflict')
        return _submission_receipt(earlier, True)
    if binding['status'] != 'live':
        return _refusal(_closed_binding_code(binding))
    goal = store.get(owner, binding['goal_id'])
    if goal is None:
        return _refusal('no_open_handoff')
    sub_id = 'sub_' + secrets.token_hex(8)
    stored = _store_draft(goal, binding, sub_id, data, digest, deps)
    if stored is None:
        return _refusal('storage_error')
    draft, evidence_id = stored
    provider = str(ident.get('provider') or '')
    outcome = store.insert_submission(
        owner,
        binding['id'],
        sub_id=sub_id,
        key=slot,
        sha256=digest,
        size=len(data),
        draft_ref=str(draft),
        evidence_id=str(evidence_id or ''),
        idem=idem,
        fingerprint=fingerprint,
        source='submit_tool',
        engine={'provider': provider, **G.engine_caps(provider)},
        em_dash=dash_count,
    )
    state = outcome['status']
    if state in ('accepted', 'replay'):
        return _submission_receipt(outcome['submission'], state == 'replay')
    if state == 'conflict':
        return _refusal('submission_conflict')
    return _refusal(outcome.get('reason') or 'no_open_handoff')


def _deliverable_rel(goal: GoalRecord) -> str:
    for criterion in goal.criteria:
        if criterion.get('evaluator') != 'artifact_contract':
            continue
        path = (criterion.get('params') or {}).get('path')
        if path:
            return str(criterion['params']['path'])
    return ''


def prompt_input_hash(goal: GoalRecord, intent_text: str) -> str:
    """Fingerprint of everything about a revision that shapes its prompt: two revisions that would ask
    the model the same thing are no independent cases."""
    asked = [norm(intent_text), norm(goal.understanding)]
    asked += [sorted(norm(line) for line in lines) for lines in (goal.constraints, goal.assumptions)]
    asked.append([[norm(c.get('description')), c.get('evaluator'), c.get('params')] for c in goal.criteria])
    return _sha(json.dumps(asked, ensure_ascii=False, sort_keys=True).encode('utf-8'))


def _intent_text(store, principal, intent_id: str) -> str:
    """The owner's words behind one revision."""
    with store._reader() as c:
        row = c.execute(
            'SELECT text FROM intents WHERE id = ? AND brain_id = ?', (intent_id, principal.brain_id)
        ).fetchone()
    return row['text'] if row else ''


def _put_evidence(goal: GoalRecord, action_id: str, text: str, kind: str, deps: GoalDeps) -> Optional[str]:
    """Keep a text and link it to the goal; None when it could not be kept."""
    service = _units(deps).service
    try:
        kept = service.p.evidence.put(goal.id, action_id, text, {'kind': kind})
    except Exception as exc:  # noqa: BLE001
        print(f'[resonance evidence] {type(exc).__name__}: {exc}', file=sys.stderr)
        return None
    with deps.store._Tx(deps.store) as c:
        service.store.link_evidence(
            c, {'id': goal.id}, goal.revision, kept, kind, _sha(text.encode('utf-8')), action_id
        )
    return kept


def goal_block(goal_id: str, revision: int, report: str = '') -> str:
    return marker(goal_id, revision, report)


def _scope_lines(state, path) -> list:
    if state == 'granted':
        return [f'Phạm vi ghi: đã được cho phép với {path}.']
    if state == 'pending':
        return [
            'Phạm vi ghi: CHƯA được cho phép. Thẻ mục tiêu sẽ hỏi chủ dự án có cho ghi vào '
            f'{path} không. Nói đúng như vậy; đừng nói đã ghi hay sẽ tự ghi. Bản bạn nộp bây giờ '
            'chỉ được giữ làm nháp; chủ dự án bấm Cho phép thì Naota đăng đúng bản đó.'
        ]
    if state in ('revoked', 'denied', 'missing'):
        return ['Phạm vi ghi: không có quyền ghi lúc này (chủ dự án đã thu hồi hay chưa cho phép).']
    return []


def scope_note(store, principal, goal: GoalRecord, turn_ref: str) -> str:
    """A4: the write permission of this revision and the turn's handoff id, so the brain can submit the
    deliverable and tell the user the TRUTH. Words in the chat never grant permission: a new target
    always waits for the owner to press Allow on the card."""
    scope = store.scope_state(principal, goal.id)
    binding = store.turn_binding(principal, goal.id, goal.revision, turn_ref)
    path = _deliverable_rel(goal)
    lines = _scope_lines(scope.get('state'), path)
    if path and binding is not None and binding.get('status') == 'live':
        lines.append(
            f'Mã bàn giao của lượt này: handoff={binding["id"]}. Muốn nộp sản phẩm thì gọi '
            f'naota_submit_deliverable với path={path}, content là TOÀN VĂN, và handoff này. '
            'Không Write thẳng vào file đích.'
        )
    return '\n'.join(lines)


# ---------------------------------------------------------------------------------------------
# Teams: one agent makes, another agent reviews.
# Review runs only in background work, on the shared text-only engine (same model as the maker,
# different identity, instructions and data), against a SNAPSHOT of the accepted copy (re-hashed
# before a slot is reserved). The verdict is parsed fail-closed and only settles a goal while the
# whole pin set still matches. The reviewer cannot write, and cannot change criteria, grants or
# budgets. Agent tags play no part anywhere.
# ---------------------------------------------------------------------------------------------


class _SingleStoreCall:
    """A budget of exactly one model call that the store has already counted.

    `try_reserve` hands the call out once. `release` gives it back through `_refund`, and only when
    it had been handed out, so a refund can never happen twice."""

    max_calls = 1

    def __init__(self, store, principal, goal_id: str):
        self.store, self.principal, self.goal_id = store, principal, goal_id
        self.taken = False

    @property
    def remaining(self) -> int:
        return 1 - int(self.taken)

    def try_reserve(self) -> bool:
        granted, self.taken = not self.taken, True
        return granted

    def release(self) -> None:
        if self.taken:
            self.taken = False
            self._refund()

    def _refund(self) -> None:
        raise NotImplementedError


# Places where a .md file IS configuration or a capability Naota runs or loads into prompts
# (loops, agents, skills, workflows, plugins, memory, the Resonance switch, CLAUDE.md). A goal's
# deliverable may not create files there: that would widen its own rights. Case-insensitive.
_PUBLISH_DENY_TOP = frozenset(['naota', 'plugins', 'skills', 'agents', 'workflows', 'memory'])
_PUBLISH_DENY_NAMES = frozenset(['claude.md', 'agents.md', 'gemini.md', 'memory.md'])


def _publish_allowed(brain_root: str, target: Path) -> bool:
    try:
        pieces = [part.lower() for part in target.relative_to(Path(brain_root).resolve()).parts]
    except Exception:  # noqa: BLE001 - not under the brain
        return False
    if not pieces or any(part.startswith('.') for part in pieces):
        return False
    if pieces[0] in _PUBLISH_DENY_TOP:
        return False
    return pieces[-1] not in _PUBLISH_DENY_NAMES


_EM_DASH = _DASH


def _norm_bytes(body: str) -> tuple:
    """Bytes to publish for a text: long dashes become '-' (and are counted), UTF-8 encoded."""
    content = str(body or '')
    replaced = content.count(_EM_DASH)
    return content.replace(_EM_DASH, '-').encode('utf-8'), replaced


def _file_sha(target: Optional[Path]) -> Optional[str]:
    """Hash of the file's current bytes; None when absent, 'unreadable' when it cannot be read."""
    if target is None or not target.exists():
        return None
    try:
        data = target.read_bytes()
    except OSError:
        return 'unreadable'
    return _sha(data)


def _sub_read(submission: dict) -> tuple:
    """(bytes or None, reason) of a submission, re-read from its draft file and NORMALISED as at
    submit time. Reasons: '' (sha matches), 'draft_unreadable' (transient I/O: open file, share lock,
    permissions), 'draft_missing', 'draft_hash_mismatch' (other content or not UTF-8). Never returns
    bytes other than the sha the host recorded on receipt."""
    location = str((submission or {}).get('draft_ref') or '')
    if not location:
        return None, 'draft_missing'
    try:
        raw = Path(location).read_bytes()
    except FileNotFoundError:
        return None, 'draft_missing'
    except OSError:
        return None, 'draft_unreadable'
    try:
        data = _norm_bytes(raw.decode('utf-8'))[0]
    except UnicodeDecodeError:
        return None, 'draft_hash_mismatch'
    if _sha(data) != submission.get('sha256'):
        return None, 'draft_hash_mismatch'
    return data, ''


def _sub_bytes(submission: dict) -> Optional[bytes]:
    data, _why = _sub_read(submission)
    return data


def _tmp_of(target: Path, action_id: str) -> Path:
    return target.with_name('.%s.%s.tmp' % (target.name, action_id))


def _adopt_if_needed(submission: dict, deps: GoalDeps) -> str:
    """A chat submission, or a draft the owner approved, is adopted after publishing. Background
    outputs need nothing (the store sets adopted_at when publishing). A failure here keeps the
    duty alive: the `settle` schedule comes back until the adoption succeeds."""
    if submission.get('source') not in ('submit_tool', 'approved_draft'):
        return ''
    try:
        return deps.store.adopt_submission(deps.principal, submission['id'])
    except Exception as exc:  # noqa: BLE001
        print(f'[resonance adopt] {type(exc).__name__}: {exc}', file=sys.stderr)
        deps.store.ensure_settle(
            deps.principal, submission['goal_id'], deps.clock() + LEASE_EXTRA_S
        )
        return 'adopt_failed'


def _drop_quietly(where: Optional[Path]) -> None:
    if where is None:
        return
    try:
        where.unlink()
    except OSError:
        pass


def _candidate_guard_block(
    goal: GoalRecord, target: Path, blob: bytes, rel_path: str, digest: str, deps
) -> Optional[dict]:
    """Guards that read the very file about to be replaced are checked on the CANDIDATE bytes before
    writing. A candidate that would break a guard keeps the current valid copy; the submission stays
    `candidate` so it is re-judged later under the guards then in force."""
    for guard in goal.guards:
        if guard.get('evaluator') != 'artifact_contract':
            continue
        checked = dict(guard.get('params') or {})
        if _brain_file(deps.brain_root, checked.get('path')) != target:
            continue
        verdict, blocker = _check_text(blob.decode('utf-8'), checked)
        if verdict == 'met':
            continue
        deps.store.append_event(
            deps.principal,
            goal.id,
            'publish_blocked_by_guard',
            {
                'path': rel_path,
                'guard': guard.get('description'),
                'reason': blocker,
                'candidate_sha256': digest,
            },
            idempotency_key=f'publish_guard:{goal.revision}:{digest[:16]}',
            revision=goal.revision,
        )
        return {
            'status': 'guard_blocked',
            'guard_id': guard.get('id'),
            'guard': guard.get('description'),
            'reason': blocker,
        }
    return None


def host_publish(
    goal: GoalRecord, sub: dict, deps: GoalDeps, now: float, source_action: str = ''
) -> dict:
    """The ONLY path that moves the deliverable stamp (normal publish, same-content branch,
    republish, reconcile, background output, owner-approved draft). Four steps, no lock held while
    writing the file:

    1. Intent (transaction): binding may finish, `publish` grant on this target, pause, guard
       latch, baseline. Guards are checked on the submission bytes BEFORE the transaction. A target
       that already has the same hash is stamped inside that transaction.
    2. Write a temp file beside the target.
    3. Commit point (BEGIN IMMEDIATE, serialised with revocation): re-check the grant and re-read
       the target hash against the baseline.
    4. os.replace, re-read the hash, record the stamp (committed effects are not re-checked).

    Returns {'status': none | rejected | guard_blocked | same | conflict | stale | held | aborted |
    failed | succeeded | uncertain, ...}."""
    store, owner = deps.store, deps.principal
    target_rel = _deliverable_rel(goal)
    if sub is None or not target_rel:
        return {'status': 'none'}
    target = _brain_file(deps.brain_root, target_rel)
    slot = G.path_key(deps.brain_root, target_rel)
    if target is None or not slot:
        return _bad_deliverable(goal, deps, target_rel)
    if sub.get('path') != slot:
        return {'status': 'rejected'}
    data, problem = _sub_read(sub)
    if problem == 'draft_unreadable':
        # Before the commit point and the submission is valid: hold it and retry in code with a
        # growing gap; the work schedule waits meanwhile, no model call.
        store.hold_submission(owner, sub['id'], problem, now)
        return {'status': 'held', 'reason': problem}
    if data is None or len(data) > PUBLISH_MAX_BYTES:
        cause = problem or 'too_large'
        store.reject_submission(owner, sub['id'], cause)
        return {'status': 'rejected', 'reason': cause}
    digest = sub['sha256']
    blocked = _candidate_guard_block(goal, target, data, target_rel, digest, deps)
    if blocked is not None:
        return blocked
    intent_meta = {'source_action': str(source_action or ''), **_agent_intent(goal, deps)}
    intent = store.publish_intent(
        owner, sub['id'], target_rel, _file_sha(target), intent_meta, now=now
    )
    state = intent['status']
    if state == 'same':
        _adopt_if_needed(sub, deps)
        return {'status': 'same', 'sha256': digest}
    if state != 'intent':
        details = {k: v for k, v in intent.items() if k != 'status'}
        return {'status': state, **details}
    action_id = intent['action_id']
    staging = _tmp_of(target, action_id)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        staging.write_bytes(data)
    except Exception as exc:  # noqa: BLE001
        store.publish_abort(owner, action_id, 'write_failed')
        _drop_quietly(staging)
        return {'status': 'failed', 'reason': _short(exc)}
    committed = store.publish_commit(owner, action_id, lambda: _file_sha(target))
    if committed['status'] != 'committed':
        _drop_quietly(staging)
        return {'status': 'aborted', 'reason': committed.get('reason') or committed['status']}
    try:
        os.replace(staging, target)
    except OSError as exc:
        # Past the commit point but the file could not be swapped (open on Windows, say). Do NOT
        # call it a conflict: the action stays running and reconcile replaces the file from the
        # draft while the target still equals the baseline.
        return {
            'status': 'uncertain',
            'reason': 'replace_failed: ' + _short(exc),
            'action_id': action_id,
        }
    landed = _file_sha(target)
    finished = store.publish_finish(owner, action_id, landed)
    if finished['status'] == 'published':
        _adopt_if_needed(sub, deps)
        return {'status': 'succeeded', 'sha256': landed, 'action_id': action_id}
    shown = 'uncertain' if finished['status'] == 'conflict' else finished['status']
    return {'status': shown, 'sha256': landed, 'action_id': action_id}


def _rewrite_from_draft(target: Path, staging: Path, blob: bytes) -> bool:
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        staging.write_bytes(blob)
        os.replace(staging, target)
    except OSError:
        _drop_quietly(staging)
        return False
    return True


def _reconcile_publish(
    goal: GoalRecord, a: dict, deps: GoalDeps, now: Optional[float] = None
) -> str:
    """Reconcile an unfinished publish. Before the commit point: abort; the submission returns to
    `candidate` or `stale` per its pinned grant. After it (committed effects, no re-check): a target
    equal to the submission sha is stamped; a target still equal to the baseline is rewritten from
    the draft and stamped; a readable target that matches neither is a `conflict`.

    TEMPORARY read/write errors (open file, share lock) are not proof the target changed: keep the
    action running and schedule `publish_retry` with backoff. Returns the outcome to record."""
    store, owner = deps.store, deps.principal
    stamp = deps.clock() if now is None else now
    intent = a.get('intent') or {}
    receipt = a.get('receipt') or {}
    target = _brain_file(deps.brain_root, intent.get('path'))
    staging = None if target is None else _tmp_of(target, a['id'])
    _drop_quietly(staging)
    if target is None or not receipt.get('commit_at'):
        store.publish_abort(owner, a['id'], 'interrupted')
        return 'aborted'
    sub_id = str(intent.get('submission_id') or '')
    submission = store.submission(owner, sub_id) or {}
    on_disk = _file_sha(target)
    if on_disk == 'unreadable':
        store.publish_retry(owner, a['id'], stamp)
        return 'retry'
    if on_disk == intent.get('before') and on_disk != intent.get('sha256'):
        data, problem = _sub_read(submission) if submission else (None, 'draft_missing')
        if problem == 'draft_unreadable':
            store.publish_retry(owner, a['id'], stamp)
            return 'retry'
        if data is None:
            # The draft is really gone or wrong: never publish wrong bytes, never blame the target.
            store.reject_submission(owner, sub_id, problem)
            return problem
        if not _rewrite_from_draft(target, staging, data):
            store.publish_retry(owner, a['id'], stamp)
            return 'retry'
        on_disk = _file_sha(target)
        if on_disk == 'unreadable':
            store.publish_retry(owner, a['id'], stamp)
            return 'retry'
    finished = store.publish_finish(owner, a['id'], on_disk)
    if submission and finished['status'] == 'published':
        _adopt_if_needed(submission, deps)
    return finished['status']


def _settle_committed(goal: GoalRecord, deps: GoalDeps, now: float) -> int:
    """The `settle` schedule: ONLY completes or verifies publishes that passed the commit point,
    whatever the goal's state (paused, revoked, cancelled, finished). Opens no work turn, grants
    nothing, publishes no other candidate."""
    store, owner = deps.store, deps.principal
    handled = 0
    for action in store.committed_publishes(owner, goal.id):
        if float(action.get('lease_until') or 0) >= now:
            continue
        _reconcile_publish(goal, action, deps, now)
        handled += 1
    # Published copies whose adoption failed or was cut short: adopt exactly once, in any state.
    for submission in store.unadopted_published(owner, goal.id):
        if _adopt_if_needed(submission, deps) == 'adopted':
            handled += 1
    # Candidates held because their draft was temporarily unreadable: only re-read the draft here.
    # Readable: release the hold so the work schedule publishes it before grading. Still failing:
    # hold again with a doubled gap. No longer the copy to publish: release and let work decide.
    newest = None
    if goal.status == 'active' and not goal.paused:
        newest = store.latest_candidate(owner, goal.id, goal.revision)
    for submission in store.held_submissions(owner, goal.id):
        if newest is None or submission['id'] != newest['id']:
            store.release_hold(owner, submission['id'])
            continue
        if float(submission.get('hold_until') or 0) >= now:
            continue
        problem = _sub_read(submission)[1]
        if problem == 'draft_unreadable':
            store.hold_submission(owner, submission['id'], problem, now)
        elif problem:
            store.reject_submission(owner, submission['id'], problem)
        else:
            store.release_hold(owner, submission['id'])
        handled += 1
    store.settle_cleanup(owner, goal.id, now)
    return handled


def _bad_deliverable(goal: GoalRecord, deps: GoalDeps, rel_path: str) -> dict:
    deps.store.append_event(
        deps.principal,
        goal.id,
        'publish_rejected',
        {'path': rel_path, 'reason': 'đường dẫn hoặc loại file không nhận'},
        idempotency_key=f'publish_rejected:{goal.revision}:{rel_path}',
        revision=goal.revision,
    )
    return {'status': 'rejected'}


def _output_submission(
    goal: GoalRecord,
    deps: GoalDeps,
    action_id: str,
    content: str,
    output_ref: str,
    evidence_id: str,
) -> Optional[dict]:
    """Turn background output into a `background_text` submission BEFORE publishing. None when
    there is no deliverable path or the turn has no binding (goal without scope, older turn)."""
    target_rel = _deliverable_rel(goal)
    slot = G.path_key(deps.brain_root, target_rel) if target_rel else ''
    if not slot:
        return None
    data = _norm_bytes(content)[0]
    return deps.store.submission_from_output(
        deps.principal,
        action_id,
        key=slot,
        sha256=_sha(data),
        size=len(data),
        draft_ref=str(output_ref),
        evidence_id=str(evidence_id or ''),
    )


def _reconcile_legacy_publish(goal: GoalRecord, action: dict, deps: GoalDeps) -> None:
    store, owner = deps.store, deps.principal
    intent = action.get('intent') or {}
    target = _brain_file(deps.brain_root, intent.get('path'))
    landed = (
        target is not None
        and target.is_file()
        and _sha(target.read_bytes()) == intent.get('sha256')
    )
    payload = {'reconciled': True, 'path': intent.get('path')}
    if not landed:
        payload['error_code'] = 'interrupted'
    store.finish_action(owner, action['id'], 'succeeded' if landed else 'failed', payload)
    if landed:
        store.set_published(owner, goal.id, intent['path'], intent['sha256'], action['id'])


class _CancelledWith(asyncio.CancelledError):
    """A cancel arrived while a worker-thread phase was running, and that phase has FINISHED.
    `value` is the phase result; `error` the exception if it failed (then `value` is None). The
    caller cleans up (release the lock, refund unused calls, store the receipt or error) and lets
    the cancel go on: a phase error must never swallow the cancel."""

    def __init__(self, value, error: Optional[BaseException] = None):
        super().__init__()
        self.value, self.error = value, error


async def _thread_done(phase, *args) -> tuple:
    """Run a synchronous phase (SQLite, file I/O) on a worker thread (contextvars copied) and ALWAYS
    wait for it. A thread cannot stop mid-transaction, so even repeated cancels wait for the phase
    to end, leaving the caller able to clean up.

    Not cancelled: returns (result, False), or raises the phase's own exception.
    Cancelled: returns (result, True) on success; on failure raises _CancelledWith(None, error=exc)
    so the cancel keeps travelling with the error attached."""
    job = asyncio.ensure_future(asyncio.to_thread(phase, *args))
    interrupted = False
    while not job.done():
        try:
            await asyncio.shield(job)
        except asyncio.CancelledError:
            interrupted = True
        except BaseException:  # noqa: BLE001 - the phase's own error is read from the future below
            pass
    failure = job.exception()
    if failure is None:
        return job.result(), interrupted
    if interrupted:
        raise _CancelledWith(None, error=failure) from failure
    raise failure


def _phase_name(phase) -> str:
    return getattr(phase, '__name__', phase)


async def _cleanup(phase, *args) -> None:
    """Run a CLEANUP phase while a cancel or another error is already leaving: wait for it; its own
    error is only logged and never replaces what is leaving."""
    try:
        await _thread_done(phase, *args)
    except asyncio.CancelledError as stop:
        _log_carried(phase, stop)
    except Exception as exc:  # noqa: BLE001
        print(
            f'[resonance cleanup] {_phase_name(phase)}: {type(exc).__name__}: {exc}',
            file=sys.stderr,
        )


def _log_carried(phase, stop: BaseException) -> None:
    """A cancel carrying a phase error (`_CancelledWith.error`): log the error, the cancel goes on."""
    carried = getattr(stop, 'error', None)
    if carried is None:
        return
    print(
        f'[resonance cleanup] {_phase_name(phase)}: {type(carried).__name__}: {carried}',
        file=sys.stderr,
    )


async def _off_loop(phase, *args):
    """Like `_thread_done`, but a cancel raises `_CancelledWith(result)` once the phase is done."""
    result, interrupted = await _thread_done(phase, *args)
    if not interrupted:
        return result
    raise _CancelledWith(result)


def _lease_until(deps: GoalDeps, now: float) -> float:
    return now + float(deps.max_wall_s) + float(deps.wall_grace_s) + LEASE_EXTRA_S


def _subscription_reset(detail: str, now: float) -> float:
    try:
        import limit_glue

        limit = limit_glue.plan_limit(detail, now=now)
        return float(getattr(limit, 'reset_epoch', 0) or 0) if limit else 0.0
    except Exception:  # noqa: BLE001 - no learned limit
        return 0.0


# ---------------------------------------------------------------------------------------------
# Goal cards and feedback with a clear meaning.
# Two separate questions: "is the understanding right?" (goal_fit_*) and "does the deliverable
# meet the criteria?" (outcome_*). Confirming the understanding proves nothing about the
# deliverable; "Meets the request" closes ONLY the named human_confirmation criterion, for the
# deliverable as it is now, and never overrides objective checks or guards. Silence is unknown.
# Every answer is tied to a revision: an old card cannot confirm a new revision.
# ---------------------------------------------------------------------------------------------


def _approve_scope(store, owner, goal_id: str, body: dict, brain_root: str) -> dict:
    # Allow ONE specific request (CAS in the store). With a draft, publish exactly that draft, no model.
    approved = store.approve_scope(
        owner,
        goal_id,
        str(body.get('request_id') or ''),
        str(body.get('path') or ''),
        str(body.get('submission_id') or ''),
        str(body.get('sha256') or ''),
    )
    published = {}
    if approved.get('submission_id'):
        deps = store.units.deps(brain_root)
        submission = store.submission(owner, approved['submission_id'])
        current, _guards, blocker = _gate(goal_id, deps, time.time())
        if blocker or current is None:
            published = {'status': 'held', 'reason': blocker}
        else:
            published = host_publish(current, submission, deps, time.time())
        if published.get('status') not in ('succeeded', 'same'):
            # Not published yet (conflict, guard, pause): the submission stays `candidate` and the
            # next wake publishes it again without the model.
            store.add_reason_event(
                owner, goal_id, 'scope_granted', f'scope:{body.get("request_id")}'
            )
    return {
        'ok': True,
        'status': 'scope_approved',
        **approved,
        'publish': published.get('status') or '',
    }


def _scope_view(store, principal, goal: GoalRecord) -> dict:
    """The card's permission line: target, scope source, state; the pending request with its newest
    draft (id, sha, size, NEVER the content); counts of drafts waiting to publish and conflicts.
    Display only; the store is the authority."""
    scope = _attempt(store.scope_state, principal, goal.id, fallback=_FAILED)
    if scope is _FAILED:
        return {'state': 'unknown'}
    request = scope.get('request') or {}
    root = scope.get('root') or scope.get('last_root') or {}
    target_rel = _deliverable_rel(goal)
    asking = bool(request) and scope.get('state') == 'pending'

    def subs(limit: int, *statuses: str) -> list:
        return store.submissions(
            principal, goal.id, limit=limit, statuses=statuses, revision=goal.revision
        )

    draft = None
    if asking:
        newest = subs(1, 'awaiting_scope')
        if newest:
            draft = {
                'submission_id': newest[0]['id'],
                'sha256': newest[0]['sha256'],
                'size': newest[0]['size'],
            }
    queued = subs(20, 'candidate', 'publishing')
    clash = subs(1, 'conflict')
    shown_request = None
    if asking:
        shown_request = {
            'id': request.get('id'),
            'kind': request.get('kind'),
            'path': target_rel,
            'revision': request.get('revision'),
        }
    return {
        'state': scope.get('state') or 'none',
        'path': target_rel,
        'source': root.get('source') or '',
        'root_status': root.get('status') or '',
        'actions': list((scope.get('grant') or {}).get('actions') or []),
        'communicate': False,
        'request': shown_request,
        'draft': draft,
        'pending_publish': len(queued),
        'conflict': bool(clash),
    }


def _latest_review(store, principal, goal: GoalRecord) -> Optional[dict]:
    for row in store.reviews(principal, goal.id, revision=goal.revision, limit=10):
        if row['status'] not in ('done', 'failed'):
            continue
        if row.get('reason_code') in ('stale', 'review_mismatch'):
            continue
        return {
            'verdict': row['verdict'],
            'reason_code': row.get('reason_code') or '',
            'sha8': str(row.get('artifact_sha') or '')[:8],
            'criteria': row.get('criteria') or [],
            'fixes': row.get('fixes') or '',
            'at': row.get('finished_at'),
        }
    return None


def _team_view(store, principal, goal: GoalRecord) -> Optional[dict]:
    """The card's team line: who makes, who reviews (by durable key plus current slug), calls left
    per role, revision rounds, newest verdict of the revision (short hash of the copy). Display
    only; the store is the authority. No tags here."""
    if not hasattr(store, 'goal_team'):
        return None
    crew = _attempt(store.goal_team, principal, goal.id, fallback=_FAILED)
    if crew is _FAILED:
        return None
    if crew is None:
        legacy = bool(_attempt(store.team_legacy, principal, goal.id, fallback=False))
        return {'legacy': True} if legacy else None

    def member(key: str) -> dict:
        row = store.agent_by_key(principal.brain_id, key) or {}
        return {
            'agent_key': key,
            'slug': row.get('slug') or '',
            'status': row.get('status') or 'unknown',
            'enabled': bool(row.get('enabled')),
        }

    newest = _latest_review(store, principal, goal)
    return {
        'legacy': False,
        'status': crew['status'],
        'detached_by': str(crew.get('detached_by') or ''),
        'maker': member(crew['maker_agent_key']),
        'reviewer': member(crew['reviewer_agent_key']),
        'calls': crew.get('calls') or {},
        'max_rounds': int(crew['max_rounds']),
        'rounds_used': store.review_rounds(principal, goal.id, goal.revision),
        'latest': newest,
    }


# ---------------------------------------------------------------------------------------------
# One small improvement trial.
# Compares the current method (baseline) with ONE alternative (candidate) on the same cases, the
# same pinned yardstick and the same resources. The host keeps the criteria and expected answers
# and grades in code; a method never sees the answers or touches the grading. Each run is a fresh
# build from its own case only, written in the work area and never published into the brain (no
# repeated outside effect for the sake of comparison). Nothing calls this on a schedule: the
# scheduler only runs work turns (no trial just because the clock says so).
# ---------------------------------------------------------------------------------------------


def _trial_gate(goal: GoalRecord, deps: GoalDeps, now: float) -> tuple:
    """The trial's gate, the SAME execution conditions as advance: a latched guard never reopens by
    itself, then _gate (active, brain switch, pause, "not what I meant", tripped or unknown guard),
    then an unchanged revision. Checked before reserving, before each run and before applying.
    Returns (current goal, block reason); the reason is "goal_reframed" when the revision moved."""
    store, owner = deps.store, deps.principal
    if (store.run_state(owner, goal.id) or {}).get('block_reason') == 'guard':
        return store.get(owner, goal.id), 'guard đã nhảy; không tự mở lại'
    current, _guards, blocker = _gate(goal.id, deps, now)
    if blocker:
        return current, blocker
    if current.revision != goal.revision:
        return current, 'goal_reframed'
    # Conditions pass now, so stale observation flags (switch off, a withdrawn "not what I meant", an
    # unknown guard) no longer hold: sync them so the card and the apply transaction do not misread.
    # A guard latch stays.
    store.clear_transient_block(owner, goal.id)
    return current, ''


class _TrialCall(_SingleStoreCall):
    """The one call begin_experiment reserved; it goes back to the store when the model is not
    called (engine blocked, not ready)."""

    def _refund(self) -> None:
        self.store.release_trial_call(self.principal, self.goal_id)


def _case_expect(case_id: str, given: Any) -> dict:
    expect = dict(given or {})
    if expect.get('evaluator') == 'human_confirmation':
        return {
            'evaluator': 'human_confirmation',
            'description': str(expect.get('description') or '')[:300],
        }
    kept = {k: expect[k] for k in ('must_contain', 'min_chars') if k in expect}
    if not kept:
        raise GoalRejected(f'tình huống {case_id} chưa có cách chấm')
    return kept


def _trial_cases(spec: Any) -> list:
    """Validate a case set: 1 to TRIAL_CASES_MAX cases, unique ids, with both a tuning and a holdout
    split. `expect` is the host's part: must_contain/min_chars for host grading, or
    evaluator=human_confirmation when only the user can grade."""
    items = spec.get('cases') if isinstance(spec, dict) else None
    if not isinstance(items, list) or not 1 <= len(items) <= TRIAL_CASES_MAX:
        raise GoalRejected(f'cần 1 đến {TRIAL_CASES_MAX} tình huống')
    checked, ids = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise GoalRejected('tình huống phải là object')
        case_id = str(item.get('id') or '').strip()
        split = str(item.get('split') or '')
        valid = (
            case_id
            and case_id not in ids
            and split in TRIAL_SPLITS
            and str(item.get('input') or '').strip()
        )
        if not valid:
            raise GoalRejected('tình huống cần id duy nhất, split tuning/holdout và input')
        expect = _case_expect(case_id, item.get('expect'))
        ids.add(case_id)
        checked.append(
            {'id': case_id, 'split': split, 'input': str(item['input'])[:4000], 'expect': expect}
        )
    splits = {case['split'] for case in checked}
    if 'tuning' not in splits or 'holdout' not in splits:
        raise GoalRejected('cần ít nhất một tình huống tập thử và một tình huống giữ riêng')
    return checked


def _canon(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _grade(content: str, checks: list, answer: dict) -> tuple:
    """The host grades ONE output: every artifact_contract criterion of the goal (path dropped, a
    trial publishes nothing) plus the case's expected answer. The output's own claims are ignored."""
    outcomes = [_check_text(content, item['params']) for item in checks]
    outcomes.append(_check_text(content, answer))
    verdicts = {verdict for verdict, _note in outcomes}
    blocker = '; '.join(note for verdict, note in outcomes if verdict != 'met')[:300] or 'đạt'
    if verdicts == {'met'}:
        return 'met', blocker
    return ('not_met' if 'not_met' in verdicts else 'unknown'), blocker


def _trial_begin(
    goal: GoalRecord,
    exp_id: str,
    case: dict,
    arm: str,
    method_ref: str,
    deps: GoalDeps,
    pinned: Optional[dict] = None,
) -> dict:
    """Record the intent of ONE trial run, BEFORE the model call. `pin` is the agent key and version
    PINNED when the trial began; the store re-checks it in this transaction (AgentStateError when
    switched off or changed). If this raises, the model was SURELY not called for that run: the only
    boundary treated as "not run" when refunding."""
    now = deps.clock()
    intent = {'experiment_id': exp_id, 'case_id': case['id'], 'arm': arm, 'method': method_ref}
    intent.update(pinned or {})
    return deps.store.begin_action(
        deps.principal,
        goal.id,
        goal.revision,
        'trial',
        lease_until=_lease_until(deps, now),
        now=now,
        wake=False,
        intent=intent,
    )


def _trial_post(
    goal: GoalRecord,
    case: dict,
    method_ref: str,
    checks: list,
    rubric_hash: str,
    deps: GoalDeps,
    action: dict,
    receipt: 'TrialReceipt',
) -> dict:
    """After the engine call of one trial run, on a worker thread: read the output, store evidence,
    close the action, grade. A failure here happens when the model may have run, so the run counts."""
    store, owner = deps.store, deps.principal
    stored = receipt.to_dict()
    start = {'action_id': action['id'], 'method': method_ref, 'rubric_hash': rubric_hash}
    if receipt.status != 'succeeded':
        store.finish_action(owner, action['id'], receipt.status, stored)
        return dict(
            start,
            verdict='unknown',
            reason=f'lượt lỗi: {receipt.error_code or receipt.status}',
            error_code=receipt.error_code,
        )
    try:
        text = Path(receipt.output_ref).read_text(encoding='utf-8')
    except OSError:
        text = None
    evidence_id = (
        None if text is None else _put_evidence(goal, action['id'], text, 'trial_output', deps)
    )
    stored['evidence_ids'] = [evidence_id] if evidence_id else []
    store.finish_action(owner, action['id'], receipt.status, stored)
    if evidence_id is None:
        return dict(start, verdict='unknown', reason='không lưu được bằng chứng')
    verdict, blocker = _grade(text, checks, case['expect'])
    return dict(
        start,
        verdict=verdict,
        reason=blocker,
        evidence_id=evidence_id,
        output_sha256=receipt.output_sha256,
    )


def _count_usage(tally: dict, receipt: 'TrialReceipt') -> None:
    tally['calls'] += 1
    if not receipt.usage:
        tally['usage_unknown'] = True
        return
    for slot in ('tokens_in', 'tokens_out'):
        if receipt.usage.get(slot) is not None:
            tally[slot] = (tally.get(slot) or 0) + int(receipt.usage[slot])


@dataclass(frozen=True)
class TrialReceipt:
    """What the host saw of one trial round."""

    action_id: str
    status: str
    error_code: str = ''
    error_detail: str = ''
    usage: dict = field(default_factory=dict)
    engine: dict = field(default_factory=dict)
    output_ref: str = ''
    output_sha256: str = ''

    def to_dict(self) -> dict:
        return asdict(self)


def _trial_prompt(goal: GoalRecord, words: str, method_ref: str, deps: GoalDeps) -> str:
    """The prompt of one case: that revision's frame and only this case's words."""
    service = _units(deps).service
    with deps.store._reader() as c:
        live = service.store.load(c, goal.id)
        then = service.store.frame_at(c, goal.id, goal.revision)
        live.update(revision=goal.revision, frame=dict(then['frame'] if then else live['frame']))
        live['frame'].update(
            understanding=goal.understanding,
            criteria=list(goal.criteria),
            constraints=list(goal.constraints),
            assumptions=list(goal.assumptions),
        )
        return goal_prompt.compose(
            service.p, c, live, '', METHODS[method_ref]['addendum'], None, words=words
        )[0]


async def _trial_round(goal: GoalRecord, prompt: str, action_id: str, slot, deps: GoalDeps) -> TrialReceipt:
    """One text-only call on the round's own reserved call, its answer kept in the trial's folder."""
    service = _units(deps).service
    if not slot.try_reserve():
        return TrialReceipt(action_id, 'cancelled', 'budget_exhausted')
    answer = await service.ask(prompt)
    if not answer['touched']:
        slot.release()
    told = {'usage': {k: v for k, v in answer['usage'].items() if v is not None}, 'engine': answer['engine']}
    if answer['error']:
        return TrialReceipt(action_id, 'failed', answer['error'], answer['detail'], **told)
    room = {'output_root': goal.output_root}
    digest = await _off_loop(service.work.save, room, action_id, answer['text'])
    kept_at = str(Path(goal.output_root) / f'{action_id}.md')
    return TrialReceipt(action_id, 'succeeded', output_ref=kept_at, output_sha256=digest, **told)


async def _trial_run(
    goal: GoalRecord,
    exp_id: str,
    case: dict,
    arm: str,
    method_ref: str,
    checks: list,
    rubric_hash: str,
    deps: GoalDeps,
    counts: dict,
    action: dict,
    pgoal: Optional[GoalRecord] = None,
) -> dict:
    """One trial run after `_trial_begin` recorded the intent `act`. From here the model may have been
    called: later failures (evidence, receipt, grading) are NOT "not run". Only the engine call runs
    on the event loop; the rest runs on a worker thread and is always awaited, even on cancel."""
    slot = _TrialCall(deps.store, deps.principal, goal.id)
    # A fresh build per run: only this case as the user's words, no prior grade, no earlier copy. A
    # holdout case from an earlier revision builds its prompt from THAT revision's record (`pgoal`);
    # the action, budget and gate still belong to the trial on the current revision (`goal`).
    prompt = await _off_loop(_trial_prompt, pgoal or goal, case['input'], method_ref, deps)
    receipt = await _trial_round(goal, prompt, action['id'], slot, deps)
    if slot.taken:
        _count_usage(counts[arm], receipt)
    return await _off_loop(
        _trial_post, goal, case, method_ref, checks, rubric_hash, deps, action, receipt
    )


def _trial_verdict(rows: list) -> tuple:
    """A narrow verdict that favours the current method: the candidate DROPPING on any comparable
    case (baseline met, candidate not_met) is rejected/regression; any case still unknown on one side
    is inconclusive/unknown (unknown never wins); better on at least one tuning case and worse
    nowhere is eligible; anything else is rejected/no_improvement (a tie is not worth a switch)."""
    decided = ('met', 'not_met')
    pairs = [
        (row['split'], row['baseline']['verdict'], row['candidate']['verdict'])
        for row in rows
        if row['baseline']['verdict'] in decided and row['candidate']['verdict'] in decided
    ]
    if ('met', 'not_met') in {(old, new) for _split, old, new in pairs}:
        return 'rejected', 'regression'
    if len(pairs) < len(rows):
        return 'inconclusive', 'unknown'
    if ('tuning', 'not_met', 'met') in pairs:
        return 'eligible', 'improved'
    return 'rejected', 'no_improvement'


def _self_graded(items: list) -> list:
    return [case for case in items if case['expect'].get('evaluator') != 'human_confirmation']


async def compare_methods(
    goal_id: str, baseline_ref: str, candidate_ref: str, cases: dict, deps: GoalDeps
) -> dict:
    """Compare the current method with ONE alternative on a case set, then apply it when the evidence
    is sufficient.

    Returns a dict: experiment_id, created, verdict (inconclusive/rejected/eligible), reason, goal_id,
    revision, baseline_ref, candidate_ref, rubric_hash, cases_hash, results (per case, both sides),
    evidence_refs, usage (per side), scope, applied. Without enough exploration budget NO trial is
    created (created=False, reason=explore_budget) and no model is called. Invalid input raises
    GoalRejected.

    This public path attaches no lesson, so its behaviour is unchanged; a wake runs lesson trials
    through `_trial_step`, sharing `_compare_run` under the held turn lock."""
    store, owner = deps.store, deps.principal
    if store is None or owner is None:
        raise GoalRejected('thiếu kho hoặc principal')
    goal = store.get(owner, goal_id)
    if goal is None:
        raise GoalRejected('không có mục tiêu này trong brain')
    _compare_check(goal, baseline_ref, candidate_ref, deps)
    items = _trial_cases(cases)
    graded = _self_graded(items)
    if not graded:
        raise GoalRejected('không tình huống nào host tự chấm được')
    now = deps.clock()
    holder = secrets.token_hex(6)
    per_run = float(deps.max_wall_s) + float(deps.wall_grace_s)
    lease = now + 2 * len(graded) * per_run + LEASE_EXTRA_S
    if not await _off_loop(store.claim_lease, owner, goal.id, holder, lease, now):
        return dict(_compare_out(goal, baseline_ref, candidate_ref), reason='busy')
    try:
        return await _compare_run(goal, baseline_ref, candidate_ref, items, deps, now=now)
    finally:
        # Release the lock LAST, once every worker-thread phase of the trial is done (even mid-cancel).
        await _cleanup(store.release_lease, owner, goal.id, holder)


def _compare_check(goal: GoalRecord, baseline_ref: str, candidate_ref: str, deps: GoalDeps) -> None:
    if agent_gate(deps.store, deps.principal.brain_id, goal.agent_key)[1]:
        raise GoalRejected('trợ lý của mục tiêu chưa bật Auto')
    blocker = _trial_gate(goal, deps, deps.clock())[1]
    if blocker:
        raise GoalRejected(f'mục tiêu không chạy được lúc này: {blocker}')
    if baseline_ref not in METHODS or candidate_ref not in METHODS:
        raise GoalRejected('cách làm phải là một mục khai báo sẵn trong METHODS')
    if baseline_ref == candidate_ref:
        raise GoalRejected('ứng viên phải khác cách làm hiện tại (đúng một thay đổi)')
    if effective_method(goal) != baseline_ref:
        raise GoalRejected('baseline phải là cách làm mục tiêu đang dùng ở revision này')


def _compare_out(goal: GoalRecord, baseline_ref: str, candidate_ref: str) -> dict:
    return dict(
        experiment_id='',
        created=False,
        verdict='inconclusive',
        reason='',
        goal_id=goal.id,
        revision=goal.revision,
        baseline_ref=baseline_ref,
        candidate_ref=candidate_ref,
        rubric_hash='',
        cases_hash='',
        results=[],
        evidence_refs=[],
        usage={'baseline': {'calls': 0}, 'candidate': {'calls': 0}},
        scope={'goal_id': goal.id, 'revision': goal.revision, 'applies_to': 'this_goal'},
        applied=False,
    )


def _trial_stop(
    goal: GoalRecord, deps: GoalDeps, pinned: dict, lesson_id: Optional[str], exp_id: str = ''
) -> str:
    """The gate of ONE trial run, on a worker thread (store and guard-file reads): the same conditions
    as advance (user intervention, "not what I meant", guards, reframing), the pinned agent
    permission, the pinned `experiment` binding, and a lesson still `trialing` (an owner dismissal
    mid-trial stops it; the CAS in the closing transaction has the final word). Empty means go on."""
    store, owner = deps.store, deps.principal
    halt = _trial_gate(goal, deps, deps.clock())[1]
    if halt:
        return halt
    halt = agent_gate(store, owner.brain_id, pinned['agent_key'], pinned['agent_config_version'])[1]
    if halt:
        return halt
    if exp_id:
        # Each run re-checks the pinned `experiment` binding (a revoke mid-trial stops it).
        blocker = store.binding_block(owner, 'experiment', exp_id)
        if blocker:
            return f'grant_gate: {blocker}'
    if lesson_id:
        lesson = store.lesson(owner, lesson_id)
        if lesson is None or lesson['status'] != 'trialing':
            return f'lesson_{(lesson or {}).get("status") or "gone"}'
    return ''


def _trial_open(
    goal: GoalRecord,
    baseline_ref: str,
    candidate_ref: str,
    need: int,
    data: dict,
    deps: GoalDeps,
    now: float,
    pinned: dict,
    lesson_id: Optional[str],
    wake_reasons: Optional[list],
) -> Optional[str]:
    """The trial's reservation transaction, on a worker thread. ONLY the transaction: an error here
    means nothing was committed. The work folder is made in a separate step AFTER the commit
    (`_trial_dir`), so a file-system error is never misread as "trial not created"."""
    explore_cap = int(goal.budget_calls * EXPLORE_SHARE)
    return deps.store.begin_experiment(
        deps.principal,
        goal.id,
        goal.revision,
        baseline_ref,
        candidate_ref,
        need,
        explore_cap,
        data,
        now=now,
        agent=pinned,
        lesson_id=lesson_id,
        wake_reasons=wake_reasons,
    )


def _trial_dir(goal: GoalRecord, exp_id: str) -> None:
    Path(goal.output_root, 'trials', exp_id).mkdir(parents=True, exist_ok=True)


def _trial_not_run(deps: GoalDeps, action: dict) -> None:
    """Cancelled AFTER recording a trial run's intent but BEFORE the engine call: close the action as
    `cancelled/not_run` so reconcile refunds exactly that run."""
    receipt = {
        'action_id': action['id'],
        'status': 'cancelled',
        'error_code': 'not_run',
        'error_detail': 'lần thức bị huỷ trước khi gọi model; lượt được hoàn khi đối soát phép thử',
    }
    deps.store.finish_action(deps.principal, action['id'], 'cancelled', receipt)


def _pinned_rubric(goal: GoalRecord) -> list:
    rubric = []
    for crit in goal.criteria:
        if crit.get('evaluator') != 'artifact_contract':
            continue
        checked = dict(crit.get('params') or {})
        rubric.append(
            {
                'id': crit.get('id'),
                'params': {k: v for k, v in checked.items() if k in ('min_chars', 'must_contain')},
            }
        )
    return rubric


_OPEN_ERRORS = {'AgentStateError': 'agent_gate', 'GrantError': 'grant_gate'}


def _stop_reason(stop: str) -> str:
    if stop == 'goal_reframed':
        return 'goal_reframed'
    if stop.startswith('lesson_'):
        return 'lesson_dismissed'
    return 'stopped'


async def _run_case_arm(wake: dict, case: dict, arm: str, method_ref: str, reason_row: dict) -> str:
    """One arm of one case. Returns a stop reason ('' to go on); the arm's result lands in `row`."""
    deps, trial_goal, exp, pin = wake['deps'], wake['trial_goal'], wake['exp'], wake['pin']
    # The same gate as advance BEFORE EACH run: a user intervention, "not what I meant", a guard or a
    # reframing takes effect mid-trial.
    halt = await _off_loop(_trial_stop, wake['goal'], deps, pin, wake['lesson_id'], exp)
    if halt:
        return halt
    try:
        action = await _off_loop(_trial_begin, trial_goal, exp, case, arm, method_ref, deps, pin)
    except _CancelledWith as cut:
        if isinstance(cut.value, dict):
            await _cleanup(_trial_not_run, deps, cut.value)
        raise
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        # The store refused to RECORD the intent (agent permission changed, or storage failed): the
        # transaction rolled back and the model was NOT called, so the run is not `started` and
        # finish_experiment refunds it.
        if type(exc).__name__ in ('AgentStateError', 'GrantError'):
            return f'agent_gate: {_short(exc)}'
        return f'storage_error_before_call: {type(exc).__name__}: {_short(exc)}'
    wake['started'] += 1  # counted from here: the model may have been called
    try:
        reason_row[arm] = await _trial_run(
            trial_goal,
            exp,
            case,
            arm,
            method_ref,
            wake['rubric'],
            wake['rubric_hash'],
            deps,
            wake['usage'],
            action,
            pgoal=wake['case_goals'].get(case['id']),
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        # Failure AFTER the model may have run (evidence, receipt, grading): the run stays counted,
        # no refund; the trial stops without a verdict. An unfinished action is settled by _reconcile.
        reason_row[arm] = {
            'action_id': action['id'],
            'verdict': 'unknown',
            'rubric_hash': wake['rubric_hash'],
            'reason': f'lỗi sau lượt gọi: {type(exc).__name__}',
        }
        return f'storage_error_after_call: {type(exc).__name__}: {_short(exc)}'
    return ''


async def _compare_run(
    goal: GoalRecord,
    baseline_ref: str,
    candidate_ref: str,
    items: list,
    deps: GoalDeps,
    *,
    now: float,
    lesson_id: Optional[str] = None,
    wake_reasons: Optional[list] = None,
    case_goals: Optional[dict] = None,
    case_meta: Optional[dict] = None,
) -> dict:
    """The trial body, run while the caller ALREADY holds the goal's turn lock. `lesson_id` ties a
    lesson (CAS in both the reserve and close transactions, holding one product turn); `case_goals`
    are the revision records used to build each historical case's prompt; `case_meta` is the input
    hash and record pinned into the payload.

    Every step touching the store or files (reserve, per-run gate, intent, post-call phase, closing)
    runs on a worker thread through `_off_loop`, always awaited even on cancel; only the engine call
    runs on the event loop. The caller releases the lock after this returns or raises, i.e. after
    every worker phase has finished."""
    store, owner = deps.store, deps.principal
    # Pin the yardstick BEFORE running: this revision's automatic criteria plus the cases' answers.
    rubric = _pinned_rubric(goal)
    pinned = {
        'goal_id': goal.id,
        'revision': goal.revision,
        'rubric': rubric,
        'expect': [[case['id'], case['split'], case['expect']] for case in items],
    }
    rubric_hash = _sha(_canon(pinned).encode('utf-8'))
    cases_hash = _sha(_canon(items).encode('utf-8'))
    graded = _self_graded(items)
    if not graded:
        raise GoalRejected('không tình huống nào host tự chấm được')
    need = 2 * len(graded)
    result = dict(
        _compare_out(goal, baseline_ref, candidate_ref),
        rubric_hash=rubric_hash,
        cases_hash=cases_hash,
    )
    # PIN the agent key and version for the whole trial: every run, and the apply step, must still
    # match it; off-then-on mid-trial is a new version, so the trial stops and refunds the rest.
    # Reading the agent registry is I/O too, so it runs on a worker thread; the pinned version is
    # re-checked inside the reservation transaction and at every run's gate.
    pin = await _off_loop(_agent_intent, goal, deps)
    payload = {
        'rubric_hash': rubric_hash,
        'cases_hash': cases_hash,
        'case_ids': [case['id'] for case in items],
    }
    if case_meta:
        payload['cases_meta'] = case_meta
    try:
        exp = await _off_loop(
            _trial_open,
            goal,
            baseline_ref,
            candidate_ref,
            need,
            payload,
            deps,
            now,
            pin,
            lesson_id,
            wake_reasons,
        )
    except asyncio.CancelledError:
        # The trial may already be reserved (committed): leave it `running`; the wake's recovery timer
        # closes it (interrupted, refunding runs without an intent) once the lock is released.
        raise
    except Exception as exc:  # noqa: BLE001
        # A failing reservation rolled back: NO trial, no calls held. Tell an agent permission change
        # right before the transaction apart from a storage failure, so the record says why.
        return dict(
            result,
            reason=_OPEN_ERRORS.get(type(exc).__name__, 'storage_error'),
            stop_detail=f'{type(exc).__name__}: {_short(exc)}',
        )
    if exp is None:
        return dict(result, reason='budget' if lesson_id else 'explore_budget')
    result.update(experiment_id=exp, created=True)
    ctx = {
        'goal': goal,
        'trial_goal': dataclasses_replace(
            goal, output_root=str(Path(goal.output_root) / 'trials' / exp)
        ),
        'deps': deps,
        'exp': exp,
        'pin': pin,
        'lesson_id': lesson_id,
        'rubric': rubric,
        'rubric_hash': rubric_hash,
        'usage': result['usage'],
        'case_goals': case_goals or {},
        'started': 0,
    }
    results, halt = [], ''
    try:
        await _off_loop(_trial_dir, goal, exp)
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        # File-system failure AFTER the reservation committed: the trial EXISTS. Run nothing, close it
        # `inconclusive` below and refund every held run (none reached the engine). If closing fails
        # too, the trial stays `running` and the wake's recovery timer closes it later.
        halt = f'storage_error_after_commit: {type(exc).__name__}: {_short(exc)}'
    if not halt:
        for case in items:
            row = {'case_id': case['id'], 'split': case['split']}
            if case['expect'].get('evaluator') == 'human_confirmation':
                skipped = {
                    'verdict': 'unknown',
                    'reason': 'chỉ người dùng chấm được; phép thử không tự chấm',
                    'skipped': True,
                    'rubric_hash': rubric_hash,
                }
                results.append(dict(row, baseline=dict(skipped), candidate=dict(skipped)))
                continue
            for arm, ref in (('baseline', baseline_ref), ('candidate', candidate_ref)):
                halt = await _run_case_arm(ctx, case, arm, ref, row)
                if halt:
                    break
            if halt:
                if 'baseline' in row:
                    row.setdefault(
                        'candidate',
                        {
                            'verdict': 'unknown',
                            'reason': 'không chạy: phép thử đã dừng',
                            'rubric_hash': rubric_hash,
                        },
                    )
                    results.append(row)
                break
            results.append(row)
    if not halt:
        # The last run may have finished AFTER a stop order: re-check every run condition right before
        # concluding and applying. The SQLite part (lesson state included) is checked once more inside
        # the method-switch transaction.
        halt = await _off_loop(_trial_stop, goal, deps, pin, lesson_id, exp)
    if halt:
        verdict, reason = 'inconclusive', _stop_reason(halt)
        result['stop_detail'] = halt
    else:
        verdict, reason = _trial_verdict(results)
    refs = [
        row[side]['evidence_id']
        for row in results
        for side in ('baseline', 'candidate')
        if row[side].get('evidence_id')
    ]
    record = {
        'results': results,
        'usage': result['usage'],
        'evidence_refs': refs,
        'scope': result['scope'],
    }
    if halt:
        record['stop_detail'] = halt
    closed = await _off_loop(
        store.finish_experiment,
        owner,
        exp,
        verdict,
        reason,
        record,
        need - ctx['started'],
        verdict == 'eligible',
    )
    result.update(
        verdict=closed['verdict'],
        reason=closed['reason'],
        results=results,
        evidence_refs=refs,
        applied=bool(closed['applied']),
    )
    if closed.get('detail'):
        result['stop_detail'] = closed['detail']
    return result


# ---------------------------------------------------------------------------------------------
# Method lane: changing the method when the objective checks stall.
# An objective stall opens a proposal; the trial only runs with a valid holdout case and budget
# for the full cycle (the trial, one held product turn, a reserve call). The trial's evidence
# rules are never relaxed and no fake case is ever built.
# ---------------------------------------------------------------------------------------------

_HOST_KEYS = ('min_chars', 'must_contain')


def _host_criteria(crits) -> list:
    """The host-graded criteria, normalised to compare two revisions (ids, descriptions and paths
    ignored)."""
    shapes = []
    for crit in crits or ():
        if crit.get('evaluator') == 'artifact_contract':
            checked = dict(crit.get('params') or {})
            shapes.append(_canon({k: checked[k] for k in _HOST_KEYS if k in checked}))
    shapes.sort()
    return shapes


def _checkable(crits) -> list:
    picked = []
    for crit in crits or ():
        if crit.get('evaluator') != 'artifact_contract':
            continue
        checked = crit.get('params') or {}
        if any(slot in checked for slot in _HOST_KEYS):
            picked.append(crit)
    return picked


def _frame_hash(framed: dict) -> str:
    return _sha(_canon(framed).encode('utf-8'))


def host_trial_cases(g: GoalRecord, deps: GoalDeps) -> dict:
    """A case set the host builds from the goal's own record: the tuning case is the current
    revision; the holdout is the nearest earlier revision (within `M_HOLDOUT_SCAN`) with the same
    host-graded criteria AND a truly different prompt input (`prompt_input_hash`). Historical
    revisions only build prompts. Returns {items, case_goals, meta} or {skip: reason}."""
    store, owner = deps.store, deps.principal
    gradable = _checkable(g.criteria)
    if not gradable:
        return {'skip': 'untestable'}
    checked = dict(gradable[0].get('params') or {})
    expect = {k: checked[k] for k in ('must_contain', 'min_chars') if k in checked}
    yardstick = _host_criteria(g.criteria)
    tuning_text = _intent_text(store, owner, g.intent_id)
    tuning_hash = prompt_input_hash(g, tuning_text)
    current = store.revision_record(owner, g.id, g.revision) or {}
    tuning_id = f'rev{g.revision}'
    meta = {
        tuning_id: {
            'revision': g.revision,
            'prompt_input_hash': tuning_hash,
            'frame_hash': _frame_hash(current.get('frame') or {}),
        }
    }
    depth = int(L.POLICY['M_HOLDOUT_SCAN'])
    for rev_no in range(g.revision - 1, max(0, g.revision - 1 - depth), -1):
        record = store.revision_record(owner, g.id, rev_no)
        if not record:
            continue
        frame = record['frame'] or {}
        past = dataclasses_replace(
            g,
            understanding=str(frame.get('understanding') or ''),
            criteria=tuple(frame.get('criteria') or ()),
            constraints=tuple(frame.get('constraints') or ()),
            assumptions=tuple(frame.get('assumptions') or ()),
        )
        if _host_criteria(past.criteria) != yardstick:
            continue
        past_text = _intent_text(store, owner, record['intent_id'])
        past_hash = prompt_input_hash(past, past_text)
        if past_hash == tuning_hash or not past_text.strip():
            continue
        holdout_id = f'rev{rev_no}'
        meta[holdout_id] = {
            'revision': rev_no,
            'prompt_input_hash': past_hash,
            'frame_hash': _frame_hash(frame),
        }
        cases = [
            {'id': tuning_id, 'split': 'tuning', 'input': tuning_text, 'expect': expect},
            {'id': holdout_id, 'split': 'holdout', 'input': past_text, 'expect': expect},
        ]
        return {'items': {'cases': cases}, 'case_goals': {holdout_id: past}, 'meta': meta}
    return {'skip': 'no_holdout'}


def _full_cycle(goal: GoalRecord, case_count: int) -> tuple:
    return L.full_cycle(
        goal.budget_calls,
        goal.calls_used,
        goal.explore_used,
        L.trial_cost(case_count),
        int(goal.budget_calls * EXPLORE_SHARE),
        RESERVED_ROUNDS,
    )


def _method_proposal(
    goal: GoalRecord, chain: Any, deps: GoalDeps
) -> Optional[dict]:
    """A method-lane proposal on an objective stall, written in the same transaction as
    `waiting/stalled`. `trial_pending` when every condition holds; `skipped` with a reason
    (untestable, budget, no_holdout) so the user sees why not; None with no candidate, when this
    pair was already tried on this revision, or when the goal belongs to no assistant."""
    if not goal.agent_key:
        return None
    current = effective_method(goal)
    candidate = L.method_candidate(current)
    if not candidate:
        return None
    for past in deps.store.experiments(deps.principal, goal.id):
        same_pair = past['baseline_ref'] == current and past['candidate_ref'] == candidate
        if same_pair and int(past['revision']) == goal.revision:
            return None
    proposal = {
        'from_value': current,
        'to_value': candidate,
        'evidence': {
            'stall': {'best': chain.best, 'stall': chain.stall} if chain else {},
            'calls_used': goal.calls_used,
            'budget_calls': goal.budget_calls,
        },
    }

    def skipped(why: str) -> dict:
        return dict(proposal, status='skipped', status_reason=why)

    if not _checkable(goal.criteria):
        return skipped('untestable')
    affordable, why = _full_cycle(goal, 1 + int(L.POLICY['M_HOLDOUT_MAX']))
    if not affordable:
        return skipped(why)
    cases = host_trial_cases(goal, deps)
    if cases.get('skip'):
        return skipped(cases['skip'])
    proposal['evidence']['cases'] = cases['meta']
    return dict(proposal, status='trial_pending', status_reason='stalled')


def _trial_ready(goal: GoalRecord, reason_row: dict, deps: GoalDeps) -> tuple:
    """Whether a `method_trial` reason can run now: the lesson still awaits a trial for this goal and
    revision, the effective method is still the baseline, a holdout case exists, the full cycle is
    affordable. Returns (ok, reason, trial data)."""
    source = str(reason_row.get('source_ref') or '')
    lesson_id = source.split(':', 1)[1] if source.startswith('lesson:') else ''
    lesson = deps.store.lesson(deps.principal, lesson_id) if lesson_id else None
    if (
        lesson is None
        or lesson['status'] != 'trial_pending'
        or lesson['goal_id'] != goal.id
        or int(lesson['revision']) != goal.revision
    ):
        return False, 'gone', None
    if effective_method(goal) != lesson['from_value']:
        return False, 'method_changed', None
    cases = host_trial_cases(goal, deps)
    if cases.get('skip'):
        return False, cases['skip'], None
    affordable, blocker = _full_cycle(goal, len(cases['items']['cases']))
    if not affordable:
        return False, blocker, None
    trial = {
        'lesson_id': lesson_id,
        'cases': cases,
        'from': lesson['from_value'],
        'to': lesson['to_value'],
        'ids': [int(reason_row['id'])],
    }
    return True, '', trial


def _trial_open_running(store, principal, goal_id: str) -> bool:
    """Whether the goal still has a `running` trial; if so the recovery timer must stay to close it."""
    return any(exp['status'] == 'running' for exp in store.experiments(principal, goal_id))


async def _trial_step(wake: Any, deps: GoalDeps, now: float) -> Assessment:
    """A wake that decided `trial`: run the trial body under the wake's turn lock (extended to fit
    the runs). The `method_trial` reason is served inside the trial's reservation transaction; when
    no trial can be created the reason is settled with the precise cause (lesson `skipped`)."""
    store, owner = deps.store, deps.principal
    goal, plan = wake.goal, wake.trial or {}
    items = _trial_cases(plan['cases']['items'])
    runs = L.trial_cost(len(_self_graded(items)))
    until = now + runs * (float(deps.max_wall_s) + float(deps.wall_grace_s)) + LEASE_EXTRA_S
    await _off_loop(store.extend_lease, owner, goal.id, wake.owner, until)
    # If the process dies mid-trial, a code-only wake must come after the lock expires so reconcile
    # closes the unfinished trial and returns the held call. `trial_recovery` has its OWN duty
    # (`trial`), so it never replaces a pending check, and only this timer is settled when done.
    recovery = await _off_loop(
        store.add_timer, owner, goal.id, 'trial_recovery', until + 1, now, goal.revision
    )
    result = await _compare_run(
        goal,
        plan['from'],
        plan['to'],
        items,
        deps,
        now=now,
        lesson_id=plan['lesson_id'],
        wake_reasons=plan['ids'],
        case_goals=plan['cases']['case_goals'],
        case_meta=plan['cases']['meta'],
    )
    usage = result.get('usage') or {}
    calls = sum(
        int((usage.get(side) or {}).get('calls') or 0) for side in ('baseline', 'candidate')
    )
    created = bool(result.get('created'))
    wake.log.update(
        decision='trial',
        model_calls=calls,
        served=list(plan['ids']) if created else [],
        action_id=result.get('experiment_id') or '',
        why=f'phép thử cách làm: {result.get("verdict")}/{result.get("reason")}',
    )
    if not created:
        await _off_loop(
            store.serve_reasons,
            owner,
            goal.id,
            plan['ids'],
            'trial_' + str(result.get('reason') or 'budget'),
            now,
        )
    # The trial is closed: only ITS recovery timer is moot (settled by id). Unblock timers the gate
    # wrote during the trial stay. The physical schedule follows the pending reasons.
    if recovery and not await _off_loop(_trial_open_running, store, owner, goal.id):
        await _off_loop(store.serve_reasons, owner, goal.id, [recovery], 'trial_done', now)
    await _off_loop(store.recompute_wake, owner, goal.id)
    summary = (
        f'phép thử cách làm {plan["to"]}: {result.get("verdict")} '
        f'({result.get("reason")}), áp dụng: {bool(result.get("applied"))}'
    )
    return Assessment(goal.id, goal.revision, 'unknown', rationale=summary, evaluated_at=now)


def _method_label(method_ref: str) -> tuple:
    style = METHODS.get(str(method_ref or '')) or METHODS[DEFAULT_METHOD]
    return style['label_vi'], style['label_en']


_RESULT_VI = {'met': 'đạt', 'not_met': 'chưa đạt'}
_RESULT_EN = {'met': 'met', 'not_met': 'not met'}


def _method_changed_text(goal: GoalRecord, data: dict, title: str) -> str:
    """The mandatory `goal.method_changed` notice: the method tried, per-case results, the scope, the
    call count, the product turn's result or why it was not redone, and the way back."""
    to_vi, to_en = _method_label(data.get('to'))
    rows = data.get('cases') or []
    cases_vi = '; '.join(
        f'{c.get("case_id")}: cách cũ {_RESULT_VI.get(c.get("baseline"), "chưa rõ")}, '
        f'cách mới {_RESULT_VI.get(c.get("candidate"), "chưa rõ")}'
        for c in rows
    )
    cases_en = '; '.join(
        f'{c.get("case_id")}: old method {_RESULT_EN.get(c.get("baseline"), "unknown")}, '
        f'new method {_RESULT_EN.get(c.get("candidate"), "unknown")}'
        for c in rows
    )
    calls = int(data.get('trial_calls') or 0)
    if data.get('result') == 'done':
        met, total = int(data.get('met') or 0), int(data.get('total') or 0)
        passed = data.get('verdict') == 'met'
        redo_vi = f'Đã làm lại sản phẩm bằng cách mới: {"đạt" if passed else "chưa đạt"} ({met}/{total} tiêu chí).'
        redo_en = (
            f'Naota redid the deliverable with the new method: {"met" if passed else "not met"} '
            f'({met}/{total} criteria).'
        )
        calls += 1
    else:
        redo_vi = f'Chưa làm lại sản phẩm ({data.get("reason") or "không còn cần"}).'
        redo_en = f'The deliverable was not redone ({data.get("reason") or "no longer needed"}).'
    return _t(
        f'Naota đã thử cách làm "{to_vi}" cho {title} khi bế tắc. Kết quả thử: {cases_vi}. '
        f'Cách này chỉ áp dụng cho cách hiểu hiện tại. {redo_vi} Tổng {calls} lượt gọi model. '
        'Muốn bỏ thì bấm Quay lại cách cũ trên thẻ.',
        f'Naota tried the method "{to_en}" for {title} after it got stuck. Trial: {cases_en}. '
        f'It applies only to the current understanding. {redo_en} {calls} model calls in total. '
        'Use Revert method on the card to undo.',
    )


def _learning_view(store, principal, goal: GoalRecord) -> Optional[dict]:
    """The card's `learning` block: the newest method-lane lesson of the current revision and its
    held call."""
    if not hasattr(store, 'method_lessons'):
        return None
    lessons = store.method_lessons(principal, goal.id, goal.revision)
    if not lessons:
        return None
    lesson = lessons[-1]
    holds = [h for h in store.holds(principal, goal.id) if h.get('lesson_id') == lesson['id']]
    return {
        'lesson_id': lesson['id'],
        'status': lesson['status'],
        'reason': lesson['status_reason'],
        'from': lesson['from_value'],
        'to': lesson['to_value'],
        'to_label': _t(*_method_label(lesson['to_value'])),
        'experiment_id': lesson['experiment_id'],
        'updated_at': lesson['updated_at'],
        'hold': holds[-1]['status'] if holds else None,
    }
