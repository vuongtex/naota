"""The pieces around a Naota chat turn's system prompt: a project's assistants, teams and files,
an assistant's own documents, the per-turn header and skill hints, the language of background
work, the prompt breakdown and the conversation log.

The prompt itself (`build_system_prompt`, `_project_block`, `_session_block`, `_naota_core_block`,
`_liet_ke_tai_lieu`) stays in main.py, where the qualified trial checks it. Many other pieces this
needs live there too (brain folders, studio files, teams, the skill router) and tests swap several
of them (`_brain_memory_dir`, `get_store`...). So every such name is read from main.py's namespace
through `host` at the moment it is used, never kept. main.py hands its namespace over with `bind`
and imports these functions back under their old names."""
import contextlib
import filecmp
import os
import re
import shutil
import sys
from pathlib import Path

from fastapi.responses import JSONResponse

import agent_assets                # an assistant's attached documents (its frontmatter)
import channel_context             # the per-channel block (dashboard here)
import config as cfgmod            # settings: the locale block
import context_compiler            # the clock lines shared with the token-saving path
import lang as lang_mod            # the reply language of a turn
import lang_registry               # language codes and names
import localefmt                   # chu(): Vietnamese or English per device; the local clock
import main_attachment_rendering   # pure templates for attached documents
import memory_control              # the profile, the learning switch
import project_context             # what Naota learnt about a project
import share_render                # what the person really typed
import skill_finder                # skills that fit this turn, by their whole text
import skill_router                # the brain's skills
import system_sync                 # system skills and the .claude/skills mirror
import usage_store                 # today's token counts
from secret_redact import redact_secrets   # the one redaction rule, shared with the API terminal


class _MainNamespace:
    """main.py's globals as attributes, looked up on each access."""

    def __init__(self):
        self.names = {}

    def __getattr__(self, attr):
        known = self.__dict__.get("names") or {}
        if attr not in known:
            raise AttributeError(f"main.py has no {attr!r}")
        return known[attr]


host = _MainNamespace()


def bind(namespace: dict) -> None:
    """Take main.py's globals(); every later lookup sees what is there at that moment."""
    host.names = namespace


def _skill_router_block(brain, root, skills):
    return host._skill_router_block(brain, root, skills)


def _log(line: str) -> None:
    print(line, file=sys.stderr)


def _or(fallback, func, *args, **kwargs):
    """func(*args, **kwargs), or `fallback` when it raises: for the optional parts of a prompt."""
    try:
        return func(*args, **kwargs)
    except Exception:  # noqa: BLE001 - an optional block never fails the turn
        return fallback


# ---- Documents of a project, a chat or an assistant ----
# A project changes how Naota behaves instead of being a label on a list, because this text goes
# into EVERY turn in it, like CLAUDE.md and MEMORY.md. The caps are therefore a cost paid on each
# turn and stay hard.
PROJECT_FILES_LIET_KE = 15      # files and links named in the prompt
PROJECT_GHIM_FILE_MAX = 2000    # characters of ONE pinned file
PROJECT_GHIM_TONG_MAX = 6000    # characters of ALL pinned files of a project together
# Extensions read as text. xlsx, images, pdf and zip in a prompt are noise that costs tokens and
# makes the model guess.
PROJECT_GHIM_DUOI = {
    ".md", ".txt", ".log",                                  # prose and logs
    ".csv", ".json", ".yaml", ".yml", ".toml", ".ini",      # data and settings
    ".py", ".js", ".ts", ".html", ".css", ".sql", ".sh",    # code
}


def project_has_rules(project_id: str) -> bool:
    """Whether `project_id` names a project that has instructions.

    Such a turn must not take the fast path: its capsule has no project block, so a rule like
    "start every answer with label X" would hold on one turn and not on the next."""
    def rules():
        found = host.get_store().get_project(project_id) or {}
        return bool((found.get("instructions") or "").strip())

    # A store error means "no known rules", not a failed turn.
    return bool(project_id) and _or(False, rules)


