"""The newly written ingest-source skill reaches the brains customers already have.

    python tests/run.py ingest_source_wiring     (no network, no real brain)

The skill is one document; what ties it to the app is the copy step (server/system_sync.py):

1. A brain that still holds the copy release 1.176.0 shipped, and never recorded a manifest, gets
   the new text. That needs the hash of the shipped copy under the key the copy step looks up.
   The shipped text is not kept in the repository: it is read from git history when the commit is
   at hand, and that part is skipped, loudly, when it is not (a shallow CI clone).
2. A copy the owner edited is left alone.
3. What the app cuts or reads from the document still fits: both descriptions within the 150
   characters the mirror keeps, and the skill picker finds the usage section.
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import fastyaml  # noqa: E402
import skill_finder  # noqa: E402
import system_sync  # noqa: E402

RELEASE_1_176 = '441a0d43'
KEY = 'skills/ingest-source'
# system_sync.skill_hash of the copy shipped in 1.176.0 (and in the releases before it).
SHIPPED_1_176 = 'f3e2f06bff9414e1f38c0628a13284536b9c12bd352a55fe27029ac9c9dc27e0'
failures = []


def check(label, passed, detail=None):
    suffix = '' if passed or detail is None else f'  [{str(detail)[:400]}]'
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failures.append(label)


def shipped_text():
    """SKILL.md as release 1.176.0 shipped it; None when the commit is not in this clone."""
    try:
        shown = subprocess.run(
            ['git', 'show', f'{RELEASE_1_176}:.claude/skills/ingest-source/SKILL.md'],
            cwd=ROOT, capture_output=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if shown.returncode != 0 or not shown.stdout.strip():
        return None
    return shown.stdout.decode('utf-8')


items = {item[0]: item for item in system_sync._system_items()}
check('the copy step ships the skill under its key', KEY in items)
_key, _kind, slug, current, rel = items[KEY]
check('the hash of the 1.176.0 copy is known to the copy step', SHIPPED_1_176 in system_sync.LEGACY_HASHES.get(KEY, set()))
check('the new text is not the 1.176.0 text', system_sync.skill_hash(current) != SHIPPED_1_176)

old = shipped_text()
if old is None:
    print(f'skip a brain holding the 1.176.0 copy: commit {RELEASE_1_176} is not in this clone')
else:
    check('the copy in git history is the one whose hash is pinned', system_sync.skill_hash(old) == SHIPPED_1_176)
    brain = Path(tempfile.mkdtemp(prefix='ingest-old-'))
    try:
        target = system_sync._item_destination(brain, 'skill', slug, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(old, encoding='utf-8')
        report = system_sync.sync_brain(brain)
        check('a brain with the untouched 1.176.0 copy is updated', KEY in report['updated'], report)
        check('and now holds the new text', target.read_text(encoding='utf-8') == current)
    finally:
        shutil.rmtree(brain, ignore_errors=True)

edited = '---\nname: Ingest Source\n---\nThe owner rewrote this skill.\n'
brain = Path(tempfile.mkdtemp(prefix='ingest-edited-'))
try:
    target = system_sync._item_destination(brain, 'skill', slug, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(edited, encoding='utf-8')
    report = system_sync.sync_brain(brain)
    check('a copy the owner edited is kept', KEY in report['kept_user'], report)
    check('with the owner\'s words', target.read_text(encoding='utf-8') == edited)
finally:
    shutil.rmtree(brain, ignore_errors=True)

fresh = Path(tempfile.mkdtemp(prefix='ingest-fresh-'))
try:
    report = system_sync.sync_brain(fresh)
    placed = system_sync._item_destination(fresh, 'skill', slug, rel)
    check('an empty brain gets the new text', KEY in report['installed'] and placed.read_text(encoding='utf-8') == current)
finally:
    shutil.rmtree(fresh, ignore_errors=True)

pieces = fastyaml.split_frontmatter(current)
front = fastyaml.safe_load(pieces[0]) if pieces else {}
check('the app\'s front matter reader reads the document', isinstance(front, dict) and front.get('name') == 'Ingest Source', front)
for field in ('description', 'description_en'):
    value = str((front or {}).get(field) or '')
    check(f'{field} fits the 150 characters the mirror keeps', 0 < len(value) <= 150, len(value))
when, _headings = skill_finder._when_and_headings(pieces[1] if pieces and len(pieces) > 1 else current)
check('the skill picker finds the usage section', '/ingest-source' in when and 'PDF' in when, when[:200])
check('no long dash in the document', chr(0x2014) not in current)

if failures:
    print(f'\nFAIL {len(failures)}: ' + '; '.join(failures))
    sys.exit(1)
print('\nall ingest-source wiring checks passed')
