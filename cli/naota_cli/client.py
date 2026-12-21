"""HTTP calls to the Naota server. Knows nothing about how anything is shown."""

import json

import httpx

# Short requests (version, lists) get a short wait; chat turns use the client's long timeout.
_QUICK_TIMEOUT = 30


class LoiNaota(Exception):
    """An error we understand, worded for a person instead of a stack trace."""


class Client:
    def __init__(self, url: str, token: str = "", timeout: float = 900.0):
        if not url:
            raise LoiNaota(
                "Chưa biết Naota của bạn ở đâu.\n"
                "Chạy:  naota login <địa-chỉ>      ví dụ: naota login https://naota.example.com\n"
                "Hoặc đặt biến môi trường NAOTA_URL."
            )
        self.url = url.rstrip("/")
        self.token = token or ""
        # 900 seconds on purpose: an agentic turn may read files and call several tools before it
        # answers. Cutting it off at the first minute throws all that work away, and the user is
        # left wondering why "Naota does not answer".
        self.timeout = timeout

    def _headers(self) -> dict:
        headers = {"User-Agent": "naota-cli"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        return headers

    def _kiem(self, r):
        code = r.status_code
        if code == 401:
            raise LoiNaota(
                "Máy chủ từ chối: token thiếu hoặc đã bị thu hồi.\n"
                "Tạo token mới ở dashboard (Tích hợp > Token API) rồi chạy lại `naota login`."
            )
        if code == 403:
            raise LoiNaota("Máy chủ từ chối: token này không có quyền cho lệnh đó.")
        if code == 429:
            raise LoiNaota(
                "Máy chủ tạm khoá vì có quá nhiều lần thử token sai từ máy này. "
                "Chờ ít phút rồi thử lại."
            )
        if code >= 400:
            raise LoiNaota(f"Máy chủ trả lỗi {code}: {r.text[:300]}")
        return r

    def _send(self, method: str, path: str, timeout, **kwargs):
        try:
            with httpx.Client(timeout=timeout) as http:
                reply = getattr(http, method)(self.url + path, headers=self._headers(), **kwargs)
        except httpx.RequestError as e:
            raise LoiNaota(self._loi_mang(e))
        return self._kiem(reply).json()

    def get(self, path: str, params: dict = None):
        return self._send("get", path, _QUICK_TIMEOUT, params=params or {})

    def post(self, path: str, data: dict = None, timeout: float = None):
        return self._send("post", path, timeout or self.timeout, data=data or {})

    @staticmethod
    def _packets(lines):
        """Decoded `data:` packets. A broken packet is SKIPPED instead of breaking the stream: one
        bad line midway is not worth losing the answer still on its way."""
        for line in lines:
            line = (line or "").strip()
            if not line.startswith("data:"):
                continue
            try:
                yield json.loads(line[5:].strip())
            except json.JSONDecodeError:
                continue

    def sse(self, path: str, data: dict = None):
        """Read an SSE stream and yield each decoded packet."""
        try:
            with httpx.Client(timeout=self.timeout) as http:
                request = http.stream(
                    "POST", self.url + path, data=data or {}, headers=self._headers()
                )
                with request as reply:
                    if reply.status_code >= 400:
                        reply.read()
                        self._kiem(reply)
                    yield from self._packets(reply.iter_lines())
        except httpx.RequestError as e:
            raise LoiNaota(self._loi_mang(e))

    def _loi_mang(self, e) -> str:
        return (
            f"Không kết nối được tới {self.url}.\n"
            f"Chi tiết: {type(e).__name__}: {e}\n"
            "Kiểm tra: Naota có đang chạy không, địa chỉ có đúng không, "
            "và máy này có ra được tới đó không."
        )
