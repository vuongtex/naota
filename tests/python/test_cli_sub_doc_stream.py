"""The CLI fast path streams Antigravity and Grok text as it comes.

    python tests/python/test_cli_sub_doc_stream.py

`_cli_sub_doc` turns an Antigravity or Grok turn into `_api_stream` events for
every chat path without tools (Telegram, dedicated bots, the shortcut). It
dropped the engines' `delta` pieces and sent the answer only from `final`, so
even a one-line reply appeared once the CLI had exited."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio

import main as srv
import pytest


class FakeCli:
    def __init__(self, events) -> None:
        self.events = events

    async def query(self, prompt):
        for ev_val in self.events:
            yield ev_val


def execute(events):
    async def go_fn():
        return [ev_val async for ev_val in srv._cli_sub_doc(FakeCli(events), 'hi', 'm')]

    return asyncio.run(go_fn())


def strings(output):
    return [ev_val['content'] for ev_val in output if ev_val.get('type') == 'text']


def test_deltas_go_output_as_they_come_and_last_is_not_repeated() -> None:
    output = execute(
        [
            {'type': 'delta', 'content': 'Xin '},
            {'type': 'delta', 'content': 'chào!'},
            {'type': 'final', 'content': 'Xin chào!'},
        ]
    )
    assert strings(output) == ['Xin ', 'chào!']


def test_last_solo_still_answers() -> None:
    output = execute([{'type': 'final', 'content': 'Một câu.'}])
    assert strings(output) == ['Một câu.']


def test_last_adds_only_what_the_parts_did_not_carry() -> None:
    output = execute(
        [
            {'type': 'delta', 'content': 'Trả lời.'},
            {'type': 'final', 'content': 'Trả lời.\n\n(cảnh báo)'},
        ]
    )
    assert ''.join(strings(output)) == 'Trả lời.\n\n(cảnh báo)'


def test_utility_invocations_and_errors_still_succeed_through() -> None:
    output = execute(
        [
            {'type': 'tool_call', 'name': 'run_command', 'input': {'CommandLine': 'ls'}},
            {'type': 'error', 'content': 'boom'},
        ]
    )
    invocations = [ev_val for ev_val in output if ev_val.get('type') == 'tool_call']
    assert invocations and invocations[0]['detail'] == 'ls'
    assert any(ev_val.get('type') == 'error' and ev_val['content'] == 'boom' for ev_val in output)


if __name__ == '__main__':
    raise SystemExit(pytest.main([__file__, '-q']))
