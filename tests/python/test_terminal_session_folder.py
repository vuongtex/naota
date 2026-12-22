"""A chat's terminal folder is one folder, whatever the chat id says.

    python tests/run.py terminal_session_folder      (offline)

The chat id comes from the address of the request. As ".." it named the state folder of the server, so
deleting that "chat" deleted settings, sign-ins and history. Folders that already exist must keep their
names, or the terminal of an old chat would forget where it was.
"""

from _paths import SERVER  # noqa: F401
import tempfile
from pathlib import Path

import coding_terminal

failed = []


def check(label, passed, seen=''):
    print(f'ok   {label}' if passed else f'FAIL {label}  {seen!r}')
    if not passed:
        failed.append(label)


state = Path(tempfile.mkdtemp(prefix='naota-terminal-state-'))
coding_terminal.THU_MUC = state / 'coding-terminal'
(coding_terminal.THU_MUC / 'neighbour').mkdir(parents=True)
(state / 'settings.json').write_text('{}')


def everything():
    return sorted(path.relative_to(state).as_posix() for path in state.rglob('*'))


untouched = everything()
for odd in ('.', '..', '...', '../settings.json', '..\\..', '/', str(state)):
    coding_terminal.don_phien(odd)
    check(f'deleting {odd!r} removes nothing that was there', everything() == untouched, everything())
    made = coding_terminal.thu_muc_phien(odd)
    check(f'{odd!r} gets a folder of its own', made.parent == coding_terminal.THU_MUC and made.name[0] != '.', made)
    coding_terminal.don_phien(odd)
    check(f'... and deleting it removes that one', everything() == untouched, everything())

names = {'a1b2-c3': 'a1b2-c3', 'v1.2': 'v1.2', 'telegram:42': 'telegram_42', '': 'khong-phien'}
seen = {sid: coding_terminal._safe_sid(sid) for sid in names}
check('folders made by earlier versions keep their names', seen == names, seen)

if failed:
    raise SystemExit(f'\n{len(failed)} failed')
print('\nAll passed.')
