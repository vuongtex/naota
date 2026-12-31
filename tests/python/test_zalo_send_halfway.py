"""A Zalo send that stops halfway: the words are in the chat, the file is not.

    python tests/run.py zalo_send_halfway      (offline: Zalo, npx and the network are faked)

Zalo gets the words that go with a file as a message of their own, before the file. When the file
then failed, Naota said nothing had been sent: the owner pressed Send again, or an engine, a job or
the queue of waiting ads repeated the call, and the customer read the same words twice.

  1. The naota-zalo error is read into "words: ..., file: ..."; any other error means what it meant.
  2. The inbox stores the words that arrived, keeps no copy of the file, tells the owner which part
     is missing, and `inbox_reply` tells the model the same.
  3. A picture that arrived while the words after it did not is stored and not asked for again.
  4. The once-per-job ledger refuses the same call again; the end of a turn does not repeat the
     words; their echo is not taken for the owner typing.
  5. A waiting ad is tried again with only the part that is missing.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, contextlib, importlib.util, os, sys, tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-halfway-')
with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import conversations, delivery_ledger, once_ledger, partial_send, promo_gate  # noqa: E402
import routes.compliance as compliance, routes.conversations as inbox  # noqa: E402
import zalo_personal_channel as zc, zalo_sent_ledger  # noqa: E402
from channels import zalo_personal  # noqa: E402

failures = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


def raw(words, file):
    said = f'Caption: {words}. ' if words else ''
    return f'Send aborted halfway. {said}Files: {file}. Send only the files again. Cause: boom'


WORDS_IN = raw('delivered', 'not delivered')

# 1. Reading the error.
part = partial_send.read('ERROR: Error: ' + WORDS_IN)
check('words delivered, file not', (part.words, part.file) == ('delivered', 'not delivered'), part)
check('a person reads which part to send again', 'đừng gửi lại lời' in part and 'boom' in part, part)
bare = partial_send.read(raw('', 'unknown'))
check('a file without words', (bare.words, bare.file) == ('', 'unknown') and 'lời' not in bare, bare)
for other in ('Meta refused', '', None, 'quá 120 giây chưa xong', 'Nothing was sent.'):
    check(f'any other error stays itself: {other!r}', partial_send.read(other) is None)
check('a part nobody can vouch for is uncertain', zalo_personal.send_uncertain(raw('', 'unknown')))
check('a file that surely stayed behind is not', not zalo_personal.send_uncertain(WORDS_IN))

# 2 and 3. Through the inbox, down to a fake Zalo.
CONNECTION = {'id': 'z1', 'label': 'Shop', 'env': {'HOME': tempfile.mkdtemp(prefix='halfway-home-')}}
answers = {'file': (False, None, WORDS_IN), 'picture': (True, {}, ''), 'words': (True, '')}
asked = []


async def fake_send_files(conn_id, home, chat, files, thread_type=0, caption=''):
    asked.append(('file', caption))
    return answers['file']


async def fake_run_cli(conn, command, positionals=None, options=None, timeout=0):
    asked.append(('picture', ''))
    return answers['picture']


async def fake_gui(tk, chat_id, text, chat_type='private', *_, **__):
    asked.append(('words', text))
    return answers['words']


cli = zalo_personal._cli()
cli.send_files, cli.run_cli = fake_send_files, fake_run_cli
zalo_personal._connection_of = lambda tk: CONNECTION
zalo_personal.gui = fake_gui
zc.ket_noi_theo_id = lambda cid: CONNECTION


def open_chat(chat):
    return conversations.ghi_su_kien(
        {
            'channel': 'zalo_personal',
            'account_id': 'z1',
            'account_name': 'Shop',
            'external_chat_id': chat,
            'chat_type': 'private',
            'sender_type': 'customer',
            'sender_id': chat,
            'sender_name': 'Chị Lan',
            'text': 'Cho em xin báo giá',
            'external_message_id': chat + '-1',
        }
    )['conversation_id']


def ours(conv_id):
    return [m for m in conversations.tin_nhan(conv_id, limit=20) if m['sender_type'] == 'human']


def send(conv_id, name, caption):
    return asyncio.run(inbox.owner_send_file(conv_id, name, b'data', caption))


chat = open_chat('501')
result = send(chat, 'bao-gia.pdf', 'Báo giá của chị')
stored = ours(chat)
check('the send is still reported as failed', result['ok'] is False, result)
check('with what arrived', result.get('arrived') == {'text': 'delivered', 'file': 'not delivered'}, result)
check('and a sentence for the owner', 'đừng gửi lại lời' in result['error'], result)
check(
    'the chat shows the words, and no file',
    [(m['message_type'], m['text']) for m in stored] == [('text', 'Báo giá của chị')]
    and 'sent_file' not in stored[0]['metadata'],
    stored,
)
check('no copy of the file is kept', not list(inbox._sent_dir(chat).iterdir()))

answers['file'] = (False, None, raw('unknown', 'not delivered'))
result = send(open_chat('502'), 'a.pdf', 'Lời')
check('unknown words: look before sending again', 'xem cuộc chat' in result['error'], result)

answers['file'] = (False, None, 'Zalo did not confirm the upload. Nothing was sent.')
quiet = open_chat('503')
result = send(quiet, 'a.pdf', 'Lời')
check('a plain failure is told as before', 'arrived' not in result and not ours(quiet), result)

answers['words'] = (False, 'Zalo từ chối')
chat = open_chat('504')
result = send(chat, 'mau.png', 'Mẫu mới')
stored = ours(chat)
check(
    'the picture arrived, the words after it did not',
    result.get('arrived') == {'text': 'not delivered', 'file': 'delivered'}
    and 'Đừng gửi lại ảnh' in result['error'],
    result,
)
check(
    'the chat shows the picture alone',
    [(m['message_type'], m['text']) for m in stored] == [('image', '[mau.png]')],
    stored,
)
answers['words'] = (True, '')

spec = importlib.util.spec_from_file_location(
    'halfway_inbox_reply', ROOT / 'system/plugins/inbox-reply/plugin.py'
)
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
brain = Path(tempfile.mkdtemp(prefix='halfway-brain-'))
(brain / 'bao-gia.pdf').write_bytes(b'%PDF')


class Ctx:
    vault_root = str(brain)


answers['file'] = (False, None, WORDS_IN)
order = {'conversation_id': open_chat('505'), 'text': 'Báo giá', 'files': ['bao-gia.pdf']}
order['promotional'] = False
said = asyncio.run(plugin._reply_tool(order, Ctx()))
check(
    'the model hears that the words arrived, never that nothing did',
    said.startswith('ERROR:')
    and 'the text arrived' in said
    and 'Nothing was sent' not in said
    and 'not sent either' not in said,
    said,
)

# 4. The ledgers.
for text in (said, 'ERROR: Error: ' + WORDS_IN):
    check('the same call is not run again in a job', once_ledger._outcome_status(text) == 'unknown', text)
delivery_ledger.forget_all()
delivery_ledger.note_call(
    {'threadId': '606', 'caption': 'Báo giá của chị', 'paths': [str(brain / 'bao-gia.pdf')]},
    'ERROR: Error: ' + WORDS_IN,
)
check(
    'the end of the turn leaves out the words but not the file',
    delivery_ledger.trim_reply('606', 0, 'Báo giá của chị', [str(brain / 'bao-gia.pdf')])
    == (True, [str(brain / 'bao-gia.pdf')]),
)


async def halted(_args):
    return 'ERROR: Error: ' + WORDS_IN


zalo_sent_ledger.clear()
asyncio.run(
    zalo_sent_ledger.sending(
        'z1', 'zalo_send_file', {'threadId': '607', 'caption': 'Báo giá đây', 'paths': ['a.pdf']}, halted
    )
)
echo = {'external_chat_id': '607', 'message_type': 'text', 'text': 'Báo giá đây'}
check('the echo of the words is ours', zalo_sent_ledger.take('z1', echo))
check(
    "the owner's own file later is not",
    not zalo_sent_ledger.take('z1', {'external_chat_id': '607', 'message_type': 'file', 'text': ''}),
)

# 5. The queue of waiting ads.
asked.clear()
item = {'conversation_id': open_chat('508'), 'text': '[QC] Mẫu mới', 'files': [str(brain / 'bao-gia.pdf')]}
done, _why = asyncio.run(compliance._send_waiting(item))
check('a halted ad waits for its file alone', not done and item['text'] == '' and len(item['files']) == 1, item)
answers['file'] = (True, {'success': True}, '')
done, _why = asyncio.run(compliance._send_waiting(item))
check('the next try sends no words', done and asked == [('file', '[QC] Mẫu mới'), ('file', '')], asked)
answers['file'] = (False, None, raw('delivered', 'unknown'))
item = {'conversation_id': open_chat('509'), 'text': '[QC] A', 'files': [str(brain / 'bao-gia.pdf')]}
done, _why = asyncio.run(compliance._send_waiting(item))
check('nothing that may have arrived is tried again', done, item)

print('\nFAILED: ' + ', '.join(failures) if failures else '\nALL OK')
sys.exit(1 if failures else 0)
