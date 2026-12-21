"""Nhớ chủ đã bấm gì trên từng việc đã xong: Xong thì cất vào Lưu trữ, xoá trong Lưu trữ thì ẩn hẳn.

Một việc đã xong vẫn nằm trong danh sách Việc cho tới khi chủ bấm Xong. Bấm Xong chỉ dời nó xuống
phần Lưu trữ của cùng danh sách, không mất gì, lịch sử vẫn xem lại được. Muốn xoá một việc hay dọn
sạch thì chỉ làm được từ Lưu trữ.

Bản thân việc vẫn ở kho của nó (hàng đợi team, Kanban, mục tiêu Auto), file này không đụng vào.
Ở đây chỉ có một bảng nhỏ: mỗi bộ não, mỗi id việc theo đúng dạng danh sách Việc dùng
("team:<task>", "kanban:<task>", "auto:<goal>"), kèm dấu chủ đã đặt và thời điểm đặt."""

import sqlite3
import threading
import time
from contextlib import closing
from collections.abc import Iterable
from pathlib import Path

STATES = ('archived', 'deleted')
# Một lần bấm chỉ nhận tối đa ngần này id.
MAX_IDS = 500

_SCHEMA = (
    'CREATE TABLE IF NOT EXISTS job_marks(brain TEXT NOT NULL, job_id TEXT NOT NULL, '
    'state TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(brain, job_id))'
)
_PUT_MARK = (
    'INSERT INTO job_marks(brain, job_id, state, at) VALUES(?,?,?,?) '
    'ON CONFLICT(brain, job_id) DO UPDATE SET state=excluded.state, at=excluded.at'
)
_DROP_MARK = 'DELETE FROM job_marks WHERE brain=? AND job_id=?'
_READ_MARKS = 'SELECT job_id, state, at FROM job_marks WHERE brain=?'

_db_lock = threading.Lock()
_store_path: 'Path | None' = None


def configure(path) -> None:
    """main.py gọi một lần lúc khởi động để chỉ chỗ đặt file sqlite."""
    global _store_path
    _store_path = Path(path)


def _connect() -> sqlite3.Connection:
    if _store_path is None:
        raise RuntimeError('job_marks not configured')
    db = sqlite3.connect(str(_store_path), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute(_SCHEMA)
    return db


def marks(brain: str) -> dict[str, dict]:
    """Mọi dấu của một bộ não, dạng {job_id: {"state": ..., "at": ...}}."""
    with _db_lock, closing(_connect()) as db:
        found = db.execute(_READ_MARKS, (str(brain),)).fetchall()
    result = {}
    for row in found:
        result[row['job_id']] = {'state': row['state'], 'at': row['at']}
    return result


def _clean_ids(ids) -> list[str]:
    """Lấy tối đa MAX_IDS phần tử đầu rồi bỏ id rỗng hay toàn khoảng trắng."""
    head = list(ids or [])[:MAX_IDS]
    return [str(item) for item in head if str(item or '').strip()]


def set_state(brain: str, ids: Iterable[str], state: str) -> int:
    """Đặt dấu `archived` hoặc `deleted` cho các việc; state rỗng là gỡ dấu (việc về lại danh sách).

    Trả về số dòng đã đổi."""
    job_ids = _clean_ids(ids)
    if len(job_ids) == 0:
        return 0
    if state and state not in STATES:
        raise ValueError('state')
    who = str(brain)
    if not state:
        statement = _DROP_MARK
        rows = [(who, job_id) for job_id in job_ids]
    else:
        stamp = time.time()
        statement = _PUT_MARK
        rows = [(who, job_id, state, stamp) for job_id in job_ids]
    with _db_lock, closing(_connect()) as db:
        with db:
            return db.executemany(statement, rows).rowcount


def split(jobs: list, mk: dict[str, dict], done_bucket: str = 'done', archive_max: int = 50):
    """Chia danh sách thành (kept, archived).

    Việc có dấu xoá bị bỏ. Việc ĐANG ở trạng thái xong mà có dấu lưu trữ thì sang `archived`, mới
    cất nhất đứng trước. Việc đã chạy lại hay mở lại (không còn xong) thì dấu cũ không tính, việc
    trở về `kept`."""
    kept = []
    stored = []
    for job in jobs:
        mark = mk.get(job.get('id')) or {}
        if job.get('bucket') != done_bucket:
            kept.append(job)
            continue
        label = mark.get('state')
        if label == 'deleted':
            continue
        if label == 'archived':
            stored.append(dict(job, archived_at=mark.get('at')))
        else:
            kept.append(job)
    stored.sort(key=lambda item: -(item.get('archived_at') or 0))
    return kept, stored[:archive_max]
