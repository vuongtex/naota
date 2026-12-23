"""One text turn of each engine, as the event stream every chat path reads.

Moved out of main.py. `_api_stream` is the shared tool-less path (dashboard shortcuts, Telegram,
dedicated bots, titles and summaries, background work). Plan cards run their real binaries here:
Claude Code through the `claude` engine (never a hand-built request with the user's token),
Antigravity and Grok Build through their CLIs, and a customer bot on Antigravity inside its own
isolated session. Also here: the Claude Code engine a dedicated bot gets with tools, the working
context of an owner's chat turn, and the provider lists of the hub's tool loop.

Every event is a dict with `type` meta | text | tool_call | usage | error. Names of main.py, and
names of this module that tests replace on ``main``, go through ``host`` (chat_routing.host).
"""
import contextlib
import contextvars
import dataclasses
import hashlib
import shutil
import sys
from pathlib import Path

import antigravity_cli
import chatbot_store
import claude_cli
import coding_store
import compaction
import config as cfgmod
import engine
import grok_cli
import localefmt
import mcp_hub
import openai_oauth
import tool_label
import turn_plan
import vision_input
from chat_routing import host


def _one_keyword(given, name, default):
    """Keyword `name` from `given` (its callers still spell it that way); any other is an error."""
    value = given.pop(name, default)
    if given:
        raise TypeError(f'unexpected keyword argument {next(iter(given))!r}')
    return value


def _claude_api_model(model):
    """The REAL model id behind a Claude Code alias ('opus', 'sonnet', 'haiku').

    Claude Code resolves an alias to the newest build itself; /v1/messages answers "haiku" with a
    404. The alias is looked up in the `claude` catalog /provider/models last loaded, taking the
    NEWEST release of that line (the catalog of a long-running machine mixes builds in no order,
    and an older match would quietly pin an old model). No match: the input comes back as it was,
    since a vendor's refusal beats a guessed name."""
    alias = str(model or '').strip()
    if not alias or '-' in alias:
        return alias  # empty, or already a full id such as claude-opus-4-8
    try:
        catalog = cfgmod.read_settings().get('model', {}).get('catalog', {}).get('claude') or []
    except Exception:  # noqa: BLE001 - a failed lookup never breaks the turn
        return alias
    ranked = []
    for entry in catalog:
        full = str(entry or '')
        parts = claude_cli.tach_phien_ban(full)
        if parts and parts[0] == alias:
            ranked.append((claude_cli.bac_phien_ban(parts[1]), parts[2], full))
    return min(ranked)[2] if ranked else alias


def _api_stream(prov, key, model, messages, reasoning='off'):
    """The stream of card `prov`, retried when the vendor fails for a moment (429, 5xx).

    The retry sits here because every tool-less chat path passes through, so one retry wrapper
    covers every brain. Before, only OpenRouter retried: a split-second 429 from Anthropic ended
    the whole answer, the customer got a technical apology and whoever was on duty got paged."""
    label = '{}/{}'.format(prov, model or 'mặc định')
    return engine.thu_lai_khi_tam_thoi(
        lambda: _api_stream_raw(prov, key, model, messages, reasoning), nhan=label)


# An allowlist for the Claude Code engine that matches no tool, so its `can_use_tool` gate refuses
# EVERY call. An empty list would not do: it is falsy, and the engine would fall back to
# bypassPermissions, which opens exactly what this keeps shut.
CLAUDE_NO_TOOLS = ['__naota_claude_sub_khong_tool__']


def _split_for_cli(messages):
    """API-style messages -> (system, prompt) for a one-prompt engine (Claude Code, the CLIs).

    Earlier turns are packed with `compaction.bootstrap_prompt`, the helper the Codex branch and
    thread rotation use too. Only TEXT is taken; images travel on their own."""
    text_of = vision_input.content_text
    system_parts, turns = [], []
    for message in messages:
        role = message.get('role')
        body = text_of(message.get('content') or '')
        if role == 'system':
            system_parts.append(body)
        elif role in ('user', 'assistant') and body.strip():
            turns.append({'role': message['role'], 'content': body})
    system = '\n\n'.join(system_parts).strip()
    if not turns:
        return system, '(tiếp tục)'
    if turns[-1]['role'] == 'user':
        return system, compaction.bootstrap_prompt(turns[:-1], turns[-1]['content'])
    return system, compaction.bootstrap_prompt(turns, '(tiếp tục)')


