"""Tắt nén WebSocket, dù uvicorn được khởi động theo đường nào.

Lý do. Safari cứ vài phút lại làm rớt socket trực tiếp của dashboard, trong khi Chrome mở cùng máy
chủ cùng lúc vẫn giữ được. Mặc định uvicorn đồng ý permessage-deflate, và Safari xử lý phần này sai
với một số tin đã nén: trình duyệt đóng socket kèm lỗi giao thức (diễn đàn nhà phát triển của Apple,
chủ đề 744018 và 706961). Đúng tin gây lỗi lại được gửi mỗi lần nối lại (ảnh chụp `hello`, đoạn
stream tiếp theo), nên trang cứ quay lại đúng chỗ hỏng. Bỏ nén thì khung tin là chữ thường, trình
duyệt nào cũng đọc được.

Cách làm. Có nhiều cách chạy uvicorn: image Docker (CLI `python -m uvicorn`), unit systemd, dòng
nohup trong install.sh và update.sh, launchd, và `python main.py`. Bản cập nhật không sửa các unit
đã có trên máy người dùng, nên chỉ thêm cờ dòng lệnh là không đủ. uvicorn đọc
`config.ws_per_message_deflate` mỗi khi dựng một kết nối WebSocket, và main.py luôn được import
trước kết nối đầu tiên. Vì vậy `disable_deflate()` (gọi khi import main.py) đặt lên lớp Config một
thuộc tính chỉ đọc luôn bằng False: data descriptor trên lớp được ưu tiên hơn giá trị mà __init__
của uvicorn đã cất trong instance. Đổi lại chỉ tốn thêm băng thông, mà khung chat vốn là các đoạn
chữ nhỏ.

Đặt `NAOTA_WS_DEFLATE=1` để giữ nén của uvicorn (cho nơi cần nén và không có ai dùng Safari).

Module này không tự import uvicorn, vì việc đó tốn chừng 40 ms mỗi lần khởi động, trên một phép đo
đã sát trần. Mọi đường khởi động trừ `python main.py` đều nạp uvicorn trước main, nên bản vá có tác
dụng ngay. Trường hợp còn lại dùng một import hook chạy đúng một lần: vá ngay khi `uvicorn.config`
được nạp, trước khi có Config nào được tạo."""

from __future__ import annotations

import importlib.abc
import importlib.machinery
import os
import sys

_TARGET = 'uvicorn.config'
_YES = ('1', 'true', 'yes', 'on')


def wanted() -> bool:
    """Người vận hành có yêu cầu giữ nén WebSocket không."""
    raw = os.environ.get('NAOTA_WS_DEFLATE', '')
    return str(raw).strip().lower() in _YES


def _ignore_write(self, value) -> None:
    """Bỏ qua mọi lần uvicorn gán giá trị mới."""


def _patch(config_module) -> None:
    """Đặt ws_per_message_deflate của lớp Config thành thuộc tính luôn trả False."""
    config_module.Config.ws_per_message_deflate = property(lambda self: False, _ignore_write)


class _ConfigImportHook(importlib.abc.MetaPathFinder):
    """Chờ `uvicorn.config` được nạp, vá nó ngay khi chạy xong, rồi tự rút khỏi sys.meta_path."""

    def _wrap(self, loader) -> None:
        run_module = loader.exec_module
        hook = self

        def run_then_patch(fresh):
            run_module(fresh)
            _patch(fresh)
            if hook in sys.meta_path:
                sys.meta_path.remove(hook)

        loader.exec_module = run_then_patch

    def find_spec(self, name, path=None, target=None):
        spec = None
        if name == _TARGET:
            found = importlib.machinery.PathFinder.find_spec(name, path)
            if found is not None and found.loader is not None:
                self._wrap(found.loader)
                spec = found
        return spec


def disable_deflate() -> bool:
    """Làm mọi Config của uvicorn trả ws_per_message_deflate=False. Trả True khi bản vá đã đặt
    (hoặc đã hẹn đặt khi uvicorn được nạp), False khi người vận hành muốn giữ nén."""
    keep_compression = wanted()
    if not keep_compression:
        _arm()
    return not keep_compression


def _arm() -> None:
    """Vá ngay nếu uvicorn.config đã nạp, không thì cài import hook (chỉ một cái)."""
    module = sys.modules.get(_TARGET)
    if module is not None:
        _patch(module)
        return
    hooked = [entry for entry in sys.meta_path if isinstance(entry, _ConfigImportHook)]
    if not hooked:
        sys.meta_path.insert(0, _ConfigImportHook())
