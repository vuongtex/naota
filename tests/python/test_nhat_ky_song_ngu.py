"""Release notes in two languages: CHANGELOG.md (the Vietnamese original) plus
CHANGELOG.en.md.

    python tests/run.py nhat_ky_song_ngu

The Updates page in the app reads CHANGELOG.md; a device set to English sees the
translation from CHANGELOG.en.md for every version that has one. The two files
evolve separately, so this test is the GATE: from the starting version onward,
any version in CHANGELOG.md that is missing from CHANGELOG.en.md is red. Without
it, the English file would quietly stop at whichever version someone last
remembered to translate."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import re
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-cl-'))
import release_notes  # noqa: E402

failed_labels = []
VIETNAMESE_LETTERS = re.compile('[ăđơưảãạằắẳẵặầấẩẫậẻẽẹềếểễệỉĩịỏõọồốổỗộờớởỡợủũụừứửữựỳỷỹỵ]', re.I)
FIRST_TRANSLATED = (0, 66, 0)  # English translations start at this version


def expect(label, passed, note=''):
    print(f'{"ok  " if passed else "FAIL"} {label}' + ('' if passed else f'  [{note}]'))
    if not passed:
        failed_labels.append(label)


def version_key(version):
    return tuple(int(part) for part in version.split('.'))


def releases_by_version(markdown):
    return {release['version']: release for release in release_notes.parse(markdown)}


vi_md = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
en_md = (ROOT / 'CHANGELOG.en.md').read_text(encoding='utf-8')
vi_releases = releases_by_version(vi_md)
en_releases = releases_by_version(en_md)

expect('CHANGELOG.en.md đọc ra được phiên bản', len(en_releases) >= 1, len(en_releases))
expect(
    'bản tiếng Anh không có phiên bản lạ (mọi bản đều có trong CHANGELOG.md)',
    set(en_releases) <= set(vi_releases),
    set(en_releases) - set(vi_releases),
)
untranslated = sorted(
    (v for v in vi_releases if version_key(v) >= FIRST_TRANSLATED and v not in en_releases),
    key=version_key,
    reverse=True,
)
expect(
    'CHỐT: mọi phiên bản trong CHANGELOG.md đều có bản tiếng Anh',
    not untranslated,
    'thiếu: ' + ', '.join(untranslated[:5]) + ' - viết thêm khối đó vào CHANGELOG.en.md',
)
mismatched = [
    version
    for version, release in en_releases.items()
    if len(release['sections']) != len(vi_releases[version]['sections'])
    or not all(section['items'] for section in release['sections'])
]
expect(
    'mỗi phiên bản dịch có cùng số nhóm thay đổi và không nhóm nào rỗng',
    not mismatched,
    mismatched[:5],
)
# "Tiếng Việt" is the label of the language switch button in the UI, so it stays as is in
# the English file.
english_body = en_md.split('## [', 1)[1] if '## [' in en_md else ''
english_body = english_body.replace('Tiếng Việt', '')
expect(
    'phần nội dung tiếng Anh không lẫn chữ Việt',
    not VIETNAMESE_LETTERS.search(english_body),
    VIETNAMESE_LETTERS.findall(english_body)[:5],
)
expect('không em dash / en dash', chr(0x2014) not in en_md and chr(0x2013) not in en_md)
expect(
    'hai file có dòng chuyển ngôn ngữ trỏ nhau',
    '(CHANGELOG.en.md)' in vi_md and '(CHANGELOG.md)' in en_md,
)


# The real overlay, offline: the copy on GitHub counts as not downloadable.
def page(language):
    notes = release_notes.ReleaseNotes(
        ROOT, lambda: newest_version, lambda a, b: (version_key(a) > version_key(b)) - (version_key(a) < version_key(b)),
        lambda name: (404, ''), languages=lambda: (language, 'vi', 'en'))
    return notes.page(limit=8)['releases']


newest_version = max(vi_releases, key=version_key)
shown_vi, shown_en = page('vi'), page('en')
expect('người xem tiếng Việt: giữ nguyên tiếng Việt',
       all(r['sections'] == vi_releases[r['version']]['sections'] and 'lang' not in r for r in shown_vi))
for release in shown_en:
    known = en_releases.get(release['version'])
    expect(f"người xem tiếng Anh: {release['version']}",
           release['sections'] == (known or vi_releases[release['version']])['sections']
           and (release.get('lang') == 'en') is bool(known))

print()
if failed_labels:
    print(f'THẤT BẠI {len(failed_labels)}: {failed_labels}')
    sys.exit(1)
print('OK - test_nhat_ky_song_ngu: tất cả pass')
