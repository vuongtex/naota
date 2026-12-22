"""`naota_edit_file`: which places may be edited, and what exactly is written there.

Run: python tests/run.py edit_file_safe_match

One rule runs through every case: a refused edit costs the model one retry, a wrong edit costs the
user's file. A passage matches verbatim, or as the same text apart from layout and typography.

Notation in the tables: \u21e5 is a tab, \u2423 a space worth noticing. The rest is written as is.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
from pathlib import Path
from tempfile import mkdtemp
import os
import random
import re
import time

os.environ.setdefault('NAOTA_STATE_DIR', mkdtemp(prefix='naota-edit-'))

import coding_files  # noqa: E402

replace = coding_files.thay_the
edit_on_disk = coding_files.sua_file
failures = []


def check(name, cond, detail=''):
    if cond:
        print(f'ok   {name}')
        return
    print(f'FAIL {name} {str(detail)[:600]}')
    failures.append(name)


def seen(text):
    return text.replace('\u21e5', '\t').replace('\u2423', ' ')


def edits(name, old, file, new, kind, expected, every=False):
    """The edit goes through with this outcome kind and this result."""
    old, file, new, expected = map(seen, (old, file, new, expected))
    res = replace(file, old, new, every)
    check(name, res['ok'] and (res['chien_luoc'], res['content']) == (kind, expected), res)
    return res


def refuses(name, old, file, new='x', *says, every=False):
    """The edit is refused and the message holds every fragment of `says`."""
    res = replace(seen(file), seen(old), seen(new), every)
    said = res.get('loi', '')
    check(name, not res['ok'] and all(part in said for part in says), res)
    return said


def unchanged(name, old, file, new, every=False):
    res = replace(file, old, new, every)
    same = res['ok'] and res['khong_doi'] and res['content'] == file
    check(name, same and res['so_cho'] == 0 and res['chien_luoc'] == '', res)


# ----- the cases of the specification, by number -----

edits('1 verbatim', 'return 2', '\n    return 2', 'return 3', 'exact', '\n    return 3')
res = edits('2 verbatim inside a number', 'return 1', 'return 10', 'return 2', 'exact', 'return 20')
check('2 reports the cut number', res['giua_tu'] == ['10'], res)
refuses('3 blank against a digit', 'return 1 ', 'return 10', 'return 2 ')
edits('4 blank against the line end', 'return 1 ', 'return 1', 'return 2', 'layout', 'return 2')
start_end = 'start()\nxoa_het()\nend()'
refuses('5 a hidden line', 'start()\n\nend()', start_end, 'start()\nfoo()\nend()', 'L2: xoa_het()')
refuses(
    '6 a missing word',
    'if not user.is_admin:\n    allow(user)',
    'if user.is_admin:\n    allow(user)',
    'if not user.is_admin:\n    deny(user)',
    "'not'",
    'L1: if user.is_admin:',
)
refuses('7 notx is not not x', 'notx', 'not x', 'y')
refuses('8 a blank against none', 'f(a, b)', 'f(a,b)', 'f(a, c)', 'khoảng trắng')
edits(
    '9 more blanks', 'goi(a, b)', 'if ok:\n    goi(a,   b)', 'goi(a, c)', 'layout',
    'if ok:\n    goi(a, c)',
)
edits(
    '10 indentation follows the file',
    'def a():\n  x = 1\n  return x',
    'def a():\n    x = 1\n    return x',
    'def a():\n  x = 5\n  return x',
    'layout',
    'def a():\n    x = 5\n    return x',
)
near = ('def f():\n    a = 1\n    b = 22\n    c = 3', 'def f():\n    a = 1\n    b = 2\n    c = 3')
refuses('11 one other number', *near, 'x', "'22'", "'2'")
refuses('11 also with replace_all', *near, 'x', every=True)
refuses('12 count of blank lines', 'a\n\nb', 'a\n\n\nb', 'a\nb')
edits('13 blanks on a blank line', 'a\n\nb', 'a\n␣␣\nb', 'a\nc', 'layout', 'a\nc')
refuses('14 blanks in a literal', 's = "a b"', 's = "a  b"', 's = "c"', 'chuỗi')
edits('15 blanks around it', 's  = "a  b"', 's = "a  b"', 's = "c"', 'layout', 's = "c"')
edits(
    '16 curly quotes', 'print(\u201cxin chào\u201d)', 'print("xin chào")', 'print("chào")',
    'typography', 'print("chào")',
)
edits(
    '17 curly quotes stay out of code', 'print(\u201ca\u201d)', 'print("a")',
    'print(\u201cb\u201d)', 'typography', 'print("b")',
)
refuses('18 a literal border moves', "'it's'", "'it\u2019s'", "'its'")
edits('19 dash', 'giá - rẻ', 'giá \u2013 rẻ', 'giá tốt', 'typography', 'giá tốt')
edits('20 ellipsis', 'chờ...', 'chờ\u2026', 'xong', 'typography', 'xong')
edits('21 no-break space', 'a b', 'a\u00a0b', 'c d', 'typography', 'c d')
refuses('22 other nesting', 'if a:\n  b()\nc()', 'if a:\n    b()\n    c()', 'x', 'thụt lề', 'L3:')
edits(
    '23 a new level in step',
    'def f(self):\n  return 1',
    'class A:\n    def f(self):\n        return 1',
    'def f(self):\n  if x:\n    return 2\n  return 1',
    'layout',
    'class A:\n    def f(self):\n        if x:\n            return 2\n        return 1',
)
edits(
    '24 tabs are kept', '    x = 1\n    y = 2', '⇥x = 1\n⇥y = 2', '    x = 3\n    y = 4', 'layout',
    '⇥x = 3\n⇥y = 4',
)
refuses('25 one level against two', '  x = 1\n  y = 2', '⇥x = 1\n    y = 2')
refuses('26 a level with two answers', '  x  = 1', '    x = 1', '  if a:\n    x = 1', 'dòng 2')
edits(
    '27 deeper than the first line', 'if  a:', '    if a:', 'if a:\n    b()', 'layout',
    '    if a:\n        b()',
)
two = 'x = 1\ny = 2'
edits('28 escaped old', r'x = 1\ny = 2', two, 'x = 1\ny = 3', 'escaped_breaks', 'x = 1\ny = 3')
edits('29 escaped both', r'x = 1\ny = 2', two, r'x = 1\ny = 3', 'escaped_breaks', 'x = 1\ny = 3')
refuses('30 ambiguous new', r'x = 1\ny = 2', two, 'x = 1\nprint("a\\n")', 'xuống dòng thật')
refuses(
    '31 escape in a literal', r'x = 1\nprint("a\n")', 'x = 1\nprint("a\\n")', 'x = 2',
    'xuống dòng thật',
)
edits('32 verbatim escape', r'print("a\n")', r'print("a\n")', r'print("b\n")', 'exact',
      r'print("b\n")')
twice = 'x = 1\ny\nx = 1'
refuses('33 two places', 'x = 1', twice, 'x = 2', '2 chỗ', 'L1:', 'L3:', 'replace_all=true')
res = edits('34 replace_all', 'x = 1', twice, 'x = 2', 'exact', 'x = 2\ny\nx = 2', every=True)
check('34 counts both', res['so_cho'] == 2)
refuses('35 overlapping places', '}\n}', '}\n}\n}', '}', '2 chỗ')
edits('35 replace_all from the top', '}\n}', '}\n}\n}', '}', 'exact', '}\n}', every=True)
res = edits(
    '36 loose replace_all', 'goi(a, b)', 'goi(a,  b)\n    goi(a,   b)', 'goi(c)', 'layout',
    'goi(c)\n    goi(c)', every=True,
)
check('36 counts both', res['so_cho'] == 2)
unchanged('37 anchor sent again', 'def a():', 'def a():\n    pass', 'def a():\n    pass')
refuses(
    '38 short new text already there', 'return y', 'def f():\n    return x', 'return x',
    'Không tìm thấy', 'dòng 2',
)
refuses('39 a brace proves nothing', 'khong co', 'if a {\n}', '}')
old40 = '    b = 2\n    c = 3'
new40 = '    b = tinh_tong(a, 2)\n    c = tinh_hieu(b, 3)'
refuses('40 new text elsewhere proves nothing', old40, f'def f():\n{new40}\n', new40, 'dòng 2')
refuses('41 present twice', old40, f'{new40}\n\n{new40}\n', new40)
refuses('42 a deletion sent again', 'dong nay da xoa', 'a\nb\n', '')
seven = 'def a():\n    x = 1\n    return x\n\ndef b():\n    x = 1\n    return 2\n'
nine = seven.replace('return 2', 'return 9')
edits('43 line numbers', '7|    return 2', seven, '7|    return 9', 'line_numbers', nine)
edits(
    '44 the number chooses', '6|    x = 1', seven, '6|    x = 2', 'line_numbers',
    'def a():\n    x = 1\n    return x\n\ndef b():\n    x = 2\n    return 2\n',
)
refuses('45 the wrong number', '3|    return 2', seven, '3|    return 9', 'L7:')
edits('46 data rows', '1|An', '1|An\n2|Bình', '1|Anh', 'exact', '1|Anh\n2|Bình')
refuses('47 numbers on some lines', '7|    return 2', seven, '7|    a = 1\n    return 9')
edits('48 numbers only in old', '7|    return 2', seven, '    return 9', 'line_numbers', nine)
edits('49 mixed line ends', 'b', 'a\r\nb\nc\r\n', 'x\ny', 'exact', 'a\r\nx\ny\nc\r\n')
edits('51 no final line end', 'b\n', 'a\nb', 'c\n', 'layout', 'a\nc')
edits('52 a line removed', '  b  = 1\n', 'a\n    b = 1\nc', '', 'layout', 'a\nc')
for blank in ('  ', '', None):
    refuses(f'53 empty {blank!r}', blank or '', 'a', 'x', 'old_string rỗng')
refuses('54 equal', 'return 2', 'return 2', 'return 2', 'giống hệt nhau')
refuses('55 letter case', 'Return 2', 'return 2', 'x', 'L1: return 2')
refuses('56 composed accents', 'chào', 'cha\u0300o', 'x', 'Unicode')
refuses('57 cut on the right', 'x  = a', 'x = a-b', 'x = c')
refuses('58 an extra line', 'a = 1\nc = 3', 'a = 1\nb = 2\nc = 3', 'x', 'thêm dòng L2')
lines59 = 'a\nb\n    return x\n\n    return 2'
refuses('59 near lines', 'return 99', lines59, 'return 3', 'L3:', 'L5:')
refuses('61 part of a line, several lines', 'goi(a, b)', 'x = [goi(a,  b)]', 'goi(c)\ngoi(d)')

# ----- literals -----

refuses('f-string prefix', "p(f'a b')", "p(f'a  b')")
refuses('tab in a literal', '"a b"', '"a⇥b"')
edits('apostrophe opens nothing', "don't  go  now", "don't go now", 'ok', 'layout', 'ok')
refuses('open quote', "it is ' a b", "it is ' a  b")
doc = 'def f():\n    """Mot\n      hai  ba\n    """\n    x  = 1\n'
refuses('docstring opened in the passage', '"""Mot\n    hai  ba', doc)
refuses('docstring opened earlier', '        hai  ba\n    """', doc)
refuses('blanks inside it', '      hai ba', doc)
edits('code after the docstring', '    x = 1', doc, '    x = 2', 'layout',
      doc.replace('x  = 1', 'x = 2'))
