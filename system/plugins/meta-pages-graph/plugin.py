"""Bundled plugin: Facebook Pages (fanpages) driven through the Graph API.

Two places can supply the Pages:
- a "facebook-pages" connection. The owner brings their own Facebook App, oauth_mcp handles the
  sign-in and renews the user token about every 60 days, and /me/accounts returns every Page
  that login manages together with a Page token of its own;
- failing that, the Pages linked on the Facebook Messenger card. Those accounts store a Page
  token that does not expire, and that sign-in already asks for pages_manage_posts, so a single
  login serves messages, comments and posts (the owner asked for one place to connect). When a
  "facebook-pages" connection exists it still wins, so older setups keep working unchanged.

Whatever is done on a Page (posts, comments, replies, insights) goes out with that Page's own
token. The personal user token is only ever used to list Pages.

Tools that only read run at `readonly`. Tools that publish (post, photo, album, video, edit,
delete, reply) need `full`, so suggest and auto mode can never trigger them. Media is an http(s)
URL or a file under one of the allowed folders (the vault, the chat upload area). Plain videos are
sent to Meta's graph-video host and appear on the Page once Meta has processed them.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import mimetypes
import re
import tempfile
import time
from contextlib import ExitStack
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

GRAPH = 'https://graph.facebook.com/v25.0'
# The normal Graph host turns video files away; video uploads use this one.
GRAPH_VIDEO = 'https://graph-video.facebook.com/v25.0'
CONNECTOR_ID = 'facebook-pages'
# What `_token()` returns when the only Pages available are those of the Messenger card.
MESSENGER = 'messenger-card'

_NOT_CONNECTED = 'chưa kết nối'


def _server_module(name):
    """A server module by name, or None. Imported on demand so the plugin also loads in a bare
    interpreter (tests, the plugin lister) where those modules do not exist."""
    try:
        return importlib.import_module(name)
    except Exception:
        return None


# =============================================================================================
# Page sources and their tokens
# =============================================================================================


def _connected_ids():
    """Ids of the "facebook-pages" connections that are switched on AND signed in, in the order
    the store keeps them.

    A connection the owner switched off on the Connections page is skipped even when its login
    is still valid (an early version looked at the login only). Every usable connection counts:
    `_pages` merges the Pages all of them can see."""
    store = _server_module('mcp_store')
    oauth = _server_module('oauth_mcp')
    if store is None or oauth is None:
        return []
    return [
        conn['id']
        for conn in store.list_connections()
        if conn.get('connector_id') == CONNECTOR_ID
        and conn.get('enabled', True)
        and oauth.status(conn['id']).get('connected')
    ]


def _connected_id():
    """Id of the first connection `_connected_ids` returns, None when it returns nothing."""
    usable = _connected_ids()
    return usable[0] if usable else None


def _card_page(accounts, bot, account):
    """One Messenger card account as a /me/accounts style row, or None without a Page token."""
    creds = bot.split_credentials(accounts.get_token(account.get('id', '')))
    page_id = creds.get('page_id')
    page_token = creds.get('access_token')
    if not page_id or not page_token:
        return None
    meta = account.get('meta') or {}
    return {
        'id': page_id,
        'name': meta.get('bot_name') or account.get('label') or page_id,
        'category': '',
        'access_token': page_token,
        'tasks': None,
    }


def _messenger_pages():
    """Pages linked on the Messenger card, in the same shape as /me/accounts rows.

    What those accounts store is already a Page token, so Graph is not asked for anything."""
    accounts = _server_module('channel_accounts')
    bot = _server_module('messenger_bot')
    if accounts is None or bot is None:
        return []
    try:
        rows = [
            _card_page(accounts, bot, account)
            for account in accounts.list_accounts(channel='messenger')
        ]
    except Exception:
        return []
    return [row for row in rows if row]


def _check():
    """Gate run before every tool: None as soon as any Page source is available."""
    if _connected_id() or _messenger_pages():
        return None
    return (
        "Chưa nối Fanpage nào. Vào trang Kết nối, thẻ 'Facebook Messenger', bấm Kết nối rồi "
        'Đăng nhập Facebook và tick Trang (một lần dùng cho cả tin nhắn, bình luận và đăng bài). '
        'Sau đó gọi lại tool này.'
    )


async def _token():
    """The credential `_pages` lists Pages with.

    A single connection yields its user token (a string). Several connections yield a tuple of
    their distinct tokens, because each login sees its own Pages and all of them are served.
    Messenger card Pages alone yield `MESSENGER`; no source at all yields None."""
    conn_ids = _connected_ids()
    if not conn_ids:
        return MESSENGER if _messenger_pages() else None
    oauth = importlib.import_module('oauth_mcp')
    bearers = []
    for conn_id in conn_ids:
        # auth_headers renews a token that is near the end of its ~60 day life.
        header = (await oauth.auth_headers(conn_id)).get('Authorization', '') or ''
        value = header.replace('Bearer ', '').strip()
        if value and value not in bearers:
            bearers.append(value)
    if not bearers:
        return None
    return bearers[0] if len(bearers) == 1 else tuple(bearers)


async def _need_token():
    """(token, None) when a source is there, otherwise (None, an ERROR line for the model)."""
    token = await _token()
    if not token:
        return None, 'ERROR: ' + (_check() or _NOT_CONNECTED)
    return token, None


# =============================================================================================
# Graph transport
# =============================================================================================


def _graph_url(path, base=GRAPH):
    return f"{base}/{str(path).lstrip('/')}"


def _as_json(response):
    """Decoded Graph body; a reply that is not JSON is turned into a Graph-style error."""
    try:
        return response.json()
    except Exception:
        return {'error': {'message': f'HTTP {response.status_code}: {response.text[:200]}'}}


def _crash(exc):
    return {'error': {'message': f'{type(exc).__name__}: {exc}'}}


def _failed(reply):
    return isinstance(reply, dict) and bool(reply.get('error'))


def _field(reply, key):
    if isinstance(reply, dict):
        return reply.get(key)
    return None


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False, default=str)


def _with_token(fields, token):
    merged = dict(fields or {})
    merged['access_token'] = token
    return merged


async def _send(verb, url, timeout=30, **request):
    """One HTTP exchange with Graph (or rupload). Never raises: a transport failure comes back
    as a Graph-style error dict, the same way every caller already handles Meta's errors."""
    import httpx

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.request(verb, url, **request)
        return _as_json(response)
    except Exception as exc:
        return _crash(exc)


async def _get(path, params, token):
    return await _send('GET', _graph_url(path), params=_with_token(params, token))


async def _post(path, data, token):
    return await _send('POST', _graph_url(path), data=_with_token(data, token))


async def _delete(path, token):
    return await _send('DELETE', _graph_url(path), params={'access_token': token})


