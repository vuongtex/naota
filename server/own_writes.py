"""Ghi nhận các lần chính server Naota ghi file trong bộ não, để bước team không bị dừng oan.

Bước team có cổng kiểm chụp dấu các file chạy và file cấu hình mã trong thư mục của nó
(team_gate.protect_snapshot); file nào đổi là bước dừng chờ chủ. Nhưng có file do Naota tự ghi:
phần cài engine đặt mục hub vào `<brain>/.agents/mcp_config.json` (Antigravity) và
`<brain>/.grok/config.toml` (Grok), và việc cài đó có thể do một thành viên khác cùng team gây ra
ngay giữa bước. Thay đổi kiểu này không phải của bước.

Mỗi lần server ghi như vậy được bọc bằng `server_write(path)`: chữ ký file trước và sau khi ghi được
lưu thành một cặp "sau trỏ về trước". `settled(path, before, now)` lần ngược các cặp từ chữ ký hiện
tại để biết từ `before` tới giờ có đúng là chỉ server ghi không. Nếu ai khác sửa xen vào, chuỗi bị
đứt: lần ghi kế của server trỏ về chữ ký lạ chứ không về ảnh chụp, và bước vẫn bị dừng. Điều này
cần vì hàm ghi của engine gộp vào file có sẵn (giữ cả mục lạ), nên mục một agent lén thêm vẫn còn
sau lần ghi lại và vẫn phải bị báo."""

from __future__ import annotations

import contextlib
import itertools
import os
import threading

MAX_PATHS = 500
MAX_LINKS = 32

_lock = threading.Lock()
# khoá đường dẫn -> {chữ ký sau khi ghi: chữ ký trước khi ghi}; dict giữ thứ tự cũ tới mới.
_chains: dict = {}


def _path_key(path) -> str:
    """Khoá so sánh được cho một đường dẫn: đã giải symlink và chuẩn hoa thường theo hệ điều hành."""
    text = str(path)
    with contextlib.suppress(Exception):
        text = os.path.normcase(os.path.realpath(text))
    return text


def signature(path) -> tuple | None:
    """Cặp (size, mtime_ns) giống ảnh chụp của team_gate.protect_snapshot, None khi không có file."""
    info = None
    with contextlib.suppress(OSError):
        info = os.stat(str(path))
    return None if info is None else (info.st_size, info.st_mtime_ns)


def _trim(mapping: dict, limit: int) -> None:
    """Bỏ các mục chèn sớm nhất cho tới khi còn `limit` mục."""
    surplus = len(mapping) - limit
    if surplus > 0:
        for stale in list(itertools.islice(mapping, surplus)):
            del mapping[stale]


def record(path, before: tuple | None, after: tuple | None) -> None:
    """Lưu một lần server ghi `path` từ chữ ký `before` sang `after`."""
    if after != before:
        key = _path_key(path)
        with _lock:
            chain = _chains.pop(key, None) or {}
            chain[after] = before
            _trim(chain, MAX_LINKS)
            # cắm lại ở cuối dict: đường dẫn nào lâu không được ghi thì bị cắt trước
            _chains[key] = chain
            _trim(_chains, MAX_PATHS)


@contextlib.contextmanager
def server_write(path):
    """Bọc một lần server tự ghi hoặc xoá `path`."""
    prior = signature(path)
    try:
        yield
    finally:
        record(path, prior, signature(path))


def _earlier_signatures(history: dict, newest) -> list:
    """Các chữ ký trước `newest`, lần ngược theo từng cặp; dừng khi hết cặp hoặc gặp vòng."""
    trail = []
    visited: set = set()
    cursor = newest
    while cursor in history and cursor not in visited:
        visited.add(cursor)
        cursor = history[cursor]
        trail.append(cursor)
    return trail


def settled(path, before: tuple | None, now: tuple | None) -> bool:
    """True khi mọi thay đổi từ `before` tới `now` đều do server ghi."""
    return before == now or _reached_by_server(path, before, now)


def _reached_by_server(path, before, now) -> bool:
    """Lần ngược sổ ghi của `path` từ `now` xem có gặp `before` không."""
    with _lock:
        chain = dict(_chains.get(_path_key(path)) or {})
    return before in _earlier_signatures(chain, now)


def clear() -> None:
    """Xoá sạch sổ ghi; chỉ test dùng."""
    with _lock:
        _chains.clear()
