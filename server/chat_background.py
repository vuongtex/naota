"""Background work seen from one chat, and the clean-up of an answer before it is shown.

Four jobs live here, all of them about what happens around a chat turn rather than inside it:

* the status strip of a chat window (GET /background): Kanban jobs, loops, reminders, voice-brain
  jobs and commands an engine left running, with the ones started from this chat marked `mine`;
* adopting the commands an engine leaves running when its turn ends (tien_trinh_nen), reporting
  when they stop and, when the earlier turn asked for it, starting a follow-up turn;
* the phone push for a finished dashboard answer, and the line of fact shown when an answer
  promised to report back but queued nothing;
* rewriting file links in an answer so the chat can open them, and listing the ones that lead
  nowhere.

The owner once had an agent working in the background with no sign of it in the chat, and a
rendered video that finished while nobody was told. Everything here exists so that work running
out of sight still shows up where the owner is looking.

main.py hands in what only it owns through `ChatBackgroundDeps` and imports the public helpers
back under their historical names. Every main name that tests replace is read through the deps
at call time, so a replacement made after import still takes effect here."""

import asyncio
import re
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, NamedTuple

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

import background_promise
import config as cfgmod
import channel_context
import lang as lang_mod
import localefmt
import notice_glue
import notice_text
import push_presence
import tien_trinh_nen
import turn_done_notice
import voice_brain
import webpush


class ChatBackgroundDeps(NamedTuple):
    """What main.py owns. Callables are lambdas there, so a test that replaces the main name is
    seen on the next call."""

    brain_root: Callable[[str], str]  # main._brain_root
    notify_owner: Callable[..., Any]  # main._notify_owner (async)
    get_store: Callable[[], Any]
    context_runtime: Callable[[], Any]  # the live _CONTEXT_RUNTIME object
    loop_feature: Callable[[], Any]
    tasks_feature: Callable[[], Any]
    reminders_feature: Callable[[], Any]
    live_sessions: Callable[[], Any]  # session hashes a push may still be shown to
    web_chat_prefix: str
    push_tasks: set  # main's set of push tasks in flight, shared with the inbox code


class _Wiring:
    deps: ChatBackgroundDeps = None


_wiring = _Wiring()
app = APIRouter()


def _deps() -> ChatBackgroundDeps:
    return _wiring.deps


def _attempt(read, fallback):
    """`read()`, or `fallback` when the store behind it is not readable right now."""
    try:
        return read()
    except Exception:
        return fallback


def _keep_alive(task) -> None:
    """Hold a strong reference to a fire-and-forget task until it is done."""
    pending = _deps().push_tasks
    pending.add(task)
    task.add_done_callback(pending.discard)


def _session_of(owner_chat: str) -> str:
    """The bare dashboard session id inside "web:<id>", "" for any other channel."""
    prefix = _deps().web_chat_prefix
    text = str(owner_chat or "")
    return text[len(prefix):] if text.startswith(prefix) else ""


def _log(label: str, exc: Exception, what: str = "") -> None:
    """One stderr line for a failure that must not spoil the turn around it."""
    print(f"[{label}] {what}{type(exc).__name__}: {exc}", file=sys.stderr)


# ---- The status strip -----------------------------------------------------------------------
# Its data comes from separate stores: Kanban jobs (sqlite), loops (.md files in the brain),
# reminders (reminders.json), the voice brain's own queue and the adopted commands. Each of them
# reports back through `_notify_owner`, so each of them belongs in the strip.

def _background_sources(brain: str, chat_id: str = "") -> dict:
    """What the stores of one brain hold right now, under the names background_promise takes."""
    deps = _deps()
    root = deps.brain_root(brain)
    loops, tasks = deps.loop_feature(), deps.tasks_feature()

    def loop_rows():
        states = loops.read_state(root)
        return [loops.loop_view(root, entry, states) for entry in loops.list_loops(root)]

    def loop_in_progress():
        running = loops._running
        return running[1] if running else ""

    kanban = _attempt(lambda: tasks.store.list_tasks(root), [])
    board = _attempt(lambda: tasks.store.board_mode(root), "off")
    loop_list = _attempt(loop_rows, [])
    due = _attempt(lambda: deps.reminders_feature().pending_views(root), [])
    current = _attempt(loop_in_progress, "")
    # Voice-brain jobs are filed under the bare session id, the strip asks with "web:<id>".
    voice_session = _session_of(chat_id)
    spoken = _attempt(lambda: voice_brain.pending_tasks(voice_session), []) if voice_session else []
    commands = _attempt(lambda: tien_trinh_nen.dang_chay(brain_root=root), [])
    return dict(tasks=kanban, loops=loop_list, running_loops=[current] if current else [],
                reminders=due, jobs=commands, voice=spoken, orchestration=board, chat_id=chat_id)


