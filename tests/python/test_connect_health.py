"""Test sức khoẻ kết nối (connect_health) - phân loại lỗi + check + sweep +
snapshot."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import asyncio
import time

import connect_health


# == classify_error: đủ nhánh, ưu tiên đúng thứ tự ==


def test_categorize_auth() -> None:
    for failure in (
        'HTTP 401 Unauthorized',
        'TokenError: invalid_grant',
        'Failed to authenticate: OAuth session expired and could not be refreshed',
        'invalid token provided',
    ):
        category, note = connect_health.classify_error(failure)
        assert category == 'auth', failure
        assert 'Kết nối lại' in note


def test_categorize_launch() -> None:
    for failure in (
        'FileNotFoundError: uvx',
        "'uvx' is not recognized as an internal or external command",
        'process exited with code 1',
    ):
        category, note = connect_health.classify_error(failure)
        assert category == 'spawn', failure
        assert 'máy chạy Naota' in note


def test_categorize_network() -> None:
    for failure in (
        'ReadTimeout: timed out',
        'ConnectError: getaddrinfo failed',
        'Server disconnected without response',
        'HTTP 503 Service Unavailable',
    ):
        category, note = connect_health.classify_error(failure)
        assert category == 'net', failure


def test_categorize_unrecognized_giu_thong_diep_goc() -> None:
    category, note = connect_health.classify_error('ValueError: something odd ' + 'x' * 300)
    assert category == 'unknown'
    assert note.startswith('ValueError')
    assert len(note) <= 160


def test_categorize_auth_thang_network_khi_ca_hai_khop() -> None:
    category, _ = connect_health.classify_error('401 unauthorized after timeout')
    assert category == 'auth'


def test_state_info_program_inside_a_location_is_not_a_state_info() -> None:
    # 2026-11-10: a missing binary under a folder whose name held "401" (a CI
    # temp folder named after the runner's pid) was shown as "sign-in
    # expired". A code counts only when it stands alone.
    for failure in (
        "FileNotFoundError: [Errno 2] No such file or directory: '/tmp/jt-24013-ab/no-such-binary'",
        "FileNotFoundError: [Errno 2] No such file or directory: '/home/u401/bin/server'",
        "[WinError 2] The system cannot find the file specified: 'C:\\Users\\a\\app-401\\srv.exe' (ENOENT)",
        'process exited with code 1 (cwd /srv/401/naota)',
    ):
        category, _ = connect_health.classify_error(failure)
        assert category == 'spawn', (category, failure)
    category, _ = connect_health.classify_error(
        'ValueError: bad manifest at /opt/packs/v503/pack.yaml'
    )
    assert category == 'unknown', category


def test_real_state_info_codes_still_categorize() -> None:
    for failure in (
        'HTTP 401',
        '401 Unauthorized',
        '(401)',
        'status_code=401',
        'error: 401, please sign in',
        "Client error '401 ' for url 'https://api.example.com/mcp'",
    ):
        category, _ = connect_health.classify_error(failure)
        assert category == 'auth', (category, failure)
    for failure in ('HTTP 502 Bad Gateway', 'upstream returned 503', 'status=504'):
        category, _ = connect_health.classify_error(failure)
        assert category == 'net', (category, failure)
    category, note = connect_health.classify_error(
        'HTTP 401 from Composio', {'connector_id': 'composio'}
    )
    assert category == 'auth' and 'Composio' in note
    category, note = connect_health.classify_error(
        'No such file: /tmp/jt-24013/x', {'connector_id': 'composio'}
    )
    assert category == 'spawn', category


# == check_one / sweep với pool giả ==


class _FakePool:
    def __init__(self, tools=None, raise_error=None) -> None:
        self.tools = tools if tools is not None else [{'name': 'a'}, {'name': 'b'}]
        self.raise_error_val = raise_error
        self.calls = 0

    async def list_tools(self, spec, fresh=False):
        self.calls += 1
        if self.raise_error_val:
            raise self.raise_error_val
        return self.tools


def _link(cid='c1', **options_kw):
    root_value = {
        'id': cid,
        'label': 'Test',
        'transport': 'http',
        'url': 'http://example.local/mcp',
        'headers': {},
        'args': [],
        'env': {},
        'secrets': {},
        'config': {},
        'auth': 'apikey',
    }
    root_value.update(options_kw)
    return root_value


def test_verify_single_song() -> None:
    connect_health._state.clear()
    entry_rec = asyncio.run(connect_health.check_one(_link(), _FakePool()))
    assert entry_rec['ok'] is True and entry_rec['tools'] == 2
    assert connect_health.snapshot()['c1']['ok'] is True


def test_verify_single_loi_auth() -> None:
    connect_health._state.clear()
    group_pool = _FakePool(raise_error=RuntimeError('HTTP 401 unauthorized'))
    entry_rec = asyncio.run(connect_health.check_one(_link(), group_pool))
    assert entry_rec['ok'] is False and entry_rec['kind'] == 'auth'
    assert 'Kết nối lại' in entry_rec['message']


def test_verify_single_oauth_chua_dang_nhap_bao_do_khong_dial() -> None:
    """Xác oauth bỏ dở (chưa từng có token) phải đỏ với lý do thật, không dial
    server. Vụ Meta Ads: connection mồ côi hiện như tài khoản thật, xanh oan
    trên UI."""
    connect_health._state.clear()
    group_pool = _FakePool()
    entry_rec = asyncio.run(connect_health.check_one(_link('orphan', auth='oauth'), group_pool))
    assert entry_rec['ok'] is False and entry_rec['kind'] == 'auth'
    assert 'Chưa hoàn tất đăng nhập' in entry_rec['message']
    assert group_pool.calls == 0


def test_verify_single_adapter_link_ao_luon_song() -> None:
    """Connector ảo (không url/command, tool do plugin phục vụ) không được báo
    đỏ oan."""
    connect_health._state.clear()
    group_pool = _FakePool(raise_error=RuntimeError('would explode'))
    entry_rec = asyncio.run(connect_health.check_one(_link(url='', command=''), group_pool))
    assert entry_rec['ok'] is True
    assert group_pool.calls == 0


def test_sweep_mot_link_loi_khong_giet_ca_vong(monkeypatch) -> None:
    connect_health._state.clear()

    def stub_resolved(enabled_only=True):
        return [_link('ok1'), _link('die1'), _link('ok2')]

    class _PickyPool(_FakePool):
        async def list_tools(self, spec, fresh=False):
            self.calls += 1
            if spec['key'] == 'die1':
                raise RuntimeError('timed out')
            return self.tools

    import mcp_store

    monkeypatch.setattr(mcp_store, 'resolved', stub_resolved)
    num = asyncio.run(connect_health.sweep(_PickyPool()))
    snap_val = connect_health.snapshot()
    assert num == 3
    assert snap_val['ok1']['ok'] and snap_val['ok2']['ok']
    assert snap_val['die1']['kind'] == 'net'


def test_verify_by_id_khong_thay(monkeypatch) -> None:
    import mcp_store

    monkeypatch.setattr(mcp_store, 'resolved', lambda enabled_only=False: [])
    entry_rec = asyncio.run(connect_health.check_by_id('ma'))
    assert entry_rec['ok'] is False and 'Không tìm thấy' in entry_rec['message']


def test_discard_xoa_trang_thai() -> None:
    connect_health._state.clear()
    asyncio.run(connect_health.check_one(_link('gone'), _FakePool()))
    assert 'gone' in connect_health.snapshot()
    connect_health.forget('gone')
    assert 'gone' not in connect_health.snapshot()


def test_capture_tra_ban_sao() -> None:
    connect_health._state.clear()
    asyncio.run(connect_health.check_one(_link('s1'), _FakePool()))
    snap_val = connect_health.snapshot()
    snap_val['s1']['ok'] = False
    assert connect_health.snapshot()['s1']['ok'] is True


# == Đèn báo não (engine health) ==


def _reset_engines_fn() -> None:
    connect_health._engines.clear()
    connect_health.on_engine_down = None


def test_toggle_driver_bat_den_voi_loi_that() -> None:
    """Chuỗi lỗi THẬT của vụ phải bật đèn."""
    _reset_engines_fn()
    hit_val = connect_health.flag_engine_auth_error(
        'claude', 'Failed to authenticate: OAuth session expired and could not be refreshed'
    )
    assert hit_val is True
    assert connect_health.engines_snapshot()['claude']['ok'] is False


def test_toggle_driver_bat_voi_loi_reload_credential_codex(monkeypatch) -> None:
    """Chuỗi lỗi THẬT của vụ: Codex mất phiên nhưng nói theo kiểu khác hẳn.

    Không câu nào khớp mẫu cũ nên đèn im, user chỉ thấy ba bong bóng lỗi liên
    tiếp mà không ai nói cho biết phải đăng nhập lại.

    Phải giả lập người dùng ĐANG chọn gói ChatGPT: engines_snapshot() cố ý chỉ
    trả đèn của bộ não đang được giao việc (xem engines_in_use), nếu không thì
    máy chạy OpenRouter vẫn bị nagging 'bộ não claude mất đăng nhập'. Không đặt
    provider thì mặc định là claude, và đèn codex vừa bật đã bị lọc mất - test
    cũ thiếu đúng chỗ này nên đỏ, mà nó chưa từng chạy trong CI (thiếu block
    __main__) nên không ai biết."""
    monkeypatch.setattr(connect_health, 'engines_in_use', lambda: {'codex'})
    for unparsed in (
        'Codex: Your access token could not be refreshed because your refresh token '
        'was already used. Please log out and sign in again.',
        'Your refresh token was already used.',
        'Please log out and sign in again.',
    ):
        _reset_engines_fn()
        assert connect_health.flag_engine_auth_error('codex', unparsed) is True, unparsed
        assert connect_health.engines_snapshot()['codex']['ok'] is False


def test_toggle_driver_khong_bat_voi_ket_qua_thuong() -> None:
    _reset_engines_fn()
    assert connect_health.flag_engine_auth_error('claude', 'Doanh thu hôm nay 5 triệu.') is False
    assert 'claude' not in connect_health.engines_snapshot()


def test_alert_dung_mot_lan_moi_dot_chet() -> None:
    """Chết báo Telegram MỘT lần; chết tiếp không spam; hồi sinh rồi chết lại
    thì báo lại."""
    _reset_engines_fn()
    invocations = []
    connect_health.on_engine_down = lambda text: invocations.append(text)
    connect_health.flag_engine_auth_error('claude', 'failed to authenticate')
    connect_health.flag_engine_auth_error('claude', 'failed to authenticate')
    assert len(invocations) == 1 and 'claude' in invocations[0]
    connect_health.engine_run_ok('claude')
    assert connect_health.engines_snapshot()['claude']['ok'] is True
    connect_health.flag_engine_auth_error('claude', 'failed to authenticate')
    assert len(invocations) == 2
    _reset_engines_fn()


def test_inspect_khong_de_den_do_do_luot_chay(monkeypatch) -> None:
    """Đèn đỏ do lượt chạy thật (source=run) mạnh hơn suy đoán từ file token -
    probe không đè."""
    _reset_engines_fn()
    import config as _cfg

    monkeypatch.setattr(
        _cfg, 'read_settings', lambda: {'model': {'main': {'provider': 'anthropic-cli'}}}
    )
    monkeypatch.setattr(connect_health, 'probe_claude_credentials', lambda path=None: (True, ''))
    connect_health.flag_engine_auth_error('claude', 'failed to authenticate')
    connect_health.probe_engines()
    assert connect_health.engines_snapshot()['claude']['ok'] is False
    _reset_engines_fn()


def test_inspect_interface_field_khong_doi_phien_dang_nhap(monkeypatch) -> None:
    """Chọn chạy Claude bằng API KEY thì không có 'phiên đăng nhập CLI' nào để
    mất - probe không được báo đỏ 'Chưa đăng nhập' dù máy chưa từng đăng nhập
    Claude Code. Vụ: user kết nối đủ ở trang Models mà banner 'Chưa kết nối
    Model AI' vẫn treo."""
    _reset_engines_fn()
    import config as _cfg

    monkeypatch.setattr(
        _cfg,
        'read_settings',
        lambda: {
            'model': {
                'main': {'provider': 'anthropic-cli'},
                'claude_auth': 'api_key',
                'anthropic_api_key': 'sk-test',
            }
        },
    )
    monkeypatch.setattr(
        connect_health,
        'probe_claude_credentials',
        lambda path=None: (False, 'Chưa đăng nhập Claude Code trên máy này.'),
    )
    connect_health.probe_engines()
    assert connect_health.engines_snapshot()['claude']['ok'] is True
    _reset_engines_fn()


