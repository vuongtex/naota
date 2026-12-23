"""The right owner is never kept out, or signed out, by an accident.

- a password with Vietnamese marks works from every keyboard: the same letters are sent composed
  or decomposed depending on the phone, the Mac or the typing tool.
(a server clock that was once ahead: test_two_factor.py; a full disk or a damaged session file:
test_login_sessions.py)
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import os
import sys
import tempfile
import unicodedata
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-lockout-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
import config  # noqa: E402

FAILED = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


# ----- Vietnamese passwords, typed on different devices -----
COMPOSED = 'Mật khẩu của Đức 2026'
TONES = {'\u0300', '\u0301', '\u0303', '\u0309', '\u0323'}


def tone_apart(text):
    """What typing tools send in their "combined Unicode" mode: â stays one letter, the tone is apart."""
    out = []
    for letter in text:
        parts = unicodedata.normalize('NFD', letter)
        tone = ''.join(mark for mark in parts if mark in TONES)
        rest = ''.join(mark for mark in parts if mark not in TONES)
        out.append(unicodedata.normalize('NFC', rest) + tone)
    return ''.join(out)


FORMS = {
    'composed': COMPOSED,
    'decomposed': unicodedata.normalize('NFD', COMPOSED),
    'tone apart': tone_apart(COMPOSED),
}
assert len(set(FORMS.values())) == 3
for saved_as, saved in FORMS.items():
    digest, salt = config.hash_password(saved)
    account = {'auth': {'username': 'Đức', 'password_hash': digest, 'salt': salt}}
    for typed_as, typed in FORMS.items():
        check(f'set {saved_as}, typed {typed_as}', config.verify_password(typed, account))
    check(f'set {saved_as}: other letters are refused',
          not config.verify_password('Mat khau cua Duc 2026', account))
    check(f'set {saved_as}: an empty password is refused', not config.verify_password(' ', account))
check('a user name matches in any form', config.username_matches(
    unicodedata.normalize('NFD', 'đỨC'), {'auth': {'username': 'Đức'}}))

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: no accident keeps the owner out')
