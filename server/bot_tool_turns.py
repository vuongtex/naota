"""Channel turns that reach an engine: dedicated bots with tools, and the owner's own turns.

Two halves live here.

- The tool levels of a dedicated bot (Read documents, Write, Full): which tool loop a provider
  runs, the prompt of a full-access bot, and the turn that falls back to a plain answer when the
  tool loop gives nothing back.
- The engine core of one channel turn (Telegram, Zalo, the inbox, voice): choosing the prompt,
  the token-saving shortcuts, then one of four engine branches (Grok Build or Antigravity, Codex,
  API cards, Claude Code).

Everything this code needs from main.py is read through ``host`` at call time, so a test that
patches ``main.<name>`` reaches the code here as well. main.py hands its namespace over in
``configure`` and imports these functions back under their old names.
"""
import asyncio
import contextlib
import dataclasses
import sys
import time

import antigravity_cli
import borrowed_eyes
import channel_context
import chatbot_store
import claude_cli
import claude_warm
import codex_steer
import compaction
import config as cfgmod
import context_compiler
import context_runtime
import engine
import fast_mode
import grok_cli
import lang as lang_mod
import limit_glue
import localefmt
import mcp_hub
import openai_oauth
import steer_inbox
import turn_context
import turn_lead_in
import usage_store


class MainNames:
    """Attribute view of main.py's globals. Nothing is cached: every access reads the dict again."""

    def __init__(self):
        self.names = {}

    def __getattr__(self, attr):
        table = self.__dict__.get('names') or {}
        if attr not in table:
            raise AttributeError(f'main.py has no {attr!r}')
        return table[attr]


host = MainNames()


def configure(namespace: dict) -> None:
    """Called once by main.py with its own globals()."""
    host.names = namespace


def _warn(label, error) -> None:
    print(f'{label}: {type(error).__name__}: {error}', file=sys.stderr)


def _level_keyword(options: dict, default=None) -> str:
    """The access level callers pass as ``muc_quyen=`` (the stored bot field keeps that spelling).

    Any other stray keyword is a caller mistake and fails loudly, as a normal signature would."""
    extra = dict(options)
    level = extra.pop('muc_quyen', default)
    if extra:
        raise TypeError(f'unexpected keyword arguments: {", ".join(sorted(extra))}')
    if level is None:
        raise TypeError("missing required keyword argument: 'muc_quyen'")
    return level


# ================================================================ tool levels of a dedicated bot

# Providers whose tool loop is one plain call, `engine.<function>(key, model, messages, reasoning,
# tools, route)`. The function is fetched by name when the turn runs, so the engine module stays
# the only place these loops are defined, and tests can still swap one.
_BOT_API_TOOL_LOOPS = {
    'openrouter': 'openrouter_chat_with_mcp',
    'openai': 'openai_chat_with_mcp',
    'gemini': 'gemini_chat_with_mcp',
    'groq': 'groq_chat_with_mcp',
    'deepseek': 'deepseek_chat_with_mcp',
    'ollama': 'ollama_chat_with_mcp',
    'ollama-local': 'ollama_local_chat_with_mcp',
    'openai-compat': 'openai_compat_chat_with_mcp',
    'anthropic-compat': 'anthropic_compat_chat_with_mcp',
    'muse': 'muse_chat_with_mcp',
}


def bot_tool_stream(prov, key, model, messages, reasoning, tools, route, *, brain=None,
                    tag_bot='bot', **options):
    """Event stream of one bot turn that may call tools, on whichever brain the bot runs.

    Every brain keeps the same promise (same experience whichever brain), the two subscription
    plans included: the ChatGPT plan goes through `responses_with_mcp`, the Claude Code plan
    through the real `claude` engine (`_claude_sub_stream_tools`), never a borrowed sign-in token.

    The Claude Code branch still owns native tools (Bash, Read, WebFetch), so its safety comes
    from the per-call `can_use_tool` allowlist (`_bot_allowlist`), not from the absence of a CLI.

    With no tools at all (hub off, nothing connected) the plain stream answers instead, and the
    caller tells the owner the turn ran without tools.
    """
    level = _level_keyword(options, 'full')
    if not tools:
        return host._api_stream(prov, key, model, messages, reasoning)

    def open_loop():
        named = _BOT_API_TOOL_LOOPS.get(prov)
        if named:
            return getattr(engine, named)(key, model, messages, reasoning, tools, route)
        if prov == 'anthropic-cli':
            # The `claude` binary with the bot's own hub config; whether the turn has tools is
            # all `tools` says here, the isolation itself lives in `_claude_sub_stream_tools`.
            return host._claude_sub_stream_tools(model, messages, reasoning, brain=brain,
                                                 tag=tag_bot, mode=level)
        if prov == "antigravity-cli":
            # An isolated ACP session that sees only the bot's hub entry, never the CLI's tools.
            return host._antigravity_bot_stream(model, messages, reasoning, brain=brain,
                                                tag=tag_bot, muc_quyen=level)
        if prov == 'openai-oauth':
            signed_in = openai_oauth.valid_creds() or {}
            return engine.responses_with_mcp(
                signed_in.get('access_token', ''), signed_in.get('account_id', ''),
                host._codex_safe_model(model), messages, reasoning, tools, route)
        return engine.anthropic_chat_with_mcp(key, model, messages, reasoning, tools, route)

    # A passing provider hiccup is retried, but only before the first tool ran: after that the
    # turn has already acted on the outside world.
    return engine.thu_lai_khi_tam_thoi(open_loop, nhan=f"bot {prov}/{model or 'mặc định'}")


# Engines of the owner's channels that open an image FILE on their own (Claude Code's Read, the
# Codex image viewer). A Full-level bot on any other engine also gets a borrowed description.
OPENS_IMAGES_ITSELF = ('anthropic-cli', 'openai-oauth')

# The opening of a full-access bot's prompt. What follows is the owner's own prompt, which starts
# with "You are Naota" and holds the owner's memory; when the bot's role came only at the very end,
# a first "Xin chào" or a sticker made Naota greet the owner. So the identity is stated first and
# repeated at the end.
BOT_FULL_HEAD = ''.join((
    '# === DEDICATED BOT: WHO YOU ARE IN THIS CHAT ===\n',
    'You are not Naota here. You answer as the dedicated chatbot whose role is written at the ',
    'END of this prompt, which the owner set to FULL ACCESS. The person writing is one of the ',
    "owner's customers or contacts, not the owner: never greet them as the owner, never call ",
    "yourself Naota, and never offer Naota's own features (the dashboard, skills, tools, the ",
    'brain). Their first message may be only a greeting, a sticker or a few letters: answer it in ',
    'that role too. The Naota instructions below only tell you which tools you have and how to ',
    'use them; wherever they differ from the role at the end, the role wins.\n\n',
))

