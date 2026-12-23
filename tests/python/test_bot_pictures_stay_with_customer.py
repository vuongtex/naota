"""A bot sends a customer no picture of somebody else.

    python tests/run.py bot_pictures_stay_with_customer
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile  # noqa: E401
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-botown-')
os.environ['NAOTA_REPLY_POLICY_SHADOW'] = '1'

import bot_images  # noqa: E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


brain = Path(tempfile.mkdtemp(prefix='naota-botown-brain-')).resolve()


def put(rel):
    target = brain / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b'\xff\xd8\xff' + b'0' * 50)
    return rel


def sent(rel, chat='100', **extra):
    return len(bot_images.pick(f'Xem ![a]({rel}) ạ', str(brain), chat, **extra)[1])


check('a product picture goes out', sent(put('attachments/ao.jpg')) == 1)
check("a picture in the shop's own folder goes out", sent(put('san-pham/vay.jpg')) == 1)
check('what a customer sent stays in', sent(put('inbox/khach/anh-cua-lan.jpg')) == 0)
check('so does one saved by Telegram', sent(put('inbox/telegram/7.jpg')) == 0)
check('and one kept with the notes', sent(put('memory/hop-dong.png')) == 0)
check('or in a hidden folder', sent(put('san-pham/.nhap/x.png')) == 0)
check("this chat's own folder goes out", sent(put('rieng-theo-nhom/100/hop-dong.jpg')) == 1)
check("another chat's folder does not", sent(put('rieng-theo-nhom/200/hop-dong.jpg')) == 0)
check('nor a file that names no chat', sent(put('rieng-theo-nhom/chung.jpg')) == 0)
if 'scope' in bot_images.pick.__code__.co_varnames:
    check('an API turn follows its own list', sent('rieng-theo-nhom/200/hop-dong.jpg', scope=('200',)) == 1)
    check('and nothing when the list is empty', sent('rieng-theo-nhom/100/hop-dong.jpg', scope=()) == 0)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
