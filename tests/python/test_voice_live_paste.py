"""A file pasted into the chat during a Live call is answered by ONE brain turn in ONE voice.

    python tests/run.py voice_live_paste     (no network)

What used to go wrong: with Live switched on, a pasted image opened an ordinary chat turn, read
out in Vietnamese by the Edge voice, while the Live model heard "look at this picture" and sent
the same picture to ask_naota, which produced a second brain turn spoken in English. The owner
heard two answers at once. The behaviour pinned here:
  - the dashboard forwards the message as an "ask" frame on /ws/voice-live, no chat turn;
  - the route stores the full message (a reload draws the image bubble from it), asks the brain
    once and has the Live model speak the answer;
  - while that runs, and for a short while after, ask_naota about the image is acknowledged and
    not run a second time;
  - a spoken line with no detectable language gets the configured reply language.
"""

from _paths import ROOT, main_family_source  # noqa: F401
import asyncio, unittest

from _chat_frame import run_case
import voice_live
from _live_route import LiveRouteMixin, DeferringProvider

FILE_BLOCK = (
    '[File đính kèm để ĐỌC (đường dẫn):\n- /brain/attachments/mi-sot.png\n'
    'Mặc định: chỉ đọc file rồi trả lời.]'
)
SHOWN_TEXT = 'xem giúp anh ảnh này'
FULL = FILE_BLOCK + '\n\n' + SHOWN_TEXT
IMAGE_ANSWER = 'Ảnh là mì và sốt.'
RUNNING_TOOL = {'type': 'tool', 'name': 'ask_naota', 'status': 'running'}


def ask_frame(display, files):
    return {'type': 'ask', 'text': FULL, 'display': display, 'files': files}


def naota_call(call_id, request):
    return {'type': 'tool_call', 'id': call_id, 'name': 'ask_naota', 'args': {'request': request}}


def acked(provider, call_id):
    return any(acked_id == call_id for acked_id, _ in provider.acks)


def read_repo(*parts):
    return ROOT.joinpath(*parts).read_text(encoding='utf-8')


class AttachmentIntentTests(unittest.TestCase):
    def test_requests_about_the_file_are_recognised(self):
        about_file = (
            'Look at the image the user pasted',
            'xem giúp anh ảnh này',
            'đọc file anh vừa gửi',
            'Describe the screenshot',
            'what is in this picture',
        )
        unrelated = ('', 'doanh thu hôm nay bao nhiêu', 'xem lịch tuần này')
        about = voice_live.is_about_attachment
        for text in about_file:
            self.assertTrue(about(text), text)
        for text in unrelated:
            self.assertFalse(about(text), text)
        by_name = about('open mi-sot.png', ['mi-sot.png'])
        self.assertTrue(by_name, 'a file name counts')

    def test_readback_is_tagged_and_plain_text(self):
        spoken = voice_live.readback_text('Ảnh là **mì** và sốt.')
        self.assertTrue(spoken.startswith(voice_live.LATE_RESULT_TAG))
        self.assertIn('không gọi ask_naota', spoken)
        self.assertIn('mì', spoken)
        self.assertNotIn('**', spoken, 'markdown is stripped before speech')
        self.assertNotIn('\u2014', voice_live.ATTACHMENT_ACK + spoken)

    def test_every_provider_can_speak_an_unrequested_answer(self):
        # The webrtc providers override read_result because they speak through their own channel.
        base = voice_live.LiveProvider.read_result
        self.assertIsNot(voice_live.GPTLive.read_result, base)
        self.assertIsNot(voice_live.ChatGPTLive.read_result, base)
        chatgpt = voice_live.ChatGPTLive(app_server_getter=lambda: None)
        spoken = []
        chatgpt._enqueue_speech = spoken.append
        asyncio.run(chatgpt.read_result('Ảnh là mì.'))
        self.assertEqual(spoken, ['Ảnh là mì.'], 'ChatGPT Live speaks it from the speech queue')


