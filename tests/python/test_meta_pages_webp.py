"""Posting a WebP to a Facebook Page sends JPEG or PNG instead.

    python tests/run.py meta_pages_webp      (offline: the Graph call is a fake)
"""

from _paths import ROOT  # noqa: E402
import asyncio
import importlib.util
import io
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-fbwebp-'))
sys.stdout.reconfigure(encoding='utf-8')

try:
    from PIL import Image  # noqa: E402
except ImportError:
    print('SKIP - test_meta_pages_webp: Pillow is not installed on this machine')
    sys.exit(0)

spec = importlib.util.spec_from_file_location(
    'fb_webp', ROOT / 'system' / 'plugins' / 'meta-pages-graph' / 'plugin.py'
)
fb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fb)

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{extra}]' if not cond else ''))
    if not cond:
        fails.append(name)


sent = []


async def fake_file(endpoint, path, form, token, **_):
    with Image.open(path) as picture:
        sent.append((picture.format, Path(path).suffix, picture.size, form))
    return {'id': '1', 'post_id': '2'}


async def fake_post(endpoint, form, token, **_):
    sent.append(('LINK', form.get('url')))
    return {'id': '1'}


fb._post_file, fb._post = fake_file, fake_post
folder = Path(tempfile.mkdtemp(prefix='naota-fbwebp-anh-'))
Image.new('RGB', (60, 40), 'red').save(folder / 'a.webp')
Image.new('RGBA', (60, 40), (255, 0, 0, 90)).save(folder / 'trong.webp')
Image.new('RGB', (60, 40), 'red').save(folder / 'that-ra-webp.jpg', 'WEBP')
Image.new('RGB', (60, 40), 'red').save(folder / 'b.jpg')
frames = [Image.new('RGB', (60, 40), color) for color in ('red', 'blue')]
frames[0].save(folder / 'dong.webp', save_all=True, append_images=frames[1:])


def send(path=None, url=None):
    asyncio.run(fb._send_photo('9', {'caption': 'x'}, url, path, 'tk'))
    return sent[-1]


got = send(folder / 'a.webp')
check('webp goes out as jpeg, same size, form kept', got == ('JPEG', '.jpg', (60, 40), {'caption': 'x'}), got)
got = send(folder / 'trong.webp')
check('a see-through webp goes out as png', got[:2] == ('PNG', '.png'), got)
got = send(folder / 'that-ra-webp.jpg')
check('judged by content, not by name', got[0] == 'JPEG', got)
got = send(folder / 'dong.webp')
check('an animated webp still posts', got[0] == 'JPEG', got)
check('a jpg is sent untouched', fb._page_picture(folder / 'b.jpg', folder) == folder / 'b.jpg')
(folder / 'hong.webp').write_bytes(b'RIFF0000WEBPxxxx')
check('a broken webp is left for Facebook to judge', fb._page_picture(folder / 'hong.webp', folder) == folder / 'hong.webp')

import packs_fetch  # noqa: E402

buffer = io.BytesIO()
Image.new('RGB', (30, 30), 'red').save(buffer, 'WEBP')


async def fetched(url, **_):
    return buffer.getvalue()


async def refused(url, **_):
    raise packs_fetch.LoiTai('x')


packs_fetch.tai = fetched
got = send(url='https://a.vn/x.webp?v=1')
check('a webp link is fetched and converted', got[0] == 'JPEG', got)
packs_fetch.tai = refused
check('a link that cannot be fetched goes to Facebook as before', send(url='https://a.vn/x.webp') == ('LINK', 'https://a.vn/x.webp'))
check('other links are untouched', send(url='https://a.vn/x.jpg') == ('LINK', 'https://a.vn/x.jpg'))
check('nothing is left in the temp folder', not list(Path(tempfile.gettempdir()).glob('naota-fb-*')))

if fails:
    print(f'\nFAIL - test_meta_pages_webp: {len(fails)}')
    sys.exit(1)
print('\nOK - test_meta_pages_webp')
