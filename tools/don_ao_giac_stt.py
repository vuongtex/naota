"""Dọn các câu Whisper TỰ BỊA đã lọt vào kho hội thoại.

Chỉ xem, KHÔNG sửa gì:           .venv/Scripts/python tools/don_ao_giac_stt.py
Sửa thật (tự sao lưu DB trước):  .venv/Scripts/python tools/don_ao_giac_stt.py --xoa

Bộ lọc `stt.loc_ao_giac` chỉ chặn từ lúc nghe trở về sau; những tin đã lọt vào kho trước đó vẫn nằm
trong hội thoại và vẫn được nạp làm ngữ cảnh cho các lượt sau. Công cụ này quét lại kho bằng ĐÚNG
bộ lọc đó, với hai cách xử lý cố ý khác nhau:
  - tin chỉ toàn câu bịa: XOÁ hẳn dòng;
  - tin có câu bịa DÍNH vào lời thật: chỉ cắt phần bịa, GIỮ nguyên lời người dùng.
Chỉ xét tin `role = 'user'`, vì lời trợ lý không đi qua Whisper.

Mặc định chỉ xem. Thêm `--xoa` mới sửa, và trước khi sửa luôn chép DB ra
`conversations.db.bak-aogiac-<thời điểm>` nằm cạnh DB gốc."""

from __future__ import annotations

import pathlib
import sys
from shutil import copy2
from sqlite3 import Row, connect
from time import strftime

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'server'))

import sessions  # noqa: E402
from stt import loc_ao_giac as drop_hallucinations  # noqa: E402

# Một đoạn in ra màn hình dài nhất chừng này ký tự.
PREVIEW_CHARS = 110
USER_MESSAGES_SQL = "SELECT id, session_id, content FROM messages WHERE role = 'user'"


def preview(text: str) -> str:
    one_line = ' '.join(str(text or '').split())
    if len(one_line) <= PREVIEW_CHARS:
        return one_line
    return one_line[: PREVIEW_CHARS - 1] + '…'


def find_hallucinations(conn):
    """Quét tin người dùng; trả (số tin đã quét, tin cần xoá, tin cần cắt).

    Mỗi tin là (id, session_id, chữ gốc, chữ sau khi lọc)."""
    messages = conn.execute(USER_MESSAGES_SQL).fetchall()
    whole, partial = [], []
    for message in messages:
        said = str(message['content'] or '')
        kept = drop_hallucinations(said) if said.strip() else ''
        # Tin rỗng hoặc tin mà bộ lọc không đụng tới thì để yên.
        if not said.strip() or kept == said.strip():
            continue
        target = partial if kept else whole
        target.append((message['id'], message['session_id'], said, kept))
    return len(messages), whole, partial


def report(db, scanned: int, to_delete, to_trim) -> None:
    lines = [
        f'Kho: {db}',
        f'Đã quét {scanned} tin của người dùng.',
        f'  Chỉ toàn câu bịa (sẽ XOÁ):      {len(to_delete)}',
        f'  Câu bịa dính lời thật (sẽ CẮT): {len(to_trim)}',
    ]
    for message_id, session_id, said, _kept in to_delete:
        lines.append(f'  [xoá  #{message_id} {session_id[:8]}] {preview(said)}')
    for message_id, session_id, said, kept in to_trim:
        lines.append(f'  [cắt  #{message_id} {session_id[:8]}] {preview(said)}')
        lines.append(f'        còn lại:            {preview(kept)}')
    print('\n'.join(lines))


def apply_fixes(conn, db: pathlib.Path, to_delete, to_trim) -> None:
    backup = db.with_name(f'{db.name}.bak-aogiac-{strftime("%Y%m%d-%H%M%S")}')
    copy2(db, backup)
    print(f'\nĐã sao lưu: {backup}')
    removals = [(message_id,) for message_id, *_rest in to_delete]
    rewrites = [(kept, message_id) for message_id, _session, _said, kept in to_trim]
    with conn:
        conn.executemany('DELETE FROM messages WHERE id = ?', removals)
        conn.executemany('UPDATE messages SET content = ? WHERE id = ?', rewrites)
    print(f'Xong: xoá {len(to_delete)} tin, cắt {len(to_trim)} tin.')


def main() -> int:
    database = sessions.DB_PATH
    if not database.exists():
        print(f'Không thấy kho hội thoại: {database}')
        return 1

    conn = connect(str(database))
    conn.row_factory = Row
    scanned, to_delete, to_trim = find_hallucinations(conn)
    report(database, scanned, to_delete, to_trim)

    if not to_delete and not to_trim:
        print('\nKho sạch, không có gì để dọn.')
        return 0
    if '--xoa' not in sys.argv[1:]:
        print('\nMới chỉ XEM. Chạy lại kèm --xoa để sửa thật (DB sẽ được sao lưu trước).')
        return 0
    apply_fixes(conn, database, to_delete, to_trim)
    conn.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