def test_banner_chi_soi_main_llm(monkeypatch) -> None:
    """Banner 'Chưa kết nối Model AI' chỉ nói về MAIN MODEL. Model việc nền
    KHÔNG được soi vào đây - kể cả khi trỏ hẳn một model Claude cụ thể (haiku
    theo gợi ý 'model rẻ đỡ hạn mức' của chính UI): Việc nền có _FallbackChain
    nên Claude chết thì nó tự chạy bằng bộ não chat, Naota vẫn dùng được. Vụ bắt
    oan hai lần đều ở đúng khe này (máy Main Codex, việc nền còn trỏ Claude)."""
    import config as _cfg

    for aux in (
        {'provider': 'anthropic-cli', 'model': ''},
        {'provider': 'anthropic-cli', 'model': 'haiku'},
        {'provider': 'gemini-cli', 'model': 'gemini-2.5-pro'},
    ):
        monkeypatch.setattr(
            _cfg,
            'read_settings',
            lambda a=aux: {
                'model': {
                    'main': {'provider': 'openai-oauth', 'model': 'gpt-5.6-terra'},
                    'auxiliary': a,
                }
            },
        )
        assert connect_health.engines_in_use() == {'codex'}, aux
    monkeypatch.setattr(
        _cfg,
        'read_settings',
        lambda: {'model': {'main': {'provider': 'openrouter', 'model': 'openai/gpt-4o-mini'}}},
    )
    assert connect_health.engines_in_use() == set()


