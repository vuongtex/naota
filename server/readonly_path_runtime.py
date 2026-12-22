"""Read-only canary path (adaptive runtime phase 6): one capability, two model rounds.

Every admission check runs before any model call. Only a single allowlisted capability has its
schema shown to the model, the gateway hands out a one-shot lease for it, and the token quota is
reserved up front for exactly two rounds (arguments, then the final answer).
"""

from __future__ import annotations

import asyncio, contextlib, fnmatch, math, unicodedata  # noqa: E401
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Any

import capability_resolver, context_compiler, context_runtime, fast_path_runtime, lang as lang_mod, lang_registry, lexicon  # noqa: E401
from capability_executor import CapabilityExecutor, CapabilityLease

READONLY_POLICY_VERSION = 'readonly-single-step-v1'
Discoverer = Callable[[str, str], Awaitable[tuple[list[dict], dict]]]

_READ_EFFECTS = ('none', 'read')
_READ_EFFECT_SET = frozenset(_READ_EFFECTS)
_NOT_SENT = 'Naota chưa gửi model call hoặc gọi tool.'
_MSG_ARGS_BUDGET = 'Request vượt context budget đã xác minh cho vòng lập arguments. ' + _NOT_SENT
_MSG_FINAL_BUDGET = 'Evidence capsule dự kiến vượt context budget của vòng tổng hợp. ' + _NOT_SENT
_MSG_HARD_LIMIT = 'Request vượt hard context limit đã xác minh. Naota chưa gửi model call nào.'
_MSG_NO_QUOTA = (
    'Model hiện tại không còn đủ ngân sách token cho hai vòng kiểm soát. '
    'Naota chưa gửi request; bạn chờ hết cửa sổ quota hoặc đổi model/provider.'
)
_MSG_LEASE = 'Capability không đạt policy lease read-only. Naota chưa gọi model hoặc tool.'
# Worst-case evidence used to size the final round before anything has been read.
_PLACEHOLDER_REF = 'evidence://task/placeholder/step/placeholder/ev_placeholder'


def _int(value, default=0) -> int:
    """int(value), or int(default) when value cannot be converted."""
    with contextlib.suppress(TypeError, ValueError, OverflowError):
        return int(value)
    return int(default)


def _norm(text: str) -> str:
    """Casefold, drop diacritics and squeeze spaces.

    NFKD does not split the Vietnamese "đ", so it is mapped by hand first (same as
    fast_path_runtime._norm); otherwise write phrases like "dat lich" would never match.
    """
    plain = str(text or '').replace('đ', 'd').replace('Đ', 'D')
    decomposed = unicodedata.normalize('NFKD', plain.casefold())
    bare = ''.join(ch for ch in decomposed if not unicodedata.combining(ch))
    return ' '.join(bare.split())


def _cong_chi_doc(normalized: str, raw: str, lang: str = '') -> str:
    """Why this message must take the full path, or '' when both read-only gates pass.

    The phrase lists live in server/lexicon/<code>.py. This gate widens what the model may do,
    so when the language is not known for sure it checks the lists of EVERY language (the safe
    direction), the same fallback as fast_path_runtime.FastIntentClassifier.
    """
    code = lang_registry.chuan_hoa(lang) or lang_mod.detect(raw)[0]
    chosen = lexicon.get(code)
    if chosen is not None:
        vocabularies = [chosen]
    else:
        vocabularies = [lexicon.get(other) for other in lexicon.ma_list()]
    for vocab in filter(None, vocabularies):
        if vocab.STATE_REF.search(normalized):
            return 'conversation_state_required'
        if vocab.WRITE_INTENT.search(normalized):
            return 'write_intent'
    return ''


def _bounded(value: float, low: float, high: float) -> float:
    return max(low, min(value, high))


def _strings(values, fallback) -> tuple[str, ...]:
    return tuple(str(item) for item in (values or fallback))


def _profile_rank(profile: dict) -> tuple:
    """Sort key: higher priority first, then longer (more specific) patterns, then id."""
    priority = _int(profile.get('priority'), 0)
    id_pattern_len = len(str(profile.get('capability_id_pattern') or ''))
    name_pattern_len = len(str(profile.get('name_pattern') or ''))
    return -priority, -id_pattern_len, -name_pattern_len, str(profile.get('id') or '')


