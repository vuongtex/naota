"""voice_turn_protocol: each spoken turn is stored exactly once and survives a restart, and a short
"yes" counts as a mere acknowledgement only after an answer that asked the user for nothing."""

from _paths import ROOT, SERVER  # noqa
import tempfile
import unittest
from pathlib import Path
import sessions

ACK = 'Vâng anh hiểu rồi'
EXPLANATION = 'Thời gian chờ là khoảng nghỉ trước khi gửi câu nói.'

# After any of these assistant lines a "yes" still needs a real reply: an empty history, a
# question, a request for confirmation, an offer to change a setting (question mark or not) and
# an action the assistant has only got ready.
ANSWERS_THAT_NEED_A_REAL_REPLY = [
    '',
    'Anh có muốn xóa không?',
    'Hãy xác nhận để em thực hiện.',
    'Thời gian chờ là 1 giây. Anh muốn đổi không',
    'Thời gian chờ là 10 giây. Anh có cần em đổi thành 20 giây không',
    'Vâng, em đã chuẩn bị thao tác.',
]


def new_session(store):
    return store.get_or_create(None, brain='brain', engine='test', model='test')


def seed_answer(protocol, store, session_id, text):
    """Store an assistant line and register it with the protocol; an empty text stores nothing."""
    if not text:
        return
    message_id = store.append_message(session_id, 'assistant', text)
    protocol.note_answer(store, message_id, text)


def close_stores(*stores):
    # Windows will not delete the temp folder while a sqlite handle is still open.
    for opened in stores:
        opened._conn.close()


class ProtocolTests(unittest.TestCase):
    def load_protocol(self, message=None):
        self.assertTrue((SERVER / 'voice_turn_protocol.py').exists(), message)
        import voice_turn_protocol

        return voice_turn_protocol

    def test_durable_commit_and_answer_request(self):
        protocol = self.load_protocol('voice protocol exists')

        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / 'test.db'
            store = sessions.SessionStore(db_path)
            session_id = new_session(store)
            seed_answer(protocol, store, session_id, EXPLANATION)

            first = protocol.commit(store, session_id, 'u1', ACK, 'ack_only')
            self.assertEqual(first['response_policy'], 'ack_only')
            self.assertTrue(first['created'])
            # Committing the same utterance id twice must not add a second message.
            again = protocol.commit(store, session_id, 'u1', ACK, 'ack_only')
            self.assertEqual(again['created'], False)
            self.assertEqual(len(store.get_messages(session_id)), 2)

            # The answer for that turn is handed out once, and never to another session.
            turn_id = first['message_id']
            handed_out = protocol.request_answer(store, session_id, turn_id)
            self.assertEqual(handed_out['content'], ACK)
            self.assertIsNone(protocol.request_answer(store, session_id, turn_id))
            self.assertIsNone(protocol.request_answer(store, 'wrong-session', turn_id))

            # After reopening the file the turn is still known, and its text cannot be replaced.
            reopened = sessions.SessionStore(db_path)
            self.assertFalse(protocol.commit(reopened, session_id, 'u1', ACK, 'auto')['created'])
            with self.assertRaises(ValueError):
                protocol.commit(reopened, session_id, 'u1', 'changed transcript', 'auto')
            close_stores(store, reopened)

    def test_unknown_questions_and_actions_never_ack(self):
        protocol = self.load_protocol()

        with tempfile.TemporaryDirectory() as directory:
            store = sessions.SessionStore(Path(directory) / 'test.db')
            for previous in ANSWERS_THAT_NEED_A_REAL_REPLY:
                session_id = new_session(store)
                seed_answer(protocol, store, session_id, previous)
                policy = protocol.commit(store, session_id, 'u', ACK, 'ack_only')['response_policy']
                self.assertEqual(policy, 'auto', previous)

            # "Yes, but ..." asks for something itself, so it never reduces to an acknowledgement.
            session_id = new_session(store)
            store.append_message(session_id, 'assistant', 'Thời gian chờ là một khoảng nghỉ.')
            but_reply = 'Vâng nhưng kiểm tra lại giúp anh'
            followup = protocol.commit(store, session_id, 'u', but_reply, 'ack_only')
            self.assertEqual(followup['response_policy'], 'auto')
            close_stores(store)


if __name__ == '__main__':
    unittest.main()
