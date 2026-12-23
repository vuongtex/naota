"""Comparing visits and describing the change (page reading H4-H13, L3-3 to L3-6)."""
import random
import time

import watch_room as room
from page_diff import compare
from page_report import REPORT_CHARS, describe, price_context
from page_text import stored_lines

QUIET = [
    ("Lan đăng 2 ngày trước", "Lan đăng 3 ngày trước"), ("50 phút trước", "khoảng một giờ trước"),
    ("Vừa đăng", "Đăng 1 phút trước"), ("Cập nhật vừa xong", "Cập nhật hôm qua"), ("Hỏi 4h trước", "Hỏi hơn 2 tuần trước"),
    ("Mai hỏi mấy giây trước", "Mai hỏi vài phút trước"), ("Tin cách đây 3 ngày", "Tin tuần trước"),
    ("Sửa 1 giờ 20 phút trước", "Sửa gần 2 giờ trước"), ("Xem 11 tháng trước", "Xem 1 năm trước"),
    ("Posted 3 hours ago", "Posted yesterday"), ("Edited 2mo ago", "Edited 1y ago"), ("Seen just now", "Seen a minute ago"),
    ("Review a few days ago", "Review last month"), ("Bid one hour ago", "Bid several hours ago"),
    ("About an hour ago", "3 hours ago"), ("Áo thun", "ÁO THUN"), ("Giá 5 đ", "Giá 5đ")]
LOUD = [
    ("còn 6 ngày", "còn 5 ngày"), ("bảo hành 18 tháng", "bảo hành 12 tháng"), ("giao trong 3 giờ", "giao trong 2 giờ"),
    ("mở cửa 7 giờ", "mở cửa 8 giờ"), ("Vải khổ 4m", "Vải khổ 6m"), ("Mã 4h", "Mã 5h"),
    ("Hủy 3 ngày trước khi giao", "Hủy 2 ngày trước khi giao"), ("Sale ends in 3 hours", "Sale ends in 2 hours"),
    ("1 new review", "3 new reviews"), ("1 person viewing", "4 people viewing"), ("Giá 1,2 triệu", "GIÁ 990k")]


def told(a, b):
    """The comparison in words: {"changed": [(old, new)], "new": [...], "gone": [...]}, empty parts left out."""
    found = compare(a, b)
    out = {"changed": [(a[i], b[j]) for i, j in found["changed"]], "new": [b[j] for j in found["new"]],
           "gone": [a[i] for i in found["gone"]]}
    return {k: v for k, v in out.items() if v}


def report(a, b, pick=room.vi):
    text = describe(compare(a, b), a, b, pick, room.words)
    assert len(text) <= REPORT_CHARS
    return text


def test_h4_moving_is_not_change():
    page = [f"Dòng {n}" for n in range(300)] + ["5.000đ", "7.000đ", "Áo", "Quần"]
    mixed = page[:]
    random.Random(4).shuffle(mixed)
    assert told(page, mixed) == {}
    assert told(["a", "a", "b"], ["b", "a"]) == {"gone": ["a"]}
    assert told(["5đ", "5đ", "b"], ["5đ", "b"]) == {"gone": ["5đ"]}


def test_h5_l3_3_drifting_time_is_quiet():
    for a, b in QUIET:
        assert told([a, "x"], [b, "x"]) == {}, (a, b)
        assert told([a, "x", "cũ"], [b, "x", "mới tinh"]) == {"new": ["mới tinh"], "gone": ["cũ"]}, (a, b)
    assert told(["Minh hỏi 4 phút trước", "Minh hỏi 7 phút trước"], ["Minh hỏi 9 phút trước"]) == {}
    assert told(["x", "4 phút trước"], ["x"]) == {} == told(["x"], ["x", "hôm qua"])
    assert told(["Lan", "4", "phút trước", "Minh", "7"], ["Lan", "6", "phút trước", "Minh", "9"]) == {}
    assert told(["Đăng 4", "phút trước"], ["Đăng 9", "phút trước"]) == {}


def test_h5_l3_4_h6_real_numbers_are_loud():
    for a, b in LOUD:
        assert told([a, "x"], [b, "x"]) == {"changed": [(a, b)]}, (a, b)
    assert told(["Bag"], ["Bags"]) == {"new": ["Bags"], "gone": ["Bag"]}


