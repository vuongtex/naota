"""Claude rotates a thread based on how big a single top-level request is.

One turn with tools fires request after request. Summing them would make any long
turn look like a thread past its limit, so only the most recent root request is
allowed to count toward rotation.
"""

import _paths  # noqa: F401
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from claude_agent_sdk import AssistantMessage

import claude_cli
import claude_sdk_engine
import compaction
import sessions

ENGINE = 'claude-code'
ONE_REQUEST = 160000
STALE_TOTAL = 1200000


def context_frames(usage, parent=None):
    """Map one assistant message and return just the request_context frames it yields."""
    reply = AssistantMessage(content=[], model='test', usage=usage, parent_tool_use_id=parent)
    mapped, _ = claude_sdk_engine.map_message(reply)
    return [item for item in mapped if item.get('type') == 'request_context']


def frame_of(tokens):
    return [{'type': 'request_context', 'input_tokens': tokens}]


class ClaudeRequestContextTests(unittest.TestCase):
    def setUp(self) -> None:
        # Counters are cached for the whole process, so wipe them before each case.
        claude_cli._cai_dem_cache()

    def test_uses_all_input_components_of_root_request(self) -> None:
        # Fresh input (20), cache reads (80) and cache writes (30) all fill the window.
        usage = {
            'input_tokens': 20,
            'cache_read_input_tokens': 80,
            'cache_creation_input_tokens': 30,
        }
        self.assertEqual(context_frames(usage), frame_of(130))

    def test_subagent_and_invalid_usage_are_not_context(self) -> None:
        # Sub-agents run in a window of their own and add nothing to this one.
        self.assertEqual(context_frames({'input_tokens': 999}, parent='tool-id'), [])
        for bad_usage in (None, {'input_tokens': -1}, {'input_tokens': True}):
            self.assertEqual(context_frames(bad_usage), frame_of(0))

    def test_last_request_not_loop_total_controls_rotation(self) -> None:
        per_request = [
            context_frames({'input_tokens': ONE_REQUEST})[0]['input_tokens'] for _ in range(8)
        ]
        # Added up, eight requests exceed the cap, but the thread is still small.
        self.assertGreater(sum(per_request), compaction.SUBSCRIPTION_THREAD_MAX_TOKENS)
        self.assertFalse(compaction.nen_mach_thue_bao(per_request[-1]))

    def test_rotation_and_prewarm_use_same_context_with_fallback(self) -> None:
        session_row = {
            'last_input_tokens': STALE_TOTAL,
            'last_context_input_tokens': ONE_REQUEST,
            'last_context_provider': ENGINE,
        }
        size = compaction.subscription_context_tokens(session_row, ENGINE)
        self.assertEqual(size, ONE_REQUEST)
        self.assertFalse(compaction.nen_mach_thue_bao(size, msg_count=11, rotated_at=0))
        self.assertFalse(compaction.next_turn_rotates(size, 10, 0))

        # Once another engine wrote the figure, it no longer applies; use the old total.
        session_row['last_context_provider'] = 'codex'
        self.assertEqual(compaction.subscription_context_tokens(session_row, ENGINE), STALE_TOTAL)
        self.assertTrue(compaction.next_turn_rotates(STALE_TOTAL, 10, 0))

    def test_invalid_legacy_token_count_does_not_crash_rotation(self) -> None:
        size = compaction.subscription_context_tokens({'last_input_tokens': 'invalid'}, ENGINE)
        self.assertFalse(compaction.nen_mach_thue_bao(size))

    def test_context_follows_claude_thread(self) -> None:
        with tempfile.TemporaryDirectory() as workdir:
            with closing(sessions.SessionStore(Path(workdir) / 'sessions.db')) as store:
                session_id = store.create_session()

                def remember_size():
                    store.set_last_context_input_tokens(session_id, ONE_REQUEST, ENGINE)

                def size_on_record():
                    return store.get_session(session_id)['last_context_input_tokens']

                store.set_cli_session_id(session_id, 'thread-one')
                remember_size()

                # Attaching the very same thread again leaves the size alone.
                store.set_cli_session_id(session_id, 'thread-one')
                self.assertEqual(size_on_record(), ONE_REQUEST)

                # Switching to another thread resets it.
                store.set_cli_session_id(session_id, 'thread-two')
                self.assertEqual(size_on_record(), 0)

                # Forgetting the thread forgets the size with it.
                remember_size()
                store.clear_cli_session_id(session_id)
                self.assertEqual(size_on_record(), 0)

                # Clearing native threads but keeping Codex resets it as well.
                store.set_cli_session_id(session_id, 'thread-three')
                remember_size()
                store.clear_native_threads(session_id, keep='codex')
                self.assertEqual(size_on_record(), 0)


if __name__ == '__main__':
    unittest.main()
