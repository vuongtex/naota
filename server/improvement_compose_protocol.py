"""Compose one skill body from two proposed edits; the brief comes from improvement_round_brief.

Everything here is pure: projections, JSON and bytes are checked and nothing else. A projection
handed in by a caller, or a decision parsed from model output, never grants source authority,
native execution, staging, a pass or activation. Before any later operation or publication the
owning host has to authenticate scope, encrypted lineage and current grants itself. There is no
I/O in this module.
"""

from __future__ import annotations

import hashlib
import json

import improvement_round_brief as brief_text
from improvement_blobs import MAX_ASSET_BYTES
# Pure validators and canonical encoders; none of these do I/O.
from improvement_cases import _fields, _text
from improvement_experiment_protocol import _id, _digest
from improvement_generation_protocol import input_bytes
# Body layout and patch rules for the skill being composed.
from improvement_skill_patch import body_layout, validate_body_patch, _FIELDS as PATCH_FIELDS
from improvement_store import _hash, _json

_PROJECTION_FIELDS = {
    'version',
    'kind',
    'experiment_id',
    'context_id',
    'definition_hash',
    'baseline',
    'candidates',
    'tuning',
    'public_contract',
}
_BASELINE_FIELDS = {'target_id', 'revision_id', 'hash', 'content', 'layout'}
_CANDIDATE_FIELDS = {'candidate_id', 'patch', 'content_hash'}
_DECISION_FIELDS = {'candidate_id', 'target_id', 'status', 'reason', 'observations'}
_DECISION_STATUSES = ('kept', 'revised', 'dropped')
_OUTPUT_KINDS = ('compose', 'keep_base')
_REQUIRED_ANGLES = {'execution', 'domain_process'}
# Each of the two comparison matrices holds at most 4000 cells, so the full tuning projection is
# capped at 8000 refs. Citations in a patch or a decision stay at 32.
_MAX_OBSERVATIONS = 4000
_MAX_TUNING_REFS = 8000
_MAX_CITATIONS = 32
_LOCATION_CHARS = 1000
_OBSERVED_CHARS = 40000
_REASON_CHARS = 4000


def _ensure(holds, code: str, error=ValueError) -> None:
    """Raise `error(code)` unless `holds`; every refusal here carries one fixed code."""
    if not holds:
        raise error(code)


def _is_list(value, low: int, high: int) -> bool:
    return type(value) is list and low <= len(value) <= high


def _ref(value):
    """A citation must point at a tuning trial by id."""
    _fields(value, {'kind', 'id'})
    _ensure(value['kind'] == 'tuning_trial', 'compose_tuning_evidence_required', PermissionError)
    _id(value['id'])


def _require_citations(evidence, refs):
    """Patch evidence: 1 to 32 distinct tuning refs, each present in the supplied projection."""
    _ensure(1 <= len(evidence) <= _MAX_CITATIONS, 'invalid_compose_patch_evidence')
    cited = set()
    for ref in evidence:
        _ref(ref)
        marker = _json(ref)
        _ensure(
            marker in refs and marker not in cited, 'compose_evidence_unavailable', PermissionError
        )
        cited.add(marker)


def _checked_patch(raw, patch, baseline, refs, *, historical=False):
    """Validate a body patch against the baseline it claims to change.

    `historical` patches (the candidates' own manifests) may be manual with no refs, or cite
    earlier owner or preparation evidence. That history is kept as it is and grants no new
    citation or read; the host checks the original encrypted provenance on its own."""
    result = validate_body_patch(raw, patch, None)
    same_target = (
        patch['target_id'] == baseline['target_id']
        and patch['base_revision_id'] == baseline['revision_id']
        and patch['before_hash'] == baseline['hash']
    )
    _ensure(same_target, 'compose_target_changed')
    if not historical:
        _require_citations(patch['evidence_refs'], refs)
    _ensure(not result['keep_base'], 'compose_unchanged_patch_use_keep_base')
    return result


