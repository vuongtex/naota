"""Phase 8 of the adaptive runtime: extra context sources for chats on the API path.

Three sources are rolled out to a share of sessions, each on its own switch, and each one that
fails simply drops out: the structured state of the conversation, memory recalled from the brain
and a skill loaded on demand. What they add is handed to ContextCompiler, which makes the final
cut against the budget and keeps a note of where each piece came from.
"""

from __future__ import annotations

import fnmatch, functools, hashlib, json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import context_compiler, context_runtime, limit_learner, localefmt, model_limits
from conversation_state import ConversationStateStore
from lazy_skill_runtime import LazySkillSource
from memory_index import MemoryIndex

PHASE8_POLICY_VERSION = 'adaptive-context-sources-v1'

# Each source with the settings key of its rollout policy; sources are tried in this order.
_SOURCE_KEYS = (
    ('conversation_state', 'conversation_state_canary'),
    ('memory', 'memory_canary'),
    ('skill', 'lazy_skill_canary'),
)

# Which settings field holds an API key, and for which provider.
_KEY_FIELDS = (
    ('openrouter_key', 'openrouter'),
    ('openai_api_key', 'openai'),
    ('gemini_api_key', 'gemini'),
    ('groq_api_key', 'groq'),
    ('deepseek_api_key', 'deepseek'),
    ('anthropic_api_key', 'anthropic'),
)

_TRANSCRIPT_CHARS = 1800

# Hand-tuned policy fields: (field, type, default, lowest, highest).
_TUNABLES = (
    ('recent_messages', int, 6, 2, 20),
    ('max_items', int, 6, 1, 12),
    ('min_confidence', float, 0.38, 0.0, 1.0),
    ('max_body_chars', int, 12000, 1000, 40000),
)


def stable_bucket(session_id: str, salt: str) -> int:
    digest = hashlib.sha256((salt + '|' + session_id).encode('utf-8', errors='replace')).digest()
    return int.from_bytes(digest[:8], 'big') % 10_000


def _bounded(number, low, high):
    # The upper bound is applied before the lower one, which sends a NaN to `low`.
    return max(low, min(number, high))


def _coerce(cast, raw, fallback):
    """`cast(raw)`; when a hand-edited value ("abc", "high") will not convert, `cast(fallback)`."""
    try:
        return cast(raw)
    except (TypeError, ValueError, OverflowError):
        return cast(fallback)


def _typed_numbers(read):
    """What `read()` gives, or None when a hand-typed number in it will not convert."""
    try:
        return read()
    except (TypeError, ValueError):
        return None


def _runtime_section(settings):
    return (settings or {}).get('context_runtime') or {}


def _pinned_item(
    name: str, text: str, source_ref: str, tokenizer, trust: str
) -> context_compiler.ContextItem:
    """An item the compiler has to keep, scored at the top on every axis."""
    return context_compiler.ContextItem(
        id=name,
        kind=name,
        content=text,
        source_ref=source_ref,
        token_cost=tokenizer.count_text(text),
        relevance=1.0,
        confidence=1.0,
        authority=1.0,
        freshness=1.0,
        required=True,
        trust=trust,
    )


def _reply_language() -> str:
    try:
        return localefmt.ngon_ngu_tra_loi()
    except Exception:  # noqa: BLE001 - without a language the original descriptions are used
        return ''


