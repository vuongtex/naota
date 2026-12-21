#!/usr/bin/env python3
"""Vẽ bộ icon của app desktop, lấy gốc là dashboard/icon-512.png.

    python packaging/make_icons.py

Kết quả: packaging/assets/naota.ico (cho bộ cài Windows và lối tắt), packaging/assets/naota.icns
(cho gói app macOS và icon của ổ .dmg), một bản .icns nằm trong "NAOTA.app" có sẵn trong kho, và
ảnh cho trình cài Windows: wizard-<pct>.bmp (tấm đứng ở trang đầu, trang cuối) cùng
wizard-small-<pct>.bmp (logo nhỏ ở góc các trang giữa), đủ một bản cho mỗi tỉ lệ màn hình mà
Inno Setup có thể chọn. Mọi file này đều đã commit, nên CI và người dùng không cần Pillow; chỉ
chạy lại khi đổi logo."""

import itertools
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'dashboard' / 'icon-512.png'
OUT = ROOT / 'packaging' / 'assets'

# Inno Setup 6 lấy cỡ ảnh ở 100% làm chuẩn rồi chọn tỉ lệ gần nhất trong danh sách dưới.
WIZ_BIG, WIZ_SMALL = (164, 314), (55, 55)
SCALES = tuple(range(100, 251, 25))  # 100, 125, ... 250
BG_DARK = (14, 17, 22)  # #0E1116, nền tối của ô logo (giống logo.svg)
ACCENT = (252, 203, 29)  # #FCCB1D, màu vàng của chữ N
WHITE = (255, 255, 255)
FONT_CANDIDATES = (
    '/usr/share/fonts/opentype/inter/Inter-Bold.otf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
)
ICO_SIZES = [(px, px) for px in (16, 24, 32, 48, 64, 128, 256)]
TITLE = 'NAOTA'


def _load_font(size: int):
    for candidate in map(Path, FONT_CANDIDATES):
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def _blank(base: tuple, pct: int, color: tuple) -> Image.Image:
    """A new RGB picture of `base` (its size at 100%) grown to `pct` percent."""
    w, h = (round(v * pct / 100) for v in base)
    return Image.new('RGB', (w, h), color)


def _paste_logo(target: Image.Image, logo: Image.Image, side: int, y: int) -> None:
    """Put `logo`, shrunk to a `side` square, at height `y`, centred left to right."""
    small = logo.resize((side, side), Image.LANCZOS)
    target.paste(small, ((target.width - side) // 2, y), small)


def _tall_panel(logo: Image.Image, pct: int) -> Image.Image:
    panel = _blank(WIZ_BIG, pct, BG_DARK)
    w, h = panel.size
    draw = ImageDraw.Draw(panel)
    # A thin brand-coloured stripe along the bottom edge.
    draw.rectangle([0, h - max(3, h // 80), w, h], fill=ACCENT)
    side, y = round(w * 0.70), round(h * 0.22)
    _paste_logo(panel, logo, side, y)
    font = _load_font(round(w * 0.15))
    x = (w - draw.textlength(TITLE, font=font)) / 2
    draw.text((x, y + side + round(h * 0.05)), TITLE, font=font, fill=WHITE)
    return panel


def _corner_tile(logo: Image.Image, pct: int) -> Image.Image:
    # The page header of the modern wizard style is white.
    tile = _blank(WIZ_SMALL, pct, WHITE)
    side = round(tile.width * 0.88)
    _paste_logo(tile, logo, side, (tile.height - side) // 2)
    return tile


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    logo = Image.open(SRC).convert('RGBA')
    ico = OUT / 'naota.ico'
    icns = OUT / 'naota.icns'
    logo.save(ico, sizes=ICO_SIZES)
    logo.save(icns)
    resources = ROOT / 'NAOTA.app' / 'Contents' / 'Resources'
    resources.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(icns, resources / 'naota.icns')
    pictures = (('wizard', _tall_panel), ('wizard-small', _corner_tile))
    for pct, (name, draw_one) in itertools.product(SCALES, pictures):
        draw_one(logo, pct).save(OUT / f'{name}-{pct}.bmp')
    print('wrote', ico, icns, f'and {2 * len(SCALES)} wizard pictures')


if __name__ == '__main__':
    main()