FULL_ROLE_INTRO = ''.join((
    '\n\n# === FULL-ACCESS BOT: YOUR ROLE IN THIS CHAT ===\n',
    'You are answering through a dedicated bot the owner set to FULL ACCESS: you have the same ',
    'tools, connections, skills and rights as when the owner chats with Naota directly. The ',
    'person writing is not the owner. Speak in the role and follow the rules below; wherever ',
    'they differ from the Naota introduction above, follow the part below.\n\n',
))


def full_bot_prompt(brain, sys_bot, lang, conv_sid=''):
    """Identity, then the owner's complete prompt for the bot's brain, then the Agent's role.

    The owner wants such a bot to work like the owner's own chat, and the guidance on tools,
    skills and delegation sits in that prompt. The role is last and declared the winner, so the
    bot never presents itself to a customer as Naota."""
    owner_part = host.build_system_prompt(brain, lang=lang, session_id=conv_sid or '')
    return BOT_FULL_HEAD + owner_part + FULL_ROLE_INTRO + str(sys_bot or '')


def missing_tools_warning(prov, level, cli_without_tools) -> str:
    """What to tell the owner when a bot set to a tool level got no tools this turn; silence
    would let them think the bot works while it only chats."""
    level_name = chatbot_store.MUC_NHAN.get(level, level)
    if cli_without_tools:
        return ''.join((
            f'Bộ não {host._api_label(prov)} chưa dùng được công cụ ở mức {level_name} của bot, ',
            'nên lượt vừa rồi chỉ trả lời. Cần công cụ thì đặt bot ở mức Toàn quyền (chạy như ',
            'kênh admin) hoặc chọn bộ não khác cho Agent.'))
    if level == 'read_docs':
        # This level needs no data source: no tools means the bot's brain did not open.
        return ''.join((
            f'Bot đang ở mức {level_name} nhưng không mở được brain của nó, nên lượt vừa rồi ',
            'chỉ dùng phần tài liệu tra sẵn. Kiểm tra brain của bot còn tồn tại không.'))
    return ''.join((
        f'Bot đang ở mức {level_name} nhưng chưa có nguồn dữ liệu nào đấu vào, ',
        'nên không có công cụ nào để dùng. Đấu thêm ở trang Kết nối, hoặc hạ mức bot xuống ',
        'Chỉ đọc.'))


async def answer_with_tools(text, *, sess, sysprompt, prov, api_key, api_model, reasoning,
                            progress, runtime_trace, brain, chat_id, images=None, clock='',
                            **options):
    """One bot turn at the Read documents (read_docs), Write (auto) or Full (full) level.

    Read documents differs only in its tools: `mcp_hub.discover_all` hands it the three
    read-only `chatbot_doc_tools` of the bot's brain, with no sources and no writes. Prompt,
    documents, history and stream reading are the same code as `_bot_tra_loi`, so the levels
    cannot drift apart.

    Tools come from the MCP hub only, never native ones, and that keeps a wider level safe:
    1. the bot stays inside its brain: hub file tools resolve through
       `mcp_hub._safe_path(vault_root, ...)`, so a path that climbs out raises;
    2. no shell, no wandering on the web: Bash, WebFetch, WebSearch and Task are not hub tools;
    3. the level is enforced, not asked for: it becomes `X-Naota-Mode`, and at `auto` the hub
       refuses money, orders, messages and posts at the call itself, whatever the prompt says.

    The owner must know what remains: a stranger now drives the tools and only the Agent file's
    wording fences them, hence the deliberate confirmation (`chatbot_store.can_xac_nhan`) and the
    risk text on the Chatbot page.

    Files are never attached on their own, even at levels that can create them:
    `collect_turn_files` looks for "new" files in the brain and would hand a stranger whatever
    another job just wrote. A bot that wants to give a file names its path in the answer.
    """
    level = _level_keyword(options)
    # main's photo helpers, read once per turn (a patched main.<name> is what runs).
    _bot_prepare_photos = host._bot_prepare_photos
    _bot_describe_refused_photos = host._bot_describe_refused_photos
    _bot_shrunk_images = host._bot_shrunk_images
    history, messages, words = host._bot_turn_setup(sess, sysprompt, text, images, clock)
    outgoing, has_photos, photo_warning = await _bot_prepare_photos(
        messages, history, text, words, images, prov, api_model, chat_id, clock)

    # The hub works on the BOT's brain, passed explicitly: the owner's brain here would open the
    # very thing this level keeps closed.
    tools, route = [], {}
    # Grok Build has its own shell and no narrow tool path that keeps these fences, so it is told
    # up front that the turn has no tools (it once fell into an Anthropic call with the wrong key
    # and failed every turn). Antigravity has such a path (`_antigravity_bot_stream`).
    toolless_cli = prov == "grok-cli"
    if not toolless_cli:
        try:
            # for_bot=True: a stranger drives the model, so owner-only tools (the judge) stay out.
            tools, route = await mcp_hub.discover_all(
                level, vault_root=host._brain_root(brain), for_bot=True)
        except Exception as error:
            _warn(f'[bot {prov} chat {chat_id}] loading tools failed', error)
    host._bot_ghim_duong(runtime_trace, prov, api_model, messages, tools)

    async def read(stream):
        return await host._bot_doc_stream(stream, progress=progress, runtime_trace=runtime_trace,
                                          prov=prov, api_model=api_model)

    # An engine whose tool loop fails answers the same turn again without tools. This happened:
    # the Write level of the ChatGPT plan was once tied to a loop that had never run and came
    # back empty, so every customer got an apology and raising the level broke a working bot.
    # A higher level must never take away what worked, and the fallback always leaves a warning
    # on the bot card.
    async def attempt(batch):
        """(answer, errors, answered without tools) for one try with `batch`."""
        answer, errors = await read(host._bot_stream_co_tool(
            prov, api_key, api_model, batch, reasoning, tools, route,
            brain=brain, tag_bot=f'bot:{chat_id}', muc_quyen=level))
        if answer or not tools:
            return answer, errors, False
        if any(host._agy_bot_tripped(err) for err in errors):
            # The model reached for Antigravity's own tools: a run without the hub changes
            # nothing, and the warning would send the owner to another model for no reason.
            return '', errors, False
        first = errors[0] if errors else '?'
        print(f'[bot {prov} chat {chat_id}] tool loop came back empty ({first}), '
              'answering again without tools', file=sys.stderr)
        plain, plain_errors = await read(host._api_stream(prov, api_key, api_model, batch,
                                                          reasoning))
        if plain:
            cut = [err for err in plain_errors if isinstance(err, limit_glue.PlanRefusal)]
            return plain, cut, True
        # Both failed. The plain call is the simplest one left, so its error (quota, token,
        # network) says more than the tool loop's and goes first.
        return '', plain_errors + errors, False

    # The first try keeps the photos on the plain retry too, so a broken loop is not blamed on
    # them.
    answer, errors, fell_back = await attempt(outgoing)
    reduced = _bot_shrunk_images(outgoing, has_photos, answer, errors, prov, chat_id)
    if reduced is not None:
        answer, errors, fell_back = await attempt(reduced)
    if has_photos and not answer:
        # Still nothing, even without tools: the photos are at fault. They are described in
        # words (or honestly labelled when nobody could look); the tools stay.
        outgoing, photo_warning = await _bot_describe_refused_photos(
            messages, history, text, images, prov, api_model, chat_id, errors, clock)
        answer, errors, fell_back = await attempt(outgoing)

    warning = ''
    if fell_back:
        level_name = chatbot_store.MUC_NHAN.get(level, level)
        warning = ''.join((
            f'Engine đang chạy ({host._api_label(prov)}) không gọi được công cụ cho bot, ',
            f'nên lượt vừa rồi trả lời ở mức Chỉ đọc chứ không phải mức {level_name} bạn đã đặt. ',
            'Cần bot làm việc thật thì đổi engine ở trang Models, hoặc hạ mức bot ',
            'xuống Chỉ đọc cho khỏi hiểu nhầm.'))
    if not answer:
        return host._bot_turn_failure(sess, history, prov, errors)
    if not tools:
        warning = missing_tools_warning(prov, level, toolless_cli)
        print(f"[bot {prov} chat {chat_id}] level '{level}' but the hub returned no tools, "
              'chat only this turn', file=sys.stderr)
    reply = host._bot_ket(answer, history)
    notes = [part for part in (warning, photo_warning, plan_cut_note(errors)) if part]
    if notes:
        reply['canh_bao'] = ' · '.join(notes)
    return reply


