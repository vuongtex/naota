"""Tests for md_repair, called through its public surface. Run: python test_md_repair.py"""
import ast, json, os, random, sys, tempfile, time, unicodedata
from pathlib import Path

import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import md_repair as mr

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE, RESULTS = Path(tempfile.gettempdir()), []  # temp brains stay inside this folder; (codes, group, label, passed)
PUNCT, FM, ESC = "!#()*+-.>[]_`|~", "frontmatter", "dau-thoat"


def d(text):  # test notation: '¦' is one backslash, '·' is one space (used at line ends)
    return text.replace("¦", "\\").replace("·", " ")


def check(codes, group, label, ok):
    RESULTS.append((codes, group, label, bool(ok)))


same = lambda codes, label, text: check(codes, "healthy", label, mr.repair_text(text) == (text, []))
heals = lambda codes, label, src, want, kinds: check(codes, "damaged", label, mr.repair_text(src) == (want, kinds) and mr.repair_text(want) == (want, []))  # H8, H14 ride along: healed, and healing again changes nothing


BLOCKS = [  # (codes, label, info lines as the old editor left them, without the trailing spaces)
    ("H6 H12", "example 1: names and a sub-list", ["mua: thu-dong", "khach-quen:", "¦- anh Tam", "¦- co Ut", "¦- chu Bay", "gia-si: co"]),
    ("H13", "example 8: groups lost their indent, names repeat", ["chuyen:", "¦- xe: 16 cho", "tai-xe: Lam", "gio-di: 05:30", "¦- xe: 29 cho", "tai-xe: Phuc", "gio-di: 13:00", "¦- xe: 7 cho", "tai-xe: Nga", "gio-di: 19:45", "tuyen: Da Lat"]),
    ("H12", "example 9: many-word accented names", ["người liên hệ chính: chị Diệp", "số bàn ngoài sân của quán: 12", "link gốc: https://vi-du.test/bai?x=1"]),
    ("H13", "example 10: one-line block", ["kho: B2"]),
    ("H12", "joiners, digits, date and time", ["ngay-tao: 2026-05-01T10:00:00+07:00", "nguoi_viet: Lan", "so 2 ban: 4"]),
    ("H12", "empty value, quotes, brackets, colons", ["aliases:", "tags: [a, b]", "title: 'Gia (VND): #1'", 'ghi chu: "a: b"']),
    ("H12", "list items carrying name: value", ["buoc:", "¦- ten: Soan thu", "- mo ta: gui khach", "¦- chu tron"]),
    ("H13", "indented and flush lines mixed", ["steps:", "  ¦- name: mot", "    agent: viet", "\t¦- name: hai", "agent: doc"]),
    ("H13", "every name has spaces", ["ten khach: An", "ngay hen: thu hai", "so dien thoai: 0900 000 000"]),
    ("H12", "decomposed (NFD) accents", [unicodedata.normalize("NFD", "người viết: Diệp")]),
    ("H12", "name with one editor backslash", ["nguoi¦_viet: Lan", "¦- muc"]),
    ("L3 H12", "names with a dot or a slash inside", ["trang.bia: xanh", "tác giả/dịch giả: An", "a¦.b/c d.e: https://vi-du.test/x.y"]),
    ("H2", "long block of 1200 lines", [f"muc {i}: gia tri {i}" for i in range(1200)]),
]
RULES = [("* * *", "* * *"), ("___", "___"), ("***", "***"), ("_ _ _", "_ _ _"), ("* * *", "___"), ("*****", "  ***")]
BODIES = ["Banh mi que", "# Tieu de\n\nDoan van··\n\n***\n\nHet.\n", ""]
OWNER = [  # notes that look close to kind 1 but are the owner's own
    ("H2", "example 2: prose between rules", "* * *\nChương một mở ra bằng một cơn mưa.\n* * *\n"),
    ("H2", "example 11: no second rule", "* * *\nbep-truong: Vinh\n\nDoan mot.\n\nDoan hai.\n\nDoan ba.\n"),
    ("H2", "two rules with nothing between", "* * *\n\n* * *\n\nThan bai\n"),
    ("H2", "one prose line among info lines", "___\nten: A\nDay la mot cau van.\ntuoi: 3\n___\n"),
    ("H2", "a clock time is not a name", "* * *\n10:30 hop nhom\n* * *\n"),
    ("H2", "a bare link is not a name", "* * *\nhttps://vi-du.test/a\n* * *\n"),
    ("L3 H2", "a full stop ends a sentence before the colon", "* * *\nTrời mưa. Tôi nghĩ: thôi ở nhà.\n* * *\n"),
    ("L3 H2", "long sentence, comma before the colon", "* * *\nHôm nay, sau buổi họp dài với khách, cả nhóm chốt một điều: làm lại từ đầu.\n* * *\n"),
    ("L3 H2", "dot or slash at the edge of a word", "___\n.env: a\n___\n\n___\nv.v.: het\n___\n\n___\n/tmp: a\n___\n\n___\na/ b: c\n___\n"),
    ("H2", "heading between rules", "***\n# Tieu de\n***\n"),
    ("H2", "info lines, then the file ends", "* * *\nten: A\ntuoi: 3\n"),
    ("H2", "only a rule", "* * *"),
    ("H2", "dash rule spelled with spaces", "- - -\nten: A\n- - -\n"),
    ("H3", "example 5: healthy --- block, *** at the end", "---\ntype: wiki\ntags:\n  - a\n---\n\nBai viet\n\n***\n"),
    ("H3", "healthy --- block with CRLF", "---\r\ntype: wiki\r\n---\r\nThan\r\n"),
    ("H3", "--- block holding a regex", "---\nmau: \"¦¦.md$\"\n---\nThan\n"),
    ("H4", "rules in the middle around info-like lines", "Mo dau\n\n* * *\n\nten: A\n\n* * *\n\n___\ntuoi: 3\n___\n"),
]
CODE = [  # H15: stacked backslashes inside code or math are the owner's own text
    ("H15", "example 12: ~~~ fence", "~~~\nsed 's/¦¦./,/'\n~~~\n"),
    ("H15", "example 12: inline code", "Gõ `¦¦|` để tách cột"),
    ("H15", "example 12: $$ on one line", "$$ ¦¦| v ¦¦| $$"),
    ("H15", "backtick fence with a language", "```python\nre.compile('¦¦.')\n```\n"),
    ("H15", "fence never closed", "Mo dau\n\n```\na¦¦.b\n\nc¦¦(d\n"),
    ("H15", "longer fence holding shorter ones", "~~~~\n~~~\na¦¦.\n```\n~~~~\n"),
    ("H15", "a short closer does not close", "````\n```\na¦¦.b\n````\n"),
    ("H15", "fence inside a list item", "- muc\n\n  ```\n  a¦¦.b\n  ```\n"),
    ("H15", "fence right after a list marker", "1. ```\n   a¦¦.b\n   ```\n"),
    ("H15", "fence inside a quote", "> ```\n> a¦¦.b\n> ```\n"),
    ("H15", "fence in a list in a quote", "> - ~~~\n>   a¦¦.b\n>   ~~~\n"),
    ("H15", "quote mark inside a plain fence is content", "~~~\n> ~~~\na¦¦.b\n~~~\n"),
    ("H15", "two-backtick inline code", "Viet ``a ` ¦¦. b`` la xong"),
    ("H15", "inline code over two lines", "Day la `ma dai\ntiep ¦¦. het` xong\n"),
    ("H15", "escaped backtick, then real code", "¦` khong mo ma, `a¦¦.b` moi la ma"),
    ("H15", "$$ block over lines", "$$\n¦¦| v ¦¦|\n= ¦¦(1¦¦)\n$$\n"),
    ("H15", "$$ block with a blank line and list-like lines", "$$\na ¦¦| b\n\n- c ¦¦. d\n> e ¦¦( f\n$$\n"),
    ("H15", "$$ opening with content", "$$ a = ¦¦| b\n¦¦| c $$\n"),
    ("H15", "$$ inside a sentence", "Cho $$ a¦¦.b $$ la xong"),
    ("H15", "indented code block", "Doan\n\n    a¦¦.b\n\n\tc¦¦.d\n"),
    ("H5", "example 4: one backslash", "Tệp nhap¦_cuoi"),
    ("H5", "example 14: stacks before letters", "Ký hiệu ¦¦alpha và ¦¦beta"),
    ("H5", "one backslash before every mark", " ".join(f"a¦{p}" for p in PUNCT)),
    ("H5", "stacks before other characters", "¦¦a ¦¦1 ¦¦ ¦¦, ¦¦; ¦¦: ¦¦$ ¦¦% ¦¦\" ¦¦' ¦¦{ ¦¦} ¦¦/ ¦¦? ¦¦= ¦¦< ¦¦& ¦¦@ cuoi ¦¦\nC:¦¦Users¦¦an\n"),
    ("H18", "BOM, CRLF, trailing spaces", "\ufeff# Tieu de··\r\n\r\nDoan··\r\n\t\r\n- a\r\n"),
    ("H18", "empty file", ""),
    ("H18", "blank lines only", "\n \n\n"),
    ("H18", "ordinary rich note", "# Sổ tay\n\nĐoạn **đậm** và _nghiêng_, [link](https://vi-du.test/a_b).\n\n1. mot\n2. hai\n   - con\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n> trich\n\n---\n\n***\n\n___\n\nHet!\n"),
]
STACKED = [  # (codes, label, damaged, healed)
    ("H7", "example 3", "Bước 2¦¦¦. Trộn bột ¦¦(khô¦¦)", "Bước 2. Trộn bột (khô)"),
    ("H16", "example 13: text around a fence", "Giá ¦¦(tạm tính¦¦)\n~~~\nawk '/¦¦[/'\n~~~\nHết¦¦~\n", "Giá (tạm tính)\n~~~\nawk '/¦¦[/'\n~~~\nHết~\n"),
    ("H16", "inline code and damage on one line", "Dung `a¦¦.b` roi 1¦¦. xong", "Dung `a¦¦.b` roi 1. xong"),
    ("H16", "three backticks inline do not open a block", "```x¦¦.y``` la ma\nDong sau 2¦¦. hong\n", "```x¦¦.y``` la ma\nDong sau 2. hong\n"),
    ("H16", "fence in a list item, damage after", "- muc\n  ```\n  a¦¦.b\n  ```\n- muc 2¦¦.\n\nHet¦¦!\n", "- muc\n  ```\n  a¦¦.b\n  ```\n- muc 2.\n\nHet!\n"),
    ("H16", "open fence ends with its quote", "> ~~~\n> a¦¦.b\n\nNgoai 3¦¦. hong\n", "> ~~~\n> a¦¦.b\n\nNgoai 3. hong\n"),
    ("H16", "open fence ends with its list item", "- ```\n  x¦¦.y\nRa ngoai 4¦¦. hong\n", "- ```\n  x¦¦.y\nRa ngoai 4. hong\n"),
    ("H16", "$$ block, damage after", "$$\n¦¦| v ¦¦|\n$$\nSau 5¦¦. hong\n", "$$\n¦¦| v ¦¦|\n$$\nSau 5. hong\n"),
    ("H16", "$$ inline, damage after", "Cho $$ a¦¦.b $$ va 6¦¦. hong", "Cho $$ a¦¦.b $$ va 6. hong"),
    ("H16", "two-backtick code, damage after", "``a`¦¦.b`` roi 7¦¦.", "``a`¦¦.b`` roi 7."),
    ("H16", "indented code, damage after", "Doan\n\n    re¦¦.sub\n\nSau 8¦¦.\n", "Doan\n\n    re¦¦.sub\n\nSau 8.\n"),
    ("H18", "CRLF and trailing spaces stay", "a¦¦.··\r\nb¦¦!\r\n", "a.··\r\nb!\r\n"),
    ("H7", "healthy --- block kept, body healed", "---\nmau: \"¦¦.md$\"\n---\nThan 9¦¦.\n", "---\nmau: \"¦¦.md$\"\n---\nThan 9.\n"),
    ("H5", "lone, stacked and before-letter together", "a¦_b va c¦¦_d va ¦¦alpha", "a¦_b va c_d va ¦¦alpha"),
    ("H7", "bold, link, heading, quote, table", "¦¦# Muc\n¦¦*¦¦*dam¦¦*¦¦* ¦¦[x¦¦]¦¦(y¦¦)\n¦¦> trich\n| a¦¦|b |\n", "# Muc\n**dam** [x](y)\n> trich\n| a|b |\n"),
    ("H7", "backtick keeps its parity", "a ¦¦` b\n\nc ¦¦¦` d", "a ` b\n\nc ¦` d"),
]
POOL = ["Doan van thuong, co dau cham. Va (ngoac) [vuong]!", "# Tieu de", "- mot\n- hai\n  - ba", "> loi trich", "```\nre.sub('¦¦.', x)\n```", "~~~sh\nsed 's/¦¦[/x/'\n~~~", "Chu `a¦¦|b` trong dong", "$$\n¦¦| v ¦¦|\n$$", "Cong thuc $$ a¦¦_b $$ o giua", "| a | b |\n|---|---|\n| 1 | 2 |", "***", "Tep nhap¦_cuoi va ¦¦alpha", "1. buoc\n2. buoc"]
BAD = [("Dong hong 1¦¦. roi ¦¦(a¦¦)", "Dong hong 1. roi (a)"), ("- muc ¦¦¦[x¦¦¦]", "- muc [x]"), ("> trich ¦¦!", "> trich !")]


