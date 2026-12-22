"""System plugin `naota_team`: build and run team chats from chat, on any engine.

What it is for
==============
An owner should be able to type "set up a trial team of three assistants, each on a different
model" and get exactly that: the missing assistants created, the team formed, a leader picked.
The Teams page reaches the same store through `/teams/*`, but those routes sit behind the sign-in
gate, so a chat session used to steer a Playwright browser into them and hit 401 errors. This
tool instead calls `team_api.current()` in the server process: the very `TeamOps` object the
page routes use. Every rule a click goes through (members must be real assistants, locking,
cancelling pending jobs on archive, restarting them on unarchive) therefore applies here too.

Guard rails
===========
- No `vault_root` means a plain error. The brain is never guessed, as in `naota_task`.
- Delete works only on a team that is ALREADY archived and only with `confirm: true`, a flag the
  model may set only when the owner really said to delete.
- Runs at level `safe`: it writes assistant files and team records on this machine and touches
  nothing outside. It is owner only (`OWNER_ONLY_TOOLS`).
- op=dispatch hands an existing team one job for Naota Core, op=job reads that job back with its
  acceptance. `team_dispatch.py` holds the rules: the caller must be an owner turn or background
  work the owner scheduled, never a step inside a team job, and the place results are reported
  to is taken from the turn, not from anything the model passes.
"""

from __future__ import annotations

import asyncio

try:
    import turn_context
    import team_api
    import team_dispatch
except Exception:  # the plugin was imported without the server
    team_api = team_dispatch = turn_context = None

# Ops in the order the schema enum and the "op phải là" error list them.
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

_TEAMS_SHOWN = 30
_AGENTS_SHOWN = 80
_RESULT_CHARS = 4000
_NAME_SEARCH_LIMIT = 200

_NOT_READY = (
    "ERROR: bộ quản lý nhóm chưa sẵn sàng (máy chủ đang khởi động?). Thử lại sau vài giây, "
    "hoặc làm ở trang Nhóm trên dashboard."
)
_NO_BRAIN = (
    "ERROR: chưa biết đang làm việc trên brain nào nên không thao tác nhóm được. "
    "Làm ở trang Nhóm trên dashboard, ở đó brain đã xác định rõ."
)
_ACCEPTANCE_WORDS = {
    "pass": "ĐẠT (đã kiểm hay chủ xác nhận)",
    "pending": "chưa xác nhận đạt",
    "none": "nhóm không bật nghiệm thu",
}


class _Stop(Exception):
    """Raised with the exact reply for the model when an op cannot go on."""


def _clean(value) -> str:
    return str(value or "").strip()


def _team_ops():
    found = team_api.current() if team_api is not None else None
    if found is None:
        raise _Stop(_NOT_READY)
    return found


def _error_reply(exc: Exception) -> str:
    """Store and rule errors become text; team_api errors carry their own Vietnamese message."""
    if team_api is not None and isinstance(exc, team_api.OpError):
        return f"ERROR: {exc.vi}"
    return f"ERROR: {exc}"


def _frontmatter_models(root: str) -> dict:
    """{slug: (model, model_provider)} as written in each agents/*.md frontmatter.

    agents_meta only offers a guessed provider, so the real values are read from the files.
    Any failure leaves the map with whatever was read before it."""
    models: dict = {}
    try:
        from pathlib import Path

        from skill_router import read_frontmatter_only

        folder = Path(root) / "agents"
        if not folder.is_dir():
            return models
        for path in sorted(folder.glob("*.md")):
            meta = read_frontmatter_only(path)[0] or {}
            models[path.stem] = (_clean(meta.get("model")), _clean(meta.get("model_provider")))
    except Exception:
        pass
    return models


