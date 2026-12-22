"""A system file a release stops shipping leaves the brains that still hold an untouched copy.

Run by hand or in CI:

    python tests/run.py system_sync_retired

Covered: an untouched copy (matching RETIRED_HASHES, or the manifest's managed hash) moves to
<brain>/.trash/naota-system/<date>/ with its content intact, never deleted; its manifest entry
goes; its verbatim mirror copy follows; a whole retired skill also takes its mirror folder; a
copy the owner edited stays put and is marked user-modified; a disabled copy is handled too;
a key that is shipped again is left to the normal sync; a second sync changes nothing.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
import json
import shutil
import sys
import tempfile
from pathlib import Path

import system_sync  # noqa: E402

_fails = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _fails.append(name)


def trashed(brain: Path) -> list:
    base = brain / system_sync.TRASH_REL
    return sorted(p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()) \
        if base.is_dir() else []


def manifest(brain: Path) -> dict:
    return json.loads((brain / system_sync.MANIFEST_REL).read_text(encoding='utf-8'))['files']


# The real entry: the LICENSE.txt of an older security-audit copy, dropped in December 2026.
LICENSE_KEY = 'skills/security-audit/LICENSE.txt'
check('LICENSE.txt cũ của security-audit có trong RETIRED_HASHES',
      bool(system_sync.RETIRED_HASHES.get(LICENSE_KEY)))
shipped_keys = {item[0] for item in system_sync._system_items()}
check('LICENSE.txt không còn được phát hành', LICENSE_KEY not in shipped_keys)
for key in system_sync.RETIRED_HASHES:
    check(f'{key} là khoá hợp lệ', system_sync._key_location(key) is not None)

saved = dict(system_sync.RETIRED_HASHES)
OLD_FILE = 'old tool file\n'
OLD_SKILL = '---\nname: gone-skill\ndescription: an old system skill\n---\nbody\n'
OLD_LOOP = '---\nname: old-loop\nenabled: false\n---\nloop body\n'
system_sync.RETIRED_HASHES.update({
    'skills/security-audit/tools/old.js': {system_sync.skill_hash(OLD_FILE)},
    'skills/gone-skill': {system_sync.skill_hash(OLD_SKILL)},
    'loops/old-loop': {system_sync.loop_hash(OLD_LOOP)},
    # shipped today: retirement must never fight the normal sync
    'skills/notes': {system_sync.skill_hash('anything\n')},
})

brain = Path(tempfile.mkdtemp(prefix='retired-'))
try:
    system_sync.sync_brain(brain)  # a normal install first
    sec = brain / 'skills' / 'security-audit'
    (sec / 'tools').mkdir(parents=True, exist_ok=True)
    (sec / 'tools' / 'old.js').write_text(OLD_FILE, encoding='utf-8')
    (brain / '.claude' / 'skills' / 'security-audit' / 'tools').mkdir(parents=True, exist_ok=True)
    (brain / '.claude' / 'skills' / 'security-audit' / 'tools' / 'old.js').write_text(
        OLD_FILE, encoding='utf-8')
    gone = brain / 'skills' / 'gone-skill'
    gone.mkdir(parents=True)
    (gone / 'SKILL.md').write_bytes(OLD_SKILL.replace('\n', '\r\n').encode('utf-8'))
    mirror_gone = brain / '.claude' / 'skills' / 'gone-skill'
    mirror_gone.mkdir(parents=True)
    (mirror_gone / 'SKILL.md').write_text('shortened mirror copy\n', encoding='utf-8')
    loop = brain / 'Naota' / 'loops' / 'old-loop.md'
    loop.parent.mkdir(parents=True, exist_ok=True)
    # the owner switched the loop on: a volatile key, still "untouched"
    loop.write_text(OLD_LOOP.replace('enabled: false', 'enabled: true'), encoding='utf-8')
    # managed by the manifest under a hash not in RETIRED_HASHES: still an untouched seed
    lic = sec / 'LICENSE.txt'
    lic.write_text('licence as installed\n', encoding='utf-8')
    files = json.loads((brain / system_sync.MANIFEST_REL).read_text(encoding='utf-8'))
    files['files'][LICENSE_KEY] = {'hash': system_sync.skill_hash('licence as installed\n'),
                                   'status': 'managed'}
    (brain / system_sync.MANIFEST_REL).write_text(json.dumps(files), encoding='utf-8')

    report = system_sync.sync_brain(brain)
    retired = set(report.get('retired') or [])
    check('báo cáo có mục retired', 'retired' in report and report['ok'])
    check('file phụ cũ được dọn', 'skills/security-audit/tools/old.js' in retired
          and not (sec / 'tools' / 'old.js').exists())
    check('thư mục rỗng còn lại được gỡ', not (sec / 'tools').exists() and sec.is_dir())
    check('skill hệ thống đang phát hành vẫn còn', (sec / 'SKILL.md').is_file())
    check('file khớp hash manifest (managed) được dọn', LICENSE_KEY in retired and not lic.exists())
    check('skill cũ (CRLF) được dọn cả thư mục', 'skills/gone-skill' in retired and not gone.exists())
    check('bản soi của skill cũ đi theo', not mirror_gone.exists())
    check('bản soi file phụ đi theo',
          not (brain / '.claude' / 'skills' / 'security-audit' / 'tools' / 'old.js').exists())
    check('vòng lặp cũ (chỉ đổi enabled) được dọn', 'loops/old-loop' in retired and not loop.exists())
    check('khoá đang phát hành không bị đụng', 'skills/notes' not in retired
          and (brain / 'skills' / 'notes' / 'SKILL.md').is_file())
    stash = trashed(brain)
    day = system_sync._today_stamp()
    check('mọi thứ nằm trong thùng rác, không xoá hẳn', all(
        f'{day}/{rel}' in stash for rel in (
            'skills/security-audit/tools/old.js', 'skills/security-audit/LICENSE.txt',
            'skills/gone-skill/SKILL.md', 'Naota/loops/old-loop.md',
            '.claude/skills/gone-skill/SKILL.md', '.claude/skills/security-audit/tools/old.js')))
    check('nội dung trong thùng rác còn nguyên',
          (brain / system_sync.TRASH_REL / day / 'skills/security-audit/tools/old.js')
          .read_text(encoding='utf-8') == OLD_FILE)
    check('manifest bỏ các khoá đã dọn', not ({LICENSE_KEY, 'loops/old-loop'} & set(manifest(brain))))

    again = system_sync.sync_brain(brain)
    check('chạy lại không dọn gì thêm', not again['retired'] and trashed(brain) == stash)
finally:
    shutil.rmtree(brain, ignore_errors=True)

# The owner edited the retired file, and another copy sits under .disabled.
brain = Path(tempfile.mkdtemp(prefix='retired-user-'))
try:
    edited = brain / 'skills' / 'gone-skill' / 'SKILL.md'
    edited.parent.mkdir(parents=True)
    edited.write_text(OLD_SKILL + 'my own line\n', encoding='utf-8')
    mirror = brain / '.claude' / 'skills' / 'gone-skill' / 'SKILL.md'
    report = system_sync.sync_brain(brain)  # also mirrors the owner's copy
    check('bản chủ sửa được giữ nguyên', edited.read_text(encoding='utf-8').endswith('my own line\n'))
    check('báo kept_user, không retired', 'skills/gone-skill' in report['kept_user']
          and 'skills/gone-skill' not in report['retired'])
    check('manifest ghi user-modified', manifest(brain).get('skills/gone-skill', {}).get('status')
          == 'user-modified')
    check('bản soi của chủ không bị dọn', mirror.is_file())
    check('không có gì vào thùng rác', trashed(brain) == [])

    off = brain / 'skills' / '.disabled' / 'security-audit' / 'tools' / 'old.js'
    off.parent.mkdir(parents=True)
    off.write_text(OLD_FILE, encoding='utf-8')
    report = system_sync.sync_brain(brain)
    check('bản cũ trong .disabled cũng được dọn',
          'skills/security-audit/tools/old.js' in report['retired'] and not off.exists())
finally:
    shutil.rmtree(brain, ignore_errors=True)
    system_sync.RETIRED_HASHES.clear()
    system_sync.RETIRED_HASHES.update(saved)

if _fails:
    print(f'\nFAIL - test_system_sync_retired: {len(_fails)} lỗi: {_fails}')
    sys.exit(1)
print('\nOK - test_system_sync_retired: tất cả pass')
