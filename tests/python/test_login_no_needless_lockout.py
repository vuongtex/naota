"""The right owner is never kept out, or signed out, by an accident.

- a password with Vietnamese marks works from every keyboard: the same letters are sent composed
  or decomposed depending on the phone, the Mac or the typing tool;
- a server clock that was once ahead (common on a new VPS) does not refuse every 2FA code until
  the clock has caught up again;
- a full disk or a power cut while the session file is written does not sign every device out.
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import importlib
import json
import os
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from unittest.mock import patch

STATE = Path(tempfile.mkdtemp(prefix='naota-lockout-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
import config  # noqa: E402
import totp  # noqa: E402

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

# ----- the clock was ahead when the last code was used -----
secret = totp.sinh_secret()
now = time.time()
step = totp.buoc_hien_tai(now)
code = totp.ma_cua_buoc(secret, step)
check('a used code stays used', totp.kiem(secret, code, buoc_da_dung=step, at=now) is None)
check('a small step back still refuses the code',
      totp.kiem(secret, code, buoc_da_dung=step + 3, at=now) is None)
check('after a clock that was a day ahead the owner gets in',
      totp.kiem(secret, code, buoc_da_dung=step + 2880, at=now) == step)
check('and that code is then used up', totp.kiem(secret, code, buoc_da_dung=step, at=now) is None)

# ----- the disk is full while a session is saved -----
first = config.new_session('1.2.3.4', 'phone')
real_write = Path.write_text


def disk_full(self, text, *args, **kwargs):
    if '.sessions' not in self.name:
        return real_write(self, text, *args, **kwargs)
    real_write(self, text[: len(text) // 3], *args, **kwargs)
    raise OSError(28, 'No space left on device')


with patch.object(Path, 'write_text', disk_full):
    config.new_session('1.2.3.4', 'laptop')
importlib.reload(config)  # what a restart reads back
check('full disk: the signed-in phone stays signed in', config.valid_session(first))

# ----- one damaged line does not sign the others out -----
stored = json.loads(config._SESS_PATH.read_text(encoding='utf-8'))
stored['f' * 64] = 'not a time'
config._SESS_PATH.write_text(json.dumps(stored), encoding='utf-8')
importlib.reload(config)
check('one damaged entry: the phone stays signed in', config.valid_session(first))
check('one damaged entry: it opens nothing', 'f' * 64 not in config.SESSIONS)

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: no accident keeps the owner out')
