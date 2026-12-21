"""Private folders and journals for each attempt of a real operation id.

An attempt lives at `<root>/<operation id>/attempt-<n>`: a read-only `input.json` next to an
`outputs` folder. A journal kept in `<root>/.journal` records what was laid out there, and the
brain lock taken through this object doubles as the solver lock. A folder is only ever removed
when the journal (or a receipt handed back by the caller) shows it belongs to that operation.
"""

from __future__ import annotations

import json
import shutil
import stat
import threading
from pathlib import Path

from improvement_blobs import MAX_ASSET_BYTES, check_ancestry
from improvement_experiment_protocol import _id
from improvement_operation_protocol import operation_materialization
from improvement_sandbox import (
    TrialWorkspace,
    _atomic,
    _bytes_hash,
    _private_directory,
    _try_workspace_lifetime_lock,
    _workspace_mutation_lock,
)
from improvement_store import _hash, _json

_INPUT_NAME = 'input.json'
_OUTPUT_NAME = 'outputs'
_LIFETIME_SPACE = '.lifetimes'
_JOURNAL_LIMIT = 16384
_VALID_ATTEMPTS = (1, 2)
_STATES = ('preparing', 'prepared', 'cleaned')
_RECORD_FIELDS = frozenset(('state', 'input_hash', 'receipt'))
_RECEIPT_FIELDS = frozenset(
    (
        'operation_id',
        'attempt',
        'role',
        'purpose',
        'path',
        'input_path',
        'output_root',
        'input_hash',
        'request_hash',
    )
)
# Each operation runs as exactly one of these role and purpose pairs.
_ALLOWED_RUNS = (
    ('improver', 'improve_propose'),
    ('semantic_reviewer', 'improve_evaluate'),
    ('composer', 'improve_compose'),
)


class OperationWorkspaceCleanupError(RuntimeError):
    def __init__(self):
        super().__init__('operation_workspace_cleanup_failed')


def _lock_key(op_id, n):
    return f'{op_id}:{n}'


def _receipt_shaped(candidate):
    return type(candidate) is dict and candidate.keys() == _RECEIPT_FIELDS


def _within(child, parent):
    return child.resolve().is_relative_to(parent.resolve())


def _layout(folder):
    """The three locations a receipt names for an attempt folder, as strings."""
    return str(folder), str(folder / _INPUT_NAME), str(folder / _OUTPUT_NAME)


def _describes(entry, op_id, n, folder, wanted):
    """True when a journal entry is about this very attempt and agrees with `wanted` if given."""
    ticket = entry['receipt']
    checks = (
        lambda: _receipt_shaped(ticket) and entry['state'] in _STATES,
        lambda: ticket['operation_id'] == op_id and type(ticket['attempt']) is int,
        lambda: ticket['attempt'] == n
        and (ticket['path'], ticket['input_path'], ticket['output_root']) == _layout(folder),
        lambda: ticket['input_hash'] == entry['input_hash'],
        lambda: (ticket['role'], ticket['purpose']) in _ALLOWED_RUNS,
    )
    if not all(check() for check in checks):
        return False
    if wanted is None:
        return True
    return _receipt_shaped(wanted) and _json(ticket) == _json(wanted)


def _read_capped(path, cap, error):
    check_ancestry(path)
    with path.open('rb') as stream:
        blob = stream.read(cap + 1)
    if len(blob) > cap:
        raise ValueError(error)
    return blob


def _unlock_inside(real):
    """An rmtree error hook: make a child writable (input.json is read-only) and retry it."""

    def retry(action, name, _error):
        child = Path(name)
        check_ancestry(child)
        if not child.resolve().is_relative_to(real):
            raise ValueError('invalid_operation_cleanup_child')
        child.chmod(stat.S_IREAD | stat.S_IWRITE)
        action(name)

    return retry


