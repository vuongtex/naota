"""Chat tự chuyển đường khi hết lượt (model-routing-spec 6.4).

    python tests/run.py chat_doi_duong

Quyết định: lượt chat hỏng vì hết lượt TRƯỚC khi có chữ hoặc công cụ nào thì
chạy lại ngay bằng đường kế tiếp (tài khoản kế của cùng thẻ, rồi thẻ kế trong
Thứ tự dùng), kèm một dòng "Đang dùng ChatGPT vì Claude hết lượt". Hỏng giữa
chừng thì dừng, có nút "Chạy lại". Đã gọi công cụ thì không bao giờ tự chạy lại
(tránh gửi tin, đăng bài hai lần).

File này đẩy lượt THẬT qua `main.websocket_endpoint` với một Codex CLI giả có
hai tài khoản:
  1. tài khoản 1 hết lượt ngay từ đầu -> lượt chạy lại bằng tài khoản 2, người dùng không thấy lỗi;
  2. tài khoản 1 viết dở rồi hết lượt -> giữ câu trả lời dở, có thẻ "Chạy lại" (không tự chạy);
  3. tài khoản 1 gọi công cụ rồi hết lượt -> không chạy lại bằng đường khác;
và kiểm hàm chọn đường kế tiếp, lượt Telegram, cùng dây nối trong mã nguồn."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-doiduong-'))

from fastapi import WebSocketDisconnect  # noqa: E402

import main  # noqa: E402
import model_routing  # noqa: E402
import plan_accounts  # noqa: E402
from chat_runtime import ChatRuntime  # noqa: E402
from sessions import SessionStore  # noqa: E402

_breaks = []
ceiling = "You've hit your usage limit. Upgrade to Pro or try again later."


def verify(name, predicate, add='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ') + name + (f'  [{add}]' if not predicate and add else '')
    )
    if not predicate:
        _breaks.append(name)


class _WSGia:
    cookies = {}

    def __init__(self, payload) -> None:
        self._payload = json.dumps(payload)
        self.sent = []

    async def accept(self) -> None:
        pass

    async def close(self, code=None) -> None:
        pass

    async def send_text(self, value) -> None:
        self.sent.append(json.loads(value))

    async def receive_text(self):
        if self._payload is not None:
            value, self._payload = self._payload, None
            return value
        for _ in range(400):
            if any(gen_item.get('type') == 'turn_done' for gen_item in self.sent):
                break
            await asyncio.sleep(0.02)
        raise WebSocketDisconnect()


def _codex_gia_fn(kich_ban_val):
    """CodexCLI giả: tài khoản 1 (không có codex_home) chạy `kich_ban`, tài
    khoản 2 trả lời trọn."""
    chay_val = []

    class _CodexGia:
        def __init__(self, cwd=None, model=None, tag=None, instructions=None) -> None:
            self.session_id = None
            self.profile = None
            self.extra_config = []
            self.codex_home = None

        def is_available(self):
            return True

        async def query(self, prompt):
            account_item = 'acc2' if self.codex_home else 'main'
            chay_val.append(account_item)
            if account_item == 'main':
                for ev_val in kich_ban_val:
                    yield ev_val
                return
            yield {'type': 'text', 'content': 'Tài khoản 2 trả lời đây.'}
            yield {
                'type': 'final',
                'content': 'Tài khoản 2 trả lời đây.',
                'tokens_in': 10,
                'tokens_out': 5,
            }

    return _CodexGia, chay_val


def _mcfg_fn():
    return {
        'order': ['openai-oauth'],
        'main': {'provider': 'openai-oauth', 'model': 'gpt-5.6-luna'},
        'accounts': {
            'openai-oauth': [
                {'id': 'main', 'label': '', 'enabled': True},
                {'id': 'acc2', 'label': '', 'enabled': True},
            ]
        },
    }


def _dang_nhap_acc2_fn() -> None:
    directory = plan_accounts.home('openai-oauth', 'acc2')
    (directory / 'auth.json').write_text(
        json.dumps({'tokens': {'access_token': 'x', 'refresh_token': 'y'}}), encoding='utf-8'
    )


def _xoa_nghi_fn() -> None:
    model_routing.clear_rest('openai-oauth', 'main')
    model_routing.clear_rest('openai-oauth', 'acc2')
    main._PIN_LIMITED.pop('openai-oauth', None)


def _chay_mot_luot_fn(mapping, tmpdir, kich_ban_val, sess_id):
    _xoa_nghi_fn()
    _dang_nhap_acc2_fn()
    rt_core = ChatRuntime()
    repo = SessionStore(tmpdir / f'{sess_id}.db')
    sock = _WSGia(
        {'message': 'Tóm tắt giúp anh doanh thu tuần này', 'brain': 'brain', 'session_id': sess_id}
    )
    codex_val, chay_val = _codex_gia_fn(kich_ban_val)
    mcfg_val = _mcfg_fn()
    mapping.setattr(main, '_CHAT_RUNTIME', rt_core)
    mapping.setattr(main, 'get_store', lambda: repo)
    mapping.setattr(main.cfgmod, 'gate_active', lambda: False)
    mapping.setattr(main.cfgmod, 'read_settings', lambda: {'model': mcfg_val})
    mapping.setattr(
        main, '_chat_provider', lambda _cfg: ('openai-oauth', 'oauth', '', 'gpt-5.6-luna')
    )
    mapping.setattr(main, '_routing_connected_ids', lambda _s: ['openai-oauth'])
    mapping.setattr(main, '_reasoning_level', lambda _cfg: 'off')
    mapping.setattr(main, '_codex_safe_model', lambda m: m or 'gpt-5.6-luna')
    mapping.setattr(main, 'build_system_prompt', lambda *a, **k: 'system')
    mapping.setattr(main.channel_context, 'build_channel_block', lambda *a, **k: '')
    mapping.setattr(main, 'claude_engine', lambda **_kw: SimpleNamespace(session_id=None))
    mapping.setattr(main, 'CodexCLI', codex_val)
    mapping.setattr(main, '_apply_codex_hub', lambda *a, **k: None)
    mapping.setattr(main.openai_oauth, 'write_codex_auth', lambda *a, **k: None)
    mapping.setattr(main, '_schedule_registry_discovery_shadow', lambda *a, **k: None)
    mapping.setattr(main, 'log_conversation', lambda *a, **k: None)
    mapping.setattr(main.usage_store, 'record', lambda *a, **k: None)

    async def khong_lam_gi_fn(*_a, **_k) -> None:
        return None

    mapping.setattr(main, '_schedule_cancel_action', khong_lam_gi_fn)
    mapping.setattr(main.learn_feature, 'enqueue', khong_lam_gi_fn)

    async def chay_luot_fn() -> None:
        await main.websocket_endpoint(sock)
        for _ in range(60):
            if rt_core.get_job(sess_id) is None:
                break
            await asyncio.sleep(0.02)

    asyncio.run(chay_luot_fn())
    main.limit_resume.REGISTRY.cancel(sess_id)
    return sock, repo, chay_val


def _cua_fn(sock, loai_val):
    return [gen_item for gen_item in sock.sent if gen_item.get('type') == loai_val]


def main_test_fn(mapping, scratch) -> None:
    # == 1. hết lượt trước chữ nào: chạy lại ngay bằng tài khoản 2 ==
    sock, repo, chay_val = _chay_mot_luot_fn(
        mapping, scratch, [{'type': 'error', 'content': ceiling}], 'phien-a'
    )
    verify(
        'tài khoản 1 chạy trước, rồi tài khoản 2 chạy lại đúng lượt đó',
        chay_val == ['main', 'acc2'],
        str(chay_val),
    )
    doi_val = _cua_fn(sock, 'reroute')
    verify('có MỘT dòng báo đổi đường', len(doi_val) == 1, str(doi_val))
    if doi_val:
        ch2 = doi_val[0].get('content') or ''
        verify(
            'dòng báo nói rõ đang dùng gì và vì sao',
            'ChatGPT' in ch2 and '2' in ch2 and '1' in ch2,
            ch2,
        )
        verify('dòng báo không có gạch ngang dài', '\u2014' not in ch2 and '–' not in ch2)
    verify(
        'người dùng không thấy bong bóng lỗi hết lượt',
        not _cua_fn(sock, 'error'),
        str(_cua_fn(sock, 'error')),
    )
    verify('không có thẻ hẹn chạy lại', not _cua_fn(sock, 'resume'))
    response_obj = [
        gen_item
        for gen_item in _cua_fn(sock, 'response')
        if (gen_item.get('content') or '').strip()
    ]
    verify(
        'câu trả lời là của tài khoản 2',
        len(response_obj) == 1 and response_obj[0]['content'] == 'Tài khoản 2 trả lời đây.',
    )
    verify(
        'không có khung response rỗng nào lọt ra',
        all((gen_item.get('content') or '').strip() for gen_item in _cua_fn(sock, 'response')),
    )
    tin_val = repo.get_messages('phien-a')
    verify(
        'kho phiên chỉ có câu hỏi và câu trả lời thật (không lưu câu báo hết lượt)',
        [(m['role'], m['content']) for m in tin_val]
        == [
            ('user', 'Tóm tắt giúp anh doanh thu tuần này'),
            ('assistant', 'Tài khoản 2 trả lời đây.'),
        ],
        str([(m['role'], m['content'][:30]) for m in tin_val]),
    )
    verify('tài khoản 1 đang nghỉ', model_routing.resting_until('openai-oauth', 'main') > 0)
    verify(
        'thẻ ChatGPT không bị tính là hết lượt (còn tài khoản 2)',
        not main._pin_limited_until('openai-oauth'),
    )
    i_doi = (
        next(idx for idx, gen_item in enumerate(sock.sent) if gen_item.get('type') == 'reroute')
        if doi_val
        else -1
    )
    i_rep = next(
        (idx for idx, gen_item in enumerate(sock.sent) if gen_item.get('type') == 'response'), -1
    )
    verify('dòng đổi đường tới trước câu trả lời', 0 <= i_doi < i_rep)
    # each run of the turn tells the model chip where it runs (route frame).
    rf = _cua_fn(sock, 'route')
    verify(
        'mỗi lần chạy có một khung route, lần chạy lại mang cờ rerouted',
        [bool(gen_item.get('rerouted')) for gen_item in rf] == [False, True],
        str(rf),
    )
    verify(
        'khung route: cùng thẻ ChatGPT (chỉ đổi tài khoản) nên không phải dự phòng',
        all(
            gen_item.get('provider') == 'openai-oauth' and gen_item.get('fallback') is False
            for gen_item in rf
        ),
        str(rf),
    )
    i_rf2 = (
        [idx for idx, gen_item in enumerate(sock.sent) if gen_item.get('type') == 'route'][-1]
        if rf
        else -1
    )
    verify('khung route của lần chạy lại tới sau dòng đổi đường', i_doi < i_rf2 < i_rep)

    # == 2. viết dở rồi hết lượt: giữ câu dở, thẻ Chạy lại, không tự chạy ==
    sock, repo, chay_val = _chay_mot_luot_fn(
        mapping,
        scratch,
        [
            {'type': 'text', 'content': 'Doanh thu tuần này đạt '},
            {'type': 'error', 'content': ceiling},
        ],
        'phien-b',
    )
    verify('viết dở: không chạy lại bằng đường khác', chay_val == ['main'], str(chay_val))
    verify('viết dở: không có dòng đổi đường', not _cua_fn(sock, 'reroute'))
    verify('viết dở: câu báo hết lượt vẫn hiện', bool(_cua_fn(sock, 'error')))
    resp2 = _cua_fn(sock, 'resume')
    verify(
        'viết dở: có thẻ Chạy lại (partial, không tự chạy)',
        len(resp2) == 1 and resp2[0].get('reason') == 'partial' and resp2[0].get('auto') is False,
        str(resp2),
    )
    tin_val = repo.get_messages('phien-b')
    verify(
        'viết dở: câu trả lời dở được lưu',
        bool(tin_val)
        and tin_val[-1]['role'] == 'assistant'
        and tin_val[-1]['content'].startswith('Doanh thu tuần này'),
    )

    # == 3. gọi công cụ rồi hết lượt: không bao giờ chạy lại bằng đường khác ==
    sock, repo, chay_val = _chay_mot_luot_fn(
        mapping,
        scratch,
        [
            {'type': 'tool_call', 'name': 'zalo_send_message', 'input': {}},
            {'type': 'error', 'content': ceiling},
        ],
        'phien-c',
    )
    verify('đã gọi công cụ: không chạy lại', chay_val == ['main'], str(chay_val))
    verify('đã gọi công cụ: không có dòng đổi đường', not _cua_fn(sock, 'reroute'))
    verify('đã gọi công cụ: câu báo hết lượt hiện ra', bool(_cua_fn(sock, 'error')))
    _xoa_nghi_fn()

    # == 4. hàm chọn đường kế tiếp ==
    m = {
        'order': ['openai-oauth', 'groq', 'anthropic-cli'],
        'groq_api_key': 'gsk_test',
        'profiles': {'groq': {'model': 'llama-4', 'reasoning': 'off'}},
    }
    mapping.setattr(
        main, '_routing_connected_ids', lambda _s: ['openai-oauth', 'groq', 'anthropic-cli']
    )
    main._PIN_LIMITED['openai-oauth'] = 9e12
    nxt = main._chat_next_route(m, 'openai-oauth')
    verify(
        'hết thẻ ChatGPT thì sang thẻ kế trong Thứ tự dùng (Groq)',
        bool(nxt) and nxt['route'][0] == 'groq' and nxt['route'][3] == 'llama-4',
        str(nxt),
    )
    verify(
        'dòng báo: Đang dùng Groq vì ChatGPT hết lượt',
        bool(nxt) and 'Groq' in nxt['status'] and 'ChatGPT' in nxt['status'],
        str(nxt.get('status')),
    )
    nxt2 = main._chat_next_route(m, 'groq', 'gsk_test', nxt['tried'])
    verify(
        'đường đã thử trong lượt không được chọn lại',
        bool(nxt2) and nxt2['route'][0] == 'anthropic-cli',
        str(nxt2.get('route')),
    )
    nxt3 = main._chat_next_route(m, 'anthropic-cli', '', nxt2['tried'])
    verify('hết đường thì trả rỗng (lượt dừng và báo như cũ)', nxt3 == {}, str(nxt3))
    main._PIN_LIMITED.pop('openai-oauth', None)

    # == 5. Telegram: nhận ra câu hết lượt và cho tài khoản đó nghỉ ==
    model_routing.clear_rest('groq', '-')
    m2 = {'groq_api_key': 'gsk_test'}
    verify(
        'Telegram: câu 429 của nhà API là hết lượt',
        main._tg_quota_out('⚠ Error 429: rate limit reached', 'groq', 'api', 'gsk_test', m2),
    )
    verify(
        'Telegram: lỗi thường không phải hết lượt',
        not main._tg_quota_out(
            '⚠ Engine không trả về nội dung nào.', 'groq', 'api', 'gsk_test', m2
        ),
    )

    # == 6. dây nối trong mã nguồn ==
    code_text = (SERVER / 'main.py').read_text(encoding='utf-8')
    rt_obj = code_text[
        code_text.index('        async def run_turn(') : code_text.index(
            '        async def run_workflow_turn('
        )
    ]
    verify(
        'run_turn cho phép tối đa 3 lần đổi đường',
        '_hops_left=3,' in rt_obj and '_hops_left=3 - _hop' in rt_obj,
    )
    verify(
        'run_turn gửi khung reroute trước khi chạy lại',
        rt_obj.index('"type": "reroute"') < rt_obj.index('_route=_nxt["route"]'),
    )
    delta = code_text[
        code_text.index('        async def _do_turn(') : code_text.index(
            '        async def run_turn('
        )
    ]
    verify(
        '_do_turn chỉ đổi đường khi chưa có chữ hay công cụ nào',
        'ws.untouched()' in delta and '_hops_left > 0' in delta,
    )
    verify(
        'quyết định đổi đường nằm TRƯỚC chỗ lưu câu báo và hẹn chạy lại',
        delta.index('_chat_next_route(') < delta.index('_persist_limit_notice(store, conv_sid'),
    )
    verify('lượt không đổi đường thì nhả các khung đã giữ', 'await ws.flush()' in delta)
    telegram = code_text[
        code_text.index('async def _tg_answer(text') : code_text.index(
            'async def _tg_answer_engine('
        )
    ]
    # 2026-11-12: the loop also hops on a lost sign-in
    # (tests/python/test_signin_loss_route.py), where a bot hops too. A
    # customer bot hops on quota only with its own switch on
    # (tests/python/test_bot_quota_fallback.py).
    verify(
        'Telegram: bot chuyên trách chỉ đổi đường khi hết lượt nếu bật công tắc, đã gọi công cụ thì không ai đổi đường',
        'if (not bot or chatbot_store.quota_fallback_on(bot)) and _tg_quota_out(' in telegram
        and 'not _hop_acted[0] and len(_tried) < REROUTE_MAX_HOPS' in telegram,
    )


def test_dialog_doi_duong(monkeypatch, tmp_path) -> None:
    main_test_fn(monkeypatch, tmp_path)
    assert not _breaks, _breaks


if __name__ == '__main__':

    class _Patch:
        def __init__(self) -> None:
            self._undo = []

        def setattr(self, obj, name, value) -> None:
            self._undo.append((obj, name, getattr(obj, name)))
            setattr(obj, name, value)

        def undo(self) -> None:
            for obj, name, prior in reversed(self._undo):
                setattr(obj, name, prior)

    mapping = _Patch()
    scratch = Path(tempfile.mkdtemp(prefix='naota-doiduong-run-'))
    try:
        main_test_fn(mapping, scratch)
    finally:
        mapping.undo()
    print(('\nFAILED: ' + ', '.join(_breaks)) if _breaks else '\nAll passed')
    raise SystemExit(1 if _breaks else 0)
