"""The web chat: the `/ws` socket every open dashboard page keeps, and the owner turn it runs.

The endpoint checks the login cookie (when the login gate is on), accepts the socket, sets the
interface language the page asked for and hands the connection to the receive loop. The receive
loop is `_chat_socket` in main.py; tests replace `main._chat_socket` and Naota Gate (`chat_bridge`)
drives the same loop through a virtual connection, so it comes in through `WebChatDeps` as a lambda
that looks the name up on every call.

Below the endpoint: the frames writer of one turn (`_TurnFrames`), the turn object (`_ChatTurn`),
the engine lanes that run it (Grok Build, Antigravity, Codex, the API engines, Claude Code), what
happens after the answer, and the greeting and the error reply of the chat socket. Names of main.py
are read through `chat_turn` (see its docstring): `host.<name>`, or a bare name imported from there.
"""
import asyncio
import json
import sys
import time
from typing import Callable, NamedTuple

from fastapi import APIRouter, WebSocket

import adaptive_context_runtime
import antigravity_cli
import aux_engine
import change_receipt
import channel_context
import claude_auth
import claude_cli
import claude_warm
import cli_restore_point
import codex_steer
import compaction
import config as cfgmod
import context_runtime
import engine
import engine_streams
import fast_mode
import grok_cli
import lang as lang_mod
import limit_learner
import limit_resume
import localefmt
import mcp_hub
import memory_receipt
import model_routing
import openai_oauth
import sessions
import signin_loss
import steer_inbox
import tool_label
import turn_plan
import usage_store
import vision_input
import voice_turn_protocol
import workflow_chat

# main.py names this module calls by their bare name: stand-ins from chat_turn (see its
# docstring). The three constants are copied by chat_turn.configure, which main.py calls
# before it imports this module.
from chat_turn import (
    EMPTY_ANSWER_NUDGE,
    SYSTEM_PROMPT,
    WEB_CHAT_PREFIX,
    _agent_project_block,
    _apply_antigravity_hub,
    _apply_auto_agent_model,
    _apply_codex_hub,
    _apply_grok_hub,
    _brain_memory_dir,
    _brain_root,
    _canh_bao_hua_suong,
    _CHAT_RUNTIME,
    _cli_chrome,
    _cli_do_sau,
    _cli_fast,
    _cold_cache_rotate,
    _cwd_luot_chat,
    _dm_agent_react,
    _dm_feedback_prompt,
    _dm_lessons_prompt,
    _gio_luot_noi_mach,
    _khoi_coding,
    _lang_turn_text,
    _missing_file_links_note,
    _ModelText,
    _muc_quyen_luot_chat,
    _nhan_nuoi_tien_trinh,
    _plan_account_apply,
    _project_block,
    _project_brain_root,
    _seed_chat_repos,
    _session_block,
    _session_reasoning,
    _shrink_messages,
    _subscription_limit_event,
    _with_turn_context,
    claude_engine,
    push_to_chat,
    _persist_limit_notice,
    _persist_turn,
    host,
)

chat_router = APIRouter()

# Close code for a socket opened without a valid login (RFC 6455: policy violation).
_NOT_SIGNED_IN = 1008


class WebChatDeps(NamedTuple):
    chat_socket: Callable  # async (ws) -> None, the receive loop of one connection


_wired = {}


def register(app, deps: WebChatDeps) -> None:
    """Keep the receive loop and mount `/ws` where the old block of main.py sat."""
    _wired['loop'] = deps.chat_socket
    app.include_router(chat_router)


def _signed_out(ws) -> bool:
    """True when the login gate is on and the socket brought no valid session cookie."""
    cookie = ws.cookies.get('naota_session', '')
    return cfgmod.gate_active() and not cfgmod.valid_session(cookie)


@chat_router.websocket('/ws')
async def websocket_endpoint(ws: WebSocket) -> None:
    if _signed_out(ws):
        return await ws.close(code=_NOT_SIGNED_IN)
    await ws.accept()
    # HTTP middleware never sees a WebSocket, so the page's language (cookie `naota_lang`) is set
    # here; turns started on this socket copy the context and keep it. Without this, every line the
    # socket writes would follow the language of the machine instead of the page.
    page_lang = localefmt.dat_ngon_ngu_yeu_cau(ws.cookies.get('naota_lang', ''))
    try:
        await _wired['loop'](ws)
    finally:
        localefmt.bo_ngon_ngu_yeu_cau(page_lang)


class _TurnFrames:
    """Stands in for the socket inside one chat turn. Every frame a lane writes gets the turn's session id and trace
    fields, then goes out through the chat runtime to every page that is open. It also remembers whether the turn
    has shown anything yet, which decides whether a quota error may hand the turn to the next route."""

    def __init__(self, sid, runtime_trace=None):
        self._sid = sid
        self._trace = runtime_trace
        self.acted = False      # a tool ran (Naota's own housekeeping steps do not count)
        self.said = ""          # the first 2000 characters streamed so far
        self.can_hold = False   # set by the turn while another route could still take it over
        self._parked = None       # frames kept back after an early error, while nothing was shown yet

    def untouched(self) -> bool:
        """True while the owner has nothing to lose: no tool ran and no word of an answer went out. A streamed
        out-of-quota sentence or a "Not logged in" line is not an answer (2026-11-12)."""
        if self.acted:
            return False
        return (not self.said.strip() or host._het_luot_ap_dao(self.said)
                or signin_loss.is_signin_error(self.said, answer=True))

    async def flush(self):
        pending, self._parked = self._parked, None
        for frame in pending or ():
            await _CHAT_RUNTIME.publish(voice_turn_protocol.frame(frame))

    def drop(self):
        self._parked = None

    async def send_text(self, raw):
        try:
            frame = json.loads(raw)
            frame["session_id"] = self._sid
            frame.update(context_runtime.event_fields(self._trace))
            if frame.get("type") == "error":
                host._CONTEXT_RUNTIME.note_error(self._trace, "engine_error_event")
        except Exception:
            return
        kind = frame.get("type")
        visible = ((kind == "tool_call" and frame.get("tool") not in host._REROUTE_QUIET_TOOLS)
                   or (kind == "stream" and str(frame.get("content") or "").strip()))
        if kind == "tool_call" and visible:
            self.acted = True
        elif kind == "stream":
            self.said = (self.said + str(frame.get("content") or ""))[:2000]
        if self._parked is not None:
            if not visible and kind in ("error", "response", "status", "system"):
                self._parked.append(frame)
                return
            await self.flush()      # the lane carried on after all: release what was kept, in order
        elif self.can_hold and kind == "error" and self.untouched():
            self._parked = [frame]
            return
        await _CHAT_RUNTIME.publish(voice_turn_protocol.frame(frame))


_THREAD_LONG_NOTICE = ("⚙ Mạch hội thoại đã dài, Naota mở mạch mới.",
                       "⚙ The conversation thread got long, Naota started a new one.")


