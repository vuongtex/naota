"""Chat Codex cũ mất rollout cục bộ thì dựng lại ngữ cảnh từ lịch sử, không báo
lỗi mãi.

    python tests/run.py codex_mat_rollout      (KHÔNG mạng, Codex giả)

Lỗi đã gặp: chuyển máy/VPS xong, chat Codex cũ lỗi mãi với

    thread/resume failed: no rollout found for thread id <id> (code -32600)

trong khi chat mới cùng model chạy tốt. Hai chỗ hở, cả hai đều đúng như issue
chỉ ra:
  1. `_looks_like_codex_resume_error` trả False cho câu này (nó tìm "not found", "failed to
     resume", mà câu là "no rollout found", "resume failed").
  2. Lỗi chỉ có trên stderr (Codex thoát trước khi phát sự kiện JSON nào) đi thẳng thành `error`
     không có cờ `resume_failed`, nên caller không kích hoạt dựng lại từ lịch sử SQLite.

Điều được ghim (đúng các ca issue đề nghị):
  - câu lỗi của issue, cả qua stderr lẫn sự kiện JSON, được gắn `resume_failed`;
  - chỉ khi lượt này THẬT SỰ resume (có thread cũ), chat mới thì không;
  - lỗi đăng nhập, hạn mức, mạng, model không bị coi là mất rollout (tránh chạy lại vô ích).
  Việc dựng lại đúng một lần nằm ở caller (`_consume_codex`, `_nuot_codex`): lượt dựng lại không
  còn thread cũ nên không thể lặp."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import sys
import tempfile

from claude_cli import CodexCLI, _looks_like_codex_resume_error

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

_breaks = []


def verify(label, predicate, specifics='') -> None:
    print(('ok   ' if predicate else 'FAIL ') + label + ('' if predicate else f'  [{specifics!r}]'))
    if not predicate:
        _breaks.append(label)


ISSUE_val = 'thread/resume failed: no rollout found for thread id 0199-abc (code -32600)'

# == 1. Bộ nhận diện ==
verify('câu lỗi của issue là mất rollout', _looks_like_codex_resume_error(ISSUE_val))
verify('mẫu cũ vẫn nhận', _looks_like_codex_resume_error('Failed to resume: thread not found'))
for khac in (
    'Authentication token expired',
    '401 Unauthorized: please log in again before resuming the thread',
    "You've hit your usage limit. Try again later (session 3)",
    'stream error: network connection lost while loading thread',
    'model gpt-9 not found',
    "Codex lỗi (exit 1):\nerror: unexpected argument '--foo' found",
):
    verify(f'không coi là mất rollout: {khac[:50]!r}', not _looks_like_codex_resume_error(khac))


# == 2. Qua CodexCLI với tiến trình giả ==
def chay_fn(err_stream_text, conv_id, stdout_frames=()):
    rows = ['import json, sys']
    rows += [f'print(json.dumps({json.dumps(ev)}), flush=True)' for ev in stdout_frames]
    rows += [f'sys.stderr.write({json.dumps(err_stream_text + chr(10))})', 'sys.exit(1)']
    cli_val = CodexCLI(cwd=tempfile.gettempdir())
    cli_val.session_id = conv_id
    cli_val.cli_path = sys.executable
    cli_val._build_args = lambda: [sys.executable, '-c', '\n'.join(rows)]

    async def gom_fn():
        return [exc async for exc in cli_val.query('tiếp tục')]

    return [exc for exc in asyncio.run(gom_fn()) if exc.get('type') == 'error']


loi_val = chay_fn(ISSUE_val, '0199-abc')
verify(
    'stderr-only: lỗi mất rollout gắn resume_failed',
    len(loi_val) == 1 and loi_val[0].get('resume_failed') is True,
    loi_val,
)
verify(
    'stderr-only: vẫn giữ câu lỗi gốc để chẩn đoán',
    bool(loi_val) and 'no rollout found' in loi_val[0]['content'],
)

loi_val = chay_fn(ISSUE_val, None)
verify(
    'chat mới (không resume) thì không gắn cờ',
    len(loi_val) == 1 and not loi_val[0].get('resume_failed'),
    loi_val,
)

loi_val = chay_fn('Error: 401 Unauthorized. Please log in.', '0199-abc')
verify(
    'stderr-only: lỗi đăng nhập không gắn cờ',
    len(loi_val) >= 1 and not any(exc.get('resume_failed') for exc in loi_val),
    loi_val,
)

loi_val = chay_fn('', '0199-abc', stdout_frames=[{'type': 'error', 'message': ISSUE_val}])
verify(
    'sự kiện JSON: lỗi mất rollout gắn resume_failed',
    any(exc.get('resume_failed') for exc in loi_val),
    loi_val,
)

print()
if _breaks:
    print(f'ĐỎ {len(_breaks)} mục: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('Tất cả xanh.')