def text_tests():
    for codes, label, lines in BLOCKS:
        for (top, bottom), eol, gap, body in ((r, e, g, b) for r in RULES for e in ("\n", "\r\n") for g in (True, False) for b in BODIES):
            src = top + eol * (1 + gap) + "".join(f"{ln}··{eol}" for ln in lines) + eol * gap + bottom + eol + (eol * (1 + gap) + body if body else "")
            want = "---" + eol + "".join(ln.replace("¦- ", "- ") + eol for ln in lines) + "---" + eol + (eol + body if body else "")
            heals(codes + " H6 H14" + (" N2" if eol == "\r\n" else ""), f"{label} / {top} {bottom!r} gap={gap} eol={eol!r} body={len(body)}", d(src), d(want), [FM])
    heals("H8", "both kinds in one note", d("___\n\nthe:··\n¦¦¦- a··\nngay¦¦_tao: 1··\n\n___\n\nGia ¦¦(tam¦¦)\n"), "---\nthe:\n- a\nngay_tao: 1\n---\n\nGia (tam)\n", [FM, ESC])
    heals("H18", "BOM survives a rebuilt block", d("\ufeff* * *\nkho: B2··\n* * *\nThan··\n"), d("\ufeff---\nkho: B2\n---\n\nThan··\n"), [FM])
    for codes, label, text in OWNER + CODE:
        same(codes, label, d(text))
    for codes, label, src, want in STACKED:
        heals(codes + " H14 H8", label, d(src), d(want), [ESC])
    for p in PUNCT:  # every listed mark, several stack heights, several places in a line
        for n, frame in ((n, f) for n in (2, 3, 4, 7) for f in ("giua chu {} sau", "{}dau dong", "- muc {}", "> trich {}", "cuoi {}\n")):
            heals("H7 H5 H14 H8", f"{n} backslashes before {p} in {frame!r}", frame.format("\\" * n + p), frame.format(("\\" if p == "`" and n % 2 else "") + p), [ESC])
    rng = random.Random(20261223)
    for i in range(300):  # notes assembled at random from healthy blocks, then with damaged lines slipped in
        parts = ["Mo bai."] + [rng.choice(POOL) for _ in range(rng.randint(1, 8))]
        hurt, cured, eol = list(parts), list(parts), rng.choice(["\n", "\r\n"])
        for _ in range(rng.randint(1, 3)):
            k, (bad, good) = rng.randint(1, len(parts)), rng.choice(BAD)
            hurt.insert(k, bad)
            cured.insert(k, good)
        join = lambda blocks: d("\n\n".join(blocks)).replace("\n", eol)
        same("H18 H15", f"random healthy note {i}", join(parts))
        heals("H16 H14 H8", f"random damaged note {i}", join(hurt), join(cured), [ESC])


