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

# Apify endpoints and the two public actors (ids as Apify spells them in its URLs).
APIFY = 'https://api.apify.com/v2/acts'
CONNECTOR_ID = 'facebook-monitor'
PAGES_ACTOR = 'apify~facebook-posts-scraper'
GROUPS_ACTOR = 'apify~facebook-groups-scraper'
_RUN_PATH = 'run-sync-get-dataset-items'
_RUN_WAIT_S = 305  # Apify stops a synchronous run at 300 s; leave it room to answer

_GROUP_MARK = '/groups/'
_MAX_POSTS = 50
_TEXT_CAP = 500
_DEFAULT_LIMIT = 20

# The actors do not agree on field names. For every field of a normalised post, the raw names
# that may hold it, best guess first.
_ALIASES = {
    'text': ('text', 'message', 'postText', 'caption'),
    'url': ('url', 'postUrl', 'facebookUrl', 'topLevelUrl'),
    'time': ('time', 'timestamp', 'date', 'publishedTime'),
    'source': ('groupTitle', 'pageName', 'groupUrl', 'facebookId'),
    'shares': ('shares', 'shareCount', 'sharesCount', 'share_count', 'reshareCount'),
    'reactions': ('likes', 'likesCount', 'reactionsCount', 'reactions', 'totalReactionsCount'),
    'comments': ('comments', 'commentsCount', 'commentCount'),
}

_NOT_CONNECTED = (
    "Chưa kết nối Apify. Vào trang Kết nối dữ liệu, chọn 'Theo dõi Facebook (Apify)', đăng ký "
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
    """The server's connection store, or None when this runs outside the server."""
    try:
        import mcp_store
    except Exception:
        return None
    return mcp_store


def _connected_id():
    """Id of the owner's facebook-monitor connection, None when there is none."""
    store = _store()
    rows = store.list_connections() if store is not None else []
    match = next((row for row in rows if row.get('connector_id') == CONNECTOR_ID), None)
    return match['id'] if match else None


def _secrets():
    conn_id = _connected_id()
    store = _store() if conn_id else None
    if store is None:
        return {}
    return store.connection_secrets(conn_id) or {}


def _token():
    return (_secrets().get('apify_token') or '').strip() or None


def _check():
    if _token():
        return None
    return _NOT_CONNECTED


def _failure(reason):
    return {'__error': reason}


def _read_reply(resp):
    """Dataset items from an Apify reply, or the {'__error': ...} that explains why not."""
    try:
        payload = resp.json()
    except Exception:
        return _failure(f'HTTP {resp.status_code}: {resp.text[:200]}')
    if isinstance(payload, list):
        return payload
    problem = payload.get('error') if isinstance(payload, dict) else None
    if problem:
        return _failure(str(problem.get('message') if isinstance(problem, dict) else problem))
    return _failure(f'Apify trả dữ liệu lạ: {str(payload)[:200]}')


async def _run(actor, token, input_obj):
    """Run one actor and wait for it; its dataset items, or {'__error': reason}."""
    import httpx

    try:
        async with httpx.AsyncClient(timeout=_RUN_WAIT_S) as client:
            resp = await client.post(
                f'{APIFY}/{actor}/{_RUN_PATH}', params={'token': token}, json=input_obj
            )
    except Exception as exc:
        return _failure(f'{type(exc).__name__}: {exc}')
    return _read_reply(resp)


def _count(value):
    """A whole count from a number or from digits with thousand marks ('1,234'), else None."""
    if isinstance(value, bool):  # bool is an int subclass but never a count
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        bare = value.strip().replace(',', '').replace('.', '')
        return int(bare) if bare.isdigit() else None
    return None


def _number(post, field):
    counts = (_count(post.get(name)) for name in _ALIASES[field])
    return next((n for n in counts if n is not None), 0)


def _pick(post, field):
    """The first non-empty raw value for `field`, or ''."""
    return next((post[name] for name in _ALIASES[field] if post.get(name)), '')


def _shares(p):
    return _number(p, 'shares')


def _author(post):
    who = post.get('author') or post.get('user')
    if isinstance(who, dict):
        who = who.get('name') or who.get('id')
    return who or ''


def _norm(p):
    """One post in the shape the tool returns, whatever actor produced it."""
    return {
        'text': (_pick(p, 'text') or '')[:_TEXT_CAP],
        'url': _pick(p, 'url'),
        'shares': _shares(p),
        'reactions': _number(p, 'reactions'),
        'comments': _number(p, 'comments'),
        'time': str(_pick(p, 'time')),
        'author': _author(p),
        'source': _pick(p, 'source'),
    }


def _split_urls(val):
    if isinstance(val, str):
        raw = re.split(r'[\s,]+', val)
    elif isinstance(val, list):
        raw = [str(item) for item in val]
    else:
        raw = []
    return [part.strip() for part in raw if part.strip()]


def _bounded(raw, default, low, high=None):
    """`raw` as an int no smaller than `low` (nor above `high`); junk gives `default`."""
    try:
        value = int(raw or default)
    except (TypeError, ValueError):
        return default
    value = max(low, value)
    return value if high is None else min(value, high)


def _error_row(item):
    """A readable line for an error record that an actor mixed into its dataset."""
    note = str(item.get('errorDescription') or '')[:120]
    head = f"{item.get('url') or '?'}: {item.get('error')}"
    return head + (f' - {note}' if note else '')


def _by_actor(urls):
    """Group links go to the groups actor, everything else to the Pages actor."""
    groups = [u for u in urls if _GROUP_MARK in u]
    pages = [u for u in urls if _GROUP_MARK not in u]
    return ((PAGES_ACTOR, pages), (GROUPS_ACTOR, groups))


async def _scrape(token, urls, limit):
    posts, errors = [], []
    for actor, targets in _by_actor(urls):
        if not targets:
            continue
        request = {'startUrls': [{'url': u} for u in targets], 'resultsLimit': limit}
        items = await _run(actor, token, request)
        if isinstance(items, dict) and items.get('__error'):
            errors.append(f"{actor}: {items['__error']}")
            continue
        for item in filter(lambda row: isinstance(row, dict), items):
            # Actors can mix error records into the dataset (not_available when a Page hides its
            # feed from logged-out visitors). Read as posts they would show zero shares and pass
            # a failed scrape off as a good one, so they are reported as errors.
            if item.get('error'):
                errors.append(_error_row(item))
            else:
                posts.append(_norm(item))
    return posts, errors


async def _monitor(args, ctx):
    token = _token()
    if not token:
        return 'ERROR: ' + (_check() or 'chưa kết nối')
    args = args or {}
    urls = _split_urls(args.get('urls') or args.get('url'))
    if not urls:
        return "ERROR: thiếu 'urls' (danh sách link Trang/Nhóm CÔNG KHAI cần theo dõi)."
    limit = _bounded(args.get('limit'), _DEFAULT_LIMIT, 1, 100)
    floor = _bounded(args.get('min_shares'), 0, 0)
    posts, errors = await _scrape(token, urls, limit)
    ranked = sorted(posts, key=lambda post: post['shares'], reverse=True)
    kept = [post for post in ranked if post['shares'] >= floor][:_MAX_POSTS]
    if errors and not kept:
        return 'ERROR: ' + '; '.join(errors)
    return json.dumps({'count': len(kept), 'posts': kept, 'errors': errors}, ensure_ascii=False)


def register(ctx):
    ctx.register_tool(
        name='fb_monitor',
        description=_DESCRIPTION,
        handler=_monitor,
        schema=_SCHEMA,
        min_mode='readonly',
        check_fn=_check,
    )
