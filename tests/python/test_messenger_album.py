"""Several pictures of one bot answer reach a Messenger customer as one album.

    python tests/run.py messenger_album      (a fake Graph server on 127.0.0.1, never Meta)

What it pins:
  1. three pictures are uploaded, then sent in ONE message; their captions follow in one text;
  2. a picture Meta will not take is left out of the album, the others still arrive, once;
  3. Meta refuses the album: every picture goes out alone, as before;
  4. an album request without a clear answer is not repeated, so nothing arrives twice;
  5. one picture, another kind of file, a comment thread and Instagram keep the old way;
  7. words the Agent wrote between pictures stay between them;
  8. pictures the owner sends from the inbox make one album, or go one by one when Meta refuses,
     and after a failure the page is told exactly which ones are left;
  6. the album carries the echo tag, so its echo is not filed as a staff message.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, json, os, re, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-album-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import httpx, messenger_bot  # noqa: E402

failures = []


def check(name, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + name + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(name)


class Graph(BaseHTTPRequestHandler):
    """Fake Graph API. `album` says how an album request ends: ok, refuse or drop."""

    album = 'ok'
    calls = []

    def log_message(self, *_args):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        path = self.path.split('?')[0].rsplit('/', 1)[-1]
        if (self.headers.get('Content-Type') or '').startswith('multipart/'):
            name = re.search(rb'filename="([^"]+)"', raw).group(1).decode()
            kind = 'upload' if path == 'message_attachments' else 'single'
            self.calls.append((kind, name))
            if 'bad' in name:
                return self.answer(400, {'error': {'code': 100, 'message': 'bad image'}})
            return self.answer(200, {'attachment_id': f'id-{name}', 'message_id': f'm-{name}'})
        message = json.loads(raw).get('message') or {}
        if 'attachments' not in message:
            self.calls.append(('text', message.get('text')))
            return self.answer(200, {'message_id': 'm-text'})
        ids = [thing['payload']['attachment_id'] for thing in message['attachments']]
        self.calls.append(('album', ids, message.get('metadata')))
        if self.album == 'drop':
            self.close_connection = True
            return self.connection.close()
        if self.album == 'refuse':
            return self.answer(400, {'error': {'code': 100, 'message': 'no album'}})
        return self.answer(200, {'message_id': 'm-album'})

    def answer(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


server = ThreadingHTTPServer(('127.0.0.1', 0), Graph)
threading.Thread(target=server.serve_forever, daemon=True).start()
messenger_bot.GRAPH = f'http://127.0.0.1:{server.server_port}/v1'

FOLDER = Path(tempfile.mkdtemp(prefix='naota-album-pics-'))
for file_name in ('a.jpg', 'b.png', 'c.jpg', 'bad.jpg', 'price.pdf'):
    (FOLDER / file_name).write_bytes(b'x' * 32)


def picture(name, caption=''):
    return {'path': str(FOLDER / name), 'caption': caption}


def answer_with(files, chat='249', album='ok', text='Dạ em gửi ảnh ạ'):
    Graph.album, Graph.calls = album, []

    async def go():
        credentials = {'page_id': '55', 'access_token': 'T', 'app_secret': 'S'}
        bot = messenger_bot.MessengerBot(credentials, '', None, giau_trang_thai=True)
        async with httpx.AsyncClient(timeout=10) as client:
            await bot._deliver(client, chat, {}, {'text': text, 'files': files}, [], 0)
        return bot

    return asyncio.run(go()), list(Graph.calls)


def kinds(calls):
    return [call[0] for call in calls]


bot, calls = answer_with([picture('a.jpg', 'Mẫu đỏ'), picture('b.png'), picture('c.jpg', 'Mẫu xanh')])
check(
    'three pictures make one message',
    kinds(calls) == ['text', 'upload', 'upload', 'upload', 'album', 'text']
    and calls[4][1] == ['id-a.jpg', 'id-b.png', 'id-c.jpg'],
    calls,
)
check('the captions follow in one text', calls[-1] == ('text', 'Mẫu đỏ\nMẫu xanh'), calls)
check('the album carries the echo tag', calls[4][2] == messenger_bot.ECHO_TAG, calls)
check('its echo is known by id as well', bot._is_bot_echo('249', {}, 'm-album', '', ['image']))

_bot, calls = answer_with([picture('a.jpg'), picture('bad.jpg'), picture('c.jpg')])
check(
    'a picture Meta will not take leaves the others in the album, each sent once',
    [c[1] for c in calls if c[0] == 'album'] == [['id-a.jpg', 'id-c.jpg']]
    and [c[1] for c in calls if c[0] == 'single'] == ['bad.jpg'],
    calls,
)
_bot, calls = answer_with([picture('a.jpg'), picture('gone.jpg'), picture('c.jpg')])
check(
    'a missing file does the same',
    [c[1] for c in calls if c[0] == 'album'] == [['id-a.jpg', 'id-c.jpg']]
    and 'single' not in kinds(calls),
    calls,
)

_bot, calls = answer_with([picture('a.jpg'), picture('b.png')], album='refuse')
check(
    'a refused album goes out picture by picture',
    kinds(calls).count('album') == 1
    and [c[1] for c in calls if c[0] == 'single'] == ['a.jpg', 'b.png'],
    calls,
)
_bot, calls = answer_with([picture('a.jpg'), picture('b.png')], album='drop')
check(
    'an album without a clear answer is not sent again',
    kinds(calls).count('album') == 1 and 'single' not in kinds(calls),
    calls,
)

_bot, calls = answer_with([picture('a.jpg')])
check('one picture goes the old way', kinds(calls) == ['text', 'single'], calls)
_bot, calls = answer_with([picture('a.jpg'), picture('price.pdf'), picture('b.png')])
check(
    'another kind of file is sent on its own',
    'album' in kinds(calls) and [c[1] for c in calls if c[0] == 'single'] == ['price.pdf'],
    calls,
)
_bot, calls = answer_with([picture('a.jpg'), picture('b.png')], chat='ig:9')
check('Instagram keeps the old way', kinds(calls).count('single') == 2, calls)
_bot, calls = answer_with([picture('a.jpg'), picture('b.png')], chat='cmt:55_1', text='')
check('a comment thread keeps the old way', not {'album', 'upload'} & set(kinds(calls)), calls)

# ---- 7. words between pictures
import bot_images, bot_split, channels, conversations  # noqa: E402,E401
from routes import conversations as inbox  # noqa: E402

bot_images.PICK_DEADLINE_S = 5
bot_split.PART_PAUSE_S = 0


def asked(text, alter=None, **more):
    words, files = bot_images.pick(text, str(FOLDER))
    return answer_with(files, text=(alter or str)(words), **more)[1]


def shape(calls):
    return [c[1] for c in calls if c[0] in ('text', 'album', 'single')]


MIXED = 'Mẫu đỏ:\n![](a.jpg)\n![](b.png)\n\nMẫu xanh:\n![](c.jpg)\n\nChị thích mẫu nào ạ?'
IN_ORDER = ['Mẫu đỏ:', ['id-a.jpg', 'id-b.png'], 'Mẫu xanh:', 'c.jpg', 'Chị thích mẫu nào ạ?']
check('words between pictures keep their place', shape(asked(MIXED)) == IN_ORDER, asked(MIXED))
check('on one line too', shape(asked('Đỏ: ![](a.jpg) Xanh: ![](b.png)')) == ['Đỏ:', 'a.jpg', 'Xanh:', 'b.png'])
greeted = shape(asked(MIXED, lambda words: 'Em là trợ lý AI.\n\n' + words))
check('a sentence added on top changes nothing', greeted == ['Em là trợ lý AI.\n\nMẫu đỏ:'] + IN_ORDER[1:], greeted)
same = shape(asked('Mẫu:\n![](a.jpg)\nMẫu:\n![](b.png)\nMẫu:\n![](c.jpg)'))
check('the same words three times', same == ['Mẫu:', 'a.jpg', 'Mẫu:', 'b.png', 'Mẫu:', 'c.jpg'], same)
top = shape(asked('![](a.jpg)\nMẫu đỏ\n![](b.png)\nMẫu xanh'))
check('a picture on top comes first', top == ['a.jpg', 'Mẫu đỏ', 'b.png', 'Mẫu xanh'], top)
plain = shape(asked('Ba mẫu đây ạ\n![](a.jpg)\n![](b.png)\nChị xem giúp em'))
check('no words between: words, then one album', plain == ['Ba mẫu đây ạ\n\nChị xem giúp em', ['id-a.jpg', 'id-b.png']]
      or (len(plain) == 2 and plain[1] == ['id-a.jpg', 'id-b.png']), plain)
changed = shape(asked(MIXED, lambda words: 'Câu khác hẳn'))
check('words replaced since: nothing is lost', changed == ['Câu khác hẳn', ['id-a.jpg', 'id-b.png', 'id-c.jpg']], changed)
check('a comment thread keeps one public reply', kinds(asked(MIXED, chat='cmt:55_1')).count('text') <= 1)

# ---- 8. the owner's pictures
from channels import messenger as page_channel  # noqa: E402

page_channel._account_bot = lambda tk: (
    messenger_bot.MessengerBot({'page_id': '55', 'access_token': 'T', 'app_secret': 'S'}, '', None),
    None,
)
inbox._send_account = lambda c: {}
conversations.ghi_su_kien({'channel': 'messenger', 'account_id': '55', 'external_chat_id': '249',
                           'chat_type': 'private', 'sender_type': 'customer', 'sender_id': '249',
                           'text': 'cho xem mẫu', 'external_message_id': 'm1'})
chat_id = conversations.danh_sach()[0]['id']


def owner_sends(names, words='', album='ok'):
    Graph.album, Graph.calls = album, []
    before = len(conversations.tin_nhan(chat_id))
    result = asyncio.run(inbox.owner_send_album(chat_id, [(n, b'x' * 32) for n in names], words))
    return result, list(Graph.calls), conversations.tin_nhan(chat_id)[before:]


result, calls, kept = owner_sends(['a.jpg', 'b.png', 'c.jpg'], 'Ba mẫu đây ạ')
check('the owner sends one album, then the words',
      result.get('ok') and kinds(calls) == ['upload'] * 3 + ['album', 'text'], (result, calls))
check('the inbox shows three pictures and the words',
      [m['message_type'] for m in kept] == ['image'] * 3 + ['text'] and all(m['sender_type'] == 'human' for m in kept), kept)
result, calls, kept = owner_sends(['a.jpg', 'b.png'], 'Đây ạ', album='refuse')
check('Meta refuses the album: one by one, words once',
      result.get('ok') and kinds(calls) == ['upload', 'upload', 'album', 'single', 'text', 'single'], (result, calls))
result, calls, kept = owner_sends(['a.jpg', 'b.png'], 'Đây ạ', album='drop')
check('no clear answer: said so, nothing repeated, all kept in the box',
      not result.get('ok') and result['left'] == [0, 1] and result['text_left'] and 'single' not in kinds(calls) and not kept,
      (result, calls))
result, calls, kept = owner_sends(['a.jpg', 'bad.jpg', 'c.jpg'], 'Đây ạ')
check('one bad picture: only that one is left',
      not result.get('ok') and result['left'] == [1] and not result['text_left'] and len(kept) == 3, (result, calls))

server.shutdown()
if failures:
    print(f'\n{len(failures)} FAIL')
    sys.exit(1)
print('\nPASS')
