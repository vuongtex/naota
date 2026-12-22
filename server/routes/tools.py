"""Các đường HTTP cho phần "công cụ tuỳ chọn" ở trang Công cụ.

Công cụ tuỳ chọn là những thứ Naota biết dùng nhưng không cài sẵn trong bản phát hành: hiện có
trình duyệt (để Naota tự bấm thử giao diện) và tai nghe offline. Lý do để chúng ngoài ảnh cài đặt
nằm ở `server/optional_tools.py`.

Quyền gọi giống trang Gói (`routes/packs.py`): cài một công cụ là tải chương trình về máy chủ rồi
chạy nó, nên chỉ phiên đăng nhập bằng trình duyệt được phép; gọi bằng API token sẽ bị từ chối."""

import asyncio, sys, threading  # noqa: E401
from collections.abc import Callable
from typing import NamedTuple

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import localefmt, optional_tools  # noqa: E401

router = APIRouter()

# Server vừa lên thì chờ ngần này giây rồi mới tự tải trình duyệt, cho khởi động nhẹ.
_STARTUP_DOWNLOAD_WAIT_S = 60


class ToolsDeps(NamedTuple):
    """Những gì main.py giao cho module này."""

    co_phien: Callable[[Request], bool]  # yêu cầu có đi kèm phiên đăng nhập trình duyệt không
    lam_moi_hub: Callable[[], None]  # bảo hub nạp lại danh sách công cụ


_DEPS: ToolsDeps | None = None
# Chỗ giữ tham chiếu tới task tải lúc khởi động; thiếu nó, bộ gom rác có thể xoá task giữa chừng.
_startup_jobs: set = set()


def _need_sign_in() -> JSONResponse:
    message = localefmt.chu('cần đăng nhập', 'sign-in required')
    return JSONResponse({'ok': False, 'error': message}, status_code=401)


def _as_reply(outcome: dict):
    """Kết quả tốt thì trả thẳng; kết quả lỗi thì kèm mã 400."""
    if outcome.get('ok'):
        return outcome
    return JSONResponse(outcome, status_code=400)


async def _tool_id(request: Request) -> str:
    body = await request.json()
    return str(body.get('id') or 'browser')


async def _delayed_browser_download():
    await asyncio.sleep(_STARTUP_DOWNLOAD_WAIT_S)
    return await optional_tools.auto_install_browser(on_ready=_DEPS.lam_moi_hub)


def _describe(job: asyncio.Task):
    """Câu ghi log cho task tải đã xong, hoặc None khi không có gì để ghi (bị huỷ, lỗi lạ)."""
    if job.cancelled():
        return None
    error = job.exception()
    if error is None:
        return job.result()
    if isinstance(error, Exception):
        return f'error: {type(error).__name__}: {error}'
    return None


def _after_download(job: asyncio.Task) -> None:
    """Chạy khi task tải tự động kết thúc: bỏ chỗ giữ, rồi ghi kết quả ra stderr.

    Lỗi chỉ được ghi, không ném tiếp, vì người dùng vẫn cài tay được ở trang Công cụ. Task bị huỷ
    (server tắt khi đang chờ) thì không ghi gì."""
    _startup_jobs.discard(job)
    line = _describe(job)
    if line is not None:
        print(f'[cong-cu] automatic browser download: {line}', file=sys.stderr)


def _clean_old_libraries_in_background() -> None:
    # Bản cũ có model ChatGPT Web để lại thư viện playwright cả trăm MB gồm toàn file nhỏ. Xoá mất
    # vài giây, nên giao cho thread nền để server khởi động không phải chờ.
    worker = threading.Thread(
        target=optional_tools.don_thu_vien_cu, daemon=True, name='naota-don-pylibs'
    )
    worker.start()


def register(app, deps: ToolsDeps):
    global _DEPS
    _DEPS = deps
    _clean_old_libraries_in_background()

    @app.on_event('startup')
    async def _queue_browser_download():
        """Máy chưa có trình duyệt thì tự tải một bản ở nền, người dùng không cần bấm gì.

        Việc này gắn vào sự kiện khởi động chứ không chạy thẳng trong `register()`: test có import
        main.py mà không bật app, và test thì không bao giờ được tải trình duyệt thật."""
        job = asyncio.create_task(_delayed_browser_download())
        _startup_jobs.add(job)
        job.add_done_callback(_after_download)

    @router.get('/tools/optional')
    async def tools_list(request: Request):
        if not _DEPS.co_phien(request):
            return _need_sign_in()
        # Chạy ở thread riêng: phải đo dung lượng các thư mục đã cài (tai offline gần 1 GB), và
        # trong lúc cài trang web gọi lại đường này 2 giây một lần.
        return {'ok': True, 'tools': await asyncio.to_thread(optional_tools.danh_sach)}

    @router.post('/tools/optional/install')
    async def tools_install(request: Request):
        """Khởi động việc tải ở nền rồi trả về ngay.

        Bắt kết nối HTTP chờ một lần tải cả trăm MB thì trình duyệt sẽ tự ngắt giữa chừng, người
        dùng lại tưởng hỏng. Muốn biết tiến độ thì gọi lại GET /tools/optional."""
        if not _DEPS.co_phien(request):
            return _need_sign_in()
        return _as_reply(optional_tools.bat_dau_cai(await _tool_id(request)))

    @router.post('/tools/optional/remove')
    async def tools_remove(request: Request):
        if not _DEPS.co_phien(request):
            return _need_sign_in()
        outcome = optional_tools.go(await _tool_id(request))
        if outcome.get('ok'):
            # Công cụ đã gỡ thì hub phải nạp lại, kẻo còn trỏ tới thứ không còn nữa.
            _DEPS.lam_moi_hub()
        return _as_reply(outcome)

    app.include_router(router)
    return router
