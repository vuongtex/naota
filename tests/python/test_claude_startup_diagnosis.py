"""A Claude Code startup timeout must say the real number and the real culprit.

    python tests/run.py claude_startup_diagnosis

No network, no engine spawn.

Case (a customer bot on a Zalo personal account): every reply died after exactly
5 minutes with "Claude Code không khởi động xong trong trần cho phép ...". Two
lies in that message, both covered here:

  1. "trần cho phép" instead of "300s". `ap_tran_khoi_dong` writes the SDK env var itself on the
     first turn, so from the second turn it sees the var, assumes the USER set it and returns
     None, and the error text lost its number.
  2. "almost always a data source (MCP)" was a guess. Naota never looked at what `claude` printed
     and never recorded whether `claude` reached the hub at all, so the message could not tell
     "hub too slow" from "claude never got that far (login, network, update)".

The hub-side trace lives in `hub_trace`, the diagnosis in `claude_sdk_engine`."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import contextlib
import io
import os
import re
import sys
import time

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


import claude_sdk_engine as eng  # noqa: E402
import hub_trace  # noqa: E402
import mcp_hub  # noqa: E402

deadline = Exception('Control request timeout: initialize')
# The dashboard card cuts last_error at 160 characters
# (dashboard/chatbots.js), so the verdict has to be inside that window or the
# owner never sees it.
screen_ui_trimmed = 160


def _clean_env_fn() -> None:
    os.environ.pop('NAOTA_CLAUDE_INIT_TIMEOUT', None)
    os.environ.pop('CLAUDE_CODE_STREAM_CLOSE_TIMEOUT', None)


def center(called_val=True, bootstrap_s=None, seq_s=None, queued=None, queued_s=0.0):
    return {
        'called': called_val,
        'init_s': bootstrap_s,
        'list_s': seq_s,
        'pending': queued,
        'pending_s': queued_s,
    }


def diag_fn(center_summary=None, attached_val=True, err_stream=None):
    return {
        'hub_attached': attached_val,
        'hub': center_summary or center(),
        'stderr': err_stream or [],
    }


# ------------------------------------ 1. The number survives the second turn
# ------------------------------------
_clean_env_fn()
initial = eng.ap_tran_khoi_dong()
other = eng.ap_tran_khoi_dong()  # what the second chat turn really gets
verify('first turn reports 300s', initial == 300.0)
verify('second turn returns None (env already there) - the trigger of the bug', other is None)
msg2_val = eng.loi_de_hieu(deadline, other)
verify('second turn error still names 300s', '300s' in msg2_val)
verify("second turn error no longer says 'trần cho phép'", 'trần cho phép' not in msg2_val)

_clean_env_fn()
os.environ['CLAUDE_CODE_STREAM_CLOSE_TIMEOUT'] = '123000'  # the user set the SDK var themselves
verify(
    'a user-set SDK limit is named too (123s)',
    '123s' in eng.loi_de_hieu(deadline, eng.ap_tran_khoi_dong()),
)
_clean_env_fn()
verify(
    "nothing known at all still reads fine, never 'None'", 'None' not in eng.loi_de_hieu(deadline)
)


# ------------------------------------ 2. hub_trace: did claude reach the hub,
# and how long did it take? ------------------------------------
t0_val = time.time()
verify('tools/call is not tracked', hub_trace.begin('tools/call') is None)
verify('nothing recorded yet -> not called', hub_trace.since(t0_val)['called'] is False)

ev_bootstrap = hub_trace.begin('initialize')
hub_trace.end(ev_bootstrap)
ev_seq = hub_trace.begin('tools/list')
text_s = hub_trace.since(t0_val)
verify('initialize recorded with a duration', text_s['called'] and text_s['init_s'] is not None)
verify(
    'tools/list still running is reported as pending',
    text_s['list_s'] is None and text_s['pending'] == 'tools/list',
)
hub_trace.end(ev_seq)
text_s = hub_trace.since(t0_val)
verify(
    'finished tools/list gets its duration, nothing pending',
    text_s['list_s'] is not None and text_s['pending'] is None,
)
verify(
    'requests older than the turn start are ignored',
    hub_trace.since(time.time() + 1)['called'] is False,
)

t1_val = time.time()
asyncio.run(
    mcp_hub._handle_one_traced(
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}}, 'full'
    )
)
verify('mcp_hub records an initialize request', hub_trace.since(t1_val)['called'])
_center_code_text = (SERVER / 'mcp_hub.py').read_text(encoding='utf-8')
_content = _center_code_text.split('async def tra_loi_jsonrpc')[1].split('# ====')[0]
verify(
    'tra_loi_jsonrpc goes through the traced handler only',
    '_handle_one_traced(' in _content and 'await _handle_one(' not in _content,
)


# ------------------------------------ 3. The message states the culprit,
# verdict first ------------------------------------
m_never_val = eng.loi_de_hieu(deadline, 300.0, diag_fn(center(called_val=False)))
verify(
    'never reached the hub: says so inside the visible window',
    'chưa hề gọi' in m_never_val[:screen_ui_trimmed],
)
verify(
    'never reached the hub: does NOT send the owner to switch off MCP sources',
    'tắt nó đi' not in m_never_val and 'trang Kết nối' not in m_never_val,
)
verify('never reached the hub: points at the login (Models page)', 'Models' in m_never_val)

m_sluggish = eng.loi_de_hieu(deadline, 300.0, diag_fn(center(bootstrap_s=0.1, seq_s=140.0)))
verify(
    'hub answered after 140s: verdict in the visible window, with the number',
    'trả quá chậm' in m_sluggish[:screen_ui_trimmed] and '140s' in m_sluggish,
)
verify(
    'hub slow: the MCP advice (Connections page, Check) is back',
    'trang Kết nối' in m_sluggish and 'NAOTA_CLAUDE_INIT_TIMEOUT' in m_sluggish,
)

m_pend = eng.loi_de_hieu(
    deadline, 300.0, diag_fn(center(bootstrap_s=0.1, queued='tools/list', queued_s=290.0))
)
verify('hub never answered: says it did not answer', 'chưa trả lời' in m_pend[:screen_ui_trimmed])
verify('hub never answered: MCP advice present', 'trang Kết nối' in m_pend)

m_speedy = eng.loi_de_hieu(deadline, 300.0, diag_fn(center(bootstrap_s=0.1, seq_s=2.0)))
verify(
    'hub answered fast: says it is fine, with the number',
    'trả lời bình thường' in m_speedy[:screen_ui_trimmed] and '2s' in m_speedy,
)
verify('hub answered fast: does NOT blame MCP sources', 'trang Kết nối' not in m_speedy)
verify(
    'hub answered fast: raising the limit is not suggested',
    'NAOTA_CLAUDE_INIT_TIMEOUT' not in m_speedy,
)

m_none_val = eng.loi_de_hieu(deadline, 300.0, diag_fn(attached_val=False))
verify('no hub in this run: says so', 'không đấu' in m_none_val[:screen_ui_trimmed])

m_failure = eng.loi_de_hieu(
    deadline,
    300.0,
    diag_fn(center(called_val=False), err_stream=['x' * 500, 'Error: not logged in']),
)
verify('what claude printed is shown', 'Error: not logged in' in m_failure)
verify('an over-long stderr line is cut', 'x' * 200 not in m_failure)
verify('the whole message stays short enough to read', len(m_failure) < 800)

for ten, text_s in (
    ('never', m_never_val),
    ('slow', m_sluggish),
    ('pending', m_pend),
    ('fast', m_speedy),
    ('no hub', m_none_val),
    ('stderr', m_failure),
):
    verify(f"'{ten}' message has no em/en dash", '\u2014' not in text_s and '\u2013' not in text_s)
    verify(
        f"'{ten}' message no longer claims 'gần như luôn là do nguồn dữ liệu'",
        'Gần như luôn' not in text_s,
    )

verify(
    'no diagnosis at all keeps the old generic hint (nothing to base a verdict on)',
    'trang Kết nối' in eng.loi_de_hieu(deadline, 300.0),
)


# ------------------------------------ 4. Engine: collect stderr, build the
# diagnosis, hand it over ------------------------------------
exc = eng.ClaudeSDK(tag='t')
buf_val = io.StringIO()
with contextlib.redirect_stderr(buf_val):
    exc._on_stderr('hello from claude\n')
verify('stderr line is kept in the tail', exc._stderr_tail[-1] == 'hello from claude')
verify('stderr line is still echoed to the server log', 'hello from claude' in buf_val.getvalue())
for idx in range(100):
    with contextlib.redirect_stderr(io.StringIO()):
        exc._on_stderr(f'line {idx}')
verify('the tail is bounded', len(exc._stderr_tail) <= 40)

e2_val = eng.ClaudeSDK(tag='t')
t2_val = time.time()
ev_val = hub_trace.begin('initialize')
hub_trace.end(ev_val)
e2_val._stderr_tail.append('boom')
entry2 = e2_val._startup_diagnosis(t2_val)
verify('diagnosis carries the hub summary', entry2['hub']['called'] is True)
verify('diagnosis carries the stderr tail', entry2['stderr'] == ['boom'])

_code_text = (SERVER / 'claude_sdk_engine.py').read_text(encoding='utf-8')
_question = _code_text.split('async def query')[1]
verify(
    'query() asks for the diagnosis only on the initialize timeout',
    'Control request timeout: initialize' in _question and '_startup_diagnosis(' in _question,
)
verify(
    'query() hands the diagnosis to loi_de_hieu',
    re.search(r'loi_de_hieu\(e, tran_init, \w+\)', _question) is not None,
)
verify('query() writes the full detail to the server log', '[claude init timeout]' in _question)
verify('options register the stderr collector', 'kw["stderr"] = self._on_stderr' in _code_text)


if _breaks:
    print(f'\nFAIL - test_claude_startup_diagnosis: {len(_breaks)} lỗi: {_breaks}')
    raise SystemExit(1)
print('\nOK - test_claude_startup_diagnosis: tất cả pass')
