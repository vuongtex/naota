"""Turn what the owner pasted into a credential that works, when they press Connect.

One public call, run_exchange(). It stores nothing, logs nothing and keeps no state
between calls; the caller saves exactly the fields it gets back.
"""
from __future__ import annotations

import copy
import hashlib
import threading
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Mapping

APP_PASSWORD_LENGTH = 16  # Google's own format
ANDROID_ID_HEX_DIGITS = 16  # gpsoauth wants a 16 hex digit device id
DEADLINE_SECONDS = 20.0  # the owner is watching a spinner; see quyet-dinh.md
APP_PASSWORD_URL = "https://myaccount.google.com/apppasswords"
OAUTH_TOKEN_URL = "https://accounts.google.com/EmbeddedSetup"
APIFY_CHECK_URL = "https://api.apify.com/v2/users/me"
APIFY_TOKEN_URL = "https://console.apify.com/settings/integrations"

Pick = Callable[[str, str], str]  # pick(vi, en) -> the sentence for the owner's UI language
Outcome = "tuple[Any, str]"  # (value for the output field, error sentence or "")

# Old releases of this pack declare no exchange but still need their token checked.
LEGACY_EXCHANGES: Mapping[str, Mapping[str, Any]] = MappingProxyType({
    "facebook-monitor": MappingProxyType({
        "handler": "apify_verify_token", "inputs": ("apify_token",),
        "output": "apify_token", "drop": (), "skip_if_output": False,
    }),
})


@dataclass(frozen=True)
class ExchangeContext:
    """All a handler may see: only the fields its template names as inputs."""

    inputs: Mapping[str, Any]
    existing: Any  # current output value, given only to a verify step
    pick: Pick
    load_gpsoauth: Callable[[], Any]
    http_get: Callable[[str, Mapping[str, str], float], int]
    timeout: float


def is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _import_gpsoauth() -> Any:
    import gpsoauth  # only a Keep exchange needs it; other handlers run without it

    return gpsoauth


def _httpx_get(url: str, headers: Mapping[str, str], timeout: float) -> int:
    import httpx  # ships its own CA bundle, unlike urllib on a python.org macOS build

    return httpx.get(url, headers=dict(headers), timeout=timeout).status_code


def _network_error(pick: Pick, exc: BaseException) -> str:
    kind = type(exc).__name__  # the class name only: the message could carry a key
    return pick(
        f"Không gọi được ra mạng ({kind}). Kiểm tra mạng của máy đang chạy Naota rồi bấm Kết nối lại.",
        f"Could not reach the internet ({kind}). Check the network of the machine running Naota, "
        "then press Connect again.",
    )


def _safe_code(code: Any, typed: tuple) -> str:
    """Google's error code, or "" when it could be echoing what the owner typed."""
    code = _text(code).strip()
    plain = code.replace("_", "").isalnum()
    return code if plain and not any(t and t in code for t in typed) else ""


