"""HTML to text, stored lines (page reading H1-H3, L3-1, L3-2, section 7)."""
import time

import watch_room as room
from page_text import read_page, stored_lines


def lines(page):
    return stored_lines(read_page(page)[1])


def test_h1_lines_follow_the_eye():
    assert lines("<p>Giá <b>5</b>đ</p><ul><li>a<li>b</ul><table><tr><td>1<td>2</table><button>Mua</button>x<br/>y") == [
        "Giá 5đ", "a", "b", "1", "2", "Mua", "x", "y"]


def test_h1_contract_tags():
    for tag in ("article blockquote br button dd div dt footer h1 h2 h3 h4 h5 h6 header label li ol option p pre "
                "section table td th tr ul").split():
        assert lines(f"a<{tag}>b") == ["a", "b"], tag
        assert lines(f"a</{tag.upper()}>b") == ["a", "b"], tag
    for tag in "a aside dl form main nav span b h7".split():
        assert lines(f"a<{tag}>b</{tag}>c") == ["abc"], tag
    assert lines("<p>một\nhai</p>") == ["một", "hai"], "a line break in the source is a line break"


def test_h2_hidden_parts():
    for tag in "iframe noscript script style svg template".split():
        assert lines(f"a<{tag} x='1>2'>no</{tag}>b") == ["ab"], tag
    assert lines("<script>if(a<b)'</div><p>no'</script>yes<!-- <p>no --> too") == ["yes too"]
    assert lines("a<svg/>b<noscript><div>no</div></noscript>c") == ["abc"]


def test_h3_entities_and_broken_pages():
    assert lines("<p>A &amp; B 5&#8363; &lt;b&gt; 1 < 2") == ["A & B 5₫ <b> 1 < 2"]
    assert read_page("a &amp; b") == ("", "a &amp; b")
    assert lines('<p>xin <a title="không đóng>chào</a>') == ["xin chào"]
    assert lines("<p>còn<div class='cut") == ["còn"]
    assert "b" in read_page("<p>&#" + "9" * 9000 + "; b")[1]
    assert read_page(None) == ("", "") and read_page("") == ("", "")


def test_l3_1_forgotten_head_end():
    assert read_page("<head><title>T</title><noscript><meta><body><p>chữ") == ("T", "\nchữ")
    assert lines("<head><title>T</title><p>chữ") == ["chữ"]


def test_fix_3_title_outside_head_is_also_text():
    assert read_page("<title>Shop A</title><p>x</p>") == ("Shop A", "Shop A\nx\n")
    assert read_page("<title>Shop A</title><body><p>Áo</p>") == ("Shop A", "Shop A\nÁo\n")
    assert lines("<p>a</p><title>Hai\ndòng &amp; b</title><p>c") == ["a", "Hai", "dòng & b", "c"], "in its own place"
    assert read_page("<head><title>A</title></head><title>B</title><p>x") == ("A", "B\nx")
    for page in ("<head><title>T</title></head><p>x", "<head><title>T</title><body><p>x", "<head><title>T</title><p>x",
                 "<svg><title>T</title></svg><p>x", "<template><title>T</title></template><p>x"):
        assert lines(page) == ["x"], page


def test_l3_2_title():
    assert read_page("<head><title> Đăng\n nhập &amp; x </title></head>")[0] == "Đăng nhập & x"
    assert len(read_page(f"<title>{'a' * 900}</title>")[0]) >= 200
    assert read_page("<svg><title>hình</title></svg><p>x")[0] == ""


def test_stored_form():
    assert stored_lines("a\u00a0 b\t\n\n  c \u2028d\x0ba  b\u200b\n\ufeff") == ["a b", "c", "d", "a b\u200b", "\ufeff"]
    cut = stored_lines("x" * 299 + " y")[0]
    assert len(cut) == 300 and cut.endswith(" ")
    assert len(stored_lines("x" * 300 + "a\n" + "x" * 300 + "b")) == 1
    assert stored_lines("\n".join(map(str, range(2000)))) == [str(n) for n in range(1500)]
    assert stored_lines(None) == []


def test_two_megabytes_in_linear_time():
    row = "<div class=\"row a\"><a href='/x?a=1&b=2'>Nồi chiên</a><span>1.490.000đ</span></div>\n"
    for page in (row, "<", "<!--", "<a x=\">\" ", "<svg>", "<p>", "<title>", "&#x"):
        page *= 2_000_000 // len(page)
        start = time.process_time()
        stored_lines(read_page(page)[1])
        assert time.process_time() - start < 3, page[:10]


if __name__ == "__main__":
    room.run(globals())
