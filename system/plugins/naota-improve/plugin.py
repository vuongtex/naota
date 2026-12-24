"""Bundled plugin: tool `naota_improve`, improvements made when the owner asks (2026-11-15).

The owner said: "khi anh yêu cầu nó cải tiến thì nó cũng có thể thay đổi được chính nó và cải
tiến toàn bộ hệ thống được". The scope chosen is everything in the brain plus Naota's own source
code. `server/self_upgrade.py` does the work.

Operations:
- status: what can be improved here (brain paths, this assistant's own file), recent changes,
  Naota's source repo (GitHub connected? attached to this chat?), running and latest version.
- save path content|edits reason: write one brain file (agents, skills, workflows, Naota/loops,
  memory, the brain's CLAUDE.md) with a backup; answers with the change id and a short diff.
- undo id: put a change back. history: recent changes.
- source: attach Naota's own repo to this chat (GitHub in chat then checks, opens the PR, follows
  CI and merges after the turn). Only on an install that can push there; anywhere else nothing is
  attached and the reply points to op=report.
- report title body: a link that opens a prefilled issue on Naota's repo, for installs that cannot
  push. Nothing is sent: the person reads it and presses Submit (owner, 20/11/2026: keep users'
  fixes coming, minus the failed push).
- update: whether a newer release is out, and which button the owner presses to install it. The
  tool never installs anything: only a person pressing Update brings new code to a machine.

Saving, undoing and attaching the source need a turn the owner started
(`self_upgrade.owner_turn`): the owner's own chat, or a Kanban job or reminder they set up. Auto's
wake-ups and customer bots are refused and may only suggest. Only the owner gets the tool at all
(`mcp_hub.OWNER_ONLY_TOOLS`), so customer bots never see it.
"""

from __future__ import annotations

from asyncio import to_thread
from time import localtime, strftime

import self_upgrade as SU

OPS = ("status", "save", "undo", "history", "source", "report", "update")
_REFUSE = (
    "ERROR: chỉ làm khi CHỦ yêu cầu trực tiếp (chat của chủ, hay việc Kanban hoặc nhắc hẹn chủ "
    "đã giao). Lượt tự thức của Auto và bot nói với khách không tự sửa chính nó hay hệ thống: "
    "hãy đề xuất cho chủ trong tin nhắn."
)
_WEB = "web:"
_STAMP = "%d/%m %H:%M"

# Permission each op needs. Looking around works anywhere; brain files are the brain's own, so
# changing them needs `safe`; attaching the source repo reaches beyond the brain, so it needs Full
# access. `update` only reads version numbers. A report only builds a link the person submits themselves.
_OP_MODES = {
    "status": "readonly",
    "history": "readonly",
    "report": "readonly",
    "save": "safe",
    "undo": "safe",
    "source": "full",
    "update": "readonly",
}


def _clean(value) -> str:
    return str(value or "").strip()


def _turn() -> dict:
    """The turn this call runs in, from turn_context; {} when there is none to read."""
    try:
        import turn_context

        found = turn_context.current()
    except Exception:  # noqa: BLE001
        return {}
    return found or {}


def _root(ctx) -> str:
    return getattr(ctx, "vault_root", "") or ""


def _guess_chat(ctx) -> str:
    try:
        import luot_dang_chay

        return luot_dang_chay.doan_chat_id(_root(ctx)) or ""
    except Exception:  # noqa: BLE001
        return ""


def _sid(args, ctx, turn) -> str:
    """Web session of this turn: the turn's own id, else chat_id, else the chat running now."""
    own = _clean(turn.get("session_id"))
    if own:
        return own
    chat = _clean((args or {}).get("chat_id")) or _clean(turn.get("chat_id")) or _guess_chat(ctx)
    return chat.removeprefix(_WEB) if chat.startswith(_WEB) else ""


def _agent_slug(turn) -> str:
    agent = turn.get("agent")
    return str(agent.get("slug") or "") if isinstance(agent, dict) else ""