class _ChatTurn:
    """What one owner turn of the web chat carries between its phases: the route it runs on, the prompts it builds,
    the counters the lanes fill in and the answer. Each engine lane below is a plain function of this object."""

    def __init__(self, frames, store, sid, brain, message, tag, trace, *, has_files=False, resume_attempt=0,
                 user_mid=0, user_text=None, task_skills=None, turn_token=None, route=None, tried=(),
                 hops_left=0, effort="", start_resumed=None):
        self.ws = frames
        self.store = store
        self.sid = sid
        self.brain = brain
        self.message = message
        self.tag = tag
        self.trace = trace
        self.has_files = has_files
        self.resume_attempt = resume_attempt
        self.user_mid = user_mid
        self.user_text = user_text
        self.task_skills = task_skills
        self.turn_token = turn_token
        self.route = route
        self.tried = tried
        self.hops_left = hops_left
        self.effort = effort
        self.start_resumed = start_resumed
        self.clock0 = time.monotonic()
        self.timing = {}        # first-output numbers: ms, warm, opened_ahead, cold, rotated, lost
        self.limit = {}         # notice/limit/quota/signin, filled by limit_frame
        self.accounts = {}      # provider -> plan account this turn runs on (the one that rests on a quota error)
        self.tokens_in = 0      # input tokens of the turn, shown under the answer
        self.tokens_cached = 0  # the part of tokens_in read back from cache (Claude Code, Codex)
        self.answer = ""
        self.shortcut = False   # answered without the full engine (fast path, gateway, write path)
        self.mem_before = None
        self.caps_before = None
        self.settings = {}
        self.mcfg = {}
        self.wall0 = 0.0
        self.lang = None
        self.row = {}
        self.persona = None
        self.prov = self.kind = self.api_key = self.api_model = None
        self.reasoning = ""
        self.cli = None
        self.restore = None     # restore points of a CLI lane (cli_restore_point)
        self._prompts = {}
        self._skill_heads = {}

    # ---- small shared pieces -------------------------------------------------------------------------------------
    @property
    def typed(self):
        """The words the owner typed for this turn, "" for a turn Naota opened by itself (background work ended, a
        GitHub round): only typed words keep `@file` and "/command" on a CLI engine (outside_text). A rerun of a
        typed message carries its id."""
        from turn_origin import SELF_STARTED_TURN
        return (self.user_text or "") if self.user_mid or not SELF_STARTED_TURN.get() else ""

    @property
    def agent_chat(self):
        return bool(self.persona) and self.persona[0] == "agent"

    async def send(self, frame):
        await self.ws.send_text(json.dumps(frame))

    def usage_fields(self):
        return host._ctx_frame(self.trace, self.tokens_in, self.tokens_cached)

    async def respond(self, engine_name, model, **extra):
        await self.send({"type": "response", "content": self.answer, "engine": engine_name, "model": model,
                         "session_id": self.sid, **extra, **self.usage_fields()})

    def default_model(self):
        return self.api_model or self.mcfg.get("claude_model") or "mặc định"

    def shortcut_model(self):
        return host._codex_safe_model(self.api_model) if self.kind == "oauth" else self.default_model()

    def thread_full(self, used):
        return compaction.nen_mach_thue_bao(used, msg_count=self.row.get("msg_count"),
                                            rotated_at=self.row.get("thread_rotated_msg"))

    def link_files(self, text, fresh=None):
        if fresh is None:
            return host._chuan_hoa_link_file(_brain_root(self.brain), text)
        return host._chuan_hoa_link_file(_brain_root(self.brain), text, fresh)

    async def saved_history(self):
        """The chat so far as user/assistant pairs, without the message this turn answers."""
        stored = await asyncio.to_thread(self.store.get_messages, self.sid)
        # By its id when it is known: a message typed mid-turn, or an answer, may have been stored after it. Without
        # an id it is the last row, unless that is the previous answer, which has to stay in.
        if self.user_mid and any(m.get("id") == self.user_mid for m in stored):
            stored = [m for m in stored if m["id"] != self.user_mid]
        elif stored and stored[-1]["role"] == "user":
            stored = stored[:-1]
        return [{"role": m["role"], "content": m["content"]} for m in stored
                if m["role"] in ("user", "assistant") and m.get("content")]

    async def thread_rotated(self, engine_name, used, basis=None, notice=_THREAD_LONG_NOTICE):
        """The engine's own thread grew past the limit: mark it, log it and tell the page in one step line."""
        await asyncio.to_thread(self.store.mark_thread_rotated, self.sid)
        details = {"engine": engine_name, "last_input_tokens": used}
        if basis:
            details["basis"] = basis
        details["threshold"] = compaction.SUBSCRIPTION_THREAD_MAX_TOKENS
        host._CONTEXT_RUNTIME.record_runtime_event(self.trace, "thread.rotated", details)
        await self.send({"type": "tool_call", "tool": "naota_nen_mach", "content": localefmt.chu(*notice)})

    async def tool_step(self, ev, label=None):
        name = ev.get("name", "")
        await self.send({"type": "tool_call", "tool": name, "detail": tool_label.chi_tiet(ev), **turn_plan.fields(ev),
                         "content": label if label is not None
                         else localefmt.chu(f"⚙ Đang gọi: {name}", f"⚙ Calling: {name}")})

    # ---- first output timing -------------------------------------------------------------------------------------
    def note_warm(self, ev):
        """What the engine reported once the message went out: a warm process served it, or a cold one and why."""
        timing = self.timing
        timing["warm"] = bool(ev.get("warm"))
        timing["opened_ahead"] = bool(ev.get("opened_ahead"))
        for stale in ("cold", "cold_parts"):
            timing.pop(stale, None)
        if timing["warm"]:
            return
        timing["cold"] = host._cold_reason(ev.get("cold"), rotated=timing.get("rotated"), lost=timing.get("lost"))
        if ev.get("cold_parts"):
            timing["cold_parts"] = list(ev["cold_parts"])

    def note_first_output(self, engine_name, warm=None):
        """How long the owner waited for the first sign of life (text, tool or error) and whether a warm process
        gave it. Logged once per turn; a cold turn also carries the reason, so speed work aims at the real cause."""
        timing = self.timing
        if "ms" in timing:
            if warm is not None:
                timing["warm"] = warm
            return
        timing["ms"] = int((time.monotonic() - self.clock0) * 1000)
        timing.setdefault("warm", bool(warm))
        event = {"engine": engine_name, "ms": timing["ms"], "warm": timing["warm"]}
        if timing["warm"]:
            if timing.get("opened_ahead"):
                event["opened_ahead"] = True     # a new thread, served by the process opened ahead for it
        elif timing.get("cold"):
            event["cold"] = timing["cold"]
            if timing.get("cold_parts"):
                event["cold_parts"] = timing["cold_parts"]
        try:
            host._CONTEXT_RUNTIME.record_runtime_event(self.trace, "engine.first_output", event)
        except Exception:  # noqa: BLE001 - a timing note must never break a turn
            pass
        cold_note = f" cold={event['cold']}" if event.get("cold") else ""
        print(f"[turn timing] {self.sid[:12]} engine={engine_name} first_output_ms={timing['ms']} "
              f"warm={timing['warm']}{cold_note}", file=sys.stderr)

    # ---- engine errors -------------------------------------------------------------------------------------------
    def limit_frame(self, raw, engine_hint, model=""):
        """The `error` frame (JSON text) for an engine error. A plan that ran out is told in words the owner reads,
        with the reset time so the chat can draw the waiting card; a lost sign-in gets its own sentence."""
        notice, lim = _subscription_limit_event(raw or "", engine_hint)
        frame = {"type": "error", "content": notice or raw or ""}
        if notice:
            host._CONTEXT_RUNTIME.record_runtime_event(self.trace, "subscription.limit_reached",
                                                  {"engine": engine_hint, "model": model or ""})
            self.limit.update(notice=notice, limit=lim, quota=True)
            # a chat pinned to this plan runs on the main model until the plan resets
            limited = lim.engine or engine_hint
            host._note_pin_limit(limited, float(lim.reset_epoch or 0),
                            account=self.accounts.get(host._LIMIT_ENGINE_PROVIDER.get(limited, "")))
            frame["limit"] = {"engine": lim.engine, "scope": lim.scope, "reset_epoch": float(lim.reset_epoch or 0)}
        # The plan usage ring turns red. Grok and Antigravity print no fixed sentence for it, so for those two
        # engines plain quota words in the error count as well.
        try:
            import plan_limits
            if notice:
                plan_limits.ghi_het(engine_hint, float(lim.reset_epoch or 0), model=model or "")
            elif engine_hint in ("grok-cli", "antigravity-cli") and plan_limits.la_het_han_muc(raw):
                plan_limits.ghi_het(engine_hint, model=model or "")
                self.limit["quota"] = True   # the next route may take over
                if engine_hint == "grok-cli":
                    host._note_pin_limit("grok-cli", account=self.accounts.get("grok-cli"))   # that account rests
        except Exception:  # noqa: BLE001 - a meter must never break a turn
            pass
        # 2026-11-12: the plan refused because its sign-in is gone. The card is marked, so this turn may run again
        # on the next route (as for quota) and later turns skip the card.
        provider = host._LIMIT_ENGINE_PROVIDER.get(str(engine_hint or ""), "")
        if not notice and not self.limit.get("quota") and host._signin_lost_text(provider, raw):
            self.limit["signin"] = True
            host._note_signin_lost(provider, account=self.accounts.get(provider), text=raw)
            host._CONTEXT_RUNTIME.record_runtime_event(self.trace, "subscription.signed_out",
                                                  {"engine": engine_hint, "model": model or ""})
            frame["content"] = host._signin_lost_message(provider, raw)
        return json.dumps(frame)

    # ---- prompts ------------------------------------------------------------------------------------------------
    def _owner_prompt(self, stable, **include):
        """Naota's full prompt for an owner chat: CLAUDE.md and the brain, the dashboard channel block, the coding
        folder and what Naota learnt about the project."""
        project = self.row.get("project_id") or ""
        return (host.build_system_prompt(self.brain, **include, lang=self.lang, project_id=project,
                                    session_id=self.sid or "", stable=stable)
                + channel_context.build_channel_block(
                    "dashboard", {"session_id": self.sid}, telegram_running=bool(host._TG_BOT), port=host._naota_port(),
                    brain_root=_brain_root(self.brain), session_in_turn=stable)
                + _khoi_coding(self.row, self.brain) + host._project_learned_block(project))

    def legacy_prompt(self, skill_served=False, stable=False):
        """The prompt built without the context planner, once per variant. `skill_served`: the in-process API lane
        serves skills itself; `stable`: Claude Code lane only, the per-turn facts travel in _turn_facts_header."""
        key = (skill_served, stable)
        if key not in self._prompts:
            if self.agent_chat:
                # same assembly as _agent_turn_system_prompt: the assistant's prompt, session, feedback, lessons
                slug = self.persona[1]
                self._prompts[key] = (
                    host._agent_chat_prompt(self.brain, slug, conv_sid=self.sid, skill_served=skill_served)
                    + _agent_project_block(slug, self.sid)
                    + _session_block(self.sid)
                    + _dm_feedback_prompt(self.brain, slug, self.sid)
                    + _dm_lessons_prompt(self.brain, slug, self.sid))
            else:
                self._prompts[key] = self._owner_prompt(stable)
        return self._prompts[key]

    async def subscription_prompt(self, route_provider, route_model, route_kind, stable=False):
        """(prompt, plan) for an engine that runs on a plan (Claude Code, Codex, Grok, Antigravity).

        Unlike the API engines the base keeps CLAUDE.md: a plan is not billed per token and that file is Naota's
        rules of behaviour, so dropping it would trade behaviour for nothing. The planner only picks the extra
        reading (memory and skills). plan is None when the planner could not run this turn."""
        if self.persona:
            return self.legacy_prompt(), None

        def base(include_memory: bool, include_skills: bool) -> str:
            return self._owner_prompt(stable, include_memory=include_memory, include_skills=include_skills)

        try:
            plan = await asyncio.to_thread(
                host._get_adaptive_context().prepare,
                self.trace, self.message, _brain_root(self.brain), self.sid,
                self.store.get_messages(self.sid), "dashboard", route_provider,
                route_model, route_kind, base,
                stable_system=stable,   # the compiled prompt stays the same between new chats too
                lang="" if self.lang.theo_nguoi_dung else self.lang.lang,   # a pin only, so the cache holds
            )
        except Exception as exc:   # noqa: BLE001 - the chat turn goes on with the plain prompt
            host._CONTEXT_RUNTIME.record_runtime_event(
                self.trace, "context_sources.subscription_error",
                {"error_type": type(exc).__name__, "provider_kind": route_kind})
            return self.legacy_prompt(stable=stable), None
        # No "reject" reaches here: for a plan the planner turns an over-budget case into legacy, since that budget
        # is our own estimate, not a limit the provider stated.
        if plan.action == "use" and plan.system_prompt:
            return plan.system_prompt, plan
        return self.legacy_prompt(stable=stable), plan

    async def skills_head(self, plan=None, overlays=False) -> str:
        """The skills that fit this turn, put at the head of the message every engine gets; built once per turn.
        Empty in an assistant's chat: an assistant keeps to its own skills."""
        if self.persona:
            return ""
        key = (host._plan_loaded_skill(plan), bool(overlays))
        if key not in self._skill_heads:
            history = await asyncio.to_thread(self.store.get_messages, self.sid)
            self._skill_heads[key] = await asyncio.to_thread(
                host._skill_turn_head, self.brain, self.sid or "", self.message, history,
                exclude=key[0], overlays=key[1])
        return self._skill_heads[key]


def _with_skills(head, prompt, sep="\n\n"):
    """`prompt` with the skill suggestions in front, when there are any and the prompt is plain text."""
    return head + sep + prompt if head and isinstance(prompt, str) else prompt


async def _turn_take_snapshots(t):
    """Memory, schedules and the rest as they were before the turn, for the "Đã nhớ / Đã tạo · Hoàn tác" lines.
    Read in a thread: a brain on a synced drive (Google Drive, OneDrive) can take seconds per folder, and on the event
    loop that froze every socket ("Mất kết nối tới máy chủ")."""
    try:
        t.mem_before = await asyncio.to_thread(memory_receipt.snapshot, _brain_memory_dir(t.brain))
    except Exception:  # noqa: BLE001 - no snapshot only means no receipt this turn
        t.mem_before = None
    try:
        t.caps_before = await asyncio.to_thread(change_receipt.snapshot, _brain_root(t.brain))
    except Exception:  # noqa: BLE001
        t.caps_before = None


async def _turn_pick_route(t):
    """Language, session row, assistant and route of the turn. False when the turn cannot run (its assistant left)."""
    # The language is settled ONCE for the whole turn, here, so the answer, the voice and the gates never read it
    # differently. With no pin, `resolve` says theo_nguoi_dung and the model follows the language the person wrote.
    locale = t.settings.get("locale") or {}
    t.lang = lang_mod.resolve(
        turn_text=_lang_turn_text(t.message),   # the person's own words, not Naota's blocks (2026-11-15)
        ui_lang=locale.get("ui_lang") or "",    # no reply_pref since 2026-11-15: the setting is the interface's
    )
    try:
        host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "lang.resolved", t.lang.as_trace())
    except Exception:
        pass
    # The session row comes before the provider: the chat may have pinned its own model.
    t.row = await asyncio.to_thread(t.store.get_session, t.sid) or {}
    # A Partners-page chat (channel agent:<slug>) speaks with that assistant's prompt; read once, asked everywhere.
    t.persona = workflow_chat.persona_cua_phien(t.row)
    if t.agent_chat and not (host._agents_dir(t.brain) / f"{t.persona[1]}.md").exists():
        slug = t.persona[1]
        await t.send({"type": "error", "content": localefmt.chu(
            f"Trợ lý '{slug}' không còn trong brain này. Mở trang Trợ lý để chọn trợ lý khác.",
            f"Assistant '{slug}' is no longer in this brain. Open the Partners page to pick another one.")})
        return False
    # 2026-11-15: the GitHub repos of the chat's project or assistant join the chat before an engine reads its
    # folder (_cwd_luot_chat, _khoi_coding). A rerun on another route finds them there already.
    if not t.route:
        await _seed_chat_repos(t.ws, t.row, t.brain, t.persona)
    t.prov, t.kind, t.api_key, t.api_model = t.route or host._chat_provider_for_session(t.mcfg, t.row)
    # The composer chip shows the model that really answers, not the chosen one with a green dot while a fallback
    # card does the work. `rerouted`: run_turn already wrote the line.
    try:
        await t.send({"type": "route", "rerouted": bool(t.route),
                      **host._route_view(t.mcfg, t.row, (t.prov, t.kind, t.api_key, t.api_model))})
    except Exception as exc:  # noqa: BLE001 - a missing chip update never stops a turn
        print(f"[route frame] {type(exc).__name__}: {exc}", file=sys.stderr)
    if t.kind == "api":
        # A card left on "default" (or on a retired model) is named by the model that answers.
        t.api_model = engine.model_in_use(t.prov, t.api_model)
    # the chat window's effort, the assistant's or the card's; a fallback card keeps its own
    with_brain = {**(t.row or {}), "brain": (t.row or {}).get("brain") or t.brain}
    t.reasoning = _session_reasoning(t.mcfg, with_brain, t.prov)
    if t.effort in engine.REASONING_LEVELS:
        t.reasoning = t.effort      # this turn only, nothing saved changes
    fast_mode.use(t.mcfg.get("fast") is True)
    trace_engine = "codex" if t.prov == "openai-oauth" else t.prov
    host._CONTEXT_RUNTIME.set_route(t.trace, trace_engine, t.default_model())
    if t.kind in ("cli", "oauth"):
        host._schedule_registry_discovery_shadow(
            t.trace, t.brain, t.message, "codex" if t.prov == "openai-oauth" else "cli",
            t.default_model(), t.kind)
    return True


