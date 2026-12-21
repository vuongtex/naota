"""Bundled plugin: let the owner steer background work in plain chat (10/11/2026).

Each background job picks its model from its own track record (server/job_scorecard.py) and
there is deliberately no settings screen for that. The owner just talks: "tiết kiệm token giúp
anh", "việc gửi báo cáo phải thật chắc", "báo cáo sáng nay sai rồi". This tool turns such a
sentence into a standing intent or a mark on that job's scorecard; `server/job_tune.py` does it.

Only the owner gets it (it is in `mcp_hub.OWNER_ONLY_TOOLS`), so customer bots never see it.
"""

from __future__ import annotations

import asyncio

import job_tune

_LEVELS = ["save", "balanced", "sure"]

_ABOUT = (
    "Điều chỉnh cách các việc nền (tự học, nhắc hẹn, loop, Kanban) tự chọn model, theo đúng lời "
    "NGƯỜI DÙNG nói trong chat. Gọi khi người dùng kêu tốn token hoặc nhanh hết hạn mức, muốn "
    "tiết kiệm, muốn việc làm kỹ hơn hay chắc hơn, hỏi một việc nền đang chạy model nào và lý do, "
    "khen hoặc chê kết quả của một việc nền, hoặc dặn Naota cách tự học. "
    "op=status: xem ý định chung, model mỗi việc đang dùng cùng số lần chạy và số lần hỏng, và "
    "những thay đổi gần đây. "
    "op=intent {level, job?}: lưu ý định. level=save là ưu tiên tiết kiệm, balanced là để Naota "
    "tự cân, sure là ưu tiên chắc chắn. Bỏ trống job thì áp cho mọi việc nền, có job thì chỉ "
    "việc đó. "
    "op=feedback {job, good, note?}: người dùng báo một việc làm sai (good=false, lần sau việc "
    "đó lên model mạnh hơn một bậc) hoặc làm đúng (good=true). "
    "op=teach {text}: người dùng dặn một điều về CÁCH TỰ HỌC (ví dụ 'đừng ghi doanh thu từng "
    "ngày thành ghi nhớ', 'chỉ ghi nhớ quyết định đã chốt'); Naota Core cất bài học đó và mọi "
    "lượt tự học đều đọc nó trước. "
    "op=set {knob, value}: đặt thẳng giá trị cho một núm mà Naota Core đang tự chỉnh (tên núm "
    "xem ở op=status). Người dùng bảo thôi ghim công cụ thì đặt tools.pin_limit về 0; hỏi đang "
    "ghim công cụ nào thì xem op=status. "
    "op=undo {id}: trả lại một thay đổi cũ (id lấy ở op=status, là số hoặc dạng k12). "
    "job là tên việc theo cách người dùng gọi; khớp nhiều việc thì hỏi lại cho rõ. Chỉ dùng khi "
    "người dùng nói về việc nền, không dùng cho câu trả lời trong chat."
)


def _params():
    """JSON schema of the tool's arguments; `op` lists exactly what job_tune accepts."""
    return {
        "type": "object",
        "properties": {
            "op": {"type": "string", "enum": list(job_tune.OPS)},
            "level": {"type": "string", "enum": list(_LEVELS)},
            "job": {
                "type": "string",
                "description": "tên việc theo cách người dùng gọi, hoặc mã việc lấy từ op=status",
            },
            "good": {"type": "boolean"},
            "note": {"type": "string", "description": "điều người dùng khen hoặc chê"},
            "text": {"type": "string", "description": "một câu ngắn về cách tự học"},
            "knob": {
                "type": "string",
                "description": "tên núm, ví dụ learn.min_turns hay tools.pin_limit",
            },
            "value": {"type": "integer"},
            "id": {"type": "string", "description": "mã thay đổi muốn trả lại, ví dụ 7 hay k12"},
        },
        "required": ["op"],
    }


def register(ctx):
    ctx.register_tool(
        "naota_tune",
        _ABOUT,
        _run,
        schema=_params(),
        min_mode="safe",
        emoji="🎚️",
    )


async def _run(args, ctx) -> str:
    vault = getattr(ctx, "vault_root", "") or ""
    return await asyncio.to_thread(job_tune.run, args or {}, vault)
