"""Chat tự chuyển đường khi hết lượt (model-routing-spec 6.4).

    python tests/run.py chat_doi_duong

Quyết định: lượt chat hỏng vì hết lượt TRƯỚC khi có chữ hoặc công cụ nào thì
chạy lại ngay bằng đường kế tiếp (tài khoản kế của cùng thẻ, rồi thẻ kế trong
Thứ tự dùng), kèm một dòng "Đang dùng ChatGPT vì Claude hết lượt". Hỏng giữa
chừng thì dừng, có nút "Chạy lại". Đã gọi công cụ thì không bao giờ tự chạy lại
(tránh gửi tin, đăng bài hai lần).

File này đẩy lượt THẬT qua `main.websocket_endpoint` với một Codex CLI giả có
hai tài khoản:
  1. tài khoản 1 hết lượt ngay từ đầu -> lượt chạy lại bằng tài khoản 2, người
     dùng không thấy lỗi;
  2. tài khoản 1 viết dở rồi hết lượt -> giữ câu trả lời dở, có thẻ "Chạy lại"
     (không tự chạy);
  3. tài khoản 1 gọi công cụ rồi hết lượt -> không chạy lại bằng đường khác;
và kiểm hàm chọn đường kế tiếp, lượt Telegram, cùng dây nối trong mã nguồn.
"""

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

_fails = []
LIMIT = "You've hit your usage limit. Upgrade to Pro or try again later."


def check(name, cond, them='') -> None:
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{them}]' if not cond and them else ''))
    if not cond:
        _fails.append(name)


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
            if any(frame.get('type') == 'turn_done' for frame in self.sent):
                break
            await asyncio.sleep(0.02)
        raise WebSocketDisconnect()


def _codex_gia(kich_ban):
    """CodexCLI giả: tài khoản 1 (không có codex_home) chạy `kich_ban`, tài khoản 2
    trả lời trọn."""
    chay = []

    class _CodexGia:
        def __init__(self, cwd=None, model=None, tag=None, instructions=None) -> None:
            self.session_id = None
            self.profile = None
            self.extra_config = []
            self.codex_home = None

        def is_available(self):
            return True

        async def query(self, prompt):
            acc = 'acc2' if self.codex_home else 'main'
            chay.append(acc)
            if acc == 'main':
                for event in kich_ban:
                    yield event
                return
            yield {'type': 'text', 'content': 'Tài khoản 2 trả lời đây.'}
            yield {
                'type': 'final',
                'content': 'Tài khoản 2 trả lời đây.',
                'tokens_in': 10,
                'tokens_out': 5,
            }

    return _CodexGia, chay


def _mcfg():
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


def _dang_nhap_acc2() -> None:
    folder = plan_accounts.home('openai-oauth', 'acc2')
    (folder / 'auth.json').write_text(
        json.dumps({'tokens': {'access_token': 'x', 'refresh_token': 'y'}}), encoding='utf-8'
    )


def _xoa_nghi() -> None:
    model_routing.clear_rest('openai-oauth', 'main')
    model_routing.clear_rest('openai-oauth', 'acc2')
    main._PIN_LIMITED.pop('openai-oauth', None)