@dataclass(frozen=True)
class FeaturePolicy:
    name: str
    version: str
    allocation_basis_points: int  # share of sessions let in, out of 10 000
    salt: str
    channels: tuple[str, ...]
    provider_kinds: tuple[str, ...]  # e.g. ('api',): which engine families take part
    recent_messages: int = 6
    max_items: int = 6
    min_confidence: float = 0.38  # lowest recall score the memory search still returns
    max_body_chars: int = 12000

    @classmethod
    def from_settings(cls, settings: dict, key: str) -> FeaturePolicy:
        # These values are typed in by hand, so a wrong one has to end on the safe default
        # (allocation 0) rather than break the chat turn.
        section = _runtime_section(settings)
        cfg = section.get(key) if isinstance(section, dict) else None
        if not isinstance(cfg, dict):
            cfg = {}
        tag = f'{key}-v1'
        share = _coerce(int, cfg.get('allocation_basis_points', 0) or 0, 0)
        tuned = {
            name: _bounded(_coerce(cast, cfg.get(name) or default, default), low, high)
            for name, cast, default, low, high in _TUNABLES
        }
        return cls(
            name=key,
            version=str(cfg.get('policy_version') or tag),
            allocation_basis_points=_bounded(share, 0, 10_000),
            salt=str(cfg.get('salt') or tag),
            channels=tuple(map(str, cfg.get('channels') or ['dashboard'])),
            provider_kinds=tuple(map(str, cfg.get('provider_kinds') or ['api'])),
            **tuned,
        )

    def assigned(
        self, mode: str, session_id: str, channel: str, provider_kind: str
    ) -> tuple[bool, int, str]:
        slot = stable_bucket(session_id, self.salt)
        gates = (
            (mode in ('canary', 'on'), 'mode_not_canary'),
            (slot < self.allocation_basis_points, 'outside_allocation'),
            (channel in self.channels, 'channel_not_allowed'),
            (provider_kind in self.provider_kinds, 'provider_kind_not_allowed'),
        )
        refusal = next((why for passed, why in gates if not passed), None)
        return refusal is None, slot, refusal or 'assigned'


@dataclass(frozen=True)
class AdaptiveContextPlan:
    action: str
    reason: str
    system_prompt: str = ''
    state_applied: bool = False
    memory_applied: bool = False
    skill_applied: bool = False  # the turn carried a skill picked for it
    feature_status: dict = field(default_factory=dict)
    compiler_report: dict = field(default_factory=dict)
    # Shown to the user when action is "reject"; left empty otherwise.
    rejection_message: str = ''
    # When the caller asks for `stable_system=True`, the part that changes each turn (state,
    # recalled memory, chosen skill) stays out of `system_prompt` and comes back here, to be
    # placed before the user message (#1329).
    turn_context: str = ''


def _legacy(why: str, status: dict, **report) -> AdaptiveContextPlan:
    return AdaptiveContextPlan('legacy', why, feature_status=status, **report)


def _trace_ids(trace, session_id: str) -> tuple:
    """(task id, step id) for the compile request; without a trace, ids derived from the session."""
    if not trace:
        return 'phase8-' + hashlib.sha256(session_id.encode()).hexdigest()[:16], 'context'
    return trace.task_id, trace.step_id


@dataclass(frozen=True)
class _Turn:
    """Everything `prepare` was called with, carried as one value."""

    trace: context_runtime.TurnTrace | None
    objective: str
    brain: str | Path
    session_id: str
    messages: list[dict]
    channel: str
    provider: str
    model: str
    provider_kind: str
    base_prompt_builder: Callable[[bool, bool], str]
    stable_system: bool
    lang: str


def _declared_ceiling(cfg: dict, rule_id: str) -> dict | None:
    """A context ceiling the operator declared, as a soft budget for the compiler."""
    numbers = _typed_numbers(
        lambda: (
            max(int(cfg.get('reserved_output_tokens') or 0), 1),
            int(cfg.get('context_window') or 0),
            int(cfg.get('max_input_tokens') or 0),
        )
    )
    reserve, window, input_cap = numbers or (0, 0, 0)
    if input_cap <= 0 < window - reserve:
        input_cap = window - reserve
    # The per-minute window of these plans is not known and is not guessed, so rolling_tpm
    # is the ceiling itself and never becomes the binding limit.
    usable = numbers is not None and input_cap > 0
    return (
        dict(
            hard_input=input_cap,
            rolling_tpm=input_cap + reserve,
            reserved=reserve,
            id=rule_id,
            soft=True,
        )
        if usable
        else None
    )


