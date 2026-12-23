"""Context blocks the dashboard adds on its own must never show where the owner reads.

Run with `python tests/run.py khoi_ngu_canh` (offline).

The bug: in a long chat, the conversation marks bar showed twenty identical lines, each one
starting "[FILE ĐANG MỞ trong trình sửa của Naota: ...", so no message could be told from
another. Only the last line, the message just typed, was readable.

That "only the last one" detail points straight at the cause. While typing, the page builds the
bubble from the clean text and adds the context block only to the copy it SENDS. Reopening an
old chat (F5, or a click in History) builds bubbles from the text the SERVER stored, which
already has the block. The "open file" block is sent again on EVERY turn, so the longer the
chat, the more clutter.

One bug on two layers, and the second is a REPEAT:

1. **Dashboard**: the bubble, the marks bar and the resend / edit buttons, which all read the
   same `dataset.text`.
2. **Server**: the chat title. `title_from_message` had been fixed for exactly this with the
   "File đính kèm" block, but the "FILE ĐANG MỞ" block came later and slipped through another
   way. Pinning is far more common than attaching, because it is resent each turn.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import shutil
import subprocess
import sys

from _chat_frame import run_case  # noqa: E402
import sessions  # noqa: E402

failures = []


def check(name, cond, detail=''):
    note = ('  [' + str(detail) + ']') if detail and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + note)
    if not cond:
        failures.append(name)


# The two blocks the chat adds, as it writes them (shortened from dashboard/chat-blocks.js).
OPEN_FILE_BLOCK = (
    '[FILE ĐANG MỞ trong trình sửa của Naota: /home/user/brain/Wiki/checkout.md\n'
    'Đây là file người dùng ĐANG LÀM VIỆC TRÊN ĐÓ - coi như đầu vào của cuộc trò chuyện '
    'này. Đọc nó trước khi trả lời.]\n\n'
)
ATTACHMENT_BLOCK = (
    '[File đính kèm để ĐỌC (đường dẫn):\n- /home/user/brain/sources/bao-gia.pdf\n'
    'Mặc định: chỉ đọc file rồi trả lời, KHÔNG tự lưu đi đâu.]\n\n'
)
# Built by chat-slash.js when the owner types a "/" command.
SKILL_BLOCK = (
    '[SKILL: viet-bai-trang-chu-igaming\n'
    'Người dùng có nhắc tên skill này trong câu. Dùng nó nếu phù hợp, còn lại cứ làm '
    'đúng yêu cầu bên dưới.]\n\n'
)
AUTO_PROMPT = 'Hãy đọc (các) file trên và phản hồi / tóm tắt nội dung chính.'
OWNER_QUESTION = 'kiểm tra bên webcake xem liệu có thể là 2 trang checkout không'
SKILL_REQUEST = (
    'vậy hãy tạo cho tôi 1 workflow riêng. Skill viet-bai-trang-chu-igaming sẽ là skill chính.'
)


def chat_titles():
    title = sessions.title_from_message
    check(
        'CANARY: ghim file + câu hỏi -> tên là CÂU HỎI, không phải khối ghim',
        title(OPEN_FILE_BLOCK + OWNER_QUESTION).startswith('kiểm tra bên webcake'),
        title(OPEN_FILE_BLOCK + OWNER_QUESTION),
    )
    stacked = OPEN_FILE_BLOCK + ATTACHMENT_BLOCK
    check(
        'hai khối lồng nhau vẫn bóc hết',
        title(stacked + 'tóm tắt giúp anh') == 'tóm tắt giúp anh',
        title(stacked + 'tóm tắt giúp anh'),
    )
    # The first fix broke here: both patterns were anchored with `^`, so with the pin block in
    # front the attachment pattern missed, and a "just send a file" chat lost its title instead
    # of being named after the file.
    check(
        'CANARY: ghim + chỉ gửi file (không gõ chữ) -> vẫn lấy được TÊN FILE',
        title(stacked + AUTO_PROMPT) == 'bao-gia.pdf',
        title(stacked + AUTO_PROMPT),
    )
    check(
        'không có khối nào thì giữ nguyên như cũ',
        title('doanh thu hôm nay bao nhiêu?') == 'doanh thu hôm nay bao nhiêu?',
    )
    check(
        'chỉ đính kèm (đường cũ) vẫn chạy y như trước',
        title(ATTACHMENT_BLOCK + 'đọc giúp em') == 'đọc giúp em',
    )
    check('tin rỗng -> tên rỗng, không nổ', title('') == '')
    for prefix in (OPEN_FILE_BLOCK, ATTACHMENT_BLOCK, stacked):
        titled = title(prefix + OWNER_QUESTION)
        check(
            'CANARY: KHÔNG có tên hội thoại nào bắt đầu bằng dấu ngoặc của khối',
            not titled.startswith('['),
            titled,
        )

    sessions_py = (SERVER / 'sessions.py').read_text(encoding='utf-8')
    check('có mẫu riêng cho khối ghim', '_KHOI_GHIM' in sessions_py)
    peel = sessions_py.split('def _peel_prefix_blocks')[1][:1600]
    titler = sessions_py.split('def title_from_message')[1][:1600]
    check(
        'CANARY: bóc LẶP chứ không phải count=1 một lần (hai khối lồng nhau)',
        'for _round in range(4):' in peel and '_peel_prefix_blocks(' in titler,
    )


def reopened_chat_is_clean():
    # The bubble, the marks bar, resend and edit all read `data-text`; the copy kept for F5 must be
    # clean too, or the clutter lives on in the browser.
    wrong = run_case(
        'const stored = ' + json.dumps(OPEN_FILE_BLOCK + ATTACHMENT_BLOCK + OWNER_QUESTION) + """;
