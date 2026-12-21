"""Deterministic capability resolver running in shadow mode (Adaptive Context Runtime, phase 3).

Its only output is a report built from the Capability Registry. It never edits the tool list,
never dispatches a tool and learns no weights while running. The raw query stays in memory; the
report stores a hash of it in its place."""

import functools
import re
import unicodedata
from dataclasses import dataclass, field
from hashlib import sha256
from time import perf_counter
from typing import Protocol

import capability_index
from capability_registry import CapabilityRegistry, get_registry

RESOLVER_POLICY_VERSION = 'deterministic-shadow-v1'

_TOKEN = re.compile(r'[a-z0-9]{2,}')
# Rank of each permission level. A required level nobody knows is treated as the strictest (2),
# a granted level nobody knows as the weakest (0).
_RANK = {'suggest': 0, 'readonly': 0, 'safe': 1, 'full': 2}

# Lexical score weights: term overlap dominates, hits in the name and phrase or exact matches add
# to it, and a full-text index hit is a small bonus. Popularity and clicks play no part.
_WEIGHT_ANY = 0.56
_WEIGHT_TITLE = 0.24
_WEIGHT_PHRASE = 0.14
_WEIGHT_EXACT = 0.22
_WEIGHT_FTS = 0.04
# Fraction of the leading score that a gap must reach to count as a natural cut.
_GAP_VS_TOP = 0.14


def _fold(value: str) -> str:
    """Casefolded, accent-free text reduced to its 2+ character ASCII alphanumeric words."""
    split = unicodedata.normalize('NFKD', str(value or '').casefold())
    plain = ''.join(c for c in split if not unicodedata.combining(c))
    return ' '.join(_TOKEN.findall(plain))


def _words(value: str) -> set[str]:
    return set(_fold(value).split())


class EmbeddingAdapter(Protocol):
    """Anything that maps a query to (capability_id, similarity) pairs, best first."""

    def search(self, text: str, brain: str, limit: int) -> list[tuple[str, float]]: ...


@dataclass(frozen=True)
class ResolverPolicy:
    version: str = RESOLVER_POLICY_VERSION
    candidate_limit: int = 120  # safety bound owned by the versioned policy, not a user setting
    max_selected: int = 12  # most tools a report may select
    min_score: float = 0.18  # nothing under this score is ever selected
    near_top_band: float = 0.16  # without a clear gap, keep what lies this close to the top
    meaningful_gap: float = 0.10  # smallest score gap that counts as a natural cut
    # Applied when capability_index.needs_widening reports a weak signal. min_score is left
    # alone then: a lower bar would only admit noise.
    widen_factor: int = 3  # candidate_limit is multiplied by this on a widened search


def _every_effect() -> frozenset[str]:
    return frozenset({'none', 'read', 'write', 'danger'})


@dataclass(frozen=True)
class ActorPolicy:
    mode: str = 'full'
    channel: str = 'dashboard'
    allowed_effects: frozenset[str] = field(default_factory=_every_effect)
    allowed_source_types: frozenset[str] | None = None


def _order(row: dict) -> tuple:
    return (-row['score'], -row['coverage'], row['capability_id'])


_COPIED = ('source_type', 'source_id', 'side_effect', 'required_mode')


def _row_for(entry: dict, score: float, coverage: float) -> dict:
    """Trim a registry entry down to what the report and later phases read."""
    picked = dict(capability_id=entry['capability_id'], name=entry['name'])
    picked.update((key, entry.get(key)) for key in _COPIED)
    picked.update(score=round(score, 6), coverage=round(coverage, 6))
    picked['capability_revision'] = entry.get('capability_revision')
    return picked


def _why_missed(selected, ranked, candidates, counts, blocked_top) -> str:
    """Best guess at why the owner may not get what they asked for; '' if a fit was selected."""
    bar = selected[0]['score'] if selected else 0.0
    # A blocked capability that scored at least as high as the pick is the strongest explanation.
    rivals = [(score, reason) for reason, score in blocked_top.items() if score >= bar]
    if rivals:
        rivals.sort(key=lambda pair: (-pair[0], pair[1]))
        return rivals[0][1]
    if selected:
        return ''
    if counts and not ranked:
        return sorted(counts, key=lambda reason: (-counts[reason], reason))[0]
    return 'coverage' if candidates else 'index_or_alias'