def block(rule, *info, body="Than\n", gap=""):
    return f"{gap}{rule}\n" + "".join(f"{ln}··\n" for ln in info) + f"{rule}\n\n{body}"


def fixed(*info, body="Than\n"):
    return "---\n" + "".join(ln + "\n" for ln in info) + f"---\n\n{body}"


FENCED = lambda *info: "---\n" + "\n".join(info) + "\n---\nThan\n"  # an intact --- block
RARE = [  # (codes, label, damaged, healed, kinds)
    ("H20", "blank lines above", "\n\n* * *\n\nmon: canh chua··\n\n* * *\n\nNấu nhỏ lửa.\n", fixed("mon: canh chua", body="Nấu nhỏ lửa.\n"), [FM]),
    ("H20", "BOM, spaces and a tab above", "\ufeff·· \n\t\n___\nmon: x\n___\n", "\ufeff---\nmon: x\n---\n", [FM]),
    ("H20 N2", "CRLF above", "\r\n* * *\r\nmon: x··\r\n* * *\r\nThan\r\n", "---\r\nmon: x\r\n---\r\n\r\nThan\r\n", [FM]),
    ("H21", "star items, escaped and bare", block("___", "nguyen-lieu:", "¦* ca lóc", "* me chín"), fixed("nguyen-lieu:", "- ca lóc", "- me chín"), [FM]),
    ("H21", "star items keep their indent", block("* * *", "a:", "  * b: 1", "\t¦* **c**"), fixed("a:", "  - b: 1", "\t- **c**"), [FM]),
    ("H22", "no space after the colon", block("* * *", "kho:Gò Vấp", "ke: A3"), fixed("kho:Gò Vấp", "ke: A3"), [FM]),
    ("H22", "link or time as the value", block("* * *", "a:b", "link:https://vi-du.test", "gio:10:30"), fixed("a:b", "link:https://vi-du.test", "gio:10:30"), [FM]),
    ("H23", "both rules indented", "     * * *\nloai: sổ quỹ··\n     * * *\n", "---\nloai: sổ quỹ\n---\n", [FM]),
    ("H23", "first rule indented by a tab", "\t___\nloai: a\n___\n", "---\nloai: a\n---\n", [FM]),
    ("H23", "second rule indented, info too", "***\n    loai: a\n      ***\nThan\n", "---\n    loai: a\n---\n\nThan\n", [FM]),
    ("H24", "value, item and name", FENCED("ten: Đơn¦¦_lẻ··", "- khách¦¦¦¦-quen", "gio¦¦_mo: 7 giờ", "", "ma:x¦¦_y"), FENCED("ten: Đơn_lẻ··", "- khách-quen", "gio_mo: 7 giờ", "", "ma:x_y"), [ESC]),
    ("H24", "only the damaged line changes", FENCED('mau: "¦¦.pdf$"', "ten: a¦¦_b", "kho: D:¦¦anh¦¦_moi", 'tron: "x¦¦.y" z¦¦_t'), FENCED('mau: "¦¦.pdf$"', "ten: a_b", "kho: D:¦¦anh¦¦_moi", 'tron: "x¦¦.y" z_t'), [ESC]),
    ("H24", "apostrophe between letters", FENCED("nhac: Rock'n'roll ¦¦(cu¦¦)"), FENCED("nhac: Rock'n'roll (cu)"), [ESC]),
    ("H24", "after a text block ends", FENCED("- mo-ta: |-", "    a¦¦.b", "", "    c¦¦_d", "  ten: e¦¦_f"), FENCED("- mo-ta: |-", "    a¦¦.b", "", "    c¦¦_d", "  ten: e_f"), [ESC]),
    ("H24", "prose line and deep item inside", FENCED("Gia ¦¦(tam¦¦)", "a:", "      - b¦¦_c"), FENCED("Gia (tam)", "a:", "      - b_c"), [ESC]),
    ("H24", "inside a kind 1 block", block("___", "nhom: ¦¦[sỉ, lẻ¦¦]", 'mau: "¦¦.csv$"'), fixed("nhom: [sỉ, lẻ]", 'mau: "¦¦.csv$"'), [FM, ESC]),
    ("H24", "kind 1 block with a disk path", block("* * *", "ten¦¦_goi: a", "kho: D:¦¦anh¦¦_moi"), fixed("ten_goi: a", "kho: D:¦¦anh¦¦_moi"), [FM, ESC]),
    ("H24", "closing $ is money", FENCED("ve: 8¦¦-12 S$", "- 3¦¦. nội thành 4 $··", "coc: ¦¦(giữ chỗ¦¦) 50$", "gia:5¦¦-10US$", 'loai: "¦¦.a$"', "b: khách ¦¦*VIP¦¦* 20 $"), FENCED("ve: 8-12 S$", "- 3. nội thành 4 $··", "coc: (giữ chỗ) 50$", "gia:5-10US$", 'loai: "¦¦.a$"', "b: khách *VIP* 20 $"), [ESC]),
    ("H24", "closing $ in a kind 1 block", block("___", "gia: 5¦¦-10 US$", "ship: 1¦¦. mua 20 $", "duoi: ¦¦.docx$", "loc: ¦¦d+¦¦. 5 $"), fixed("gia: 5-10 US$", "ship: 1. mua 20 $", "duoi: ¦¦.docx$", "loc: ¦¦d+¦¦. 5 $"), [FM, ESC]),
    ("H25", "numbered step", "    4¦¦. rửa rau\n", "    4. rửa rau\n", [ESC]),
    ("H25", "dash item, tab, blank line between", "Mo\n\n    ¦¦- gọi chị Diệp\n\n\t5¦¦¦. Rock'n'roll\nHet\n", "Mo\n\n    - gọi chị Diệp\n\n\t5. Rock'n'roll\nHet\n", [ESC]),
    ("H25", "brackets after a space", "    Giá ¦¦(tạm tính¦¦) là 45 nghìn\n", "    Giá (tạm tính) là 45 nghìn\n", [ESC]),
    ("H25", "text group, then a code group", "    1¦¦. mot\n\nGiua\n\n    x = a¦¦_b\n", "    1. mot\n\nGiua\n\n    x = a¦¦_b\n", [ESC]),
    ("H20 H21", "mix", block("* * *", "a:", "* b", gap="\n"), fixed("a:", "- b"), [FM]),
    ("H20 H22", "mix", block("* * *", "a:b", gap="\n"), fixed("a:b"), [FM]),
    ("H20 H23", "mix", block("     ***", "a: b", gap="\n"), fixed("a: b"), [FM]),
    ("H20 H24", "mix", block("***", "a: b¦¦_c", gap="\n"), fixed("a: b_c"), [FM, ESC]),
    ("H20 H25", "mix", block("***", "a: b", gap="\n", body="    4¦¦. x\n"), fixed("a: b", body="    4. x\n"), [FM, ESC]),
    ("H21 H22", "mix", block("***", "a:b", "* c"), fixed("a:b", "- c"), [FM]),
    ("H21 H23", "mix", block("     ***", "a:", "¦* c"), fixed("a:", "- c"), [FM]),
    ("H21 H24", "mix", block("***", "a:", "¦¦* c¦¦_d", "* 'e¦¦.f'"), fixed("a:", "- c_d", "- 'e¦¦.f'"), [FM, ESC]),
    ("H21 H25", "mix", block("***", "a:", "* b", body="    ¦¦- x\n"), fixed("a:", "- b", body="    - x\n"), [FM, ESC]),
    ("H22 H23", "mix", block("\t***", "a:b"), fixed("a:b"), [FM]),
    ("H22 H24", "mix", block("***", "nhom:¦¦[a¦¦]", "k:D:¦¦_x"), fixed("nhom:[a]", "k:D:¦¦_x"), [FM, ESC]),
    ("H22 H25", "mix", block("***", "a:b", body="    1¦¦. x\n"), fixed("a:b", body="    1. x\n"), [FM, ESC]),
    ("H23 H24", "mix", block("    ***", "a: b¦¦!"), fixed("a: b!"), [FM, ESC]),
    ("H23 H25", "mix", block("    ***", "a: b", body="    1¦¦. x\n"), fixed("a: b", body="    1. x\n"), [FM, ESC]),
    ("H24 H25", "mix", "---\na: b¦¦_c\n---\n\n    1¦¦. x\n", "---\na: b_c\n---\n\n    1. x\n", [ESC]),
    ("H20 H21 H22 H23 H24 H25", "all at once", block("     * * *", "a:b", "¦* c¦¦_d", gap="·\n\n", body="    1¦¦. x\n"), fixed("a:b", "- c_d", body="    1. x\n"), [FM, ESC]),
]
RARE_OK = {  # look-alikes that must come back byte for byte
    "H20": ["\n\n* * *\nMùa nước nổi năm ấy về sớm.\n* * *\n", "\nMot doan van.\n\n* * *\na: b\n* * *\n", "\n\n* * *\n\n* * *\n", "\n* * *\na: b\n", "\n---\na: b\n---\n"],
    "H21": ["* * *\n* sữa\n* bánh\n* * *\n", "* * *\na: b\n*nhớ mua sớm*\n* * *\n", "* * *\n* sữa\na: b\n* * *\n", "___\na: b\n* *\n___\n", "* * *\n¦* a\n¦* b\n* * *\n"],
    "H22": [f"* * *\nkho:A\n{x}\n* * *\n" for x in ("10:30 họp nhóm", "https://vi-du.test", "D:¦anh¦cuoi", "D:/anh", "luu y::xem lại", "xem https://vi-du.test", "Hẹn 10:30 nhé", "mailto:a@vi-du.test", "xem D:/anh")],
    "H23": ["    * * *\n    a: b\n    * * *\n", "\t___\n\n\ta: b\n      - c\n\n\t___\nThan\n", "    * * *\nMot cau van.\n    * * *\n", "    * * *\na: b\n"],
    "H24": [FENCED(x) for x in ('mau: "¦¦.pdf$"', 'nguon: ["D:¦¦anh¦¦.cu", "x"]', "kho: D:¦¦anh¦¦_moi", "kho: ¦¦¦¦may-chu¦¦_chung", "loc: ^¦¦d+¦¦.$", "duoi: ^¦¦.$", "ma: `a¦¦.b`", "so: $$ a¦¦_b $$",
        "a: |\n  x¦¦.y\n\n  z¦¦_t", "a: >-\n  x¦¦.y", "- |\n  x¦¦.y", "a: 'x¦¦.y'", 'a: "x¦¦.y', 'a: "x\n  y¦¦.z"', "a: x¦_y", "```\na¦¦.b\n```", "~~~\na¦¦.b\n~~~", "$$\na¦¦_b\n$$", "`a\nb¦¦.c\nd`", "    x = a¦¦_b", "a: .*¦¦.pdf", "- D:¦¦_x",
        "duoi: ¦¦.docx$", "duoi: ¦¦.PDF$", "cuoi: ¦¦)$", "loc: ¦¦d+¦¦. 5 $", "a: '¦¦- 5 $'", "a: ^¦¦- 5 $", "a: D:¦¦_x 5 $", "a: .+¦¦- 5 US$", "a: ¦¦- USDT$", "a: ¦¦- us$")],
    "H25": ['    re.sub("¦¦.", "")\n', "    ¦¦[ x^2 ¦¦]\n", "    find . -name ¦¦*.jpg\n", "    4¦¦. bước bốn\n    x = a¦¦_b\n", "    a¦¦.b\n", "    f¦¦(x¦¦)\n", "    ls -la ¦¦*\n", "    1¦¦. a\n\n    `b`\n", "    ¦¦[ x + y ¦¦]\n", "    D:¦¦_moi\n", "    * * *\n    a¦¦_b: c\n    * * *\n"],
}
BITS = [d(x) for x in ("", "·", "* * *", "___", "     * * *", "\t***", "---", "...", "a: b··", "kho:Gò", "10:30 họp", "D:¦¦anh¦¦_x", "k: D:¦¦_x", "- x¦¦_y", "¦- c", "¦* c", "* c", "¦¦* c¦¦-d", "  - ten: a¦¦.b", "a:", "a: |", "  sau¦¦_hon", 'q: "¦¦.x"', 'q: "mo ¦¦.', "it's ¦¦!",
        "gio¦¦_mo: 7", "loc: ^¦¦d¦¦.", "    4¦¦. rau", "    x = a¦¦_b", "    ¦¦- goi", "```", "~~~", "- ```", "> ~~~", "$$", "`a¦¦.b`", "`mo ¦¦.", "¦¦` x", "Van thuong.", "Gia ¦¦(x¦¦)", "¦¦¦* ¦¦* ¦¦*", "¦¦-¦¦-¦¦-", "1¦¦. mot", "¦¦[ x ¦¦]", "nhom:¦¦[a¦¦]", "gia: 5¦¦-10 US$", "duoi: ¦¦.PDF$")]