def background_view(brain: str, chat_id: str = "") -> dict:
    """Live background work of one brain, with the items of this chat marked."""
    return background_promise.background(
        **_background_sources(brain, chat_id), now=time.time(), pick=localefmt.chu)


def _reply_language(text: str) -> str:
    return lang_mod.detect(text)[0]


def _board_switch_hint() -> str:
    """Where the owner turns the board on, worded as the dashboard words it."""
    return localefmt.chu('vào trang Việc cần làm bật "AI tự vận hành"',
                         'go to the Tasks page and switch on "AI self-driving"')


@app.get("/background")
def background_active(brain: str = Query("brain"), chat_id: str = Query("")):
    """Live background work for the chat's status strip.

    `chat_id` is "web:<session id>" from the dashboard. Matching items come back with `mine`
    set, so the strip can speak about this conversation's work rather than lumping it together
    with everyone else's (the very blind spot this endpoint exists to remove)."""
    try:
        snapshot = background_view(brain, chat_id)
    except Exception as err:
        return JSONResponse({"ok": False, "error": f"{type(err).__name__}: {err}"}, status_code=500)
    return {"ok": True, **snapshot}


# ---- Commands an engine leaves running after its turn ---------------------------------------
# When the engine's process group outlives the turn, the engine left work running (a render it
# said it would send when done, say). Naota adopts it, reports when it ends and, when asked to,
# carries on with the next step.

# A follow-up of a web chat has to run like any other chat turn, but the turn builder is a
# closure inside the WebSocket handler. So each session's handler leaves a starter here on every
# turn; it keeps working after the socket closes. A restart empties the map, and then Naota only
# reports and suggests typing "làm tiếp".
WEB_FOLLOWUPS: dict = {}
# How deep the running chain of follow-ups is, per session, so the chain has a ceiling.
FOLLOWUP_DEPTH: dict = {}


def brain_file_link(brain_root: str, path: str) -> str:
    """Markdown link relative to the brain, which the chat opens; a backticked path otherwise."""
    try:
        resolved = Path(path).resolve()
        relative = resolved.relative_to(Path(brain_root).resolve()).as_posix()
    except Exception:
        return f"`{path}`"
    return f"[{resolved.name}]({relative})"


def _closing_line(adopted: list, may_continue: bool) -> str:
    planned = ""
    for entry in adopted:
        if entry.get("sau_khi_xong"):
            planned = entry["sau_khi_xong"]
            break
    if may_continue and planned:
        return f"Xong sẽ tự báo về đây rồi làm tiếp: {planned}"
    if may_continue and any(entry.get("noi_tiep") for entry in adopted):
        return "Xong sẽ tự báo về đây rồi làm nốt phần đã hẹn, không cần hỏi lại."
    return "Xong sẽ tự báo về đây, không cần hỏi lại."


async def adopt_leftover_jobs(tag: str, brain: str, owner_chat: str, final_text: str,
                              depth: int = 0, may_continue: bool = True) -> str:
    """When a turn ends, take over whatever its engine left running in the background.

    Gives the line for the chat, "" when the engine left nothing. Never raises: this runs after
    the answer and must not spoil the turn."""
    adopted: list = []
    try:
        # An engine that answers before it exits (Antigravity) is waited for, so its own
        # shutdown does not look like leftover work.
        await asyncio.to_thread(tien_trinh_nen.wait_engine_exit, tag)
        if tien_trinh_nen.co_nhom_song(tag):
            # MCP stdio helpers take a few hundred milliseconds to exit. Only turns that did
            # leave something behind pay for this grace period.
            await asyncio.sleep(2.0)
        promised = bool(background_promise.find_promise(final_text or ""))
        adopted = tien_trinh_nen.nhan_nuoi_theo_tag(
            tag, _deps().brain_root(brain), owner_chat, hua=promised, do_sau=depth)
    except Exception as err:  # noqa: BLE001
        _log("tien trinh nen", err, "nhận theo dõi lỗi: ")
    if not adopted:
        return ""
    closing = _closing_line(adopted, may_continue)
    # No personal pronoun: this line cannot know how the user and Naota address each other, and
    # a fixed "mình" would override the user's own choice.
    listing = "\n".join(f"- `{entry['mo_ta']}`" for entry in adopted)
    return f"Đang theo dõi việc chạy nền của lượt này:\n{listing}\n\n{closing}"