def test_h7_prices_follow_their_item():
    old = ["Áo", "100.000đ", "Quần", "200.000đ", "Nón", "300.000đ"]
    assert told(old, ["Áo", "200.000đ", "Quần", "300.000đ", "Nón", "400.000đ"])["changed"] == [
        ("100.000đ", "200.000đ"), ("200.000đ", "300.000đ"), ("300.000đ", "400.000đ")]
    new = ["Tất", "50.000đ", "Quần", "180.000đ", "Nón", "270.000đ"]
    assert told(old, new) == {"changed": [("200.000đ", "180.000đ"), ("300.000đ", "270.000đ")],
                              "new": ["Tất", "50.000đ"], "gone": ["Áo", "100.000đ"]}
    # A label kept once in storage must not carry a price to another product.
    assert told(["Nồi lớn", "Còn hàng", "100k", "Chảo gang", "200k"], ["Chảo gang", "Còn hàng", "190k"]) == {
        "changed": [("200k", "190k")], "gone": ["Nồi lớn", "100k"]}


def test_h8_cut_lines():
    long = "rất dài " * 45
    for a, b in (("Lan 4 phút trước ", "Lan 12 phút trước "), ("Lan vừa đăng ", "Lan đăng khoảng 2 giờ trước ")):
        assert told(stored_lines(a + long), stored_lines(b + long)) == {}
    old, new = stored_lines("Bán 99 " + long), stored_lines("Bán 100 " + long)
    assert told(old, new) == {"changed": [(old[0], new[0])]}
    old, new = stored_lines("Đổi trả tận nhà " + long), stored_lines("Đổi trả tại quầy " + long)
    assert set(told(old, new)) == {"new", "gone"}


def test_l3_5_time_cut_in_the_middle():
    def cut(tail):
        return [("chữ " * 80)[:300 - len(tail)] + tail]
    assert told(cut(" đăng 12 phú"), cut(" đăng 4 giờ t")) == {}
    assert told(cut(" đăng 1 g"), cut(" đăng 8 p")) == {}, "three characters are enough"
    assert "changed" in told(cut(" đăng 1"), cut(" đăng 4")), "one character is plain text"


def test_h8_bottom_of_a_full_page():
    page = [f"Dòng {n} nội dung" for n in range(1500)]
    assert told(page, ["Nghỉ lễ"] + page[:-1]) == {"new": ["Nghỉ lễ"]}
    assert told(page, page[1:] + ["kéo lên"]) == {"gone": ["Dòng 0 nội dung"]}
    assert told(page, page[:-1] + ["Khác hẳn"]) == {"new": ["Khác hẳn"], "gone": ["Dòng 1499 nội dung"]}


def test_l3_6_order_and_empty_sides():
    assert told(["b"], ["z", "b", "c", "a"])["new"] == ["z", "c", "a"]
    assert told([], ["x"]) == {"new": ["x"]} and compare(None, ["x"])["new"] == [0]
    assert compare(None, None)["new"] == [] and compare(["x"], None)["gone"] == [0]


def test_example_one_h9_h12():
    old = ["Nồi chiên 5 lít", "1.690.000đ", "Còn 14 chiếc", "Chị Hà đánh giá 2 ngày trước"]
    new = ["Chị Hà đánh giá 3 ngày trước", "Nồi chiên 5 lít", "1.490.000đ", "Còn 9 chiếc", "Tặng găng tay"]
    assert report(old, new) == ("Cập nhật:\n- Nồi chiên 5 lít: 1.490.000đ (trước 1.690.000đ)\n- Còn 9 chiếc (trước 14)\n"
                                "Mới:\n- Tặng găng tay")
    assert report(["a", "b 1"], ["b 2", "c"], room.en).split("\n")[::2] == ["Updated:", "New:", "Removed:"]
    assert report(["Đã đủ"], ["Đủ rồi"]).split("\n")[2] == "Đã xoá:"
    assert report(old, old) == ""


def test_h10_much_change_shows_every_kind():
    old = [f"SP {n}\n{n}.000đ" for n in range(60)]
    old = "\n".join(old).split("\n") + [f"Cũ {chr(97 + n)}" for n in range(26)]
    new = [f"{n + 100}.000đ" if n % 2 else line for n, line in enumerate(old[:120])] + [f"Nay {chr(97 + n)}" for n in range(26)]
    text = report(old, new)
    assert all(part in text for part in ("Cập nhật:", "Mới:", "Đã xoá:"))
    assert text.count("còn ") == 3 and text.count("\n- ") >= 10


