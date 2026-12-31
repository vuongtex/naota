"""Storing a finished chat turn, the workflow chat turn, and what web chat turns read on main.py.

Here: `_persist_turn` (the one save path every channel shares: session store, title, Memory log,
self-learning queue), the error line of a turn that produced no answer, one turn of a
`workflow:<slug>` chat, and the log line of a mic message that skips the fast voice lane. The
web chat turn itself (frames, turn object, engine lanes) is in routes/web_chat.py.

This code, and routes/web_chat.py, still call a lot of main.py. They never keep a copy of a main.py
function: every call looks the name up on main.py when it runs, so a test that replaces
`main.<name>` reaches the code here as well. Two spellings do that:
- `host.<name>`: an attribute of main.py's namespace, read on each use;
- a bare name from `_BY_NAME`: tests read the TEXT of these files (`main_family_source`) and look
  for calls such as `_brain_root(t.brain)`, so those calls keep their main.py spelling. Each one is
  a `_MainName` stand-in that forwards the call (or the attribute) to main.py at that moment.
The three text constants main.py sets once at start-up are copied in `configure`.
main.py hands its namespace over with `configure` and imports back, under their old spelling, the
names it still uses."""
import asyncio
import sys
import time
from typing import NamedTuple

import channel_context
import chat_recall
import inbox_agent_chat
import memory_control
import private_keys
import sessions
import voice_turn_protocol
import workflow_chat


class _MainNamespace:
    """Attribute access on main.py's globals, looked up on every use."""

    def __init__(self):
        self.names = {}

    def __getattr__(self, attr):
        table = self.__dict__.get('names') or {}
        try:
            return table[attr]
        except KeyError:
            raise AttributeError(f'main.py has no {attr!r}') from None


host = _MainNamespace()


class _MainName:
    """Stands for the main.py global `name`: calling it, or reading an attribute of it, uses
    whatever main.py holds under that name right now."""

    __slots__ = ('name',)

    def __init__(self, name):
        self.name = name

    def __call__(self, *args, **kwargs):
        return getattr(host, self.name)(*args, **kwargs)

    def __getattr__(self, attr):
        return getattr(getattr(host, self.name), attr)

    def __repr__(self):
        return f'<main.{self.name}>'


# main.py names this file calls by their bare name (see the module docstring).
_BY_NAME = frozenset((
    '_agent_project_block',
    '_apply_antigravity_hub',
    '_apply_auto_agent_model',
    '_apply_codex_hub',
    '_apply_grok_hub',
    '_brain_memory_dir',
    '_brain_root',
    '_canh_bao_hua_suong',
    '_CHAT_RUNTIME',
    '_cli_chrome',
    '_cli_do_sau',
    '_cli_fast',
    '_cold_cache_rotate',
    '_cwd_luot_chat',
    '_dm_agent_react',
    '_dm_feedback_prompt',
    '_dm_lessons_prompt',
    '_gio_luot_noi_mach',
    '_khoi_coding',
    '_lang_turn_text',
    '_missing_file_links_note',
    '_ModelText',
    '_muc_quyen_luot_chat',
    '_nhan_nuoi_tien_trinh',
    '_plan_account_apply',
    '_project_block',
    '_project_brain_root',
    '_seed_chat_repos',
    '_session_block',
    '_session_reasoning',
    '_shrink_messages',
    '_subscription_limit_event',
    '_with_turn_context',
    'claude_engine',
    'push_to_chat',
))


def __getattr__(attr):
    """Module attribute hook (PEP 562). It serves the `from chat_turn import ...` just below, which
    binds every name of `_BY_NAME` to its stand-in; any other missing attribute is an error."""
    if attr in _BY_NAME:
        return _MainName(attr)
    raise AttributeError(f'module {__name__!r} has no attribute {attr!r}')


from chat_turn import (  # noqa: E402  (stand-ins made by __getattr__ above)
    _CHAT_RUNTIME,
    _brain_memory_dir,
    _session_block,
)

# Text constants main.py sets once at start-up and never rebinds; `configure` copies them.
EMPTY_ANSWER_NUDGE = ''
SYSTEM_PROMPT = None
WEB_CHAT_PREFIX = ''


class ChatTurnDeps(NamedTuple):
    namespace: dict  # globals() of main.py, read live


def configure(deps):
    """Point `host` at main.py's namespace (called once, where this code used to sit in main.py)
    and copy the start-up constants."""
    global EMPTY_ANSWER_NUDGE, SYSTEM_PROMPT, WEB_CHAT_PREFIX
    host.names = deps.namespace
    EMPTY_ANSWER_NUDGE = deps.namespace['EMPTY_ANSWER_NUDGE']
    SYSTEM_PROMPT = deps.namespace['SYSTEM_PROMPT']
    WEB_CHAT_PREFIX = deps.namespace['WEB_CHAT_PREFIX']


