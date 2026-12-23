"""Registers the naota_team tool. Loads without a server; calls then answer "not ready"."""

NOT_READY = "ERROR: Phần team của máy chủ chưa sẵn sàng, thử lại sau ít phút."

DESCRIPTION = """Quản lý team trợ lý AI và giao việc cho team, dùng được từ mọi khung chat.

Xem: list (các team), get (một team), list_agents (các trợ lý), job (một việc đã giao tới đâu).
Lập và sửa: create (kèm new_agents để tạo luôn trợ lý chưa có), create_agent, update, add_member, \
remove_member, set_leader, set_agent_model, archive, unarchive, delete.
Giao việc: dispatch. Không nêu assignee thì trưởng nhóm điều phối.

Quy tắc:
- Chỉ lập hay đổi team, trợ lý khi chủ muốn vậy. Chủ mới hỏi thì chỉ trả lời.
- delete xoá hẳn team: chỉ gọi khi chủ nói rõ là xoá, team đã lưu trữ, và kèm confirm true.
- dispatch xong thì kết quả TỰ VỀ khung chat này. Đừng hứa ngồi chờ hay theo dõi, đừng gọi job \
liên tục để đợi. Nói cho chủ biết đã giao việc nào, cho team nào.
- Gọi lại vì rớt mạng thì giữ nguyên request_id (dispatch) hay client_req_id (create).
- "Xong" khác "đạt": xong là team báo đã làm, đạt là đã qua nghiệm thu hay chủ đã nhận. Đừng nói \
đạt khi lời đáp chưa nói đạt.
- team nhận tên hay mã tm_...; trùng tên thì hỏi lại chủ, đừng tự chọn.
- Lời đáp bắt đầu bằng ERROR nghĩa là chưa làm được: nói thật và làm theo gợi ý trong đó."""


def text(about=None):
    return {"type": "string", **({"description": about} if about else {})}


AGENT = {"name": text(), "role": text(), "prompt": text(), "model": text(),
         "model_provider": text(), "tags": {"type": "array", "items": {"type": "string"}}}

SCHEMA = {
    "type": "object",
    "required": ["op"],
    "properties": {
        "op": {"type": "string", "enum": [
            "list", "get", "list_agents", "job", "create", "create_agent", "update", "add_member",
            "remove_member", "set_leader", "set_agent_model", "archive", "unarchive", "delete",
            "dispatch"]},
        "team": text("Tên hoặc mã team"),
        "name": text("Tên team hay trợ lý"),
        "description": text("Mô tả team"),
        "members": {"type": ["array", "string"], "items": {"type": "string"},
                    "description": "create: slug trợ lý có sẵn"},
        "new_agents": {"type": "array", "description": "create: trợ lý cần tạo mới",
                       "items": {"type": "object", "properties": AGENT, "required": ["name"]}},
        "leader": {"type": ["string", "boolean"],
                   "description": "create: slug hay tên trưởng nhóm; create_agent: true/false"},
        "slug": text("Slug trợ lý"),
        "member": text("Thành viên, bằng slug hay tên"),
        "role": text("Vai của trợ lý"),
        "prompt": text("Lời dặn trợ lý"),
        "model": text("Bỏ trống ở set_agent_model là dùng model chính"),
        "model_provider": text(),
        "tags": {"type": ["array", "string"], "items": {"type": "string"}},
        "include_archived": {"type": "boolean"},
        "confirm": {"type": "boolean", "description": "delete: true khi chủ đã nói rõ"},
        "client_req_id": text("create: mã chống tạo trùng"),
        "objective": text("dispatch: việc cần làm, viết đủ ý"),
        "assignee": text("dispatch: người nhận"),
        "request_id": text("Mã đối chiếu của việc"),
        "task": text("job: mã việc"),
    },
}


async def naota_team(args, ctx):
    try:
        import team_tool
    except ImportError:
        return NOT_READY
    return await team_tool.handle(args or {}, getattr(ctx, "vault_root", None))


def register(ctx):
    ctx.register_tool(name="naota_team", description=DESCRIPTION, handler=naota_team,
                      schema=SCHEMA, min_mode="safe", emoji="👥")
