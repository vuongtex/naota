"""A script that sends back the session name of the last answer stays in the same chat.

    python tests/run.py cli_session_name_returns
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile  # noqa: E401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-clisid-')
from routes import cli_channel  # noqa: E402

key = cli_channel.session_key
first = key('bao-cao')
checks = {
    'the name from the answer means the same chat': key(first) == first == 'cli:bao-cao',
    'other names stay apart': key('khac') != first,
    'odd characters are still dropped': key('../a b') == 'cli:ab' and key('') == 'cli:default',
}
for name, passed in checks.items():
    print(('ok   ' if passed else 'FAIL ') + name)
sys.exit(0 if all(checks.values()) else 1)