def rare_tests():
    for codes, label, src, want, kinds in RARE:
        heals(codes, f"{label} {src!r}", d(src), d(want), kinds)
    for code, notes in RARE_OK.items():
        for text in notes:
            same(code, repr(text), d(text))
    for key, limit in ((FM, 70), (ESC, 70), ("both", 100)):
        check("H26", "other", f"{key} fits {limit} characters in both languages", all(0 < len(s) <= limit for s in mr.MSG[key]))
    rng, broken = random.Random(26), []
    for _ in range(20000):
        note = rng.choice(["", "", "\ufeff"]) + rng.choice(["\n", "\r\n"]).join(rng.choice(BITS) for _ in range(rng.randint(1, 9)))
        out, kinds = mr.repair_text(note)
        if bool(kinds) != (out != note) or mr.repair_text(out) != (out, []):
            broken.append(note)
    check("H8 H14", "other", f"20000 random notes: listed only when changed, second repair is a no-op {broken[:2]!r}", not broken)


def long_run_tests():
    run, slow = "\\" * 20000, []
    places = {"body": ("Chu {}\n", ESC), "name": ("---\ngio{}mo: 7\n---\n", ESC), "value": ("---\nten: a {}\n---\n", ESC), "indented": ("Mo\n\n    chu {}\n", ESC), "kind 1 value": ("---\nten: a {}\n---\n\nThan\n", FM)}
    for place, (frame, kind) in places.items():
        for tail, clean in (("_ b", "_ b"), ("- b", "- b"), ("` b", "` b"), ("b", run + "b"), ("", run)):
            clean = run + tail if (place, tail) == ("indented", "` b") else clean  # H25: a backtick there means code
            want, began = frame.format(clean), time.perf_counter()
            src = frame.format(run + tail).replace("---\n", "***\n") if kind == FM else frame.format(run + tail)
            got = mr.repair_text(src)
            slow.append(time.perf_counter() - began)
            check("H27 H5", "other", f"20000 backslashes in {place} before {tail!r}: {slow[-1]:.2f}s", slow[-1] < 1 and got == (want, [FM] * (kind == FM) + [ESC] * (clean == tail != "")))
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        hooks, _ = make_brain(tmp, {"dai.md": f"Chu {run}_\n"})
        for work in (mr.scan, mr.repair):
            began = time.perf_counter()
            check("H27", "other", f"{work.__name__} of such a note stays under a second", work(hooks)[1].get("items" if work is mr.scan else "da_sua") and time.perf_counter() - began < 1)
    print(f"slowest long run: {max(slow):.3f}s")


