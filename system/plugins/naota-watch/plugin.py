"""Bundled plugin: tool `naota_watch`, token-free web page watching for EVERY engine.

It calls the in-process `web_watch` feature directly (`web_watch.current()`), for the same reason
as `naota_task`: no extra HTTP door that skips the sign-in.

CLAUDE.md says to schedule only when the preconditions hold. A watch is background work, so its
results need somewhere to land. The web chat and the inbox always receive them, so creation is
never blocked; but when no outside channel (Telegram, Zalo...) is connected, the create reply SAYS
so, and the model can tell the owner that nothing will reach the phone while the dashboard is
closed.
"""

from __future__ import annotations

import web_watch

try:
    import luot_dang_chay
except Exception:  # loaded on its own, outside the server
    luot_dang_chay = None

_TEN_DK = {
    "change": "trang thay đổi",
    "contains": "xuất hiện cụm chữ",
    "price_below": "có giá dưới ngưỡng",
}
_STATUS_NAME = {"active": "đang canh", "paused": "tạm dừng", "stopped": "đã dừng"}
_CONTROLS = ("pause", "resume", "check_now", "delete")
_LIST_CAP = 40


def _feature():
    feature = web_watch.current()
    if feature is not None:
        return feature, ""
    return None, (
        "ERROR: tính năng theo dõi trang chưa sẵn sàng (máy chủ đang khởi động?). "
        "Thử lại sau vài giây."
    )


def _dong(w: dict) -> str:
    cond = _TEN_DK.get(w.get("cond"), w.get("cond"))
    if w.get("value"):
        cond += f' "{w["value"]}"'
    state = _STATUS_NAME.get(w.get("status"), w.get("status"))
    signed = " · có đăng nhập" if w.get("login_id") else ""
    last_error = f" · lỗi gần nhất: {w['last_error'][:120]}" if w.get("last_error") else ""
    return (
        f"{w['id']} · {w['title']} · {w['url']} · {cond} · {w['interval_min']} phút/lần · {state}"
        f" · đã canh {w.get('checks') or 0} lần{signed}{last_error}"
    )


def _recipient(a, ctx):
    """(chat_id, picked_automatically): the given chat_id, else the chat asking right now."""
    chat_id = str(a.get("chat_id") or "").strip()
    if chat_id or luot_dang_chay is None:
        return chat_id, False
    try:
        chat_id = luot_dang_chay.doan_chat_id(ctx.vault_root)
    except Exception:
        return "", False
    return chat_id, bool(chat_id)


def _login_of(a) -> str:
    """The sign-in to open the page with: `login` (a name or an id from the Cookies page), or `login_id`,
    the field name `POST /watch` uses, for a model that copies it from there."""
    return str(a.get("login") or a.get("login_id") or "").strip()


def _tao(args, ctx) -> str:
    if not ctx.vault_root:
        return "ERROR: chưa biết đang làm việc trên brain nào nên không tạo được mục theo dõi."
    feature, problem = _feature()
    if problem:
        return problem
    a = args or {}
    chat_id, picked = _recipient(a, ctx)
    watch, err = feature.create(
        ctx.vault_root,
        a.get("url", ""),
        a.get("condition") or "change",
        a.get("value", ""),
        a.get("title", ""),
        a.get("interval_minutes") or web_watch.DEFAULT_INTERVAL,
        chat_id,
        bool(a.get("summarize")),
        _login_of(a),
    )
    if err:
        return f"ERROR: {err}"
    after = "; khi có thay đổi sẽ gọi AI một lần để tóm tắt." if watch.get("summarize") else "."
    lines = [
        "Đã tạo mục theo dõi: " + _dong(watch),
        "Lượt canh đầu chạy trong vòng 30 giây. Mỗi lượt chỉ tải trang và so chữ, không tốn token"
        + after,
    ]
    if watch["cond"] == "change":
        lines.append("Lượt đầu chỉ ghi lại trang làm mốc, từ lượt sau mới báo thay đổi.")
    if picked:
        lines.append(f"Người nhận báo: tự gắn khung chat đang hỏi ({chat_id}).")
    elif not chat_id:
        lines.append(
            "Chưa gắn người nhận (chat_id): báo sẽ về khung chat Naota Core của brain này và "
            "hòm thư."
        )
    channels = feature.deps.channels
    reachable, missing = channels() if channels else (True, "")
    if not reachable:
        lines.append(
            f"LƯU Ý: chưa có kênh ngoài ({missing}), nên báo chỉ nằm trong khung chat web và "
            "hòm thư, không tới điện thoại. Nói rõ điều này với người dùng."
        )
    lines.append(
        "Quản lý (canh ngay, tạm dừng, xoá) ở trang Việc cần làm, tab Việc của Naota, mục Lặp lại."
    )
    return "\n".join(lines)


def _liet_ke(ctx) -> str:
    if not ctx.vault_root:
        return "ERROR: chưa biết đang làm việc trên brain nào."
    feature, problem = _feature()
    if problem:
        return problem
    watches = feature.store.list(feature.deps.brain_root(ctx.vault_root))
    if not watches:
        return "Chưa có trang nào được theo dõi trong brain này."
    return "\n".join(_dong(w) for w in watches[:_LIST_CAP])


def _foreign(feature, watch, ctx) -> bool:
    """True when the watch is missing or belongs to a brain other than the one asking."""
    if not watch:
        return True
    return bool(ctx.vault_root) and watch.get("brain") != feature.deps.brain_root(ctx.vault_root)


async def _check_now(feature, wid, watch) -> str:
    sent = await feature.check(wid)
    watch = feature.store.get(wid) or watch
    if watch.get("last_error") and not sent:
        return f"Đã canh ngay {wid} nhưng không tải được trang: {watch['last_error']}"
    news = "Có chuyện mới, đã gửi báo." if sent else "Chưa có gì mới so với lần trước."
    return f"Đã canh ngay {wid}. " + news


async def _dieu_khien(args, ctx, action) -> str:
    feature, problem = _feature()
    if problem:
        return problem
    wid = str((args or {}).get("id") or "").strip()
    watch = feature.store.get(wid)
    if _foreign(feature, watch, ctx):
        return f"ERROR: không thấy mục theo dõi {wid} trong brain này. Gọi op=list để xem mã."
    updated, err = feature.control(wid, action)
    if err:
        return f"ERROR: {err}"
    if action == "delete":
        return f"Đã xoá mục theo dõi {wid}."
    if action == "check_now":
        return await _check_now(feature, wid, watch)
    verb = "tạm dừng" if action == "pause" else "mở lại"
    return f"Đã {verb}: " + _dong(updated)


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


def register(ctx):
    ctx.register_tool(
        "naota_watch",
        _ABOUT,
        _chay,
        schema={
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
        },
        min_mode="safe",
        emoji="👁",
    )


async def _chay(args, ctx) -> str:
    op = str((args or {}).get("op") or "").strip().lower()
    if op == "create":
        return _tao(args, ctx)
    if op == "list":
        return _liet_ke(ctx)
    if op in _CONTROLS:
        return await _dieu_khien(args, ctx, op)
    return "ERROR: op phải là create, list, pause, resume, check_now hoặc delete."
