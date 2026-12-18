"""Test luồng OAuth ChatGPT - tập trung phần BROWSER (Authorization Code +
PKCE). Chạy tay / CI:

    python tests/run.py openai_oauth

Không chạm mạng: phần đổi token (_exchange) được mock. Kiểm PKCE, URL
/oauth/authorize, tách code từ URL callback dán lại, kiểm state, và redirect_uri
đúng cho device vs browser."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import base64
import hashlib
import os
import sys
import tempfile
from urllib.parse import urlparse, parse_qs

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-oauthtest-')

import openai_oauth  # noqa: E402

_failures = []


def expect(label, passed):
    print(('ok  ' if passed else 'FAIL ') + label)
    if not passed:
        _failures.append(label)


# ---- 1. PKCE đúng RFC 7636 ----
verifier, challenge = openai_oauth._gen_pkce()
expect('verifier độ dài 43-128', 43 <= len(verifier) <= 128)
expect("verifier không có padding '='", '=' not in verifier)
_expect = (
    base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest())
    .rstrip(b'=')
    .decode('ascii')
)
expect('challenge = base64url(sha256(verifier))', challenge == _expect)
expect('verifier ngẫu nhiên mỗi lần', openai_oauth._gen_pkce()[0] != verifier)

# ---- 2. start_browser dựng URL /oauth/authorize đủ tham số ----
d = openai_oauth.start_browser()
expect(
    'trả authorize_url',
    isinstance(d.get('authorize_url'), str)
    and d['authorize_url'].startswith(openai_oauth.OAUTH_AUTHORIZE_URL),
)
expect(
    'redirect_uri = loopback 1455', d.get('redirect_uri') == 'http://localhost:1455/auth/callback'
)
q = parse_qs(urlparse(d['authorize_url']).query)
expect('response_type=code', q.get('response_type') == ['code'])
expect('client_id đúng', q.get('client_id') == [openai_oauth.CLIENT_ID])
expect(
    'redirect_uri trong URL khớp', q.get('redirect_uri') == ['http://localhost:1455/auth/callback']
)
expect('code_challenge_method=S256', q.get('code_challenge_method') == ['S256'])
expect('scope offline_access (có refresh)', 'offline_access' in (q.get('scope') or [''])[0])
expect('có state', bool((q.get('state') or [''])[0]))
# challenge trong URL khớp verifier đã lưu pending
_pv = openai_oauth._browser_pending['verifier']
_pc = (
    base64.urlsafe_b64encode(hashlib.sha256(_pv.encode('ascii')).digest())
    .rstrip(b'=')
    .decode('ascii')
)
expect('challenge trong URL khớp verifier pending', q.get('code_challenge') == [_pc])
expect('pending giữ state khớp URL', openai_oauth._browser_pending['state'] == q['state'][0])

# ---- 3. finish_browser: các nhánh lỗi (không chạm mạng) ----
openai_oauth._browser_pending.clear()
expect('chưa start → lỗi', openai_oauth.finish_browser('http://x/?code=a')['status'] == 'error')

openai_oauth.start_browser()
st = openai_oauth._browser_pending['state']
expect('callback rỗng → lỗi', openai_oauth.finish_browser('')['status'] == 'error')
expect(
    'URL không có code → lỗi',
    openai_oauth.finish_browser('http://localhost:1455/auth/callback?state=' + st)['status']
    == 'error',
)
expect(
    'state sai → lỗi',
    openai_oauth.finish_browser('http://localhost:1455/auth/callback?code=C&state=WRONG')['status']
    == 'error',
)
expect(
    'OpenAI trả error → lỗi',
    openai_oauth.finish_browser('http://localhost:1455/auth/callback?error=access_denied')['status']
    == 'error',
)

# ---- 4. finish_browser: happy path (mock _exchange, để _save_tokens ghi settings temp) ----
_real_exchange = openai_oauth._exchange  # giữ bản thật để section 5 test lại
captured = {}


def fake_exchange(code, code_verifier, redirect_uri=None):
    captured.update(code=code, verifier=code_verifier, redirect_uri=redirect_uri)
    return {'access_token': 'AT', 'refresh_token': 'RT', 'id_token': '', 'expires_in': 3600}


openai_oauth._exchange = fake_exchange
d2 = openai_oauth.start_browser()
st2 = openai_oauth._browser_pending['state']
vf2 = openai_oauth._browser_pending['verifier']
result = openai_oauth.finish_browser(
    'http://localhost:1455/auth/callback?code=THECODE&state=' + st2
)
expect('happy path → connected', result.get('status') == 'connected')
expect('truyền đúng code cho _exchange', captured.get('code') == 'THECODE')
expect('truyền đúng verifier pending', captured.get('verifier') == vf2)
expect(
    'dùng redirect_uri browser (không phải deviceauth)',
    captured.get('redirect_uri') == 'http://localhost:1455/auth/callback',
)
expect('pending được dọn sau khi xong', not openai_oauth._browser_pending)
expect('token đã lưu vào settings', openai_oauth.status().get('connected') is True)
# dán thẳng code trần (không phải URL) cũng chạy
openai_oauth.disconnect()
openai_oauth.start_browser()
res2 = openai_oauth.finish_browser('BAREPKCECODE')
expect(
    'dán code trần → connected',
    res2.get('status') == 'connected' and captured.get('code') == 'BAREPKCECODE',
)

# ---- 5. _exchange dùng đúng redirect_uri (device mặc định vs browser) ----
grab = {}


class _Resp:
    def raise_for_status(self):
        return None

    def json(self):
        return {'access_token': 'x'}


def stub_post(url, data=None, headers=None, timeout=None):
    grab.clear()
    grab.update(url=url, data=data)
    return _Resp()


openai_oauth._exchange = _real_exchange  # khôi phục bản thật (section 4 đã mock)
openai_oauth.httpx.post = stub_post
openai_oauth._exchange('C', 'V')
expect(
    'device mặc định → redirect deviceauth',
    grab['data']['redirect_uri'] == openai_oauth.REDIRECT_URI,
)
openai_oauth._exchange('C', 'V', redirect_uri=openai_oauth.BROWSER_REDIRECT_URI)
expect(
    'browser → redirect loopback 1455',
    grab['data']['redirect_uri'] == 'http://localhost:1455/auth/callback',
)

# ============================================================
# start_device: đầu này của OpenAI hay chậm, phải THỬ LẠI
# ============================================================
# Lỗi đã gặp: đăng nhập Codex quay vòng đợi rất lâu, hên xui lắm mới hiện ra mã.
# Bản cũ gọi ĐÚNG MỘT LẦN với hạn 20 giây, trượt một nhịp là hỏng cả lượt đăng
# nhập. Thử lại ở đây an toàn vì mỗi lần chỉ XIN một mã thiết bị mới, chưa gắn
# tài khoản nào.
import httpx  # noqa: E402
import time as _t  # noqa: E402


class _Rep:
    def __init__(self, code=200, data=None):
        self.status_code, self._d = code, data or {}
        self.text = 'loi'

    def json(self):
        return self._d

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError('loi', request=None, response=self)


def _thu(chuoi):
    """Chạy start_device với một chuỗi phản hồi giả. Trả (kết quả hoặc lỗi, số
    lần gọi)."""
    dem = {'n': 0}
    goc_post, goc_sleep = httpx.post, _t.sleep

    def post_gia(*a, **k):
        i = dem['n']
        dem['n'] += 1
        v = chuoi[i] if i < len(chuoi) else chuoi[-1]
        if isinstance(v, Exception):
            raise v
        return v

    try:
        httpx.post = post_gia
        _t.sleep = lambda s: None  # không ngồi chờ thật trong test
        try:
            return start_ok(), dem['n']
        except Exception as caught:
            return caught, dem['n']
    finally:
        httpx.post, _t.sleep = goc_post, goc_sleep


def start_ok():
    return openai_oauth.start_device()


TOT = _Rep(200, {'device_auth_id': 'd1', 'user_code': 'ABCD-1234', 'interval': 5})

ra, n = _thu([TOT])
expect('lần đầu đã tốt thì gọi đúng một lần', n == 1 and isinstance(ra, dict))
expect(
    'và trả về mã cho người dùng đọc', isinstance(ra, dict) and ra.get('user_code') == 'ABCD-1234'
)

ra, n = _thu([httpx.TimeoutException('qua han'), TOT])
expect('hết hạn một nhịp thì THỬ LẠI chứ không bỏ cuộc', n == 2 and isinstance(ra, dict))

ra, n = _thu([_Rep(503), TOT])
expect('OpenAI lỗi 5xx cũng thử lại', n == 2 and isinstance(ra, dict))

ra, n = _thu([httpx.TimeoutException('qua han')])
expect('hết hạn cả ba lần thì dừng, không thử mãi', n == 3)
# Câu lỗi phải nói ĐÚNG nguyên nhân: "đợi quá lâu" và "OpenAI từ chối" cần hai
# cách xử lý khác nhau, gộp thành một tên ngoại lệ thì người dùng không biết nên
# thử lại hay đi kiểm tra mạng.
expect(
    'và nói rõ là bên kia không trả lời kịp',
    isinstance(ra, Exception) and 'không trả lời kịp' in str(ra),
)

ra, n = _thu([_Rep(400)])
expect('lỗi 4xx là lỗi thật, KHÔNG thử lại vô ích', n == 1)
expect('và nói rõ OpenAI từ chối', isinstance(ra, Exception) and 'từ chối' in str(ra))

print()
if _failures:
    print(f'THẤT BẠI {len(_failures)}: {_failures}')
    sys.exit(1)
print('OK - test_openai_oauth: tất cả pass')
