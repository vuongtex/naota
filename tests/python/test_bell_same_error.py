"""The bell folds one error that keeps coming back into one card, and nothing else.

    python tests/run.py bell_same_error      (temp folders only, no network)

1. The same error again raises `count` on its card; a different error, job or chat gets its own card.
2. A customer waiting for a person and a question to the owner are never folded.
3. A read card stays read when the repeat is quiet, and is new again when the repeat rings.
4. Reading is told to the other open dashboards; every unread notice is in the list the bell counts.
"""

import _paths  # noqa: F401
import asyncio, os, tempfile, time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-bell-fold-')

import improvement_loops, inbox, main, notify_policy, scheduler_glue, webpush  # noqa: E402,E401
import incident_desk  # noqa: E402

failures, pushes, events = [], [], []


def expect(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if not passed else ''))
    if not passed:
        failures.append(label)


def cards():
    return inbox.danh_sach(inbox.MAX_ITEMS)


def empty():
    inbox.STORE.unlink(missing_ok=True)
    pushes.clear()
    events.clear()


async def fake_push(title, body, url='/', tag='naota', **_more):
    pushes.append(tag)
    return 1, 0, []


async def fake_publish(event):
    events.append(event)


async def no_channel(*_args, **_more):
    return True, ''


webpush.gui_het = fake_push
main._CHAT_RUNTIME.publish = fake_publish
main._gui_qua_kenh = no_channel


async def tell(text, **options):
    await main._notify_owner('', text, kind='report', **options)
    await asyncio.sleep(0)


def job(ident, status='failed'):
    return {'kind': 'loop', 'id': ident, 'title': ident, 'status': status}


async def jobs():
    empty()
    for n in range(12):
        stamp = f'2026-12-28 10:{n:02d}:07'
        await tell(f"⚠ Loop 'pos' lỗi\n{stamp} HTTP 401 req_ab{n:02d}cdefgh", viec=job('pos'), level='urgent',
                   dedup=f'loop:pos:{n}')
    held = cards()
    expect('12 times the same error is one card', len(held) == 1, len(held))
    expect('the card says how many times', held[0].get('count') == 12, held[0].get('count'))
    expect('an urgent error still rings every time, on one line', len(pushes) == 12 and len(set(pushes)) == 1)
    await tell('⚠ x', viec=job('pos'), level='urgent', dedup='loop:pos:5')
    expect('a report sent twice is not counted twice', len(cards()) == 1 and cards()[0]['count'] == 12)
    await tell("⚠ Loop 'pos' lỗi\nHTTP 500", viec=job('pos'), level='urgent')
    await tell("⚠ Loop 'pos-2' lỗi\nHTTP 500", viec=job('pos-2'), level='urgent')
    await tell("⚠ Loop 'pos' lỗi\nHTTP 500", viec=job('pos'), level='urgent', brain='')
    expect('another error and another job have their own cards', len(cards()) == 3, len(cards()))
    empty()
    for order in (123, 456):
        await tell(f'Đơn {order} gửi lỗi', source='incident', level='urgent')
    expect('two orders are two errors', len(cards()) == 2)
    empty()
    for _ in range(3):
        await tell('Xong, không có gì mới', viec=job('a', 'done'), level='urgent')
    expect('good results are not folded', len(cards()) == 3)


async def people():
    empty()
    for _ in range(3):
        await main._chatbot_bell('Bot A cần người thật: Lan\n\nKhách hỏi giá', channel='chatbot-chat:7')
        await main._bo_vao_hom_thu('', 'Bạn chọn A hay B?', source='team', group='question', viec=job('q', 'blocked'),
                                   level='urgent')
    await asyncio.sleep(0)
    expect('a customer who needs a person is never folded', len(cards()) == 6, len(cards()))
    expect('each of them rings', len(pushes) == 6, len(pushes))
    empty()
    for _ in range(3):
        await main._chatbot_bell('Bot A đang tắt mà khách vẫn nhắn', fault='bot-off:a')
    await main._chatbot_bell('Bot B đang tắt mà khách vẫn nhắn', fault='bot-off:b')
    await asyncio.sleep(0)
    expect('a bot left off is one card per bot', sorted(c.get('count', 1) for c in cards()) == [1, 3])
    expect('and still rings', len(pushes) == 4)


async def reading():
    empty()
    first = inbox.add('Lỗi A', fault='a')
    inbox.danh_dau_doc(first['id'])
    inbox.add('Lỗi A', fault='a', filtered=True)
    expect('read, then a quiet repeat: still read', inbox.so_chua_doc() == 0 and len(cards()) == 1)
    inbox.add('Lỗi A', fault='a')
    expect('read, then a repeat that rings: new again', inbox.so_chua_doc() == 1 and len(cards()) == 1)
    inbox.doc_het()
    data = inbox._read_store()
    data['items'][0]['ts'] = time.time() - inbox.FAULT_AGAIN_S - 5
    inbox._write_store(data)
    inbox.add('Lỗi A', fault='a')
    expect('read long ago: a card of its own', len(cards()) == 2)
    empty()
    one = inbox.add('Sao lưu lỗi', fault='b', dedup='b:1')
    inbox.add('Sao lưu lỗi', fault='b', dedup='b:2')
    expect('the later key closes the card too', inbox.read_by_dedup('b:2') == 1 and inbox.lay(one['id'])['read'])

    empty()
    late = inbox.add('cũ nhất, chưa đọc')
    for n in range(45):
        inbox.add(f'đã lọc {n}', filtered=True)
    from routes import changelog

    answer = changelog.inbox_list(40)
    expect('a notice the bell counts is in its list', late['id'] in [x['id'] for x in answer['items']])
    events.clear()
    await changelog.inbox_read({'id': late['id']})
    expect('reading reloads the other dashboards', events == [{'type': 'inbox', 'session_id': '', 'cleared': True}], events)
    await changelog.inbox_read({'id': late['id']})
    expect('reading it again sends nothing', len(events) == 1)


async def incidents():
    empty()
    desk = incident_desk.IncidentDesk(incident_desk.IncidentDeps(state_dir=lambda: inbox.STORE.parent,
                                                                 post=scheduler_glue.incident_post))
    words = iter(['Kết nối hỏng rồi', 'Bạn xem lại kết nối nhé', 'Khác hẳn'])

    async def ask(_prompt):
        return '{"action": "person", "message": "%s"}' % next(words)

    desk.deps.ask = ask
    for error in ('HTTP 401', 'HTTP 401', 'HTTP 500'):
        await desk._receive('loop', 'a::pos', brain='', title='pos', error=error, request='', chat='')
        for item in desk.list():
            desk.resolve(item['id'])
    expect('one job, one error: one card however the model words it',
           sorted(c.get('count', 1) for c in cards()) == [1, 2], [c['title'] for c in cards()])


async def everything():
    await jobs()
    await people()
    await reading()
    await incidents()


asyncio.run(everything())
if failures:
    raise SystemExit(f'FAIL {len(failures)}: {failures}')
print('OK')