edits('markdown fence', '```py  title', '```py title', '```js', 'layout', '```js')

# ----- typography and extent -----

edits('dash for two hyphens', 'a \u2014 b', 'a -- b', 'c \u2014 d', 'typography', 'c -- d')
edits('dash for one hyphen', 'a \u2014 b', 'a - b', 'c \u2014 d', 'typography', 'c - d')
refuses('one hyphen is not two', 'a  - b', 'a -- b')
edits('a special only in new stays', 'a  b', 'a b', 'a \u2026 b', 'layout', 'a \u2026 b')
edits('a special the file has stays', '\u201ca\u201d  b', '\u201ca\u201d b', '\u201cc\u201d',
      'layout', '\u201cc\u201d')
refuses('zero width character', 'ab  c', 'a\u200bb c')
refuses('attribute selector', '.a.b  {', '.a .b {')
refuses('colon needs a blank after it', 'a  b', 'a b:c')
edits('colon at the end', 'if  b', 'if b:', 'if c', 'layout', 'if c:')
refuses('form feed is not a line end', 'a\nb', 'a\x0cb')

# ----- special input -----

refuses('\\d is not a line break', r'x\ny\d', 'x\ny\\d')
refuses('one quote escaped, one not', r'a \"b"\nc', 'a "b"\nc')
edits('escaped quotes', r'a(\"b\")\nc', 'a("b")\nc', r'a(\"d\")\nc', 'escaped_breaks', 'a("d")\nc')
edits('escaped windows breaks', r'x\r\ny', 'x\r\ny', r'x\r\nz', 'escaped_breaks', 'x\r\nz')
rows = 'a = 1\n\nb = 2\n'
edits('numbers across a blank line', '1|a = 1\n\n3|b = 2', rows, '1|a = 3\n2|\n3|b = 4',
      'line_numbers', 'a = 3\n\nb = 4\n')
