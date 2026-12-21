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
_DEFAULT_ARGUMENT_BYTES = 131_072
_MSG_BAD_LEASE = 'ERROR: capability lease không hợp lệ hoặc đã hết hạn.'
_MSG_REVISION = 'ERROR: capability revision đã thay đổi; cần resolve lại.'
_MSG_CLAIM = 'ERROR: capability lease đã dùng hoặc không còn hợp lệ.'
_MSG_SCHEMA = 'ERROR: arguments không đạt JSON Schema của capability.'
_MSG_TIMEOUT = 'ERROR: capability read bị timeout; task state và invocation đã được lưu.'
_MSG_CRASH = 'ERROR: capability read gặp lỗi thực thi.'
_MSG_STORE = 'ERROR: không thể lưu evidence an toàn.'
_MSG_UNFINALIZED = 'ERROR: evidence đã lưu tại {ref} nhưng invocation ledger chưa chốt.'
_EVIDENCE_HINT = 'Chỉ dùng excerpt này cho dữ liệu live và phải dẫn evidence_ref.'

# Profile knobs copied onto every lease: (field, default, lowest, highest). Seconds for the
# retention window, bytes for the artifact cap, characters for the inline excerpt.
_PROFILE_BOUNDS = (
    ('excerpt_chars', 4000, 500, 20_000),
    ('max_artifact_bytes', 5_000_000, 10_000, 25_000_000),
    ('retention_seconds', 14 * 86400, 3600, 90 * 86400),
)
_BAD_NUMBER = (TypeError, ValueError, OverflowError)
_KEY_FIELDS = ('task_id', 'logical_action_id', 'capability_id', 'capability_revision')


def _canonical_sha256(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=_COMPACT, default=str)
    return hashlib.sha256(text.encode('utf-8', errors='replace')).hexdigest()


def arguments_hash(value: Any) -> str:
    """Stable hash of a call's arguments, used by checkpoints and reuse instead of the raw values."""
    return _canonical_sha256(value)


def idempotency_key(
    task_id: str, logical_action_id: str, capability_id: str, capability_revision: str, args: Any
) -> str:
    """Key that stops the same write from running twice (spec 14.2), over normalised arguments.

    Every part comes from durable state and none from process memory, so one write intent inside
    one task always maps to one key, across restarts too.
    """
    named = zip(_KEY_FIELDS, (task_id, logical_action_id, capability_id, capability_revision))
    material: dict[str, Any] = {label: str(part or '') for label, part in named}
    material['args'] = args
    return _canonical_sha256(material)


def resource_lock_key(capability_id: str, args: Any, lock_fields: tuple[str, ...]) -> str:
    """Name of the lock on the resource a call touches; no lock_fields locks the whole capability."""
    base = f'cap:{capability_id}'
    if lock_fields:
        picked = args if isinstance(args, dict) else {}
        digest = _canonical_sha256({name: picked.get(name) for name in sorted(lock_fields)})
        base = f'{base}:{digest[:32]}'
    return base


def _children(value: Any) -> list | None:
    """The nested values of a dict or list, or None for a leaf."""
    match value:
        case dict():
            return list(value.values())
        case list():
            return value
    return None


def _refers_outside(value: Any) -> bool:
    """Whether a schema points anywhere outside itself (a $ref that does not start with '#/')."""
    if isinstance(value, dict):
        pointer = value.get('$ref')
        if isinstance(pointer, str) and pointer and not pointer.startswith('#/'):
            return True
    nested = _children(value) or ()
    return any(map(_refers_outside, nested))


def _nesting_depth(value: Any, limit: int = 65) -> int:
    """How deeply dicts and lists nest; past `limit` it stops looking and reports 66."""
    if limit < 1:
        return _DEPTH_GAVE_UP
    nested = _children(value)
    if nested is None:
        return 1
    deepest = max((_nesting_depth(item, limit - 1) for item in nested), default=0)
    return deepest + 1


def _as_int(value: Any, default: int) -> int:
    """int(value); int(default) when value does not convert."""
    converted = None
    with contextlib.suppress(*_BAD_NUMBER):
        converted = int(value)
    return int(default) if converted is None else converted


def _as_float(value: Any, default: float) -> float:
    """float(value) when that is finite, else float(default)."""
    number = math.nan
    with contextlib.suppress(*_BAD_NUMBER):
        number = float(value)
    return number if math.isfinite(number) else float(default)


def _clamped_int(profile: dict, key: str, default: int, low: int, high: int) -> int:
    return min(max(_as_int(profile.get(key), default), low), high)


def _dict_or_empty(value) -> dict:
    return value if isinstance(value, dict) else {}


