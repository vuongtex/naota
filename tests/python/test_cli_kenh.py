"""Kênh CLI: chat qua HTTP, token API, và hợp đồng đầu ra cho terminal.

    python tests/run.py cli_kenh

Bốn thứ file này canh, theo đúng thứ tự rủi ro.

1. **Lượt CLI phải đi qua ĐÚNG vỏ mà Telegram đang chạy.** Vỏ đó (`_tg_answer`)
   là chỗ duy nhất biết khớp phiên trong kho, ghi bộ nhớ hội thoại, gắn trace
   runtime và chấm chất lượng. Viết vỏ thứ hai thì lượt CLI vắng mặt ở
   `/sessions` và ở vòng tự học - đúng lỗ hổng nhánh Telegram từng dính trước
   đây, chỉ khác là lần này biết trước mà vẫn làm.

2. **Token là cửa MỚI vào một máy chủ đang phơi ra Internet.** Nên: băm khi lưu,
   so bằng compare_digest, thu hồi là chết ngay, và KHÔNG được dùng token để đẻ
   token.

3. **Kênh phải đi tới tận hợp đồng đầu ra.** Thiếu nhánh `cli` thì Naota trả
   markdown của web và người dùng nhận một đống ký tự gạch dọc trong terminal.

4. **Luật Unix của CLI.** Câu trả lời ra stdout, mọi thứ khác ra stderr. Hỏng
   luật đó thì `naota "..." > ghi-chu.md` dính spinner vào giữa nội dung.
"""

from _paths import ROOT, SERVER, moi_duong_dan  # noqa: E402,F401
import asyncio, json, os, sys, tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-cli-')

import config as cfg  # noqa: E402
import channel_context  # noqa: E402
import context_compiler  # noqa: E402
import main  # noqa: E402

_breaks = list()


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


_code_text = (ROOT / 'server' / 'main.py').read_text(encoding='utf-8')


# ------------------------------------ 1. Chat qua HTTP dùng lại vỏ của
# Telegram ------------------------------------ moi_duong_dan: đi đệ quy qua
# router con - đọc thẳng app.routes NỔ AttributeError từ fastapi 0.141 (đối
# tượng bọc _IncludedRouter không có .path). Xem _paths.moi_route().
_locations = moi_duong_dan(main.app)
verify('có endpoint chat một lượt', '/chat' in _locations)
verify('có endpoint chat dạng luồng', '/chat/stream' in _locations)

# CANARY quan trọng nhất của cả file: hai endpoint phải gọi _tg_answer với
# channel="cli", không được có lõi riêng. The closing parenthesis is not
# pinned, for the same reason as the line below: the `agent` field of /chat
# goes on through this very call.
verify(
    'CANARY: lượt CLI đi qua đúng vỏ chung, không đẻ lõi thứ hai',
    'await _tg_answer(message, meta=meta, progress=progress, channel="cli"' in _code_text,
)
# Không ghim dấu đóng ngoặc: thứ cần canh là vỏ chung CÓ tham số kênh, không
# phải vỏ chung vĩnh viễn không được thêm tham số nào nữa (Bot chuyên trách
# thêm `bot=None`).
verify(
    'vỏ chung nhận tham số kênh',
    'async def _tg_answer(text, meta=None, progress=None, channel="telegram"' in _code_text,
)
verify(
    'trace runtime gắn đúng kênh',
    'conv_sid or f"{channel}:{chat_id}", brain, channel)' in _code_text,
)
verify(
    'chấm chất lượng cũng theo kênh',
    '(out.get("text") or "") if isinstance(out, dict) else str(out or ""),\n            channel,'
    in _code_text,
)
# Bật cờ telegram_running cho lượt CLI là dạy Naota công thức gửi file qua
# Telegram trong khi người hỏi đang ngồi ở terminal - nó sẽ hứa gửi rồi không
# ai nhận được gì.
verify(
    'CANARY: lượt CLI không bị dạy công thức gửi file Telegram',
    'telegram_running=(channel == "telegram")' in _code_text,
)

verify('khoá phiên CLI có tiền tố riêng', main._cli_sess_key('abc') == 'cli:abc')
verify('phiên trống về mặc định', main._cli_sess_key('') == 'cli:default')
# Khoá đi thẳng vào tên file/log nên phải lọc; và người dùng gõ gì cũng không
# được thành đường dẫn lạ.
verify('CANARY: khoá phiên lọc ký tự lạ', main._cli_sess_key('../../etc/passwd') == 'cli:etcpasswd')
verify('khoá phiên có trần độ dài', len(main._cli_sess_key('x' * 500)) <= 68)