@dataclass(frozen=True)
class ReadonlyPolicy:
    # rollout: which turns are eligible
    version: str
    mode: str
    salt: str
    allocation_basis_points: int
    channels: tuple[str, ...]
    provider_kinds: tuple[str, ...]
    # what the single read may use, and what it may cost
    capability_profiles: tuple[dict, ...]
    min_resolver_score: float
    registry_max_age_seconds: int
    quota_policy: fast_path_runtime.CanaryPolicy
    estimator_safety_factor: float

    @classmethod
    def from_settings(cls, settings: dict) -> 'ReadonlyPolicy':
        runtime_cfg = (settings or {}).get('context_runtime') or {}
        section = runtime_cfg.get('readonly_canary')
        if not isinstance(section, dict):
            section = {}
        configured_mode = section.get('mode', runtime_cfg.get('mode', 'off'))
        # Quota profiles fall back to the general canary section when this one has none.
        quota_profiles = section.get('quota_profiles')
        if not quota_profiles:
            quota_profiles = (runtime_cfg.get('canary') or {}).get('quota_profiles') or []
        canary_view = {**section, 'quota_profiles': quota_profiles}
        runtime_view = {'mode': configured_mode, 'canary': canary_view}
        quota_rules = fast_path_runtime.CanaryPolicy.from_settings(
            {'context_runtime': runtime_view}
        )
        profiles = []
        for entry in section.get('capability_profiles') or []:
            if isinstance(entry, dict) and str(entry.get('id') or '').strip():
                profiles.append(dict(entry))
        allocation = int(section.get('allocation_basis_points') or 0)
        max_age = int(section.get('registry_max_age_seconds') or 900)
        min_score = float(section.get('min_resolver_score') or 0.45)
        safety = float(section.get('estimator_safety_factor') or 1.35)
        return cls(
            mode=str(configured_mode).lower(),
            allocation_basis_points=_bounded(allocation, 0, 10_000),
            salt=str(section.get('salt') or READONLY_POLICY_VERSION),
            channels=_strings(section.get('channels'), ['dashboard']),
            provider_kinds=_strings(section.get('provider_kinds'), ['api']),
            registry_max_age_seconds=max(1, max_age),
            min_resolver_score=_bounded(min_score, 0.0, 1.0),
            estimator_safety_factor=_bounded(safety, 1.0, 3.0),
            capability_profiles=tuple(profiles),
            quota_policy=quota_rules,
            version=str(section.get('policy_version') or READONLY_POLICY_VERSION)[:120],
        )

    def profile_for(self, capability: dict) -> dict | None:
        """Most specific allowlist profile matching the capability, or None."""
        fields = [
            ('source_type', str(capability.get('source_type') or '')),
            ('name_pattern', str(capability.get('name') or '')),
            ('capability_id_pattern', str(capability.get('capability_id') or '')),
        ]

        def fits(profile: dict) -> bool:
            return all(fnmatch.fnmatchcase(v, str(profile.get(k) or '*')) for k, v in fields)

        candidates = [profile for profile in self.capability_profiles if fits(profile)]
        best = min(candidates, key=_profile_rank, default=None)
        return None if best is None else dict(best)


@dataclass(frozen=True)
class ReadonlyPathPlan:
    action: str
    reason: str
    execution_path: str = 'unassigned'
    bucket: int | None = None
    policy_version: str = READONLY_POLICY_VERSION
    rejection_message: str = ''
    # set only on an admitted plan
    lease: CapabilityLease | None = None
    tool_spec: dict | None = None
    route_call: Callable[[dict], Awaitable[Any]] | None = None
    messages: tuple[dict, ...] = ()
    compile_request: context_compiler.CompileRequest | None = None
    reservation_id: str = ''
    reserved_input_tokens: int = 0
    reserved_output_tokens: int = 0
    estimated_input_tokens: int = 0


def _plan(policy, action, reason, bucket=None, lane='unassigned', message='') -> ReadonlyPathPlan:
    """A plan stamped with the policy version; every other field keeps its default."""
    stamp = {'bucket': bucket, 'policy_version': policy.version, 'rejection_message': message}
    return ReadonlyPathPlan(action, reason, lane, **stamp)


def _schema_drifted(registry, tool, route_entry, capability) -> bool:
    """True when the live tool is gone or its schema no longer matches the registry record."""
    live_hash = registry.schema_hash((tool or {}).get('schema') or {})
    return not tool or not route_entry or live_hash != capability.get('schema_hash')


