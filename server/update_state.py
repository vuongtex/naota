"""Phần thuần của luồng cập nhật: đọc số phiên bản, giữ file update_state.json, và chấm kết quả
sau một lần lên bản (thành công, lệch bản hay phải lùi).

Module này không quyết định KHI NÀO cập nhật: việc đó chỉ bắt đầu khi chủ máy bấm Cập nhật. Ở đây
chỉ có các hàm tính toán và lưu trạng thái, không đụng FastAPI hay main, nên cả main.py lẫn
updater.py cùng dùng được."""

import json
import re

from config import STATE_DIR

STATE_FILE = STATE_DIR / 'update_state.json'
_SEPARATORS = re.compile(r'[.\-]')


def ver_tuple(s):
    """'v1.2.3' thành (1, 2, 3).

    Chỉ xét ba khúc đầu (tách theo dấu chấm hoặc gạch), khúc nào không phải số thì bỏ, thiếu thì
    bù 0. Giá trị không phải chuỗi (không gọi được .strip) cho ra None."""
    try:
        chunks = _SEPARATORS.split((s or '').strip().lstrip('vV'))[:3]
        numbers = [int(chunk) for chunk in chunks if chunk.isdigit()]
    except Exception:
        return None
    numbers.extend([0] * (3 - len(numbers)))
    return tuple(numbers)


def ver_newer(latest, cur) -> bool:
    """`latest` mới hơn hẳn `cur` hay không. Một trong hai đọc không được thì coi là không, để
    máy đang chạy bản đi trước hoặc ghi phiên bản sai kiểu khỏi bị báo nhầm là có bản mới."""
    newer, older = ver_tuple(latest), ver_tuple(cur)
    if newer is None or older is None:
        return False
    return newer > older


def read_state() -> dict:
    """Trạng thái đã lưu. File chưa có, hỏng hay đọc lỗi đều cho ra dict rỗng."""
    try:
        return json.loads(STATE_FILE.read_text(encoding='utf-8'))
    except Exception:
        return {}


def write_state(patch: dict) -> dict:
    """Gộp `patch` vào trạng thái cũ, lưu xuống đĩa rồi trả trạng thái mới.

    Ghi đĩa lỗi thì bỏ qua, người gọi vẫn nhận bản đã gộp."""
    merged = {**read_state(), **patch}
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        pass
    return merged


def record_boot_version(current: str) -> dict:
    """Chạy mỗi lần server khởi động.

    Luôn ghi `current` làm last_good_version. Nếu bản đang chạy mới hơn last_good cũ (vừa lên bản)
    thì bản cũ đó thành previous_version, để chế độ cài nào cũng biết lùi về đâu."""
    before = read_state().get('last_good_version')
    patch = {}
    if before and before != current and ver_newer(current, before):
        patch['previous_version'] = before
    patch['last_good_version'] = current
    return write_state(patch)


def update_outcome(health_ok: bool, current: str, old: str, target=None) -> str:
    """Chấm một lần thử bản mới (updater tự hỏi health, ở đây chỉ kết luận nên dễ test).

    - health hỏng: 'need_rollback';
    - health ổn và đã tới bản đích (hoặc mới hơn bản cũ): 'success';
    - health ổn nhưng phiên bản không đổi như mong đợi: 'version_mismatch'."""
    if not health_ok:
        return 'need_rollback'
    running, wanted = ver_tuple(current), ver_tuple(target)
    reached = bool(target) and running is not None and wanted is not None and running >= wanted
    return 'success' if reached or ver_newer(current, old) else 'version_mismatch'
