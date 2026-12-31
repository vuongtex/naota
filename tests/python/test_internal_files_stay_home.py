"""Files Naota writes for itself are not attached to a chat answer; what the owner asked for is.

    python tests/run.py internal_files_stay_home
"""

from _paths import SERVER  # noqa: E402,F401
import tempfile
import time
from pathlib import Path

import channel_context
import internal_files

_errors = []


def check(name, ok):
    print(('OK  ' if ok else 'FAIL') + ' ' + name)
    if not ok:
        _errors.append(name)


brain = Path(tempfile.mkdtemp(prefix='naota-internal-')) / '.naota' / 'Shop'
started = time.time()


def write(rel):
    path = brain / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('x', encoding='utf-8')
    return str(path)


def sent(rels, asked='', reply='Xong rồi ạ'):
    written = [write(rel) for rel in rels]
    found = channel_context.collect_turn_files(
        reply, written, started, cwd=str(brain), vault_root=str(brain), asked=asked
    )
    return [Path(p).relative_to(brain).as_posix() for p in found]


OWN = [
    'memory/facts/gia-si.md',
    'memory/MEMORY.md',
    'skills/viet-email/SKILL.md',
    'agents/ban-hang.md',
    'workflows/bao-gia.md',
    'Naota/loops/quet-don.md',
    'Naota/index.md',
    'CLAUDE.md',
    '.claude/settings.json',
]
OPEN = [
    'exports/bao-cao.md',
    'exports/bao-cao.pdf',
    'attachments/a.png',
    'skills/viet-email/ket-qua.xlsx',
    'wiki/agents/ghi-chep.md',
    'bang-gia.txt',
]
check('none of its own files goes out', sent(OWN) == [])
check('reports, pictures and documents still go out', sent(OPEN) == OPEN)
check('both kinds in one turn', sent(OWN + OPEN) == OPEN)
note = brain / OWN[0]
check('naming the path in the answer does not send it', sent([], reply=f'Đã ghi vào {note}') == [])
check('a link in the answer does not send it', sent([], reply=f'[x]({OWN[0]})') == [])
check('asked by file name', sent(OWN, 'gửi anh gia-si.md với') == [OWN[0]])
check('asked by kind', sent(OWN, 'Gửi anh file kỹ năng viết email') == [OWN[2]])
check('asked in English', sent(OWN, 'send me the skill please') == [OWN[2]])
check(
    'asking for the report and to remember something sends the report only',
    sent([OWN[0], OPEN[0]], 'Gửi anh file báo cáo, rồi ghi nhớ giá sỉ giúp anh') == [OPEN[0]],
)
check('without a brain, only the name counts', internal_files.stays_home('/x/memory/a.md') is False)
check('an engine folder outside the brain', internal_files.stays_home('/home/a/.claude/x.json'))

raise SystemExit(1 if _errors else 0)
