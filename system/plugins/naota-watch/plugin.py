"""System plugin `naota_watch`: keep an eye on a web page without spending tokens, from any engine.

The tool talks to the running `web_watch` feature object (`web_watch.current()`) inside the server
process instead of going through HTTP, the same choice `naota_task` makes: there is then no second
door into the feature that could skip the sign-in check.

Every watch runs in the background, so by the "schedule only when the preconditions hold" rule its
results must have somewhere to go. The web chat and the inbox always take them, which is why
creating a watch is never refused. What the tool does is speak up when no outside channel
(Telegram, Zalo...) is connected, so the model can warn the owner that a closed dashboard means no
message on the phone.
"""

from __future__ import annotations

import web_watch

try:
    import luot_dang_chay
except Exception:  # plugin imported without the server around it
    luot_dang_chay = None

# Condition keys accepted by web_watch, with the words shown for them. The schema enum reads
# its values from here, in this order.
_TEN_DK = {
    "change": "trang thay đổi",
    "contains": "xuất hiện cụm chữ",
    "price_below": "có giá dưới ngưỡng",
}
_STATE_WORDS = {"active": "đang canh", "paused": "tạm dừng", "stopped": "đã dừng"}
_CONTROLS = ("pause", "resume", "check_now", "delete")
_MAX_LISTED = 40

_NOT_READY = (
    "ERROR: tính năng theo dõi trang chưa sẵn sàng (máy chủ đang khởi động?). "
    "Thử lại sau vài giây."
)


def _describe(watch: dict) -> str:
    """The one-line summary of a watch used by every op."""
    condition = _TEN_DK.get(watch.get("cond"), watch.get("cond"))
    if watch.get("value"):
        condition = f'{condition} "{watch["value"]}"'
    tail = f" · đã canh {watch.get('checks') or 0} lần"
    if watch.get("login_id"):
        tail += " · có đăng nhập"
    if watch.get("last_error"):
        tail += f" · lỗi gần nhất: {watch['last_error'][:120]}"
    fields = (
        watch["id"],
        watch["title"],
        watch["url"],
        condition,
        f"{watch['interval_min']} phút/lần",
        _STATE_WORDS.get(watch.get("status"), watch.get("status")),
    )
    return " · ".join(str(field) for field in fields) + tail


def _who_gets_reports(args: dict, ctx) -> tuple[str, bool]:
    """Return (chat_id, guessed). An explicit chat_id is used as is; otherwise the chat that is
    talking to this brain right now, with guessed=True so the reply can say so."""
    explicit = str(args.get("chat_id") or "").strip()
    if explicit or luot_dang_chay is None:
        return explicit, False
    try:
        guessed = luot_dang_chay.doan_chat_id(ctx.vault_root)
    except Exception:
        return "", False
    return guessed, bool(guessed)


def _requested_login(args: dict) -> str:
    """Sign-in to fetch the page with. `login` is the schema field (a name or id from the Cookies
    page); `login_id` is accepted too because that is what `POST /watch` calls it, and a model
    that read the HTTP form will copy that spelling."""
    return str(args.get("login") or args.get("login_id") or "").strip()


def _create(feature, args: dict, ctx) -> str:
    chat_id, guessed = _who_gets_reports(args, ctx)
    watch, err = feature.create(
        ctx.vault_root,
        args.get("url", ""),
        args.get("condition") or "change",
        args.get("value", ""),
        args.get("title", ""),
        args.get("interval_minutes") or web_watch.DEFAULT_INTERVAL,
        chat_id,
        bool(args.get("summarize")),
        _requested_login(args),
    )
    if err:
        return f"ERROR: {err}"

    cost = "; khi có thay đổi sẽ gọi AI một lần để tóm tắt." if watch.get("summarize") else "."
    reply = [
        "Đã tạo mục theo dõi: " + _describe(watch),
        "Lượt canh đầu chạy trong vòng 30 giây. Mỗi lượt chỉ tải trang và so chữ, không tốn token"
        + cost,
    ]
    if watch["cond"] == "change":
        reply.append("Lượt đầu chỉ ghi lại trang làm mốc, từ lượt sau mới báo thay đổi.")

    if guessed:
        reply.append(f"Người nhận báo: tự gắn khung chat đang hỏi ({chat_id}).")
    elif not chat_id:
        reply.append(
            "Chưa gắn người nhận (chat_id): báo sẽ về khung chat Naota Core của brain này và "
            "hòm thư."
        )

    probe = feature.deps.channels
    has_outside, missing = probe() if probe else (True, "")
    if not has_outside:
        reply.append(
            f"LƯU Ý: chưa có kênh ngoài ({missing}), nên báo chỉ nằm trong khung chat web và "
            "hòm thư, không tới điện thoại. Nói rõ điều này với người dùng."
        )
    reply.append(
        "Quản lý (canh ngay, tạm dừng, xoá) ở trang Việc cần làm, tab Việc của Naota, mục Lặp lại."
    )
    return "\n".join(reply)