_good = main._cli_payload({'text': 'xong', 'files': ['/a/b.md'], 'ctx_path': 'fast'}, 'cli:t1')
verify(
    'gói trả lời mang đủ chữ, phiên, file, đường chạy',
    _good['ok']
    and _good['text'] == 'xong'
    and _good['session'] == 'cli:t1'
    and _good['files'] == ['/a/b.md']
    and _good['ctx_path'] == 'fast',
)
# Lõi trả CHUỖI nghĩa là lỗi. Đóng gói nhầm thành ok=true là CLI in lỗi ra
# stdout rồi thoát 0, và script gọi nó tưởng mọi thứ ổn.
verify(
    'CANARY: lõi trả chuỗi = lỗi, không được đóng gói thành thành công',
    main._cli_payload('engine chết', 'cli:t1')['ok'] is False,
)


# ------------------------------------ 2. Token API
# ------------------------------------
_tmv = cfg.create_api_token('laptop', 'full')
verify('tạo được token', _tmv['token'].startswith(cfg.TOKEN_PREFIX))
verify('token đủ dài để không dò được', len(_tmv['token']) >= 40)
verify('bản thô KHÔNG lộ ra ở chỗ khác', all('token' not in xval for xval in cfg.list_api_tokens()))
verify(
    'CANARY: bản băm không bao giờ rời đĩa',
    all('hash' not in xval for xval in cfg.list_api_tokens()),
)
verify('có tiền tố để người dùng nhận ra token nào', _tmv['prefix'] and len(_tmv['prefix']) <= 12)

_unparsed = (cfg.STATE_DIR / '.api_tokens.json').read_text(encoding='utf-8')
verify('CANARY: token thô KHÔNG nằm trên đĩa', _tmv['token'] not in _unparsed)
verify('trên đĩa chỉ có bản băm', 'hash' in _unparsed)

verify('token đúng thì qua', bool(cfg.verify_api_token(_tmv['token'], '/chat')))
verify('token sai thì trượt', cfg.verify_api_token('nts_khonghopl', '/chat') is None)
verify('chuỗi không đúng tiền tố cũng trượt', cfg.verify_api_token('abc123', '/chat') is None)
verify('rỗng thì trượt', cfg.verify_api_token('', '/chat') is None)

_tc = cfg.create_api_token('chỉ chat', 'chat')
verify('scope chat vào được đường chat', bool(cfg.verify_api_token(_tc['token'], '/chat')))
verify('scope chat vào được /version', bool(cfg.verify_api_token(_tc['token'], '/version')))
# Danh sách TRẮNG: đường nào không khai thì trượt. Sai chiều (danh sách đen)
# là mỗi endpoint mới thêm vào server tự động phơi ra cho token hẹp.
verify(
    'CANARY: scope chat KHÔNG chạm được cài đặt',
    cfg.verify_api_token(_tc['token'], '/settings') is None,
)
verify(
    'CANARY: scope chat KHÔNG chạm được kho token',
    cfg.verify_api_token(_tc['token'], '/auth/tokens') is None,
)

verify('thu hồi được', cfg.revoke_api_token(_tmv['id']) is True)
verify('CANARY: thu hồi rồi là chết ngay', cfg.verify_api_token(_tmv['token'], '/chat') is None)
verify('thu hồi id không có thì báo false', cfg.revoke_api_token('tok_khongco') is False)

# So sánh phải là compare_digest trên bản băm. So chuỗi thường thoát sớm ở ký
# tự đầu khác nhau, và chênh lệch thời gian đó đủ để dò token theo từng ký tự.
_conf_code_text = (ROOT / 'server' / 'config.py').read_text(encoding='utf-8')
verify(
    'CANARY: so token bằng compare_digest, không so chuỗi',
    'secrets.compare_digest(str(x.get("hash") or ""), h)' in _conf_code_text,
)
verify('băm bằng sha256', 'hashlib.sha256' in _conf_code_text)

_ip = '203.0.113.9'
verify('chưa sai lần nào thì không bị chặn', cfg.token_ip_banned(_ip) is False)
# Đưa vào đây một token THẬT, không phải chuỗi giả ngắn. Thứ giữ token khỏi
# nhật ký là phép cắt [:12] trong note_token_failure; chuỗi giả ngắn thì cắt
# hay không cũng ra một kết quả, nên test sẽ mù đúng cái nó định canh. Kẻ dò
# thật cũng gửi token dài chứ không gửi "nts_thu".
for _ in range(cfg._FAIL_MAX):
    cfg.note_token_failure(_ip, _tc['token'])