refuses(
    'numbers, other nesting', '1|if a:\n2|  b\n3|c', 'if a:\n    b\n    c', 'x', 'thụt lề', 'L3:'
)
refuses('numbers that jump', '1|a = 1\n\n4|b = 2', rows)
edits('numbers with replace_all', '2|x', 'x\nx\n', '2|y', 'line_numbers', 'y\ny\n', every=True)

# ----- a verbatim place that starts after the indentation of its line -----

yaml = 'env:\n      A: 1\n'
edits('new neighbour lines', 'A: 1', yaml, 'A: 1\nB: 2', 'layout', 'env:\n      A: 1\n      B: 2\n')
unchanged('the same sent again', 'A: 1', 'env:\n      A: 1\n      B: 2\n', 'A: 1\nB: 2')
edits('lines indented as in the file', 'A: 1', yaml, 'A: 1\n      B: 2', 'exact',
      'env:\n      A: 1\n      B: 2\n')
body = 'def f():\n    x = 1\n'
edits('a block opened around it', 'x = 1', body, 'if a:\n    x = 1\ny = 2', 'layout',
      'def f():\n    if a:\n        x = 1\n    y = 2\n')
edits('a block with full indentation', 'x = 1', body, 'if a:\n        x = 1', 'exact',
      'def f():\n    if a:\n        x = 1\n')