def plan_cut_note(errors, account=None) -> str:
    """For a turn whose kept answer was cut short by a spent plan: rest that plan until it reopens,
    so the next turn goes elsewhere, and return the line the owner reads. "" for any other turn."""
    refused = next((err for err in errors if isinstance(err, limit_glue.PlanRefusal)), None)
    if refused is None:
        return ''
    try:
        hit = limit_glue.plan_limit(refused, 'claude-code')
        host._note_pin_limit(hit.engine or 'claude-code', hit.reset_epoch, account=account)
    except Exception as error:   # the answer still goes out
        _warn('[spent plan]', error)
    return f'Có lỗi giữa lượt: {refused}'


def agent_turn_pick(agent) -> dict:
    """The model and effort the owner picked for ONE discussion with an agent, from the chips of
    the inbox agent panel (`agent["pick"]`, inbox_agent_chat.set_mode), or {}. Neither the
    agent's own settings nor its bot's answers to customers read it."""
    chosen = agent.get('pick') if isinstance(agent, dict) else None
    return chosen if isinstance(chosen, dict) else {}


def bot_turn_reasoning(mcfg, prov, bot=None, agent=None) -> str:
    """Effort of a Telegram or dedicated-bot turn (a chatbot follows its Agent).

    A turn on behalf of an assistant (a bot's Agent, an agent turn) thinks at that assistant's
    level while it runs on the assistant's model, or on the main model the assistant follows.
    When a stand-in card answers instead, that card's own level applies, as everywhere else."""
    card_level = host._chat_reasoning(mcfg, prov)
    assistant = (bot or {}).get('agent') or agent or {}
    if not isinstance(assistant, dict):
        assistant = {}
    slug = str(assistant.get('slug') or '').strip()
    if not slug:
        return card_level
    # Only the inbox agent panel sets a per-discussion pick; a customer bot never has one.
    chosen = {} if bot else agent_turn_pick(agent)
    home = assistant.get('brain') or 'brain'
    own = host._model_cua_agent(home, slug)
    if chosen.get('provider'):
        wanted = chosen['provider']
    elif own:
        wanted = own.get('provider')
    else:
        wanted = host._effective_main({'model': mcfg or {}}).get('provider')
    if wanted and wanted != prov:
        return card_level
    if chosen.get('reasoning') in engine.REASONING_LEVELS:
        return chosen['reasoning']
    try:
        front = host._read_md(host._agents_dir(home) / f'{slug}.md')[0]
        return host._agent_reasoning(front)
    except Exception:  # noqa: BLE001 - an unreadable assistant file keeps the card's level
        return card_level


# ================================================================ one channel turn