def _actor(turn) -> str:
    channel = str(turn.get("kenh") or "?")
    slug = _agent_slug(turn)
    return f"{channel} agent:{slug}" if slug else channel


def _when(ts) -> str:
    try:
        import localefmt

        return localefmt.format_ts(float(ts), _STAMP)
    except Exception:  # noqa: BLE001
        return strftime(_STAMP, localtime(float(ts or 0)))


def _line(change: dict) -> str:
    """One history row: id, time, path, line counts, then what kind of change it was."""
    undo_of = change.get("undo_of")
    tags = []
    if undo_of:
        tags.append(f"hoàn tác #{undo_of}")
    elif change.get("created"):
        tags.append("tạo mới")
    if change.get("undone_by"):
        tags.append(f"đã hoàn tác bởi #{change['undone_by']}")
    if not undo_of and change.get("reason"):
        tags.append(change["reason"])
    counts = f"+{change.get('added', 0)}/-{change.get('removed', 0)}"
    row = f"#{change['id']} {_when(change.get('at'))} {change['path']} ({counts})"
    return " · ".join([row, *tags])


def _source_line(src) -> str:
    repo = SU.SOURCE_REPO
    attached = src["attached"]
    if not src["connected"]:
        return (
            f"Naota's code ({repo}): GitHub not connected. To fix Naota itself, send the "
            "developer a bug report with op=report (needs no connection)."
        )
    if attached:
        folder = attached.get("worktree") or attached.get("clone")
        branch = attached.get("branch") or "?"
        return f"Mã nguồn Naota đã gắn vào chat này: {folder} (nhánh {branch})."
    if not src.get("can_write"):
        return (
            f"Naota's code ({repo}): this install cannot write to it. To fix Naota itself, "
            "send the developer a bug report with op=report, do not edit code here."
        )
    return f"Mã nguồn Naota ({repo}): GitHub đã kết nối, chưa gắn vào chat này (op=source)."


_EDITABLE = (
    "Sửa được (op=save, có sao lưu và op=undo): agents/<slug>.md, skills/<slug>/..., "
    "workflows/<slug>.md, Naota/loops/<slug>.md, memory/... và CLAUDE.md của brain. Núm việc "
    "nền và tự học: naota_tune. Plugin: naota_plugin."
)


async def _status(args, ctx, turn) -> str:
    root = _root(ctx)
    out = [f"Brain: {root}", _EDITABLE]
    slug = _agent_slug(turn)
    if slug:
        out.append(f"File của chính bạn: agents/{slug}.md (bộ nhớ: memory/agents/{slug}/MEMORY.md)")
    recent = SU.history(root, 5) if root else []
    if recent:
        out.append("Thay đổi gần đây:")
        out += ["  " + _line(change) for change in recent]
    running, latest = await SU.versions()
    if running or latest:
        out.append(f"Phiên bản: đang chạy v{running or '?'}, mới nhất v{latest or '?'}")
    try:
        src = await to_thread(SU.source_status, _sid(args, ctx, turn), root)
    except Exception as exc:  # noqa: BLE001 - an unreachable GitHub must not break status
        out.append(f"Mã nguồn Naota: chưa đọc được trạng thái GitHub ({type(exc).__name__}).")
    else:
        out.append(_source_line(src))
    return "\n".join(out)


def _history(args, root) -> str:
    rows = SU.history(root, int(args.get("limit") or 10)) if root else []
    if rows:
        return "\n".join(map(_line, rows))
    return "Chưa có thay đổi nào qua naota_improve."


async def _report(args) -> str:
    # Builds a link and sends nothing, so it needs no owner check.
    try:
        running, _ = await SU.versions()
        link = SU.report_url(_text_arg(args, "title"), _text_arg(args, "body"), running)
    except SU.ImproveError as exc:
        return f"ERROR: {exc}"
    return "\n".join(
        (
            "Link to a prefilled issue on Naota's repo (nothing has been sent):",
            link,
            "Give the person this link as is and tell them plainly: open it, check the text, press "
            "Submit; a GitHub account is all they need. Do not say it was sent.",
        )
    )