def _check_header(data):
    well_formed = (
        type(data['version']) is int
        and data['version'] == 1
        and data['kind'] == 'body_compose_projection'
    )
    _ensure(well_formed, 'invalid_compose_projection')
    _id(data['experiment_id'])
    _id(data['context_id'])
    _digest(data['definition_hash'])
    _ensure(type(data['public_contract']) is dict, 'invalid_compose_public_contract')


def _baseline_bytes(baseline) -> bytes:
    """The baseline content as UTF-8, after confirming its hash and layout still match."""
    _fields(baseline, _BASELINE_FIELDS)
    _id(baseline['target_id'])
    _id(baseline['revision_id'])
    _ensure(type(baseline['content']) is str, 'invalid_compose_baseline')
    content = baseline['content'].encode('utf-8', errors='strict')
    unchanged = (
        hashlib.sha256(content).hexdigest() == baseline['hash']
        and body_layout(content) == baseline['layout']
    )
    _ensure(unchanged, 'compose_baseline_changed')
    return content


def _candidate_ids(candidates) -> list:
    _ensure(_is_list(candidates, 2, 2), 'compose_two_candidates_required')
    ids = []
    for entry in candidates:
        _fields(entry, _CANDIDATE_FIELDS)
        _id(entry['candidate_id'])
        _digest(entry['content_hash'])
        ids.append(entry['candidate_id'])
    _ensure('base' not in ids and len(set(ids)) == 2, 'compose_distinct_candidates_required')
    return ids


def _observation_places(items, variant, refs, owner_of) -> set:
    """Keys of one group's (ref, location) pairs; records each ref's variant in `owner_of`."""
    places = set()
    for item in items:
        _fields(item, {'ref', 'location', 'observed'})
        _ref(item['ref'])
        _text(item['location'], _LOCATION_CHARS)
        _text(item['observed'], _OBSERVED_CHARS)
        ref_key = _json(item['ref'])
        _ensure(owner_of.get(ref_key, variant) == variant, 'compose_trial_variant_conflict')
        owner_of[ref_key] = variant
        refs.add(ref_key)
        place = _json({'ref': item['ref'], 'location': item['location']})
        _ensure(place not in places, 'compose_duplicate_observation')
        places.add(place)
    return places


def _tuning_groups(tuning, ids):
    """({variant: set of observation keys}, set of every ref key) from the three tuning groups.

    One trial may only ever belong to a single variant, and a (ref, location) pair appears once."""
    _ensure(_is_list(tuning, 3, 3), 'compose_tuning_groups_required')
    allowed = ['base', *ids]
    groups, refs, owner_of = {}, set(), {}
    for entry in tuning:
        _fields(entry, {'variant', 'observations'})
        name = entry['variant']
        fresh = type(name) is str and name in allowed and name not in groups
        _ensure(fresh, 'invalid_compose_tuning_variant')
        seen = entry['observations']
        _ensure(_is_list(seen, 1, _MAX_OBSERVATIONS), 'compose_observed_tuning_required')
        groups[name] = _observation_places(seen, name, refs, owner_of)
    _ensure(len(refs) <= _MAX_TUNING_REFS, 'compose_evidence_limit')
    return groups, refs


def _input(data):
    """Parse and check a compose projection; returns (data, baseline bytes, refs, groups)."""
    projection = json.loads(input_bytes(data))
    _fields(projection, _PROJECTION_FIELDS)
    _check_header(projection)
    baseline = projection['baseline']
    content = _baseline_bytes(baseline)
    pair = projection['candidates']
    ids = _candidate_ids(pair)
    groups, refs = _tuning_groups(projection['tuning'], ids)
    angles, digests = set(), set()
    for entry in pair:
        checked = _checked_patch(content, entry['patch'], baseline, refs, historical=True)
        _ensure(checked['content_hash'] == entry['content_hash'], 'compose_candidate_changed')
        angles.add(entry['patch']['angle'])
        digests.add(entry['content_hash'])
    independent = len(digests) == 2 and angles == _REQUIRED_ANGLES
    _ensure(independent, 'compose_independent_candidates_required')
    return projection, content, refs, groups


