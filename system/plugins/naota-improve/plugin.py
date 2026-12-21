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
- update: once the release carrying the change is out, update this install after the turn ends.

Saving, undoing, attaching the source and updating need a turn the owner started
(`self_upgrade.owner_turn`): the owner's own chat, or a Kanban job or reminder they set up. Auto's
wake-ups and customer bots are refused and may only suggest. Only the owner gets the tool at all
(`mcp_hub.OWNER_ONLY_TOOLS`), so customer bots never see it.
"""

from __future__ import annotations

import asyncio
import time

import self_upgrade as SU

OPS = ("status", "save", "undo", "history", "source", "report", "update")
_REFUSE = (
    "ERROR: chỉ làm khi CHỦ yêu cầu trực tiếp (chat của chủ, hay việc Kanban hoặc nhắc hẹn chủ "
    "đã giao). Lượt tự thức của Auto và bot nói với khách không tự sửa chính nó hay hệ thống: "
    "hãy đề xuất cho chủ trong tin nhắn."
)
_WEB = "web:"


def _turn() -> dict:
    try:
        import turn_context

        return turn_context.current() or {}
    except Exception:  # noqa: BLE001
        return {}


def _root(ctx) -> str:
    return getattr(ctx, "vault_root", "") or ""


def _sid(args, ctx, turn) -> str:
    """The web session of this turn: the turn's own, else from chat_id, else the chat now running."""
    own = str(turn.get("session_id") or "").strip()
    if own:
        return own
    chat = str((args or {}).get("chat_id") or "").strip() or str(turn.get("chat_id") or "").strip()
    if not chat:
        try:
            import luot_dang_chay

            chat = luot_dang_chay.doan_chat_id(_root(ctx)) or ""
        except Exception:  # noqa: BLE001
            chat = ""
    return chat[len(_WEB) :] if chat.startswith(_WEB) else ""


def _agent_of(turn):
    agent = turn.get("agent")
    return agent if isinstance(agent, dict) else None


def _actor(turn) -> str:
    agent = _agent_of(turn) or {}
    who = str(turn.get("kenh") or "?")
    return f"{who} agent:{agent['slug']}" if agent.get("slug") else who


def _when(ts) -> str:
    try:
        import localefmt

        return localefmt.format_ts(float(ts), "%d/%m %H:%M")
    except Exception:  # noqa: BLE001
        return time.strftime("%d/%m %H:%M", time.localtime(float(ts or 0)))


def _line(c: dict) -> str:
    notes = []
    if c.get("undo_of"):
        notes.append(f"hoàn tác #{c['undo_of']}")
    elif c.get("created"):
        notes.append("tạo mới")
    if c.get("undone_by"):
        notes.append(f"đã hoàn tác bởi #{c['undone_by']}")
    if c.get("reason") and not c.get("undo_of"):
        notes.append(c["reason"])
    size = f"+{c.get('added', 0)}/-{c.get('removed', 0)}"
    head = f"#{c['id']} {_when(c.get('at'))} {c['path']} ({size})"
    return head + (" · " + " · ".join(notes) if notes else "")


def _source_line(src) -> str:
    repo = SU.SOURCE_REPO
    if not src["connected"]:
        return (
            f"Naota's code ({repo}): GitHub not connected. To fix Naota itself, send the "
            "developer a bug report with op=report (needs no connection)."
        )
    attached = src["attached"]
    if attached:
        where = attached.get("worktree") or attached.get("clone")
        return (
            f"Mã nguồn Naota đã gắn vào chat này: {where} "
            f"(nhánh {attached.get('branch') or '?'})."
        )
    if src.get("can_write"):
        return f"Mã nguồn Naota ({repo}): GitHub đã kết nối, chưa gắn vào chat này (op=source)."
    return (
        f"Naota's code ({repo}): this install cannot write to it. To fix Naota itself, "
        "send the developer a bug report with op=report, do not edit code here."
    )