async def answer_engine(text, meta, progress, *, chat_id, sess, brain, mcfg, prov, kind, api_key,
                        api_model, store=None, conv_sid='', channel='telegram', bot=None,
                        agent=None):
    """Engine core of one channel turn: a dict for a real answer, a STRING for an error message.
    The shell (`_tg_answer`) decides from that type what gets stored."""
    # A new turn: /telegram/send-file checks duplicates against a fresh "sent" set.
    sess.update(last=text, sent=set())
    reasoning = bot_turn_reasoning(mcfg, prov, bot, agent)
    # The fast-mode bolt is the owner's; a bot talking to strangers never inherits it.
    fast_mode.use(mcfg.get("fast") is True and not bot)
    runtime_trace = context_runtime.current_trace()
    lang = turn_language(text, meta, bot, runtime_trace)

    async def report(line):
        # A status line so the person does not wait in silence; a failure to send is ignored.
        if not progress:
            return
        with contextlib.suppress(Exception):
            await progress(line)

    # A dedicated bot never gets Naota's system prompt, which teaches orchestration, vault
    # writes and delegation that a bot facing outsiders must not do. It runs on its Agent's
    # prompt (chatbot_runtime.build_bot_prompt), and without the channel block, which would teach
    # sending files and reveal the brain's real folder.
    bot_role = ''
    bot_full = False   # a Full-level bot takes exactly the owner's engine branches below
    if bot:
        import chatbot_runtime
        bot_role = chatbot_runtime.build_bot_prompt(bot)
        # The level comes from the stored record; anything unknown counts as Read-only. Failing
        # closed matters, a wrong guess the other way gives tools to a bot talking to strangers.
        bot_level = str(bot.get("muc_quyen") or "").strip().lower()
        photos = list(bot.get('_anh') or [])   # this turn's customer photos, set by chatbot_runtime
        if bot_level != 'full':
            # The inbox is the bot's memory of a private chat on every turn, so what staff, the
            # owner or the Page wrote there reaches it too. The time and a customer label go in
            # front of this turn's message only: a shop bot could not tell that a 01:33 message
            # came just before a 01:45 order, and a bare ".." has to read as a customer's line.
            text = chatbot_runtime.sync_private_history(sess, bot, meta, text,
                                                        host.BOT_HISTORY_MAX_MESSAGES)
            clock = context_compiler.dong_ho_ngan() + "\n" + chatbot_runtime.customer_label()
            with host._bot_turn_scope(brain, chat_id):   # Antigravity answers isolated
                if bot_level in chatbot_store.MUC_CO_TOOL:
                    return await answer_with_tools(
                        text, sess=sess, sysprompt=bot_role, prov=prov, api_key=api_key,
                        api_model=api_model, reasoning=reasoning, progress=report,
                        runtime_trace=runtime_trace, brain=brain, chat_id=chat_id,
                        muc_quyen=bot_level, images=photos, clock=clock)
                return await host._bot_tra_loi(
                    text, sess=sess, sysprompt=bot_role, prov=prov, api_key=api_key,
                    api_model=api_model, reasoning=reasoning, progress=report,
                    runtime_trace=runtime_trace,
                    brain=brain, chat_id=chat_id, images=photos, clock=clock)
        # The Full level acts like the owner's admin channel (native tools, the MCP hub, the
        # account's own connections and skills) with two differences: the prompt carries the
        # Agent's role and the brain is the bot's. It once went down the narrow bot path, which
        # left Grok Build and Antigravity without a branch, cost Claude Code the claude.ai
        # connections and gave ChatGPT a home-made tool loop. Shortcuts, curated sources and the
        # owner's schedule shortcut are skipped since they speak in Naota's voice. The owner
        # branches keep their own thread, so what it missed is put in front of the question,
        # labelled so that a first "Xin chào" reads as a customer's line.
        bot_full = True
        caught_up = chatbot_runtime.full_turn_catch_up(
            sess, bot, meta, text, host.BOT_HISTORY_MAX_MESSAGES,
            label=chatbot_runtime.customer_label())
        if photos:
            text = await full_bot_photo_text(caught_up, photos, prov, api_model, chat_id)
        else:
            text = caught_up
    # Only the owner's own turns may speak in Naota's voice (shortcuts, curated sources, skills).
    owner_voice = not (bot_full or agent)

    # ---- Token saving outside the dashboard ----
    # The two saving levels were once wired to the dashboard socket only, so Settings showed them
    # on while every Telegram turn still sent the whole CLAUDE.md and MEMORY.md: no error, just a
    # bill that never shrank on the busiest channel. Both are wired here, cheapest last:
    #   1. the fast path (Phase 5): a question that needs no lookup gets one round on a capsule;
    #   2. curated sources (Phase 8): a lean prompt replaces CLAUDE.md and MEMORY.md.
    # Dedicated bots left above, their prompt is already smaller than the capsule.
    # `_get_adaptive_context()` builds the lazy global (reading it directly would give None), and
    # the history is [] because the channel session keeps its own thread.
    model_name = api_model or mcfg.get('claude_model') or 'mặc định'
    project_id = session_project(store, conv_sid)   # read once for both prompt paths

    def compact_sources(include_memory: bool, include_skills: bool) -> str:
        # The project's instructions ride the saving path as well, its document list does not:
        # instructions are a promise about behaviour ("always answer in English") and dropping
        # them makes the same question obey on one turn and not the next.
        prompt = host.build_adaptive_source_prompt(
            brain, include_memory=include_memory, include_skills=include_skills,
            routing_overlays=kind == 'api')
        if not project_id:
            return prompt
        with contextlib.suppress(Exception):
            prompt += host._project_block(project_id, chi_huong_dan=True)
        return prompt + host._project_learned_block(project_id)   # short, it fits the saving path

    if bot_full:
        sysprompt = full_bot_prompt(brain, bot_role, lang, conv_sid)
    elif agent:
        sysprompt = host._cli_agent_prompt(brain, agent['slug'], conv_sid,
                                           channel=agent_surface(channel, meta))
    else:
        sysprompt = ''
    # Curated sources put Naota's voice in the prompt, so bot and agent turns never use them.
    curated = None
    if owner_voice:
        try:
            curated = await asyncio.to_thread(
                host._get_adaptive_context().prepare, runtime_trace, text, host._brain_root(brain),
                str(conv_sid or chat_id), [], channel, prov, model_name, kind, compact_sources)
            if curated.action == 'use':
                sysprompt = curated.system_prompt
        except Exception as error:
            host._CONTEXT_RUNTIME.record_runtime_event(
                runtime_trace, 'adaptive_context.prepare_error',
                {'error_type': type(error).__name__, 'channel': channel})
    # A Phase 8 "reject" does not stop the turn: this channel has no other route, so the full
    # prompt goes out and the provider complains if it really is too big.
    if not sysprompt:
        sysprompt = host.build_system_prompt(brain, lang=lang, project_id=project_id,
                                             session_id=conv_sid or '')
        sysprompt += host._project_learned_block(project_id)
    if not bot_full:
        # How to send files back over the owner's channel and report background results to the
        # owner; a bot's reader is somebody else, so it never gets this block.
        sysprompt += channel_context.build_channel_block(
            channel, meta, telegram_running=(channel == "telegram"), port=host._naota_port(),
            brain_root=host._brain_root(brain))

    engine_prompt = text
    if owner_voice and not bot:
        # The owner's turns open with the skills that fit (skill_finder), as on the dashboard.
        skill_head = await channel_skill_head(brain, store, conv_sid, channel, chat_id, text,
                                              curated, kind)
        if skill_head:
            engine_prompt = skill_head + "\n\n" + text
    if agent and not bot_full:
        # The parts of the assistant's own memory that match this message (agent_recall.py).
        recall = await asyncio.to_thread(
            host._agent_recall_block, brain, agent['slug'],
            host._agent_recall_query(store, conv_sid, text))
        engine_prompt = recall + engine_prompt
    if kind in ('cli', 'oauth'):
        shadow = 'codex' if prov == 'openai-oauth' else 'cli'
        host._schedule_registry_discovery_shadow(runtime_trace, brain, text, shadow, model_name,
                                                 kind)

    # Cancelling a schedule in plain words is the owner's shortcut in Naota's voice; full-access
    # bots and agent turns still cancel through the naota_schedule tool.
    cancelled = await host._schedule_cancel_action(text, brain) if owner_voice else None
    if cancelled:
        for call in cancelled.get('calls') or ():
            await report(f"⚙ Lịch: {call.split(':')[-1]}")
        # A dict: this is a real answer the shell has to store.
        said = host._schedule_cancel_reply(cancelled)
        return {'text': channel_context.strip_control_blocks(said), 'files': []}

    if owner_voice and host._FAST_PATH is not None and not host._project_has_rules(project_id):
        quick = await _channel_fast_path(text, brain, channel, prov, api_key, model_name, kind,
                                       reasoning, runtime_trace, lang, report)
        if quick.strip():
            shown = {'text': channel_context.strip_control_blocks(quick), 'files': []}
            return host._tg_buttons(shown, quick, bot)

    one_shot = prov in ("grok-cli", "antigravity-cli")
    if one_shot or (prov == "openai-oauth" and not codex_steer.enabled()):
        # These engines read nothing mid-turn: what the owner sends meanwhile is the next turn.
        steer_inbox.INBOX.set_live(steer_inbox.current_sid(), False)
    turn = EngineTurn(
        text=text, prompt=engine_prompt, sysprompt=sysprompt, sess=sess, brain=brain,
        chat_id=chat_id, store=store, conv_sid=conv_sid, channel=channel, bot=bot, agent=agent,
        bot_full=bot_full, report=report, runtime_trace=runtime_trace, reasoning=reasoning,
        mcfg=mcfg, prov=prov, kind=kind, api_key=api_key, api_model=api_model)
    if one_shot:
        return await one_shot_cli_turn(turn)
    if prov == "openai-oauth":
        return await codex_turn(turn)
    if kind == 'oauth' or (kind == 'api' and api_key):
        return await api_turn(turn)
    return await claude_turn(turn)


