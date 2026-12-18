"""The CLI fast path streams Antigravity and Grok text as it comes.

    python tests/python/test_cli_sub_doc_stream.py

`_cli_sub_doc` turns an Antigravity or Grok turn into `_api_stream` events for
every chat path without tools (Telegram, dedicated bots, the shortcut). It
dropped the engines' `delta` pieces and sent the answer only from `final`, so
even a one-line reply appeared once the CLI had exited.
"""

import _paths  # noqa: F401

import asyncio

import main as srv
import pytest


class FakeCli:
    def __init__(self, events) -> None:
        self.events = events

    async def query(self, prompt):
        for event in self.events:
            yield event


def run(events):
    async def run_it():
        return [event async for event in srv._cli_sub_doc(FakeCli(events), 'hi', 'm')]

    return asyncio.run(run_it())


def texts(out):
    return [event['content'] for event in out if event.get('type') == 'text']


def test_deltas_go_out_as_they_come_and_final_is_not_repeated() -> None:
    out = run(
        [
            {'type': 'delta', 'content': 'Xin '},
            {'type': 'delta', 'content': 'chào!'},
            {'type': 'final', 'content': 'Xin chào!'},
        ]
    )
    assert texts(out) == ['Xin ', 'chào!']


def test_final_alone_still_answers() -> None:
    out = run([{'type': 'final', 'content': 'Một câu.'}])
    assert texts(out) == ['Một câu.']


def test_final_adds_only_what_the_pieces_did_not_carry() -> None:
    out = run(
        [
            {'type': 'delta', 'content': 'Trả lời.'},
            {'type': 'final', 'content': 'Trả lời.\n\n(cảnh báo)'},
        ]
    )
    assert ''.join(texts(out)) == 'Trả lời.\n\n(cảnh báo)'


def test_tool_calls_and_errors_still_pass_through() -> None:
    out = run(
        [
            {'type': 'tool_call', 'name': 'run_command', 'input': {'CommandLine': 'ls'}},
            {'type': 'error', 'content': 'boom'},
        ]
    )
    calls = [event for event in out if event.get('type') == 'tool_call']
    assert calls and calls[0]['detail'] == 'ls'
    assert any(event.get('type') == 'error' and event['content'] == 'boom' for event in out)


if __name__ == '__main__':
    raise SystemExit(pytest.main([__file__, '-q']))
