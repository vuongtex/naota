"""Bundled plugin: find widely shared posts on PUBLIC Facebook Pages and Groups through Apify.

Scraping with the owner's own cookie would risk a locked account and a VPS IP that Facebook
blocks. Apify carries the proxies and the bot detection instead and hands back each post with its
share, reaction and comment counts. The owner's Facebook account is never touched, so it is safe
to run around the clock on a server. Read only.

Two public actors, no cookie needed, picked by the URL:
  - a link containing '/groups/' goes to apify/facebook-groups-scraper (PUBLIC groups);
  - any other link goes to apify/facebook-posts-scraper (Pages / fanpages).
Private groups need a cookie-aware actor; that is a later step.

The Apify token comes from the "facebook-monitor" connection (free sign-up at apify.com, copy the
Personal API token). Apify bills per scrape, roughly 2.6 USD per 1000 posts on the default actors.
"""

from __future__ import annotations

import json
import re

APIFY = 'https://api.apify.com/v2/acts'
CONNECTOR_ID = 'facebook-monitor'
PAGES_ACTOR = 'apify~facebook-posts-scraper'
GROUPS_ACTOR = 'apify~facebook-groups-scraper'

_GROUP_MARK = '/groups/'
_MAX_POSTS = 50
_TEXT_CAP = 500

# Each normalised field and the raw keys the actors use for it, tried in this order.
_SHARE_KEYS = ('shares', 'shareCount', 'sharesCount', 'share_count', 'reshareCount')
_REACTION_KEYS = ('likes', 'likesCount', 'reactionsCount', 'reactions', 'totalReactionsCount')
_COMMENT_KEYS = ('comments', 'commentsCount', 'commentCount')
_TEXT_KEYS = ('text', 'message', 'postText', 'caption')
_URL_KEYS = ('url', 'postUrl', 'facebookUrl', 'topLevelUrl')
_TIME_KEYS = ('time', 'timestamp', 'date', 'publishedTime')
_SOURCE_KEYS = ('groupTitle', 'pageName', 'groupUrl', 'facebookId')

_NOT_CONNECTED = (
    "Chưa kết nối Apify. Vào trang Kết nối, chọn 'Theo dõi Facebook (Apify)', đăng ký "
    'apify.com rồi dán Personal API token. Sau đó gọi lại tool này.'
)

_DESCRIPTION = (
    'Theo dõi Trang và Nhóm CÔNG KHAI Facebook, tìm bài nhiều share (viral) qua Apify. '
    "urls = danh sách link Trang/Nhóm (chuỗi cách nhau hoặc mảng); URL chứa '/groups/' được "
    'quét bằng actor nhóm, còn lại quét như Trang. limit = số bài/nguồn (mặc định 20); '
    'min_shares = chỉ lấy bài từ ngần này share trở lên. Trả bài kèm share/react/bình luận, '
    'sắp theo share giảm dần. KHÔNG dùng tài khoản cá nhân, chỉ đọc. Tốn phí Apify theo lượt. '
    'LƯU Ý: Trang nào chặn xem feed khi chưa đăng nhập Facebook sẽ trả lỗi not_available - '
    'đó là chặn từ phía Facebook, đổi Trang khác hoặc chờ bản hỗ trợ cookie.'
)

_SCHEMA = {
    'type': 'object',
    'properties': {
        'urls': {
            'type': 'string',
            'description': 'Link Trang/Nhóm công khai, cách nhau bởi dấu phẩy hoặc xuống dòng',
        },
        'limit': {'type': 'integer', 'description': 'Số bài quét mỗi nguồn (mặc định 20)'},
        'min_shares': {
            'type': 'integer',
            'description': 'Chỉ lấy bài có số share >= giá trị này (mặc định 0)',
        },
    },
    'required': ['urls'],
}


def _store():
    """The connection store module, or None when it cannot be imported here."""
    try:
        import mcp_store
    except Exception:
        return None
    return mcp_store


def _connected_id():
    store = _store()
    if store is None:
        return None
    for conn in store.list_connections():
        if conn.get('connector_id') == CONNECTOR_ID:
            return conn['id']
    return None


def _secrets():
    store = _store()
    if store is None:
        return {}
    conn_id = _connected_id()
    if not conn_id:
        return {}
    return store.connection_secrets(conn_id) or {}


def _token():
    value = (_secrets().get('apify_token') or '').strip()
    return value or None


def _check():
    return None if _token() else _NOT_CONNECTED


