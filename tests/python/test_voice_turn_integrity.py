"""The voice handler from main.py, run for real against the transcript guards and SQLite.

Only the edges are faked: the model stream, the socket and the main-brain handover. Each case
checks that a model's "echo" of what it heard can never overwrite, delete or act on the
user's words unless the guard accepts it.
"""

from _paths import main_family_source  # noqa: E402  (main.py cùng các module tách ra từ nó)
import ast, asyncio, sys, tempfile, types, unittest
from pathlib import Path
from typing import NamedTuple

import voice_brain, speech_host, speech_words, sessions
import localefmt  # the handler's status line goes through localefmt.chu

# A handed-back turn is the user's sentence followed by exactly this fixed note.
HEARING_NOTE = '\n\n' + voice_brain.GHI_CHU_CAU_NGHE
CHAT_PAGE_BLOCK = '[NGỮ CẢNH GIAO DIỆN: trang=chat]\n\n'
VOICE_OPTIONS = {'loc_tap_am': True}


class TurnOutcome(NamedTuple):
    messages: list
    frames: list
    fallbacks: list
    ui_calls: list


def load_voice_handler(namespace):
    """Compile `run_voice_turn` (wherever it sits in server/main.py) into `namespace`."""
    module = ast.parse(main_family_source())
    for node in ast.walk(module):
        if not isinstance(node, ast.AsyncFunctionDef) or node.name != 'run_voice_turn':
            continue
        code = compile(ast.Module(body=[node], type_ignores=[]), 'voice-handler', 'exec')
        exec(code, namespace)
        break
    return namespace['run_voice_turn']


def of_type(frames, kind):
    return [frame for frame in frames if frame['type'] == kind]


def skip_markers(frames):
    return [frame for frame in frames if frame.get('bo_qua')]


def echo(text, rest=''):
    """A model line that repeats what it heard, optionally followed by more output."""
    return f'NAOTA_NGHE: {text}{rest}'


async def no_op(*args):
    return None


class VoiceTurnGuardTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hearing_notes = 0

    def strip_hearing_note(self, message):
        """Remove (and count) the fixed note so callers see just the sentence that was passed."""
        if not message.endswith(HEARING_NOTE):
            return message
        self.hearing_notes += 1
        return message[: -len(HEARING_NOTE)]

    def handler_globals(self, store, session_id, model_output, newer_message, outcome):
        """main.py globals the handler reads, with recording fakes where it reaches outward."""

        async def stream(*args):
            if newer_message:
                # The user says something new while the model is still replying.
                store.append_message(session_id, 'user', newer_message)
            for chunk in model_output:
                yield chunk

        async def get_brain(*args):
            return types.SimpleNamespace(stream=stream, provider='test', model='test')

        async def send_raw(frame):
            outcome.frames.append(frame)

        async def hand_to_main_brain(sid, message, *args, **kwargs):
            # kwargs carry user_mid/user_text (Resonance M2): the id of the original message.
            # The message itself is the ORIGINAL sentence plus voice_brain.GHI_CHU_CAU_NGHE.
            outcome.fallbacks.append(self.strip_hearing_note(message))

        async def ui_request(*args, **kwargs):
            outcome.ui_calls.append(args)
            return {'ok': True}

        brain = types.SimpleNamespace(**vars(voice_brain))
        brain.get_brain = get_brain
        return {
            'voice_brain': brain,
            'speech_host': speech_host,
    'speech_words': speech_words,
            'asyncio': asyncio,
            'sys': sys,
            'localefmt': localefmt,
            'store': store,
            'send_raw': send_raw,
            'run_turn': hand_to_main_brain,
            '_persist_turn': no_op,
            '_CHAT_RUNTIME': types.SimpleNamespace(finish_job=lambda *args: None),
            'ui_targets': types.SimpleNamespace(normalize_target=lambda action, target: target),
            'ui_bridge': types.SimpleNamespace(request=ui_request),
        }

    async def run_turn(self, said, model_output, newer_message=None):
        """Store `said`, stream `model_output` through the handler, report what happened."""
        with tempfile.TemporaryDirectory() as folder:
            store = sessions.SessionStore(str(Path(folder) / 'sessions.db'))
            session_id = store.get_or_create(None, brain='brain', engine='test', model='test')
            store.append_message(session_id, 'user', said)
            outcome = TurnOutcome([], [], [], [])
            namespace = self.handler_globals(
                store, session_id, model_output, newer_message, outcome
            )
            handler = load_voice_handler(namespace)
            try:
                await handler(session_id, said, 'brain', 'tag', None, VOICE_OPTIONS)
                outcome.messages.extend(m['content'] for m in store.get_messages(session_id))
                return outcome
            finally:
                store._conn.close()

    def assert_kept_and_handed_back(self, outcome, said):
        self.assertEqual(outcome.messages, [said])
        self.assertEqual(outcome.fallbacks, [said])

    async def test_bad_first_line_neither_saved_nor_runs_ui(self):
        said = 'Naota, đừng mở trang Models, đưa anh về trò chuyện nhé.'
        output = [echo('Naota\n'), 'Đã mở.\nNAOTA_UI: open_page models']
        outcome = await self.run_turn(said, output)
        self.assert_kept_and_handed_back(outcome, said)
        self.assertFalse(outcome.ui_calls)
        self.assertFalse(of_type(outcome.frames, 'stream'))

    async def test_correct_echo_answers_directly(self):
        said = 'Em phải trả lời vâng'
        outcome = await self.run_turn(said, [echo(said, '\nVâng anh.')])
        self.assertEqual(outcome.messages, [said])
        self.assertFalse(outcome.fallbacks)
        self.assertTrue(of_type(outcome.frames, 'stream'))

    async def test_fix_backed_by_audio_updates_bubble(self):
        # When the audio supports it a misheard word may be fixed, and the bubble shows both.
        output = [echo('Naota ơi', '\n'), 'Em đây anh.']
        outcome = await self.run_turn(CHAT_PAGE_BLOCK + 'Naôta ơi', output)
        self.assertEqual(outcome.messages, [CHAT_PAGE_BLOCK + 'Naota ơi'])
        bubble = of_type(outcome.frames, 'user_text')[0]
        self.assertEqual(bubble['text'], 'Naota ơi')
        self.assertEqual(bubble['raw'], 'Naôta ơi')
        self.assertFalse(outcome.fallbacks)

    async def test_late_echo_checked_before_speaking(self):
        said = 'Đưa anh về màn hình trò chuyện nhé.'
        outcome = await self.run_turn(said, ['Em đây anh.\n', echo('Naota')])
        self.assert_kept_and_handed_back(outcome, said)
        self.assertFalse(of_type(outcome.frames, 'stream'))

    async def test_meaning_changes_are_refused(self):
        # Real regressions: "vâng" turned into the name "Vân", and a "do not" disappeared.
        changed_meaning = {
            'Em phải trả lời vâng': 'Em phải trở thành Vân',
            'Đừng gửi tin cho khách': 'Gửi tin cho khách',
        }
        for said, misheard in changed_meaning.items():
            outcome = await self.run_turn(said, [echo(misheard, '\nVâng.')])
            self.assert_kept_and_handed_back(outcome, said)
            self.assertFalse(of_type(outcome.frames, 'user_text'))
        # Each handover carries the "don't explain the mishearing" note and none carries the
        # refused wording ("trở thành Vân", "Gửi tin cho khách").
        self.assertEqual(self.hearing_notes, 2)

    async def test_missing_echo_hands_back_without_ui(self):
        said = 'Đừng mở trang Models.'
        outcome = await self.run_turn(said, ['NAOTA_UI: open_page models'])
        self.assert_kept_and_handed_back(outcome, said)
        self.assertFalse(outcome.ui_calls)

    async def test_noise_guess_keeps_accepted_words(self):
        outcome = await self.run_turn('không', ['NAOTA_BO_QUA: tạp âm'])
        self.assert_kept_and_handed_back(outcome, 'không')
        self.assertFalse(skip_markers(outcome.frames))

    async def test_noise_skip_spares_a_newer_turn(self):
        outcome = await self.run_turn('tiếng TV', ['NAOTA_BO_QUA: tạp âm'], newer_message='câu mới')
        self.assertEqual(outcome.messages, ['tiếng TV', 'câu mới'])
        self.assertFalse(skip_markers(outcome.frames))

    async def test_spelling_fix_spares_a_newer_message(self):
        output = [echo('Naota ơi', '\nEm đây anh.')]
        outcome = await self.run_turn('Naôta ơi', output, newer_message='câu mới')
        self.assertEqual(outcome.messages, ['Naôta ơi', 'câu mới'])
        self.assertFalse(of_type(outcome.frames, 'user_text'))
        self.assertFalse(outcome.ui_calls)


if __name__ == '__main__':
    unittest.main()
