"""A completed Claude response must not wait forever for the CLI result
envelope."""

from _paths import ROOT, SERVER  # noqa: F401
import asyncio
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-completion-'))
import claude_agent_sdk as sdk
from claude_sdk_engine import ClaudeSDK


def reply(text='Xong', halt='end_turn', parent_val=None):
    return sdk.AssistantMessage(
        content=[sdk.TextBlock(text=text)],
        model='sonnet',
        stop_reason=halt,
        parent_tool_use_id=parent_val,
    )


def result():
    return sdk.ResultMessage(
        subtype='success',
        duration_ms=100,
        duration_api_ms=90,
        is_error=False,
        num_turns=1,
        session_id='s1',
        result='Xong',
        total_cost_usd=0.01,
        usage={'input_tokens': 7, 'output_tokens': 3},
    )


async def execute_scenario_item(notes, monitored_val=True):
    class Client:
        def __init__(self, options=None) -> None:
            self.closed = False

        async def connect(self) -> None:
            pass

        async def query(self, prompt) -> None:
            pass

        async def interrupt(self) -> None:
            raise AssertionError('completed answer needs no interrupt request')

        async def disconnect(self) -> None:
            self.closed = True

        def receive_response(self):
            return notes()

    caller = Client()
    with (
        patch.object(sdk, 'ClaudeSDKClient', return_value=caller),
        patch.object(ClaudeSDK, 'is_available', return_value=True),
        patch.object(
            ClaudeSDK, '_options', return_value=SimpleNamespace(include_hook_events=monitored_val)
        ),
        patch('claude_token_gate.xep_hang', return_value=''),
        patch.dict(
            os.environ,
            {
                'NAOTA_CLAUDE_RESULT_TIMEOUT': '0.05',
                'NAOTA_CLAUDE_IDLE_TIMEOUT': '0',
                'NAOTA_CLAUDE_FIRST_TIMEOUT': '0',
            },
        ),
    ):
        driver = ClaudeSDK(tag='completion-test')
        driver.session_id = 's1'
        frames = []

        async def consume_fn() -> None:
            async for event in driver.query('test'):
                frames.append(event)

        try:
            await asyncio.wait_for(consume_fn(), 0.5)
        except asyncio.TimeoutError:
            raise AssertionError(
                'Claude reported end_turn but Naota kept waiting for result'
            ) from None
    assert caller.closed, 'SDK connection must be closed'
    return frames


