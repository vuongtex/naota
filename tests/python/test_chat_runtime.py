import _paths  # noqa: F401
import asyncio

from chat_runtime import ChatRuntime


async def _collect(target, event) -> None:
    target.append(event)


def test_job_survives_client_disconnect_and_replays_snapshot() -> None:
    async def scenario() -> None:
        runtime = ChatRuntime()
        release = asyncio.Event()
        received = []

        async def work() -> None:
            await release.wait()

        task = asyncio.create_task(work())
        runtime.register_job('sid-1', task, 'chat:turn-1')
        runtime.add_client('tab-1', lambda event: _collect(received, event))

        await runtime.publish({'type': 'stream', 'session_id': 'sid-1', 'content': 'dang chay'})
        runtime.remove_client('tab-1')

        assert not task.cancelled()
        assert not task.done()
        assert runtime.snapshot() == [{'session_id': 'sid-1', 'text': 'dang chay'}]

        reconnected = []
        runtime.add_client('tab-2', lambda event: _collect(reconnected, event))
        await runtime.publish({'type': 'stream', 'session_id': 'sid-1', 'content': ' tiep'})
        assert reconnected[-1]['content'] == ' tiep'
        assert runtime.snapshot() == [{'session_id': 'sid-1', 'text': 'dang chay tiep'}]

        release.set()
        await task
        runtime.finish_job('sid-1', task)
        assert runtime.snapshot() == []

    asyncio.run(scenario())


def test_stop_cancels_only_selected_session() -> None:
    async def scenario() -> None:
        runtime = ChatRuntime()
        hold = asyncio.Event()

        async def work() -> None:
            await hold.wait()

        first = asyncio.create_task(work())
        second = asyncio.create_task(work())
        runtime.register_job('sid-1', first, 'chat:first')
        runtime.register_job('sid-2', second, 'chat:second')

        assert runtime.cancel_session('sid-1') == 'chat:first'
        await asyncio.sleep(0)
        assert first.cancelled()
        assert not second.done()

        second.cancel()
        await asyncio.gather(second, return_exceptions=True)

    asyncio.run(scenario())


def test_slow_page_gets_stream_pieces_folded_not_dropped() -> None:
    """A page that falls behind while an answer streams token by token is not
    dropped at BACKLOG_MAX; the queued pieces of one answer fold into one event,
    in order, and nothing else is merged."""
    import chat_runtime as cr

    async def scenario() -> None:
        runtime = ChatRuntime()
        gate = asyncio.Event()
        got = []
        dropped = []

        async def slow(event) -> None:
            await gate.wait()
            got.append(event)

        runtime.add_client('phone', slow, lambda: dropped.append(True))
        total = cr.BACKLOG_MAX * 3
        old_wait = cr.SEND_WAIT_S
        cr.SEND_WAIT_S = 0.001
        try:
            for idx in range(total):
                await runtime.publish(
                    {'type': 'stream', 'session_id': 's', 'content': 'ab', 'tts': False}
                )
            await runtime.publish({'type': 'tool_call', 'session_id': 's', 'tool': 'Bash'})
            await runtime.publish(
                {'type': 'stream', 'session_id': 's', 'content': 'Z', 'tts': False}
            )
            await runtime.publish(
                {'type': 'stream', 'session_id': 'other', 'content': 'Q', 'tts': False}
            )
        finally:
            cr.SEND_WAIT_S = old_wait
        gate.set()
        for _ in range(50):
            await asyncio.sleep(0)
        assert not dropped
        assert [msg['type'] for msg in got] == [
            'stream',
            'stream',
            'tool_call',
            'stream',
            'stream',
        ]
        assert got[0]['content'] + got[1]['content'] == 'ab' * total
        assert (
            got[3]['content'] == 'Z'
            and got[4]['content'] == 'Q'
            and got[4]['session_id'] == 'other'
        )

    asyncio.run(scenario())


def test_folding_never_edits_an_event_another_page_holds() -> None:
    from collections import deque
    from chat_runtime import _xep_hang

    first = {'type': 'stream', 'session_id': 's', 'content': 'a'}
    other_page = deque([first])
    this_page = deque([first])
    _xep_hang(this_page, {'type': 'stream', 'session_id': 's', 'content': 'b'})
    assert this_page[-1]['content'] == 'ab'
    assert first['content'] == 'a' and other_page[0]['content'] == 'a'
    _xep_hang(this_page, {'type': 'stream', 'session_id': 's', 'content': 'c', 'tts': True})
    assert len(this_page) == 2  # different fields: kept apart


if __name__ == '__main__':
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    sys.exit(pytest.main([__file__, '-q']))