def _scrub(obj):
    """Graph data with every token, secret and signed URL taken out (graph_output)."""
    return importlib.import_module('graph_output').sanitize_graph_output(obj)


_POSTING_HINT = (
    ' (Gợi ý: Trang nối trước bản 1.1.0 chưa có quyền đăng bài. Vào trang Kết nối, thẻ '
    'Facebook Messenger, bấm Kết nối, Đăng nhập Facebook lại và đồng ý quyền '
    'pages_manage_posts.)'
)


def _fmt(d):
    """Turn a Graph reply into the text handed to the model, credentials scrubbed first."""
    clean = _scrub(d)
    if not _failed(clean):
        return _dump(clean)
    problem = clean['error']
    if isinstance(problem, dict):
        detail, code = str(problem.get('message')), str(problem.get('code'))
    else:
        detail, code = str(problem), ''
    text = 'ERROR: Facebook API: ' + detail
    # Pages linked on the Messenger card before 1.1.0 never got the posting permission.
    if 'pages_manage_posts' in detail or code in ('10', '200'):
        text += _POSTING_HINT
    return text


# =============================================================================================
# Scheduled publishing
# =============================================================================================
# A scheduled post must sit in the Page's own calendar (Meta Business Suite) rather than in a
# queue of ours. /feed takes published=false plus scheduled_publish_time, and the pictures of
# such a post are uploaded with temporary=true. Meta wants at least 10 minutes of notice. Its own
# documents disagree on the upper bound, so that one is left for Meta's error to report.
SCHEDULE_MIN_LEAD = 10 * 60
# Delivery takes a few seconds as well: a request for exactly 10 minutes would arrive too late.
_SCHEDULE_SLACK = 60
DEFAULT_TZ = 'Asia/Ho_Chi_Minh'


def _owner_tz():
    """The owner's time zone from Settings, or the default zone outside the server."""
    locale = _server_module('localefmt')
    if locale is not None:
        try:
            return locale.tz()
        except Exception:
            pass
    return ZoneInfo(DEFAULT_TZ)


def _clock_text(epoch):
    """Epoch seconds as the owner's wall clock (HH:MM dd/mm/yyyy), '' when unreadable."""
    try:
        return datetime.fromtimestamp(float(epoch), _owner_tz()).strftime('%H:%M %d/%m/%Y')
    except (TypeError, ValueError, OverflowError, OSError):
        return ''


def _iso_to_epoch(text):
    """ISO date-time text to epoch seconds, None when it cannot be read. A value without an
    offset is taken as the owner's local clock."""
    try:
        moment = datetime.fromisoformat(text.replace('Z', '+00:00').replace('/', '-'))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_owner_tz())
    return moment.timestamp()


def _stamp_of(wanted):
    """`schedule_at` as a float timestamp (seconds or milliseconds), or None."""
    if isinstance(wanted, (int, float)) and not isinstance(wanted, bool):
        return float(wanted)
    text = str(wanted).strip()
    if text.replace('.', '', 1).isdigit():
        return float(text)
    return _iso_to_epoch(text)


def _parse_schedule(args, now=None):
    """Read the `schedule_at` argument of a publishing tool.

    Result: (epoch seconds, None); (None, None) when no time was asked for; or
    (None, 'ERROR: ...'). Takes Unix time in seconds or milliseconds, or ISO text such as
    2026-11-25T09:00 or 2026-11-25 09:00, offset optional (none = the owner's clock)."""
    wanted = (args or {}).get('schedule_at')
    if wanted is None or (isinstance(wanted, str) and not wanted.strip()):
        return None, None
    current = time.time() if now is None else now
    stamp = _stamp_of(wanted)
    if stamp is None:
        return None, (
            "ERROR: không hiểu giờ hẹn '" + str(wanted).strip()[:40] + "'. Dùng dạng "
            '2026-11-25T09:00 (giờ theo múi giờ của bạn) hoặc Unix time.'
        )
    if stamp > 1e12:  # milliseconds
        stamp /= 1000.0
    stamp = int(stamp)
    if stamp >= current + SCHEDULE_MIN_LEAD + _SCHEDULE_SLACK:
        return stamp, None
    shown = _clock_text(stamp) or str(stamp)
    return None, (
        'ERROR: Facebook chỉ nhận giờ hẹn cách bây giờ ít nhất 10 phút. Giờ vừa đưa: '
        f'{shown}, bây giờ: {_clock_text(current)}. Chọn giờ muộn hơn, hoặc bỏ schedule_at để '
        'đăng ngay.'
    )


def _calendar_form(ts):
    """/feed fields that keep a post in the Page's scheduled list until `ts`."""
    return {
        'published': 'false',
        'scheduled_publish_time': str(int(ts)),
        'unpublished_content_type': 'SCHEDULED',
    }


def _note_schedule(answer, ts):
    """Add to a publish answer what the owner needs to find the scheduled post again."""
    if ts:
        answer.update(
            scheduled=True,
            scheduled_publish_time=int(ts),
            scheduled_for=_clock_text(ts),
            note=(
                'Bài đang chờ trong lịch của Trang (Meta Business Suite > Lịch), chưa hiện công '
                'khai. Xem lại bằng fb_page_scheduled; huỷ bằng fb_page_delete với post_id này.'
            ),
        )
    return answer


# =============================================================================================
# Choosing the Page
# =============================================================================================


async def _pages(user_token):
    """The Pages the owner manages, each carrying its access_token: (pages, error).

    Given a tuple of user tokens (several connections, see `_token`), the Pages of every login
    are merged, each Page once. One failing login does not hide the others; an error comes back
    only when no login answered (it used to read the first connection alone)."""
    if isinstance(user_token, (tuple, list)):
        return await _pages_of_many(user_token)
    if user_token == MESSENGER:
        return _messenger_pages(), None
    reply = await _get(
        'me/accounts', {'fields': 'id,name,category,access_token,tasks', 'limit': 200}, user_token
    )
    if _failed(reply):
        return None, _fmt(reply)
    return (reply or {}).get('data') or [], None


async def _pages_of_many(tokens):
    by_id, first_problem = {}, None
    for one_token in tokens:
        found, problem = await _pages(one_token)
        if problem:
            first_problem = first_problem or problem
            continue
        for page in found or []:
            by_id.setdefault(str(page.get('id')), page)
    if first_problem and not by_id:
        return None, first_problem
    return list(by_id.values()), None


