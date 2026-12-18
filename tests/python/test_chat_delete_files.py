"""Deleting a chat deletes the files sent in it.

    python tests/run.py chat_delete_files      (no network, no model call)

A file dropped into a chat box lands in the staging folder and the message
carries its path. Deleting the chat used to leave the file there until the
staging sweep (3 days). Now:

  1. The pure part: which staged files a chat's text points at. The main chat's
     "[File đính kèm ...]" block, a path with spaces, one inside a sentence or a
     tool call, a very long run of words after it. Never a file outside staging,
     a path trick, a symlink, or a file that is not there.
  2. Names come back: an old message never takes a newer file of the same name,
     and an old mention never shields one.
  3. Deleting a chat deletes its sent files, keeps one another chat still
     mentions, keeps one an open Kanban task, a reminder or a loop names, keeps
     every brain file it mentions, and keeps everything when the chat is only
     archived. A failure anywhere keeps the files and never fails the delete.
  4. The delete confirmation says the files go too, in both languages.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, os, tempfile, time
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-chat-delete-files-')
BRAINS = Path(tempfile.mkdtemp(prefix='naota-chat-delete-files-brains-')).resolve()
os.environ['BRAINS_DIR'] = str(BRAINS)
BR_val = BRAINS / 'Brain Default'
(BR_val / 'Naota' / 'loops').mkdir(parents=True)

import main  # noqa: E402
import chat_delete_files as C  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

breaks = list()


def verify(name, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + name
        + (f'  [{str(additional)[:400]}]' if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(name)


STG_val = Path(main.STAGING)
STG_val.mkdir(parents=True, exist_ok=True)
current = time.time()


def staged_fn(name, data=b'x' * 10, elapsed_age=0.0):
    pth = STG_val / name
    pth.write_bytes(data)
    os.utime(pth, (current - elapsed_age, current - elapsed_age))
    return pth


def block_fn(*locations):
    """The block the main chat puts in front of a message with files
    (dashboard/app.js tinDocFile)."""
    return (
        '[File đính kèm để ĐỌC (đường dẫn):\n'
        + '\n'.join('- ' + str(pth) for pth in locations)
        + '\nMặc định: chỉ đọc]\n\nxem giúp'
    )


# == 1. Which staged files a text points at ==
a = staged_fn('ảnh căn cước (1).png')
second = staged_fn('hop dong.pdf')
ch2 = staged_fn('note.txt')
outside_val = BR_val / 'Sources' / 'goc.pdf'
outside_val.parent.mkdir(parents=True)
outside_val.write_bytes(b'brain file')
confidential = Path(tempfile.mkdtemp(prefix='naota-chat-delete-files-out-')) / 'secret.txt'
confidential.write_text('keep me', encoding='utf-8')
try:
    os.symlink(confidential, STG_val / 'link.txt')
    have_ref = True
except OSError:
    have_ref = False

received = C.files_of([(current, block_fn(a, second, outside_val))], STG_val)
verify(
    'the attached-file block: both staged files, names with spaces and accents',
    set(received) == {a.name, second.name},
    received,
)
verify(
    'a brain file named in the same block is not a sent file',
    all(str(outside_val) != val[0] for val in received.values()),
)
received = C.files_of([(current, 'đã đọc xong ' + str(ch2) + '. Còn gì nữa không?')], STG_val)
verify(
    'a path inside a sentence is cut back to the real file', set(received) == {'note.txt'}, received
)
received = C.files_of(
    [(current, '{"name": "naota_read_file", "input": {"path": "' + str(second) + '"}}')], STG_val
)
verify('a path inside a tool call', set(received) == {'hop dong.pdf'}, received)
lengthy_end_part = str(ch2) + ' ' + ' '.join(['chữ'] * 30000)
t0_val = time.time()
received = C.files_of([(current, lengthy_end_part)], STG_val)
verify(
    'CANARY: a path followed by a very long sentence neither raises nor stalls',
    set(received) == {'note.txt'} and time.time() - t0_val < 2.0,
    (received, time.time() - t0_val),
)
verify(
    'a Windows separator after the folder is read too',
    any(mat.endswith('\\') for mat in C._roots(STG_val)),
)
received = C.files_of(
    [
        (current, str(STG_val) + '/../' + confidential.name),
        (current, str(STG_val) + '/missing.png'),
    ],
    STG_val,
)
verify('CANARY: a path trick or a file that is not there is never taken', received == {}, received)
if have_ref:
    verify(
        'CANARY: a symlink in staging is never taken',
        C.files_of([(current, str(STG_val / 'link.txt'))], STG_val) == {},
    )
verify('no text, nothing', C.files_of([(current, None), (current, '')], STG_val) == {})

# == 2. Names come back ==
brand_new = staged_fn('image.jpg')  # a new upload, still waiting in some composer
received = C.files_of([(current - 4 * 86400, block_fn(brand_new))], STG_val)
verify(
    'CANARY: a message older than the file never takes it (an earlier image.jpg)',
    received == {},
    received,
)
found_val = C.files_of([(current, block_fn(brand_new))], STG_val)
verify('a message written after the upload takes it', set(found_val) == {'image.jpg'}, found_val)
verify(
    'an older mention elsewhere does not shield it',
    C.still_mentioned(found_val, [(current - 4 * 86400, 'image.jpg')]) == set(),
)
verify(
    'a newer mention elsewhere does',
    C.still_mentioned(found_val, [(current + 5, 'xem image.jpg')]) == {'image.jpg'},
)
verify(
    'open background work (no time) always does',
    C.still_mentioned(found_val, [(None, 'gửi image.jpg')]) == {'image.jpg'},
)

# == 3. Deleting a chat through the route ==
caller = TestClient(main.app, base_url='http://127.0.0.1:8080')
H = {'origin': 'http://127.0.0.1:8080'}
repo = main.get_store()


def dialog(*strings):
    sess_id = repo.create_session(brain=str(BR_val))
    for tmv in strings:
        repo.append_message(sess_id, 'user', tmv)
    return sess_id


def remove2(sess_id):
    ret = caller.post(f'/sessions/{sess_id}/delete', headers=H)
    return ret.status_code, (ret.json() if ret.status_code == 200 else ret.text)


only_val = staged_fn('chi-o-day.jpg', b'y' * 2048, elapsed_age=5)
shared_val = staged_fn('dung-chung.png', elapsed_age=5)
s1_val = dialog(block_fn(only_val, shared_val, outside_val), 'ok')
s2_val = dialog(block_fn(shared_val))
program, jdx = remove2(s1_val)
verify(
    'the route answers ok and counts the files it removed',
    program == 200 and jdx.get('ok') and jdx.get('files_removed') == 1,
    jdx,
)
verify('the file sent only in this chat is gone', not only_val.exists())
verify('CANARY: a file another chat still mentions stays', shared_val.exists())
verify('CANARY: a brain file the chat mentioned stays', outside_val.exists())
verify('the chat itself is gone', repo.get_session(s1_val) is None)
program, jdx = remove2(s2_val)
verify(
    'deleting the last chat that mentions it removes the shared file',
    not shared_val.exists() and jdx.get('files_removed') == 1,
    jdx,
)

waiting_val = staged_fn('image.jpg', elapsed_age=0)
os.utime(waiting_val, (current + 3600, current + 3600))  # uploaded later than the old chat below
prior_dialog = dialog(block_fn(waiting_val))
program, jdx = remove2(prior_dialog)
verify(
    'CANARY: deleting an old chat leaves a newer upload of the same name',
    waiting_val.exists() and jdx.get('files_removed') == 0,
    jdx,
)

preserved = staged_fn('luu-tru.png', elapsed_age=5)
s3_val = dialog(block_fn(preserved))
caller.post(f'/sessions/{s3_val}/archive', data={'archived': '1'}, headers=H)
verify('archiving keeps the files', preserved.exists())

for caption, build in (
    (
        'an open Kanban task',
        lambda name: main.tasks_feature.store.enqueue(
            str(BR_val), 'Gửi file cho khách', 'Gửi ' + name + ' cho khách lúc 9h'
        ),
    ),
    (
        'a reminder',
        lambda name: (BR_val / 'Naota' / 'reminders.json').write_text(
            json.dumps([{'text': 'nhắc gửi ' + name}], ensure_ascii=False), encoding='utf-8'
        ),
    ),
    (
        'a loop',
        lambda name: (BR_val / 'Naota' / 'loops' / 'gui-file.md').write_text(
            '---\nenabled: false\n---\nMỗi sáng gửi ' + name + '\n', encoding='utf-8'
        ),
    ),
):
    name = 'cho-' + caption.split()[-1].lower() + '.pdf'
    handle = staged_fn(name, elapsed_age=5)
    sess_id = dialog(block_fn(handle))
    build(name)
    program, jdx = remove2(sess_id)
    verify(
        f'CANARY: a file {caption} still names stays',
        program == 200 and handle.exists() and repo.get_session(sess_id) is None,
        jdx,
    )

initial_value_documents_of = C.files_of
C.files_of = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('boom'))
try:
    remaining = staged_fn('loi-doc.png', elapsed_age=5)
    s4_val = dialog(block_fn(remaining))
    program, jdx = remove2(s4_val)
    verify(
        'a failure reading the files never fails the delete, and keeps them',
        program == 200
        and jdx.get('ok')
        and remaining.exists()
        and repo.get_session(s4_val) is None,
        jdx,
    )
finally:
    C.files_of = initial_value_documents_of

initial_value_queued = main._pending_work_texts
main._pending_work_texts = lambda: (_ for _ in ()).throw(OSError('unreadable'))
try:
    remaining = staged_fn('loi-viec-nen.png', elapsed_age=5)
    s5_val = dialog(block_fn(remaining))
    program, jdx = remove2(s5_val)
    verify(
        'background work that cannot be read keeps every file',
        program == 200 and remaining.exists(),
        jdx,
    )
finally:
    main._pending_work_texts = initial_value_queued

swap_val = staged_fn('doi-giua-chung.png', elapsed_age=5)
received = C.files_of([(current, block_fn(swap_val))], STG_val)
os.utime(swap_val, (current + 10, current + 10))  # replaced by a new upload between the two steps
verify(
    'a file replaced between the two steps is kept',
    C.remove(received)['files'] == 0 and swap_val.exists(),
)

# == 4. The words ==
for locale, term in (('vi', 'file đã gửi'), ('en', 'files sent')):
    entry = json.loads(
        (ROOT / 'dashboard' / 'i18n' / (locale + '.json')).read_text(encoding='utf-8')
    )
    verify(
        locale + ': the delete confirmation says the sent files go too',
        term in entry.get('sess.del_ask', ''),
        entry.get('sess.del_ask'),
    )

verify(
    'no em or en dash in the new files',
    not any(
        ch
        in (Path(SERVER) / 'chat_delete_files.py').read_text(encoding='utf-8')
        + Path(__file__).read_text(encoding='utf-8')
        for ch in (chr(0x2014), chr(0x2013))
    ),
)

print('')
if breaks:
    print(f'FAIL - test_chat_delete_files: {len(breaks)}')
    raise SystemExit(1)
print('ALL PASS')
