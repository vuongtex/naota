"""Workflows run as a checkpointed graph, so a task that crashed carries on from where it was.

The previous runner could already pass each prompt's output into the next one. It had no memory,
though: if the process died, the Kanban task began again at step one, even when an earlier step
had already done something in the outside world. This module reuses that engine, its prompts and
its dashboard events, and saves the state after each batch of nodes.

Rules that hold without exception:

* A node the saved state lists as COMPLETED keeps its output and is never run a second time.
  For writing nodes a mistake here means the outside action happens twice.
* A write node (or a `wait_user` node) never runs unattended. A background run has nobody to
  ask, so it stops in WAITING_USER and leaves the decision to the owner.
* A nested workflow call has to name the exact revision it expects. Without that pin a resume
  might quietly execute a different child graph."""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import time
from dataclasses import dataclass, field
from hashlib import sha256
from collections.abc import Awaitable, Callable
from typing import Any

# Observe runtime for each node, the vault cipher for saved state, and the graph model itself.
import context_runtime, secrets_store, workflow_graph
from workflow_graph import WorkflowGraph, WorkflowNode

WORKFLOW_POLICY_VERSION = 'workflow-graph-canary-v1'
STATE_SCHEMA_VERSION = 'workflow-state-v1'

# Executes a prompt node: receives the node and its rendered prompt, returns a result dict.
NodeExecutor = Callable[[WorkflowNode, str], Awaitable[dict]]
# Executes a capability node; the bool tells whether the owner approved this very node.
CapabilityRunner = Callable[[WorkflowNode, bool], Awaitable[dict]]
GraphLoader = Callable[[str], WorkflowGraph | None]

# Alphabet of approval codes. 0/O and 1/I are missing so a code spoken aloud is not misheard.
_CODE_LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
_CODE_LENGTH = 6
_CANONICAL_JSON = {'ensure_ascii': False, 'sort_keys': True, 'separators': (',', ':')}


def _as_int(raw: Any, fallback: int) -> int:
    """int() that never raises; whatever cannot be parsed turns into the fallback."""
    with contextlib.suppress(TypeError, ValueError, OverflowError):
        return int(raw)
    return int(fallback)


def _clamp(value, low, high):
    return max(low, min(value, high))


def _digest(value: Any) -> str:
    text = json.dumps(value, default=str, **_CANONICAL_JSON)
    return sha256(text.encode('utf-8', errors='replace')).hexdigest()


def _pending_code(task_id: str, node: WorkflowNode) -> str:
    """The approval code, computed from the task, the node and the node's arguments.

    Because it is computed rather than random, the same intent yields the same code after a
    restart, and an approval for one node cannot be reused on a different one."""
    seed = dict(
        arguments=node.arguments,
        capability=node.capability_name or node.capability_id,
        node=node.id,
        task=str(task_id or ''),
    )
    remaining = int(_digest(seed)[:16], 16)
    letters = ''
    for _ in range(_CODE_LENGTH):
        remaining, index = divmod(remaining, len(_CODE_LETTERS))
        letters += _CODE_LETTERS[index]
    return letters


def _trace_task(trace) -> str:
    return getattr(trace, 'task_id', '')


def _node_error(code: str) -> dict:
    """The report of a single node run that produced no result."""
    return {'status': 'FAILED', 'output': '', 'error': code}


def _early_failure(reason: str, task_id: str) -> WorkflowRunResult:
    return WorkflowRunResult('FAILED', stop_reason=reason, task_id=task_id)


def _still_waiting(output: str, reason: str, task_id: str, node_id: str) -> WorkflowRunResult:
    return WorkflowRunResult('WAITING_USER', output, reason, task_id, pending_node_id=node_id)


def _failed_entry(error: str) -> dict:
    return {'status': 'FAILED', 'output': '', 'error': error, 'attempts': 0, 'verified': None}


def _pending_entry() -> dict:
    return {'status': 'PENDING', 'output': '', 'attempts': 0, 'verified': None, 'error': ''}


def _dict_or_empty(value) -> dict:
    return value if isinstance(value, dict) else {}


def fill_task(task, given: str, previous: str) -> str:
    """The text of a step with its two placeholders filled in one pass, so a `{{prev}}` inside what the
    owner typed stays as typed. A blank `task:` in the file is an empty text."""
    values = {'{{input}}': str(given or ''), '{{prev}}': str(previous or '')}
    return re.sub(r'\{\{(?:input|prev)\}\}', lambda found: values[found.group()], str(task or ''))


