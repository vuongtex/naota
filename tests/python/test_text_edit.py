"""Editing one passage of a text (ai-sua-file: H14-H23, L3-1..L3-14)."""
import os
import time

from undo_files_kit import case, has, lacks, main, same, vi

import edit_report
from syntax_check import fresh_error
from text_edit import replace_text

DON = 'def tong(ds):\n    s = 0\n    for d in ds:\n        s += d["gia"]\n    return s\n'


def good(text, old, new, want, every=False, name="a.py", how=None):
    r = replace_text(text, old, new, every, name)
    same(r.why, "", "refused: %r -> %r" % (old, new))
    same(r.text, want)
    if how is not None:
        same(r.how, set(how))
    return r


def bad(text, old, new, why, every=False, name="a.py"):
    r = replace_text(text, old, new, every, name)
    same(r.why, why, "%r -> %r gave %r" % (old, new, r.text))
    return r


@case("H14 only the passage changes, CRLF and BOM stay")
def _():
    good("\ufeffa\r\nb\r\nc\r\n", "b", "B", "\ufeffa\r\nB\r\nc\r\n")
    good("a\r\nb\r\nc\r\n", "a\nb", "x\ny\nz", "x\r\ny\r\nz\r\nc\r\n")


@case("H15 layout only: spacing, indentation, quotes, dashes, dots, special spaces")
def _():
    good("x  =  1\ny = 2\n", "x = 1\ny = 2", "x = 1\ny = 3", "x  =  1\ny = 3\n", how=["spaces"])
    good("  x = 1\n", "x = 1 \n", "x = 2\n", "  x = 2\n", how=["indent", "spaces"])
    good("a = 'it' - b...\n", "a = \u2018it\u2019 \u2014 b\u2026", "a = \u2018it\u2019 \u2014 c\u2026", "a = 'it' - c...\n", how=["typography"])
    good("gi\u00e1 b\u00e1n l\u00e0 5\n", "gi\u00e1\u00a0b\u00e1n l\u00e0 5", "gi\u00e1\u00a0b\u00e1n l\u00e0 6", "gi\u00e1 b\u00e1n l\u00e0 6\n", name="a.txt")


@case("H15 white space inside a string literal is content, also in strings over several lines")
def _():
    bad('f("a  b", 1 )\n', 'f("a b", 1)', "x", "missing")
    bad('f("a  b",  1)\n', 'f("a b", 1)', "x", "missing")
    good('f("a  b",  1)\n', 'f("a  b", 1)', 'f("a  b", 2)', 'f("a  b",  2)\n')
    text = 's = """\n  hai  ba\n"""\nx = 1\n'
    bad(text, 's = """\n  hai ba\n"""', "x", "missing")
    bad(text, 's = """\n hai  ba\n"""', "x", "missing")
    bad("let a = `\n  x  y\n`;\n", "let a = `\n  x y\n`;", "x", "missing", name="a.js")
    bad("cat <<EOF\na  b\nEOF\n", "cat <<EOF\na b\nEOF", "x", "missing", name="a.sh")
    bad("k: |\n  a  b\n", "k: |\n  a b", "x", "missing", name="a.yaml")
    # inside a string of the file, sent as if it were code
    bad('x = "nay a b c"\n', "a  b", "z", "missing")
    # a quote inside a comment, a regular expression or a contraction does not open a string
    good("# don't  do\nx  = 1\n", "# don't do\nx = 1", "# don't do\nx = 2", "# don't  do\nx  = 2\n")
    good("a.replace(/`/g, '');\nb  = 1;\n", "b = 1;", "b = 2;", "b  = 2;\n".join(["a.replace(/`/g, '');\n", ""]), name="a.js")


@case("H15 a word for word passage wins, and only it")
def _():
    good("x  = 1\nx = 1\n", "x = 1", "x = 2", "x  = 1\nx = 2\n")
    good("1|An\n2|Ba\n", "1|An", "1|Em", "1|Em\n2|Ba\n", name="a.txt")           # L3-11


