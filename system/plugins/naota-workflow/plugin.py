"""Bundled plugin `naota-workflow`: look back at workflow runs from whichever engine is answering.

Every run of a workflow is written down by `server/workflow_runs.py`, but until this tool the
main brain could not read that record, so "quy trình vừa chạy thế nào?" got an empty answer.
The tool is read-only (min_mode readonly) and therefore also works in suggest mode. Starting a
workflow happens elsewhere: a Kanban job (naota_task, route wf:<slug>) or the Partners page.

Runs are filed under the brain's absolute resolved path (`_brain_key` in the store), so the
context's vault_root is resolved the same way before any lookup. A turn with no vault_root gets
a plain error rather than a peek at some other brain's history.
"""

from __future__ import annotations

from pathlib import Path
from datetime import datetime

import localefmt
import workflow_runs

TOOL_NAME = "naota_workflow"

DESCRIPTION = (
    "Xem lịch sử các lần chạy quy trình (workflow). op=runs: những lần chạy gần đây, mới nhất "
    "lên trước, lọc theo slug nếu truyền, limit mặc định 10. op=show: toàn bộ một lần chạy (đầu "
    "vào, từng bước, kết quả) theo id. Gọi khi người dùng hỏi quy trình vừa chạy thế nào, kết "
    "quả lần trước ra sao, hay quy trình nào đang đợi duyệt. Chỉ đọc; muốn chạy quy trình thì "
    "dùng naota_task với route wf:<slug> hoặc vào trang Cộng sự."
)

RUNS_DEFAULT = 10
RUNS_MAX = 20

# Text budget. API engines cut a tool result at 8000 characters, so the complete reply stops at
# REPLY_CAP (with a visible marker) and each part below is kept small enough to leave room.
REPLY_CAP = 7500
FINAL_OUTPUT_CAP = 6000  # the run's final result in op=show
STEPS_SHOWN = 12  # op=show lists this many steps; some workflows have dozens
STEP_TASK_CAP = 300
STEP_OUTPUT_CAP = 800
STEP_ERROR_CAP = 400
ROW_ERROR_CAP = 200  # error on one op=runs line, where many runs share the space


def _shorten(value, limit: int) -> str:
    return str(value or "")[:limit]


def _fit(reply: str) -> str:
    """Keep the whole reply under REPLY_CAP so one noisy run cannot push the others out."""
    if len(reply) <= REPLY_CAP:
        return reply
    return reply[:REPLY_CAP] + "\n... (cắt bớt)"


def _gio(ts) -> str:
    """Clock time of a run in the owner's chosen zone.

    Servers in Docker keep UTC. A plain datetime.fromtimestamp would use that system clock and
    every VPS deploy would print times off by the Vietnam offset, so the zone comes from
    localefmt instead.
    """
    try:
        moment = datetime.fromtimestamp(float(ts), tz=localefmt.now().tzinfo)
        return moment.strftime("%H:%M %d/%m")
    except Exception:
        return "?"


def _brain_key(ctx) -> str:
    return str(Path(ctx.vault_root).resolve())


def _how_many(request: dict) -> int:
    try:
        wanted = int(request.get("limit") or RUNS_DEFAULT)
    except Exception:
        return RUNS_DEFAULT
    return min(max(wanted, 1), RUNS_MAX)


def _run_line(run) -> str:
    parts = [
        f"- {_gio(run['started_at'])} · {run['name']} ({run['slug']}) · {run['nhan']}"
        f" · nguồn {run['source']} · id {run['id']}"
    ]
    if run.get("output_tom_tat"):
        parts.append(f"  {run['output_tom_tat']}")
    if run.get("error"):
        parts.append("  lỗi: " + _shorten(run["error"], ROW_ERROR_CAP))
    return "\n".join(parts)


def _list_runs(request: dict, ctx) -> str:
    if not ctx.vault_root:
        return "ERROR: chưa biết đang làm việc trên brain nào nên không xem được lịch sử."
    only = str(request.get("slug") or "").strip() or None
    found = workflow_runs.get_store().gan_nhat(_brain_key(ctx), slug=only, limit=_how_many(request))
    if not found:
        suffix = f" của '{only}'" if only else ""
        return f"Chưa có lần chạy quy trình nào{suffix}."
    lines = [_run_line(run) for run in found]
    lines.append("Xem đủ một lần: op=show với id ở trên.")
    return _fit("\n".join(lines))


def _check_mark(step) -> str:
    verified = step.get("verified")
    if verified is None:
        return ""
    return " · kiểm chứng đạt" if verified else " · kiểm chứng CHƯA đạt"


def _step_block(step) -> list:
    title = (
        f"Bước {int(step.get('i', 0)) + 1} · {step.get('agent') or '?'}{_check_mark(step)}: "
        + _shorten(step.get("task"), STEP_TASK_CAP)
    )
    block = [title]
    if step.get("output"):
        block.append("  -> " + str(step["output"])[:STEP_OUTPUT_CAP])
    if step.get("error"):
        block.append("  lỗi: " + _shorten(step["error"], STEP_ERROR_CAP))
    return block


def _show_run(request: dict, ctx) -> str:
    wanted = str(request.get("id") or "").strip()
    if not wanted:
        return "ERROR: op=show cần id của lần chạy (lấy từ op=runs)."
    run = workflow_runs.get_store().lay(wanted)
    if not run or str(run.get("brain") or "") != _brain_key(ctx):
        return f"ERROR: không có lần chạy id {wanted}."
    title = f"{run['name']} ({run['slug']}) · {run['nhan']} · bắt đầu {_gio(run['started_at'])}"
    if run.get("finished_at"):
        title += f" · xong {_gio(run['finished_at'])}"
    lines = [title, f"Đầu vào: {run['input'] or '(trống)'}"]
    # Listing every step of a long workflow, each perhaps with a long error, would blow the
    # budget; show the first STEPS_SHOWN and count the rest, the way op=runs trims its list.
    steps = run.get("steps") or []
    for step in steps[:STEPS_SHOWN]:
        lines += _step_block(step)
    if len(steps) > STEPS_SHOWN:
        lines.append(f"... (+{len(steps) - STEPS_SHOWN} bước nữa)")
    if run.get("error"):
        lines.append(f"Lỗi: {run['error']}")
    final = str(run.get("output") or "")[:FINAL_OUTPUT_CAP]
    lines.append("Kết quả cuối:\n" + (final or "(không có)"))
    return _fit("\n".join(lines))


_ACTIONS = {"runs": _list_runs, "show": _show_run}


async def _handle(args, ctx) -> str:
    request = args or {}
    action = _ACTIONS.get(str(request.get("op") or "").strip().lower())
    if action is None:
        return "ERROR: op phải là 'runs' (liệt kê lần chạy) hoặc 'show' (xem một lần)."
    return action(request, ctx)


def _arguments() -> dict:
    fields = {
        "op": {"type": "string", "enum": list(_ACTIONS)},
        "slug": {"type": "string", "description": "Chỉ lấy một quy trình (op=runs)"},
        "limit": {"type": "integer", "description": "Số lần chạy nhiều nhất (op=runs)"},
        "id": {"type": "string", "description": "Mã lần chạy (op=show)"},
    }
    return {"type": "object", "properties": fields, "required": ["op"]}


def register(ctx):
    ctx.register_tool(
        TOOL_NAME, DESCRIPTION, _handle, schema=_arguments(), min_mode="readonly", emoji="🧾"
    )
