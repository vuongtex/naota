"""ChatGPT Live answers 404: other ways in first, then the next call path, in words people understand.

    python tests/run.py voice_live_404      (offline, Codex is never started)
"""

from _paths import ROOT, main_family_source  # noqa: E402,F401
import asyncio, json, os, sys, tempfile  # noqa: E401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-live-404-')

import codex_realtime, voice_call, voice_live  # noqa: E402,E401

NOT_FOUND = 'unexpected status 404 Not Found: {"detail":"Not Found"}'
failed = []


def check(name, good, seen=''):
    print(('ok   ' if good else 'FAIL ') + name + ('' if good else f'  [{seen}]'))
    if not good:
        failed.append(name)


class Codex:
    """Answers each realtime/start with the next of `script`: None opens, a text is the error."""

    def __init__(self, *script, in_reply=False):
        self.script, self.in_reply = list(script), in_reply
        self.queues, self.starts, self.stopped = {}, [], []

    async def request(self, method, params=None, timeout=30.0):
        params = params or {}
        if method == 'thread/start':
            return {'thread': {'id': f'th-{len(self.queues) + 1}'}}
        thread = params.get('threadId')
        if method == 'thread/realtime/stop':
            self.stopped.append(thread)
        if method == 'thread/realtime/start':
            self.starts.append(params)
            error = self.script.pop(0)
            if error and self.in_reply:
                raise codex_realtime.AppServerError(error)
            if error:
                self.push(thread, 'thread/realtime/error', message=error)
                self.push(thread, 'thread/realtime/closed', reason='error')
            else:
                self.push(thread, 'thread/realtime/sdp', sdp=f'answer {thread}')
        return {}

    def push(self, thread, method, **params):
        self.queues[thread].put_nowait({'method': method, 'params': {'threadId': thread, **params}})

    def subscribe(self, thread):
        self.queues[thread] = asyncio.Queue()
        return self.queues[thread]

    def unsubscribe(self, thread):
        pass


async def call(codex):
    """(answer or exception, events shown to the page, provider)"""

    async def getter():
        return codex

    live = voice_live.ChatGPTLive(app_server_getter=getter)
    live.RETRY_PAUSE = 0.01
    await live.connect()
    await live.restore_history([{'role': 'user', 'content': 'Đơn của chị Lan'}])
    shown = []

    async def follow():
        async for event in live.events():
            shown.append(event)

    follower = asyncio.create_task(follow())
    try:
        result = await asyncio.wait_for(live.start_webrtc('offer'), 5)
    except Exception as exc:  # noqa: BLE001 - inspected by the caller
        result = exc
    if codex.queues and not isinstance(result, Exception):
        codex.push(live.thread_id, 'thread/realtime/transcript/done', role='user', text='alo')
    await asyncio.sleep(0.05)
    follower.cancel()
    return result, shown, live


codex_realtime._find_cli = lambda: 'codex'
CFG = {'model': {'openai_oauth': {'access_token': 't'}, 'provider': 'openai-oauth'}, 'voice': {}}


async def main():
    for in_reply in (False, True):
        how = 'in the reply' if in_reply else 'as a notification'
        codex = Codex(NOT_FOUND, None, in_reply=in_reply)
        answer, shown, _live = await call(codex)
        check(f'404 {how}: a second try on a new thread opens', answer == 'answer th-2', answer)
        check(f'404 {how}: the first thread is stopped', codex.stopped == ['th-1'], codex.stopped)
        check(
            f'404 {how}: no error shown, and the new thread is heard',
            [event['type'] for event in shown] == ['transcript'],
            shown,
        )
    codex = Codex(NOT_FOUND, NOT_FOUND, None)
    answer, _shown, _live = await call(codex)
    check('the older protocol is the last way in', answer == 'answer th-3', answer)
    check('versions tried', [s['version'] for s in codex.starts] == ['v3', 'v3', 'v1'])
    last = codex.starts[-1]
    check(
        'v1 refuses initialItems, so the history goes in the prompt',
        'initialItems' not in last and 'Đơn của chị Lan' in last['prompt'],
    )
    check('ChatGPT Live stays the path after it opened', codex_realtime.realtime_available(CFG)[0])

    codex = Codex('thread does not support realtime conversation')
    answer, _shown, _live = await call(codex)
    check('another error is told at once, no second try', len(codex.starts) == 1, codex.starts)
    check('and does not close the path', codex_realtime.realtime_available(CFG)[0], answer)

    answer, shown, _live = await call(Codex(NOT_FOUND, NOT_FOUND, NOT_FOUND))
    check('404 every time: LiveClosed', type(answer).__name__ == 'LiveClosed', answer)
    check('in plain words, no 404', '404' not in str(answer) and 'OpenAI' in str(answer), answer)
    check('nothing else is shown', shown == [], shown)
    check('ChatGPT Live rests', codex_realtime.realtime_available(CFG) == (False, 'closed'))
    route = voice_call.select_call_engine(CFG)
    check('no Live key: Basic', (route['engine'], route['detail']) == ('basic', 'closed'), route)
    keyed = {**CFG, 'model': {**CFG['model'], 'gemini_api_key': 'k'}}
    route = voice_call.select_call_engine(keyed)
    check('a Live key: that path', route['live_provider'] == 'gemini', route)
    codex_realtime._closed_until = 0.0
    check('and is tried again later', codex_realtime.realtime_available(CFG)[0])


asyncio.run(main())

route_text = main_family_source()
check('the page is told to take the next path', "'LiveClosed'" in route_text)
for language in ('vi', 'en'):
    words = json.loads((ROOT / 'dashboard' / 'i18n' / f'{language}.json').read_text('utf-8'))
    check(f'{language}: the Settings card says why', words.get('settings.vc_detail_closed'))

print('\nALL PASS' if not failed else f'\nFAILED ({len(failed)})')
sys.exit(1 if failed else 0)
