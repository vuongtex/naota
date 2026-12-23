"""Botcake connector: thirteen tools over Botcake's public API.

Pure functions, no module state: every call gets its connection from the caller,
so concurrent chats for different pages cannot mix.
"""
from __future__ import annotations

import asyncio
import json
import re
from urllib.parse import quote

BASE_URL = "https://botcake.io/api/public_api/v1"
TIMEOUT_SECONDS = 30.0  # total deadline; the AI is waiting in a chat
FULL_REPLY_CHARS = 8000  # untouched up to this size; a shortened reply never exceeds it
LONG_TEXT_CHARS = 300  # outside the lists, only text fields longer than this are shortened
ERROR_QUOTE_CHARS = 300  # how much of Botcake's own words an error keeps
ERROR_PREFIX = "ERROR: "  # the connection hub recognises failures by this prefix

_READ_VI = " Chỉ đọc, không gửi tin, không đổi dữ liệu."
_READ_EN = " Read only: sends nothing, changes nothing."

# name, HTTP method, path after /pages/{p}, arguments, body keys, (vi, en) description
_TOOLS = (
    ("botcake_customers", "GET", "/customer", ("page",), (), (
        "Danh sách khách của trang Botcake, mỗi lần một trang (`page`, mặc định 1)." + _READ_VI,
        "List the page's Botcake customers, one page at a time (`page`, default 1)." + _READ_EN)),
    ("botcake_customer", "GET", "/customer/{psid}", ("psid",), (), (
        "Thông tin một khách theo mã khách `psid`." + _READ_VI,
        "One customer's details by customer id `psid`." + _READ_EN)),
    ("botcake_customer_fields_get", "GET", "/customer/{psid}/customer_fields", ("psid",), (), (
        "Các trường tuỳ chỉnh đã lưu của một khách (`psid`)." + _READ_VI,
        "The custom field values stored for one customer (`psid`)." + _READ_EN)),
    ("botcake_customer_fields_set", "POST", "/customer/{psid}/customer_fields",
     ("psid", "field_name", "value"), ("field_name", "value"), (
        "GHI dữ liệu thật: đặt trường tuỳ chỉnh `field_name` của khách `psid` thành `value` "
        "(chữ hoặc số, gửi nguyên). Không gửi tin cho khách. Chỉ dùng khi chủ bảo.",
        "WRITES real data: sets custom field `field_name` of customer `psid` to `value` "
        "(text or number, sent as given). Sends no message. Use only when the owner asks.")),
    ("botcake_custom_fields", "GET", "/custom_fields", (), (), (
        "Danh sách các trường tuỳ chỉnh của trang." + _READ_VI,
        "List the page's custom field definitions." + _READ_EN)),
    ("botcake_tags", "GET", "/get_list_tag", (), (), (
        "Danh sách thẻ (tag) của trang." + _READ_VI,
        "List the page's tags." + _READ_EN)),
    ("botcake_tag_statistic", "GET", "/get_tag_statistic", (), (), (
        "Thống kê số khách theo từng thẻ: dùng để biết thẻ nào đông khách." + _READ_VI,
        "Customer counts per tag: shows which tags are the largest." + _READ_EN)),
    ("botcake_flows", "GET", "/flows", (), (), (
        "Danh sách kịch bản (flow) của trang, kèm mã kịch bản." + _READ_VI,
        "List the page's flows with their flow ids." + _READ_EN)),
    ("botcake_flow_statistics", "GET", "/flows/{flow_id}/statistics", ("flow_id",), (), (
        "Số liệu chạy của một kịch bản (`flow_id`): dùng để biết kịch bản nào chạy tốt." + _READ_VI,
        "Run statistics of one flow (`flow_id`): shows which flows perform well." + _READ_EN)),
    ("botcake_send_flow", "POST", "/flows/send_flow", ("psid", "flow_id"), ("psid", "flow_id"), (
        "GỬI TIN THẬT tới người thật: gửi kịch bản `flow_id` cho khách `psid` qua Facebook, "
        "không thu hồi được. CHỈ dùng khi chủ ra lệnh rõ ràng gửi kịch bản nào cho khách nào. "
        "Thân của lệnh gửi này chưa được kiểm chứng đầy đủ với Botcake: nếu lỗi thì báo lại "
        "nguyên văn câu lỗi cho chủ, không tự thử lại.",
        "SENDS A REAL MESSAGE to a real person: sends flow `flow_id` to customer `psid` on "
        "Facebook; it cannot be recalled. Use ONLY when the owner explicitly orders which flow "
        "goes to which customer. This request body is not fully verified against Botcake: on "
        "error, report the exact error to the owner and do not retry.")),
    ("botcake_keywords", "GET", "/keywords", (), (), (
        "Danh sách từ khoá tự động trả lời của trang." + _READ_VI,
        "List the page's auto-reply keywords." + _READ_EN)),
    ("botcake_sequences", "GET", "/sequences/", (), (), (
        "Danh sách chuỗi tin nhắn (sequence) của trang." + _READ_VI,
        "List the page's message sequences." + _READ_EN)),
    ("botcake_message_templates", "GET", "/message_templates", (), (), (
        "Danh sách mẫu tin nhắn của trang." + _READ_VI,
        "List the page's message templates." + _READ_EN)),
)
_BY_NAME = {tool[0]: tool for tool in _TOOLS}
TOOL_NAMES = tuple(_BY_NAME)
# A lost reply to a POST leaves the outcome unknown: repeating it could act twice.
_LOST_REPLY = {
    "botcake_send_flow": (
        "Chưa rõ tin đã tới khách hay chưa. Hãy xem lại cuộc chat với khách đó trước, "
        "đừng gửi lại ngay: khách có thể nhận hai tin giống nhau.",
        "It is unknown whether the message reached the customer. Check the chat with that "
        "customer first and do not send it again now: they could get the same message twice."),
    "botcake_customer_fields_set": (
        "Chưa rõ giá trị đã được ghi hay chưa. Hãy đọc lại trường đó bằng "
        "`botcake_customer_fields_get` rồi mới quyết, đừng ghi lại ngay.",
        "It is unknown whether the value was written. Read the field back with "
        "`botcake_customer_fields_get` before deciding; do not write it again now."),
}
_LOST_READ = ("Hãy thử lại sau ít phút.", "Try again in a few minutes.")
# A JSON string, with the "[" of its value if it names a list; or a bare "[".
_STRING_OR_LIST = re.compile(r'"[^"\\]*(?:\\.[^"\\]*)*"(\s*:\s*\[)?|(\[)')


