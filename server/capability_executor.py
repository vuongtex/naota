"""Capability leases and the executor that honours them (adaptive runtime, phase 6).

A lease pins one capability revision and schema to one task step and actor. The executor checks
the arguments against that lease, runs the tool once, and stores the result as evidence.

jsonschema is imported lazily: it costs about 50 ms and sits on main.py's start-up path although
only issue_lease and _validate need it, and only when a lease is really issued or checked. On a
VPS a slow start eats straight into the deploy healthcheck window. Both imports stay OUTSIDE the
try blocks on purpose: those blocks turn SchemaError into "invalid", so an import inside them would
make a missing jsonschema look like a bad schema, a gate that seems checked but checks nothing.
Outside the try an ImportError surfaces, just as a top-of-file import would.
"""

import asyncio
import contextlib
import dataclasses
import hashlib
import json
import math
import time
from collections.abc import Awaitable, Callable
from typing import Any

import context_runtime
from capability_registry import CapabilityRegistry
from evidence_store import Evidence, EvidenceStore

EXECUTOR_POLICY_VERSION = 'readonly-executor-v1'

_COMPACT = (',', ':')
_READ_EFFECTS = frozenset({'none', 'read'})
_MAX_SCHEMA_DEPTH = 64
_MAX_SCHEMA_CHARS = 262_144
# What _nesting_depth reports once it gives up descending: always above _MAX_SCHEMA_DEPTH.
_DEPTH_GAVE_UP = 66
_MSG_BAD_LEASE = 'ERROR: capability lease không hợp lệ hoặc đã hết hạn.'
_MSG_REVISION = 'ERROR: capability revision đã thay đổi; cần resolve lại.'
_MSG_CLAIM = 'ERROR: capability lease đã dùng hoặc không còn hợp lệ.'
_MSG_SCHEMA = 'ERROR: arguments không đạt JSON Schema của capability.'
_MSG_UNFINALIZED = 'ERROR: evidence đã lưu tại {ref} nhưng invocation ledger chưa chốt.'
_EVIDENCE_HINT = 'Chỉ dùng excerpt này cho dữ liệu live và phải dẫn evidence_ref.'


def _canonical_sha256(value: Any) -> str:
    canonical = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=_COMPACT, default=str
    )
    return hashlib.sha256(canonical.encode('utf-8', errors='replace')).hexdigest()


def arguments_hash(value: Any) -> str:
    """Stable hash of a call's arguments, used by checkpoints and reuse instead of the raw values."""
    return _canonical_sha256(value)


def idempotency_key(
    task_id: str, logical_action_id: str, capability_id: str, capability_revision: str, args: Any
) -> str:
    """Key that stops the same write from running twice (spec 14.2), over normalised arguments.

    It is built only from durable state, never from anything held in memory, so one write intent
    inside one task maps to one key, restarts included.
    """
    fields = (
        ('task_id', task_id),
        ('logical_action_id', logical_action_id),
        ('capability_id', capability_id),
        ('capability_revision', capability_revision),
    )
    material = {name: str(value or '') for name, value in fields}
    material['args'] = args
    return _canonical_sha256(material)


def resource_lock_key(capability_id: str, args: Any, lock_fields: tuple[str, ...]) -> str:
    """Name of the lock on the resource a call touches; no lock_fields locks the whole capability."""
    if lock_fields:
        source = args if isinstance(args, dict) else {}
        chosen = {field: source.get(field) for field in sorted(lock_fields)}
        return f'cap:{capability_id}:{_canonical_sha256(chosen)[:32]}'
    return f'cap:{capability_id}'


def _refers_outside(value: Any) -> bool:
    """Whether a schema points anywhere outside itself (a $ref that does not start with '#/')."""
    match value:
        case dict():
            target = value.get('$ref')
            if isinstance(target, str) and target and not target.startswith('#/'):
                return True
            children = value.values()
        case list():
            children = value
        case _:
            return False
    return any(_refers_outside(child) for child in children)


