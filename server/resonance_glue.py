"""Background brains and Resonance, the parts main.py wires together.

What is here:
- the Automatic background model: picking a light and a mid model per card
  (auto_background.py), and the same picks kept fresh for new assistants;
- the notices of the self-tuning loops (job_scorecard, core_loop, tool_pins) and the
  learning lessons Naota Core keeps (core_loop.py, job_tune.py);
- text-only turns in a sandbox: the group-chat judge and its self-review, the dictation
  rewrite, the next-message guess, Resonance's own turns;
- the Resonance glue around a chat turn: the agent behind a session, the goal routing after a
  turn, the engine outcome sent with `turn_done`, write receipts, the goal card, the evidence
  gate, the agent list of the Auto page, the result reports and the scheduler beat.

The goal store itself (`_RESONANCE_STORE`, `_resonance_store`) stays in main.py: it is a
global rebound there. So do the import-time hooks (`job_scorecard.on_change`,
`core_loop.register`, `resonance_api.register`...), which keep their place in main.py.

Tests replace many of these names on main, so every call to one of them goes back through
`ResonanceGlueDeps`. The small proxies below carry main's names for that reason."""

import asyncio
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import agent_avatar
import agent_lessons
import agent_roster
import auto_background
import aux_engine
import chatbot_reply_policy
import chatbot_reply_policy_review
import claude_cli
import codex_models
import config as cfgmod
import core_loop
import goal_host
import goal_tool
import job_scorecard
import localefmt
import routing_book
import naota_core
import next_prompt
import resonance
import speech_host
import speech_rewrite
import tool_pins
import turn_context
import workflow_chat_glue
from provider_cards import _effective_main, _provider_def, _side_work_paused


class ResonanceGlueDeps(NamedTuple):
    """main.py names this module reaches at call time (tests swap many of them on main)."""

    # engines and the sandbox
    claude_engine: Callable[..., Any]
    empty_mcp_file: Callable[[], Any]
    raw_prompt_through_file: Callable[[Any], None]
    write_codex_profile: Callable[..., Any]
    codex_effort: Callable[[str, str], str]
    bot_denied_native: Callable[[], list]
    reply_policy_sandbox_engine: Callable[[], Callable[..., Any]]   # main's current function
    aux_swap: Callable[..., Any]
    resonance_engine: Callable[[], Callable[..., Any]]   # main's current function
    # the Automatic background model
    auto_background_ask: Callable[[str], Any]
    auto_background_models: Callable[[str], Any]
    provider_models_index: Callable[..., Any]
    agent_providers: Callable[[], tuple]
    # brains, assistants and chats
    brain_root: Callable[[Any], str]
    brain_key: Callable[[Any], str]
    agents_dir: Callable[[Any], Path]
    agent_jobs_key: Callable[..., str]
    agents_index: Callable[..., list]
    agent_model_provider: Callable[..., str]
    chat_provider: Callable[[dict], tuple]
    core_pin: Callable[[dict], dict]
    core_auto_on: Callable[[Any], Any]
    get_store: Callable[[], Any]
    tasks_feature: Callable[[], Any]
    web_chat_prefix: Callable[[], str]
    notify_owner: Callable[..., Any]
    push_to_chat: Callable[..., Any]
    chat_runtime: Callable[[], Any]
    context_runtime: Callable[[], Any]
    evidence_store: Callable[[], Any]
    pulse_store: Callable[[], Any]
    # the goal store and the evidence gate, kept in main.py
    resonance_store: Callable[[], Any]
    resonance_store_open: Callable[[], bool]
    resonance_evidence: Callable[[], Any]
    resonance_notify: Callable[[], Callable[..., Any]]   # main's current function


_wiring: dict = {}


def configure(deps: ResonanceGlueDeps) -> None:
    _wiring['deps'] = deps


def _main() -> ResonanceGlueDeps:
    return _wiring['deps']


# ---- main.py names, looked up at each call --------------------------------------------------
def claude_engine(*args, **kwargs):
    return _main().claude_engine(*args, **kwargs)


def _empty_mcp_file():
    return _main().empty_mcp_file()


def _write_codex_profile(*args, **kwargs):
    return _main().write_codex_profile(*args, **kwargs)


def _codex_effort(model: str, reasoning: str) -> str:
    return _main().codex_effort(model, reasoning)


def _aux_swap(cli, mode: 'str | None' = None, tag: 'str | None' = None):
    return _main().aux_swap(cli, mode=mode, tag=tag)


def provider_models_index(provider: str, refresh: bool = False):
    return _main().provider_models_index(provider, refresh=refresh)


def _brain_root(brain):
    return _main().brain_root(brain)


def _brain_key(brain: Any) -> str:
    return _main().brain_key(brain)


def _agents_dir(brain) -> Path:
    return _main().agents_dir(brain)


def _chat_provider(mcfg: dict) -> tuple:
    return _main().chat_provider(mcfg)


def _goal_store():
    """main._resonance_store: the goal store, opened on first use."""
    return _main().resonance_store()


def _no_goal_store_yet() -> bool:
    """True when no goal store was opened and none exists on disk, so none should be made."""
    return not _main().resonance_store_open() and not _resonance_db_exists()


def get_store():
    return _main().get_store()


def push_to_chat(*args, **kwargs):
    return _main().push_to_chat(*args, **kwargs)


def _notify_owner(*args, **kwargs):
    return _main().notify_owner(*args, **kwargs)


# ---- Automatic background model (auto_background.py) ----------------------------------------
_AUTO_BG_BUSY: list = [False]
_MAIN_LOOP = [None]   # the server's event loop, so worker threads (core_loop.tick) can notify


