"""Old seeds of the rewritten system skills still update on brains without a manifest.

Run by hand or in CI:

    python tests/run.py system_sync_legacy

The g4/g5 rewrite changed the text of six system skills (plus one example file). A brain that
never recorded a manifest only follows a new copy when its file matches LEGACY_HASHES, so each
old hash must be pinned under the exact key sync_brain looks up. A typo in the key would leave
those brains frozen on the old text with no error anywhere.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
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


# Normalised hashes (system_sync.skill_hash) of the copies shipped at a0313dd2.
PINNED = {
    'skills/naota-builder': '2d278f7b81c00ea61ffc508a5f8fed02330d98de204878881b654b5e1bfc6895',
    'skills/html-to-webcake': 'cea3d4dd55ffbe342583a0727b878d8de7a742cf7e39e290fe7a408d9f69aecf',
    'skills/html-to-webcake/examples/sample.html': (
        '5988580c8f598e66c5a86aca5bf2d3db04ed38a3087426485b4dd1a92b26bbfa'
    ),
    'skills/notes': '1859ac62a878788b25011f6ff2f3142751b2ccb44b34298d5a2b5c19f267c60d',
    'skills/ingest-source': '4524eb7c5a7783bff3644a7ee70e1283dc7483334f770e36cffffd6896a75e34',
    'skills/lint-wiki': '50689096e6d626a0a5594de32208fcbf19777a0c4f3780481d95cd8bedd7c480',
    'skills/query-wiki': '0fda471fdc8d29bab8d46e475bdec2a1e5abc66fbc5be3d3c92dc29992f153e5',
}

shipped = {item[0]: item for item in system_sync._system_items()}

for key, old_hash in PINNED.items():
    check(f'{key} là khoá sync_brain thật sự dùng', key in shipped)
    check(f'{key} có hash bản cũ trong LEGACY_HASHES', old_hash in system_sync.LEGACY_HASHES.get(key, set()))
    if key in shipped:
        current = system_sync.skill_hash(shipped[key][3])
        check(f'{key}: hash bản cũ khác bản đang phát hành', current != old_hash)

# Copies of naota-builder that shipped later on: up to 1.174.0, and with 1.0.0.
for old_hash in (
    '693f8ee95a0e9a1b16fd70cfa5f3f7128e770fe924e3949dc43fc9cfbd069c9f',
    '1e8dffd74eaea013891dbea344fd87c2f84905c7af72864ded16ed57a5c5e600',
):
    check(f'naota-builder {old_hash[:8]} is a known shipped copy', old_hash in system_sync.LEGACY_HASHES['skills/naota-builder'])

# The mechanism itself: an untouched old copy is replaced, an edited one is kept.
brain = Path(tempfile.mkdtemp(prefix='legacy-g5-'))
try:
    key, _kind, slug, content, rel = shipped['skills/notes']
    old_text = '---\nname: notes\n---\nold seed text\n'
    edited_text = '---\nname: notes\n---\nthe owner wrote this\n'
    target = system_sync._item_destination(brain, 'skill', slug, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(old_text, encoding='utf-8')
    saved = set(system_sync.LEGACY_HASHES.get(key, set()))
    system_sync.LEGACY_HASHES[key] = saved | {system_sync.skill_hash(old_text)}
    try:
        report = system_sync.sync_brain(brain)
        check('bản cũ chưa sửa được thay bằng bản mới', key in report['updated'])
        check('nội dung trên đĩa là bản đang phát hành', target.read_text(encoding='utf-8') == content)

        other = Path(tempfile.mkdtemp(prefix='legacy-g5-user-'))
        try:
            other_target = system_sync._item_destination(other, 'skill', slug, rel)
            other_target.parent.mkdir(parents=True, exist_ok=True)
            other_target.write_text(edited_text, encoding='utf-8')
            kept = system_sync.sync_brain(other)
            check('bản chủ đã sửa được giữ nguyên', key in kept['kept_user'])
            check('chữ của chủ không bị ghi đè', other_target.read_text(encoding='utf-8') == edited_text)
        finally:
            shutil.rmtree(other, ignore_errors=True)
    finally:
        system_sync.LEGACY_HASHES[key] = saved
finally:
    shutil.rmtree(brain, ignore_errors=True)

if _fails:
    print(f'\nFAIL - test_system_sync_legacy: {len(_fails)} lỗi: {_fails}')
    sys.exit(1)
print('\nOK - test_system_sync_legacy: tất cả pass')
