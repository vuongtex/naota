"""Bundled plugin: READ-ONLY Meta Ads (Facebook/Instagram) numbers through the Graph API.

It skips Meta's locked beta MCP (mcp.facebook.com/ads) and calls the graph.facebook.com Marketing
API DIRECTLY with the user access token of the "meta-ads-graph" connection. That connector is
bring-your-own-app: the user creates a Facebook App, oauth_mcp handles OAuth, and the token renews
itself for about 60 days (the approach Composio and byadsco take). Every tool only issues GET
requests: nothing creates or edits campaigns, and nothing spends money."""

from __future__ import annotations

import json

GRAPH = 'https://graph.facebook.com/v25.0'
CONNECTOR_ID = 'meta-ads-graph'
_INSIGHT_FIELDS = 'spend,impressions,clicks,ctr,cpc,cpm,reach,frequency,actions,action_values'
_CAMPAIGN_FIELDS = (
    'name,status,effective_status,objective,daily_budget,lifetime_budget,start_time,stop_time'
)
_ACCOUNT_FIELDS = 'account_id,name,currency,account_status,amount_spent,balance'
_NOT_CONNECTED = 'chưa kết nối'
_ACCOUNT_HINT = 'act_<id> hoặc <id> (bỏ trống = tài khoản đầu tiên)'
_HOW_TO_CONNECT = (
    "Chưa kết nối Facebook. Vào trang Kết nối dữ liệu, chọn 'Meta Ads (Facebook & Instagram)', "
    'làm theo hướng dẫn tạo Facebook App rồi đăng nhập. Sau đó gọi lại tool này.'
)


def _connected_id():
    """Id of the signed-in meta-ads-graph connection, or None. Imports are lazy so loading the
    plugin has no dependencies."""
    try:
        import mcp_store
        import oauth_mcp
    except Exception:
        return None
    for conn in mcp_store.list_connections():
        # A connection turned off on the Connections page is never used.
        usable = conn.get('connector_id') == CONNECTOR_ID and conn.get('enabled', True)
        if usable and oauth_mcp.status(conn['id']).get('connected'):
            return conn['id']
    return None


def _check():
    """Gate for every tool: None when signed in, otherwise how to connect."""
    return None if _connected_id() else _HOW_TO_CONNECT


async def _token():
    import oauth_mcp

    connection = _connected_id()
    bearer = ''
    if connection:
        # auth_headers refreshes the ~60 day token when it is close to expiring.
        bearer = (await oauth_mcp.auth_headers(connection)).get('Authorization', '') or ''
    return bearer.replace('Bearer ', '').strip() or None


async def _get(path, params, token):
    """One GET to the Graph API. Failures come back as a Graph-style {'error': ...} dict."""
    import httpx

    query = dict(params or {})
    query['access_token'] = token
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(f'{GRAPH}/{str(path).lstrip("/")}', params=query)
        try:
            return resp.json()
        except Exception:
            # Not JSON (an HTML error page, an empty body): keep a short sample.
            message = f'HTTP {resp.status_code}: {resp.text[:200]}'
    except Exception as exc:
        message = f'{type(exc).__name__}: {exc}'
    return {'error': {'message': message}}


def _fmt(payload):
    """Graph reply as JSON text for the model, or an ERROR line; secrets are scrubbed first."""
    from graph_output import sanitize_graph_output

    clean = sanitize_graph_output(payload)
    problem = clean.get('error') if isinstance(clean, dict) else None
    if not problem:
        return json.dumps(clean, ensure_ascii=False, default=str)
    detail = problem.get('message') if isinstance(problem, dict) else str(problem)
    return 'ERROR: Facebook API: ' + detail


async def _resolve_act(args, token):
    """Normalise account_id to 'act_<id>'; when empty, use the first ad account."""
    account = str((args or {}).get('account_id') or '').strip()
    if account:
        return 'act_' + account.replace('act_', ''), None
    found = await _get('me/adaccounts', {'fields': 'account_id', 'limit': 1}, token)
    if isinstance(found, dict) and found.get('error'):
        return None, _fmt(found)
    rows = (found or {}).get('data') or []
    if rows:
        return 'act_' + (rows[0].get('account_id') or '').replace('act_', ''), None
    return None, (
        'ERROR: Không thấy tài khoản quảng cáo nào. Kiểm tra bạn có quyền ads_read '
        'và là admin của ad account.'
    )


def _missing_login():
    return 'ERROR: ' + (_check() or _NOT_CONNECTED)


async def _signed_in(args, body):
    """Run `body(args, token)` once a token is at hand, otherwise say how to sign in."""
    token = await _token()
    if not token:
        return _missing_login()
    return await body(args, token)


async def _per_account(args, body):
    """Like `_signed_in`, and also resolve the ad account first: `body(opts, token, act)`."""
    token = await _token()
    if not token:
        return _missing_login()
    act, problem = await _resolve_act(args, token)
    return problem if problem else await body(args or {}, token, act)