def _how_it_ended(outcome: str, took: str) -> tuple:
    """(status for the inbox card, opening sentence) of a finished background command. The
    opening repeats the card label (viec.job_done / viec.job_cancelled) so card and text agree."""
    if outcome == "huy":
        return "cancelled", f"Việc chạy nền đã được dừng (chạy được {took})."
    if outcome == "bo_theo_doi":
        return "timeout", (f"Việc chạy nền vẫn chưa xong sau {took}, Naota ngừng theo dõi để khỏi "
                           "treo mãi. Nó vẫn đang chạy trên máy.")
    return "done", f"Việc chạy nền xong rồi, mất {took}."


def _followup_prompt(what: str, took: str, new_files: list, instruction: str) -> str:
    rows = [f"{turn_done_notice.FOLLOWUP_HEAD} {what} (chạy {took})."]
    if new_files:
        rows.append("File mới: " + ", ".join(new_files))
    rows.append("Làm tiếp: " + (instruction or "hoàn tất phần việc đã hẹn với người dùng ở lượt trước, "
                                "tự kiểm tra kết quả rồi gửi kết quả cuối cùng vào khung chat này."))
    return "\n".join(rows)


async def on_job_finished(v: dict) -> None:
    """An adopted command has stopped: tell the right person (chat, inbox, push), then start
    the follow-up turn the earlier turn asked for or promised."""
    owner = str(v.get("chat_id") or "")
    root = str(v.get("brain_root") or "")
    clock = time.time()
    took = tien_trinh_nen.thoi_luong(float(v.get("ket_thuc") or clock) - float(v.get("bat_dau") or clock))
    what = str(v.get("mo_ta") or "tiến trình nền")
    new_files = list(v.get("file_moi") or [])
    status, opening = _how_it_ended(str(v.get("trang_thai") or "xong"), took)
    message = [opening, f"`{what}`"]
    if new_files:
        links = "\n".join("- " + brain_file_link(root, name) for name in new_files)
        message.append(f"File mới trong thư mục làm việc:\n{links}")
    session = _session_of(owner)
    depth = int(v.get("do_sau") or 0)
    instruction = str(v.get("sau_khi_xong") or "")
    asked_for_more = status == "done" and bool(v.get("noi_tiep"))
    start_followup = WEB_FOLLOWUPS.get(session) if session else None
    goes_on = (asked_for_more and start_followup is not None
               and depth < tien_trinh_nen.TRAN_NOI_TIEP)
    if goes_on:
        message.append("Sẽ làm tiếp phần còn lại ngay bây giờ.")
    elif asked_for_more:
        message.append(f"Nhắn \"làm tiếp\" để làm nốt: {instruction}" if instruction
                       else "Nhắn \"làm tiếp\" để làm nốt phần đã hẹn.")
    job_id = str(v.get("id") or "")
    card = {"kind": "job", "status": status, "title": what[:120], "id": job_id}
    try:
        await _deps().notify_owner(owner, "\n\n".join(message), kind="answer", label="Việc chạy nền",
                                   source="job", viec=card, brain=root, dedup=f"job:{job_id}:{status}")
    except Exception as err:  # noqa: BLE001
        _log("tien trinh nen", err, "báo lỗi: ")
    if goes_on:
        # Not awaited: the follow-up can wait ten minutes for the session to be free, and this
        # callback runs in the watcher shared by every background job.
        try:
            prompt = _followup_prompt(what, took, new_files, instruction)
            followup = asyncio.create_task(start_followup(prompt, depth + 1))
            _keep_alive(followup)
        except Exception as err:  # noqa: BLE001
            _log("tien trinh nen", err, "lượt nối tiếp lỗi: ")