says = 'đầu dòng'
refuses('a new function after a blank line', 'x = 1', body, 'x = 1\n\ndef g():\n    y', says)
refuses('a line further out', 'x = 1', 'if a:\n        x = 1\n', 'x = 1\n    y = 2', says)
refuses('partly typed indentation', '  x = 1', body, '  if a:\n   x = 1')
pair = 'def f():\n    x = 1\n    y = 2\n'
edits('only the first line lacks it', 'x = 1\n    y = 2', pair, 'x = 3\n    z = 2', 'exact',
      'def f():\n    x = 3\n    z = 2\n')
refuses('and new goes further out', 'x = 1\n    y = 2', pair, 'x = 3\nz = 2', says)
template = 's = `\n  a b c\n`'
edits('inside a template, one line', 'b', template, 'd  e', 'exact', template.replace('b', 'd  e'))
edits('middle of a line, several lines', '[1]', '  a = [1]', '[\n2]', 'exact', '  a = [\n2]')

# ----- curly quotes in new text -----

curly3 = '\u201c\u201c\u201cdoc\u201d\u201d\u201d'
edits('curly triple quotes', curly3, '    """doc"""', curly3.replace('doc', 'moi'), 'typography',
      '    """moi"""')
edits('curly triple quotes over lines', curly3.replace('doc', 'a\nb') + '\nc', '"""a\nb"""\nc', 'd',
      'typography', 'd')
edits('curly quotes inside a string stay', 'p(\u201ca\u201d)', 'p("a")', 'p("b \u201cc\u201d")',
      'typography', 'p("b \u201cc\u201d")')