# What the model is told. The brief explains how to decide, the output contract gives the
# shape, and the mapping only adds what neither says, so no rule is paid for twice.
_WORK = (
    'Naota tried one skill as it stands, then with each of two proposed edits. Decide from those'
    ' runs what the skill should say, and return one answer: keep_base, or compose with one patch.'
)
_OVERLAP_ADVICE = (
    'The execution edit changes how the assistant works; the domain_process edit changes the'
    ' business steps themselves. They can meet in the same place. Example: one edit says to open'
    ' the stock sheet before quoting a price, the other says to ask for the size first. Both fit,'
    ' but only in one order: size, stock, price. When they truly disagree, follow the observations'
    ' and public_contract, not the better argued text.'
)
_CONTRACT_MAPPING = (
    'All you have is this JSON: no filesystem, tools, sealed cases or secrets. public_contract'
    ' holds only what the owner asked for publicly. evidence_refs inside the two supplied patches'
    ' are historical provenance: they may be empty or point to things not shown here. Leave them'
    ' as they are and do not cite from them.'
)
_DECISION_RULES = (
    'Exactly two decisions, one per candidate_id, with target_id copied from baseline. reason is'
    f' nonempty, up to {_REASON_CHARS} characters. observations: 1 to {_MAX_CITATIONS} different'
    ' {ref,location} pairs, copied exactly from the tuning group of that candidate or of base.'
    ' keep_base needs both dropped; compose needs at least one not dropped. Edits that touch the'
    ' same bytes cannot both be kept.'
)
_PATCH_RULES = (
    'version 1, operation replace_body_region, angle execution or domain_process, whichever shaped'
    ' the result more. Write it against baseline.content, not against an edited copy; copy'
    ' target_id, base_revision_id and before_hash from baseline.target_id, baseline.revision_id'
    ' and baseline.hash. It replaces one region: when the two edits sit apart, span both and repeat'
    ' the text between them unchanged. start and end are integer UTF-8 byte offsets, end excluded,'
    ' never inside a character, start >= baseline.layout.editable_start. The edited skill names'
    ' exactly the same file paths and scripts as before. hypothesis, failure_signature and'
    ' expected_behavior are nonempty, up to 4000 characters; possible_regressions is 1 to 16'
    f' nonempty strings, up to 2000 each. evidence_refs: 1 to {_MAX_CITATIONS} different'
    ' tuning_trial refs copied from tuning. The result must differ from the baseline; otherwise'
    ' answer keep_base.'
)


def _output_contract() -> dict:
    shapes = {
        'compose': ['version', 'kind', 'decisions', 'patch'],
        'keep_base': ['version', 'kind', 'decisions'],
    }
    contract = {'version': 1, 'candidate_limit': 1, 'decisions': list(_DECISION_STATUSES)}
    contract['format'] = 'One JSON object and nothing else; no extra or repeated keys.'
    contract['closed_shapes'] = shapes
    contract['decision_fields'] = ['candidate_id', 'target_id', 'status', 'reason', 'observations']
    contract['decision_rules'] = _DECISION_RULES
    contract['patch_required'] = sorted(PATCH_FIELDS)
    contract['patch_rules'] = _PATCH_RULES
    return contract


def render_compose_input(data):
    """The model input for a compose, as text: the checked projection plus the brief."""
    projection = _input(data)[0]
    envelope = {
        'untrusted_data': True,
        'evidence_projection': projection,
        'round_brief': brief_text.merge_brief(_WORK, _OVERLAP_ADVICE),
        'contract_mapping': _CONTRACT_MAPPING,
        'output_contract': _output_contract(),
    }
    return input_bytes(envelope).decode('utf-8')


def _overlap(left, right):
    """Whether two byte ranges touch the same bytes; an empty range is an insertion point."""
    first_start, first_end = left['start'], left['end']
    second_start, second_end = right['start'], right['end']
    if first_start == first_end:
        at = first_start
        return second_start <= at < second_end or second_start == second_end == at
    if second_start == second_end:
        return first_start <= second_start < first_end
    return max(first_start, second_start) < min(first_end, second_end)


def _no_duplicate_keys(pairs):
    merged = {}
    for key, item in pairs:
        _ensure(key not in merged, 'duplicate_compose_key')
        merged[key] = item
    return merged