# ---- Push for a finished dashboard answer ---------------------------------------------------

def _chat_push_title(conv_sid: str) -> str:
    """The chat's own (shortened) name as push title; "Naota" for a chat with no name."""
    try:
        session = _deps().get_store().get_session(conv_sid) or {}
        title = str(session.get("title") or "").strip()
    except Exception:  # noqa: BLE001
        title = ""
    return notice_text.short_name(title, 60) if title else "Naota"


def _from_muted_assistant(conv_sid: str) -> bool:
    """The chat of an assistant the owner silenced: its answers wait in the chat, no phone rings."""
    import improvement_loops

    try:
        session = _deps().get_store().get_session(conv_sid) or {}
        spoken_by_assistant = str(session.get("channel") or "").startswith("agent:")
        return spoken_by_assistant and bool(improvement_loops._partner_muted(session))
    except Exception:  # noqa: BLE001 - unknown means not silenced
        return False


def _push_allowed(conv_sid: str) -> bool:
    """The bell's filter (group "answer": the owner's mode, or Naota Core's mute after ignored
    answers), then nobody reading the chat, no ring in the last 10 minutes, budget left."""
    ruling = notice_glue.judge("chat answer", record=False, group="answer", level="important")
    if ruling["verdict"] != "loud" or push_presence.watching(conv_sid):
        return False
    if _from_muted_assistant(conv_sid):
        return False
    return not notice_glue.phone.refusal(ruling["level"], "answer", conv_sid)


def push_chat_answer(conv_sid: str, final_text: str) -> bool:
    """Push "Naota has answered" for one dashboard chat, with no bell entry.

    Used by short turns under "notify every answer" and by chat answers whose bell entry is
    hidden. The phone stays quiet while a visible tab shows that chat (sw.js asks the tab).
    True when a push was scheduled; never raises."""
    try:
        return bool(conv_sid and webpush.so_sub() and _send_answer_push(conv_sid, str(final_text or "")))
    except Exception as err:  # noqa: BLE001
        _log("turn push", err)
    return False


def _send_answer_push(conv_sid: str, answer: str) -> bool:
    line = turn_done_notice.push_line(channel_context.strip_control_blocks(answer))
    settings = cfgmod.read_settings() if line else {}
    if not (line and _push_allowed(conv_sid)):
        return False
    heading = _chat_push_title(conv_sid)
    if (settings.get("push") or {}).get("preview") == "hidden":
        heading, line = "Naota", localefmt.chu("Naota đã trả lời xong.", "Naota has answered.")
    rung = notice_glue.phone.ring("", heading, kind="answer", sid=conv_sid)
    if not rung.ok:
        return False  # another turn of this chat, or the day's last buzz, came first
    # Fire and forget: a dead subscription can take 15 s and the turn is over. The tag lets a
    # newer answer replace the older notice of the same chat.
    sending = webpush.gui_het(heading, line, "/?mo_phien=" + conv_sid,
                              tag=f"naota-turn-{conv_sid[:24]}", phien_hop_le=_deps().live_sessions(),
                              quiet_if_visible=True, session_id=conv_sid, nid=rung.nid)
    _keep_alive(asyncio.create_task(sending))
    return True


async def unbacked_promise_note(brain: str, chat_id: str, final_text: str,
                                runtime_trace=None) -> str:
    """The line of fact for an answer that promised to report back while nothing was queued.

    "" when no warning is due. The caller decides where it goes (its own bubble on the
    dashboard, appended on Telegram); the model's answer itself is never blocked or edited."""
    promise = background_promise.find_promise(final_text or "", detect=_reply_language)
    if not promise:
        return ""
    try:
        sources = _background_sources(brain, chat_id)
    except Exception:
        return ""  # không đọc được kho việc: no warning beats a wrong one
    # Asked of everything the stores hold, not of the few items the strip has room for.
    if background_promise.has_backing(**sources):
        return ""
    board = sources["orchestration"] or ""
    waiting = background_promise.background(**sources, now=time.time())["count"]
    event = {"pattern": promise.pattern, "orchestration": board, "background_count": waiting}
    _attempt(lambda: _deps().context_runtime().record_runtime_event(runtime_trace, "promise.unbacked", event),
             None)
    # The same mark the other lines of fact open with (a dead file link, an empty memory claim).
    return "⚠ " + background_promise.honest_line(board, localefmt.chu, _board_switch_hint())


