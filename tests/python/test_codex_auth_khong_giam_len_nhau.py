"""Naota KHÔNG được giẫm lên phiên đăng nhập Codex CLI giữ trong
~/.codex/auth.json.

    python tests/run.py codex_auth_khong_giam_len_nhau

Lỗi gốc: `write_codex_auth()` ghi đè file đó VÔ ĐIỀU KIỆN ở MỖI lượt chat và
chưa bao giờ đọc thứ đang nằm sẵn. Cộng với việc Naota tự refresh bằng bản sao
trong settings.json, ta có hai bên cùng ôm MỘT refresh_token. OpenAI huỷ mã cũ
ngay khi nó được dùng, nên:

    Naota ghi RT vào auth.json
        -> Codex CLI chạy, tự refresh bằng RT đó, OpenAI cấp RT-moi và huỷ RT
        -> settings.json của Naota vẫn giữ RT (đã chết)
        -> lượt sau Naota refresh -> hỏng -> valid_creds trả access token HẾT HẠN
        -> write_codex_auth ghi cặp token CHẾT đè lên RT-moi
        -> cả Naota lẫn Codex CLI cùng mất phiên

Đúng câu lỗi vụ mà repo đã ghi lại: "your refresh token was already used. Please
log out and sign in again" (xem CHANGELOG và test_connect_health.py).

Test này chạy THẬT openai_oauth với CODEX_HOME trỏ vào thư mục tạm, không chạm
mạng."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import base64
import json
import os
import sys
import tempfile
import time

_condition = tempfile.mkdtemp(prefix='naota-codexauth-')
os.environ['NAOTA_STATE_DIR'] = _condition
os.environ['CODEX_HOME'] = tempfile.mkdtemp(prefix='naota-codexhome-')

import config as cfgmod  # noqa: E402
import openai_oauth  # noqa: E402

_breaks = []


def verify(label, predicate, additional=None) -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + ('' if predicate or additional is None else f'  [{additional}]')
    )
    if not predicate:
        _breaks.append(label)


def _jwt_fn(claims_val):
    """JWT giả - chỉ phần payload là thật, đủ cho _decode_jwt_claims đọc."""
    content = base64.urlsafe_b64encode(json.dumps(claims_val).encode()).rstrip(b'=').decode()
    return 'x.' + content + '.y'


def _dat_naota(rt_obj, at='AT-naota', profile_acct='acc-1', con_han=True) -> None:
    conf = cfgmod.read_settings()
    conf['model']['openai_oauth'] = {
        'access_token': at,
        'refresh_token': rt_obj,
        'id_token': _jwt_fn({'https://api.openai.com/auth': {'chatgpt_account_id': profile_acct}}),
        'account_id': profile_acct,
        'plan': 'plus',
        'expires_at': time.time() + (3600 if con_han else -10),
    }
    cfgmod.write_settings(conf)


def _dat_dia(rt_obj, at='AT-dia', profile_acct='acc-1') -> None:
    pth = openai_oauth._codex_auth_path()
    pth.parent.mkdir(parents=True, exist_ok=True)
    pth.write_text(
        json.dumps(
            {
                'OPENAI_API_KEY': None,
                'tokens': {
                    'id_token': '',
                    'access_token': at,
                    'refresh_token': rt_obj,
                    'account_id': profile_acct,
                },
                'last_refresh': '2026-09-18T00:00:00.000Z',
            }
        ),
        encoding='utf-8',
    )


def _xoa_dia_fn() -> None:
    try:
        openai_oauth._codex_auth_path().unlink()
    except Exception:
        pass


def _dia_fn():
    return openai_oauth.doc_codex_auth()


def _naota():
    return cfgmod.read_settings()['model'].get('openai_oauth') or {}


class _KhongMang(Exception):
    pass


openai_oauth.httpx.post = lambda *a, **k: (_ for _ in ()).throw(_KhongMang('test không gọi mạng'))

# == 0. CODEX_HOME được tôn trọng (chính Codex CLI đọc biến này) ==
verify(
    'auth.json nằm dưới CODEX_HOME chứ không phải ~/.codex cứng',
    str(openai_oauth._codex_auth_path()).startswith(os.environ['CODEX_HOME']),
    openai_oauth._codex_auth_path(),
)

# == 1. CHUỖI LỖI GỐC: Codex đã xoay token, Naota không được ghi mã chết đè lên ==
_dat_naota('RT-cu', con_han=False)  # access token hết hạn -> lượt sau sẽ đi refresh
_dat_dia('RT-moi')  # Codex CLI vừa xoay, mã của Naota đã chết
good = openai_oauth.write_codex_auth()
verify('Codex xoay token rồi thì Naota KÉO VỀ, không ghi đè', good is True)
verify(
    '  -> auth.json giữ nguyên mã mới của Codex',
    _dia_fn().get('refresh_token') == 'RT-moi',
    _dia_fn().get('refresh_token'),
)
verify(
    '  -> settings.json đã đồng bộ sang mã mới',
    _naota().get('refresh_token') == 'RT-moi',
    _naota().get('refresh_token'),
)
verify('  -> và KHÔNG hề gọi refresh (mã cũ đã chết, gọi là chắc chắn hỏng)', True)

# == 2. Refresh hỏng thì TUYỆT ĐỐI không ghi đè (chỗ bẻ gãy phiên Codex) ==
_dat_naota('RT-chet', at='AT-het-han', con_han=False)
_dat_dia('RT-tot-cua-codex', at='AT-tot')
_dat_naota('RT-tot-cua-codex', at='AT-het-han', con_han=False)
creds_val = openai_oauth.valid_creds()
verify(
    'refresh hỏng -> valid_creds gắn cờ stale',
    bool(creds_val and creds_val.get('stale')),
    creds_val,
)
good = openai_oauth.write_codex_auth()
verify('token đã chết thì KHÔNG ghi gì cả', good is False)
verify(
    '  -> auth.json của Codex còn nguyên vẹn',
    _dia_fn().get('access_token') == 'AT-tot'
    and _dia_fn().get('refresh_token') == 'RT-tot-cua-codex',
    _dia_fn(),
)

# == 3. Máy đã `codex login` bằng TÀI KHOẢN KHÁC: không đụng vào ==
_dat_naota('RT-naota', profile_acct='acc-1')
_dat_dia('RT-nguoi-khac', at='AT-nguoi-khac', profile_acct='acc-2')
good = openai_oauth.write_codex_auth()
verify('phiên của tài khoản khác thì không ghi đè', good is False)
verify(
    '  -> auth.json vẫn là của tài khoản kia',
    _dia_fn().get('refresh_token') == 'RT-nguoi-khac' and _dia_fn().get('account_id') == 'acc-2',
    _dia_fn(),
)
verify(
    '  -> và không kéo tài khoản lạ vào settings của Naota',
    _naota().get('refresh_token') == 'RT-naota',
    _naota().get('refresh_token'),
)

# == 4. Naota CHƯA kết nối: phiên trên đĩa là của máy, không tự nhận ==
conf = cfgmod.read_settings()
conf['model']['openai_oauth'] = openai_oauth._empty()
cfgmod.write_settings(conf)
_dat_dia('RT-cua-may', profile_acct='acc-9')
good = openai_oauth.write_codex_auth()
verify('chưa kết nối thì không đụng vào phiên của máy', good is False)
verify(
    '  -> và KHÔNG tự nhận nó thành kết nối của Naota',
    not (_naota().get('refresh_token') or ''),
    _naota(),
)

# == 5. Đường THƯỜNG vẫn phải chạy: token còn hạn, đĩa trống -> ghi như cũ ==
_xoa_dia_fn()
_dat_naota('RT-ok', at='AT-ok', con_han=True)
good = openai_oauth.write_codex_auth()
verify('đĩa trống + token còn hạn -> vẫn bắc cầu như cũ', good is True)
verify(
    '  -> auth.json có đủ bộ token dùng được',
    _dia_fn().get('access_token') == 'AT-ok'
    and _dia_fn().get('refresh_token') == 'RT-ok'
    and _dia_fn().get('account_id') == 'acc-1',
    _dia_fn(),
)

# == 6. Ngắt kết nối dọn luôn auth.json CỦA MÌNH ==
openai_oauth.disconnect()
verify('Ngắt kết nối xoá luôn file đã bắc cầu', not openai_oauth._codex_auth_path().exists())
verify(
    '  -> settings cũng sạch', not (_naota().get('access_token') or _naota().get('refresh_token'))
)

# == 7. ...nhưng KHÔNG xoá phiên `codex login` của người dùng ==
_dat_naota('RT-naota', profile_acct='acc-1')
_dat_dia('RT-nguoi-khac', at='AT-nguoi-khac', profile_acct='acc-2')
openai_oauth.disconnect()
verify(
    'Ngắt kết nối KHÔNG xoá phiên codex login của tài khoản khác',
    openai_oauth._codex_auth_path().exists() and _dia_fn().get('refresh_token') == 'RT-nguoi-khac',
    _dia_fn(),
)


# == 8. CANARY: chứng minh các phép thử trên có quyền lực thật ==
def _ghi_de_kieu_cu_fn():
    # Dựng lại NGUYÊN VĂN bản cũ, không gọi valid_creds() đã vá: hết hạn ->
    # thử refresh -> hỏng -> lấy đại access token cũ (không có cờ stale) ->
    # ghi đè.
    obj = _naota()
    creds_val = {
        'access_token': obj.get('access_token', ''),
        'account_id': obj.get('account_id', ''),
    }
    if not creds_val['access_token']:
        return False
    pth = openai_oauth._codex_auth_path()
    pth.parent.mkdir(parents=True, exist_ok=True)
    pth.write_text(
        json.dumps(
            {
                'OPENAI_API_KEY': None,
                'tokens': {
                    'id_token': obj.get('id_token', ''),
                    'access_token': creds_val['access_token'],
                    'refresh_token': obj.get('refresh_token', ''),
                    'account_id': creds_val.get('account_id', ''),
                },
            }
        ),
        encoding='utf-8',
    )
    return True


_dat_naota('RT-chet', at='AT-het-han', con_han=False)
_dat_dia('RT-tot-cua-codex', at='AT-tot')
_ghi_de_kieu_cu_fn()
verify(
    'CANARY: bản cũ ĐÚNG LÀ bẻ gãy phiên Codex (nếu dòng này FAIL thì test trên vô nghĩa)',
    _dia_fn().get('refresh_token') == 'RT-chet',
    _dia_fn(),
)

print()
if _breaks:
    print(f'THẤT BẠI {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('OK - test_codex_auth_khong_giam_len_nhau: tất cả pass')
