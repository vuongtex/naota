"""Regression test: OpenAI OAuth/Codex giữ đúng ngữ cảnh giữa các lượt.

Chạy:
    python tests/run.py codex_context

Không gọi mạng, không cần đăng nhập ChatGPT/Codex."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path


import compaction  # noqa: E402
from claude_cli import CodexCLI, _looks_like_codex_resume_error  # noqa: E402
from sessions import SessionStore  # noqa: E402


_breaks = []


def verify(label, predicate) -> None:
    print(('ok  ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


with tempfile.TemporaryDirectory(prefix='naota-codex-context-') as scratch:
    tmp_path = Path(scratch)

    prior_database = tmp_path / 'old.db'
    link = sqlite3.connect(str(prior_database))
    link.executescript("""
    CREATE TABLE sessions (
        id TEXT PRIMARY KEY, title TEXT, brain TEXT NOT NULL DEFAULT 'brain',
        engine TEXT, model TEXT, cli_session_id TEXT,
        created_at REAL NOT NULL, updated_at REAL NOT NULL,
        msg_count INTEGER NOT NULL DEFAULT 0, parent_session_id TEXT,
        archived INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        role TEXT NOT NULL, content TEXT, ts REAL NOT NULL, tool_calls_json TEXT
    );
    """)
    link.close()
    repo = SessionStore(db_path=prior_database)
    sess_id = repo.create_session(brain='brain', engine='codex', model='gpt-test')
    repo.set_cli_session_id(sess_id, 'claude-session')
    repo.set_codex_thread_id(sess_id, 'codex-thread')
    record = repo.get_session(sess_id)
    verify(
        'migration: thêm codex_thread_id cho DB cũ', record.get('codex_thread_id') == 'codex-thread'
    )
    verify('schema: Codex/Claude giữ id riêng', record.get('cli_session_id') == 'claude-session')
    repo.clear_codex_thread_id(sess_id)
    verify(
        'đổi provider: vô hiệu hóa thread Codex stale',
        repo.get_session(sess_id).get('codex_thread_id') is None,
    )
    repo._conn.close()

    cli_val = CodexCLI(cwd=scratch, model='gpt-test', instructions='Bạn là Naota.')
    cli_val.cli_path = 'codex'
    cli_val.profile = 'naota'
    brand_new_params = cli_val._build_args()
    verify(
        'argv: lượt mới không có resume',
        'resume' not in brand_new_params and brand_new_params[-1] == '-',
    )
    cli_val.session_id = '0199a213-81c0-7800-8aa1-bbab2a035a53'
    resume_params = cli_val._build_args()
    verify(
        'argv: resume đúng thread id',
        resume_params[-3:] == ['resume', '0199a213-81c0-7800-8aa1-bbab2a035a53', '-'],
    )
    verify('argv: resume vẫn bật JSONL', '--json' in resume_params)

    stub_frames = [
        {'type': 'thread.started', 'thread_id': 'thread-from-jsonl'},
        {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Đã nhớ.'}},
        {
            'type': 'turn.completed',
            'usage': {'input_tokens': 378930, 'cached_input_tokens': 308480, 'output_tokens': 3},
        },
    ]
    program_text = 'import json\n' + '\n'.join(
        f'print(json.dumps({json.dumps(ev, ensure_ascii=False)}), flush=True)' for ev in stub_frames
    )
    parser_cli_val = CodexCLI(cwd=scratch)
    parser_cli_val.cli_path = sys.executable
    parser_cli_val._build_args = lambda: [sys.executable, '-c', program_text]

    async def gather():
        return [signal async for signal in parser_cli_val.query('Câu hiện tại')]

    decoded = asyncio.run(gather())
    verify(
        'JSONL: phát session ngay khi thread.started',
        any(
            exc.get('type') == 'session' and exc.get('session_id') == 'thread-from-jsonl'
            for exc in decoded
        ),
    )
    last = next((exc for exc in decoded if exc.get('type') == 'final'), {})
    verify('JSONL: final giữ thread id', last.get('session_id') == 'thread-from-jsonl')
    verify('JSONL: giữ nội dung assistant', last.get('content') == 'Đã nhớ.')
    verify(
        'JSONL: input_tokens đã gồm cache, không cộng cached_input_tokens lần nữa',
        last.get('tokens_in') == 378930 and last.get('tokens_out') == 3,
    )

    history_val = [
        {'role': 'user', 'content': 'Tên dự án là Sao Mai.'},
        {'role': 'assistant', 'content': 'Tôi đã ghi nhớ tên Sao Mai.'},
    ]
    cue = compaction.codex_bootstrap_prompt(history_val, 'Tên dự án là gì?', max_chars=4000)
    verify('bootstrap: có lịch sử hai vai', '<User>' in cue and '<Naota>' in cue)
    verify('bootstrap: giữ yêu cầu hiện tại', cue.endswith('Tên dự án là gì?'))
    verify('bootstrap: không vượt trần khi current ngắn', len(cue) <= 4000)

    huge = [
        {'role': 'user', 'content': 'cũ-' + ('x' * 5000)},
        {'role': 'assistant', 'content': 'mới-' + ('y' * 1200)},
    ]
    clipped = compaction.codex_bootstrap_prompt(huge, 'tiếp tục', max_chars=2200)
    verify(
        'bootstrap: cắt phần cũ, giữ phần mới',
        'mới-' in clipped and 'older history left out' in clipped,
    )

    verify(
        'fallback: nhận diện thread không tồn tại',
        _looks_like_codex_resume_error('Failed to resume: thread not found'),
    )
    verify(
        'fallback: không nuốt lỗi auth',
        not _looks_like_codex_resume_error('Authentication token expired'),
    )


if _breaks:
    print(f'\n{len(_breaks)} test(s) FAILED')
    raise SystemExit(1)
print('\nAll Codex context tests passed.')