def _error_event(event):
    return {'type': 'error',
            'content': str(event.get('content') or localefmt.chu('lỗi không rõ', 'unknown error'))}


async def _claude_turn_events(cli, prompt, model):
    """One Claude Code engine turn as `_api_stream` events.

    `text` events are pieces of the answer and `final` carries all of it, so the final's text goes
    out only when no piece did (a turn that was not streamed). Usage always comes with the final.
    A final the engine flagged as an error is followed by `refused` with its text, so a reader that
    cares can tell a failed ending from an answer; every other reader skips the event."""
    yield {'type': 'meta', 'model': model}
    pieces = False
    async for event in cli.query(prompt):
        kind = event.get('type')
        if kind == 'text':
            piece = event.get('content') or ''
            if piece:
                pieces = True
                yield {'type': 'text', 'content': piece}
        elif kind == 'tool_call':
            yield {"type": "tool_call", "tool": event.get("name") or "", "detail": tool_label.chi_tiet(event),
                   **turn_plan.fields(event), "content": f"⚙ {event.get('name') or 'tool'}"}
        elif kind == 'final':
            answer = event.get('content') or ''
            if answer and not pieces:
                yield {'type': 'text', 'content': answer}
            if answer and event.get('is_error'):
                yield {'type': 'refused', 'content': answer}
            tokens_in = int(event.get('tokens_in') or 0)
            tokens_out = int(event.get('tokens_out') or 0)
            if tokens_in or tokens_out:
                yield {'type': 'usage', 'input': tokens_in, 'output': tokens_out}
        elif kind == 'error':
            yield _error_event(event)


def _sdk_has_system_prompt_file():
    """True when the installed claude-agent-sdk maps `{"type": "file"}` to --system-prompt-file."""
    try:
        from claude_agent_sdk import types as sdk_types
    except Exception:  # noqa: BLE001 - no SDK: the caller keeps the prompt inline
        return False
    return hasattr(sdk_types, 'SystemPromptFile')


def _raw_prompt_through_file(cli):
    """Send a raw (preset-free) system prompt as --system-prompt-file, not one argv entry.

    The raw branch of `ClaudeSDK._options` hands the SDK a string, which becomes a single
    `--system-prompt <text>` argument, and Linux caps one argument at 131,072 bytes whatever
    ARG_MAX says: a bot with a long assistant file failed every turn with
    "[Errno 7] Argument list too long". The file keeps the raw behaviour (no claude_code preset,
    same token savings).
    The instance's `_options` is wrapped because claude_sdk_engine.py is pinned by its native
    qualification evidence (plan_limits.py wraps it from outside likewise); the file comes from
    the engine's own helper, so its usual cleanup removes it."""
    if not host._sdk_has_system_prompt_file():
        return cli
    build = cli._options

    def build_with_file():
        options = build()
        text = getattr(options, 'system_prompt', None)
        if isinstance(text, str) and text:
            options.system_prompt = {'type': 'file', 'path': cli._write_sysprompt_file(text)}
        return options

    cli._options = build_with_file
    return cli


def _claude_sub_stream(model, messages, reasoning='off', *, brain=None, tag='chat', **saving):
    """Claude Code plan with NO tools, through the real `claude` binary.

    It replaced a direct /v1/messages call (`Authorization: Bearer` plus the token read from
    ~/.claude/.credentials.json),
    which Anthropic forbids (claude_auth.py) and spots by request fingerprint; sign-in and billing
    are now Claude Code's own business. `tiet_kiem=True` is the Super saving level: a RAW system
    prompt instead of the claude_code preset."""
    raw_prompt = bool(_one_keyword(saving, 'tiet_kiem', False))
    system_text, prompt = _split_for_cli(messages)
    # Without a brain (a bot's chat-only turn, a title, a summary) the turn runs in an empty folder
    # and loads nothing from disk, not the server folder and its CLAUDE.md.
    folder = host._brain_root(brain) if brain else _bare_claude_cwd()
    cli = host.claude_engine(system_prompt=system_text, cwd=folder, tag=tag,
                             allowed_tools=CLAUDE_NO_TOOLS, model=_claude_api_model(model) or None)
    if not brain:
        _without_claude_settings(cli)
    cli.system_prompt_raw = raw_prompt
    if raw_prompt:
        _raw_prompt_through_file(cli)
    # No tool can run here, yet Claude Code still sent every tool schema and the skill list (27,665
    # input tokens for "chào em" on the fast path). "*" drops them all, future tools included
    # (183 tokens measured). Chat only, so nothing is lost.
    cli.disallowed_tools = ['*']
    full_prompt = _with_turn_images(messages, host._cli_do_sau(cli, reasoning, prompt))
    return host._claude_sub_doc(cli, full_prompt, model)


