"""Mã hoá bí mật trước khi ghi xuống đĩa (API key, token MCP...) bằng Fernet (AES128-CBC + HMAC).

- Mỗi máy có một khoá riêng ở STATE_DIR/.secret_key, sinh ra một lần và không bao giờ vào git
  (STATE_DIR nằm trong gitignore).
- Giá trị đã mã hoá bắt đầu bằng "enc:". Máy chưa cài thư viện cryptography thì giá trị được lưu
  dạng "plain:" kèm cảnh báo, người dùng vẫn làm tiếp được (`pip install cryptography` để bật mã hoá).
- Mất file khoá thì giải mã cho ra "" và người dùng nhập lại bí mật của kết nối đó. Chấp nhận như
  vậy còn an toàn hơn để lộ khoá."""

import os
import sys
from contextlib import suppress

from config import STATE_DIR

_KEY_PATH = STATE_DIR / '.secret_key'
# Trạng thái bộ mã hoá: None là chưa dựng; False là không dựng được (thiếu thư viện hoặc khoá hỏng);
# còn lại là đối tượng Fernet. Test gán lại None để giả như vừa khởi động lại.
_fernet = None

_ENC = 'enc:'
_PLAIN = 'plain:'
_TAGGED = (_ENC, _PLAIN)


def _warn(message: str) -> None:
    print('[secrets]', message, file=sys.stderr)


def _machine_key(fernet_cls) -> bytes:
    """Đọc khoá của máy; chưa có thì sinh khoá mới, ghi xuống và khoá quyền đọc lại."""
    if not _KEY_PATH.exists():
        new_key = fernet_cls.generate_key()
        _KEY_PATH.write_bytes(new_key)
        # Windows và các hệ tệp không có quyền kiểu Unix: bỏ qua, khoá vẫn dùng bình thường.
        with suppress(Exception):
            os.chmod(_KEY_PATH, 0o600)
        return new_key
    return _KEY_PATH.read_bytes().strip()


def _make_fernet():
    """Dựng Fernet từ khoá của máy; trả False (kèm cảnh báo) khi không dựng được."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _warn("thiếu lib cryptography - secret lưu 'plain:' (chạy: pip install cryptography)")
        return False
    try:
        key = _machine_key(Fernet)
        return Fernet(key)
    except Exception as exc:
        _warn(f'không init được key: {exc}')
        return False


def _cipher():
    """Fernet của máy, chỉ dựng ở lần gọi đầu tiên; None khi máy này không mã hoá được."""
    global _fernet
    if _fernet is None:
        _fernet = _make_fernet()
    return _fernet if _fernet else None


def _wrap(cipher, plain_text: str) -> str:
    sealed = cipher.encrypt(plain_text.encode('utf-8'))
    return _ENC + sealed.decode('ascii')


def _unwrap(token: str) -> str:
    """Giải phần sau "enc:". Không có khoá hoặc khoá không khớp thì cảnh báo và trả ""."""
    cipher = _cipher()
    if cipher is None:
        _warn('gặp giá trị enc: nhưng thiếu cryptography/key - trả rỗng')
        return ''
    try:
        return cipher.decrypt(token.encode('ascii')).decode('utf-8')
    except Exception:
        _warn('giải mã thất bại (file key đổi?) - cần nhập lại secret')
        return ''


def encrypt(value):
    """Mã hoá một chuỗi. Gọi lại bao nhiêu lần cũng vậy: giá trị không phải chuỗi, chuỗi rỗng, hoặc
    đã có tiền tố 'enc:' / 'plain:' thì trả lại y nguyên."""
    if isinstance(value, str) and value and not value.startswith(_TAGGED):
        cipher = _cipher()
        if cipher is None:
            return _PLAIN + value
        return _wrap(cipher, value)
    return value


def decrypt(value):
    """Giải mã. Giá trị cũ chưa có tiền tố (registry từ thời chưa mã hoá) được trả nguyên văn."""
    if not isinstance(value, str) or value == '':
        return value or ''
    if value.startswith(_ENC):
        return _unwrap(value[len(_ENC) :])
    if value.startswith(_PLAIN):
        return value[len(_PLAIN) :]
    return value


def encryption_available() -> bool:
    """Có mã hoá thật hay không. Dùng cho bằng chứng và tệp công cụ phải được mã hoá; lưu
    ``plain:`` không tính là có."""
    return _cipher() is not None


def encrypt_required(value: str) -> str:
    """Như `encrypt` nhưng bắt buộc: không có Fernet hay khoá hợp lệ thì báo lỗi, không lưu trần."""
    if isinstance(value, str):
        cipher = _cipher()
        if cipher is None:
            raise RuntimeError('encryption_unavailable')
        return _wrap(cipher, value)
    raise TypeError('value_must_be_text')


def _each_value(d, convert) -> dict:
    return {key: convert(val) for key, val in (d or {}).items()}


def encrypt_map(d):
    return _each_value(d, encrypt)


def decrypt_map(d):
    return _each_value(d, decrypt)