def _open_workflow_block(brain, slug):
    """(workflow name, "[QUY TRÌNH ĐANG MỞ...]" block) for an ANSWER turn in a workflow chat.

    The name and steps come from the workflow file. If it cannot be read (missing file, broken
    frontmatter) the block still names the slug and path: the brain can open the file itself, but
    without the block it would not know which workflow the person means. The name is returned too,
    so the "answering, not running" line reads the file only once."""
    path = host._workflows_dir(brain) / f"{slug}.md"
    title, steps = slug, []
    try:
        meta = host._read_md(path)[0] or {}
        title = str(meta.get("name") or slug)
        steps = list(meta.get("steps") or [])
    except Exception as exc:
        print(f"[open workflow block] {type(exc).__name__}: {exc}", file=sys.stderr)
    return title, workflow_chat.khoi_quy_trinh_dang_mo(title, slug, str(path), len(steps), steps)


def _workflow_reply_text(outcome: dict, runs_store, conv_sid, seconds: int) -> str:
    """The chat message that closes a workflow run: finished, waiting for approval, or failed."""
    state = outcome["trang_thai"]
    if state == "done":
        run_number = runs_store.dem_theo_phien(conv_sid) or 1
        return workflow_chat.tin_xong(run_number, outcome["so_buoc"], seconds, outcome["ket_qua"])
    if state == "waiting":
        pause = outcome["wait"] or {}
        return workflow_chat.tin_cho_duyet(str(pause.get("node") or ""), str(pause.get("prompt") or ""))
    failure = outcome["loi"] or {}
    return workflow_chat.tin_loi(failure.get("i"), failure.get("agent", ""), failure.get("content", ""))


async def _workflow_chat_turn(store, conv_sid, user_message, brain, slug, emit, resume=None) -> str:
    """One turn of a workflow:<slug> chat: run the workflow, stream its frames, store the reply.

    Returns the stored text. Registers no job and sends no turn_done (the websocket closure does),
    so tests can call it with a fake runner. `resume` = {"task_id", "node", "code"} when the person
    approved a waiting step. Both runners are read on main.py at call time, so tests can swap them."""
    import workflow_runs

    runs_store = workflow_runs.get_store()
    started = time.time()
    if not resume:
        latest = runs_store.gan_nhat(host._brain_key(brain), slug=slug, session_id=conv_sid, status="done", limit=1)
        previous_output = (runs_store.lay(latest[0]["id"]) or {}).get("output", "") if latest else ""
        # The session block is appended last and kept out of the stored `input`: the history column
        # shows the first 60 characters of it, which should be the person's request.
        workflow_input = workflow_chat.ghep_dau_vao(user_message, previous_output)
        events = host.execute_workflow(brain, slug, workflow_input + _session_block(conv_sid),
                                       session_id=conv_sid, source="web", input_luu=workflow_input)
    else:
        step = (resume["task_id"], resume["node"], resume["code"])
        events = host.execute_workflow_resume(brain, slug, *step, session_id=conv_sid, source="web")
    outcome = await workflow_chat.chay(events, emit)
    reply = _workflow_reply_text(outcome, runs_store, conv_sid, int(time.time() - started))
    await emit({"type": "stream", "content": reply})
    await _persist_turn(store, conv_sid, brain, user_message, reply, turn_started=started)
    return reply