def _with_turn_images(messages, prompt):
    """The prompt plus the turn's IMAGES for the Claude Code engine: the plain string when there
    are none, else Anthropic blocks (images, then text). `claude_sdk_engine.query` takes both."""
    images = vision_input.split_last_images(messages)[1]
    return vision_input.anthropic_blocks(prompt, images) if images else prompt


def _antigravity_sub_stream(model, messages, reasoning='off', *, brain=None, tag='chat',
                            mode='suggest'):
    """Google plan through Antigravity CLI on the chat-only path of `_api_stream`.

    Bots, summaries and titles need one text turn there; a card with no branch would fall to the
    last line (`engine.anthropic_stream` with an empty key) and fail without a word. `mode`
    defaults to "suggest" on purpose: a bot talking to strangers does not write files here.

    A plain function returning the async generator, like `_claude_sub_stream`: callers write
    `async for ev in _api_stream(...)`, and a coroutine there raises TypeError mid-turn."""
    system_text, prompt = _split_for_cli(messages)
    root = host._brain_root(brain) if brain else None
    agy = antigravity_cli.AntigravityCLI(cwd=root, tag=tag, model=model or None,
                                         instructions=system_text)
    agy.mode = mode or 'suggest'
    if brain:
        host._apply_antigravity_hub(agy, host._brain_root(brain), mode=mode)
    return _cli_turn_events(agy, host._cli_do_sau_khac(agy, antigravity_cli, reasoning, prompt), model)


# ================================================================ customer bots on Antigravity
#
# A customer bot answers on Antigravity like on any brain, held to the bot's own access ON THAT
# MODEL: a permission gap of one brain is closed in that brain, never by refusing the bot or moving
# it to another model (docs/quy-uoc-dev.md). The layers (see agy_acp): `agy acp` only, so MCP servers
# are set per session; the bot's own hub entry as "naota" plus an empty server shadowing each one of
# agy's shared HOME config; permission requests refused unless aimed at "naota"; `--sandbox` in an
# empty folder; and a tripwire ending the turn at any native step. It holds for one narrow bot turn
# (`_bot_turn_scope`), so each `_api_stream` call of that turn, borrowed eyes included, goes this way.

_AGY_BOT_TURN: contextvars.ContextVar = contextvars.ContextVar('agy_bot_turn', default=None)


@contextlib.contextmanager
def _bot_turn_scope(brain, chat_id):
    """Mark the code inside as one customer-bot turn of `brain` (see `_AGY_BOT_TURN`)."""
    token = _AGY_BOT_TURN.set({'brain': brain, 'tag': f'bot:{chat_id}'})
    try:
        yield
    finally:
        _AGY_BOT_TURN.reset(token)


def _agy_bot_cwd(tag):
    """A private folder for one bot chat's Antigravity turn, emptied before each turn: no brain, no
    `.agents` config, nothing a native step could read. Stable per chat, so agy's workspaces do
    not pile up."""
    name = hashlib.sha1(str(tag).encode('utf-8')).hexdigest()[:12]
    folder = Path(cfgmod.STATE_DIR) / 'agy_bot_cwd' / name
    try:
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f'[antigravity bot] {folder}: {type(exc).__name__}: {exc}', file=sys.stderr)
    return str(folder)


def _agy_bot_hub_entry(brain, level):
    """The bot's own hub entry ("naota") for agy_acp: its brain, access level and X-Naota-Bot.
    None when the bot has no tools this turn (no level, no brain, hub off); agy_acp then passes an
    empty server."""
    if not (level and level in chatbot_store.MUC_CO_TOOL and brain and host._hub_enabled()):
        return None
    headers = {
        'Authorization': f'Bearer {mcp_hub.hub_token()}',
        'X-Naota-Mode': level,
        'X-Naota-Vault': mcp_hub.vault_header_value(host._brain_root(brain)),
        'X-Naota-Bot': '1',
    }
    return antigravity_cli.hub_entry(mcp_hub.hub_url(), headers)