@dataclasses.dataclass(frozen=True)
class CapabilityLease:
    lease_id: str  # row id handed out by ObserveRuntime.create_capability_lease
    capability_id: str
    capability_name: str  # the tool name the router dispatches on
    revision: str  # capability_revision pinned when the lease was granted
    schema_hash: str  # pinned too: a changed schema revokes the lease
    schema: dict  # JSON Schema the arguments are checked against
    task_id: str  # the lease only serves this task ...
    step_id: str  # ... and this step of it
    actor_hash: str  # sha256 of the actor id, never the id itself
    allowed_effect: str  # 'none' or 'read', or 'write' on the phase 9 path
    resource_scope: dict  # allowed keys, pinned values and the argument byte cap
    expires_at: float  # wall clock (time.time()) after which the lease is dead
    brain: str  # brain whose registry holds the capability
    timeout_seconds: float  # how long the tool may run, 1 to 180 s
    excerpt_chars: int  # inline excerpt the model sees
    max_artifact_bytes: int  # biggest result the evidence store keeps
    retention_seconds: int  # how long that evidence stays valid
    profile_id: str  # profile that set these limits, at most 120 characters


@dataclasses.dataclass(frozen=True)
class InvocationResult:
    status: str  # SUCCEEDED, REJECTED, FAILED_VALIDATION, TIMEOUT or FAILED_FINAL
    model_payload: str  # what goes back to the model: evidence pointer or ERROR text
    invocation_id: str = ''
    evidence: Evidence | None = None  # set when a result was stored
    error_code: str = ''


def _refused(message: str, code: str) -> InvocationResult:
    return InvocationResult('REJECTED', message, error_code=code)


def _schema_accepted(validator_cls, schema_error, schema) -> bool:
    with contextlib.suppress(schema_error):
        validator_cls.check_schema(schema)
        return True
    return False


def _effect_allowed(effect: str, mode: str, allow_write: bool) -> bool:
    wanted_effects, wanted_mode = (
        ({'write'}, 'safe') if allow_write else (_READ_EFFECTS, 'readonly')
    )
    return mode == wanted_mode and effect in wanted_effects


def _schema_too_risky(schema: dict) -> bool:
    if _refers_outside(schema) or _nesting_depth(schema) > _MAX_SCHEMA_DEPTH:
        return True
    encoded = json.dumps(schema, ensure_ascii=False, separators=_COMPACT)
    return len(encoded) > _MAX_SCHEMA_CHARS


def _lease_scope(schema: dict, pinned_args: dict, profile: dict) -> dict:
    keys = sorted(str(name) for name in _dict_or_empty(schema.get('properties')))
    byte_cap = _clamped_int(profile, 'max_argument_bytes', _DEFAULT_ARGUMENT_BYTES, 1024, 1_000_000)
    # A key the schema does not list is REFUSED unless the tool says additionalProperties true.
    # Plain JSON Schema lets extra keys through, which would let the model slip parameters past
    # the contract (and, for phase 9 writes, bend the idempotency hash).
    open_keys = schema.get('additionalProperties') is True
    return dict(
        argument_keys=keys,
        additional_properties=open_keys,
        argument_constraints=pinned_args,
        max_argument_bytes=byte_cap,
    )


def _evidence_limits(profile: dict) -> dict:
    limits = {field: _clamped_int(profile, field, *bounds) for field, *bounds in _PROFILE_BOUNDS}
    limits['timeout_seconds'] = min(max(_as_float(profile.get('timeout_seconds'), 30), 1.0), 180.0)
    return limits


def _payload_for(lease: CapabilityLease, evidence: Evidence) -> str:
    """What the model reads: where the stored evidence lives, plus its inline excerpt."""
    pointer = {
        'evidence_ref': evidence.ref,
        'source_type': evidence.source_type,
        'capability_id': lease.capability_id,
        'capability_name': lease.capability_name,
        'capability_revision': lease.revision,
        'content_hash': evidence.content_hash,
        'excerpt': evidence.inline_excerpt,
        'instruction': _EVIDENCE_HINT,
    }
    return json.dumps(pointer, ensure_ascii=False, separators=_COMPACT)


def _succeeded(lease: CapabilityLease, evidence: Evidence, invocation: str) -> InvocationResult:
    body = _payload_for(lease, evidence)
    return InvocationResult('SUCCEEDED', body, invocation_id=invocation, evidence=evidence)


def _shape_problem(args: Any, scope: dict) -> str:
    if not isinstance(args, dict):
        return 'arguments_not_object'
    compact = None
    with contextlib.suppress(*_BAD_NUMBER):
        compact = json.dumps(args, ensure_ascii=False, sort_keys=True, separators=_COMPACT)
    if compact is None:
        return 'arguments_not_json'
    byte_limit = int(scope.get('max_argument_bytes') or _DEFAULT_ARGUMENT_BYTES)
    if len(compact.encode('utf-8', errors='replace')) > byte_limit:
        return 'arguments_too_large'
    return ''