@case("H16 the new text follows the file's indentation, spaces and tabs")
def _():
    good(DON, '  for d in ds:\n    s += d["gia"]', '  for d in ds:\n    s += d["gia"] * d["sl"]\n    n += 1',
         DON.replace('d["gia"]\n', 'd["gia"] * d["sl"]\n        n += 1\n'), how=["indent"])
    good("def f():\n\tif a:\n\t\tb()\n\tc()\n", "    if a:\n        b()", "    if a:\n        b()\n        if d:\n            e()",
         "def f():\n\tif a:\n\t\tb()\n\t\tif d:\n\t\t\te()\n\tc()\n")
    good("class A:\n    def f(self):\n        a()\n        b()\n", "def f(self):\n    a()", "def f(self):\n    if x:\n        a()",
         "class A:\n    def f(self):\n        if x:\n            a()\n        b()\n")


@case("H17 never into a place that is only alike")
def _():
    for old in ("s = 1", "S = 0", "s = O", "t = 0", "s=0", "s = 0\n    for d in ds :", "s = 0\n\n    for d in ds:",
                "def tong(ds):\n    for d in ds:", "retur s"):
        bad(DON, old, "x", "missing")
    bad("a = 1\n\nb = 2\n", "a = 1\nb = 2", "x", "missing")
    bad("foo (x)\n", "foo(x)", "x", "missing")


@case("H17 an indentation that cannot be worked out is refused")
def _():
    bad("def f():\n    a()\n    if x:\n        b()\n", "  a()", "  a()\n   c()\n     d()", "from_line_start")
    bad("def f():\n    a ()\n    if x:\n        b()\n", "  a  ()", "  a  ()\n   c()\n     d()", "indent")
    bad('def f():\n    x = """\n  a\n"""\n    return x\n', "  return x", '  y = """\n  b\n"""\n  return x', "from_line_start")


@case("H18 several places: refused with the count, lines and enclosing block")
def _():
    text = "def mot():\n    x = 1\n\nclass Hai:\n    def ba(self):\n        x = 1\n"
    r = bad(text, "x = 1", "x = 2", "many")
    same(r.count, 2)
    said = edit_report.refusal(r, "x = 1", "x = 2", vi)
    has(said, "2 chỗ", "dòng 2", "def mot", "dòng 6", "def ba", "replace_all")
    r = bad("x\n" * 20, "x", "y", "many")
    said = edit_report.refusal(r, "x", "y", vi)
    same(said.count("- dòng"), 8, "imposed: 8 places")
    has(said, "12 chỗ nữa")
    r = bad("# Mot\nx a\n## Hai\nx b\n", "x ", "y ", "many", name="a.md")
    has(edit_report.refusal(r, "x ", "y ", vi), "# Mot", "## Hai")


@case("H19 not found: closest lines, their numbers and the difference")
def _():
    r = bad(DON, 's += d["gja"]', "x", "missing")
    said = edit_report.refusal(r, 's += d["gja"]', "x", vi)
    has(said, '4|s += d["gia"]', "'j'", "'i'")


@case("H20 new text that happens to stand elsewhere is pointed at")
def _():
    r = bad("a = 1\nb = 2\n", "c = 3", "b = 2", "missing")
    has(edit_report.refusal(r, "c = 3", "b = 2", vi), "dòng 2")


@case("H21 success: count, kind of difference, diff with real numbers, cut words named")
def _():
    r = good("a = 1\nb = 10\n", "b = 1", "b = 2", "a = 1\nb = 20\n")
    said = edit_report.success(r, vi, "a.py")
    has(said, "1 chỗ", "`10`", "-2|b = 10", "+2|b = 20", " 1|a = 1")
    r = good(DON, "  s  = 0\n", "  s = 5\n", DON.replace("s = 0", "s = 5"))
    has(edit_report.success(r, vi, "a.py"), "khoảng trắng", "thụt lề")
    r = good("a\nb\nc\nd\ne\nf\ng\n", "b\n", "", "a\nc\nd\ne\nf\ng\n")
    has(edit_report.success(r, vi, "a.py"), "-2|b", " 2|c")
    lacks(edit_report.success(r, vi, "a.py"), "|f")