def _project_learned_block(project_id: str) -> str:
    """What Naota learnt about the chat's project (notes, and what each attached document holds)
    with the short invitation to keep learning; "" outside a project.

    Kept out of `build_system_prompt` on purpose: the qualified native trial rebuilds that output
    from its own pinned readers (improvement_trial_dashboard.py), which know nothing about the two
    tables behind this block. Callers add it next to `_khoi_coding`, like the GitHub block. The
    invitation follows the brain's "remember new things" switch; off means nothing new is learnt."""
    if not project_id:
        return ""
    try:
        project = host.get_store().get_project_full(project_id)
        if not project:
            return ""
        memory = host._brain_memory_dir(project.get("brain") or "brain")
        learning = memory_control.learning_enabled(memory)
        return project_context.render_learned_block(project, learning=learning)
    except Exception as exc:  # noqa: BLE001 - learnt context is a bonus, never a failed turn
        _log(f"[project learned] {type(exc).__name__}: {exc}")
        return ""


def same_project_brain(brain, root: str) -> bool:
    """Whether a stored brain name means the brain at `root` (project_match). A brain whose
    folder is gone belongs to nobody."""
    resolved = _or(None, project_brain_root, str(brain or "brain"))
    return resolved is not None and resolved == root


def project_brain_root(brain: str) -> str:
    """The resolved root of the brain a project or a tool call names, for deciding ownership.

    Raises once the folder is gone. `_brain_root` would fall back to the default brain, which is
    fine for reading a file but wrong for ownership: a deleted brain's project would pass as the
    default brain's."""
    folder = (brain or "").strip()
    if folder not in ("", "brain") and not os.path.isdir(folder):
        raise ValueError("brain folder is gone")
    return str(Path(host._brain_root(folder)).resolve())


def _only_match(items, wanted: str):
    """The single item whose `name` equals `wanted` ignoring case, or None for zero or several."""
    target = wanted.lower()
    hits = [item for item in items if str(item.get("name") or "").strip().lower() == target]
    return hits.pop() if len(hits) == 1 else None


def project_agent_find(root: str, ref: str):
    """(slug, name) of the brain's assistant called `ref` by slug or by shown name, else None."""
    wanted = (ref or "").strip()
    if not wanted:
        return None
    md = host._agent_md_path(root, wanted)
    if md is not None:
        front = host._read_md(md)[0] or {}
        return md.stem, front.get("name") or md.stem
    agent = _only_match(host.agents_index(root, kem_prompt=False), wanted)
    return None if agent is None else (agent["slug"], agent.get("name") or agent["slug"])


def project_agent_docs(root: str, slug: str) -> dict:
    md = host._agent_md_path(root, slug)
    return {"files": [], "links": []} if md is None else agent_assets.doc(host._read_md(md)[0])


def project_agent_edit(root: str, slug: str, change):
    """Run `change(meta) -> (new meta, result)` on an assistant's file under the agent write lock.
    The file is written again only when a new meta object came back. A ValueError raised by
    `change` (a full list, say) goes to the caller."""
    with host._AGENT_META_LOCK:
        md = host._agent_md_path(root, slug)
        if md is None:
            raise ValueError("trợ lý không còn trong brain")
        meta, body = host._read_md(md)
        updated, result = change(meta)
        if updated is not meta:
            host._write_md(md, updated, body)
    return result


def _project_team_find(root: str, ref: str):
    """The brain's team named `ref`, by id or by name in any case, or None."""
    wanted = (ref or "").strip()
    if not wanted or not host._TEAM_API.exists():
        return None
    owner = host._brain_key(root)
    store = host._TEAM_API.teams()
    exact = store.get(wanted)
    if exact and exact.get("brain_id") == owner:
        return exact
    return _only_match(store.list_teams(owner, limit=200), wanted)


def _is_staged(path: Path) -> bool:
    """Whether `path` sits in the chat's staging folder (a file just dropped into the chat box)."""
    return Path(host.STAGING).resolve() in path.resolve().parents


def _outside_brain(vi: str, en: str) -> ValueError:
    return ValueError(localefmt.chu(vi, en))


