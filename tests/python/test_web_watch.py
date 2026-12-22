"""Watching a web page without spending tokens (server/web_watch.py).

Each watch pass just downloads the page and compares text, with no model call. These tests hold the details that make it usable in practice: relative
times are not reported, price changes are, Vietnamese price formats are read, retries back off on
errors, a watch pauses itself after 5 failures, duplicate alerts are suppressed, and private
network addresses are blocked.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
import asyncio, importlib.util, json
from pathlib import Path

import pytest

import web_watch as ww

SHOP_URL = 'https://shop.example/ao'


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- prices


@pytest.mark.parametrize(
    'text, want',
    [
        ('Giá 1.250.000đ', [(1250000.0, 'vnd')]),
        ('chỉ 1,25 triệu', [(1250000.0, 'vnd')]),
        ('1tr2 thôi', [(1200000.0, 'vnd')]),
        ('Giảm còn 250k', [(250000.0, 'vnd')]),
        ('Giá: 990.000 ₫', [(990000.0, 'vnd')]),
        ('2.000.000 VND', [(2000000.0, 'vnd')]),
        ('4.500.000 đồng', [(4500000.0, 'vnd')]),
        ('$12.99', [(12.99, 'usd')]),
        ('1,299.00 USD', [(1299.0, 'usd')]),
    ],
)
def test_doc_gia_kieu_viet_nam_va_usd(text, want):
    assert ww.parse_prices(text) == want


def test_nguong_va_gia_thap_nhat():
    assert ww.parse_threshold('1,5 triệu') == (1500000.0, 'vnd')
    assert ww.parse_threshold('$20') == (20.0, 'usd')
    assert ww.parse_threshold('1.000.000') == (1000000.0, None)
    assert ww.parse_threshold('rẻ thôi') is None
    page_text = 'Áo 1.250.000đ, quần 990.000đ, mũ $5'

    def cheapest_under(threshold):
        return ww.cheapest_below(page_text, ww.parse_threshold(threshold))

    assert cheapest_under('1 triệu') == (990000.0, 'vnd')
    # Different currencies are never compared with each other.
    assert cheapest_under('$10') == (5.0, 'usd')
    assert cheapest_under('900k') is None
    assert ww.fmt_price(990000.0, 'vnd') == '990.000đ'


# ---------------------------------------------------------------- page comparison


def test_thoi_gian_tuong_doi_khong_tinh_la_doi():
    masked = ww.without_relative_times('Đăng 3 phút trước, hôm qua, posted 2 hours ago, vừa xong')
    assert masked == 'Đăng <t>, <t>, posted <t>, <t>'
    diff = ww.diff_page(['Bình luận 3 phút trước', 'Áo đỏ'], ['Bình luận 10 phút trước', 'Áo đỏ'])
    assert ww.count_diff(diff) == 0


def test_doi_so_la_cap_nhat_con_lai_la_moi_va_da_xoa():
    before = ['Giá áo: 1.250.000đ', 'Sản phẩm A', 'Sản phẩm B']
    after = ['Giá áo: 990.000đ', 'Sản phẩm A', 'Sản phẩm C']
    diff = ww.diff_page(before, after)
    # A line whose only change is a number counts as updated, not as removed plus added.
    assert diff == {
        'added': ['Sản phẩm C'],
        'updated': ['Giá áo: 990.000đ'],
        'removed': ['Sản phẩm B'],
    }
    summary = ww.describe_diff(diff)
    assert 'Sản phẩm C' in summary and '990.000đ' in summary and 'Sản phẩm B' in summary


def test_html_thanh_chu_bo_script_style():
    title, text = ww.html_to_text(
        '<html><head><title>Shop</title><script>gia=1</script></head><body>'
        '<div>Giá <span>1.250.000</span>đ</div><style>x{}</style><p>Còn hàng</p></body></html>'
    )
    assert title == 'Shop'
    assert ww.page_lines(text) == ['Giá 1.250.000đ', 'Còn hàng']


WATCH_DEFAULTS = {
    'id': 'w_1',
    'title': 'Áo đối thủ',
    'url': SHOP_URL,
    'cond': 'change',
    'value': '',
    'interval_min': 60,
    'last_hash': '',
    'timeless_hash': '',
    'lines_json': '[]',
    'matched': 0,
    'alert_seq': 0,
    'checks': 0,
    'failures': 0,
    'fail_streak': 0,
}


def _w(**overrides):
    """A stored watch row with the given fields changed."""
    return {**WATCH_DEFAULTS, **overrides}


def _ap(watch, columns):
    """The watch row after the store applies `columns` to it."""
    return {**watch, **columns}


def test_canh_trang_doi_lan_dau_lam_moc_sau_do_chi_bao_khi_that_doi():
    watch = _w()
    columns, alert = ww.observe(watch, 'Shop', 'Áo đỏ\nGiá 1.250.000đ\nĐăng 3 phút trước')
    assert alert is None and columns['checks'] == 1  # first pass only records a baseline
    watch = _ap(watch, columns)
    columns, alert = ww.observe(watch, 'Shop', 'Áo đỏ\nGiá 1.250.000đ\nĐăng 9 phút trước')
    assert alert is None  # only the relative time moved
    watch = _ap(watch, columns)
    columns, alert = ww.observe(watch, 'Shop', 'Áo đỏ\nGiá 990.000đ\nĐăng 12 phút trước')
    assert alert and '990.000đ' in alert['body'] and 'w_1' in alert['key']
    watch = _ap(watch, columns)
    columns, next_alert = ww.observe(watch, 'Shop', 'Áo đỏ\nGiá 890.000đ\nĐăng 15 phút trước')
    assert next_alert and next_alert['key'] != alert['key']  # every change gets its own key


def test_canh_cum_chu_bao_mot_lan_khi_xuat_hien():
    watch = _w(cond='contains', value='Còn hàng')
    columns, alert = ww.observe(watch, '', 'Tạm hết hàng')
    assert alert is None
    watch = _ap(watch, columns)
    columns, alert = ww.observe(watch, '', 'Áo đỏ: CÒN HÀNG, giao trong ngày')
    assert alert and 'Còn hàng' in alert['title']
    watch = _ap(watch, columns)
    columns, alert = ww.observe(watch, '', 'Áo đỏ: còn hàng, giao trong ngày')
    assert alert is None  # still there: no repeat alert
    watch = _ap(watch, ww.observe(watch, '', 'Tạm hết hàng')[0])
    assert ww.observe(watch, '', 'Còn hàng rồi')[1]  # gone and back again: alert again


def test_canh_gia_duoi_nguong():
    watch = _w(cond='price_below', value='1 triệu')
    columns, alert = ww.observe(watch, '', 'Giá 1.250.000đ')
    assert alert is None
    columns, alert = ww.observe(_ap(watch, columns), '', 'Giá sốc 950.000đ')
    assert alert and '950.000đ' in alert['title'] and '1.000.000đ' in alert['title']


def test_loi_gian_dan_roi_tu_dung_va_bao_mot_lan():
    watch = _w()
    waits_min = []
    for _ in range(4):
        columns, alert = ww.after_failure(watch, 'Trang trả lỗi 503')
        assert alert is None
        waits_min.append(round((columns['next_at'] - columns['last_at']) / 60))
        watch = _ap(watch, columns)
    assert waits_min == [2, 4, 8, 16]
    columns, alert = ww.after_failure(watch, 'Trang trả lỗi 503')
    assert (
        columns['status'] == 'paused' and alert and alert.get('failed') and '503' in alert['body']
    )
    first_pause_key = alert['key']
    # Resumed, working for a while, then failing again: the next pause is reported too (new key).
    watch = _ap(watch, dict(columns, status='active', failures=0))
    watch = _ap(watch, ww.observe(watch, '', 'ok')[0])
    for _ in range(5):
        columns, alert = ww.after_failure(watch, 'timeout')
        watch = _ap(watch, columns)
    assert alert and alert['key'] != first_pause_key


# ---------------------------------------------------------------- comparison details


@pytest.mark.parametrize(
    'text, want',
    [
        ('3 giờ trước đây', '<t> đây'),
        ('Hôm qua lúc 9:00', '<t> lúc 9:00'),
        ('vừa mới đây', '<t> đây'),
        ('1 tháng 5 ngày trước', '1 tháng <t>'),
        ('1.5 giờ trước', '1.<t>'),
        ('5 phút  trước', '<t>'),
        ('15tiếng trước, vài giây trước', '<t>, <t>'),
        ('2 hrs ago, an hour ago, One week ago', '<t>, <t>, <t>'),
        # The stored hash must not learn new phrases: they are handled by the line comparison.
        ('tháng trước', 'tháng trước'),
        ('1h ago, Yesterdays, last week', '1h ago, Yesterdays, last week'),
    ],
)
def test_che_thoi_gian_dung_bang_da_luu(text, want):
    assert ww.without_relative_times(text) == want


@pytest.mark.parametrize(
    'before, after',
    [
        ('Lan 1h ago', 'Lan 2h ago'),
        ('Lan 59m ago', 'Lan about an hour ago'),
        ('Lan a few seconds ago', 'Lan 3 minutes ago'),
        ('Lan 3h trước', 'Lan 1 ngày trước'),
        ('Đăng cách đây 5 phút', 'Đăng cách đây 1 giờ'),
        ('Lan 6 ngày trước', 'Lan tuần trước'),
        ('Lan last week', 'Lan last month'),
    ],
)
def test_kieu_thoi_gian_them_moi_khong_bao(before, after):
    watch = _w()
    watch = _ap(watch, ww.observe(watch, '', f'Áo đỏ\n{before}')[0])
    assert ww.observe(watch, '', f'Áo đỏ\n{after}')[1] is None


@pytest.mark.parametrize(
    'before, after',
    [
        ('Sale còn 3 ngày', 'Sale còn 2 ngày'),
        ('Bảo hành 2 năm', 'Bảo hành 1 năm'),
        ('Giao trong 2 giờ', 'Giao trong 4 giờ'),
        ('Mở cửa 8 giờ', 'Mở cửa 9 giờ'),
        ('Vải khổ 5m', 'Vải khổ 6m'),
        ('Combo 1 item', 'Combo 2 items'),
        ('Giá 1.250.000đ', 'Giá 990.000đ'),
    ],
)
def test_so_that_doi_thi_la_cap_nhat(before, after):
    diff = ww.diff_page(['Shop', before], ['Shop', after])
    assert diff == {'added': [], 'updated': [after], 'removed': []}


def test_so_luong_dong_cung_kieu_phai_dung():
    three = ['Áo 1: 100k', 'Áo 2: 200k', 'Áo 3: 300k']
    assert ww.diff_page(three, [three[0], three[2]]) == {
        'added': [],
        'updated': [],
        'removed': ['Áo 2: 200k'],
    }
    assert ww.diff_page(three, [*three, 'Áo 4: 400k'])['added'] == ['Áo 4: 400k']
    assert ww.count_diff(ww.diff_page(three, three[::-1])) == 0  # moving lines is not news
    assert ww.count_diff(ww.diff_page(None, [])) == 0 and ww.describe_diff({}) == ''


def test_gia_tran_ghep_dung_mon_va_tin_bao_co_ten_mon():
    before = 'Áo đỏ\n200.000đ\nQuần\n300.000đ'
    after = 'Mũ\n150.000đ\nÁo đỏ\n250.000đ\nQuần\n300.000đ'
    # The red shirt keeps its own price line although another price now stands before it.
    assert ww.diff_page(before.splitlines(), after.splitlines()) == {
        'added': ['Mũ', '150.000đ'],
        'updated': ['250.000đ'],
        'removed': [],
    }
    watch = _w()
    watch = _ap(watch, ww.observe(watch, '', before)[0])
    assert 'Áo đỏ: 250.000đ' in ww.observe(watch, '', after)[1]['body']


def test_so_va_chu_thoi_gian_khac_dong_van_im_khi_co_thay_doi_khac():
    before = ['Áo đỏ', '3', 'phút trước', 'Giá 250k']
    after = ['Áo đỏ', '14', 'phút trước', 'Giá 199k']
    assert ww.diff_page(before, after) == {'added': [], 'updated': ['Giá 199k'], 'removed': []}


@pytest.mark.parametrize(
    'tail, moved',
    [
        ('1 hour ago', '59 minutes ago'),
        ('an hour ago', '2 hours ago'),
        ('about an hour ago', 'about 2 hours ago'),
        ('1 day ago', '23 hours ago'),
        ('yesterday', '20 hours ago'),
        ('just now', '1 minute ago'),
        ('vừa xong', '1 phút trước'),
        ('9 phút trước', '10 phút trước'),
        ('3h ago', '14h ago'),
    ],
)
def test_thoi_gian_bi_cat_o_mep_dong(tail, moved):
    # The phrase loses its end wherever the cut falls. Two characters or a bare number are too
    # little to tell a time from a size or a stock count, so those cuts are left alone.
    shortest = len(tail.split()[0]) + 2 if tail[0].isdigit() and ' ' in tail else 3
    for kept in range(shortest, len(tail) + 1):
        before = ww.page_lines('x' * (299 - kept) + f' {tail} rồi')
        after = ww.page_lines('x' * (299 - kept) + f' {moved} rồi')
        assert len(before[0]) == 300
        diff = ww.diff_page([*before, 'Giá 250k'], [*after, 'Giá 199k'])
        assert diff == {'added': [], 'updated': ['Giá 199k'], 'removed': []}, kept


def test_hoa_thuong_doi_kem_so_la_cap_nhat():
    diff = ww.diff_page(['Giá SỐC: 250k', 'Combo 1 Item'], ['GIÁ sốc: 199k', 'Combo 3 items'])
    assert diff == {'added': [], 'updated': ['GIÁ sốc: 199k', 'Combo 3 items'], 'removed': []}


@pytest.mark.parametrize('position', [0, 20, 60, 77, 100, 200, 250])
def test_dong_dai_luon_thay_so_da_doi_va_gia(position):
    words = 'vải cotton mềm mặc mát '

    def line(price):
        lead = ('Áo thun nam ' + words * 20)[:position]
        return f'{lead} {price} {words * 3}size 40, đăng 5 phút trước'.strip()[:300]

    old, new = line('1.250.000đ'), line('990.000đ')
    body = ww.describe_diff(ww.diff_page([old], [new]))
    assert '990.000đ' in body and 'size 40' not in body
    assert '990.000đ' in ww.describe_diff({'added': [new]})  # a new line shows its price
    rows = body.splitlines()[1:]
    assert all(len(row) <= ww.ALERT_ROW_CHARS + 2 for row in rows)
    if position >= 60:
        assert 'Áo thun nam' in body


def _rows(before, after):
    """(the row under New, the row under Removed) for one line that was reworded."""
    diff = ww.diff_page([before], [after])
    assert diff == {'added': [after], 'updated': [], 'removed': [before]}
    rows = [row for row in ww.describe_diff(diff).splitlines() if row.startswith('- ')]
    assert len(rows) == 2 and all(len(row) <= ww.ALERT_ROW_CHARS + 2 for row in rows)
    return rows


@pytest.mark.parametrize('filler', [0, 1, 3])
def test_dong_dai_doi_chu_thi_ca_hai_hang_thay_cho_khac(filler):
    more = 'giao nhanh toàn quốc đổi trả miễn phí ' * filler

    def line(state, minutes):
        return (
            f'Áo thun nam cotton giá 250.000đ {more}đăng {minutes} phút trước, bảo hành đầy đủ, '
            f'tình trạng: {state}, {more}xem thêm mẫu khác tại cửa hàng'
        )[:300]

    new, old = _rows(line('còn hàng', 3), line('hết hàng', 5))
    assert 'hết' in new and 'còn' in old
    assert '250.000đ' in new and 'Áo thun' in new  # the name and the price stay as well


def test_dong_dai_mat_chu_hoac_doi_ca_doan_dai():
    lead, end = 'Chính sách đổi trả của cửa hàng áp dụng cho ' * 2, ' trong mọi trường hợp' * 3
    new, old = _rows(f'{lead}hàng nguyên tem{end}', f'{lead}hàng{end}')
    assert 'nguyên tem' in old and new != old
    new, old = _rows(f'{lead}{"a" * 90}{end}', f'{lead}{"b" * 90}{end}')
    assert 'aaa' in old and 'bbb' in new


def test_dong_khac_o_duoi_bi_cat_khong_che_dong_that():
    def cut_line(n, tail):
        return (f'Khách {chr(97 + n)} ' + 'khen áo đẹp ' * 40)[:298] + tail

    before = [cut_line(n, 'ab') for n in range(20)]
    after = [cut_line(n, 'xy') for n in range(20)]
    body = ww.describe_diff(ww.diff_page([*before, 'Còn hàng'], [*after, 'Hết hàng']))
    assert 'Hết hàng' in body and 'Còn hàng' in body


def test_hai_so_cung_doi_thi_thay_ca_hai():
    filler = 'giao nhanh toàn quốc đổi trả miễn phí ' * 2
    old = f'Áo thun giá 250.000đ {filler}bảo hành 12 tháng, còn 45 cái {filler}'
    new = f'Áo thun giá 199.000đ {filler}bảo hành 12 tháng, còn 7 cái {filler}'
    body = ww.describe_diff(ww.diff_page([old], [new]))
    assert '199.000đ' in body and 'còn 7' in body


def test_gia_tran_co_ten_mon_that_dai_van_thay_gia():
    name = 'Áo khoác gió hai lớp chống nước ' * 4
    watch = _w()
    watch = _ap(watch, ww.observe(watch, '', f'{name}\n250.000đ')[0])
    body = ww.observe(watch, '', f'{name}\n199.000đ')[1]['body']
    assert 'Áo khoác gió' in body and '199.000đ' in body


def test_dong_bi_cat_va_trang_qua_dai():
    tail = 'rất tốt ' * 40
    before, after = (ww.page_lines(f'Lan đăng {n} phút trước {tail}') for n in (9, 10))
    assert len(before[0]) == 300 and before != after
    assert ww.count_diff(ww.diff_page(before, after)) == 0
    at_cut = [ww.page_lines('x' * 290 + f' {n} phút trước') for n in (9, 10)]
    assert ww.count_diff(ww.diff_page(*at_cut)) == 0
    # A line added on top of a full page pushes the last one out; that one was not removed.
    page = [f'Món {chr(97 + n % 26)}{"z" * (n // 26)}' for n in range(ww.MAX_LINES)]
    assert ww.diff_page(page, ['Tin mới', *page[:-1]]) == {
        'added': ['Tin mới'],
        'updated': [],
        'removed': [],
    }
    assert ww.diff_page(page, [*page[:-1], 'Tin cuối'])['added'] == ['Tin cuối']


def test_tin_bao_gon_va_du_ba_phan():
    long_line = 'Áo thun ' + 'cotton ' * 30
    diff = {
        'added': [f'{long_line}mới {n}' for n in range(40)],
        'updated': [f'{long_line}{n}.990.000đ' for n in range(40)],
        'removed': [f'{long_line}cũ {n}' for n in range(40)],
    }
    body = ww.describe_diff(diff)
    assert '\u2014' not in body
    # Together with the longest headline it fits what the inbox keeps.
    headline, _ = ww._alert_wording(_w(title='T' * 120), 'change', body, '', None)
    assert len(f'{headline}\n{body}') <= 1000
    # Name and price both survive the shortening, and no section hides another.
    assert 'Áo thun' in body and '0.990.000đ' in body and 'mới 0' in body and 'cũ 0' in body
    assert '36' in body and '37' in body  # rows left out


# ---------------------------------------------------------------- rows saved by release 1.174.0
# The hashes are typed in on purpose. If one of these tests turns red, customers would get a false
# alert for every page they watch right after updating.

REVIEW_TAIL = 'rất tốt ' * 40
SAVED_1_174 = {
    'plain': (
        'Áo đỏ\nGiá 1.250.000đ\nĐăng 3 phút trước',
        '1d7769a30937f0089505fcbb49c7c7e1',
        'aeffb64c810f6be9af72cefc1f447a49',
        ['Áo đỏ', 'Giá 1.250.000đ', 'Đăng 3 phút trước'],
    ),
    'two lines become one': (
        'Lan đã mua 3 phút trước\nLan đã mua 5 phút trước\nÁo đỏ',
        'ba290ef7b2edcdb22e54868df8718306',
        '7456960b0f4d37a8ad0e0c537d2c194b',
        ['Lan đã mua 3 phút trước', 'Lan đã mua 5 phút trước', 'Áo đỏ'],
    ),
    'number on its own line': (
        'Áo đỏ\n3\nphút trước\nGiá 250k',
        'e3735e318764c573b42aed0b4bd7d251',
        '23b34d71886c1c6260d26b948d88aa00',
        ['Áo đỏ', '3', 'phút trước', 'Giá 250k'],
    ),
    'line cut at 300': (
        f'Đánh giá đăng 9 phút trước {REVIEW_TAIL}',
        '4ee1123be397db046026361663d68cab',
        '223f4be3cde69c8f9eece43683bd246a',
        [f'Đánh giá đăng 9 phút trước {REVIEW_TAIL}'[:300]],
    ),
}
MOVED = {
    'plain': 'Áo đỏ\nGiá 1.250.000đ\nĐăng hôm qua',
    'two lines become one': 'Lan đã mua 6 phút trước\nLan đã mua 6 phút trước\nÁo đỏ',
    'number on its own line': 'Áo đỏ\n12\nphút trước\nGiá 250k',
    'line cut at 300': f'Đánh giá đăng 10 phút trước {REVIEW_TAIL}',
}


def _saved_row(kind, **overrides):
    _page, last_hash, timeless_hash, lines = SAVED_1_174[kind]
    saved = {
        'last_hash': last_hash,
        'timeless_hash': timeless_hash,
        'lines_json': json.dumps(lines, ensure_ascii=False),
        'checks': 12,
        'alert_seq': 3,
        'fail_streak': 2,
    }
    return _w(**{**saved, **overrides})


@pytest.mark.parametrize('kind', list(SAVED_1_174))
def test_cap_nhat_tu_1_174_khong_bao_nham(kind):
    page, last_hash, timeless_hash, lines = SAVED_1_174[kind]
    columns, alert = ww.observe(_saved_row(kind), '', page)
    assert alert is None
    # The same page still produces exactly the saved baseline.
    assert (columns['last_hash'], columns['timeless_hash']) == (last_hash, timeless_hash)
    assert json.loads(columns['lines_json']) == lines
    columns, alert = ww.observe(_saved_row(kind), '', MOVED[kind])
    assert alert is None and columns['timeless_hash'] == timeless_hash
    # The line comparison stays silent as well, without the help of the hash.
    assert ww.observe(_saved_row(kind, timeless_hash='x'), '', MOVED[kind])[1] is None


def test_cap_nhat_tu_1_174_gia_doi_that_van_bao_voi_khoa_moi():
    page = 'Áo đỏ\nGiá 990.000đ\nĐăng 9 phút trước'
    columns, alert = ww.observe(_saved_row('plain'), '', page)
    assert alert and '990.000đ' in alert['body'] and columns['alert_seq'] == 4
    # Keys of 1.174.0 may still be in the inbox; a match would swallow this alert.
    old_prefixes = ('watch:', 'watch-paused:', 'watch-signed-out:', 'ask:')
    keys = {alert['key']}
    watch = _saved_row('plain', failures=4)
    columns, alert = ww.after_failure(watch, 'timeout')
    assert columns['status'] == 'paused' and columns['fail_streak'] == 3  # pauses are counted
    keys.add(alert['key'])
    keys.add(ww.after_signed_out(watch, 'Shop', 'x')[1]['key'])
    assert len(keys) == 3 and not any(key.startswith(old_prefixes) for key in keys)


@pytest.mark.parametrize(
    'cond, value, page, last_hash',
    [
        ('contains', 'Còn hàng', 'Áo đỏ còn hàng', '487329e80c38124cef8d2822ac539335'),
        ('price_below', '1 triệu', 'Giá 950.000đ', '7da4fd30fc3a870938267c5b18870d94'),
    ],
)
def test_cap_nhat_tu_1_174_khong_bao_lai_dieu_da_bao(cond, value, page, last_hash):
    watch = _w(cond=cond, value=value, last_hash=last_hash, timeless_hash=last_hash, matched=1)
    assert ww.observe(watch, '', page)[1] is None
    assert ww.observe(_ap(watch, {'matched': 0}), '', page)[1]


def test_so_dot_loi_chi_tang_khi_tam_dung():
    columns, _ = ww.after_failure(_w(), 'x')
    assert _ap(_w(), columns)['fail_streak'] == 0
    assert ww.after_failure(_w(failures=4), 'x')[0]['fail_streak'] == 1
    assert ww.after_signed_out(_w(), 'Shop', 'x')[0]['fail_streak'] == 1


@pytest.mark.parametrize('position, language', [(0, 'vi'), (1, 'en')])
def test_tin_tam_dung_goi_dung_ten_nut(monkeypatch, position, language):
    monkeypatch.setattr(ww.localefmt, 'chu', lambda *texts, **_: texts[position])
    path = ROOT / 'dashboard' / 'i18n' / f'{language}.json'
    screen = json.loads(path.read_text(encoding='utf-8'))
    failed = ww.after_failure(_w(failures=4), 'x')[1]['body']
    signed_out = ww.after_signed_out(_w(), 'Shop', 'x')[1]['body']
    for key in ('nv.title', 'nv.tab.ai', 'nv.l.rep', 'nv.a.resume'):
        assert screen[key] in failed and screen[key] in signed_out, key
    for key in ('page.logins.label', 'lv.update'):
        assert screen[key] in signed_out, key


# ---------------------------------------------------------------- address safety


@pytest.mark.parametrize(
    'url',
    [
        'http://127.0.0.1/',
        'http://localhost:7777/hub/mcp',
        'http://10.0.0.5/',
        'http://169.254.169.254/latest/meta-data/',
        'ftp://example.com/',
        'https://example.com:8443/',
        'file:///etc/passwd',
    ],
)
def test_chan_mang_noi_bo_va_dia_chi_la(url):
    with pytest.raises(ww.FetchError):
        ww.check_url(url)


# ---------------------------------------------------------------- the feature


def _feature(tmp_path, monkeypatch):
    """A WebWatchFeature on a temp store, with outgoing messages collected in a list."""
    monkeypatch.setattr(ww, 'check_url', lambda url: 'shop.example')
    outbox = []

    async def collect_send(chat, text, **kw):
        outbox.append({'chat': chat, 'text': text, **kw})
        return True, ''

    deps = ww.WebWatchDeps(
        state_dir=lambda: tmp_path,
        brain_root=lambda b: str(b),
        send=collect_send,
        channels=lambda: (False, 'bot Telegram chưa bật'),
    )
    return ww.WebWatchFeature(deps), outbox


def serve_pages(monkeypatch, pages, title=''):
    """Make ww.fetch return the next page of `pages` for every call."""
    page_iter = iter(pages)

    async def fake_fetch(url):
        return url, title, next(page_iter)

    monkeypatch.setattr(ww, 'fetch', fake_fetch)


def test_tao_kiem_tham_so_va_chong_trung(tmp_path, monkeypatch):
    feature, _ = _feature(tmp_path, monkeypatch)
    # Each of these returns an error message in position 1.
    assert feature.create('/b', SHOP_URL, 'contains', '')[1]  # no phrase given
    assert feature.create('/b', SHOP_URL, 'price_below', 'rẻ')[1]  # unreadable threshold
    assert feature.create('/b', SHOP_URL, 'gi-do')[1]
    watch, error = feature.create('/b', SHOP_URL, interval_min=1)
    assert (
        not error and watch['interval_min'] == ww.MIN_INTERVAL and watch['title'] == 'shop.example'
    )
    assert 'w_' in feature.create('/b', SHOP_URL)[1]  # same page and condition: duplicate
    assert not feature.create('/khac', SHOP_URL)[1]  # another brain may watch it too
    feature.store.close()


def test_canh_that_gui_bao_dung_nguoi_co_khoa_chong_trung(tmp_path, monkeypatch):
    feature, outbox = _feature(tmp_path, monkeypatch)
    serve_pages(monkeypatch, ['Giá 1.250.000đ', 'Giá 990.000đ'], title='Shop')
    watch, _ = feature.create('/b', SHOP_URL, owner_chat='web:s1', title='Áo')
    assert run(feature.tick()) == 1 and not outbox  # first pass: baseline only
    feature.store.update(watch['id'], next_at=0)
    run(feature.tick())
    assert len(outbox) == 1
    message = outbox[0]
    assert (
        message['chat'] == 'web:s1'
        and message['brain'] == '/b'
        and watch['id'] in message['dedup']
        and not message['dedup'].startswith('ask:')
    )
    assert message['viec']['kind'] == 'watch' and '990.000đ' in message['text']
    assert feature.store.get(watch['id'])['checks'] == 2
    feature.store.close()


def test_tom_tat_ai_chi_khi_bat(tmp_path, monkeypatch):
    feature, outbox = _feature(tmp_path, monkeypatch)
    prompts = []

    async def fake_summarize(prompt):
        prompts.append(prompt)
        return 'Đối thủ giảm giá 21%.'

    feature.deps.summarize = fake_summarize
    pages_by_suffix = {
        'a': iter(['Giá 1.250.000đ', 'Giá 990.000đ']),
        'b': iter(['Giá 1.250.000đ', 'Giá 990.000đ']),
    }

    async def fake_fetch(url):
        return url, '', next(pages_by_suffix[url[-1]])

    monkeypatch.setattr(ww, 'fetch', fake_fetch)
    plain, _ = feature.create('/b', 'https://shop.example/a', summarize=False)
    summarized, _ = feature.create('/b', 'https://shop.example/b', summarize=True)
    for _ in range(2):
        run(feature.check(plain['id']))
        run(feature.check(summarized['id']))
    # Exactly one model call, and only for the watch that asked for summaries.
    assert len(prompts) == 1 and 'DỮ LIỆU' in prompts[0]
    assert any('Đối thủ giảm giá 21%' in m['text'] for m in outbox)
    feature.store.close()


def test_loi_5_lan_thi_dung_va_bao_mot_lan(tmp_path, monkeypatch):
    feature, outbox = _feature(tmp_path, monkeypatch)

    async def failing_fetch(url):
        raise ww.FetchError('Trang trả lỗi 503')

    monkeypatch.setattr(ww, 'fetch', failing_fetch)
    watch_id = feature.create('/b', SHOP_URL)[0]['id']
    for _ in range(7):
        run(feature.check(watch_id))
    stored = feature.store.get(watch_id)
    assert stored['status'] == 'paused' and '503' in stored['last_error']
    assert len(outbox) == 1 and outbox[0]['viec']['status'] == 'blocked'
    assert run(feature.tick()) == 0  # paused: no more watching
    feature.control(watch_id, 'resume')
    resumed = feature.store.get(watch_id)
    assert resumed['status'] == 'active' and resumed['failures'] == 0
    assert feature.control(watch_id, 'delete')[0]['deleted'] and feature.store.get(watch_id) is None
    feature.store.close()


# ---------------------------------------------------------------- the naota_watch tool


def _plugin():
    plugin_path = ROOT / 'system' / 'plugins' / 'naota-watch' / 'plugin.py'
    spec = importlib.util.spec_from_file_location('naota_watch_plugin_t', plugin_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_tool_naota_watch(tmp_path, monkeypatch):
    feature, _ = _feature(tmp_path, monkeypatch)
    monkeypatch.setattr(ww, '_CURRENT', feature)
    plugin = _plugin()

    class OwnBrain:
        vault_root = str(tmp_path / 'brain')

    class OtherBrain:
        vault_root = str(tmp_path / 'brain-khac')

    def call(args, context=OwnBrain):
        return run(plugin._chay(args, context()))

    created = call(
        {
            'op': 'create',
            'url': SHOP_URL,
            'condition': 'price_below',
            'value': '1 triệu',
            'chat_id': 'web:s1',
        }
    )
    assert created.startswith('Đã tạo mục theo dõi') and 'không tốn token' in created
    assert 'chưa có kênh ngoài' in created  # says plainly it will not reach the phone
    watch_id = created.split('Đã tạo mục theo dõi: ')[1].split(' ')[0]
    assert watch_id in call({'op': 'list'})
    assert 'Đã tạm dừng' in call({'op': 'pause', 'id': watch_id})
    # Another brain cannot touch it.
    assert call({'op': 'delete', 'id': watch_id}, OtherBrain).startswith('ERROR')
    assert 'Đã xoá' in call({'op': 'delete', 'id': watch_id})
    assert call({'op': 'create', 'url': SHOP_URL, 'condition': 'contains'}).startswith('ERROR')
    feature.store.close()


def test_tool_nhan_dang_nhap_qua_login_hoac_login_id(tmp_path, monkeypatch):
    """The tool takes the sign-in as `login` (its schema) or `login_id` (the POST /watch field)."""
    feature, _ = _feature(tmp_path, monkeypatch)
    monkeypatch.setattr(ww, '_CURRENT', feature)
    asked = []

    class FakeVault:
        def pick(self, url, wanted, only_allowed=True):
            asked.append((wanted, only_allowed))
            if wanted in ('lg_1', 'Shop'):
                return {'id': 'lg_1'}, [], ''
            return None, [], 'Không thấy đăng nhập này'

    monkeypatch.setattr(ww, '_login_vault', lambda: FakeVault())
    plugin = _plugin()

    class OwnBrain:
        vault_root = str(tmp_path / 'brain')

    def call(args):
        return run(plugin._chay(args, OwnBrain()))

    by_id = call({'op': 'create', 'url': 'https://shop.example/a', 'login_id': 'lg_1'})
    by_name = call({'op': 'create', 'url': 'https://shop.example/b', 'login': 'Shop'})
    assert 'có đăng nhập' in by_id and 'có đăng nhập' in by_name
    assert asked == [('lg_1', True), ('Shop', True)]  # only sign-ins Naota may use
    assert all(w['login_id'] == 'lg_1' for w in feature.store.list(feature.deps.brain_root(OwnBrain.vault_root)))
    assert call({'op': 'create', 'url': 'https://shop.example/c', 'login': 'la'}).startswith('ERROR')
    assert 'có đăng nhập' not in call({'op': 'create', 'url': 'https://shop.example/d'})
    feature.store.close()


def test_khach_cua_bot_khong_thay_tool():
    import mcp_hub

    assert 'naota_watch' in mcp_hub.OWNER_ONLY_TOOLS


if __name__ == '__main__':
    import sys

    sys.exit(pytest.main([__file__, '-q']))