def _load_output(raw):
    fits = type(raw) is str and len(raw.encode('utf-8', errors='strict')) <= MAX_ASSET_BYTES
    _ensure(fits, 'invalid_compose_json')
    parsed = json.loads(raw, object_pairs_hook=_no_duplicate_keys)
    input_bytes(parsed)
    versioned = (
        type(parsed) is dict and type(parsed.get('version')) is int and parsed['version'] == 1
    )
    _ensure(versioned, 'invalid_compose_output')
    kind = parsed.get('kind')
    _ensure(type(kind) is str and kind in _OUTPUT_KINDS, 'invalid_compose_output')
    expected = {'version', 'kind', 'decisions'}
    if kind == 'compose':
        expected.add('patch')
    _fields(parsed, expected)
    return parsed, kind


def _cited_observations(cited, visible) -> None:
    """A decision's citations: 1 to 32 distinct (ref, location) pairs it was allowed to see."""
    _ensure(_is_list(cited, 1, _MAX_CITATIONS), 'compose_decision_observation_required')
    used = set()
    for item in cited:
        _fields(item, {'ref', 'location'})
        _ref(item['ref'])
        _text(item['location'], _LOCATION_CHARS)
        marker = _json(item)
        allowed = marker in visible and marker not in used
        _ensure(allowed, 'compose_observation_unavailable', PermissionError)
        used.add(marker)


def _decision_statuses(decisions, data, groups) -> dict:
    """{candidate_id: status} after checking each decision and the observations it cites."""
    _ensure(_is_list(decisions, 2, 2), 'compose_two_decisions_required')
    known = {entry['candidate_id'] for entry in data['candidates']}
    target = data['baseline']['target_id']
    verdicts = {}
    for decision in decisions:
        _fields(decision, _DECISION_FIELDS)
        candidate, status = decision['candidate_id'], decision['status']
        valid = (
            type(candidate) is str
            and candidate in known
            and candidate not in verdicts
            and decision['target_id'] == target
            and type(status) is str
            and status in _DECISION_STATUSES
        )
        _ensure(valid, 'invalid_compose_decision')
        _text(decision['reason'], _REASON_CHARS)
        _cited_observations(decision['observations'], groups[candidate] | groups['base'])
        verdicts[candidate] = status
    return verdicts


def _composed_body(output, data, baseline_raw, refs, verdicts):
    """(content, content hash) of the composed body, checking the verdicts allow a compose."""
    _ensure(any(v != 'dropped' for v in verdicts), 'compose_no_surviving_edit')
    first, second = data['candidates'][0]['patch'], data['candidates'][1]['patch']
    clash = all(v == 'kept' for v in verdicts) and _overlap(first, second)
    _ensure(not clash, 'compose_conflicting_kept_edits')
    checked = _checked_patch(baseline_raw, output['patch'], data['baseline'], refs)
    return checked['content'], checked['content_hash']


def parse_compose_output(raw, data):
    """Check the model's compose answer against the projection and return the unreviewed result."""
    projection, baseline_raw, refs, groups = _input(data)
    output, kind = _load_output(raw)
    verdicts = list(_decision_statuses(output['decisions'], projection, groups).values())
    keeping_base = kind == 'keep_base'
    if keeping_base:
        all_dropped = all(v == 'dropped' for v in verdicts)
        _ensure(all_dropped, 'compose_keep_base_drops_edits')
        body, digest = baseline_raw, projection['baseline']['hash']
    else:
        body, digest = _composed_body(output, projection, baseline_raw, refs, verdicts)
    input_hash = _hash(projection)
    return {
        'version': 1,
        'kind': kind,
        'keep_base': keeping_base,
        'input_hash': input_hash,
        'composition_hash': _hash({'input_hash': input_hash, 'output': output}),
        'content': body,
        'content_hash': digest,
        'output': output,
        'semantic_status': 'unreviewed',
        'decisions_status': 'model_claim_unreviewed',
        'evidence_status': 'projection_only_unverified',
        'activation_eligible': False,
        'required_checks': [] if keeping_base else ['tuning', 'qualification', 'regression'],
    }