def _agy_bot_rule(tools, again):
    """Line added to a bot's instructions on Antigravity: the CLI's own tools are off, and reaching
    for one ends the turn."""
    rule = '\n\n# === TOOLS IN THIS CHAT ===\n'
    if again:
        rule += ('Your previous attempt at this message reached for a tool you do not have here, '
                 'so it was stopped and the customer got nothing. ')
    rule += ('You are answering a customer. Do not use any file, terminal, browser, search or web '
             'tool of your own: they are switched off here, and reaching for one ends the turn '
             'without an answer. ')
    if tools:
        rule += 'The only tools you may call are the ones of the MCP server named "naota".'
    else:
        rule += 'You have no tools in this chat.'
    return rule + ' Answer from the documents and the conversation above.'


# First words of the owner's notice for a tripped bot turn (`_agy_bot_tripped`), Vietnamese, English.
_AGY_TRIP_HEAD = ('Antigravity CLI dừng lượt này', 'Antigravity CLI stopped this turn')


def _agy_bot_tripped_notice(step, twice=True):
    """The owner's message when a bot turn on Antigravity reached for the CLI's own tools: on both
    tries, or on the only one when the bot's own tools had already run (a retry would run them
    again)."""
    step = step[:60]
    vi, en = _AGY_TRIP_HEAD
    if not twice:
        return localefmt.chu(
            f'{vi} vì model cố dùng công cụ riêng của CLI ({step}), thứ bot không được dùng, '
            'sau khi đã dùng công cụ của bot. Naota không hỏi lại để công cụ đó không chạy hai '
            'lần. Khách chưa nhận câu trả lời nào. Ghi rõ trong vai trò của Agent là chỉ trả lời '
            'từ tài liệu, rồi nhắn thử lại.',
            f"{en} because the model reached for the CLI's own tools ({step}), which the bot may "
            "not use, after the bot's own tools had run. Naota does not ask again, so those tools "
            "do not run twice. The customer got no answer. Say in the Agent's role to answer only "
            'from its documents, then try again.')
    return localefmt.chu(
        f'{vi} hai lần vì model cố dùng công cụ riêng của CLI ({step}), thứ bot không được dùng. '
        'Khách chưa nhận câu trả lời nào. Ghi rõ trong vai trò của Agent là chỉ trả lời từ tài '
        'liệu, rồi nhắn thử lại.',
        f"{en} twice because the model reached for the CLI's own tools ({step}), which the bot "
        "may not use. The customer got no answer. Say in the Agent's role to answer only from its "
        'documents, then try again.')


def _agy_bot_tripped(err):
    """True when `err` is the notice of a tripped bot turn (`_agy_bot_tripped_notice`)."""
    return str(err or '').lstrip('⚠ ').strip().startswith(_AGY_TRIP_HEAD)


async def _antigravity_bot_stream(model, messages, reasoning='off', *, brain=None, tag='bot', **access):
    """A customer bot turn on Antigravity CLI, by the `_api_stream` contract.

    The owner's model, held to the bot's access (`_AGY_BOT_TURN`); `muc_quyen` gives the bot its
    hub tools at that level, None gives none. Answer events wait for the end of the turn: a turn
    the tripwire stopped is dropped, text and all, and asked once more on the same model with a
    stricter line. Stopped again, or stopped after a hub tool ran (a retry would run it twice, the
    rule of `engine.thu_lai_khi_tam_thoi`): the owner's notice comes back instead."""
    level = _one_keyword(access, 'muc_quyen', None)
    system_text, prompt = _split_for_cli(messages)
    hub = _agy_bot_hub_entry(brain, level)
    step = ''
    for retry in (False, True):
        agy = antigravity_cli.AntigravityCLI(
            cwd=_agy_bot_cwd(tag), tag=tag, model=model or None,
            instructions=str(system_text or '') + _agy_bot_rule(hub is not None, retry))
        agy.mode = 'suggest'
        agy.bot_turn = True
        agy.hub_entry = hub
        held, ran_tool = [], False
        turn = _cli_turn_events(agy, host._cli_do_sau_khac(agy, antigravity_cli, reasoning, prompt), model)
        async for event in turn:
            kind = event.get('type')
            if kind in ('tool_call', 'usage', 'meta'):
                ran_tool = ran_tool or kind == 'tool_call'
                yield event
            else:
                held.append(event)
        step = str(getattr(agy, 'bot_tripped', '') or '')
        if not step:
            for event in held:
                yield event
            return
        if ran_tool:
            yield {'type': 'error', 'content': _agy_bot_tripped_notice(step, twice=False)}
            return
    yield {'type': 'error', 'content': _agy_bot_tripped_notice(step)}