def project_team_attach(team, raw: str) -> list:
    """Attach a file or folder to a team the way the team's own panel does (`_team_attach`): a file
    dropped into a chat is copied into the team folder, a brain file stays where it is.
    ValueError for anything outside the brain."""
    given = (raw or "").strip().replace("\\", "/")
    if not given:
        return []
    team_brain = team.get("brain_id") or "brain"
    asked = Path(given)
    if asked.is_absolute() and _is_staged(asked):
        picked = asked.resolve()
    else:
        picked = asked.resolve() if asked.is_absolute() else host._safe_serve_path(team_brain, given)
        if Path(host._brain_root(team_brain)).resolve() not in picked.parents:
            raise _outside_brain("Chỉ gắn được file hay thư mục nằm trong brain của nhóm",
                                 "Only a file or folder inside the team's brain can be attached")
    if picked.exists():
        return host._team_attach(team, [{"path": str(picked), "name": picked.name}])
    return []


def _keep_dropped_file(brain: str, dropped: Path) -> Path:
    """Copy a file out of the chat staging folder into the brain's sources folder (where the
    drawer's own upload lands) and return the copy. Asking again for the same file (a retry, a second turn) reuses the
    identical copy instead of piling up name_1, name_2."""
    root = host._brain_root(brain)
    folder = Path(host._resolve_subfolder(root, *host._THU_MUC_LOGIC["sources"]))
    clean = host._sanitize_filename(dropped.name)
    existing = folder / clean
    if existing.is_file() and filecmp.cmp(str(dropped), str(existing), shallow=False):
        return existing
    copy = Path(host._unique_path(str(folder), clean))
    shutil.copy2(str(dropped), str(copy))
    return copy


def project_attach_target(brain: str, raw: str):
    """(stored path, name, is_dir) for a path the MODEL gave `naota_project op=add_file`; None
    when nothing is there, ValueError outside the allowed area.

    A path comes in one of three forms: relative to the browse ceiling (what the drawer stores),
    relative to the brain root (what the model reads in chat), or absolute for a file the owner
    just dropped into the chat box. The staging folder is swept after a few days, so a dropped
    file is COPIED into the brain's sources first. Everything is stored relative to the ceiling.

    Stricter than the drawer on purpose: there the OWNER may attach anything under the ceiling (a
    whole drive on localhost), here the model acts on what it just read, so only files of the
    project's own brain are taken."""
    given = (raw or "").strip().replace("\\", "/")
    if not given:
        return None
    ceiling = host._files_root(brain)
    asked = Path(given)
    if not asked.is_absolute():
        resolved = host._safe_serve_path(brain, given)
        if not resolved.exists():
            return None
    elif not _is_staged(asked):
        resolved = asked.resolve()
    elif asked.resolve().is_file():
        resolved = _keep_dropped_file(brain, asked.resolve()).resolve()
    else:
        return None
    in_brain = Path(host._brain_root(brain)).resolve() in resolved.parents
    in_reach = resolved == ceiling or ceiling in resolved.parents
    if not (in_brain and in_reach):
        raise _outside_brain("Chỉ gắn được file hay thư mục nằm trong brain của project",
                             "Only a file or folder inside the project's brain can be attached")
    return host._asset_target(brain, host._files_rel(ceiling, resolved))


def _clip_text(text: str):
    return main_attachment_rendering.PreparedAttachmentText(text[:PROJECT_GHIM_FILE_MAX], len(text))


def pinned_text(brain: str, item: dict):
    """What a listed row brings along: a pinned folder's tree, a pinned text file's head, or None."""
    rel = item.get("path") or ""
    if not item.get("pinned"):
        return None
    if rel.endswith("/"):
        return _folder_tree_text(brain, rel)
    if os.path.splitext(rel)[1].lower() not in PROJECT_GHIM_DUOI:
        return None
    # Reading still goes through the serving ceiling.
    text = _or(None, lambda: host._safe_serve_path(brain, rel).read_text(encoding="utf-8",
                                                                          errors="replace"))
    return None if text is None else _clip_text(text)


