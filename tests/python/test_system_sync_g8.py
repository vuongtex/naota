"""The g8 rewrite of system skill files must still reach brains that hold the 1.170.0 copies.

Run by hand or in CI:

    python tests/run.py system_sync_g8

g8 rewrote notes, lint-wiki, query-wiki, three security-audit files and three html-to-webcake
tools. A brain whose manifest does not know a file only takes the new copy when the file on disk
matches LEGACY_HASHES, otherwise the sync decides the owner edited it and freezes it for good.

Part 1 (always): the 1.170.0 hash of each file is pinned under the key sync_brain looks up.
Part 2 (when git history has 1.170.0, i.e. a local clone, not the shallow CI checkout): a brain
seeded with the real 1.170.0 texts is updated to the shipped copies, and a copy the owner edited
is left alone.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import system_sync  # noqa: E402

RELEASE_1_170_0 = 'b1f9731e'

# system_sync.skill_hash of each file as shipped in 1.170.0, keyed like the manifest.
SHIPPED_1_170_0 = {
    'skills/notes': '35311b9b4bf6a3ea0aee41c3c6e0ccd37c24a5f659f36f4638f4621b84f40456',
    'skills/lint-wiki': '348557d70b3bb3e1cc8c06f8db99f9b5584a7ec316f93a3d3d9eef03fd8b39ce',
    'skills/query-wiki': 'e97d5f4909b6d0ad8f9bd25b3195a052bc9d4fb5806448046273a2a01a3507bd',
    'skills/security-audit/report-schema.json':
        '8d5ec0eade2245884209bc21041057671833e68ca96515a4ab04e1bcfb407e1c',
    'skills/security-audit/validate-findings.cjs':
        'd688133c91a52022eb9a19d55812070ee57de3ddcf85f97bd6e26988aedfc210',
    'skills/security-audit/validate-coverage-ledger.cjs':
        'd80373f2a477b88901a20d495e4b7ba15699f6412d4f90fa42998f0fc94457a2',
    'skills/html-to-webcake/tools/webcake-from-html.js':
        '72301bb100090292b1a654a0bd0b78dd1f547db6f4eefb91f4891580d5927a33',
    'skills/html-to-webcake/tools/webcake-html.js':
        '41e689f7ba572cc5e376809d02c380d655109267d77786af8d79bda2661d1d6d',
    'skills/html-to-webcake/tools/webcake-pke.js':
        '70deede8f22c8ca1502f22125399d7be73b513797450520ac35dd4223713a39a',
}

failures = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def repo_path(key):
    """Repository path of a manifest key: skills/<slug> is the skill's SKILL.md."""
    parts = key.split('/', 2)
    inner = parts[2] if len(parts) == 3 else 'SKILL.md'
    return f'.claude/skills/{parts[1]}/{inner}'


def text_at_release(key):
    """The file as shipped in 1.170.0, or None when this checkout has no such history."""
    try:
        done = subprocess.run(['git', '-C', str(ROOT), 'show', f'{RELEASE_1_170_0}:{repo_path(key)}'],
                              capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.decode('utf-8') if done.returncode == 0 else None


shipped = {item[0]: item for item in system_sync._system_items()}

# ---- part 1: the pins ----
for key, old_hash in SHIPPED_1_170_0.items():
    check(f'{key} is a key sync_brain really uses', key in shipped)
    check(f'{key}: the 1.170.0 hash is in LEGACY_HASHES', old_hash in system_sync.LEGACY_HASHES.get(key, set()))
    if key in shipped:
        check(f'{key}: the shipped copy differs from 1.170.0', system_sync.skill_hash(shipped[key][3]) != old_hash)

# ---- part 2: a real brain holding the 1.170.0 copies ----
old_texts = {key: text_at_release(key) for key in SHIPPED_1_170_0}
if any(text is None for text in old_texts.values()):
    print('skip part 2: this checkout has no git history for 1.170.0')
else:
    for key, text in old_texts.items():
        check(f'{key}: the pinned hash matches the real 1.170.0 text',
              system_sync.skill_hash(text) == SHIPPED_1_170_0[key])

    def seed(brain, texts):
        """Write files where sync_brain looks for them, with no manifest (a brain from before it)."""
        targets = {}
        for key, text in texts.items():
            _key, kind, slug, _content, rel = shipped[key]
            target = system_sync._item_destination(brain, kind, slug, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding='utf-8')
            targets[key] = target
        return targets

    brain = Path(tempfile.mkdtemp(prefix='sync-g8-'))
    try:
        targets = seed(brain, old_texts)
        report = system_sync.sync_brain(brain)
        for key, target in targets.items():
            check(f'{key}: an untouched 1.170.0 copy is replaced', key in report['updated'])
            check(f'{key}: the brain now holds the shipped copy',
                  target.read_text(encoding='utf-8') == shipped[key][3])
        again = system_sync.sync_brain(brain)
        check('a second sync changes nothing', not again['updated'] and not again['kept_user'])
    finally:
        shutil.rmtree(brain, ignore_errors=True)

    owner = Path(tempfile.mkdtemp(prefix='sync-g8-owner-'))
    try:
        edited = {key: text + '\nOwner note: keep this line.\n' for key, text in old_texts.items()}
        targets = seed(owner, edited)
        report = system_sync.sync_brain(owner)
        for key, target in targets.items():
            check(f'{key}: a copy the owner edited is kept', key in report['kept_user'])
            check(f'{key}: the owner text is untouched', target.read_text(encoding='utf-8') == edited[key])
    finally:
        shutil.rmtree(owner, ignore_errors=True)

if failures:
    print(f'\nFAIL - test_system_sync_g8: {len(failures)} failure(s): {failures}')
    sys.exit(1)
print('\nOK - test_system_sync_g8: all passed')