class _Refusal(Exception):
    """The call is refused before any network traffic; str() is the user-facing text."""


def _vietnamese(vi, en):
    return vi


def is_read_only(name):
    """True for the GET tools, False for the two that change data. KeyError if unknown."""
    return _BY_NAME[name][1] == "GET"


async def list_tools(pick=None):
    """MCP tool descriptions. Needs no credentials and never touches the network."""
    pick = pick or _vietnamese
    return [{
        "name": name,
        "description": pick(*texts),
        "inputSchema": {
            "type": "object",
            "properties": {a: {"type": "integer" if a == "page" else "string"} for a in args},
            "required": [a for a in args if a != "page"],
        },
        "annotations": {"readOnlyHint": method == "GET"},
    } for name, method, _path, args, _body, texts in _TOOLS]


def _missing(key, pick):
    return _Refusal(pick(f"Thiếu đối số bắt buộc `{key}`. Chưa gọi Botcake.",
                         f"Required argument `{key}` is missing. Botcake was not called."))


def _path_id(args, key, pick):
    raw = args.get(key)
    text = "" if raw is None else str(raw).strip()
    if not text:
        raise _missing(key, pick)
    if text in (".", ".."):  # cannot be escaped; HTTP clients may collapse them
        raise _Refusal(pick(f"`{key}` không phải là một mã hợp lệ. Chưa gọi Botcake.",
                            f"`{key}` is not a valid id. Botcake was not called."))
    return text


