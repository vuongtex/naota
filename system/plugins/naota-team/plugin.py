"""Bundled plugin: tool `naota_team`, manage team chats from EVERY engine.

Why this tool
=============
The owner wants to say in chat "make a trial team of a few assistants, each on its own model" and
have Naota just do it: create the missing assistants, set up the team, pick the leader. Before,
the only way in was the `/teams/*` routes behind the sign-in gate, so a chat session had to drive
a browser (Playwright) and ran into 401s. The tool runs IN-PROCESS through `team_api.current()`,
the same `TeamOps` class the Teams page routes use, so every rule (assistants must exist, locks,
cancelling jobs on archive, restarting them on unarchive) behaves exactly as a click would.

Safety rules
============
- An empty `vault_root` is a clear error; the brain is never guessed (same as `naota_task`).
- Deleting only accepts an ARCHIVED team and needs `confirm: true`; the model sets that flag only
  when the owner explicitly said delete.
- Level `safe`: it writes assistant files and team data on this machine and acts on nothing
  outside. Owner only (`OWNER_ONLY_TOOLS`).
- op=dispatch / job: Naota Core hands an existing team one job, then reads back its status and
  acceptance. The rules live in `team_dispatch.py`: only an owner turn or background work the
  owner scheduled, never a step of a team job; where results are reported comes from the turn,
  not from the model.
"""

from __future__ import annotations

import asyncio

try:
    import team_api
    import team_dispatch
    import turn_context
except Exception:  # loaded on its own, outside the server
    team_api = team_dispatch = turn_context = None

_LIST_MAX = 30
_AGENT_LIST_MAX = 80
_RESULT_CAP = 4000
_OPS = (
    "list",
    "get",
    "list_agents",
    "create",
    "update",
    "archive",
    "unarchive",
    "delete",
    "add_member",
    "remove_member",
    "set_leader",
    "create_agent",
    "set_agent_model",
    "dispatch",
    "job",
)
_NO_OPS = (
    "ERROR: bộ quản lý nhóm chưa sẵn sàng (máy chủ đang khởi động?). Thử lại sau vài giây, "
    "hoặc làm ở trang Nhóm trên dashboard."
)
_VERDICT = {
    "pass": "ĐẠT (đã kiểm hay chủ xác nhận)",
    "pending": "chưa xác nhận đạt",
    "none": "nhóm không bật nghiệm thu",
}


class _Fail(Exception):
    pass


def _s(v) -> str:
    return str(v or "").strip()


def _ops():
    ops = None if team_api is None else team_api.current()
    if ops is None:
        raise _Fail(_NO_OPS)
    return ops


def _err_text(ex: Exception) -> str:
    if team_api is not None and isinstance(ex, team_api.OpError):
        return f"ERROR: {ex.vi}"
    return f"ERROR: {ex}"


def _dispatch(ops, root, team, args, turn) -> str:
    """op=dispatch: Naota Core gives an existing team ONE job; results go back to the asking chat."""
    got = team_dispatch.dispatch(
        ops,
        root,
        team,
        args.get("objective") or args.get("description"),
        turn,
        assignee=_s(args.get("assignee") or args.get("slug")),
        request_id=_s(args.get("request_id")),
    )
    task = got["task"]
    if got["created"]:
        first = f"Đã giao việc cho nhóm {team['name']}."
    else:
        first = "Việc này đã giao trước đó (cùng mã đối chiếu), KHÔNG tạo việc thứ hai."
    lines = [
        first,
        f"Mã việc: {got['task_id']}",
        f"Mã đối chiếu: {got['correlation_id']}",
        "Trạng thái: " + team_dispatch.phase(task, None, team)[1],
    ]
    if got["report_to"]:
        lines.append(
            "Nhóm làm xong, bị chặn hay cần chủ quyết thì Naota tự báo về đúng khung chat này "
            "(và hòm thư); không cần chờ hay hứa báo lại. Xem tiến độ: op=job với task là mã việc."
        )
    else:
        lines.append(
            "Không rõ khung chat để báo, nên kết quả về Naota Core của brain và hòm thư. "
            "Xem tiến độ: op=job."
        )
    if got["quality"]:
        lines.append(
            "Nhóm bật nghiệm thu: việc chỉ tính ĐẠT khi qua kiểm hay chủ xác nhận trên thẻ; "
            "Naota không tự duyệt."
        )
    if got["paused"]:
        lines.append(
            "CẢNH BÁO: nhóm đang tạm dừng nên việc NẰM CHỜ, chưa chạy. Nói rõ với chủ: bật lại "
            "nhóm ở trang Nhóm."
        )
    return "\n".join(lines)