async def _turn_subscription_fast_plan(t):
    """The one-call shortcut plan for a plan engine, or None. Not for an assistant's chat (it needs its own prompt,
    not the capsule) nor for a project with rules (the capsule has no project block)."""
    if t.kind not in ("oauth", "cli") or t.persona or host._project_has_rules(t.row.get("project_id") or ""):
        return None
    try:
        plan = await asyncio.to_thread(
            host._FAST_PATH.prepare, t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov,
            t.shortcut_model(), t.kind, bool(t.has_files), t.lang.lang_cau_hoi, t.lang.capsule_lang,
        )
    except Exception as exc:
        host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "fast_path.prepare_error",
                                              {"error_type": type(exc).__name__, "engine": "codex"})
        return None
    # Only "execute" counts. The shortcut's "reject" rests on our own estimate of the plan's ceiling, not on a limit
    # the provider stated, so it may not block the turn.
    return plan if plan and plan.action == "execute" else None


async def _turn_schedule_reply(t, action):
    """A message that cancels or changes a schedule is handled by Naota itself, no engine."""
    for call in action.get("calls") or []:
        what = call.split(":")[-1]
        await t.send({"type": "tool_call", "tool": "naota_schedule",
                      "content": localefmt.chu(f"⚙ Lịch: {what}", f"⚙ Schedule: {what}")})
    t.answer = host._schedule_cancel_reply(action)
    await t.respond("naota_schedule", "gateway")


async def _turn_subscription_shortcut(t, plan):
    """A question that needs no lookup goes straight to the model in one call instead of a whole CLI loop (measured:
    one Codex turn read 100k to 412k tokens to write a few hundred). _execute_fast_path sends the response frame."""
    steer_inbox.INBOX.set_live(t.sid, False)   # one model call, no step to read a message at
    text, _model = await host._execute_fast_path(
        plan, t.prov, "", t.shortcut_model(), t.reasoning, t.ws, t.sid, t.trace, t.message, im_lang_khi_loi=True)
    t.answer = text
    if text:
        t.shortcut = True
        # The engine's own thread never saw this turn. Resuming it next time would answer from a transcript missing
        # this question and answer, so every native thread link is cleared and the next turn rebuilds from the
        # saved history, where this turn already is.
        await asyncio.to_thread(t.store.clear_native_threads, t.sid)
        return
    # Empty-handed (a Claude Code token may be refused on this road): the full engine answers in the same turn.
    host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "fast_path.fallback_engine",
                                          {"engine": "codex" if t.kind == "oauth" else "claude-code"})
    # The shortcut pinned the turn as "fast"; a turn the full engine ran must not wear that label.
    host._CONTEXT_RUNTIME.nha_ghim_duong(t.trace, "fast")


async def _turn_lane_grok(t):
    """SuperGrok / X Premium+ through the Grok Build CLI: native tools plus the MCP hub. `grok` makes its own thread
    id and prints it in its events, so Naota only reads it back and resumes it on the next turn."""
    steer_inbox.INBOX.set_live(t.sid, False)   # one-shot CLI, messages wait for the end
    model = t.api_model or None
    instructions, plan = await t.subscription_prompt("grok-cli", model or "", t.kind)
    grok = grok_cli.GrokCLI(cwd=_cwd_luot_chat(t.row, t.brain), model=model, tag=t.tag, instructions=instructions)
    grok.mode = _muc_quyen_luot_chat(t.row, t.message)
    grok.owner_text = t.typed
    # The hub points at the BRAIN even when cwd is a repo: MCP, cron and reminders belong to the owner's brain.
    _apply_grok_hub(grok, _brain_root(t.brain))
    t.accounts["grok-cli"] = _plan_account_apply(grok, "grok-cli", t.mcfg)   # the Grok account to run
    if not grok.is_available():
        t.answer = ("⚠ Chưa cài Grok Build CLI trên máy này. Cài một lần:\n\n"
                    f"`{grok_cli.lenh_cai()}`\n\n"
                    "Rồi bấm \"Đăng nhập\" ở thẻ Grok trên trang Models (chạy "
                    "trên VPS cũng được, nó in ra một link và một mã).")
        await t.respond("grok-cli", model or "")
        return
    thread = (t.row.get("grok_session_id") or "").strip()
    if thread and t.thread_full(t.row.get("last_input_tokens")):
        thread = ""
        await asyncio.to_thread(t.store.clear_grok_session_id, t.sid)
        await t.thread_rotated("grok-cli", int(t.row.get("last_input_tokens") or 0))
    grok.session_id = thread or None
    # A new thread starts from the saved transcript, as Codex does; otherwise it would know nothing of the chat.
    current = host._cli_do_sau_khac(grok, grok_cli, t.reasoning, t.message)
    current = _with_skills(await t.skills_head(plan), current)
    history = await t.saved_history()
    prompt = current if thread else compaction.bootstrap_prompt(
        history, current, summary=t.row.get("compact_summary") or "")
    host._CONTEXT_RUNTIME.observe_payload(
        t.trace, [{"role": "system", "content": instructions}, {"role": "user", "content": prompt}],
        provider="grok-cli", model=model or "")
    failed = False
    async for ev in _with_restore_notes(t, grok.query(prompt)):
        kind = ev.get("type")
        if kind == "tool_call":
            await t.tool_step(ev)
        elif kind == "delta":
            # preview text, shown piece by piece; `final` carries the answer
            if ev.get("content"):
                await t.send({"type": "stream", "content": ev["content"], "tts": False})
        elif kind == "final":
            t.answer = ev.get("content") or ""
        elif kind == "usage":
            # The only sign of how big the CLI's own thread has grown.
            await asyncio.to_thread(t.store.set_last_input_tokens, t.sid, int(ev.get("input_tokens") or 0))
        elif kind == "error":
            failed = True
            await t.ws.send_text(t.limit_frame(ev.get("content") or "", "grok-cli", model or ""))
    if thread and failed and not t.answer:
        # `--resume <id>` failed without a word: that thread is gone from the machine. Forget it so the next turn
        # rebuilds from the saved history instead of failing on the same dead id forever.
        await asyncio.to_thread(t.store.clear_grok_session_id, t.sid)
        grok.session_id = None
    elif grok.session_id:
        await asyncio.to_thread(t.store.set_grok_session_id, t.sid, grok.session_id)
    t.answer = t.link_files(t.answer)
    await t.respond("grok-cli", model or "")


async def _turn_lane_antigravity(t):
    """A Google plan through the Antigravity CLI (`agy`): native tools plus the MCP hub.

    agy 1.5.15, measured: the chat resumes agy's own conversation on a process kept warm between turns (`agy acp`,
    which also streams the thinking, agy_acp.py; else stream-json, agy_warm.py; both in warm_pool). Instructions and
    transcript go only into a thread's first message; later messages carry the per-turn facts and the new text. agy
    opens a new conversation silently for an id it does not know, so agy_warm checks the id in `init` and falls back
    to the whole context. NAOTA_AGY_RESUME=0 brings back one process per turn."""
    steer_inbox.INBOX.set_live(t.sid, False)   # one-shot CLI, messages wait for the end
    model = t.api_model or None
    # Plain chats get the stable prompt, as on the Claude Code lane: a continued thread keeps its first prompt, so the
    # clock and the session line ride in the per-turn header.
    stable = not t.persona
    instructions, plan = await t.subscription_prompt("antigravity-cli", model or "", t.kind, stable=stable)
    agy = antigravity_cli.AntigravityCLI(cwd=_cwd_luot_chat(t.row, t.brain), model=model, tag=t.tag,
                                         instructions=instructions)
    agy.mode = _muc_quyen_luot_chat(t.row, t.message)
    agy.owner_text = t.typed
    _apply_antigravity_hub(agy, _brain_root(t.brain))   # the brain, even when cwd is a repo (see the Grok lane)
    # The Google account to run (extra accounts: Linux only, plan_accounts). After the hub, so an extra account's
    # HOME gets the hub config just written.
    t.accounts["antigravity-cli"] = _plan_account_apply(agy, "antigravity-cli", t.mcfg)
    if not agy.is_available():
        t.answer = ("⚠ Chưa cài Antigravity CLI trên máy này. Cài một lần:\n\n"
                    f"`{antigravity_cli.lenh_cai()}`\n\n"
                    "Rồi gõ `agy` một lần để đăng nhập Google (qua SSH thì nó in "
                    "ra một link để mở trên máy bạn).")
        await t.respond("antigravity-cli", model or "")
        return
    thread = (t.row.get(sessions.AGY_THREAD_COLUMN) or "").strip() if host.agy_warm.enabled() else ""
    if thread and t.thread_full(t.row.get("last_input_tokens")):
        thread = ""
        await asyncio.to_thread(t.store.clear_agy_conversation_id, t.sid)
        t.timing["rotated"] = True
        await t.thread_rotated("antigravity-cli", int(t.row.get("last_input_tokens") or 0))
    agy.session_id = thread or None
    agy.stream_turns = True
    agy.warm_key = t.sid     # the process stays for the next turn (warm_pool)
    current = host._cli_do_sau_khac(agy, antigravity_cli, t.reasoning, t.message)
    current = _with_skills(await t.skills_head(plan), current)
    # agy has its own budget (compaction.AGY_BOOTSTRAP_MAX_CHARS): a new thread and the one-shot fallback carry this
    # whole package, and on Windows the one-shot path turns it into a context file the model reads itself.
    prompt = compaction.bootstrap_prompt(await t.saved_history(), current,
                                         max_chars=compaction.AGY_BOOTSTRAP_MAX_CHARS,
                                         summary=t.row.get("compact_summary") or "")
    if stable:
        # a thread's first message: every per-turn fact plus the planner's turn context
        opening = "\n".join(part for part in (
            host._turn_facts_header(t.brain, t.sid or "", t.lang.lang, first=True),
            getattr(plan, "turn_context", "") or "") if part)
        if opening:
            prompt = opening + "\n" + prompt
        later = host._turn_facts_header(t.brain, t.sid or "", t.lang.lang, first=False)
        agy.resume_prompt = later + "\n" + current if later else current
    else:
        # an assistant's chat keeps its own prompt and clock; a continued thread only needs the send time
        agy.resume_prompt = _gio_luot_noi_mach(agy, current, t.lang.lang)
    host._CONTEXT_RUNTIME.observe_payload(
        t.trace, [{"role": "system", "content": instructions},
                  {"role": "user", "content": agy.resume_prompt if thread else prompt}],
        provider="antigravity-cli", model=model or "")
    async for ev in _with_restore_notes(t, agy.query(prompt)):
        kind = ev.get("type")
        if kind == "session":
            # the stream path says whether a warm process served the turn and, if not, why
            t.note_warm({"warm": ev.get("warm"), "cold": ev.get("cold")})
            continue
        if "warm" not in t.timing:
            t.note_warm({"warm": False, "cold": "one_shot_process"})
        t.note_first_output("antigravity-cli", t.timing.get("warm"))
        if kind == "tool_call":
            await t.tool_step(ev)
        elif kind == "tool_result":
            # closes the step; without it every step kept spinning until the turn ended
            await t.send({"type": "tool_result", "content": str(ev.get("content") or "")[:200]})
        elif kind == "thinking":
            # a summary of the model's thinking (agy acp), shown in the steps block, never read aloud or saved
            if ev.get("content"):
                await t.send({"type": "thinking", "content": ev["content"]})
        elif kind == "delta":
            if ev.get("content"):
                await t.send({"type": "stream", "content": ev["content"], "tts": False})
        elif kind == "final":
            t.answer = ev.get("content") or ""
        elif kind == "usage":
            # the thread's size at the last model call (input + cached), read by the rotation check next turn
            size = int(ev.get("context_tokens") or 0) or int(ev.get("input_tokens") or 0) + int(ev.get("cached") or 0)
            await asyncio.to_thread(t.store.set_last_input_tokens, t.sid, size)
        elif kind == "error":
            await t.ws.send_text(t.limit_frame(ev.get("content") or "", "antigravity-cli", model or ""))
    # The thread is kept only when the stream path answered; a one-shot or failed turn leaves the next one a fresh
    # thread with the whole context.
    if getattr(agy, "resumable", False) and agy.session_id:
        await asyncio.to_thread(t.store.set_agy_conversation_id, t.sid, agy.session_id)
    elif thread:
        await asyncio.to_thread(t.store.clear_agy_conversation_id, t.sid)
    t.answer = t.link_files(t.answer)
    await t.respond("antigravity-cli", model or "")