def _round_fits(compiled, single_tool: bool) -> bool:
    """Did a compile pass preflight? The arguments round must also expose exactly one tool."""
    usable = compiled.status == 'compiled' and compiled.capsule is not None
    facts = compiled.trace_report if usable else {}
    lone_tool = facts.get('path') == 'tool' and facts.get('selected_count') == 1
    shape_ok = lone_tool or not single_tool
    return usable and shape_ok and facts.get('preflight_decision') == 'would_allow'


def _route_is_readonly(route_entry: dict) -> bool:
    effect = str(route_entry.get('effect') or 'read')
    needed_mode = str(route_entry.get('required_mode') or 'readonly')
    read_only = effect in _READ_EFFECTS and needed_mode == 'readonly'
    return read_only and callable(route_entry.get('call'))


def _outside_canary(policy: ReadonlyPolicy, slot: int, channel: str, provider_kind: str) -> str:
    """Reason this turn is not part of the canary at all, or ''."""
    if policy.mode not in ('canary', 'on'):
        return 'mode_not_canary'
    if slot >= policy.allocation_basis_points:
        return 'outside_allocation'
    route_allowed = channel in policy.channels and provider_kind in policy.provider_kinds
    return '' if route_allowed else 'route_not_allowed'


def _resolution_problem(resolution: dict, picked: list, min_score: float) -> str:
    """Why the resolver output is not exactly one confident read capability, or ''."""
    if not picked:
        return 'no_read_capability'
    if len(picked) > 1:
        return 'read_capability_ambiguous'
    if resolution.get('miss_class'):
        return 'higher_ranked_capability_blocked'
    if float(picked[0].get('score') or 0) < min_score:
        return 'resolver_score_too_low'
    return ''


