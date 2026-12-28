"""The small copy of a chat picture (image_thumb.py) and the two routes that send it.

Run with: python tests/run.py image_thumb

A chat full of phone photos loaded every original. `thumb=1` answers with a light copy; anything a copy
would spoil (animation, small files, broken files) and every request without `thumb` gets the original.
"""

import _paths  # noqa: F401
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-thumb-')

import pytest

try:
    from PIL import Image
except ImportError:
    Image = None

from fastapi import FastAPI
from fastapi.testclient import TestClient

import image_thumb
from routes import brains, notes_share

pytestmark = pytest.mark.skipif(Image is None, reason='Pillow is not installed')


def noise(width, height, mode='RGB'):
    """A picture that does not compress, like a photo."""
    bands = len(mode)
    return Image.frombytes(mode, (width, height), os.urandom(width * height * bands))


def small(path):
    return asyncio.run(image_thumb.small_copy(path))


def test_a_heavy_photo_gets_a_light_upright_copy(tmp_path) -> None:
    photo = tmp_path / 'ảnh khách.jpg'
    picture = noise(1600, 1200)
    picture.paste((255, 0, 0), (0, 0, 1600, 300))  # red along the stored top
    exif = Image.Exif()
    exif[0x0112] = 6  # the phone was held upright: shown turned a quarter to the right
    picture.save(photo, quality=90, exif=exif)
    before = photo.read_bytes()
    copy = small(photo)
    assert copy and copy.stat().st_size < len(before) / 2
    with Image.open(copy) as shown:
        assert shown.size == (960, 1280) and not shown.getexif().get(0x0112)
        red, green, _ = shown.convert('RGB').getpixel((930, 640))  # the red edge is on the right now
        assert red > 200 and green < 60
    assert photo.read_bytes() == before
    assert small(photo) == copy  # the second time it is only looked up


def test_an_edited_picture_gets_a_new_copy(tmp_path) -> None:
    picture = tmp_path / 'a.png'
    noise(1200, 400).save(picture)
    first = small(picture)
    noise(1200, 500).save(picture)
    assert first and small(picture) not in (None, first)


def test_transparent_parts_stay_transparent(tmp_path) -> None:
    logo = tmp_path / 'logo.png'
    picture = noise(1200, 600, 'RGBA')
    picture.paste((0, 0, 0, 0), (0, 0, 600, 600))
    picture.save(logo)
    with Image.open(small(logo)) as shown:
        assert shown.mode == 'RGBA' and shown.getpixel((100, 100))[3] == 0


def test_the_original_is_kept_when_a_copy_would_not_help(tmp_path) -> None:
    light = tmp_path / 'light.png'
    Image.new('RGB', (2000, 1000), 'white').save(light)
    narrow = tmp_path / 'narrow.png'
    noise(800, 600).save(narrow)
    moving = tmp_path / 'moving.gif'
    frames = [noise(1000, 400, 'L') for _ in range(3)]
    frames[0].save(moving, save_all=True, append_images=frames[1:])
    broken = tmp_path / 'broken.jpg'
    broken.write_bytes(os.urandom(300_000))
    drawing = tmp_path / 'drawing.svg'
    drawing.write_text('<svg/>' + ' ' * 300_000)
    for source in (light, narrow, moving, broken, drawing, tmp_path / 'gone.png'):
        assert small(source) is None, source.name


def test_without_pillow_the_original_goes_out(tmp_path) -> None:
    picture = tmp_path / 'b.png'
    noise(1200, 400).save(picture)
    with patch.dict('sys.modules', {'PIL': None}):
        assert small(picture) is None


def test_old_copies_leave_when_the_folder_is_full(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(image_thumb.config, 'STATE_DIR', tmp_path / 'state')
    monkeypatch.setattr(image_thumb, 'MAX_CACHE_BYTES', 1)
    monkeypatch.setattr(image_thumb, 'SWEEP_EVERY', 1)
    picture = tmp_path / 'c.png'
    noise(1200, 400).save(picture)
    assert small(picture) is None  # swept at once here: the original is sent instead
    assert not list((tmp_path / 'state' / 'cache' / 'thumbs').iterdir())


@pytest.fixture
def client(tmp_path, monkeypatch):
    noise(1600, 900).save(tmp_path / 'a.png')
    (tmp_path / 'clip.mp4').write_bytes(bytes(range(256)) * 20)
    host = type('Host', (), {'safe_serve_path': staticmethod(lambda brain, path: tmp_path / path)})
    monkeypatch.setattr(notes_share, '_host', lambda: host)
    deps = type('Deps', (), {'staging_dir': staticmethod(lambda: tmp_path),
                             'csp_guard': staticmethod(lambda reply, kind: reply)})
    monkeypatch.setattr(brains, '_deps', lambda: deps)
    app = FastAPI()
    app.include_router(notes_share.router)
    app.include_router(brains.api)
    return TestClient(app)


@pytest.mark.parametrize('address', ['/files/raw?path=a.png', '/upload/raw?name=a.png'])
def test_only_thumb_asks_for_the_copy(client, tmp_path, address) -> None:
    original = (tmp_path / 'a.png').read_bytes()
    assert client.get(address).content == original
    assert client.get(address + '&thumb=1&dl=1').content == original
    copy = client.get(address + '&thumb=1')
    assert copy.headers['content-type'] == 'image/webp'
    assert copy.headers['x-content-type-options'] == 'nosniff'
    assert len(copy.content) < len(original) / 3
    assert client.get(address.replace('a.png', 'gone.png') + '&thumb=1').status_code == 404


@pytest.mark.parametrize('address', ['/files/raw?path=clip.mp4', '/upload/raw?name=clip.mp4'])
def test_a_video_can_be_read_from_the_middle(client, address) -> None:
    """Seeking asks for a byte range; Safari does not play at all without it."""
    part = client.get(address, headers={'Range': 'bytes=1000-1099'})
    assert part.status_code == 206 and part.headers['content-type'] == 'video/mp4'
    assert part.headers['content-range'] == 'bytes 1000-1099/5120' and len(part.content) == 100


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-q']))