K1S, K1W = d("* * *\n\nloai: wiki··\n\n* * *\n\nThan\n"), "---\nloai: wiki\n---\n\nThan\n"
K2S, K2W = d("Buoc 1¦¦. xong\n"), "Buoc 1. xong\n"
BOTH, BOTHW = d("___\n\nthe:··\n¦¦- a··\n\n___\n\nGia ¦¦(tam¦¦)\n"), "---\nthe:\n- a\n---\n\nGia (tam)\n"


def make_brain(tmp, files, name="brain"):
    top = Path(tmp, "docs").resolve()
    Path(tmp, "state").mkdir(exist_ok=True)
    for rel, data in files.items():
        target = top / name / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))

    def resolve(doc):
        real = (top / doc).resolve()
        if top not in real.parents:
            raise PermissionError(doc)
        return real

    return mr.Hooks(lambda n: top / n, resolve, lambda f: f.relative_to(top).as_posix(), Path(tmp, "state")), top / name


def snapshot(root): return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def brain_tests():
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        hooks, root = make_brain(tmp, {"ok.md": "# Lanh\n", "fm.md": K1S, "esc.md": K2S, "both.md": BOTH, "sub/deep/n.MD": K2S, ".obsidian/x.md": K2S,
                                       "node_modules/p/readme.md": K2S, "__pycache__/c.md": K2S, "latin.md": b"caf\xe9 1\\\\.\n", "anh.png": b"\\\\."})
        before = snapshot(root)
        status, got = mr.scan(hooks)
        items = {i["path"]: i for i in got["items"]}
        hurt = ["brain/both.md", "brain/esc.md", "brain/fm.md", "brain/sub/deep/n.MD"]
        both, second = items.get("brain/both.md", {}), lambda native, english: english
        check("H1", "other", "scan lists exactly the damaged notes", status == 200 and sorted(items) == hurt and got["cham_nguong"] is False)
        check("H1", "other", "both kinds in contract order, both explained", both.get("van_de") == [FM, ESC] and both.get("name") == "both.md" and both.get("mo_ta") == mr.MSG["both"][0])
        check("L2 H1", "other", "the caller's pick chooses every sentence", mr.scan(hooks, force=True, pick=second)[1]["items"][0]["mo_ta"] == mr.MSG["both"][1] and mr.repair(hooks, paths="{", pick=second) == (400, {"error": mr.MSG["bad_paths"][1]}) and mr.scan(hooks, "x", pick=lambda *pair: "|".join(pair))[1]["error"] == "|".join(mr.MSG["no_brain"]))
        check("H17 H18", "other", "scan changes no byte of any note", snapshot(root) == before)
        check("H11", "other", "hidden, machine and wrong-encoding files are skipped", not any(x in p for p in items for x in (".obsidian", "node_modules", "__pycache__", "latin")))
        book_file = Path(tmp, "state", mr.BOOK)
        entry = json.loads(book_file.read_text("utf-8")).get(str(root.resolve()), {})
        check("H10", "other", "damaged brain is not remembered as clean", entry.get("sach") is False and isinstance(entry.get("ts"), float) and "bo_qua" not in mr.scan(hooks)[1])
        status, fixed = mr.repair(hooks)
        after = snapshot(root)
        check("H9 H8", "other", "repair all heals every listed note", status == 200 and fixed["ok"] is True and fixed["loi"] == [] and after["both.md"] == BOTHW.encode() and after["fm.md"] == K1W.encode() and {x["path"]: x["van_de"] for x in fixed["da_sua"]} == {p: i["van_de"] for p, i in items.items()})
        check("H11 H18", "other", "skipped and healthy files keep every byte", all(after[k] == before[k] for k in before if "brain/" + k not in hurt))
        check("H8 H14", "other", "second repair changes nothing and the scan is empty", mr.repair(hooks)[1]["da_sua"] == [] and snapshot(root) == after and mr.scan(hooks)[1] == {"items": [], "cham_nguong": False})
        (root / "moi.md").write_bytes(K2S.encode())
        check("H10", "other", "example 6: clean brain answers from the book", mr.scan(hooks)[1] == {"items": [], "cham_nguong": False, "bo_qua": "da-soi-sach"})
        hooks2, _ = make_brain(tmp, {"x.md": K2S}, "khac")
        check("H19", "other", "another brain is still scanned", [i["path"] for i in mr.scan(hooks2, "khac")[1]["items"]] == ["khac/x.md"] and mr.scan(hooks)[1].get("bo_qua") == "da-soi-sach")
        check("H10", "other", "force scans again", [i["name"] for i in mr.scan(hooks, force=True)[1]["items"]] == ["moi.md"])
        book_file.write_text("{hong", encoding="utf-8")
        check("H10", "other", "broken book means not scanned yet", "bo_qua" not in mr.scan(hooks)[1])
        book_file.write_text(json.dumps({"/cu": {"sach": True, "ts": 1.5}, str(root.resolve()): {"sach": True, "ts": 1700000000.25}}), encoding="utf-8")
        check("H10", "other", "book from the old app is honoured and its other brains kept", mr.scan(hooks)[1].get("bo_qua") and mr.scan(hooks2, "khac")[0] == 200 and json.loads(book_file.read_text("utf-8"))["/cu"] == {"sach": True, "ts": 1.5})
        nowhere = hooks._replace(state_dir=book_file)  # a file as state folder: no book can be read or written
        check("H10", "other", "unwritable book: scan still works, nothing remembered", mr.scan(nowhere)[1]["items"] and "bo_qua" not in mr.scan(nowhere)[1])
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        hooks, root = make_brain(tmp, {f"n{i}.md": K2S for i in range(5)} | {"lanh.md": "ok\n", "a.txt": K2S})

        def locked(path, data):
            if path.name == "n1.md":
                raise PermissionError("locked")
            mr.atomic_write(path, data)

        got = mr.repair(hooks._replace(write_file=locked), paths=json.dumps(["brain/n0.md", "brain/n1.md"]))[1]
        snap = snapshot(root)
        check("H9", "other", "example 7: two chosen, one locked, three untouched", [x["path"] for x in got["da_sua"]] == ["brain/n0.md"] and snap["n0.md"] == K2W.encode() and [(x["path"], x["name"], x["loi"]) for x in got["loi"]] == [("brain/n1.md", "n1.md", mr.MSG["io"][0])] and all(snap[f"n{i}.md"] == K2S.encode() for i in (1, 2, 3, 4)))
        make_brain(tmp, {"x.md": K2S}, "khac")  # a real, damaged note of another brain
        wild = ["../ngoai.md", "brain/a.txt", "brain/khong-co.md", "brain/lanh.md", "khac/x.md"]
        got = mr.repair(hooks, paths=json.dumps(wild))[1]
        check("H9", "other", "out-of-scope, non-note and missing paths refused; a healthy one skipped", got["da_sua"] == [] and snapshot(root) == snap and [x["path"] for x in got["loi"]] == [w for w in wild if w != "brain/lanh.md"] and (root.parent / "khac/x.md").read_bytes() == K2S.encode())
        check("H9", "other", "unreadable list gives 400 with error", all(mr.repair(hooks, paths=p)[0] == 400 and mr.repair(hooks, paths=p)[1].get("error") for p in ("{hong", '"chu"', "[1]", "{}")))
        check("H9", "other", "unknown brain gives 400 with error", mr.scan(hooks, "khong-co")[0] == 400 and "error" in mr.repair(hooks, "khong-co")[1])
        mr.MAX_ITEMS = 3
        got = mr.scan(hooks)[1]
        mr.MAX_ITEMS = 500
        check("H11", "other", "too many damaged notes: stop and say so", len(got["items"]) == 3 and got["cham_nguong"] is True)
        check("H11 H9", "other", "repair all goes past the cap", len(mr.repair(hooks)[1]["da_sua"]) == 4 and mr.scan(hooks)[1]["items"] == [])
        make_brain(tmp, {"nang.md": K2S * 50, "sai.md": b"\xff\xfe 1\\\\.\n", "khoa.md": K2S})
        mr.MAX_BYTES = 100
        seen = [i["name"] for i in mr.scan(hooks, force=True)[1]["items"]]
        got = mr.repair(hooks, paths=json.dumps(["brain/nang.md", "brain/sai.md"]))[1]
        check("H1 H9", "other", "heavy and wrong-encoding files: skipped by scan, reason given when chosen", seen == ["khoa.md"] and got["da_sua"] == [] and [x["loi"] for x in got["loi"]] == [mr.MSG["heavy"][0], mr.MSG["encoding"][0]])
        real_replace, os.replace = os.replace, lambda *a: (_ for _ in ()).throw(OSError("disk"))
        got = mr.repair(hooks, paths='["brain/khoa.md"]')[1]
        os.replace = real_replace
        check("H9 H18", "other", "failed write keeps the old file, leaves no temp file", [x["loi"] for x in got["loi"]] == [mr.MSG["io"][0]] and (root / "khoa.md").read_bytes() == K2S.encode() and not list(root.glob("*.tmp")))
        got = mr.repair(hooks)[1]
        mr.MAX_BYTES = 8 * 1024 * 1024
        check("H9", "other", "repair all skips quietly what a scan skips", [x["name"] for x in got["da_sua"]] == ["khoa.md"] and got["loi"] == [])
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        win = lambda text: b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8")
        files = {"lanh.md": win(d("# Tieu de··\n\nDoan `a¦¦.b`··\n\t\n- muc\n")), "k1.md": win(K1S), "k2.md": win(d("Dong 1¦¦.··\n\nHet··\n"))}
        hooks, root = make_brain(tmp, files)
        names = [i["name"] for i in mr.scan(hooks)[1]["items"]]
        mr.repair(hooks)
        snap = snapshot(root)
        check("H18 N2", "other", "Windows line ends, BOM and trailing spaces survive on disk", names == ["k1.md", "k2.md"] and snap["lanh.md"] == files["lanh.md"] and snap["k1.md"] == win(K1W) and snap["k2.md"] == win(d("Dong 1.··\n\nHet··\n")))


