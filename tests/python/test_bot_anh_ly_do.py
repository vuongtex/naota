"""When a bot cannot see a customer's photo, the bot log says WHY.

    python tests/run.py bot_anh_ly_do      (no network)

Seen in practice: a Zalo group bot kept answering "Em không xem được ảnh kèm tin này", even after
the earlier fix. That sentence is the `_KEM_ANH` label, meaning Naota knew the message had a photo
but no photo reached the model. Four possibilities: the message carried no image link, the
download failed, the bot's brain takes no images (Antigravity, Grok Build), or the model refused
the image. Until this release the reason only went to the server's stderr, and with the bot on a
VPS nobody could read it. The reason now goes into the `canh_bao` field of the bot log.
"""

from _paths import SERVER  # noqa: E402,F401  (puts server/ on sys.path)
import asyncio
import contextlib
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-anhlydo-')
with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import _bot_harness as chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import image_vision  # noqa: E402

failed = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  [{str(detail)[:300]}]'))
    if not passed:
        failed.append(label)


BRAIN = Path(tempfile.mkdtemp(prefix='naota-brain-anhlydo-'))
chatbot_runtime._deps['brain_root'] = lambda brain: BRAIN
GROUP_PHOTO = {
    'chat_id': 'g1',
    'chat_type': 'group',
    'user_id': 'u1',
    'co_anh': True,
    'message_id': 'm1',
}


async def no_wait(_seconds):
    return None


async def download_refused(url, folder, msg):
    return None, 'máy chủ ảnh trả HTTP 403 (link có thể đã hết hạn)'


async def download_works(url, folder, msg):
    target_dir = Path(folder)
    target_dir.mkdir(parents=True, exist_ok=True)
    picture = target_dir / 'ok.png'
    picture.write_bytes(b'\x89PNG\r\n\x1a\n')
    return picture, ''


def photo_turn(**meta_changes):
    """Runs anh_cho_bot for one group message; returns (text, paths, bot config after the turn)."""
    bot_config = {'brain': str(BRAIN)}
    meta = dict(GROUP_PHOTO, **meta_changes)
    text, paths = asyncio.run(chatbot_runtime.anh_cho_bot('@bot xem', meta, bot_config))
    return text, paths, bot_config


real_fetch = image_vision.fetch_image
real_sleep = chatbot_runtime.asyncio.sleep
chatbot_runtime.asyncio.sleep = no_wait
try:
    image_vision.fetch_image = download_refused
    text, paths, bot_config = photo_turn(image_url='https://f1.zdn.vn/a.jpg')
    check(
        'tải ảnh hỏng: lượt mang nhãn không xem được',
        paths == [] and text.startswith(chatbot_runtime._KEM_ANH),
        text,
    )
    check(
        'tải ảnh hỏng: lý do vào cfg cho nhật ký',
        'HTTP 403' in bot_config.get('_anh_loi', ''),
        bot_config,
    )

    _, _, bot_config = photo_turn(image_url='')
    check(
        'tin ảnh không kèm link: ghi rõ là thiếu link',
        'không kèm link' in bot_config.get('_anh_loi', ''),
        bot_config,
    )

    image_vision.fetch_image = download_works
    _, paths, bot_config = photo_turn(image_url='https://f1.zdn.vn/b.jpg', message_id='m2')
    check(
        'tải được ảnh: không ghi lý do nào',
        len(paths) == 1 and '_anh_loi' not in bot_config,
        bot_config,
    )
finally:
    image_vision.fetch_image = real_fetch
    chatbot_runtime.asyncio.sleep = real_sleep

# ---- a whole turn: the reason reaches the owner's log, and only the log of that turn ----
engine_outcome = {'text': 'Dạ em chưa xem được ảnh ạ', 'files': []}
engine_requests = []


async def fake_engine(text, meta=None, progress=None, channel='', bot=None, **_options):
    engine_requests.append(bot['_request'])
    return dict(engine_outcome)


chatbot_runtime.wire(
    answer=fake_engine,
    brain_root=lambda brain: str(BRAIN),
    read_agent=lambda brain, slug: ({'name': 'Lan'}, 'Trả lời ngắn.'),
)
bot_id, create_error = chatbot_store.create_bot(
    {'name': 'Lan', 'agent_slug': 'lan', 'brain': 'b', 'token': '1:x', 'groups': ['-4242']}
)
check('(setup) the bot exists', bool(bot_id) and not create_error, create_error)


def live_turn(text, **meta_changes):
    """One real group turn; returns (what the channel sends, the newest log row)."""
    meta = {'chat_id': '-4242', 'chat_type': 'group', 'user_id': 'u1', 'mentioned': True}
    meta.update(meta_changes)
    out = asyncio.run(chatbot_runtime._make_answer_fn(bot_id)(text, meta))
    return out, chatbot_runtime.chatbot_log.doc(bot_id, 1)[0]


chatbot_runtime.asyncio.sleep = no_wait
os.environ['NAOTA_NO_REPLY_DELAY'] = '1'
try:
    image_vision.fetch_image = download_refused
    out, row = live_turn(
        '@bot xem', co_anh=True, image_url='https://f1.zdn.vn/c.jpg', message_id='m3'
    )
    check(
        'nhật ký bot gộp lý do ảnh vào canh_bao',
        'HTTP 403' in (row.get('canh_bao') or '') and not row.get('loi'),
        row,
    )
    check(
        'the AI is told it cannot see the photo, and gets no picture',
        chatbot_runtime._KEM_ANH in engine_requests[-1]['question']
        and engine_requests[-1]['images'] == [],
        engine_requests[-1]['question'],
    )
    check(
        'the customer never reads the technical reason',
        'HTTP 403' not in out.get('text', '') and 'HTTP 403' not in engine_requests[-1]['system'],
        out,
    )
    _, row = live_turn('@bot giá bao nhiêu', message_id='m4')
    check('mỗi lượt xoá lý do của lượt trước', not row.get('canh_bao'), row)

    # The engine's own warning (a brain without eyes that nobody could help) joins the same row.
    engine_outcome['canh_bao'] = 'Bộ não không nhận ảnh.'
    _, row = live_turn(
        '@bot xem', co_anh=True, image_url='https://f1.zdn.vn/d.jpg', message_id='m5'
    )
    check(
        "the engine's warning and the download reason stand together in the log",
        'Bộ não không nhận ảnh.' in (row.get('canh_bao') or '') and 'HTTP 403' in row['canh_bao'],
        row,
    )
finally:
    image_vision.fetch_image = real_fetch
    chatbot_runtime.asyncio.sleep = real_sleep

# A brain without eyes and a model that refuses the photo are played through in
# test_bot_mat_muon.py; here only the words of the warning.
import main  # noqa: E402

no_vision_warning = main._anh_khong_gui_duoc('antigravity-cli')
check(
    'câu cảnh báo bộ não không nhận ảnh chỉ đường đổi model',
    'không nhận ảnh' in no_vision_warning and 'Đổi model' in no_vision_warning,
)

print()
if failed:
    print(f'ĐỎ {len(failed)} mục: ' + ', '.join(failed))
    sys.exit(1)
print('Tất cả xanh.')