@dataclass(eq=False)
class ReadonlyPathCanary:
    """Admission for the read-only path; arguments are positional in the order listed."""

    registry: Any
    resolver: Any
    compiler: Any
    runtime: Any
    executor: CapabilityExecutor
    settings_reader: Callable[[], dict]
    discoverer: Discoverer

    # ---- pinning ----

    def _pin(self, trace, lane, slot, policy, why) -> str:
        return self.runtime.pin_execution_path(trace, lane, slot, policy.version, why)

    def _pinned(self, trace, policy, slot, lane, action, why, message=''):
        """Pin the task to a lane (when there is a trace) and return a plan carrying that lane."""
        lane_taken = self._pin(trace, lane, slot, policy, why) if trace else lane
        return _plan(policy, action, why, slot, lane_taken, message)

    # ---- registry and discovery ----

    async def _attempt(self, trace, mode: str, work):
        """(True, await work()) or (False, None) once it raised.

        The failure is recorded as a discovery event for mode; an empty mode records nothing.
        """
        try:
            return True, await work()
        except Exception as exc:
            if mode:
                details = {'mode': mode, 'error_type': type(exc).__name__}
                self.runtime.record_runtime_event(trace, 'readonly.discovery_failed', details)
            return False, None

    async def _refresh_full(self, trace, brain: str, why: str):
        """Rediscover every tool and refresh the registry; False if that failed."""

        async def work():
            tools, route = await self.discoverer('refresh_full', brain)
            # refresh_tools takes the registry lock and writes SQLite, so it is kept off the
            # event loop; a big source change would otherwise freeze every chat request.
            outcome = await asyncio.to_thread(self.registry.refresh_tools, brain, tools, route)
            latest = str(outcome.get('revision') or self.registry.revision(brain))
            unchanged = latest == trace.registry_revision
            return unchanged or self.runtime.rebase_registry_revision(trace, latest, why)

        done, result = await self._attempt(trace, 'full', work)
        return result if done else False

    def _registry_stale(self, trace, brain: str, policy: ReadonlyPolicy) -> bool:
        status = self.registry.inventory_status(brain)
        age = status.get('age_seconds')
        current = bool(status.get('ready')) and age is not None
        current = current and not age > policy.registry_max_age_seconds
        return not (current and status.get('revision') == trace.registry_revision)

    async def _live_route(self, trace, brain: str, capability: dict, mode: str):
        """(ok, tool entry, route entry) for the capability as discovery reports it right now."""

        async def work():
            tools, route = await self.discoverer('readonly', brain)
            name = capability['name']
            same = [item for item in tools if str(item.get('fn') or item.get('name') or '') == name]
            return (same[-1] if same else None), route.get(name)

        done, pair = await self._attempt(trace, mode, work)
        return (True, *pair) if done else (False, None, None)

    def _resolve_one(
        self, trace, objective: str, brain: str, channel: str, policy: ReadonlyPolicy
    ) -> tuple[dict | None, dict, str]:
        """Resolve the objective to exactly one read-only capability record.

        Returns (capability or None, resolution, error code or '').
        """
        actor = capability_resolver.ActorPolicy(
            mode='readonly', channel=channel, allowed_effects=_READ_EFFECT_SET
        )
        resolution = self.resolver.resolve(objective, brain, actor)
        picked = resolution.get('selected') or []
        summary = {
            'policy_version': resolution.get('policy_version') or '',
            'registry_revision': resolution.get('registry_revision') or '',
            'candidate_count': resolution.get('candidate_count', 0),
            'selected_count': len(picked),
            'miss_class': resolution.get('miss_class') or '',
        }
        self.runtime.record_runtime_event(trace, 'resolver.readonly', summary)
        problem = _resolution_problem(resolution, picked, policy.min_resolver_score)
        if problem:
            return None, resolution, problem
        records = self.registry.get_capabilities([picked[0]['capability_id']], brain)
        record = records[0] if len(records) == 1 else None
        if record is None:
            return None, resolution, 'registry_record_missing'
        readonly = record.get('side_effect') in _READ_EFFECTS
        if readonly and record.get('required_mode') == 'readonly':
            return record, resolution, ''
        return None, resolution, 'capability_not_readonly'

    async def _resolve(self, trace, objective, brain, channel, policy):
        return await asyncio.to_thread(self._resolve_one, trace, objective, brain, channel, policy)

    # ---- admission ----

    def _load_policy(self) -> ReadonlyPolicy:
        with contextlib.suppress(Exception):
            return ReadonlyPolicy.from_settings(self.settings_reader() or {})
        return ReadonlyPolicy.from_settings({})

    async def _confirm_live_tool(self, query, found):
        """Make sure the live tool still matches the resolved capability.

        query is (trace, objective, brain, channel, policy) and found is
        (capability, resolution, profile). On schema drift the registry is refreshed
        once and the objective resolved again. Returns (found, route entry, fallback reason);
        a non-empty reason means take the legacy path.
        """
        trace, brain, policy = query[0], query[2], query[4]
        ok, tool, route_entry = await self._live_route(trace, brain, found[0], 'readonly')
        if not ok:
            return found, None, 'readonly_discovery_failed'
        if not _schema_drifted(self.registry, tool, route_entry, found[0]):
            return found, route_entry, ''
        if not await self._refresh_full(trace, brain, 'schema_revision_mismatch'):
            return found, None, 'schema_refresh_failed'
        fresh, resolution, problem = await self._resolve(*query)
        if problem or fresh is None:
            return found, None, 'schema_reresolve_failed'
        allowed = policy.profile_for(fresh)
        if allowed is None:
            return found, None, 'reresolved_capability_not_allowlisted'
        found = (fresh, resolution, allowed)
        # The second look records no discovery event, only its own fallback reason.
        ok, tool, route_entry = await self._live_route(trace, brain, fresh, '')
        if not ok:
            return found, None, 'readonly_rediscovery_failed'
        if _schema_drifted(self.registry, tool, route_entry, fresh):
            return found, None, 'schema_revision_unstable'
        return found, route_entry, ''

    def _placeholder_evidence(self, request, capability, excerpt_chars):
        """Compile the final round with a worst-case evidence capsule to size its budget."""
        return self.compiler.compile_evidence_final(
            request,
            {
                'evidence_ref': _PLACEHOLDER_REF,
                'source_type': 'capability_read',
                'capability_id': capability['capability_id'],
                'capability_name': capability['name'],
                'capability_revision': capability['capability_revision'],
                'content_hash': '0' * 64,
                # JSON escaping doubles each backslash, so this over-reserves on purpose.
                'excerpt': '\\' * excerpt_chars,
            },
        )

    async def prepare(
        self,
        trace: context_runtime.TurnTrace | None,
        objective: str,
        brain: str,
        channel: str,
        provider: str,
        model: str,
        provider_kind: str,
        actor_id: str,
        has_attachments: bool = False,
        lang: str = '',
    ) -> ReadonlyPathPlan:
        policy = self._load_policy()
        slot, skip = None, 'trace_unavailable'
        if trace:
            slot = fast_path_runtime.stable_bucket(trace.session_id, policy.salt)
            skip = _outside_canary(policy, slot, channel, provider_kind)
        if skip:
            return _plan(policy, 'not_applicable', skip, slot)

        def fallback(why):
            return self._pinned(trace, policy, slot, 'legacy', 'legacy', why)

        def refuse(why, message):
            return self._pinned(trace, policy, slot, 'readonly', 'reject', why, message)

        gate = 'attachment_present'
        if not has_attachments:
            gate = _cong_chi_doc(_norm(objective), objective, lang)
        if gate:
            return fallback(gate)
        quota = policy.quota_policy.quota_rule(provider, model)
        if quota is None or not self.executor.evidence_store.ready():
            return fallback('hard_quota_unknown' if quota is None else 'evidence_store_unavailable')

        stale = self._registry_stale(trace, brain, policy)
        if stale and not await self._refresh_full(trace, brain, 'readonly_preflight_refresh'):
            return fallback('registry_refresh_failed')

        query = (trace, objective, brain, channel, policy)
        capability, resolution, problem = await self._resolve(*query)
        if problem == 'no_read_capability':
            return _plan(policy, 'not_applicable', problem, slot)
        if problem:
            return fallback(problem)
        allowed = policy.profile_for(capability)
        if allowed is None:
            return fallback('capability_not_allowlisted')

        picked = (capability, resolution, allowed)
        found, route_entry, problem = await self._confirm_live_tool(query, picked)
        if problem:
            return fallback(problem)
        capability, resolution, allowed = found
        if not _route_is_readonly(route_entry):
            return fallback('readonly_route_invalid')

        request = context_compiler.CompileRequest(
            task_id=trace.task_id,
            step_id=trace.step_id,
            objective=objective,
            brain=brain,
            channel=channel,
            provider=provider,
            model=model,
            model_kind=provider_kind,
            rolling_tpm_remaining=quota.rolling_tpm,
            hard_max_input_tokens=quota.hard_max_input_tokens,
            reserved_output_tokens=quota.reserved_output_tokens,
            execution_mode='canary',
            # #1349: the owner profile is part of the answer round, not the arguments round;
            # the placeholder compile below is what reserves room for it.
            profile=context_compiler.owner_profile(),
        )
        args_round = self.compiler.compile_canary(request, resolution)
        if not _round_fits(args_round, single_tool=True):
            return refuse('readonly_compile_rejected', _MSG_ARGS_BUDGET)
        excerpt_chars = _bounded(_int(allowed.get('excerpt_chars'), 4000), 500, 20_000)
        answer_round = self._placeholder_evidence(request, capability, excerpt_chars)
        if not _round_fits(answer_round, single_tool=False):
            return refuse('readonly_final_compile_rejected', _MSG_FINAL_BUDGET)

        per_round = [
            max(1, int(compiled.trace_report.get('estimated_input_tokens') or 0))
            for compiled in (args_round, answer_round)
        ]
        if max(per_round) > quota.hard_max_input_tokens:
            return refuse('hard_input_limit', _MSG_HARD_LIMIT)
        total_estimate = sum(per_round)
        input_reserve = int(math.ceil(total_estimate * policy.estimator_safety_factor))
        output_reserve = 2 * quota.reserved_output_tokens

        lane = self._pin(trace, 'readonly', slot, policy, 'readonly_admission_candidate')
        if lane != 'readonly':
            return _plan(policy, 'legacy', 'task_already_pinned', slot, lane)
        budget = (input_reserve, output_reserve, quota.rolling_tpm, quota.window_seconds)
        grant = self.runtime.admit_quota(trace, provider, model, *budget)
        if not grant.allowed:
            return _plan(policy, 'reject', grant.reason, slot, 'readonly', _MSG_NO_QUOTA)
        lease = self.executor.issue_lease(trace, actor_id, brain, capability, allowed)
        if lease is not None:
            prompt = args_round.capsule.rendered_request
            granted = _plan(policy, 'execute', 'admitted', slot, 'readonly')
            return replace(
                granted,
                messages=tuple(prompt.get('messages') or []),
                tool_spec=(prompt.get('tools') or [None])[0],
                lease=lease,
                route_call=route_entry['call'],
                compile_request=request,
                reservation_id=grant.reservation_id,
                estimated_input_tokens=total_estimate,
                reserved_input_tokens=input_reserve,
                reserved_output_tokens=output_reserve,
            )
        self.runtime.release_quota(trace, grant.reservation_id, 'lease_issue_failed')
        return _plan(policy, 'reject', 'lease_issue_failed', slot, 'readonly', _MSG_LEASE)