def _job(ops, team, args) -> str:
    found = team_dispatch.find(ops, team, args.get("task") or args.get("request_id"))
    view = team_dispatch.view(ops, team, found)
    verdict = _VERDICT[view["verdict"]]
    if view["acceptance_status"]:
        verdict += f" ({view['acceptance_status']})"
    lines = [
        f"Việc {view['task_id']} của nhóm {view['team']}: {view['title']}",
        f"Trạng thái: {view['line']}",
        f"Nghiệm thu: {verdict}",
    ]
    if view["correlation_id"]:
        lines.append(f"Mã đối chiếu: {view['correlation_id']}")
    if view["steps"]:
        steps = "; ".join(
            f"{step['agent_key'] or '-'} {step['kind']} {step['status']}" for step in view["steps"]
        )
        lines.append("Các bước: " + steps)
    if view["result"]:
        lines.append("Kết quả:\n" + view["result"][:_RESULT_CAP])
    return "\n".join(lines)


def _agents(ops, root) -> list:
    return list(ops.deps.agents_meta(root) or [])


def _agent_models(root) -> dict:
    """{slug: (model, provider)} straight from the frontmatter (agents_meta only has a guessed provider)."""
    found = {}
    try:
        from pathlib import Path

        from skill_router import read_frontmatter_only

        folder = Path(root) / "agents"
        files = sorted(folder.glob("*.md")) if folder.is_dir() else []
        for path in files:
            meta = read_frontmatter_only(path)[0] or {}
            found[path.stem] = (_s(meta.get("model")), _s(meta.get("model_provider")))
    except Exception:
        pass
    return found


def _model_of(models, slug) -> str:
    return (models or {}).get(slug, ("", ""))[0]


def _find_team(ops, root, ref) -> dict:
    """The team `ref` names in this brain: a team_id, or a team NAME in any letter case."""
    ref = _s(ref)
    if not ref:
        raise _Fail("ERROR: thiếu team (mã nhóm hay tên nhóm). Dùng op=list để xem các nhóm.")
    if not ops.api.exists():
        raise _Fail("ERROR: brain này chưa có nhóm nào. Dùng op=create để tạo.")
    store = ops.api.teams()
    by_id = store.get(ref)
    if by_id and by_id["brain_id"] == root:
        return by_id
    wanted = ref.lower()
    every = ops.api.teams().list_teams(root, limit=200, include_archived=True)
    hits = [t for t in every if _s(t.get("name")).lower() == wanted]
    if len(hits) == 1:
        return hits[0]
    if hits:
        listed = ", ".join(f"{t['team_id']} ({t['status']})" for t in hits)
        raise _Fail(f"ERROR: có {len(hits)} nhóm cùng tên '{ref}'. Dùng mã nhóm: " + listed)
    raise _Fail(f"ERROR: không có nhóm '{ref}' trong brain này. Dùng op=list để xem các nhóm.")


def _team_line(ops, team, models=None) -> str:
    names = []
    for member in list(ops.api.teams().members(team["team_id"])):
        slug = member.get("slug_at_join") or member["agent_key"]
        lead = " (trưởng nhóm)" if member["agent_key"] == team.get("leader_key") else ""
        model = _model_of(models, slug)
        names.append(f"{slug}{lead}" + (f" [{model}]" if model else ""))
    roster = ", ".join(names) or "chưa có trợ lý"
    return f"- {team['name']} | mã {team['team_id']} | {team['status']} | " + roster


def _new_agent(ops, root, spec: dict) -> str:
    name = _s(spec.get("name"))
    if not name:
        raise _Fail("ERROR: trợ lý mới cần name.")
    return ops.deps.admin.create_agent(
        root,
        name,
        _s(spec.get("role")) or name,
        _s(spec.get("prompt")),
        model=_s(spec.get("model")),
        model_provider=_s(spec.get("model_provider")),
        tags=spec.get("tags") or None,
    )


# ---- ops that do not need a team -----------------------------------------------------------