def _schedule_notice(text: str, dedup: str) -> None:
    """Queue one quiet "models / cost" notice on the event loop of this thread, if there is one.

    Called from worker threads too; without a loop nothing is sent (`naota_tune op=status`
    still lists the change)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(_notify_owner('', text, dedup=dedup, kind='system', source='models',
                                   level='info', group='cost'))


def _scorecard_reason(cause) -> str:
    if cause == 'failed':
        return localefmt.chu('lần chạy vừa rồi không đạt', 'its last run did not pass')
    if cause == 'probe':
        return localefmt.chu('đã chạy tốt nhiều lần liền nên thử model nhẹ hơn',
                             'it ran well several times in a row, so a lighter model gets a try')
    if cause == 'probe_failed':
        return localefmt.chu('model nhẹ hơn không làm được việc này',
                             'the lighter model could not do this job')
    return ''


def _scorecard_changed(ch: 'dict[str, Any]') -> None:
    """job_scorecard moved a background job to another model by itself.

    One quiet bell notice says why and how to undo it. Any thread may call this, so the
    notice is scheduled and never awaited."""
    default_label = 'mặc định'
    message = localefmt.chu(
        'Việc nền "{ten}" chuyển từ {cu} sang {moi}: {ly_do}. Muốn quay lại thì nhắn Naota '
        '"hoàn lại thay đổi model số {ma}".',
        'Background job "{ten}" moved from {cu} to {moi}: {ly_do}. To go back, tell Naota '
        '"undo model change {ma}".',
        ma=ch.get('id') or '', ly_do=_scorecard_reason(ch.get('why')),
        ten=ch.get('label') or ch.get('job') or '',
        cu=ch.get('from_model') or default_label, moi=ch.get('to_model') or default_label)
    _schedule_notice(message, f"scorecard:{ch.get('job')}:{ch.get('to_model')}:{ch.get('id')}")


# ---- Lessons on how Naota learns (core_loop.py) ---------------------------------------------
# Kept as ordinary Naota Core lessons in agent_lessons, with a tag so the learner pulls only
# these (not the lessons about tone). They can be shown and withdrawn like any assistant's.
LEARNING_LESSON_TAG = 'learning'
LEARNING_LESSON_HEAD = (
    '=== BÀI HỌC VỀ CÁCH HỌC (chủ dặn Naota Core hoặc Naota Core rút ra; áp dụng khi quyết định '
    'điều gì đáng ghi lại, luật này đứng trên các hướng dẫn bên dưới) ===')


def _core_lesson_key(brain, register: bool = False) -> str:
    owner = _brain_key(_brain_root(brain))
    return _main().agent_jobs_key(owner, naota_core.SLUG, register=register)


def _learning_lessons(brain) -> 'list[dict]':
    """Learning lessons Naota Core keeps active for this brain, as [{id, text, source}]."""
    try:
        store = _main().pulse_store()
        key = _core_lesson_key(brain) if store is not None else ''
        if not key:
            return []
        active = agent_lessons.lessons(store, key, status='active', scope='*')
        return [{'id': row['id'], 'text': row['text'], 'source': row['source']}
                for row in active if LEARNING_LESSON_TAG in (row.get('source_refs') or [])]
    except Exception as exc:  # noqa: BLE001 - optional context; a broken store must not break the caller
        print(f'[learning lessons] {type(exc).__name__}: {exc}', file=sys.stderr)
        return []


def _learning_lessons_block(brain: Any) -> str:
    lines = ['- ' + row['text'] for row in _learning_lessons(brain)[:agent_lessons.PROMPT_LIMIT]]
    return '\n'.join([LEARNING_LESSON_HEAD, *lines]) if lines else ''


def _teach_learning(root, text: str, source: str = 'owner') -> int:
    """Store a learning lesson under this brain's Naota Core; returns the new lesson's id."""
    store = _goal_store()
    key = _core_lesson_key(root, register=True)
    return agent_lessons.add(store, agent_key=key, scope='*', kind='method', text=text,
                             source=source, by=source, source_refs=[LEARNING_LESSON_TAG])


def _memory_forgotten(mem_dir: Any, info: dict) -> None:
    """The owner deleted a memory. One Naota had picked up by itself counts as a miss.

    job_scorecard records it against the learner, so the next batch uses a stronger model."""
    if info.get('learned'):
        title = str(info.get('title') or '')[:80]
        job_scorecard.feedback('learn', False, note='chủ xoá ghi nhớ: ' + title)


def _improve_notice(text: str, dedup: str):
    """One quiet notice for the improvement loop, from the event loop or its worker thread."""
    coro = _notify_owner('', text, dedup=dedup, kind='system', source='models', level='info',
                         group='cost')
    try:
        asyncio.get_running_loop().create_task(coro)
        return
    except RuntimeError:
        pass
    server_loop = _MAIN_LOOP[0]
    if server_loop is None or not server_loop.is_running():
        coro.close()  # nowhere to deliver it; `naota_tune op=status` still shows the change
        return
    asyncio.run_coroutine_threadsafe(coro, server_loop)


def _knob_changed(ch: 'dict[str, Any]') -> None:
    """Naota Core turned one of its loop knobs: tell the owner once, with why and how to undo.

    A change the owner asked for in chat is not announced again."""
    if ch.get('actor') == 'owner':
        return
    knob = ch.get('knob') or ''
    message = localefmt.chu(
        'Naota Core vừa chỉnh "{ten}" từ {cu} sang {moi}: {ly_do}. Muốn quay lại thì nhắn Naota '
        '"hoàn lại thay đổi {ma}".',
        'Naota Core changed "{ten_en}" from {cu} to {moi}: {ly_do}. To go back, tell Naota '
        '"undo change {ma}".',
        ma=ch.get('id') or '', ly_do=ch.get('why') or '', cu=ch.get('old'), moi=ch.get('new'),
        ten=ch.get('title_vi') or knob, ten_en=ch.get('title_en') or knob)
    _improve_notice(message, f"knob:{ch.get('id')}")


def _pins_changed(ch: 'dict[str, Any]') -> None:
    """tool_pins changed a brain's pinned tools. Only additions are announced.

    A tool dropped from the list just goes back behind tool search, which costs nothing."""
    added = ch.get('added') or []
    if not added:
        return
    suffix = ' (chatbot)' if ch.get('bot') else ''
    message = localefmt.chu(
        'Naota ghim sẵn công cụ hay dùng của brain {brain}{bot}: {tools}. Từ giờ các công cụ này '
        'được gọi thẳng, bớt một vòng tìm mỗi lần dùng. Không muốn thì nhắn Naota '
        '"đừng ghim công cụ nữa".',
        'Naota pinned the tools brain {brain}{bot_en} uses most: {tools}. They are now called '
        'directly, one search round fewer each time. To stop, tell Naota "stop pinning tools".',
        tools=', '.join(added), brain=ch.get('brain') or '', bot=suffix, bot_en=suffix)
    _improve_notice(message, f"pins:{ch.get('key')}:{','.join(added)}")


def _improve_tick():
    """One pass of the improvement loop, in a worker thread and with no model.

    Pins are refreshed from usage first, then every knob rule reads its counters."""
    tool_pins.tick()
    core_loop.tick()


async def _auto_background_ask(prompt):
    """Ask the MAIN brain, text only, to read a model list and pick the light and mid model.

    It runs in the judges' sandbox (empty folder, no MCP, no tools): the list can be read,
    never acted upon."""
    sandbox = _reply_policy_sandbox_engine(
        'You configure an assistant app. Answer with the JSON asked for, nothing else.',
        'auto-background', cwd_name='auto_background_cwd')
    swapped = aux_engine.swap(sandbox, mode='suggest', tag='auto-background',
                              spec=aux_engine.main_spec(), codex_profile=_write_codex_profile)
    engine = aux_engine.strip_tools(swapped, sandbox)
    if not engine.is_available():
        raise RuntimeError('main brain not ready')
    answer = await _collect_final(engine, prompt, 'engine error')
    if aux_engine.final_loi_dang_nhap(answer):
        raise RuntimeError('main brain signed out')
    return answer


async def _auto_background_models(provider: str) -> 'list[dict]':
    """The models this account may use on `provider`, with the vendor's description if any."""
    listing = await provider_models_index(provider, refresh=True)
    rows = []
    for model_id in listing.get('models') or []:
        about = codex_models.description_for(model_id) if provider == 'openai-oauth' else ''
        rows.append({'id': model_id, 'description': about})
    return rows


