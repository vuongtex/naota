"""Naota's own plugin with two tools of an assistant whose Auto is on: `naota_goal` keeps a goal the
owner hands over, `naota_submit_deliverable` hands in a finished file for one.

Nobody watches the chat to decide that a message is a goal: the brain answering it has understood it
already, and calls the tool itself. The rules of a goal, the caller's identity (from the turn the host
runs, never from the model's arguments) and the answers are in `goal_tool` and `goal_intake`.

`_visible` only says whether the tools are offered; they check again for themselves. The per-brain
switch of older releases (`Naota/resonance.json`) opens nothing."""

from __future__ import annotations

from pathlib import Path


_NO_AGENT_MSG = 'ERROR: Chưa có trợ lý nào bật Cộng hưởng.'


def _brain_id(vault_root) -> str:
    if not vault_root:
        return ''
    return str(Path(vault_root).resolve())


def _visible(vault_root) -> bool:
    """Offer the tools? Inside a turn: its assistant has Auto on. Outside one: any assistant here does.
    Reads only, and never makes a goal store just to answer."""
    if not vault_root:
        return False
    try:
        from goal_host import calling_from, server_units

        brain = _brain_id(vault_root)
        with calling_from(brain):
            return server_units().service.intake.visible(brain)
    except Exception:  # noqa: BLE001
        return False


async def naota_goal(args, ctx):
    import asyncio

    from goal_host import calling_from, server_units

    vault = getattr(ctx, 'vault_root', None)
    if not vault or not _store_exists():
        return _NO_AGENT_MSG
    with calling_from(_brain_id(vault)):
        return await asyncio.to_thread(server_units().service.tool, dict(args or {}))


def _store_exists() -> bool:
    from config import STATE_DIR

    return Path(STATE_DIR, 'resonance.sqlite3').is_file()


def _text(description=None) -> dict:
    field = {'type': 'string'}
    if description:
        field['description'] = description
    return field


_SUBMIT_MSG = {
    'no_turn': (
        'Không xác định được lượt chat đang gọi (engine này chưa mang được ngữ cảnh lượt tới '
        'Naota).'
    ),
    'not_agent_turn': 'Chỉ nộp được trong cuộc trò chuyện với một trợ lý đã bật Cộng hưởng.',
    'invalid_content': 'content phải là toàn văn sản phẩm, không rỗng.',
    'path_rejected': (
        'Đường đích không nhận (ngoài brain, có . hay .., đuôi không phải .md/.txt, hay thư mục '
        'cấm).'
    ),
    'too_large': 'Sản phẩm quá 1MB.',
    'no_open_handoff': (
        'Lượt này không có mục tiêu nào đang chờ bàn giao (lập hay cập nhật mục tiêu bằng '
        'naota_goal trước).'
    ),
    'path_not_in_scope': 'Đường này không phải sản phẩm của mục tiêu trong lượt này.',
    'ambiguous_handoff': (
        'Có nhiều mục tiêu cùng đích trong lượt này; gửi kèm handoff do naota_goal trả.'
    ),
    'submission_conflict': 'Khoá nộp này đã dùng cho một nội dung khác.',
    'turn_closed': 'Lượt bàn giao đã đóng; không nhận lời nộp mới.',
    'grant_revoked': 'Chủ dự án đã thu hồi quyền của mục tiêu này.',
    'scope_decided': 'Chủ dự án đã quyết phạm vi; lượt này không nộp thêm được.',
    'revision_changed': 'Mục tiêu đã sang revision khác; nộp theo handoff mới.',
    'agent_changed': 'Công tắc trợ lý vừa đổi; không nhận lời nộp.',
    'storage_error': 'Naota chưa lưu được bản nộp; thử lại sau.',
}
_SUBMIT_STATUS = {
    'candidate': 'chờ host đăng vào file đích cuối lượt',
    'awaiting_scope': (
        'giữ làm NHÁP; file đích chưa được cho phép, chủ dự án bấm Cho phép thì Naota đăng đúng '
        'bản này'
    ),
    'published': 'đã đăng',
}


