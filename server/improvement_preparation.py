"""Baseline preparation the owner asked for, driven through the existing real solver store."""

import json, time
from contextlib import closing

import improvement_store as IM
# The native solver adapter and the experiment plan a preparation belongs to.
from improvement_claude import ClaudeTrialAdapter
from improvement_comparison_plans import ExperimentPlans
from improvement_execution_limits import MAX_ATTEMPTS_PER_TRIAL, MAX_PREPARATION_TRIALS
from improvement_experiment_protocol import _digest
from improvement_experiments import _generation, _identifier
from improvement_preparation_lineage import current_preparation_fences, load_preparation_lineage
from improvement_preparation_protocol import PINS, preparation_schedule
from improvement_preparation_protocol import validate_preparation_request_v3
from improvement_preparation_records import PreparationRecords
from improvement_trial_admission import AdmittedTrial
from improvement_trial_records import _brain
from improvement_trials import TERMINAL, _request

_FREEZE = 'preparation_owner_freeze'
_ADMIT = 'preparation_admit_next'
_COMPLETE = 'preparation_complete'
_POINTER_FIELDS = frozenset(('result_id', 'result_hash', 'blob_hash'))
_MAX_ATTEMPT_ROWS = MAX_ATTEMPTS_PER_TRIAL * MAX_PREPARATION_TRIALS

_LINKS = 'improvement_preparation_trial_links'
_TRIALS_JOIN = 'JOIN improvement_trials t ON t.id = l.trial_id AND t.brain_id = l.brain_id'
_CURRENT_ATTEMPT = (
    'improvement_trial_attempts a ON a.trial_id = t.id AND a.brain_id = t.brain_id'
    ' AND a.attempt = t.attempt'
)
_BY_PREPARATION = 'WHERE l.preparation_id = ? AND l.brain_id = ?'

_MANIFEST_QUERY = 'SELECT manifest_json FROM improvement_case_sets WHERE id=? AND brain_id=?'
_PREPARATION_QUERY = 'SELECT * FROM improvement_preparations WHERE experiment_id=? AND brain_id=?'
_LINK_QUERY = f'SELECT * FROM {_LINKS} WHERE trial_id=? AND brain_id=?'
# The cells admitted so far: trial status plus the result of the attempt that is current.
_ADMITTED_QUERY = (
    f'SELECT l.cell_position, t.status, a.result_json FROM {_LINKS} l {_TRIALS_JOIN}'
    f' LEFT JOIN {_CURRENT_ATTEMPT} {_BY_PREPARATION} ORDER BY l.cell_position LIMIT ?'
)
# All links with their trial and current attempt, which the completion check compares.
_LINKS_QUERY = (
    'SELECT l.*, t.request_json, t.request_hash AS actual_request_hash,'
    ' t.status AS trial_status, t.generation AS trial_generation,'
    ' t.attempt AS current_attempt, a.status AS attempt_status, a.result_json'
    f' FROM {_LINKS} l {_TRIALS_JOIN} JOIN {_CURRENT_ATTEMPT}'
    f' {_BY_PREPARATION} ORDER BY l.cell_position LIMIT ?'
)
# All attempts of all linked trials, which the cleanup proof walks.
_ATTEMPTS_QUERY = (
    'SELECT a.trial_id, a.attempt, a.status, a.call_id, a.engine_at,'
    ' a.materialization_hash, a.workspace_json FROM improvement_trial_attempts a'
    f' JOIN {_LINKS} l ON l.trial_id = a.trial_id AND l.brain_id = a.brain_id'
    f' {_BY_PREPARATION} ORDER BY a.trial_id, a.attempt LIMIT ?'
)
_PROPOSING_QUERY = (
    "UPDATE improvement_experiments SET phase='proposing', generation=generation+1,"
    ' updated_at=? WHERE id=? AND brain_id=?'
)