def _folder_tree_text(brain: str, path: str):
    """What a PINNED folder puts in the prompt (2026-11-12): a short tree of what it holds, so the
    model knows the files without listing the folder first. None when the folder is gone (the row
    then says it cannot be read). Same tree as a team's working folder (team_docs.tree: two
    levels, capped)."""
    import team_docs

    gone = object()

    def entries():
        folder = host._safe_serve_path(brain, path)
        return team_docs.tree(str(folder)) if folder.is_dir() else gone

    # An unreadable folder becomes a row saying so, never a failed turn.
    listing = _or(gone, entries)
    if listing is gone:
        return None
    if listing:
        intro = "Thư mục này gồm (hai tầng đầu; mở file bên trong bằng tool đọc file khi cần):\n"
        return _clip_text(intro + "\n".join(listing))
    return _clip_text("(thư mục đang trống)")


def asset_missing():
    text = localefmt.chu("Không tìm thấy file hay thư mục này trong brain",
                         "No such file or folder in this brain")
    return JSONResponse({"error": text}, status_code=404)


_OWN_DOCS_HEAD = (
    "\n# === TÀI LIỆU & LINK CỦA BẠN (your documents and links) ===\n"
    "The owner attached these for this role, so you count as KNOWING WHERE they are. Still a "
    "LIST, not the content: open a file with a file-reading tool when needed; do not guess its "
    "content from its name. A link opens only if this turn has a web-browsing tool.\n")
_OWN_PINNED_HEAD = ("\n# === NỘI DUNG FILE ĐÃ GHIM (pinned file content, preloaded: no need to "
                    "open it again) ===")


def _agent_assets_block(brain: str, meta: dict) -> str:
    """The documents and links attached to ONE assistant, added to that assistant's own prompt.

    Third of the family after `_project_block` and `_session_block`, with the same caps (all three
    go through main's `_liet_ke_tai_lieu`). It applies whenever this assistant
    works: its direct chat on the Partners page and every workflow step that calls it. It sits
    here rather than in build_system_prompt because an assistant has its own prompt and never sees
    the owner's CLAUDE.md."""
    attached = _or(None, agent_assets.doc, meta)
    if attached is None:
        return ""
    files, links = attached["files"], attached["links"]
    if not (files or links):
        return ""
    rows, pinned = host._liet_ke_tai_lieu(brain, files, links)
    out = []
    if rows:
        out.append(_OWN_DOCS_HEAD + "\n".join(rows) + "\n")
    if pinned:
        out.append(_OWN_PINNED_HEAD + "".join(pinned) + "\n")
    # 2026-11-13: a line per document on what it holds, so the right one is opened, not all.
    described, more = project_context.asset_lines(files, links)
    if described:
        out.append("\nWhich document holds what (open one when you need the detail):\n"
                   + "\n".join(described) + "\n")
        if more:
            out.append(f"({more} more descriptions: naota_project op=get)\n")
    return "".join(out)


# ---- The turn's own context: what changes on every message ----
# A stable prompt holds a pointer to the per-message header instead of the time itself; the
# wording is context_compiler's (#1329), guaranteeing the token-saving path writes the same line.
_STABLE_CLOCK_NOTE = context_compiler.STABLE_CLOCK_NOTE


def _cold_reason(cold, rotated=False, lost=False) -> str:
    """Why a chat turn started cold, as `engine.first_output` records it.

    The engine only knows there was nothing to resume ("new_thread"); main knows which case it
    was: the thread had vanished and the turn was retried ("thread_lost"), Naota rotated a long
    thread ("thread_rotated"), or the chat is new ("new_chat"). Any other engine reason
    (idle_expired, config_changed, evicted...) is passed on as it is."""
    told = "thread_lost" if lost else str(cold or "unknown")
    if told != "new_thread":
        return told
    return "thread_rotated" if rotated else "new_chat"


def _with_turn_context(cli, plan, prompt, sysprompt):
    """(prompt, system prompt) of a Claude Code turn, with the plan's per-turn context where the
    model will read it (#1329).

    That context (conversation state, recalled memory, the chosen skill) is new on every message.
    In the system prompt it made each new chat rewrite the whole cached block, so it now opens the
    FIRST message of a thread. A resumed thread keeps its first turn's system prompt anyway, so
    later turns never had it, and leaving it out stops the thread growing each turn. A prompt that
    is not text cannot carry it; then it joins that turn's system prompt as before."""
    extra = "" if getattr(cli, "session_id", None) else getattr(plan, "turn_context", "")
    if extra and isinstance(prompt, str):
        return f"{extra}\n\n{prompt}", sysprompt
    if extra:
        joined = f"{sysprompt}\n\n{extra}"
        cli.system_prompt = joined
        sysprompt = joined
    return prompt, sysprompt


