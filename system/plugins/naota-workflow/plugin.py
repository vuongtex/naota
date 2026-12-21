"""Bundled plugin: tool `naota_workflow`, read the history of workflow runs from ANY engine.

`server/workflow_runs.py` records every run of a workflow, yet the main brain had no way to
reach that store: asked "how did the workflow just go", Naota answered with nothing, which is
exactly the bug that was hit. This tool only READS (min_mode readonly), so it works in suggest
mode too. Starting a workflow is a Kanban job (naota_task with route wf:<slug>) or the Partners
page, not this tool.

The store keys runs by `_brain_key`, the brain's absolute resolved path, so `ctx.vault_root` is
resolved the same way here. With an empty `vault_root` the tool says so plainly instead of
silently reading another brain.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import localefmt
import workflow_runs

_LIST_MAX = 20
_LIST_DEFAULT = 10
# Size caps. API engines cut a tool result at 8000 characters, so the whole reply is trimmed to
# _WHOLE_CAP first (with a visible note) and the parts below keep room for one another.
_OUTPUT_CAP = 6000  # final result shown by op=show
_STEP_LIMIT = 12  # steps printed by op=show; workflows with dozens of steps do exist
_STEP_TASK_CAP = 300  # one step's task, a list entry rather than the full text
_STEP_ERROR_CAP = 400  # one step's error
_STEP_OUTPUT_CAP = 800  # one step's output
_ROW_ERROR_CAP = 200  # a run's error on its op=runs line, which lists many runs
_WHOLE_CAP = 7500


def _cat(s, n: int) -> str:
    return str(s or "")[:n]


def _cat_toan(s: str) -> str:
    """Trim the whole reply to the shared cap so one long failed run cannot crowd out the rest."""
    if len(s) > _WHOLE_CAP:
        return s[:_WHOLE_CAP] + "\n... (cắt bớt)"
    return s


def _khoa(ctx) -> str:
    return str(Path(ctx.vault_root).resolve())


def _gio(ts: float) -> str:
    # The Docker host runs on UTC, not Vietnam time. A bare datetime.fromtimestamp would follow
    # the system clock and print times shifted by the Vietnam offset on every VPS deploy, so the
    # owner's chosen timezone (localefmt) is attached explicitly.
    try:
        zone = localefmt.now().tzinfo
        return datetime.fromtimestamp(float(ts), tz=zone).strftime("%H:%M %d/%m")
    except Exception:
        return "?"


def _limit_of(args) -> int:
    try:
        wanted = int((args or {}).get("limit") or _LIST_DEFAULT)
    except Exception:
        return _LIST_DEFAULT
    return max(1, min(wanted, _LIST_MAX))


def _run_row(run) -> str:
    row = (
        f"- {_gio(run['started_at'])} · {run['name']} ({run['slug']}) · {run['nhan']}"
        f" · nguồn {run['source']} · id {run['id']}"
    )
    if run.get("output_tom_tat"):
        row += f"\n  {run['output_tom_tat']}"
    if run.get("error"):
        row += f"\n  lỗi: {_cat(run['error'], _ROW_ERROR_CAP)}"
    return row


def _liet_ke(args, ctx) -> str:
    if not ctx.vault_root:
        return "ERROR: chưa biết đang làm việc trên brain nào nên không xem được lịch sử."
    slug = str((args or {}).get("slug") or "").strip() or None
    runs = workflow_runs.get_store().gan_nhat(_khoa(ctx), slug=slug, limit=_limit_of(args))
    if not runs:
        which = f" của '{slug}'" if slug else ""
        return f"Chưa có lần chạy quy trình nào{which}."
    rows = [_run_row(run) for run in runs]
    rows.append("Xem đủ một lần: op=show với id ở trên.")
    return _cat_toan("\n".join(rows))


def _verdict(step) -> str:
    checked = step.get("verified")
    if checked is None:
        return ""
    return " · kiểm chứng đạt" if checked else " · kiểm chứng CHƯA đạt"


def _step_lines(step):
    number = int(step.get("i", 0)) + 1
    agent = step.get("agent") or "?"
    task = _cat(step.get("task"), _STEP_TASK_CAP)
    yield f"Bước {number} · {agent}{_verdict(step)}: {task}"
    if step.get("output"):
        yield "  -> " + str(step["output"])[:_STEP_OUTPUT_CAP]
    if step.get("error"):
        yield "  lỗi: " + _cat(step["error"], _STEP_ERROR_CAP)


def _xem(args, ctx) -> str:
    run_id = str((args or {}).get("id") or "").strip()
    if not run_id:
        return "ERROR: op=show cần id của lần chạy (lấy từ op=runs)."
    run = workflow_runs.get_store().lay(run_id)
    if not run:
        return f"ERROR: không có lần chạy id {run_id}."
    header = f"{run['name']} ({run['slug']}) · {run['nhan']} · bắt đầu {_gio(run['started_at'])}"
    if run.get("finished_at"):
        header += f" · xong {_gio(run['finished_at'])}"
    lines = [header, f"Đầu vào: {run['input'] or '(trống)'}"]
    steps = run.get("steps") or []
    # A long workflow, each step maybe carrying a long error, would blow the shared cap if listed
    # in full; print the first _STEP_LIMIT and say how many remain, like op=runs does.
    for step in steps[:_STEP_LIMIT]:
        lines.extend(_step_lines(step))
    hidden = len(steps) - _STEP_LIMIT
    if hidden > 0:
        lines.append(f"... (+{hidden} bước nữa)")
    if run.get("error"):
        lines.append(f"Lỗi: {run['error']}")
    final = str(run.get("output") or "")[:_OUTPUT_CAP] or "(không có)"
    lines.append("Kết quả cuối:\n" + final)
    return _cat_toan("\n".join(lines))


async def _chay(args, ctx) -> str:
    op = str((args or {}).get("op") or "").strip().lower()
    if op == "runs":
        return _liet_ke(args, ctx)
    if op == "show":
        return _xem(args, ctx)
    return "ERROR: op phải là 'runs' (liệt kê lần chạy) hoặc 'show' (xem một lần)."


_ABOUT = (
    "Xem lịch sử các lần chạy quy trình (workflow). op=runs: những lần chạy gần đây, mới nhất "
    "lên trước, lọc theo slug nếu truyền, limit mặc định 10. op=show: toàn bộ một lần chạy (đầu "
    "vào, từng bước, kết quả) theo id. Gọi khi người dùng hỏi quy trình vừa chạy thế nào, kết "
    "quả lần trước ra sao, hay quy trình nào đang đợi duyệt. Chỉ đọc; muốn chạy quy trình thì "
    "dùng naota_task với route wf:<slug> hoặc vào trang Cộng sự."
)


def register(ctx):
    ctx.register_tool(
        "naota_workflow",
        _ABOUT,
        _chay,
        schema={
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["runs", "show"]},
                "slug": {"type": "string", "description": "Chỉ lấy một quy trình (op=runs)"},
                "limit": {"type": "integer", "description": "Số lần chạy nhiều nhất (op=runs)"},
                "id": {"type": "string", "description": "Mã lần chạy (op=show)"},
            },
            "required": ["op"],
        },
        min_mode="readonly",
        emoji="🧾",
    )
