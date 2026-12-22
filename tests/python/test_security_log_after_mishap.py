"""The security log keeps telling the owner things after something went wrong.

- one damaged line (a power cut in the middle of a write) does not close the Security tab;
- after the account was changed outside Naota, the very next sign-in is news again.
"""

import _paths  # noqa: E402,F401  - private temp folder, removed on exit (see _paths.py)
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-seclog-')
import security_log  # noqa: E402

FAILED = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


security_log.record('login_ok', user='Đức')
log = security_log.state_dir() / security_log.LOG_NAME
with open(log, 'ab') as handle:
    handle.write(b'{"event": "login_ok", "user": "\xc4')  # cut inside a letter
security_log.record('login_fail', user='x')
security_log.record('logout', user='x')
try:
    names = [entry['event'] for entry in security_log.recent(10)]
except ValueError as exc:
    names = [repr(exc)]
check('a damaged line: the rest is still listed', names[0] == 'logout' and names[-1] == 'login_ok', names)
check('a damaged line: the event after it is not lost', 'login_fail' in names, names)

HOME, STRANGER = '203.0.113.5', '198.51.100.7'
check('the first sign-in ever is not news', security_log.note_login_network(HOME) is False)
check('the same network is not news', security_log.note_login_network(HOME) is False)
check('another network is news', security_log.note_login_network(STRANGER) is True)
security_log.forget_networks()
check('after an outside change the next sign-in is news', security_log.note_login_network(STRANGER))
check('and so is the owner\'s own', security_log.note_login_network(HOME))
check('then known again', security_log.note_login_network(HOME) is False)

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: the security log survives a mishap')
