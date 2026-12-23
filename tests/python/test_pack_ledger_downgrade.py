"""A pack record written today must still be readable after a downgrade to NAOTA 1.175 / 1.176.

    python tests/run.py pack_ledger_downgrade     (no network, no real brain)

Those releases look an item up by the full path kept in `duong`, in the per-brain part of the
record and in the flat `brain` / `items` pair alike. A record holding paths relative to the brain
made them report the pack as gone: the Store offered Install again, a second install left `-2`
copies behind and an uninstall left the files. The unit (server/pack_content.py) therefore writes
full paths itself, in both places; nothing rewrites the record afterwards.

Two parts:

1. The record on disk after installing, installing in a second brain, updating and removing with
   an edited item: every `duong` is a full path to the item, in both places.
2. The same record read by the module of release 1.176.0 itself. That module is not kept in the
   repository: it is taken from git history into a scratch folder when the commit is at hand
   (a developer machine), and the part is skipped, loudly, when it is not (a shallow CI clone).
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import importlib.util, json, ntpath, os, posixpath, subprocess, sys, tempfile  # noqa: E401
from pathlib import Path

_SCRATCH = Path(tempfile.mkdtemp(prefix='naota-pack-downgrade-'))
os.environ.setdefault('NAOTA_STATE_DIR', str(_SCRATCH / 'state'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import pack_content_glue as glue  # noqa: E402

RELEASE_1_176 = '441a0d43'
PACK = 'naota.downgrade-demo'
failures = []


def check(label, passed, detail=None):
    suffix = '' if passed or detail is None else f'  [{str(detail)[:600]}]'
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failures.append(label)


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def make_pack(root: Path, note: str) -> Path:
    write(root / 'manifest.json', json.dumps({'id': PACK, 'version': note}))
    write(root / 'agents' / 'thu-ky.md', f'---\nname: Thư ký\nslug: thu-ky\n---\nGhi chép. {note}\n')
    write(root / 'workflows' / 'bao-cao.md', f'---\nname: Báo cáo\nslug: bao-cao\n---\nBước 1. {note}\n')
    write(root / 'skills' / 'chot-don' / 'SKILL.md', f'---\nname: chot-don\ndescription: Chốt đơn\n---\n{note}\n')
    return root


def record() -> dict:
    return json.loads(glue.ledger_file(PACK).read_text(encoding='utf-8'))


def full(where) -> bool:
    return isinstance(where, str) and (posixpath.isabs(where) or ntpath.isabs(where))


def rows_of(body: dict):
    """(place in the file, brain root, item key, row) for every item the record names."""
    for root, part in body.get('brains', {}).items():
        for key, row in part['items'].items():
            yield 'brains', root, key, row
    for key, row in body.get('items', {}).items():
        yield 'flat', body.get('brain', ''), key, row


def paths_are_full(body: dict) -> list:
    """Every row whose path an older release could not open; [] when all are fine."""
    wrong = []
    for place, root, key, row in rows_of(body):
        where = row.get('duong')
        inside = full(where) and os.path.normcase(os.path.abspath(where)).startswith(
            os.path.normcase(os.path.abspath(root)) + os.sep)
        if not (inside and os.path.exists(where)):
            wrong.append((place, key, where))
    return wrong


def release_1_176_module(state: Path):
    """pack_vault.py as release 1.176.0 shipped it, loaded from a scratch copy; None if not at hand."""
    try:
        shown = subprocess.run(['git', 'show', f'{RELEASE_1_176}:server/pack_vault.py'], cwd=ROOT,
                               capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if shown.returncode != 0 or not shown.stdout.strip():
        return None
    source = _SCRATCH / 'release-1-176' / 'pack_vault_1_176.py'
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(shown.stdout)
    spec = importlib.util.spec_from_file_location('pack_vault_1_176', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HIEU_UNG_DIR = state / 'packs-state'
    return module


def main() -> None:
    state = _SCRATCH / 'state-a'
    glue.DATA_DIR = state
    work, home = _SCRATCH / 'brains' / 'cong-viec', _SCRATCH / 'brains' / 'ca-nhan'
    for brain in (work, home):
        (brain / 'agents').mkdir(parents=True)
    first = make_pack(_SCRATCH / 'pack-1', 'Bản 1')

    # 1. The file on disk --------------------------------------------------------------------------
    report = glue.content().install(PACK, first, str(work))
    check('installing reports no problem', not report['loi'], report['loi'])
    body = record()
    check('one brain: every path in the record is a full path to the item', not paths_are_full(body),
          paths_are_full(body))
    check('one brain: the flat pair repeats that brain',
          body.get('brain') in body['brains'] and body.get('items') == body['brains'][body['brain']]['items'])
    check('one brain: the three items are recorded', len(body['brains'][body['brain']]['items']) == 3)

    glue.content().install(PACK, first, str(home))
    body = record()
    check('two brains: every path is still full, each inside its own brain',
          len(body['brains']) == 2 and not paths_are_full(body), paths_are_full(body))

    glue.content().install(PACK, make_pack(_SCRATCH / 'pack-2', 'Bản 2'), str(work))
    body = record()
    check('after an update: every path is still full', not paths_are_full(body), paths_are_full(body))
    check('after an update: both brains got the new text',
          all('Bản 2' in (brain / 'agents' / 'thu-ky.md').read_text(encoding='utf-8') for brain in (work, home)))
    check('today\'s code reads the record it wrote: six items placed, six present',
          (glue.content().status(PACK)['tong'], glue.content().status(PACK)['con']) == (6, 6),
          glue.content().status(PACK))

    # 2. Release 1.176.0 reads that record -------------------------------------------------------
    old = release_1_176_module(state)
    if old is None:
        print(f'skip release 1.176.0 reading the record: commit {RELEASE_1_176} is not in this clone')
    else:
        tally = old.con_lai(PACK)
        check('1.176.0 counts six items placed and six still present', tally == {'placed': 6, 'present': 6}, tally)
        seen = old.brain_of(PACK, str(work))
        check('1.176.0 sees the pack in the open brain', seen.get('here') == 3 and not seen.get('other'), seen)
        plan = old.ke_hoach_go(PACK)
        check('1.176.0 would remove all six as untouched and keep none',
              len(plan['xoa']) == 6 and not plan['giu'], plan)
        check('1.176.0 names both brains as holders', len(plan['brains']) == 2, plan['brains'])
        gone = old.go(PACK)
        left = [p for brain in (work, home) for p in (brain / 'agents' / 'thu-ky.md', brain / 'workflows' / 'bao-cao.md',
                                                      brain / 'skills' / 'chot-don') if p.exists()]
        check('1.176.0 uninstalls the pack and leaves no file behind', not left, (gone, left))

    # An item the owner edited stays, and so does its row: still with a full path.
    state_b = _SCRATCH / 'state-b'
    glue.DATA_DIR = state_b
    shop = _SCRATCH / 'brains' / 'shop'
    (shop / 'agents').mkdir(parents=True)
    glue.content().install(PACK, first, str(shop))
    write(shop / 'agents' / 'thu-ky.md', '---\nname: Thư ký\nslug: thu-ky\n---\nChủ đã sửa.\n')
    glue.content().remove(PACK)
    if glue.ledger_file(PACK).exists():
        body = record()
        check('after a removal that kept an edited item: its path is still full',
              not paths_are_full(body), paths_are_full(body))
    else:
        check('after a removal that kept an edited item: the record is gone and the file stays',
              (shop / 'agents' / 'thu-ky.md').exists())


main()
if failures:
    print(f'\nFAIL {len(failures)}: ' + '; '.join(failures))
    sys.exit(1)
print('\nall pack ledger downgrade checks passed')
