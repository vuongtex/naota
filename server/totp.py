"""The arithmetic of the second factor: RFC 6238 codes, QR code, recovery codes."""
import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote

STEP_SECONDS, DIGITS = 30, 6
SECRET_BYTES = 20  # 160 bits
RECOVERY_CODES = 10
RECOVERY_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
PBKDF2_ROUNDS = 120_000
QR_SCALE, QR_BORDER = 7, 4


def new_secret():
    return base64.b32encode(secrets.token_bytes(SECRET_BYTES)).decode()


def code_at(secret, step):
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    mac = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    start = mac[-1] & 15
    number = struct.unpack(">I", mac[start:start + 4])[0] & 0x7FFFFFFF
    return str(number % 10 ** DIGITS).zfill(DIGITS)


def matching_step(secret, code, now):
    """The step whose code this is, one step early or late allowed; else None."""
    current, found = int(now // STEP_SECONDS), None
    for step in (current - 1, current, current + 1):
        if step >= 0 and hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            found = step
    return found


def key_uri(issuer, account, secret):
    """What the QR says. The standard's defaults are left out: fewer dots."""
    issuer, account = quote(issuer, safe=""), quote(account, safe="")
    return f"otpauth://totp/{issuer}:{account}?secret={secret}&issuer={issuer}"


def qr_svg(text):
    """A QR that scans from a dark page: its own white ground and margin.

    "" when segno is missing; the page then offers typing the key by hand.
    """
    try:
        import segno
        rows = [bytes(row) for row in segno.make(text, error="l", micro=False).matrix]
    except Exception:
        return ""
    size, path = len(rows) + 2 * QR_BORDER, []
    for y, row in enumerate(rows, QR_BORDER):
        path += [f"M{x} {y}h1v1h-1z" for x, dark in enumerate(row, QR_BORDER) if dark]
    pixels = size * QR_SCALE
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{pixels}" height="{pixels}" '
            f'viewBox="0 0 {size} {size}" shape-rendering="crispEdges">'
            f'<path fill="#fff" d="M0 0h{size}v{size}H0z"/><path d="{"".join(path)}"/></svg>')


def slow_hash(text, salt):
    return hashlib.pbkdf2_hmac("sha256", text.encode("utf-8", "replace"), salt.encode("utf-8", "replace"),
                               PBKDF2_ROUNDS).hex()


def salted(text):
    salt = secrets.token_hex(16)
    return {"hash": slow_hash(text, salt), "salt": salt}


def is_salted(text, stored):
    return hmac.compare_digest(slow_hash(text, stored["salt"]).encode(),
                               stored["hash"].encode("utf-8", "replace"))


def new_recovery_codes():
    def four():
        return "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(4))
    return [f"{four()}-{four()}" for _ in range(RECOVERY_CODES)]