def _choose_page(pages, wanted):
    """Pick from the owner's Pages by id or by part of the name: (page, error)."""
    listing = ', '.join(f'{page.get("name")} ({page.get("id")})' for page in pages)
    if not wanted:
        if len(pages) == 1:
            return pages[0], None
        return None, (
            f'ERROR: Bạn có nhiều Trang, cần chỉ rõ page_id hoặc page (tên). Trang: {listing}'
        )
    needle = wanted.lower()
    for page in pages:
        if str(page.get('id')) == wanted or needle in str(page.get('name', '')).lower():
            return page, None
    return None, f"ERROR: Không khớp Trang '{wanted}'. Trang bạn có: {listing}"


async def _resolve_page(args, user_token):
    """The Page to act on: (page_id, page_token, page_name, error).

    `page_id` or `page` (a piece of the name) in args selects one. With neither, a lone Page is
    used directly, while several Pages produce an error listing them for the owner to pick."""
    pages, problem = await _pages(user_token)
    if not problem and not pages:
        problem = (
            'ERROR: Không thấy Trang nào bạn quản lý. Kiểm tra: bạn là Admin của Trang, '
            'và khi đăng nhập Facebook đã TICK chọn Trang đó cho app.'
        )
    page = None
    if not problem:
        opts = args or {}
        wanted = str(opts.get('page_id') or opts.get('page') or '').strip()
        page, problem = _choose_page(pages, wanted)
    if problem:
        return None, None, None, problem
    return page.get('id'), page.get('access_token'), page.get('name'), None


def _page_from_post(args, post_id):
    """Post ids read <page id>_<post id>: with no Page named, target the Page in the id."""
    named = args.get('page_id') or args.get('page')
    if named or '_' not in post_id:
        return args
    return dict(args, page_id=post_id.split('_', 1)[0])


def _clamped_limit(args, fallback):
    try:
        asked = int(args.get('limit') or fallback)
    except (TypeError, ValueError):
        asked = fallback
    else:
        asked = min(100, max(1, asked))
    return asked


def _arg_text(opts, *keys):
    """First non-empty value among `keys`, stripped, or ''."""
    for key in keys:
        value = opts.get(key)
        if value:
            return str(value).strip()
    return ''


# =============================================================================================
# Read-only tools
# =============================================================================================


async def _list(args, ctx):
    token, problem = await _need_token()
    if problem:
        return problem
    pages, problem = await _pages(token)
    if problem:
        return problem
    # The Page tokens never leave the plugin; only harmless fields are shown.
    shown = ('id', 'name', 'category', 'tasks')
    return _dump([{key: page.get(key) for key in shown} for page in pages])


async def _posts(args, ctx):
    token, problem = await _need_token()
    if problem:
        return problem
    page_id, page_token, _name, problem = await _resolve_page(args, token)
    if problem:
        return problem
    query = {
        'fields': 'id,message,story,created_time,permalink_url,comments.summary(true).limit(0)',
        'limit': _clamped_limit(args or {}, 10),
    }
    return _fmt(await _get(f'{page_id}/feed', query, page_token))


async def _comments(args, ctx):
    token, problem = await _need_token()
    if problem:
        return problem
    opts = args or {}
    post_id = _arg_text(opts, 'post_id', 'object_id')
    if not post_id:
        return "ERROR: thiếu 'post_id' (id bài cần đọc bình luận; lấy từ fb_page_posts)."
    opts = _page_from_post(opts, post_id)
    _pid, page_token, _name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    query = {
        'fields': 'id,from,message,created_time,like_count',
        'order': 'reverse_chronological',
        'limit': _clamped_limit(opts, 25),
    }
    return _fmt(await _get(f'{post_id}/comments', query, page_token))


def _with_local_time(item):
    row = dict(item)
    raw_when = item.get('scheduled_publish_time')
    try:
        row['scheduled_publish_time'] = int(float(raw_when))
    except (TypeError, ValueError):
        return row
    row['scheduled_for'] = _clock_text(raw_when)
    return row


def _publish_order(row):
    when = row.get('scheduled_publish_time')
    return when if isinstance(when, int) else 0


async def _scheduled(args, ctx):
    """Posts waiting in the Page's own scheduled list (Business Suite calendar), soonest first."""
    token, problem = await _need_token()
    if problem:
        return problem
    page_id, page_token, page_name, problem = await _resolve_page(args, token)
    if problem:
        return problem
    query = {
        'fields': 'id,message,scheduled_publish_time,created_time,permalink_url',
        'limit': _clamped_limit(args or {}, 25),
    }
    reply = await _get(f'{page_id}/scheduled_posts', query, page_token)
    if _failed(reply):
        return _fmt(reply)
    listed = (reply or {}).get('data') or []
    rows = [_with_local_time(item) for item in listed if isinstance(item, dict)]
    rows.sort(key=_publish_order)
    return _fmt({'page': page_name, 'count': len(rows), 'data': rows})


# =============================================================================================
# Insights (read only)
# =============================================================================================
# For a long time the Messenger card offered an optional read_insights tick that no tool used,
# so reports had no way to say how a Page or a post did. These tools use the same Page token as
# the rest. Meta retires metric names from time to time ("views" replaced older names in Nov
# 2025), so a refused batch is retried one metric at a time, and whatever still works comes back
# along with the list of refused names.
PAGE_METRICS = (
    'page_media_view',
    'page_total_media_view_unique',
    'page_post_engagements',
    'page_follows',
)
POST_METRICS = (
    'post_media_view',
    'post_total_media_view_unique',
    'post_clicks',
    'post_reactions_by_type_total',
)
INSIGHT_PERIODS = ('day', 'week', 'days_28', 'lifetime')
METRIC_CAP = 10
RANGE_CAP_DAYS = 90
_METRIC_RE = re.compile(r'^[a-z][a-z0-9_]{1,63}$')
INSIGHTS_HINT = (
    'Hint: the Page needs the read_insights permission. Tell the owner: Connections page, '
    'Facebook Messenger card, Connect, tick "Read post insights", then Log in with Facebook again.'
)


def _wanted_metrics(args, default):
    """Requested metric names (a list or comma text): checked, de-duplicated, at most 10."""
    asked = (args or {}).get('metrics')
    if isinstance(asked, str):
        asked = asked.split(',')
    names = [str(item).strip().lower() for item in asked or [] if str(item).strip()]
    bad = [name for name in names if not _METRIC_RE.match(name)]
    if bad:
        return None, 'ERROR: invalid metric name: ' + ', '.join(bad[:5])
    return list(dict.fromkeys(names))[:METRIC_CAP] or list(default), None


def _date_window(args):
    """(since, until, error) as YYYY-MM-DD; the default is the 28 days ending today."""
    opts = args or {}
    try:
        until = date.fromisoformat(str(opts['until'])) if opts.get('until') else date.today()
        since = (
            date.fromisoformat(str(opts['since']))
            if opts.get('since')
            else until - timedelta(days=28)
        )
    except ValueError:
        return None, None, 'ERROR: since and until must be YYYY-MM-DD.'
    if since > until:
        return None, None, 'ERROR: since must be before until.'
    if (until - since).days > RANGE_CAP_DAYS:
        return None, None, (
            f'ERROR: Meta returns at most {RANGE_CAP_DAYS} days per call; split the range.'
        )
    return since.isoformat(), until.isoformat(), None


