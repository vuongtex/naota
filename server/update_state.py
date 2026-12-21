"""Các hàm thuần cho việc cập nhật: so phiên bản, đọc và ghi update_state.json, quyết định có cần
lùi bản không. Không phụ thuộc FastAPI hay main, nên main.py và updater.py đều import được."""

import contextlib
import json
import re

from config import STATE_DIR

STATE_FILE = STATE_DIR / 'update_state.json'
_PART_SPLIT = re.compile(r'[.\-]')


def ver_tuple(s):
    """Đổi 'v1.2.3' thành (1, 2, 3). Phần thiếu coi là 0; chuỗi không đọc được thì trả None."""
    parsed = None
    with contextlib.suppress(Exception):
        text = (s or '').strip().lstrip('vV')
        head = _PART_SPLIT.split(text)[:3]
        parsed = [int(chunk) for chunk in head if chunk.isdigit()]
    return None if parsed is None else tuple(parsed + [0] * (3 - len(parsed)))


def ver_newer(latest, cur) -> bool:
    """`latest` có mới hơn hẳn `cur` theo semver không. Chuỗi lạ thì trả False, để máy chạy bản
    đi trước hay ghi phiên bản lệch kiểu không bị báo có bản mới."""
    pair = (ver_tuple(latest), ver_tuple(cur))
    return None not in pair and pair[0] > pair[1]


def read_state() -> dict:
    """Nội dung update_state.json; file chưa có hoặc hỏng thì trả dict rỗng."""
    # file chưa có thì read_text báo lỗi, cũng rơi vào nhánh trả dict rỗng như file hỏng
    loaded = {}
    with contextlib.suppress(Exception):
        loaded = json.loads(STATE_FILE.read_text(encoding='utf-8'))
    return loaded


def write_state(patch: dict) -> dict:
    """Ghi đè các khoá trong `patch` lên trạng thái hiện có, lưu lại và trả trạng thái mới. Lỗi ghi
    đĩa bị bỏ qua, trạng thái vẫn được trả về."""
    combined = {**read_state(), **patch}
    with contextlib.suppress(Exception):
        body = json.dumps(combined, ensure_ascii=False, indent=2)
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(body, encoding='utf-8')
    return combined


def record_boot_version(current: str) -> dict:
    """Gọi mỗi lần khởi động để giữ last_good_version và previous_version, nhờ đó chế độ nào cũng
    biết lùi về bản nào. Khi vừa lên một bản mới hơn, previous_version là last_good cũ."""
    last_good = read_state().get('last_good_version')
    upgraded = bool(last_good) and last_good != current and ver_newer(current, last_good)
    changes = {}
    if upgraded:
        changes['previous_version'] = last_good
    changes['last_good_version'] = current
    return write_state(changes)


def update_outcome(health_ok: bool, current: str, old: str, target=None) -> str:
    """Kết luận sau khi thử chạy bản mới; để riêng cho dễ test (việc hỏi health do updater làm)."""
    if health_ok:
        now_running = ver_tuple(current)
        goal = ver_tuple(target)
        hit_goal = bool(target and now_running and goal and now_running >= goal)
        if hit_goal or ver_newer(current, old):
            return 'success'
        return 'version_mismatch'
    return 'need_rollback'