def _google_refusal(pick: Pick, code: str, via_oauth: bool) -> str:
    shown = code or pick("không rõ mã", "no error code")
    if code in ("NeedsBrowser", "DeviceManagementRequiredOrSyncDisabled"):
        return pick(
            f"Google muốn bạn xác nhận trên trình duyệt trước ({shown}). Mở trình duyệt, đăng nhập "
            "tài khoản Google này một lần, bấm xác nhận cảnh báo bảo mật nếu có, rồi quay lại bấm Kết nối.",
            f"Google wants a confirmation in a browser first ({shown}). Open a browser, sign in to this "
            "Google account once, confirm the security warning if one shows, then press Connect again.",
        )
    if code == "NotAvailable":
        return pick(
            "Tài khoản Google này chưa bật xác minh 2 bước nên chưa dùng được App Password "
            "(mật khẩu ứng dụng). Bật xác minh 2 bước trong phần Bảo mật của tài khoản Google, tạo App Password ở "
            f"{APP_PASSWORD_URL} rồi thử lại.",
            "This Google account has no 2-Step Verification yet, so an App Password does not work. Turn it "
            f"on under Security in the Google account, create an App Password at {APP_PASSWORD_URL}, "
            "then try again.",
        )
    if via_oauth:
        return pick(
            f"Google từ chối oauth_token này ({shown}). Khoá này chỉ dùng được một lần và hết hạn rất "
            f"nhanh: mở tab ẩn danh, vào {OAUTH_TOKEN_URL} lấy oauth_token mới, dán vào rồi bấm Kết nối ngay.",
            f"Google rejected this oauth_token ({shown}). It works once and expires fast: open a private "
            f"tab, get a new oauth_token at {OAUTH_TOKEN_URL}, paste it and press Connect right away.",
        )
    if code == "BadAuthentication":
        return pick(
            "Google không cho đăng nhập (BadAuthentication). Thử lần lượt: (1) xem lại email đã gõ đúng chưa; "
            f"(2) tạo App Password (mật khẩu ứng dụng) mới ở {APP_PASSWORD_URL} rồi dán lại; (3) App Password "
            f"đúng vẫn có thể bị từ chối: lấy oauth_token ở {OAUTH_TOKEN_URL} rồi dán vào ô oauth_token; "
            "(4) Naota chạy trên máy chủ thuê (VPS) thì Google có thể chặn cả hai cách trên: lấy master token "
            "ở máy cá nhân rồi dán thẳng vào ô master token trên form này.",
            "Google refused the sign-in (BadAuthentication). Try in order: (1) check the email for typos; "
            f"(2) create a new App Password at {APP_PASSWORD_URL} and paste it again; (3) even a correct App "
            f"Password can be refused: get an oauth_token at {OAUTH_TOKEN_URL} and paste it into the "
            "oauth_token field; (4) if Naota runs on a rented server (VPS), Google may block both ways above: "
            "get a master token on your own computer and paste it straight into the master token field on this form.",
        )
    return pick(
        f"Google trả lỗi ({shown}). Có ba cách thử tiếp: tạo App Password (mật khẩu ứng dụng) mới ở "
        f"{APP_PASSWORD_URL}; lấy oauth_token ở {OAUTH_TOKEN_URL} rồi dán vào ô oauth_token; hoặc lấy "
        "master token ở máy cá nhân rồi dán thẳng vào ô master token trên form này.",
        f"Google answered with an error ({shown}). Three things to try: create a new App Password at "
        f"{APP_PASSWORD_URL}; get an oauth_token at {OAUTH_TOKEN_URL} and paste it into the oauth_token "
        "field; or get a master token on your own computer and paste it straight into the master token "
        "field on this form.",
    )


def google_master_token(ctx: ExchangeContext) -> Outcome:
    """Trade an app password or a one-time oauth_token for a Google Keep master token."""
    pick = ctx.pick
    email = _text(ctx.inputs.get("google_email")).strip()
    oauth = _text(ctx.inputs.get("oauth_token")).strip()
    # Google shows the app password in groups of four; people paste the spaces too.
    password = "".join(_text(ctx.inputs.get("app_password")).split())
    if not email:
        return None, pick(
            "Cần email của tài khoản Google có ghi chú Keep. Điền email rồi bấm Kết nối.",
            "The email of the Google account that holds the Keep notes is needed. Fill it in, then "
            "press Connect.",
        )
    if not oauth and not password:
        return None, pick(
            f"Cần một trong hai: App Password (mật khẩu ứng dụng) {APP_PASSWORD_LENGTH} ký tự, tạo ở "
            f"{APP_PASSWORD_URL}, hoặc oauth_token (lấy ở {OAUTH_TOKEN_URL}). Điền một ô rồi bấm Kết nối.",
            f"One of these is needed: a {APP_PASSWORD_LENGTH}-character App Password (create it at "
            f"{APP_PASSWORD_URL}), or an oauth_token (get it at {OAUTH_TOKEN_URL}). Fill one in, then "
            "press Connect.",
        )
    if not oauth and len(password) != APP_PASSWORD_LENGTH:
        return None, pick(
            f"App Password (mật khẩu ứng dụng) phải có đúng {APP_PASSWORD_LENGTH} ký tự, ô này đang có "
            f"{len(password)} ký tự. Đây không phải mật khẩu Gmail: tạo App Password ở {APP_PASSWORD_URL} rồi dán vào.",
            f"An App Password has exactly {APP_PASSWORD_LENGTH} characters; this field has "
            f"{len(password)}. This is not your Gmail password: create an App Password at "
            f"{APP_PASSWORD_URL} and paste it here.",
        )
    try:
        google = ctx.load_gpsoauth()
    except ImportError:
        return None, pick(
            "Máy chạy Naota chưa có thư viện gpsoauth. Cài bằng lệnh: pip install gpsoauth, khởi động "
            "lại Naota rồi bấm Kết nối.",
            "The machine running Naota lacks the gpsoauth library. Install it with: pip install "
            "gpsoauth, restart Naota, then press Connect.",
        )
    # Derived from the email: stable per account without storing anything.
    device = hashlib.sha256(email.lower().encode("utf-8")).hexdigest()[:ANDROID_ID_HEX_DIGITS]
    try:
        if oauth:  # wins over the password, and never falls back to it
            reply = google.exchange_token(email, oauth, device)
        else:
            reply = google.perform_master_login(email, password, device)
    except Exception as exc:  # whatever the library raises here is a failed call out
        return None, _network_error(pick, exc)
    reply = reply if isinstance(reply, Mapping) else {}
    if not is_blank(reply.get("Token")):
        return reply["Token"], ""
    code = _safe_code(reply.get("Error") or reply.get("error"), (email, oauth, password))
    return None, _google_refusal(pick, code, bool(oauth))


