"""A verification already running on its worker thread survives a cancelled adapter call.

The adapters run verify() off the event loop. Should the call drop that check when it is
cancelled, the native launch could go ahead on a check that never finished.
"""

import asyncio
from pathlib import Path
import threading, time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import _paths  # noqa: F401  (puts server/ on sys.path)

from improvement_store import _hash
from improvement_operation_adapter import ClaudeOperationAdapter
from improvement_claude import ClaudeTrialAdapter

CAPABILITY = 'c' * 64
BARRIER_TIMEOUT = 10
CANCEL_ROUNDS = 2

# Each entry: the adapter class, the old manifest version that still goes through the
# adapter's own verification (not the native parent), and the identity of one attempt.
ADAPTER_CASES = {
    'trial': (ClaudeTrialAdapter, 3, {'trial_id': 'synthetic-trial', 'attempt': 1}),
    'operation': (
        ClaudeOperationAdapter,
        1,
        {
            'operation_id': 'synthetic-operation',
            'attempt': 1,
            'role': 'proposer',
            'purpose': 'compose',
        },
    ),
}


class BlockingVerify:
    """Stands in for verify(): reports that it began, then waits for the test to free it."""

    def __init__(self):
        self.entered = threading.Event()
        self.gate = threading.Event()

    def __call__(self):
        self.entered.set()
        if self.gate.wait(BARRIER_TIMEOUT):
            return {'supported': True, 'capability_hash': CAPABILITY}
        raise RuntimeError('synthetic verification barrier expired')


def bare_adapter(adapter_cls, manifest_version, verify):
    """Build the adapter without running __init__, so there is no native runtime at all.

    The workspace path is never touched; validate() simply hands back the manifest.
    """
    adapter = object.__new__(adapter_cls)
    pin = {'fixture': 'no native runtime'}
    manifest = {
        'version': manifest_version,
        'engine_config_hash': _hash(pin),
        'brain_id': 'synthetic',
    }
    workspace_dir = Path('synthetic-unread-workspace')
    vars(adapter).update(
        pin=pin,
        before_engine_start=lambda: None,
        _native_boundary=None,
        _native=SimpleNamespace(_native_boundary=None),
        workspace_root=workspace_dir,
        workspace=SimpleNamespace(root=workspace_dir, validate=lambda receipt: manifest),
        verify=verify,
    )
    return adapter, manifest


class OwnedVerificationTests(unittest.IsolatedAsyncioTestCase):
    async def cancel_during_verification(self, kind):
        adapter_cls, manifest_version, identity = ADAPTER_CASES[kind]
        verify = BlockingVerify()
        adapter, manifest = bare_adapter(adapter_cls, manifest_version, verify)
        request = {
            'version': 1,
            **identity,
            'deadline_at': time.time() + 30,
            'engine_config_hash': manifest['engine_config_hash'],
            'capability_hash': CAPABILITY,
        }
        # The generator only gets as far as its preflight: nothing is written, the SDK is
        # not loaded and no native process starts. Validation is out of scope here.
        workspace_patch = patch(
            'improvement_sandbox.TrialWorkspace', return_value=adapter.workspace
        )
        with workspace_patch, patch('improvement_native_transport.execute_worker') as launch:
            stream = adapter.execute(request, dict(identity))
            first_item = asyncio.create_task(anext(stream))
            try:
                self.assertTrue(await asyncio.to_thread(verify.entered.wait, BARRIER_TIMEOUT))
                for _ in range(CANCEL_ROUNDS):
                    first_item.cancel()
                    await asyncio.sleep(0.05)
                self.assertFalse(first_item.done(), 'adapter abandoned its running verification')
                self.assertEqual(launch.call_count, 0)
            finally:
                verify.gate.set()
                await asyncio.gather(first_item, return_exceptions=True)
                await stream.aclose()
            with self.assertRaises(asyncio.CancelledError):
                await first_item
            self.assertEqual(launch.call_count, 0)

    async def test_trial_adapter_repeated_cancel_waits_for_verification(self):
        await self.cancel_during_verification('trial')

    async def test_operation_adapter_repeated_cancel_waits_for_verification(self):
        await self.cancel_during_verification('operation')


if __name__ == '__main__':
    unittest.main()