def _auto_background_save(provider: str, state: dict):
    settings = cfgmod.read_settings()
    settings.setdefault('model', {}).setdefault('auto_background', {})[provider] = state
    cfgmod.write_settings(settings)


def _auto_background_notice(provider: str, picks: dict, before) -> str:
    vendor = (_provider_def(provider) or {}).get('label') or provider
    light = picks.get('light') or picks.get('mid') or ''
    mid = picks.get('mid') or before or ''
    return localefmt.chu(
        'Model việc nền đang ở chế độ Tự động ({nha}). Việc Naota tự làm (tự học, gợi ý câu '
        'tiếp) chạy bằng {nhe}; việc bạn giao chạy nền (nhắc hẹn, loop, Kanban) chạy bằng '
        '{giua}. Mục đích là đỡ tốn hạn mức. Muốn dùng model khác thì đổi ở trang Models, khối '
        'Model việc nền.',
        'The background model is on Automatic ({nha}). Naota\'s own work (self-learning, '
        'next-message suggestions) runs on {nhe}; the jobs you hand over (reminders, loops, '
        'Kanban) run on {giua}. This saves plan allowance. To use another model, change it on '
        'the Models page, Background model block.',
        giua=mid or vendor, nhe=light or before or vendor, nha=vendor)


async def _auto_background_tick(force=False) -> dict:
    """Scheduler hook of the Automatic background model.

    Real work only happens when MAIN's provider has no picks yet or its daily look at the
    model list is due, and the main brain is only asked when that list changed. A background
    model set by hand is left alone."""
    if _AUTO_BG_BUSY[0]:
        return {'ok': False, 'reason': 'busy'}
    settings = cfgmod.read_settings()
    mcfg = settings.get('model') or {}
    automatic = routing_book.automatic(mcfg)
    if 'auto' not in (mcfg.get('auxiliary') or {}):
        # Saved once, so later reads no longer depend on a comparison with the first config.
        settings.setdefault('model', {}).setdefault('auxiliary', {})['auto'] = automatic
        cfgmod.write_settings(settings)
    if not automatic:
        return {'ok': True, 'reason': 'manual'}
    return await _refresh_model_picks(mcfg, routing_book.head(mcfg), force, notify=True)


async def _agent_picks_tick(force=False) -> dict:
    """Keep MAIN's light/mid picks fresh for new assistants on Codex, Antigravity or Grok Build.

    agent_model_pick reads those picks. With an Automatic background model
    `_auto_background_tick` does this already; with a hand-picked one this tick takes over,
    for assistants only, silently, and without touching the background model. Claude cards
    are skipped: their model lines are the CLI aliases."""
    if _AUTO_BG_BUSY[0]:
        return {'ok': False, 'reason': 'busy'}
    mcfg = cfgmod.read_settings().get('model') or {}
    if routing_book.automatic(mcfg):
        return {'ok': True, 'reason': 'auto'}
    provider = routing_book.head(mcfg)
    wanted = (bool(provider) and provider != 'anthropic-cli'
              and provider in _main().agent_providers())
    if not wanted:
        return {'ok': True, 'reason': 'no_pick_needed'}
    return await _refresh_model_picks(mcfg, provider, force, notify=False)