def _text_arg(args, key) -> str:
    return str(args.get(key) or "")


async def _save(args, ctx, turn) -> str:
    saved = await to_thread(
        SU.save,
        _root(ctx),
        _text_arg(args, "path"),
        content=args.get("content"),
        edits=args.get("edits"),
        reason=_text_arg(args, "reason"),
        actor=_actor(turn),
    )
    if saved.get("unchanged"):
        return f"{saved['path']}: nội dung không đổi, không ghi gì."
    num = saved["id"]
    fresh = ", tạo mới" if saved.get("created") else ""
    text = (
        f"Đã lưu {saved['path']} (thay đổi #{num}, +{saved['added']}/-{saved['removed']} dòng"
        f"{fresh}). Hoàn tác: naota_improve op=undo id={num}.\n"
    )
    if saved.get("note"):
        text += saved["note"] + "\n"
    text += saved.get("diff") or ""
    return text + f"\nBáo chủ ngắn gọn đã đổi gì, vì sao, và mã #{num} để hoàn tác."


async def _undo(args, ctx, turn) -> str:
    done = await to_thread(SU.undo, _root(ctx), args.get("id"), actor=_actor(turn))
    how = "xoá file đã tạo" if done.get("removed_file") else "khôi phục bản trước"
    text = (
        f"Đã hoàn tác #{done['undo_of']} ({how}) ở {done['path']}, "
        f"ghi thành thay đổi #{done['id']}."
    )
    return text + ("\n" + done["note"] if done.get("note") else "")


_NOT_ATTACHED = (
    "Not attached: this install cannot write to {repo}, only its developer can, so do NOT edit "
    "Naota's code here (it could never be sent). Turn the request into a report for the "
    "developer instead: find the cause if you can (the code installed on this machine, or the "
    "public repo), then call naota_improve op=report with title (one line) and body (what "
    "happens, steps to reproduce, what was expected, likely cause with file paths, suggested "
    "fix; a diff only if short). Hand the person the link it returns."
)


_SOURCE_RULES = (
    "Trước khi sửa: đọc CLAUDE.md và docs/quy-uoc-dev.md trong thư mục đó. Mỗi PR thêm đúng "
    "một file changelog.d/<slug>.md, không sửa VERSION hay CHANGELOG. Sửa nhỏ, có test."
)
_SOURCE_AFTER = (
    "Hết lượt có sửa code, Naota TỰ kiểm tra ở máy, đẩy, mở PR, theo dõi CI và merge khi xanh "
    "(xem naota_github op=status). Workflow Release ra số phiên bản mới sau merge. Khi đó gọi "
    "naota_improve op=update để biết đã có bản chưa rồi mời chủ bấm nút. Đừng hứa tự báo lại."
)


async def _source(args, ctx, turn) -> str:
    got = await to_thread(SU.attach_source, _sid(args, ctx, turn), _root(ctx))
    if got.get("report"):
        return _NOT_ATTACHED.format(repo=SU.SOURCE_REPO)
    info = got["attached"]
    folder = info.get("worktree") or info.get("clone")
    lines = (
        f"Đã gắn mã nguồn Naota ({SU.SOURCE_REPO}) vào chat này.",
        f"Thư mục làm việc: {folder} (nhánh {info.get('branch') or '?'}, gốc "
        f"{info.get('base_branch') or 'main'}).",
        got.get("note") or "",
        _SOURCE_RULES,
        _SOURCE_AFTER,
    )
    return "\n".join(filter(None, lines))