class _Session:
    """One tool call: the TeamOps object, the brain root, the arguments and the running turn."""

    def __init__(self, ops, root: str, args: dict, turn=None):
        self.ops = ops
        self.root = root
        self.args = args
        self.turn = turn

    # ---- shared helpers ------------------------------------------------------------------

    def arg(self, key: str) -> str:
        return _clean(self.args.get(key))

    def store(self):
        return self.ops.api.teams()

    def assistants(self) -> list:
        return list(self.ops.deps.agents_meta(self.root) or [])

    def roster(self, team: dict, models: dict | None = None) -> str:
        """`- name | mã id | status | members`, a member's own model shown when `models` is given."""
        people = []
        for member in self.store().members(team["team_id"]):
            slug = member.get("slug_at_join") or member["agent_key"]
            label = slug
            if member["agent_key"] == team.get("leader_key"):
                label += " (trưởng nhóm)"
            model = (models or {}).get(slug, ("", ""))[0]
            if model:
                label += f" [{model}]"
            people.append(label)
        listed = ", ".join(people) or "chưa có trợ lý"
        return f"- {team['name']} | mã {team['team_id']} | {team['status']} | {listed}"

    def roster_with_models(self, team: dict) -> str:
        return self.roster(team, _frontmatter_models(self.root))

    def find_team(self) -> dict:
        """The team named by the `team` argument: an id of this brain, else a unique name."""
        ref = self.arg("team")
        if not ref:
            raise _Stop("ERROR: thiếu team (mã nhóm hay tên nhóm). Dùng op=list để xem các nhóm.")
        if not self.ops.api.exists():
            raise _Stop("ERROR: brain này chưa có nhóm nào. Dùng op=create để tạo.")
        direct = self.store().get(ref)
        if direct and direct["brain_id"] == self.root:
            return direct
        everything = self.store().list_teams(
            self.root, limit=_NAME_SEARCH_LIMIT, include_archived=True
        )
        same_name = [t for t in everything if _clean(t.get("name")).lower() == ref.lower()]
        if len(same_name) == 1:
            return same_name[0]
        if not same_name:
            raise _Stop(
                f"ERROR: không có nhóm '{ref}' trong brain này. Dùng op=list để xem các nhóm."
            )
        choices = ", ".join(f"{t['team_id']} ({t['status']})" for t in same_name)
        raise _Stop(f"ERROR: có {len(same_name)} nhóm cùng tên '{ref}'. Dùng mã nhóm: " + choices)

    def make_assistant(self, spec: dict) -> str:
        """Create one assistant from {name, role, prompt, model, model_provider, tags}; its slug."""
        name = _clean(spec.get("name"))
        if not name:
            raise _Stop("ERROR: trợ lý mới cần name.")
        return self.ops.deps.admin.create_agent(
            self.root,
            name,
            _clean(spec.get("role")) or name,
            _clean(spec.get("prompt")),
            model=_clean(spec.get("model")),
            model_provider=_clean(spec.get("model_provider")),
            tags=spec.get("tags") or None,
        )

    def leader_slug(self, leader: str, members: list) -> str:
        """A leader may be named by an assistant's display name, even one created a moment ago.
        A name that matches exactly one assistant is turned into its slug; anything else passes."""
        if not leader or leader in members:
            return leader
        matches = [
            a["slug"] for a in self.assistants() if _clean(a.get("name")).lower() == leader.lower()
        ]
        return matches[0] if len(matches) == 1 else leader

    def member_key(self, team: dict, who):
        return self.ops.member_key(team, who)

    # ---- ops without a team argument -----------------------------------------------------

    def op_list(self) -> str:
        if not self.ops.api.exists():
            return "Brain này chưa có nhóm nào."
        teams = self.store().list_teams(
            self.root, limit=_TEAMS_SHOWN, include_archived=bool(self.args.get("include_archived"))
        )
        models = _frontmatter_models(self.root)
        if not teams:
            return (
                "Brain này chưa có nhóm nào (hoặc chỉ có nhóm đã lưu trữ: thêm include_archived=true)."
            )
        return "Nhóm của brain này:\n" + "\n".join(self.roster(t, models) for t in teams)

    def op_list_agents(self) -> str:
        models = _frontmatter_models(self.root)
        everyone = self.assistants()
        if not everyone:
            return "Brain này chưa có trợ lý nào. Dùng op=create_agent để tạo."
        rows = []
        for agent in everyone[:_AGENTS_SHOWN]:
            slug = agent["slug"]
            own_model = models.get(slug, ("", ""))[0] or "model chính"
            rows.append(
                f"- {slug} | {agent.get('name') or slug} | {agent.get('title') or ''} | {own_model}"
            )
        return "Trợ lý của brain này (slug | tên | vai | model riêng):\n" + "\n".join(rows)

    def op_get(self) -> str:
        team = self.find_team()
        text = self.roster_with_models(team)
        if team.get("description"):
            text += f"\nMô tả: {team['description']}"
        return text

    def op_create(self) -> str:
        specs = [s for s in (self.args.get("new_agents") or []) if isinstance(s, dict)]
        fresh = [self.make_assistant(spec) for spec in specs]
        members = [_clean(m) for m in (self.args.get("members") or []) if _clean(m)]
        members += fresh
        outcome = self.ops.create(
            self.root,
            self.root,
            self.args.get("name"),
            members,
            self.leader_slug(self.arg("leader"), members),
            self.arg("description"),
            self.arg("client_req_id"),
        )
        if outcome["duplicate"]:
            text = "Nhóm này đã có từ trước (cùng mã yêu cầu), không tạo thêm."
        else:
            text = "Đã tạo nhóm."
        if fresh:
            text += f" Trợ lý mới tạo: {', '.join(fresh)}."
        return f"{text}\n{self.roster_with_models(outcome['team'])}\nChủ mở trang Nhóm để nhắn vào nhóm."

    def op_create_agent(self) -> str:
        slug = self.make_assistant(self.args)
        model = self.arg("model")
        text = f"Đã tạo trợ lý '{slug}'"
        if model:
            text += f" với model {model}"
        text += "."
        if not self.arg("team"):
            return text
        team = self.find_team()
        self.ops.add_member(self.root, team["team_id"], slug)
        text += f" Đã thêm vào nhóm {team['name']}."
        if self.args.get("leader"):
            self.ops.set_leader(self.root, team["team_id"], self.member_key(team, slug))
            text += " Trợ lý này là trưởng nhóm."
        return text

    def op_set_agent_model(self) -> str:
        slug = self.arg("slug")
        if not slug:
            return "ERROR: thiếu slug của trợ lý."
        admin = self.ops.deps.admin
        provider = self.arg("model_provider")
        if provider and provider not in admin.providers():
            return "ERROR: model_provider không hợp lệ. Chọn một trong: " + ", ".join(
                admin.providers()
            )
        try:
            saved = admin.set_model(self.root, slug, self.arg("model"), provider)
        except FileNotFoundError:
            return f"ERROR: không có trợ lý '{slug}'. Dùng op=list_agents để xem."
        shown = saved["model"] or "dùng model chính"
        if saved["model_provider"]:
            shown += f" ({saved['model_provider']})"
        return f"Đã đặt model của '{slug}': {shown}."

    # ---- ops on one team -----------------------------------------------------------------

    def op_update(self) -> str:
        team = self.find_team()
        changes = {
            key: self.args[key]
            for key in ("name", "description")
            if self.args.get(key) is not None
        }
        if not changes:
            return "ERROR: op=update cần name hay description mới."
        return "Đã sửa nhóm.\n" + self.roster(self.ops.update(self.root, team["team_id"], **changes))

    def op_archive(self) -> str:
        team = self.find_team()
        self.ops.update(self.root, team["team_id"], status="archived")
        return (
            f"Đã lưu trữ nhóm {team['name']}: việc đang chờ của nhóm đã huỷ. "
            "Muốn mở lại dùng op=unarchive."
        )

    def op_unarchive(self) -> str:
        team = self.find_team()
        self.ops.update(self.root, team["team_id"], status="active")
        return f"Đã mở lại nhóm {team['name']}."

    def op_delete(self) -> str:
        team = self.find_team()
        name = team["name"]
        if self.args.get("confirm") is not True:
            return (
                "ERROR: xoá nhóm không hoàn tác được. Chỉ gọi lại với confirm=true khi chủ đã nói rõ "
                f"là xoá nhóm '{name}'."
            )
        if team["status"] != "archived":
            return (
                f"ERROR: nhóm '{name}' chưa lưu trữ. Lưu trữ trước (op=archive), rồi mới "
                "xoá được."
            )
        self.ops.delete(self.root, team["team_id"])
        return f"Đã xoá hẳn nhóm {name} cùng cuộc trò chuyện của nhóm."

    def op_add_member(self) -> str:
        team = self.find_team()
        slug = self.arg("slug")
        if not slug:
            return "ERROR: thiếu slug của trợ lý cần thêm."
        changed = self.ops.add_member(self.root, team["team_id"], slug)
        return "Đã thêm thành viên.\n" + self.roster(changed)

    def op_remove_member(self) -> str:
        team = self.find_team()
        key = self.member_key(team, self.args.get("member") or self.args.get("slug"))
        changed = self.ops.remove_member(self.root, team["team_id"], key)
        return "Đã bỏ thành viên.\n" + self.roster(changed)

    def op_set_leader(self) -> str:
        team = self.find_team()
        who = self.args.get("member") or self.args.get("slug")
        key = self.member_key(team, who) if _clean(who) else None
        changed = self.ops.set_leader(self.root, team["team_id"], key)
        prefix = "Đã đổi trưởng nhóm.\n" if key else "Đã bỏ trưởng nhóm.\n"
        return prefix + self.roster(changed)

    def op_dispatch(self) -> str:
        """Naota Core gives an existing team ONE job; results return to the chat that asked."""
        # The caller is vetted before the team is looked up, so a turn that is not the owner's
        # cannot even learn whether the team exists.
        turn = team_dispatch.check_caller(self.turn)
        team = self.find_team()
        sent = team_dispatch.dispatch(
            self.ops,
            self.root,
            team,
            self.args.get("objective") or self.args.get("description"),
            turn,
            assignee=_clean(self.args.get("assignee") or self.args.get("slug")),
            request_id=self.arg("request_id"),
        )
        if sent["created"]:
            opening = f"Đã giao việc cho nhóm {team['name']}."
        else:
            opening = "Việc này đã giao trước đó (cùng mã đối chiếu), KHÔNG tạo việc thứ hai."
        notes = [
            opening,
            f"Mã việc: {sent['task_id']}",
            f"Mã đối chiếu: {sent['correlation_id']}",
            "Trạng thái: " + team_dispatch.phase(sent["task"], None, team)[1],
        ]
        if sent["report_to"]:
            notes.append(
                "Nhóm làm xong, bị chặn hay cần chủ quyết thì Naota tự báo về đúng khung chat này "
                "(và hòm thư); không cần chờ hay hứa báo lại. Xem tiến độ: op=job với task là mã việc."
            )
        else:
            notes.append(
                "Không rõ khung chat để báo, nên kết quả về Naota Core của brain và hòm thư. "
                "Xem tiến độ: op=job."
            )
        if sent["quality"]:
            notes.append(
                "Nhóm bật nghiệm thu: việc chỉ tính ĐẠT khi qua kiểm hay chủ xác nhận trên thẻ; "
                "Naota không tự duyệt."
            )
        if sent["paused"]:
            notes.append(
                "CẢNH BÁO: nhóm đang tạm dừng nên việc NẰM CHỜ, chưa chạy. Nói rõ với chủ: bật lại "
                "nhóm ở trang Nhóm."
            )
        return "\n".join(notes)

    def op_job(self) -> str:
        team = self.find_team()
        task = team_dispatch.find(
            self.ops, team, self.args.get("task") or self.args.get("request_id")
        )
        view = team_dispatch.view(self.ops, team, task)
        acceptance = _ACCEPTANCE_WORDS[view["verdict"]]
        if view["acceptance_status"]:
            acceptance += f" ({view['acceptance_status']})"
        out = [
            f"Việc {view['task_id']} của nhóm {view['team']}: {view['title']}",
            f"Trạng thái: {view['line']}",
            f"Nghiệm thu: {acceptance}",
        ]
        if view["correlation_id"]:
            out.append(f"Mã đối chiếu: {view['correlation_id']}")
        if view["steps"]:
            out.append(
                "Các bước: "
                + "; ".join(
                    f"{s['agent_key'] or '-'} {s['kind']} {s['status']}" for s in view["steps"]
                )
            )
        if view["result"]:
            out.append("Kết quả:\n" + view["result"][:_RESULT_CHARS])
        return "\n".join(out)

    # ---- entry ---------------------------------------------------------------------------

    def perform(self, op: str) -> str:
        handler = getattr(self, f"op_{op}", None)
        if handler is None:
            return "ERROR: op không hợp lệ."
        return handler()


