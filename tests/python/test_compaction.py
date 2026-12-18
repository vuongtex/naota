"""Test nén hội thoại dài engine API. Chạy tay / CI:

    python tests/run.py compaction

Không cần API key, không chạm mạng (api_stream giả). Phủ: trim_history giữ run
system dẫn đầu, migration cột compact cho DB cũ, seed_messages chèn tóm tắt,
maybe_compact nén đúng ngưỡng + gộp tóm tắt cũ + không phá khi provider lỗi."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import asyncio
import os
import sqlite3
import sys
import tempfile
from pathlib import Path


import compaction  # noqa: E402
from sessions import SessionStore  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok  ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


# == 1. trim_history ==
verify('trim: rỗng an toàn', compaction.trim_history([]) == [])
short = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'u'}]
verify('trim: ngắn giữ nguyên', compaction.trim_history(short) is short)

msgs_val = [{'role': 'system', 'content': 'sys'}, {'role': 'system', 'content': 'tóm tắt nén'}]
for idx in range(20):
    msgs_val.append({'role': 'user' if idx % 2 == 0 else 'assistant', 'content': f'm{idx}'})
output = compaction.trim_history(msgs_val, max_msgs=12)
verify(
    'trim: giữ CẢ 2 system dẫn đầu (system prompt + tóm tắt)',
    [mat['content'] for mat in output[:2]] == ['sys', 'tóm tắt nén'],
)
verify('trim: tail đúng cửa sổ', len(output) <= 2 + 12)
verify('trim: tail mở đầu bằng user', output[2]['role'] == 'user')
verify('trim: không mutate input', len(msgs_val) == 22)

# == 2. Migration DB cũ (chưa có cột compact) ==
scratch = Path(tempfile.mkdtemp(prefix='naota-compacttest-'))
prior_database = scratch / 'old.db'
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
link.commit()
link.close()
repo = SessionStore(db_path=prior_database)
sess_id = repo.create_session(brain='brain')
repo.set_compact(sess_id, 'tóm tắt thử', 4)
sess_val = repo.get_session(sess_id)
verify(
    'migration: DB cũ thêm cột + set/get compact chạy',
    sess_val.get('compact_summary') == 'tóm tắt thử' and sess_val.get('compact_count') == 4,
)

# == 3. seed_messages ==
store2_val = SessionStore(db_path=scratch / 's2.db')
sid2_val = store2_val.create_session(brain='brain')
unparsed = [
    {'role': 'user' if idx % 2 == 0 else 'assistant', 'content': f'm{idx}'} for idx in range(10)
]
verify(
    'seed: chưa nén → giữ nguyên',
    compaction.seed_messages(store2_val, sid2_val, unparsed) is unparsed,
)
store2_val.set_compact(sid2_val, 'đã bàn về X, chốt Y', 6)
seeded_val = compaction.seed_messages(store2_val, sid2_val, unparsed)
verify('seed: bỏ 6 message đầu đã phủ', len(seeded_val) == 1 + 4)
verify(
    'seed: tóm tắt là system message đầu',
    seeded_val[0]['role'] == 'system' and 'đã bàn về X' in seeded_val[0]['content'],
)
verify('seed: message sau tóm tắt đúng mạch', seeded_val[1]['content'] == 'm6')

# == 4. maybe_compact với api_stream giả ==
invocations = []


def stub_flow(text_val):
    async def _handle(prov, key, model, messages, reasoning):
        invocations.append(messages[0]['content'])
        yield {'type': 'meta', 'model': model}
        yield {'type': 'text', 'content': text_val}

    return _handle


async def main() -> None:
    st_val = SessionStore(db_path=scratch / 's3.db')
    text_s = st_val.create_session(brain='brain')
    for idx in range(10):  # 10 message: cut = 10-12 < 0 → chưa nén
        st_val.append_message(text_s, 'user' if idx % 2 == 0 else 'assistant', f'nội dung {idx}')
    ret = await compaction.maybe_compact(st_val, text_s, 'openrouter', 'k', 'm', stub_flow('TT1'))
    verify('compact: dưới ngưỡng → không nén', ret is False and not invocations)

    for idx in range(10, 20):  # 20 message: cut = 8 >= min_chunk 6 → nén msgs[0:8]
        st_val.append_message(text_s, 'user' if idx % 2 == 0 else 'assistant', f'nội dung {idx}')
    ret = await compaction.maybe_compact(st_val, text_s, 'openrouter', 'k', 'm', stub_flow('TT1'))
    sess_val = st_val.get_session(text_s)
    verify('compact: đủ ngưỡng → nén', ret is True)
    verify(
        'compact: lưu summary + count=8',
        sess_val.get('compact_summary') == 'TT1' and sess_val.get('compact_count') == 8,
    )
    verify(
        'compact: prompt chứa nội dung cần nén',
        'nội dung 0' in invocations[-1] and 'nội dung 7' in invocations[-1],
    )

    ret = await compaction.maybe_compact(
        st_val, text_s, 'openrouter', 'k', 'm', stub_flow('TT-thừa')
    )
    verify('compact: ngay sau đó → không nén lại (idempotent)', ret is False)

    for idx in range(20, 26):  # 26 message: cut = 14, 14-8 = 6 → nén tiếp, GỘP tóm tắt cũ
        st_val.append_message(text_s, 'user' if idx % 2 == 0 else 'assistant', f'nội dung {idx}')
    ret = await compaction.maybe_compact(st_val, text_s, 'openrouter', 'k', 'm', stub_flow('TT2'))
    sess_val = st_val.get_session(text_s)
    verify('compact: vòng 2 nén tiếp count=14', ret is True and sess_val.get('compact_count') == 14)
    verify('compact: prompt vòng 2 mang tóm tắt cũ để gộp', 'TT1' in invocations[-1])

    async def failure_flow(prov, key, model, messages, reasoning):
        yield {'type': 'error', 'content': 'provider chết'}

    for idx in range(26, 34):
        st_val.append_message(text_s, 'user' if idx % 2 == 0 else 'assistant', f'nội dung {idx}')
    ret = await compaction.maybe_compact(st_val, text_s, 'openrouter', 'k', 'm', failure_flow)
    sess_val = st_val.get_session(text_s)
    verify(
        'compact: provider lỗi → False, giữ nguyên tóm tắt cũ',
        ret is False
        and sess_val.get('compact_summary') == 'TT2'
        and sess_val.get('compact_count') == 14,
    )


async def prepare_tests_fn() -> None:
    """prepare_history: KHÔNG bỏ câm ngữ cảnh (bug đổi engine Claude→API mất trí
    nhớ)."""
    tmp2 = Path(tempfile.mkdtemp(prefix='naota-prep-'))
    top = [{'role': 'system', 'content': 'SYS'}]

    # (a) Phiên vừa đổi từ Claude CLI sang API: có 30 message trong store,
    # CHƯA có tóm tắt (CLI không nén). Trước đây trim cắt còn 12, bỏ 18
    # message đầu KHÔNG tóm tắt → mất mạch.
    st_val = SessionStore(db_path=tmp2 / 'switch.db')
    text_s = st_val.create_session(brain='brain')
    for idx in range(30):
        st_val.append_message(text_s, 'user' if idx % 2 == 0 else 'assistant', f'm{idx}')
    st_val.append_message(text_s, 'user', 'câu hỏi hiện tại')  # câu user vừa lưu (sẽ bị [:-1] loại)
    unparsed = [
        {'role': mat['role'], 'content': mat['content']}
        for mat in st_val.get_messages(text_s)[:-1]
        if mat['role'] in ('user', 'assistant')
    ]
    output = await compaction.prepare_history(
        top, st_val, text_s, unparsed, 'openrouter', 'k', 'm', stub_flow('TÓM-TẮT')
    )
    contents = ' '.join(mat['content'] for mat in output)
    verify(
        'prepare: đuôi dài + chưa tóm tắt → nén ĐỒNG BỘ, không mất phần đầu',
        'TÓM-TẮT' in contents and output[0]['content'] == 'SYS',
    )
    sess_val = st_val.get_session(text_s)
    verify('prepare: đã tạo tóm tắt nén phủ phần đầu', (sess_val.get('compact_count') or 0) > 0)
    verify(
        'prepare: payload bị chặn kích thước (head + tóm tắt + đuôi gần)', len(output) <= 1 + 1 + 12
    )
    verify(
        'prepare: giữ được các message GẦN nhất nguyên văn',
        any(mat['content'] == 'm29' for mat in output),
    )

    st2 = SessionStore(db_path=tmp2 / 'short.db')
    s2 = st2.create_session(brain='brain')
    for idx in range(10):
        st2.append_message(s2, 'user' if idx % 2 == 0 else 'assistant', f'n{idx}')
    st2.append_message(s2, 'user', 'hỏi tiếp')
    raw2 = [
        {'role': mat['role'], 'content': mat['content']}
        for mat in st2.get_messages(s2)[:-1]
        if mat['role'] in ('user', 'assistant')
    ]
    out2 = await compaction.prepare_history(
        top, st2, s2, raw2, 'openrouter', 'k', 'm', stub_flow('KHÔNG-DÙNG')
    )
    c2 = [mat['content'] for mat in out2]
    verify(
        'prepare: phiên ngắn → giữ nguyên văn TẤT CẢ, không nén',
        out2[0]['content'] == 'SYS'
        and c2.count('KHÔNG-DÙNG') == 0
        and all(f'n{idx}' in c2 for idx in range(10)),
    )


async def memory_tests() -> None:
    """compact_mem: nén lịch sử IN-MEMORY (phiên Telegram) - phần cũ vào tóm
    tắt, KHÔNG cắt câm. Đây là cùng lớp lỗi mất ngữ cảnh đã vá cho dashboard,
    nhưng cho nhánh giữ sess['or'] in RAM."""
    top_sys = {'role': 'system', 'content': 'SYS+ident'}

    memory_invocations = []

    def memory_flow(text_val):
        async def _handle(prov, key, model, messages, reasoning):
            memory_invocations.append(messages[0]['content'])
            yield {'type': 'meta', 'model': model}
            yield {'type': 'text', 'content': text_val}

        return _handle

    memory = [top_sys]
    for idx in range(20):
        memory.append({'role': 'user' if idx % 2 == 0 else 'assistant', 'content': f't{idx}'})
    output = await compaction.compact_mem(memory, 'openrouter', 'k', 'm', memory_flow('MEM-TT'))
    contents = [mat['content'] for mat in output]
    verify('compact_mem: giữ system cố định đầu tiên', output[0]['content'] == 'SYS+ident')
    verify(
        'compact_mem: chèn 1 system tóm tắt sau head',
        output[1]['role'] == 'system'
        and output[1]['content'].startswith(compaction.SUMMARY_HEADER)
        and 'MEM-TT' in output[1]['content'],
    )
    verify('compact_mem: giữ message GẦN nhất nguyên văn', 't19' in contents)
    verify(
        'compact_mem: bỏ nguyên văn message CŨ (t0) - đã vào tóm tắt, không mất câm',
        't0' not in contents and 't0' in memory_invocations[-1] and 't7' in memory_invocations[-1],
    )
    verify('compact_mem: payload bị chặn (head + tóm tắt + <=12 gần)', len(output) <= 1 + 1 + 12)
    verify('compact_mem: đuôi mở đầu bằng user', output[2]['role'] == 'user')
    verify('compact_mem: KHÔNG mutate input', len(memory) == 21)

    mem2_val = list(output)
    for idx in range(20, 28):
        mem2_val.append({'role': 'user' if idx % 2 == 0 else 'assistant', 'content': f't{idx}'})
    out2 = await compaction.compact_mem(mem2_val, 'openrouter', 'k', 'm', memory_flow('MEM-TT2'))
    verify('compact_mem: vòng 2 gộp tóm tắt cũ vào prompt', 'MEM-TT' in memory_invocations[-1])
    verify('compact_mem: vòng 2 ra tóm tắt mới', 'MEM-TT2' in out2[1]['content'])
    verify(
        'compact_mem: vòng 2 vẫn giữ message mới nhất', any(mat['content'] == 't27' for mat in out2)
    )

    earlier = len(memory_invocations)
    short_memory = [top_sys] + [
        {'role': 'user' if idx % 2 == 0 else 'assistant', 'content': f's{idx}'} for idx in range(8)
    ]
    outS = await compaction.compact_mem(short_memory, 'openrouter', 'k', 'm', memory_flow('NOPE'))
    cS = [mat['content'] for mat in outS]
    verify('compact_mem: phiên ngắn → không gọi tóm tắt', len(memory_invocations) == earlier)
    verify(
        'compact_mem: phiên ngắn → giữ nguyên văn tất cả',
        all(f's{idx}' in cS for idx in range(8)) and 'NOPE' not in ' '.join(cS),
    )

    async def memory_failure(prov, key, model, messages, reasoning):
        yield {'type': 'error', 'content': 'provider chết'}

    memory_lengthy = [top_sys]
    for idx in range(20):
        memory_lengthy.append(
            {'role': 'user' if idx % 2 == 0 else 'assistant', 'content': f'e{idx}'}
        )
    outE = await compaction.compact_mem(memory_lengthy, 'openrouter', 'k', 'm', memory_failure)
    verify(
        'compact_mem: provider lỗi → fallback trim, giữ head + chặn kích thước',
        outE[0]['content'] == 'SYS+ident'
        and len(outE) <= 1 + 1 + 12
        and any(mat['content'] == 'e19' for mat in outE),
    )


asyncio.run(main())
asyncio.run(prepare_tests_fn())
asyncio.run(memory_tests())

if _breaks:
    print(f'\nFAIL - {len(_breaks)} test: {_breaks}')
    raise SystemExit(1)
print('\nOK - test_compaction: tất cả pass')
