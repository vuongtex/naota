"""Selector sockets completing for real; standard library only, no app state and no children."""

import asyncio
from pathlib import Path
import socket
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'server'))

from improvement_image_channel import ImageMetadataChannel
from improvement_private_channel import PrivateWorkerChannelV2


@unittest.skipIf(
    sys.platform == 'win32', 'POSIX readiness semantics; Windows native qualification uses Proactor'
)
class SelectorChannelTeardownTests(unittest.IsolatedAsyncioTestCase):
    def _setupAsyncioRunner(self):
        # Drive the public selector API itself, with no synthetic futures.
        self._asyncioRunner = asyncio.Runner(debug=True, loop_factory=asyncio.SelectorEventLoop)

    async def test_wind_down_resolves_actual_waiting_receive_before_descriptor_close(self):
        binder = {
            'kind': 'trial',
            'launch_nonce': 'a' * 64,
            'worker_pid': 123,
            'worker_birth': 456,
            'identity': {'trial_id': 'trial-a', 'attempt': 1, 'input_hash': 'b' * 64},
            'invocations': [
                {'purpose': intent, 'nonce': str(position + 1) * 64}
                for position, intent in enumerate(
                    ('adapter_version', 'auth_status', 'sdk_version', 'query')
                )
            ],
        }
        for variant in ('image', 'private'):
            with self.subTest(kind=variant):
                left, right = socket.socketpair()
                left.setblocking(False)
                right.setblocking(False)
                try:
                    if variant == 'image':
                        holder = ImageMetadataChannel(
                            left,
                            role='guardian',
                            nonce='a' * 64,
                            worker_pid=123,
                            worker_birth=456,
                            timeout=1,
                            close_timeout=0.2,
                        )
                        current_operation = asyncio.create_task(holder.receive_create())
                        jobs = lambda: tuple(holder._io_tasks)
                    else:
                        holder = PrivateWorkerChannelV2(
                            left,
                            role='host',
                            binding=binder,
                            timeout=1,
                            close_timeout=0.2,
                            lifetime_timeout=2,
                        )
                        current_operation = asyncio.create_task(holder.receive())
                        jobs = lambda: tuple(holder._tasks)
                    while not jobs():
                        await asyncio.sleep(0)
                    seen = jobs()
                    await asyncio.sleep(
                        0.01
                    )  # The genuine sock_recv is registered; no data and no EOF from the peer.
                    current_operation.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await current_operation
                    self.assertTrue(holder.closed)
                    self.assertEqual(left.fileno(), -1)
                    self.assertTrue(seen)
                    self.assertTrue(all(job.done() and not job.cancelled() for job in seen))
                finally:
                    try:
                        right.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    right.close()
                    # A failing assertion must still not close a descriptor that the
                    # reader under test has registered.
                    leftover = {job for job in (current_operation, *jobs()) if not job.done()}
                    if leftover:
                        _, leftover = await asyncio.wait(leftover, timeout=1)
                    # Drain for the failure path only; it takes no part in the
                    # assertions about uncancelled completion above.
                    for unparsed in leftover:
                        unparsed.cancel()
                    await asyncio.gather(current_operation, *jobs(), return_exceptions=True)
                    left.close()


if __name__ == '__main__':
    unittest.main()
