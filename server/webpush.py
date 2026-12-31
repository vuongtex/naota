"""Web Push notices for the owner's browsers, with the encryption done in this file.

We skip `pywebpush` on purpose. It depends on `http-ece`, a source-only package that has to be
compiled while installing. NAOTA sets itself up on owners' computers and on VPSs with a single
`pip install -r requirements.txt`; one package that fails to build would block the whole install,
which is far too much to risk for a side feature. All that is needed here is `cryptography`,
already a NAOTA requirement.

What this file implements:
- RFC 8291: Web Push message encryption, the `aes128gcm` variant.
- RFC 8188: the aes128gcm layout, salt | rs | idlen | keyid | ciphertext.
- RFC 8292: VAPID. The server identifies itself to the push service with an ES256 JWT signed by a
  key that belongs to this machine. That key is made ONE time and stored in STATE_DIR, because a
  fresh key invalidates every subscription and so it must outlive NAOTA updates.

Key derivation (verified against the `http_ece` reference code), every step HKDF-SHA256:
    shared = ECDH(ephemeral private key, browser p256dh)
    ikm    = HKDF(shared, salt=auth, info="WebPush: info\\0" || ua_pub || as_pub, L=32)
    cek    = HKDF(ikm, salt=salt, info="Content-Encoding: aes128gcm\\0", L=16)
    nonce  = HKDF(ikm, salt=salt, info="Content-Encoding: nonce\\0", L=12)

Limits nothing here can lift:
- Browsers allow Web Push only in a secure context (https or localhost), so a NAOTA opened over
  plain http by LAN address can never register a browser.
- iOS 16.4+ delivers pushes only after the site has been added to the Home Screen."""

from __future__ import annotations

import base64, contextlib, json, os, struct, sys, threading, time
from pathlib import Path
from urllib.parse import urlsplit

import private_keys
import store_guard
from config import STATE_DIR

# Importing `cryptography` takes roughly 20 ms, so the functions that sign or encrypt import it
# themselves instead of paying that when main.py loads this module.

VAPID_FILE = STATE_DIR / 'vapid.json'
SUBS_FILE = STATE_DIR / 'push_subs.json'
_LOCK = threading.RLock()

# The push services guarantee 4096 bytes only for the ENCRYPTED body. Our framing (salt 16, rs 4,
# idlen 1, key 65, GCM tag 16, delimiter 1) uses 103 of them; the cap below keeps plenty spare.
MAX_PLAINTEXT = 3000
# A notice still reaches a browser whose computer was off, if it comes back within the day.
PUSH_TTL_SECONDS = 24 * 3600
# RFC 8292 caps the token at 24 hours; half of that tolerates a skewed clock.
_JWT_LIFETIME = 12 * 3600
_RECORD_SIZE = 4096
_DEFAULT_CONTACT = 'mailto:naota@users.noreply.github.com'
_COMPACT = (',', ':')
_GONE_STATUSES = (404, 410)


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def b64u_giai(s) -> bytes:
    """Decode base64url or plain base64, with or without padding."""
    text = str(s or '').strip().translate(str.maketrans('-_', '+/'))
    return base64.b64decode(text + '=' * (-len(text) % 4))


def _write_json_atomic(path: Path, data: dict, private: bool = False) -> None:
    """Write through a sibling temp file and rename; `private` limits it to the owner."""
    tmp = path.with_suffix('.json.tmp')
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    if private:
        with contextlib.suppress(OSError):
            os.chmod(tmp, 0o600)
    tmp.replace(path)


def _warn_write(path: Path, exc: Exception) -> None:
    print(f'[webpush] ghi {path.name} lỗi: {type(exc).__name__}: {exc}', file=sys.stderr)


# ---- The VAPID key pair (created once, stored in STATE_DIR) ----


def _uncompressed_point(public_key) -> bytes:
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    return public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def _p256():
    """The `ec` module and a fresh SECP256R1 curve object, imported only when needed."""
    from cryptography.hazmat.primitives.asymmetric import ec as ec_module

    return ec_module, ec_module.SECP256R1()


