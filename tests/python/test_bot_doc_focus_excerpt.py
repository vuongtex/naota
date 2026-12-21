"""Bot documents: the passage that matches reaches the prompt, not just the head of a file.

    python tests/run.py bot_doc_focus_excerpt      (offline)

Three ways a shop bot used to miss an answer its documents did hold:

1. A catalog pasted as ONE long line became one passage, and only its first 1,400 characters
   went into the prompt. The product the customer asked about sat further down, so the bot said
   it had no information.
2. A price list repeating "giá" in every row outscored the one row with the product code. The
   gate judged that weak first row, failed it, and dropped the real match with it.
3. The bot's own search tool cut each passage at its head the same way.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - importing _paths puts server/ on sys.path
import os
import unicodedata
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-focus-')

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import chatbot_grounding  # noqa: E402
import chatbot_doc_tools  # noqa: E402

failures = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        failures.append(name)


def new_brain(files):
    brain = Path(tempfile.mkdtemp(prefix='naota-focus-brain-'))
    (brain / 'Naota' / 'agents').mkdir(parents=True)
    for relative, text in files.items():
        target = brain / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
    chatbot_grounding.xoa_cache()
    return brain


# ---------------------------------------------------------------- 1. splitting a giant line
products = [
    f'Mã SP{n:03d} áo thun cotton màu số {n} giá {100 + n}.000 đồng.' for n in range(1, 120)
]
products.append('Mã KX-909 khăn lụa tơ tằm thêu tay giá 890.000 đồng, tặng hộp quà.')
catalog_line = ' '.join(products)
check('catalog line is far longer than one passage', len(catalog_line) > 4 * 1_400)

pieces = chatbot_grounding._split_long_line(catalog_line, 1_400)
check('every piece fits a passage', all(len(piece) <= 1_400 for piece in pieces))
check('nothing is lost when splitting', ' '.join(pieces).split() == catalog_line.split())
check(
    'pieces end at a sentence, not mid word',
    all(piece.endswith('.') or piece.endswith(',') for piece in pieces[:-1]),
)
check(
    'a line with no breaks is still cut',
    len(chatbot_grounding._split_long_line('x' * 3_000, 1_400)) == 3,
)

brain = new_brain({'catalog.md': '# Danh mục sản phẩm\n\n' + catalog_line + '\n'})
found = chatbot_grounding.thu_thap(brain, 'khăn lụa KX-909 giá bao nhiêu')
check('the far product is found', found['co'] is True)
check('its price reaches the prompt', '890.000' in found['khoi'])
check('the block stays inside the budget', len(found['khoi']) < chatbot_grounding.NGAN_SACH + 400)

# ---------------------------------------------------------------- 2. common words cannot bury a code
rows = '\n'.join(
    f'- Giá áo mẫu {n}: giá lẻ, giá sỉ, giá đại lý, giá khuyến mãi.' for n in range(40)
)
brain = new_brain(
    {
        'bang-gia.md': '# Bảng giá chung\n\n' + rows + '\n',
        'nuoc-hoa.md': '# Nước hoa\n\nMã NH-707 nước hoa hương gỗ 50ml giá 1.250.000 đồng.\n',
    }
)
hits = chatbot_grounding.tim(brain, 'giá mã NH-707 bao nhiêu')
check('the product code passage ranks first', bool(hits) and hits[0]['path'] == 'nuoc-hoa.md')
check('hits say whether they are relevant on their own', bool(hits) and 'relevant' in hits[0])
found = chatbot_grounding.thu_thap(brain, 'giá mã NH-707 bao nhiêu')
check('the bot gets the code and its price', found['co'] and '1.250.000' in found['khoi'])
off_topic = chatbot_grounding.thu_thap(brain, 'shop có tuyển lập trình viên Rust không')
check('an off topic question still finds nothing', off_topic['co'] is False)

# ---------------------------------------------------------------- 3. the excerpt itself
short = 'Nhận đổi trả trong 7 ngày.'
check(
    'a short passage is kept whole', chatbot_grounding.focus_excerpt(short, 'đổi trả', 100) == short
)

filler = '\n'.join(f'Dòng mô tả chung số {n} về chất liệu và cách giặt.' for n in range(80))
long_text = filler + '\nMã ZT-12 túi da bò giá 2.100.000 đồng, bảo hành 12 tháng.\n' + filler
piece = chatbot_grounding.focus_excerpt(long_text, 'túi da ZT-12', 600)
check('the excerpt fits the limit', len(piece) <= 600)
check('the excerpt holds the matching line', 'ZT-12 túi da bò giá 2.100.000' in piece)
check('cut sides are marked', piece.startswith('…') and piece.endswith('…'))
check(
    'the excerpt starts at a line start', piece[1:].startswith('Dòng') or piece[1:].startswith('Mã')
)

common = 'giá ' * 300 + 'Mã QR-5 giá 99.000 đồng. ' + 'giá ' * 300
piece = chatbot_grounding.focus_excerpt(common, 'giá QR-5', 200)
check('a rare word outweighs a frequent one', 'QR-5' in piece)

nfd = unicodedata.normalize('NFD', 'Áo dài lụa ' * 200 + 'mã AD-3 giá 700.000')
check(
    'decomposed accents still line up', 'AD-3' in chatbot_grounding.focus_excerpt(nfd, 'AD-3', 300)
)
check(
    'no question words: the head is kept',
    chatbot_grounding.focus_excerpt(filler, '', 300).startswith('Dòng mô tả chung số 0'),
)
check('a zero budget gives nothing', chatbot_grounding.focus_excerpt(filler, 'giặt', 0) == '')

# ---------------------------------------------------------------- 4. the bot's own search tool
hit = {'path': 'catalog.md', 'ten': 'Danh mục', 'text': long_text}
shown = chatbot_doc_tools._chunk_text(hit, 'ZT-12')
check('search results show the matching row', 'ZT-12 túi da bò' in shown)
check('search results keep the source line', '(nguồn: catalog.md)' in shown)

print()
if failures:
    print(f'ĐỎ {len(failures)} mục: ' + ', '.join(failures))
    sys.exit(1)
print('Tất cả xanh.')