verify('CANARY: sai quá nhiều thì IP bị chặn', cfg.token_ip_banned(_ip) is True)
_audit = (cfg.STATE_DIR / 'auth_audit.jsonl').read_text(encoding='utf-8')
verify('có ghi nhật ký để một cuộc dò nhìn thấy được', _tc['token'][:12] in _audit)
verify('CANARY: nhật ký chỉ ghi tiền tố, KHÔNG ghi token thô', _tc['token'] not in _audit)

verify(
    'CANARY: không cho dùng token để đẻ token',
    'Tạo token phải đăng nhập bằng trình duyệt' in _code_text,
)
verify('hàng rào xác thực có nhánh Bearer', '_token_ok(request, path)' in _code_text)
verify('chặn dò được kiểm TRƯỚC khi băm', 'if cfgmod.token_ip_banned(ip):' in _code_text)
# Nhánh token phải nằm SAU nhánh cookie: dashboard gọi hàng chục request mỗi
# lần mở trang, bắt nó đọc file token mỗi lần là trả giá cho một thứ nó không
# dùng.
verify(
    'nhánh token đặt sau nhánh cookie',
    _code_text.index('cfgmod.valid_session(request.cookies')
    < _code_text.index('if not _token_ok(request, path)'),
)


# ------------------------------------ 3. Kênh cli đi tới tận hợp đồng đầu ra
# ------------------------------------
_khoi = channel_context.build_channel_block('cli', {'host': 'macbook'})
verify('khối kênh nhận diện đúng nguồn', 'Naota CLI' in _khoi)
verify('có tên máy để Naota biết đang nói với ai', 'macbook' in _khoi)
verify('CANARY: cấm bảng markdown trong terminal', 'NEVER use tables' in _khoi)
verify('CANARY: cấm nhúng ảnh, bắt in đường dẫn', 'ABSOLUTE PATH' in _khoi)
# Khối của web dạy công thức "chat_id":"web:..." - lọt sang CLI là Naota gắn sai người nhận.
verify('CANARY: không lẫn công thức của kênh web', 'web:' not in _khoi)

_hdr = context_compiler.ContextCompiler._channel_contract('cli')
verify('hợp đồng đầu ra biết kênh cli', 'terminal' in _hdr.lower())
verify('hợp đồng cấm bảng', 'Markdown' in _hdr)
_output = context_compiler.ContextCompiler._output_contract_text('cli')
verify('phần cách trả lời cũng biết kênh cli', 'CLI' in _output)


# ------------------------------------ 4. Gói CLI: luật Unix và luật phụ thuộc
# ------------------------------------
_CLI_val = ROOT / 'cli'
verify('có gói CLI', (_CLI_val / 'pyproject.toml').is_file())
_pyproj = (_CLI_val / 'pyproject.toml').read_text(encoding='utf-8')
verify('lệnh cài xong tên là naota', 'naota = "naota_cli.__main__:main"' in _pyproj)
# Gói này phải cài được trên máy chưa từng có Naota. Kéo theo fastapi/uvicorn
# là bắt người dùng tải cả một web framework về chỉ để gõ một câu hỏi. Soát
# ĐÚNG dòng dependencies chứ không quét cả file: chính lời giải thích trong
# pyproject có nhắc tên những gói bị cấm, nên quét cả file là test tự bắt lời
# chú thích của mình. Đã dính đúng bẫy này một lần nên lần này viết cho chắc.
_requirements = ''
for _dong_val in _pyproj.split('\n'):
    if _dong_val.strip().startswith('dependencies'):
        _requirements = _dong_val
verify('khai được danh sách phụ thuộc', bool(_requirements))
for _cam in ('fastapi', 'uvicorn', 'starlette', 'pydantic', 'rich'):
    verify(f'CANARY: CLI không kéo theo {_cam}', _cam not in _requirements)
verify('chỉ phụ thuộc httpx', _requirements.strip() == 'dependencies = ["httpx>=0.24"]')

_render = (_CLI_val / 'naota_cli' / 'render.py').read_text(encoding='utf-8')
verify('câu trả lời ra stdout', 'sys.stdout.write' in _render)
verify('trạng thái ra stderr', 'sys.stderr.write' in _render)
verify('CANARY: đúng MỘT chỗ ghi stdout', _render.count('sys.stdout.write') == 1)
verify('không tô màu khi đổ vào pipe', 'isatty' in _render)