def router_test():
    try:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
    except Exception as exc:
        return print(f"NOT RUN: routes over HTTP ({type(exc).__name__}: {exc})")
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        hooks, _ = make_brain(tmp, {"esc.md": K2S})
        app = FastAPI()
        app.include_router(mr.make_router(hooks))
        web = TestClient(app)
        got, bad = web.get("/files/md-hong", params={"force": "1"}).json(), web.post("/files/md-hong/sua", data={"paths": "{hong"})
        fine = web.post("/files/md-hong/sua", data={"paths": "[]"}).json()
        check("H1 H9", "other", "HTTP routes keep the contract", got["items"][0]["path"] == "brain/esc.md" and bad.status_code == 400 and "error" in bad.json() and fine["ok"] is True and fine["da_sua"][0]["van_de"] == [ESC])


def source_tests():
    for path in (__file__, mr.__file__):  # L1 holds for all code here; L2 for the module the app loads (read last)
        nodes = list(ast.walk(ast.parse(Path(path).read_text("utf-8"))))
        words = {w for n in nodes if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.arg, ast.Name)) for w in (getattr(n, "name", "") or getattr(n, "arg", "") or n.id).lower().split("_")}
        check("L1", "other", f"no name in {Path(path).name} holds a Vietnamese word", words and not words & {"sua", "sach", "loi", "moi", "ghi", "xoa", "tao", "hong", "soi", "chua", "nao", "kieu", "khoa"})
    check("L2", "other", "the code names no language: no lang or locale name, no language code", not words & {"lang", "language", "locale"} and not {n.value for n in nodes if isinstance(n, ast.Constant)} & {"vi", "en"})


if __name__ == "__main__":
    text_tests()
    brain_tests()
    router_test()
    source_tests()
    rare_tests()
    long_run_tests()
    failed = [r for r in RESULTS if not r[3]]
    print(*(f"FAIL [{r[0]}] {r[2]}\n" for r in failed), sep="", end="")
    count = {c: sum(1 for r in RESULTS if c in r[0].split()) for c in [f"H{i}" for i in range(1, 28)] + ["N2", "L1", "L2", "L3"]}
    for group in ("damaged", "healthy", "other"):
        rows = [r for r in RESULTS if r[1] == group]
        print(f"{group}: {sum(r[3] for r in rows)}/{len(rows)} passed")
    print("cases per code:", " ".join(f"{c}={n}" for c, n in count.items()), "\ncodes without a case:", [c for c, n in count.items() if not n] or "none")
    sys.exit(1 if failed or not all(count.values()) else 0)