# ---- File links in an answer ----------------------------------------------------------------
# Reported: a link to a file created in chat opened nothing, a "written" file was not in the folder,
# a count of drafts moved between 3 and 5. One cause: Claude Code ran with the project root as
# cwd (/app in Docker, rebuilt with each container) instead of the brain. The chat cwd is fixed
# where the engine is built; this is the net for links the model still writes as machine paths
# (which the chat cannot open) or to files that are not there. Only the spelling of a link changes, never the words around it. Nothing is invented: a link
# with no file behind it is named on a line of its own instead of being left silently dead.
_LINK_SKIP = ("#", "mailto:", "data:", "tel:", "blob:", "/files/raw", "/files/download")
# The IDE line suffix CLI engines put on file links: `agents/x.md#L66-L75` is the file
# `agents/x.md`, and checking it with the suffix on called a real file missing. Matched in any
# case: `#L66`, `#L66-L75`, `#L66-75`, a column `#L66C3`. A heading anchor (`#lien-he`) is not.
LINE_SUFFIX_RE = re.compile(r"#L\d+(?:C\d+)?(?:-L?\d+(?:C\d+)?)?$", re.I)
_TICKED = re.compile(r"`([^`\n]+)`")
# Antigravity's harness asks for GitHub-style links with file://, so these keep coming:
# file:///brains/Brain%20Default/wiki/x.md, file://localhost/..., file:/C:/... The scheme goes
# and what is left is an ordinary absolute path.
_URI_SCHEME = re.compile(r"^file:(?://[^/\\]*)?(?=[/\\])", re.I)
_ESCAPE = re.compile(r"%[0-9a-fA-F]{2}")
_DRIVE_START = re.compile(r"^[A-Za-z]:[\\/]")
# `/C:/Users/x` or `\C:\x` is a Windows path written URL style; no pathlib reads that as drive C.
_SLASH_BEFORE_DRIVE = re.compile(r"^[/\\](?=[A-Za-z]:[/\\])")
# Bare paths in prose. Drive paths go first, and the POSIX pattern refuses "/" after ":" so it
# cannot cut `/Users/...` out of `C:/Users/...` and splice a link into the middle of it.
_PROSE_SLASHED_DRIVE = re.compile(r"(?<![`\[(/\\\w:])[/\\]([A-Za-z]:[\\/][^\s`\"'()\[\]<>|*?:]+)")
_PROSE_DRIVE = re.compile(r"(?<![`\[(/\\\w])([A-Za-z]:[\\/][^\s`\"'()\[\]<>|*?:]+)")
_PROSE_POSIX = re.compile(r"(?<![`\[(/\w:])(/[^\s`\"'()\[\]<>|*?:]+)")
_PROSE_FILE_URI = re.compile(r"(?<![`\[(<\w])file:(?://[^/\s]*)?/[^\s`\"'<>()\[\]]+", re.I)
_TRAILING_PUNCT = ".,;:!?…"


def drop_slash_before_drive(t: str) -> str:
    """`/C:/x` becomes `C:/x`; any other text comes back as it is."""
    return _SLASH_BEFORE_DRIVE.sub("", t, count=1)


def _unescape(path: str) -> str:
    """Undo %xx escapes when there are some; keep the text if decoding fails."""
    if _ESCAPE.search(path) is None:
        return path
    return _attempt(lambda: urllib.parse.unquote(path), path)


def _absolute(path: str) -> bool:
    return path.startswith(("/", "~")) or _DRIVE_START.match(path) is not None


def _posix(path) -> str:
    return str(path).replace("\\", "/")


def _without_dot_slash(path: str) -> str:
    return re.sub(r"^(\./)+", "", _posix(path)).lstrip("/")


def strip_file_uri(t: str):
    """`file:///a/b` gives `/a/b`, percent-decoded, with `/C:/x` read as `C:/x`. None when the
    text is not a file URI at all."""
    text = str(t or "").strip()
    if not _URI_SCHEME.match(text):
        return None
    rest = _URI_SCHEME.sub("", text, count=1)
    rest = _posix(_attempt(lambda: urllib.parse.unquote(rest), rest))
    return rest[1:] if re.match(r"^/[A-Za-z]:/", rest) else rest


