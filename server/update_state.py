"""Phần thuần của luồng cập nhật: đọc số phiên bản, giữ file update_state.json, và chấm kết quả
sau một lần lên bản (thành công, lệch bản hay phải lùi).

Module này không quyết định KHI NÀO cập nhật: việc đó chỉ bắt đầu khi chủ máy bấm Cập nhật. Ở đây
chỉ có các hàm tính toán và lưu trạng thái, không đụng FastAPI hay main, nên cả main.py lẫn
updater.py cùng dùng được."""

import contextlib
import json
import re

from config import STATE_DIR

STATE_FILE = STATE_DIR / 'update_state.json'
_SEPARATORS = re.compile(r'[.\-]')


def ver_tuple(s):
    """'v1.2.3' thành (1, 2, 3).

    Chỉ xét ba khúc đầu (tách theo dấu chấm hoặc gạch), khúc nào không phải số thì bỏ, thiếu thì
    bù 0. Giá trị không phải chuỗi (không gọi được .strip) cho ra None."""
    numbers = None
    with contextlib.suppress(Exception):
        chunks = _SEPARATORS.split((s or '').strip().lstrip('vV'))[:3]
        numbers = [int(chunk) for chunk in chunks if chunk.isdigit()]
    return numbers if numbers is None else tuple(numbers + [0] * (3 - len(numbers)))


def ver_newer(latest, cur) -> bool:
    """`latest` mới hơn hẳn `cur` hay không. Một trong hai đọc không được thì coi là không, để
    máy đang chạy bản đi trước hoặc ghi phiên bản sai kiểu khỏi bị báo nhầm là có bản mới."""
    newer, older = ver_tuple(latest), ver_tuple(cur)
    return newer is not None and older is not None and newer > older


def read_state() -> dict:
    """Trạng thái đã lưu. File chưa có, hỏng hay đọc lỗi đều cho ra dict rỗng."""
    saved = {}
    with contextlib.suppress(Exception):
        saved = json.loads(STATE_FILE.read_text(encoding='utf-8'))
    return saved


def write_state(patch: dict) -> dict:
    """Gộp `patch` vào trạng thái cũ, lưu xuống đĩa rồi trả trạng thái mới.

    Ghi đĩa lỗi thì bỏ qua, người gọi vẫn nhận bản đã gộp."""
    merged = {**read_state(), **patch}
    with contextlib.suppress(Exception):
        text = json.dumps(merged, ensure_ascii=False, indent=2)
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(text, encoding='utf-8')
    return merged


def record_boot_version(current: str) -> dict:
    """Chạy mỗi lần server khởi động.

    Luôn ghi `current` làm last_good_version. Nếu bản đang chạy mới hơn last_good cũ (vừa lên bản)
    thì bản cũ đó thành previous_version, để chế độ cài nào cũng biết lùi về đâu."""
    before = read_state().get('last_good_version')
    moved_up = bool(before) and before != current and ver_newer(current, before)
    extra = {'previous_version': before} if moved_up else {}
    return write_state({**extra, 'last_good_version': current})


def update_outcome(health_ok: bool, current: str, old: str, target=None) -> str:
    """Chấm một lần thử bản mới (updater tự hỏi health, ở đây chỉ kết luận nên dễ test).

    - health hỏng: 'need_rollback';
    - health ổn và đã tới bản đích (hoặc mới hơn bản cũ): 'success';
    - health ổn nhưng phiên bản không đổi như mong đợi: 'version_mismatch'."""
    running, wanted = ver_tuple(current), ver_tuple(target)
    reached = bool(target) and running is not None and wanted is not None and running >= wanted
    if health_ok:
        return 'success' if reached or ver_newer(current, old) else 'version_mismatch'
    return 'need_rollback'
