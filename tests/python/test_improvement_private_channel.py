"""The private channel between host and worker, exercised over a local socket pair.

Nothing but the channel module is loaded: no settings, no files, no database and no child
process.
"""

from _paths import SERVER

import asyncio
import socket
import unittest
from unittest.mock import patch

CHANNEL_SOURCE = SERVER / 'improvement_private_channel.py'
if CHANNEL_SOURCE.exists():
    import improvement_private_channel as channel
else:
    channel = None

PURPOSES = ('adapter_version', 'auth_status', 'sdk_version', 'query')
IDENTITY = {'trial_id': 'trial-a', 'attempt': 1, 'input_hash': 'b' * 64}
BULK_ROUNDS = 32


def launch_binding():
    """The binding both ends share. Invocation nonces run '1'*64, '2'*64 and so on."""
    return {
        'kind': 'trial',
        'launch_nonce': 'a' * 64,
        'worker_pid': 123,
        'worker_birth': 456,
        'identity': dict(IDENTITY),
        'invocations': [
            {'purpose': purpose, 'nonce': str(position) * 64}
            for position, purpose in enumerate(PURPOSES, 1)
        ],
    }


async def reader_tasks_of(endpoint):
    """Keep yielding to the loop until the endpoint owns reader tasks, then return them."""
    while not endpoint._tasks:
        await asyncio.sleep(0)
    return tuple(endpoint._tasks)


def faulty_close(target, genuine_close, *, close_first, calls=None):
    """A socket.close stand-in that fails only for ``target``, either before or after the
    real close happened. Every other socket closes normally."""

    def replacement(sock):
        if sock is not target:
            return genuine_close(sock)
        if calls is not None:
            calls.append(True)
        if close_first:
            genuine_close(sock)
            raise OSError('controlled postclose fault')
        raise OSError('controlled preclose fault')

    return replacement


class PrivateChannelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.assertIsNotNone(channel, 'private worker channel absent')
        self.host_sock, self.worker_sock = socket.socketpair()
        for end in (self.host_sock, self.worker_sock):
            end.setblocking(False)
        self.binding = launch_binding()
        self.endpoints = []

    async def asyncTearDown(self):
        for opened in self.endpoints:
            if not opened.close_authority_lost:
                await opened.aclose()
        self.host_sock.close()
        self.worker_sock.close()

    def endpoint(self, sock, role, *, timeout=0.2, lifetime_timeout=2):
        opened = channel.PrivateWorkerChannelV2(
            sock,
            binding=self.binding,
            role=role,
            timeout=timeout,
            close_timeout=0.3,
            lifetime_timeout=lifetime_timeout,
        )
        self.endpoints.append(opened)
        return opened

    def host(self, **options):
        return self.endpoint(self.host_sock, 'host', **options)

    def pair(self):
        return self.host(), self.endpoint(self.worker_sock, 'worker')

    def engine_event(self, event):
        return {'type': 'engine_event', **self.binding['identity'], 'event': event}

    async def send_raw_from_worker(self, data):
        await asyncio.get_running_loop().sock_sendall(self.worker_sock, data)

    def assert_readers_finished(self, endpoint, readers):
        """Closed endpoint, and every reader task ended on its own rather than by cancel."""
        self.assertTrue(endpoint.closed)
        self.assertTrue(readers)
        self.assertTrue(all(reader.done() and not reader.cancelled() for reader in readers))

    async def test_both_directions_sequence_and_raw_event_values(self):
        host, worker = self.pair()
        adopted = await worker.send({'type': 'endpoints_adopted'})
        self.assertEqual(await host.receive(), adopted)
        self.assertEqual(adopted['sequence'], 1)
        # Values travel untouched: None stays None, CRLF and Vietnamese marks survive.
        event = self.engine_event(
            {'type': 'tool_result', 'is_error': None, 'content': 'Tiếng Việt\r\n'}
        )
        await worker.send(event)
        delivered = await host.receive()
        self.assertEqual((delivered['sequence'], delivered['body']), (2, event))
        start_ack = {'type': 'engine_start_ack', **self.binding['identity']}
        await host.send(start_ack)
        answered = await worker.receive()
        self.assertEqual(answered['body'], start_ack)

    async def test_eof_resolves_uncancelled_reader_before_closed(self):
        host = self.host()
        pending_receive = asyncio.create_task(host.receive())
        readers = await reader_tasks_of(host)
        self.worker_sock.close()
        with self.assertRaises(channel.PrivateChannelError):
            await pending_receive
        self.assert_readers_finished(host, readers)

    async def test_incomplete_frame_deadline_poison_never_resynchronizes(self):
        host = self.host()
        # A header that promises 100 bytes, followed by just one.
        await self.send_raw_from_worker(b'\x00\x00\x00\x64{')
        with self.assertRaises(channel.PrivateChannelError):
            await host.receive(timeout=0.03)
        self.assertTrue(host.closed and host.poisoned)
        # Once poisoned, the channel refuses every later read as well.
        with self.assertRaises(channel.PrivateChannelError):
            await host.receive()

    async def test_repeated_cancellation_waits_for_owned_close_and_genuine_io_completion(self):
        host = self.host()
        close_entered = asyncio.Event()
        close_may_finish = asyncio.Event()
        genuine_close = host._close_impl

        async def held_close():
            close_entered.set()
            await close_may_finish.wait()
            await genuine_close()

        host._close_impl = held_close
        pending_receive = asyncio.create_task(host.receive())
        try:
            readers = await reader_tasks_of(host)
            pending_receive.cancel()
            await close_entered.wait()
            # A second cancel while closing must leave the close that is running alone.
            pending_receive.cancel()
            await asyncio.sleep(0.01)
            self.assertFalse(pending_receive.done())
        finally:
            close_may_finish.set()
            await asyncio.gather(pending_receive, return_exceptions=True)
        with self.assertRaises(asyncio.CancelledError):
            await pending_receive
        self.assert_readers_finished(host, readers)

    async def test_preclose_failure_retains_live_socket_for_retry(self):
        host = self.host()
        replacement = faulty_close(self.host_sock, socket.socket.close, close_first=False)
        with (
            patch.object(socket.socket, 'close', replacement),
            self.assertRaises(channel.PrivateChannelCleanupError) as failure,
        ):
            await host.aclose()
        self.assertIs(failure.exception.owner, host)
        # The socket was never closed, so the channel still holds it and may try again.
        self.assertFalse(host.closed or host.close_authority_lost)
        self.assertGreaterEqual(self.host_sock.fileno(), 0)
        await host.aclose()
        self.assertTrue(host.closed)

    async def test_postclose_error_retains_unknown_and_never_blindly_retries(self):
        host = self.host()
        close_calls = []
        replacement = faulty_close(
            self.host_sock, socket.socket.close, close_first=True, calls=close_calls
        )
        with patch.object(socket.socket, 'close', replacement):
            for _attempt in range(2):
                with self.assertRaises(channel.PrivateChannelCleanupError):
                    await host.aclose()
        # The handle may already be released, so a second close would only be a guess.
        self.assertEqual(len(close_calls), 1)
        self.assertFalse(host.closed)
        self.assertTrue(host.close_authority_lost)
        self.assertEqual(self.host_sock.fileno(), -1)

    async def test_cancellation_after_successful_close_retains_actual_teardown_fact(self):
        host = self.host()
        genuine_shield = asyncio.shield

        async def cancel_after_shield(task):
            await genuine_shield(task)
            raise asyncio.CancelledError

        with (
            patch.object(asyncio, 'shield', side_effect=cancel_after_shield),
            self.assertRaises(asyncio.CancelledError),
        ):
            await host.aclose()
        self.assertTrue(host.closed)
        self.assertNotIn(host, channel._RETAINED)

    async def test_receive_silence_uses_lifetime_not_short_send_timeout(self):
        from improvement_native_protocol import encode_private_packet2

        # Silence lasts three send timeouts yet stays well inside the lifetime, so the
        # receive must keep waiting rather than fail.
        host = self.host(timeout=0.02, lifetime_timeout=1)
        shared = self.binding
        expected_frame = {
            'version': 2,
            'sequence': 1,
            'launch_nonce': shared['launch_nonce'],
            'worker_pid': shared['worker_pid'],
            'worker_birth': shared['worker_birth'],
            'body': {'type': 'endpoints_adopted'},
        }
        packet = encode_private_packet2(
            expected_frame, binding=shared, direction='worker', expected_sequence=1
        )

        async def send_after_pause():
            await asyncio.sleep(0.06)
            await self.send_raw_from_worker(packet)

        late_sender = asyncio.create_task(send_after_pause())
        try:
            self.assertEqual(await host.receive(), expected_frame)
        finally:
            await late_sender

    async def test_consumed_stream_does_not_retain_finished_plaintext_frames(self):
        host, worker = self.pair()
        large_event = self.engine_event({'type': 'observation', 'content': 'x' * 16384})
        for _round in range(BULK_ROUNDS):
            await worker.send(large_event)
            await host.receive()
        for side in (host, worker):
            self.assertEqual(
                len(side._tasks), 0, 'consumed completed results retained across stream'
            )
            self.assertEqual(
                len(side._buffers), 0, 'settled plaintext frame buffers retained across stream'
            )


if __name__ == '__main__':
    unittest.main()
