"""Botcake connector served over the catalog's "internal" transport.

Botcake has no MCP server, so this module exposes its Public API v1 as MCP-style tools. Verified
against the live service: requests go to https://botcake.io/api/public_api/v1 carrying an
"access-token" header holding the page token (found under Botcake > Cấu hình > Tích hợp > Public API).
mcp_store.resolved hands in spec["secrets"] = {"api_key": <token>, "page_id": <page id>}."""

import json

import httpx

BASE = 'https://botcake.io/api/public_api/v1'
_TEXT = {'type': 'string'}
_PAGE = '/pages/{page_id}'
_ONE = _PAGE + '/customer/{psid}'

# One row per tool, in the order they are listed:
# (name, description, HTTP method, path template, input properties, required, body argument names)
_SPEC = (
    (
        'botcake_customers',
        'Danh sách khách hàng (subscriber) của page Botcake, phân trang.',
        'GET',
        _PAGE + '/customer',
        {'page': {'type': 'integer', 'description': 'trang, mặc định 1'}},
        (),
        None,
    ),
    (
        'botcake_customer',
        'Lịch sử thao tác / chi tiết 1 khách theo PSID.',
        'GET',
        _ONE,
        {'psid': _TEXT},
        ('psid',),
        None,
    ),
    (
        'botcake_customer_fields_get',
        'Đọc custom field của 1 khách theo PSID.',
        'GET',
        _ONE + '/customer_fields',
        {'psid': _TEXT},
        ('psid',),
        None,
    ),
    (
        'botcake_customer_fields_set',
        'Ghi 1 custom field cho khách (thao tác GHI).',
        'POST',
        _ONE + '/customer_fields',
        {'psid': _TEXT, 'field_name': _TEXT, 'value': _TEXT},
        ('psid', 'field_name', 'value'),
        ('field_name', 'value'),
    ),
    (
        'botcake_custom_fields',
        'Danh sách custom field của page.',
        'GET',
        _PAGE + '/custom_fields',
        {},
        (),
        None,
    ),
    ('botcake_tags', 'Danh sách tag của page.', 'GET', _PAGE + '/get_list_tag', {}, (), None),
    (
        'botcake_tag_statistic',
        'Thống kê số khách theo tag.',
        'GET',
        _PAGE + '/get_tag_statistic',
        {},
        (),
        None,
    ),
    (
        'botcake_flows',
        'Danh sách flow (kịch bản chatbot) của page.',
        'GET',
        _PAGE + '/flows',
        {},
        (),
        None,
    ),
    (
        'botcake_flow_statistics',
        'Thống kê 1 flow theo flow_id.',
        'GET',
        _PAGE + '/flows/{flow_id}/statistics',
        {'flow_id': _TEXT},
        ('flow_id',),
        None,
    ),
    (
        'botcake_send_flow',
        'GỬI 1 flow THẬT tới khách (PSID) - tin nhắn sẽ đến người thật, '
        'CHỈ dùng khi user yêu cầu rõ ràng. (Body API chưa verify 100% - nếu lỗi hãy báo lại.)',
        'POST',
        _PAGE + '/flows/send_flow',
        {'psid': _TEXT, 'flow_id': _TEXT},
        ('psid', 'flow_id'),
        ('psid', 'flow_id'),
    ),
    (
        'botcake_keywords',
        'Danh sách keyword tự động trả lời của page.',
        'GET',
        _PAGE + '/keywords',
        {},
        (),
        None,
    ),
    (
        'botcake_sequences',
        'Danh sách sequence (chuỗi tin nhắn định kỳ) của page.',
        'GET',
        _PAGE + '/sequences/',
        {},
        (),
        None,
    ),
    (
        'botcake_message_templates',
        'Danh sách message template của page.',
        'GET',
        _PAGE + '/message_templates',
        {},
        (),
        None,
    ),
)

TOOLS = [
    {
        'name': name,
        'description': text,
        'inputSchema': {'type': 'object', 'properties': dict(props), 'required': list(needed)},
    }
    for name, text, _verb, _path, props, needed, _body in _SPEC
]
# tool name -> (method, path template, names of the arguments sent as the JSON body or None)
_ENDPOINTS = {row[0]: (row[2], row[3], row[6]) for row in _SPEC}


def _shorten(raw, limit=8000):
    """Long replies keep their first 60% and last 40% around a note of how much was cut."""
    text = str(raw)
    if len(text) <= limit:
        return text
    head = int(limit * 0.6)
    tail = limit - head
    cut = len(text) - head - tail
    return f'{text[:head]}\n… [KẾT QUẢ BỊ CẮT - bỏ {cut:,} ký tự giữa] …\n{text[-tail:]}'


async def list_tools(_spec):
    return TOOLS


def _body_text(resp):
    try:
        decoded = resp.json()
    except ValueError:
        return _shorten(resp.text or '(rỗng)')
    return _shorten(json.dumps(decoded, ensure_ascii=False))


async def call(name, given, spec):
    creds = (spec or {}).get('secrets') or {}
    api_key = creds.get('api_key', '')
    page = str(creds.get('page_id', '')).strip()
    if not (api_key and page):
        return 'ERROR: kết nối Botcake thiếu page_id/API key - sửa lại ở trang Kết nối dữ liệu'
    endpoint = _ENDPOINTS.get(name)
    if endpoint is None:
        return f"ERROR: tool '{name}' không tồn tại trong cầu nối Botcake"
    verb, path, body_keys = endpoint
    opts = given or {}
    target = BASE + path.format(
        page_id=page,
        psid=str(opts.get('psid', '')).strip(),
        flow_id=str(opts.get('flow_id', '')).strip(),
    )
    params = {'page': int(opts.get('page') or 1)} if name == 'botcake_customers' else None
    body = {key: opts.get(key) for key in body_keys} if body_keys else None
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.request(
                verb, target, params=params, json=body, headers={'access-token': api_key}
            )
        if resp.status_code >= 400:
            return f"ERROR: Botcake {resp.status_code}: {(resp.text or '')[:300]}"
        return _body_text(resp)
    except Exception as exc:
        return f'ERROR: Botcake không phản hồi: {type(exc).__name__}: {exc}'