@case("H21 imposed: the difference shows 4,000 characters before it is cut, and says so")
def _():
    old = "".join("dong so %04d noi dung\n" % i for i in range(400))
    r = good(old, old[:-1], old[:-1].replace("noi", "moi"), old.replace("noi", "moi"))
    said = edit_report.edit_diff(r, vi)
    has(said, "đã cắt bớt")
    assert 3900 <= len(said) <= 4100, len(said)
    r = good(old, "so 0001 noi", "so 0001 moi", old.replace("so 0001 noi", "so 0001 moi"))
    lacks(edit_report.edit_diff(r, vi), "đã cắt")


@case("H22 only a syntax error the edit brought in is reported")
def _():
    same(fresh_error("a.py", "x = (1)\n", "x = (1\n")[0], 1)
    same(fresh_error("a.py", "x = (\n", "x = (1\n"), None)
    same(fresh_error("a.py", "x = 1\n", "x = 2\n"), None)
    same(fresh_error("a.json", '{"a": 1}', '{"a": 1,}')[0], 1)
    same(fresh_error("a.txt", "a", "("), None)
    same(fresh_error("a.yaml", "a: 1", "a: ["), None, "no reader handed in")

    def yaml(text):
        if "[" in text:
            raise ValueError("x")
    assert fresh_error("a.yaml", "a: 1", "a: [", yaml)
    try:
        import tomllib  # noqa: F401
    except ImportError:
        return
    same(fresh_error("a.toml", "a = 1\n", "a = 1\nb = \n")[0], 2)
    big = "x = 1\n" * 40_000
    same(fresh_error("a.py", big, big + "y = (\n")[0], 40_001, "large source, checked outside")


@case("H22 JavaScript, as script or module, and the code is never run (5.4)")
def _():
    import shutil
    if not shutil.which("node"):
        from undo_files_kit import Skip
        raise Skip("no node here")
    mark = os.path.abspath("node-ran")
    run = "require('fs').writeFileSync(%r, 'x');\n" % mark
    same(fresh_error("a.js", "let a = 1;\n", "let a = 1;\nlet b = (;\n")[0], 2)
    same(fresh_error("a.js", "let a = 1;\n", "import x from 'y';\nlet a = 1;\n"), None)
    same(fresh_error("a.js", "let a = (;\n", run), None)
    assert not os.path.exists(mark)


@case("H23 empty, equal")
def _():
    bad(DON, "", "x", "empty")
    bad(DON, "s", "s", "same")


@case("L3-1 mixed line ends: the passage takes the kind around it, the rest is untouched")
def _():
    good("a\r\nb\nc\r\nd\n", "a\n", "a\nx\n", "a\r\nx\r\nb\nc\r\nd\n")
    good("a\r\nb\nc\r\nd\n", "d", "d\ne", "a\r\nb\nc\r\nd\ne\n")


@case("L3-2 deleting lines, and files without a final newline")
def _():
    good("a\nb\nc\n", "b\n", "", "a\nc\n")
    good("a\nb\nc\n", "b", "", "a\n\nc\n")
    good("a\nb", "b\n", "c\n", "a\nc", how=["end"])
    good("a\nb", "b\n", "", "a", how=["end"])
    good("a\nb", "b", "c\nd\n", "a\nc\nd")


@case("L3-3 a blank line with spaces is a blank line; their number must fit")
def _():
    good("a\n   \nb\n", "a\n\nb", "a\n\nc", "a\n   \nc\n")
    bad("a\n\n\nb\n", "a\n\nb", "x", "missing")