def _render_prompt(node: WorkflowNode, state: dict) -> str:
    """Fill `{{input}}` and `{{prev}}` by plain string replacement, the same as before.

    The old chain runner only ever saw the output of the step just before. In a graph that step
    is the first dependency listed, which is exactly the straight chain the legacy adapter
    builds."""
    deps = node.depends_on
    prev = ''
    if deps:
        prev = str((state['nodes'].get(deps[0]) or {}).get('output') or '')
    return fill_task(node.task, state.get('input') or '', prev)


def _step_event(kind: str, node: WorkflowNode, **extra) -> dict:
    index = node.metadata.get('legacy_index', 0)
    return {
        'type': kind,
        'i': index,
        'node': node.id,
        'agent': node.agent,
        'agent_slug': node.agent,
        **extra,
    }


@dataclass(frozen=True)
class WorkflowPolicy:
    mode: str  # 'off', 'canary' or 'on'
    allocation_basis_points: int  # admitted share of sessions, out of 10 000
    salt: str  # mixed into the session hash that chooses the bucket
    allowed_slugs: tuple[str, ...]  # the only workflows allowed onto the graph path
    max_nodes: int  # larger graphs go back to the legacy runner
    max_parallel: int  # how many nodes of one layer start together
    node_timeout_seconds: float  # per node, kept within 5..1800
    max_nesting_depth: int  # how far workflow_call may nest
    allow_write_nodes: bool  # whether a graph containing write nodes may start at all
    version: str  # stored with every pinned task

    @classmethod
    def from_settings(cls, settings: dict) -> 'WorkflowPolicy':
        section = _dict_or_empty((settings or {}).get('context_runtime') or {})
        cfg = _dict_or_empty(section.get('workflow_canary'))
        limit = workflow_graph

        def bounded(key, default, low, high):
            return _clamp(_as_int(cfg.get(key), default), low, high)

        values = dict(
            mode=str(cfg.get('mode', section.get('mode', 'off'))).casefold(),
            allocation_basis_points=bounded('allocation_basis_points', 0, 0, 10_000),
            salt=str(cfg.get('salt') or WORKFLOW_POLICY_VERSION),
            # With no allowlist nothing is admitted, as with the earlier canaries.
            allowed_slugs=tuple(
                name
                for name in (str(item).strip() for item in cfg.get('allowed_slugs') or [])
                if name
            ),
            max_nodes=bounded('max_nodes', 24, 1, limit.MAX_NODES),
            max_parallel=bounded('max_parallel', 3, 1, limit.MAX_PARALLEL_WIDTH),
            node_timeout_seconds=_clamp(
                float(_as_int(cfg.get('node_timeout_seconds'), 300)), 5.0, 1800.0
            ),
            max_nesting_depth=bounded('max_nesting_depth', 1, 0, limit.MAX_NESTING_DEPTH),
            # Write nodes stop and ask every time; this flag only says whether a graph that
            # contains any may be started.
            allow_write_nodes=bool(cfg.get('allow_write_nodes', False)),
            version=str(cfg.get('policy_version') or WORKFLOW_POLICY_VERSION)[:120],
        )
        return cls(**values)

    def admits(self, slug: str, session_id: str) -> tuple[bool, int, str]:
        import fast_path_runtime

        bucket = fast_path_runtime.stable_bucket(session_id, self.salt)
        refusals = (
            (self.mode not in ('canary', 'on'), 'mode_not_canary'),
            (bucket >= self.allocation_basis_points, 'outside_allocation'),
            (slug not in self.allowed_slugs, 'workflow_not_allowlisted'),
        )
        for refused, verdict in refusals:
            if refused:
                return False, bucket, verdict
        return True, bucket, 'admitted'


@dataclass(frozen=True)
class WorkflowAdmission:
    action: str  # 'execute' takes the graph path, 'legacy' stays on the old runner
    reason: str  # short machine-readable code for the decision
    graph: WorkflowGraph | None = None
    bucket: int | None = None
    policy_version: str = WORKFLOW_POLICY_VERSION
    message: str = ''


@dataclass
class WorkflowRunResult:
    status: str  # COMPLETED, FAILED or WAITING_USER
    output: str = ''
    stop_reason: str = ''
    task_id: str = ''
    completed_nodes: tuple[str, ...] = ()  # finished during this call
    reused_nodes: tuple[str, ...] = ()  # finished before, read back from the checkpoint
    pending_node_id: str = ''
    events: list[dict] = field(default_factory=list)  # all emitted events, in order