def _chay_mot_luot(patcher, tmpdir, kich_ban, sid):
    _xoa_nghi()
    _dang_nhap_acc2()
    runtime = ChatRuntime()
    store = SessionStore(tmpdir / f'{sid}.db')
    sock = _WSGia(
        {'message': 'Tóm tắt giúp anh doanh thu tuần này', 'brain': 'brain', 'session_id': sid}
    )
    codex, chay = _codex_gia(kich_ban)
    mcfg = _mcfg()
    patcher.setattr(main, '_CHAT_RUNTIME', runtime)
    patcher.setattr(main, 'get_store', lambda: store)
    patcher.setattr(main.cfgmod, 'gate_active', lambda: False)
    patcher.setattr(main.cfgmod, 'read_settings', lambda: {'model': mcfg})
    patcher.setattr(
        main, '_chat_provider', lambda _cfg: ('openai-oauth', 'oauth', '', 'gpt-5.6-luna')
    )
    patcher.setattr(main, '_routing_connected_ids', lambda _s: ['openai-oauth'])
    patcher.setattr(main, '_reasoning_level', lambda _cfg: 'off')
    patcher.setattr(main, '_codex_safe_model', lambda m: m or 'gpt-5.6-luna')
    patcher.setattr(main, 'build_system_prompt', lambda *a, **k: 'system')
    patcher.setattr(main.channel_context, 'build_channel_block', lambda *a, **k: '')
    patcher.setattr(main, 'claude_engine', lambda **_kw: SimpleNamespace(session_id=None))
    patcher.setattr(main, 'CodexCLI', codex)
    patcher.setattr(main, '_apply_codex_hub', lambda *a, **k: None)
    patcher.setattr(main.openai_oauth, 'write_codex_auth', lambda *a, **k: None)
    patcher.setattr(main, '_schedule_registry_discovery_shadow', lambda *a, **k: None)
    patcher.setattr(main, 'log_conversation', lambda *a, **k: None)
    patcher.setattr(main.usage_store, 'record', lambda *a, **k: None)

    async def khong_lam_gi(*_a, **_k) -> None:
        return

    patcher.setattr(main, '_schedule_cancel_action', khong_lam_gi)
    patcher.setattr(main.learn_feature, 'enqueue', khong_lam_gi)

    async def chay_luot() -> None:
        await main.websocket_endpoint(sock)
        for _ in range(60):
            if runtime.get_job(sid) is None:
                break
            await asyncio.sleep(0.02)

    asyncio.run(chay_luot())
    main.limit_resume.REGISTRY.cancel(sid)
    return sock, store, chay


def _cua(sock, loai):
    return [frame for frame in sock.sent if frame.get('type') == loai]