@case("L3-4 part of a line with other spacing: whole pieces only, one line only")
def _():
    good("x = f(a,  b) + 1\n".replace(" + 1", ""), "f(a, b)", "f(a, c)", "x = f(a,  c)\n")
    bad("x = a  + b * c\n", "a + b", "z", "cut")
    bad("xab = 1  + 2\n", "ab = 1 + 2", "z", "missing")
    bad("x = f(a,  b)\n", "f(a, b)", "f(a,\n  c)", "whole_line")


@case("L3-5 lines added after a passage that starts behind the indentation")
def _():
    good(DON, "s = 0", "s = 0\n    n = 0", DON.replace("s = 0", "s = 0\n    n = 0"))
    good(DON, "s = 0", "s = 0\nn = 0", DON.replace("s = 0", "s = 0\n    n = 0"))
    good(DON, "return s", "if s:\n    return s", DON.replace("return s", "if s:\n        return s"))
    good(DON, "return s", "if s:\n        return s", DON.replace("return s", "if s:\n        return s"))
    bad("- a\n  - b\n  - c\n", "- b", "- b\n  - d", "from_line_start", name="a.md")
    good('{\n  "k": 1,\n  "m": 2\n}\n', '"k": 1,', '"k": 1,\n  "n": 5,', '{\n  "k": 1,\n  "n": 5,\n  "m": 2\n}\n', name="a.json")
    good("<b>\n    <p>a</p>\n</b>\n", "<p>a</p>", "<p>a</p>\n    <p>b</p>", "<b>\n    <p>a</p>\n    <p>b</p>\n</b>\n", name="a.html")
    good("def f():\n    s  = 0\n    if s:\n        pass\n", "s = 0", "s = 0\n    n = 0",
         "def f():\n    s  = 0\n    n = 0\n    if s:\n        pass\n")


@case("L3-6 replace all: everything or nothing, no overlap, other indentation refused")
def _():
    r = good("a a a\n", "a", "b", "b b b\n", every=True)
    same(r.count, 3)
    good("aaaa", "aa", "b", "bb", every=True)
    same(bad("aaaa", "aa", "b", "many").count, 3, "overlapping places are counted")
    text = "if a:\n    x()\n    y()\nif b:\n        x()\n        y()\n"
    r = bad(text, "    x()\n    y()", "    z()", "mixed_indent", every=True)
    same(r.line, 5)
    good("f(a,  b)\ng()\nf(a,  b)\n", "f(a, b)\n", "f(c)\n", "f(c)\ng()\nf(c)\n", every=True)


@case("L3-10 copied line numbers choose the place, and must be right")
def _():
    text = "a\nx = 1\nb\nx = 1\n"
    good(text, "4|x = 1", "4|x = 2", "a\nx = 1\nb\nx = 2\n", how=["numbers"])
    good(text, "2|x = 1\n3|b", "x = 3\nb", "a\nx = 3\nb\nx = 1\n")
    r = bad(text, "3|x = 1", "x = 2", "number_place")
    has(edit_report.refusal(r, "", "", vi), "2, 4")
    bad(text, "2|x = 1\nb", "z", "numbers")
    bad(text, "2|x = 1\n5|b", "z", "numbers")
    bad(text, "2|x = 1", "3|x = 2", "numbers")
    good("a\n\nb\n", "1|a\n2|\n3|b", "1|a\n2|\n3|c", "a\n\nc\n")


@case("L3-12 escaped line feeds, only with a single reading")
def _():
    good("a = 1\nb = 2\n", "a = 1\\nb = 2", "a = 1\\nb = 3", "a = 1\nb = 3\n", how=["escapes"])
    good('p("x")\nb = 2\n', 'p(\\"x\\")\\nb = 2', 'p(\\"y\\")\\nb = 2', 'p("y")\nb = 2\n')
    bad("a = 1\nb = 2\n", "a = 1\\nb = 2\\d", "x", "escapes")
    bad('p("a\nb")\nc\n', 'p("a\\nb")\\nc', "x", "escapes")
    bad("a = 1\nb = 2\n", "a = 1\\nb = 2", 'a = 1\\np("\\n")', "escapes")
    good('p("a\\nb")\n', 'p("a\\nb")', 'p("a\\nc")', 'p("a\\nc")\n')


