"""Claude rotation must use a root request, not the sum of a tool loop."""

from _paths import SERVER
import unittest
import tempfile
from pathlib import Path
from claude_agent_sdk import AssistantMessage
import claude_cli
import claude_sdk_engine
import compaction


class ClaudeRequestContextTests(unittest.TestCase):
    def setUp(self) -> None:
        claude_cli._cai_dem_cache()

    def event(self, usage, parent=None):
        note = AssistantMessage(content=[], model='test', usage=usage, parent_tool_use_id=parent)
        frames, _ = claude_sdk_engine.map_message(note)
        return [exc for exc in frames if exc.get('type') == 'request_context']

    def test_uses_all_input_components_of_top_dir_request(self) -> None:
        self.assertEqual(
            self.event(
                {
                    'input_tokens': 20,
                    'cache_read_input_tokens': 80,
                    'cache_creation_input_tokens': 30,
                }
            ),
            [{'type': 'request_context', 'input_tokens': 130}],
        )

    def test_subagent_and_invalid_consumption_are_not_context(self) -> None:
        self.assertEqual(self.event({'input_tokens': 999}, parent='tool-id'), [])
        for usage in (None, {'input_tokens': -1}, {'input_tokens': True}):
            self.assertEqual(self.event(usage), [{'type': 'request_context', 'input_tokens': 0}])

    def test_last_request_not_cycle_total_controls_rotation(self) -> None:
        calls_in = [self.event({'input_tokens': 160000})[0]['input_tokens'] for _ in range(8)]
        self.assertGreater(sum(calls_in), compaction.SUBSCRIPTION_THREAD_MAX_TOKENS)
        self.assertFalse(compaction.nen_mach_thue_bao(calls_in[-1]))

    def test_rotation_and_prewarm_apply_same_context_with_fallback(self) -> None:
        record = {
            'last_input_tokens': 1200000,
            'last_context_provider': 'claude-code',
            'last_context_input_tokens': 160000,
        }
        credentials = compaction.subscription_context_tokens(record, 'claude-code')
        self.assertEqual(credentials, 160000)
        self.assertFalse(compaction.nen_mach_thue_bao(credentials, msg_count=11, rotated_at=0))
        self.assertFalse(compaction.next_turn_rotates(credentials, 10, 0))
        record['last_context_provider'] = 'codex'
        self.assertEqual(compaction.subscription_context_tokens(record, 'claude-code'), 1200000)
        self.assertTrue(compaction.next_turn_rotates(1200000, 10, 0))

    def test_invalid_old_style_credential_count_does_not_crash_rotation(self) -> None:
        credentials = compaction.subscription_context_tokens(
            {'last_input_tokens': 'invalid'}, 'claude-code'
        )
        self.assertFalse(compaction.nen_mach_thue_bao(credentials))

    def test_context_obeys_claude_strand(self) -> None:
        from sessions import SessionStore

        with tempfile.TemporaryDirectory() as scratch:
            repo = SessionStore(Path(scratch) / 'sessions.db')
            try:
                sess_id = repo.create_session()
                repo.set_cli_session_id(sess_id, 'thread-one')
                repo.set_last_context_input_tokens(sess_id, 160000, 'claude-code')
                repo.set_cli_session_id(sess_id, 'thread-one')
                self.assertEqual(repo.get_session(sess_id)['last_context_input_tokens'], 160000)
                repo.set_cli_session_id(sess_id, 'thread-two')
                self.assertEqual(repo.get_session(sess_id)['last_context_input_tokens'], 0)
                repo.set_last_context_input_tokens(sess_id, 160000, 'claude-code')
                repo.clear_cli_session_id(sess_id)
                self.assertEqual(repo.get_session(sess_id)['last_context_input_tokens'], 0)
                repo.set_cli_session_id(sess_id, 'thread-three')
                repo.set_last_context_input_tokens(sess_id, 160000, 'claude-code')
                repo.clear_native_threads(sess_id, keep='codex')
                self.assertEqual(repo.get_session(sess_id)['last_context_input_tokens'], 0)
            finally:
                repo.close()


if __name__ == '__main__':
    unittest.main()
