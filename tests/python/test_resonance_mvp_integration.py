"""Bộ chọn engine chỉ chữ của mục tiêu Auto, chạy trên aux_engine và mapper SDK thật.

    python tests/run.py resonance_mvp_integration -v
"""

import _paths  # noqa: F401  - server/ đã vào sys.path khi nạp _paths
import asyncio, os, sys, tempfile, types

_STATE = tempfile.mkdtemp(prefix='naota-resonance-m1-')
os.environ['NAOTA_STATE_DIR'] = _STATE

import aux_engine, goal_engine, goal_host  # noqa: E402

failures = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        failures.append(name)


# ─────────────── bộ chọn engine chỉ chữ, chạy trên aux_engine thật ───────────────
def fake_cli(allowed_tools=('naota_reply_policy_khong_cong_cu',)):
    # Giống engine Claude của _reply_policy_sandbox_engine: allowed_tools có giá trị thì cổng can_use_tool từ chối mọi
    # công cụ, và đó là cơ chế chỉ chữ duy nhất bộ chọn tin cho mắt Claude. cwd là thư mục tạm, như một thư mục trống
    # thật: strip_tools của Grok ghi .grok/config.toml vào cwd, còn cwd None thì nó ghi vào thư mục đang đứng (gốc
    # repo) và làm test_ignore_files đỏ.
    return types.SimpleNamespace(
        system_prompt='s',
        naota_vault=None,
        naota_mode='suggest',
        tag='resonance',
        model=None,
        cwd=tempfile.mkdtemp(prefix='res-cwd-'),
        allowed_tools=list(allowed_tools) if allowed_tools else None,
    )


CLAUDE = {'provider': 'anthropic-cli', 'model': 'sonnet'}


def stripped_swap(base, spec, settings=None):
    """Đi đúng đường thật: aux_engine.swap rồi strip_tools trên cùng engine gốc."""
    if settings is None:
        settings = {'model': {'auxiliary': spec}}
    swapped = aux_engine.swap(base, mode='suggest', tag='resonance', spec=spec, settings=settings)
    return aux_engine.strip_tools(swapped, base)


def pick(engine, base, spec):
    return goal_host.pick_text_only_link(engine, base, spec, aux_engine._FallbackChain)


def first_link(engine):
    return engine._all()[0] if isinstance(engine, aux_engine._FallbackChain) else engine


def check_claude_and_api_links():
    # Claude được chọn, máy có key OpenRouter: swap dựng chuỗi [Claude, OpenRouter free]. Phải giữ đúng Claude.
    base = fake_cli()
    with_openrouter = {
        'model': {
            'auxiliary': CLAUDE,
            'main': {'provider': 'anthropic-cli', 'model': 'opus'},
            'openrouter_key': 'sk-or-gia',
        }
    }
    chain = stripped_swap(base, CLAUDE, with_openrouter)
    check(
        'swap thật dựng chuỗi dự phòng khi có key OpenRouter',
        isinstance(chain, aux_engine._FallbackChain),
    )
    engine, info = pick(chain, base, CLAUDE)
    check(
        'chọn: giữ đúng Claude, bỏ mắt dự phòng',
        engine is base
        and info['provider'] == 'anthropic-cli'
        and info['fallback_links_dropped'] >= 1,
    )
    check('chọn: ghi model đã chọn', info['model'] == 'sonnet')

    # Không có mắt dự phòng: swap trả nguyên engine.
    base = fake_cli()
    engine, info = pick(stripped_swap(base, CLAUDE), base, CLAUDE)
    check(
        'chọn: không chuỗi thì giữ nguyên Claude',
        engine is base and info['fallback_links_dropped'] == 0,
    )

    # Chọn Antigravity: strip_tools không tắt được công cụ của agy nên lùi về Claude. Phải chặn, không chạy thay.
    base = fake_cli()
    antigravity = {'provider': 'antigravity-cli', 'model': ''}
    engine, info = pick(stripped_swap(base, antigravity), base, antigravity)
    check(
        'chọn: Antigravity bị lùi về Claude thì chặn',
        engine is None and info.get('blocked'),
    )

    # Chọn OpenRouter có key: mắt đầu là engine API đã tắt công cụ.
    base = fake_cli()
    openrouter = {'provider': 'openrouter', 'model': 'x/y'}
    settings = {'model': {'auxiliary': openrouter, 'openrouter_key': 'sk-or-gia'}}
    engine, info = pick(stripped_swap(base, openrouter, settings), base, openrouter)
    check(
        'chọn: OpenRouter giữ mắt API, không lùi về Claude',
        engine is not None
        and engine is not base
        and info['provider'] == 'openrouter'
        and getattr(engine, 'no_tools', False) is True,
    )

    # Mắt Claude mà KHÔNG có allowed_tools thì không gì chặn công cụ: không được khai là chỉ chữ.
    open_claude = fake_cli(allowed_tools=None)
    engine, info = goal_host.pick_text_only_link(open_claude, open_claude, CLAUDE)
    check(
        'chọn: Claude không có cổng chặn công cụ thì chặn',
        engine is None and info.get('blocked'),
    )


check_claude_and_api_links()