def _page_number(raw, pick):
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return 1
    try:
        number = float("not a number" if isinstance(raw, bool) else raw)
    except (TypeError, ValueError):
        number = -1.0
    if not number.is_integer() or number < 0:
        raise _Refusal(pick("`page` phải là số nguyên từ 1 trở lên. Chưa gọi Botcake.",
                            "`page` must be a whole number from 1 up. Botcake was not called."))
    return int(number) or 1


def _build(name, arguments, connection, pick):
    """Validate everything and return (method, url, headers, body, api_key)."""
    if name not in _BY_NAME:
        raise _Refusal(pick(f"Không có công cụ Botcake nào tên `{name}`. Chưa gọi Botcake.",
                            f"There is no Botcake tool named `{name}`. Botcake was not called."))
    _name, method, path, wanted, body_keys, _texts = _BY_NAME[name]
    connection = connection if isinstance(connection, dict) else {}
    page_id = str(connection.get("page_id") or "").strip()  # may arrive as a number
    api_key = str(connection.get("api_key") or "").strip()
    if not page_id or not api_key or page_id in (".", ".."):
        raise _Refusal(pick(
            "Kết nối Botcake thiếu Page ID hoặc khoá API. Hãy sửa ở trang Kết nối.",
            "The Botcake connection lacks its Page ID or API key. Fix it on the Connections page."))
    args = arguments if isinstance(arguments, dict) else {}
    values, query = {}, ""
    for key in wanted:
        if key == "page":
            query = f"?page={_page_number(args.get(key), pick)}"
        elif key == "value":
            if args.get(key) is None:
                raise _missing(key, pick)
            values[key] = args[key]  # sent exactly as given, no coercion
        elif key == "field_name":
            if not str(args.get(key) or "").strip():
                raise _missing(key, pick)
            values[key] = args[key]
        else:
            values[key] = _path_id(args, key, pick)
    # Ids come from the AI: escape every reserved character so they stay one path segment.
    path = path.format(**{k: quote(str(v), safe="") for k, v in values.items()})
    url = f"{BASE_URL}/pages/{quote(page_id, safe='')}{path}{query}"
    body = {k: values[k] for k in body_keys} or None
    return method, url, {"access-token": api_key, "accept": "application/json"}, body, api_key


def _readable(text):
    """Escaped JSON is rewritten so Vietnamese is readable; anything else is untouched."""
    if "\\u" in text:
        try:
            plain = json.dumps(json.loads(text), ensure_ascii=False)
            plain.encode("utf-8")  # a lone surrogate would break whoever stores the reply
            return plain
        except (ValueError, RecursionError):
            pass
    return text


def _outside_lists(node, limit, deep, mask):
    """Copy a JSON object without its lists, shortening text fields above `limit`."""
    kept = {}
    for key, value in node.items():
        if isinstance(value, dict):
            value = _outside_lists(value, limit, deep, mask) if deep else None
            if not value:
                continue
        elif isinstance(value, list):
            continue
        elif isinstance(value, str):
            value = mask(value)  # before the cut, which could leave half a key
            value = value if len(value) <= limit else value[:limit] + "..."
        kept[key] = value
    return kept


def _summary(text, room, mask):
    """Return (line of fields outside the lists, where the first list starts in text)."""
    try:
        tree = json.loads(text)
        if not isinstance(tree, dict):
            return "", 0
        start = next((m.start() for m in _STRING_OR_LIST.finditer(text) if m[1] or m[2]), None)
        # Without a list a deep copy would just repeat the reply: keep the top level only.
        for deep in (False,) if start is None else (True, False):
            for halvings in range(10):  # 300 halved nine times is 0
                fields = _outside_lists(tree, LONG_TEXT_CHARS >> halvings, deep, mask)
                line = mask(json.dumps(fields, ensure_ascii=False)) + "\n" if fields else ""
                if len(line) <= room:
                    return line.encode("utf-8", "replace").decode("utf-8"), start or 0
    except (ValueError, RecursionError):
        pass
    return "", 0


