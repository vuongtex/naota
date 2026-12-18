"""Test khối B UX Kết nối: nhóm Google một cửa + wizard steps + dùng lại key
client.

Chạy: python tests/run.py connect_group
"""

import _paths  # noqa: F401
import os
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-connect-group-'))

import mcp_catalog  # noqa: E402
import mcp_store  # noqa: E402

GOOGLE_GROUP = {
    'google-workspace',
    'google-tasks',
    'google-calendar',
    'gmail',
    'google-keep',
    'google-sheets',
}
STEP_CONNECTORS = {'google-workspace', 'google-tasks', 'google-calendar', 'gmail', 'google-keep'}


def _public():
    return {conn['id']: conn for conn in mcp_catalog.public_catalog()}


def test_nhom_google_du_thanh_vien() -> None:
    public = _public()
    got = {cid for cid, conn in public.items() if conn.get('group') == 'google'}
    assert got == GOOGLE_GROUP
    # Google Ads KHÔNG thuộc nhóm (mảng Quảng cáo, mental model khác)
    assert public['google-ads'].get('group', '') == ''


def test_moi_thanh_vien_nhom_co_group_line() -> None:
    public = _public()
    for cid in GOOGLE_GROUP:
        line = public[cid].get('group_line', '')
        assert line, cid
        assert len(line) <= 120, f'{cid}: group_line dài quá ({len(line)})'
        assert '\u2014' not in line, f'{cid}: group_line chứa em dash'


def test_cac_connector_bat_buoc_co_steps() -> None:
    # Trước đây danh sách này còn meta-ads-graph và facebook-pages. Hai khuôn
    # đó đã dọn sang repo kho, nên phép kiểm "có steps" đi theo chúng sang
    # `tools/kiem-tra.py` bên ấy - nó chạy trên MỌI gói trong kho, tức phủ
    # rộng hơn hai cái tên ghi cứng ở đây.
    public = _public()
    for cid in STEP_CONNECTORS:
        assert public[cid].get('steps'), f'{cid}: thiếu wizard steps'


# Trần độ dài của MỘT bước wizard. Con số này là hàng rào chống một bước phình
# thành cả bài guide, KHÔNG phải ràng buộc layout: .conn-steps chỉ là <li> chữ
# xuống dòng tự do, không cắt cụt, không line-clamp (đã soi console.css). Trần
# cũ 260 đặt hồi các bước còn ngắn; sau đó chín bước của Facebook/Google dài
# ra vì mỗi câu thêm vào là một sự cố có thật của người dùng ('URL bị chặn',
# 'Invalid Scopes', 'Miền ứng dụng'). Vì test này CHƯA TỪNG chạy trong CI
# (thiếu block __main__) nên không ai thấy lúc chúng vượt trần. Cắt bớt để vừa
# con số cũ là vứt đúng phần cứu người dùng, nên nới trần thay vì cắt chữ.
STEP_TEXT_MAX = 450


def test_steps_dung_schema() -> None:
    """Soi schema MỌI connector có steps (không chỉ nhóm Google) - thêm connector
    mới có steps là tự động được kiểm."""
    for conn in mcp_catalog.public_catalog():
        steps = conn.get('steps') or []
        if not steps:
            continue
        cid = conn['id']
        assert len(steps) >= 4, f'{cid}: quá ít bước'
        for idx, step in enumerate(steps):
            assert step.get('text', '').strip(), f'{cid} bước {idx}: thiếu text'
            assert (
                len(step['text']) <= STEP_TEXT_MAX
            ), f"{cid} bước {idx}: text dài quá ({len(step['text'])}/{STEP_TEXT_MAX})"
            assert '\u2014' not in step['text'], f'{cid} bước {idx}: em dash'
            if step.get('link'):
                assert step['link'].startswith('https://'), f'{cid} bước {idx}: link không https'
                assert step.get('link_label', '').strip(), f'{cid} bước {idx}: có link phải có nhãn'
            # "domain" là ô copy tên miền cho bản cài VPS - console.js dựng nó
            # bằng domainCopyBox(). Danh sách này viết hồi chỉ có mỗi ô
            # Redirect URI, và vì test chưa từng chạy nên không ai thấy nó đã
            # lạc hậu so với giao diện.
            assert step.get('copy', '') in (
                '',
                'redirect',
                'domain',
            ), f'{cid} bước {idx}: copy lạ'


def test_oauth_byo_co_buoc_redirect() -> None:
    """Connector oauth BYO phải có đúng MỘT bước chèn ô copy Redirect URI - thiếu
    là user không biết dán gì, thừa là rối."""
    public = _public()
    for cid in ('google-calendar', 'gmail'):
        count = sum(1 for step in public[cid]['steps'] if step.get('copy') == 'redirect')
        assert count == 1, cid


def test_steps_che_setup_thi_link_khong_mat() -> None:
    """Có steps là khối setup links cũ bị ẩn - mọi link trong setup phải xuất hiện
    lại trong steps, không thì nút bị nuốt mất (từng suýt xảy ra với Facebook)."""
    for conn in mcp_catalog.public_catalog():
        if not conn.get('steps'):
            continue
        step_links = {step.get('link') for step in conn['steps'] if step.get('link')}
        for link in (conn.get('setup') or {}).get('links', []):
            assert (
                link['url'] in step_links
            ), f"{conn['id']}: setup link '{link['label']}' không có trong steps"


def test_public_catalog_khong_lo_secret_noi_bo() -> None:
    """steps/group là trường hiển thị - không được kéo theo validate/arg_rules nội
    bộ."""
    for conn in mcp_catalog.public_catalog():
        assert 'validate' not in conn and 'arg_rules' not in conn