def _nesting_depth(value: Any, limit: int = 65) -> int:
    """How deeply dicts and lists nest; past `limit` it stops looking and reports 66."""
    if limit < 1:
        return _DEPTH_GAVE_UP
    match value:
        case dict():
            children = list(value.values())
        case list():
            children = value
        case _:
            return 1
    return 1 + max((_nesting_depth(child, limit - 1) for child in children), default=0)


_BAD_NUMBER = (TypeError, ValueError, OverflowError)


def _as_int(value: Any, default: int) -> int:
    """int(value); int(default) when value does not convert."""
    parsed = None
    with contextlib.suppress(*_BAD_NUMBER):
        parsed = int(value)
    return int(default) if parsed is None else parsed


def _as_float(value: Any, default: float) -> float:
    """float(value) when that is finite, else float(default)."""
    converted = math.nan
    with contextlib.suppress(*_BAD_NUMBER):
        converted = float(value)
    return converted if math.isfinite(converted) else float(default)


def _clamped_int(profile: dict, key: str, default: int, low: int, high: int) -> int:
    wanted = _as_int(profile.get(key), default)
    return max(low, min(wanted, high))


def _dict_or_empty(value) -> dict:
    return value if isinstance(value, dict) else {}


@dataclasses.dataclass(frozen=True)
class CapabilityLease:
    lease_id: str
    capability_id: str
    capability_name: str
    revision: str
    schema_hash: str
    schema: dict
    task_id: str
    step_id: str
    actor_hash: str
    allowed_effect: str
    resource_scope: dict
    expires_at: float
    brain: str
    timeout_seconds: float
    excerpt_chars: int
    max_artifact_bytes: int
    retention_seconds: int
    profile_id: str


@dataclasses.dataclass(frozen=True)
class InvocationResult:
    status: str
    model_payload: str
    invocation_id: str = ''
    evidence: Evidence | None = None
    error_code: str = ''


def _refused(message: str, code: str) -> InvocationResult:
    return InvocationResult('REJECTED', message, error_code=code)


def _schema_accepted(validator_cls, schema_error, schema) -> bool:
    with contextlib.suppress(schema_error):
        validator_cls.check_schema(schema)
        return True
    return False


def _effect_allowed(effect: str, mode: str, allow_write: bool) -> bool:
    permitted, wanted_mode = ({'write'}, 'safe') if allow_write else (_READ_EFFECTS, 'readonly')
    return effect in permitted and mode == wanted_mode


def _schema_too_risky(schema: dict) -> bool:
    too_deep = _refers_outside(schema) or _nesting_depth(schema) > _MAX_SCHEMA_DEPTH
    if too_deep:
        return True
    size = len(json.dumps(schema, ensure_ascii=False, separators=_COMPACT))
    return size > _MAX_SCHEMA_CHARS


def _lease_scope(schema: dict, pinned_args: dict, profile: dict) -> dict:
    return {
        'argument_keys': sorted(map(str, _dict_or_empty(schema.get('properties')))),
        # A key the schema does not list is REFUSED unless the tool says additionalProperties
        # true. Plain JSON Schema accepts extra keys, and the model could slip parameters past the
        # contract that way (for phase 9 writes it would also bend the idempotency hash).
        'additional_properties': schema.get('additionalProperties') is True,
        'argument_constraints': pinned_args,
        'max_argument_bytes': _clamped_int(profile, 'max_argument_bytes', 131_072, 1024, 1_000_000),
    }


def _payload_for(lease: CapabilityLease, evidence: Evidence) -> str:
    """What the model reads: where the stored evidence lives, plus its inline excerpt."""
    pointer = dict(
        evidence_ref=evidence.ref,
        source_type=evidence.source_type,
        capability_id=lease.capability_id,
        capability_name=lease.capability_name,
        capability_revision=lease.revision,
        content_hash=evidence.content_hash,
        excerpt=evidence.inline_excerpt,
        instruction=_EVIDENCE_HINT,
    )
    return json.dumps(pointer, ensure_ascii=False, separators=_COMPACT)


