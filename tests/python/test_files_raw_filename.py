"""/files/raw has to keep the real file name, accents and all, and send the right Office types.

Run with: python tests/run.py files_raw_filename

Seen on a Windows Server install: the route answered with a bare `Content-Disposition: inline`,
so a browser that cannot show an .xlsx saved it as "raw" with no extension. And with no system
mime.types file, .xlsx/.docx/.pptx went out as application/octet-stream. A Vietnamese name such
as "Báo cáo.xlsx" must still give a header made only of ASCII characters.
"""

import _paths  # noqa: F401
import os
import sys
import tempfile
from contextlib import suppress
from pathlib import Path
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-files-raw-')
with suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import main  # noqa: E402

failed_checks = []

SAMPLE_DIR = Path(tempfile.mkdtemp(prefix='naota-files-raw-brain-'))
XLSX_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
# Suffix -> a piece of the Office content type it must be served with.
OFFICE_TYPES = {
    '.docx': 'wordprocessingml.document',
    '.pptx': 'presentationml.presentation',
}
ACCENTED_NAMES = ('Báo cáo.xlsx', 'á.pdf')


def check(label, passed, detail=''):
    if not passed:
        failed_checks.append(label)
        label += f'  [{detail}]' if detail else ''
    print(('ok   ' if passed else 'FAIL ') + label)


def serve(file_name, download=False):
    """Drop a small zip-like file in place and let the /files/raw handler answer for it."""
    on_disk = SAMPLE_DIR / file_name
    on_disk.write_bytes(b'PK\x03\x04 test')
    with patch.object(main, '_safe_serve_path', lambda brain, path: on_disk):
        return main.raw_file_response('brain', file_name, dl=download)


def disposition_of(response):
    return response.headers.get('content-disposition', '')


def type_of(response, fallback=None):
    return response.headers.get('content-type', fallback)


spreadsheet = serve('bang-tinh.xlsx')
inline_header = disposition_of(spreadsheet)
check(
    'an inline reply still names the file',
    inline_header.startswith('inline') and 'filename="bang-tinh.xlsx"' in inline_header,
    inline_header,
)
check(
    'an .xlsx goes out with the spreadsheet type',
    type_of(spreadsheet) == XLSX_TYPE,
    type_of(spreadsheet),
)
check(
    'the nosniff header is kept',
    spreadsheet.headers.get('x-content-type-options') == 'nosniff',
)

for suffix, expected_fragment in OFFICE_TYPES.items():
    check(
        f'an {suffix} goes out with its Office type',
        expected_fragment in type_of(serve('tep' + suffix), ''),
    )

for name in ACCENTED_NAMES:
    accented_header = disposition_of(serve(name))
    check(
        'the header stays ASCII for the accented name ' + name,
        accented_header.isascii(),
        accented_header,
    )
    check(
        '... and carries the RFC 5987 UTF-8 name for ' + name,
        accented_header.startswith('inline') and "filename*=utf-8''" in accented_header,
        accented_header,
    )

download_header = disposition_of(serve('bang-tinh.xlsx', download=True))
check(
    'CANARY: asking for dl=1 still means a download',
    download_header.startswith('attachment'),
    download_header,
)

if failed_checks:
    print(f'\n{len(failed_checks)} FAIL')
    sys.exit(1)
print('\nOK - test_files_raw_filename: all passed')