async def _codex_heal_model(t, model):
    """The stored model does not run through Codex: save the one that does (settles after one turn)."""
    try:
        if ((t.row.get("pinned_provider") or "").strip() == "openai-oauth"
                and (t.row.get("pinned_model") or "").strip()):
            # The stale model came from this chat's pin (an agent chat pins its agent's model), so only the pin is
            # fixed; rewriting the owner's main model here used to change every other chat. ChatGPT pins only: a
            # pin to a card that rests stays the owner's choice.
            await asyncio.to_thread(t.store.set_pinned_model, t.sid, "openai-oauth", model)
            await asyncio.to_thread(host._heal_agent_chat_pin, t.row, t.mcfg, t.brain, model)
        else:
            settings = cfgmod.read_settings()
            if host._effective_main(settings)["provider"] == "openai-oauth":
                host._set_main_model(settings, "openai-oauth", model)
            else:   # ChatGPT only stands in for a resting card: fix that card, never make it the main one
                model_routing.set_profile(settings.setdefault("model", {}), "openai-oauth", model=model)
            cfgmod.write_settings(settings)
        await t.send({"type": "system", "content": localefmt.chu(
            f"⚠ Model '{t.api_model}' không chạy được qua Codex (tài khoản ChatGPT) - đã tự đổi sang '{model}'. Đổi model khác ở trang Models nếu muốn.",
            f"⚠ Model '{t.api_model}' does not run through Codex (ChatGPT account) - switched to "
            f"'{model}' automatically. Pick another model on the Models page if you like.")})
    except Exception as exc:
        print(f"[codex model self-heal] {exc}", file=sys.stderr)


async def _codex_open_thread(t, codex):
    """The Codex thread to resume, or "" when there is none or it has to start over."""
    thread = (t.row.get("codex_thread_id") or "").strip()
    # Thread size = input of the LAST request of the previous turn, measured by app-server. A turn total sums every
    # request of a tool loop, so a turn that searched the web for a while looked like a huge thread. Without a
    # measurement (exec fallback, older rows) the turn total is used.
    measured = t.row.get("last_context_provider") == "codex"
    used = int((t.row.get("last_context_input_tokens") if measured else t.row.get("last_input_tokens")) or 0)
    # The cold-cache rule, as on the Claude Code lane: OpenAI's prompt cache does not outlive an idle hour either.
    # Measured sizes only.
    if (thread and measured and not t.thread_full(used)
            and await _cold_cache_rotate(t.ws, t.store, t.sid, t.trace, "codex", used, t.row)):
        thread = ""
        t.timing["rotated"] = True
        await asyncio.to_thread(t.store.clear_codex_thread_id, t.sid)
    # Past the limit the thread is not resumed: a new one starts from the saved transcript. Every further turn would
    # cost more than the last for nothing, the largest part of the token bill.
    if thread and t.thread_full(used):
        thread = ""
        t.timing["rotated"] = True
        await asyncio.to_thread(t.store.clear_codex_thread_id, t.sid)
        await t.thread_rotated(
            "codex", used, basis="last_request" if measured else "turn_total",
            notice=("⚙ Mạch hội thoại đã dài "
                    f"({used:,} token mỗi lượt), "
                    "Naota mở mạch mới và mang theo tóm tắt.",
                    "⚙ The conversation thread got long "
                    f"({used:,} tokens per turn), "
                    "Naota started a new one and carried a summary over."))
    codex.session_id = thread or None
    return thread


async def _codex_run_once(t, codex, instructions, model, prompt, errors, quiet_resume=False):
    """One Codex call, its events turned into frames. True when the stored thread could not be resumed."""
    lost = False
    # measured per real call: the thread recovery below may call a second time
    host._CONTEXT_RUNTIME.observe_payload(
        t.trace, [{"role": "system", "content": instructions}, {"role": "user", "content": prompt}],
        provider="codex", model=model)
    open_steps = set()   # ids of steps Codex said it started and has not finished
    async for ev in _with_restore_notes(t, codex.query(prompt)):
        kind = ev["type"]
        if kind == "session":
            t.note_warm({"warm": ev.get("warm"), "cold": ev.get("cold")})
            if ev.get("session_id"):
                await asyncio.to_thread(t.store.set_codex_thread_id, t.sid, ev["session_id"])
            continue
        t.note_first_output("codex", t.timing.get("warm"))
        if kind == "progress":
            # a step STARTS: shown at once as running, as on Claude, so a long command does not look stuck
            if ev.get("id"):
                open_steps.add(ev["id"])
            await t.tool_step(ev, f"⚙ {ev.get('name', '')}")
        elif kind == "tool_call" and ev.get("id") and ev["id"] in open_steps:
            # already shown when it started: only mark it done, no second step
            open_steps.discard(ev["id"])
            output = str((ev.get("item") or {}).get("aggregated_output") or "")
            await t.send({"type": "tool_result", "content": output[:200]})
        elif kind == "tool_call":
            await t.tool_step(ev, f"⚙ {ev.get('name', '')}")
        elif kind == "text":
            t.answer += ev["content"]
            await t.send({"type": "stream", "content": ev["content"], "tts": False})
        elif kind == "final":
            await _codex_final(t, ev, model)
        elif kind == "retry":
            # Codex retries by itself: a passing status line, not an error bubble
            await t.send({"type": "status", "content": claude_cli.cau_ket_noi_lai(ev.get("content"))})
        elif kind == "error":
            if ev.get("resume_failed"):
                lost = True
                if quiet_resume:
                    continue
            errors.append(ev)
            await t.ws.send_text(t.limit_frame(ev.get("content") or "", "codex", model))
    return lost


async def _codex_final(t, ev, model):
    t.answer = ev.get("content") or t.answer
    if ev.get("session_id"):
        await asyncio.to_thread(t.store.set_codex_thread_id, t.sid, ev["session_id"])
    telemetry = ev.get("usage_telemetry") or {}
    if telemetry:
        host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "subscription.usage",
                                              {**telemetry, "requests": ev.get("request_usage") or []})
    # Only a real per-request number is kept; without one the old number goes, so it cannot describe another thread.
    if int(telemetry.get("last_request_input") or 0) > 0:
        await asyncio.to_thread(t.store.set_last_context_input_tokens, t.sid, telemetry["last_request_input"])
    else:
        await asyncio.to_thread(t.store.clear_last_context_input_tokens, t.sid)
    t.tokens_in += int(ev.get("tokens_in", 0) or 0)
    t.tokens_cached += int(ev.get("tokens_cache_read", 0) or 0)
    usage_store.record("codex", model, ev.get("tokens_in", 0), ev.get("tokens_out", 0))
    host._CONTEXT_RUNTIME.record_usage(t.trace, ev.get("tokens_in", 0), ev.get("tokens_out", 0))


async def _turn_lane_codex(t):
    """A ChatGPT plan through the Codex CLI, with native MCP and tools (the machine's own codex)."""
    if not codex_steer.enabled():
        # `codex exec` is one-shot, so messages wait for the end. The chat engine runs on app-server and takes them
        # mid-way (codex_steer.py); this switch turns that off.
        steer_inbox.INBOX.set_live(t.sid, False)
    model = host._codex_safe_model(t.api_model)   # gpt-5-mini, gpt-4o... become a model Codex accepts
    instructions, plan = await t.subscription_prompt("codex", model, t.kind)
    if t.api_model and model != t.api_model:
        await _codex_heal_model(t, model)
    openai_oauth.write_codex_auth()   # the token linked on the Models page, copied to ~/.codex/auth.json
    # cwd = the brain (Codex reads Naota/skills and the .claude/skills mirror with its own file tools) and the
    # instructions carry the skill router, so Codex uses skills. Each dashboard chat keeps its codex_thread_id.
    codex = host.CodexCLI(cwd=_cwd_luot_chat(t.row, t.brain), model=model, tag=t.tag, instructions=instructions)
    codex.owner_text = t.typed
    codex.steer = True        # the chat engine takes messages mid-way (codex_steer.py)
    codex.warm_key = t.sid    # app-server and the thread stay for the next turn (warm_pool)
    # MCP, cron and reminders belong to the owner's brain, not to the source tree open as cwd.
    _apply_codex_hub(codex, _brain_root(t.brain))
    t.accounts["openai-oauth"] = _plan_account_apply(codex, "openai-oauth", t.mcfg)   # after the hub profile
    thread = await _codex_open_thread(t, codex)
    if not codex.is_available():
        await t.send({"type": "error", "content": localefmt.chu(
            "Chưa cài Codex CLI trong container. ChatGPT subscription là THỬ NGHIỆM - dùng Claude Code hoặc OpenRouter cho ổn định (đổi ở Models).",
            "Codex CLI is not installed in the container. The ChatGPT subscription is EXPERIMENTAL - "
            "use Claude Code or OpenRouter for stability (change it on the Models page).")})
        return
    # Skills that fit go at the head of the turn, not into the instructions: those live on the Codex thread from its
    # first turn, so a suggestion there would outlive the turn it was for.
    current = host._codex_do_sau(codex, t.reasoning, t.message)
    current = _with_skills(await t.skills_head(plan), current)
    host._codex_fast(codex)
    history = await t.saved_history()
    summary = t.row.get("compact_summary") or ""
    # no thread yet (or it started over): this turn carries the transcript, later turns resume natively
    prompt = current if thread else compaction.bootstrap_prompt(history, current, summary=summary)
    errors = []   # errors shown this turn, so an empty answer is never silent
    lost = await _codex_run_once(t, codex, instructions, model, prompt, errors, quiet_resume=bool(thread))
    if thread and lost and not t.answer:
        # The local rollout can vanish after an upgrade. Keep the context: a new thread from the saved transcript,
        # whose id is stored and resumed from the next turn on.
        await t.send({"type": "system", "content": localefmt.chu(
            "Phiên Codex cũ không còn trên máy - Naota đang khôi phục ngữ cảnh từ lịch sử đã lưu.",
            "The old Codex session is no longer on this machine - Naota is restoring "
            "the context from saved history.")})
        codex.session_id = None
        t.timing["lost"] = True
        await _codex_run_once(t, codex, instructions, model,
                              compaction.bootstrap_prompt(history, current, summary=summary), errors)
    silent = not t.answer and not errors and not t.ws.said.strip()
    if silent and codex.session_id:
        # (field report: GPT-6 astra after Claude ran out) Codex closed the turn cleanly without a word. Ask once
        # more in the same thread, as the Claude lane does.
        print(f"[codex] {t.sid}: turn ended with no text, asking once more", file=sys.stderr)
        await _codex_run_once(t, codex, instructions, model, EMPTY_ANSWER_NUDGE, errors)
    if not t.answer and not errors and not t.ws.said.strip():
        shown = model or "Codex"
        await t.send({"type": "error", "content": localefmt.chu(
            f"ChatGPT ({shown}) kết thúc lượt mà không viết chữ nào, kể cả khi được "
            "hỏi lại. Thử gửi lại, hoặc chọn model ChatGPT khác ở thanh model: model này có thể chưa "
            "dùng được với gói đang đăng nhập.",
            f"ChatGPT ({shown}) ended the turn without writing anything, even when "
            "asked again. Send again, or pick another ChatGPT model in the model bar: this one may not "
            "be available on the plan signed in.")})
    # Same net as the Claude lane: Codex prints the out-of-quota sentence as an ordinary message, not turn.failed.
    if t.answer and host._het_luot_ap_dao(t.answer) and _subscription_limit_event(t.answer, "codex")[0]:
        await t.ws.send_text(t.limit_frame(t.answer, "codex", model or ""))
        t.answer = ""
    t.answer = t.link_files(t.answer)
    await t.respond("codex", model)


