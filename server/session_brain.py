"""Ghi lại mỗi phiên chat thuộc bộ não nào, để trang Token hiện đúng tên dự án.

Mọi engine Claude đều chạy với thư mục làm việc là gốc project (CLAUDE_CWD) chứ không phải thư mục
bộ não, ở chat web cũng như Telegram. Log gốc của Claude Code chỉ có `cwd`, nên nếu chỉ dựa vào đó
thì trang Token dồn hết phiên vào một dự án duy nhất ("naota" trên máy, "app" trong Docker).

Không đổi cwd sang thư mục bộ não được, vì việc dò .claude/skills và vault_root của plugin cần cwd
như hiện tại (xem `_apply_mcp` trong main.py). Vì thế engine gọi `record()` khi vừa có session_id,
còn usage_index gọi `mapping()` khi lập chỉ mục log để lấy tên bộ não làm nhãn.

Phiên chạy trước khi có file này thì không có dòng nào ở đây, nên vẫn mang nhãn theo cwd."""

import os
import sqlite3
import threading
from contextlib import closing, suppress

from config import STATE_DIR

DB_PATH = STATE_DIR / 'session_brain.db'

# Chỉ một luồng ghi vào file sqlite tại một thời điểm.
_write_guard = threading.Lock()

_TABLE_SQL = 'CREATE TABLE IF NOT EXISTS session_brain(session_id TEXT PRIMARY KEY, brain TEXT)'
_SAVE_SQL = (
    'INSERT INTO session_brain(session_id, brain) VALUES(?,?) '
    'ON CONFLICT(session_id) DO UPDATE SET brain=excluded.brain'
)
_LIST_SQL = 'SELECT session_id, brain FROM session_brain'


def _open_for_write() -> sqlite3.Connection:
    db = sqlite3.connect(str(DB_PATH), timeout=5)
    db.execute(_TABLE_SQL)
    return db


def _open_read_only() -> sqlite3.Connection:
    return sqlite3.connect(f'file:{DB_PATH}?mode=ro', uri=True, timeout=5)


def record(session_id: str, brain: str) -> None:
    """Lưu cặp phiên -> bộ não (ghi đè nếu phiên đã có).

    Mọi lỗi đều bị nuốt: đây chỉ là nhãn cho thống kê, không được làm hỏng lượt chat đang chạy."""
    if session_id and brain:
        with suppress(Exception), _write_guard, closing(_open_for_write()) as db:
            db.execute(_SAVE_SQL, (str(session_id), str(brain)))
            db.commit()


def mapping() -> dict:
    """Trả {session_id: đường dẫn bộ não}.

    Chưa có file thì trả {}; đọc giữa chừng mà lỗi thì trả phần đã đọc được, để việc lập chỉ mục
    không bao giờ bị chặn."""
    pairs: dict = {}
    if not os.path.exists(DB_PATH):
        return pairs
    with suppress(Exception), closing(_open_read_only()) as db:
        for sid, brain_path in db.execute(_LIST_SQL):
            if sid and brain_path:
                pairs[sid] = brain_path
    return pairs