# Storing one finished chat turn: the single path shared by every channel (dashboard, Telegram...).
async def _after_turn_side_jobs(store, conv_sid, brain, user_message, clean, answer_id, turn_started):
    """The follow-ups of a stored turn that must never break storing it."""
    # A memory written by the model this turn without a source gets one: this chat, today (spec 12.3).
    try:
        source = f"chat {time.strftime('%Y-%m-%d')} ({str(conv_sid)[:8]})"
        since = turn_started or time.time() - 1800
        memory_control.stamp_new_facts(_brain_memory_dir(brain), since=since, source=source)
    except Exception as exc:  # noqa: BLE001
        print(f"[memory stamp] {type(exc).__name__}: {exc}", file=sys.stderr)
    # Self-learning queue. `enqueue` only reads config and bumps a counter under a lock (a batch runs in
    # its own task), so it is awaited directly; a detached task would swallow its errors.
    try:
        await host.learn_feature.enqueue(brain, conv_sid, user_message, clean)
    except Exception as exc:
        print(f"[learn enqueue hook] {exc}", file=sys.stderr)
    # GitHub in chat (gate, push/PR/CI) runs in the background, so a test suite never delays the reply.
    try:
        import github_work

        follow_up = asyncio.create_task(github_work.after_turn(str(conv_sid), brain, user_message))
        host._PUSH_TASKS.add(follow_up)
        follow_up.add_done_callback(host._PUSH_TASKS.discard)
    except Exception as exc:  # noqa: BLE001
        print(f"[github after turn] {type(exc).__name__}: {exc}", file=sys.stderr)
    # Automatic learning records the turn now and judges it later, off the reply path.
    try:
        row = await asyncio.to_thread(store.get_session, conv_sid) or {}
        await asyncio.to_thread(
            host._auto_learner().observe_turn,
            host._brain_key(brain),
            conv_sid,
            row.get("channel") or "",
            user_message,
            clean,
            answer_id,
            turn_started,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[auto-learning observe] {type(exc).__name__}: {exc}", file=sys.stderr)


async def _persist_turn(store, conv_sid, brain, user_message, final_text,
                        turn_started: float = 0):
    """Store a finished turn: session store, title, Memory conversation log, self-learning queue.

    Control blocks (`<!-- NAOTA_ASK ... -->`) are stripped first: the dashboard draws buttons from the
    live WebSocket events, and the stored copy feeds self-learning, which should not learn markup.
    Every channel goes through here, so Telegram turns appear in /sessions, the log and learning too.

    Returns the stored answer's message id, or None when there is nothing to store (a failed or
    cancelled turn). Right after storing, a `turn_saved` frame {session_id, message_id, content_sha}
    goes to every tab so the bubble gets its `data-mid` (reaction buttons wait for it)."""
    final_text = private_keys.hide(final_text or "")
    clean = channel_context.strip_control_blocks(final_text)
    if not clean:
        return None
    answer_id = await asyncio.to_thread(store.append_message, conv_sid, "assistant", clean)
    if voice_turn_protocol.response_id.get():
        voice_turn_protocol.note_answer(store, answer_id, final_text)
    saved_frame = {
        "type": "turn_saved",
        "session_id": conv_sid,
        "message_id": int(answer_id),
        "content_sha": sessions.content_sha(clean),
    }
    try:
        await _CHAT_RUNTIME.publish(saved_frame)
    except Exception as exc:  # noqa: BLE001 - a display frame must not undo the save
        print(f"[turn_saved] {type(exc).__name__}: {exc}", file=sys.stderr)
    user_message = chat_recall.strip_block(user_message)
    await asyncio.to_thread(store.auto_title, conv_sid, user_message)
    # In a "Bàn với Agent" turn only the owner's own words count for the log and learning, not the
    # customer messages quoted in its block (inbox_agent_chat.owner_words).
    user_message = inbox_agent_chat.owner_words(user_message)
    host.log_conversation(brain, user_message, clean)
    await _after_turn_side_jobs(store, conv_sid, brain, user_message, clean, answer_id, turn_started)
    return answer_id


def _persist_limit_notice(store, conv_sid, user_message, notice):
    """Store the error line of a turn that produced no answer (a plan limit on the dashboard, or a
    Telegram/CLI turn whose core returned an error, see `_tg_answer`), so reopening the chat shows
    what happened instead of an unanswered question.

    Deliberately not `_persist_turn`: an error line does not belong in the Memory log or the learning
    queue. It only goes into the session store and names a new session; a rerun removes it again
    (`_start_resumed_turn`, pop_last_message)."""
    steps = ((store.append_message, (conv_sid, "assistant", notice)),
             (store.auto_title, (conv_sid, user_message)))
    try:
        for write, args in steps:
            write(*args)
    except Exception as exc:  # noqa: BLE001 - a lost notice must not break the turn that wrote it
        print(f"[limit notice] {type(exc).__name__}: {exc}", file=sys.stderr)


# Mic messages that skip the fast voice lane are logged ONCE per (mode, voice brain). Skipping it in
# "standard" mode is by design, so the chat shows nothing, but when someone reports "the mic goes
# straight to the main brain" the log tells which settings the server saw.
_FAST_LANE_SKIPS_LOGGED: set = set()


def _fast_lane_skip_reason(vconf, mode) -> str:
    """Why a mic message goes to the main brain, in the words of the server log."""
    if not vconf:
        return "không đọc được cài đặt giọng nói"
    if mode != "fast":
        return f"chế độ giọng nói = {mode or 'standard'!r}"
    return ("chế độ Làn nhanh nhưng chưa chọn bộ não giọng và không có bộ não nào sẵn trên gói "
            "(Antigravity, ChatGPT, Claude Code, Grok Build)")


def _fast_lane_skipped(vconf) -> bool:
    """True when this mic message does NOT take the fast lane (logging the first time per setting)."""
    voice = vconf or {}
    mode = str(voice.get("mode") or "")
    brain = str(voice.get("provider") or "")
    takes_lane = bool(vconf) and bool(brain) and mode == "fast"
    first_time = (mode, brain) not in _FAST_LANE_SKIPS_LOGGED
    if not takes_lane and first_time:
        _FAST_LANE_SKIPS_LOGGED.add((mode, brain))
        why = _fast_lane_skip_reason(vconf, mode)
        print(f"[voice lane] tin từ mic đi bộ não chính: {why}. "
              "Đăng nhập một gói ở trang Models để có làn nhanh.", file=sys.stderr)
    return not takes_lane