class WorkflowCanary:
    """Run a `WorkflowGraph`, saving state after every batch so a resume skips finished work."""

    def __init__(
        self,
        runtime: context_runtime.ObserveRuntime,
        settings_reader: Callable[[], dict],
        graph_loader: GraphLoader | None = None,
        state_encryptor: Callable[[str], str] | None = None,
        state_decryptor: Callable[[str], str] | None = None,
    ):
        self.runtime, self.settings_reader, self.graph_loader = runtime, settings_reader, graph_loader
        # Saved run state is sealed with the vault key unless the caller brings its own cipher.
        self.state_encryptor = state_encryptor if state_encryptor else secrets_store.encrypt_required
        self.state_decryptor = state_decryptor if state_decryptor else secrets_store.decrypt

    def policy(self) -> WorkflowPolicy:
        with contextlib.suppress(Exception):
            return WorkflowPolicy.from_settings(self.settings_reader() or {})
        return WorkflowPolicy.from_settings({})

    # Admission -------------------------------------------------------------------

    def prepare(self, trace, graph: WorkflowGraph, session_id: str) -> WorkflowAdmission:
        rules = self.policy()
        version = rules.version
        if not trace:
            return WorkflowAdmission('legacy', 'trace_unavailable', policy_version=version)
        ok, bucket, reason = rules.admits(graph.slug, session_id)
        if ok and len(graph.nodes) > rules.max_nodes:
            reason = 'graph_too_large'
        elif ok and graph.write_node_ids and not rules.allow_write_nodes:
            reason = 'write_nodes_not_enabled'
        elif ok:
            pin = self.runtime.pin_execution_path
            if pin(trace, 'workflow', bucket, version, 'workflow_admission') == 'workflow':
                return WorkflowAdmission('execute', 'admitted', graph, bucket, version)
            reason = 'task_already_pinned'
        return WorkflowAdmission('legacy', reason, bucket=bucket, policy_version=version)

    # Saved state -----------------------------------------------------------------

    def _fresh_state(
        self, graph: WorkflowGraph, input_text: str, session_id: str, depth: int = 0
    ) -> dict:
        state = dict(
            schema_version=STATE_SCHEMA_VERSION,
            policy_version=self.policy().version,
            workflow_slug=graph.slug,
            workflow_revision=graph.revision,
            graph_version=graph.graph_version,
            adapter=graph.adapter,
            session_id=str(session_id or ''),
            input=str(input_text or ''),
            depth=int(depth),
            status='RUNNING',
            nodes={node.id: _pending_entry() for node in graph.nodes},
        )
        state.update(pending_node_id='', pending_code='', approved_nodes=[], output='')
        state.update(stop_reason='', created_at=0.0)
        return state

    def _seal(self, state: dict, initialize: bool):
        """(sealed state, sealed label) or None when the encryptor fails. Nothing is ever
        written to disk in the clear, so no encryption means no checkpoint."""
        plain = json.dumps(state, **_CANONICAL_JSON)
        label = f'workflow:{state["workflow_slug"]}@{state["workflow_revision"]}'
        with contextlib.suppress(Exception):
            sealed = self.state_encryptor(plain)
            return sealed, (self.state_encryptor(label) if initialize else '')
        return None

    def _checkpoint(self, trace, state: dict, initialize: bool = False) -> bool:
        sealed = self._seal(state, initialize)
        if sealed is None:
            return False
        body, label = sealed
        fingerprint = _digest(state)
        status = state['status']
        if not initialize:
            return self.runtime.checkpoint_orchestrator(trace, body, fingerprint, status)
        owner = _digest(state['session_id'])
        init = self.runtime.initialize_orchestrator
        return init(trace, owner, label, body, fingerprint, status, {'kind': 'workflow'}, None)

    def load_state(self, task_id: str) -> dict | None:
        found = (self.runtime.load_orchestrator_checkpoint(task_id) or {}).get('checkpoint')
        unreadable = object()
        decoded = unreadable
        if found:
            with contextlib.suppress(Exception):
                decoded = json.loads(self.state_decryptor(found['state_encrypted']))
        if decoded is unreadable:
            return None
        return decoded if decoded.get('schema_version') == STATE_SCHEMA_VERSION else None

    # Running nodes ---------------------------------------------------------------

    _render_prompt = staticmethod(_render_prompt)

    async def _execute_node(
        self,
        node: WorkflowNode,
        state: dict,
        executor: NodeExecutor,
        policy: WorkflowPolicy,
        capability_runner: CapabilityRunner | None = None,
    ) -> dict:
        prompt = self._render_prompt(node, state)
        approved = node.id in set(state.get('approved_nodes') or [])
        timeout = policy.node_timeout_seconds
        if node.kind == 'capability' and capability_runner is None:
            return _node_error('capability_runner_not_available')
        # CancelledError is not an Exception subclass, so a cancelled run still propagates.
        try:
            is_capability = node.kind == 'capability'
            pending = capability_runner(node, approved) if is_capability else executor(node, prompt)
            raw = await asyncio.wait_for(pending, timeout=timeout)
        except asyncio.TimeoutError:
            return _node_error('node_timeout')
        except Exception as exc:
            return _node_error(f'node_error:{type(exc).__name__}')
        result = _dict_or_empty(raw)
        problem = result.get('error')
        report = {'status': 'FAILED' if problem else 'COMPLETED'}
        report['output'] = str(result.get('output') or '')
        report['verified'] = result.get('verified')
        report['attempts'] = _as_int(result.get('attempts'), 1)
        report['error'] = str(problem or '')
        return report

    def _check_nested(self, node: WorkflowNode, depth: int, policy: WorkflowPolicy) -> str:
        """An error code when a nested workflow call is not allowed to run, otherwise ''."""
        if depth >= policy.max_nesting_depth:
            return 'nesting_depth_exceeded'
        loader = self.graph_loader
        child = loader(node.workflow_slug) if loader else None
        same_revision = child is not None and child.revision == node.workflow_revision
        return '' if same_revision else 'nested_revision_mismatch'

    async def run(
        self,
        trace,
        graph: WorkflowGraph,
        input_text: str,
        session_id: str,
        executor: NodeExecutor,
        emit: Callable[[dict], Awaitable[None]] | None = None,
        resume_state: dict | None = None,
        depth: int = 0,
        capability_runner: CapabilityRunner | None = None,
    ) -> WorkflowRunResult:
        rules = self.policy()
        task_id = _trace_task(trace)
        log: list[dict] = []
        finished: list[str] = []
        carried: list[str] = []

        async def publish(event: dict) -> None:
            log.append(event)
            if emit:
                await emit(event)

        def result(status: str, output: str, reason: str, waiting: str = ''):
            done_now, from_before = tuple(finished), tuple(carried)
            return WorkflowRunResult(
                status, output, reason, task_id, done_now, from_before, waiting, log
            )

        state = resume_state or self._fresh_state(graph, input_text, session_id, depth)
        nodes = state['nodes']
        if resume_state is None:
            state['created_at'] = time.time()
            opened = self._checkpoint(trace, state, initialize=True)
            if not opened:
                return _early_failure('checkpoint_unavailable', task_id)
            await publish({'type': 'start', 'workflow': graph.name, 'steps': len(graph.nodes)})
        # The graph moved to another revision after the state was saved; the finished nodes no
        # longer match it, so the resume is refused.
        elif state.get('workflow_revision') != graph.revision:
            return _early_failure('workflow_revision_mismatch', task_id)
        else:
            carried = [key for key, item in nodes.items() if item.get('status') == 'COMPLETED']
            await publish({'type': 'resume', 'reused': len(carried), 'workflow': graph.name})

        def is_done(node_id) -> bool:
            return (nodes.get(node_id) or {}).get('status') == 'COMPLETED'

        for layer in graph.execution_layers():
            batch = []
            for key in layer:
                node = graph.node(key)
                earlier = nodes.get(key) or {}
                if earlier.get('status') == 'COMPLETED':
                    continue  # a finished node is never run again
                if all(is_done(dep) for dep in node.depends_on):
                    batch.append(node)
                else:
                    nodes[key] = {**earlier, 'status': 'SKIPPED', 'error': 'dependency_failed'}

            # Pause for the owner before any write node or explicit wait point.
            consented = set(state.get('approved_nodes') or [])
            stops = [
                n for n in batch if n.id not in consented and (n.is_write or n.kind == 'wait_user')
            ]
            if stops:
                gate = stops[0]
                reason = 'write_node_needs_confirmation' if gate.is_write else 'wait_user_node'
                state.update(pending_node_id=gate.id, status='WAITING_USER', stop_reason=reason)
                state['pending_code'] = _pending_code(task_id, gate)
                self._checkpoint(trace, state)
                notice = {'type': 'wait_user', 'node': gate.id, 'reason': reason}
                notice.update(code=state['pending_code'], task_id=task_id)
                notice['prompt'] = gate.prompt or gate.task
                await publish(notice)
                return result('WAITING_USER', state.get('output') or '', reason, gate.id)
            if not batch:
                continue

            for node in batch:
                problem = (
                    self._check_nested(node, depth, rules) if node.kind == 'workflow_call' else ''
                )
                if problem:
                    nodes[node.id] = _failed_entry(problem)
            runnable = [
                n
                for n in batch
                if n.kind != 'workflow_call' or nodes.get(n.id, {}).get('status') != 'FAILED'
            ]
            step = rules.max_parallel
            for offset in range(0, len(runnable), step):
                chunk = runnable[offset : offset + step]
                for member in chunk:
                    prompt = self._render_prompt(member, state)
                    await publish(_step_event('step_start', member, task=prompt))
                replies = await asyncio.gather(
                    *(
                        self._execute_node(n, state, executor, rules, capability_runner)
                        for n in chunk
                    ),
                    return_exceptions=True,
                )
                for node, reply in zip(chunk, replies):
                    if isinstance(reply, BaseException):
                        reply = _node_error(f'node_error:{type(reply).__name__}')
                    text = reply.get('output') or ''
                    nodes[node.id] = dict(
                        status=reply['status'],
                        output=text,
                        attempts=_as_int(reply.get('attempts'), 1),
                        verified=reply.get('verified'),
                        error=reply.get('error') or '',
                    )
                    if reply['status'] == 'COMPLETED':
                        finished.append(node.id)
                    await publish(
                        _step_event('step_done', node, output=text, verified=reply.get('verified'))
                    )
                # Saved before the next batch, so a crash at this point keeps what has run. A
                # save that fails most likely means another process resumed the same task (it
                # lost the optimistic lock); going on would run nodes a second time.
                saved = self._checkpoint(trace, state)
                if not saved:
                    await publish({'type': 'error', 'content': 'checkpoint_failed'})
                    return result('FAILED', state.get('output') or '', 'checkpoint_failed')

        failed = any(item.get('status') == 'FAILED' for item in nodes.values())
        state['output'] = str((nodes.get(graph.output_node_id) or {}).get('output') or '')
        state['status'] = 'FAILED' if failed else 'COMPLETED'
        state['stop_reason'] = 'node_failed' if failed else 'objective_satisfied'
        state['pending_node_id'] = ''
        self._checkpoint(trace, state)
        await publish({'type': 'done', 'result': state['output']})
        return result(state['status'], state['output'], state['stop_reason'])

    async def resume(
        self,
        trace,
        task_id: str,
        graph: WorkflowGraph,
        executor: NodeExecutor,
        emit: Callable[[dict], Awaitable[None]] | None = None,
        confirmed_node_id: str = '',
        confirmation_code: str = '',
        capability_runner: CapabilityRunner | None = None,
    ) -> WorkflowRunResult:
        """Carry on from the saved state; nodes already finished keep their output as is."""
        saved = self.load_state(task_id)
        if saved is None:
            return _early_failure('workflow_state_unavailable', task_id)

        waiting_on = saved.get('pending_node_id') or ''
        if waiting_on:
            expected = str(saved.get('pending_code') or '')
            supplied = str(confirmation_code or '').strip().upper()
            # The approval has to fit this exact intent; a wrong code leaves everything as is.
            if expected and supplied != expected:
                refusal = 'confirmation_code_mismatch'
            elif confirmed_node_id != waiting_on:
                refusal = saved.get('stop_reason') or 'wait_user_node'
            else:
                refusal = ''
            if refusal:
                return _still_waiting(saved.get('output') or '', refusal, task_id, waiting_on)

            gate = graph.node(waiting_on)
            if gate is not None and gate.kind == 'wait_user':
                saved['nodes'][waiting_on] = {
                    'status': 'COMPLETED',
                    'output': saved.get('input') or '',
                    'attempts': 1,
                    'verified': True,
                    'error': '',
                }
            saved.update(pending_node_id='', pending_code='', status='RUNNING')
            # The approval is written into the saved state so the next pass does not halt here
            # again; this list is the record of consent and goes wherever the state goes.
            approvals = list(saved.get('approved_nodes') or [])
            saved['approved_nodes'] = approvals + ([] if waiting_on in approvals else [waiting_on])

        return await self.run(
            trace,
            graph,
            saved.get('input') or '',
            saved.get('session_id') or '',
            executor,
            emit,
            resume_state=saved,
            depth=_as_int(saved.get('depth'), 0),
            capability_runner=capability_runner,
        )
