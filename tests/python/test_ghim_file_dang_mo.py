"""Regression: file đang mở trong trình sửa tự trở thành đầu vào của cuộc trò chuyện.

Giống Obsidian/Claudian: bấm vào một file .md thì file đó được ghim lên khung chat, bấm file khác
thì nó thế chỗ. Ghim không giống đính kèm ở hai chỗ mà lần sửa code sau rất dễ làm vỡ:
  1. Chỉ giữ MỘT ghim: vẽ lại là thay thế, không cộng thêm.
  2. Gửi xong, clearAttachments() KHÔNG được dọn ghim. Đính kèm chỉ dùng cho một lượt, còn ghim là
     ngữ cảnh nền suốt cuộc trò chuyện.

Chạy:
    .venv/Scripts/python.exe tests/python/test_ghim_file_dang_mo.py
"""

import re

from _chat_frame import run_case
from _paths import ROOT, SERVER, main_family_source  # noqa: E402,F401  - đưa server/ vào sys.path


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding='utf-8')


CONSOLE = read('dashboard', 'console.js')
STYLE = read('dashboard', 'style.css')
MAIN = main_family_source()
CLAUDE_MD = read('CLAUDE.md')
DOC05 = read('docs', '05-quan-ly-tep-tin.md')
DOC02 = read('docs', '02-tro-chuyen-va-giong-noi.md')

errors = []


def check(name: str, condition: bool) -> None:
    print(f"{'PASS' if condition else 'FAIL'}: {name}")
    if not condition:
        errors.append(name)


def between(text, start, stop):
    """Phần chữ nằm sau `start` lần đầu và trước `stop` lần đầu kế tiếp."""
    return text.split(start, 1)[1].split(stop, 1)[0]


def found(pattern, text, flags=0):
    return re.search(pattern, text, flags) is not None


# === Server: /files/read trả về đường dẫn thật ===
# Phía trình duyệt không tự ghép được: `path` đi theo trần duyệt, còn engine cần đường dẫn của hệ
# thống, và hai thứ này lệch nhau khi trần cao hơn gốc brain.
files_read = between(MAIN, 'def files_read(', '\n@app.')
check("/files/read có thêm khoá 'abs' trong câu trả", found(r'''["']abs["']: str\(target\)''', files_read))


# === Thẻ ghim trên khung chat ===
# Chỉ một ghim, còn nguyên sau khi gửi và sau F5, bấm nút X không mở lại file:
# tests/js/test_chat_composer.js. Khối FILE ĐANG MỞ đứng đầu tin gửi, bong bóng chỉ hiện câu gốc:
# tests/js/test_chat_sending.js (14.1). Dưới đây là đường quay lại trình sửa.
wrong = run_case("""
const opened = [];
let dockTakes = true;
const tab = await openTab({ before(win) {
  win.NaotaOpenNoteAt = (rel, name) => { opened.push(['dock', rel, name]); return dockTakes; };
  win.NaotaEditFile = (rel) => opened.push(['dialog', rel]);
  win.NaotaOpenFiles = (rel) => opened.push(['files', rel]);
} });
tab.win.NaotaPin.set({ abs: 'D:/nao/kho/a.md', rel: 'kho/a.md', name: 'a.md' });
const bar = tab.$('attachBar');
const card = () => bar.querySelector('.dinh-the.pinned');
eq([bar.classList.contains('co-cacmuc'), card().getAttribute('role'), card().getAttribute('tabindex')], [true, 'button', '0']);
assert.ok(card().querySelector('.the-sua').innerHTML.includes('pen-line'));
card().click();
card().dispatchEvent(new Event('keydown', { key: ' ', bubbles: true }));
eq(opened, [['dock', 'kho/a.md', 'a.md'], ['dock', 'kho/a.md', 'a.md']]);
dockTakes = false;
card().click();
delete tab.win.NaotaEditFile;
card().click();
eq(opened.slice(2).filter((one) => one[0] !== 'dock'), [['dialog', 'kho/a.md'], ['files', 'kho/a.md']]);
""")
check('chip ghim mở lại đúng file: trình sửa đính sẵn trước, rồi khung sửa, rồi trang tệp' + wrong, not wrong)