def _grok_sub_stream(model, messages, reasoning='off', *, brain=None, tag='chat', mode='suggest'):
    """SuperGrok / X Premium+ plan (Grok Build CLI) on the chat-only path of `_api_stream`. Its
    events share the translator of Antigravity (one tool_call shape for both).

    For the reason given at `_antigravity_sub_stream`, and likewise a plain function that returns
    the async generator."""
    system_text, prompt = _split_for_cli(messages)
    root = host._brain_root(brain) if brain else None
    grok = grok_cli.GrokCLI(cwd=root, tag=tag, model=model or None, instructions=system_text)
    grok.mode = mode or 'suggest'
    # Without a brain nothing here needs a tool, and the words may be a customer's: text only.
    grok.text_only = not brain
    if brain:
        host._apply_grok_hub(grok, host._brain_root(brain), mode=mode)
    return _cli_turn_events(grok, host._cli_do_sau_khac(grok, grok_cli, reasoning, prompt), model)


async def _cli_turn_events(g, prompt, model):
    """One Antigravity or Grok turn as `_api_stream` events; both CLIs emit the same
    {tool_call, final, usage, error} events, so one translator serves them and no copy drifts.

    `delta` pieces go out as `text` as they come, as Claude Code streams (they used to be dropped
    and even a one-line answer showed only when the CLI exited). `final` then adds only what the
    pieces lacked, such as a warning appended at the end, never the whole answer again."""
    yield {'type': 'meta', 'model': model}
    shown = ''
    async for event in g.query(prompt):
        kind = event.get('type')
        if kind == 'delta':
            piece = event.get('content') or ''
            if piece:
                shown += piece
                yield {'type': 'text', 'content': piece}
        elif kind == 'final':
            answer = event.get('content') or ''
            if answer and not shown:
                yield {'type': 'text', 'content': answer}
            elif answer:
                head = shown.strip()
                rest = answer[len(head):]
                if answer.startswith(head) and rest.strip():
                    yield {'type': 'text', 'content': rest}
        elif kind == 'tool_call':
            yield {"type": "tool_call", "tool": event.get("name") or "", "detail": tool_label.chi_tiet(event),
                   **turn_plan.fields(event), "content": f"⚙ {event.get('name') or 'tool'}"}
        elif kind == 'usage':
            yield {'type': 'usage', 'input': int(event.get('input_tokens') or 0),
                   'output': int(event.get('output_tokens') or 0)}
        elif kind == 'error':
            yield _error_event(event)


# ================================================================ Claude Code for dedicated bots

# Claude Code NATIVE tools a dedicated bot never gets, at any level: a bot serves strangers, and
# running commands on the machine is a different class of risk. The allowlist already refuses
# them call by call; this list keeps them blocked as a second layer, should the allowlist ever be
# loosened.
BOT_BLOCKED_NATIVE = ['Bash', 'BashOutput', 'KillShell', 'WebFetch', 'WebSearch', 'Task',
                      'Write', 'Edit', 'NotebookEdit', 'Read', 'Glob', 'Grep']


def _bare_claude_cwd():
    """Naota's own empty folder for Claude Code turns that need no files (no git repo, no
    CLAUDE.md). A bot turn used to run in the install folder, a git clone with Naota's CLAUDE.md,
    and its first reply offered to work on the install like a coding assistant."""
    folder = Path(cfgmod.STATE_DIR) / 'claude_sub_cwd'
    with contextlib.suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
    return str(folder)