def turn_language(text, meta, bot, runtime_trace):
    """Reply language of this channel turn, settled per chat (one Telegram bot serves many
    people). A customer bot follows its customer and has had no pin of its own since
    2026-11-15, nor has Settings. Only a voice call names a language, the caller's speech; Zalo
    owner chats lost their Vietnamese default the same day and follow whoever writes."""
    locale = cfgmod.read_settings().get('locale') or {}
    _lang_turn_text = host._lang_turn_text   # the person's own words, without Naota's blocks
    settled = lang_mod.resolve(
        turn_text=_lang_turn_text(text),
        channel_default=host._ngon_ngu_cuoc_goi(meta),
        ui_lang='' if bot else (locale.get('ui_lang') or ''),
    )
    with contextlib.suppress(Exception):
        host._CONTEXT_RUNTIME.record_runtime_event(runtime_trace, 'lang.resolved',
                                                   settled.as_trace())
    return settled


async def full_bot_photo_text(text, photos, prov, api_model, chat_id):
    """A Full-level bot's question with the customer's photos added as saved paths, which the
    owner's engines open with their own tools; engines that cannot reliably open images also
    get a borrowed description."""
    saved = [f'[Người nhắn gửi kèm ảnh, đã lưu tại: {path}]' for path in photos]
    question = '\n'.join([str(text or ''), *saved]).strip()
    if prov in OPENS_IMAGES_ITSELF:
        return question
    description, _helper, _why = await host._bot_xem_ho(photos, question, prov, api_model, chat_id)
    if not description:
        return question
    return borrowed_eyes.turn_text(question, description, len(photos))


def session_project(store, conv_sid) -> str:
    """Project of the stored channel session (a Telegram chat can join a project too), or ''."""
    if store is None or not conv_sid:
        return ''
    try:
        return (store.get_session(conv_sid) or {}).get('project_id') or ''
    except Exception:
        return ''


def agent_surface(channel, meta) -> str:
    """Which surface an agent turn answers on, for its prompt; only a voice call
    (_voice_ask_naota) sets `call_lang`."""
    if channel in ('telegram', 'inbox'):
        return channel
    return "voice" if "call_lang" in (meta or {}) else "cli"


async def channel_skill_head(brain, store, conv_sid, channel, chat_id, text, curated, kind) -> str:
    """Skill suggestions opening an owner turn (skill_finder). The key is the one the hub's
    naota_use_skill sees for this turn (section_select.session_key), so a later skill load is
    matched to them and routing learns from it."""
    history = []
    if store is not None and conv_sid:
        with contextlib.suppress(Exception):
            history = await asyncio.to_thread(store.get_messages, conv_sid)
    live = turn_context.current() or {}
    key = live.get('session_id') or live.get('chat_id') or conv_sid or f'{channel}-{chat_id}'
    return await asyncio.to_thread(host._skill_turn_head, brain, str(key), text, history,
                                   exclude=host._plan_loaded_skill(curated),
                                   overlays=kind == 'api')


async def _channel_fast_path(text, brain, channel, prov, api_key, model_name, kind, reasoning,
                           runtime_trace, lang, report) -> str:
    """The fast path's answer for an owner turn, or '' to let the full engine answer.

    Only "execute" counts. Its "reject" rests on a ceiling the fast path set for itself, not on
    a provider limit, so blocking a chat turn on it would overstep (as on the dashboard)."""
    root = host._brain_root(brain)
    try:
        plan = await asyncio.to_thread(
            host._FAST_PATH.prepare, runtime_trace, text, root, channel, prov,
            model_name, kind, False, lang.lang_cau_hoi, lang.capsule_lang)
    except Exception as error:
        host._CONTEXT_RUNTIME.record_runtime_event(
            runtime_trace, 'fast_path.prepare_error',
            {'error_type': type(error).__name__, 'channel': channel})
        return ''
    if plan is None or plan.action != 'execute':
        return ''
    # One model call has no step where a message could be read in.
    steer_inbox.INBOX.set_live(steer_inbox.current_sid(), False)
    await report('⚡ Đường tắt…')
    answer, _model, _ = await host._fast_path_core(
        plan, prov, api_key, model_name, reasoning, runtime_trace, text, im_lang_khi_loi=True,
        channel=channel)
    # Empty means the shortcut missed (expired plan token, empty reply): the full engine answers.
    return answer


# ================================================================ the four engine branches

@dataclasses.dataclass
class EngineTurn:
    """What an engine branch knows about the turn it runs."""
    text: str            # the person's message, with bot catch-up and photo lines
    prompt: str          # what the engine gets: skill head or agent recall, then `text`
    sysprompt: str
    sess: dict
    brain: str
    chat_id: str
    store: object
    conv_sid: str
    channel: str
    bot: object
    agent: object
    bot_full: bool
    report: object       # async status callback that never raises
    runtime_trace: object
    reasoning: str
    mcfg: dict
    prov: str
    kind: str
    api_key: str
    api_model: str

    @property
    def root(self) -> str:
        return host._brain_root(self.brain)


def _engine_reply(turn, answer, written, started, warning='', errors=()):
    """An engine branch's answer, packed for the channel.

    Files the turn made (a voice note, an image) follow the reply, except for a Full-level bot:
    the turn's working files are not for that chat, and the `![](...)` left in the text lets
    `chatbot_runtime` send just the images the Agent embedded. Media are stripped only AFTER the
    files are collected, since collecting reads paths from the raw text; relative embeds resolve
    against this session's vault."""
    root = turn.root
    if turn.bot_full:
        files = []
    else:
        files = channel_context.collect_turn_files(
            answer, written, started, cwd=root, exclude=turn.sess["sent"], vault_root=root)
    cleaned = channel_context.strip_control_blocks(answer)
    shown = channel_context.strip_attached_media(cleaned, files, root)
    packed = host._tg_ket(shown, files, warning, errors, khach=turn.bot_full)
    return host._tg_buttons(packed, answer, turn.bot)


def _engine_seed_prompt(turn, prompt):
    """`prompt` behind the stored transcript, for an engine with no native thread yet (a new
    chat, or one rebuilt after a restart); seeded once, like the dashboard. A live thread
    already remembers."""
    older, summary = host._tg_lich_su_kho(turn.store, turn.conv_sid, turn.text)
    return compaction.bootstrap_prompt(older, prompt, summary=summary)