const tab = await openTab();
tab.server.seed('cu', 1);
for (let i = 0; i < 60; i += 1) tab.server.add('cu', 'user', stored);
await tab.win.NaotaSessions.open('cu');
await tab.win.NaotaSessions.older();
const texts = tab.all('.msg.tin-nguoi2').map((el) => el.getAttribute('data-text'));
eq([texts.length, new Set(texts.slice(1)).size, texts[1]], [61, 1, texts[60]]);
assert.ok(texts[1].startsWith('kiểm tra bên webcake'), texts[1]);
const kept = tab.storage.getItem('naota.session.v1');
assert.ok(kept.includes('webcake') && !kept.includes('FILE ĐANG MỞ') && !kept.includes('[File đính kèm'));
"""
    )
    check('CANARY: mở lại chat cũ, kể cả trang cũ hơn: data-text và bản lưu đều sạch' + wrong, not wrong)


def strip_with_node(samples):
    """Run the real strip() of chat-blocks.js over `samples` in node and return its outputs."""
    script = (
        "const { strip } = require('./dashboard/chat-blocks.js');"
        '\nconsole.log(JSON.stringify(JSON.parse(process.argv[1]).map(strip)));'
    )
    run = subprocess.run(
        ['node', '-e', script, json.dumps(samples)],
        capture_output=True,
        text=True,
        encoding='utf-8',
        timeout=30,
        cwd=ROOT,
    )
    return json.loads(run.stdout)


def stripping_behaviour():
    if not shutil.which('node'):
        print('bỏ qua  chạy thật bằng node (máy này không có node)')
        return
    # The SKILL block: an older template put the owner's words in the middle of a machine
    # sentence and the server stored the result as the OWNER's message, so a reopened chat
    # showed a sentence they never typed. It is a context block now, and must be stripped
    # before the bubble is drawn.
    (
        pinned,
        pinned_and_attached,
        attached,
        plain,
        unclosed,
        own_brackets,
        empty,
        skill,
        pinned_and_skill,
    ) = strip_with_node(
        [
            OPEN_FILE_BLOCK + OWNER_QUESTION,
            OPEN_FILE_BLOCK + ATTACHMENT_BLOCK + 'tóm tắt giúp anh',
            ATTACHMENT_BLOCK + 'đọc giúp em',
            'chào em',
            '[FILE ĐANG MỞ trong trình sửa của Naota: a.md chưa đóng khối',
            '[ghi chú] nhớ mua sữa',
            '',
            SKILL_BLOCK + SKILL_REQUEST,
            OPEN_FILE_BLOCK + SKILL_BLOCK + 'viết tiếp giúp anh',
        ]
    )
    check('ghim -> còn đúng câu hỏi', pinned == OWNER_QUESTION, pinned)
    check(
        'ghim + đính kèm -> còn đúng câu hỏi',
        pinned_and_attached == 'tóm tắt giúp anh',
        pinned_and_attached,
    )
    check('chỉ đính kèm -> còn đúng câu hỏi', attached == 'đọc giúp em', attached)
    check('chữ sạch giữ NGUYÊN, không đụng vào', plain == 'chào em')
    # Fail open: with a broken block, showing too much beats cutting off the owner's question.
    check(
        'CANARY: khối thiếu chỗ kết -> KHÔNG cắt bừa',
        unclosed.startswith('[FILE ĐANG MỞ'),
        unclosed,
    )
    check(
        'CANARY: câu người dùng tự gõ mở bằng ngoặc vuông KHÔNG bị đụng',
        own_brackets == '[ghi chú] nhớ mua sữa',
        own_brackets,
    )
    check('rỗng -> rỗng', empty == '')
    check('khối SKILL -> còn đúng câu người dùng gõ', skill == SKILL_REQUEST, skill)
    check(
        'ghim + SKILL chồng nhau -> vẫn còn đúng câu hỏi',
        pinned_and_skill == 'viết tiếp giúp anh',
        pinned_and_skill,
    )


def marks_bar_reads_dataset_text():
    # The outline reads data-text, so it was fixed along with it; keep that path in place.
    marks_js = (ROOT / 'dashboard' / 'chat-outline.js').read_text(encoding='utf-8')
    check(
        'CANARY: mục lục vẫn lấy nhãn từ data-text (đường được sửa lây)',
        "'data-text'" in marks_js,
    )


chat_titles()
reopened_chat_is_clean()
stripping_behaviour()
marks_bar_reads_dataset_text()

print()
if failures:
    print(f'{len(failures)} test HỎNG: ' + ', '.join(failures))
    sys.exit(1)
print('Tất cả test khoi_ngu_canh_lo_ra đã qua.')