async def _gateway_refusal(t, text, event, details, with_task=False):
    """A turn the gateway declines before any model call: the refusal is the answer."""
    t.shortcut = True
    t.answer = text
    host._CONTEXT_RUNTIME.record_runtime_event(t.trace, event, details)
    extra = {"task_id": t.trace.task_id} if with_task else {}
    await t.respond("naota-gateway", t.api_model or "?", **extra)


async def _api_write_gate(t):
    """Phase 9 comes first: the message may confirm a write proposed last turn, or ask for a new write. True when
    one of those answered the turn."""
    try:
        confirm = host._get_write_path().pending_for(t.sid, t.message)
    except Exception as exc:
        confirm = None
        host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "write.confirm_lookup_error",
                                              {"error_type": type(exc).__name__})
    if confirm is not None and confirm.action == "execute":
        t.shortcut = True
        t.answer = await host._execute_write_confirmation(confirm, t.ws, t.sid, t.trace, t.brain, t.prov,
                                                     t.api_model or "?")
        return True
    try:
        write = await host._get_write_path().prepare(
            t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov, t.api_model or "?", t.kind,
            actor_id=t.sid, has_attachments=bool(t.has_files))
    except Exception as exc:
        write = None
        host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "write.prepare_error", {"error_type": type(exc).__name__})
    if write is None:
        return False
    if write.action == "propose":
        t.shortcut = True
        t.answer, _model = await host._execute_write_proposal(write, t.prov, t.api_key, t.api_model, t.reasoning, t.ws,
                                                         t.sid, t.trace)
        return True
    if write.action == "reject":
        await _gateway_refusal(t, write.rejection_message, "write_path.rejected", {
            "reason": write.reason, "model_rounds": 0, "estimated_input_tokens": write.estimated_input_tokens})
        return True
    return False


async def _api_read_plans(t):
    """The read-only canaries in order (orchestrator, read path, fast path); each prepares only when the one before
    does not apply. Any failure falls through to the next, finally to the full turn (spec 23)."""
    orchestrator = readonly = fast = None
    try:
        orchestrator = await host._get_readonly_orchestrator().prepare(
            t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov, t.api_model or "?", t.kind,
            actor_id=t.sid, has_attachments=bool(t.has_files))
    except Exception as exc:
        orchestrator = None
        host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "orchestrator.prepare_error",
                                              {"error_type": type(exc).__name__})
    if orchestrator is not None and orchestrator.action != "not_applicable":
        return orchestrator, None, None
    try:
        readonly = await host._get_readonly_path().prepare(
            t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov, t.api_model or "?", t.kind,
            actor_id=t.sid, has_attachments=bool(t.has_files))
    except Exception as exc:
        readonly = None
        host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "readonly.prepare_error", {"error_type": type(exc).__name__})
    # the fast path capsule has no project block, so a project with rules skips it
    if ((readonly is None or readonly.action == "not_applicable")
            and not host._project_has_rules(t.row.get("project_id") or "")):
        try:
            fast = await asyncio.to_thread(
                host._FAST_PATH.prepare, t.trace, t.message, _brain_root(t.brain), "dashboard", t.prov,
                t.api_model or "?", t.kind, bool(t.has_files), t.lang.lang_cau_hoi, t.lang.capsule_lang)
        except Exception as exc:
            fast = None
            host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "fast_path.prepare_error",
                                                  {"error_type": type(exc).__name__})
    return orchestrator, readonly, fast


async def _api_read_gate(t, orchestrator, readonly, fast):
    """Run whichever read-only canary took the turn. True when one answered it."""
    common = (t.prov, t.api_key, t.api_model, t.reasoning, t.ws, t.sid, t.trace)
    if orchestrator and orchestrator.action == "execute":
        t.shortcut = True
        t.answer, _model = await host._execute_readonly_orchestrator(orchestrator, *common)
        return True
    if orchestrator and orchestrator.action == "reject":
        await _gateway_refusal(t, orchestrator.rejection_message, "orchestrator.rejected", {
            "reason": orchestrator.reason, "model_rounds": 0,
            "estimated_input_tokens": orchestrator.estimated_input_tokens,
            "reserved_output_tokens": orchestrator.reserved_output_tokens,
            "estimated_cost_usd": orchestrator.estimated_cost_usd,
        }, with_task=True)
        return True
    if readonly and readonly.action == "execute":
        t.shortcut = True
        t.answer, _model = await host._execute_readonly_path(readonly, *common, t.message, t.sid)
        return True
    if readonly and readonly.action == "reject":
        await _gateway_refusal(t, readonly.rejection_message, "readonly_path.rejected", {
            "reason": readonly.reason, "model_rounds": 0,
            "estimated_input_tokens": readonly.estimated_input_tokens,
            "reserved_input_tokens": readonly.reserved_input_tokens,
        })
        return True
    if fast and fast.action == "execute":
        t.shortcut = True
        t.answer, _model = await host._execute_fast_path(fast, *common, t.message)
        return True
    if fast and fast.action == "reject":
        await _gateway_refusal(t, fast.rejection_message, "fast_path.rejected", {
            "reason": fast.reason, "model_rounds": 0,
            "estimated_input_tokens": fast.estimated_input_tokens,
            "reserved_input_tokens": fast.reserved_input_tokens,
        })
        return True
    return False


async def _api_context_plan(t):
    """Phase 8: the context planner's plan for an API turn (a small capsule in place of CLAUDE.md)."""
    if t.persona:
        # an assistant's chat always speaks with _agent_chat_prompt: no capsule to build and throw away
        return adaptive_context_runtime.AdaptiveContextPlan("legacy", "persona_agent_chat")
    project = t.row.get("project_id") or ""

    def base(include_memory: bool, include_skills: bool) -> str:
        # The project's INSTRUCTIONS ride along, as on Telegram and the CLI (_nen_goc): they are a behaviour
        # contract, its file list is not. What Naota learnt about the project too: a few distilled lines, exactly
        # what a tight budget should keep (2026-11-13).
        return (host.build_adaptive_source_prompt(t.brain, include_memory=include_memory, include_skills=include_skills,
                                             routing_overlays=t.kind == "api")
                + (_project_block(project, chi_huong_dan=True) if project else "")
                + host._naota_core_block(t.sid or "")
                + channel_context.build_channel_block("dashboard", {"session_id": t.sid},
                                                      telegram_running=bool(host._TG_BOT), port=host._naota_port(),
                                                      brain_root=_brain_root(t.brain))
                + _khoi_coding(t.row, t.brain)   # the pinned folder and GitHub repos reach API brains too
                + host._project_learned_block(project))

    try:
        return await asyncio.to_thread(
            host._get_adaptive_context().prepare,
            t.trace, t.message, _brain_root(t.brain), t.sid,
            t.store.get_messages(t.sid), "dashboard", t.prov, t.api_model or "?", t.kind, base,
            # 2026-11-15: the small base has no language block; the capsule carries the pin
            lang="" if t.lang.theo_nguoi_dung else t.lang.lang,
        )
    except Exception as exc:
        return adaptive_context_runtime.AdaptiveContextPlan("legacy", f"prepare_error:{type(exc).__name__}")


async def _api_show_error(t, content):
    """An engine error shown in the chat. A key out of quota rests, so the turn may run on the next one."""
    await t.send({"type": "error", "content": content})
    if not t.answer and aux_engine.cooldown_for(content) == aux_engine.COOLDOWN_QUOTA_S:
        t.limit["quota"] = True
        host._note_api_limit(t.mcfg, t.prov, t.api_key, content)


async def _api_full_turn(t):
    """The API/OAuth turn proper: Phase 8 prompt, the turn's images, then the model with the MCP hub. It heals itself
    once when the provider says the request is too big, and retries without an image a model refuses."""
    if t.task_skills is not None:
        await t.task_skills.start(
            t.settings, provider_kind=t.kind, tool_provider=t.prov in host._API_TOOL_PROVIDERS,
            hub_enabled=host._hub_enabled(), api_key=t.api_key, root=_brain_root(t.brain),
            turn_token=t.turn_token, runtime=host._CONTEXT_RUNTIME, trace=t.trace,
            assets_factory=host._improvement_write_store,
        )
    plan = await _api_context_plan(t)
    if plan.action == "reject":
        # Falling back to the legacy prompt here would go the wrong way: it sends all of CLAUDE.md and MEMORY.md,
        # bigger still than what was just refused for size, and the provider would answer with a quota error.
        await _gateway_refusal(t, plan.rejection_message, "quota.rejected",
                               {"reason": plan.reason, "path": "context_sources"})
        return
    system = (plan.system_prompt if plan.action == "use" and not t.persona
              else t.legacy_prompt(skill_served=True))
    model = t.api_model or "?"
    identity = (
        f"\n\n[Sự thật hệ thống - TUÂN THỦ tuyệt đối: Bạn đang chạy qua {host._api_label(t.prov)}, "
        f"model thực tế là '{model}'. Khi được hỏi bạn là AI/model nào, "
        f"trả lời ĐÚNG tên model này. KHÔNG được tự nhận là model khác.]"
    )
    head = [{"role": "system", "content": system + identity}]
    if plan.action == "use" and plan.state_applied:
        messages = list(head)    # the context compiler already budgeted state and recent turns
    else:
        messages = await compaction.prepare_history(head, t.store, t.sid, await t.saved_history(), t.prov,
                                                    t.api_key, t.api_model, host._api_stream)
    # The skills that fit open the message (API engines also score the owner's routing overlays, as their router did).
    skills = await t.skills_head(plan if not t.persona else None, overlays=t.kind == "api")
    messages.append({"role": "user", "content": _with_skills(skills, t.message)})
    # An image the owner dropped or pasted rides along as image input, so the model looks at it as a customer bot's
    # does (naota_describe_image was ChatGPT-only and saw only the brain, while uploads land outside it).
    with_images = False
    if vision_input.supported(t.prov):
        messages, with_images = vision_input.attach_upload_images(messages, mcp_hub._own_upload)
    model, hit = await _api_attempts(t, messages, plan, model, with_images)
    if hit and not t.answer and str(hit.get("remedy") or "") != "shrink":
        # out of quota (not a request too big): that key rests, the next route may take over
        t.limit["quota"] = True
        host._note_api_limit(t.mcfg, t.prov, t.api_key, str(hit.get("raw") or ""),
                        3600 if hit.get("remedy") == "wait_long" else 0)
    if hit:
        t.answer = t.answer or host._limit_autoshrink_message(t.prov, model, hit)
        await t.send({"type": "error", "content": t.answer})
    t.answer = t.link_files(t.answer)
    await t.respond(t.prov, model)