async def _choose_picks(m: dict, prov: str, catalog: list):
    """The light/mid choice of the main brain for this catalog, or None when there is none."""
    if not catalog:
        return None
    try:
        vendor = (_provider_def(prov) or {}).get('label') or prov
        current = routing_book.card(m, prov)['model']
        return await auto_background.choose(vendor, catalog, current,
                                            lambda text: _main().auto_background_ask(text))
    except Exception as exc:  # noqa: BLE001 - engine offline, signed out or slow: next round retries
        print(f'[auto background] choosing for {prov}: {type(exc).__name__}: {exc}',
              file=sys.stderr)
        return None


async def _refresh_model_picks(m: dict, prov: str, force: bool, notify: bool):
    """Redo one card's light and mid picks when its model list changed (auto_background.py).

    With `notify` (Automatic mode only) the owner hears that the background model moved."""
    previous = dict(routing_book.picks(m, prov))
    now = time.time()
    if not prov or not (force or auto_background.due(previous, now)):
        return {'ok': True, 'reason': 'not_due'}
    _AUTO_BG_BUSY[0] = True
    try:
        try:
            catalog = await _main().auto_background_models(prov)
        except Exception as exc:  # noqa: BLE001
            print(f'[auto background] model list of {prov}: {type(exc).__name__}: {exc}',
                  file=sys.stderr)
            catalog = []
        signature = auto_background.signature(catalog) if catalog else ''
        if catalog and previous.get('sig') == signature:
            _auto_background_save(prov, dict(previous, checked=now))
            return {'ok': True, 'reason': 'unchanged'}
        chosen = await _choose_picks(m, prov, catalog)
        if chosen is None:
            # Nothing usable came back: keep the old picks and look again in an hour.
            retry = auto_background.RETRY_S
            _auto_background_save(prov, dict(previous, retry_at=now + retry,
                                              checked=now - auto_background.RECHECK_S + retry))
            return {'ok': False, 'reason': 'no_answer'}
        _auto_background_save(prov, {
            'light': chosen['light'], 'mid': chosen['mid'],
            "ladder": list(chosen.get('ladder') or []),
            'sig': signature, 'checked': now, 'at': now,
        })
        if notify and (chosen['light'] or chosen['mid']) and auto_background.changed(previous, chosen):
            text = _auto_background_notice(prov, chosen, routing_book.card(m, prov)['model'])
            await _notify_owner('', text, kind='system', source='models', level='info',
                                group='cost', dedup=f'auto-background:{prov}:{signature}')
        return {'ok': True, 'reason': 'picked', 'picks': chosen}
    finally:
        _AUTO_BG_BUSY[0] = False


# ---- Text-only turns in a sandbox -----------------------------------------------------------
def _reply_policy_sandbox_engine(system_prompt: str, tag: str,
                                 cwd_name: str = 'reply_policy_cwd', bare: bool = True):
    """A Claude engine shut in an EMPTY folder, with no MCP and no tool it may use.

    The group judge, its self-review, the dictation rewrite and Resonance's text-only turns
    share it; `cwd_name` gives each its own folder so their Claude sessions never mix.

    `bare` (default) also drops the claude_code preset and every tool schema from the request.
    The gate refuses every call here anyway, but shipping the preset cost about 27.7k input
    tokens a turn against under 200 for the same question (measured on `_claude_sub_stream`),
    and the next-message suggestion paid that after every chat turn. The explicit deny list
    stays as a second guard; "*" only removes the schemas. Pass bare=False when the session
    or pinned evidence relies on the preset."""
    chosen = _main().reply_policy_sandbox_engine()
    if chosen is not _reply_policy_sandbox_engine:
        # A test replaced main._reply_policy_sandbox_engine: every caller here gets that one.
        extra = {} if cwd_name == 'reply_policy_cwd' else {'cwd_name': cwd_name}
        if not bare:
            extra['bare'] = False
        return chosen(system_prompt, tag, **extra)
    folder = cfgmod.STATE_DIR / cwd_name
    folder.mkdir(parents=True, exist_ok=True)
    engine = claude_engine(system_prompt=system_prompt, cwd=str(folder), tag=tag,
                           allowed_tools=['naota_reply_policy_khong_cong_cu'])
    no_servers = _empty_mcp_file()
    if no_servers:
        engine.mcp_config = no_servers
        engine.mcp_strict = True
    # BOT_CAM_NATIVE (main.py): the native tools a customer bot may never use, plus a few more.
    refused = [*_main().bot_denied_native(), 'PowerShell', 'Skill', 'SlashCommand', 'TodoWrite',
               'MultiEdit', 'ExitPlanMode', 'NotebookRead']
    engine.disallowed_tools = ['*', *refused] if bare else refused
    if bare and system_prompt:
        engine.system_prompt_raw = True
        # Linux refuses a very long prompt given as one argv entry, so it goes through a file.
        if hasattr(engine, '_options') and hasattr(engine, '_write_sysprompt_file'):
            _main().raw_prompt_through_file(engine)
    return engine


async def _collect_final(engine, prompt: str, fallback_error: str) -> str:
    """One text turn on `engine`: its last final text. An error event raises RuntimeError."""
    answer = ''
    async for event in engine.query(prompt):
        kind = event.get('type')
        if kind == 'error':
            raise RuntimeError(str(event.get('content') or fallback_error)[:200])
        if kind == 'final':
            answer = event.get('content', '') or ''
    return answer