def main_test(patcher, tmp) -> None:
    # == 1. hết lượt trước chữ nào: chạy lại ngay bằng tài khoản 2 ==
    sock, store, chay = _chay_mot_luot(
        patcher, tmp, [{'type': 'error', 'content': LIMIT}], 'phien-a'
    )
    check(
        'tài khoản 1 chạy trước, rồi tài khoản 2 chạy lại đúng lượt đó',
        chay == ['main', 'acc2'],
        str(chay),
    )
    doi = _cua(sock, 'reroute')
    check('có MỘT dòng báo đổi đường', len(doi) == 1, str(doi))
    if doi:
        text = doi[0].get('content') or ''
        check(
            'dòng báo nói rõ đang dùng gì và vì sao',
            'ChatGPT' in text and '2' in text and '1' in text,
            text,
        )
        check('dòng báo không có gạch ngang dài', '\u2014' not in text and '–' not in text)
    check(
        'người dùng không thấy bong bóng lỗi hết lượt',
        not _cua(sock, 'error'),
        str(_cua(sock, 'error')),
    )
    check('không có thẻ hẹn chạy lại', not _cua(sock, 'resume'))
    resp = [frame for frame in _cua(sock, 'response') if (frame.get('content') or '').strip()]
    check(
        'câu trả lời là của tài khoản 2',
        len(resp) == 1 and resp[0]['content'] == 'Tài khoản 2 trả lời đây.',
    )
    check(
        'không có khung response rỗng nào lọt ra',
        all((frame.get('content') or '').strip() for frame in _cua(sock, 'response')),
    )
    tin = store.get_messages('phien-a')
    check(
        'kho phiên chỉ có câu hỏi và câu trả lời thật (không lưu câu báo hết lượt)',
        [(m['role'], m['content']) for m in tin]
        == [
            ('user', 'Tóm tắt giúp anh doanh thu tuần này'),
            ('assistant', 'Tài khoản 2 trả lời đây.'),
        ],
        str([(m['role'], m['content'][:30]) for m in tin]),
    )
    check('tài khoản 1 đang nghỉ', model_routing.resting_until('openai-oauth', 'main') > 0)
    check(
        'thẻ ChatGPT không bị tính là hết lượt (còn tài khoản 2)',
        not main._pin_limited_until('openai-oauth'),
    )
    i_doi = (
        next(idx for idx, frame in enumerate(sock.sent) if frame.get('type') == 'reroute')
        if doi
        else -1
    )
    i_rep = next(
        (idx for idx, frame in enumerate(sock.sent) if frame.get('type') == 'response'), -1
    )
    check('dòng đổi đường tới trước câu trả lời', 0 <= i_doi < i_rep)
    # each run of the turn tells the model chip where it runs (route frame).
    rf = _cua(sock, 'route')
    check(
        'mỗi lần chạy có một khung route, lần chạy lại mang cờ rerouted',
        [bool(frame.get('rerouted')) for frame in rf] == [False, True],
        str(rf),
    )
    check(
        'khung route: cùng thẻ ChatGPT (chỉ đổi tài khoản) nên không phải dự phòng',
        all(
            frame.get('provider') == 'openai-oauth' and frame.get('fallback') is False
            for frame in rf
        ),
        str(rf),
    )
    i_rf2 = (
        [idx for idx, frame in enumerate(sock.sent) if frame.get('type') == 'route'][-1]
        if rf
        else -1
    )
    check('khung route của lần chạy lại tới sau dòng đổi đường', i_doi < i_rf2 < i_rep)

    # == 2. viết dở rồi hết lượt: giữ câu dở, thẻ Chạy lại, không tự chạy ==
    sock, store, chay = _chay_mot_luot(
        patcher,
        tmp,
        [
            {'type': 'text', 'content': 'Doanh thu tuần này đạt '},
            {'type': 'error', 'content': LIMIT},
        ],
        'phien-b',
    )
    check('viết dở: không chạy lại bằng đường khác', chay == ['main'], str(chay))
    check('viết dở: không có dòng đổi đường', not _cua(sock, 'reroute'))
    check('viết dở: câu báo hết lượt vẫn hiện', bool(_cua(sock, 'error')))
    res = _cua(sock, 'resume')
    check(
        'viết dở: có thẻ Chạy lại (partial, không tự chạy)',
        len(res) == 1 and res[0].get('reason') == 'partial' and res[0].get('auto') is False,
        str(res),
    )
    tin = store.get_messages('phien-b')
    check(
        'viết dở: câu trả lời dở được lưu',
        bool(tin)
        and tin[-1]['role'] == 'assistant'
        and tin[-1]['content'].startswith('Doanh thu tuần này'),
    )

    # == 3. gọi công cụ rồi hết lượt: không bao giờ chạy lại bằng đường khác ==
    sock, store, chay = _chay_mot_luot(
        patcher,
        tmp,
        [
            {'type': 'tool_call', 'name': 'zalo_send_message', 'input': {}},
            {'type': 'error', 'content': LIMIT},
        ],
        'phien-c',
    )
    check('đã gọi công cụ: không chạy lại', chay == ['main'], str(chay))
    check('đã gọi công cụ: không có dòng đổi đường', not _cua(sock, 'reroute'))
    check('đã gọi công cụ: câu báo hết lượt hiện ra', bool(_cua(sock, 'error')))
    _xoa_nghi()

    # == 4. hàm chọn đường kế tiếp ==
    m = {
        'order': ['openai-oauth', 'groq', 'anthropic-cli'],
        'groq_api_key': 'gsk_test',
        'profiles': {'groq': {'model': 'llama-4', 'reasoning': 'off'}},
    }
    patcher.setattr(
        main, '_routing_connected_ids', lambda _s: ['openai-oauth', 'groq', 'anthropic-cli']
    )
    main._PIN_LIMITED['openai-oauth'] = 9e12
    nxt = main._chat_next_route(m, 'openai-oauth')
    check(
        'hết thẻ ChatGPT thì sang thẻ kế trong Thứ tự dùng (Groq)',
        bool(nxt) and nxt['route'][0] == 'groq' and nxt['route'][3] == 'llama-4',
        str(nxt),
    )
    check(
        'dòng báo: Đang dùng Groq vì ChatGPT hết lượt',
        bool(nxt) and 'Groq' in nxt['status'] and 'ChatGPT' in nxt['status'],
        str(nxt.get('status')),
    )
    nxt2 = main._chat_next_route(m, 'groq', 'gsk_test', nxt['tried'])
    check(
        'đường đã thử trong lượt không được chọn lại',
        bool(nxt2) and nxt2['route'][0] == 'anthropic-cli',
        str(nxt2.get('route')),
    )
    nxt3 = main._chat_next_route(m, 'anthropic-cli', '', nxt2['tried'])
    check('hết đường thì trả rỗng (lượt dừng và báo như cũ)', nxt3 == {}, str(nxt3))
    main._PIN_LIMITED.pop('openai-oauth', None)

    # == 5. Telegram: nhận ra câu hết lượt và cho tài khoản đó nghỉ ==
    model_routing.clear_rest('groq', '-')
    m2 = {'groq_api_key': 'gsk_test'}
    check(
        'Telegram: câu 429 của nhà API là hết lượt',
        main._tg_quota_out('⚠ Error 429: rate limit reached', 'groq', 'api', 'gsk_test', m2),
    )
    check(
        'Telegram: lỗi thường không phải hết lượt',
        not main._tg_quota_out(
            '⚠ Engine không trả về nội dung nào.', 'groq', 'api', 'gsk_test', m2
        ),
    )

    # == 6. dây nối trong mã nguồn ==
    src = (SERVER / 'main.py').read_text(encoding='utf-8')
    rt_src = src[
        src.index('        async def run_turn(') : src.index('        async def run_workflow_turn(')
    ]
    check(
        'run_turn cho phép tối đa 3 lần đổi đường',
        '_hops_left=3,' in rt_src and '_hops_left=3 - _hop' in rt_src,
    )
    check(
        'run_turn gửi khung reroute trước khi chạy lại',
        rt_src.index('"type": "reroute"') < rt_src.index('_route=_nxt["route"]'),
    )
    delta = src[src.index('        async def _do_turn(') : src.index('        async def run_turn(')]
    check(
        '_do_turn chỉ đổi đường khi chưa có chữ hay công cụ nào',
        'ws.untouched()' in delta and '_hops_left > 0' in delta,
    )
    check(
        'quyết định đổi đường nằm TRƯỚC chỗ lưu câu báo và hẹn chạy lại',
        delta.index('_chat_next_route(') < delta.index('_persist_limit_notice(store, conv_sid'),
    )
    check('lượt không đổi đường thì nhả các khung đã giữ', 'await ws.flush()' in delta)
    telegram = src[
        src.index('async def _tg_answer(text') : src.index('async def _tg_answer_engine(')
    ]
    # 2026-11-12: the loop also hops on a lost sign-in
    # (tests/python/test_signin_loss_route.py), where a bot hops too. A
    # customer bot hops on quota only with its own switch on
    # (tests/python/test_bot_quota_fallback.py).
    check(
        'Telegram: bot chuyên trách chỉ đổi đường khi hết lượt nếu bật công tắc, đã gọi công cụ thì không ai đổi đường',
        'if (not bot or chatbot_store.quota_fallback_on(bot)) and _tg_quota_out(' in telegram
        and 'not _hop_acted[0] and len(_tried) < REROUTE_MAX_HOPS' in telegram,
    )


def test_chat_doi_duong(monkeypatch, tmp_path) -> None:
    main_test(monkeypatch, tmp_path)
    assert not _fails, _fails


if __name__ == '__main__':

    class _Patch:
        def __init__(self) -> None:
            self._undo = []

        def setattr(self, obj, name, value) -> None:
            self._undo.append((obj, name, getattr(obj, name)))
            setattr(obj, name, value)

        def undo(self) -> None:
            for obj, name, old in reversed(self._undo):
                setattr(obj, name, old)

    patcher = _Patch()
    tmp = Path(tempfile.mkdtemp(prefix='naota-doiduong-run-'))
    try:
        main_test(patcher, tmp)
    finally:
        patcher.undo()
    print(('\nFAILED: ' + ', '.join(_fails)) if _fails else '\nAll passed')
    sys.exit(1 if _fails else 0)
