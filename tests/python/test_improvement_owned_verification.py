"""Adapter verification has to settle before a cancellation may leave the call."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
from pathlib import Path
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from improvement_claude import ClaudeTrialAdapter
from improvement_operation_adapter import ClaudeOperationAdapter
from improvement_store import _hash


class OwnedVerificationTests(unittest.IsolatedAsyncioTestCase):
    async def _cancel(self, operation):
        variant = ClaudeOperationAdapter if operation else ClaudeTrialAdapter
        bridge = object.__new__(variant)
        bridge.pin = {'fixture': 'no native runtime'}
        bridge.before_engine_start = lambda: None
        # Old manifest versions (trial 3, operation 1) take the owned-verification path, not the native parent.
        spec = {
            'version': 1 if operation else 3,
            'engine_config_hash': _hash(bridge.pin),
            'brain_id': 'synthetic',
        }
        bridge._native_boundary = None
        bridge._native = SimpleNamespace(_native_boundary=None)
        bridge.workspace_root = Path('synthetic-unread-workspace')
        bridge.workspace = SimpleNamespace(
            root=bridge.workspace_root, validate=lambda receipt: spec
        )
        began, let_go = threading.Event(), threading.Event()

        def verify():
            began.set()
            if not let_go.wait(10):
                raise RuntimeError('synthetic verification barrier expired')
            return {'supported': True, 'capability_hash': 'c' * 64}

        bridge.verify = verify
        ident_info = (
            {
                'operation_id': 'synthetic-operation',
                'attempt': 1,
                'role': 'proposer',
                'purpose': 'compose',
            }
            if operation
            else {'trial_id': 'synthetic-trial', 'attempt': 1}
        )
        req = {
            'version': 1,
            **ident_info,
            'deadline_at': time.time() + 30,
            'engine_config_hash': spec['engine_config_hash'],
            'capability_hash': 'c' * 64,
        }
        receipt = {**ident_info}
        # Validation is not what this case is about: run the adapter generator up to
        # its preflight boundary, with no files, no SDK and no native launch.
        with (
            patch('improvement_sandbox.TrialWorkspace', return_value=bridge.workspace),
            patch('improvement_native_transport.execute_worker') as launch,
        ):
            flow = bridge.execute(req, receipt)
            job = asyncio.create_task(anext(flow))
            try:
                self.assertTrue(await asyncio.to_thread(began.wait, 10))
                job.cancel()
                await asyncio.sleep(0.05)
                job.cancel()
                await asyncio.sleep(0.05)
                self.assertFalse(job.done(), 'adapter abandoned its running verification')
                launch.assert_not_called()
            finally:
                let_go.set()
                await asyncio.gather(job, return_exceptions=True)
                await flow.aclose()
            with self.assertRaises(asyncio.CancelledError):
                await job
            launch.assert_not_called()

    async def test_trial_adapter_recurring_abort_waits_for_verification(self):
        await self._cancel(False)

    async def test_operation_adapter_recurring_abort_waits_for_verification(self):
        await self._cancel(True)


if __name__ == '__main__':
    unittest.main()