def _new_vapid_pair() -> dict:
    from cryptography.hazmat.primitives import serialization as ser

    ec_module, curve = _p256()
    key = ec_module.generate_private_key(curve)
    pem = key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption())
    return {
        'private_pem': pem.decode('ascii'),
        'public': b64u(_uncompressed_point(key.public_key())),
        'created': time.time(),
    }


_KEY_FILE_NAME = (
    'khoá thông báo điện thoại (cần bật lại thông báo trên từng máy)',
    'phone notification key (turn notifications on again on each device)',
)


def _is_pair(data) -> bool:
    return isinstance(data, dict) and bool(data.get('private_pem') and data.get('public'))


def khoa_vapid() -> dict:
    """The VAPID key pair of this machine: made the first time it is asked for, then kept.

    Replacing it would break every subscription already handed out (the push service rejects a
    different `k=`), so the file sits in STATE_DIR rather than next to the code. A file another
    program holds for a moment raises store_guard.StoreLocked instead of getting a new pair; a
    damaged one is moved aside first, and the owner is told."""
    with _LOCK:
        saved = store_guard.read_json(VAPID_FILE, valid=_is_pair, tell=_KEY_FILE_NAME)
        if saved:
            return saved
        made = _new_vapid_pair()
        try:
            # Other accounts on the machine must not be able to read the private key.
            _write_json_atomic(VAPID_FILE, made, private=True)
        except OSError as exc:
            _warn_write(VAPID_FILE, exc)
        return made


def khoa_cong_khai() -> str:
    return khoa_vapid()['public']


def lien_he() -> str:
    """The `sub` contact placed in the VAPID JWT (RFC 8292).

    It is never "localhost": the RFC asks for a mailto: or https: address that actually works.
    Google and Mozilla take nearly anything, but Apple validates it and replies 400 BadJwtToken,
    which is how a computer on Chrome/FCM got its notices while an iPhone heard nothing; this
    default exists to fix that. NAOTA_PUSH_CONTACT (mailto:... or https://...) overrides it."""
    configured = str(os.getenv('NAOTA_PUSH_CONTACT') or '').strip()
    return configured if configured.startswith(('mailto:', 'https://')) else _DEFAULT_CONTACT


def _b64_json(data: dict) -> str:
    return b64u(json.dumps(data, separators=_COMPACT).encode())


def _jwt_vapid(endpoint: str, contact: str = None) -> str:
    """The ES256 JWT this server shows the push service (RFC 8292).

    Push services expect the bare 64-byte r||s signature, while `cryptography` hands back DER;
    without the conversion at the end every service replies 401 and gives no reason."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    ec_module, _curve = _p256()
    who = contact or lien_he()
    private_key = load_pem_private_key(khoa_vapid()['private_pem'].encode('ascii'), password=None)
    parts = urlsplit(endpoint)
    body = {
        'aud': f'{parts.scheme}://{parts.netloc}',
        'exp': int(time.time()) + _JWT_LIFETIME,
        'sub': who,
    }
    signing_input = '.'.join((_b64_json({'typ': 'JWT', 'alg': 'ES256'}), _b64_json(body)))
    der = private_key.sign(signing_input.encode('ascii'), ec_module.ECDSA(hashes.SHA256()))
    r_int, s_int = decode_dss_signature(der)
    signature = b''.join(n.to_bytes(32, 'big') for n in (r_int, s_int))
    return f'{signing_input}.{b64u(signature)}'


def header_vapid(endpoint: str) -> dict:
    jwt = _jwt_vapid(endpoint)
    return {'Authorization': f'vapid t={jwt}, k={khoa_cong_khai()}'}


# ---- Encrypting the payload (RFC 8291 layered on RFC 8188) ----


def _content_keys(shared_secret, auth_secret, ua_public, as_public, salt):
    """(content encryption key, nonce) derived from the ECDH secret as RFC 8291 describes."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    def derive(material, key_salt, info, size):
        kdf = HKDF(algorithm=hashes.SHA256(), length=size, salt=key_salt, info=info)
        return kdf.derive(material)

    ikm = derive(shared_secret, auth_secret, b'WebPush: info\x00' + ua_public + as_public, 32)
    return (
        derive(ikm, salt, b'Content-Encoding: aes128gcm\x00', 16),
        derive(ikm, salt, b'Content-Encoding: nonce\x00', 12),
    )


