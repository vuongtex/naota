"""Bảy chỗ còn lại mà hai bản dispatch engine trôi lệch nhau (phụ lục spec).

    python tests/run.py dispatch_hai_kenh        (KHÔNG mạng)

Đánh số theo đúng phụ lục để đối chiếu:

  (3)  Telegram không phục hồi khi Codex resume thất bại - mất sạch ngữ cảnh, không dựng lại.
  (4)  `_codex_safe_model` ép model hợp lệ nhưng KHÔNG ghi lại, và không báo user model đã đổi.
  (5)  Sự kiện `error` đầu tiên huỷ cả lượt Telegram, kể cả khi luồng còn hồi phục được.
       Dashboard coi lỗi là không chí mạng.
  (6)  `compact_mem` chạy trong đường request - phiên dài phải chờ một vòng tóm tắt xong
       mới thấy câu trả lời.
  (8)  Dashboard: khung `response` của nhánh Claude nằm TRONG handler `final`, không có
       `final` thì không có `response` - bong bóng chat treo mãi.
  (9)  Nhánh Codex truyền `written=[]` cho `collect_turn_files`, trong khi nhánh Claude có
       thu đường dẫn Write/NotebookEdit. File Codex ghi ra chỉ được đính kèm nếu đường dẫn
       tình cờ xuất hiện trong câu trả lời.
  (10) Không có bản tương ứng của `store.clear_codex_thread_id`: đổi provider sang Claude rồi
       quay lại là resume một luồng Codex chưa hề thấy các lượt ở giữa.

Lỗi 3, 4, 5, 6, 9, 10 test bằng cách gọi THẲNG `_tg_answer` thật với engine giả
(đo hành vi). Lỗi 8 nằm trong hàm lồng bên trong `@app.websocket("/ws")` nên
không gọi thẳng được - test bằng AST, khẳng định đúng hai điều tạo nên lỗi:
khung `response` KHÔNG nằm trong vòng lặp sự kiện, và vòng lặp có tích luỹ phần
text đã stream để còn cái mà trả khi luồng đứt giữa chừng."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import ast
import asyncio
import os
import sys
import tempfile
import time

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-dispatch-'))

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import channel_context  # noqa: E402
import main  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


knowledge = tempfile.mkdtemp(prefix='naota-dispatch-brain-')
_THAT_val = channel_context.collect_turn_files  # bản THẬT (lỗi 9 cần chạy bộ lọc thật)


class KhoGia:
    def __init__(self) -> None:
        self.sessions, self.messages = {}, []

    def get_or_create(self, session_id, *, brain, engine, model):
        sid = session_id or f'sid-{len(self.sessions) + 1}'
        record2 = self.sessions.setdefault(sid, {'id': sid, 'msg_count': 0})
        record2.update({'engine': engine, 'updated_at': time.time()})
        return sid

    def create_session(self, *, brain=None, engine=None, model=None, channel='web', **kw):
        # Vỏ Telegram xoay phiên nên nó mở phiên MỚI qua đường này, không còn
        # đi qua get_or_create(None, ...) nữa.
        sid = f'sid-{len(self.sessions) + 1}'
        self.sessions[sid] = {
            'id': sid,
            'engine': engine,
            'channel': channel,
            'updated_at': time.time(),
            'msg_count': 0,
        }
        return sid

    def archive_stale(self, channel, before_ts):
        return 0

    def get_session(self, sid):
        return self.sessions.get(sid)

    def get_messages(self, sid):
        return [{'role': ret, 'content': ch2} for s, ret, ch2 in self.messages if s == sid]

    def append_message(self, sid, role, content, tool_calls=None):
        self.messages.append((sid, role, content))
        record2 = self.sessions.setdefault(sid, {'id': sid, 'msg_count': 0})
        record2['msg_count'] = record2.get('msg_count', 0) + 1
        record2['updated_at'] = time.time()
        return len(self.messages)

    def auto_title(self, sid, first_user_message) -> None:
        return None

    def set_cli_session_id(self, sid, v) -> None:
        pass

    def set_codex_thread_id(self, sid, v) -> None:
        pass

    def clear_codex_thread_id(self, sid) -> None:
        pass


def lap_gia_fn(prov, category, key, model, *, that_gather=False):
    """Thay phụ thuộc ngoài của _tg_answer bằng bản giả. Trả (kho, usage)."""
    kho_val, consumption = KhoGia(), []
    main.get_store = lambda: kho_val
    main._chat_provider = lambda mcfg: (prov, category, key, model)
    main._reasoning_level = lambda mcfg: 'off'
    main._tg_brain = lambda chat_id: knowledge
    main._brain_root = lambda b: knowledge
    main.build_system_prompt = lambda b: 'SYS'
    main._apply_mcp = lambda cli, mode='full', brain=None: None
    main._apply_codex_hub = lambda ccli, root: None
    main.openai_oauth.write_codex_auth = lambda: None
    main.usage_store.record = lambda *a, **k: consumption.append(a)
    main.log_conversation = lambda brain, u, j: None
    main.channel_context.collect_turn_files = _THAT_val if that_gather else (lambda *a, **k: [])

    async def _khong_lich_fn(message, brain) -> None:
        return None

    main._schedule_cancel_action = _khong_lich_fn

    async def _enqueue_fn(brain, conv_sid, user, assistant) -> None:
        return None

    main.learn_feature.enqueue = _enqueue_fn
    return kho_val, consumption


def chay(text_val, dialog='1'):
    return asyncio.run(main._tg_answer(text_val, {'chat_id': dialog}))


def loi_text_fn(kq_val):
    return kq_val.get('text') if isinstance(kq_val, dict) else str(kq_val)


# ------------------------------------ (3) Codex resume hỏng -> dựng lại ngữ
# cảnh từ kho phiên ------------------------------------
class CodexResumeHong:
    """Lần query đầu (đang resume) chết vì rollout mất; lần sau phải chạy được."""

    def __init__(self, **kw) -> None:
        self.cwd = kw.get('cwd')
        self.model = kw.get('model')
        self.instructions = kw.get('instructions')
        self.session_id = 'thread-cu'  # phiên đã có thread -> lượt này là resume
        self.extra_config = []
        self.prompts = []

    def is_available(self):
        return True

    async def query(self, prompt):
        self.prompts.append(prompt)
        if self.session_id:
            yield {'type': 'error', 'content': 'Codex: rollout not found', 'resume_failed': True}
            return
        yield {'type': 'text', 'content': 'Đã khôi phục, doanh thu 250k.'}
        yield {
            'type': 'final',
            'content': 'Đã khôi phục, doanh thu 250k.',
            'session_id': 'thread-moi',
            'tokens_in': 10,
            'tokens_out': 5,
        }


kho_val, consumption = lap_gia_fn('openai-oauth', 'oauth', '', 'gpt-5.5')
main._codex_safe_model = lambda m: 'gpt-5.5'
main._TG_SESS.clear()
_cx = CodexResumeHong(cwd=knowledge, model='gpt-5.5', instructions='SYS')
main._TG_SESS['1'] = {
    'cli': None,
    'codex': _cx,
    'or': None,
    'last': None,
    'sent': set(),
    'brain': None,
}
kho_val.messages.append(('sid-1', 'user', 'câu hỏi cũ'))
kho_val.messages.append(('sid-1', 'assistant', 'câu trả lời cũ'))
main._TG_SESS['1']['sid'] = 'sid-1'
kho_val.sessions['sid-1'] = {'id': 'sid-1'}

kq3 = chay('doanh thu hôm nay?')
verify(
    '(3) resume hỏng: vẫn ra được câu trả lời, không bỏ cuộc', '250k' in (loi_text_fn(kq3) or '')
)
verify('(3) resume hỏng: có thử lại lần hai', len(_cx.prompts) == 2)
verify(
    '(3) resume hỏng: lần hai mang theo ngữ cảnh dựng từ kho phiên',
    len(_cx.prompts) == 2
    and 'KHÔI PHỤC NGỮ CẢNH' in _cx.prompts[1]
    and 'câu trả lời cũ' in _cx.prompts[1],
)


# ------------------------------------ (4) Model bị ép về bản hợp lệ thì phải
# GHI LẠI và BÁO cho user ------------------------------------
class CodexOk:
    def __init__(self, **kw) -> None:
        self.cwd = kw.get('cwd')
        self.model = kw.get('model')
        self.instructions = kw.get('instructions')
        self.session_id = None
        self.extra_config = []
        self.prompts = []
        self.tools = []

    def is_available(self):
        return True

    async def query(self, prompt):
        self.prompts.append(prompt)
        for ev_val in self.tools:
            yield ev_val
        yield {
            'type': 'final',
            'content': 'Xong.',
            'session_id': 'thread-1',
            'tokens_in': 1,
            'tokens_out': 1,
        }


kho_val, consumption = lap_gia_fn('openai-oauth', 'oauth', '', 'gpt-4o')
main._codex_safe_model = lambda m: 'gpt-5.5'
main.CodexCLI = lambda **kw: CodexOk(**kw)
main._TG_SESS.clear()
_ghi_val = []
main._set_main_model = lambda s, p, m: _ghi_val.append((p, m))
main.cfgmod.write_settings = lambda s: _ghi_val.append(('write', None))

kq4 = chay('chào')
t4 = loi_text_fn(kq4) or ''
verify(
    '(4) model không hợp lệ: GHI LẠI model đã ép vào Settings',
    any(gen_item[0] == 'openai-oauth' and gen_item[1] == 'gpt-5.5' for gen_item in _ghi_val)
    and ('write', None) in _ghi_val,
)
verify('(4) model không hợp lệ: BÁO cho user là đã đổi', 'gpt-4o' in t4 and 'gpt-5.5' in t4)
verify('(4) vẫn giữ nguyên câu trả lời thật', 'Xong.' in t4)


# ------------------------------------ (5) Lỗi giữa lượt KHÔNG được huỷ cả
# lượt nếu luồng còn hồi phục ------------------------------------
class CLIChapChon:
    def __init__(self, **kw) -> None:
        self.system_prompt, self.model, self.session_id = '', None, None

    def reset_session(self) -> None:
        self.session_id = None

    async def query(self, prompt):
        yield {'type': 'error', 'content': 'một tool lỗi vặt'}
        yield {'type': 'text', 'content': 'Doanh thu 250k.'}
        yield {
            'type': 'final',
            'content': 'Doanh thu 250k.',
            'session_id': 's1',
            'tokens_in': 5,
            'tokens_out': 5,
            'cost_usd': 0.001,
        }


kho_val, consumption = lap_gia_fn('anthropic-cli', 'cli', '', 'opus')
main.claude_engine = lambda **kw: CLIChapChon(**kw)
main._TG_SESS.clear()
kq5 = chay('doanh thu?')
t5 = loi_text_fn(kq5) or ''
verify('(5) lỗi giữa lượt: KHÔNG nuốt mất câu trả lời', '250k' in t5)
verify('(5) lỗi giữa lượt: vẫn nói cho user biết là có lỗi', 'một tool lỗi vặt' in t5)
verify('(5) lỗi giữa lượt: vẫn ghi Mức dùng', len(consumption) == 1)


class CLIChetHan:
    def __init__(self, **kw) -> None:
        self.system_prompt, self.model, self.session_id = '', None, None

    def reset_session(self) -> None:
        self.session_id = None

    async def query(self, prompt):
        yield {'type': 'error', 'content': 'hết hạn đăng nhập'}


kho_val, consumption = lap_gia_fn('anthropic-cli', 'cli', '', 'opus')
main.claude_engine = lambda **kw: CLIChetHan(**kw)
main._TG_SESS.clear()
kq5b = chay('doanh thu?')
verify(
    '(5) lỗi mà không có chữ nào: vẫn báo lỗi',
    'hết hạn đăng nhập' in loi_text_fn(kq5b) and not isinstance(kq5b, dict),
)


# ------------------------------------ (6) compact_mem phải chạy NỀN, không
# chặn câu trả lời ------------------------------------
kho_val, consumption = lap_gia_fn('openrouter', 'api', 'sk-x', 'x/y')
main._TG_SESS.clear()
_nen = {'xong': False}


async def _interface_gia(
    prov, key, model, messages, reasoning='off', brain=None, force_lazy=False, mode='full', **kw
):  # owner_sid, owner_chat, coding_row
    async def _producer():
        yield {'type': 'text', 'content': 'Trả lời nhanh.'}
        yield {'type': 'usage', 'input': 10, 'output': 5}

    return _producer()


async def _shrink_cham(msgs, prov, key, model, streamer):
    await asyncio.sleep(0.15)
    _nen['xong'] = True
    return list(msgs) + [{'role': 'system', 'content': 'TÓM TẮT'}]


main._api_stream_mcp = _interface_gia
main.compaction.compact_mem = _shrink_cham


async def _do_6_fn():
    kq_val = await main._tg_answer('tổng kết', {'chat_id': '1'})
    som = _nen['xong']  # lúc user đã có câu trả lời, nén xong chưa?
    await asyncio.sleep(0.4)  # nhường cho task nền chạy nốt
    return kq_val, som, _nen['xong']


kq6_val, som6_val, sau6_val = asyncio.run(_do_6_fn())
verify('(6) trả lời user TRƯỚC khi nén xong (không chặn đường request)', som6_val is False)
verify('(6) nhưng việc nén vẫn chạy tới nơi ở nền', sau6_val is True)
verify('(6) câu trả lời không bị ảnh hưởng', 'Trả lời nhanh.' in (loi_text_fn(kq6_val) or ''))
verify(
    '(6) kết quả nén được áp vào lịch sử phiên',
    any((m.get('content') == 'TÓM TẮT') for m in (main._TG_SESS['1']['or'] or [])),
)


# ------------------------------------ (9) File Codex ghi ra phải được đính
# kèm, không cần nhắc trong câu trả lời ------------------------------------
verify(
    '(9) có hàm gom đường dẫn từ payload tool call',
    callable(getattr(channel_context, 'candidate_paths_from_tool', None)),
)

if callable(getattr(channel_context, 'candidate_paths_from_tool', None)):
    gom_val = channel_context.candidate_paths_from_tool
    verify(
        "(9) gom: lấy path trong trường 'changes' của bản vá",
        '/a/b/note.md'
        in gom_val({'type': 'file_change', 'changes': [{'path': '/a/b/note.md', 'kind': 'add'}]}),
    )
    verify(
        "(9) gom: lấy path trong 'arguments' dạng chuỗi JSON",
        'D:\\x\\y.png'
        in gom_val({'type': 'function_call', 'arguments': '{"file_path": "D:\\\\x\\\\y.png"}'}),
    )
    verify(
        '(9) gom: lấy path tương đối trong lệnh shell',
        any(
            p.endswith('attachments/anh.png')
            for p in gom_val(
                {'type': 'command_execution', 'command': 'cp tmp.png attachments/anh.png'}
            )
        ),
    )
    verify(
        '(9) gom: payload không có path thì trả rỗng',
        gom_val({'type': 'command_execution', 'command': 'ls -la'}) == [],
    )
    verify('(9) gom: payload rác không nổ', gom_val(None) == [] and gom_val('abc') == [])

kho_val, consumption = lap_gia_fn('openai-oauth', 'oauth', '', 'gpt-5.5', that_gather=True)
main._codex_safe_model = lambda m: 'gpt-5.5'
main._TG_SESS.clear()
_f9_val = os.path.join(knowledge, 'bao-cao-thang-6.md')
with open(_f9_val, 'w', encoding='utf-8') as handle:
    handle.write('# Báo cáo\n')
os.utime(_f9_val, (time.time(), time.time()))
_cx9_val = CodexOk(cwd=knowledge, model='gpt-5.5', instructions='SYS')
_cx9_val.tools = [
    {
        'type': 'tool_call',
        'name': 'apply_patch',
        'item': {'type': 'file_change', 'changes': [{'path': _f9_val, 'kind': 'update'}]},
    }
]
main.CodexCLI = lambda **kw: _cx9_val
kq9 = chay('viết báo cáo giúp anh')
verify(
    '(9) file Codex vừa ghi được tự đính kèm dù không nhắc trong câu trả lời',
    isinstance(kq9, dict)
    and any(os.path.normcase(p) == os.path.normcase(_f9_val) for p in (kq9.get('files') or [])),
)

# Bản vá trên chỉ có tác dụng thật nếu CodexCLI CHỊU đẩy payload thô lên. Nó
# nằm trong một async generator có spawn tiến trình nên không gọi thẳng được;
# soi bằng AST.
_cc_val = ast.parse((SERVER / 'claude_cli.py').read_text(encoding='utf-8', errors='replace'))
_yields_val = [
    num
    for num in ast.walk(_cc_val)
    if isinstance(num, ast.Yield) and isinstance(num.value, ast.Dict)
]


def _khoa_fn(entry):
    return {k.value for k in entry.keys if isinstance(k, ast.Constant)}


def _la_fn(entry, ten_val):
    for k, v in zip(entry.keys, entry.values):
        if (
            isinstance(k, ast.Constant)
            and k.value == 'type'
            and isinstance(v, ast.Constant)
            and v.value == ten_val
        ):
            return True
    return False


verify(
    '(9) CodexCLI đính payload thô vào sự kiện tool_call',
    any(_la_fn(yval.value, 'tool_call') and 'item' in _khoa_fn(yval.value) for yval in _yields_val),
)
verify(
    '(9) CodexCLI cũng đẩy item lạ (vd bản vá file) lên cho caller moi đường dẫn',
    any(_la_fn(yval.value, 'item') and 'item' in _khoa_fn(yval.value) for yval in _yields_val),
)


# ------------------------------------ (10) Đổi provider sang Claude rồi quay
# lại: KHÔNG resume luồng Codex cũ ------------------------------------
kho_val, consumption = lap_gia_fn('openai-oauth', 'oauth', '', 'gpt-5.5')
main._codex_safe_model = lambda m: 'gpt-5.5'
_cx10_val = CodexOk(cwd=knowledge, model='gpt-5.5', instructions='SYS')
main.CodexCLI = lambda **kw: _cx10_val
main._TG_SESS.clear()
chay('lượt codex')
_cx10_val.session_id = 'thread-1'  # Codex đã mở thread cho phiên này

lap_gia_fn('anthropic-cli', 'cli', '', 'opus')
main.claude_engine = lambda **kw: CLIChapChon(**kw)
chay('lượt claude chen vào')

verify(
    '(10) lượt Claude chen vào -> liên kết thread Codex bị xoá',
    not (
        main._TG_SESS.get('1', {}).get('codex')
        and getattr(main._TG_SESS['1']['codex'], 'session_id', None)
    ),
)


# ------------------------------------ (8) Dashboard: khung `response` không
# được nằm trong vòng lặp sự kiện ------------------------------------
tree = ast.parse((SERVER / 'main.py').read_text(encoding='utf-8', errors='replace'))
do_round = next(
    (
        num
        for num in ast.walk(tree)
        if isinstance(num, (ast.FunctionDef, ast.AsyncFunctionDef)) and num.name == '_do_turn'
    ),
    None,
)
verify('(8) tìm thấy _do_turn', do_round is not None)

if do_round is not None:
    # `cli.query(...)`, or `claude_warm.query(cli, ...)` (the same turn on a warm process).
    vong_val = [
        num
        for num in ast.walk(do_round)
        if isinstance(num, ast.AsyncFor)
        and isinstance(num.iter, ast.Call)
        and isinstance(num.iter.func, ast.Attribute)
        and num.iter.func.attr == 'query'
        and isinstance(num.iter.func.value, ast.Name)
        and (
            num.iter.func.value.id == 'cli'
            or (
                num.iter.func.value.id == 'claude_warm'
                and num.iter.args
                and isinstance(num.iter.args[0], ast.Name)
                and num.iter.args[0].id == 'cli'
            )
        )
    ]
    verify('(8) tìm thấy vòng lặp sự kiện của nhánh Claude', len(vong_val) == 1)
    if len(vong_val) == 1:
        chuoi = [
            num.value
            for num in ast.walk(vong_val[0])
            if isinstance(num, ast.Constant) and isinstance(num.value, str)
        ]
        verify(
            '(8) khung `response` KHÔNG nằm trong vòng lặp (không có `final` vẫn phải có `response`)',
            'response' not in chuoi,
        )
        cong_don = [
            num
            for num in ast.walk(vong_val[0])
            if isinstance(num, ast.AugAssign) and isinstance(num.op, ast.Add)
        ]
        verify(
            '(8) vòng lặp có tích luỹ phần text đã stream để làm phương án dự phòng',
            len(cong_don) >= 1,
        )
    n_response_obj = sum(
        1 for num in ast.walk(do_round) if isinstance(num, ast.Constant) and num.value == 'response'
    )
    verify('(8) mỗi nhánh engine vẫn gửi đúng khung response của nó', n_response_obj >= 4)

print()
if _breaks:
    print(f'FAIL {len(_breaks)} test: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('TẤT CẢ PASS')