CODEX = {'provider': 'openai-oauth', 'model': 'gpt-5'}
GROK = {'provider': 'grok-cli', 'model': ''}


def check_codex(sandbox_env):
    import claude_cli

    os.environ['NAOTA_CODEX_SANDBOX'] = sandbox_env
    base = fake_cli()
    swapped = stripped_swap(base, CODEX)
    codex = first_link(swapped)
    check(
        f'Codex thật (sandbox={sandbox_env}): builder dựng đúng CodexCLI',
        isinstance(codex, claude_cli.CodexCLI),
    )
    # strip_tools giờ đưa Codex về chế độ chỉ chữ (tắt công cụ native, không MCP, sandbox chỉ đọc kể cả khi
    # NAOTA_CODEX_SANDBOX=off), nên lượt mục tiêu Auto chạy được trên gói ChatGPT thay vì bị chặn.
    check(
        f'Codex thật (sandbox={sandbox_env}): strip_tools ép sandbox chỉ đọc',
        codex.sandbox == 'read-only',
    )
    engine, info = pick(swapped, base, CODEX)
    check(
        f'chọn: Codex (sandbox={sandbox_env}) chỉ chữ được nhận, giữ đúng provider',
        engine is codex
        and info.get('text_only') is True
        and info.get('provider') == 'openai-oauth',
    )
    # Codex dựng KHÔNG qua strip_tools vẫn còn công cụ native: phải bị từ chối trước mọi lần gọi.
    raw = aux_engine.swap(
        fake_cli(),
        mode='suggest',
        tag='resonance',
        spec=CODEX,
        settings={'model': {'auxiliary': CODEX}},
    )
    if sandbox_env == 'off':
        check(
            'Codex thật (sandbox=off): builder để sandbox None trước strip_tools',
            first_link(raw).sandbox is None,
        )
    engine, info = goal_host.pick_text_only_link(raw, None, CODEX, aux_engine._FallbackChain)
    check(
        f'chọn: Codex chưa qua strip_tools (sandbox={sandbox_env}) vẫn bị chặn',
        engine is None and info.get('blocked'),
    )


def check_grok():
    import grok_cli

    base = fake_cli()
    swapped = stripped_swap(base, GROK)
    check('Grok thật: builder dựng đúng GrokCLI', isinstance(first_link(swapped), grok_cli.GrokCLI))
    engine, info = pick(swapped, base, GROK)
    check(
        'chọn: Grok bị chặn trước khi gọi vì còn công cụ native',
        engine is None and info.get('blocked'),
    )


def check_native_tool_engines():
    """Review P1-2: Codex và Grok còn công cụ NATIVE (strip_tools chỉ gỡ MCP). Dựng bằng builder THẬT qua aux_engine.swap;
    chỉ giả availability để không cần CLI trên máy, KHÔNG chạy CLI."""
    real_availability = aux_engine.availability
    aux_engine.availability = lambda spec, settings=None: (True, '')
    try:
        for sandbox_env in ('auto', 'off'):
            check_codex(sandbox_env)
        os.environ.pop('NAOTA_CODEX_SANDBOX', None)
        check_grok()
    finally:
        aux_engine.availability = real_availability
        os.environ.pop('NAOTA_CODEX_SANDBOX', None)


check_native_tool_engines()


# ─────────── Review P1-1: Claude kết thúc LỖI nhưng vẫn có chữ (đi qua mapper SDK thật) ───────────
def sdk_result(is_error, subtype, result, usage=None, cost=0.01):
    import claude_sdk_engine
    from claude_agent_sdk import ResultMessage

    message = ResultMessage(
        subtype=subtype,
        duration_ms=1200,
        duration_api_ms=900,
        is_error=is_error,
        num_turns=1,
        session_id='s_m1',
        total_cost_usd=cost,
        usage=usage or {'input_tokens': 100, 'output_tokens': 5},
        result=result,
    )
    events, _sid = claude_sdk_engine.map_message(message)
    return events


class SaidEngine:
    def __init__(self, events):
        self.events = events

    async def query(self, prompt):
        for event in self.events:
            yield event


def one_turn(events):
    ports = goal_host.server_units().ports
    return asyncio.run(goal_engine.run(ports, SaidEngine(events), {}, 'Viết ba gạch đầu dòng.'))


def check_sdk_mapper():
    limit_hit = "You've hit your limit; try again after the reset."
    result = one_turn(sdk_result(True, 'error_during_execution', limit_hit))
    check(
        'SDK lỗi có chữ: failed engine_result_error, không có đầu ra',
        result['error'] == 'engine_result_error' and not result['text'],
    )
    check('SDK lỗi có chữ: vẫn giữ usage của lượt lỗi', result['usage']['tokens_in'] == 100)
    result = one_turn(sdk_result(False, 'success', '# Việc đang dở\n- một'))
    check(
        'SDK thành công qua mapper thật: có đầu ra, usage đúng',
        not result['error']
        and result['text'].startswith('# Việc')
        and (result['usage']['tokens_in'], result['usage']['tokens_out']) == (100, 5),
    )


check_sdk_mapper()

if failures:
    print(f'\n{len(failures)} FAIL:', failures)
    sys.exit(1)
print('\nOK')