@case("L3-13 typographic quotes do not slip into code; the file's own are kept")
def _():
    good('p("chao")\n', "p(\u201cchao\u201d)", "p(\u201cxin\u201d, \u2018a\u2019)", "p(\"xin\", 'a')\n")
    good('p("chao")\n', "p(\u201cchao\u201d)", 'p("noi \u201cxin\u201d nhe")', 'p("noi \u201cxin\u201d nhe")\n')
    good("Anh n\u00f3i \u201cxin ch\u00e0o\u201d nh\u00e9\n", 'Anh n\u00f3i "xin ch\u00e0o" nh\u00e9', 'Anh n\u00f3i "xin ch\u00e0o" v\u1edbi em',
         "Anh n\u00f3i \u201cxin ch\u00e0o\u201d v\u1edbi em\n", name="a.txt")
    bad('p("chao")\n', "p(\u201cchao\u201d)", "p(\u201cnoi \u2018xin\u2019 nhe\u201d)", "quotes")


@case("L3-14 accents composed another way: refused with the true reason")
def _():
    r = bad("gi\u00e1 = 1\n", "gia\u0301 = 1", "x", "unicode")
    has(edit_report.refusal(r, "", "", vi), "Unicode")


@case("A1 L3-7 the place already reads like the new text: nothing to write; one place left open: the usual rule")
def _():
    for text, old, new, name in (
            ("def a():\n    pass", "def a():", "def a():\n    pass", "a.py"),
            ("env:\n      A: 1\n      B: 2\n", "A: 1", "A: 1\nB: 2", "a.yml"),
            ("a = 1\nb  = 2\n", "a = 1\n", "a = 1\nb = 2\n", "a.py"),                 # layout only
            ("x  = 1\ny = 2\n" * 2, "x = 1\n", "x = 1\ny = 2\n", "a.py"),            # every place has it
            ("import a\nimport b\n", "import b", "import a\nimport b", "a.py"),
            ("a = foobar(1)\n", "foo", "foobar", "a.py"), ("a\n  - b\n  - d\n", "- b", "- b\n- d", "a.md")):
        bad(text, old, new, "nothing", name=name)
        bad(text, old, new, "nothing", name=name, every=True)
    text = "k:\n  A: 1\n  B: 2\nm:\n  A: 1\n"
    same(bad(text, "A: 1", "A: 1\nB: 2", "many", name="a.yml").count, 2)
    good("a\nbc\n", "a\n", "a\nb\n", "a\nb\nbc\n")
    good("a = 1000\n", "10", "100", "a = 10000\n")
    good("a\nx\nb\n", "x\n", "x\nx\n", "a\nx\nx\nb\n")


@case("A2 L3-13 a string never closes with another kind of quote than it opened with")
def _():
    good("'it\u2019s'", "'it's'", "'its'", "'its'")
    good("'it\u2019s'", "'it's'", "'it's ok'", "'it\u2019s ok'")
    good("x = \u2018it\u2019s\u2019 a\n", "x = 'it's' a", "x = b 'its' a", "x = b \u2018its\u2019 a\n", name="a.txt")
    bad('p(\u201cxin\u201d)\n', 'p("xin")', 'p("chao" + "a")', "quotes")
    for new in ("'its'", "'s'", "'it'", "'' + 'its'", "f('its') + 's'"):
        r = replace_text("x = 'it\u2019s'\n", "x = 'it's'", "x = " + new, False, "a.py")
        assert r.why == "quotes" or r.text == "x = %s\n" % new, (new, r.text)