def _lang_turn_text(message: str) -> str:
    """What the person typed, without the blocks Naota puts in front, for language detection.

    2026-11-15: the dashboard's context blocks are in Vietnamese
    ("[FILE ĐANG MỞ trong trình sửa của Naota: ...]", "[File đính kèm ...]",
    "[NGỮ CẢNH GIAO DIỆN: ...]"), and one Vietnamese letter there made `lang.detect` take an
    English message for Vietnamese, pulling the clock line, the skill list and the voice with it.
    If nothing is left after stripping, the message comes back whole, so a message that is only a
    block reads as before."""
    whole = str(message or "")

    def peel():
        text = whole
        for _round in range(4):
            inner = share_render.chu_nguoi_go(host.chat_recall.strip_block(text.lstrip()))
            if inner == text:
                break
            text = inner
        return text

    # Detection runs on the raw text when peeling fails.
    return _or(whole, peel) or whole


def _locale_settings() -> dict:
    return (cfgmod.read_settings() or {}).get("locale") or {}


def _background_lang_decision():
    """`lang.resolve_background`: background work follows the task's own language. Never raises;
    a broken setting counts as none.

    Since 2026-11-15 Settings pins only the interface language, and `ui_lang` only chooses the
    language of the clock line and the skill list."""
    settings = _or({}, _locale_settings)
    return lang_mod.resolve_background(ui_lang=settings.get("ui_lang") or "")


def migrate_reply_lang_to_profile() -> str:
    """Once only: move a reply language pinned in Settings into the person's profile. Returns the
    language code that moved, or "".

    The owner decided on 2026-11-15 that the language setting is for the interface alone; the
    "Naota replies in" picker went away and nothing reads `locale.reply_lang` for replies any more.
    Whoever pinned one still wants it, so it becomes a plain sentence in the profile the model
    reads on every turn ("Always reply to me in English"), where they would write it today. The
    setting goes back to "auto" (improvement trials read that key, so it stays, set to "auto")."""
    try:
        code = lang_registry.reply_code(_locale_settings().get("reply_lang") or "")
        if code:
            language = lang_registry.reply_info(code).english
            sentence = f"Always reply to me in {language}, whatever language I write in."
            profile = memory_control.read_profile()
            if sentence not in profile:
                memory_control.write_profile(f"{profile}\n{sentence}".strip())
            cfgmod.update_settings({"locale": {"reply_lang": "auto"}})
            _log(f"[reply_lang] moved the pinned reply language ({code}) into the profile")
        return code or ""
    except Exception as exc:  # noqa: BLE001 - never block startup on this
        _log(f"[reply_lang] migration skipped: {type(exc).__name__}: {exc}")
        return ""


def _background_system_prompt(brain: str = "brain") -> str:
    """The system prompt of work with no chat turn: Kanban tasks, reminders, loops, learning.

    Until 2026-11-15 these called `build_system_prompt(brain)` with no language, which meant
    Vietnamese, so an English or Japanese owner got every background report in Vietnamese. They
    now follow the task's own language."""
    return host.build_system_prompt(brain, lang=_background_lang_decision())


def usage_today_line(totals: dict, lang: str) -> str:
    """One bracketed line on today's token use; Vietnamese only for a Vietnamese turn."""
    got, sent, turns = totals.get("in", 0), totals.get("out", 0), totals.get("turns", 0)
    if lang_registry.chuan_hoa(lang) != "vi":
        return (f"[Usage today (measured by Naota, not the plan's limit): {got:,} tokens in + "
                f"{sent:,} tokens out over {turns} turns. Details in the 'Usage' panel.]")
    return (f"[Mức dùng hôm nay (Naota tự đo, không phải hạn mức gói): {got:,} token vào + "
            f"{sent:,} token ra qua {turns} lượt. Chi tiết ở panel 'Mức dùng'.]")