def _without_claude_settings(cli):
    """Have this run load no settings from disk (`setting_sources=[]`). With an allowlist the SDK
    options leave that key out, and the SDK reads a missing key as every source: the folder's
    CLAUDE.md, the owner's user settings and skills, none of which a bot turn or a tool-less
    shortcut needs. Only this engine's options are wrapped (claude_sdk_engine.py is pinned), over
    any account wrapper `claude_engine` added."""
    build = cli._options

    def build_bare(*args, **kwargs):
        options = build(*args, **kwargs)
        with contextlib.suppress(Exception):  # an SDK without the field behaves as usual
            options.setting_sources = []
        return options

    cli._options = build_bare
    return cli


def _claude_sub_stream_tools(model, messages, reasoning='off', *, brain=None, tag='bot',
                             mode='full'):
    """Claude Code plan WITH tools, for dedicated bots (in place of anthropic_chat_with_mcp).

    The old path was safe because no bot engine opened a CLI, so none had native tools to leave
    the bot's brain with. Running Claude Code drops that, so four layers stand in, all needed:

    1. `allowed_tools` holds only `mcp__naota`: `can_use_tool` refuses every other tool per call,
       Claude Code's own Bash/Read/Write included.
    2. BOT_BLOCKED_NATIVE keeps the native group blocked outright, should layer 1 be loosened.
    3. The hub config carries X-Naota-Vault = the BOT's brain, so file tools pass `_safe_path` of
       that brain; without it the hub holds file tools back and a Can-write bot could not write.
    4. `mcp_strict` keeps the server's ambient MCP out: the bot never sees the owner's connectors.

    `_apply_mcp` is NOT used: its shared hub config has no brain, right for the owner's chat and
    wrong here, so this one place spells its config out."""
    system_text, prompt = _split_for_cli(messages)
    bot_vault = host._brain_root(brain) if brain else None
    # Never the owner's folder, CLAUDE.md, settings or skills: file tools reach the bot's brain
    # through the hub header, not through the working folder.
    cli = host.claude_engine(system_prompt=system_text, cwd=_bare_claude_cwd(), tag=tag,
                             allowed_tools=list(mcp_hub.allow_patterns()),
                             model=_claude_api_model(model) or None)
    _without_claude_settings(cli)
    cli.naota_mode, cli.naota_vault = mode, bot_vault
    cli.mcp_config = mcp_hub.claude_config_path(mode, vault_root=bot_vault, bot=True)
    cli.mcp_strict = cli.mcp_config is not None
    # OWNER_ONLY_TOOLS blocked a second time: the hub hides them from X-Naota-Bot already.
    owner_only = [f'mcp__naota__{name}' for name in sorted(mcp_hub.OWNER_ONLY_TOOLS)]
    cli.disallowed_tools = [*BOT_BLOCKED_NATIVE, 'Skill', 'SlashCommand', *owner_only]
    full_prompt = _with_turn_images(messages, host._cli_do_sau(cli, reasoning, prompt))
    return host._claude_sub_doc(cli, full_prompt, model)


# ================================================================ the plain stream of each card

# Tool-less API cards with a one-to-one `engine.<name>` stream.
_PLAIN_STREAMS = {
    'openrouter': 'openrouter_stream',
    'openai': 'openai_stream',
    'gemini': 'gemini_stream',
    'groq': 'groq_stream',
    'deepseek': 'deepseek_stream',
    'ollama': 'ollama_stream',
    'ollama-local': 'ollama_local_stream',
    'openai-compat': 'openai_compat_stream',
    'anthropic-compat': 'anthropic_compat_stream',
    'muse': 'muse_stream',
}


def _api_stream_raw(prov, key, model, messages, reasoning='off'):
    """The stream generator of an api-kind card, no retry; reasoning is off|low|medium|high."""
    if prov in _PLAIN_STREAMS:
        return getattr(engine, _PLAIN_STREAMS[prov])(key, model, messages, reasoning)
    if prov == 'openai-oauth':
        creds = openai_oauth.valid_creds() or {}
        return engine.openai_responses_stream(creds.get('access_token', ''), creds.get('account_id', ''),
                                              host._codex_safe_model(model), messages, reasoning)
    if prov == 'antigravity-cli':
        # Inside a customer bot turn Antigravity answers in its isolated session, without tools.
        bot_turn = _AGY_BOT_TURN.get()
        if bot_turn is None:
            return host._antigravity_sub_stream(model, messages, reasoning)
        return host._antigravity_bot_stream(model, messages, reasoning, **bot_turn)
    if prov == 'grok-cli':
        return host._grok_sub_stream(model, messages, reasoning)
    if prov == 'anthropic-cli':
        # The real `claude` binary, never an api.anthropic.com request with the user's token
        # (claude_auth.py); still no tools, and the Super saving level.
        return host._claude_sub_stream(model, messages, reasoning, tiet_kiem=True)
    return engine.anthropic_stream(key, model, messages, reasoning)