def _list(feature, ctx) -> str:
    watches = feature.store.list(feature.deps.brain_root(ctx.vault_root))
    if not watches:
        return "Chưa có trang nào được theo dõi trong brain này."
    return "\n".join(_describe(watch) for watch in watches[:_MAX_LISTED])


def _belongs_here(feature, watch, ctx) -> bool:
    """A watch can be steered only from the brain that owns it."""
    if not watch:
        return False
    if not ctx.vault_root:
        return True
    return watch.get("brain") == feature.deps.brain_root(ctx.vault_root)


async def _control(feature, args: dict, ctx, action: str) -> str:
    wid = str(args.get("id") or "").strip()
    before = feature.store.get(wid)
    if not _belongs_here(feature, before, ctx):
        return f"ERROR: không thấy mục theo dõi {wid} trong brain này. Gọi op=list để xem mã."
    after, err = feature.control(wid, action)
    if err:
        return f"ERROR: {err}"

    if action == "pause":
        return "Đã tạm dừng: " + _describe(after)
    if action == "resume":
        return "Đã mở lại: " + _describe(after)
    if action == "delete":
        return f"Đã xoá mục theo dõi {wid}."

    # check_now: run one check right away and tell what it found.
    reported = await feature.check(wid)
    latest = feature.store.get(wid) or before
    if latest.get("last_error") and not reported:
        return f"Đã canh ngay {wid} nhưng không tải được trang: {latest['last_error']}"
    if reported:
        return f"Đã canh ngay {wid}. Có chuyện mới, đã gửi báo."
    return f"Đã canh ngay {wid}. Chưa có gì mới so với lần trước."


async def _chay(args, ctx) -> str:
    args = args or {}
    op = str(args.get("op") or "").strip().lower()
    if op not in ("create", "list", *_CONTROLS):
        return "ERROR: op phải là create, list, pause, resume, check_now hoặc delete."

    if op in ("create", "list") and not ctx.vault_root:
        if op == "create":
            return "ERROR: chưa biết đang làm việc trên brain nào nên không tạo được mục theo dõi."
        return "ERROR: chưa biết đang làm việc trên brain nào."

    feature = web_watch.current()
    if feature is None:
        return _NOT_READY
    if op == "create":
        return _create(feature, args, ctx)
    if op == "list":
        return _list(feature, ctx)
    return await _control(feature, args, ctx, op)


_ABOUT = (
    "Canh một trang web theo lịch mà KHÔNG tốn token mỗi lượt: chỉ tải trang về và so chữ, khi "
    "có chuyện mới mới báo về khung chat. Dùng thay cho loop khi việc chỉ là canh một trang (giá "
    "của đối thủ, offer mới, trang chính sách, hàng về). op=create: url, condition = change "
    "(trang đổi) | contains (xuất hiện cụm chữ, cần value) | price_below (có giá dưới ngưỡng, "
    "value kiểu 1.500.000đ, 1,5 triệu, 250k, $20); interval_minutes (từ 5 tới 10080, mặc định "
    "60); title; chat_id lấy ở khối KÊNH HỘI THOẠI HIỆN TẠI; summarize=true để AI tóm tắt mỗi "
    "lần trang đổi (tốn token, mặc định tắt); login = tên một đăng nhập ở trang Cookies khi "
    "trang đòi đăng nhập. op=list: liệt kê. op=pause | resume | check_now | delete: cần id."
)

_SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": ["create", "list", *_CONTROLS]},
        "url": {"type": "string"},
        "condition": {"type": "string", "enum": list(_TEN_DK)},
        "value": {
            "type": "string",
            "description": "Cụm chữ (contains) hoặc mức giá ngưỡng (price_below)",
        },
        "interval_minutes": {"type": "integer"},
        "title": {"type": "string"},
        "chat_id": {"type": "string", "description": "Ai nhận báo, ví dụ web:<mã phiên>"},
        "summarize": {"type": "boolean"},
        "login": {
            "type": "string",
            "description": "Tên hoặc mã một đăng nhập ở trang Cookies, khi trang đòi đăng nhập",
        },
        "id": {
            "type": "string",
            "description": "Mã mục theo dõi (op pause/resume/check_now/delete)",
        },
    },
    "required": ["op"],
}


def register(ctx):
    ctx.register_tool("naota_watch", _ABOUT, _chay, schema=_SCHEMA, min_mode="safe", emoji="👁")
