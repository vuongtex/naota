"""image_thumb.py: a small copy of a brain or chat picture, for showing it inside a message.

A chat full of phone photos and screenshots used to load every original (several MB each) to draw them
440 px wide. `/files/raw?...&thumb=1` and `/upload/raw?...&thumb=1` answer with a copy WIDTH px wide
instead; the link around the picture still opens the original.

`small_copy` returns None whenever the original should go out as before: a file that is light already,
narrow, animated, not a photo type, too large to open safely, or a machine without Pillow. Copies live
in STATE_DIR/cache/thumbs, named after the file's path, time and size, so an edited picture gets a new
copy. They can be deleted at any moment.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import config

# Twice the 440 px a chat picture is drawn at (style.css .tro-anh), for sharp screens.
WIDTH = 960
# Lighter originals are sent as they are.
MIN_BYTES = 150_000
# Opened, a picture takes about 4 bytes a pixel; larger ones are left to the browser.
MAX_PIXELS = 40_000_000
MAX_CACHE_BYTES = 200_000_000
SWEEP_EVERY = 40
SUFFIXES = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif')
_ORIENTATION = 0x0112

# Its own small pool: thirty pictures of one chat must not fill the threads every route shares.
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='thumb')
_made = 0
_made_lock = threading.Lock()


def _home() -> Path:
    return Path(config.STATE_DIR) / 'cache' / 'thumbs'


def _place(source: Path, stat: os.stat_result) -> Path:
    mark = f'{source}|{stat.st_mtime_ns}|{stat.st_size}|{WIDTH}'
    return _home() / (hashlib.sha256(mark.encode('utf-8', 'surrogatepass')).hexdigest()[:40] + '.webp')


def _shrink(source: Path, target: Path) -> bool:
    """Write the small copy of `source` to `target`; False when the original is the better answer."""
    from PIL import Image, ImageOps

    with Image.open(source) as picture:
        wide, high = picture.size
        turned = picture.getexif().get(_ORIENTATION, 1) in (5, 6, 7, 8)
        shown_width = high if turned else wide
        if shown_width <= WIDTH or wide * high > MAX_PIXELS or getattr(picture, 'n_frames', 1) > 1:
            return False
        if picture.mode not in ('RGB', 'RGBA', 'L', 'LA', 'P', '1'):
            return False  # CMYK, 16 bit: colours would shift
        profile = picture.info.get('icc_profile')
        scale = WIDTH / shown_width
        size = (max(1, round(wide * scale)), max(1, round(high * scale)))
        if max(size) > 16_000:
            return False  # WebP stops at 16383
        picture.draft('RGB', size)  # a JPEG is decoded near its final size, much faster
        clear = 'A' in picture.mode or 'transparency' in picture.info
        small = picture.convert('RGBA' if clear else 'RGB').resize(size, Image.Resampling.LANCZOS)
        if turned or picture.getexif().get(_ORIENTATION, 1) != 1:
            small.getexif()[_ORIENTATION] = picture.getexif().get(_ORIENTATION, 1)
            small = ImageOps.exif_transpose(small)
        draft = target.with_name(f'{target.stem}.{os.getpid()}-{threading.get_ident()}.tmp')
        try:
            small.save(draft, 'WEBP', quality=82, method=4, icc_profile=profile or b'', exif=b'')
            os.replace(draft, target)
        finally:
            draft.unlink(missing_ok=True)
    return True


def _sweep() -> None:
    """Drop the copies made longest ago once the folder outgrows its limit."""
    kept = []
    for entry in os.scandir(_home()):
        with contextlib.suppress(OSError):
            stat = entry.stat()
            kept.append((stat.st_ctime, stat.st_size, entry.path))
    total = sum(size for _, size, _ in kept)
    for _, size, path in sorted(kept):
        if total <= MAX_CACHE_BYTES:
            return
        with contextlib.suppress(OSError):
            os.unlink(path)
            total -= size


def _make(source: Path) -> Path | None:
    global _made
    stat = source.stat()
    if stat.st_size < MIN_BYTES:
        return None
    target = _place(source, stat)
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        if not _shrink(source, target):
            target.touch()  # empty: looked at already, the original is better
        elif target.stat().st_size >= stat.st_size:
            target.write_bytes(b'')
        # The browser judges freshness by the file's own age, as it does for the original.
        os.utime(target, ns=(stat.st_mtime_ns, stat.st_mtime_ns))
        with _made_lock:
            _made += 1
            due = _made % SWEEP_EVERY == 0
        if due:
            _sweep()
    return target if target.stat().st_size else None


def _make_or_none(source: Path) -> Path | None:
    try:
        return _make(source)
    except Exception:  # noqa: BLE001 - no Pillow, a broken file, a full disk: the original still shows
        return None


async def small_copy(source: Path) -> Path | None:
    """The small copy of `source`, made now when needed, or None to send the original."""
    if source.suffix.lower() not in SUFFIXES:
        return None
    return await asyncio.get_running_loop().run_in_executor(_pool, _make_or_none, source)