def test_inspect_codex_theo_credential_oauth(monkeypatch) -> None:
    """Main Model là gói ChatGPT thì đèn codex phải CÓ THẬT: chưa/mất kết nối
    OAuth → đỏ, có token → xanh. Trước đây đèn này không tồn tại (không probe,
    flag không ai gọi) nên ngắt ChatGPT thật cũng không banner nào báo."""
    _reset_engines_fn()
    import config as _cfg

    cau_hinh = {
        'model': {
            'main': {'provider': 'openai-oauth', 'model': 'gpt-5.6-terra'},
            'openai_oauth': {},
        }
    }
    monkeypatch.setattr(_cfg, 'read_settings', lambda: cau_hinh)
    connect_health.probe_engines()
    entry_rec = connect_health.engines_snapshot().get('codex')
    assert entry_rec and entry_rec['ok'] is False and 'ChatGPT' in entry_rec['message']
    cau_hinh['model']['openai_oauth'] = {'access_token': 'tok', 'refresh_token': 'r'}
    connect_health.probe_engines()
    assert connect_health.engines_snapshot()['codex']['ok'] is True
    _reset_engines_fn()


def test_khong_bao_telegram_cho_bo_nao_khong_phai_main_fn(monkeypatch) -> None:
    """Lượt chạy việc nền bằng Claude phát hiện mất đăng nhập trên máy Main
    Codex: đèn được ghi nhưng KHÔNG bắn Telegram 'Naota chưa dùng được' - câu đó
    sai với người dùng đó (việc nền đã tự chạy tiếp bằng bộ não chat)."""
    _reset_engines_fn()
    import config as _cfg

    monkeypatch.setattr(
        _cfg,
        'read_settings',
        lambda: {'model': {'main': {'provider': 'openai-oauth', 'model': 'gpt-5.6-terra'}}},
    )
    invocations = []
    connect_health.on_engine_down = lambda text: invocations.append(text)
    connect_health.flag_engine_auth_error('claude', 'failed to authenticate')
    assert invocations == []
    connect_health.flag_engine_auth_error('codex', 'please log out and sign in again')
    assert len(invocations) == 1 and 'codex' in invocations[0]
    _reset_engines_fn()