def _flatten_insights(d):
    out = []
    for metric in (d or {}).get('data') or []:
        if not isinstance(metric, dict):
            continue
        series = [
            {'end_time': point.get('end_time'), 'value': point.get('value')}
            for point in metric.get('values') or []
            if isinstance(point, dict)
        ]
        out.append(
            {
                'metric': metric.get('name'),
                'period': metric.get('period'),
                'title': metric.get('title'),
                'values': series,
            }
        )
    return out


async def _fetch_insights(obj, metrics, params, token):
    """Read <obj>/insights for every metric in one call; when Meta refuses the batch, ask for
    each metric on its own. Gives (rows, refused names, error reply or None)."""
    path = f'{obj}/insights'

    async def ask(names):
        return await _get(path, {**params, 'metric': ','.join(names)}, token)

    batch = await ask(metrics)
    if not _failed(batch):
        return _flatten_insights(batch), [], None
    if len(metrics) < 2:
        return [], [], batch
    rows, refused, last_problem = [], [], batch
    for name in metrics:
        single = await ask([name])
        if _failed(single):
            refused.append(name)
            last_problem = single
        else:
            rows.extend(_flatten_insights(single))
    return rows, refused, (None if rows else last_problem)


def _insight_failure(d):
    text = _fmt(d)
    problem = d.get('error') if isinstance(d, dict) else None
    code = str(problem.get('code')) if isinstance(problem, dict) else ''
    if code in ('10', '200') or 'read_insights' in text or 'permission' in text.lower():
        # Replace the posting hint that _fmt may have appended with the insights one.
        text = text.split(' (Gợi ý:')[0] + ' (' + INSIGHTS_HINT + ')'
    return text


def _insight_window(opts, post_id):
    """Graph params that set the time span: (params, error)."""
    if post_id:
        return {'period': 'lifetime'}, None
    period = str(opts.get('period') or 'day').strip().lower()
    if period not in INSIGHT_PERIODS:
        return None, 'ERROR: period must be one of: ' + ', '.join(INSIGHT_PERIODS)
    since, until, problem = _date_window(opts)
    if problem:
        return None, problem
    return {'period': period, 'since': since, 'until': until}, None


async def _insights(args, ctx):
    token, problem = await _need_token()
    if problem:
        return problem
    opts = dict(args or {})
    post_id = _arg_text(opts, 'post_id')
    if post_id:
        opts = _page_from_post(opts, post_id)
    metrics, problem = _wanted_metrics(opts, POST_METRICS if post_id else PAGE_METRICS)
    if problem:
        return problem
    page_id, page_token, page_name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    window, problem = _insight_window(opts, post_id)
    if problem:
        return problem
    target = post_id or page_id
    rows, refused, failure = await _fetch_insights(target, metrics, window, page_token)
    if failure is not None:
        return _insight_failure(failure)
    report = {'page': {'id': page_id, 'name': page_name}, 'object': target, **window}
    report['metrics'] = rows
    if refused:
        report['refused_metrics'] = refused
        report['note'] = (
            'Meta refused these metrics (deprecated, misspelled, or not available for this '
            'object); the other metrics are valid.'
        )
    return _dump(_scrub(report))


# =============================================================================================
# Media files: the vault and the chat upload area only
# =============================================================================================


def _upload_roots(cctx):
    """Folders a media file may be taken from: the working vault, and STATE_DIR/.staging where
    pictures and videos pasted into the dashboard chat land. Those were just sent by the owner,
    so publishing them is fine; the rest of the disk stays out of reach. Telegram uploads are
    saved under <vault>/inbox/telegram, which the vault root already covers."""
    roots = []
    vault = getattr(cctx, 'vault_root', None)
    if vault:
        try:
            roots.append(Path(vault).resolve())
        except OSError:
            pass
    config = _server_module('config')
    if config is not None and hasattr(config, 'STATE_DIR'):
        try:
            roots.append((Path(config.STATE_DIR) / '.staging').resolve())
        except Exception:
            pass
    return roots


def _find_inside(reference, roots):
    """The file `reference` names inside one of `roots`, or None. Relative references are tried
    under each root in turn; an absolute one has to fall inside a root. The containment test is
    a plain text prefix, as the media check has always done."""
    given = Path(reference)
    for root in roots:
        candidate = given.resolve() if given.is_absolute() else (root / reference).resolve()
        if str(candidate).startswith(str(root)) and candidate.is_file():
            return candidate
    return None


def _resolve_media(reference, cctx):
    """Media reference to (url, path, error); on success exactly one of url and path is set.

    http(s) links are used as given. Local files must live under an allowed root: the plugin may
    run with full rights, which is no reason to let it publish any file on the disk."""
    reference = str(reference or '').strip()
    if not reference:
        return None, None, 'ERROR: thiếu đường dẫn file hoặc URL http(s) của media.'
    if reference.startswith(('http://', 'https://')):
        return reference, None, None
    roots = _upload_roots(cctx)
    if not roots:
        return None, None, 'ERROR: không xác định được vault/vùng nhận file để tìm media.'
    try:
        found = _find_inside(reference, roots)
    except OSError as exc:
        return None, None, f'ERROR: không đọc được đường dẫn ({type(exc).__name__}).'
    if found is not None:
        return None, found, None
    return None, None, (
        f"ERROR: không thấy '{reference}' trong vault hay vùng nhận file của chat. "
        'File phải nằm trong vault, hoặc là file vừa gửi qua khung chat/Telegram.'
    )


async def _post_multipart(path_in_graph, files, data, token, base=GRAPH, timeout=900):
    """Multipart POST to Graph. `files` maps a form field to a local path; an empty map sends
    the form alone (a video given by file_url plus its cover, for instance)."""
    try:
        with ExitStack() as handles:
            uploads = {
                field: (
                    Path(local).name,
                    handles.enter_context(open(local, 'rb')),
                    mimetypes.guess_type(str(local))[0] or 'application/octet-stream',
                )
                for field, local in (files or {}).items()
            }
            return await _send(
                'POST',
                _graph_url(path_in_graph, base),
                timeout=timeout,
                data=_with_token(data, token),
                files=uploads or None,
            )
    except Exception as exc:
        return _crash(exc)


async def _post_file(path_in_graph, file_path, data, token, base=GRAPH, timeout=900):
    """Upload one local file as `source` (videos pass base=GRAPH_VIDEO; the timeout is long)."""
    return await _post_multipart(
        path_in_graph, {'source': file_path}, data, token, base=base, timeout=timeout
    )