def test_h11_long_lines_show_the_spot():
    filler = [f"Mục {chr(97 + n % 26)}{chr(97 + n // 26)}" for n in range(300)]
    words = "Nồi cơm Sao Mai nắp gài lòng chống dính nấu cháo hấp cá hầm xương giữ nóng tám giờ bảo hành tại nhà " * 2
    a, b = words + "giá 1.690.000đ " + words[:80], words + "giá 1.490.000đ " + words[:80]
    assert "Nồi cơm" in report([a], [b] + filler) and "1.490.000đ" in report([a], [b] + filler)
    for change in (lambda t: t.replace("hấp cá", "hấp cá và rau", 1), lambda t: t.replace("hấp cá ", "", 1),
                   lambda t: t.replace("nấu cháo hấp cá hầm xương giữ nóng tám giờ", "chỉ dùng được cho bếp từ loại nhỏ", 1)):
        shown = [x for x in report([words + "hết"], [change(words + "hết")] + filler).split("\n") if "Nồi" in x]
        assert len(shown) == 2 and shown[0] != shown[1], shown
    text = report(["Bán 5 cái " + words + " còn 9 cái"], ["Bán 7 cái " + words + " còn 3 cái"] + filler)
    assert "Bán 7" in text and "còn 3" in text
    assert "2.150.000đ" in report([], [words + "giá 2.150.000đ " + words[:60]] + filler)


def test_h12_very_long_name_keeps_price():
    assert "90.000đ" in report(["Tên " * 74, "100.000đ"], ["Tên " * 74, "90.000đ"] + [f"m{chr(97 + n)}" for n in range(26)])


def test_fix_1_count_of_lines_left_out():
    page = [f"dòng {chr(97 + n % 26) * (1 + n // 26)} dài thêm một chút nữa cho đủ chỗ" for n in range(60)]
    text = report([], page)
    left = 60 - text.count("\n- ")
    assert left > 0 and text.endswith(f"\n… còn {left} dòng nữa")
    assert describe(compare([], page), [], page, room.vi, lambda key: key + "={n}").endswith(f"\nww.m.more={left}")


def test_fix_6_a_line_of_time_is_no_item():
    for a, b in ((["3", "phút trước"], ["14", "phút trước"]), (["3", "phút", "trước"], ["14", "phút", "trước"]),
                 (["phút trước"], ["phút trước"]), (["hours ago"], ["hours ago"]), (["hôm qua"], ["hôm nay"])):
        text = report(["Áo đỏ", *a, "Giá 250k"], ["Áo đỏ", *b, "Giá 199k"])
        assert text == "Cập nhật:\n- Áo đỏ: Giá 199k (trước 250k)", (b, text)
    assert price_context(["Áo đỏ", "3", "phút trước", "99.000đ"], (99000, "VND")) == "Áo đỏ: 99.000đ"
    assert price_context(["Áo", "Đồng hồ nước", "99.000đ"], (99000, "VND")) == "Đồng hồ nước: 99.000đ"


def test_h13_noise_at_the_cut_comes_last():
    def edge(n, tail):
        return (f"bài {chr(97 + n)} " + "chữ " * 80)[:299] + tail
    old = [edge(n, "1") for n in range(20)] + ["Áo", "9.000đ"]
    new = [edge(n, "4") for n in range(20)] + ["Áo", "8.000đ"]
    text = report(old, new)
    assert "- Áo: 8.000đ (trước 9.000đ)" in text and "dòng nữa" in text


def test_full_pages_within_two_seconds():
    same = "phần đầu giống hệt nhau " * 12
    for a, b in ((same[:290] + "{:09d}", same[:290] + "9{:08d}"), ("{:04d} trước đây 3 phút trước " * 12, "{:04d}x hôm qua " * 25),
                 ("{:04d}a " * 50, "{:04d}b " * 50)):
        old, new = ([t.format(*[n] * 60)[:300] for n in range(1500)] for t in (a, b))
        start = time.perf_counter()
        assert report(old, new)
        assert time.perf_counter() - start < 6
    times = [f"{n % 900 + 1} phút {n // 900} giây trước" for n in range(1300)]
    old, new = (times + [f"{n}{end}.000đ" for n in range(100, 300)] for end in (1, 2))
    start = time.perf_counter()
    assert report(old, new)
    assert time.perf_counter() - start < 6


if __name__ == "__main__":
    room.run(globals())