def _succeeded(lease: CapabilityLease, evidence: Evidence, invocation: str) -> InvocationResult:
    return InvocationResult(
        'SUCCEEDED', _payload_for(lease, evidence), invocation_id=invocation, evidence=evidence
    )


def _shape_problem(args: Any, scope: dict) -> str:
    if not isinstance(args, dict):
        return 'arguments_not_object'
    try:
        compact = json.dumps(args, ensure_ascii=False, sort_keys=True, separators=_COMPACT)
    except _BAD_NUMBER:
        return 'arguments_not_json'
    byte_limit = int(scope.get('max_argument_bytes') or 131_072)
    oversized = len(compact.encode('utf-8', errors='replace')) > byte_limit
    return 'arguments_too_large' if oversized else ''


def _schema_problem(schema: dict, args: dict, validator_cls, schema_error) -> str:
    if _refers_outside(schema):
        return 'external_schema_ref_blocked'
    try:
        found = list(validator_cls(schema).iter_errors(args))
        found.sort(key=lambda error: list(error.absolute_path))
    except (schema_error, TypeError, ValueError):
        return 'schema_invalid'
    if not found:
        return ''
    first = found[0]
    return f"json_schema:{first.validator or 'invalid'}:depth_{len(list(first.absolute_path))}"


def _scope_problem(scope: dict, args: dict) -> str:
    if not scope.get('additional_properties', True):
        allowed_keys = set(scope.get('argument_keys') or [])
        if not all(str(key) in allowed_keys for key in args):
            return 'resource_scope_argument_key'
    for key, expected in (scope.get('argument_constraints') or {}).items():
        if not (key in args and args.get(key) == expected):
            return 'resource_scope_argument_constraint'
    return ''


