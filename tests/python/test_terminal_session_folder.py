"""Deleting a chat removes that chat's terminal folder and nothing above it.

    python tests/run.py terminal_session_folder      (offline)

The chat id names a folder under the terminal state folder. A chat id of ".." (the URL
/sessions/%2E%2E/delete) named the PARENT of that folder, and deleting the chat removed the whole
state folder of the server.

What is guarded here:
1. A name made of dots, or starting with one, becomes a real child folder.
2. Ordinary ids keep the folder name they always had (no folder is orphaned by the fix).
3. `don_phien("..")` and `don_phien(".")` leave the state folder and its other chats alone.
"""

from _paths import SERVER  # noqa: F401
import os, tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-termdir-'))

import coding_terminal  # noqa: E402

_fails: list[str] = []


def check(name, ok, detail=''):
    print('ok   ' + name if ok else f'FAIL {name}  [{detail!r}]')
    if not ok:
        _fails.append(name)


base = Path(tempfile.mkdtemp(prefix='naota-termroot-'))
coding_terminal.THU_MUC = base / 'coding-terminal'
coding_terminal.THU_MUC.mkdir()
(base / 'keep.txt').write_text('state')

for sid in ('..', '.', '...', '../x', '.hidden', 'a/../..', ''):
    folder = coding_terminal.thu_muc_phien(sid)
    check(
        f'session id {sid!r} gets a folder right inside the terminal folder',
        folder.resolve().parent == coding_terminal.THU_MUC.resolve()
        and folder.name not in ('.', '..'),
        str(folder),
    )

for sid, name in (('abc123', 'abc123'), ('a.b', 'a.b'), ('tg:42', 'tg_42')):
    check(f'ordinary id {sid!r} keeps its old folder name', coding_terminal._safe_sid(sid) == name)

other = coding_terminal.thu_muc_phien('other-chat')
(other / 'cwd').write_text('/tmp')
for sid in ('..', '.'):
    coding_terminal.don_phien(sid)
check(
    'deleting chat ".." or "." leaves the state folder and other chats in place',
    (base / 'keep.txt').exists() and (other / 'cwd').exists(),
    sorted(p.name for p in base.iterdir()),
)
coding_terminal.don_phien('other-chat')
check('deleting a real chat still removes its own folder', not other.exists())

if _fails:
    raise SystemExit(f'{len(_fails)} failed: {_fails}')
print('all ok')
