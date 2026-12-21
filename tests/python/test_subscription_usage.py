"""Codex usage accounting: repeated events and turn totals must not pass for context size."""

from _paths import main_family_source  # noqa: E402  (main.py cùng các module tách ra từ nó)
import ast
import tempfile
import unittest
from pathlib import Path

from sessions import SessionStore
from subscription_usage import CodexUsage

ZERO_BASELINE = {'input': 0, 'cache': 0, 'output': 0}


def usage_event(last_input, total_input, cached=0):
    """A single token-usage notification shaped like the ones the Codex app-server emits."""
    last = {'inputTokens': last_input, 'cachedInputTokens': cached, 'outputTokens': 10}
    total = {
        'inputTokens': total_input,
        'cachedInputTokens': cached,
        'outputTokens': total_input // last_input * 10,
    }
    return {'last': last, 'total': total}


def read_main_py():
    return main_family_source()


def counting_tracker():
    """A tracker that starts from a known zero baseline, so it can count requests."""
    return CodexUsage(dict(ZERO_BASELINE))


class CodexUsageAccounting(unittest.TestCase):
    def setUp(self):
        self.workdir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db_path = self.workdir / 'sessions.db'

    def open_store(self):
        """Open the session database; it is closed again when the test finishes."""
        store = SessionStore(self.db_path)
        self.addCleanup(store.close)
        return store

    def context_tokens(self, store, session_id):
        return store.get_session(session_id)['last_context_input_tokens']

    def test_old_turn_totals_stay_out_of_context_column(self):
        before = SessionStore(self.db_path)
        session_id = before.create_session()
        before.set_last_input_tokens(session_id, 400000)
        before.close()

        # Reopening runs the migration, which must leave the old total out of the context field.
        store = self.open_store()
        row = store.get_session(session_id)
        self.assertEqual(row['last_input_tokens'], 400000)
        self.assertEqual(row['last_context_input_tokens'], 0)
        self.assertEqual(row['last_context_provider'], '')
        store.set_last_context_input_tokens(session_id, 5000)
        row = store.get_session(session_id)
        self.assertEqual(row['last_context_input_tokens'], 5000)
        self.assertEqual(row['last_context_provider'], 'codex')

    def test_repeated_notification_is_one_request(self):
        tracker = counting_tracker()
        # The app-server can send the very same notification twice for one request.
        tracker.observe(usage_event(5000, 5000, 4000))
        tracker.observe(usage_event(5000, 5000, 4000))
        self.assertEqual(tracker.summary()['usage_event_count'], 2)
        self.assertEqual(tracker.summary()['request_count'], 1)
        self.assertEqual(tracker.summary()['uncached'], 1000)

    def test_last_request_size_does_not_grow_with_turn_total(self):
        tracker = counting_tracker()
        for request_no in range(1, 21):
            tracker.observe(usage_event(5000, 5000 * request_no))
        self.assertEqual(tracker.input, 100000)
        self.assertEqual(tracker.last_input, 5000)
        self.assertEqual(tracker.summary()['request_count'], 20)

    def test_resumed_thread_without_baseline_is_not_complete(self):
        tracker = CodexUsage()
        tracker.observe(usage_event(5000, 100000))
        self.assertIsNone(tracker.summary()['request_count'])
        self.assertFalse(tracker.summary()['complete'])
        self.assertEqual(tracker.last_input, 5000)

    def test_one_event_covering_several_requests_gives_no_count(self):
        tracker = counting_tracker()
        tracker.observe(usage_event(5000, 15000))
        self.assertEqual(tracker.input, 15000)
        self.assertIsNone(tracker.summary()['request_count'])

    def test_rotation_uses_measured_context_then_turn_total(self):
        source = read_main_py()
        start = source.index('    measured = t.row.get("last_context_provider") == "codex"')
        end = source.index('    codex.session_id = thread or None', start)
        block = source[start:end]
        self.assertIn('last_context_input_tokens', block)
        self.assertIn('last_input_tokens', block)  # the fallback when nothing was measured
        self.assertIn('if thread and t.thread_full(used):', block)

    def test_rotation_has_no_opt_in_gate(self):
        # An earlier change put all rotation behind an opt-in plus a compact_summary that the
        # subscription engines never get. The owner ruled that rotation stays switched on.
        source = read_main_py()
        self.assertNotIn('subscription_thread_rotation_mode', source)

        # Every engine rotates via _ChatTurn.thread_full, a wrapper around
        # compaction.nen_mach_thue_bao, so both names count as a rotation call.
        rotation_names = ('nen_mach_thue_bao', 'thread_full')
        calls = [
            node
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in rotation_names
        ]
        self.assertGreaterEqual(len(calls), 3)

    def test_new_or_cleared_thread_resets_measurement(self):
        store = self.open_store()
        session_id = store.create_session(engine='codex')
        store.set_codex_thread_id(session_id, 'native-1')
        store.set_last_context_input_tokens(session_id, 7000)
        # The same thread id a second time leaves the number alone.
        store.set_codex_thread_id(session_id, 'native-1')
        self.assertEqual(self.context_tokens(store, session_id), 7000)
        # Switching to another thread starts over at zero.
        store.set_codex_thread_id(session_id, 'native-2')
        self.assertEqual(self.context_tokens(store, session_id), 0)

        store.set_last_context_input_tokens(session_id, 8000)
        store.clear_native_threads(session_id, keep='cli')
        self.assertEqual(self.context_tokens(store, session_id), 0)
        self.assertIsNone(store.get_session(session_id)['codex_thread_id'])

        store.set_codex_thread_id(session_id, 'native-3')
        store.set_last_context_input_tokens(session_id, 9000)
        store.clear_codex_thread_id(session_id)
        self.assertEqual(self.context_tokens(store, session_id), 0)

        store.set_last_context_input_tokens(session_id, 9000)
        store.clear_last_context_input_tokens(session_id)
        self.assertEqual(store.get_session(session_id)['last_context_provider'], '')

    def test_deleting_session_removes_its_measurement(self):
        store = self.open_store()
        session_id = store.create_session(engine='codex')
        store.set_last_context_input_tokens(session_id, 7000)
        store.delete(session_id)
        remaining = store._conn.execute(
            'SELECT COUNT(*) FROM subscription_request_context WHERE session_id=?',
            (session_id,),
        ).fetchone()[0]
        self.assertEqual(remaining, 0)


if __name__ == '__main__':
    unittest.main()
