"""Tìm các file mục lục ký ức trong thư mục memory/ của một bộ não.

MEMORY.md là mục lục lõi và được nạp sẵn trước mỗi lượt chat. Bộ não có nhiều ký ức có thể chia
nó ra: dòng quan trọng giữ ở MEMORY.md, phần còn lại chuyển sang các mục lục phụ trong memory/.
Hồi Naota chỉ biết MEMORY.md, vòng học và bước tuyển chọn tưởng các ký ức ghi ở mục lục phụ là bị
thiếu, rồi chèn lại dòng trùng vào MEMORY.md làm nó vượt NAOTA_MEMORY_INDEX_MAX một lần nữa.

Một file được coi là mục lục phụ khi là file Markdown nằm ngay trong memory/ và hoặc có
`type: index` trong frontmatter, hoặc tên bắt đầu bằng `muc-luc` (quy ước đã có ở một bộ não thật).
Mỗi dòng trong đó viết như MEMORY.md: `- [Tiêu đề](facts/<slug>.md) - gợi nhớ`. Chỉ MEMORY.md được
nạp sẵn, các mục lục phụ chỉ được đọc khi cần."""

from __future__ import annotations

import contextlib
import re
from pathlib import Path

CORE = 'MEMORY.md'
_TYPE_INDEX = re.compile(r'^type:\s*[\'"]?index[\'"]?\s*$', re.IGNORECASE | re.MULTILINE)
_NAME_PREFIXES = ('muc-luc',)
# frontmatter luôn nằm ở đầu file, đọc chừng này ký tự là đủ
_HEAD_CHARS = 800


def _front_matter(path: Path) -> str:
    """Phần giữa hai dòng `---` ở đầu file; chuỗi rỗng khi không có hoặc không đọc được."""
    head = ''
    with contextlib.suppress(OSError), open(path, encoding='utf-8', errors='replace') as stream:
        head = stream.read(_HEAD_CHARS)
    if head[:3] != '---':
        return ''
    end = head.find('\n---', 3)
    return head[3:end] if end > 0 else ''


def _is_secondary(path: Path) -> bool:
    """File này có phải mục lục phụ không (MEMORY.md thì không bao giờ)."""
    # xét tên trước, chỉ mở file đọc frontmatter khi tên chưa nói được gì
    return path.name != CORE and (
        path.stem.casefold().startswith(_NAME_PREFIXES)
        or bool(_TYPE_INDEX.search(_front_matter(path)))
    )


def secondary_indexes(mem_dir) -> list[Path]:
    """Danh sách mục lục phụ theo thứ tự tên; lỗi đọc thư mục thì trả danh sách rỗng."""
    root = Path(mem_dir)
    candidates: list[Path] = []
    with contextlib.suppress(OSError):
        if root.is_dir():
            candidates = sorted(root.glob('*.md'))
    return [path for path in candidates if _is_secondary(path)]


def index_files(mem_dir) -> list[Path]:
    """Mọi file mục lục: MEMORY.md trước (nếu có), sau đó các mục lục phụ."""
    main_index = Path(mem_dir) / CORE
    result = [main_index] if main_index.is_file() else []
    result.extend(secondary_indexes(mem_dir))
    return result


def all_index_text(mem_dir) -> str:
    """Nội dung mọi file mục lục ghép bằng xuống dòng, MEMORY.md đứng đầu. Dùng để kiểm một ký ức
    đã được ghi ở mục lục nào đó hay chưa."""
    pieces = []
    for index_path in index_files(mem_dir):
        with contextlib.suppress(OSError):
            pieces.append(index_path.read_text(encoding='utf-8', errors='replace'))
    return '\n'.join(pieces)


def listed(mem_dir, slug: str, text: str | None = None) -> bool:
    """facts/<slug>.md đã có trong MEMORY.md hay một mục lục phụ chưa. Đưa sẵn `text` thì khỏi
    đọc lại các file."""
    if text is None:
        text = all_index_text(mem_dir)
    needle = f'facts/{slug}.md'
    return needle in text
