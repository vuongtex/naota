"""Private socket pairs and nothing else: no app configuration, filesystem, database or child."""

import asyncio
import importlib.util
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

SERVER = Path(__file__).resolve().parents[2] / 'server'
sys.path.insert(0, str(SERVER))
if (SERVER / 'improvement_private_channel.py').exists():
    import improvement_private_channel as channel
else:
    channel = None


class PrivateChannelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.assertIsNotNone(channel, 'private worker channel absent')
        self.left, self.right = socket.socketpair()
        self.left.setblocking(False)
        self.right.setblocking(False)
        self.binding = {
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
        self.owners = []

    def owner(self, sock, role):
        outcome = channel.PrivateWorkerChannelV2(
            sock,
            binding=self.binding,
            role=role,
            timeout=0.2,
            close_timeout=0.3,
            lifetime_timeout=2,
        )
        self.owners.append(outcome)
        return outcome

    async def asyncTearDown(self):
        for holder in self.owners:
            if not holder.close_authority_lost:
                await holder.aclose()
        self.left.close()
        self.right.close()

    async def test_both_directions_sequence_and_raw_event_values(self):
        host_side, helper_proc = self.owner(self.left, 'host'), self.owner(self.right, 'worker')
        sent = await helper_proc.send({'type': 'endpoints_adopted'})
        self.assertEqual(await host_side.receive(), sent)
        self.assertEqual(sent['sequence'], 1)
        occurrence = {
            'type': 'engine_event',
            **self.binding['identity'],
            'event': {'type': 'tool_result', 'is_error': None, 'content': 'Tiếng Việt\r\n'},
        }
        await helper_proc.send(occurrence)
        frame = await host_side.receive()
        self.assertEqual((frame['sequence'], frame['body']), (2, occurrence))
        ack = {'type': 'engine_start_ack', **self.binding['identity']}
        await host_side.send(ack)
        self.assertEqual((await helper_proc.receive())['body'], ack)

    async def test_eof_resolves_uncancelled_reader_before_closed(self):
        host_side = self.owner(self.left, 'host')
        consumer = asyncio.create_task(host_side.receive())
        while not host_side._tasks:
            await asyncio.sleep(0)
        seen = tuple(host_side._tasks)
        self.right.close()
        with self.assertRaises(channel.PrivateChannelError):
            await consumer
        self.assertTrue(host_side.closed)
        self.assertTrue(seen)
        self.assertTrue(all(job.done() and not job.cancelled() for job in seen))

    async def test_incomplete_frame_deadline_poison_never_resynchronizes(self):
        host_side = self.owner(self.left, 'host')
        await asyncio.get_running_loop().sock_sendall(self.right, b'\x00\x00\x00\x64{')
        with self.assertRaises(channel.PrivateChannelError):
            await host_side.receive(timeout=0.03)
        self.assertTrue(host_side.closed and host_side.poisoned)
        with self.assertRaises(channel.PrivateChannelError):
            await host_side.receive()

    async def test_recurring_cancellation_waits_for_owned_close_and_genuine_io_completion(self):
        host_side = self.owner(self.left, 'host')
        began, let_go = asyncio.Event(), asyncio.Event()
        pristine = host_side._close_impl

        async def stalled():
            began.set()
            await let_go.wait()
            await pristine()

        host_side._close_impl = stalled
        job = asyncio.create_task(host_side.receive())
        try:
            while not host_side._tasks:
                await asyncio.sleep(0)
            seen = tuple(host_side._tasks)
            job.cancel()
            await began.wait()
            job.cancel()
            await asyncio.sleep(0.01)
            self.assertFalse(job.done())
        finally:
            let_go.set()
            await asyncio.gather(job, return_exceptions=True)
        with self.assertRaises(asyncio.CancelledError):
            await job
        self.assertTrue(host_side.closed)
        self.assertTrue(seen)
        self.assertTrue(all(entry.done() and not entry.cancelled() for entry in seen))

    async def test_preclose_failure_retains_live_socket_for_reattempt(self):
        host_side = self.owner(self.left, 'host')
        pristine = socket.socket.close

        def broke(sock):
            if sock is self.left:
                raise OSError('controlled preclose fault')
            return pristine(sock)

        with patch.object(socket.socket, 'close', broke):
            with self.assertRaises(channel.PrivateChannelCleanupError) as trapped:
                await host_side.aclose()
        self.assertIs(trapped.exception.owner, host_side)
        self.assertFalse(host_side.closed or host_side.close_authority_lost)
        self.assertGreaterEqual(self.left.fileno(), 0)
        await host_side.aclose()
        self.assertTrue(host_side.closed)

    async def test_postclose_error_retains_unrecognized_and_never_blindly_retries(self):
        host_side = self.owner(self.left, 'host')
        pristine, invocations = socket.socket.close, []

        def broke(sock):
            if sock is self.left:
                invocations.append(True)
                pristine(sock)
                raise OSError('controlled postclose fault')
            return pristine(sock)

        with patch.object(socket.socket, 'close', broke):
            for _ in range(2):
                with self.assertRaises(channel.PrivateChannelCleanupError):
                    await host_side.aclose()
        self.assertEqual(len(invocations), 1)
        self.assertFalse(host_side.closed)
        self.assertTrue(host_side.close_authority_lost)
        self.assertEqual(self.left.fileno(), -1)

    async def test_cancellation_after_successful_close_retains_actual_teardown_fact(self):
        host_side = self.owner(self.left, 'host')
        pristine = asyncio.shield

        async def cancelled_after_completion(task):
            await pristine(task)
            raise asyncio.CancelledError

        with patch.object(asyncio, 'shield', side_effect=cancelled_after_completion):
            with self.assertRaises(asyncio.CancelledError):
                await host_side.aclose()
        self.assertTrue(host_side.closed)
        self.assertNotIn(host_side, channel._RETAINED)

    async def test_receive_silence_uses_lifetime_not_short_send_timeout(self):
        host_side = channel.PrivateWorkerChannelV2(
            self.left,
            binding=self.binding,
            role='host',
            timeout=0.02,
            close_timeout=0.3,
            lifetime_timeout=1,
        )
        self.owners.append(host_side)
        from improvement_native_protocol import encode_private_packet2

        frame = {
            'version': 2,
            'sequence': 1,
            **{
                lookup_key: self.binding[lookup_key]
                for lookup_key in ('launch_nonce', 'worker_pid', 'worker_birth')
            },
            'body': {'type': 'endpoints_adopted'},
        }

        async def later():
            await asyncio.sleep(0.06)
            await asyncio.get_running_loop().sock_sendall(
                self.right,
                encode_private_packet2(
                    frame, binding=self.binding, direction='worker', expected_sequence=1
                ),
            )

        sender = asyncio.create_task(later())
        try:
            self.assertEqual(await host_side.receive(), frame)
        finally:
            await sender

    async def test_consumed_stream_does_not_retain_finished_plaintext_frames(self):
        host_side, helper_proc = self.owner(self.left, 'host'), self.owner(self.right, 'worker')
        body_bytes = {
            'type': 'engine_event',
            **self.binding['identity'],
            'event': {'type': 'observation', 'content': 'x' * 16384},
        }
        for _ in range(32):
            await helper_proc.send(body_bytes)
            await host_side.receive()
        for holder in (host_side, helper_proc):
            self.assertEqual(
                len(holder._tasks), 0, 'consumed completed results retained across stream'
            )
            self.assertEqual(
                len(holder._buffers), 0, 'settled plaintext frame buffers retained across stream'
            )


if __name__ == '__main__':
    unittest.main()