def _shorten(lead, text, pick, mask):
    """Fit a long reply in FULL_REPLY_CHARS: shared fields, an excerpt, what is missing."""
    total = len(text)

    def notice(shown, left):
        return pick(
            f"\n\n[CHƯA ĐỦ: câu trả lời của Botcake dài {total} ký tự, trên đây là các ô chung "
            f"(nếu có) và một đoạn trích {shown} ký tự, còn thiếu {left} ký tự.]",
            f"\n\n[INCOMPLETE: Botcake's reply is {total} characters long; above are its shared "
            f"fields (if any) and an excerpt of {shown} characters, {left} characters are missing.]")

    room = FULL_REPLY_CHARS - len(lead) - len(notice(total, total))  # widest possible notice
    fields, start = _summary(text, room, mask)
    room -= len(fields)
    start = min(start, max(0, total - room))  # a short tail: use the free room for what precedes
    excerpt = text[start:start + room]
    return lead + fields + excerpt + notice(len(excerpt), total - len(excerpt))


def _render(status, text, pick, api_key):
    def mask(words):  # same length, so the character counts stay true
        return words.replace(api_key, "*" * len(api_key))

    text = mask(_readable(text or ""))  # masked before any cut, so no part of the key survives
    if status >= 400:
        said = text.strip()
        said = said[:ERROR_QUOTE_CHARS] + ("..." if len(said) > ERROR_QUOTE_CHARS else "")
        said = said or pick("(Botcake không nói gì thêm)", "(Botcake gave no details)")
        return f"{ERROR_PREFIX}Botcake {status}: {said}"
    if not text.strip():
        return pick(f"Botcake trả về rỗng (mã {status}), không có dữ liệu nào.",
                    f"Botcake returned an empty reply (status {status}), no data.")
    lead = ""
    if text.startswith(ERROR_PREFIX):  # a success must never look like a failure to the hub
        lead = pick(f"Botcake trả lời (mã {status}): ", f"Botcake replied (status {status}): ")
    if len(lead) + len(text) > FULL_REPLY_CHARS:
        return _shorten(lead, text, pick, mask)
    return lead + text


async def _httpx_send(method, url, headers, body, timeout):
    import httpx  # imported late so listing tools works without it

    # One client per call: nothing is shared between two calls.
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.request(method, url, headers=headers, json=body)
    return response.status_code, response.text


async def call_tool(name, arguments, connection, *, pick=None, send=None, timeout=TIMEOUT_SECONDS):
    """Run one tool and return one string; failures start with ERROR_PREFIX.

    connection: {"page_id": ..., "api_key": ...} already decrypted.
    send: optional async (method, url, headers, body, timeout) -> (status, text).
    """
    pick = pick or _vietnamese
    try:
        method, url, headers, body, api_key = _build(name, arguments, connection, pick)
    except _Refusal as refusal:
        return ERROR_PREFIX + str(refusal)
    try:
        # wait_for gives one total deadline; httpx alone times each phase separately.
        status, text = await asyncio.wait_for(
            (send or _httpx_send)(method, url, headers, body, timeout), timeout)
        return _render(int(status), text, pick, api_key)
    except Exception as failure:  # only the error type is shown: its text could leak details
        kind = type(failure).__name__
        return (ERROR_PREFIX
                + pick(f"Botcake không phản hồi ({kind}). ", f"Botcake did not respond ({kind}). ")
                + pick(*_LOST_REPLY.get(name, _LOST_READ)))