async def _run(actor, token, input_obj):
    """Run one actor synchronously; return its dataset items or {'__error': reason}."""
    import httpx

    endpoint = f'{APIFY}/{actor}/run-sync-get-dataset-items'
    try:
        # Apify cuts a synchronous run at 300 s, so wait a little longer than that.
        async with httpx.AsyncClient(timeout=305) as client:
            resp = await client.post(endpoint, params={'token': token}, json=input_obj)
    except Exception as exc:
        return {'__error': f'{type(exc).__name__}: {exc}'}
    try:
        payload = resp.json()
    except Exception:
        return {'__error': f'HTTP {resp.status_code}: {resp.text[:200]}'}
    if isinstance(payload, dict) and payload.get('error'):
        err = payload['error']
        detail = err.get('message') if isinstance(err, dict) else err
        return {'__error': str(detail)}
    if isinstance(payload, list):
        return payload
    return {'__error': f'Apify trả dữ liệu lạ: {str(payload)[:200]}'}


def _as_count(value):
    """An integer count from an int/float or a digit string with separators, else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        digits = value.replace(',', '').replace('.', '').strip()
        if digits.isdigit():
            return int(digits)
    return None


def _num(post, *keys):
    for key in keys:
        count = _as_count(post.get(key))
        if count is not None:
            return count
    return 0


def _first(post, keys):
    """The first truthy value among `keys`, or '' when none is set."""
    for key in keys:
        if post.get(key):
            return post[key]
    return ''


def _shares(p):
    return _num(p, *_SHARE_KEYS)


def _norm(p):
    author = p.get('author') or p.get('user')
    if isinstance(author, dict):
        author = author.get('name') or author.get('id')
    return {
        'text': (_first(p, _TEXT_KEYS) or '')[:_TEXT_CAP],
        'url': _first(p, _URL_KEYS),
        'shares': _shares(p),
        'reactions': _num(p, *_REACTION_KEYS),
        'comments': _num(p, *_COMMENT_KEYS),
        'time': str(_first(p, _TIME_KEYS)),
        'author': author or '',
        'source': _first(p, _SOURCE_KEYS),
    }


def _split_urls(val):
    if isinstance(val, list):
        pieces = [str(item).strip() for item in val]
    elif isinstance(val, str):
        pieces = [item.strip() for item in re.split(r'[\s,]+', val)]
    else:
        return []
    return [piece for piece in pieces if piece]


def _int_arg(raw, default, low, high=None):
    """Clamp an integer argument into [low, high]; an unreadable value gives `default`."""
    try:
        number = max(low, int(raw or default))
    except (TypeError, ValueError):
        return default
    return number if high is None else min(high, number)


def _error_row(item):
    """A readable line for an error record that an actor mixed into its dataset."""
    line = f"{item.get('url') or '?'}: {item.get('error')}"
    detail = str(item.get('errorDescription') or '')[:120]
    return f'{line} - {detail}' if detail else line


async def _monitor(args, ctx):
    token = _token()
    if not token:
        return 'ERROR: ' + (_check() or 'chưa kết nối')
    args = args or {}
    urls = _split_urls(args.get('urls') or args.get('url'))
    if not urls:
        return "ERROR: thiếu 'urls' (danh sách link Trang/Nhóm CÔNG KHAI cần theo dõi)."
    limit = _int_arg(args.get('limit'), 20, 1, 100)
    min_shares = _int_arg(args.get('min_shares'), 0, 0)

    plan = (
        (PAGES_ACTOR, [u for u in urls if _GROUP_MARK not in u]),
        (GROUPS_ACTOR, [u for u in urls if _GROUP_MARK in u]),
    )
    posts, errors = [], []
    for actor, targets in plan:
        if not targets:
            continue
        body = {'startUrls': [{'url': u} for u in targets], 'resultsLimit': limit}
        items = await _run(actor, token, body)
        if isinstance(items, dict) and items.get('__error'):
            errors.append(f"{actor}: {items['__error']}")
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            # An actor can slip error records into the dataset (not_available when a Page
            # hides its feed from logged-out visitors). Counting them as empty posts with zero
            # shares made a failed scrape look like a successful one, so report them instead.
            if item.get('error'):
                errors.append(_error_row(item))
                continue
            posts.append(_norm(item))

    kept = sorted(
        (post for post in posts if post['shares'] >= min_shares),
        key=lambda post: post['shares'],
        reverse=True,
    )[:_MAX_POSTS]
    if not kept and errors:
        return 'ERROR: ' + '; '.join(errors)
    return json.dumps({'count': len(kept), 'posts': kept, 'errors': errors}, ensure_ascii=False)


def register(ctx):
    ctx.register_tool(
        name='fb_monitor',
        min_mode='readonly',
        check_fn=_check,
        handler=_monitor,
        description=_DESCRIPTION,
        schema=_SCHEMA,
    )