class LivePasteRouteTests(LiveRouteMixin, unittest.IsolatedAsyncioTestCase):
    async def test_one_brain_turn_and_the_model_reads_it(self):
        async def script(provider, harness):
            await harness.inbox.put(ask_frame(SHOWN_TEXT, ['mi-sot.png']))
            await harness.until(lambda: len(harness.asks) == 1, 'the brain runs the pasted file')
            # The Live model heard "look at this image" and tries to pass the same file again.
            await provider.q.put(naota_call('c1', 'Look at the image the user just pasted'))
            await harness.until(lambda: acked(provider, 'c1'), 'the duplicate is acknowledged')
            harness.release(0)
            await harness.until(lambda: provider.readbacks, 'the model reads the answer')
            # Just after the answer, the same question still means that file.
            await provider.q.put(naota_call('c2', 'Describe the picture'))
            await harness.until(
                lambda: acked(provider, 'c2'), 'the late duplicate is acknowledged too'
            )
            # A genuinely new request still runs.
            await provider.q.put(naota_call('c3', 'doanh thu hôm nay bao nhiêu'))
            await harness.until(lambda: len(harness.asks) == 2, 'a new request runs')
            harness.release(1)
            await harness.until(lambda: provider.results, 'its answer is returned')

        provider, frames, asks, saved = await self.run_route(script, [IMAGE_ANSWER, '10 triệu'])
        self.assertEqual(asks[0], FULL, 'the brain gets the whole message, file block included')
        self.assertEqual(len(asks), 2, 'the pasted file plus the one new request')
        self.assertEqual(provider.readbacks, [IMAGE_ANSWER])
        self.assertTrue(all(text == voice_live.ATTACHMENT_ACK for _, text in provider.acks))
        user_messages = [item['content'] for item in saved if item['role'] == 'user']
        self.assertIn(
            FULL, user_messages, 'the stored message keeps the file block so F5 shows the image'
        )
        result_texts = [frame['text'] for frame in frames if frame['type'] == 'tool_result']
        self.assertEqual(result_texts[0], IMAGE_ANSWER)
        self.assertEqual(sum(frame == RUNNING_TOOL for frame in frames), 2)

    async def test_reply_language_falls_back_to_the_configured_one(self):
        async def script(provider, harness):
            await harness.inbox.put(ask_frame('', []))
            await harness.until(lambda: len(harness.asks) == 1, 'the brain runs')
            self.assertTrue(harness.langs[0], 'a reply language is always pinned')
            harness.release(0)
            await harness.until(lambda: provider.readbacks, 'read out')

        await self.run_route(script, ['ok'])

    def test_live_call_lang_helper(self):
        import ast
        import types

        tree = ast.parse(main_family_source())
        helper = next(
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == '_live_call_lang'
        )
        namespace = {
            'lang_mod': types.SimpleNamespace(call_language=lambda said, rl='': ''),
            'localefmt': types.SimpleNamespace(ngon_ngu_tra_loi=lambda: 'vi'),
        }
        exec(compile(ast.Module(body=[helper], type_ignores=[]), 'h', 'exec'), namespace)
        call_lang = namespace['_live_call_lang']
        self.assertEqual(call_lang('', 'auto'), 'vi', 'auto mic, nothing said: configured language')
        namespace['lang_mod'] = types.SimpleNamespace(call_language=lambda said, rl='': 'en')
        self.assertEqual(call_lang('hello', 'auto'), 'en', 'a detected language still wins')

    async def test_deferring_provider_reads_it_too(self):
        self.provider_class = DeferringProvider

        async def script(provider, harness):
            await harness.inbox.put(ask_frame('xem ảnh', ['mi-sot.png']))
            await harness.until(lambda: len(harness.asks) == 1, 'the brain runs')
            harness.release(0)
            await harness.until(lambda: provider.readbacks, 'Gemini-shaped provider reads it out')

        provider, _frames, _asks, _saved = await self.run_route(script, ['ok'])
        self.assertEqual(provider.late, [], 'not sent as a late tool result: nobody called a tool')


class WiringProbes(unittest.TestCase):
    def test_main_and_dashboard_route_pastes_through_ask(self):
        main = main_family_source()
        self.assertIn('kind == "ask" and frame.get("text")', main)
        self.assertIn(
            '[voice live] dropped ask_naota about the file just sent',
            main,
            'a blocked duplicate leaves a log line',
        )
        self.assertNotIn(
            'call_lang=lang_mod.call_language(', main, 'every Live brain turn uses the fallback'
        )
        live_js = read_repo('dashboard', 'voice-live.js')
        self.assertIn("type: 'ask'", live_js)
        self.assertIn('ask: askWithFiles', live_js)

    def test_a_paste_during_live_goes_through_the_ask_frame(self):
        wrong = run_case("""
const { openVoiceTab } = require('./voice_app_kit.js');
const tab = await openVoiceTab({ mode: 'live' });
await tab.call();
assert.ok(tab.live.on);
tab.win.NaotaPin.set({ abs: 'D:/nao/a.md', rel: 'a.md', name: 'a.md' });
tab.win.NaotaAttach.addBrainFile({ path: 'D:/nao/anh.png', name: 'anh.png', kind: 'image' });
await tab.send('trong ảnh có gì');
const [text, words, names] = tab.live.asked[0];
eq([tab.live.asked.length, words, names, tab.messages().length], [1, 'trong ảnh có gì', ['anh.png'], 0]);
assert.ok(text.startsWith('[FILE ĐANG MỞ trong trình sửa của Naota: D:/nao/a.md'));
assert.ok(text.includes('- D:/nao/anh.png\\n') && text.endsWith('trong ảnh có gì'));
eq([tab.box(), tab.users().length], ['', 1]);
""")
        self.assertEqual(wrong, '')


if __name__ == '__main__':
    unittest.main()