def _turn_facts_header(brain: str, session_id: str, lang: str = "",
                       first: bool = True) -> str:
    """Facts a stable system prompt leaves out, as short lines at the top of the user message.

    Every turn gets the send time and the dashboard chat id (`web:<id>`, which `chat_id` and
    `owner_chat` need). Only the first turn of a Claude Code thread also gets the latest workflow
    run and today's usage: a resumed thread keeps its first system prompt, so those were frozen
    there anyway, and this way they stay fresh without breaking the shared prompt cache. Never
    raises; a missing line must not break the turn.

    2026-11-15: the usage line is English unless the turn is Vietnamese, because it sits inside
    the person's message and Vietnamese there pulled English chats toward Vietnamese."""
    header = []
    # Each line is optional: whatever fails to build is simply left out.
    with contextlib.suppress(Exception):
        header.append(context_compiler.dong_ho_ngan(lang=lang))
    if session_id:
        header.append(f"[Phiên chat: web:{session_id}]")
    if first:
        with contextlib.suppress(Exception):
            latest = host._dong_lan_chay_gan_nhat(brain)
            if latest:
                header.append(f"[{latest}]")
        with contextlib.suppress(Exception):
            totals = usage_store.summary().get("today", {}).get("total", {})
            if totals.get("in") or totals.get("out"):
                header.append(usage_today_line(totals, lang))
    return "\n".join(header)


# Earlier user messages that help rank skills for a short follow-up, and how much of each.
SKILL_TURN_RECENT, SKILL_TURN_RECENT_CHARS = 2, 600


def _recent_user_messages(message: str, history) -> list:
    """Up to SKILL_TURN_RECENT earlier user messages, newest first and clipped, leaving out this
    turn's own message."""
    earlier = list(history or [])
    if earlier and str(earlier[-1].get("content") or "").strip() == message.strip():
        earlier = earlier[:-1]
    found = []
    for entry in reversed(earlier):
        if len(found) >= SKILL_TURN_RECENT:
            break
        said = entry.get("content")
        if entry.get("role") == "user" and isinstance(said, str) and said.strip():
            found.append(_lang_turn_text(said)[:SKILL_TURN_RECENT_CHARS])
    return found


def _routing_descriptions(root):
    """The owner's routing descriptions (improvement_routing), or None; never blocks a hint."""
    def described():
        import improvement_routing
        return improvement_routing.main_chat_descriptions(root) or None

    return _or(None, described)


def _skill_turn_head(brain: str, session_id: str, message, history=None, *,
                     exclude=(), overlays: bool = False) -> str:
    """Skills that may fit this owner turn, with their whole descriptions, to open the message the
    engine receives (skill_finder). "" for an empty message, when nothing fits well enough, or on
    any error.

    They go at the head of the MESSAGE, never into the system prompt: that one is cached (and on
    Claude Code and Codex stays on the thread from its first turn) while the hints change every
    turn. `history` is the chat's stored messages, ending with this turn's; earlier user messages
    help a short follow-up ("ok, làm tiếp đi"). `exclude` names a skill whose body the turn already
    carries (Phase 8). `overlays` applies the owner's routing descriptions, on API engines only,
    like the router."""
    try:
        if not (isinstance(message, str) and message.strip()):
            return ""
        typed = _lang_turn_text(message)
        recent = _recent_user_messages(message, history)
        root = host._brain_root(brain)
        descriptions = _routing_descriptions(root) if overlays else None
        sid = session_id or ""
        hits = skill_finder.suggest(root, typed, recent, sid, exclude=exclude,
                                    descriptions=descriptions)
        skill_finder.note_suggested(root, sid, [hit.slug for hit in hits], typed)
        return skill_finder.render_suggestions(hits)
    except Exception as exc:  # noqa: BLE001 - hints never break a chat turn
        _log(f"[skill_finder] turn head: {type(exc).__name__}: {exc}")
        return ""