# === console.js: trình sửa nối với ghim ===
open_note = between(CONSOLE, 'async function openNote(', '\n\tfunction ')
# Nhóm 1 là câu trả của server, nhóm 2 là mục trên cây; tên biến lấy theo code.
pin_call = re.search(
    r'window\.NaotaPin\.set\(\{ name: (\w+)\.name \|\| (\w+)\.name \|\| rel, rel, abs: \1\.abs \}\)',
    open_note,
)
check('openNote ghim luôn file vừa mở', pin_call is not None)
check(
    'abs của ghim lấy từ server, không tự ghép đường dẫn',
    pin_call is not None
    and found(r'\b%s = await \w+\.json\(' % pin_call.group(1), open_note)
    and '_vtHome +' not in open_note,
)

# Cửa mở lại của console.js nhận đường dẫn THEO TRẦN DUYỆT, đúng dạng ghim đang giữ. Nếu đi qua
# NaotaOpenNote thì tiền tố trần bị ghép thêm lần nữa, và file mở trượt khi trần cao hơn gốc brain.
head = re.search(r'window\.NaotaOpenNoteAt = function \((\w+), (\w+)\) \{', CONSOLE)
check('console.js có cửa NaotaOpenNoteAt cho chip ghim', head is not None)
open_at = CONSOLE[head.end() :].split('\n\t\t};', 1)[0]
rel_name = head.group(1)  # tham số đường dẫn theo trần, tên gì cũng được
check(
    'màn hình hẹp thì trả false để bên gọi tự xoay xở', 'if (isNarrow()) return false;' in open_at
)
same_file = '_neOpenRel === ' + rel_name
check(
    'file đã mở sẵn thì không nạp lại, giữ phần đang gõ dở',
    same_file in open_at and 'openNote(' + rel_name in open_at.split(same_file, 1)[1],
)
check(
    'mở lại ở trang Trò chuyện thì trình sửa thế chỗ khung chat', '_borrowNoteEditor();' in open_at
)
check('openNote ghi nhớ file đang mở để so sánh', '_neOpenRel = rel' in CONSOLE)
check('đóng trình sửa thì xoá nhớ file đang mở', found(r"""_neOpenRel = (''|"");""", CONSOLE))

check(
    'chuyển brain thì bỏ ghim vì file thuộc brain cũ',
    found(r'_vtCache\.clear\(\);[\s\S]{0,400}?window\.NaotaPin\.clear\(\)', CONSOLE),
)
delete_fn = between(CONSOLE, 'async function _neDeleteCur(', '\n\tfunction ')
deleted = re.match(r'(\w+)', delete_fn).group(1)  # tham số đầu: đường dẫn bị xoá
check(
    'xoá đúng file đang ghim thì bỏ ghim',
    found(r'if \((\w+) && \1\.rel === %s\) window\.NaotaPin\.clear\(\)' % deleted, delete_fn),
)


# === Giao diện và tài liệu ===
check('chip ghim có kiểu riêng, nhìn khác đính kèm', '.dinh-the.pinned {' in STYLE)
check(
    'chip ghim trông bấm được: con trỏ bàn tay, viền nổi khi rê chuột',
    all(
        rule in STYLE
        for rule in (
            '.dinh-the.pinned { cursor: pointer; }',
            '.dinh-the.pinned:hover {',
            '.dinh-the.pinned .the-sua {',
        )
    ),
)
check(
    'system prompt dạy Naota cách xử lý khối FILE ĐANG MỞ',
    '## The open file (the FILE ĐANG MỞ block)' in CLAUDE_MD
    and 'write straight into this file' in CLAUDE_MD,
)
check('tài liệu Quản lý tệp tin có nói về ghim', 'đang mở, bấm vào để sửa tiếp' in DOC05)
check(
    'tài liệu Quản lý tệp tin chỉ cách bấm thẻ để sửa tiếp',
    'Bấm vào thẻ là quay lại sửa file đó' in DOC05,
)
check('tài liệu Trò chuyện nói ghim còn nguyên sau khi gửi', 'không mất sau khi gửi' in DOC02)
check('tài liệu Trò chuyện nói thẻ ghim là đường về trình sửa', 'lối quay lại' in DOC02)


if errors:
    raise SystemExit(f'\nFAIL - test_ghim_file_dang_mo: {len(errors)} lỗi')
print('\nOK - test_ghim_file_dang_mo: tất cả pass')