def _paths_in(payload) -> list:
    """File paths named in a tool call's payload; a payload that cannot be read names none."""
    try:
        return list(channel_context.candidate_paths_from_tool(payload))
    except Exception:
        return []


async def one_shot_cli_turn(turn):
    """Grok Build or Antigravity CLI: the dashboard's engine (native tools and the MCP hub). The
    engine object stays in the channel session so the thread goes on between messages without
    touching SQLite."""
    on_grok = turn.prov == 'grok-cli'
    slot = 'grok' if on_grok else 'antigravity'
    root = turn.root
    model = turn.api_model or None
    runner = turn.sess.get(slot)
    if runner is None:
        make = grok_cli.GrokCLI if on_grok else antigravity_cli.AntigravityCLI
        runner = make(cwd=root, model=model, tag=f'telegram:{turn.chat_id}',
                      instructions=turn.sysprompt)
        turn.sess[slot] = runner
    else:
        runner.cwd, runner.model, runner.instructions = root, model, turn.sysprompt
    runner.mode = 'full'
    if on_grok:
        host._apply_grok_hub(runner, root)
        host._plan_account_apply(runner, 'grok-cli')   # the Grok account that should run now
        if not runner.is_available():
            return '\n'.join((
                '⚠ Chưa cài Grok Build CLI trên máy chạy Naota. Cài một lần:',
                f'`{grok_cli.lenh_cai()}`',
                'Rồi đăng nhập ở thẻ Grok trên trang Models.'))
    else:
        host._apply_antigravity_hub(runner, root)
        if not runner.is_available():
            return '\n'.join((
                '⚠ Chưa cài Antigravity CLI trên máy chạy Naota. Cài một lần:',
                f'`{antigravity_cli.lenh_cai()}`',
                'Rồi gõ `agy` một lần để đăng nhập Google.'))
    question = turn.prompt
    if not getattr(runner, 'session_id', None):
        question = _engine_seed_prompt(turn, question)
    answer, errors, written = '', [], []   # files the turn made go out with the reply
    pieces = turn_lead_in.TurnText()   # every text of the turn, lead-ins included
    started = time.time()
    async for event in runner.query(question):
        kind = event.get('type')
        if kind == 'delta':
            pieces.add(event.get('content') or '')
        elif kind == 'tool_call':
            pieces.step()
            written += _paths_in(event.get('input') or {})
            await turn.report(f"⚙ Đang gọi: {event.get('name', '')}")
        elif kind == 'final':
            answer = event.get('content') or ''
        elif kind == 'error':
            errors.append(str(event.get('content') or ''))
    if answer and turn.bot_full:
        answer = pieces.answer(answer)
    if not answer and errors:
        label = 'Grok Build CLI' if on_grok else 'Antigravity CLI'
        limit = host._subscription_limit_message(errors[0], turn.prov)
        return limit or f'⚠ {label} lỗi: {errors[0][:400]}'
    # A real answer has to be a dict, a string means an error to `_tg_answer`. These branches
    # once returned strings, so every answer of these brains was stored as an error and left
    # out of the memory log and of self-learning.
    if not answer:
        return '(không có nội dung)'
    return _engine_reply(turn, answer, written, started)


def codex_model_notice(requested, used, agent) -> str:
    """Notice that the chosen model does not run through Codex, and what ran instead."""
    if not agent:
        return localefmt.chu(
            f"⚠ Model '{requested}' không chạy được qua Codex (tài khoản ChatGPT) - "
            f"đã tự đổi sang '{used}'. Đổi model khác ở trang Models nếu muốn.",
            f"⚠ Model '{requested}' does not run through Codex (ChatGPT account) - "
            f"switched to '{used}' automatically. Pick another model on the Models page "
            'if you like.') + '\n\n'
    # The main model was left alone: the model to change is in the agent's own settings.
    slug = agent['slug']
    return localefmt.chu(
        f"⚠ Model '{requested}' của agent '{slug}' không chạy được qua Codex (tài khoản "
        f"ChatGPT) - lượt này dùng '{used or 'mặc định của Codex'}'. Đổi model trong "
        'cài đặt của agent để hết thông báo này.',
        f"⚠ Model '{requested}' of agent '{slug}' does not run through Codex (ChatGPT "
        f"account) - this turn fell back to '{used or 'the Codex default'}'. Change the "
        "model in the agent's settings to stop this notice.") + '\n\n'


def codex_seed_history(store, conv_sid, text) -> list:
    """Stored messages for rebuilding a Codex thread, without the question being asked when it
    is already stored (matched by content like `_tg_lich_su_kho`, since with ghi_kho=False it is
    not stored at all)."""
    if store is None or not conv_sid:
        return []
    try:
        rows = store.get_messages(conv_sid)
        seed = [{'role': row['role'], 'content': row['content']} for row in rows
                if row.get('role') in ('user', 'assistant') and row.get('content')]
        if seed and seed[-1]['role'] == 'user' and host._is_turn_question(seed[-1]['content'],
                                                                        text):
            seed.pop()
    except Exception:
        return []
    return seed