async def _update(args, ctx, turn) -> str:
    """Say which release is out and where the button is. It never starts the update: new code
    reaches a machine only when a person presses the button on it."""
    current, latest = await SU.versions()
    if not latest:
        return "ERROR: chưa đọc được bản mới nhất trên GitHub, thử lại sau ít phút."
    if not SU._newer(latest, current):
        return (
            f"Máy đang ở bản mới nhất v{current}. Thay đổi vừa merge chưa thành bản phát hành thì "
            "chờ thêm ít phút."
        )
    return (
        f"Đã có bản v{latest}, máy đang chạy v{current}. Chỉ CHỦ mới cập nhật được: mở trang "
        "Cập nhật (Updates), bấm Cập nhật luôn (Update now). Không tự chạy cập nhật bằng cách khác, "
        "kể cả dòng lệnh."
    )


# Ops that change something: only a turn the owner started may run them.
_OWNER_OPS = {"save": _save, "undo": _undo, "source": _source}


async def _run(args, ctx) -> str:
    given = args or {}
    op = _clean(given.get("op")).lower()
    if op not in OPS:
        return "ERROR: op phải là " + ", ".join(OPS) + "."
    current = _turn()
    # Reading and building a report link are open to any turn.
    if op == "history":
        return _history(given, _root(ctx))
    if op == "status":
        return await _status(given, ctx, current)
    if op == "report":
        return await _report(given)
    if op == "update":
        return await _update(given, ctx, current)
    if not SU.owner_turn(current):
        return _REFUSE
    handler = _OWNER_OPS.get(op)
    if handler is None:
        return "ERROR: op không hợp lệ."
    try:
        return await handler(given, ctx, current)
    except SU.ImproveError as exc:
        return f"ERROR: {exc}"


_ABOUT = (
    "Make improvements when the OWNER ASKS for them (to improve you, another assistant, a "
    "skill, a workflow or Naota itself). op=status: what can be changed here, your own file, "
    "recent changes, Naota's code, versions. op=save {path, content | edits:[{old,new}], "
    "reason}: write ONE brain file (agents/, skills/, workflows/, Naota/loops/, memory/, the "
    "brain's CLAUDE.md) with a backup; you get a change id and a diff back. To change your own "
    "role, instructions, skills or model, edit your agents/<slug>.md. op=undo {id}: put a change "
    "back. op=history: recent changes. op=source: attach Naota's own code to this chat to fix "
    "it; after the turn Naota checks it, opens a PR and merges once CI is green. Only an install "
    "that can push to Naota's repo gets this; anywhere else use op=report. op=report {title, "
    "body}: a link to a prefilled issue for Naota's developer (a bug or a proposed fix); nothing "
    "is sent until the person presses Submit. op=update: tells whether a newer "
    "release is out; only the owner can install it, by pressing Update. Change things only on the owner's word; "
    "Auto's wake-ups and customer bots only suggest. After a change, tell the owner what "
    "changed and the undo id."
)


def _params() -> dict:
    def text(hint):
        return {"type": "string", "description": hint}

    def number(hint):
        return {"type": "integer", "description": hint}

    one_edit = {"type": "object", "properties": {"old": {"type": "string"}, "new": {"type": "string"}}}
    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": [*OPS]},
            "path": text("đường dẫn trong brain, ví dụ agents/tro-ly-chay-bo.md"),
            "content": text("toàn bộ nội dung mới của file (op=save)"),
            "edits": {
                "type": "array",
                "description": "thay từng đoạn (op=save); mỗi đoạn old phải xuất hiện đúng 1 lần",
                "items": one_edit,
            },
            "reason": text("lý do sửa, gói trong một câu"),
            "id": number("mã của thay đổi (op=undo)"),
            "limit": number("số dòng muốn xem (op=history)"),
            "chat_id": text("khung chat dạng web:<mã phiên>; bỏ trống để tự nhận"),
            "title": text("one line naming the bug or the proposal (op=report)"),
            "body": text(
                "what happens, steps, expected result, likely cause, suggested fix (op=report)"
            ),
        },
        "required": ["op"],
    }


def register(ctx):
    ctx.register_tool(
        "naota_improve",
        _ABOUT,
        _run,
        schema=_params(),
        min_mode="readonly",
        op_modes=dict(_OP_MODES),
        emoji="🛠️",
    )
