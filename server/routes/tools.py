"""Đường HTTP của mục "công cụ tuỳ chọn" trên trang Công cụ.

Công cụ tuỳ chọn là thứ Naota biết dùng nhưng không nằm sẵn trong bản cài: hiện là trình duyệt
để Naota tự thử giao diện, và tai nghe offline. Vì sao tách riêng thay vì đóng vào ảnh thì đọc ở
`server/optional_tools.py`.

Luật xác thực giống trang Gói (`routes/packs.py`). Cài công cụ nghĩa là tải chương trình lạ về
máy chủ rồi chạy, nên chỉ phiên đăng nhập bằng trình duyệt mới được gọi; API token bị từ chối."""

import asyncio
import sys
import threading
from collections.abc import Callable
from typing import NamedTuple

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import localefmt
import optional_tools

router = APIRouter()

# Server vừa lên thì đợi chừng này giây rồi mới tải trình duyệt, cho khởi động khỏi bị nghẽn.
_STARTUP_DOWNLOAD_WAIT_S = 60


class ToolsDeps(NamedTuple):
    """Hai thứ main.py đưa vào: hàm kiểm phiên trình duyệt và hàm bảo hub đọc lại công cụ."""

    co_phien: Callable[[Request], bool]
    lam_moi_hub: Callable[[], None]


_DEPS: ToolsDeps | None = None
# Task tải lúc khởi động phải có chỗ giữ, không thì bộ gom rác có thể huỷ nó giữa chừng.
_startup_jobs: set = set()


def _sign_in_required() -> JSONResponse:
    body = {'ok': False, 'error': localefmt.chu('cần đăng nhập', 'sign-in required')}
    return JSONResponse(body, status_code=401)


def _reply(outcome: dict):
    """Trả nguyên kết quả của optional_tools khi thành công, còn lỗi thì gói kèm mã 400."""
    return outcome if outcome.get('ok') else JSONResponse(outcome, status_code=400)


async def _requested_tool(request: Request) -> str:
    payload = await request.json()
    return str(payload.get('id') or 'browser')


async def _download_browser_later():
    await asyncio.sleep(_STARTUP_DOWNLOAD_WAIT_S)
    return await optional_tools.auto_install_browser(on_ready=_DEPS.lam_moi_hub)


def _log_download(job: asyncio.Task) -> None:
    """Ghi kết quả lần tải tự động vào stderr khi task kết thúc.

    Lỗi chỉ được ghi lại, không ném tiếp: người dùng vẫn cài tay được ở trang Công cụ. Task bị
    huỷ (server tắt giữa lúc chờ) thì im lặng."""
    _startup_jobs.discard(job)
    if job.cancelled():
        return
    failure = job.exception()
    if isinstance(failure, Exception):
        report = f'error: {type(failure).__name__}: {failure}'
    elif failure is None:
        report = job.result()
    else:
        return
    print(f'[cong-cu] automatic browser download: {report}', file=sys.stderr)


def _start_library_cleanup() -> None:
    # Bản cũ có model ChatGPT Web để lại thư viện playwright hàng trăm MB, toàn file nhỏ. Xoá chúng
    # tốn vài giây nên giao cho một thread nền, server khởi động không phải đợi.
    threading.Thread(
        target=optional_tools.don_thu_vien_cu, daemon=True, name='naota-don-pylibs'
    ).start()


def register(app, deps: ToolsDeps):
    global _DEPS
    _DEPS = deps
    _start_library_cleanup()

    @app.on_event('startup')
    async def _queue_browser_download():
        """Máy nào chưa có trình duyệt thì tự tải một bản ở nền, người dùng không phải bấm.

        Gắn vào lúc app khởi động chứ không chạy ngay trong `register()`, vì test có import main.py
        mà không bật app, và test thì tuyệt đối không được tải trình duyệt thật."""
        job = asyncio.create_task(_download_browser_later())
        _startup_jobs.add(job)
        job.add_done_callback(_log_download)

    @router.get('/tools/optional')
    async def tools_list(request: Request):
        if _DEPS.co_phien(request):
            # Đưa sang thread: phải đo dung lượng các thư mục đã cài (tai offline gần 1 GB), mà
            # lúc đang cài thì trang gọi lại đường này 2 giây một lần.
            tools = await asyncio.to_thread(optional_tools.danh_sach)
            return {'ok': True, 'tools': tools}
        return _sign_in_required()

    @router.post('/tools/optional/install')
    async def tools_install(request: Request):
        """Cho việc tải chạy nền rồi trả về ngay.

        Một lần tải cả trăm MB mà bắt kết nối HTTP đợi đến xong thì trình duyệt sẽ tự cắt giữa
        chừng và người dùng tưởng là lỗi. Tiến độ được lấy bằng cách gọi lại GET /tools/optional."""
        if _DEPS.co_phien(request):
            started = optional_tools.bat_dau_cai(await _requested_tool(request))
            return _reply(started)
        return _sign_in_required()

    @router.post('/tools/optional/remove')
    async def tools_remove(request: Request):
        if not _DEPS.co_phien(request):
            return _sign_in_required()
        outcome = optional_tools.go(await _requested_tool(request))
        if outcome.get('ok'):
            # Bỏ công cụ rồi thì hub phải đọc lại danh sách, kẻo còn trỏ tới thứ đã mất.
            _DEPS.lam_moi_hub()
        return _reply(outcome)

    app.include_router(router)
    return router