# == reuse_client_fields: copy key server-side ==

GOOGLE_DONOR = {
    'group': 'google',
    'auth': {'fields': [{'key': 'client_id'}, {'key': 'client_secret'}]},
}


def _target_con():
    return {
        'group': 'google',
        'auth': {'fields': [{'key': 'client_id'}, {'key': 'client_secret'}, {'key': 'user_email'}]},
    }


def _donor(monkeypatch, secrets, con=GOOGLE_DONOR) -> None:
    monkeypatch.setattr(mcp_store, 'connection_secrets', lambda cid: secrets)
    monkeypatch.setattr(mcp_store, 'donor_connector', lambda cid: con)


def test_reuse_copy_du_hai_key(monkeypatch) -> None:
    _donor(
        monkeypatch,
        {'client_id': 'abc.apps', 'client_secret': 'GOCSPX-x', 'api_key': 'leak-me-not'},
    )
    out = mcp_store.reuse_client_fields(_target_con(), {}, 'src1')
    assert out == {'client_id': 'abc.apps', 'client_secret': 'GOCSPX-x'}


def test_reuse_khong_de_gia_tri_user_nhap(monkeypatch) -> None:
    _donor(monkeypatch, {'client_id': 'cu.apps', 'client_secret': 'GOCSPX-cu'})
    out = mcp_store.reuse_client_fields(_target_con(), {'client_id': 'moi.apps'}, 'src1')
    assert out['client_id'] == 'moi.apps'  # user nhập thì giữ
    assert out['client_secret'] == 'GOCSPX-cu'  # thiếu mới copy


def test_reuse_chi_copy_key_thuoc_fields_dich(monkeypatch) -> None:
    _donor(monkeypatch, {'client_id': 'abc', 'client_secret': 'x'})
    target = {
        'group': 'google',
        'auth': {'fields': [{'key': 'api_key'}]},
    }  # đích không nhận client key
    out = mcp_store.reuse_client_fields(target, {}, 'src1')
    assert out == {}


def test_reuse_khong_from_thi_giu_nguyen() -> None:
    fields = {'client_id': 'a'}
    out = mcp_store.reuse_client_fields(_target_con(), fields, '')
    assert out == fields


# == key family: every Google service lends and borrows, whatever card it sits on ==

GOOGLE_KEY_FAMILY = {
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


def test_every_google_connector_is_in_the_google_key_family() -> None:
    public = _public()
    for cid in GOOGLE_KEY_FAMILY:
        assert public[cid].get('key_family') == 'google', cid


def test_key_family_order_and_who_stays_out() -> None:
    key_family = mcp_catalog.key_family
    assert key_family({'key_family': 'google', 'group': 'x'}) == 'google'  # explicit wins
    assert key_family({'group': 'cloudflare'}) == 'cloudflare'  # then the display group
    assert (
        key_family({'auth': {'provider': 'google'}}) == 'google'
    )  # Ads, Analytics, Merchant Center
    assert key_family({'auth': {'provider': 'meta'}}) == ''
    assert key_family({'auth': {'provider': 'slack'}}) == ''
    assert key_family(None) == ''


def test_reuse_from_calendar_into_analytics(monkeypatch) -> None:
    """The case the owner hit: Analytics sits outside the Google card, and could
    not borrow the key."""
    _donor(monkeypatch, {'client_id': 'cal.apps', 'client_secret': 'GOCSPX-cal'})
    out = mcp_store.reuse_client_fields(mcp_catalog.get('google-analytics'), {}, 'calendar-conn')
    assert out.get('client_id') == 'cal.apps' and out.get('client_secret') == 'GOCSPX-cal'


def test_reuse_refused_across_families(monkeypatch) -> None:
    """The browser only names a connection: a donor of another family must not pour
    its secret in."""
    _donor(
        monkeypatch,
        {'client_id': 'meta-app', 'client_secret': 'meta-secret'},
        {'auth': {'provider': 'meta', 'fields': [{'key': 'client_id'}, {'key': 'client_secret'}]}},
    )
    assert mcp_store.reuse_client_fields(mcp_catalog.get('gmail'), {}, 'meta-conn') == {}
    monkeypatch.setattr(mcp_store, 'donor_connector', lambda cid: None)
    assert mcp_store.reuse_client_fields(mcp_catalog.get('gmail'), {}, 'gone') == {}


def test_reuse_service_account_from_sheets_into_search_console(monkeypatch) -> None:
    sa_json = '{"type": "service_account", "client_email": "bot@x.iam.gserviceaccount.com"}'
    _donor(
        monkeypatch,
        {'service_account': sa_json, 'folder_id': 'FOLDER'},
        mcp_catalog.get('google-sheets'),
    )
    out = mcp_store.reuse_client_fields(mcp_catalog.get('google-search-console'), {}, 'sheets-conn')
    assert out == {'service_account': sa_json}  # the folder id is Sheets' own setting, never lent


def test_donor_connector_reads_the_real_connection() -> None:
    cid, err = mcp_store.add_connection(
        'google-calendar',
        {
            'label': 'donor test',
            'auth': 'oauth',
            'fields': {'client_id': 'a', 'client_secret': 'b'},
        },
    )
    assert cid and not err
    try:
        assert (mcp_store.donor_connector(cid) or {}).get('id') == 'google-calendar'
        assert mcp_store.donor_connector('no-such-connection') is None
        assert mcp_store.donor_connector('') is None
    finally:
        mcp_store.delete_connection(cid)


if __name__ == '__main__':
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    sys.exit(pytest.main([__file__, '-q']))
