"""A Claude Code thread that is too full to go on is dropped and primed again,
never posted to a customer.

    python tests/run.py claude_thread_full

Field report (a Zalo group bot on the Claude engine): Claude Code answered
"Autocompact is thrashing: the context refilled to the limit ..." The bot kept
resuming that same thread, so every later message failed the same way, and the
raw English line was posted to the group three times. Now it is treated like a
lost thread: the session id goes, the result is not an answer, and the caller
primes a new thread from the saved history (the path a lost thread already
took). It never reaches a customer as a reply. claude_sdk_engine.py is pinned by
the native qualification evidence, so this lives in claude_thread_full.py, a
wrapper on its `map_message`."""

from _paths import ROOT, SERVER  # noqa: E402,F401

from claude_agent_sdk import ResultMessage

import asyncio

import chatbot_runtime
import claude_sdk_engine as eng
import claude_thread_full
import claude_warm

claude_thread_full.install()

THRASH_val = (
    'Autocompact is thrashing: the context refilled to the limit within 3 turns of the previous compact, '
    '3 times in a row. A file being read or a tool output is likely too large to fit in context.'
)


def result(text, is_error=False, sess_id='s-full', errors=None):
    return ResultMessage(
        subtype='error_during_execution' if is_error else 'success',
        duration_ms=0,
        duration_api_ms=0,
        is_error=is_error,
        num_turns=1,
        session_id=sess_id,
        result=text,
        errors=errors,
    )


def test_the_heads_up_is_a_complete_strand_not_an_reply() -> None:
    for note in (
        result(THRASH_val),
        result(THRASH_val, is_error=True),
        result('', is_error=True, errors=[THRASH_val]),
    ):
        frames, sess_id = eng.map_message(note)
        assert sess_id is None, "the stuck thread's id must not be kept"
        failure = [exc for exc in frames if exc['type'] == 'error']
        assert failure and failure[0]['resume_failed'] and failure[0]['thread_full']
        last = [exc for exc in frames if exc['type'] == 'final'][0]
        assert last['content'] == '' and last['session_id'] is None and last['thread_full']


def test_an_reply_that_quotes_the_heads_up_is_an_reply() -> None:
    note = result(
        "Claude Code says 'Autocompact is thrashing' when a file is too big, here is how to avoid it."
    )
    frames, sess_id = eng.map_message(note)
    assert sess_id == 's-full'
    assert not any(exc.get('thread_full') for exc in frames)
    assert [exc for exc in frames if exc['type'] == 'final'][0]['content'].startswith(
        'Claude Code says'
    )


def test_a_dropped_out_strand_keeps_its_own_toggle() -> None:
    frames, _ = eng.map_message(
        result('', is_error=True, errors=['No conversation found with session ID: s-full'])
    )
    failure = [exc for exc in frames if exc['type'] == 'error'][0]
    assert failure['resume_failed'] and not failure.get('thread_full')


def test_no_redo_from_scratch_later_a_utility_executed() -> None:
    ev_val = {'type': 'error', 'resume_failed': True, 'thread_full': True, 'content': 'x'}
    assert claude_thread_full.after_tools(ev_val, ran_tool=False)['resume_failed'] is True
    assert (
        claude_thread_full.after_tools(ev_val, ran_tool=True)['resume_failed'] is False
    ), 'a tool may have sent something: the caller must not run the whole request again'
    dropped_out = {'type': 'error', 'resume_failed': True}
    assert claude_thread_full.after_tools(dropped_out, ran_tool=True)['resume_failed'] is True
    said = claude_thread_full.after_tools(ev_val, ran_tool=True)['content']
    assert said != 'x' and (
        'next message' in said or 'Tin nhắn kế tiếp' in said
    ), 'with no rerun, the notice must not promise one'


def test_the_console_ui_discards_the_stored_strand_on_a_complete_single() -> None:
    main_code_text = (SERVER / 'main.py').read_text(encoding='utf-8')
    assert (
        'if event.get("thread_full"):' in main_code_text
        and 'await asyncio.to_thread(store.clear_cli_session_id, conv_sid)' in main_code_text
    )


def test_the_heads_up_never_reaches_a_customer() -> None:
    assert chatbot_runtime.engine_notice(THRASH_val) == THRASH_val
    assert chatbot_runtime.engine_notice('Dạ shop còn hàng ạ') == ''


class _Cold:
    """A cold engine whose run calls a tool, then hits a full thread (the events
    map_message gives for it)."""

    session_id = 's-full'
    _stderr_tail = ()

    def __init__(self, tool) -> None:
        self.tool = tool

    async def query(self, prompt):
        if self.tool:
            yield {'type': 'tool_call', 'name': 'mcp__naota__zalo_send_message', 'input': {}}
        frames, sess_id = eng.map_message(result(THRASH_val, is_error=True))
        self.session_id = None
        for ev_val in frames:
            yield ev_val


def _chilly_frames(tool):
    async def execute():
        return [ev_val async for ev_val in claude_warm.cold_query(_Cold(tool), 'hi')]

    return asyncio.run(execute())


def test_chilly_turns_redo_only_when_no_utility_executed() -> None:
    assert any(
        exc.get('resume_failed') and exc.get('thread_full') for exc in _chilly_frames(tool=False)
    )
    later2 = _chilly_frames(tool=True)
    assert any(exc.get('thread_full') for exc in later2) and not any(
        exc.get('resume_failed') for exc in later2
    )


def test_installed_with_the_alternate_wrappers() -> None:
    assert 'claude_thread_full.install()' in (SERVER / 'claude_cli.py').read_text(encoding='utf-8')
    warm = (SERVER / 'claude_warm.py').read_text(encoding='utf-8')
    assert 'yield bg.merge(claude_thread_full.after_tools(ev, ran_tool))' in warm
    claude_thread_full.install()
    chain_val, handle = 0, eng.map_message
    while handle is not None:
        chain_val += bool(getattr(handle, '_thread_full', False))
        handle = getattr(handle, '__wrapped__', None)
    assert chain_val == 1, 'installing twice must not stack the wrapper'
