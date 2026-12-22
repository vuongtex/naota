"""The Files page says what happened: a folder it may not read, a folder name already taken, a name
Windows cannot hold."""

import _paths  # noqa: F401  (puts server/ on sys.path)
import asyncio
import json
import os
import tempfile
from pathlib import Path
from unittest import mock

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-files-'))

import main  # noqa: E402
from routes import file_manager, notes_share  # noqa: E402

BRAIN = Path(tempfile.mkdtemp(prefix='naota-brain-files-')).resolve()
(BRAIN / 'co-san').mkdir()
(BRAIN / 'co-san' / 'a.md').write_text('giữ', encoding='utf-8')
(BRAIN / 'tep').write_text('x', encoding='utf-8')
TOP = main._files_root(str(BRAIN))
PREFIX = '' if TOP == BRAIN else BRAIN.relative_to(TOP).as_posix()


def mkdir(name):
    reply = asyncio.run(notes_share.files_mkdir(brain=str(BRAIN), path=PREFIX, name=name))
    return (200, reply) if isinstance(reply, dict) else (reply.status_code, json.loads(reply.body))


for taken in ('co-san', 'tep'):
    status, answer = mkdir(taken)
    assert (status, answer.get('code')) == (409, 'exists') and answer['error'], (taken, status, answer)
assert (BRAIN / 'co-san' / 'a.md').read_text('utf-8') == 'giữ'
assert mkdir('moi')[0] == 200 and (BRAIN / 'moi').is_dir()

for asked, given in (
    ('CON', 'CON_'),
    ('aux.md', 'aux_.md'),
    ('Com1.tar.gz', 'Com1_.tar.gz'),
    ('báo cáo. ', 'báo cáo'),
    ('...', 'file'),
    ('console.md', 'console.md'),
    ('.env', '.env'),
    ('Kế hoạch (2).md', 'Kế hoạch (2).md'),
):
    assert main._sanitize_filename(asked) == given, (asked, main._sanitize_filename(asked))

with mock.patch.object(Path, 'iterdir', side_effect=PermissionError('denied')):
    reply = file_manager.files_list(brain=str(BRAIN), path=None, subdirs=0)
assert reply.status_code == 403 and json.loads(reply.body)['error']

print('OK - test_files_page_answers: all pass')