def _perform(op: str, args: dict, root: str, turn=None) -> str:
    """Runs on a worker thread: the team store does blocking file and database work."""
    return _Session(_team_ops(), root, args, turn).perform(op)


async def _run(args, ctx) -> str:
    args = args or {}
    op = _clean(args.get("op")).lower()
    if op not in _OPS:
        return "ERROR: op phải là một trong: " + ", ".join(_OPS) + "."
    if not ctx.vault_root:
        return _NO_BRAIN
    try:
        root = _team_ops().root(str(ctx.vault_root))
        # The turn is read here, on the caller's thread: the worker thread would not see it, and
        # op=dispatch needs it to know who is handing out the job.
        turn = turn_context.current() if turn_context is not None else None
        return await asyncio.to_thread(_perform, op, args, root, turn)
    except _Stop as stop:
        return str(stop)
    except Exception as exc:  # noqa: BLE001 - errors from the store and its rules go back as text
        return _error_reply(exc)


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


def _string(description: str | None = None) -> dict:
    field = {"type": "string"}
    if description:
        field["description"] = description
    return field


def _schema() -> dict:
    assistant_fields = ("name", "role", "prompt", "model", "model_provider")
    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": list(_OPS)},
            "team": _string("Mã nhóm (tm_...) hoặc tên nhóm"),
            "name": _string("Tên nhóm (create/update) hoặc tên trợ lý (create_agent)"),
            "description": _string(),
            "members": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Slug của các trợ lý có sẵn",
            },
            "new_agents": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {key: _string() for key in assistant_fields},
                },
            },
            "leader": {
                "description": "create: slug hay tên trưởng nhóm; create_agent: true để làm "
                "trưởng nhóm"
            },
            "slug": _string("Slug của trợ lý (add_member, set_agent_model)"),
            "member": _string("Slug hay mã của thành viên (remove_member, set_leader)"),
            "role": _string(),
            "prompt": _string(),
            "model": _string(),
            "model_provider": _string(),
            "include_archived": {"type": "boolean"},
            "confirm": {"type": "boolean", "description": "Chỉ true khi chủ nói rõ là xoá nhóm"},
            "client_req_id": _string(),
            "objective": _string("dispatch: việc giao cho nhóm"),
            "assignee": _string("dispatch: slug thành viên nhận việc (không bắt buộc)"),
            "request_id": _string("dispatch/job: mã đối chiếu để không giao trùng"),
            "task": _string("job: mã việc (t_...) hoặc mã đối chiếu"),
        },
        "required": ["op"],
    }


def register(ctx):
    ctx.register_tool("naota_team", _ABOUT, _run, schema=_schema(), min_mode="safe", emoji="👥")