def _resolved_root(brain_root: str):
    return _attempt(lambda: Path(brain_root).resolve(), None)


def files_written_in_turn(brain_root: str, ung_vien, t0: float) -> list:
    """Keep the paths from a turn's tool calls that are real files inside the brain changed
    during the turn (mtime from t0, 2 s of slack). Relative paths start at the brain root, the
    turn's cwd."""
    root = _resolved_root(brain_root)
    since = float(t0) - 2
    kept: list = []

    def fresh(item):
        given = Path(_posix(item))
        where = (given if given.is_absolute() else root / given).resolve()
        where.relative_to(root)  # ValueError outside the brain: skipped
        return where if where.is_file() and where.stat().st_mtime >= since else None

    for item in (ung_vien or []) if root is not None else []:
        found = _attempt(lambda: fresh(item), None)
        if found is not None and found not in kept:
            kept.append(found)
    return [str(path) for path in kept]


def _inside(root: Path, path: str):
    """`path` relative to the brain root, or None when it lies outside (or cannot resolve)."""
    return _attempt(lambda: Path(path).expanduser().resolve().relative_to(root).as_posix(), None)


def _match_by_name(root: Path, wanted: str, files_written):
    """The brain-relative path of the first file written this turn whose name is `wanted`."""
    def relative_if_named(written):
        candidate = Path(str(written)).resolve()
        return candidate.relative_to(root).as_posix() if candidate.name.lower() == wanted else None

    hit = None
    for written in files_written or []:
        hit = _attempt(lambda: relative_if_named(written), None)
        if hit is not None:
            break
    return hit


def better_link_target(brain_root: str, raw: str, files_written=None):
    """How one link target should be spelled, or None to leave it as written.

    - An absolute path inside the brain (POSIX or Windows, %20 and all) becomes relative to the
      brain root.
    - Absolute paths outside the brain, URLs, anchors and /files/raw links are left alone.
    - A relative path with no file behind it, whose file name is that of a file written during
      the turn, is pointed at that file (models get the folder wrong and the name right).
    """
    as_written = str(raw).strip()
    target = str(raw or "").strip().strip("<>").strip()
    from_uri = strip_file_uri(target)
    if from_uri is not None:
        target = from_uri
    elif not target or "://" in target or target.lower().startswith(_LINK_SKIP):
        return None
    target = drop_slash_before_drive(_unescape(target))
    root = _resolved_root(brain_root)
    if root is None:
        return None
    if _absolute(target):
        relative = _inside(root, _posix(target))
        if relative is None:
            # Outside the brain: leave it, the chat cannot open it anyway. `file:///wiki/x.md`
            # is the exception, a brain path dressed up as a URI.
            relative = target.lstrip("/") if from_uri is not None else ""
            if not relative or not (root / relative).exists():
                return None
        return relative if relative != as_written else None
    relative = _without_dot_slash(target)
    if not relative or (root / relative).exists():
        escaped = _ESCAPE.search(str(raw)) is not None
        return relative if escaped and relative != as_written else None
    return _match_by_name(root, relative.rsplit("/", 1)[-1].lower(), files_written)