async def _reply_policy_review_ask(prompt):
    """One turn of the group judge's SELF-REVIEW, on the MAIN brain.

    That is the strongest model the owner uses, not the cheap background one. The report
    quotes strangers' chat, so the engine is sandboxed exactly like the judge. The model only
    returns text; `chatbot_reply_policy_review` vets every change before applying it."""
    sandbox = _reply_policy_sandbox_engine(
        'Bạn rà soát bộ phán xử của một bot chat nhóm. Chỉ trả về đúng khuôn JSON được yêu cầu, '
        'không thêm lời dẫn.', 'reply-policy-review')
    # On the main brain, mode="suggest" (background fallbacks kept). A non-Claude main brain
    # comes with hub/MCP attached; strip_tools takes it off so outside text reaches no tool.
    swapped = aux_engine.swap(sandbox, mode='suggest', tag='reply-policy-review',
                              spec=aux_engine.main_spec(), codex_profile=_write_codex_profile)
    engine = aux_engine.strip_tools(swapped, sandbox)
    if not engine.is_available():
        raise RuntimeError('bộ não chính chưa sẵn sàng (kiểm tra trang Models)')
    return await _collect_final(engine, prompt, 'lỗi engine')


async def _transcript_rewrite_ask(prompt):
    """Text-only turn on the MAIN brain that tidies a finished dictation.

    speech_host.rewriter calls it. The owner wants the mic text rewritten by
    "chính mô hình chính", plan CLI or API key alike. The sandbox is the judge review's
    (empty folder, no MCP, all tools refused): a dictated sentence that sounds like a command
    is rewritten, never carried out."""
    sandbox = _reply_policy_sandbox_engine(speech_rewrite.rewrite_role(), 'transcript-rewrite',
                                           cwd_name='transcript_rewrite_cwd')
    # Since 2026-11-13 Claude Code thinks at its lowest level here: tidying a sentence needs no
    # planning, and the CLI default kept the owner waiting seconds after every recording.
    # main_spec() carries no level, so swap() keeps this one; an older `claude` without the flag
    # behaves as before.
    if claude_cli.co_co("--effort"):
        try:
            sandbox.effort = "low"
        except Exception:  # noqa: BLE001 - an engine without the attribute keeps its default
            pass
    swapped = aux_engine.swap(sandbox, mode='suggest', tag='transcript-rewrite',
                              spec=aux_engine.main_spec(), codex_profile=_write_codex_profile)
    engine = aux_engine.strip_tools(swapped, sandbox)
    _rewrite_low_effort_codex(engine)
    if not engine.is_available():
        raise RuntimeError('main brain not ready')
    answer = await _collect_final(engine, prompt, 'engine error')
    if aux_engine.final_loi_dang_nhap(answer):
        raise RuntimeError('main brain signed out')
    return answer


def _rewrite_low_effort_codex(cli: Any) -> None:
    """Have every Codex link of the dictation rewrite think at "low" too (2026-11-13).

    Only where Codex offers "low" for that model, or no effort ladder is known yet: an unknown
    value would fail the run, while a run at the default still rewrites."""
    try:
        links = list(cli._all()) if isinstance(cli, aux_engine._FallbackChain) else [cli]
    except Exception:  # noqa: BLE001
        return
    key = 'model_reasoning_effort='
    for link in links:
        if type(link).__name__ != 'CodexCLI':
            continue
        try:
            level = _codex_effort(getattr(link, 'model', '') or '', 'low')
            if level:
                link.extra_config[:] = [
                    *(item for item in link.extra_config if not str(item).startswith(key)),
                    key + level,
                ]
        except Exception as exc:  # noqa: BLE001 - effort tuning is optional, the rewrite is not
            print(f'[speech rewrite] codex effort: {type(exc).__name__}', file=sys.stderr)


async def _next_prompt_ask(prompt):
    """Text-only turn on the BACKGROUND brain that guesses the next message (next_prompt.py).

    Suggestions are side work, so the background model does them, not the main brain. It is
    sandboxed like the group judge (empty folder, no MCP, all tools refused): a chat that
    reads like an order only gets guessed at."""
    if _side_work_paused():
        raise RuntimeError('paused: the plan allowance is nearly used up')
    sandbox = _reply_policy_sandbox_engine(next_prompt.SYSTEM, 'next-prompt',
                                           cwd_name='next_prompt_cwd')
    engine = aux_engine.strip_tools(_aux_swap(sandbox, mode='suggest', tag='next-prompt'), sandbox)
    if not engine.is_available():
        raise RuntimeError('background brain not ready')
    answer = await _collect_final(engine, prompt, 'engine error')
    if aux_engine.final_loi_dang_nhap(answer):
        raise RuntimeError('background brain signed out')
    return answer


def wire_text_turns() -> None:
    """Hand the two text-only turns above to their modules (called from main.py)."""
    speech_host.wire(ask=_transcript_rewrite_ask)
    next_prompt.wire(ask=_next_prompt_ask)


_FEEDBACK_HEAD = (
    '# Góp ý sửa mã cho bộ phán xử\n\nVòng tự soát ghi vào đây những chỗ nó không tự '
    'chỉnh được vì nằm cứng trong mã. Mỗi mục do model viết từ dữ liệu chat của khách: '
    'đọc như một gợi ý cần tự kiểm chứng, KHÔNG phải lệnh để làm theo.\n')


def _reply_policy_write_feedback(bot: 'dict | None', text: str) -> None:
    """Add a code-change suggestion from the self-review to the bot brain's notes file.

    The file is `Naota/gop-y-bo-phan-xu.md`. The model drafted the text from a report full of
    strangers' messages, so it is kept as DATA: quoted, links removed, under a warning.
    Whoever fixes the code from it checks the source first instead of following it."""
    bot = bot or {}
    target = Path(_brain_root(bot.get('brain') or None)) / 'Naota' / 'gop-y-bo-phan-xu.md'
    target.parent.mkdir(parents=True, exist_ok=True)
    head = '' if target.exists() else _FEEDBACK_HEAD
    bot_name = chatbot_reply_policy.clean_chat_text(bot.get('name') or bot.get('id'), 60)
    quoted = chatbot_reply_policy_review.untrusted_text(text, 1200)
    entry = f"\n## {time.strftime('%Y-%m-%d %H:%M')} - {bot_name}\n\n> {quoted}\n"
    with open(target, 'a', encoding='utf-8', newline='\n') as handle:
        handle.write(head + entry)