nested = 'p(\u201cb \u201cc\u201d d\u201d)'
refuses('curly inside curly', 'p(\u201ca\u201d)', 'p("a")', nested, 'nháy')
long_next = 'def f():\ns = 0\nxin_chao_moi_nguoi_ca_nha()\n'
refuses('a blank line too many', 's = 0\n\n', long_next, 'x', 'L2: s = 0', 'dòng trống')

# ----- several places are told apart by the block they are in -----

said = refuses('places with their blocks', 'x = 1', seven, 'x = 2', '2 chỗ')
check('names both functions', 'L1: def a():' in said and 'L5: def b():' in said, said)
refuses('many places', 'z', 'z\n' * 30, 'x', '30 chỗ', '22 chỗ nữa')

# ----- line ends, no-change, purity -----

edits('old in LF, file in CRLF', 'a\nb', 'a\r\nb\r\nc', 'x\ny', 'exact', 'x\r\ny\r\nc')
edits('last line takes the break above', 'b', 'a\r\nb', 'x\ny', 'exact', 'a\r\nx\r\ny')
edits('loose match in CRLF', 'a  = 1\nb = 2', 'a = 1\r\nb = 2\r\n', 'c\nd\n', 'layout',
      'c\r\nd\r\n')
edits('last line removed, no final break', 'b  = 1\n', 'a\nb = 1', '', 'layout', 'a')
edits('line emptied, not removed', 'b  = 1', 'a\nb = 1\nc', '', 'layout', 'a\n\nc')
refuses('replace_all is all or nothing', '  a\n  b', '    a\n    b\n\n    a\n   b', 'x', every=True)
edits('verbatim hides loose places', 'a b', 'a b\na  b', 'c', 'exact', 'c\na  b', every=True)
res = replace('abc ab1 1.5 abc xabx', 'ab', 'z', True)
check('at most three cut words', res['giua_tu'] == ['abc', 'ab1', 'xabx'], res)
check('a decimal is one number', replace('x = 1.5', 'x = 1', 'x = 2')['giua_tu'] == ['1.5'])
check('None is an empty text', replace('ab', 'a', None)['content'] == 'b')
check('None content does not raise', not replace(None, 'a', 'b')['ok'])
check('a very odd text does not raise', not replace('\ud800\n\\', '\\\ud801', '\x00')['ok'])
find = coding_files.tim_khop
check('tim_khop verbatim', find('a\r\nb a', 'a') == ([(0, 1), (5, 6)], 'exact'))
check('tim_khop offsets are raw', find('a\r\nb  c\r\n', 'b c') == ([(3, 7)], 'layout'))
check('tim_khop nowhere', find('a', 'b') == ([], '') and find('a', '') == ([], ''))
check('no guessing kinds left', not hasattr(coding_files, 'TUONG_TU'))

# ----- diff -----

long_before = ''.join(f'dong {n}\n' for n in range(200))
long_after = long_before.replace('dong 150\n', 'moi\n')
diff = coding_files.diff_ngan(long_before, long_after, 'a.txt')
check('diff keeps real line numbers', '@@ -149,5 +149,5 @@\n' in diff, diff)
check('diff headers', diff.startswith('--- a/a.txt\n+++ b/a.txt\n'))
diff = coding_files.diff_ngan('a', 'b', 'f')
check('each diff line on its own line', diff.endswith('-a\n+b\n'), diff)
check('equal texts give no diff', coding_files.diff_ngan('a\nb', 'a\nb', 'f') == '')
check('a prefix of the other text', '-c' in coding_files.diff_ngan('a\n' * 9 + 'c', 'a\n' * 9, 'f'))
diff = coding_files.diff_ngan('a\n' * 3000, 'b\n' * 3000, 'f')
check('long diff is cut', re.search(r'\n… \[diff dài \d+,\d{3} ký tự, đã cắt\]$', diff))

# ----- on disk -----

workdir = Path(mkdtemp())
target = workdir / 'a.txt'
target.write_bytes(b'\xef\xbb\xbfa\r\nb')
report = edit_on_disk(target, '\ufeffa', 'z')
check('50 byte order mark', target.read_bytes() == b'\xef\xbb\xbfz\r\nb', report)

