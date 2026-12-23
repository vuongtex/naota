"""Phones keep getting notifications when a file is damaged or held for a moment.

    python tests/run.py push_devices_survive
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, os, sys, tempfile  # noqa: E401
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-pushkeep-')
import webpush  # noqa: E402

failed = []


def check(name, passed):
    print(("ok   " if passed else "FAIL ") + name)
    if not passed:
        failed.append(name)

from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

phone = ec.generate_private_key(ec.SECP256R1())
keys = {'p256dh': webpush.b64u(webpush._uncompressed_point(phone.public_key())), 'auth': webpush.b64u(b'a' * 16)}


def device(name):
    return webpush.dang_ky({'endpoint': f'https://push.example/{name}', 'keys': keys}, name)


first = webpush.khoa_vapid()['public']
device('one')
real = Path.read_bytes, Path.read_text


def busy(self, *args, **kwargs):
    if self.name in ('vapid.json', 'push_subs.json'):
        raise PermissionError('held by another program')
    return real[0](self) if not args and not kwargs else real[1](self, *args, **kwargs)


Path.read_bytes, Path.read_text = busy, busy
try:
    webpush.khoa_vapid()
except OSError:
    pass
device('two')
Path.read_bytes, Path.read_text = real
check('a key held for a moment is not replaced', webpush.khoa_vapid()['public'] == first)
check('nor is the list of devices', [d['nhan'] for d in webpush.danh_sach_sub()][:1] == ['one'])

webpush.SUBS_FILE.write_text('{"version": 1, "subs": [', encoding='utf-8')
device('three')
aside = [p for p in webpush.SUBS_FILE.parent.iterdir() if p.name.startswith('push_subs.broken')]
check('a damaged list is kept aside', len(aside) == 1 and webpush.so_sub() == 1)

packed = webpush._notice_payload('Đơn mới', 'đơn hàng ' * 900, '/', 't', False, '', 7)
opened = json.loads(webpush.giai_ma(webpush.ma_hoa(packed, keys['p256dh'], keys['auth']), phone, keys['auth'])) if len(packed) <= 3000 else {}
check('a very long notice still opens on the phone', opened.get('title') == 'Đơn mới' and opened.get('nid') == '7')

print("\n" + ("FAILED: " + ", ".join(failed) if failed else "All checks passed."))
sys.exit(1 if failed else 0)
