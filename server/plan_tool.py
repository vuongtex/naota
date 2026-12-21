"""Tool `naota_plan`: thẻ kế hoạch trong chat cho bảy bộ não gọi qua API.

Ba engine CLI đã có sẵn danh sách việc riêng (TodoWrite của Claude Code, update_plan của Codex,
todo_write của Grok Build); chat vẽ danh sách đó thành thẻ "Kế hoạch 2/5" qua turn_plan.py và
chat-steps.js. OpenRouter, OpenAI, Anthropic API, Gemini, Groq, DeepSeek và Ollama thiếu tool
kiểu này, nên trước đây thẻ không bao giờ hiện khi chủ dùng chúng. Module này lấp chỗ trống đó.

Tool chỉ kiểm danh sách rồi đáp một dòng: phần hiển thị đi theo sự kiện `tool_call` mà engine
đã phát sẵn, turn_plan đọc `naota_plan` giống hệt TodoWrite. Tốn kém nhỏ: tên, mô tả và schema
cộng lại 545 ký tự (chừng 180 tới 200 token mỗi request nếu tính 3 ký tự một token như Naota vẫn
ước, đa số nhà cung cấp còn cache phần này), thêm một vòng tool ngắn mỗi lần cập nhật; model được
dặn chỉ dùng cho việc từ ba bước. Công tắc nằm ở menu "+" của ô soạn (`settings.chat.plan_tool`).

Chỉ chat của CHỦ được gắn tool này (main._api_stream_mcp). Bot khách và việc nền không có khung
chat nào để vẽ thẻ."""

from __future__ import annotations

NAME = 'naota_plan'
MAX_ITEMS = 30
STATUSES = ('pending', 'in_progress', 'completed')

# Lời dặn cho model, giữ một thứ tiếng như mô tả của mọi tool khác.
DESCRIPTION = (
    'Danh sách việc cho một việc từ 3 bước trở lên; người dùng thấy nó thành thẻ tiến độ trong '
    'khung chat. Gửi CẢ danh sách mỗi lần: một lần lúc bắt đầu, rồi mỗi khi một mục bắt đầu hay '
    'xong. Đúng một mục in_progress. Câu hỏi thường và việc một bước thì KHÔNG dùng.'
)

SCHEMA = dict(
    type='object',
    properties=dict(
        todos=dict(
            type='array',
            items=dict(
                type='object',
                properties=dict(
                    content=dict(type='string'),
                    status=dict(type='string', enum=list(STATUSES)),
                ),
                required=['content', 'status'],
            ),
        ),
    ),
    required=['todos'],
)

# Thông tin định tuyến của hub: tool gốc của Naota, không chạm ra ngoài, quyền đọc là đủ.
_ROUTE_META = dict(
    source_type='builtin',
    source_id='naota-core',
    effect='none',
    required_mode='readonly',
    health='healthy',
)


def enabled(cfg) -> bool:
    """Mặc định bật; chỉ tắt khi `settings.chat.plan_tool` đúng bằng False."""
    chat_settings = (cfg or {}).get('chat') or {}
    return chat_settings.get('plan_tool', True) is not False


def _bad_entry(index: int, entry) -> str:
    """Câu báo lỗi cho mục thứ `index`; mục ổn thì trả chuỗi rỗng."""
    has_text = isinstance(entry, dict) and str(entry.get('content') or '').strip()
    if not has_text:
        return f'ERROR: mục {index} thiếu content.'
    state = str(entry.get('status') or '')
    if state in STATUSES:
        return ''
    return f"ERROR: mục {index} có status '{state}', chỉ nhận pending, in_progress, completed."


def check(args: dict) -> str:
    """Kiểm danh sách model gửi; trả "OK..." khi lưu được, "ERROR..." kèm chỗ cần sửa."""
    entries = args.get('todos') if isinstance(args, dict) else None
    if not entries or not isinstance(entries, list):
        return 'ERROR: todos phải là một danh sách có ít nhất một mục {content, status}.'
    count = len(entries)
    if count > MAX_ITEMS:
        return f'ERROR: tối đa {MAX_ITEMS} mục; gộp các bước nhỏ lại.'
    for index, entry in enumerate(entries, 1):
        complaint = _bad_entry(index, entry)
        if complaint:
            return complaint
    running = sum(1 for entry in entries if entry['status'] == 'in_progress')
    if running > 1:
        return 'ERROR: chỉ một mục được in_progress cùng lúc.'
    finished = sum(1 for entry in entries if entry['status'] == 'completed')
    if finished < count:
        return (
            f'OK: đã lưu, xong {finished}/{count}. Làm tiếp; xong mục nào thì gửi lại cả danh sách.'
        )
    return f'OK: xong cả {finished}/{count} mục.'


async def _invoke(arguments):
    return check(arguments)


def add_to(tools: list, route: dict) -> None:
    """Gắn `naota_plan` vào cặp (tools, route) mà mcp_hub.discover_all dựng cho engine API.

    Gọi lại lần nữa không thêm bản sao."""
    if NAME not in route:
        tools.append(
            dict(fn=NAME, server='naota', name=NAME, description=DESCRIPTION, schema=SCHEMA)
        )
        route[NAME] = {'call': _invoke, **_ROUTE_META}