def _blocked_reason(entry: dict, actor: ActorPolicy) -> str:
    """Name of the first rule that keeps `entry` from this actor, or '' when it is allowed."""
    # Since phase 8 the Registry also holds skill manifests. They feed context and are never an
    # executable tool schema (LazySkillResolver deals with them), so only tools pass here.
    if str(entry.get('kind') or 'tool') != 'tool':
        return 'capability_kind'
    if str(entry.get('health') or 'healthy') != 'healthy':
        return 'health'
    if actor.allowed_source_types is not None:
        if entry.get('source_type') not in actor.allowed_source_types:
            return 'source_type'
    if str(entry.get('side_effect') or 'read') not in actor.allowed_effects:
        return 'side_effect'
    required = _RANK.get(str(entry.get('required_mode') or 'readonly'), 2)
    if _RANK.get(str(actor.mode or 'readonly'), 0) < required:
        return 'permission'
    only = (entry.get('metadata') or {}).get('channels')
    limited = isinstance(only, list) and bool(only)
    return 'channel' if limited and actor.channel not in only else ''


def _score(phrase: str, terms: set[str], entry: dict) -> tuple[float, float]:
    """Returns (score clipped to 1.0, fraction of query terms present anywhere in the entry)."""
    name = _fold(entry.get('name') or '')
    aliases = [_fold(alias) for alias in entry.get('aliases') or []]
    summary = _fold(entry.get('summary') or '')
    named = _words(name + ' ' + ' '.join(aliases))
    denominator = max(1, len(terms))
    coverage = len(terms & (named | _words(summary))) / denominator
    total = coverage * _WEIGHT_ANY + len(terms & named) / denominator * _WEIGHT_TITLE
    if phrase and (
        phrase in name or phrase in summary or any(phrase in alias for alias in aliases)
    ):
        total += _WEIGHT_PHRASE
    if phrase == name or phrase in aliases:
        total += _WEIGHT_EXACT
    if entry.get('fts_rank') is not None:
        total += _WEIGHT_FTS
    return min(total, 1.0), coverage


def _lead(ranked: list[dict]) -> float:
    """Score distance between the first two rows (the lone score for one row, 0 for none)."""
    if len(ranked) > 1:
        return ranked[0]['score'] - ranked[1]['score']
    return ranked[0]['score'] if ranked else 0.0


