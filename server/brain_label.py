"""Nhãn tên của một bộ não, độc lập với tên thư mục chứa nó.

Khắp nơi bộ não được gọi theo thư mục: "brain" là `<BRAINS_DIR>/Brain Default`, các bộ não khác là
`path:<thư mục tuyệt đối>`. Địa chỉ ấy có mặt trong trình duyệt, chatbot, lời nhắc, vòng lặp, việc
Kanban, phiên chat, bản sao lưu git (bia mộ, đường dẫn gương) và trong các link Naota chèn vào note
hay chat (`/brains/<thư mục>/wiki/x.md`). Đổi tên thư mục là lặng lẽ làm gãy hết những chỗ đó, nên
dashboard không bao giờ cho đổi, còn Brain Default thì không có cách nào đổi.

Vậy "đổi tên" ở đây chỉ là đặt một nhãn; thư mục, địa chỉ và link vẫn như cũ. Nhãn lưu ngay trong
bộ não (`Naota/brain.json`), nên đi theo bản sao lưu git sang mọi máy dùng chung bộ não, và chép bộ
não sang bản cài khác vẫn còn tên."""

import json
import os
from contextlib import suppress
from pathlib import Path

MAX_LEN = 60
FILE = Path('Naota') / 'brain.json'
_NAME_KEY = 'name'


def _json_path(root) -> Path:
    return Path(root, FILE)


def _dir_name(root) -> str:
    return Path(str(root)).name


def _read_settings(json_file: Path) -> dict:
    """Đọc brain.json thành dict. Không có file, JSON hỏng hay không phải object đều cho {}."""
    parsed = None
    with suppress(OSError, ValueError):
        parsed = json.loads(json_file.read_text(encoding='utf-8'))
    if isinstance(parsed, dict):
        return parsed
    return {}


def _write_settings(json_file: Path, settings: dict) -> None:
    """Ghi qua một file tạm rồi thay vào, để file đang đọc không bao giờ bị ghi dở."""
    json_file.parent.mkdir(parents=True, exist_ok=True)
    temp_file = json_file.with_name(json_file.name + '.tmp')
    body = json.dumps(settings, ensure_ascii=False, indent=2)
    temp_file.write_text(body + '\n', encoding='utf-8')
    os.replace(temp_file, json_file)


def clean(label) -> str:
    """Gộp về một dòng, bỏ ký tự không in được, cắt còn MAX_LEN ký tự."""
    words = str(label or '').split()
    joined = ' '.join(words)
    visible = ''.join(ch for ch in joined if ch.isprintable())
    return visible[:MAX_LEN].strip()


def read(root) -> str:
    """Nhãn đã đặt cho bộ não, hoặc "" nếu chưa đặt (khi đó tên thư mục chính là tên)."""
    settings = _read_settings(_json_path(root))
    return clean(settings.get(_NAME_KEY))


def display(root) -> str:
    """Tên hiện ra cho bộ não: nhãn nếu có, nếu không thì tên thư mục."""
    label = read(root)
    if label:
        return label
    return _dir_name(root)


def write(root, label) -> str:
    """Đặt nhãn và trả về tên sẽ hiện. Nhãn rỗng hoặc trùng tên thư mục nghĩa là bỏ nhãn.

    Những khoá khác trong file vẫn được giữ, để thiết lập nào sau này lưu chung file cũng không bị
    mất khi đổi tên."""
    json_file = _json_path(root)
    new_label = clean(label)
    settings = _read_settings(json_file)
    keep_label = bool(new_label) and new_label != _dir_name(root)
    if keep_label:
        settings[_NAME_KEY] = new_label
    elif _NAME_KEY in settings:
        del settings[_NAME_KEY]
    if settings:
        _write_settings(json_file, settings)
    elif json_file.exists():
        json_file.unlink()
    return display(root)


def _other_brains(brains_dir, except_root):
    """Lần lượt các thư mục bộ não trong `brains_dir`, trừ thư mục ẩn và trừ `except_root`."""
    skip = None
    if except_root:
        skip = Path(str(except_root)).resolve()
    for folder in Path(brains_dir).iterdir():
        listed = folder.is_dir() and not folder.name.startswith('.')
        if listed and (skip is None or folder.resolve() != skip):
            yield folder


def taken_by(brains_dir, label, except_root=None) -> str | None:
    """Tên thư mục của bộ não khác đang hiện đúng tên này (không phân biệt hoa thường), hoặc None.

    Hai bộ não trùng tên trong ô chọn thì người dùng chỉ còn cách đoán."""
    wanted = clean(label).casefold()
    owner = None
    if wanted:
        # Không đọc được thư mục bộ não thì coi như chưa ai dùng tên này.
        with suppress(OSError):
            owner = next(
                (
                    f.name
                    for f in _other_brains(brains_dir, except_root)
                    if display(f).casefold() == wanted
                ),
                None,
            )
    return owner