class CapabilityExecutor:
    def __init__(
        self,
        registry: CapabilityRegistry,
        runtime: context_runtime.ObserveRuntime,
        evidence_store: EvidenceStore,
    ):
        self.registry = registry
        self.runtime = runtime
        self.evidence_store = evidence_store

    @staticmethod
    def actor_hash(actor_id: str) -> str:
        actor = str(actor_id or 'anonymous').encode('utf-8', errors='replace')
        return hashlib.sha256(actor).hexdigest()

    def issue_lease(
        self,
        trace: context_runtime.TurnTrace,
        actor_id: str,
        brain: str,
        capability: dict,
        profile: dict,
        allow_write: bool = False,
    ) -> CapabilityLease | None:
        """Grant a single-use lease, or None when this capability cannot be leased here.

        Only the phase 9 write path passes allow_write=True, and only once it has fully admitted
        the call; the read-only default means no older path can grant a write lease by mistake.
        In this phase a `dangerous` effect is never leased.
        """
        from jsonschema import Draft202012Validator  # lazy, see the module docstring
        from jsonschema import exceptions as schema_exceptions

        side_effect = str(capability.get('side_effect') or 'read')
        mode = str(capability.get('required_mode') or 'readonly')
        checked_schema = _dict_or_empty(capability.get('schema'))
        usable = (
            _effect_allowed(side_effect, mode, allow_write)
            and not _schema_too_risky(checked_schema)
            and _schema_accepted(
                Draft202012Validator, schema_exceptions.SchemaError, checked_schema
            )
        )
        if not usable:
            return None
        actor = self.actor_hash(actor_id)
        pinned_args = _dict_or_empty(profile.get('argument_constraints'))
        # A multiplexed tool hides many actions behind one name; with no pinned arguments a
        # single lease would allow every one of them.
        multiplexed = (capability.get('metadata') or {}).get('multiplexed')
        if multiplexed and not pinned_args:
            return None
        argument_scope = _lease_scope(checked_schema, pinned_args, profile)
        lifetime = _clamped_int(profile, 'lease_ttl_seconds', 120, 5, 900)
        capability_id = capability['capability_id']
        pinned_revision = capability['capability_revision']
        pinned_schema_hash = capability['schema_hash']
        granted_id = self.runtime.create_capability_lease(
            trace,
            capability_id,
            pinned_revision,
            pinned_schema_hash,
            actor,
            side_effect,
            argument_scope,
            lifetime,
        )
        if not granted_id:
            return None
        default_profile = 'write-default' if allow_write else 'readonly-default'
        seconds = _as_float(profile.get('timeout_seconds'), 30)
        return CapabilityLease(
            lease_id=granted_id,
            capability_id=capability_id,
            capability_name=capability['name'],
            revision=pinned_revision,
            schema_hash=pinned_schema_hash,
            schema=checked_schema,
            task_id=trace.task_id,
            step_id=trace.step_id,
            actor_hash=actor,
            allowed_effect=side_effect,
            resource_scope=argument_scope,
            expires_at=lifetime + time.time(),
            brain=str(brain),
            timeout_seconds=min(max(seconds, 1.0), 180.0),
            excerpt_chars=_clamped_int(profile, 'excerpt_chars', 4000, 500, 20_000),
            max_artifact_bytes=_clamped_int(
                profile, 'max_artifact_bytes', 5_000_000, 10_000, 25_000_000
            ),
            retention_seconds=_clamped_int(
                profile, 'retention_seconds', 14 * 86400, 3600, 90 * 86400
            ),
            profile_id=str(profile.get('id') or default_profile)[:120],
        )

    def _validate(self, lease: CapabilityLease, args: Any) -> tuple[bool, str]:
        """(True, '') when args fit the lease's schema and scope, otherwise (False, reason)."""
        from jsonschema import Draft202012Validator  # lazy, see the module docstring
        from jsonschema import exceptions as schema_exceptions

        scope = lease.resource_scope
        reason = _shape_problem(args, scope) or _schema_problem(
            lease.schema, args, Draft202012Validator, schema_exceptions.SchemaError
        )
        reason = reason or _scope_problem(scope, args)
        return not reason, reason

    def _lease_matches(self, trace, actor_id, lease) -> bool:
        same_step = (
            bool(trace) and trace.task_id == lease.task_id and trace.step_id == lease.step_id
        )
        if not same_step:
            return False
        return self.actor_hash(actor_id) == lease.actor_hash and time.time() < lease.expires_at

    def _revision_drifted(self, trace, lease) -> bool:
        """True, after revoking the lease, when the registry no longer holds the pinned revision."""
        found = self.registry.get_capabilities([lease.capability_id], lease.brain)
        if len(found) == 1:
            entry = found[0]
            unchanged = entry.get('capability_revision') == lease.revision
            if unchanged and entry.get('schema_hash') == lease.schema_hash:
                return False
        self.runtime.revoke_capability_lease(trace, lease.lease_id, 'capability_revision_mismatch')
        mismatch = {
            'lease_id': lease.lease_id,
            'capability_id': lease.capability_id,
            'pinned_revision': lease.revision,
            'current_revision': found[0].get('capability_revision') if found else 'missing',
        }
        self.runtime.record_runtime_event(trace, 'lease.revision_mismatch', mismatch)
        return True

    def _reuse(self, trace, lease, digest) -> InvocationResult | None:
        """An earlier successful read with identical arguments whose evidence is still valid."""
        previous = self.runtime.find_reusable_read(
            trace.task_id, lease.capability_id, lease.revision, digest
        )
        stored = self.evidence_store.get_valid(str(previous.get('id') or '')) if previous else None
        if stored is None:
            return None
        self.runtime.revoke_capability_lease(trace, lease.lease_id, 'valid_evidence_reused')
        reuse_note = {
            'evidence_id': stored.id,
            'capability_id': lease.capability_id,
            'capability_revision': lease.revision,
            'args_hash': digest,
        }
        self.runtime.record_runtime_event(trace, 'evidence.reused', reuse_note)
        return _succeeded(lease, stored, str(previous.get('invocation_id') or ''))

    def _reject_arguments(self, trace, lease, reason) -> InvocationResult:
        self.runtime.revoke_capability_lease(trace, lease.lease_id, reason)
        rejection = {'lease_id': lease.lease_id, 'capability_id': lease.capability_id}
        rejection['error_code'] = reason
        self.runtime.record_runtime_event(trace, 'arguments.rejected', rejection)
        return InvocationResult('FAILED_VALIDATION', _MSG_SCHEMA, error_code=reason)

    async def invoke(
        self,
        trace: context_runtime.TurnTrace,
        actor_id: str,
        lease: CapabilityLease,
        args: Any,
        route_call: Callable[[dict], Awaitable[Any]],
    ) -> InvocationResult:
        if not self._lease_matches(trace, actor_id, lease):
            return _refused(_MSG_BAD_LEASE, 'lease_mismatch_or_expired')
        _valid, reason = self._validate(lease, args)
        if reason:
            return self._reject_arguments(trace, lease, reason)
        if self._revision_drifted(trace, lease):
            return _refused(_MSG_REVISION, 'capability_revision_mismatch')
        digest = arguments_hash(args)
        earlier = self._reuse(trace, lease, digest)
        if earlier is not None:
            return earlier
        claimed = self.runtime.claim_read_invocation(
            trace,
            lease.lease_id,
            lease.capability_id,
            lease.revision,
            lease.schema_hash,
            lease.actor_hash,
            digest,
        )
        if not claimed:
            return _refused(_MSG_CLAIM, 'lease_claim_failed')
        ledger = self.runtime

        def close_row(status, code='', evidence_id=None):
            if evidence_id is None:
                return ledger.finish_read_invocation(
                    trace, claimed, lease.lease_id, status, error_code=code
                )
            return ledger.finish_read_invocation(
                trace, claimed, lease.lease_id, status, evidence_id
            )

        def failure(message, code, status='FAILED_FINAL'):
            close_row(status, code)
            return InvocationResult(status, message, invocation_id=claimed, error_code=code)

        try:
            output = await asyncio.wait_for(route_call(args), timeout=lease.timeout_seconds)
        except (asyncio.CancelledError, Exception) as problem:
            if isinstance(problem, asyncio.CancelledError):
                # The owner hit stop: the ledger row is closed first and the cancel then goes on,
                # so no RUNNING/INVOKING row is left behind forever.
                close_row('FAILED_FINAL', 'cancelled')
                raise
            if isinstance(problem, TimeoutError):
                return failure(
                    'ERROR: capability read bị timeout; task state và invocation đã được lưu.',
                    'tool_timeout',
                    status='TIMEOUT',
                )
            return failure(
                'ERROR: capability read gặp lỗi thực thi.',
                f'tool_exception:{type(problem).__name__}',
            )
        if str(output).startswith('ERROR:'):
            return failure(str(output)[:2000], 'tool_returned_error')
        labels = {
            'capability_id': lease.capability_id,
            'capability_revision': lease.revision,
            'profile_id': lease.profile_id,
            'executor_policy': EXECUTOR_POLICY_VERSION,
        }
        caps = {
            'excerpt_chars': lease.excerpt_chars,
            'max_artifact_bytes': lease.max_artifact_bytes,
            'retention_seconds': lease.retention_seconds,
        }
        origin = f'{lease.capability_id}:{lease.revision}'
        try:
            stored = self.evidence_store.put(
                trace, 'capability_read', origin, output, metadata=labels, **caps
            )
        except Exception as problem:
            reason_text = str(problem)[:120] or type(problem).__name__
            return failure('ERROR: không thể lưu evidence an toàn.', reason_text)
        if close_row('SUCCEEDED', evidence_id=stored.id):
            return _succeeded(lease, stored, claimed)
        message = _MSG_UNFINALIZED.format(ref=stored.ref)
        return InvocationResult(
            'FAILED_FINAL', message, claimed, stored, 'invocation_finalize_failed'
        )