async def _api_attempts(t, messages, plan, model, with_images):
    """Up to three sends of one API turn. Returns (model that answered, the limit event of the last send or None).

    A second send shrinks the context after a too-large error (once: twice over means size is not the problem). An
    image too BIG for the provider (413, "image too large") gets one smaller copy first, to the same model; only when
    that fails too does the turn go on without it, and only on the first send with no tool run, so nothing is done
    twice."""
    shrunk = False
    hit = None
    for attempt in (1, 2, 3):
        t.answer = ""
        hit = None
        held, tool_ran = [], False
        hold_image_errors = with_images and (attempt == 1 or (attempt == 2 and shrunk))
        stream = await host._api_stream_mcp(
            t.prov, t.api_key, t.api_model, messages, t.reasoning, brain=t.brain,
            force_lazy=(plan.action == "use" or attempt > 1),
            # every owner chat gets its work folder and terminal; the chip of the chat sets the level, /plan
            # lowers the turn to suggest
            mode=_muc_quyen_luot_chat(t.row, t.message),
            coding_row=t.row, owner_sid=t.sid,
        )
        async for ev in stream:
            kind = ev["type"]
            if kind == "meta":
                model = ev.get("model") or model
                host._CONTEXT_RUNTIME.set_route(t.trace, t.prov, model)
            elif kind == "usage":
                t.tokens_in += int(ev.get("input", 0) or 0)
                usage_store.record(t.prov, model, ev.get("input", 0), ev.get("output", 0))
                host._CONTEXT_RUNTIME.record_usage(t.trace, ev.get("input", 0), ev.get("output", 0))
            elif kind == "limit_exceeded":
                hit = ev
            elif kind == "tool_call":
                tool_ran = True
                await t.tool_step(ev, f"⚙ MCP: {ev.get('name', '')}")
            elif kind == "delta":
                # tool-round preview text, shown piece by piece; the answer itself comes in the round's `text`
                if ev.get("content"):
                    await t.send({"type": "stream", "content": ev["content"], "tts": False})
            elif kind == "text":
                t.answer += ev["content"]
                if not ev.get("streamed"):   # already shown through `delta`
                    await t.send({"type": "stream", "content": ev["content"], "tts": False})
            elif kind == "error":
                if hold_image_errors and not t.answer and not tool_ran:
                    held.append(ev)          # maybe the model refused the image: decided below
                elif not hit:
                    await _api_show_error(t, ev["content"])
        # out of quota or the provider down says nothing about the image: no retry for those
        if (held and not t.answer and not tool_ran and not hit
                and aux_engine.cooldown_for(held[0].get("content")) not in (
                    aux_engine.COOLDOWN_QUOTA_S, aux_engine.COOLDOWN_DOWN_S)):
            problem = str(held[0].get('content') or '')
            if not shrunk and vision_input.is_size_error(problem):
                messages, shrunk = vision_input.shrink_images(messages, problem)
                if shrunk:
                    print(f"[chat {t.prov}/{model}] image too large, retrying it smaller: "
                          f"{problem[:200]}", file=sys.stderr)
                    continue
            print(f"[chat {t.prov}/{model}] turn with image failed, retrying without it: "
                  f"{problem[:200]}", file=sys.stderr)
            messages = vision_input.drop_upload_images(messages)
            with_images = False
            continue
        for ev in held:   # not about the image after all: shown as any error is
            if not hit:
                await _api_show_error(t, ev["content"])
        if not hit or attempt >= 2:
            break
        # A retry only helps when the fix is to SHRINK. A daily quota, or a rate limit of unknown direction, would
        # eat the same error again and pretend Naota is working on it.
        if str(hit.get("remedy") or "") not in ("shrink", "wait"):
            break
        # No limit in this error: use the one learnt from the provider's last refusal. A zero target used to drop
        # only the history and leave the system prompt, where the bulk is.
        target = int(hit.get("shrink_to") or 0)
        if target <= 0:
            learnt = limit_learner.learned_token_limit(t.prov, model)
            target = limit_learner.shrink_target(learnt) if learnt else 0
        if target <= 0:
            break
        host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "limit.autoshrink", {
            "provider": t.prov, "limit": hit.get("limit", 0), "requested": hit.get("requested", 0),
            "kind": hit.get("kind", ""), "remedy": hit.get("remedy", ""), "shrink_to": target,
        })
        unit = hit.get("kind") or ""
        await t.send({"type": "tool_call", "tool": "naota_autoshrink", "content": localefmt.chu(
            f"⚙ Vượt hạn mức {hit.get('limit', 0):,} "
            f"{host._LIMIT_KIND_LABEL.get(unit, 'token')}, "
            f"đang rút gọn ngữ cảnh xuống {target:,} token rồi thử lại...",
            f"⚙ Over the {hit.get('limit', 0):,} "
            f"{host._LIMIT_KIND_LABEL_EN.get(unit, 'token')} limit, "
            f"shrinking the context to {target:,} tokens and retrying...")})
        messages = _shrink_messages(messages, target)
    return model, hit


async def _turn_lane_api(t):
    """An API key or an OAuth provider. An assistant's chat (agent:<slug>) skips every canary: they answer with
    their own prompts, which would drop the assistant's character, so it goes straight to the full turn."""
    canaries = t.kind == "api" and t.api_key and not t.persona
    if canaries and await _api_write_gate(t):
        return
    if canaries and await _api_read_gate(t, *await _api_read_plans(t)):
        return
    await _api_full_turn(t)


class _ClaudeRun:
    """What the calls of one Claude Code turn add up to."""

    def __init__(self, model):
        self.model = model
        self.streamed = ""       # streamed text, the answer when the stream breaks before `final`
        self.thread_id = None
        self.cost = None
        self.failed = False      # the engine reported an error (already shown)
        self.touched = []        # paths picked out of tool arguments (Write/Edit/Bash...)
        self.started = time.time()


async def _consume_claude(t, run, prompt, quiet_resume=False):
    """One `claude` call, its events turned into frames. True when the old thread is gone (resume failed)."""
    cli = t.cli
    lost = False
    request_input = 0
    await asyncio.to_thread(t.store.clear_last_context_input_tokens, t.sid, "claude-code")
    async for event in _with_restore_notes(t, claude_warm.query(cli, prompt, t.sid)):
        etype = event["type"]
        if etype == "request_context":
            request_input = event.get("input_tokens", 0)
            continue
        if etype == "warm":
            t.note_warm(event)
            continue
        if etype == "status":      # Claude Code is still being installed (claude_install_wait)
            await t.send({"type": "status", "content": event.get("content") or ""})
            continue
        t.note_first_output("claude-code", t.timing.get("warm"))
        if etype in ("tool_call", "tool_result"):
            host._resonance_note_write(t.sid, t.user_mid, t.brain, event)
            if etype == "tool_call":
                await asyncio.to_thread(host._auto_learning_note_tool, t.brain, t.sid, event)
        elif etype in ("final", "error"):
            host._engine_outcome_note(t.sid, event)
        if etype == "tool_call":
            await t.tool_step(event)
            # anything that looks like a path in the tool's arguments; "exists and just changed" is checked later
            try:
                run.touched.extend(channel_context.candidate_paths_from_tool(event.get("input") or {}))
            except Exception:
                pass
        elif etype == "tool_result":
            await t.send({"type": "tool_result", "content": event["content"][:200]})
        elif etype == "text":
            run.streamed += event["content"]
            await t.send({"type": "stream", "content": event["content"]})
        elif etype == "final":
            await _claude_final(t, run, event, request_input)
        elif etype == "error":
            if event.get("thread_full"):
                # the stored id is the full thread's; a turn not rerun below must not leave it for the next message
                # to resume (claude_thread_full.after_tools)
                await asyncio.to_thread(t.store.clear_cli_session_id, t.sid)
            if event.get("resume_failed"):
                lost = True
                if quiet_resume:
                    continue      # rebuilt right below, no error sentence
            run.failed = True
            # Claude Code prints its out-of-plan sentence raw (sometimes as "...reached|<epoch>"): turned into words
            # first; the end of the turn saves it and schedules the rerun (t.limit).
            await t.ws.send_text(t.limit_frame(event.get("content") or "", "claude-code", run.model))
    return lost


async def _claude_final(t, run, event, request_input):
    cli = t.cli
    t.answer = event.get("content") or t.answer
    run.thread_id = event.get("session_id")
    run.cost = event.get("cost_usd")
    if run.thread_id:
        t.store.set_cli_session_id(t.sid, run.thread_id)
        if request_input > 0 and not event.get("is_error") and not event.get("resume_failed"):
            await asyncio.to_thread(t.store.set_last_context_input_tokens, t.sid, request_input, "claude-code")
        # this chat may stay warm across a short break (off by default)
        try:
            if claude_auth.on_plan():
                cli.session_id = run.thread_id
                host._KEEPWARM.note_turn(t.sid, cli, int(event.get("tokens_in", 0) or 0))
        except Exception:
            pass
    t.tokens_in += int(event.get("tokens_in", 0) or 0)
    t.tokens_cached += int(event.get("tokens_cache_read", 0) or 0)
    usage_store.record("cli", run.model, event.get("tokens_in", 0), event.get("tokens_out", 0),
                       event.get("cost_usd") or 0)
    host._CONTEXT_RUNTIME.record_usage(t.trace, event.get("tokens_in", 0), event.get("tokens_out", 0))


async def _claude_check_thread(t):
    """Stop resuming a Claude Code thread that grew too big, or whose cache went cold."""
    cli = t.cli
    used = compaction.subscription_context_tokens(t.row, "claude-code")
    measured = t.row.get("last_context_provider") == "claude-code"
    too_long = bool(cli.session_id) and t.thread_full(used)
    # the cold-cache rule (compaction.cold_cache_rotates), on a MEASURED thread size only
    if (cli.session_id and not too_long and measured
            and await _cold_cache_rotate(t.ws, t.store, t.sid, t.trace, "claude-code", used, t.row, True)):
        cli.session_id = None
        t.timing["rotated"] = True
    if too_long:
        cli.session_id = None
        t.timing["rotated"] = True
        await t.thread_rotated(
            "claude-code", used, basis="last_request" if measured else "turn_total",
            notice=("⚙ Mạch hội thoại đã dài "
                    f"({used:,} token), "
                    "Naota mở mạch mới.",
                    "⚙ The conversation thread got long "
                    f"({used:,} tokens), "
                    "Naota started a new one."))