def _op_list(ops, args, root) -> str:
    if not ops.api.exists():
        return "Brain này chưa có nhóm nào."
    archived = bool(args.get("include_archived"))
    teams = ops.api.teams().list_teams(root, limit=_LIST_MAX, include_archived=archived)
    models = _agent_models(root)
    if not teams:
        return (
            "Brain này chưa có nhóm nào (hoặc chỉ có nhóm đã lưu trữ: thêm include_archived=true)."
        )
    return "Nhóm của brain này:\n" + "\n".join(_team_line(ops, t, models) for t in teams)


def _op_list_agents(ops, args, root) -> str:
    models = _agent_models(root)
    rows = _agents(ops, root)
    if not rows:
        return "Brain này chưa có trợ lý nào. Dùng op=create_agent để tạo."
    lines = [
        f"- {a['slug']} | {a.get('name') or a['slug']} | {a.get('title') or ''} | "
        + (_model_of(models, a["slug"]) or "model chính")
        for a in rows[:_AGENT_LIST_MAX]
    ]
    return "Trợ lý của brain này (slug | tên | vai | model riêng):\n" + "\n".join(lines)


def _op_get(ops, args, root) -> str:
    team = _find_team(ops, root, args.get("team"))
    line = _team_line(ops, team, _agent_models(root))
    if team.get("description"):
        line += f"\nMô tả: {team['description']}"
    return line


def _leader_slug(ops, root, leader, members) -> str:
    # The leader may be given by an assistant's NAME (even one just created): map it to the real
    # slug when exactly one assistant has that name.
    if not leader or leader in members:
        return leader
    wanted = leader.lower()
    hits = [a["slug"] for a in _agents(ops, root) if _s(a.get("name")).lower() == wanted]
    return hits[0] if len(hits) == 1 else leader


def _op_create(ops, args, root) -> str:
    specs = [spec for spec in (args.get("new_agents") or []) if isinstance(spec, dict)]
    created = [_new_agent(ops, root, spec) for spec in specs]
    members = [_s(m) for m in (args.get("members") or []) if _s(m)] + created
    leader = _leader_slug(ops, root, _s(args.get("leader")), members)
    got = ops.create(
        root,
        root,
        args.get("name"),
        members,
        leader,
        _s(args.get("description")),
        _s(args.get("client_req_id")),
    )
    if got["duplicate"]:
        head = "Nhóm này đã có từ trước (cùng mã yêu cầu), không tạo thêm."
    else:
        head = "Đã tạo nhóm."
    extra = f" Trợ lý mới tạo: {', '.join(created)}." if created else ""
    line = _team_line(ops, got["team"], _agent_models(root))
    return f"{head}{extra}\n{line}\nChủ mở trang Nhóm để nhắn vào nhóm."


def _op_create_agent(ops, args, root) -> str:
    slug = _new_agent(ops, root, args)
    model = _s(args.get("model"))
    reply = f"Đã tạo trợ lý '{slug}'" + (f" với model {model}" if model else "") + "."
    if not _s(args.get("team")):
        return reply
    team = _find_team(ops, root, args.get("team"))
    ops.add_member(root, team["team_id"], slug)
    reply += f" Đã thêm vào nhóm {team['name']}."
    if args.get("leader"):
        ops.set_leader(root, team["team_id"], ops.member_key(team, slug))
        reply += " Trợ lý này là trưởng nhóm."
    return reply


def _op_set_agent_model(ops, args, root) -> str:
    slug = _s(args.get("slug"))
    if not slug:
        return "ERROR: thiếu slug của trợ lý."
    provider = _s(args.get("model_provider"))
    if provider and provider not in ops.deps.admin.providers():
        return "ERROR: model_provider không hợp lệ. Chọn một trong: " + ", ".join(
            ops.deps.admin.providers()
        )
    try:
        saved = ops.deps.admin.set_model(root, slug, _s(args.get("model")), provider)
    except FileNotFoundError:
        return f"ERROR: không có trợ lý '{slug}'. Dùng op=list_agents để xem."
    where = f" ({saved['model_provider']})" if saved["model_provider"] else ""
    return f"Đã đặt model của '{slug}': " + (saved["model"] or "dùng model chính") + where + "."


_NO_TEAM_OPS = {
    "list": _op_list,
    "list_agents": _op_list_agents,
    "get": _op_get,
    "create": _op_create,
    "create_agent": _op_create_agent,
    "set_agent_model": _op_set_agent_model,
}


