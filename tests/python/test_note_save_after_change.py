"""A note that Naota or another device changed is not overwritten by an editor still showing the old text.

    python tests/run.py note_save_after_change
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, json, os, sys, tempfile  # noqa: E401
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-notesave-'))
os.environ['NAOTA_STATE_DIR'] = str(scratch / 'state')
(scratch / 'state').mkdir()

import memory_layout  # noqa: E402
from routes import notes_share  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


class Host:
    safe_path = staticmethod(lambda _brain, rel: scratch / rel)
    safe_serve_path = safe_path
    atomic_write_text = staticmethod(memory_layout.atomic_write_text)
    text_exts = staticmethod(lambda: {'.md'})


notes_share._host = lambda: Host
note = scratch / 'a.md'


def read():
    return notes_share.files_read('b', 'a.md')


def write(content, **extra):
    fields = {'create': '', 'rev': '', **extra}
    if 'rev' not in notes_share.files_write.__code__.co_varnames:
        fields.pop('rev')
    answer = asyncio.run(notes_share.files_write('b', 'a.md', content, **fields))
    return answer if isinstance(answer, dict) else {**json.loads(answer.body), 'status': answer.status_code}


note.write_bytes('một\r\nhai\r\n'.encode())
opened = read().get('rev') or ''
first = write('một\r\nhai\r\nba\r\n', rev=opened)
check('the editor saves what it opened', first['ok'] is True and bool(first.get('rev')))
again = write('một\nhai\nba\nbốn\n', rev=first.get('rev') or '')
check('and saves again from its own version', again['ok'] is True)
note.write_text('Naota viết thêm\n', encoding='utf-8')
late = write('chữ của chủ\n', rev=again.get('rev') or '')
check('a newer text on disk stays', note.read_text(encoding='utf-8') == 'Naota viết thêm\n')
check('the answer says why and carries that text', late.get('status') == 409 and late.get('code') == 'changed' and late.get('content') == 'Naota viết thêm\n')
check('the same text from both sides is no clash', write('Naota viết thêm\n', rev='old')['ok'] is True)
check('Keep mine goes through with the new version', write('chữ của chủ\n', rev=late.get('rev') or '')['ok'] is True)
check('a page without the version saves as before', write('như cũ\n')['ok'] is True and note.read_text(encoding='utf-8') == 'như cũ\n')
note.unlink()
check('a file that is gone is written again', write('còn chữ\n', rev='x')['ok'] is True)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