async def _status(args, ctx, turn) -> str:
    root = _root(ctx)
    lines = [
        f"Brain: {root}",
        "Sửa được (op=save, có sao lưu và op=undo): agents/<slug>.md, skills/<slug>/..., "
        "workflows/<slug>.md, Naota/loops/<slug>.md, memory/... và CLAUDE.md của brain. Núm việc "
        "nền và tự học: naota_tune. Plugin: naota_plugin.",
    ]
    agent = _agent_of(turn)
    if agent and agent.get("slug"):
        slug = agent["slug"]
        lines.append(
            f"File của chính bạn: agents/{slug}.md (bộ nhớ: memory/agents/{slug}/MEMORY.md)"
        )
    recent = SU.history(root, 5) if root else []
    if recent:
        lines.append("Thay đổi gần đây:")
        lines.extend("  " + _line(c) for c in recent)
    running, latest = await SU.versions()
    if running or latest:
        lines.append(f"Phiên bản: đang chạy v{running or '?'}, mới nhất v{latest or '?'}")
    try:
        src = await asyncio.to_thread(SU.source_status, _sid(args, ctx, turn), root)
        lines.append(_source_line(src))
    except Exception as exc:  # noqa: BLE001 - status must not fail because GitHub is unreachable
        lines.append(f"Mã nguồn Naota: chưa đọc được trạng thái GitHub ({type(exc).__name__}).")
    return "\n".join(lines)


async def _report(args) -> str:
    # Only builds a link; nothing is sent, so no owner check is needed.
    try:
        running, _latest = await SU.versions()
        url = SU.report_url(str(args.get("title") or ""), str(args.get("body") or ""), running)
    except SU.ImproveError as exc:
        return f"ERROR: {exc}"
    return (
        "Link to a prefilled issue on Naota's repo (nothing has been sent):\n" + url + "\n"
        "Give the person this link as is and tell them plainly: open it, check the text, press "
        "Submit; a GitHub account is all they need. Do not say it was sent."
    )


async def _save(args, root, turn) -> str:
    out = await asyncio.to_thread(
        SU.save,
        root,
        str(args.get("path") or ""),
        content=args.get("content"),
        edits=args.get("edits"),
        reason=str(args.get("reason") or ""),
        actor=_actor(turn),
    )
    if out.get("unchanged"):
        return f"{out['path']}: nội dung không đổi, không ghi gì."
    created = ", tạo mới" if out.get("created") else ""
    note = out.get("note", "") + "\n" if out.get("note") else ""
    summary = (
        f"Đã lưu {out['path']} (thay đổi #{out['id']}, +{out['added']}/-{out['removed']} dòng"
        f"{created}). Hoàn tác: naota_improve op=undo id={out['id']}.\n"
    )
    tell = "\nBáo chủ ngắn gọn đã đổi gì, vì sao, và mã #" + str(out["id"]) + " để hoàn tác."
    return summary + note + (out.get("diff") or "") + tell


async def _undo(args, root, turn) -> str:
    out = await asyncio.to_thread(SU.undo, root, args.get("id"), actor=_actor(turn))
    what = "xoá file đã tạo" if out.get("removed_file") else "khôi phục bản trước"
    note = "\n" + out["note"] if out.get("note") else ""
    return (
        f"Đã hoàn tác #{out['undo_of']} ({what}) ở {out['path']}, ghi thành thay đổi #{out['id']}."
        + note
    )


_NOT_ATTACHED = (
    "Not attached: this install cannot write to {repo}, only its developer can, so do NOT edit "
    "Naota's code here (it could never be sent). Turn the request into a report for the "
    "developer instead: find the cause if you can (the code installed on this machine, or the "
    "public repo), then call naota_improve op=report with title (one line) and body (what "
    "happens, steps to reproduce, what was expected, likely cause with file paths, suggested "
    "fix; a diff only if short). Hand the person the link it returns."
)


async def _source(args, ctx, root, turn) -> str:
    got = await asyncio.to_thread(SU.attach_source, _sid(args, ctx, turn), root)
    if got.get("report"):
        return _NOT_ATTACHED.format(repo=SU.SOURCE_REPO)
    attached = got["attached"]
    where = attached.get("worktree") or attached.get("clone")
    parts = [
        f"Đã gắn mã nguồn Naota ({SU.SOURCE_REPO}) vào chat này.",
        f"Thư mục làm việc: {where} (nhánh {attached.get('branch') or '?'}, gốc "
        f"{attached.get('base_branch') or 'main'}).",
        got.get("note") or "",
        "Trước khi sửa: đọc CLAUDE.md và docs/quy-uoc-dev.md trong thư mục đó. Mỗi PR thêm đúng "
        "một file changelog.d/<slug>.md, không sửa VERSION hay CHANGELOG. Sửa nhỏ, có test.",
        "Hết lượt có sửa code, Naota TỰ kiểm tra ở máy, đẩy, mở PR, theo dõi CI và merge khi xanh "
        "(xem naota_github op=status). Workflow Release ra số phiên bản mới sau merge. Khi đó gọi "
        "naota_improve op=update để máy này cập nhật. Đừng hứa tự báo lại.",
    ]
    return "\n".join(part for part in parts if part)


