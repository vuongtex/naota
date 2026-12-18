"""Bot chuyên trách: ba mức quyền, và cái giá của mỗi mức.

    python tests/run.py chatbot_muc_quyen      (KHÔNG mạng)

Yêu cầu: bot có thêm mức ghi và Toàn quyền (trước đó chỉ đọc), kèm thông báo
nguy cơ khi dùng.

Nới quyền cho một con bot đang nói chuyện với NGƯỜI LẠ là thay đổi nguy hiểm
nhất tính năng này từng có, nên file này canh đúng bốn chỗ mà một lần sửa ẩu là
mở toang:

1. **Fail-closed.** Chỉ đúng hai chữ đã khai mới mở tool. Bản ghi cũ thiếu khoá,
   file sửa tay gõ sai, giá trị None - tất cả rơi về Chỉ đọc. Viết ngược lại
   ("khác suggest thì mở tool") là một lỗi chính tả trong chatbots.json cũng đủ
   cấp tool cho bot đang chat với khách.

2. **Nâng mức phải CÓ Ý THỨC.** Cùng lý do "bot mới luôn tắt": từ lúc bấm xong,
   mọi câu khách nhắn đều chạy ở mức mới. Rào nằm ở KHO chứ không chỉ ở route,
   vì route chỉ là một trong nhiều đường vào.

3. **Mức đi thẳng xuống hub, đúng brain của bot.** `muc_quyen` thành `mode` của
   hub mà không qua bảng dịch nào, và `vault_root` là brain CỦA BOT. Sai một
   trong hai là hoặc cấp nhầm quyền, hoặc mở toang brain của chủ.

4. **Cả tám bộ não đều có tool.** Lời hứa gốc của Naota: đổi bộ não thì năng lực
   không đổi. Cấp tool cho sáu engine API rồi bỏ hai gói thuê bao lại là kiểu
   hỏng im lặng tệ nhất - chủ đặt Toàn quyền, bot vẫn lễ phép trả lời, và không
   làm gì cả.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path
import asyncio, os, sys, tempfile

_condition = tempfile.mkdtemp(prefix='naota-mucquyen-')
os.environ['NAOTA_STATE_DIR'] = _condition

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    ...

import chatbot_store  # noqa: E402

_breaks = list()


def verify(label2, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label2)
    if not predicate:
        _breaks.append(label2)


if _condition not in str(chatbot_store.STORE_PATH):
    print(f'FAIL kho không nằm trong thư mục tạm: {chatbot_store.STORE_PATH}. DỪNG.')
    raise SystemExit(1)


# ------------------------------------ 1. Kho: mặc định Chỉ đọc, nâng mức thì
# phải xác nhận ------------------------------------
bid, why = chatbot_store.create_bot(
    {'name': 'Bot mặc định', 'agent_slug': 'cskh', 'brain': 'shop', 'token': '1:AA'}
)
verify(
    'tạo bot không nói gì về quyền -> Chỉ đọc',
    bool(bid) and chatbot_store.get_bot(bid)['muc_quyen'] == 'suggest',
)

broken, why = chatbot_store.create_bot(
    {'name': 'Bot ghi', 'agent_slug': 'cskh', 'brain': 'shop', 'muc_quyen': 'auto'}
)
verify('tạo bot mức Được ghi mà chưa xác nhận -> TỪ CHỐI', broken is None and why)
broken, why = chatbot_store.create_bot(
    {'name': 'Bot full', 'agent_slug': 'cskh', 'brain': 'shop', 'muc_quyen': 'full'}
)
verify('tạo bot mức Toàn quyền mà chưa xác nhận -> TỪ CHỐI', broken is None and why)

bid2, _ = chatbot_store.create_bot(
    {
        'name': 'Bot ghi',
        'agent_slug': 'cskh',
        'brain': 'shop',
        'muc_quyen': 'auto',
        'xac_nhan_rui_ro': True,
        'token': '2:BB',
    }
)
verify(
    'có xác nhận thì tạo được mức Được ghi',
    bool(bid2) and chatbot_store.get_bot(bid2)['muc_quyen'] == 'auto',
)

# Đây mới là đường hay đi hơn: bot sống nhiều tháng ở Chỉ đọc rồi một hôm được
# nâng lên. Thiếu rào ở update thì cái gate lúc tạo chỉ là trang trí.
good, why = chatbot_store.update_bot(bid, {'muc_quyen': 'full'})
verify('NÂNG mức qua bản vá mà chưa xác nhận -> TỪ CHỐI', good is False and why)
verify('và bot vẫn ở mức cũ', chatbot_store.get_bot(bid)['muc_quyen'] == 'suggest')

good, _ = chatbot_store.update_bot(bid, {'muc_quyen': 'full', 'xac_nhan_rui_ro': True})
verify('có xác nhận thì nâng được', good and chatbot_store.get_bot(bid)['muc_quyen'] == 'full')

# HẠ mức thì không đòi gì cả: hạ quyền luôn an toàn, bắt xác nhận chỉ làm chủ
# ngại bấm đúng lúc họ đang muốn dập một sự cố.
good, _ = chatbot_store.update_bot(bid, {'muc_quyen': 'suggest'})
verify(
    'HẠ mức xuống Chỉ đọc thì không đòi xác nhận',
    good and chatbot_store.get_bot(bid)['muc_quyen'] == 'suggest',
)

# Giá trị lạ GIỮ NGUYÊN mức cũ chứ không rơi về mặc định: bot đang Toàn quyền
# mà một bản vá gõ sai chữ lại lặng lẽ hạ nó xuống thì chủ tưởng bot vẫn làm
# việc, còn nó thì từ chối mọi tool.
chatbot_store.update_bot(bid2, {'muc_quyen': 'toan-quyen-luon'})
verify('mức lạ bị bỏ qua, giữ nguyên mức cũ', chatbot_store.get_bot(bid2)['muc_quyen'] == 'auto')

# Bản ghi tạo trước đây không có khoá này. Thiếu nó mà đọc bằng .get() thì ra
# None, và None rơi vào nhánh mặc định của NGƯỜI GỌI chứ không phải nhánh mình
# chọn.
_unparsed = chatbot_store._load()
for second in _unparsed['bots']:
    second.pop('muc_quyen', None)
chatbot_store._save(_unparsed)
verify(
    'bản ghi CŨ (chưa có khoá) đọc ra vẫn là Chỉ đọc',
    all(xval['muc_quyen'] == 'suggest' for xval in chatbot_store.list_bots()),
)
chatbot_store.update_bot(bid2, {'muc_quyen': 'auto', 'xac_nhan_rui_ro': True})


# ------------------------------------ 2. Cảnh báo: nói ra cái MẤT ĐƯỢC, không
# phải "hãy cẩn thận" ------------------------------------
verify(
    'mức Chỉ đọc không có cảnh báo nào (nó không lấy đi gì)',
    chatbot_store.canh_bao_muc('suggest') == [],
)
for mat in ('auto', 'full'):
    cb_val = chatbot_store.canh_bao_muc(mat)
    verify(f"mức '{mat}' có danh sách cảnh báo", len(cb_val) >= 3)
    verify(f"mức '{mat}' có nhãn tiếng Việt", bool(chatbot_store.MUC_NHAN.get(mat)))

_complete = ' '.join(chatbot_store.canh_bao_muc('full')).lower()
verify(
    'cảnh báo Toàn quyền kể ra loại thao tác mất được',
    'gửi đi' in _complete and 'thanh toán' in _complete and 'xoá' in _complete,
)
verify('cảnh báo Toàn quyền nói rõ ai là người điều khiển', 'người nhắn cho nó' in _complete)
verify('cảnh báo Toàn quyền nói rõ không hoàn tác được', 'hoàn tác' in _complete)

# Toàn quyền = kênh admin (theo quyết định). Cảnh báo phải nói ĐÚNG cái trao
# đi: lệnh máy, mọi file kể cả brain khác, mọi kết nối của chủ. Câu cũ "không
# chạy lệnh máy, không thấy brain khác" giờ là lời nói dối, và chủ đọc nó
# TRƯỚC khi bấm đồng ý.
verify('cảnh báo Toàn quyền nói thẳng là quyền của kênh admin', 'kênh admin' in _complete)
verify(
    'và kể ra lệnh máy, mọi file kể cả brain khác, mọi kết nối',
    'chạy lệnh' in _complete and 'bộ não khác' in _complete and 'kết nối' in _complete,
)
verify(
    'KHÔNG còn hứa rào lệnh máy hay bộ não khác ở mức Toàn quyền',
    'không chạy lệnh máy' not in _complete and 'không thấy bộ não khác' not in _complete,
)
verify('chỉ cách giảm rủi ro: chỉ cho người tin cậy nhắn', 'bot trả lời ai' in _complete)
_auto = ' '.join(chatbot_store.canh_bao_muc('auto')).lower()
verify(
    'cảnh báo Được ghi nói rõ vẫn CHẶN nhóm thao tác ra ngoài',
    'không gửi đi' in _auto and 'không thanh toán' in _auto,
)

# CANARY - cảnh báo phải tả theo LOẠI THAO TÁC, không kể tên việc của một
# ngành. Bản đầu viết "tạo đơn, tiêu tiền quảng cáo, đăng bài": đọc lọt tai
# với người bán hàng, vô nghĩa với người dùng Naota để quản lý dự án, chăm sức
# khoẻ hay dạy học. Tệ hơn: người đó đọc xong tưởng cảnh báo không áp cho
# mình, rồi bật Toàn quyền vì nghĩ mình không có gì để mất. Đúng chỗ này: bot
# không được cá nhân hoá theo chủ quá mức.
for nganh in (
    'đơn hàng',
    'tạo đơn',
    'quảng cáo',
    'khách hàng',
    'cửa hàng',
    'bán hàng',
    'bảng giá',
    'POS',
    'shop',
):
    verify(
        f"CANARY: cảnh báo KHÔNG kể tên việc của một ngành - '{nganh}'",
        all(
            nganh.lower() not in ' '.join(chatbot_store.canh_bao_muc(mat)).lower()
            for mat in chatbot_store.MUC_QUYEN
        ),
    )
# Hai rào giữ nguyên ở mức Được ghi. Không nói ra thì chủ ngại nâng mức một
# cách vô cớ; nói sai thì chủ tin vào một rào không tồn tại. (Toàn quyền thì
# KHÔNG còn hai rào này, xem ngay trên.)
for mat in ('auto',):
    tmv = ' '.join(chatbot_store.canh_bao_muc(mat)).lower()
    verify(
        f"mức '{mat}' nhắc hai rào giữ nguyên (bộ não khác + lệnh máy)",
        'bộ não khác' in tmv and 'lệnh máy' in tmv,
    )

verify(
    'KHÔNG có em dash trong cảnh báo',
    all(
        '\u2014' not in text_s
        for mat in chatbot_store.MUC_QUYEN
        for text_s in chatbot_store.canh_bao_muc(mat)
    ),
)


# ------------------------------------ 3. Lượt chạy: rẽ đúng đường, và
# fail-closed ------------------------------------
import main  # noqa: E402
import mcp_hub  # noqa: E402

robot = {
    'id': 'bot_x',
    'name': 'Bot',
    'brain': 'brain-bot',
    'agent': {'brain': 'brain', 'slug': 'coach'},
    '_tai_lieu': {'co': True, 'khoi': '### Giá\n\n185.000đ', 'nguon': ['gia.md']},
}

_da_goi_val = dict()


async def _find_gia(mode='full', vault_root=None, **kw):
    _da_goi_val['mode'] = mode
    _da_goi_val['vault_root'] = str(vault_root or '')
    return (
        [
            {
                'fn': 'naota_doc_file',
                'server': 'naota',
                'name': 'naota_doc_file',
                'schema': {'type': 'object', 'properties': {}},
            }
        ],
        {'naota_doc_file': {'call': None}},
    )


mcp_hub.discover_all = _find_gia

_goi_val = list()


def _flow_khong_utility(prov, key, model, messages, reasoning='off'):
    _goi_val.append({'prov': prov, 'co_tool': False, 'messages': [dict(mat) for mat in messages]})

    async def _producer():
        yield {'type': 'text', 'content': 'Chào anh chị.'}
        yield {'type': 'usage', 'input': 10, 'output': 5}

    return _producer()


def _lam_flow_co_utility(prov):
    def _callable_obj(*a, **kw):
        _goi_val.append({'prov': prov, 'co_tool': True})

        async def _producer():
            yield {'type': 'tool_call', 'name': 'naota_doc_file'}
            yield {'type': 'text', 'content': 'Em làm xong rồi ạ.'}
            yield {'type': 'usage', 'input': 20, 'output': 7}

        return _producer()

    return _callable_obj


main._api_stream = _flow_khong_utility
for _ten_val in (
    'openrouter_chat_with_mcp',
    'openai_chat_with_mcp',
    'gemini_chat_with_mcp',
    'groq_chat_with_mcp',
    'deepseek_chat_with_mcp',
    'ollama_chat_with_mcp',
    'ollama_local_chat_with_mcp',
    'openai_compat_chat_with_mcp',
    'anthropic_chat_with_mcp',
    'anthropic_compat_chat_with_mcp',
    'muse_chat_with_mcp',
    'responses_with_mcp',
):
    setattr(main.engine, _ten_val, _lam_flow_co_utility(_ten_val))
main.openai_oauth.valid_creds = lambda: {'access_token': 'tok', 'account_id': 'acc'}
# Gói Claude Code KHÔNG đi qua engine.*_chat_with_mcp nữa: Nó dựng engine
# Claude Code thật (đường mượn token OAuth đã gỡ - xem server/claude_auth.py).
# Giả ở đúng tầng đó. Rào an toàn của nhánh này được canh riêng ở
# test_chatbot_cach_ly.py mục "bốn lớp".
main._claude_sub_stream_tools = _lam_flow_co_utility('_claude_sub_stream_tools')
# Antigravity: the bot's hub tools in an isolated `agy acp` session. Its
# layers are tested in test_agy_bot_isolated.py; faked here at the same level
# as Claude Code's.
main._antigravity_bot_stream = _lam_flow_co_utility('_antigravity_bot_stream')


# Mức Toàn quyền đi ĐƯỜNG CỦA KÊNH ADMIN. Giả đúng các tầng của đường đó:
# engine API qua `_api_stream_mcp`, bốn engine CLI/gói thuê bao qua object
# engine của chúng. Mỗi lượt ghi lại prompt để kiểm vai Agent có mặt.
async def _interface_mcp_admin(prov, key, model, messages, reasoning='off', brain=None, **kw):
    _goi_val.append(
        {
            'prov': prov,
            'co_tool': True,
            'duong': 'admin',
            'brain': brain,
            'prompt': messages[0]['content'],
            'hoi': messages[-1]['content'],
        }
    )

    async def _gen_item():
        yield {'type': 'text', 'content': 'Em làm xong rồi ạ.'}

    return _gen_item()


class _EngineAdminGia:
    def __init__(self, *a, **kw) -> None:
        self.session_id = None
        self.cwd = kw.get('cwd')
        self.model = kw.get('model')
        self.instructions = kw.get('instructions', '')
        self.system_prompt = kw.get('system_prompt', '')
        self.tag = kw.get('tag', '')
        # Codex takes its thinking level as `-c model_reasoning_effort=...`
        # here (claude_cli.CodexCLI). Since the default level became "high" a
        # turn with no settings reaches that code, as it does on a real
        # machine.
        self.extra_config = list()
        self.effort = None

    def is_available(self):
        return True

    async def query(self, prompt):
        _goi_val.append(
            {
                'prov': 'cli',
                'co_tool': True,
                'duong': 'admin',
                'brain': self.cwd,
                'prompt': self.instructions or self.system_prompt,
                'hoi': prompt,
            }
        )
        yield {'type': 'final', 'content': 'Em làm xong rồi ạ.'}


main._api_stream_mcp = _interface_mcp_admin
main.grok_cli.GrokCLI = _EngineAdminGia
main.antigravity_cli.AntigravityCLI = _EngineAdminGia
main.CodexCLI = _EngineAdminGia
main.claude_engine = lambda **kw: _EngineAdminGia(**kw)
for _handle in ('_apply_grok_hub', '_apply_antigravity_hub', '_apply_codex_hub', '_apply_mcp'):
    setattr(main, _handle, lambda *a, **kw: None)
main.openai_oauth.write_codex_auth = lambda *a, **kw: None


def chay(prov, kind, bot, sess=None, hoi='giá bao nhiêu'):
    return asyncio.run(
        main._tg_answer_engine(
            hoi,
            {'chat_id': '1', 'chat_type': 'private'},
            None,
            chat_id='1',
            sess=sess
            if sess is not None
            else {'last': None, 'sent': set(), 'or': None, 'cli': None},
            brain='brain-bot',
            mcfg={},
            prov=prov,
            kind=kind,
            api_key='k',
            api_model='m',
            bot=bot,
        )
    )


_goi_val.clear()
ret = chay('openrouter', 'api', {**robot, 'muc_quyen': 'suggest'})
verify(
    'mức Chỉ đọc -> đi đường KHÔNG tool',
    isinstance(ret, dict) and _goi_val and _goi_val[-1]['co_tool'] is False,
)

# Fail-closed, và đây là mục quan trọng nhất cả file: mọi giá trị KHÔNG nằm
# trong danh sách đã khai đều phải rơi về đường không tool, không phải "khác
# suggest thì mở".
for xau_val in (None, '', 'sugest', 'toan_quyen', 'FULL ', 'auto ', 1, True, 'readonly'):
    _goi_val.clear()
    chay('openrouter', 'api', {**robot, 'muc_quyen': xau_val})
    mo_val = bool(_goi_val) and _goi_val[-1]['co_tool']
    # "FULL " và "auto " có khoảng trắng thừa: mã chuẩn hoá bằng
    # strip().lower() nên chúng HỢP LỆ và mở tool. Giữ chúng trong danh sách
    # để ai đó bỏ strip() thì test đỏ ngay.
    nen_mo_val = str(xau_val).strip().lower() in chatbot_store.MUC_NANG
    verify(f"mức lạ {xau_val!r} -> {'có' if nen_mo_val else 'KHÔNG'} tool", mo_val is nen_mo_val)

# Bản ghi thiếu hẳn khoá (bot tạo trước đây, đọc thẳng từ file cũ chứ không qua _public).
_goi_val.clear()
_khong_khoa_val = {key_name: val for key_name, val in robot.items()}
chay('openrouter', 'api', _khong_khoa_val)
verify('bản ghi THIẾU HẲN khoá muc_quyen -> không tool', _goi_val[-1]['co_tool'] is False)


# ------------------------------------ 4. Mức đi thẳng xuống hub, cắm vào ĐÚNG
# brain của bot ------------------------------------
for mat in ('auto',):
    _goi_val.clear()
    _da_goi_val.clear()
    ret = chay('openrouter', 'api', {**robot, 'muc_quyen': mat})
    verify(
        f"mức '{mat}' -> đi đường CÓ tool",
        isinstance(ret, dict) and _goi_val[-1]['co_tool'] is True,
    )
    verify(
        f"mức '{mat}' truyền THẲNG xuống hub, không qua bảng dịch", _da_goi_val.get('mode') == mat
    )
    verify(
        f"mức '{mat}' cắm hub vào brain của BOT",
        _da_goi_val.get('vault_root') == str(main._brain_root('brain-bot')),
    )


# ------------------------------------ 4b. Toàn quyền = kênh admin
# ------------------------------------ Lỗi đã gặp: bật Toàn quyền trong bot mà
# không dùng được MCP; Toàn quyền phải giống kênh admin. Trước đó Toàn quyền
# vẫn đi đường hẹp của bot: Grok Build và Antigravity không có nhánh (gọi
# Anthropic API sai khoá), Claude Code tắt kết nối claude.ai, ChatGPT đi vòng
# tool tự dựng. Giờ mọi bộ não chạy ĐÚNG nhánh engine của kênh admin, giữ vai
# Agent.
_le_val = list()
for prov, kind in [(entry['id'], entry['kind']) for entry in main.PROVIDER_DEFS]:
    _goi_val.clear()
    ret = chay(prov, kind, {**robot, 'muc_quyen': 'full'})
    gen_item = _goi_val[-1] if _goi_val else {}
    if not (gen_item.get('duong') == 'admin' and isinstance(ret, dict) and ret.get('text')):
        _le_val.append(prov)
    elif not (gen_item.get('prompt') or '').startswith(
        main.BOT_FULL_HEAD
    ) or 'YOUR ROLE IN THIS CHAT' not in (gen_item.get('prompt') or ''):
        _le_val.append(prov + ' (thiếu vai Agent)')
    elif str(gen_item.get('brain') or '') not in ('brain-bot', str(main._brain_root('brain-bot'))):
        _le_val.append(prov + f" (sai brain: {gen_item.get('brain')})")
verify(
    f'cả {len(main.PROVIDER_DEFS)} bộ não ở mức Toàn quyền chạy đường kênh admin, giữ vai Agent, brain của bot',
    _le_val == [],
)
if _le_val:
    print('     lệch: ' + ', '.join(_le_val))
_goi_val.clear()
ret = chay('openrouter', 'api', {**robot, 'muc_quyen': 'full', '_anh': ['/tmp/anh-khach.jpg']})
verify(
    'Toàn quyền: ảnh khách gửi tới engine dưới dạng đường dẫn để mở bằng công cụ',
    '/tmp/anh-khach.jpg' in str((_goi_val[-1] if _goi_val else {}).get('hoi')),
)
# A full-access bot's first "Xin chào" was answered as Naota greeting the owner. Its prompt now opens with
# the bot's identity, and the message carries the customer label the narrow paths have had.
_goi_val.clear()
chay('openrouter', 'api', {**robot, 'muc_quyen': 'full'}, hoi='Xin chào')
_gen_item = _goi_val[-1] if _goi_val else {}
verify(
    'Toàn quyền: tin của khách mang nhãn tin khách',
    (main.chatbot_runtime.customer_label() + '\nXin chào') in str(_gen_item.get('hoi')),
)
verify(
    'Toàn quyền: prompt mở đầu bằng danh tính của bot, không phải Naota',
    str(_gen_item.get('prompt') or '').startswith(main.BOT_FULL_HEAD)
    and 'You are not Naota here' in main.BOT_FULL_HEAD,
)

# ------------------------------------ 5. Mức Được ghi: mọi bộ não có đường
# công cụ hẹp đều dùng được, hai CLI còn lại nói thật
# ------------------------------------ Đây là lời hứa gốc của Naota, và là chỗ
# dễ hụt nhất: `_api_stream_mcp` chỉ phục vụ sáu engine API, nên copy nguyên
# nó sang là hai gói thuê bao lặng lẽ chạy không tool. Chủ đặt Toàn quyền, bot
# vẫn lễ phép trả lời, và không làm gì cả. Grok Build không có đường hẹp an
# toàn (CLI có lệnh máy riêng). Trước đây nó rơi vào `anthropic_chat_with_mcp`
# với khoá sai, và section này vẫn XANH vì hàm đó bị giả thành công ở trên -
# đúng cách lỗi chủ báo đã lọt qua. Giờ nó được tách riêng và phải nói thật
# với chủ. Antigravity has a narrow path (`_antigravity_bot_stream`), so it
# joins the loop above.
_CLI_KHONG_HEP_val = ('grok-cli',)
_thieu_val = list()
for prov, kind in [
    (entry['id'], entry['kind'])
    for entry in main.PROVIDER_DEFS
    if entry['id'] not in _CLI_KHONG_HEP_val
]:
    _goi_val.clear()
    ret = chay(prov, kind, {**robot, 'muc_quyen': 'auto'})
    if not (_goi_val and _goi_val[-1]['co_tool'] and isinstance(ret, dict) and ret.get('text')):
        _thieu_val.append(prov)
verify(f'mọi bộ não có đường hẹp đều gọi được tool ở mức Được ghi', _thieu_val == [])
if _thieu_val:
    print('     bị bỏ lại: ' + ', '.join(_thieu_val))
_ao = {'anthropic_chat_with_mcp': main.engine.anthropic_chat_with_mcp}
main.engine.anthropic_chat_with_mcp = lambda *a, **kw: (_ for _ in ()).throw(
    AssertionError('gọi sai engine')
)
main._grok_sub_stream = main._antigravity_sub_stream = lambda *a, **kw: _flow_khong_utility(
    'cli', '', '', []
)
for prov in _CLI_KHONG_HEP_val:
    _goi_val.clear()
    ret = chay(prov, 'cli', {**robot, 'muc_quyen': 'auto'})
    cb_val = (ret or {}).get('canh_bao') if isinstance(ret, dict) else ''
    verify(
        f'{prov} ở mức Được ghi: vẫn trả lời, KHÔNG gọi nhầm Anthropic API',
        isinstance(ret, dict)
        and ret.get('text')
        and not any(gen_item.get('co_tool') for gen_item in _goi_val),
    )
    verify(
        f'{prov} ở mức Được ghi: nói thật với chủ và chỉ đường ra (Toàn quyền)',
        bool(cb_val) and 'Toàn quyền' in cb_val,
    )
main.engine.anthropic_chat_with_mcp = _ao['anthropic_chat_with_mcp']


# ------------------------------------ 5b. Engine không chạy nổi vòng tool ->
# bot vẫn phải TRẢ LỜI ------------------------------------ Đây là ca ĐÃ XẢY
# RA THẬT, không phải phòng xa. Bản cũ nối mức Được ghi của gói ChatGPT vào
# `engine.responses_with_mcp` - một hàm tới lúc đó CHƯA TỪNG được gọi từ đâu
# và tự ghi EXPERIMENTAL trong docstring. Chạy thật thì nó trả rỗng, và hậu
# quả không dừng ở "tính năng mới chưa chạy": MỌI câu người ta nhắn cho bot
# đều nhận một lời xin lỗi kỹ thuật. Luật rút ra, và đây là thứ file này canh:
# **nâng mức quyền không được phép LẤY ĐI năng lực đã có.** Bot chạy tốt ở mức
# Chỉ đọc thì nâng lên Được ghi, xấu nhất, phải vẫn chạy như mức Chỉ đọc - kèm
# một câu nói rõ cho chủ, chứ không được chết.
def _lam_flow_rong(prov):
    def _callable_obj(*a, **kw):
        _goi_val.append({'prov': prov, 'co_tool': True})

        async def _producer():
            yield {
                'type': 'error',
                'content': 'ChatGPT trả về rỗng (backend Codex chưa hỗ trợ tool).',
            }

        return _producer()

    return _callable_obj


for _ten_val in ('openrouter_chat_with_mcp', 'responses_with_mcp'):
    setattr(main.engine, _ten_val, _lam_flow_rong(_ten_val))

_goi_val.clear()
ret = chay('openai-oauth', 'oauth', {**robot, 'muc_quyen': 'auto'})
verify(
    'engine không gọi nổi tool -> bot VẪN trả lời được', isinstance(ret, dict) and ret.get('text')
)
verify(
    'và lượt đó chạy lại bằng stream KHÔNG tool',
    len(_goi_val) == 2 and _goi_val[0]['co_tool'] is True and _goi_val[1]['co_tool'] is False,
)
# Trả lời được nhưng chạy THIẾU QUYỀN so với mức chủ đặt. Im lặng ở đây là
# kiểu hỏng tệ nhất: chủ tưởng bot đang làm việc thật, còn nó chỉ đang nói
# chuyện.
_cb = (ret or {}).get('canh_bao') or ''
verify('và kèm cảnh báo cho chủ, không im lặng hạ mức', bool(_cb))
verify('cảnh báo nói rõ mức đang chạy khác mức đã đặt', 'Chỉ đọc' in _cb and 'Được ghi' in _cb)
verify('cảnh báo nói luôn việc cần làm', 'trang Models' in _cb or 'hạ mức' in _cb)

# Cảnh báo phải đi tới THẺ BOT, không chỉ nằm trong biến. Và phải tách khỏi
# `loi` - `loi` kéo theo bộ đếm bí rồi kéo theo gọi người trực, trong khi đây
# là lượt trả lời bình thường.
import chatbot_log  # noqa: E402

chatbot_log.ghi('bot_cb', {'hoi': 'x', 'dap': 'y', 'canh_bao': 'chạy thiếu quyền'})
verify(
    'nhật ký giữ cảnh báo tách khỏi lỗi',
    chatbot_log.canh_bao_gan_nhat('bot_cb') == 'chạy thiếu quyền'
    and chatbot_log.loi_gan_nhat('bot_cb') == '',
)
verify(
    'lượt có cảnh báo KHÔNG bị tính là bí (không gọi người trực oan)',
    chatbot_log.doc('bot_cb')[0].get('bi') is False,
)
verify(
    'thẻ bot nhận được cảnh báo lượt gần nhất',
    'b["canh_bao_luot"] = chatbot_log.canh_bao_gan_nhat(b["id"])'
    in (SERVER / 'main.py').read_text(encoding='utf-8'),
)

main._api_stream = _flow_hong_luon = lambda *a, **kw: _producer_rong()


def _producer_rong():
    async def _gen_item():
        yield {'type': 'error', 'content': 'hết quota'}

    return _gen_item()


ret = chay('openai-oauth', 'oauth', {**robot, 'muc_quyen': 'auto'})
verify(
    'gãy cả hai đường -> mới báo hỏng, và nói đúng lý do', isinstance(ret, str) and 'quota' in ret
)
main._api_stream = _flow_khong_utility
for _ten_val in ('openrouter_chat_with_mcp', 'responses_with_mcp'):
    setattr(main.engine, _ten_val, _lam_flow_co_utility(_ten_val))


# Hub không trả tool nào (chưa đấu nguồn nào, hoặc hub tắt): bot vẫn phải TRẢ
# LỜI được thay vì im. Nhưng lượt đó là "chỉ chat", nên nó phải đi đúng stream
# không tool chứ không gọi vòng tool rỗng - vòng tool rỗng thì engine API nào
# cũng có con báo lỗi schema.
async def _find_rong(mode='full', vault_root=None, **kw):
    return [], {}


mcp_hub.discover_all = _find_rong
_goi_val.clear()
ret = chay('openrouter', 'api', {**robot, 'muc_quyen': 'auto'})
verify('hub không có tool nào -> bot vẫn trả lời được', isinstance(ret, dict) and ret.get('text'))
verify('và lượt đó rơi về stream không tool', _goi_val[-1]['co_tool'] is False)
verify(
    'chưa đấu nguồn nào cũng phải cảnh báo, đừng để chủ tưởng bot đang làm việc',
    bool((ret or {}).get('canh_bao')),
)


async def _find_no(mode='full', vault_root=None, **kw) -> None:
    raise RuntimeError('hub sập')


mcp_hub.discover_all = _find_no
ret = chay('openrouter', 'api', {**robot, 'muc_quyen': 'auto'})
verify('hub nổ -> bot vẫn trả lời, không gãy lượt', isinstance(ret, dict) and ret.get('text'))
mcp_hub.discover_all = _find_gia


# ------------------------------------ 6. Nhật ký ghi lại mức lượt đó CHẠY
# THẬT ------------------------------------ Chủ hạ mức sau một sự cố thì cấu
# hình hiện tại không còn nói lên được "hôm đó bot làm gì".
import chatbot_log  # noqa: E402

chatbot_log.ghi('bot_test_muc', {'hoi': 'x', 'dap': 'y', 'muc_quyen': 'full'})
verify(
    'nhật ký giữ mức quyền của từng lượt',
    chatbot_log.doc('bot_test_muc')[0].get('muc_quyen') == 'full',
)
chatbot_log.ghi('bot_test_muc2', {'hoi': 'x', 'dap': 'y'})
verify(
    'lượt không khai mức -> ghi là Chỉ đọc',
    chatbot_log.doc('bot_test_muc2')[0].get('muc_quyen') == 'suggest',
)


# ------------------------------------ 7. Route: chặn nâng quyền, và trả về ĐỦ
# thứ giao diện cần để hỏi lại ------------------------------------
_code_text = (SERVER / 'main.py').read_text(encoding='utf-8')
verify(
    'route tạo bot nhận mức quyền + xác nhận',
    'muc_quyen: str = Form("")' in _code_text and 'xac_nhan_rui_ro: str = Form("")' in _code_text,
)
verify(
    'route trả can_force kèm lý do, không im lặng hạ mức',
    '"can_force": True' in _code_text and 'chatbot_store.canh_bao_muc(m)' in _code_text,
)
verify(
    'danh sách bot kèm luôn nhãn + cảnh báo từng mức (giao diện không chép cứng)',
    '"muc_quyen": [' in _code_text and 'chatbot_store.nhan_muc(m)' in _code_text,
)
# 404 CHỈ dành cho "không có bot nào id đó". Mọi lý do từ chối khác (xác nhận
# rủi ro, slug Agent hỏng) là 400 - bot có thật, chỉ yêu cầu sai. Liệt kê
# ngược lại (mặc định 404, trừ ra một trường hợp) thì mỗi lý do mới thêm vào
# kho lại đi ra ngoài dưới dạng "không tìm thấy bot".
verify(
    'rào xác nhận trả 400 chứ không phải 404',
    'status_code=404 if err == chatbot_store.LOI_KHONG_CO_BOT else 400' in _code_text,
)

print('')
if _breaks:
    print(f'ĐỎ {len(_breaks)} mục: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('Tất cả xanh.')
