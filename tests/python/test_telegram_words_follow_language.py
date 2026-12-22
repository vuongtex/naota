"""With the interface in English, the words the Telegram gateway writes itself are English too: the refusal of
a stranger, the status line, the trail, "stopped", and the line about a file. Vietnamese stays the default.

    python tests/run.py telegram_words_follow_language      (no network: the Bot API is faked)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-tgwords-')
sys.stdout.reconfigure(encoding='utf-8')

import bot_gateway  # noqa: E402
import config  # noqa: E402
import conversations  # noqa: E402
import telegram_bot  # noqa: E402

bot_gateway.set_trace_source(lambda: True)
fails = []
VIETNAMESE = re.compile(r'[ăâđêôơưàáạảãèéẹẻẽìíịỉĩòóọỏõùúụủũỳýỵỷỹấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]', re.I)


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:300]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


class Reply:
    status_code = 200
    content = b'jpg'

    def raise_for_status(self):
        return None

    def json(self):
        return {'ok': True, 'result': {'message_id': 5, 'file_path': 'photos/a.jpg'}}


class Client:
    def __init__(self):
        self.out = []

    async def post(self, url, json=None, **k):
        text = (json or {}).get('text')
        if text:
            self.out.append(text.replace('\\', ''))
        return Reply()

    async def get(self, url, **k):
        return Reply()


INBOX = tempfile.mkdtemp(prefix='naota-tgwords-inbox-')
heard = []


async def answer(text, meta, progress):
    heard.append(text)
    if text == 'hỏng':
        raise ValueError('x')
    await progress('⚙ Đang gọi: bash')
    return 'ok'


def update(chat, **message):
    return {'update_id': 1, 'message': {'message_id': 9, 'chat': {'id': chat, 'type': 'private'}, 'from': {'id': chat}, **message}}


async def session():
    client, bot = Client(), telegram_bot.TelegramBot('1:x', '42', answer, download_dir=INBOX)
    big = {'file_id': 'f', 'file_size': 90 * 1024 * 1024}
    for one in (
        update(7, text='chào'),
        update(42, text='chào'),
        update(42, text='hỏng'),
        update(42, text='/stop'),
        update(42, photo=[{'file_id': 'f', 'file_size': 10}]),
        update(42, photo=[big]),
        update(42, video=big),
    ):
        await bot._take_update(client, one)
        running = bot._current.get('42')
        if running:
            await asyncio.wait({running}, timeout=5)
            await asyncio.sleep(0)
    return client.out


config.update_settings({'locale': {'ui_lang': 'en'}})
out = asyncio.run(session())
check('nothing the gateway says is Vietnamese', not [t for t in out if VIETNAMESE.search(t)], [t for t in out if VIETNAMESE.search(t)])
check('the stranger is refused in English', any('not allowed' in t for t in out), out)
files = [t for t in heard if t.startswith('[')]
check('three file lines reached the assistant, in English', len(files) == 3 and not any(VIETNAMESE.search(t) for t in files), files)
photo = files[0] if files else ''
check('the photo line still names the saved file', 'downloaded to: ' in photo and Path(photo.split('downloaded to: ')[1].rstrip(']')).exists(), photo)
check('... and the inbox still sees a photo', conversations.loai_tin_tu_chu(photo) == 'image', conversations.loai_tin_tu_chu(photo))
check('... and a video', conversations.loai_tin_tu_chu(files[-1] if files else '') == 'video')

heard.clear()
config.update_settings({'locale': {'ui_lang': 'vi'}})
out = asyncio.run(session())
check('Vietnamese is unchanged', any('Bạn không có quyền dùng bot Naota này.' in t for t in out) and any('Naota đang xử lý' in t for t in out), out)
check('... the file line too', any('gateway đã tải về: ' in t for t in heard), heard)

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_telegram_words_follow_language: all pass')