def test_driver_rejoined_xoa_ca_den_do_do_luot_chay(monkeypatch) -> None:
    """Vừa đăng nhập lại / đổi cấu hình ở trang Models thì bằng chứng lỗi cũ (kể
    cả đèn đỏ source=run) đã lỗi thời: đèn phải xanh NGAY, không chờ vòng probe
    10 phút."""
    _reset_engines_fn()
    import config as _cfg

    monkeypatch.setattr(
        _cfg, 'read_settings', lambda: {'model': {'main': {'provider': 'anthropic-cli'}}}
    )
    monkeypatch.setattr(connect_health, 'probe_claude_credentials', lambda path=None: (True, ''))
    connect_health.flag_engine_auth_error('claude', 'failed to authenticate')
    assert connect_health.engines_snapshot()['claude']['ok'] is False
    connect_health.engine_reconnected('claude')
    assert connect_health.engines_snapshot()['claude']['ok'] is True
    _reset_engines_fn()


def test_inspect_claude_credentials_cac_nhanh(tmp_path, monkeypatch) -> None:
    import json as _json
    import time as _time

    monkeypatch.setattr(connect_health.sys, 'platform', 'linux')
    pth = tmp_path / 'cred.json'
    good, note = connect_health.probe_claude_credentials(pth)
    assert good is False and 'Chưa đăng nhập' in note
    pth.write_text(
        _json.dumps({'claudeAiOauth': {'refreshToken': 'r', 'expiresAt': 1}}), encoding='utf-8'
    )
    assert connect_health.probe_claude_credentials(pth)[0] is True
    pth.write_text(
        _json.dumps({'claudeAiOauth': {'expiresAt': (_time.time() + 3600) * 1000}}),
        encoding='utf-8',
    )
    assert connect_health.probe_claude_credentials(pth)[0] is True
    pth.write_text(_json.dumps({'claudeAiOauth': {'expiresAt': 1000}}), encoding='utf-8')
    good, note = connect_health.probe_claude_credentials(pth)
    assert good is False and 'hết hạn' in note


