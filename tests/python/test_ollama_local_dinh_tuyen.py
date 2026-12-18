"""Chat bằng model Ollama MÁY NHÀ phải chạy đúng engine Ollama, không rơi xuống
`claude`.

    python tests/run.py ollama_local_dinh_tuyen     (KHÔNG mạng)

Lỗi đã gặp: chọn model local `qwen3:4b-instruct`, gõ "hello", Naota trả về
"There's an issue with the selected model (qwen3:4b-instruct). It may not exist
or you may not have access to it." Câu đó KHÔNG có trong mã nguồn Naota - nó do
chính binary `claude` in ra. Badge dưới câu trả lời ghi `cli ·
qwen3:4b-instruct`, tức lượt chat đã bị đưa cho Claude Code kèm tên model của
Ollama.

Gốc của lỗi: `ollama-local` có `key_field = None`, vì thứ xác thực nó là một ĐỊA
CHỈ chứ không phải một khoá. Nhưng mọi cổng định tuyến trong main.py hỏi `kind
== "api" and api_key` để biết một nhà API có chạy được không - khoá rỗng vĩnh
viễn nghĩa là trượt hết các nhánh API rồi rơi xuống nhánh CLI cuối cùng.
`aux_engine` đã miễn kiểm khoá rỗng cho nhà này từ lâu (agent chạy được), chỉ
đường chat bị bỏ quên.

Hai lớp chắn, mỗi lớp một canary - bỏ lớp nào lỗi cũng quay lại ở hình dạng hơi
khác:
  1. `_provider_key` dịch ĐỊA CHỈ thành khoá dùng được, nên các cổng kia tự đúng.
  2. Nhánh CLI không cầm tên model của nhà khác nữa: rơi về bộ não mặc định là có chủ ý,
     nhưng phải rơi CẢ MODEL theo nó, không thì `claude --model qwen3:4b-instruct`."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

_failures = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        _failures.append(label)


import main  # noqa: E402

# Lấy qua getattr: thiếu hàm thì test phải báo hỏng GỌN rồi chạy tiếp mấy khẳng
# định định tuyến bên dưới - đó mới là chỗ nói lên bệnh thật. Chết bằng
# traceback ngay đây thì người đọc log chỉ thấy "thiếu hàm", không thấy "lượt
# chat đi nhầm engine".
_pkey = getattr(main, '_provider_key', None)
DEF_OL = main._provider_def('ollama-local')
CO_DIA_CHI = {
    'main': {'provider': 'ollama-local', 'model': 'qwen3:4b-instruct'},
    'ollama_local_endpoint': 'http://127.0.0.1:11434',
}

# ---- 1. Địa chỉ là thứ xác thực, không phải khoá ----
expect(
    'card Ollama máy nhà vẫn KHÔNG đòi khoá (key_field None)',
    DEF_OL['key_field'] is None and DEF_OL['kind'] == 'api',
)
expect('có hàm dịch địa chỉ thành khoá dùng được', callable(_pkey))
_pkey = _pkey or (lambda *a, **k: '')
expect(
    'có địa chỉ, không đặt khoá → vẫn ra một khoá dùng được', _pkey(CO_DIA_CHI, DEF_OL) == 'local'
)
expect(
    'người dùng có đặt khoá (Ollama sau reverse proxy) → dùng đúng khoá đó',
    _pkey({**CO_DIA_CHI, 'ollama_local_key': 'bi-mat'}, DEF_OL) == 'bi-mat',
)
expect(
    'CANARY: chưa đặt địa chỉ thì khoá RỖNG THẬT (ghim rơi về mặc định chung)',
    _pkey({'ollama_local_endpoint': ''}, DEF_OL) == '',
)
expect(
    'nhà khác không bị hàm này đụng tới',
    _pkey({'groq_api_key': 'gsk_x'}, main._provider_def('groq')) == 'gsk_x',
)

# ---- 2. Model chính là Ollama máy nhà ----
prov, kind, key, model = main._chat_provider(CO_DIA_CHI)
expect(
    'model chính Ollama máy nhà → định tuyến đúng nhà, đúng tên model',
    prov == 'ollama-local' and kind == 'api' and model == 'qwen3:4b-instruct',
)
# Đây là bất biến THẬT sự bị vỡ trong lỗi đó: 8 cổng trong main.py đều hỏi đúng
# biểu thức này, nên chỉ cần nó đúng là cả 8 cổng cùng đúng.
expect(
    "CANARY: cổng `kind == 'api' and api_key` cho qua (8 cổng định tuyến đều hỏi câu này)",
    bool(kind == 'api' and key),
)

# ---- 3. Ghim theo phiên ----
prov, kind, key, model = main._chat_provider_for_session(
    CO_DIA_CHI, {'pinned_provider': 'ollama-local', 'pinned_model': 'qwen3:4b-instruct'}
)
expect(
    'CANARY: ghim phiên vào Ollama máy nhà KHÔNG bị coi là ghim hỏng',
    prov == 'ollama-local' and model == 'qwen3:4b-instruct' and bool(key),
)

# Gỡ địa chỉ sau khi ghim = ghim hỏng thật, phải rơi về mặc định chung chứ không chết lượt.
prov, kind, key, model = main._chat_provider_for_session(
    {'main': {'provider': 'anthropic-cli', 'model': 'opus'}, 'ollama_local_endpoint': ''},
    {'pinned_provider': 'ollama-local', 'pinned_model': 'qwen3:4b-instruct'},
)
expect(
    'gỡ địa chỉ sau khi ghim → rơi về mặc định chung như mọi ghim hỏng khác',
    prov == 'anthropic-cli' and model == 'opus',
)

SRC = (ROOT / 'server' / 'main.py').read_text(encoding='utf-8')

# ---- 4. Thanh model phải nói đúng sự thật ---- Đây chính là chữ "ghim hỏng"
# trong ảnh: /sessions/{id}/meta tính pin_ok bằng khoá, nên Ollama máy nhà chạy
# ngon mà nhãn vẫn kêu hỏng. Hai nơi phải giải nghĩa khoá GIỐNG NHAU.
expect(
    'CANARY: pin_ok dùng chung cách giải nghĩa khoá với đường định tuyến',
    # The check moved into `_pin_health`, shared by /sessions/{id}/meta and the Naota Core card.
    'ok = bool(d) and (d.get("kind") != "api" or bool(_provider_key(mcfg, d)))' in SRC
    and 'sess["pin_ok"], lim_until = _pin_health(' in SRC
    and 'key = mcfg.get(d["key_field"], "") if d and d.get("key_field") else ""' not in SRC,
)

# ---- 5. Nhánh CLI không được cầm tên model của nhà khác ----
expect(
    'CANARY: nhánh Claude Code chỉ nhận model khi provider ĐÚNG là anthropic-cli',
    SRC.count('cli.model = ((api_model if prov == "anthropic-cli" else "")') == 2,
)
expect(
    'CANARY: không còn chỗ nào ném thẳng api_model cho binary `claude`',
    'cli.model = api_model or mcfg.get' not in SRC,
)

if _failures:
    print(f'\nFAIL {len(_failures)} muc: ' + ', '.join(_failures))
    sys.exit(1)
print('\nOK - test_ollama_local_dinh_tuyen: tat ca pass')
