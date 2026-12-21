"""With no sign-in password set, the Store refusal explains why (owner report 2026-11-17).

Run offline with: python tests/run.py store_need_password

A local install that has no password opens every page without a login. The Store is the exception:
installing a pack runs third-party code inside the server, so it demands a real session, and a
session can never exist without a password. The old reply ("Sign in to Naota to manage packs.")
therefore shut the Store for good and gave no reason. The refusal now carries `need_password` and
names the page where a password can be set. An install that already has a password keeps the old
wording.
"""

import _paths  # noqa: F401  (server/ on sys.path, test switches on)
import json
import os
import tempfile
from unittest import mock

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-store-pw-'))

import routes.packs as packs_routes  # noqa: E402

failures = []


def check(name, passed, detail=None):
    line = ('ok   ' if passed else 'FAIL ') + name
    if not passed:
        failures.append(name)
        if detail is not None:
            line += f'  [{detail}]'
    print(line)


def store_refusal(has_password):
    """The Store guard's refusal, with auth_enabled() forced to answer `has_password`."""
    with mock.patch.object(packs_routes.cfgmod, 'auth_enabled', lambda: has_password):
        response = packs_routes._tu_choi()
    return response.status_code, json.loads(response.body)


# No password on this install.
status, body = store_refusal(False)
check(
    'no password: still refused with 401',
    status == 401 and body.get('ok') is False,
    (status, body),
)
check('no password: says need_password', body.get('need_password') is True, body)
text = body.get('error', '')
check(
    'no password: the message points at the Account page',
    'Account' in text or 'Tài khoản' in text,
    body.get('error'),
)

# A password exists, so the old refusal stays as it was.
status, body = store_refusal(True)
check('password set: still refused with 401', status == 401, status)
check(
    'password set: no need_password, so the page does not send people to set one again',
    body.get('need_password') is False,
    body,
)


def test_store_need_password():
    assert not failures, failures


if __name__ == '__main__':
    raise SystemExit(1 if failures else 0)
