"""Words spoken into a chat are tidied by that chat's own vendor, and nothing important is lost.

1. A chat with its own model (pinned, or an agent's) has its dictation rewritten by that vendor; MAIN
   (often the ChatGPT plan) is not asked. A chat that follows MAIN works as before.
2. The browser's draft and the ear's text are put together: a number or a "không/đừng/chưa" the ear
   skipped comes back.
3. A rewrite that drops a number or a refusal is not used."""

from _paths import SERVER  # noqa: F401
import asyncio, os, tempfile  # noqa: E401
from unittest.mock import patch

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-bychat-'))

import hearing_merge, main, transcript_fix, voice_ear  # noqa: E401, E402
from fastapi.testclient import TestClient  # noqa: E402
from routes import voice as voice_routes  # noqa: E402

failures = []


def check(label, passed, detail=''):
    print(f'{"ok   " if passed else "FAIL "}{label}' + ('' if passed else f'  [{detail}]'))
    if not passed:
        failures.append(label)


# ---- 2. Two hearings ----
MERGED = [
    # draft (browser), heard (ear), expected
    ('đừng gửi tin cho khách Lan', 'Gửi tin cho khách Lan.', 'Đừng Gửi tin cho khách Lan.'),
    ('em chưa giao đơn này cho khách', 'Em giao đơn này cho khách.', 'Em chưa giao đơn này cho khách.'),
    ('hàng này có giảm giá không', 'Hàng này có giảm giá', 'Hàng này có giảm giá không'),
    ('chuyển 5 triệu cho bên vận chuyển', 'Chuyển cho bên vận chuyển.', 'Chuyển 5 triệu cho bên vận chuyển.'),
    ('giảm hai mươi nghìn cho khách quen', 'Giảm cho khách quen', 'Giảm hai mươi nghìn cho khách quen'),
    ('đơn này 5 triệu nhé em', 'Đơn này 5 nhé em', 'Đơn này 5 triệu nhé em'),
    # nothing lost: the ear's text stays as it is
    ('chuyển hai trăm nghìn cho Lan', 'Chuyển 200.000 cho Lan.', None),
    ('giảm 5 phần trăm cho khách', 'Giảm 5% cho khách.', None),
    ('không không gửi nhé em ơi', 'Không gửi nhé em ơi.', None),
    ('em ko gửi cho khách nhé', 'Em không gửi cho khách nhé.', None),
    ('hẹn 10 giờ 30 phút sáng mai', 'Hẹn 10:30 sáng mai.', None),
    ('à ừ thì mở báo cáo hôm nay', 'Mở báo cáo hôm nay.', None),
    ('đơn 2 triệu đã giao xong', 'Đơn 2.000.000 đã giao xong.', None),
    ('', 'Mở báo cáo.', None),
    ('không phải năm cái đó đâu em ơi lấy ba cái kia', 'Lấy ba cái kia.', None),  # another stretch of speech
]
for draft, heard, expected in MERGED:
    got = hearing_merge.merge(draft, heard)
    check(f'"{draft}" + "{heard}"', got == (heard if expected is None else expected), got)


async def ear(_cfg, _name, _data, _file, _lang, _hints):
    return {'ok': True, 'text': 'Gửi báo giá cho khách Lan nhé', 'model': 'x', 'ly_do': ''}


with patch.object(voice_ear, '_hear', ear):
    heard = asyncio.run(
        voice_ear.transcribe_upload({}, b'x', 'a.webm', 'vi', 'đừng gửi báo giá cho khách Lan nhé', provider='groq')
    )
check('the ear route puts it back too', heard['text'].lower().startswith('đừng gửi'), heard)

# ---- 3. A rewrite keeps the facts ----
for before, after, fine in (
    ('đừng gửi 5 đơn', 'Đừng gửi 5 đơn.', True),
    ('đừng gửi 5 đơn', 'Gửi 5 đơn.', False),
    ('đừng gửi 5 đơn', 'Đừng gửi đơn.', False),
    ('giá 1500000 đồng', 'Giá 1.500.000 đồng.', True),
    ('số không chín không một', 'Số 0901.', True),
    ('anh không không đồng ý', 'Anh không đồng ý.', True),
    ('mai ko giao', 'Mai không giao.', True),
):
    check(f'{before} -> {after}: {fine}', hearing_merge.keeps_facts(before, after) is fine)