def normalize_file_links(brain_root: str, text: str, files_written=None) -> str:
    """Rewrite markdown links and images, backticked paths and bare absolute paths of an
    answer into the brain-relative spelling the chat opens. Text with nothing to fix comes back
    unchanged."""
    root = _resolved_root(brain_root) if text and brain_root else None
    if root is None:
        return text

    def rewrite(target):
        return better_link_target(brain_root, target, files_written)

    def in_brain(path: str):
        relative = _attempt(lambda: Path(path).resolve().relative_to(root).as_posix(), None)
        return relative if relative is not None and (root / relative).exists() else None

    def on_markdown(m):
        fixed = rewrite(channel_context._md_link_target(m))
        return m.group(0) if fixed is None else f"{m.group(1)}[{m.group(2)}]({fixed})"

    def on_ticked(m):
        inner = m.group(1).strip()
        # Backticks also hold commands and tool names: only what looks like an absolute path.
        pathlike = inner.startswith("/") or _DRIVE_START.match(inner) or strip_file_uri(inner) is not None
        fixed = rewrite(inner) if pathlike else None
        return f"`{fixed}`" if fixed else m.group(0)

    def bare(m, keep_lead: bool, as_posix: bool):
        # A bare absolute path that really lies in the brain becomes a backticked relative path,
        # which the chat turns into a link. `/C:/...` also loses its stray leading slash.
        whole = m.group(1)
        path = whole.rstrip(_TRAILING_PUNCT)
        relative = in_brain(_posix(path) if as_posix else path)
        if relative is None:
            return m.group(0)
        lead = m.group(0)[: m.start(1) - m.start(0)] if keep_lead else ""
        return f"{lead}`{relative}`{whole[len(path):]}"

    def on_uri(m):
        fixed = rewrite(m.group(0))
        usable = fixed and "://" not in fixed and (root / fixed).exists()
        return f"`{fixed}`" if usable else m.group(0)

    out = channel_context._MD_LINK_RE.sub(on_markdown, text)
    out = _TICKED.sub(on_ticked, out)
    out = _PROSE_SLASHED_DRIVE.sub(lambda m: bare(m, False, True), out)
    out = _PROSE_DRIVE.sub(lambda m: bare(m, True, False), out)
    out = _PROSE_POSIX.sub(lambda m: bare(m, True, False), out)
    return _PROSE_FILE_URI.sub(on_uri, out)


def _looks_like_file(path: str) -> bool:
    """Has a folder or an extension. `[Models](models)` or `[see](part-2)` is a word, and calling
    it a missing file would be a false alarm."""
    return "/" in path or "\\" in path or re.search(r"\.[A-Za-z0-9]{1,6}$", path) is not None


def _exists_from(root: Path, path: str) -> bool:
    def probe():
        where = Path(_posix(path)).expanduser() if _absolute(path) else root / _without_dot_slash(path)
        return where.resolve().exists()

    return _attempt(probe, False)


def missing_file_links(brain_root: str, text: str) -> list:
    """Link and image targets of an answer that lead to no file, at most 5. URLs, anchors and
    /files/raw links are skipped; relative targets start at the brain root.

    An absolute path outside the brain that exists is not missing: an engine reviewing a project
    on the machine links its real files (Antigravity writes file:/// links), and flagging them
    read as if Naota had made the paths up. `better_link_target` leaves those links alone too."""
    root = _resolved_root(brain_root) if text and brain_root else None
    absent: list = []
    for found in channel_context.markdown_targets(text) if root is not None else []:
        target = _checkable_target(str(found.get("raw") or "").strip().strip("<>"))
        if target is None or target in absent:
            continue
        file_part = LINE_SUFFIX_RE.sub("", target)
        if not _exists_from(root, drop_slash_before_drive(_unescape(file_part))):
            absent.append(target)
            if len(absent) == 5:
                break
    return absent


def _checkable_target(raw: str):
    """A link target worth checking on disk (file URIs unwrapped), None for URLs, anchors,
    /files/raw links and words that only look like links."""
    unwrapped = strip_file_uri(raw)
    if unwrapped is None and (not raw or "://" in raw or raw.lower().startswith(_LINK_SKIP)):
        return None
    target = raw if unwrapped is None else unwrapped
    return target if _looks_like_file(LINE_SUFFIX_RE.sub("", target)) else None


def missing_file_links_note(missing: list) -> str:
    """A plain statement that the answer links to files that are not there: which ones and where
    to look, with no blame and no guessed cause, in the reader's language."""
    named = ", ".join(f"`{name}`" for name in missing[:5])
    vi = (f"⚠ Câu trả lời có dẫn link tới file không tìm thấy: {named}. Có thể file được ghi ở "
          "chỗ khác hoặc chưa được ghi thật. Kiểm tra ở trang Tệp tin trước khi tin vào link đó.")
    en = (f"⚠ The answer links to files that were not found: {named}. They may have been saved "
          "somewhere else, or not saved at all. Check the Files page before relying on those links.")
    return localefmt.chu(vi, en)


def register(server, deps: ChatBackgroundDeps) -> None:
    """Keep the deps and mount GET /background on the app."""
    _wiring.deps = deps
    server.include_router(app)