async def codex_turn(turn):
    """ChatGPT plan: the Codex CLI with native MCP, as on the dashboard (the OAuth branch once
    fell back to plain Responses chat, and the model rightly said it had no tools)."""
    requested = turn.api_model
    model = host._codex_safe_model(requested)
    notice = ''
    if requested and model != requested:
        # Heal like the dashboard and say so (the channel used to switch silently). Never for a
        # bot or an agent turn: the stale model is theirs, and rewriting the owner's MAIN model
        # because of it once changed the owner's own brain.
        owner_model = not turn.bot_full and not turn.agent
        if owner_model:
            # Store the model Codex really ran, so later owner turns are not forced again.
            try:
                settings = cfgmod.read_settings()
                host._set_main_model(settings, "openai-oauth", model)
                cfgmod.write_settings(settings)
            except Exception as error:
                print(f'[codex model self-heal] {error}', file=sys.stderr)
        notice = codex_model_notice(requested, model, turn.agent)
    openai_oauth.write_codex_auth()
    root = turn.root
    runner = turn.sess.get('codex')
    if runner is None:
        runner = host.CodexCLI(cwd=root, model=model, tag=f'telegram:{turn.chat_id}',
                               instructions=turn.sysprompt)
        turn.sess['codex'] = runner
    else:
        runner.cwd, runner.model, runner.instructions = root, model, turn.sysprompt
    host._apply_codex_hub(runner, root)
    host._plan_account_apply(runner, 'openai-oauth')   # the ChatGPT account that should run now
    runner.steer = True   # reads messages mid-turn once the channel opened an inbox (codex_steer)
    if not runner.is_available():
        return '⚠ Chưa cài Codex CLI trong container nên ChatGPT chưa dùng được tool.'
    started = time.time()
    state = {'answer': ''}
    errors, written = [], []   # paths dug out of tool-call payloads

    async def consume(prompt, resume_may_fail=False):
        """One Codex query; True when it died because the old thread could not be resumed."""
        broken_resume = False
        payload = [{'role': 'system', 'content': turn.sysprompt},
                   {'role': 'user', 'content': prompt}]
        host._CONTEXT_RUNTIME.observe_payload(turn.runtime_trace, payload, provider='codex',
                                              model=model)
        async for event in runner.query(prompt):
            kind = event.get('type')
            if kind == 'text':
                state['answer'] += event.get('content') or ''
                await turn.report('✍ Đang soạn câu trả lời…')
            elif kind in ('tool_call', 'item'):
                if kind == 'tool_call':
                    await turn.report(f"⚙ Đang gọi: {event.get('name', '')}")
                # Codex gives no structured file_path, so paths come from the payload; an 'item'
                # (a patch, say) is not shown but still searched, or written files would only
                # go out when named by chance.
                written.extend(_paths_in(event.get('item')))
            elif kind == 'final':
                state['answer'] = event.get('content') or state['answer']
                used_in, used_out = event.get('tokens_in', 0), event.get('tokens_out', 0)
                usage_store.record('codex', model, used_in, used_out)
                host._CONTEXT_RUNTIME.record_usage(turn.runtime_trace, used_in, used_out)
            elif kind == 'retry':
                await turn.report('↻ ' + claude_cli.cau_ket_noi_lai(event.get('content')))
            elif kind == 'error':
                if event.get('resume_failed'):
                    broken_resume = True
                    if resume_may_fail:
                        continue   # a rebuild is still possible, too early for an error
                errors.append(str(event.get('content') or 'Codex lỗi'))
                host._CONTEXT_RUNTIME.note_error(turn.runtime_trace, 'codex_error_event')
        return broken_resume

    seed = codex_seed_history(turn.store, turn.conv_sid, turn.text)
    current = host._codex_do_sau(runner, turn.reasoning, turn.prompt)
    host._codex_fast(runner)
    previous = getattr(runner, 'session_id', None) or ''
    # Without a thread (a new chat, or one unlinked after another provider's turn) the transcript
    # is seeded once; with one, Codex resumes on its own and the history is not sent again.
    opening = current if previous else compaction.codex_bootstrap_prompt(seed, current)
    resume_broke = await consume(opening, resume_may_fail=bool(previous))
    if previous and resume_broke and not state['answer']:
        # The local rollout can disappear (cleanup, a new machine): a fresh thread is built from
        # the stored transcript, like the dashboard does, and later turns resume that one.
        await turn.report(
            'Phiên Codex cũ không còn trên máy - đang khôi phục ngữ cảnh từ lịch sử đã lưu.')
        runner.session_id = None
        errors.clear()
        await consume(compaction.codex_bootstrap_prompt(seed, current))
    if not state['answer']:
        return '⚠ ' + (errors[0] if errors else 'Codex không trả về nội dung nào.')
    return _engine_reply(turn, state['answer'], written, started, notice, errors)


def _api_thread(turn, head) -> list:
    """The RAM thread of an API turn in `sess["or"]`, its system head refreshed."""
    thread = turn.sess['or']
    if thread and thread[0].get('role') == 'system':
        # Refreshed every turn, as the CLI engines get `sysprompt` every turn. Built once per RAM
        # session it froze the first prompt, so a project attached later never reached an API
        # engine on a channel before a restart.
        thread[0] = head
    if thread is not None:
        return thread
    # A brand-new RAM session (also right after a restart) is rebuilt from the stored transcript:
    # a restored session id with an empty history would still forget everything. /reset and a
    # brain change give a fresh `conv_sid`, so nothing comes back then, as intended.
    thread = turn.sess['or'] = [head]
    older, summary = host._tg_lich_su_kho(turn.store, turn.conv_sid, turn.text)
    if summary:
        thread.append({'role': 'system', 'content': compaction.SUMMARY_HEADER + summary})
    thread.extend(older[-host._TG_MOI_LAI_MAX:])
    return thread


async def api_turn(turn):
    """API engines and OAuth API cards: the conversation is a RAM thread in `sess["or"]`, rebuilt
    from the store after a restart."""
    identity = ''.join((
        f'\n\n[Sự thật hệ thống: bạn chạy qua {host._api_label(turn.prov)}, ',
        f"model '{turn.api_model}'. Hỏi model nào thì khai đúng tên này, ",
        'KHÔNG nhận là model khác.]'))
    thread = _api_thread(turn, {'role': 'system', 'content': turn.sysprompt + identity})
    # Skill suggestions ride this request only; the stored line goes back to the bare message
    # below, or every later turn would carry all earlier suggestions.
    question = {'role': 'user', 'content': turn.prompt}
    thread.append(question)
    started = time.time()
    answer = ''
    billed = turn.api_model or '?'
    errors = []
    announced = False
    # The owner's channel gets the dashboard's toolbox (work folder, terminal, restore points). A
    # Full-level bot comes this way too, but never with the terminal, which is not a stranger's.
    owner = not turn.bot
    level = host._muc_quyen_luot_chat(None, turn.text) if owner else 'full'
    stream = await host._api_stream_mcp(
        turn.prov, turn.api_key, turn.api_model, thread, turn.reasoning, brain=turn.brain,
        mode=level,
        owner_sid=str(turn.conv_sid or f"{turn.channel}-{turn.chat_id}") if owner else "",
        owner_chat=str(turn.chat_id) if owner and turn.channel == 'telegram' else '')
    async for event in stream:
        kind = event['type']
        if kind == 'text':
            if not announced:
                announced = True
                await turn.report('✍ Đang soạn câu trả lời…')
            answer += event['content']
        elif kind == 'usage':
            # Without this, channel turns outside Codex never reached the Usage table.
            used_in, used_out = event.get('input', 0), event.get('output', 0)
            usage_store.record(turn.prov, billed, used_in, used_out)
            host._CONTEXT_RUNTIME.record_usage(turn.runtime_trace, used_in, used_out)
        elif kind == 'meta':
            billed = event.get('model') or billed   # the model really billed (OpenRouter)
            host._CONTEXT_RUNTIME.set_route(turn.runtime_trace, turn.prov, billed)
        elif kind == 'tool_call':
            await turn.report(f"⚙ Đang gọi công cụ: {event.get('name', '')}")
        elif kind == 'error':
            # Not fatal: one broken tool does not sink the turn, the stream usually still answers.
            errors.append(str(event.get('content') or 'lỗi không rõ'))
            host._CONTEXT_RUNTIME.note_error(turn.runtime_trace, 'api_error_event')
    # The skill suggestions rode this request only: the stored line goes back to the plain message.
    question["content"] = turn.text
    if not answer:
        return '⚠ ' + (errors[0] if errors else 'Không nhận được nội dung nào.')
    thread.append({'role': 'assistant', 'content': answer})
    # Messages leaving the window are summarised in the background (compact_mem, the in-memory
    # twin of the dashboard's compaction) instead of cut; nobody should wait for that call.
    host._tg_compact_bg(turn.sess, turn.prov, turn.api_key, turn.api_model)
    # Hub tools make images and files without a native Write tool, so Markdown paths count too.
    return _engine_reply(turn, answer, [], started, '', errors)