async def _update(args, ctx, turn) -> str:
    sid = _sid(args, ctx, turn)
    out = await SU.schedule_update(f"{_WEB}{sid}" if sid else "")
    if not out.get("ok"):
        return "ERROR: " + str(out.get("error") or "không bắt đầu được cập nhật.")
    if out.get("already"):
        return f"Đã hẹn cập nhật lên v{out['latest']} rồi, đang chờ lượt này kết thúc."
    return (
        f"Sẽ cập nhật từ v{out['current']} lên v{out['latest']} ngay sau khi lượt này kết thúc "
        "(giống nút Cập nhật). Máy khởi động lại khoảng 1 phút; bản mới không lên được thì tự lùi "
        "về bản cũ. Nói với chủ đúng như vậy."
    )


async def _owner_op(op, args, ctx, root, turn):
    """The ops that change something; None for an op this function does not handle."""
    if op == "save":
        return await _save(args, root, turn)
    if op == "undo":
        return await _undo(args, root, turn)
    if op == "source":
        return await _source(args, ctx, root, turn)
    if op == "update":
        return await _update(args, ctx, turn)
    return None


async def _run(args, ctx) -> str:
    args = args or {}
    op = str(args.get("op") or "").strip().lower()
    turn = _turn()
    root = _root(ctx)
    if op == "status":
        return await _status(args, ctx, turn)
    if op == "history":
        rows = SU.history(root, int(args.get("limit") or 10)) if root else []
        if not rows:
            return "Chưa có thay đổi nào qua naota_improve."
        return "\n".join(_line(c) for c in rows)
    if op not in OPS:
        return "ERROR: op phải là " + ", ".join(OPS) + "."
    if op == "report":
        return await _report(args)
    if not SU.owner_turn(turn):
        return _REFUSE
    try:
        reply = await _owner_op(op, args, ctx, root, turn)
    except SU.ImproveError as exc:
        return f"ERROR: {exc}"
    return reply if reply is not None else "ERROR: op không hợp lệ."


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
    "is sent until the person presses Submit. op=update: once the release with the change is "
    "out, update this install after the turn ends. Change things only on the owner's word; "
    "Auto's wake-ups and customer bots only suggest. After a change, tell the owner what "
    "changed and the undo id."
)


def _params():
    edit_item = {
        "type": "object",
        "properties": {"old": {"type": "string"}, "new": {"type": "string"}},
    }
    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": list(OPS)},
            "path": {
                "type": "string",
                "description": "đường dẫn trong brain, ví dụ agents/tro-ly-chay-bo.md",
            },
            "content": {"type": "string", "description": "toàn bộ nội dung mới của file (op=save)"},
            "edits": {
                "type": "array",
                "description": "thay từng đoạn (op=save); mỗi đoạn old phải xuất hiện đúng 1 lần",
                "items": edit_item,
            },
            "reason": {"type": "string", "description": "lý do sửa, gói trong một câu"},
            "id": {"type": "integer", "description": "mã của thay đổi (op=undo)"},
            "limit": {"type": "integer", "description": "số dòng muốn xem (op=history)"},
            "chat_id": {
                "type": "string",
                "description": "khung chat dạng web:<mã phiên>; bỏ trống để tự nhận",
            },
            "title": {
                "type": "string",
                "description": "one line naming the bug or the proposal (op=report)",
            },
            "body": {
                "type": "string",
                "description": "what happens, steps, expected result, likely cause, suggested "
                "fix (op=report)",
            },
        },
        "required": ["op"],
    }


def register(ctx):
    ctx.register_tool(
        "naota_improve",
        _ABOUT,
        _run,
        schema=_params(),
        # Looking at what can be improved works anywhere. Brain files are the brain's own, so
        # changing them needs `safe`. Attaching the source repo and updating the install reach
        # beyond the brain, so they need Full access. A report only builds a link that the
        # person submits, so it works anywhere too.
        min_mode="readonly",
        op_modes={
            "status": "readonly",
            "history": "readonly",
            "save": "safe",
            "undo": "safe",
            "source": "full",
            "report": "readonly",
            "update": "full",
        },
        emoji="🛠️",
    )