def apify_verify_token(ctx: ExchangeContext) -> Outcome:
    """Check an Apify token against the account endpoint; keep it trimmed when it works."""
    pick = ctx.pick
    # On an edit the form field is empty, so the stored value is the one to check.
    candidates = [*ctx.inputs.values(), ctx.existing]
    token = next((_text(v).strip() for v in candidates if not is_blank(v)), "")
    if not token:
        return None, pick(
            f"Cần khoá Apify. Lấy ở {APIFY_TOKEN_URL} rồi dán vào.",
            f"An Apify token is needed. Get it at {APIFY_TOKEN_URL} and paste it here.",
        )
    try:
        status = ctx.http_get(APIFY_CHECK_URL, {"Authorization": f"Bearer {token}"}, ctx.timeout)
    except Exception as exc:
        return None, _network_error(pick, exc)
    if status == 200:
        return token, ""
    if status in (401, 403):
        return None, pick(
            f"Apify không nhận khoá này (mã {status}). Lấy lại khoá ở {APIFY_TOKEN_URL} rồi dán vào.",
            f"Apify does not accept this token (status {status}). Get the token again at "
            f"{APIFY_TOKEN_URL} and paste it here.",
        )
    return None, pick(
        f"Apify đang trả mã {status} nên chưa kiểm được khoá. Vài phút nữa bấm Kết nối lại.",
        f"Apify answered with status {status}, so the token could not be checked. Press Connect "
        "again in a few minutes.",
    )


# Templates pick a handler by name only; nothing a template says can add one.
BUILTIN_HANDLERS: Mapping[str, Callable[[ExchangeContext], Any]] = MappingProxyType({
    "google_master_token": google_master_token,
    "apify_verify_token": apify_verify_token,
})


def _declared_exchange(template: Any) -> tuple:
    """(exchange spec or None, field declarations by key)."""
    auth = template.get("auth") if isinstance(template, Mapping) else None
    if not isinstance(auth, Mapping):
        return None, {}
    listed = auth.get("fields") if isinstance(auth.get("fields"), (list, tuple)) else ()
    by_key = {f["key"]: f for f in listed if isinstance(f, Mapping) and isinstance(f.get("key"), str)}
    spec = auth.get("exchange")
    if isinstance(spec, Mapping) and spec:
        return spec, by_key
    pack = template.get("id")
    legacy = LEGACY_EXCHANGES.get(pack) if isinstance(pack, str) else None
    if legacy and legacy["output"] in by_key:
        return legacy, by_key
    return None, by_key


def _keys(value: Any) -> list:
    return [k for k in value if isinstance(k, str)] if isinstance(value, (list, tuple)) else []