async def _turn_lane_claude(t):
    """PROVIDER anthropic-cli - the last stop of every route: Claude Code with the full MCP hub, skills and session.

    Only a Claude Code model may reach the `claude` binary. An API provider that cannot run (no key, no Ollama
    address) lands here carrying its own model name, and `claude --model qwen3:4b-instruct` fails; falling back to
    the default brain is on purpose, so the model falls back with it."""
    cli = t.cli
    cli.model = (t.api_model if t.prov == "anthropic-cli" else "") or t.mcfg.get("claude_model") or None
    # the Claude account that should run now (only here: other engines never touch it)
    t.accounts["anthropic-cli"] = _plan_account_apply(cli, "anthropic-cli", t.mcfg)
    # Same rule as Codex: past the limit the thread is not resumed. Claude Code keeps its own transcript, so the last
    # turn's input is the only sign Naota has.
    await _claude_check_thread(t)
    # The stable prompt is for plain chats; an agent DM keeps its own prompt with its own clock and session lines.
    stable = not t.persona
    instructions, plan = await t.subscription_prompt(
        "cli", cli.model or t.mcfg.get("claude_model") or "mặc định", t.kind, stable=stable)
    cli.system_prompt = instructions
    # `full` for every chat as always; a coding chat follows the level chip of its page, where it is chosen
    host._apply_mcp(cli, mode=_muc_quyen_luot_chat(t.row, t.message), brain=t.brain)   # MCP that Naota manages
    run = _ClaudeRun(cli.model or t.mcfg.get("claude_model") or "mặc định")
    if stable:
        prompt = _cli_do_sau(cli, t.reasoning, t.message)
        facts = host._turn_facts_header(t.brain, t.sid or "", t.lang.lang, first=not cli.session_id)
        prompt, instructions = _with_turn_context(cli, plan, prompt, instructions)
        prompt = _with_skills(await t.skills_head(plan), prompt)   # every turn of a thread
        prompt = _with_skills(facts, prompt, "\n")
    else:
        prompt = _gio_luot_noi_mach(cli, _cli_do_sau(cli, t.reasoning, t.message), t.lang.lang)
    _cli_fast(cli)
    _cli_chrome(cli)
    if not cli.session_id:
        # No thread means the engine knows nothing of the chat, so it starts from the saved transcript (as Codex
        # does). That covers more than a rotation: the shortcut cleared the link, the last turn broke before `final`,
        # or an update lost the rollout. Without it Naota forgot the chat mid-way ("so sánh gì?"). A really new chat
        # has no history, and bootstrap_prompt then returns the prompt unchanged.
        prompt = compaction.bootstrap_prompt(await t.saved_history(), prompt,
                                             summary=t.row.get("compact_summary") or "")
    host._CONTEXT_RUNTIME.observe_payload(
        t.trace, [{"role": "system", "content": instructions}, {"role": "user", "content": prompt}],
        provider="cli", model=run.model)
    run.started = time.time()
    had_thread = bool(cli.session_id)
    lost = await _consume_claude(t, run, prompt, quiet_resume=had_thread)
    if had_thread and lost and not (t.answer or run.streamed):
        # The old thread is gone (work folder changed, or an update cleared the transcript). Keep the context:
        # rebuild from the saved chat and run again; the next turn resumes the new thread.
        await t.send({"type": "system", "content": localefmt.chu(
            "Phiên Claude cũ không dùng tiếp được (mất hoặc đã đầy) - Naota đang khôi phục ngữ cảnh "
            "từ lịch sử đã lưu.",
            "The old Claude session cannot go on (lost or full) - Naota is restoring "
            "the context from saved history.")})
        cli.session_id = None
        t.timing["lost"] = True
        await _consume_claude(t, run, compaction.bootstrap_prompt(
            await t.saved_history(), prompt, summary=t.row.get("compact_summary") or ""))
    if not (t.answer or run.streamed) and run.thread_id and not run.failed and not t.limit.get("notice"):
        # Claude Code closed the turn cleanly without one word (seen: a plain question answered with "(không có nội
        # dung trả về)"); the model sometimes stops after thinking. Ask once more in the same thread, which holds
        # the question and whatever this turn did, rather than leave an empty bubble.
        print(f"[claude] {t.sid}: turn ended with no text, asking once more", file=sys.stderr)
        cli.session_id = run.thread_id
        await _consume_claude(t, run, EMPTY_ANSWER_NUDGE)
    # The response frame goes out AFTER the stream: a stream that broke before `final` still answers with what came.
    t.answer = t.answer or run.streamed
    plain_model = cli.model or t.mcfg.get("claude_model") or ""
    if t.answer and host._het_luot_ap_dao(t.answer) and _subscription_limit_event(t.answer, "claude-code")[0]:
        # The out-of-plan sentence often comes as the ANSWER ("Claude AI usage limit reached|<epoch>", "You've hit
        # your session limit · resets 12pm"). It is turned into the limit card, the end of the turn saves the notice
        # and the rerun, and it is never stored as an answer. The detector wants it to fill the whole output, so an
        # article quoting it is safe.
        await t.ws.send_text(t.limit_frame(t.answer, "claude-code", plain_model))
        t.answer = ""
    elif t.answer and not t.ws.acted and host._signin_lost_text("anthropic-cli", t.answer, answer=True):
        # 2026-11-12: "Not logged in · Please run /login" comes as the ANSWER too. The card is marked signed out and
        # the turn may run on the next route. `_ModelText`: an answer never says the provider locked the account.
        await t.ws.send_text(t.limit_frame(_ModelText(t.answer), "claude-code", plain_model))
        t.answer = ""
    # file links in a form the chat opens, preferring files written this turn
    try:
        root = _brain_root(t.brain)
        t.answer = t.link_files(t.answer, host._files_vua_ghi(root, run.touched, run.started))
    except Exception as exc:
        print(f"[link file] {type(exc).__name__}: {exc}", file=sys.stderr)
    await t.send({"type": "response", "content": t.answer, "session_id": t.sid, "cli_session_id": run.thread_id,
                  "cost_usd": run.cost, "engine": "cli", "model": run.model, **t.usage_fields()})


async def _turn_run_engine(t):
    """The schedule shortcut, the plan shortcut, else the lane of the route's engine."""
    action = await host._schedule_cancel_action(t.message, t.brain)
    # The plan shortcut replaces a lane rather than running inside one, so it is decided before the lanes.
    fast_plan = None if action else await _turn_subscription_fast_plan(t)
    if action:
        await _turn_schedule_reply(t, action)
        return
    if fast_plan is not None:
        await _turn_subscription_shortcut(t, fast_plan)
        if t.shortcut:
            return
    cli_lane = {"grok-cli": _turn_lane_grok, "antigravity-cli": _turn_lane_antigravity,
                "openai-oauth": _turn_lane_codex}.get(t.prov)
    if cli_lane is None and ((t.kind == "api" and t.api_key) or t.kind == "oauth"):
        await _turn_lane_api(t)      # its file tools take the restore points themselves
        return
    await _restore_point_before(t)
    try:
        await (cli_lane or _turn_lane_claude)(t)
    finally:
        if t.restore is not None:
            t.restore.finish()


async def _restore_point_before(t):
    """The restore point of a turn whose engine edits with its own tools, taken before the engine gets the message.
    Only a chat with an attached folder has one (cli_restore_point); a read-only turn needs none."""
    try:
        if _muc_quyen_luot_chat(t.row, t.message) == "suggest":
            return
        roots = await asyncio.to_thread(engine_streams._session_roots, t.sid)
        if not roots:
            return
        t.restore = cli_restore_point.CliRestorePoint(t.sid, roots)
        line = await t.restore.before()
        if line:
            await t.send({"type": "tool_call", "tool": "naota_undo", "content": line})
    except Exception as exc:  # noqa: BLE001 - no restore point never stops the answer
        print(f"[cli restore point] {type(exc).__name__}: {exc}", file=sys.stderr)


async def _with_restore_notes(t, events):
    """The engine's events, each shown to the restore point of the turn first."""
    try:
        async for event in events:
            if t.restore is not None:
                await t.restore.note(event)
            yield event
    finally:
        close = getattr(events, "aclose", None)
        if close is not None:
            await close()


def _turn_reroute(t):
    """(spec 6.4) Out of quota, or signed out (2026-11-12), before a single word or tool: the same turn runs again at
    once on the next route (next account of the card, then the next card). Nothing of this run is kept or shown."""
    if not (t.limit.get("quota") or t.limit.get("signin")) or t.hops_left <= 0 or not t.ws.untouched():
        return None
    if t.answer and not (t.kind == "api" and not t.ws.said.strip()):
        return None
    nxt = host._chat_next_route(t.mcfg, t.prov, t.api_key if t.kind == "api" else "", t.tried,
                           failed_account=t.accounts.get(t.prov),
                           reason="quota" if t.limit.get("quota") else "signin")
    if not nxt:
        return None
    t.ws.drop()
    host._CONTEXT_RUNTIME.record_runtime_event(t.trace, "routing.reroute", {"from": t.prov, "to": nxt["route"][0]})
    rerun = host._RerouteText("")
    rerun.reroute = nxt
    return rerun


async def _turn_park_for_reset(t):
    """Out of plan with no answer at all: the notice is stored in the chat (straight into the store, not through
    _persist_turn: an error line does not belong in the Memory log or the learning queue) and the same turn is
    scheduled to run again when the plan resets. A partial answer stays as an ordinary turn."""
    if not t.limit.get("notice") or t.answer:
        return
    notice, lim = t.limit["notice"], t.limit["limit"]
    _persist_limit_notice(t.store, t.sid, t.message, notice)
    auto = bool((t.settings.get("dashboard") or {}).get("auto_resume", True))
    item = limit_resume.REGISTRY.schedule(
        t.sid, float(getattr(lim, "reset_epoch", 0) or 0),
        lambda attempt, _n=notice: t.start_resumed(t.sid, t.message, t.brain, attempt, _n,
                                                   user_mid=t.user_mid, user_text=t.user_text),
        engine=getattr(lim, "engine", ""), notice=notice,
        scope=getattr(lim, "scope", ""), attempt=int(t.resume_attempt or 0),
        auto_default=auto)
    await t.send({"type": "resume", "state": "scheduled" if item.auto else "off", **item.payload()})


async def _turn_agent_epilogue(t, reaction):
    """An assistant's chat: NAOTA_LESSON lines go to the ASSISTANT's memory and its run log, before the turn is saved
    as any chat turn. When that changed the text, the lanes had already sent the raw answer, so one more response
    frame replaces it (`replace`; `tts: false` so the voice does not start over)."""
    raw = t.answer
    t.answer = host._ket_luot_agent(t.brain, t.persona[1], t.message, t.answer, conv_sid=t.sid, react_out=reaction)
    if t.answer == raw:
        return
    # An empty `replace` (an emoji with no words) removes the bubble instead of falling back to the raw text.
    await t.send({"type": "response", "content": t.answer, "session_id": t.sid, "tts": False, "replace": True,
                  **t.usage_fields()})