def _aesgcm(cek):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM as cipher_class

    return cipher_class(cek)


def ma_hoa(plaintext: bytes, p256dh: str, auth: str, *, salt: bytes = None, khoa_tam=None) -> bytes:
    """Encrypted request body for a single push subscription.

    `salt` and `khoa_tam` (the ephemeral key) are there only so tests can fix their values. Real
    sends leave both random, as they must: one (ephemeral key, salt) pair used for two messages
    exposes the content key."""
    ec_module, curve = _p256()
    ua_key = b64u_giai(p256dh)
    secret = b64u_giai(auth)
    if len(ua_key) != 65 or ua_key[0] != 0x04:
        raise ValueError('p256dh không phải điểm P-256 dạng uncompressed 65 byte')
    if len(secret) != 16:
        raise ValueError('auth secret phải đúng 16 byte')
    data = plaintext[:MAX_PLAINTEXT]

    record_salt = salt or os.urandom(16)
    local = khoa_tam or ec_module.generate_private_key(curve)
    local_pub = _uncompressed_point(local.public_key())
    remote = ec_module.EllipticCurvePublicKey.from_encoded_point(curve, ua_key)
    cek, nonce = _content_keys(
        local.exchange(ec_module.ECDH(), remote), secret, ua_key, local_pub, record_salt
    )
    # A trailing 0x02 flags the final record (RFC 8188); everything goes in one record.
    ciphertext = _aesgcm(cek).encrypt(nonce, data + b'\x02', None)
    prefix = record_salt + struct.pack('!L', _RECORD_SIZE) + bytes([len(local_pub)]) + local_pub
    return prefix + ciphertext


def giai_ma(body: bytes, khoa_rieng_ua, auth: str) -> bytes:
    """Undo ma_hoa. Only tests call it, to show the round trip truly decrypts.

    Otherwise a test could merely see that some bytes were produced, and a mistake in the key
    derivation would show up only as a real browser quietly displaying nothing."""
    ec_module, curve = _p256()
    id_len = body[20]
    record_salt, sender_pub, ciphertext = body[:16], body[21 : 21 + id_len], body[21 + id_len :]
    ua_pub = _uncompressed_point(khoa_rieng_ua.public_key())
    remote = ec_module.EllipticCurvePublicKey.from_encoded_point(curve, sender_pub)
    shared = khoa_rieng_ua.exchange(ec_module.ECDH(), remote)
    cek, nonce = _content_keys(shared, b64u_giai(auth), ua_pub, sender_pub, record_salt)
    return _aesgcm(cek).decrypt(nonce, ciphertext, None).rstrip(b'\x02')


# ---- Stored subscriptions, one row per browser ----


_DEVICES_FILE_NAME = ('máy nhận thông báo', 'devices that get notifications')


def _has_devices(data) -> bool:
    return isinstance(data, dict) and isinstance(data.get('subs'), list)


def _load_subs() -> dict:
    """Every device; while the file cannot be read, an empty stand-in that is never saved."""
    try:
        data = store_guard.read_json(SUBS_FILE, valid=_has_devices, tell=_DEVICES_FILE_NAME)
    except store_guard.StoreLocked:
        return store_guard.Held(version=1, subs=[])
    return data or {'version': 1, 'subs': []}


def _save_subs(d: dict) -> None:
    try:
        store_guard.refuse_held(SUBS_FILE, d)
        _write_json_atomic(SUBS_FILE, d)
    except OSError as exc:
        _warn_write(SUBS_FILE, exc)


@contextlib.contextmanager
def _locked_store():
    """Hold the lock and hand over the stored subscriptions; the caller decides on saving."""
    with _LOCK:
        yield _load_subs()


def _without(entries: list, field: str, value) -> list:
    return [entry for entry in entries if entry.get(field) != value]