def _declared_profiles(section) -> list:
    """Every quota profile declared under `context_sources` and `canary`, in that order."""
    found = []
    for owner in ('context_sources', 'canary'):
        block = section.get(owner)
        if isinstance(block, dict):
            found += [p for p in block.get('quota_profiles') or [] if isinstance(p, dict)]
    return found


def _profile_rule(entry: dict, position: int, provider_key: str, model_name: str):
    """(rank, budget) when this profile covers the provider and model with usable numbers."""
    glob = str(entry.get('model_pattern') or entry.get('model') or '')
    covers = (
        str(entry.get('provider') or '').casefold() == provider_key
        and bool(glob)
        and fnmatch.fnmatchcase(model_name, glob)
    )
    numbers = covers and _typed_numbers(
        lambda: (
            max(int(entry.get('reserved_output_tokens') or 0), 1),
            int(entry.get('max_input_tokens') or 0),
            int(entry.get('context_window') or 0),
            int(entry.get('rolling_tpm') or 0),
        )
    )
    reserve, input_cap, window, per_minute = numbers or (0, 0, 0, 0)
    if input_cap <= 0 < window - reserve:
        input_cap = window - reserve
    if min(input_cap, per_minute) <= 0:
        return None
    # Ranked by priority, then by how long the pattern is, then by coming first.
    rank = (int(entry.get('priority') or 0), len(glob), -position)
    rule_id = str(entry.get('id') or f'phase8-quota-{position + 1}')
    return rank, dict(hard_input=input_cap, rolling_tpm=per_minute, reserved=reserve, id=rule_id)


