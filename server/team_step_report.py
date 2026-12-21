"""Đọc khối báo cáo mà một bước Work/Help của team đặt ở cuối câu trả lời.

Khối có cùng dạng với các khối NAOTA_TEAM khác:
    <!-- NAOTA_TEAM: {"op": "done", "outcome": "succeeded", "summary": "...", "files": ["..."]} -->

Cách làm học từ `worker_done` của Orca: bước nói thẳng là thành hay hỏng, kèm ba câu tóm tắt (đã làm
gì, thấy gì, còn gì). Nhờ vậy:
- Bước báo `failed` thì việc dừng lại chờ chủ xem, không lọt sang bước tổng hợp như một kết quả
  bình thường. Cũng bớt được một lượt tổng hợp chỉ để kể lại thất bại.
- Câu trả lời dài vượt giới hạn ký tự của một đầu vào thì bước sau đọc bản tóm tắt và danh sách
  file, thay vì một đoạn bị cắt cụt (mà kết luận lại thường nằm ở cuối).

Bước không có khối báo cáo vẫn chạy như trước: coi là thành công, cả câu trả lời là đầu vào."""

from typing import Any

OP = 'done'
OUTCOMES = ('succeeded', 'failed')
# Giới hạn độ dài: tóm tắt, số file, độ dài một đường dẫn.
SUMMARY_MAX = 800
FILES_MAX = 20
FILE_CHARS = 300

# Câu nhắc gắn vào ghi chú hệ thống của Work/Help. Chữ phải cố định để cache prompt còn dùng được, và
# để tiếng Việt như các prompt team khác (docs/dev/them-mot-ngon-ngu.md).
HINT = (
    'Kết thúc bước bằng MỘT khối báo cáo: <!-- NAOTA_TEAM: {"op": "done", "outcome": "succeeded", '
    '"summary": "<tối đa 3 câu: đã làm gì, thấy gì, còn gì>", "files": ["<đường dẫn file đã ghi>"]} -->. '
    'Chỉ ghi "outcome": "failed" khi bước KHÔNG làm ra được kết quả dùng được (thiếu quyền, thiếu dữ liệu, lỗi '
    'không vượt qua được); làm được một phần thì vẫn "succeeded" và ghi phần còn lại vào summary. Đừng giấu thất bại '
    'trong lời văn.'
)

_NOTE_EMPTY = "Khối báo cáo 'done' không có nội dung, đã bỏ"
_NOTE_SECOND = 'Mỗi bước chỉ báo cáo một lần, đã dùng khối đầu'


def _clean_files(raw) -> list:
    """Giữ các đường dẫn khác rỗng và chưa gặp, mỗi cái tối đa FILE_CHARS ký tự, nhiều nhất FILES_MAX cái."""
    paths: list = []
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if len(paths) == FILES_MAX:
                break
            candidate = str(item or '').strip()[:FILE_CHARS]
            if candidate and candidate not in paths:
                paths.append(candidate)
    return paths


def parse(op: Any) -> dict | None:
    """Dựng báo cáo từ một chỉ thị `done`; None khi chỉ thị không mang gì dùng được.

    Kết quả lạ được coi là `succeeded`. Báo thành công mà không có tóm tắt lẫn file thì vô nghĩa,
    nên cũng trả None."""
    if isinstance(op, dict):
        claimed = str(op.get('outcome') or '').strip().lower()
        result = claimed if claimed in OUTCOMES else 'succeeded'
        short = ' '.join(str(op.get('summary') or '').split())[:SUMMARY_MAX]
        written = _clean_files(op.get('files'))
        if short or written or result != 'succeeded':
            return {'outcome': result, 'summary': short, 'files': written}
    return None


def take(ops: list, notes: list) -> tuple:
    """Tách khối `done` ra khỏi các op. Trả (op khác, báo cáo hợp lệ đầu tiên hoặc None).

    Khối rỗng hay khối thứ hai trở đi bị bỏ, mỗi lần bỏ ghi một dòng vào `notes`."""
    rest = [op for op in ops if op.get('op') != OP]
    chosen = None
    for op in ops:
        if op.get('op') == OP:
            chosen = _keep_first(chosen, parse(op), notes)
    return rest, chosen


def _keep_first(chosen, candidate, notes: list):
    """Giữ báo cáo hợp lệ đầu tiên; khối rỗng hay khối đến sau thì ghi chú rồi bỏ."""
    if candidate is None:
        notes.append(_NOTE_EMPTY)
    elif chosen is not None:
        notes.append(_NOTE_SECOND)
    else:
        chosen = candidate
    return chosen


def input_text(content: str, report: dict | None, limit: int, msg_id: Any) -> str:
    """Chữ mà bước sau đọc từ kết quả của bước này.

    Câu trả lời vừa giới hạn thì dùng nguyên. Dài quá mà có báo cáo (tóm tắt hoặc file) thì dùng
    báo cáo. Không có báo cáo thì cắt ở `limit` như trước."""
    full = str(content or '')
    details = report or {}
    short = details.get('summary')
    written = details.get('files')
    if len(full) <= limit or not (short or written):
        return full[:limit]
    parts = []
    if short:
        parts.append(short)
    if written:
        parts.append('File: ' + ', '.join(written))
    parts.append(
        f'(Bản tóm tắt của bước; câu trả lời đầy đủ dài {len(full)} ký tự ở tin #{msg_id}.)'
    )
    return ' '.join(parts)[:limit]
