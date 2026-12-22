"""Two store calls that used to block the event loop now run in a worker thread.

Run by hand or in CI:

    python tests/run.py off_loop_store_calls

1. `improvement_loops.file_inbox_entry` reads the asking chat's session (SQLite) to learn its
   channel and whether the partner is muted.
2. `scheduler_glue.incident_retry_kanban` moves a Kanban job back to ready (a disk write).

Both still give the same answer as before; the store is simply called from another thread.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
import asyncio
import sys
import threading
from types import SimpleNamespace

import improvement_loops  # noqa: E402
import scheduler_glue  # noqa: E402

_fails = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _fails.append(name)


# ---- 1. file_inbox_entry ----
seen = {}
loop_thread = threading.get_ident()


class FakeSessions:
    def get_session(self, sid):
        seen['session_thread'] = threading.get_ident()
        return {'channel': 'agent:sales', 'muted': True}


def fake_add(body, **fields):
    seen['added'] = fields
    return {'id': 'e1', 'title': fields.get('title') or 't', 'summary': ''}


async def fake_after(item, verdict, sid, body, **kw):
    seen['after'] = kw


saved = (improvement_loops._deps, improvement_loops.inbox.add, improvement_loops._after_filing,
         improvement_loops._has_unread_dot)
improvement_loops._deps = SimpleNamespace(
    session_store=lambda: FakeSessions(),
    partner_muted=lambda row: bool(row.get('muted')),
)
improvement_loops.inbox.add = fake_add
improvement_loops._after_filing = fake_after
improvement_loops._has_unread_dot = lambda sid, channel: False
try:
    item = asyncio.run(improvement_loops.file_inbox_entry(
        'web:abc123', 'Job finished', source='kanban', label='x',
        decision={'verdict': 'loud', 'level': 'normal', 'group': 'jobs'},
    ))
    check('file_inbox_entry trả về mục đã lưu', isinstance(item, dict) and item.get('id') == 'e1')
    check('đọc phiên chạy ở luồng khác, không chặn vòng sự kiện',
          seen.get('session_thread') not in (None, loop_thread))
    added = seen.get('added') or {}
    check('kênh của phiên vẫn tới được hộp thư', added.get('channel') == 'agent:sales')
    check('đối tác bị tắt tiếng vẫn được đánh dấu im lặng', added.get('read') is True
          and (seen.get('after') or {}).get('muted') is True)

    # a broken store is still swallowed, the entry is still filed
    class Broken:
        def get_session(self, sid):
            raise RuntimeError('disk gone')

    improvement_loops._deps = SimpleNamespace(session_store=lambda: Broken(),
                                              partner_muted=lambda row: False)
    seen.clear()
    item = asyncio.run(improvement_loops.file_inbox_entry(
        'web:abc123', 'Job finished', decision={'verdict': 'loud', 'level': 'normal'}))
    check('kho phiên lỗi không làm mất mục hộp thư', isinstance(item, dict) and 'added' in seen)
    check('kho phiên lỗi thì kênh để trống như cũ', (seen.get('added') or {}).get('channel') == '')
finally:
    (improvement_loops._deps, improvement_loops.inbox.add, improvement_loops._after_filing,
     improvement_loops._has_unread_dot) = saved

# ---- 2. incident_retry_kanban ----
moves = []


class FakeTasks:
    def __init__(self, answer):
        self.answer = answer

    def move(self, job_id, status, reason=''):
        moves.append((job_id, status, reason, threading.get_ident()))
        return self.answer


saved_deps = scheduler_glue._deps
try:
    scheduler_glue._deps = SimpleNamespace(
        tasks_feature=lambda: SimpleNamespace(store=FakeTasks(True)))
    outcome = asyncio.run(scheduler_glue.incident_retry_kanban({'ref': 'job-7'}))
    check('thử lại Kanban thành công trả về như cũ', outcome == (True, 'moved back to ready'))
    check('chuyển job đúng id, đúng trạng thái',
          moves and moves[-1][:3] == ('job-7', 'ready', 'incident retry by Naota Core'))
    check('kho Kanban được gọi ở luồng khác', moves and moves[-1][3] != loop_thread)

    scheduler_glue._deps = SimpleNamespace(
        tasks_feature=lambda: SimpleNamespace(store=FakeTasks(False)))
    outcome = asyncio.run(scheduler_glue.incident_retry_kanban({}))
    check('không chuyển được thì báo như cũ', outcome == (False, 'could not move the job'))
    check('ref trống vẫn gửi chuỗi rỗng', moves[-1][0] == '')
finally:
    scheduler_glue._deps = saved_deps

if _fails:
    print(f'\nFAIL - test_off_loop_store_calls: {len(_fails)} lỗi: {_fails}')
    sys.exit(1)
print('\nOK - test_off_loop_store_calls: tất cả pass')