def _schema_problem(schema: dict, args: dict, validator_cls, schema_error) -> str:
    if _refers_outside(schema):
        return 'external_schema_ref_blocked'
    try:
        errors = validator_cls(schema).iter_errors(args)
        found = sorted(errors, key=lambda err: list(err.absolute_path))
    except (schema_error, TypeError, ValueError):
        return 'schema_invalid'
    if not found:
        return ''
    head = found[0]
    return f"json_schema:{head.validator or 'invalid'}:depth_{len(list(head.absolute_path))}"


def _scope_problem(scope: dict, args: dict) -> str:
    if not scope.get('additional_properties', True):
        known = set(scope.get('argument_keys') or [])
        if any(str(key) not in known for key in args):
            return 'resource_scope_argument_key'
    pinned = scope.get('argument_constraints') or {}
    broken = [key for key, wanted in pinned.items() if key not in args or args.get(key) != wanted]
    return 'resource_scope_argument_constraint' if broken else ''


@dataclasses.dataclass(eq=False)
class CapabilityExecutor:
    """Issues single-use leases and runs leased reads, writing every outcome to the ledger."""

    registry: CapabilityRegistry
    runtime: context_runtime.ObserveRuntime
    evidence_store: EvidenceStore

    @staticmethod
    def actor_hash(actor_id: str) -> str:
        raw_actor = str(actor_id or 'anonymous')
        return hashlib.sha256(raw_actor.encode('utf-8', errors='replace')).hexdigest()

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

        effect = str(capability.get('side_effect') or 'read')
        mode = str(capability.get('required_mode') or 'readonly')
        schema = _dict_or_empty(capability.get('schema'))
        pinned_args = _dict_or_empty(profile.get('argument_constraints'))
        # A multiplexed tool hides many actions behind one name; with no pinned arguments a
        # single lease would allow every one of them.
        grantable = _effect_allowed(effect, mode, allow_write) and not _schema_too_risky(schema)
        grantable = grantable and _schema_accepted(
            Draft202012Validator, schema_exceptions.SchemaError, schema
        )
        grantable = grantable and bool(
            pinned_args or not (capability.get('metadata') or {}).get('multiplexed')
        )
        if grantable:
            return self._grant(trace, actor_id, brain, capability, profile, allow_write, schema)
        return None

    def _grant(self, trace, actor_id, brain, capability, profile, allow_write, contract):
        """Record the lease row and build the lease object; None when the runtime refuses."""
        actor = self.actor_hash(actor_id)
        side_effect = str(capability.get('side_effect') or 'read')
        pinned_args = _dict_or_empty(profile.get('argument_constraints'))
        argument_scope = _lease_scope(contract, pinned_args, profile)
        ttl = _clamped_int(profile, 'lease_ttl_seconds', 120, 5, 900)
        cap_id = capability['capability_id']
        revision = capability['capability_revision']
        digest = capability['schema_hash']
        lease_row = self.runtime.create_capability_lease(
            trace, cap_id, revision, digest, actor, side_effect, argument_scope, ttl
        )
        if not lease_row:
            return None
        fallback_profile = 'write-default' if allow_write else 'readonly-default'
        return CapabilityLease(
            lease_id=lease_row,
            capability_id=cap_id,
            capability_name=capability['name'],
            revision=revision,
            schema_hash=digest,
            schema=contract,
            task_id=trace.task_id,
            step_id=trace.step_id,
            actor_hash=actor,
            allowed_effect=side_effect,
            resource_scope=argument_scope,
            expires_at=ttl + time.time(),
            brain=str(brain),
            profile_id=str(profile.get('id') or fallback_profile)[:120],
            **_evidence_limits(profile),
        )

    def _validate(self, lease: CapabilityLease, args: Any) -> tuple[bool, str]:
        """(True, '') when args fit the lease's schema and scope, otherwise (False, reason)."""
        from jsonschema import Draft202012Validator  # lazy, see the module docstring
        from jsonschema import exceptions as schema_exceptions

        scope, bad_schema = lease.resource_scope, schema_exceptions.SchemaError
        reason = _shape_problem(args, scope)
        reason = reason or _schema_problem(lease.schema, args, Draft202012Validator, bad_schema)
        reason = reason or _scope_problem(scope, args)
        return not reason, reason

    def _lease_matches(self, trace, actor_id, lease) -> bool:
        if not trace or (trace.task_id, trace.step_id) != (lease.task_id, lease.step_id):
            return False
        if self.actor_hash(actor_id) != lease.actor_hash:
            return False
        return time.time() < lease.expires_at

    def _revision_drifted(self, trace, lease) -> bool:
        """True, after revoking the lease, when the registry no longer holds the pinned revision."""
        found = self.registry.get_capabilities([lease.capability_id], lease.brain)
        current = found[0] if len(found) == 1 else None
        pins = (lease.revision, lease.schema_hash)
        held = None
        if current is not None:
            held = (current.get('capability_revision'), current.get('schema_hash'))
        if held == pins:
            return False
        self.runtime.revoke_capability_lease(trace, lease.lease_id, 'capability_revision_mismatch')
        seen = found[0].get('capability_revision') if found else 'missing'
        detail = dict(lease_id=lease.lease_id, capability_id=lease.capability_id)
        detail.update(pinned_revision=lease.revision, current_revision=seen)
        self.runtime.record_runtime_event(trace, 'lease.revision_mismatch', detail)
        return True

    def _reuse(self, trace, lease, digest) -> InvocationResult | None:
        """An earlier successful read with identical arguments whose evidence is still valid."""
        ledger = self.runtime
        wanted = (lease.capability_id, lease.revision, digest)
        earlier = ledger.find_reusable_read(trace.task_id, *wanted)
        if not earlier:
            return None
        kept = self.evidence_store.get_valid(str(earlier.get('id') or ''))
        if kept is None:
            return None
        ledger.revoke_capability_lease(trace, lease.lease_id, 'valid_evidence_reused')
        note = dict(evidence_id=kept.id, capability_id=lease.capability_id)
        note.update(capability_revision=lease.revision, args_hash=digest)
        ledger.record_runtime_event(trace, 'evidence.reused', note)
        return _succeeded(lease, kept, str(earlier.get('invocation_id') or ''))

    def _reject_arguments(self, trace, lease, reason) -> InvocationResult:
        self.runtime.revoke_capability_lease(trace, lease.lease_id, reason)
        detail = dict(lease_id=lease.lease_id, capability_id=lease.capability_id, error_code=reason)
        self.runtime.record_runtime_event(trace, 'arguments.rejected', detail)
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
        _ok, reason = self._validate(lease, args)
        if reason:
            return self._reject_arguments(trace, lease, reason)
        if self._revision_drifted(trace, lease):
            return _refused(_MSG_REVISION, 'capability_revision_mismatch')
        digest = arguments_hash(args)
        reused = self._reuse(trace, lease, digest)
        if reused is not None:
            return reused
        ledger = self.runtime
        pins = (lease.capability_id, lease.revision, lease.schema_hash, lease.actor_hash)
        claimed = ledger.claim_read_invocation(trace, lease.lease_id, *pins, digest)
        if not claimed:
            return _refused(_MSG_CLAIM, 'lease_claim_failed')

        def close_row(status, code='', evidence_id=None):
            row = (trace, claimed, lease.lease_id, status)
            if evidence_id is None:
                return ledger.finish_read_invocation(*row, error_code=code)
            return ledger.finish_read_invocation(*row, evidence_id)

        def failure(message, code, status='FAILED_FINAL'):
            close_row(status, code)
            return InvocationResult(status, message, invocation_id=claimed, error_code=code)

        try:
            output = await asyncio.wait_for(route_call(args), timeout=lease.timeout_seconds)
        except (asyncio.CancelledError, Exception) as crash:
            if not isinstance(crash, asyncio.CancelledError):
                if isinstance(crash, TimeoutError):
                    return failure(_MSG_TIMEOUT, 'tool_timeout', status='TIMEOUT')
                return failure(_MSG_CRASH, f'tool_exception:{type(crash).__name__}')
            # The owner hit stop: the ledger row is closed first and the cancel then goes on,
            # so no RUNNING/INVOKING row is left behind forever.
            close_row('FAILED_FINAL', 'cancelled')
            raise
        if str(output).startswith('ERROR:'):
            return failure(str(output)[:2000], 'tool_returned_error')
        tags = dict(capability_id=lease.capability_id, capability_revision=lease.revision)
        tags.update(profile_id=lease.profile_id, executor_policy=EXECUTOR_POLICY_VERSION)
        source = f'{lease.capability_id}:{lease.revision}'
        sizes = {field: getattr(lease, field) for field, *_bounds in _PROFILE_BOUNDS}
        try:
            stored = self.evidence_store.put(
                trace, 'capability_read', source, output, metadata=tags, **sizes
            )
        except Exception as crash:
            return failure(_MSG_STORE, str(crash)[:120] or type(crash).__name__)
        if close_row('SUCCEEDED', evidence_id=stored.id):
            return _succeeded(lease, stored, claimed)
        unfinished = _MSG_UNFINALIZED.format(ref=stored.ref)
        code = 'invocation_finalize_failed'
        return InvocationResult('FAILED_FINAL', unfinished, claimed, stored, code)