class DeterministicResolver:
    def __init__(
        self,
        registry: CapabilityRegistry | None = None,
        policy: ResolverPolicy | None = None,
        embedding: EmbeddingAdapter | None = None,
    ):
        self.registry: CapabilityRegistry = registry or get_registry()
        self.policy: ResolverPolicy = policy or ResolverPolicy()
        self.embedding: EmbeddingAdapter | None = embedding

    def _choose(self, rows: list[dict]) -> tuple[list[dict], float, str]:
        """How many rows to keep: cut at the widest score gap, otherwise keep a band under the top."""
        cfg = self.policy
        eligible = [row for row in rows if row['score'] >= cfg.min_score]
        if not eligible:
            return [], cfg.min_score, 'below_min_score'
        head = eligible[: cfg.max_selected]
        top = eligible[0]['score']
        steps = [upper['score'] - lower['score'] for upper, lower in zip(head, head[1:])]
        # max() returns the first of several equal gaps, the earliest cut.
        split_at = max(range(len(steps)), key=steps.__getitem__) if steps else 0
        largest = steps[split_at] if steps else 0.0
        if largest >= max(cfg.meaningful_gap, top * _GAP_VS_TOP):
            kept = head[: split_at + 1]
            return kept, kept[-1]['score'], 'largest_score_gap'
        floor = max(cfg.min_score, top - cfg.near_top_band)
        return [row for row in head if row['score'] >= floor] or head[:1], floor, 'near_top_band'

    def _embedding_ids(self, query: str, brain: str) -> tuple[list[str], str]:
        source = self.embedding
        if source is None:
            return [], ''
        # The unpacking runs under the guard as well: a malformed reply is an ordinary failure.
        try:
            hits = source.search(query, brain, self.policy.candidate_limit)
            return [str(cap_id) for cap_id, _ in hits], ''
        except Exception as err:
            return [], type(err).__name__

    def _widen(self, query, brain, actor, folded_query, query_words, rows) -> None:
        """Pull a larger candidate set and append unseen entries that clear the same hard filter."""
        wide_limit = self.policy.candidate_limit * self.policy.widen_factor
        try:
            extra = self.registry.search(query, brain, wide_limit)
        except Exception:  # noqa: BLE001 - widening is optional, a failure keeps the first pass
            extra = ()
        seen = {row['capability_id'] for row in rows}
        rows.extend(
            _row_for(entry, *_score(folded_query, query_words, entry))
            for entry in extra
            if entry['capability_id'] not in seen and not _blocked_reason(entry, actor)
        )
        rows.sort(key=_order)

    def resolve(self, query: str, brain: str, actor: ActorPolicy | None = None) -> dict:
        started = perf_counter()
        who = ActorPolicy() if actor is None else actor
        cfg = self.policy
        phrase = _fold(query)
        terms = set(phrase.split())
        query_hash = sha256(str(query or '').encode('utf-8', errors='replace')).hexdigest()

        candidates = self.registry.search(query, brain, cfg.candidate_limit) if terms else []
        counts: dict[str, int] = {}
        blocked_top: dict[str, float] = {}
        ranked: list[dict] = []
        for entry in candidates:
            # Score first so that a filtered capability still reports how well it matched.
            score, coverage = _score(phrase, terms, entry)
            reason = _blocked_reason(entry, who)
            if not reason:
                ranked.append(_row_for(entry, score, coverage))
                continue
            counts[reason] = counts.get(reason, 0) + 1
            blocked_top[reason] = max(blocked_top.get(reason, 0.0), score)
        ranked.sort(key=_order)

        vector_ids, vector_error = self._embedding_ids(query, brain)

        # Widening triggers on a WEAK signal, not on a fixed minimum count. New candidates face the
        # same _hard_filter, so permissions never grow with it.
        widen_reason = capability_index.needs_widening(ranked, cfg.min_score, cfg.meaningful_gap)
        if widen_reason and terms:
            self._widen(query, brain, who, phrase, terms, ranked)

        # Fusing lexical, semantic and source affinity only REORDERS rows that already passed.
        ranked = capability_index.apply_fusion(ranked, vector_ids) or ranked
        selected, cutoff, cutoff_reason = self._choose(ranked)
        vector_set = set(vector_ids)
        return {
            'policy_version': cfg.version,
            'registry_revision': self.registry.revision(brain),
            'query_hash': query_hash,
            'query_term_count': len(terms),
            'candidate_count': len(candidates),
            'ranked_count': len(ranked),
            # Manifest ids that the in-memory phase 7 consumer plans from. The persisting reporter
            # keeps counts and hashes only, so this list neither swells a trace nor leaks the query.
            'ranked': ranked[: cfg.max_selected],
            'selected': selected,
            'selected_count': len(selected),
            'cutoff': round(float(cutoff), 6),
            'cutoff_reason': cutoff_reason,
            'top_score_gap': round(float(_lead(ranked)), 6),
            'filtered': counts,
            # Per reason, the highest score among entries the hard filter removed. `filtered` holds
            # only counts, which cannot tell whether something matched by its exact name. Skills and
            # workflows never land in `ranked` (they are not tool schemas), so an owner naming one of
            # their own workflows would otherwise leave nothing for the gates that read `ranked`.
            # The token-saving shortcut checks this field to hand off to the full path, where the
            # skill router and workflow runner can really run what was named.
            'blocked_best': {
                reason: round(float(top), 6) for reason, top in sorted(blocked_top.items())
            },
            'miss_class': _why_missed(selected, ranked, candidates, counts, blocked_top),
            'embedding_candidate_count': len(vector_ids),
            'embedding_lexical_overlap': len(vector_set & {row['capability_id'] for row in ranked}),
            'embedding_selected_overlap': len(
                vector_set & {row['capability_id'] for row in selected}
            ),
            'embedding_error': vector_error,
            # Present when a weak signal forced a wider search. The Diagnostics page reads it as a
            # sign the registry needs better descriptions, not as a resolver fault.
            'widen_reason': widen_reason,
            'latency_ms': round((perf_counter() - started) * 1000, 3),
        }


@functools.cache
def get_resolver() -> DeterministicResolver:
    """Lazily built resolver over the default registry, shared by the whole process."""
    return DeterministicResolver()