def dang_ky(sub: dict, nhan: str = '', phien: str = '') -> tuple:
    """Save ONE browser and return (ok, error). An endpoint seen before is UPDATED in place.

    Repeat calls are expected: the dashboard subscribes again each time it opens and gets the
    same endpoint back. Without the merge every reload would add a row and one more copy of each
    notice."""
    payload = sub or {}
    endpoint = str(payload.get('endpoint') or '').strip()
    key_pair = payload.get('keys') or {}
    p256dh = str(key_pair.get('p256dh') or '')
    auth = str(key_pair.get('auth') or '')
    if not endpoint.startswith('https://'):
        return False, 'endpoint không hợp lệ'
    if not (p256dh and auth):
        return False, 'thiếu khoá p256dh/auth'
    # A trial encryption now rejects unusable keys here rather than at the first real send.
    try:
        ma_hoa(b'x', p256dh, auth)
    except Exception as exc:
        return False, f'khoá không dùng được: {exc}'
    row = {
        'endpoint': endpoint,
        'p256dh': p256dh,
        'auth': auth,
        'nhan': str(nhan or '')[:120],
        'ts': time.time(),
    }
    # `phien` is a hash of the login used to subscribe (never the token itself). Logging out
    # removes the device, and when login is required a device whose login has ended receives
    # nothing (see gui_het).
    row.update({'phien': str(phien)[:32]} if phien else {})
    with _locked_store() as store:
        store['subs'] = _without(store['subs'], 'endpoint', endpoint) + [row]
        _save_subs(store)
    return True, ''


def _drop_where(field: str, value, save_always: bool = False) -> int:
    """Delete every subscription whose `field` equals `value`; return the number deleted."""
    with _locked_store() as store:
        kept = _without(store['subs'], field, value)
        dropped = len(store['subs']) - len(kept)
        store['subs'] = kept
        if dropped or save_always:
            _save_subs(store)
        return dropped


def huy_dang_ky(endpoint: str) -> bool:
    return _drop_where('endpoint', str(endpoint or '')) > 0


def danh_sach_sub() -> list:
    with _locked_store() as store:
        return list(store.get('subs') or [])


def so_sub() -> int:
    return len(danh_sach_sub())


def _record_result(endpoint: str, ok: bool, error: str) -> None:
    """Keep the outcome of the most recent send on the subscription it went to.

    Send errors used to reach only stderr, and nobody reads that on a home machine. The owner hit
    Test on the phone, the computer showed the notice, the phone did not, and the API still said
    ok=true because one device was enough. With a result per device the screen can say outright
    "iPhone: 400 BadJwtToken"."""
    with _locked_store() as store:
        found = [entry for entry in store['subs'] if entry.get('endpoint') == endpoint]
        if found:
            found[0].update(
                lan_cuoi=time.time(), ok_lan_cuoi=bool(ok), loi_lan_cuoi=str(error or '')[:200]
            )
            _save_subs(store)


_SERVICE_NAMES = (
    (('apple',), 'Apple (iPhone/iPad/Mac)'),
    (('google', 'fcm'), 'Google (Chrome/Android)'),
    (('mozilla',), 'Mozilla (Firefox)'),
    (('microsoft', 'windows'), 'Microsoft (Edge)'),
)


def ten_dich_vu(endpoint: str) -> str:
    """Human name of the push service, so the owner can tell the devices apart."""
    host = urlsplit(str(endpoint or '')).netloc.lower()
    names = (label for hints, label in _SERVICE_NAMES if any(h in host for h in hints))
    return next(names, host or '?')


def huy_theo_phien(phien: str) -> int:
    """Remove every device that subscribed under this login (on logout); return the count."""
    return _drop_where('phien', phien, save_always=True) if phien else 0


