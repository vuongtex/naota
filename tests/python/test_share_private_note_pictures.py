"""A shared note that lies in inbox/ or memory/ gives out the pictures it shows and nothing else.

    python tests/run.py share_private_note_pictures
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile  # noqa: E401
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-sharepriv-'))
os.environ['NAOTA_STATE_DIR'] = str(scratch / 'state')
os.environ['BRAINS_DIR'] = str(scratch / 'brains')
os.environ['BRAIN_PATH'] = str(scratch / 'brains' / 'b1')
brain = scratch / 'brains' / 'b1'
(scratch / 'state').mkdir()

import share_store  # noqa: E402
from routes import notes_share  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


def put(rel, body=b'x'):
    target = brain / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)


class Host:
    @staticmethod
    def brain_root(_name):
        return str(brain)

    @staticmethod
    def safe_serve_path(_name, rel):
        target = (brain / str(rel).lstrip('/')).resolve()
        if brain.resolve() not in target.parents:
            raise ValueError('outside')
        return target


notes_share._host = lambda: Host
NOTE = '# A\n![](mine.png)\n![[hinh/own.png|200]]\n[clip](clip%201.mp4)\n![x](./dot.png)\n![](saved.png)\n'
for zone in ('inbox', 'memory'):
    put(f'{zone}/note.md', NOTE.encode())
    for name in ('mine.png', 'hinh/own.png', 'clip 1.mp4', 'dot.png', '1234.jpg'):
        put(f'{zone}/{name}')
    put(f'{zone}/telegram/5678.jpg')
put('attachments/saved.png')
put('attachments/other-customer.png')


def served(path, ref):
    link = {'brain': 'b1', 'path': path}
    found = notes_share._shared_asset(link, ref)
    return found.relative_to(brain.resolve()).as_posix() if found else None


for zone in ('inbox', 'memory'):
    note = f'{zone}/note.md'
    check(f'{zone}: a picture the note shows opens', served(note, 'mine.png') == f'{zone}/mine.png')
    check(f'{zone}: a wiki picture opens', served(note, 'hinh/own.png') == f'{zone}/hinh/own.png')
    check(f'{zone}: a linked clip opens', served(note, 'clip 1.mp4') == f'{zone}/clip 1.mp4')
    check(f'{zone}: a ./ picture opens', served(note, './dot.png') == f'{zone}/dot.png')
    check(f'{zone}: a picture saved in attachments opens', served(note, 'saved.png') == 'attachments/saved.png')
    check(f"{zone}: a neighbour's picture stays closed", served(note, '1234.jpg') is None)
    check(f'{zone}: so does one in a folder below', served(note, 'telegram/5678.jpg') is None)
    check(f'{zone}: and one in attachments', served(note, 'other-customer.png') is None)

put('bai/note.md', b'no picture named here')
put('bai/next.png')
check('a note outside those folders shares its folder as before', served('bai/note.md', 'next.png') == 'bai/next.png')

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
