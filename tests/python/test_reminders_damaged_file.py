"""A damaged or briefly locked reminders.json never costs the owner their schedules.

Pinned here:
  - A damaged file is moved aside with its bytes intact before anything new is written, twice in a
    row too, and the owner gets one inbox note naming the kept file.
  - A file that cannot be opened (sync tool, antivirus) is left alone: lists look empty, a new
    reminder is refused with a reason, and the old schedules are all there afterwards.
  - A firing whose bookkeeping hits a short lock still gets recorded, so it does not fire twice.
  - A file saved by Notepad with a BOM reads normally.

Run:
    python tests/python/test_reminders_damaged_file.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, json, os, tempfile, time
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-damaged-reminders-state-')

import inbox, memory_layout, reminders  # noqa: E402

reminders._RECORD_WAITS_S = (0.01,) * 5

failures = []
sent = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


async def send(chat_id, text, **_card):
    sent.append(text)
    return True, ''


def new_feature():
    brain = Path(tempfile.mkdtemp(prefix='naota-damaged-reminders-'))
    (brain / 'Naota').mkdir()
    feature = reminders.RemindersFeature(
        reminders.RemindersDeps(
            brain_root=lambda _brain: str(brain),
            atomic_write_text=memory_layout.atomic_write_text,
            send_telegram=send,
            build_system_prompt=lambda _brain: '',
            aux_model=lambda: None,
            readonly_tools=[],
            safe_tools=[],
            scheduler_brains=lambda: ['b'],
        )
    )
    return feature, brain / 'Naota' / 'reminders.json'


def endpoint(feature, path, method):
    return next(
        r.endpoint for r in feature.router.routes if r.path == path and method in r.methods
    )


def add(feature, text):
    body = {'text': text, 'delay_min': 60, 'brain': 'b'}
    return asyncio.run(endpoint(feature, '/reminders', 'POST')(body))


def kept_copies(path):
    return [p for p in path.parent.iterdir() if '.broken-' in p.name]


def texts(feature):
    return [r['text'] for r in feature.live_views('b')]


# ---- damaged ----
feature, store = new_feature()
add(feature, 'gọi khách A')
torn = store.read_bytes()[:-20]
store.write_bytes(torn)
expect('a new reminder is still accepted', add(feature, 'gọi khách B')['ok'])
expect('the damaged file is kept byte for byte', [p.read_bytes() for p in kept_copies(store)] == [torn])
expect('the new store holds the new reminder', texts(feature) == ['gọi khách B'])
notes = [n for n in inbox.danh_sach() if 'broken-' in n['body']]
expect('one inbox note names the kept file', len(notes) == 1 and kept_copies(store)[0].name in notes[0]['body'])
store.write_bytes(b'[1, 2]')
add(feature, 'gọi khách C')
expect('a second damage does not replace the first copy', sorted(p.read_bytes() for p in kept_copies(store)) == sorted([torn, b'[1, 2]']))

# ---- locked ----
feature, store = new_feature()
add(feature, 'lịch cũ')
whole = store.read_bytes()
real_read = Path.read_bytes, Path.read_text
locks = {'left': 10**6}


def locked(which):
    def read(self, *args, **kwargs):
        if self == store and locks['left'] > 0:
            locks['left'] -= 1
            raise PermissionError(13, 'in use')
        return real_read[which](self, *args, **kwargs)

    return read


Path.read_bytes, Path.read_text = locked(0), locked(1)
try:
    expect('a locked file reads as an empty list, not an error', texts(feature) == [])
    refused = add(feature, 'lịch mới')
    expect('adding while locked is refused with a reason', not refused['ok'] and 'reminders.json' in refused['error'])
    locks['left'] = 0
    expect('the old schedules are untouched', store.read_bytes() == whole and not kept_copies(store))
    locks['left'] = 1
    expect('a lock of a moment is waited out', texts(feature) == ['lịch cũ'])

    # ---- bookkeeping after a firing ----
    locks['left'] = 0
    data = json.loads(store.read_text(encoding='utf-8'))
    data['reminders'][0]['due_at'] = time.time() - 5
    store.write_text(json.dumps(data), encoding='utf-8')
    fire_deliver = feature._deliver

    async def deliver_then_lock(*args, **kwargs):
        done = await fire_deliver(*args, **kwargs)
        locks['left'] = 6  # more than one read waits out
        return done

    feature._deliver = deliver_then_lock
    asyncio.run(feature.tick())
    locks['left'] = 0
    asyncio.run(feature.tick())
    history = endpoint(feature, '/reminders', 'GET')('b')['history']
    expect('a reminder that fired during a lock is recorded and fires once', len(sent) == 1 and [r['status'] for r in history] == ['done'])
finally:
    Path.read_bytes, Path.read_text = real_read

# ---- BOM ----
feature, store = new_feature()
add(feature, 'sửa bằng Notepad')
store.write_bytes(b'\xef\xbb\xbf' + store.read_bytes())
expect('a BOM does not hide the reminders', texts(feature) == ['sửa bằng Notepad'])

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