async def main() -> None:
    async def absent_outcome():
        yield reply()
        await asyncio.Event().wait()

    evs_val = await execute_scenario_item(absent_outcome)
    finals = [exc for exc in evs_val if exc['type'] == 'final']
    assert len(finals) == 1 and finals[0]['content'] == 'Xong'
    assert finals[0]['session_id'] == 's1'
    assert finals[0].get('completion_recovered') is True
    assert not any(exc['type'] == 'error' for exc in evs_val)
    assert 'cost_usd' not in finals[0], 'do not fabricate missing billing data'

    async def normal_fn():
        yield reply()
        yield result()

    evs_val = await execute_scenario_item(normal_fn)
    last = [exc for exc in evs_val if exc['type'] == 'final']
    assert len(last) == 1 and last[0]['cost_usd'] == 0.01
    assert last[0]['tokens_in'] == 7 and not last[0].get('completion_recovered')

    for note in [
        reply(halt=None),
        reply(parent_val='child-tool'),
        reply(halt='tool_use'),
        reply(halt='max_tokens'),
    ]:

        async def still_working_fn():
            yield note
            await asyncio.sleep(0.12)
            yield result()

        evs_val = await execute_scenario_item(still_working_fn)
        assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('cost_usd') == 0.01

    async def queued_utility():
        yield sdk.AssistantMessage(
            content=[sdk.ToolUseBlock(id='t1', name='mail', input={})], model='m'
        )
        yield reply()
        await asyncio.sleep(0.12)
        yield sdk.UserMessage(content=[sdk.ToolResultBlock(tool_use_id='t1', content='sent')])
        yield result()

    evs_val = await execute_scenario_item(queued_utility)
    assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('cost_usd') == 0.01

    async def proceeds_later_reply():
        yield reply()
        yield reply('Continuing', halt=None)
        await asyncio.sleep(0.12)
        yield result()

    evs_val = await execute_scenario_item(proceeds_later_reply)
    assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('cost_usd') == 0.01

    async def heartbeat_later_reply():
        yield reply()
        while True:
            await asyncio.sleep(0.01)
            yield sdk.SystemMessage(subtype='status', data={})

    evs_val = await execute_scenario_item(heartbeat_later_reply)
    assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('completion_recovered')

    for busy in [
        sdk.SystemMessage(subtype='hook_started', data={'hook_id': 'h1'}),
        sdk.SystemMessage(subtype='task_started', data={'task_id': 't1'}),
    ]:
        for earlier in [True, False]:

            async def active_labor():
                if earlier:
                    yield busy
                yield reply()
                if not earlier:
                    yield busy
                await asyncio.sleep(0.12)
                yield result()

            evs_val = await execute_scenario_item(active_labor)
            assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('cost_usd') == 0.01

    def flow(event, parent_val=None):
        return sdk.StreamEvent(
            uuid='u1', session_id='s1', event=event, parent_tool_use_id=parent_val
        )

    async def partial_finish():
        yield flow({'type': 'message_start', 'message': {'id': 'm1'}})
        yield flow({'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'Xong'}})
        yield reply(halt=None)
        yield flow({'type': 'message_delta', 'delta': {'stop_reason': 'end_turn'}})
        yield flow({'type': 'message_stop'})
        await asyncio.Event().wait()

    evs_val = await execute_scenario_item(partial_finish)
    assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('completion_recovered')

    async def finished_note_later_halt():
        yield flow({'type': 'message_start', 'message': {'id': 'm1'}})
        yield flow({'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'Xong'}})
        yield flow({'type': 'message_delta', 'delta': {'stop_reason': 'end_turn'}})
        yield flow({'type': 'message_stop'})
        note = reply(halt=None)
        note.message_id = 'm1'
        yield note
        await asyncio.Event().wait()

    evs_val = await execute_scenario_item(finished_note_later_halt)
    assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('completion_recovered')

    async def killed_job_item():
        yield sdk.SystemMessage(subtype='task_started', data={'task_id': 't1'})
        yield sdk.SystemMessage(
            subtype='task_updated', data={'task_id': 't1', 'patch': {'status': 'killed'}}
        )
        yield reply()
        await asyncio.Event().wait()

    evs_val = await execute_scenario_item(killed_job_item)
    assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('completion_recovered')

    async def flow_proceeds():
        yield reply()
        yield flow({'type': 'message_start', 'message': {'id': 'm2'}})
        await asyncio.sleep(0.12)
        yield result()

    evs_val = await execute_scenario_item(flow_proceeds)
    assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('cost_usd') == 0.01

    async def prior_cli():
        yield reply()
        await asyncio.sleep(0.12)
        yield result()

    evs_val = await execute_scenario_item(prior_cli, monitored_val=False)
    assert [exc for exc in evs_val if exc['type'] == 'final'][0].get('cost_usd') == 0.01
    print(
        'OK - Claude completion: missing result, normal billing, tool/subagent safety, continuation, heartbeat'
    )


asyncio.run(main())

with (
    patch('claude_cli.tim_binary', return_value='/test/claude'),
    patch('claude_cli.find_claude_cli', return_value='/test/claude'),
    patch.object(ClaudeSDK, '_mcp_servers', return_value=(None, False)),
    patch.dict(os.environ, {'NAOTA_CLAUDE_CLI': '/test/claude'}),
):
    with patch('claude_cli.co_co', return_value=True):
        opts_val = ClaudeSDK()._options()
        assert opts_val.include_hook_events and opts_val.include_partial_messages
    with patch('claude_cli.co_co', return_value=False):
        opts_val = ClaudeSDK()._options()
        assert not opts_val.include_hook_events and not opts_val.include_partial_messages
    with (
        patch('claude_cli.co_co', return_value=True),
        patch('claude_cli.find_claude_cli', return_value='/other/claude'),
    ):
        assert not ClaudeSDK()._options().include_hook_events
print('OK - completion monitoring respects actual CLI capability')