def _validate_target(experiment_id, expected_generation):
    _identifier(experiment_id)
    _generation(expected_generation)


def _target_payload(experiment_id, expected_generation):
    return {'experiment_id': experiment_id, 'expected_generation': expected_generation}


def _reservation_key(brain, event_key):
    return 'preparation-reserve-' + IM._hash([brain, event_key])


def _schedule_for(db, brain, definition):
    """Preparation schedule built over the tuning cases of the experiment's case set."""
    row = db.execute(_MANIFEST_QUERY, (definition['case_set_id'], brain)).fetchone()
    manifest = json.loads(row[0])
    tuning_ids = [entry['id'] for entry in manifest['cases'] if entry['split'] == 'tuning']
    return preparation_schedule(definition, tuning_ids, manifest['seed'])


def _load_preparation(db, experiment_id, brain):
    row = db.execute(_PREPARATION_QUERY, (experiment_id, brain)).fetchone()
    if row is None:
        raise PermissionError('preparation_unavailable')
    return row


def _finished(rows, *columns):
    return all(row[column] in TERMINAL for row in rows for column in columns)


def _busy():
    return IM.ConflictError('preparation_execution_busy')


class PreparationService:
    def __init__(self, plans):
        if type(plans) is not ExperimentPlans:
            raise TypeError('concrete_preparation_plans_required')
        self.plans = plans
        self.host = plans.host
        self.assets = plans.assets
        self.store = plans.store
        self.blobs = plans.blobs
        self.records = PreparationRecords(self.assets)
        self.trials = plans.admission.trials

    def _state(self, db, principal, experiment_id, expected_generation):
        return self.plans._state(db, principal, experiment_id, expected_generation, unsealed=True)

    def _observe(self, principal, snapshot):
        self.host._snapshot_observe(principal, snapshot)

    def _holding_execution(self, brain, work):
        """Run `work` while this brain's execution is held; refuse when someone else holds it."""
        handle = self.trials.workspace.acquire_brain_execution(brain)
        if handle is None:
            raise _busy()
        try:
            return work()
        finally:
            handle.close()

    # Schedule freeze

    def freeze(self, principal, experiment_id, *, expected_generation, event_key):
        brain = _brain(principal)
        _validate_target(experiment_id, expected_generation)
        self.plans.records._available()
        payload = _target_payload(experiment_id, expected_generation)
        with closing(self.store._conn()) as db:
            replayed = self.assets._replay(db, brain, event_key, _FREEZE, payload)
            if replayed is not None:
                return replayed
            experiment, state = self._state(db, principal, experiment_id, expected_generation)
            if experiment['phase'] != 'proposed':
                raise IM.ConflictError('experiment_state_stale')
            definition = state[0]
            schedule = _schedule_for(db, brain, definition)
        snapshot = state[1]
        self._observe(principal, snapshot)
        stored_schedule = self.blobs.write(brain, IM._json(schedule).encode('utf-8'))
        self._observe(principal, snapshot)
        with self.store._Tx(self.store) as db:
            replayed = self.assets._replay(db, brain, event_key, _FREEZE, payload)
            if replayed is not None:
                return replayed
            experiment, fresh = self._state(db, principal, experiment_id, expected_generation)
            if experiment['phase'] != 'proposed' or fresh != state:
                raise IM.ConflictError('preparation_authority_changed')
            frozen = self.records._freeze_in(
                db,
                principal,
                schedule,
                stored_schedule,
                expected_generation=expected_generation,
                event_key='preparation-definition-' + IM._hash([brain, event_key]),
            )
            self._observe(principal, snapshot)
            self.plans.records._bound_in(db, brain, definition, definition['context_generation'])
            self.assets._event(db, principal, event_key, _FREEZE, payload, frozen)
            return frozen

    # Next cell admission

    def _replay(self, connection, principal, payload, event_key):
        brain = _brain(principal)
        recorded = self.assets._replay(connection, brain, event_key, _ADMIT, payload)
        if recorded is None:
            return None
        trial = self.trials._row(connection, brain, recorded['trial_id'])
        request = _request(json.loads(trial['request_json']))
        reservation = _reservation_key(brain, event_key)
        changed = IM.ConflictError('preparation_admission_replay_changed')
        summary = {
            'trial_id': trial['id'],
            'request_hash': IM._hash(request),
            'reserve_event_key': reservation,
        }
        if recorded != summary or trial['request_hash'] != recorded['request_hash']:
            raise changed
        if request['version'] != 3 or request['pins']['experiment_id'] != payload['experiment_id']:
            raise changed
        link = connection.execute(_LINK_QUERY, (trial['id'], brain)).fetchone()
        if link is None:
            raise changed
        cell = request['preparation']
        if link['preparation_id'] != cell['preparation_id']:
            raise changed
        if link['cell_position'] != cell['cell_position']:
            raise changed
        if link['request_hash'] != recorded['request_hash']:
            raise changed
        if self.assets._replay(connection, brain, reservation, 'trial_reserve', request) is None:
            raise changed
        return AdmittedTrial(trial['id'], request, reservation)

    def _next(self, db, principal, payload):
        brain = _brain(principal)
        experiment, state = self._state(
            db, principal, payload['experiment_id'], payload['expected_generation']
        )
        if experiment['phase'] != 'preparing':
            raise IM.ConflictError('experiment_state_stale')
        preparation = _load_preparation(db, experiment['id'], brain)
        definition, binding = state[0], state[1]
        cells = _schedule_for(db, brain, definition)['cells']
        bound = (preparation['id'], brain, MAX_PREPARATION_TRIALS + 1)
        admitted = list(db.execute(_ADMITTED_QUERY, bound))
        position = len(admitted)
        if [row['cell_position'] for row in admitted] != list(range(position)):
            raise IM.ConflictError('preparation_schedule_gap')
        if position >= len(cells):
            raise IM.ConflictError('preparation_all_cells_admitted')
        settled = _finished(admitted, 'status') and all(
            row['result_json'] is not None for row in admitted
        )
        if not settled:
            raise IM.ConflictError('preparation_cell_pending_or_incomplete')
        draft = {
            'version': 3,
            'pins': {pin: definition[pin] for pin in PINS},
            'case_set_id': definition['case_set_id'],
            **cells[position],
        }
        draft['variant'] = 'baseline'
        draft['engine_config'] = binding['engine_config']
        draft['baseline_context_hash'] = definition['baseline_context_hash']
        draft['target_generations'] = {definition['target_id']: definition['base_generation']}
        draft['deadline_at'] = 1
        draft['preparation'] = {
            'version': 1,
            'context_id': definition['context_id'],
            'definition_hash': experiment['definition_hash'],
            'preparation_id': preparation['id'],
            'schedule_hash': preparation['schedule_hash'],
            'cell_position': position,
        }
        request = validate_preparation_request_v3(draft)
        self.host._bound(db, principal, request, allow_unlinked=True)
        return request, state

    def admit_next(self, principal, experiment_id, *, expected_generation, event_key):
        brain = _brain(principal)
        _validate_target(experiment_id, expected_generation)
        self.plans.records._available()
        payload = _target_payload(experiment_id, expected_generation)
        with closing(self.store._conn()) as db:
            replayed = self._replay(db, principal, payload, event_key)
            if replayed is not None:
                return replayed
            prepared = self._next(db, principal, payload)
        # SQL work is done before the runner releases its workspace and lifetime. Holding the
        # brain's execution serializes fast repeated admissions with that cleanup handoff before
        # any new immutable link or call is reserved. The replay above remains historical.
        return self._holding_execution(
            brain, lambda: self._admit_owned(principal, payload, event_key, prepared)
        )

    def _verify_native(self, principal, payload, event_key, prepared, current):
        request = prepared[0]
        try:
            adapter = ClaudeTrialAdapter(request['engine_config'])
            scope = {
                'version': 1,
                'kind': 'preparation_cell_admission',
                'brain_id': _brain(principal),
                'event_key_hash': IM._hash(event_key),
                'request_hash': IM._hash(payload),
                'authority_hash': IM._hash(request),
            }
            adapter.bind_native_authority(
                self.assets, principal, scope_hash=IM._hash(scope), current=current
            )
            report = adapter.verify()
            supported = type(report) is dict and report.get('supported') is True
            if not supported:
                raise ValueError('trial_native_unavailable')
            _digest(report.get('capability_hash'))
        except (ValueError, OSError, RuntimeError):
            raise ValueError('trial_native_unavailable') from None

    def _admit_owned(self, principal, payload, event_key, prepared):
        brain = _brain(principal)
        request, state = prepared
        snapshot = state[1]

        def unchanged(db):
            if self._next(db, principal, payload) != prepared:
                raise IM.ConflictError('preparation_admission_authority_changed')

        def still_current(db, _joined):
            for _round in range(2):
                unchanged(db)
                self._observe(principal, snapshot)
            return 'allow'

        self._observe(principal, snapshot)
        self._verify_native(principal, payload, event_key, prepared, still_current)
        self._observe(principal, snapshot)
        reservation = _reservation_key(brain, event_key)
        with self.store._Tx(self.store) as db:
            replayed = self._replay(db, principal, payload, event_key)
            if replayed is not None:
                return replayed
            unchanged(db)
            deadline = time.time() + state[0]['timeout_seconds']
            timed = {**request, 'deadline_at': deadline}
            trial_id = self.trials._reserve_in(db, principal, timed, event_key=reservation)[
                'trial_id'
            ]
            self.host._bound(db, principal, timed)
            self._observe(principal, snapshot)
            lineage = load_preparation_lineage(
                db,
                brain,
                timed,
                blobs=self.blobs,
                current=True,
                require_link=True,
                trial_id=trial_id,
            )
            self._observe(principal, snapshot)
            current_preparation_fences(db, brain, lineage)
            summary = {
                'trial_id': trial_id,
                'request_hash': IM._hash(timed),
                'reserve_event_key': reservation,
            }
            self.assets._event(db, principal, event_key, _ADMIT, payload, summary)
            return AdmittedTrial(trial_id, timed, reservation)

    # Preparation completion

    def _completion_snapshot(self, connection, brain, preparation):
        keys = (preparation['id'], brain)
        links = list(
            map(dict, connection.execute(_LINKS_QUERY, keys + (MAX_PREPARATION_TRIALS + 1,)))
        )
        attempts = list(
            map(dict, connection.execute(_ATTEMPTS_QUERY, keys + (_MAX_ATTEMPT_ROWS + 1,)))
        )
        expected = preparation['cell_count']
        if len(links) != expected or len(links) > MAX_PREPARATION_TRIALS:
            raise IM.ConflictError('preparation_results_incomplete')
        if len(attempts) > _MAX_ATTEMPT_ROWS:
            raise IM.ConflictError('preparation_results_incomplete')
        if [link['cell_position'] for link in links] != list(range(expected)):
            raise IM.ConflictError('preparation_results_incomplete')
        if not _finished(links, 'trial_status', 'attempt_status'):
            raise IM.ConflictError('preparation_results_incomplete')
        for link in links:
            if link['result_json'] is None or link['request_hash'] != link['actual_request_hash']:
                raise IM.ConflictError('preparation_results_incomplete')
        if not _finished(attempts, 'status'):
            raise IM.ConflictError('preparation_results_incomplete')
        return links, attempts

    def _reference(self, principal, link):
        """Checked pointer to one cell's product report, in the form sealed into the result."""
        pointer = json.loads(link['result_json'])
        if type(pointer) is not dict or set(pointer) != _POINTER_FIELDS:
            raise IM.ConflictError('preparation_result_changed')
        attempt = link['current_attempt']
        report = self.trials.read_result(
            principal, link['trial_id'], attempt, result_id=pointer['result_id']
        )
        from improvement_result_domain import require_product_report

        require_product_report(report)
        if pointer['result_hash'] != IM._hash(report):
            raise IM.ConflictError('preparation_result_changed')
        return {
            'trial_id': link['trial_id'],
            'attempt': attempt,
            'request_hash': link['request_hash'],
            **pointer,
        }

    def _ensure_cleaned(self, workspace, attempts):
        for row in attempts:
            stored = row['workspace_json']
            receipt = json.loads(stored) if stored is not None else None
            if not workspace.cleanup_proven(row['trial_id'], row['attempt'], receipt):
                raise _busy()

    def complete(self, principal, experiment_id, *, expected_generation, event_key):
        """Seal the real result references, but only after solver lifetime and cleanup end."""
        brain = _brain(principal)
        _validate_target(experiment_id, expected_generation)
        payload = _target_payload(experiment_id, expected_generation)
        with closing(self.store._conn()) as db:
            replayed = self.assets._replay(db, brain, event_key, _COMPLETE, payload)
            if replayed is not None:
                return replayed
            experiments = self.plans.records
            experiment = experiments._row(db, brain, experiment_id)
            experiments._public(experiment)
            stale = experiment['phase'] != 'preparing'
            if stale or experiment['generation'] != expected_generation:
                raise IM.ConflictError('experiment_state_stale')
            preparation = _load_preparation(db, experiment_id, brain)
            # Refuse missing metadata before any private lock directory gets created.
            self._completion_snapshot(db, brain, preparation)
        workspace = self.trials.workspace
        handle = workspace.acquire_brain_execution(brain)
        if handle is None:
            raise _busy()
        try:
            return self._finish(
                principal, experiment_id, expected_generation, event_key, payload, workspace
            )
        finally:
            handle.close()

    def _finish(self, principal, experiment_id, expected_generation, event_key, payload, workspace):
        brain = _brain(principal)
        with closing(self.store._conn()) as db:
            experiment, state = self._state(db, principal, experiment_id, expected_generation)
            if experiment['phase'] != 'preparing':
                raise IM.ConflictError('experiment_state_stale')
            preparation = _load_preparation(db, experiment_id, brain)
            seen = self._completion_snapshot(db, brain, preparation)
            references = []
            lineages = []
            for link in seen[0]:
                request = _request(json.loads(link['request_json']))
                lineages.append(
                    load_preparation_lineage(
                        db,
                        brain,
                        request,
                        blobs=self.blobs,
                        current=True,
                        require_link=True,
                        trial_id=link['trial_id'],
                    )
                )
                references.append(self._reference(principal, link))
        self._ensure_cleaned(workspace, seen[1])
        self._observe(principal, state[1])
        with self.store._Tx(self.store) as db:
            replayed = self.assets._replay(db, brain, event_key, _COMPLETE, payload)
            if replayed is not None:
                return replayed
            experiment, fresh = self._state(db, principal, experiment_id, expected_generation)
            moved = experiment['phase'] != 'preparing' or fresh != state
            if moved or self._completion_snapshot(db, brain, preparation) != seen:
                raise IM.ConflictError('preparation_completion_changed')
            self._observe(principal, state[1])
            for lineage in lineages:
                current_preparation_fences(db, brain, lineage)
            db.execute(_PROPOSING_QUERY, (time.time(), experiment_id, brain))
            sealed = {
                'experiment_id': experiment_id,
                'preparation_id': preparation['id'],
                'schedule_hash': preparation['schedule_hash'],
                'phase': 'proposing',
                'generation': expected_generation + 1,
                'result_refs': references,
            }
            self.assets._event(db, principal, event_key, _COMPLETE, payload, sealed)
            return sealed