async def _turn_receipts(t):
    """The lines pushed under a saved answer: what memory changed, what got created, project match, background work
    taken over, empty promises and dead file links. Each one may fail on its own."""
    try:
        diff = await asyncio.to_thread(memory_receipt.facts_diff, t.mem_before, _brain_memory_dir(t.brain), t.sid)
        if diff:
            await push_to_chat(t.sid, memory_receipt.receipt_text(diff),
                               nho=memory_receipt.receipt_block(diff, host._brain_key(t.brain)))
        elif (memory_receipt.detect_claim(t.answer)
              and not await asyncio.to_thread(memory_receipt.changed, t.mem_before, _brain_memory_dir(t.brain))):
            # it said it remembered, but nothing changed: one line of fact
            await push_to_chat(t.sid, memory_receipt.claim_note())
    except Exception as exc:  # noqa: BLE001
        print(f"[memory receipt] {type(exc).__name__}: {exc}", file=sys.stderr)
    try:
        # only what THIS chat made; a loop or order flow running meanwhile is not its own
        made = await asyncio.to_thread(change_receipt.diff, t.caps_before, _brain_root(t.brain),
                                       f"{WEB_CHAT_PREFIX}{t.sid}")
        # An assistant made this turn without a model gets one that fits; the receipt line names it.
        for entry in made or []:
            if entry.get("kind") != "agent" or entry.get("act") != "new":
                continue
            picked = await asyncio.to_thread(_apply_auto_agent_model,
                                             _brain_root(t.brain) / "agents" / f"{entry['id']}.md")
            if picked.get("model"):
                entry["title"] = f"{entry.get('title') or entry['id']} · {picked['model']}"
        # No line in a partner's own chat: nobody undoes from there, and the work that made a schedule reports it
        # in its own chat. The model pick above still runs.
        if made and not t.agent_chat:
            await push_to_chat(t.sid, change_receipt.receipt_text(made),
                               nho=change_receipt.receipt_block(made, host._brain_key(t.brain)))
    except Exception as exc:  # noqa: BLE001
        print(f"[change receipt] {type(exc).__name__}: {exc}", file=sys.stderr)
    try:
        # "Tự xếp chat vào dự án": a chat in no project goes into the one it clearly belongs to (Undo), or gets one
        # "may belong to" line with a button
        import project_match
        matched = await asyncio.to_thread(project_match.after_turn, t.store, _project_brain_root(t.brain),
                                          host._same_project_brain, t.sid)
        if matched:
            await push_to_chat(t.sid, project_match.receipt_text(matched),
                               nho=project_match.receipt_block(matched, host._brain_key(t.brain)))
    except Exception as exc:  # noqa: BLE001
        print(f"[project match] {type(exc).__name__}: {exc}", file=sys.stderr)
    # A background command the engine left (render, build...) is taken over and announced. This runs before the
    # empty-promise check: with real work behind it, "xong em gửi" is no longer an empty promise.
    try:
        adopted = await _nhan_nuoi_tien_trinh(t.tag, t.brain, WEB_CHAT_PREFIX + t.sid, t.answer,
                                              do_sau=host._DO_SAU_NOI_TIEP.pop(t.sid, 0))
        if adopted:
            await push_to_chat(t.sid, adopted)
    except Exception as exc:
        print(f"[tien trinh nen] {type(exc).__name__}: {exc}", file=sys.stderr)
    # "xong em báo" with nothing running behind it: said right under the answer as its own bubble (the model's words
    # stay; push_to_chat stores it first, so F5 keeps it)
    try:
        warning = await _canh_bao_hua_suong(t.brain, WEB_CHAT_PREFIX + t.sid, t.answer, t.trace)
        if warning:
            await push_to_chat(t.sid, warning)
    except Exception as exc:
        print(f"[hua suong] {type(exc).__name__}: {exc}", file=sys.stderr)
    # a file link that points nowhere gets a line of its own, the same way
    try:
        missing = host._missing_file_links(_brain_root(t.brain), t.answer)
        if missing:
            await push_to_chat(t.sid, _missing_file_links_note(missing))
    except Exception as exc:
        print(f"[link file] {type(exc).__name__}: {exc}", file=sys.stderr)


async def _turn_after_answer(t, reaction):
    """The answer is saved (store, title, Memory log, learning queue: the same path as Telegram, _persist_turn),
    then everything that hangs off a saved answer."""
    answer_mid = await _persist_turn(t.store, t.sid, t.brain, t.message, t.answer,
                                     turn_started=(t.mem_before or {}).get("t0") or 0)
    if reaction and t.agent_chat:
        await _dm_agent_react(t.store, t.sid, t.brain, t.persona[1], t.user_mid, answer_mid, reaction[0])
    # Two weeks of real turns showed 38% of Claude turns cold because Naota had just rotated the thread, so the
    # process kept for the old one never matched. The answer is saved, so the next turn's rule can be read now: when
    # it will rotate, the idle process is swapped for one opened ahead on a new thread (same slot, no extra RAM).
    try:
        row = await asyncio.to_thread(t.store.get_session, t.sid) or {}
        if t.prov == "anthropic-cli" and compaction.next_turn_rotates(
                compaction.subscription_context_tokens(row, "claude-code"), row.get("msg_count"),
                row.get("thread_rotated_msg")):
            await claude_warm.prepare_new_thread(t.sid)
    except Exception as exc:  # noqa: BLE001 - a missed head start only costs the seconds it would save
        print(f"[warm new thread] {type(exc).__name__}: {exc}", file=sys.stderr)
    if not t.limit.get("quota"):
        # The plan just answered, so an older "ran out" mark on the ring goes (or stays on another model only, when
        # it was that model's refusal). Claude Code reports its meter only when the limit state changes.
        try:
            import plan_limits
            answered = t.api_model or (t.mcfg.get("claude_model") if t.prov == "anthropic-cli" else "")
            await asyncio.to_thread(plan_limits.lift_het, t.prov, str(answered or ""), t.wall0)
        except Exception as exc:  # noqa: BLE001 - a meter must never break a turn
            print(f"[plan limits] lift: {type(exc).__name__}: {exc}", file=sys.stderr)
    if t.limit.get("quota") and not t.ws.untouched():
        # Out of quota half-way (words written or tools run): the turn stops where it is and never reruns by itself
        # (a tool may have sent or posted something). A "Run again" card reruns the question on a route with quota
        # now, replacing this half answer.
        try:
            last = (await asyncio.to_thread(t.store.get_messages, t.sid) or [{}])[-1]
            half = (last.get("content") or "") if last.get("role") == "assistant" else ""
            item = limit_resume.REGISTRY.schedule(
                t.sid, 0,
                lambda attempt, _n=half: t.start_resumed(t.sid, t.message, t.brain, attempt, _n,
                                                          user_mid=t.user_mid, user_text=t.user_text),
                engine=host._NHA_SANG_ENGINE.get(t.prov, t.prov),
                attempt=int(t.resume_attempt or 0), auto_default=False, partial=True)
            await t.send({"type": "resume", "state": "off", **item.payload()})
        except Exception as exc:  # noqa: BLE001
            print(f"[limit resume] half answer: {type(exc).__name__}: {exc}", file=sys.stderr)
    await _turn_receipts(t)
    # Older history about to leave the window is summarized in the background (API engines only: a CLI keeps its
    # own context). A failure here never touches the turn; the next turn still trims as a fallback.
    if (not t.shortcut and t.kind == "api" and t.api_key
            and t.prov in ("openrouter", "openai", "anthropic-api", "gemini", "groq", "deepseek")):
        try:
            asyncio.create_task(fast_mode.normal(compaction.maybe_compact(
                t.store, t.sid, t.prov, t.api_key, t.api_model, host._api_stream)))
        except Exception as exc:
            print(f"[compact hook] {exc}", file=sys.stderr)


async def _turn_wrap_up(t):
    """Everything after the engine: token count, reroute, limit card, the assistant epilogue, saving."""
    # The turn's input tokens: for a plan engine the only sign of how big its own thread has grown, read by the next
    # turn to decide on a new thread. Written only when measured: a failed turn's 0 would look like a fresh thread.
    if t.tokens_in > 0:
        try:
            await asyncio.to_thread(t.store.set_last_input_tokens, t.sid, t.tokens_in)
        except Exception as exc:
            print(f"[last_input_tokens] {type(exc).__name__}: {exc}", file=sys.stderr)
    rerun = _turn_reroute(t)
    if rerun is not None:
        return rerun
    await t.ws.flush()
    await _turn_park_for_reset(t)
    reaction = []   # the emoji the assistant puts on the owner's message (NAOTA_REACT)
    if t.agent_chat:
        await _turn_agent_epilogue(t, reaction)
    if t.answer:
        await _turn_after_answer(t, reaction)
    elif reaction and t.agent_chat:
        # only the emoji, no words (a person may just react to a message): put it, nothing to save
        await _dm_agent_react(t.store, t.sid, t.brain, t.persona[1], t.user_mid, 0, reaction[0])
    return t.answer


async def _run_chat_turn(t):
    """One owner turn of the web chat, from the first snapshot to the saved answer. Returns the answer, "" when the
    turn could not run, or a _RerouteText when it must run again on the next route."""
    await _turn_take_snapshots(t)
    t.settings = cfgmod.read_settings()
    t.mcfg = t.settings.get("model", {})
    t.wall0 = time.time()   # a refusal older than this goes once the turn answers
    if not await _turn_pick_route(t):
        return ""
    # cwd = the BRAIN (except a Coding-page chat: its repo or worktree, see _cwd_luot_chat), as every other engine
    # and every workflow already did. A model writing "bai-viet/x.md" under the app folder lost it at the next
    # rebuild and its chat links pointed nowhere. Claude Code keeps transcripts per cwd, so each repo has its own
    # thread; a thread that misses after a cwd change is rebuilt from the session store (`resume_failed`).
    t.cli = claude_engine(system_prompt=SYSTEM_PROMPT, cwd=_cwd_luot_chat(t.row, t.brain), tag=t.tag)
    t.cli.session_id = t.row.get("cli_session_id") or None    # --resume this chat's own thread
    t.cli.owner_text = t.typed
    t.ws.can_hold = t.hops_left > 0      # hold a quota error back while another route may take over
    await t.send({"type": "status", "content": localefmt.chu("Naota đang suy nghĩ...", "Naota is thinking...")})
    if t.agent_chat:
        # T3 J (7.4): a new owner message in the private chat clears this assistant's "waiting for the owner"
        host._judge_dm_owner_message(t.brain, t.persona[1], t.sid)
    await _turn_run_engine(t)
    return await _turn_wrap_up(t)


def _chat_greeting(conn_tag):
    """The frame a chat page gets as soon as it connects.

    It carries the page's stop tag, the protocol features the server speaks, the turns running right
    now and the turns parked until a plan reopens, so a reloaded page can draw the "runs again by
    itself" card again."""
    running_now = _CHAT_RUNTIME.snapshot()
    parked = limit_resume.REGISTRY.snapshot()
    return {"type": "hello", "stop_tag": conn_tag, "capabilities": ["adaptive_voice_v1"],
            "running": running_now, "resumes": parked}


async def _chat_report_failure(send_client, payload, exc):
    """A frame from a chat page raised inside the receive loop.

    The traceback goes to the server log. The page always hears back, so it never hangs: a typed
    message gets its ack flagged rejected (the page does not resend it), and a message that never
    started a turn ends with the reason on screen."""
    import traceback

    where = str(payload.get("action") or "chat")[:30]
    print(f"[chat socket] action={where!r} failed: {type(exc).__name__}: {exc}\n"
          f"{traceback.format_exc()}", file=sys.stderr, flush=True)
    session = str(payload.get("session_id") or "")
    typed_id = str(payload.get("client_msg_id") or "").strip()[:64]
    if session and typed_id:
        ack = {"type": "chat_ack", "session_id": session, "client_msg_id": typed_id}
        ack.update(dup=False, rejected=True)
        await send_client(ack)
    started = bool(session and payload.get("message"))
    if not started or _CHAT_RUNTIME.get_job(session):
        return
    kind = type(exc).__name__
    reason = localefmt.chu(
        f"Máy chủ gặp lỗi khi nhận tin này ({kind}), Naota chưa chạy nó. Gửi lại sau ít phút, "
        "nếu vẫn lỗi thì báo nhà phát triển kèm nhật ký máy chủ.",
        f"The server hit an error taking this message ({kind}), Naota did not run it. Send it "
        "again in a few minutes, and report it with the server log if it keeps failing.")
    await send_client({"type": "error", "session_id": session, "content": reason})
    await send_client({"type": "turn_done", "session_id": session})