@case("A3 H17 one level that may be 6 or 8 wide is refused; another line, or the file itself, settles it")
def _():
    for text in ("    x = 1", "    x = 1\n"):
        bad(text, "  x  = 1", "  if a:\n    x = 1", "indent")
    good("    x = 1\n        y = 2\n", "  x = 1\n    y = 2", "  if a:\n    x = 1", "    if a:\n        x = 1\n")
    good("def f():\n    x = 1\n", "  x  = 1", "  if a:\n    x = 1", "def f():\n    if a:\n        x = 1\n")


@case("A4 L3-5 a block at the margin after a blank line: refused, sent from the line start it is clear")
def _():
    for text in ("def f():\n    x = 1\n", "def f():\n    x  = 1\n"):
        r = bad(text, "x = 1", "x = 1\n\ndef g():\n    y", "from_line_start")
        has(edit_report.refusal(r, "", "", vi), "từ đầu dòng")
    good("def f():\n    x = 1\n", "    x = 1\n", "    x = 1\n\ndef g():\n    y\n", "def f():\n    x = 1\n\ndef g():\n    y\n")
    good("def f():\n    x = 1\n", "x = 1", "x = 1\nz = 2", "def f():\n    x = 1\n    z = 2\n")


@case("A5 A6 L3-6 replace all: overlapping places, and one line whose inner spacing differs")
def _():
    good("}\n}\n}", "}\n}", "}", "}\n}", every=True)
    r = good("goi(a,  b)\n    goi(a,   b)", "goi(a, b)", "goi(c)", "goi(c)\n    goi(c)", every=True)
    same(r.count, 2)
    bad("  goi(a,  b)\n    goi(a,   b)", "  goi(a, b)", "  goi(c)", "mixed_indent", every=True)


@case("A7 L3-13 a long dash stands for two hyphens or for one, as the file has it")
def _():
    good("a -- b", "a \u2014 b", "c \u2014 d", "c -- d", how=["typography"])
    good("a  -- b", "a \u2014 b", "c \u2014 d", "c  -- d")
    good("a - b", "a \u2014 b", "c \u2014 d", "c - d")
    bad("a - b\na -- b\n", "a \u2014 b", "x", "unclear")


@case("A8 L3-12 Windows line ends written out as characters")
def _():
    good("x\ny\n", "x\\r\\ny", "x\\r\\nz", "x\nz\n", how=["escapes"])
    good("x\r\ny\r\n", "x\\r\\ny", "x\\r\\nz", "x\r\nz\r\n")
    bad("x\ny\n", "x\\r\\ny\\rz", "x", "escapes")


@case("ceiling 7: 5 MB, 80,000 lines, passage of 200 lines, each under 15 seconds")
def _():
    many = ["dong %d co 'chu' va so %d  ghi them cho dai ra mot chut nua nhe\n" % (i, i * 7) for i in range(80_000)]
    text, part = "".join(many), "".join(many[70_000:70_200])
    same_line = "    x = goi_ham(a, b)  # lap lai mai mot dong nay thoi, dai ra\n"
    giant = "ab " * 1_700_000
    for name, t, old, why in (
            ("found", text, part, ""), ("layout", text, part.replace("  ", " "), ""), ("absent", text, part + "khac", "missing"),
            ("one line again and again", same_line * 80_000, same_line * 200, "many"),
            ("again, absent", same_line * 80_000, same_line * 200 + "z", "missing"),
            ("one giant line", giant, "ab " * 4000, "many"), ("giant, absent", giant, "ab " * 4000 + "c", "missing"),
            ("giant, layout", giant, "ab  " * 4000, "many")):
        start = time.perf_counter()
        r = replace_text(t, old, "moi", False, "a.py")
        if r.why:
            edit_report.refusal(r, old, "moi", vi)
        spent = time.perf_counter() - start
        print("      %-26s %.2fs" % (name, spent))
        same(r.why, why, name)
        assert spent < 15, name


main()