def _within(seconds: float, work: Callable[[], Any]) -> Any:
    """Run work on a side thread and stop waiting at the deadline (gpsoauth takes no timeout)."""
    box: dict = {}

    def run() -> None:
        try:
            box["value"] = work()
        except Exception as exc:
            box["error"] = exc

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise TimeoutError
    if "error" in box:
        raise box["error"]
    return box["value"]


def run_exchange(
    template: Any,
    fields: Any,
    pick: Pick,
    *,
    handlers: Mapping[str, Callable[[ExchangeContext], Any]] | None = None,
    load_gpsoauth: Callable[[], Any] | None = None,
    http_get: Callable[[str, Mapping[str, str], float], int] | None = None,
    deadline: float = DEADLINE_SECONDS,
) -> tuple:
    """Run the exchange step a service template declares.

    Returns (fields to save, error). The fields are a copy with the `drop` fields removed,
    also on failure. A non-empty error means: save nothing, show the sentence as it is.
    `handlers` adds or replaces handlers by name for this call only.
    """
    form = copy.deepcopy(dict(fields)) if isinstance(fields, Mapping) else {}
    spec, declared = _declared_exchange(template)
    if spec is None:
        return form, ""
    drop = _keys(spec.get("drop"))
    kept = {key: value for key, value in form.items() if key not in drop}
    name, output = spec.get("handler"), spec.get("output")
    handler = {**BUILTIN_HANDLERS, **(handlers or {})}.get(name) if isinstance(name, str) else None
    if handler is None or not isinstance(output, str) or not output:
        return kept, pick(
            "Kết nối này cần một bước đổi khoá mà bản Naota đang chạy chưa làm được. Cập nhật Naota "
            "lên bản mới nhất rồi bấm Kết nối lại.",
            "This connection needs a key exchange step that this version of Naota cannot run. Update "
            "Naota to the latest version, then press Connect again.",
        )
    verify = spec.get("skip_if_output") is False  # only a real false makes it a check
    current = form.get(output)
    if not verify and not is_blank(current):
        return kept, ""
    input_keys = _keys(spec.get("inputs"))
    missing = [
        key for key in input_keys
        if is_blank(form.get(key)) and declared.get(key, {}).get("optional") is not True
    ]
    if missing and not (verify and not is_blank(current)):
        labels = [declared.get(key, {}).get("label") for key in missing]
        named = ", ".join(lb if isinstance(lb, str) and lb.strip() else key for lb, key in zip(labels, missing))
        return kept, pick(
            f"Còn thiếu: {named}. Điền đủ rồi bấm Kết nối lại.",
            f"Still missing: {named}. Fill these in, then press Connect again.",
        )
    ctx = ExchangeContext(
        inputs=MappingProxyType({key: form.get(key) for key in input_keys}),
        existing=current if verify else None,
        pick=pick,
        load_gpsoauth=load_gpsoauth or _import_gpsoauth,
        http_get=http_get or _httpx_get,
        timeout=deadline,
    )
    try:
        value, reason = _within(deadline, lambda: handler(ctx))
    except TimeoutError:
        return kept, pick(
            f"Chờ {deadline:g} giây mà chưa có trả lời. Kiểm tra mạng của máy đang chạy Naota rồi bấm "
            "Kết nối lại.",
            f"No answer after {deadline:g} seconds. Check the network of the machine running Naota, "
            "then press Connect again.",
        )
    except Exception as exc:
        kind = type(exc).__name__  # never the message: it may quote a key
        return kept, pick(
            f"Naota gặp lỗi bên trong khi đổi khoá ({kind}). Bấm Kết nối lại; vẫn lỗi thì báo người "
            "hỗ trợ kèm tên lỗi này.",
            f"Naota hit an internal error during the key exchange ({kind}). Press Connect again; if it "
            "persists, report it with this error name.",
        )
    if reason:
        return kept, str(reason)
    if is_blank(value):
        return kept, pick(
            "Không đổi được khoá. Xem lại các ô vừa điền rồi bấm Kết nối lại.",
            "The key could not be exchanged. Check the fields you filled in, then press Connect again.",
        )
    kept[output] = value
    return kept, ""