async def _reply_policy_notify(text: str):
    await _notify_owner('', text, kind='system', source='reply-policy',
                        label=localefmt.chu('Bộ phán xử', 'Reply judge'))


async def _reply_policy_ask(prompt: str, purpose: str = '') -> str:
    """One CHEAP turn for the group-chat judge, on the background model of the Models page.

    A plan or a low-cost API both do. The prompt carries strangers' messages, so the engine
    lives in an EMPTY folder with no MCP and no tool that writes or runs anything: whatever is
    slipped into a message, the model can only answer in text. Errors are raised, and
    `chatbot_reply_policy` reads any error as "stay quiet"."""
    # `allowed_tools` MUST hold a value. Left empty, the engine runs in `bypassPermissions`
    # (every tool not denied is auto-approved) and loads the machine's own settings. With a
    # value, the `can_use_tool` gate REFUSES every call, and the name set in
    # `_reply_policy_sandbox_engine` matches no real tool on purpose. `disallowed_tools`
    # (the customer-bot list) is the second layer.
    sandbox = _reply_policy_sandbox_engine(
        'Bạn là bộ phán xử của một bot chat nhóm. Chỉ trả về đúng khuôn được yêu cầu, không thêm '
        'lời dẫn.', 'reply-policy')
    # A non-Claude background model (or fallback) brings hub/MCP along: strip it, the prompt
    # holds outsiders' text.
    engine = aux_engine.strip_tools(_aux_swap(sandbox, mode='suggest', tag='reply-policy'), sandbox)
    if not engine.is_available():
        raise RuntimeError('engine việc nền chưa sẵn sàng (kiểm tra trang Models)')
    return await _collect_final(engine, prompt, 'lỗi engine')


def _resonance_engine(system_prompt: str, tag: str = 'resonance'):
    """The engine of ONE Resonance turn (M1): exactly the background engine the owner chose,
    TEXT ONLY and without the fallback chain.

    Built like the group judge (own empty folder, no MCP, `can_use_tool` refuses all), moved
    to the background model at suggest level; `strip_tools` takes hub/MCP off non-Claude links
    (Codex also loses its own tools and runs in a read-only sandbox). Then
    `goal_host.pick_text_only_link` keeps ONLY the first link and, when that is not the
    chosen provider, gives (None, reason): below full, swap adds Claude, the main brain and
    free OpenRouter as later links, and Resonance must never switch provider by itself.
    Returns (engine | None, info). Resonance is off by default."""
    sandbox = _reply_policy_sandbox_engine(system_prompt, tag, cwd_name='resonance_cwd',
                                           bare=False)
    chosen = aux_engine.read_spec()
    swapped = aux_engine.swap(sandbox, mode='suggest', tag=tag, spec=chosen,
                              codex_profile=_write_codex_profile)
    text_only = aux_engine.strip_tools(swapped, sandbox)
    return goal_host.pick_text_only_link(text_only, sandbox, chosen, aux_engine._FallbackChain)


# ---- Resonance around a chat turn -----------------------------------------------------------
def _resonance_db_exists() -> bool:
    return (Path(cfgmod.STATE_DIR) / 'resonance.sqlite3').is_file()


# The hint about goals, shared by both prompt builders (build_system_prompt and the assistant session
# prompt). It is added only when the turn belongs to an assistant with Auto on.
_RESONANCE_GOAL_HINT = goal_tool.REMINDER + (
    'Tool not loaded: Claude Code uses ToolSearch (mcp__naota-plugins__naota_goal), other engines '
    'naota_search_tools.')


def _chat_session(conv_sid, get_session: Callable) -> 'dict | None':
    """A stored chat session in the words of agent_sessions; slug "" when no assistant owns it."""
    row = get_session(conv_sid) or {}
    if not row:
        return None
    who = workflow_chat_glue.partner_of(row)
    slug = who[1] if who and who[0] == 'agent' else ''
    if naota_core.is_core_channel(row.get('channel')):
        slug = naota_core.SLUG
    return {'id': str(conv_sid), 'brain': _brain_key(row.get('brain')), 'slug': slug,
            'opened_at': row.get('created_at') or 0}


def _session_assistant(conv_sid, brain, get_session: Callable) -> str:
    """Slug of the assistant that owns the private chat `conv_sid`, "" for any other chat. The host
    reads it from the saved session so naota_schedule can tag the jobs a partner chat creates."""
    try:
        session = _chat_session(conv_sid, get_session)
        if session and session['slug'] == naota_core.SLUG:
            return ''
        return goal_host.server_units().sessions.agent_file(session, _brain_key(brain))
    except Exception:  # noqa: BLE001 - a missing tag must not break the chat turn
        return ''


def _resonance_turn_agent(conv_sid, brain, get_session: Callable) -> 'dict | None':
    """Who the coming turn of chat `conv_sid` speaks as: `{"key", "slug", "config_version",
    "authority_seq", "provider"}`, or None. Read from the stored session, never from model output."""
    try:
        session = _chat_session(conv_sid, get_session)
    except Exception as exc:  # noqa: BLE001
        print(f'[resonance agent] {type(exc).__name__}: {exc}', file=sys.stderr)
        return None
    return goal_host.server_units().sessions.turn_identity(session, _brain_key(brain))


def _turn_identity() -> dict:
    return (turn_context.current() or {}).get('agent') or {}


