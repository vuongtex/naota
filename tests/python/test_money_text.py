"""Reading and writing prices (page reading H14-H18, L3-7 to L3-9)."""
import time

import watch_room as room
from money_text import lowest_below, prices_in, read_threshold, write_price


def shown(text):
    return [write_price(p[:2]) for p in prices_in(text)]


def test_h14_every_way_of_writing():
    for text, price in {
            "1.690.000đ": "1.690.000đ", "1,690,000 VND": "1.690.000đ", "290.000 vnđ": "290.000đ", "85 đồng": "85đ",
            "45.000₫/kg": "45.000đ", "₫145.000": "145.000đ", "2 triệu": "2.000.000đ", "2,5 triệu đồng": "2.500.000đ",
            "3tr7": "3.700.000đ", "3TR75": "3.750.000đ", "1.5tr": "1.500.000đ", "2 triệu rưỡi": "2.500.000đ",
            "2 triệu 500 nghìn": "2.500.000đ", "79K": "79.000đ", "kẹo 5k": "5.000đ", "$24.50": "$24.50",
            "US$1,049.90": "$1,049.90", "1,049.90 USD": "$1,049.90", "$1,049": "$1,049.00",
            "1 690 000 đ": "1.690.000đ", "1.490.000\nđ": "1.490.000đ"}.items():
        assert shown(text) == [price], (text, shown(text))
    assert shown("từ 100k-200k, $5") == ["100.000đ", "200.000đ", "$5.00"]


def test_h15_l3_7_not_a_price():
    for text in ("12 đen", "5 đôi giày", "size 40\nđen", "0901.234.567 đ", "10km", "SP-250K", "AB12k", "12/12/2026 đ",
                 "12 Đ. Lê Lợi", "bán 85 đồng hồ", "85 đồng\nhồ", "Tivi 65 inch 4K", "màn hình 2K", "Samsung QLED 8K",
                 "HK$100", "A$ 50", "S$20", "NT$50k", "$20 CAD", "Đã bán 5k", "1,2k đánh giá", "2 triệu lượt xem"):
        assert shown(text) == [], (text, shown(text))


def test_l3_8_dot_before_k():
    assert shown("1.350k") == ["1.350.000đ"] and shown("1,5k") == ["1.500đ"] and shown("25.5k") == ["25.500đ"]


def test_h16_threshold():
    for text, amount, currency in (("2 triệu", 2000000, "VND"), ("dưới 500k", 500000, "VND"), ("$30", 30, "USD"),
                                   ("30 USD", 30, "USD"), ("30", 30, ""), ("2.000.000", 2000000, ""),
                                   ("2000000", 2000000, ""), ("24,5", 24.5, ""), ("1,049.90", 1049.9, "")):
        level = read_threshold(text)
        assert level and abs(float(level[0]) - amount) < 1e-6 and level[1] == currency, (text, level)
    for text in ("", None, "rẻ", "0", "-5", "10km", "1tr-2tr", "5" * 400, "1.2.3"):
        assert read_threshold(text) is None, text


def test_h17_lowest_strictly_below():
    page = "Phí giao 0đ\nMáy A 1.890.000đ\nMáy B 1.790.000đ\nỐp $5"
    assert write_price(lowest_below(page, read_threshold("2 triệu"))) == "1.790.000đ"
    assert lowest_below("2.000.000đ", read_threshold("2tr")) is None, "equal is not under"
    assert lowest_below("50.000đ", read_threshold("$100000")) is None, "dong never against dollars"
    assert lowest_below("$5", read_threshold("2 triệu")) is None
    assert write_price(lowest_below("$24.50 và 90k", read_threshold("30"))) == "$24.50"
    assert lowest_below("0đ", read_threshold("5k")) is None


def test_h18_l3_9_writing():
    assert shown("2390000đ") == ["2.390.000đ"]
    assert write_price(read_threshold("30"), lowest_below("$24.50", read_threshold("30"))) == "$30.00"
    assert write_price(read_threshold("500000"), lowest_below("90k", read_threshold("500000"))) == "500.000đ"


def test_two_million_digits():
    start = time.perf_counter()
    assert prices_in("1" * 2_000_000) == []
    assert time.perf_counter() - start < 3


if __name__ == "__main__":
    room.run(globals())