# History window of API engines. Each turn resends the WHOLE history, so the window and what slides
# out of it (summarised in the background rather than forgotten) live in compaction.py.
_trim_history = compaction.trim_history


def _hub_enabled():
    """True while the MCP hub is on (default), the one point every engine plugs into;
    `mcp.hub=false` in settings turns it off."""
    return bool(cfgmod.read_settings().get('mcp', {}).get('hub', True))


# API cards that get the hub's tools in `_api_stream_mcp`. Each card with a `*_chat_with_mcp` branch
# there MUST be here, or its tool list is empty and the model can only chat: home Ollama was left out
# like that from the day its branch appeared (on a Mac it said it had no tool permission and
# could not read files or call MCP).
_API_TOOL_PROVIDERS = ("openrouter", "openai", "anthropic-api", "gemini", "groq", "deepseek",
                       "ollama", "ollama-local", "openai-compat", "anthropic-compat", "muse")


def _session_roots(session_id):
    """Working folders pinned to a chat session, resolved, without repeats (unreadable: none)."""
    roots = []
    try:
        pinned = coding_store.cwd_cua_phien(session_id)
        if pinned:
            roots.append(str(Path(pinned).resolve()))
        for entry in coding_store.thu_muc_cua_phien(session_id) or []:
            folder = str((entry or {}).get('lam_viec') or (entry or {}).get('duong_dan') or '')
            if folder and Path(folder).is_dir():
                resolved = str(Path(folder).resolve())
                if resolved not in roots:
                    roots.append(resolved)
    except Exception:  # noqa: BLE001
        pass
    return roots


def _owner_turn_context(row, brain=None, sid='', chat_id=''):
    """Working context of one OWNER chat turn: folders, access level, where to report.

    Once only the Coding page had it; now every owner chat does, since every chat box must be able
    to do the same things. A Coding page session uses its folder and the level of its chip; any
    other session (normal chat, assistant page, the owner's Telegram) its pinned folders, then the
    brain root, at level `full` (a /plan turn is still capped at suggest by the hub). None when
    the session is unknown (nowhere to keep terminal state). NEVER for a bot turn with a customer:
    the terminal never belongs to a stranger."""
    try:
        import coding_ctx
        coding_page = bool(row) and str(row.get('channel') or '').startswith('coding:')
        if coding_page:
            page = coding_ctx.for_session(row.get('id') or '')
            if page.active:
                return dataclasses.replace(
                    page, chat_id=chat_id or f'{host.WEB_CHAT_PREFIX}{page.session_id}')
            # A Coding session without a folder works at the brain root, like normal chat.
        session_id = str(sid or (row or {}).get('id') or '').strip()
        if not session_id:
            return None
        roots = _session_roots(session_id)
        brain_dir = str(Path(host._brain_root(brain)).resolve())
        if brain_dir not in roots:
            roots.append(brain_dir)
        level = 'full'
        if coding_page:
            level = coding_store.muc_quyen_cua_phien(session_id) or coding_store.MUC_QUYEN_MAC_DINH
        return coding_ctx.CodingToolContext(
            session_id=session_id, workspace_root=roots[0], workspace_roots=tuple(roots),
            permission_mode=level, chat_id=chat_id or f'{host.WEB_CHAT_PREFIX}{session_id}')
    except Exception as exc:  # noqa: BLE001
        print(f'[coding ctx] {type(exc).__name__}: {exc}', file=sys.stderr)
    return None


# API cards whose hub tool loop is retried after a passing failure (until the first tool runs);
# home Ollama's loop runs once.
_RETRIED_TOOL_LOOPS = tuple(card for card in _API_TOOL_PROVIDERS if card != 'ollama-local')