target.write_text('return 10\n', encoding='utf-8')
report = edit_on_disk(target, 'return 1', 'return 2')
check('warns about the cut word', report.startswith('Đã sửa') and "'10'" in report, report)
report = edit_on_disk(target, 'return  20', 'return 30')
check('says when it was not verbatim', 'không phải khớp nguyên văn' in report, report)
target.write_text('def a():\n    pass\n', encoding='utf-8')
os.utime(target, (1_000_000, 1_000_000))
report = edit_on_disk(target, 'def a():', 'def a():\n    pass')
check('no change, no write', 'đã có sẵn' in report and target.stat().st_mtime == 1_000_000, report)

# A resend is known from memory of the edit itself, never from new text that merely exists.
answer = 'def {}():\n    return bao(loi="khong thay"), {}\n'
answers = answer.format('a', 404) + '\n' + answer.format('b', 200)
target.write_text(answers, encoding='utf-8')
wanted = '    return bao(loi="khong thay"), 404'
report = edit_on_disk(target, "    return bao(loi='khong thay'), 200", wanted, sid='s5')
check('new text elsewhere is not an applied edit', report.startswith('ERROR') and 'L5:' in report)
for ending in ('\n', '\r\n'):
    target.write_bytes('a\nx  = 1\nb\nc\n'.replace('\n', ending).encode())
    calls = [edit_on_disk(target, 'x = 1', 'x = 1\ny = 1', sid='s6') for _ in range(2)]
    check('resent anchor', calls[0].startswith('Đã sửa') and 'đã có sẵn' in calls[1], calls)
    calls = [edit_on_disk(target, 'b\n', '', sid='s6') for _ in range(2)]
    check('resent deletion', calls[0].startswith('Đã sửa') and 'đã có sẵn' in calls[1], calls)
    other = edit_on_disk(target, 'b\n', '', sid='s7')
    check('another session made no such edit', other.startswith('ERROR'), other)
    with open(target, 'ab') as handle:
        handle.write(b'b\n')
    again = edit_on_disk(target, 'b\n', '', sid='s6')
    check('a new place is edited', again.startswith('Đã sửa'), again)

linked = workdir / 'linked.txt'
target.write_text('return 2\n', encoding='utf-8')
try:
    linked.symlink_to(target)
except OSError:
    print('skip 60 symbolic link (the system refuses to create one)')
else:
    edit_on_disk(linked, 'return 2', 'return 3')
    check('60 the link stays a link', linked.is_symlink() and target.read_text() == 'return 3\n')

target.write_bytes(b'\xff\xfe\x00')
check('not UTF-8', 'không phải file chữ UTF-8' in edit_on_disk(target, 'a', 'b'))
target.write_bytes(b'a' * 5_000_001)
check('too big', 'lớn hơn 5 MB' in edit_on_disk(target, 'a', 'b'))
target.write_text('a b', encoding='utf-8')
report = edit_on_disk(target, 'a', '\ud800')
check('unwritable text leaves the file', 'không ghi được' in report and target.read_text() == 'a b')
check('no temporary file left', not list(workdir.glob('.*tmp')))
for _ in range(2):
    edit_on_disk(target, 'zz', 'y', sid='s9')
edit_on_disk(target, 'a', 'c', sid='s9')
check('a success clears the count', 'Đã hỏng' not in edit_on_disk(target, 'zz', 'y', sid='s9'))

# ----- time: linear in the size of the file. The bound is generous, test machines are busy. -----

line = '    gia_tri_{0} = tinh(a, b) + {0}  # "chu thich" so {0}\n'
big = ''.join(line.format(n) for n in range(80_000))
passage = ''.join(line.format(n) for n in range(70_000, 70_200))
flat = '}\n' * 2_400_000
slow_cases = {
    'loose hit': (big, passage.replace(' = ', '  = ')),
    'near miss': (big, passage.replace('70100', '7010x')),
    'one line near miss': (big, 'gia_tri_70000 = tinh(a, c)'),
    'the same line repeated': (flat, '}\n' * 199 + '{'),
    'one line file': (big.replace('\n', ';'), 'gia_tri_70000  = tinh(a, b) + 70000'),
    'triple quotes everywhere': ('"""a"""\n' * 600_000, '"""a"""\n' * 199 + 'b'),
}
for name, (text, old) in slow_cases.items():
    began = time.perf_counter()
    res = replace(text, old, 'x = 1')
    spent = time.perf_counter() - began
    print(f'     {name}: {spent:.2f}s ok={res["ok"]}')
    check(f'time: {name}', spent < 15, spent)