def _claude_engine_for(turn):
    """The chat's `claude` engine, rebuilt when it points at another folder.

    One tag per chat keeps /stop to this chat's process. /brain cuts the thread but keeps the
    object, so a folder that no longer matches means a new engine, or the next turn would
    still write into the old brain."""
    root = turn.root
    current_engine = turn.sess['cli']
    if current_engine is None or getattr(current_engine, "cwd", None) != root:
        turn.sess['cli'] = host.claude_engine(system_prompt=turn.sysprompt,
                                              cwd=root, tag=f"telegram:{turn.chat_id}")
    cli = turn.sess['cli']
    cli.system_prompt = turn.sysprompt
    # As in the web CLI branch, another vendor's model name is never handed to `claude`.
    own_model = turn.api_model if turn.prov == "anthropic-cli" else ""
    cli.model = own_model or turn.mcfg.get("claude_model") or None
    host._apply_mcp(cli, brain=turn.brain)
    host._plan_account_apply(cli, 'anthropic-cli', turn.mcfg)   # the Claude account to run now
    return cli


async def claude_turn(turn):
    """Claude Code plan (and API cards without a usable key): the `claude` binary in the brain."""
    root = turn.root
    cli = _claude_engine_for(turn)
    billed = cli.model or turn.mcfg.get('claude_model') or 'mặc định'
    started = time.time()
    written = []   # files written by Write-like tools, candidates to send
    # streamed: if 'final' never comes; refused: a final the engine flagged as a failed ending
    found = {'final': '', 'streamed': '', 'refused': '', 'announced': False}
    pieces = turn_lead_in.TurnText()   # the same text cut at tool calls, for a customer bot
    errors = []
    deep = host._cli_do_sau(cli, turn.reasoning, turn.prompt)
    prompt = host._gio_luot_noi_mach(cli, deep)
    host._cli_fast(cli)
    host._cli_chrome(cli, owner=not turn.bot)
    if not getattr(cli, 'session_id', None):
        prompt = _engine_seed_prompt(turn, prompt)
    payload = [{'role': 'system', 'content': turn.sysprompt}, {'role': 'user', 'content': prompt}]
    host._CONTEXT_RUNTIME.observe_payload(turn.runtime_trace, payload, provider='cli',
                                          model=billed)

    async def _run(query):
        """One `claude` call; True when the old thread could not be resumed."""
        thread_gone = False
        # A command Claude Code leaves running in a channel turn is adopted and reported later
        # (tien_trinh_nen).
        claude_warm.mark_background(cli, getattr(cli, 'tag', ''))
        async for event in claude_warm.cold_query(cli, query):   # notices a lost thread by exit
            kind = event['type']
            if kind == 'text':
                chunk = event.get('content') or ''
                found['streamed'] += chunk
                pieces.add(chunk)
                if not found['announced']:
                    found['announced'] = True
                    await turn.report('✍ Đang soạn câu trả lời…')
            elif kind == 'tool_call':
                tool = event.get('name', '')
                args = event.get('input') or {}
                if tool in ('Write', 'NotebookEdit'):
                    target = args.get('file_path') or args.get('notebook_path')
                    if target:
                        written.append(str(target))
                # Paths in Bash commands count as well; a later step keeps only real files that
                # changed just now.
                written.extend(_paths_in(args))
                pieces.step()
                await turn.report(f'⚙ Đang gọi: {tool}')
            elif kind == 'tool_result':
                await turn.report('✓ Nhận kết quả - đang phân tích…')
            elif kind == 'status':   # waiting for Claude Code to be installed
                await turn.report(event.get('content') or '')
            elif kind == 'final':
                found['final'] = event.get('content') or found['final']
                found['refused'] = (event.get('content') or '') if event.get('is_error') else ''
                # Without this, Claude Code channel turns never reached the Usage table.
                used_in, used_out = event.get('tokens_in', 0), event.get('tokens_out', 0)
                usage_store.record('cli', billed, used_in, used_out, event.get('cost_usd') or 0)
                host._CONTEXT_RUNTIME.record_usage(turn.runtime_trace, used_in, used_out)
            elif kind == 'error':
                if event.get('resume_failed'):
                    thread_gone = True   # reseeded below, not an error of this turn
                    continue
                # Errors mid-turn are not fatal (see the API branch); they are told at the end.
                errors.append(str(event.get('content') or 'lỗi không rõ'))
                host._CONTEXT_RUNTIME.note_error(turn.runtime_trace, 'cli_error_event')
        return thread_gone

    resumed = bool(getattr(cli, 'session_id', None))
    thread_lost = await _run(prompt)
    if resumed and thread_lost and not (found['final'] or found['streamed']):
        # The old thread is gone (the folder changed, the transcript was cleaned) or full
        # ("Autocompact is thrashing", claude_thread_full.py): reseed from the store and run
        # again, like the dashboard and the Codex branch.
        await turn.report(localefmt.chu(
            '↻ Phiên Claude cũ không dùng tiếp được (mất hoặc đã đầy) - '
            'đang khôi phục ngữ cảnh từ lịch sử đã lưu…',
            '↻ The old Claude session cannot go on (lost or full) - '
            'restoring the context from saved history…'))
        cli.session_id = None
        await _run(_engine_seed_prompt(turn, prompt))
    # `final` is Claude Code's last message only; the streamed text is the whole turn.
    if turn.bot_full:
        answer = pieces.answer(found['final'] or None)
    else:
        answer = found['final'] or found['streamed']
    refused = found['refused'].strip()
    if refused and host._subscription_limit_event(refused, 'claude-code')[0]:
        # The engine itself says this ending is a failure and it names a spent plan: that text is
        # an error, not an answer. Words written before it stay the answer, the error goes last.
        said = pieces.answer() if turn.bot_full else found['streamed']
        kept = limit_glue.said_before(said, refused)
        if kept:
            answer = kept
            errors.insert(0, limit_glue.PlanRefusal(refused))
            # _engine_reply tells the owner, so only the rest is wanted here
            plan_cut_note(errors, account=getattr(cli, 'account_id', None))
        elif turn.bot or not written:   # an owner's turn that made files still delivers them
            return '⚠ ' + refused
    if not answer:
        return '⚠ ' + (errors[0] if errors else 'Engine không trả về nội dung nào.')
    # File links the chat and Telegram can open, preferring files written this turn.
    try:
        answer = host._chuan_hoa_link_file(root, answer,
                                           host._files_vua_ghi(root, written, started))
    except Exception as error:
        _warn('[telegram file links]', error)
    return _engine_reply(turn, answer, written, started, '', errors)