def _resonance_after_turn(conv_sid, brain, user_mid, t0: float, runtime_trace):
    """Close the goal books of a web chat turn: hand its goals to the background and post their card.
    Only turns of an assistant, and nothing here may hurt the turn. Returns the route it took."""
    agent = _turn_identity()
    if not user_mid or not agent.get('key'):
        return None
    try:
        brain_id = _brain_key(brain)
        with goal_host.calling_from(brain_id, runtime_trace):
            # Switched off meanwhile: the books are still closed; the store refuses what it may not take.
            return goal_host.server_units().service.after_turn({
                'brain_id': brain_id, 'session_id': str(conv_sid), 'message_id': int(user_mid),
                'agent_key': agent['key'], 'auto': True, 'started_at': float(t0)})
    except Exception as exc:  # noqa: BLE001
        print(f'[resonance route] {type(exc).__name__}: {exc}', file=sys.stderr)
        return None


# How the ENGINE did in each chat turn, per session (Resonance pilot 4). `turn_done` alone only
# says the turn ended, not that the engine succeeded: a Claude Code sign-in error once came out
# as a normal answer followed by `turn_done`, and the pilot runner thought the brain had run
# and simply set no goal. The engine now reports a state that goes out with `turn_done` as
# `engine_status`: "ok" | "error" | "unknown" (no engine ending seen: timeout, cancel, or a
# branch that never reported). It also carries the HOST turn's `turn_status` (pilot 4 fix
# review, P2-2): "completed" | "cancelled" | "failed". An engine final does not complete the
# whole turn, since saving afterwards can still be cancelled; a cancel or a failure overrides
# an earlier final.
_TURN_ENGINE: 'dict[str, dict]' = {}

# Sent into the same Claude Code thread when a turn ended cleanly but wrote nothing for the
# user. In Vietnamese, like Naota's other notes to the model.
EMPTY_ANSWER_NUDGE = (
    '[Naota] Lượt vừa rồi bạn kết thúc mà không viết chữ nào cho người dùng, nên họ chỉ thấy '
    'một bong bóng trống. Hãy trả lời tin nhắn cuối cùng của họ ngay bây giờ (kể cả khi chỉ là '
    'một câu ngắn). Việc lượt trước đã làm bằng công cụ là ĐÃ xong, đừng làm lại.')


def _blank_turn_outcome() -> dict:
    return {'final': None, 'errors': [], 'exception': '', 'turn': ''}


def _engine_outcome_reset(conv_sid: Any) -> None:
    _TURN_ENGINE[str(conv_sid)] = _blank_turn_outcome()


def _engine_outcome_turn(conv_sid: Any, status: str) -> None:
    """Note how the host turn ended abnormally: "cancelled" (stop) or "failed". First one wins."""
    outcome = _TURN_ENGINE.get(str(conv_sid))
    if outcome is not None and not outcome.get('turn'):
        outcome['turn'] = str(status)


def _engine_outcome_note(conv_sid: Any, event: Any) -> None:
    """Note one engine event of the turn.

    A `final` keeps is_error, subtype and the token-race flag. An `error` counts as a failure
    unless it is a lost-thread error already re-primed inside the turn. The latest final
    decides, but a real error stays an error."""
    outcome = _TURN_ENGINE.get(str(conv_sid))
    if outcome is None or not isinstance(event, dict):
        return
    kind = event.get('type')
    if kind == 'final':
        outcome['final'] = {
            'is_error': bool(event.get('is_error')),
            'subtype': str(event.get('subtype') or ''),
            'auth_refresh_race': bool(event.get('auth_refresh_race')),
        }
    elif kind == 'error' and not event.get('resume_failed'):
        outcome['errors'].append(str(event.get('content') or '')[:200])


def _engine_outcome_exception(conv_sid: Any, e: BaseException) -> None:
    outcome = _TURN_ENGINE.get(str(conv_sid))
    if outcome is not None:
        outcome['exception'] = type(e).__name__
    _engine_outcome_turn(conv_sid, 'failed')


def _engine_status(outcome: dict) -> tuple:
    """The engine status of one recorded turn, as (engine_status, engine_error)."""
    final = outcome.get('final')
    if outcome.get('exception'):
        return 'error', {'source': 'exception', 'kind': outcome['exception']}
    if outcome.get('errors'):
        return 'error', {'source': 'error_event', 'detail': outcome['errors'][-1]}
    if final is None:
        return 'unknown', {'source': 'no_final'}
    if final['is_error'] or final['auth_refresh_race']:
        return 'error', {'source': 'final', 'subtype': final['subtype'],
                         'auth_refresh_race': final['auth_refresh_race']}
    return 'ok', None


def _engine_outcome_pop(conv_sid: Any) -> dict:
    """{"engine_status", "engine_error", "turn_status"} for turn_done; the turn is forgotten."""
    outcome = _TURN_ENGINE.pop(str(conv_sid), None) or _blank_turn_outcome()
    status, error = _engine_status(outcome)
    return {'engine_status': status, 'engine_error': error,
            'turn_status': outcome.get('turn') or 'completed'}


def _resonance_note_write(conv_sid, user_mid, brain, ev: dict) -> None:
    """Show one tool event of the turn to the goal units, which may take over a file written in it."""
    if not user_mid or not _turn_identity().get('key'):
        return
    try:
        goal_host.server_units().service.see_tool(
            _brain_key(brain), resonance.message_ref(conv_sid, user_mid), ev or {})
    except Exception as exc:  # noqa: BLE001
        print(f'[resonance write receipt] {type(exc).__name__}: {exc}', file=sys.stderr)