def test_inspect_apple_doc_keychain_khong_bao_do_oan(tmp_path, monkeypatch) -> None:
    """Vụ Mac: Claude Code trên macOS cất OAuth trong Keychain, KHÔNG có file
    ~/.claude/.credentials.json → probe cũ kết luận nhầm 'Chưa đăng nhập' và
    banner đỏ treo vĩnh viễn dù não vẫn chạy tốt. Nhánh darwin phải hỏi
    Keychain, và khi không xác định được thì coi là sống (thà bỏ sót còn hơn báo
    oan)."""
    patch_attr = monkeypatch.setattr
    absent = tmp_path / 'khong-ton-tai.json'
    patch_attr(connect_health.sys, 'platform', 'darwin')
    patch_attr(
        connect_health,
        '_mac_keychain_creds',
        lambda: ({'claudeAiOauth': {'refreshToken': 'r'}}, True),
    )
    assert connect_health.probe_claude_credentials(absent)[0] is True
    patch_attr(connect_health, '_mac_keychain_creds', lambda: (None, True))
    good, note = connect_health.probe_claude_credentials(absent)
    assert good is False and 'Chưa đăng nhập' in note
    patch_attr(connect_health, '_mac_keychain_creds', lambda: (None, False))
    assert connect_health.probe_claude_credentials(absent)[0] is True
    patch_attr(
        connect_health,
        '_mac_keychain_creds',
        lambda: ({'claudeAiOauth': {'expiresAt': 1000}}, True),
    )
    good, note = connect_health.probe_claude_credentials(absent)
    assert good is False and 'hết hạn' in note


if __name__ == '__main__':
    # CI chạy TỪNG FILE như script (`python tests/python/test_x.py`), không
    # gọi pytest. Thiếu block này thì file chỉ định nghĩa hàm rồi thoát 0 -
    # test "xanh" mà chưa từng chạy một assertion nào. Bảy file từng ở tình
    # trạng đó, và bốn assertion trong số chúng đang ĐỎ mà không ai biết (xem
    # CHANGELOG).
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        raise SystemExit(0)
    raise SystemExit(pytest.main([__file__, '-q']))
