"""Chatbot chạy ĐÚNG model mà Agent của nó đã chọn.

    python tests/run.py chatbot_model_agent      (KHÔNG mạng)

Yêu cầu: khi chọn model ở chatbot thì bot mặc định dùng model đó để chat ra bên
ngoài. Trước đây thì không: bot chuyên trách mượn PROMPT của Agent
(build_bot_prompt) nhưng model thì luôn lấy model CHÍNH, nên chọn model cho trợ
lý xong bật bot lên là nó chạy một model khác hẳn, không có dấu hiệu nào cho
thấy điều đó.

Dáng đã chốt, cùng luật rơi-về với ghim phiên web và ghim kênh Telegram:
  - Agent có chọn model -> bot chạy đúng model đó.
  - Agent để "Mặc định" -> bot theo model chính (không đổi gì cho người đang
    dùng).
  - Agent cũ chỉ lưu tên model (chưa có model_provider) -> suy nhà từ chính tên
    model.
  - Nhà đã gỡ / key đã xoá -> lui về model chính, KHÔNG để bot chết câm trước
    mặt khách.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-botmodel-'))
# Brain RIÊNG cho test: mặc định BRAINS_DIR trỏ vào `brains/` thật của repo,
# nên không đặt là test rải file agent vào brain người dùng đang xài.
os.environ.setdefault('BRAINS_DIR', tempfile.mkdtemp(prefix='naota-botbrain-'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    ...

import config as cfgmod  # noqa: E402
import main  # noqa: E402

_breaks = list()


def verify(label, predicate, add='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (('  [' + str(add) + ']') if add and not predicate else '')
    )
    if not predicate:
        _breaks.append(label)


def _mcfg(main_prov='anthropic-cli', main_llm='sonnet', **fields):
    text_s = cfgmod.read_settings()
    text_s['model']['main'] = {'provider': main_prov, 'model': main_llm}
    for key_name, val in fields.items():
        text_s['model'][key_name] = val
    cfgmod.write_settings(text_s)
    return cfgmod.read_settings()['model']


knowledge = 'brain'
AG_val = main._agents_dir(knowledge)
AG_val.mkdir(parents=True, exist_ok=True)


def _viet_worker(short_id, llm=None, supplier=None) -> None:
    fm = ['---', 'name: ' + short_id, 'role: bán hàng']
    if llm is not None:
        fm.append('model: ' + llm)
    if supplier is not None:
        fm.append('model_provider: ' + supplier)
    fm += ['---', '', 'Thân prompt.']
    (AG_val / f'{short_id}.md').write_text('\n'.join(fm), encoding='utf-8')


def _robot(short_id, knowledge2=knowledge):
    return {
        'id': 'b1',
        'slug': 'shop',
        'brain': knowledge2,
        'agent': {'brain': knowledge2, 'slug': short_id},
    }


# == 1. Agent chọn model -> bot chạy đúng model đó ==
_viet_worker('ag-codex', llm='gpt-5.6-codex', supplier='openai-oauth')
mat = _mcfg('anthropic-cli', 'sonnet')
prov, category, _field, llm = main._chat_provider_bot(mat, _robot('ag-codex'))
verify(
    'agent chọn Codex -> bot chạy Codex, không phải model chính',
    prov == 'openai-oauth' and llm == 'gpt-5.6-codex',
    (prov, llm),
)
verify('model chính KHÔNG bị đụng tới', main._chat_provider(mat)[0] == 'anthropic-cli')

# == 2. Agent để Mặc định -> theo model chính ==
_viet_worker('ag-mac-dinh')
prov, _key_name, _field, llm = main._chat_provider_bot(mat, _robot('ag-mac-dinh'))
verify(
    'agent để Mặc định -> bot theo model chính',
    (prov, llm) == main._chat_provider(mat)[0::3],
    (prov, llm),
)

# == 3. Agent CŨ chỉ lưu tên model ==
_viet_worker('ag-cu', llm='gpt-5.6-codex')
prov, _key_name, _field, llm = main._chat_provider_bot(mat, _robot('ag-cu'))
verify(
    'agent cũ (không có model_provider) vẫn suy ra đúng nhà',
    prov == 'openai-oauth' and llm == 'gpt-5.6-codex',
    (prov, llm),
)

# == 4. Nhà API chưa có key -> lui về model chính, không chết lượt ==
_viet_worker('ag-or', llm='meta-llama/llama-3-70b', supplier='openrouter')
mat = _mcfg('anthropic-cli', 'sonnet', openrouter_key='')
prov, _key_name, _field, llm = main._chat_provider_bot(mat, _robot('ag-or'))
verify(
    'agent trỏ nhà API chưa cắm key -> lui về model chính',
    prov == 'anthropic-cli' and llm == 'sonnet',
    (prov, llm),
)
mat = _mcfg('anthropic-cli', 'sonnet', openrouter_key='sk-test')
prov, _key_name, field, llm = main._chat_provider_bot(mat, _robot('ag-or'))
verify(
    'cắm key vào thì bot chạy đúng nhà đó',
    prov == 'openrouter' and llm == 'meta-llama/llama-3-70b' and field == 'sk-test',
    (prov, llm, field),
)

# == 5. Agent bị xoá / bot chưa trỏ agent nào -> model chính ==
prov, _key_name, _field, llm = main._chat_provider_bot(mat, _robot('khong-ton-tai'))
verify(
    'agent đã bị xoá -> bot vẫn trả lời bằng model chính',
    prov == 'anthropic-cli' and llm == 'sonnet',
    (prov, llm),
)
prov, _key_name, _field, llm = main._chat_provider_bot(mat, {'id': 'b2', 'brain': knowledge})
verify(
    'bot chưa trỏ agent nào -> model chính',
    prov == 'anthropic-cli' and llm == 'sonnet',
    (prov, llm),
)

# == 6. CANARY: lượt của bot phải đi qua _chat_provider_bot ==
code_text = (ROOT / 'server' / 'main.py').read_text(encoding='utf-8')
verify(
    'CANARY: _tg_answer dùng _chat_provider_bot cho bot chuyên trách',
    '_chat_provider_bot(mcfg, bot) if bot' in code_text,
)
verify(
    'CANARY: không còn nhánh cũ lấy thẳng model chính cho bot',
    '(_chat_provider(mcfg) if bot' not in code_text,
)

# == 7. Thẻ trang Chatbot phải biết bot đang chạy model nào ==
# Đổi hành vi mà không hiện ra thì chọn model cho trợ lý xong không cách nào
# biết bot đã theo hay chưa - đúng loại "hỏng lặng lẽ" mà repo này canh.
verify(
    'CANARY: /chatbots trả thêm agent_model cho thẻ',
    'b["agent_model"] = _model_cua_agent(' in code_text,
)

print('')
if _breaks:
    print('THAT BAI ' + str(len(_breaks)) + ': ' + ', '.join(_breaks))
    raise SystemExit(1)
print('OK - test_chatbot_model_agent: tat ca pass')