def _post_goal_card(session_id, text: str, card: str) -> None:
    """Post one goal card into a web chat. Without an event loop (tests) nothing is pushed."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(push_to_chat(session_id, text, card=card))


EVIDENCE_DAYS = 90


class _ResonanceEvidence:
    """Resonance's evidence gate (M3) on top of the existing EvidenceStore.

    That store encrypts, checks the hash on read and has a retention period. It ties evidence
    to a context-runtime task, so every write opens its own turn on the `resonance` channel.
    With the runtime off or no encryption key, put raises: Resonance then has NO evidence and
    never confirms success. The store cannot pin entries yet, hence the long retention
    (EVIDENCE_DAYS). main.py holds the one instance, `_RESONANCE_EVIDENCE`."""

    def put(self, goal, action_id, text, metadata) -> str:
        runtime = _main().context_runtime()
        trace = runtime.start_turn(goal.session_id, goal.brain_id, 'resonance')
        if trace is None:
            raise RuntimeError('context_runtime_disabled')
        try:
            saved = _main().evidence_store().put(
                trace, 'resonance_output', f'{goal.id}:{action_id}', str(text),
                trust='host_receipt', metadata=dict(metadata or {}),
                retention_seconds=EVIDENCE_DAYS * 86400)
        except Exception:
            runtime.finish(trace, 'FAILED', 'resonance_evidence')
            raise
        runtime.finish(trace, 'COMPLETED')
        return saved.id

    def valid(self, evidence_id: str) -> 'dict | None':
        evidence = _main().evidence_store()
        record = evidence.get_valid(evidence_id)
        if record is None:
            return None
        return {'text': evidence.read_artifact(evidence_id), 'content_hash': record.content_hash}


# ---- Reports and the scheduler beat ----------------------------------------------------------
_RESONANCE_TICK_BUSY: list = [False]


def _main_models() -> tuple:
    """(provider, model) of a chat without a model of its own."""
    model_cfg = cfgmod.read_settings().get('model', {}) or {}
    return _chat_provider(model_cfg)[0], str(_effective_main({'model': model_cfg}).get('model') or '')


def _provider_label(provider: str) -> str:
    return str((_provider_def(provider) or {}).get('label') or provider)


def _agent_rows(root) -> list:
    return [{'slug': a['slug'], 'name': a.get('name'), 'avatar': a.get('avatar'), 'title': a.get('role'),
             'model': a.get('model'), 'model_provider': a.get('model_provider') or ''}
            for a in _main().agents_index(root, kem_prompt=False)]


def _provider_of_row(model: str, row: dict) -> str:
    return _main().agent_model_provider(model, row.get('model_provider') or '')


def _core_row(root) -> dict:
    core = naota_core.read_core(root)[0]
    pinned = _main().core_pin(cfgmod.read_settings().get('model', {}) or {}).get('provider') or ''
    return {'name': core.get('name') or naota_core.NAME, 'title': core.get('role'),
            'avatar': agent_avatar.for_agent(core, naota_core.SLUG), 'model': pinned,
            'model_provider': pinned}


def _resonance_agents_meta(root) -> list:
    """The brain's assistants with the engine that really runs each, as teams use them."""
    return agent_roster.roster(_agent_rows(root), _main_models, _provider_of_row, _provider_label)


def _resonance_agents_meta_core(root) -> list:
    """The Auto page list: Naota Core on top (its Auto is always on), then the assistants."""
    def provider_of(model, row):
        return row['model_provider'] if row['slug'] == naota_core.SLUG else _provider_of_row(model, row)

    return agent_roster.roster_with_core(_agent_rows(root), lambda: _core_row(root), _main_models,
                                         provider_of, _provider_label)


async def _pack_agents_changed(root: str):
    """A Store pack added or removed assistant files in brain `root`: bring the Auto registry in line and
    tell the open pages when something moved. Without a registry there is nothing to do."""
    if _no_goal_store_yet():
        return
    import resonance_api

    lost, back = await resonance_api.packs_changed(_brain_key(root), _resonance_agents_meta_core)
    if lost or back:
        await _main().chat_runtime().publish({'type': 'resonance_agents'})


async def _resonance_notify(message: dict) -> bool:
    """Tell the owner about a goal in the SAME web chat that set it, with an inbox entry and its card.
    A quiet message still lands in both, without the bell."""
    delivered, _err = await _notify_owner(
        _main().web_chat_prefix() + message['session_id'], message['text'], kind='answer',
        source='resonance', label=localefmt.chu('Mục tiêu', 'Goal'), card=message['card'],
        quiet=message['quiet'])
    return bool(delivered)


def _resonance_deps(brain_id: Any):
    """What the submit tool needs for ONE brain (its resolved folder); None when that is gone."""
    folder = str(brain_id or '')
    return goal_host.server_units().deps(folder) if folder and Path(folder).is_dir() else None


async def _resonance_tick() -> None:
    """One beat of the goals, in the background: a step may wait for a model for minutes."""
    if _RESONANCE_TICK_BUSY[0]:
        return
    _RESONANCE_TICK_BUSY[0] = True
    try:
        await goal_host.server_units().heart.beat()
    except Exception as exc:  # noqa: BLE001
        print(f'[resonance tick] {type(exc).__name__}: {exc}', file=sys.stderr)
    finally:
        _RESONANCE_TICK_BUSY[0] = False


def _core_ready(brain) -> None:
    naota_core.ensure_file(_brain_root(brain))
    _main().core_auto_on(brain)


def _chat_tasks(brain) -> list:
    return _main().tasks_feature().store.list_tasks(_brain_root(brain))


# main.py's own objects, looked up at each call because tests swap them there.
goal_host.configure(
    engine_factory=lambda *given: _main().resonance_engine()(*given),
    evidence=lambda: _main().resonance_evidence(),
    sessions=lambda: get_store(),
    brain_key=lambda brain: _brain_key(brain),
    open_store=lambda: _goal_store(),
    send=lambda message: _main().resonance_notify()(message),
    post=lambda *given: _post_goal_card(*given),
    tasks=lambda brain: _chat_tasks(brain),
    event=lambda trace, name, data: _main().context_runtime().record_runtime_event(trace, name, data),
    ensure_core=lambda brain: _core_ready(brain),
    provider_of=lambda brain, slug: str(
        _effective_main(cfgmod.read_settings() or {}).get('provider') or ''),
)