# =============================================================================================
# Publishing tools
# =============================================================================================


async def _publish(args, ctx):
    token, problem = await _need_token()
    if problem:
        return problem
    opts = args or {}
    form = {}
    for key in ('message', 'link'):
        value = _arg_text(opts, key)
        if value:
            form[key] = value
    if not form:
        return "ERROR: cần 'message' (nội dung bài) hoặc 'link'."
    when, problem = _parse_schedule(opts)
    if problem:
        return problem
    page_id, page_token, page_name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    if when:
        form.update(_calendar_form(when))
    reply = await _post(f'{page_id}/feed', form, page_token)
    if _failed(reply):
        return _fmt(reply)
    answer = {'ok': True, 'page': page_name, 'post_id': _field(reply, 'id')}
    return _dump(_note_schedule(answer, when))


def _is_webp(path):
    with open(path, 'rb') as handle:
        head = handle.read(12)
    return head[:4] == b'RIFF' and head[8:] == b'WEBP'


def _page_picture(path, folder):
    """`path`, or a JPEG/PNG copy of it in `folder` when it is a WebP: Page photos do not take WebP.

    See-through pictures become PNG, the rest JPEG. An animated WebP keeps its first frame. When the
    copy cannot be made the original goes out and Facebook gives its own answer."""
    try:
        if not _is_webp(path):
            return path
        from PIL import Image, ImageOps

        with Image.open(path) as opened:
            picture = ImageOps.exif_transpose(opened).convert('RGBA')
        clear = picture.getchannel('A').getextrema()[0] < 255
        copy = Path(folder) / (Path(path).stem + ('.png' if clear else '.jpg'))
        if clear:
            picture.save(copy, 'PNG', optimize=True)
        else:
            picture.convert('RGB').save(copy, 'JPEG', quality=92, subsampling=0)
        return copy
    except Exception:  # noqa: BLE001
        return path


async def _fetched_webp(url, folder):
    """A .webp link downloaded into `folder`, or None to hand Facebook the link as before."""
    fetch = _server_module('packs_fetch')
    if fetch is None or not re.search(r'\.webp($|[?#])', url, re.I):
        return None
    try:
        target = Path(folder) / 'anh.webp'
        target.write_bytes(await fetch.tai(url))
        return target
    except Exception:  # noqa: BLE001
        return None


async def _send_photo(page_id, form, url, path, page_token):
    """One picture to the Page's /photos, as JPEG or PNG when it was a WebP."""
    endpoint = f'{page_id}/photos'
    with tempfile.TemporaryDirectory(prefix='naota-fb-') as folder:
        if url:
            path = await _fetched_webp(url, folder)
        if not path:
            return await _post(endpoint, {**form, 'url': url}, page_token)
        ready = await asyncio.to_thread(_page_picture, path, folder)
        return await _post_file(endpoint, ready, form, page_token)


async def _stage_photo(page_id, page_token, url, path, temporary=False):
    """Upload a picture without publishing it: (photo id, None) or (None, 'ERROR: ...').

    temporary=True marks pictures meant for a scheduled post: Meta requires it there and
    discards an unused one after about a day."""
    form = {'published': 'false', **({'temporary': 'true'} if temporary else {})}
    reply = await _send_photo(page_id, form, url, path, page_token)
    if _failed(reply):
        return None, _fmt(reply)
    photo_id = _field(reply or {}, 'id')
    if not photo_id:
        return None, 'ERROR: Facebook không trả id cho ảnh.'
    return photo_id, None


async def _feed_post_with(page_id, page_token, page_name, photo_ids, caption, ts=None):
    """One /feed post carrying the staged pictures, published now or scheduled for `ts`."""
    form = {'message': caption} if caption else {}
    form.update(
        (f'attached_media[{index}]', json.dumps({'media_fbid': photo_id}))
        for index, photo_id in enumerate(photo_ids)
    )
    if ts:
        form.update(_calendar_form(ts))
    reply = await _post(f'{page_id}/feed', form, page_token)
    if _failed(reply):
        return _fmt(reply)
    answer = {'ok': True, 'page': page_name, 'photos': len(photo_ids)}
    answer['post_id'] = _field(reply, 'id')
    return _dump(_note_schedule(answer, ts))


async def _publish_photo(args, cctx):
    token, problem = await _need_token()
    if problem:
        return problem
    opts = args or {}
    url, path, problem = _resolve_media(opts.get('photo') or opts.get('image') or '', cctx)
    if problem:
        return problem
    when, problem = _parse_schedule(opts)
    if problem:
        return problem
    page_id, page_token, page_name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    caption = _arg_text(opts, 'message', 'caption')
    if when:
        # Meta's documented route for a scheduled photo: a /feed post holding it, an album of one.
        photo_id, problem = await _stage_photo(page_id, page_token, url, path, temporary=True)
        if problem:
            return problem
        return await _feed_post_with(page_id, page_token, page_name, [photo_id], caption, when)
    form = {'caption': caption} if caption else {}
    reply = await _send_photo(page_id, form, url, path, page_token)
    if _failed(reply):
        return _fmt(reply)
    answer = {'ok': True, 'page': page_name}
    answer['photo_id'] = _field(reply, 'id')
    answer['post_id'] = _field(reply, 'post_id')
    return _dump(answer)


async def _publish_album(args, cctx):
    """Several pictures in ONE post: each is staged unpublished to get an id, then a single /feed
    post attaches them all (attached_media). Meta caps a post at 10 pictures."""
    token, problem = await _need_token()
    if problem:
        return problem
    opts = args or {}
    refs = opts.get('photos') or []
    if isinstance(refs, str):  # models like to send one comma separated string
        refs = [part.strip() for part in refs.split(',') if part.strip()]
    count = len(refs)
    if count < 2:
        return "ERROR: album cần ít nhất 2 ảnh trong 'photos' (1 ảnh thì dùng fb_page_photo)."
    if count > 10:
        return f'ERROR: Meta cho tối đa 10 ảnh một bài, đang có {count}. Bớt lại hoặc chia 2 bài.'
    when, problem = _parse_schedule(opts)
    if problem:
        return problem
    page_id, page_token, page_name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    photo_ids = []
    for position, ref in enumerate(refs, start=1):
        url, path, problem = _resolve_media(ref, cctx)
        if problem:
            return f'{problem} (ảnh thứ {position}: {str(ref)[:80]})'
        photo_id, problem = await _stage_photo(page_id, page_token, url, path, temporary=bool(when))
        if problem:
            return f'{problem} (ảnh thứ {position})'
        photo_ids.append(photo_id)
    caption = _arg_text(opts, 'message')
    return await _feed_post_with(page_id, page_token, page_name, photo_ids, caption, when)