def _submit_failure(res) -> str:
    code = res.get('code') or 'storage_error'
    extra = ''
    if res.get('handoffs'):
        listed = ', '.join(f'{h["handoff"]} (mục tiêu {h["goal_id"]})' for h in res['handoffs'])
        extra = ' Các handoff: ' + listed
    return f'ERROR {code}: {_SUBMIT_MSG.get(code, code)}{extra}'


def _submit_receipt(res) -> str:
    status = res['status']
    replay = ' Đây là biên nhận cũ của cùng nội dung.' if res.get('replay') else ''
    return (
        f'Đã nhận bản nộp {res["submission_id"]} (sha256 {res["sha256"][:12]}, {res["size"]} '
        f'byte): {_SUBMIT_STATUS.get(status, status)}.{replay}'
        ' Không nói với người dùng là file đã được ghi cho tới khi host đăng xong.'
    )


async def naota_submit_deliverable(args, ctx):
    """A4 (mục 4.3): nộp TOÀN VĂN sản phẩm cho mục tiêu mà lượt này vừa lập hay cập nhật. Host tự
    đọc, băm, lưu bản nộp kèm biên nhận, rồi tự đăng vào đích ở cuối lượt nếu đã có quyền; chưa có
    quyền thì giữ làm nháp chờ chủ dự án. Model không tự chỉ định được mục tiêu, trợ lý hay quyền."""
    import resonance as R
    import resonance_store as RS
    import turn_context

    vault = getattr(ctx, 'vault_root', None)
    if not vault or not _store_exists():
        return _NO_AGENT_MSG
    brain = _brain_id(vault)
    deps = R.deps_for(brain)
    if deps is None:
        deps = RS.shared().units.deps(brain)
    # Ghi nháp, bằng chứng và SQLite chạy ở luồng phụ (thiết kế A4 mục 11) để event loop rảnh. Danh
    # tính lượt đọc NGAY tại đây rồi truyền theo, không trông vào việc chép ngữ cảnh sang luồng kia.
    import asyncio

    res = await asyncio.to_thread(
        R.submit_deliverable, turn_context.current(), dict(args or {}), deps
    )
    if not res.get('ok'):
        return _submit_failure(res)
    return _submit_receipt(res)


_SUBMIT_DESC = (
    'Nộp TOÀN VĂN sản phẩm của mục tiêu mà lượt này vừa lập hay cập nhật bằng naota_goal. Dùng '
    'thay cho ghi thẳng vào file đích: host tự lưu bản nộp có biên nhận, tự đăng vào file đích khi '
    'chủ dự án đã cho phép phạm vi, và không ghi đè file người dùng. path là đường sản phẩm của mục '
    'tiêu (tương đối trong brain), content là toàn bộ nội dung, handoff là mã naota_goal trả (bắt '
    'buộc khi lượt có nhiều mục tiêu cùng đích). Nộp lại cùng nội dung trả biên nhận cũ.'
)
_SUBMIT_SCHEMA = {
    'type': 'object',
    'properties': {
        'path': _text('Đường sản phẩm của mục tiêu, tương đối trong brain.'),
        'content': _text('Toàn văn sản phẩm.'),
        'handoff': _text('Mã bàn giao do naota_goal trả.'),
        'submission_key': _text('Khoá chống nộp trùng, không bắt buộc.'),
    },
    'required': ['path', 'content'],
}


def register(ctx):
    import goal_tool

    ctx.register_tool(
        name=goal_tool.NAME,
        description=goal_tool.DESCRIPTION,
        handler=naota_goal,
        min_mode=goal_tool.MIN_MODE,
        schema=goal_tool.SCHEMA,
        visible_fn=_visible,
    )
    ctx.register_tool(
        name='naota_submit_deliverable',
        description=_SUBMIT_DESC,
        handler=naota_submit_deliverable,
        min_mode='safe',
        schema=_SUBMIT_SCHEMA,
        visible_fn=_visible,
    )