# ---- ops on one team -----------------------------------------------------------------------


def _op_update(ops, args, root, team) -> str:
    fields = {key: args.get(key) for key in ("name", "description") if args.get(key) is not None}
    if not fields:
        return "ERROR: op=update cần name hay description mới."
    return "Đã sửa nhóm.\n" + _team_line(ops, ops.update(root, team["team_id"], **fields))


def _op_archive(ops, args, root, team) -> str:
    ops.update(root, team["team_id"], status="archived")
    return (
        f"Đã lưu trữ nhóm {team['name']}: việc đang chờ của nhóm đã huỷ. "
        "Muốn mở lại dùng op=unarchive."
    )


def _op_unarchive(ops, args, root, team) -> str:
    ops.update(root, team["team_id"], status="active")
    return f"Đã mở lại nhóm {team['name']}."


def _op_delete(ops, args, root, team) -> str:
    if args.get("confirm") is not True:
        return (
            "ERROR: xoá nhóm không hoàn tác được. Chỉ gọi lại với confirm=true khi chủ đã nói rõ "
            f"là xoá nhóm '{team['name']}'."
        )
    if team["status"] != "archived":
        return (
            f"ERROR: nhóm '{team['name']}' chưa lưu trữ. Lưu trữ trước (op=archive), rồi mới "
            "xoá được."
        )
    ops.delete(root, team["team_id"])
    return f"Đã xoá hẳn nhóm {team['name']} cùng cuộc trò chuyện của nhóm."


def _op_add_member(ops, args, root, team) -> str:
    slug = _s(args.get("slug"))
    if not slug:
        return "ERROR: thiếu slug của trợ lý cần thêm."
    return "Đã thêm thành viên.\n" + _team_line(ops, ops.add_member(root, team["team_id"], slug))


def _op_remove_member(ops, args, root, team) -> str:
    key = ops.member_key(team, args.get("member") or args.get("slug"))
    return "Đã bỏ thành viên.\n" + _team_line(ops, ops.remove_member(root, team["team_id"], key))


def _op_set_leader(ops, args, root, team) -> str:
    who = args.get("member") or args.get("slug")
    key = ops.member_key(team, who) if _s(who) else None
    head = "Đã đổi trưởng nhóm.\n" if key else "Đã bỏ trưởng nhóm.\n"
    return head + _team_line(ops, ops.set_leader(root, team["team_id"], key))


_TEAM_OPS = {
    "update": _op_update,
    "archive": _op_archive,
    "unarchive": _op_unarchive,
    "delete": _op_delete,
    "add_member": _op_add_member,
    "remove_member": _op_remove_member,
    "set_leader": _op_set_leader,
}


def _do(op: str, args: dict, root: str, turn=None) -> str:
    ops = _ops()
    simple = _NO_TEAM_OPS.get(op)
    if simple is not None:
        return simple(ops, args, root)
    if op == "dispatch":
        # Who is asking is checked BEFORE the team lookup: a turn that is not the owner's learns
        # nothing more about the team.
        turn = team_dispatch.check_caller(turn)
    team = _find_team(ops, root, args.get("team"))
    if op == "dispatch":
        return _dispatch(ops, root, team, args, turn)
    if op == "job":
        return _job(ops, team, args)
    on_team = _TEAM_OPS.get(op)
    if on_team is None:
        return "ERROR: op không hợp lệ."
    return on_team(ops, args, root, team)


async def _run(args, ctx) -> str:
    args = args or {}
    op = _s(args.get("op")).lower()
    if op not in _OPS:
        return "ERROR: op phải là một trong: " + ", ".join(_OPS) + "."
    if not ctx.vault_root:
        return (
            "ERROR: chưa biết đang làm việc trên brain nào nên không thao tác nhóm được. "
            "Làm ở trang Nhóm trên dashboard, ở đó brain đã xác định rõ."
        )
    try:
        root = _ops().root(str(ctx.vault_root))
        # Read the running turn HERE, on the turn's own thread rather than the worker thread:
        # it carries who is handing out the job (op=dispatch).
        turn = turn_context.current() if turn_context is not None else None
        return await asyncio.to_thread(_do, op, args, root, turn)
    except _Fail as ex:
        return str(ex)
    except Exception as ex:  # noqa: BLE001 - store/rule errors go back to the model as text
        return _err_text(ex)