def plan_loaded_skill(plan) -> tuple:
    """The skill a Phase 8 plan already loaded whole this turn, as an `exclude` tuple."""
    def loaded():
        used = plan is not None and getattr(plan, "action", "") == "use"
        if not used or not getattr(plan, "skill_applied", False):
            return ()
        status = (getattr(plan, "feature_status", None) or {}).get("skill") or {}
        selected = status.get("reason") == "selected" and status.get("slug")
        return (str(status["slug"]),) if selected else ()

    return _or((), loaded)


# ---- The system prompt ----


def _append_optional(prompt: str, build, *args) -> str:
    """prompt + build(*args), or the prompt as it was when that block fails to build."""
    try:
        return prompt + build(*args)
    except Exception:  # noqa: BLE001 - an optional block never fails the turn
        return prompt


def _memory_index_text(brain: str) -> str:
    """The brain's MEMORY.md, or "" when it is missing or cannot be read."""
    index = host._brain_memory_dir(brain) / "MEMORY.md"
    return _or("", lambda: index.read_text(encoding="utf-8") if index.exists() else "")


def _turn_language(lang):
    """(the decision when one was given, the language code) for build_system_prompt."""
    decided = lang if isinstance(lang, lang_mod.LangDecision) else None
    code = decided.lang if decided else lang_registry.chuan_hoa(lang or "")
    return decided, code or lang_registry.MAC_DINH


# Every block of the system prompt opens with a `# === NAME ===` line. The breakdown splits on
# those headings rather than on a list of known blocks: such a list is stale the day a block is
# added, and the newcomer would quietly be counted inside the block before it.
_BLOCK_HEADING = re.compile(r"^# === (.+?) ===[ \t]*$", re.M)

# What the measurement below does not cover, so nobody reads its total as a turn's whole cost.
# On a brain with many MCPs the tool schemas alone weigh more than the whole table.
_NOT_COUNTED = ("schema tool (MCP Hub)", "lịch sử hội thoại", "câu hỏi của lượt này",
                "khối tài liệu project/session (chỉ có khi hội thoại nằm trong project)")


def prompt_breakdown(brain: str = "brain") -> dict:
    """How many characters every chat turn carries in its system prompt, and in which block.

    The prompt rides on every turn of every model, yet it is put together in about ten places, so
    nobody sees the total. When a turn is slow or a provider refuses it for size, the first question
    is "what is biggest"; guesses blame the kernel (CLAUDE.md) and forget the channel block, which
    is about a quarter.

    So the real prompt is measured (build_system_prompt plus the dashboard channel block) rather
    than estimates added up that drift unnoticed. Only counts come back, never text: the prompt
    holds machine paths, brain names and the owner's memory index."""
    try:
        prompt = host.build_system_prompt(brain)
    except Exception as exc:   # noqa: BLE001 - one broken brain must not break the diagnostics page
        return {"loi": type(exc).__name__}
    prompt += _or("", lambda: channel_context.build_channel_block(
        "dashboard", brain_root=host._brain_root(brain)))
    total = len(prompt)
    heads = [(m.start(), m.group(1).strip()) for m in _BLOCK_HEADING.finditer(prompt)]
    # Everything ahead of the first heading is the kernel, since every added block opens with one.
    # It is reported apart because only the kernel has a ceiling.
    kernel = heads[0][0] if heads else total
    edges = [start for start, _ in heads[1:]] + [total]
    blocks = sorted(({"ten": name, "ky_tu": end - start} for (start, name), end in zip(heads, edges)),
                    key=lambda block: -block["ky_tu"])
    for block in blocks:
        block["phan_tram"] = round(block["ky_tu"] * 100.0 / max(1, total), 1)
    ceiling = host.PROMPT_KERNEL_MAX_CHARS
    return {
        "tong_ky_tu": total,
        # About 3.5 characters a token for mixed Vietnamese and English (test_prompt_budget.py).
        "tong_token_uoc": int(total / 3.5),
        "nhan_ky_tu": kernel,
        "tran_nhan": ceiling,
        "nhan_con_lai": ceiling - kernel,
        "khoi": blocks,
        "chua_ke": list(_NOT_COUNTED),
    }