_cmds = (_CLI_val / 'naota_cli' / 'commands.py').read_text(encoding='utf-8')
verify(
    'CANARY: gói lạ bị bỏ qua im lặng, không làm vỡ CLI', 'Mọi `type` lạ: BỎ QUA im lặng' in _cmds
)
verify('lỗi thì thoát khác 0', 'return 1' in _cmds)
verify('naota up nói rõ nó KHÔNG chứa server', 'KHÔNG chứa server bên trong' in _cmds)

_conf_cli = (_CLI_val / 'naota_cli' / 'config.py').read_text(encoding='utf-8')
verify('CANARY: file cấu hình chứa token phải chmod 600', '0o600' in _conf_cli)
verify('biến môi trường đè lên file (cho CI/Docker)', 'NAOTA_TOKEN' in _conf_cli)

# Chạy THẬT bộ phân tích tham số: `naota "câu hỏi"` phải là đường chính, không bắt gõ lệnh con.
sys.path.insert(0, str(_CLI_val))
import naota_cli.__main__ as cli_main  # noqa: E402

_goi_val = dict()
_goc_hoi_val = cli_main.cmd.hoi
cli_main.cmd.hoi = lambda args, cau, session='': _goi_val.setdefault('cau', cau) or 0
try:
    cli_main.main(['doanh', 'thu', 'tuần', 'này'])
    verify(
        'CANARY: gõ thẳng câu hỏi là chạy, không cần lệnh con',
        _goi_val.get('cau') == 'doanh thu tuần này',
    )
    _goi_val.clear()
    cli_main.main(['-q', 'hôm nay thế nào'])
    verify('cờ đứng trước câu hỏi vẫn hiểu', _goi_val.get('cau') == 'hôm nay thế nào')
finally:
    cli_main.cmd.hoi = _goc_hoi_val

# == agent <slug>: the turn runs as that agent of the brain. The option takes a value, so the slug ==
_observed = dict()
_goc_hoi_val, _goc_dialog = cli_main.cmd.hoi, cli_main.cmd.chat
cli_main.cmd.hoi = (
    lambda args, cau, session='': _observed.update(cau=cau, agent=getattr(args, 'agent', None)) or 0
)
cli_main.cmd.chat = lambda args: _observed.update(chat_agent=getattr(args, 'agent', None)) or 0
try:
    cli_main.main(['--agent', 'quick-check', 'kiểm tra merchant.example'])
    verify(
        '--agent before the question: slug goes to the option, not into the question',
        _observed.get('agent') == 'quick-check'
        and _observed.get('cau') == 'kiểm tra merchant.example',
    )
    _observed.clear()
    cli_main.main(['--brain', 'brain', 'hôm nay thế nào'])
    verify(
        '--brain with a value that is also a command name still asks the question',
        _observed.get('cau') == 'hôm nay thế nào',
    )
    _observed.clear()
    cli_main.main(['chat', '--agent', 'quick-check'])
    verify(
        'naota chat --agent <slug> keeps the agent', _observed.get('chat_agent') == 'quick-check'
    )
    _observed.clear()
    cli_main.main(['--agent', 'quick-check', 'chat'])
    verify(
        'naota --agent <slug> chat keeps the agent', _observed.get('chat_agent') == 'quick-check'
    )
    _observed.clear()
    cli_main.main(['hôm nay thế nào'])
    verify('no --agent: the agent stays empty', not _observed.get('agent'))
finally:
    cli_main.cmd.hoi, cli_main.cmd.chat = _goc_hoi_val, _goc_dialog


class _FakeClient:
    def __init__(self) -> None:
        self.sent = list()

    def post(self, path, data):
        self.sent.append((path, dict(data)))
        return {'ok': True, 'text': '(fake answer)', 'files': []}


_stub = _FakeClient()
_goc_caller = cli_main.cmd._client
cli_main.cmd._client = lambda args: _stub
try:
    _params = cli_main._parser().parse_args(['-q', '--agent', 'quick-check'])
    cli_main.cmd.hoi(_params, 'câu hỏi')
    _params = cli_main._parser().parse_args(['-q'])
    cli_main.cmd.hoi(_params, 'câu hỏi')
finally:
    cli_main.cmd._client = _goc_caller
verify(
    '--agent is sent as the `agent` form field of /chat',
    _stub.sent and _stub.sent[0][0] == '/chat' and _stub.sent[0][1].get('agent') == 'quick-check',
)
verify(
    'without --agent no `agent` field is sent (a plain question is unchanged)',
    len(_stub.sent) == 2 and 'agent' not in _stub.sent[1][1],
)

print('')
if _breaks:
    print(f'THẤT BẠI {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('OK - test_cli_kenh: tất cả pass')
