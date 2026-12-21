"""Giữ Antigravity CLI (`agy`) trên máy luôn ở bản mới, để model mới tự hiện trong Naota.

Danh sách model Antigravity của Naota đọc thẳng từ `agy models` (`antigravity_cli.list_models`),
nên model mới chỉ xuất hiện khi `agy` đã lên bản biết model đó. Đã từng có lúc Gemini 4 Argon ra
rồi mà trình chọn model của Naota vẫn chưa thấy.

Cũng như Claude Code (`claude_update`), `agy` chỉ tự cập nhật khi có người mở nó lên gõ lệnh, còn
Naota thì luôn chạy nó ngầm. Bản Docker còn tệ hơn: container cài `agy` MỘT LẦN vào thư mục người
dùng trên ổ dữ liệu (`docker/entrypoint.sh`); bản cài đó sống qua mọi lần đổi image mà không ai
cập nhật.

Vì vậy mỗi ngày Naota tự chạy `agy update` một lần. Khác Claude Code, việc này chạy được cả trong
Docker, vì `agy` nằm trong `~/.local/bin` của chính user chạy Naota nên ghi đè được. Muốn tắt thì
đặt NAOTA_AGY_AUTO_UPDATE=0."""

import contextlib
import json
import os
import time
from pathlib import Path

import antigravity_cli
import claude_update
import config as cfgmod
import localefmt

CHU_KY = 24 * 3600
_OFF_VALUES = ('0', 'false', 'no', 'off')
_ERROR_LIMIT = 300


class _StateFile:
    """Một file JSON nhỏ trong thư mục trạng thái. Đọc hay ghi hỏng đều im lặng: file này chỉ để
    trang Models xem lại, không được làm hỏng lần cập nhật."""

    def __init__(self, name: str):
        self.name = name

    def location(self) -> Path:
        # Đọc STATE_DIR mỗi lần gọi, vì test và cấu hình có thể đổi nó sau lúc import.
        return Path(cfgmod.STATE_DIR).joinpath(self.name)

    def load(self) -> dict:
        """Kết quả lần thử gần nhất; chưa có file hay file hỏng thì trả dict rỗng."""
        stored = None
        with contextlib.suppress(Exception):
            stored = json.loads(self.location().read_text(encoding='utf-8'))
        return stored or {}

    def save(self, state: dict) -> None:
        target = self.location()
        text = json.dumps(state, ensure_ascii=False, indent=2)
        with contextlib.suppress(Exception):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding='utf-8', newline='\n')


_STATE = _StateFile('agy-update.json')
doc_trang_thai = _STATE.load


def bat() -> bool:
    """Việc tự cập nhật hằng ngày có đang bật không (mặc định là bật)."""
    setting = os.environ.get('NAOTA_AGY_AUTO_UPDATE') or '1'
    return setting.strip().lower() not in _OFF_VALUES


def den_han(now: float | None = None) -> bool:
    """Đã đủ một chu kỳ kể từ lần THỬ gần nhất chưa. Lần thử hỏng cũng được tính, để không thử
    dồn dập."""
    current = now if now is not None else time.time()
    previous = doc_trang_thai().get('ts') or 0
    return current - float(previous) >= CHU_KY


def _last_line(output: str) -> str:
    """Dòng có chữ cuối cùng mà CLI in ra, dùng làm thông báo lỗi."""
    for line in reversed(output.splitlines()):
        if line.strip():
            return line
    return localefmt.chu('không rõ lỗi', 'unknown error')


def cap_nhat(ly_do: str = 'tay') -> dict:
    """Chạy `agy update` và trả kết quả, không bao giờ ném lỗi: sự cố nằm trong khoá `error`.

    `doi` là True khi phiên bản thật sự đổi, tức nơi gọi nên đọc lại danh sách model."""
    started_at = time.time()
    binary = antigravity_cli.find_antigravity_cli()
    if not binary:
        message = localefmt.chu(
            'Chưa thấy Antigravity CLI trên máy.', 'Antigravity CLI was not found on this machine.'
        )
        return {'ok': False, 'error': message}
    before = claude_update.phien_ban(binary)
    # Chạy `agy update` bằng đúng đường của Claude Code: cùng giới hạn 5 phút, cùng cách gộp chữ in
    # ra, lỗi hay quá giờ thì mã -1 kèm lời giải thích.
    exit_code, printed = claude_update._run_update(binary)
    after = claude_update.phien_ban(binary) or before
    outcome = dict(ok=exit_code == 0, truoc=before, sau=after)
    outcome['doi'] = bool(after and after != before)
    outcome['ts'] = started_at
    outcome['ly_do'] = ly_do
    if exit_code != 0:
        outcome['error'] = _last_line(printed)[:_ERROR_LIMIT]
    _STATE.save(outcome)
    return outcome
