"""The bundled duplicate post guard, loaded by the real plugin host and driven through its two hooks.

The book in LEGACY was written by the plugin of 1.176.0; only its times are moved to now.

    python tests/run.py post_guard_wiring
"""

from _paths import ROOT  # noqa: F401
import asyncio, json, os, tempfile, time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='post-guard-')

import plugins_host, turn_context  # noqa: E402

POST = 'Mẻ gốm men rạn vừa ra lò sáng nay, mỗi chiếc một vân không chiếc nào giống chiếc nào cả nhé cả nhà mình ơi #gomsu'
START = 'mẻ gốm men rạn vừa ra lò sáng nay, mỗi chiếc một vân không chiếc nào giống chiếc'
LEGACY = {
    '6683f77e48b08311509606bc': {
        't': 0, 'state': 'done', 'platform': 'facebook', 'slug': 'fb_page_video', 'preview': START,
    }
}
MULTI = 'composio__COMPOSIO_MULTI_EXECUTE_TOOL'
LIVE = json.dumps({'successful': True, 'data': {'id': '12_34'}})
NATIVE_LIVE = json.dumps({'ok': True, 'page': 'Gốm Nhà Mây', 'post_id': '1_2'})
folder = plugins_host._PLUGIN_DATA_DIR / 'chong-dang-trung'
failures = []


def check(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  {note}' if note and not passed else ''))
    if not passed:
        failures.append(label)


def fresh(book=None):
    """Empty (or given) book, and a newly loaded plugin as after a restart."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        old.unlink()
    if book is not None:
        (folder / 'da-dang.json').write_text(json.dumps(book, ensure_ascii=False), encoding='utf-8')
    plugins_host.invalidate()


def send(tool, args, result=LIVE):
    """One call through the host's hooks: (did the tool run, what the model read)."""
    ran = []

    async def tool_call(_args):
        ran.append(True)
        return result

    token = turn_context.bind(turn_context.make('dashboard', chat_id='s1', la_chu=True, session_id='s1'))
    try:
        reply = asyncio.run(plugins_host.wrap_with_hooks(tool, tool_call, 'full', None)(args))
    finally:
        turn_context.reset(token)
    return bool(ran), str(reply)


def batch(slug, **arguments):
    return MULTI, {'tools': [{'tool_slug': slug, 'arguments': arguments}]}


def twice(first, second, result=LIVE):
    fresh()
    return send(*first, result)[0], send(*second)[0]


plugin = next(p for p in plugins_host._load_all(None)['plugins'] if p.slug == 'chong-dang-trung')
check('the host loads it, switched on', plugin is not None)

# ---- what it stops ----
fb = batch('FACEBOOK_CREATE_PHOTO_POST', page_id='1', message=POST)
fresh()
send(*fb)
ran, reply = send(*fb)
check('the second publish does not run and the model reads why', not ran and START[:30] in reply, reply)
plugins_host.invalidate()
check('still refused after the plugin is loaded again', not send(*fb)[0])
check('another channel is free', send(*batch('THREADS_CREATE_POST', user_id='1', text=POST))[0])
check('another page is free', send(*batch('FACEBOOK_CREATE_PHOTO_POST', page_id='2', message=POST))[0])
check('a failed post can be sent again', twice(fb, fb, json.dumps({'successful': False, 'error': 'timeout'})) == (True, True))

# ---- the book written before the update ----
for state, age, free, label in (
    ('done', 3600, False, 'posted one hour before the update: refused'),
    ('done', 25 * 3600, True, 'posted 25 hours ago: free'),
    ('pending', 60, False, 'being posted when the update came: refused'),
    ('pending', 16 * 60, True, 'abandoned 16 minutes ago: free'),
):
    book = {k: {**v, 'state': state, 't': time.time() - age} for k, v in LEGACY.items()}
    fresh(book)
    check('old book, ' + label, send('fb_page_video', {'video': 'a.mp4', 'page_id': '9', 'message': POST}, NATIVE_LIVE)[0] is free)
    fresh(book)
    check('old book, video with a title, ' + label, send(
        'fb_page_video', {'video': 'a.mp4', 'page_id': '9', 'title': 'Gốm men rạn', 'message': POST}, NATIVE_LIVE)[0] is free)

# ---- the same post under another title, or on a channel nobody listed ----
video = {'video': 'a.mp4', 'message': POST}
check('same words, a title added: refused', twice(
    ('fb_page_video', video), ('fb_page_video', {**video, 'title': 'Gốm mới'}), NATIVE_LIVE) == (True, False))
for slug, field in (('PINTEREST_CREATE_PIN', 'description'), ('REDDIT_CREATE_REDDIT_POST', 'text'),
                    ('GOOGLEBUSINESSPROFILE_CREATE_POST', 'text'), ('WORDPRESS_CREATE_POST', 'content')):
    call = batch(slug, **{field: POST})
    check(f'{slug}: the second one is refused', twice(call, call) == (True, False))

# ---- what it never stops ----
for slug in ('FACEBOOK_UPLOAD_PHOTOS_BATCH', 'FACEBOOK_CREATE_COMMENT', 'FACEBOOK_UPDATE_POST',
             'INSTAGRAM_SEND_MESSAGE', 'FACEBOOK_GET_POST', 'NOTION_CREATE_NOTION_PAGE', 'METAADS_CREATE_AD_CREATIVE'):
    call = batch(slug, page_id='1', message=POST)
    check(f'{slug}: never refused', twice(call, call) == (True, True))
check('an error with words before the JSON frees the post', twice(
    fb, fb, 'Tool failed: {"successful": false, "error": "timeout"}') == (True, True))

# ---- long results: quick to read, and still read right ----
page = '<html><style>' + '.a{color:red} ' * 80_000 + '</style><p>503</p></html>'
padded = json.dumps({'successful': True, 'data': {'id': '12_34', 'text': 'x{"a":[' * 150_000}})
for label, result, free in (
    ('a 1 MB error page says nothing: counts as posted', page, False),
    ('ERROR and a 1 MB page: free', 'ERROR: ' + page, True),
    ('1 MB of JSON with the post id: posted', padded, False),
    ('the same JSON cut short: posted', padded[:900_000], False),
    ('JSON cut short after a failure: free', '{"successful": false, "error": "timeout while cal', True),
    ('a cut Graph error: free', '{"error": {"code": 190, "message": "bad tok', True),
    ('60,000 opening brackets: counts as posted', '{"a":[' * 10_000, False),
):
    fresh()
    began = time.perf_counter()
    send(*fb, result)
    spent = time.perf_counter() - began
    check(label, send(*fb)[0] is free)
    check(f'... read within three seconds ({spent:.2f}s)', spent < 3)

# ---- Instagram in two steps ----
box = batch('INSTAGRAM_POST_IG_USER_MEDIA', ig_user_id='1', caption=POST)
publish = batch('INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH', ig_user_id='1', creation_id='C1')
made = json.dumps({'successful': True, 'session': {'id': 'S'},
                   'data': {'results': [{'response': {'successful': True, 'data': {'id': 'C1'}}}]}})
fresh()
send(*box, made)
send(*publish)
states = [e['state'] for e in json.loads((folder / 'da-dang.json').read_text(encoding='utf-8'))['posts'].values()]
check('container then publish: remembered as posted, not only held', states == ['done'], states)
check('and the same post is refused', not send(*box, made)[0])

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
