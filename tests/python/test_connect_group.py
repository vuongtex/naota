"""Test khối B UX Kết nối: nhóm Google một cửa + wizard steps + dùng lại key
client.

Chạy: python tests/run.py connect_group"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import os
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-connect-group-'))

import mcp_catalog  # noqa: E402
import mcp_store  # noqa: E402

GOOGLE_cluster = {
    'google-workspace',
    'google-tasks',
    'google-calendar',
    'gmail',
    'google-keep',
    'google-sheets',
}
phase_CONNECTORS = {'google-workspace', 'google-tasks', 'google-calendar', 'gmail', 'google-keep'}


def _public_fn():
    return {ch2['id']: ch2 for ch2 in mcp_catalog.public_catalog()}


def test_nhom_google_du_thanh_vien() -> None:
    pc_val = _public_fn()
    received = {cid for cid, ch2 in pc_val.items() if ch2.get('group') == 'google'}
    assert received == GOOGLE_cluster
    # Google Ads KHÔNG thuộc nhóm (mảng Quảng cáo, mental model khác)
    assert pc_val['google-ads'].get('group', '') == ''


def test_moi_thanh_vien_nhom_co_cluster_text_line() -> None:
    pc_val = _public_fn()
    for cid in GOOGLE_cluster:
        text_line = pc_val[cid].get('group_line', '')
        assert text_line, cid
        assert len(text_line) <= 120, f'{cid}: group_line dài quá ({len(text_line)})'
        assert '\u2014' not in text_line, f'{cid}: group_line chứa em dash'


def test_cac_adapter_link_bat_buoc_co_phases() -> None:
    # Trước đây danh sách này còn meta-ads-graph và facebook-pages. Hai khuôn
    # đó đã dọn sang repo kho, nên phép kiểm "có steps" đi theo chúng sang
    # `tools/kiem-tra.py` bên ấy - nó chạy trên MỌI gói trong kho, tức phủ
    # rộng hơn hai cái tên ghi cứng ở đây.
    pc_val = _public_fn()
    for cid in phase_CONNECTORS:
        assert pc_val[cid].get('steps'), f'{cid}: thiếu wizard steps'


# Trần độ dài của MỘT bước wizard. Con số này là hàng rào chống một bước phình
# thành cả bài guide, KHÔNG phải ràng buộc layout: .conn-steps chỉ là <li> chữ
# xuống dòng tự do, không cắt cụt, không line-clamp (đã soi console.css). Trần
# cũ 260 đặt hồi các bước còn ngắn; sau đó chín bước của Facebook/Google dài
# ra vì mỗi câu thêm vào là một sự cố có thật của người dùng ('URL bị chặn',
# 'Invalid Scopes', 'Miền ứng dụng'). Vì test này CHƯA TỪNG chạy trong CI
# (thiếu block __main__) nên không ai thấy lúc chúng vượt trần. Cắt bớt để vừa
# con số cũ là vứt đúng phần cứu người dùng, nên nới trần thay vì cắt chữ.
phase_TEXT_MAX = 450


def test_phases_dung_layout() -> None:
    """Soi schema MỌI connector có steps (không chỉ nhóm Google) - thêm
    connector mới có steps là tự động được kiểm."""
    for ch2 in mcp_catalog.public_catalog():
        phases = ch2.get('steps') or []
        if not phases:
            continue
        cid = ch2['id']
        assert len(phases) >= 4, f'{cid}: quá ít bước'
        for idx, text_s in enumerate(phases):
            assert text_s.get('text', '').strip(), f'{cid} bước {idx}: thiếu text'
            assert (
                len(text_s['text']) <= phase_TEXT_MAX
            ), f"{cid} bước {idx}: text dài quá ({len(text_s['text'])}/{phase_TEXT_MAX})"
            assert '\u2014' not in text_s['text'], f'{cid} bước {idx}: em dash'
            if text_s.get('link'):
                assert text_s['link'].startswith('https://'), f'{cid} bước {idx}: link không https'
                assert text_s.get(
                    'link_label', ''
                ).strip(), f'{cid} bước {idx}: có link phải có nhãn'
            # "domain" là ô copy tên miền cho bản cài VPS - console.js dựng nó
            # bằng domainCopyBox(). Danh sách này viết hồi chỉ có mỗi ô
            # Redirect URI, và vì test chưa từng chạy nên không ai thấy nó đã
            # lạc hậu so với giao diện.
            assert text_s.get('copy', '') in (
                '',
                'redirect',
                'domain',
            ), f'{cid} bước {idx}: copy lạ'


def test_oauth_byo_co_buoc_redirect_fn() -> None:
    """Connector oauth BYO phải có đúng MỘT bước chèn ô copy Redirect URI -
    thiếu là user không biết dán gì, thừa là rối."""
    pc_val = _public_fn()
    for cid in ('google-calendar', 'gmail'):
        num = sum(1 for text_s in pc_val[cid]['steps'] if text_s.get('copy') == 'redirect')
        assert num == 1, cid


def test_phases_che_setup_thi_ref_khong_mat() -> None:
    """Có steps là khối setup links cũ bị ẩn - mọi link trong setup phải xuất
    hiện lại trong steps, không thì nút bị nuốt mất (từng suýt xảy ra với
    Facebook)."""
    for ch2 in mcp_catalog.public_catalog():
        if not ch2.get('steps'):
            continue
        phase_links = {text_s.get('link') for text_s in ch2['steps'] if text_s.get('link')}
        for line_item in (ch2.get('setup') or {}).get('links', []):
            assert (
                line_item['url'] in phase_links
            ), f"{ch2['id']}: setup link '{line_item['label']}' không có trong steps"


def test_public_directory_list_khong_lo_confidential_noi_bo() -> None:
    """steps/group là trường hiển thị - không được kéo theo validate/arg_rules
    nội bộ."""
    for ch2 in mcp_catalog.public_catalog():
        assert 'validate' not in ch2 and 'arg_rules' not in ch2


# == reuse_client_fields: copy key server-side ==

GOOGLE_giver = {
    'group': 'google',
    'auth': {'fields': [{'key': 'client_id'}, {'key': 'client_secret'}]},
}


def _goal_con():
    return {
        'group': 'google',
        'auth': {'fields': [{'key': 'client_id'}, {'key': 'client_secret'}, {'key': 'user_email'}]},
    }


def _giver(monkeypatch, secrets_val, con_val=GOOGLE_giver) -> None:
    monkeypatch.setattr(mcp_store, 'connection_secrets', lambda cid: secrets_val)
    monkeypatch.setattr(mcp_store, 'donor_connector', lambda cid: con_val)


def test_recycle_clone_du_hai_field(monkeypatch) -> None:
    _giver(
        monkeypatch,
        {'client_id': 'abc.apps', 'client_secret': 'GOCSPX-x', 'api_key': 'leak-me-not'},
    )
    output = mcp_store.reuse_client_fields(_goal_con(), {}, 'src1')
    assert output == {'client_id': 'abc.apps', 'client_secret': 'GOCSPX-x'}


def test_recycle_khong_de_gia_tri_person_nhap(monkeypatch) -> None:
    _giver(monkeypatch, {'client_id': 'cu.apps', 'client_secret': 'GOCSPX-cu'})
    output = mcp_store.reuse_client_fields(_goal_con(), {'client_id': 'moi.apps'}, 'src1')
    assert output['client_id'] == 'moi.apps'  # user nhập thì giữ
    assert output['client_secret'] == 'GOCSPX-cu'  # thiếu mới copy


def test_recycle_chi_clone_field_thuoc_columns_dich(monkeypatch) -> None:
    _giver(monkeypatch, {'client_id': 'abc', 'client_secret': 'x'})
    goal = {
        'group': 'google',
        'auth': {'fields': [{'key': 'api_key'}]},
    }  # đích không nhận client key
    output = mcp_store.reuse_client_fields(goal, {}, 'src1')
    assert output == {}


def test_recycle_khong_from_thi_giu_nguyen() -> None:
    columns = {'client_id': 'a'}
    output = mcp_store.reuse_client_fields(_goal_con(), columns, '')
    assert output == columns


# == key family: every Google service lends and borrows, whatever card it sits on ==

GOOGLE_field_group_set = {
    'google-workspace',
    'google-tasks',
    'google-calendar',
    'gmail',
    'google-keep',
    'google-sheets',
    'google-ads',
    'google-analytics',
    'google-search-console',
}


def test_every_google_adapter_link_is_in_the_google_field_group_set() -> None:
    pc_val = _public_fn()
    for cid in GOOGLE_field_group_set:
        assert pc_val[cid].get('key_family') == 'google', cid


def test_field_group_set_order_and_who_stays_output() -> None:
    kf_val = mcp_catalog.key_family
    assert kf_val({'key_family': 'google', 'group': 'x'}) == 'google'  # explicit wins
    assert kf_val({'group': 'cloudflare'}) == 'cloudflare'  # then the display group
    assert kf_val({'auth': {'provider': 'google'}}) == 'google'  # Ads, Analytics, Merchant Center
    assert kf_val({'auth': {'provider': 'meta'}}) == ''
    assert kf_val({'auth': {'provider': 'slack'}}) == ''
    assert kf_val(None) == ''


def test_recycle_from_calendar_into_analytics(monkeypatch) -> None:
    """The case the owner hit: Analytics sits outside the Google card, and could
    not borrow the key."""
    _giver(monkeypatch, {'client_id': 'cal.apps', 'client_secret': 'GOCSPX-cal'})
    output = mcp_store.reuse_client_fields(mcp_catalog.get('google-analytics'), {}, 'calendar-conn')
    assert output.get('client_id') == 'cal.apps' and output.get('client_secret') == 'GOCSPX-cal'


def test_recycle_declined_across_families(monkeypatch) -> None:
    """The browser only names a connection: a donor of another family must not
    pour its secret in."""
    _giver(
        monkeypatch,
        {'client_id': 'meta-app', 'client_secret': 'meta-secret'},
        {'auth': {'provider': 'meta', 'fields': [{'key': 'client_id'}, {'key': 'client_secret'}]}},
    )
    assert mcp_store.reuse_client_fields(mcp_catalog.get('gmail'), {}, 'meta-conn') == {}
    monkeypatch.setattr(mcp_store, 'donor_connector', lambda cid: None)
    assert mcp_store.reuse_client_fields(mcp_catalog.get('gmail'), {}, 'gone') == {}


def test_recycle_service_profile_acct_from_sheets_into_lookup_console(monkeypatch) -> None:
    sa_val = '{"type": "service_account", "client_email": "bot@x.iam.gserviceaccount.com"}'
    _giver(
        monkeypatch,
        {'service_account': sa_val, 'folder_id': 'FOLDER'},
        mcp_catalog.get('google-sheets'),
    )
    output = mcp_store.reuse_client_fields(
        mcp_catalog.get('google-search-console'), {}, 'sheets-conn'
    )
    assert output == {'service_account': sa_val}  # the folder id is Sheets' own setting, never lent


def test_giver_adapter_link_reads_the_real_connection() -> None:
    cid, failure = mcp_store.add_connection(
        'google-calendar',
        {
            'label': 'donor test',
            'auth': 'oauth',
            'fields': {'client_id': 'a', 'client_secret': 'b'},
        },
    )
    assert cid and not failure
    try:
        assert (mcp_store.donor_connector(cid) or {}).get('id') == 'google-calendar'
        assert mcp_store.donor_connector('no-such-connection') is None
        assert mcp_store.donor_connector('') is None
    finally:
        mcp_store.delete_connection(cid)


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