def _notice_payload(title, body, url, tag, quiet_if_visible, session_id, nid) -> bytes:
    notice = {'title': title, 'body': body, 'url': url, 'tag': tag}
    # push_policy.record_push's id comes back from sw.js when the notice is tapped or swiped
    # away, which is how NAOTA learns which notices deserve a buzz.
    extra = [('nid', str(nid) if nid else None)]
    # For things the owner may already be looking at (say a long chat turn that just finished),
    # the device with NAOTA open in front of them stays silent (dashboard/sw.js). Since
    # 2026-11-17 only a tab showing THIS very chat counts as looking.
    extra.append(('quiet_if_visible', True if quiet_if_visible else None))
    if quiet_if_visible:
        extra.append(('session_id', str(session_id) if session_id else None))
    notice.update((key, value) for key, value in extra if value is not None)
    packed = json.dumps(notice, ensure_ascii=False).encode('utf-8')
    while len(packed) > MAX_PLAINTEXT and notice['body']:
        # Shorten the words, never the packed bytes: cut JSON shows on the phone as raw text.
        over = len(packed) - MAX_PLAINTEXT
        notice['body'] = str(notice['body'])[: -max(1, over // 4 + 1)]
        packed = json.dumps(notice, ensure_ascii=False).encode('utf-8')
    return packed


def _push_headers(endpoint: str) -> dict:
    headers = header_vapid(endpoint)
    headers.update(
        {
            'Content-Encoding': 'aes128gcm',
            'TTL': str(PUSH_TTL_SECONDS),
            'Content-Type': 'application/octet-stream',
            'Urgency': 'normal',
        }
    )
    return headers


async def _deliver(client, entry: dict, payload: bytes) -> dict:
    """Send to one subscription and return its report row ({dich_vu, nhan, ok, ma, loi})."""
    endpoint = entry['endpoint']
    row = {'dich_vu': ten_dich_vu(endpoint), 'nhan': entry.get('nhan', ''), 'ok': False}
    row.update(ma=0, loi='')
    try:
        body = ma_hoa(payload, entry['p256dh'], entry['auth'])
        response = await client.post(endpoint, content=body, headers=_push_headers(endpoint))
        code = row['ma'] = response.status_code
        if code in _GONE_STATUSES:
            row['loi'] = 'đăng ký đã hết hiệu lực - đã dọn'
            return row
        if 200 <= code < 300:
            row['ok'] = True
            return row
        row['loi'] = (response.text or '').strip()[:200] or f'HTTP {code}'
        print(f"[webpush] {code} từ {urlsplit(endpoint).netloc}: {row['loi']}", file=sys.stderr)
    except Exception as exc:
        row['loi'] = f'{type(exc).__name__}: {exc}'[:200]
        print(f"[webpush] gửi lỗi: {row['loi']}", file=sys.stderr)
    return row


def _someone_is_watching(session_id: str) -> bool:
    """The owner has this chat open on some device right now. A service worker sees only the
    tabs on its own device, so this check across devices must be made on the server."""
    import push_presence

    return push_presence.watching(session_id)


async def gui_het(
    tieu_de: str,
    than: str,
    url: str = '/',
    tag: str = 'naota',
    phien_hop_le=None,
    quiet_if_visible: bool = False,
    session_id: str = '',
    nid: str = '',
) -> tuple:
    """Send ONE notice to EVERY registered browser; return (delivered, removed, details).

    Going to all of them is intended: notices are switched on per device, so each device that
    switched them on has to ring. Hitting Test on the phone and hearing only the computer is a bug.

    When the push service answers 404 or 410 the subscription is DEAD (app removed, site data
    wiped) and it is removed right away; otherwise the list keeps growing and every notice spends
    a request that cannot work. Any OTHER error stays on the subscription for the screen to show."""
    if quiet_if_visible and session_id and _someone_is_watching(session_id):
        return 0, 0, []
    tieu_de, than = private_keys.hide((tieu_de, than))
    # phien_hop_le holds the logins that are still valid, or is None when no login is required.
    # A device tied to a login that ended (logged out elsewhere, expired) is left out, since the
    # browser may belong to someone else by now.
    targets = [
        entry
        for entry in danh_sach_sub()
        if phien_hop_le is None or not entry.get('phien') or entry.get('phien') in phien_hop_le
    ]
    if not targets:
        return 0, 0, []
    payload = _notice_payload(tieu_de, than, url, tag, quiet_if_visible, session_id, nid)
    import httpx

    details, dead = [], []
    async with httpx.AsyncClient(timeout=15) as client:
        for entry in targets:
            row = await _deliver(client, entry, payload)
            details.append(row)
            if row['ma'] in _GONE_STATUSES:
                dead.append(entry['endpoint'])
            if entry['endpoint'] not in dead:
                _record_result(entry['endpoint'], row['ok'], row['loi'])
    for endpoint in dead:
        huy_dang_ky(endpoint)
    return sum(1 for row in details if row['ok']), len(dead), details