# ----- random files: one changed token is never edited, changed layout only touches its place -----

rng = random.Random(20261222)
WORDS = 'a b1 foo not gia 10 1 ( ) = == - , .'.split() + ['"x y"', "'k'"]


def random_rows(count):
    rows, depth = [], 0
    for _ in range(count):
        depth = max(0, min(3, depth + rng.choice((-1, 0, 0, 1))))
        words = [rng.choice(WORDS) for _ in range(rng.randint(1, 6))]
        rows.append('' if rng.random() < 0.1 else '    ' * depth + ' '.join(words))
    return rows


def bare(text):
    """The text without anything matching may forgive, blanks in literals aside."""
    return [re.sub(r'[ \t]+', ' ', row).strip() for row in text.split('\n')]


wrong, edited, moved = [], 0, 0
for _ in range(6000):
    rows = random_rows(rng.randint(3, 14))
    text = '\n'.join(rows) + '\n'
    first = rng.randrange(len(rows))
    picked = rows[first : first + rng.randint(1, 4)]
    while picked and not picked[-1]:
        picked.pop()  # joined, a last blank row would read as the line end of the row above
    if not picked:
        continue

    # One token of old text becomes another one, and the layout changes too.
    index = rng.choice([n for n, row in enumerate(picked) if row.strip()])
    tokens = picked[index].split(' ')
    at = rng.choice([n for n, token in enumerate(tokens) if token])
    tokens[at] = rng.choice([word for word in WORDS if word != tokens[at]])
    changed = [*picked[:index], (' ' * rng.randint(1, 2)).join(tokens), *picked[index + 1 :]]
    old = '\n'.join(changed)
    res = replace(text, old, 'NEW')
    if res['ok'] and old not in text:
        # Allowed only when the changed text happens to stand somewhere else in the file.
        want, have = bare(old), bare(text)
        spans = [have[n : n + len(want)] for n in range(len(have))]
        if want not in spans and not (len(want) == 1 and any(want[0] in row for row in have)):
            wrong.append((text, old, res))

    # Only the layout of old text changes: outside the passage every byte stays.
    ends = [rng.choice(('\n', '\r\n')) for _ in rows]
    mixed = ''.join(row + end for row, end in zip(rows, ends))
    spaced = [re.sub(r'(?<=[\w=]) (?=[=\w(])(?!y")', '  ', row) + ' ' for row in picked]
    old = '\n'.join(spaced)
    res = replace(mixed, old, '\n'.join(picked).replace('foo', 'bar') + '#')
    if res['ok'] and res['chien_luoc'] == 'layout':
        edited += 1
        head = ''.join(row + end for row, end in zip(rows[:first], ends))
        rest = first + len(picked)
        tail = ends[rest - 1] + ''.join(row + end for row, end in zip(rows[rest:], ends[rest:]))
        if not (res['content'].startswith(head) and res['content'].endswith(tail)):
            wrong.append((mixed, old, res))

    # The whole passage moved to other levels, in step: the file keeps its own.
    if len({len(row) - len(row.lstrip()) for row in picked if row}) > 1:
        halved = [re.sub(r'^ +', lambda hit: hit[0][::2], row) for row in picked]
        res = replace(text, '\n'.join(halved), '\n'.join([*halved, '  z']))
        if res['ok'] and not res['khong_doi'] and '\n'.join(halved) not in text:
            moved += 1
            expected = [*rows[:first], *picked, '    z', *rows[first + len(picked) :]]
            if res['content'] != '\n'.join(expected) + '\n':
                wrong.append((text, halved, res))
check('random edits: none in a wrong place', not wrong, wrong[:1])
check('random edits: enough of them went through', edited > 1000 and moved > 300, (edited, moved))

if failures:
    print(f'\nTHẤT BẠI {len(failures)}: {failures}')
    raise SystemExit(1)
print('\nOK - test_edit_file_safe_match: tất cả pass')
