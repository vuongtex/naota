"""Vẽ logo, favicon và icon PWA của Naota từ hình linh vật.

Chạy: `python tools/gen_logo.py` (không có tham số).

Linh vật là một khối tròn CAM ĐẶC có viền hổ phách nhạt rất mảnh, với hai mắt đen bầu dục đứng đang
LIẾC LÊN GÓC TRÊN BÊN PHẢI. Mắt lệch là cố ý: đặt chính giữa thì thành cái mặt cười vô hồn, còn liếc
đi thì nó trông như đang chú ý tới thứ gì đó.

Đây là dáng CHÂN DUNG, chỉ cho logo và favicon. Con pet ở mép màn hình (dashboard/pet.js) có mắt nhìn
theo con trỏ thật, nên lúc nghỉ nó nhìn thẳng chứ không đứng yên ở dáng này.

Vẽ BẰNG HÌNH HỌC thay vì nhúng ảnh: cỡ nào cũng sắc, và muốn đổi màu hay tỉ lệ chỉ cần sửa vài hằng
số ở đây rồi chạy lại. Pillow không khử răng cưa khi vẽ hình, nên vẽ to gấp nhiều lần rồi thu nhỏ.

Bốn file ghi vào thư mục dashboard/:
  logo.png      logo chính; /brand-logo và /favicon.ico cũng lấy từ file này
  favicon.png   bản 64 pixel
  icon-192.png  icon PWA khai trong manifest.json
  icon-512.png  icon PWA cỡ lớn

dashboard/pet.js vẽ lại đúng hình học này bằng SVG, nên đổi tỉ lệ ở đây thì sửa bên đó cho khớp."""

from __future__ import annotations

import pathlib

from PIL import Image
from PIL.ImageDraw import Draw

REPO = pathlib.Path(__file__).resolve().parents[1]
DASHBOARD = REPO / 'dashboard'

# Tên file ghi ra và cạnh ảnh (pixel).
OUTPUTS = {'logo.png': 512, 'favicon.png': 64, 'icon-192.png': 192, 'icon-512.png': 512}

# Bảng màu "Hổ phách", tông mặc định của linh vật (khớp PALETTES.amber.sun trong pet.js).
BODY_COLOR = (242, 140, 40, 255)  # #F28C28
RIM_COLOR = (247, 201, 143, 255)  # #F7C98F
EYE_COLOR = (30, 30, 30, 255)  # #1E1E1E
CLEAR = (0, 0, 0, 0)

# Pillow vẽ hình không khử răng cưa, nên vẽ to gấp bấy nhiêu lần rồi mới thu nhỏ.
SUPERSAMPLE = 8

# Các số dưới đây là tỉ lệ so với cạnh ảnh vuông, phải khớp với pet.js.
BODY_RADIUS = 0.425
RIM_RADIUS = 0.433  # viền nằm sát bên ngoài thân
RIM_WIDTH = 0.013
EYE_HALF_GAP = 0.078  # nửa khoảng cách giữa hai mắt
GAZE_X = 0.150  # cả cặp mắt dời sang phải
GAZE_Y = -0.125  # và dời lên trên
EYE_RADIUS_X = 0.037
EYE_RADIUS_Y = 0.092

# Ba đĩa đồng tâm, vẽ theo thứ tự này. Viền là hai đĩa lồng nhau (đĩa màu rồi đĩa trong suốt khoét
# ruột) chứ không dùng outline= của Pillow: nét outline dày theo số pixel nguyên, ở cỡ nhỏ nó chỗ
# dày chỗ mỏng.
DISCS = (
    (RIM_RADIUS + RIM_WIDTH / 2, RIM_COLOR),
    (RIM_RADIUS - RIM_WIDTH / 2, CLEAR),
    (BODY_RADIUS, BODY_COLOR),
)


def _oval(pen, cx: float, cy: float, rx: float, ry: float, color) -> None:
    pen.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=color)


def render(size: int) -> Image.Image:
    """Linh vật trên nền trong suốt, ảnh vuông cạnh `size` pixel."""
    side = size * SUPERSAMPLE
    big = Image.new('RGBA', (side, side), CLEAR)
    pen = Draw(big)
    centre = side / 2

    for radius, color in DISCS:
        reach = radius * side
        _oval(pen, centre, centre, reach, reach, color)

    eye_y = centre + GAZE_Y * side
    for direction in (-1, 1):
        eye_x = centre + (GAZE_X + direction * EYE_HALF_GAP) * side
        _oval(pen, eye_x, eye_y, EYE_RADIUS_X * side, EYE_RADIUS_Y * side, EYE_COLOR)

    return big.resize((size, size), Image.LANCZOS)


def main() -> int:
    for filename, size in OUTPUTS.items():
        destination = DASHBOARD / filename
        render(size).save(destination)
        print(f'  {destination.relative_to(REPO)}  {size}x{size}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