# Video cover: an uploaded picture of at most 10MB (Meta's thumbnail limit).
COVER_MAX_BYTES = 10 * 1024 * 1024
COVER_SUFFIXES = ('.jpg', '.jpeg', '.png')
# Reels upload through rupload, on the same API version as GRAPH.
RUPLOAD = 'https://rupload.facebook.com/video-upload/' + GRAPH.rsplit('/', 1)[-1]
REEL_PIECE = 1024 * 1024


async def _file_chunks(path, size=REEL_PIECE):
    """Stream the file 1MB at a time, each read done in a worker thread: a big Reel is never
    loaded whole and the event loop keeps running."""
    with open(path, 'rb') as stream:
        while True:
            piece = await asyncio.to_thread(stream.read, size)
            if not piece:
                return
            yield piece


def _cover_file(cover_ref, cctx):
    """Video cover to (path, error). It must be a .jpg/.png under the same allowed roots as media;
    an empty reference just means no cover."""
    cover_ref = str(cover_ref or '').strip()
    if not cover_ref:
        return None, None
    if cover_ref.startswith(('http://', 'https://')):
        return None, (
            'ERROR: thumbnail phải là file ảnh trong vault (Facebook nhận ảnh bìa dạng file '
            'tải lên, không nhận link).'
        )
    _url, path, problem = _resolve_media(cover_ref, cctx)
    if problem:
        return None, problem
    if path.suffix.lower() not in COVER_SUFFIXES:
        return None, 'ERROR: thumbnail phải là ảnh .jpg hoặc .png.'
    if path.stat().st_size > COVER_MAX_BYTES:
        return None, 'ERROR: thumbnail quá 10MB (giới hạn của Facebook). Hãy xuất .jpg nhẹ hơn.'
    return path, None


async def _rupload(video_id, path, url, token):
    """Step two of a Reel: give rupload the video, as a file_url header or a streamed body."""
    headers = {'Authorization': f'OAuth {token}'}
    if url:
        headers['file_url'] = url
        body = {}
    else:
        try:
            size = str(path.stat().st_size)
        except OSError as exc:
            # The file vanished between the check and the upload: an error reply, never a raise.
            return _crash(exc)
        headers.update({'offset': '0', 'file_size': size, 'Content-Length': size})
        body = {'content': _file_chunks(path)}
    return await _send('POST', f'{RUPLOAD}/{video_id}', timeout=900, headers=headers, **body)


async def _apply_cover(video_id, cover, page_token):
    """Make `cover` the preferred thumbnail of a Page video: None when done, else error text."""
    reply = await _post_file(
        f'{video_id}/thumbnails', cover, {'is_preferred': 'true'}, page_token, base=GRAPH
    )
    if _failed(reply):
        return _fmt(reply)
    return None


def _text_fields(**values):
    return {key: value for key, value in values.items() if value}


async def _reel_flow(page_id, page_token, page_name, url, path, cover, desc, title):
    """Reels: open an upload session, rupload the video, set the cover, finish as PUBLISHED."""
    started = await _post(f'{page_id}/video_reels', {'upload_phase': 'start'}, page_token)
    if _failed(started):
        return _fmt(started)
    video_id = (started or {}).get('video_id')
    if not video_id:
        return 'ERROR: Facebook không trả video_id khi mở phiên tải Reel.'
    sent = await _rupload(video_id, path, url, page_token)
    uploaded = isinstance(sent, dict) and sent.get('success') and not sent.get('error')
    if not uploaded:
        if not _failed(sent):
            sent = {'error': {'message': f'tải video Reel lên lỗi: {sent}'}}
        return _fmt(sent)
    cover_problem = await _apply_cover(video_id, cover, page_token) if cover else None
    finish = {'upload_phase': 'finish', 'video_id': video_id, 'video_state': 'PUBLISHED'}
    finish.update(_text_fields(description=desc, title=title))
    finished = await _post(f'{page_id}/video_reels', finish, page_token)
    if _failed(finished):
        return _fmt(finished)
    if cover and cover_problem:
        # Meta may reject the cover while the video is still processing; one more try now.
        cover_problem = await _apply_cover(video_id, cover, page_token)
    answer = {
        'ok': True,
        'page': page_name,
        'kind': 'reel',
        'video_id': video_id,
        'note': 'Reel xử lý nền vài phút rồi mới hiện trên Trang.',
    }
    if cover:
        answer['thumbnail'] = f'chưa gắn được: {cover_problem}' if cover_problem else 'đã gắn'
    return _dump(answer)


async def _publish_video(args, cctx):
    token, problem = await _need_token()
    if problem:
        return problem
    opts = args or {}
    url, path, problem = _resolve_media(opts.get('video') or '', cctx)
    if problem:
        return problem
    cover, problem = _cover_file(opts.get('thumbnail') or opts.get('thumb') or '', cctx)
    if problem:
        return problem
    page_id, page_token, page_name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    desc = _arg_text(opts, 'message', 'description')
    title = _arg_text(opts, 'title')
    if opts.get('reel') in (True, 'true', '1', 1):
        return await _reel_flow(page_id, page_token, page_name, url, path, cover, desc, title)
    form = _text_fields(description=desc, title=title)
    endpoint = f'{page_id}/videos'
    attachments = {}
    if url:
        form['file_url'] = url
    else:
        attachments['source'] = path
    if cover:
        attachments['thumb'] = cover
    if not attachments:
        reply = await _post(endpoint, form, page_token)
    elif cover:
        reply = await _post_multipart(endpoint, attachments, form, page_token, base=GRAPH_VIDEO)
    else:
        reply = await _post_file(endpoint, path, form, page_token, base=GRAPH_VIDEO)
    if _failed(reply):
        return _fmt(reply)
    answer = {
        'ok': True,
        'page': page_name,
        'video_id': _field(reply, 'id'),
        'note': 'Video Facebook xử lý nền vài phút rồi mới hiện trên Trang.',
    }
    if cover:
        answer['thumbnail'] = 'đã gửi kèm'
    return _dump(answer)


def _odd_reply(reply):
    return 'Facebook trả về khác thường: ' + str(reply)[:120]


async def _edit_post(args, cctx):
    """Swap the TEXT of a published post. Meta allows only the message to change; attached
    pictures or video stay as they are (changing those means delete and repost, never silently)."""
    token, problem = await _need_token()
    if problem:
        return problem
    opts = args or {}
    post_id = _arg_text(opts, 'post_id')
    new_text = _arg_text(opts, 'message')
    if not post_id:
        return "ERROR: thiếu 'post_id' (id bài cần sửa, lấy từ fb_page_posts)."
    if not new_text:
        return "ERROR: thiếu 'message' (nội dung MỚI thay cho nội dung cũ)."
    opts = _page_from_post(opts, post_id)
    _pid, page_token, page_name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    reply = await _post(post_id, {'message': new_text}, page_token)
    if _failed(reply):
        return _fmt(reply)
    done = isinstance(reply, dict) and bool(reply.get('success') is True or reply.get('id'))
    result = {'ok': done, 'page': page_name, 'post_id': post_id}
    result['note'] = '' if done else _odd_reply(reply)
    return _dump(result)