async def _accounts(args, ctx):
    return await _signed_in(args, _list_accounts)


async def _list_accounts(args, token):
    return _fmt(await _get('me/adaccounts', {'fields': _ACCOUNT_FIELDS, 'limit': 100}, token))


async def _insights(args, ctx):
    return await _per_account(args, _account_insights)


async def _account_insights(opts, token, act):
    query = {'fields': _INSIGHT_FIELDS, 'level': opts.get('level') or 'account'}
    window = {key: str(opts.get(key) or '').strip() for key in ('since', 'until')}
    # A custom range needs both ends; otherwise fall back to a preset period.
    if all(window.values()):
        period = {'time_range': json.dumps(window)}
    else:
        period = {'date_preset': opts.get('date_preset') or 'last_7d'}
    query.update(period)
    return _fmt(await _get(f'{act}/insights', query, token))


def _campaign_limit(raw) -> int:
    """Requested page size kept within 1..200; 50 when missing or not a number."""
    try:
        return min(200, max(1, int(raw or 50)))
    except (TypeError, ValueError):
        return 50


async def _campaigns(args, ctx):
    return await _per_account(args, _account_campaigns)


async def _account_campaigns(opts, token, act):
    query = {'fields': _CAMPAIGN_FIELDS, 'limit': _campaign_limit(opts.get('limit'))}
    return _fmt(await _get(f'{act}/campaigns', query, token))


def _query_params(raw):
    """`params` given as an object or a JSON string; anything else becomes {}."""
    parsed = raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = None
    return parsed if isinstance(parsed, dict) else {}


async def _raw_get(args, ctx):
    return await _signed_in(args, _graph_read)


async def _graph_read(args, token):
    opts = args or {}
    path = str(opts.get('path') or '').strip().lstrip('/')
    if path:
        return _fmt(await _get(path, _query_params(opts.get('params')), token))
    return "ERROR: thiếu 'path' (vd 'me/adaccounts', 'act_123/insights')."


def _text(description):
    return {'type': 'string', 'description': description}


def _add_tool(ctx, name, handler, description, properties, required=None):
    """Register one read-only tool; every tool shares the same sign-in check."""
    schema = {'type': 'object', 'properties': properties}
    if required:
        schema['required'] = required
    ctx.register_tool(
        name=name,
        min_mode='readonly',
        check_fn=_check,
        handler=handler,
        description=description,
        schema=schema,
    )


def register(ctx):
    _add_tool(
        ctx,
        'meta_ads_accounts',
        _accounts,
        'Liệt kê các tài khoản quảng cáo Facebook/Instagram của bạn (id, tên, tiền tệ, '
        'trạng thái, tổng đã tiêu). Dùng đầu tiên để lấy account_id cho các tool khác.',
        {},
    )
    _add_tool(
        ctx,
        'meta_ads_insights',
        _insights,
        'Hiệu suất quảng cáo Facebook/Instagram: chi tiêu, hiển thị, click, CTR, CPC, CPM, '
        'reach, hành động chuyển đổi. Bỏ trống account_id = tài khoản đầu tiên. Kỳ mặc định '
        '7 ngày; đổi bằng date_preset (today/yesterday/last_7d/last_14d/last_30d/this_month/'
        'last_month...) hoặc since+until (YYYY-MM-DD). level = account|campaign|ad.',
        {
            'account_id': _text(_ACCOUNT_HINT),
            'date_preset': _text('vd last_7d, last_30d, this_month'),
            'since': _text('Từ ngày YYYY-MM-DD (dùng kèm until)'),
            'until': _text('Đến ngày YYYY-MM-DD'),
            'level': _text('account | campaign | ad (mặc định account)'),
        },
    )
    _add_tool(
        ctx,
        'meta_ads_campaigns',
        _campaigns,
        'Liệt kê chiến dịch quảng cáo của một tài khoản (tên, trạng thái, mục tiêu, ngân sách '
        'ngày/trọn đời, thời gian chạy). Bỏ trống account_id = tài khoản đầu tiên.',
        {
            'account_id': _text(_ACCOUNT_HINT),
            'limit': {'type': 'integer', 'description': 'Số chiến dịch tối đa (mặc định 50)'},
        },
    )
    _add_tool(
        ctx,
        'meta_ads_get',
        _raw_get,
        'Gọi ĐỌC bất kỳ node/edge nào của Graph API Marketing (chỉ GET, không ghi). Dùng khi '
        "3 tool trên chưa đủ. path = đường dẫn Graph (vd 'act_123/adsets', 'me/businesses'); "
        'params = tham số truy vấn (object).',
        {
            'path': _text("Đường dẫn Graph API, vd 'act_123/adsets'"),
            'params': {
                'type': 'object',
                'description': 'Tham số query (vd {"fields":"name,status"})',
            },
        },
        required=['path'],
    )