_ABOUT = (
    "Quản lý các nhóm chat của brain: tạo, sửa, lưu trữ, xoá nhóm; thêm hay bỏ trợ lý; chọn "
    "trưởng nhóm; tạo trợ lý mới (có thể đặt model riêng) rồi ghép vào nhóm. Chỉ dùng khi NGƯỜI "
    "DÙNG muốn có hoặc muốn đổi một nhóm; đừng tự lập nhóm khi họ chưa nhờ. "
    "op=list (các nhóm của brain), list_agents (trợ lý và model riêng), get (team). "
    "op=create: name, members (slug của trợ lý có sẵn), new_agents (trợ lý cần tạo mới: [{name, "
    "role, prompt, model, model_provider}]), leader (slug hay tên), description. Một lần gọi là "
    "tạo đủ trợ lý rồi lập nhóm. "
    "op=create_agent: name, role, prompt, model, model_provider; thêm team để ghép ngay vào "
    "nhóm, leader=true để làm trưởng nhóm. op=set_agent_model: slug, model (rỗng là dùng model "
    "chính), model_provider. "
    "op=update: team cùng name hay description. op=archive / unarchive: team. "
    "op=delete: chỉ với nhóm ĐÃ lưu trữ, và chỉ kèm confirm=true khi chủ nói rõ là xoá (không "
    "hoàn tác được). "
    "op=add_member: team và slug. op=remove_member / set_leader: team và member (slug). "
    "op=dispatch: GIAO MỘT VIỆC cho một nhóm có sẵn khi chủ nhờ nhóm làm: team và objective "
    "(việc cần làm, nói đủ ý), assignee (slug thành viên; bỏ trống thì trưởng nhóm tự điều "
    "phối), request_id (mã đối chiếu nếu có; gọi lại với cùng mã không tạo việc thứ hai). Khi "
    "xong, bị chặn hay cần chủ quyết, kết quả TỰ báo về khung chat đang hỏi. "
    "op=job: team và task (mã việc hay mã đối chiếu) -> trạng thái, kết quả, nghiệm thu (XONG "
    "khác với ĐẠT). "
    "team nhận mã nhóm hoặc tên nhóm. Model riêng: model là tên model (ví dụ sonnet, haiku, "
    "opus, gpt-5.5), model_provider là nơi chạy (anthropic-cli, openai-oauth, openrouter, ...); "
    "bỏ trống provider thì Naota tự suy ra."
)


def _params():
    def text(description):
        return {"type": "string", "description": description}

    agent_spec = {
        "type": "object",
        "properties": {
            key: {"type": "string"} for key in ("name", "role", "prompt", "model", "model_provider")
        },
    }
    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": list(_OPS)},
            "team": text("Mã nhóm (tm_...) hoặc tên nhóm"),
            "name": text("Tên nhóm (create/update) hoặc tên trợ lý (create_agent)"),
            "description": {"type": "string"},
            "members": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Slug của các trợ lý có sẵn",
            },
            "new_agents": {"type": "array", "items": agent_spec},
            "leader": {
                "description": "create: slug hay tên trưởng nhóm; create_agent: true để làm "
                "trưởng nhóm"
            },
            "slug": text("Slug của trợ lý (add_member, set_agent_model)"),
            "member": text("Slug hay mã của thành viên (remove_member, set_leader)"),
            "role": {"type": "string"},
            "prompt": {"type": "string"},
            "model": {"type": "string"},
            "model_provider": {"type": "string"},
            "include_archived": {"type": "boolean"},
            "confirm": {"type": "boolean", "description": "Chỉ true khi chủ nói rõ là xoá nhóm"},
            "client_req_id": {"type": "string"},
            "objective": text("dispatch: việc giao cho nhóm"),
            "assignee": text("dispatch: slug thành viên nhận việc (không bắt buộc)"),
            "request_id": text("dispatch/job: mã đối chiếu để không giao trùng"),
            "task": text("job: mã việc (t_...) hoặc mã đối chiếu"),
        },
        "required": ["op"],
    }


def register(ctx):
    ctx.register_tool(
        "naota_team",
        _ABOUT,
        _run,
        schema=_params(),
        min_mode="safe",
        emoji="👥",
    )