def build_adaptive_source_prompt(
    brain: str = "brain",
    include_memory: bool = False,
    include_skills: bool = False,
    *,
    routing_overlays: bool = False,
) -> str:
    """Naota's slim Phase 8 base prompt. Identity, safety and output contracts already come from the
    Context Compiler; only sources still waiting for their canary are put back here. CLAUDE.md is
    left out on purpose: wrapping it would leave lazily loaded memory and skills saving little on
    the first turn."""
    brain_root = host._brain_root(brain)

    def memory_fallback():
        try:
            index_path = host._brain_memory_dir(brain) / "MEMORY.md"
            index_text = index_path.read_text(encoding="utf-8") if index_path.exists() else ""
        except OSError:
            index_text = ""
        return "# Memory fallback\n" + host._fit_memory_index(index_text) if index_text.strip() else ""

    def skills_block():
        system_sync.ensure_synced(brain_root)
        system_sync.mirror_skills(brain_root)
        listed = skill_router.list_skills(brain_root)
        # M4: the owner's main-chat routing descriptions only when the caller says this turn runs
        # on an API engine; the CLI engines read .claude/skills themselves.
        if routing_overlays:
            import improvement_routing as overlay

            listed = overlay.with_descriptions(listed, overlay.main_chat_descriptions(brain_root))
        return _skill_router_block(brain, brain_root, listed)

    loops = Path(brain_root) / "Naota" / "loops"
    where = (f"Agent files: {host._agents_dir(brain)}/<slug>.md; "
             f"workflow files: {host._workflows_dir(brain)}/<slug>.md; "
             f"loop files: {loops}/<slug>.md; "
             f"skill files: {host._skills_dir(brain)}/<slug>/SKILL.md.")
    parts = ["# Naota adaptive source contract", f"Brain root: {brain_root}",
             "The MCP Hub and the tool gateway are the source of live capabilities. Call only the "
             "tools provided; never invent tools, live data or action results.",
             where,
             # #1349: the owner's profile is always in, whatever include_memory says (as in
             # build_system_prompt), and ahead of the memory fallback so it wins a conflict.
             memory_control.profile_block().strip()]
    parts.append(memory_fallback() if include_memory else "")
    # A failure is reported by the Phase 8 status to the caller; a chat with an empty skill router
    # beats a chat that breaks.
    parts.append(_or("", skills_block) if include_skills else "")
    return "\n\n".join(part for part in parts if str(part).strip())


# ---- The conversation log (raw material for learning) ----
# One message's ceiling in the log, and how much of its head and tail survive. conversations/*.md
# is what learning reads again and it is committed to git, so one pasted source or long report would
# swell the log, the learning bill and the repo. The middle goes, with a note of how much.
_LOG_MSG_MAX_CHARS, _LOG_HEAD_CHARS, _LOG_TAIL_CHARS = 4000, 2800, 1000


def clip_for_log(text: str, max_chars: int = _LOG_MSG_MAX_CHARS) -> str:
    if not text or len(text) <= max_chars:
        return text
    cut = len(text) - _LOG_HEAD_CHARS - _LOG_TAIL_CHARS
    marker = (f"\n\n[… cắt {cut} ký tự giữa - giữ {_LOG_HEAD_CHARS} đầu + {_LOG_TAIL_CHARS} cuối"
              f" / tổng {len(text)} …]\n\n")
    return f"{text[:_LOG_HEAD_CHARS]}{marker}{text[-_LOG_TAIL_CHARS:]}"


def log_conversation(brain: str, user_msg: str, naota_msg: str):
    """Add one exchange between the person and Naota to today's conversation log in the brain's
    memory (secrets redacted)."""
    try:
        stamp = localefmt.now()
        asked = clip_for_log(redact_secrets(user_msg))
        answered = clip_for_log(redact_secrets(naota_msg))
        day = host._brain_memory_dir(brain) / "conversations" / f"{stamp.strftime('%Y-%m-%d')}.md"
        with open(day, "a", encoding="utf-8") as handle:
            handle.write(f"\n## {stamp.strftime('%H:%M')}\n**Bạn:** {asked}\n\n**Naota:** {answered}\n")
    except Exception as exc:
        _log(f"{_LOG_ERROR} {exc}")


_LOG_ERROR = '[memory log error]'
