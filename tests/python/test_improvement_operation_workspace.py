"""Operation workspace identities and the solver brain barrier that already exists."""

from _paths import ROOT, SERVER  # noqa: F401

import hashlib
import importlib.util
import json
import subprocess
import queue
import sys
import tempfile
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import improvement_store as improvement_store_mod
import improvement_operation_protocol as profile_mod
from improvement_sandbox import TrialWorkspace
from test_improvement_experiment_execution import _acl_only, _REAL_RUN, _REAL_POPEN


def materialization():
    payload_data = {
        'task': 'Return bounded proposal JSON from supplied authorized tuning evidence.',
        'evidence': [{'ref': 'tuning-result-1', 'summary': 'A synthetic row was omitted.'}],
    }
    return {
        'version': 1,
        'brain_id': 'brain-1',
        'operation_id': 'operation-1',
        'engine_config_hash': 'a' * 64,
        'request': {
            'version': 1,
            'experiment_id': 'experiment-1',
            'context_id': 'context-1',
            'definition_hash': 'b' * 64,
            'kind': 'propose',
            'role': 'improver',
            'purpose': 'improve_propose',
            'candidate_id': None,
            'parent_id': None,
            'input_hash': improvement_store_mod._hash(payload_data),
        },
        'data': payload_data,
        'learning_origin': 'compose',
    }


class OperationWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='operation-workspace-')
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(
            patch(
                'subprocess.run',
                side_effect=lambda *positional, **named: _acl_only(_REAL_RUN, *positional, **named),
            )
        )
        self.stack.enter_context(
            patch(
                'subprocess.Popen',
                side_effect=lambda *positional, **named: _acl_only(
                    _REAL_POPEN, *positional, **named
                ),
            )
        )
        self.barrier = TrialWorkspace(self.root / 'trials')

    def workspace(self):
        self.assertIsNotNone(
            importlib.util.find_spec('improvement_operation_workspace'),
            'Actual operation workspace is absent',
        )
        from improvement_operation_workspace import OperationWorkspace

        return OperationWorkspace(self.root / 'operations', brain_barrier=self.barrier)

    def test_manifest_binds_genuine_operation_request_without_trial_or_contender_arm(self):
        validate = getattr(profile_mod, 'operation_materialization', None)
        self.assertTrue(callable(validate), 'Closed operation materialization is absent')
        item_value = materialization()
        self.assertEqual(validate(item_value), item_value)
        for deltas in (
            {'trial_id': 'fake-trial'},
            {'learning_origin': 'production'},
            {'data': {'task': 'Unbound replacement input'}},
            {'native_ready': True},
        ):
            with self.subTest(changes=deltas), self.assertRaises(ValueError):
                validate({**item_value, **deltas})

    def test_actual_receipt_rerun_and_teardown_keep_operation_identity_and_exact_hashes(self):
        sandbox = self.workspace()
        item_value = materialization()
        ticket = sandbox.prepare('operation-1', 1, item_value)
        self.assertEqual(ticket['operation_id'], 'operation-1')
        self.assertEqual((ticket['role'], ticket['purpose']), ('improver', 'improve_propose'))
        self.assertNotIn('trial_id', ticket)
        self.assertEqual(
            ticket['input_hash'],
            hashlib.sha256(improvement_store_mod._json(item_value).encode()).hexdigest(),
        )
        self.assertEqual(sandbox.validate(ticket), item_value)
        self.assertEqual(sandbox.prepare('operation-1', 1, item_value), ticket)
        self.assertTrue(sandbox.cleanup_proven('operation-1', 1, ticket))
        self.assertFalse(Path(ticket['path']).exists())
        with self.assertRaises(ValueError):
            sandbox.prepare('operation-1', 1, item_value)

    def test_solver_and_operation_share_actual_brain_lock_but_other_brain_is_independent(self):
        sandbox = self.workspace()
        held = self.barrier.acquire_brain_execution('brain-1')
        self.assertIsNotNone(held)
        try:
            self.assertIsNone(sandbox.acquire_execution('brain-1', 'operation-1', 1))
            counterpart = sandbox.acquire_execution('brain-2', 'operation-2', 1)
            self.assertIsNotNone(counterpart)
            sandbox.release_execution(counterpart)
        finally:
            held.close()
        claimed = sandbox.acquire_execution('brain-1', 'operation-1', 1)
        self.assertIsNotNone(claimed)
        try:
            self.assertIsNone(self.barrier.acquire_brain_execution('brain-1'))
            self.assertFalse(sandbox.cleanup_proven('operation-1', 1, None))
        finally:
            sandbox.release_execution(claimed)

    def test_teardown_without_journal_may_not_delete_unproven_owner_files(self):
        sandbox = self.workspace()
        file_path, _ = sandbox._paths('operation-1', 1)
        file_path.mkdir(parents=True)
        sentinel_value = file_path / 'owner.txt'
        sentinel_value.write_text('Unproven owner content')
        with self.assertRaisesRegex(ValueError, 'unproven'):
            sandbox.cleanup_proven('operation-1', 1, None)
        self.assertEqual(sentinel_value.read_text(), 'Unproven owner content')

    def test_tampered_or_alien_receipt_never_deletes_actual_workspace(self):
        sandbox = self.workspace()
        ticket = sandbox.prepare('operation-1', 1, materialization())
        file_path, journal = sandbox._paths('operation-1', 1)
        pristine = journal.read_bytes()
        for attribute_name, item_value in (
            ('path', str(self.root)),
            ('operation_id', 'other-op'),
            ('role', 'semantic_reviewer'),
            ('input_hash', 'f' * 64),
            ('attempt', True),
        ):
            with self.subTest(field=attribute_name), self.assertRaises(ValueError):
                sandbox.cleanup_proven('operation-1', 1, {**ticket, attribute_name: item_value})
            self.assertTrue((file_path / 'input.json').is_file())
        for corrupt in (b'not-json', b'{}', b'x' * 16385):
            journal.write_bytes(corrupt)
            with self.subTest(corrupt=corrupt[:12]), self.assertRaises(ValueError):
                sandbox.cleanup_proven('operation-1', 1, ticket)
            self.assertTrue(file_path.exists())
        journal.write_bytes(pristine)
        self.assertTrue(sandbox.cleanup_proven('operation-1', 1, ticket))

    def test_modified_input_and_cross_role_materialization_may_not_rerun(self):
        sandbox = self.workspace()
        item_value = materialization()
        ticket = sandbox.prepare('operation-1', 1, item_value)
        input_path = Path(ticket['input_path'])
        input_path.chmod(0o600)
        input_path.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'input_changed'):
            sandbox.validate(ticket)
        with self.assertRaises(ValueError):
            sandbox.prepare('operation-1', 1, item_value)
        self.assertTrue(sandbox.cleanup_proven('operation-1', 1, ticket))

    def test_other_process_lifetime_blocks_teardown_and_solver_until_host_death(self):
        sandbox = self.workspace()
        ticket = sandbox.prepare('operation-1', 1, materialization())
        code = (
            'import sys; from pathlib import Path; '
            'from improvement_sandbox import TrialWorkspace; '
            'from improvement_operation_workspace import OperationWorkspace; '
            "b=TrialWorkspace(Path(sys.argv[1])/'trials'); "
            "w=OperationWorkspace(Path(sys.argv[1])/'operations',brain_barrier=b); "
            "h=w.acquire_execution('brain-1','operation-1',1); "
            "assert h is not None; print('held',flush=True); sys.stdin.readline()"
        )
        subproc = _REAL_POPEN(
            [
                sys.executable,
                '-c',
                'import sys; sys.path.insert(0,sys.argv.pop(1)); ' + code,
                str(SERVER),
                str(self.root),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=__import__('winproc').no_window(),
        )
        try:
            ready = queue.Queue()
            threading.Thread(
                target=lambda: ready.put(subproc.stdout.readline().strip()), daemon=True
            ).start()
            self.assertEqual(ready.get(timeout=20), 'held')
            self.assertIsNone(self.barrier.acquire_brain_execution('brain-1'))
            self.assertFalse(sandbox.cleanup_proven('operation-1', 1, ticket))
            subproc.kill()
            subproc.communicate(timeout=10)
            self.assertTrue(sandbox.cleanup_proven('operation-1', 1, ticket))
            held = self.barrier.acquire_brain_execution('brain-1')
            self.assertIsNotNone(held)
            held.close()
        finally:
            if subproc.poll() is None:
                subproc.kill()
                subproc.communicate(timeout=10)

    def test_owning_runner_cleans_without_releasing_brain_or_attempt_lifetime(self):
        sandbox = self.workspace()
        ticket = sandbox.prepare('operation-1', 1, materialization())
        claimed = sandbox.acquire_execution('brain-1', 'operation-1', 1)
        self.assertIsNotNone(claimed)
        try:
            verb = getattr(sandbox, 'cleanup_owned', None)
            self.assertTrue(callable(verb), 'Owned cleanup must retain both actual lifetime locks')
            with self.assertRaises(ValueError):
                verb('operation-1', 1, ticket, (claimed[0], claimed[1]))
            self.assertTrue(verb('operation-1', 1, ticket, claimed))
            self.assertIsNone(self.barrier.acquire_brain_execution('brain-1'))
            self.assertFalse(sandbox.cleanup_proven('operation-1', 1, ticket))
        finally:
            sandbox.release_execution(claimed)
        with self.assertRaises(ValueError):
            verb('operation-1', 1, ticket, claimed)


if __name__ == '__main__':
    unittest.main()