class AdaptiveContextCanary:
    def __init__(
        self,
        state_dir: str | Path,
        registry,
        compiler,
        runtime: context_runtime.ObserveRuntime,
        settings_reader: Callable[[], dict],
    ):
        # The three sources, built in this order; then what they and the compiler run on.
        self.state, self.memory, self.skills = (
            ConversationStateStore(state_dir),
            MemoryIndex(state_dir),
            LazySkillSource(registry),
        )
        self.registry, self.compiler, self.runtime = registry, compiler, runtime
        self.settings_reader = settings_reader

    # How big the compiled prompt may be

    @staticmethod
    def _subscription_quota(settings: dict) -> dict | None:
        """Budget for the engines that run on a plan (Claude Code, Codex).

        A plan has no published tokens-per-minute figure, so `_quota` never finds one, and
        without this budget anyone lacking an API key would stay on the legacy path forever.
        No commercial limit is assumed: the ceiling is only what the operator wrote in
        `context_runtime.subscription_context`, which ships with a default."""
        cfg = _runtime_section(settings).get('subscription_context')
        return _declared_ceiling(cfg, 'subscription-context') if isinstance(cfg, dict) else None

    @staticmethod
    def _api_context_quota(settings: dict) -> dict | None:
        """Fallback budget for API-key engines when no other limit is known.

        `_quota` takes hand-declared limits only, and `model_limits.KNOWN_LIMITS` covers Groq
        alone, so on OpenRouter, OpenAI, Gemini or Anthropic a chosen saving level would keep
        sending the full prompt while the page reported savings. The ceiling from
        `context_runtime.api_context` is SOFT: going over it only means the old path, never a
        refused turn based on a number we made up."""
        cfg = _runtime_section(settings).get('api_context')
        if isinstance(cfg, dict) and cfg.get('enabled', True):
            return _declared_ceiling(cfg, 'api-context')
        return None

    @staticmethod
    def _learned_quota(settings: dict, provider: str, model: str) -> dict | None:
        """Budget from a limit Naota picked up from the provider's own error messages.

        Nothing is guessed here: it is the number the provider just gave for this account, and
        that beats any table. It exists because the earlier order was the wrong way round:
        asking for a declared quota first turned the savings off exactly when the account was
        being throttled. Only limits that work as a per-request budget arrive here (tokens per
        minute, context window); `learned_token_limit` already leaves out request and daily caps."""
        cfg = _runtime_section(settings).get('learned_quota')
        if not isinstance(cfg, dict):
            cfg = {}
        learned = (
            limit_learner.learned_token_limit(provider, model) if cfg.get('enabled', True) else None
        )
        numbers = learned and _typed_numbers(
            lambda: (
                max(int(cfg.get('reserved_output_tokens') or 1200), 1),
                float(cfg.get('safety_factor') or 0.85),
            )
        )
        if not numbers:
            return None
        reserve, margin = numbers
        input_cap = int(learned.limit * _bounded(margin, 0.1, 0.99)) - reserve
        if input_cap > 0:
            source = 'learned:' + str(learned.source)
            return dict(
                hard_input=input_cap, rolling_tpm=learned.limit, reserved=reserve, id=source
            )
        return None

    @staticmethod
    def _quota(settings: dict, provider: str, model: str) -> dict | None:
        """The best quota profile the operator declared; commercial limits are never guessed."""
        provider_key = str(provider or '').casefold()
        model_name = str(model or '')
        best = None
        for position, entry in enumerate(_declared_profiles(_runtime_section(settings))):
            found = _profile_rule(entry, position, provider_key, model_name)
            if found is not None and (best is None or found[0] > best[0]):
                best = found
        return None if best is None else best[1]

    def _pick_budget(self, settings: dict, provider: str, model: str, on_plan: bool):
        """The first budget found, in this order: a quota declared by hand, a limit learned from
        errors, then one of our own ceilings. The operator's explicit choice leads; a learned
        figure is the provider speaking about this account, so it beats anything we wrote."""
        budget = self._quota(settings, provider, model)
        if budget is None:
            budget = self._learned_quota(settings, provider, model)
        if budget is None and on_plan:
            budget = self._subscription_quota(settings)
        elif budget is None:
            # An API-key engine with no known limit would otherwise never save a token. This
            # default is soft and only shapes the compile.
            budget = self._api_context_quota(settings)
        return budget

    def _configured_providers(self) -> tuple[str, ...]:
        """Providers the user holds a key for, so the hint names alternatives that really work.

        Only the presence of a key is looked at, never its value. The hint is optional, so a
        failure of any kind just gives an empty tuple."""
        try:
            keys = (self.settings_reader() or {}).get('model') or {}
        except Exception:  # noqa: BLE001 - see docstring
            return ()
        with_key = [provider for slot, provider in _KEY_FIELDS if str(keys.get(slot) or '').strip()]
        return tuple(with_key)

    # Pieces of context

    @staticmethod
    def _recent_item(
        session_id: str, messages: list[dict], count: int
    ) -> context_compiler.ContextItem | None:
        talk = [m for m in messages if m.get('role') in ('user', 'assistant') and m.get('content')]
        # The compiler already holds the current user message as a required item.
        if talk and talk[-1].get('role') == 'user':
            talk = talk[:-1]
        talk = talk[-count:]
        if not talk:
            return None
        rows = [
            {
                'role': str(m['role']),
                'content': str(m['content'])[:_TRANSCRIPT_CHARS],
                'source_ref': f'session:{session_id}:message:{int(m.get("id") or 0)}',
            }
            for m in talk
        ]
        text = 'Recent transcript window:\n' + json.dumps(
            rows, ensure_ascii=False, sort_keys=True, separators=(',', ':')
        )
        digest = hashlib.sha256(text.encode('utf-8', errors='replace')).hexdigest()
        return _pinned_item(
            'recent_transcript',
            text,
            f'transcript:{session_id}:{digest}',
            context_compiler.HeuristicTokenizer('state', 'recent'),
            'transcript',
        )

    def _add_state(self, session_id, brain, messages, policy, items, info):
        """Add the projected conversation state, returning `(snapshot, applied)`.

        The snapshot comes back even when a later step fails, so memory retrieval can still use
        its query terms."""
        snapshot, applied = None, False
        try:
            snapshot = self.state.rebuild(session_id, brain, messages)
            items.append(snapshot.context_item())
            tail = self._recent_item(session_id, messages, policy.recent_messages)
            items.extend([tail] if tail else [])
            info.update(applied=True, reason='projected', revision=snapshot.revision)
            applied = True
        except Exception as exc:  # noqa: BLE001 - a failing source only removes itself
            info['reason'] = 'projection_error:' + type(exc).__name__
        return snapshot, applied

    def _add_memory(self, brain, objective, snapshot, policy, items, info) -> bool:
        try:
            terms = snapshot.query_terms() if snapshot else []
            hits = self.memory.retrieve(
                brain,
                objective,
                active_state=terms,
                limit=policy.max_items,
                min_confidence=policy.min_confidence,
            )
            info.update(
                confidence=hits.confidence,
                coverage=hits.coverage,
                widened=hits.widened,
                stages=list(hits.stages),
                revision=hits.index_revision,
                record_count=len(hits.records),
                conflict_count=len(hits.conflicts),
            )
            if hits.fallback_required:
                info['reason'] = hits.fallback_reason
                return False
            items.extend(hits.context_items())
        except Exception as exc:  # noqa: BLE001 - a failing source only removes itself
            info['reason'] = 'retrieval_error:' + type(exc).__name__
            return False
        info.update(applied=True, reason='retrieved')
        return True

    def _add_skill(self, brain, objective, session_id, policy, on_plan, items, info) -> bool:
        try:
            # The language is the one in settings, not a guess from the latest message. Skill
            # scoring compares words, so descriptions should be in the question's language, but
            # detecting it every turn would change the manifest each message and keep rebuilding
            # the cache and registry. A wrong guess just scores the skill lower and lands on the
            # full router: a few tokens wasted, never a wrong answer.
            skill_lang = _reply_language()
            # Routing descriptions the owner tuned apply to API engines only. CLI engines read
            # .claude/skills on their own, and a turn must never see one skill described twice.
            overlay = getattr(self, 'routing_descriptions', None)
            custom = overlay(brain) if overlay and not on_plan else None
            choice = self.skills.resolve(
                brain,
                objective,
                max_body_chars=policy.max_body_chars,
                lang=skill_lang,
                descriptions=custom,
                session_key=str(session_id or ''),
            )
            info.update(
                reason=choice.reason,
                score=choice.score,
                runner_up_score=choice.runner_up_score,
                capability_id=choice.capability_id,
                slug=choice.slug,
                revision=choice.registry_revision,
            )
            usable = choice.action in ('load', 'none')
            if usable and choice.context_item:
                items.append(choice.context_item)
        except Exception as exc:  # noqa: BLE001 - a failing source only removes itself
            info['reason'] = 'skill_error:' + type(exc).__name__
            return False
        if usable:
            info['applied'] = True
        return usable

    def _over_budget_plan(self, report, budget, on_plan, provider, model, status):
        """What a turn becomes when the compiler refused its capsule."""
        fallback = functools.partial(_legacy, status=status, compiler_report=report)
        # When the budget is the cause, the legacy path is the wrong answer: it sends all of
        # CLAUDE.md and MEMORY.md, more than what was just refused, and the provider replies with
        # a puzzling limit error. That is how a 21,446-token turn got stuck on a 12,000 TPM Groq
        # plan.
        quota_reason = context_compiler.quota_block_reason(report)
        if not quota_reason:
            return fallback('compiler_rejected')
        if on_plan:
            # On a plan the ceiling is one we set in subscription_context. Refusing turns over it
            # would let a single low setting quietly kill the Claude Code path; only the
            # provider gets to say no.
            return fallback('subscription_soft_over_budget')
        if budget.get('soft'):
            # A soft budget is a number of ours, not the provider's: the turn takes the old
            # path and is never refused for it.
            return fallback('self_declared_soft_over_budget')
        wanted = sum(
            int(report.get(name) or 0)
            for name in ('estimated_input_tokens', 'reserved_output_tokens')
        )
        message = localefmt.chu(
            'Naota chưa gửi request vì biết trước là sẽ vượt hạn mức. ',
            'Naota did not send the request because it would exceed the limit. ',
        ) + model_limits.blocked_hint(provider, model, wanted, self._configured_providers())
        return AdaptiveContextPlan(
            'reject',
            quota_reason,
            feature_status=status,
            compiler_report=report,
            rejection_message=message,
        )

    # The call made for each chat turn

    def prepare(
        self,
        trace: context_runtime.TurnTrace | None,
        objective: str,
        brain: str | Path,
        session_id: str,
        messages: list[dict],
        channel: str,
        provider: str,
        model: str,
        provider_kind: str,
        base_prompt_builder: Callable[[bool, bool], str],
        stable_system: bool = False,
        lang: str = '',
    ) -> AdaptiveContextPlan:
        """Compile the context for one turn, or explain why the legacy path is taken.

        `stable_system` (#1329): the lane caches the system prompt as a single block, so
        `system_prompt` has to be the same across new chats and the changing part is returned in
        `turn_context`.

        `lang` (2026-11-15): a fixed reply language, or "" to follow the person. The small base
        of the API lane has no language block, so without it a language picked in Settings
        never reached a compiled capsule."""
        turn = _Turn(
            trace,
            objective,
            brain,
            session_id,
            messages,
            channel,
            provider,
            model,
            provider_kind,
            base_prompt_builder,
            stable_system,
            lang,
        )
        # The final safety net: an error outside the per-source guards (compile, settings,
        # trace events...) means legacy, never a broken turn.
        try:
            return self._prepare(turn)
        except Exception as exc:  # noqa: BLE001 - every turn must be able to fall back
            return AdaptiveContextPlan('legacy', 'prepare_error:' + type(exc).__name__)

    def _assign(self, conf: dict, turn: _Turn) -> tuple[dict, dict]:
        """The policy of each source and its status entry, saying whether this turn gets it."""
        mode = str((conf.get('context_runtime') or {}).get('mode') or 'off').casefold()
        rules, status = {}, {}
        for source, key in _SOURCE_KEYS:
            rule = rules[source] = FeaturePolicy.from_settings(conf, key)
            on, slot, why = rule.assigned(mode, turn.session_id, turn.channel, turn.provider_kind)
            status[source] = {
                'assigned': on,
                'applied': False,
                'reason': why,
                'bucket': slot,
                'policy_version': rule.version,
            }
        return rules, status

    def _read_settings(self) -> dict:
        try:
            return self.settings_reader() or {}
        except Exception:  # noqa: BLE001 - settings that cannot be read mean legacy
            return {}

    def _prepare(self, turn: _Turn) -> AdaptiveContextPlan:
        conf = self._read_settings()
        rules, per_source = self._assign(conf, turn)
        if not any(info['assigned'] for info in per_source.values()):
            return _legacy('no_phase8_assignment', per_source)

        provider, model, provider_kind = turn.provider, turn.model, turn.provider_kind
        on_plan = str(provider_kind or '').strip().casefold() in ('cli', 'oauth')
        budget = self._pick_budget(conf, provider, model, on_plan)
        if budget is None:
            for info in per_source.values():
                if info['assigned']:
                    info['reason'] = 'hard_quota_unknown'
            return _legacy('hard_quota_unknown', per_source)

        brain = Path(turn.brain).resolve()
        pieces: list[context_compiler.ContextItem] = []
        snapshot, used_state = None, False
        if per_source['conversation_state']['assigned']:
            snapshot, used_state = self._add_state(
                turn.session_id,
                brain,
                turn.messages,
                rules['conversation_state'],
                pieces,
                per_source['conversation_state'],
            )
        used_memory = per_source['memory']['assigned'] and self._add_memory(
            brain, turn.objective, snapshot, rules['memory'], pieces, per_source['memory']
        )
        used_skill = per_source['skill']['assigned'] and self._add_skill(
            brain,
            turn.objective,
            turn.session_id,
            rules['skill'],
            on_plan,
            pieces,
            per_source['skill'],
        )
        if not (used_state or used_memory or used_skill):
            return _legacy('all_assigned_sources_fell_back', per_source)

        # A source that did not apply stays in the legacy base by itself. The skill router is
        # always part of the base: it only lists skill names now (short and stable), and the
        # skill source merely preloads the body of a skill it is confident about.
        memory_in_base = not used_memory
        base_text = turn.base_prompt_builder(memory_in_base, True)
        base = _pinned_item(
            'source_fallback_contract',
            base_text,
            f'naota:legacy-base:memory={str(memory_in_base).lower()}:skills=true',
            context_compiler.HeuristicTokenizer(provider, model),
            'system',
        )
        trace = turn.trace
        task_id, step_id = _trace_ids(trace, turn.session_id)
        request = context_compiler.CompileRequest(
            task_id=task_id,
            step_id=step_id,
            objective=turn.objective,
            brain=str(brain),
            channel=turn.channel,
            provider=provider,
            model=model,
            model_kind=provider_kind,
            rolling_tpm_remaining=budget['rolling_tpm'],
            hard_max_input_tokens=budget['hard_input'],
            reserved_output_tokens=budget['reserved'],
            execution_mode='canary',
            context_items=(base, *pieces),
            stable_system=bool(turn.stable_system),
            stable_context_ids=(base.id,),
            lang=str(turn.lang or ''),
        )
        no_tools = {'selected': [], 'selected_count': 0, 'candidate_count': 0, 'miss_class': ''}
        outcome = self.compiler.compile_canary(request, no_tools)
        report = outcome.trace_report
        if outcome.status != 'compiled' or outcome.capsule is None:
            return self._over_budget_plan(report, budget, on_plan, provider, model, per_source)

        must_keep = {base.id}
        if used_state:
            must_keep.add('conversation_state')
            must_keep |= {'recent_transcript'} & {item.id for item in pieces}
        if must_keep - set(report.get('selected_context_ids') or []):
            return _legacy('required_source_dropped', per_source, compiler_report=report)

        capsule = outcome.capsule
        system_text = next(
            (
                str(m.get('content') or '')
                for m in capsule.rendered_request.get('messages') or []
                if m.get('role') == 'system'
            ),
            '',
        )
        if not system_text:
            return _legacy('compiled_system_missing', per_source, compiler_report=report)
        per_turn = ''
        if turn.stable_system and capsule.stable_system:
            # #1329: hand back the part that is the same across new chats; the rest goes along
            # with the user message.
            system_text, per_turn = capsule.stable_system, capsule.turn_context

        self._note_sources_path(trace, report, budget, used_state, used_memory, used_skill)
        return AdaptiveContextPlan(
            'use',
            'compiled',
            system_prompt=system_text,
            state_applied=used_state,
            memory_applied=used_memory,
            skill_applied=used_skill,
            feature_status=per_source,
            compiler_report=report,
            turn_context=per_turn,
        )

    def _note_sources_path(self, trace, report, budget, used_state, used_memory, used_skill):
        # Name the path on the trace. Left unnamed, the turn still counts as "legacy" and the
        # token savings page cannot tell a saving turn from one that sent all of CLAUDE.md, the
        # one number people actually look at. A pin that fails must not break the turn. Without a
        # trace there is nothing to note.
        if not trace:
            return
        try:
            self.runtime.pin_execution_path(
                trace, 'sources', None, PHASE8_POLICY_VERSION, 'context_sources'
            )
        except Exception:  # noqa: BLE001 - a failed pin must not break the chat turn
            pass
        details = {
            'policy_version': PHASE8_POLICY_VERSION,
            'state_applied': used_state,
            'memory_applied': used_memory,
            'skill_applied': used_skill,
            'estimated_input_tokens': int(report.get('estimated_input_tokens') or 0),
            'source_count': int(report.get('source_count') or 0),
            'quota_rule_id': budget['id'],
        }
        self.runtime.record_runtime_event(trace, 'context_sources.canary', details)