def _short(text, limit=300):
    return text if len(text) <= limit else text[:limit] + '…'


async def _delete_post(args, cctx):
    """Remove a Page post for good: Pages have no trash, so it cannot be undone. The post is read
    first, which proves it exists on this Page and lets its text be handed back so the owner can
    compare, and repost it after a mistake."""
    token, problem = await _need_token()
    if problem:
        return problem
    opts = args or {}
    post_id = _arg_text(opts, 'post_id')
    if not post_id:
        return "ERROR: thiếu 'post_id' (id bài cần xoá, lấy từ fb_page_posts)."
    opts = _page_from_post(opts, post_id)
    _pid, page_token, page_name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    before = await _get(post_id, {'fields': 'id,message,created_time,permalink_url'}, page_token)
    if _failed(before):
        # Not found, or not this Page's: nothing has been removed.
        return _fmt(before)
    reply = await _delete(post_id, page_token)
    if _failed(reply):
        return _fmt(reply)
    gone = isinstance(reply, dict) and reply.get('success') is True
    snapshot = before or {}
    return _dump(
        {
            'ok': gone,
            'page': page_name,
            'post_id': post_id,
            'noi_dung_da_xoa': _short(str(snapshot.get('message') or '')),
            'created_time': snapshot.get('created_time'),
            'note': 'Đã xoá hẳn, KHÔNG khôi phục được.' if gone else _odd_reply(reply),
        }
    )


async def _reply(args, ctx):
    token, problem = await _need_token()
    if problem:
        return problem
    opts = args or {}
    target = _arg_text(opts, 'comment_id', 'object_id', 'post_id')
    message = _arg_text(opts, 'message')
    if not target:
        return (
            "ERROR: thiếu 'comment_id' (bình luận cần trả lời) hoặc 'post_id' "
            '(để bình luận vào bài).'
        )
    if not message:
        return "ERROR: thiếu 'message' (nội dung trả lời)."
    _pid, page_token, page_name, problem = await _resolve_page(opts, token)
    if problem:
        return problem
    reply = await _post(f'{target}/comments', {'message': message}, page_token)
    if _failed(reply):
        return _fmt(reply)
    return _dump({'ok': True, 'page': page_name, 'reply_id': _field(reply, 'id')})


# =============================================================================================
# Tool registration
# =============================================================================================


def _text(description):
    return {'type': 'string', 'description': description}


def _schema(properties, required=None):
    schema = {'type': 'object', 'properties': properties}
    if required:
        schema['required'] = list(required)
    return schema


_PAGE_ID_SINGLE = _text('id Trang (bỏ trống nếu chỉ có 1 Trang)')
_PAGE_BY_NAME = _text('tên Trang (thay cho page_id)')
_PAGE_OPTIONAL = _text('tên Trang (tuỳ chọn)')
_SCHEDULE_AT = _text(
    'Hẹn giờ đăng (tuỳ chọn): 2026-11-25T09:00 theo múi giờ của bạn, hoặc Unix time. '
    'Ít nhất 10 phút nữa. Bỏ trống = đăng ngay'
)


