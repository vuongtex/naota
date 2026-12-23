"""The CLI's only door to a Naota server: plain HTTP plus one SSE stream.

Nothing here prints. A failure comes back as NaotaError carrying a sentence a person can act on;
render.py decides how it looks.
"""

import json

import httpx

# Seconds. Lookups (version, lists, files) are quick; a chat turn is not: an agentic turn can
# read files and run several tools before it says anything, and dropping it after a minute
# throws that work away and leaves the user thinking Naota never answered.
LOOKUP_WAIT = 30
TURN_WAIT = 900.0

_NO_ADDRESS = (
    "Chưa biết Naota của bạn ở đâu.\n"
    "Chạy:  naota login <địa-chỉ>      ví dụ: naota login https://naota.example.com\n"
    "Hoặc đặt biến môi trường NAOTA_URL."
)

# What the server meant by each refusal, in the user's words.
_REFUSED = {
    401: (
        "Máy chủ từ chối: token thiếu hoặc đã bị thu hồi.\n"
        "Tạo token mới ở dashboard (Tích hợp, tab Token API) rồi chạy lại `naota login`."
    ),
    403: "Máy chủ từ chối: token này không có quyền cho lệnh đó.",
    429: (
        "Máy chủ tạm khoá vì có quá nhiều lần thử token sai từ máy này. "
        "Chờ ít phút rồi thử lại."
    ),
}


class NaotaError(Exception):
    """A failure we understood, already worded for the person at the keyboard."""


class Client:
    """One Naota server: its base address and, when it asks for one, a bearer token."""

    def __init__(self, url: str, token: str = "", timeout: float = TURN_WAIT):
        base = (url or "").rstrip("/")
        if not base:
            raise NaotaError(_NO_ADDRESS)
        self.url = base
        self.token = token or ""
        self.timeout = timeout

    # ---------------------------------------------------------------- plumbing

    def _request_headers(self) -> dict:
        found = {"User-Agent": "naota-cli"}
        if self.token:
            found["Authorization"] = f"Bearer {self.token}"
        return found

    def _raise_for(self, response) -> None:
        status = response.status_code
        if status < 400:
            return
        if status in _REFUSED:
            raise NaotaError(_REFUSED[status])
        raise NaotaError(f"Máy chủ trả lỗi {status}: {response.text[:300]}")

    def _unreachable(self, exc) -> NaotaError:
        return NaotaError(
            f"Không kết nối được tới {self.url}.\n"
            f"Chi tiết: {exc.__class__.__name__}: {exc}\n"
            "Kiểm tra: Naota có đang chạy không, địa chỉ có đúng không, "
            "và máy này có ra được tới đó không."
        )

    def _json_call(self, method: str, path: str, wait, **payload):
        try:
            with httpx.Client(timeout=wait) as http:
                response = http.request(
                    method, self.url + path, headers=self._request_headers(), **payload
                )
        except httpx.RequestError as exc:
            raise self._unreachable(exc) from exc
        self._raise_for(response)
        return response.json()

    # ---------------------------------------------------------------- calls

    def get(self, path: str, params=None):
        return self._json_call("GET", path, LOOKUP_WAIT, params=params or {})

    def post(self, path: str, data=None, timeout=None):
        return self._json_call("POST", path, timeout or self.timeout, data=data or {})

    def sse(self, path: str, data=None):
        """POST, then yield every JSON object the server streams back as `data:` lines."""
        target = self.url + path
        try:
            with httpx.Client(timeout=self.timeout) as http:
                with http.stream(
                    "POST", target, data=data or {}, headers=self._request_headers()
                ) as response:
                    if response.status_code >= 400:
                        response.read()
                        self._raise_for(response)
                    yield from _events(response.iter_lines())
        except httpx.RequestError as exc:
            raise self._unreachable(exc) from exc


def _events(lines):
    """JSON objects out of SSE lines. A line that does not decode is dropped and the stream goes
    on: one damaged packet is no reason to lose the rest of the answer."""
    for raw in lines:
        text = (raw or "").strip()
        if text[:5] != "data:":
            continue
        try:
            event = json.loads(text[5:])
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event
