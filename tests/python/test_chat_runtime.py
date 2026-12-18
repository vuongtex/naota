from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import asyncio

from chat_runtime import ChatRuntime


async def _gather(goal, event) -> None:
    goal.append(event)


def test_work_outlasts_caller_drop_link_and_reruns_capture() -> None:
    async def situation() -> None:
        rt_core = ChatRuntime()
        release_val = asyncio.Event()
        received_val = []

        async def labor() -> None:
            await release_val.wait()

        job_item = asyncio.create_task(labor())
        rt_core.register_job('sid-1', job_item, 'chat:turn-1')
        rt_core.add_client('tab-1', lambda event: _gather(received_val, event))

        await rt_core.publish({'type': 'stream', 'session_id': 'sid-1', 'content': 'dang chay'})
        rt_core.remove_client('tab-1')

        assert not job_item.cancelled()
        assert not job_item.done()
        assert rt_core.snapshot() == [{'session_id': 'sid-1', 'text': 'dang chay'}]

        rejoined = []
        rt_core.add_client('tab-2', lambda event: _gather(rejoined, event))
        await rt_core.publish({'type': 'stream', 'session_id': 'sid-1', 'content': ' tiep'})
        assert rejoined[-1]['content'] == ' tiep'
        assert rt_core.snapshot() == [{'session_id': 'sid-1', 'text': 'dang chay tiep'}]

        release_val.set()
        await job_item
        rt_core.finish_job('sid-1', job_item)
        assert rt_core.snapshot() == []

    asyncio.run(situation())


def test_halt_aborts_only_chosen_conv() -> None:
    async def situation() -> None:
        rt_core = ChatRuntime()
        keep_held = asyncio.Event()

        async def labor() -> None:
            await keep_held.wait()

        initial = asyncio.create_task(labor())
        other2 = asyncio.create_task(labor())
        rt_core.register_job('sid-1', initial, 'chat:first')
        rt_core.register_job('sid-2', other2, 'chat:second')

        assert rt_core.cancel_session('sid-1') == 'chat:first'
        await asyncio.sleep(0)
        assert initial.cancelled()
        assert not other2.done()

        other2.cancel()
        await asyncio.gather(other2, return_exceptions=True)

    asyncio.run(situation())


def test_sluggish_screen_gets_flow_parts_collapsed_not_lost() -> None:
    """A page that falls behind while an answer streams token by token is not
    dropped at BACKLOG_MAX; the queued pieces of one answer fold into one event,
    in order, and nothing else is merged."""
    import chat_runtime as cr

    async def situation() -> None:
        rt_core = ChatRuntime()
        guard = asyncio.Event()
        received2 = []
        lost = []

        async def sluggish(event) -> None:
            await guard.wait()
            received2.append(event)

        rt_core.add_client('phone', sluggish, lambda: lost.append(True))
        num = cr.BACKLOG_MAX * 3
        prior_await_for = cr.SEND_WAIT_S
        cr.SEND_WAIT_S = 0.001
        try:
            for idx in range(num):
                await rt_core.publish(
                    {'type': 'stream', 'session_id': 's', 'content': 'ab', 'tts': False}
                )
            await rt_core.publish({'type': 'tool_call', 'session_id': 's', 'tool': 'Bash'})
            await rt_core.publish(
                {'type': 'stream', 'session_id': 's', 'content': 'Z', 'tts': False}
            )
            await rt_core.publish(
                {'type': 'stream', 'session_id': 'other', 'content': 'Q', 'tts': False}
            )
        finally:
            cr.SEND_WAIT_S = prior_await_for
        guard.set()
        for _ in range(50):
            await asyncio.sleep(0)
        assert not lost
        assert [exc['type'] for exc in received2] == [
            'stream',
            'stream',
            'tool_call',
            'stream',
            'stream',
        ]
        assert received2[0]['content'] + received2[1]['content'] == 'ab' * num
        assert (
            received2[3]['content'] == 'Z'
            and received2[4]['content'] == 'Q'
            and received2[4]['session_id'] == 'other'
        )

    asyncio.run(situation())


def test_collapsing_never_edits_an_signal_another_screen_holds() -> None:
    from collections import deque
    from chat_runtime import _xep_hang

    initial = {'type': 'stream', 'session_id': 's', 'content': 'a'}
    alternate_screen = deque([initial])
    this_screen = deque([initial])
    _xep_hang(this_screen, {'type': 'stream', 'session_id': 's', 'content': 'b'})
    assert this_screen[-1]['content'] == 'ab'
    assert initial['content'] == 'a' and alternate_screen[0]['content'] == 'a'
    _xep_hang(this_screen, {'type': 'stream', 'session_id': 's', 'content': 'c', 'tts': True})
    assert len(this_screen) == 2  # different fields: kept apart


if __name__ == '__main__':
    # CI chạy TỪNG FILE như script (`python tests/python/test_x.py`), không
    # gọi pytest. Thiếu block này thì file chỉ định nghĩa hàm rồi thoát 0 -
    # test "xanh" mà chưa từng chạy một assertion nào. Bảy file từng ở tình
    # trạng đó, và bốn assertion trong số chúng đang ĐỎ mà không ai biết (xem
    # CHANGELOG 0.13.2).
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        raise SystemExit(0)
    raise SystemExit(pytest.main([__file__, '-q']))
