"""Biết chủ đang đọc chat nào ngay lúc này, dù ở thiết bị nào.

Chủ phàn nàn: "câu trả lời nào cũng làm điện thoại rung trong khi anh đang đọc nó trên máy tính;
vừa nói vừa chat thì rung liên tục". Bộ lọc im lặng trong dashboard/sw.js chỉ nhìn được tab của
chính thiết bị đó, nên chiếc điện thoại không mở Naota vẫn hiện mọi thông báo "Naota đã trả lời"
cho chat mà máy tính đang mở sẵn.

Cách sửa: mỗi tab dashboard gửi về đây chat nó đang hiện và chủ có đang ngồi trước nó không (tab
đang hiện, cửa sổ đang focus hoặc vừa được chạm trong hai phút; xem dashboard/push.js). Push về một
chat (`quiet_if_visible` kèm `session_id`, webpush.gui_het) bị bỏ ở MỌI thiết bị nếu có báo cáo còn
mới cho biết chat đó đang được đọc.

Mọi thứ chỉ nằm trong bộ nhớ, không ghi file: server khởi động lại thì quên các tab, tệ nhất là câu
trả lời kế tiếp rung một lần. Báo cáo còn hiệu lực `FRESH_S` giây; tab gửi nhịp đều khi đang dùng và
báo "không hoạt động" ngay khi bị ẩn, nên điện thoại trong túi cùng lắm rung lại sau khoảng đó."""

from __future__ import annotations

import heapq
import threading
import time

# tab gửi nhịp 30 giây một lần khi đang dùng; trễ quá hai nhịp thì không tính nữa
FRESH_S = 75
# giới hạn số tab giữ trong bảng, để một loạt id giả không làm bộ nhớ phình ra
MAX_TABS = 200
SEEN_KEEP = 500

_guard = threading.Lock()
# id tab -> {"sid": id chat, "active": bool, "ts": thời điểm báo}
_TABS: dict = {}
# id chat -> lần gần nhất có tab cho chủ xem chat đó (push_policy dùng để biết push đã được đọc)
_last_seen: dict = {}


def _evict_oldest(table: dict, limit: int, age_of) -> None:
    """Xoá các mục có `age_of` nhỏ nhất cho tới khi bảng chỉ còn `limit` mục."""
    surplus = len(table) - limit
    if surplus <= 0:
        return
    for victim in heapq.nsmallest(surplus, table, key=age_of):
        table.pop(victim)


def _prune_tabs(moment: float) -> None:
    """Bỏ tab đã quá hạn, rồi giữ bảng tab trong giới hạn MAX_TABS."""
    expired = [tab_id for tab_id, info in _TABS.items() if moment - info['ts'] > FRESH_S]
    for tab_id in expired:
        _TABS.pop(tab_id)
    _evict_oldest(_TABS, MAX_TABS, lambda tab_id: _TABS[tab_id]['ts'])


def _clock(now) -> float:
    """Giờ được truyền vào (trong test) hoặc giờ hiện tại."""
    if now is not None:
        return now
    return time.time()


def report(tab: str, session_id: str, active: bool, now: float = None) -> bool:
    """Ghi nhận một tab đang hiện chat nào và chủ có đang ở trước nó. Id tab rỗng thì trả False."""
    tab_id = str(tab or '').strip()[:64]
    if not tab_id:
        return False
    moment = _clock(now)
    chat = str(session_id or '')[:128]
    with _guard:
        _TABS[tab_id] = {'sid': chat, 'active': bool(active), 'ts': moment}
        if session_id and active:
            _last_seen[str(session_id)[:128]] = moment
            _evict_oldest(_last_seen, SEEN_KEEP, _last_seen.get)
        _prune_tabs(moment)
    return True


def watching(session_id: str, now: float = None) -> bool:
    """Có tab nào, ở thiết bị nào, đang hiện chat này với chủ ngồi trước nó không."""
    chat = str(session_id or '')
    if not chat:
        return False
    moment = _clock(now)
    with _guard:
        hits = [
            info
            for info in _TABS.values()
            if info['active'] and info['sid'] == chat and moment - info['ts'] <= FRESH_S
        ]
    return bool(hits)


def seen_after(session_id: str, ts: float) -> bool:
    """Có tab nào đã cho chủ xem chat này sau mốc `ts` không (tính trong lần chạy server này)."""
    with _guard:
        latest = _last_seen.get(str(session_id or ''), 0)
    return float(latest) > float(ts or 0)


def reset() -> None:
    """Xoá mọi ghi nhận về tab; dùng trong test."""
    with _guard:
        _last_seen.clear()
        _TABS.clear()