# ---- 1. The chat's own vendor ----
asked = []


async def fake_ask(prompt, spec=None):
    asked.append(('cli', (spec or {}).get('provider', 'MAIN')))
    return 'Mở báo cáo hôm nay.'


async def fake_quick(pick, _prompt, _sentence):
    asked.append(('api', pick[0]))
    return 'Mở báo cáo hôm nay.'


KEYS = {'groq_api_key': 'g', 'gemini_api_key': 'k'}
CHATGPT_MAIN = {'model': {'main': {'provider': 'openai-oauth', 'model': 'gpt-6-luna'}}}


def rewritten(cfg, chat, quick=False, said='mở báo cáo hôm nay'):
    asked.clear()
    transcript_fix._rewrite_cache.clear()
    return asyncio.run(transcript_fix.rewrite_transcript(cfg, said, None, quick=quick, chat=chat))


client = TestClient(main.app, base_url='http://127.0.0.1')
with patch.object(transcript_fix, '_ASK', fake_ask), patch.object(transcript_fix, '_ask_quick_api', fake_quick):
    with_keys = {'model': {**CHATGPT_MAIN['model'], **KEYS}}
    gemini_only = {'model': {**CHATGPT_MAIN['model'], 'gemini_api_key': 'k'}}
    claude, gemini = {'provider': 'anthropic-cli', 'model': 'opus'}, {'provider': 'gemini', 'model': ''}
    for label, cfg, chat, quick, expected in (
        ('a Claude chat goes to Claude', CHATGPT_MAIN, claude, False, [('cli', 'anthropic-cli')]),
        ('a Gemini chat goes to Gemini', gemini_only, gemini, False, [('api', 'gemini')]),
        ('also when a Groq key is there', with_keys, gemini, True, [('api', 'gemini')]),
        ('a Claude chat after a real ear: no plan is spent', CHATGPT_MAIN, claude, True, []),
        ('a chat that follows MAIN is as before', CHATGPT_MAIN, None, False, [('cli', 'MAIN')]),
    ):
        rewritten(cfg, chat, quick)
        check(label, asked == expected, asked)

    async def drops(pick, _prompt, _sentence):
        asked.append(('api', pick[0]))
        return 'Gửi báo giá cho khách.'

    with patch.object(transcript_fix, '_ask_quick_api', drops):
        got = rewritten(gemini_only, gemini, said='đừng gửi báo giá cho khách')
    check('a rewrite that lost "đừng" is refused', got['source'] == 'rules' and 'đừng' in got['text'], got)

    # Through the route: a pinned chat, an agent's discussion with no message yet, an unknown chat.
    main.cfgmod.write_settings({'model': {**gemini_only['model']}})
    seen = []
    real = transcript_fix.rewrite_transcript

    async def spy(cfg, text, context=None, quick=False, chat=None):
        seen.append(chat)
        return await real(cfg, text, context, quick=quick, chat=chat)

    with patch.object(voice_routes.transcript_fix, 'rewrite_transcript', spy):
        reply = client.post('/stt/fix', json={'text': 'mở báo cáo', 'final': True, 'session': 'khong-co'})
        check('an unknown chat: as before', reply.json()['ok'] and seen[-1] is None, seen)
        pinned = {'id': 'x', 'pinned_provider': 'gemini', 'pinned_model': 'gemini-3.8-flash', 'channel': 'web'}

        async def chat_row(_session):
            return pinned

        with patch.object(voice_routes, '_dictated_chat', chat_row):
            client.post('/stt/fix', json={'text': 'mở báo cáo', 'final': True, 'session': 'x'})
        check('a pinned chat names its model', seen[-1] == {'provider': 'gemini', 'model': 'gemini-3.8-flash'}, seen)
        client.post('/stt/fix', json={'text': 'mở báo cáo', 'final': True})
        check('no chat: as before', seen[-1] is None)
row = asyncio.run(voice_routes._dictated_chat('agent:ban-hang@brain'))
check('a discussion before its first message', row == {'channel': 'agent:ban-hang', 'brain': 'brain'}, row)

if failures:
    print('FAILED: ' + ', '.join(failures))
    raise SystemExit(1)
print('All passed')