class OperationWorkspace:
    def __init__(self, root, *, brain_barrier):
        if type(brain_barrier) is not TrialWorkspace:
            raise TypeError('concrete_solver_brain_barrier_required')
        base = Path(root).absolute()
        self.root = base
        # Operations sit next to the trials of the same brain and share that barrier.
        if base != brain_barrier.root.parent / 'operations':
            raise ValueError('operation_workspace_root_mismatch')
        check_ancestry(base)
        self.brain_barrier = brain_barrier
        # Keyed by id(pair): (pair, op_id, n) for every execution this object handed out.
        self._issued = {}
        self._issued_guard = threading.RLock()

    def _paths(self, identifier, attempt):
        """The attempt folder and its journal file, once both are checked safe."""
        _id(identifier)
        if type(attempt) is not int or attempt not in _VALID_ATTEMPTS:
            raise ValueError('invalid_operation_attempt')
        spot = self.root / identifier / f'attempt-{attempt}'
        digest = _bytes_hash(_lock_key(identifier, attempt).encode())
        log = self.root / '.journal' / f'{digest}.json'
        for each in (spot, log):
            check_ancestry(each)
        if spot == self.root or not _within(spot, self.root):
            raise ValueError('invalid_operation_workspace')
        return spot, log

    def _try_lifetime(self, op_id, n):
        return _try_workspace_lifetime_lock(self.root, _LIFETIME_SPACE, _lock_key(op_id, n))

    def _change_lock(self, op_id, n):
        return _workspace_mutation_lock(self.root, _lock_key(op_id, n))

    def acquire_execution(self, brain, identifier, attempt):
        """The brain lock and then the attempt lifetime lock, or None if either is busy."""
        self._paths(identifier, attempt)
        brain_lock = self.brain_barrier.acquire_brain_execution(brain)
        if brain_lock is not None:
            try:
                life = self._try_lifetime(identifier, attempt)
                if life is not None:
                    pair = brain_lock, life
                    with self._issued_guard:
                        self._issued[id(pair)] = (pair, identifier, attempt)
                    return pair
                brain_lock.close()
            except BaseException:
                brain_lock.close()
                raise
        return None

    def _lookup(self, pair):
        found = self._issued.get(id(pair))
        return found if found is not None and found[0] is pair else None

    def release_execution(self, handles):
        with self._issued_guard:
            if self._lookup(handles) is None:
                raise ValueError('operation_lifetime_unowned')
            TrialWorkspace.release_execution(handles)
            self._issued.pop(id(handles))

    def cleanup_owned(self, identifier, attempt, expected, handles):
        """For the runner, after worker and checker closed but with both locks still held."""
        with self._issued_guard:
            found = self._lookup(handles)
            live = found is not None and all(not h.closed for h in handles)
            if not live or found[1:] != (identifier, attempt):
                raise ValueError('operation_lifetime_unowned')
            if expected is None:
                spot, log = self._paths(identifier, attempt)
                entry = self._load_entry(identifier, attempt, spot, log)
                if entry is not None:
                    expected = entry['receipt']
            return self._erase(identifier, attempt, expected)

    def _load_entry(self, op_id, n, spot, log, wanted=None):
        """The journal entry of an attempt or None if absent; anything malformed raises."""
        if not log.exists():
            return None
        entry = json.loads(_read_capped(log, _JOURNAL_LIMIT, 'invalid_operation_journal'))
        well_formed = type(entry) is dict and entry.keys() == _RECORD_FIELDS
        if not well_formed or not _describes(entry, op_id, n, spot, wanted):
            raise ValueError('invalid_operation_journal')
        from improvement_experiment_protocol import _digest

        for field in ('input_hash', 'request_hash'):
            _digest(entry['receipt'][field])
        return entry

    def _write_entry(self, log, entry):
        _atomic(log, _json(entry).encode())

    def prepare(self, identifier, attempt, value):
        """Lay out an attempt and journal it, returning the receipt; a repeat call changes nothing."""
        manifest = operation_materialization(value)
        if manifest['operation_id'] != identifier:
            raise ValueError('operation_identity_changed')
        body = _json(manifest).encode('utf-8')
        body_hash = _bytes_hash(body)
        spot, log = self._paths(identifier, attempt)
        with self._change_lock(identifier, attempt):
            prior = self._load_entry(identifier, attempt, spot, log)
            if prior is None:
                return self._lay_out(identifier, attempt, spot, log, manifest, body, body_hash)
            if prior['state'] != 'prepared' or prior['input_hash'] != body_hash:
                raise ValueError('operation_workspace_conflict')
            self.validate(prior['receipt'])
            return prior['receipt']

    def _lay_out(self, op_id, n, spot, log, manifest, body, body_hash):
        # Without a journal this folder came from something we cannot vouch for.
        if spot.exists():
            raise ValueError('operation_workspace_orphaned')
        _private_directory(spot)
        (spot / _OUTPUT_NAME).mkdir(mode=0o700)
        req = manifest['request']
        where, input_at, outputs_at = _layout(spot)
        ticket = dict(
            operation_id=op_id,
            attempt=n,
            role=req['role'],
            purpose=req['purpose'],
            path=where,
            input_path=input_at,
            output_root=outputs_at,
            input_hash=body_hash,
            request_hash=_hash(req),
        )
        log.parent.mkdir(exist_ok=True)
        # "preparing" is journaled before input.json exists, "prepared" only after it is in place.
        entry = dict(state='preparing', input_hash=body_hash, receipt=ticket)
        self._write_entry(log, entry)
        frozen = spot / _INPUT_NAME
        _atomic(frozen, body)
        frozen.chmod(0o400)
        entry['state'] = 'prepared'
        self._write_entry(log, entry)
        return ticket

    def validate(self, receipt):
        """Check a prepared attempt's input and receipt are untouched and return its manifest."""
        if not _receipt_shaped(receipt):
            raise ValueError('invalid_operation_receipt')
        op_id, n = receipt['operation_id'], receipt['attempt']
        spot, log = self._paths(op_id, n)
        entry = self._load_entry(op_id, n, spot, log, receipt)
        if entry is None or entry['state'] != 'prepared':
            raise ValueError('operation_workspace_unprepared')
        blob = _read_capped(spot / _INPUT_NAME, MAX_ASSET_BYTES * 2, 'operation_input_changed')
        if _bytes_hash(blob) != receipt['input_hash']:
            raise ValueError('operation_input_changed')
        manifest = operation_materialization(json.loads(blob))
        req = manifest['request']
        if not (
            manifest['operation_id'] == op_id
            and _hash(req) == receipt['request_hash']
            and req['role'] == receipt['role']
            and req['purpose'] == receipt['purpose']
        ):
            raise ValueError('operation_receipt_changed')
        return manifest

    def cleanup_proven(self, identifier, attempt, expected):
        """Remove an attempt no one runs (its lifetime lock is free); False while still in use."""
        self._paths(identifier, attempt)
        life = self._try_lifetime(identifier, attempt)
        if life is None:
            return False
        try:
            return self._erase(identifier, attempt, expected)
        finally:
            life.close()

    def _erase(self, op_id, n, wanted):
        spot, log = self._paths(op_id, n)
        with self._change_lock(op_id, n):
            entry = self._load_entry(op_id, n, spot, log, wanted)
            check_ancestry(spot)
            # Both sides must agree: a journal entry exactly when a receipt was given.
            if (entry is None) != (wanted is None) or (entry is None and spot.exists()):
                raise ValueError('operation_cleanup_unproven')
            real = spot.resolve()
            if real == self.root.resolve() or not _within(real, self.root):
                raise ValueError('invalid_operation_cleanup_target')
            if spot.exists():
                shutil.rmtree(spot, onexc=_unlock_inside(real))
            if entry is not None:
                entry['state'] = 'cleaned'
                self._write_entry(log, entry)
            after = self._load_entry(op_id, n, spot, log, wanted)
            if spot.exists() or (after is not None and after['state'] != 'cleaned'):
                raise ValueError('operation_cleanup_incomplete')
            return True