def _tool_table():
    """(name, min_mode, handler, description, schema) of every tool, in registration order."""
    pick_page = {'page_id': _PAGE_ID_SINGLE, 'page': _PAGE_BY_NAME}
    return [
        (
            'fb_pages_list',
            'readonly',
            _list,
            'Liệt kê các Trang/Fanpage Facebook bạn quản lý (id, tên, hạng mục, quyền). '
            'Gọi đầu tiên để lấy id/tên Trang cho các tool khác. KHÔNG lộ token của Trang.',
            _schema({}),
        ),
        (
            'fb_page_posts',
            'readonly',
            _posts,
            'Đọc các bài GẦN ĐÂY trên một Trang của bạn (id bài, nội dung, thời gian, link, '
            'số bình luận). Bỏ trống page nếu chỉ có 1 Trang; nhiều Trang thì truyền page_id '
            'hoặc page (tên).',
            _schema(
                {
                    **pick_page,
                    'limit': {'type': 'integer', 'description': 'Số bài tối đa (mặc định 10)'},
                }
            ),
        ),
        (
            'fb_page_comments',
            'readonly',
            _comments,
            'Đọc bình luận của MỘT bài trên Trang (người bình luận, nội dung, thời gian). '
            'Cần post_id lấy từ fb_page_posts. Trang tự suy từ post_id; nhiều Trang thì '
            'truyền thêm page_id/page nếu cần.',
            _schema(
                {
                    'post_id': _text('id bài cần đọc bình luận (từ fb_page_posts)'),
                    'page_id': _text('id Trang (thường không cần, suy từ post_id)'),
                    'page': _PAGE_OPTIONAL,
                    'limit': {
                        'type': 'integer',
                        'description': 'Số bình luận tối đa (mặc định 25)',
                    },
                },
                ['post_id'],
            ),
        ),
        (
            'fb_page_scheduled',
            'readonly',
            _scheduled,
            'Đọc các bài ĐANG CHỜ ĐĂNG (đã hẹn giờ) trong lịch của một Trang: id bài, nội '
            'dung, giờ sẽ đăng. Dùng để đối chiếu lịch đăng hay tìm post_id cần huỷ '
            '(fb_page_delete) hoặc sửa chữ (fb_page_edit). Bỏ trống page nếu chỉ có 1 Trang.',
            _schema(
                {
                    **pick_page,
                    'limit': {'type': 'integer', 'description': 'Số bài tối đa (mặc định 25)'},
                }
            ),
        ),
        (
            'fb_page_insights',
            'readonly',
            _insights,
            'Read INSIGHTS of a Facebook Page or of one post: views, viewers, engagement, '
            'follows, clicks, reactions. Without post_id: Page metrics per day/week/28 days '
            'between since and until (default the last 28 days, at most 90). With post_id '
            "(from fb_page_posts): that post's lifetime metrics. `metrics` picks other Graph "
            'API metric names. Needs the read_insights permission (the "Read post insights" '
            'tick when connecting the Page on the Facebook Messenger card). Read only.',
            _schema(
                {
                    'page_id': _text('Page id (leave empty with a single Page)'),
                    'page': _text('Page name (instead of page_id)'),
                    'post_id': _text("Post id (from fb_page_posts) for that post's insights"),
                    'metrics': {
                        'type': 'array',
                        'items': {'type': 'string'},
                        'description': 'Graph API metric names (up to 10). Empty = the default set',
                    },
                    'period': {
                        'type': 'string',
                        'enum': list(INSIGHT_PERIODS),
                        'description': 'Page insights only: day (default), week, days_28, lifetime',
                    },
                    'since': _text('Start date YYYY-MM-DD (Page insights)'),
                    'until': _text('End date YYYY-MM-DD (Page insights)'),
                }
            ),
        ),
        (
            'fb_page_post',
            'full',
            _publish,
            'ĐĂNG một bài lên Trang của bạn - hành động THẬT, công khai. Cần message (nội '
            'dung) và/hoặc link. schedule_at = hẹn giờ: bài nằm trong lịch của Trang (Meta '
            'Business Suite) tới giờ đó. Bỏ trống page nếu chỉ có 1 Trang; nhiều Trang thì '
            'truyền page_id/page.',
            _schema(
                {
                    'message': _text('Nội dung bài đăng'),
                    'link': _text('Link đính kèm (tuỳ chọn)'),
                    'schedule_at': _SCHEDULE_AT,
                    **pick_page,
                }
            ),
        ),
        (
            'fb_page_photo',
            'full',
            _publish_photo,
            'ĐĂNG ẢNH lên Trang của bạn - hành động THẬT, công khai. photo = đường dẫn file '
            'ảnh trong vault (vd attachments/anh.jpg) hoặc URL http(s). message = caption tuỳ '
            'chọn. schedule_at = hẹn giờ đăng (vào lịch của Trang). Bỏ trống page nếu chỉ có '
            '1 Trang.',
            _schema(
                {
                    'photo': _text('Đường dẫn ảnh trong vault hoặc URL http(s)'),
                    'message': _text('Caption cho ảnh (tuỳ chọn)'),
                    'schedule_at': _SCHEDULE_AT,
                    **pick_page,
                },
                ['photo'],
            ),
        ),
        (
            'fb_page_album',
            'full',
            _publish_album,
            'ĐĂNG ALBUM: nhiều ảnh (2-10) gom vào MỘT bài trên Trang - hành động THẬT, công '
            'khai. photos = danh sách đường dẫn ảnh trong vault hoặc URL http(s). message = '
            'caption chung. schedule_at = hẹn giờ đăng (vào lịch của Trang). Một ảnh thì dùng '
            'fb_page_photo.',
            _schema(
                {
                    'photos': {
                        'type': 'array',
                        'items': {'type': 'string'},
                        'description': '2-10 ảnh: đường dẫn trong vault hoặc URL http(s)',
                    },
                    'message': _text('Caption chung của album (tuỳ chọn)'),
                    'schedule_at': _SCHEDULE_AT,
                    **pick_page,
                },
                ['photos'],
            ),
        ),
        (
            'fb_page_edit',
            'full',
            _edit_post,
            'SỬA nội dung chữ của một bài ĐÃ ĐĂNG trên Trang - hành động THẬT. Cần post_id '
            '(từ fb_page_posts) và message MỚI thay toàn bộ nội dung cũ. Meta không cho đổi '
            'ảnh/video đã đính kèm, chỉ đổi được chữ - muốn đổi ảnh thì đăng bài mới rồi '
            'fb_page_delete bài cũ.',
            _schema(
                {
                    'post_id': _text('id bài cần sửa (từ fb_page_posts)'),
                    'message': _text('Nội dung MỚI thay cho nội dung cũ'),
                    'page_id': _text('id Trang (thường tự suy từ post_id)'),
                    'page': _PAGE_OPTIONAL,
                },
                ['post_id', 'message'],
            ),
        ),
        (
            'fb_page_video',
            'full',
            _publish_video,
            'ĐĂNG VIDEO lên Trang của bạn - hành động THẬT, công khai. video = đường dẫn file '
            'video trong vault hoặc URL http(s) (tối đa cỡ 1GB). message = mô tả, title = '
            'tiêu đề, thumbnail = ảnh bìa .jpg/.png trong vault (tối đa 10MB, cùng tỉ lệ với '
            'video), đều tuỳ chọn. reel=true đăng dạng Reels (video dọc 9:16, 3-90 giây). '
            'Facebook xử lý nền vài phút mới hiện bài. Bỏ trống page nếu chỉ có 1 Trang.',
            _schema(
                {
                    'video': _text('Đường dẫn video trong vault hoặc URL http(s)'),
                    'thumbnail': _text(
                        'Ảnh bìa .jpg/.png trong vault, hiện mặc định khi video lên (tuỳ chọn)'
                    ),
                    'reel': {
                        'type': 'boolean',
                        'description': 'true = đăng dạng Reels (video dọc 3-90 giây)',
                    },
                    'message': _text('Mô tả video (tuỳ chọn)'),
                    'title': _text('Tiêu đề video (tuỳ chọn)'),
                    **pick_page,
                },
                ['video'],
            ),
        ),
        (
            'fb_page_delete',
            'full',
            _delete_post,
            'XOÁ HẲN một bài đã đăng trên Trang - hành động THẬT, KHÔNG HOÀN TÁC ĐƯỢC (Trang '
            'không có thùng rác). Cần post_id từ fb_page_posts. CHỈ gọi khi người dùng nói rõ '
            "muốn xoá đúng bài đó; đừng tự xoá để 'dọn dẹp'. Xoá xong trả lại đoạn nội dung "
            'vừa xoá để đối chiếu.',
            _schema(
                {
                    'post_id': _text('id bài cần xoá (từ fb_page_posts)'),
                    'page_id': _text('id Trang (thường tự suy từ post_id)'),
                    'page': _PAGE_OPTIONAL,
                },
                ['post_id'],
            ),
        ),
        (
            'fb_page_reply',
            'full',
            _reply,
            'TRẢ LỜI một bình luận, hoặc bình luận vào một bài - hành động THẬT, công khai. '
            'Cần message và comment_id (trả lời bình luận) HOẶC post_id (bình luận vào bài). '
            'Nhiều Trang thì truyền page_id/page.',
            _schema(
                {
                    'message': _text('Nội dung trả lời'),
                    'comment_id': _text('id bình luận cần trả lời'),
                    'post_id': _text('id bài (bình luận thẳng vào bài thay vì trả lời 1 comment)'),
                    'page_id': _text('id Trang (khi có nhiều Trang)'),
                    'page': _text('tên Trang (khi có nhiều Trang)'),
                },
                ['message'],
            ),
        ),
    ]


def register(ctx):
    for name, mode, handler, description, schema in _tool_table():
        ctx.register_tool(
            name=name,
            description=description,
            handler=handler,
            schema=schema,
            min_mode=mode,
            check_fn=_check,
        )
