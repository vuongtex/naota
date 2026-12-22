"""Plugin có sẵn của Naota: hai tool `naota_goal` và `naota_submit_deliverable` (Cộng hưởng, M2).

Ai quyết định lập mục tiêu
--------------------------
Không có model nào đứng ngoài để chấm từng tin nhắn. Bộ não đang trả lời tin đó đã hiểu nó rồi, và
cũng đã tự quyết giao việc nền bằng `naota_task`. Vậy câu hỏi "việc này có cần theo tiếp sau lượt
chat không" cũng để bộ não trả lời, bằng cách gọi tool này, chứ không dò theo từ khoá.

Phần host lo, vì code làm chắc hơn model
----------------------------------------
- Đề xuất được soát theo SMART (`resonance.validate_proposal`): câu căn cứ phải đúng là lời người
  dùng, phải có tiêu chí kiểm được và có chân trời. Hạn chót hay chỉ tiêu không có căn cứ thì bị sửa.
- Lượt đang gọi được nhận ra từ ngữ cảnh lượt mà host gắn (`turn_context`, A1): phiên, id tin và
  agent của phiên. Engine chạy chung tiến trình đọc thẳng ngữ cảnh; engine CLI gửi khoá
  `X-Naota-Turn` qua hub. Thiếu ngữ cảnh, lượt không thuộc agent nào, hay agent chưa bật Cộng hưởng
  thì tool từ chối trước khi chạm vào kho. Không bao giờ đoán "chắc là lượt duy nhất của brain".
- Mỗi tin nhắn chỉ sinh một mục tiêu. Cập nhật phải đưa đúng `expected_revision`. Mục tiêu thuộc về
  agent của lượt, nên list và update không nhìn thấy mục tiêu của agent khác.

Còn lại
-------
`visible_fn` chỉ quyết tool có hiện ra không: trong lượt thì xét agent của lượt, ngoài lượt thì xét
brain có agent nào đang bật. Cửa chặn thật nằm trong handler. Công tắc cũ theo brain
(`Naota/resonance.json`) không còn mở được tool.

Từ M3, mục tiêu được làm tiếp ở NỀN (resonance.advance chạy qua scheduler) trong hạn mức lượt gọi
riêng. Kết quả, việc chờ người dùng xác nhận, hay lý do phải dừng đều tự về đúng khung chat. Lời
trả về dặn bộ não nói đúng như vậy và không hứa giờ giấc. Bộ chạy nền chỉ có lời người dùng và khung
mục tiêu, không đọc được file hay dữ liệu nào khác.
"""

from __future__ import annotations

from pathlib import Path

_NOTE = (
    'Lưu ý: mục tiêu sẽ được Naota làm tiếp ở NỀN từng bước, trong hạn mức {budget} lượt gọi '
    'model; kết quả, việc cần người dùng xác nhận hay lý do phải dừng tự hiện trong khung chat '
    'này. Nói đúng như vậy, đừng hứa thời điểm cụ thể. Bộ thực thi nền chỉ có lời người dùng và '
    'khung mục tiêu, KHÔNG đọc được file hay dữ liệu khác: phần cần dữ liệu thì làm ngay trong '
    'lượt này.'
)
_PLAIN = ' Không lập mục tiêu; trả lời người dùng bình thường.'

# Các trường đề xuất được chuyển cho validator. remove_targets không còn trong schema (M2 chưa cho
# bỏ chỉ tiêu người dùng), nhưng lời gọi cũ vẫn có thể gửi: chuyển tiếp để validator báo "chưa hỗ
# trợ", thay vì âm thầm bỏ qua.
_PROPOSAL_FIELDS = (
    'understanding',
    'criteria',
    'relevant_quote',
    'horizon',
    'stage',
    'mode',
    'assumptions',
    'constraints',
    'targets',
    'open_questions',
    'guards',
    'remove_targets',
)
_OPS = ('create', 'update', 'list')
_NO_AGENT_MSG = 'ERROR: Chưa có trợ lý nào bật Cộng hưởng.'
_AGENT_FLIPPED = 'ERROR: Cộng hưởng của trợ lý này vừa tắt hoặc đổi ({e}).'
_LIST_SHOWN = 10


def _brain_id(vault_root) -> str:
    if not vault_root:
        return ''
    return str(Path(vault_root).resolve())


def _store_exists() -> bool:
    from config import STATE_DIR

    return Path(STATE_DIR, 'resonance.sqlite3').is_file()


def _no_model(session, turn):
    """Bộ máy model của lời gọi tạo mục tiêu: tool không bao giờ gọi model."""
    return None, {'blocked': 'tool không gọi model'}


def _quiet_model(session, turn):
    """Bộ máy model dự phòng khi nộp sản phẩm mà brain chưa có deps riêng."""
    return None, {}


def _visible(vault_root) -> bool:
    """Có nên hiện tool không. Trong lượt: lượt phải thuộc một agent đang bật. Ngoài lượt (danh sách
    chung của hub): brain có ít nhất một agent bật. Không tạo kho chỉ để trả lời câu này."""
    if not vault_root:
        return False
    try:
        from resonance import agent_gate
        from turn_context import current as current_turn
        import resonance_store as RS

        if not _store_exists():
            return False
        brain, store = _brain_id(vault_root), RS.shared()
        turn = current_turn()
        if turn is None:
            # Hub-wide listing: one switched-on, active agent in this brain is enough.
            return any(a['enabled'] and a['status'] == 'active' for a in store.agents(brain))
        key = (turn.get('agent') or {}).get('key')
        # Inside a turn: only an agent whose gate reports no reason to block sees the tool.
        return bool(key) and not agent_gate(store, brain, key)[1]
    except Exception:  # noqa: BLE001
        return False


def _proposal(args: dict) -> dict:
    return {field: args.get(field) for field in _PROPOSAL_FIELDS if field in args}


def _when(ts) -> str:
    try:
        import time

        return time.strftime('%Y-%m-%d %H:%M', time.localtime(float(ts)))
    except Exception:  # noqa: BLE001
        return '?'


def _horizon_text(horizon) -> str:
    kind = horizon.get('kind')
    if kind == 'deadline':
        return f'hạn {_when(horizon.get("at"))} (người dùng nêu: "{horizon.get("quote")}")'
    if kind == 'review':
        return f'mốc xem lại nội bộ {_when(horizon.get("at"))}, KHÔNG phải hạn của người dùng'
    if kind == 'event':
        return f'chờ sự kiện: {horizon.get("event")}'
    return 'duy trì cho tới khi người dùng dừng'


def _joined(label: str, items) -> list:
    """Một dòng "nhãn: a; b; c", hoặc không dòng nào khi danh sách rỗng."""
    return [label + '; '.join(items)] if items else []


def _summary(g, head: str) -> str:
    criteria = '; '.join(f'{c["id"]} {c["description"]} [{c["evaluator"]}]' for c in g.criteria)
    out = [
        f'{head} {g.id} (revision {g.revision}, stage {g.stage}, mode {g.mode}).',
        f'Cách hiểu: {g.understanding or "(chưa rõ, đang ở bước khám phá)"}',
        'Tiêu chí: ' + criteria,
        f'Chân trời: {_horizon_text(g.horizon or {})}',
    ]
    targets = [f'{t.get("text")} ("{t.get("quote")}")' for t in g.targets or ()]
    guards = [f'{x.get("id")} {x.get("description")}' for x in g.guards or ()]
    out += _joined('Chỉ tiêu người dùng nêu: ', targets)
    out += _joined('Giả định: ', g.assumptions)
    out += _joined('Ràng buộc của người dùng: ', g.constraints)
    out += _joined('Câu hỏi còn mở (chỉ hỏi nếu thật cần): ', g.open_questions)
    out += _joined('Guard (host tự kiểm định kỳ, nhảy thì dừng mục tiêu): ', guards)
    out.append(_NOTE.format(budget=g.budget_calls))
    return '\n'.join(out)


def _hold_until() -> float:
    """Mục tiêu lập hay sửa trong lượt chat: lịch việc nền chờ tới lúc host bàn giao ở cuối lượt
    (review pilot lần 3), để việc nền không chen ngang khi bộ não còn đang viết. Lượt bị cắt ngang
    thì lịch tự tới hạn sau HANDOFF_HOLD_S."""
    import time

    import resonance as R

    return time.time() + R.HANDOFF_HOLD_S


def _scope_lines(state, path) -> list:
    if state == 'granted':
        return [f'Phạm vi ghi: đã được cho phép với {path}.']
    if state == 'pending':
        return [
            'Phạm vi ghi: CHƯA được cho phép. Thẻ mục tiêu sẽ hỏi chủ dự án có cho ghi vào '
            f'{path} không. Nói đúng như vậy; đừng nói đã ghi hay sẽ tự ghi. Bản bạn nộp bây giờ '
            'chỉ được giữ làm nháp; chủ dự án bấm Cho phép thì Naota đăng đúng bản đó.'
        ]
    if state in ('revoked', 'denied', 'missing'):
        return ['Phạm vi ghi: không có quyền ghi lúc này (chủ dự án đã thu hồi hay chưa cho phép).']
    return []


def _scope_note(store, p, g, mref: str) -> str:
    """A4: phạm vi ghi của revision này và mã bàn giao (`handoff`) của lượt, để bộ não nộp sản phẩm
    qua naota_submit_deliverable và nói ĐÚNG với người dùng. Lời chat không bao giờ cấp quyền ghi:
    đích mới luôn chờ chủ dự án bấm Cho phép trên thẻ."""
    try:
        import resonance as R

        scope = store.scope_state(p, g.id)
        binding = store.turn_binding(p, g.id, g.revision, mref)
    except Exception:  # noqa: BLE001
        return ''
    path = R._deliverable_rel(g)
    lines = _scope_lines(scope.get('state'), path)
    if path and binding is not None and binding.get('status') == 'live':
        lines.append(
            f'Mã bàn giao của lượt này: handoff={binding["id"]}. Muốn nộp sản phẩm thì gọi '
            f'naota_submit_deliverable với path={path}, content là TOÀN VĂN, và handoff này. '
            'Không Write thẳng vào file đích.'
        )
    if not lines:
        return ''
    return '\n' + '\n'.join(lines)


def _turn(vault_root):
    """Ai đang gọi, lấy RIÊNG từ ngữ cảnh lượt do host gắn. Trả bộ
    (store, agent, session_id, msg_id, user_text, authority_seq) hoặc một chuỗi lỗi. Agent và phiên
    không bao giờ lấy từ tham số model gửi. Lời người dùng đọc từ sổ lượt theo ĐÚNG khoá của ngữ cảnh
    (web:<phiên>, id tin), tức đúng bản lời host đã dùng cho lượt này."""
    from luot_dang_chay import loi_cua_luot
    from resonance import agent_gate
    from turn_context import current as current_turn
    import resonance_store as RS

    turn = current_turn()
    if turn is None:
        return (
            'ERROR: Không xác định được lượt chat đang gọi tool (engine này chưa mang được ngữ '
            'cảnh lượt tới Naota).' + _PLAIN
        )
    agent = turn.get('agent') or {}
    if not agent.get('key'):
        return (
            'ERROR: Cộng hưởng chỉ dùng trong cuộc trò chuyện với một trợ lý đã bật Cộng hưởng '
            '(trang Cộng sự).' + _PLAIN
        )
    session = str(turn.get('session_id') or '')
    message = int(turn.get('message_id') or 0)
    if not session or message <= 0:
        return 'ERROR: Lượt này không có id tin nhắn của người dùng.' + _PLAIN
    if not _store_exists():
        return _NO_AGENT_MSG + _PLAIN
    store = RS.shared()
    _gated, why = agent_gate(
        store, _brain_id(vault_root), agent['key'], agent.get('config_version')
    )
    if why:
        return (
            f'ERROR: Cộng hưởng của trợ lý này đang tắt hoặc vừa đổi ({why}). Chủ dự án bật '
            'lại ở trang Cộng sự rồi gửi lại tin.' + _PLAIN
        )
    text = loi_cua_luot(f'web:{session}', message, vault_root)
    if text is None:
        return 'ERROR: Lượt chat của tin này không còn chạy.' + _PLAIN
    return store, agent, session, message, text, turn.get('authority_seq')


def _list_goals(store, p, agent_key) -> str:
    goals = store.list_open(p, agent_key=agent_key)
    if not goals:
        return 'Trợ lý này chưa có mục tiêu nào đang mở.'
    return '\n\n'.join(_summary(g, 'Mục tiêu') for g in goals[:_LIST_SHOWN])


def _form_request(p, args, frame, vault) -> dict:
    return {
        'principal': p,
        'brain_root': vault,
        'session_id': frame['session_id'],
        'message_id': frame['message_id'],
        'user_text': frame['user_text'],
        'constraints': frame['constraints'],
        'proposal': _proposal(args),
        'user_unsure': frame['user_unsure'],
        'hold_until': _hold_until(),
        'agent_key': frame['agent_key'],
        'agent_version': frame['agent_version'],
        'authority_seq': frame['authority_seq'],
    }


def _revise_request(args, frame) -> dict:
    return {
        'message_ref': frame['message_ref'],
        'session_id': frame['session_id'],
        'message_id': frame['message_id'],
        'user_text': frame['user_text'],
        'constraints': frame['constraints'],
        'user_unsure': frame['user_unsure'],
        'reason': args.get('reason'),
        'hold_until': _hold_until(),
        'agent_key': frame['agent_key'],
        'agent_version': frame['agent_version'],
        'authority_seq': frame['authority_seq'],
    }


async def _create_goal(R, RS, store, p, args, frame, vault) -> str:
    deps = R.GoalDeps(engine_factory=_no_model, budget=R.CallBudget(0), store=store)
    request = _form_request(p, args, frame, vault)
    try:
        goal = await R.form_goal(frame['message_ref'], request, deps)
    except R.GoalRejected as e:
        return (
            f'ERROR: Chưa lập được mục tiêu: {e}. Sửa đề xuất rồi gọi lại, hoặc trả lời bình '
            'thường nếu việc này không cần theo đuổi sau lượt chat.'
        )
    except RS.AgentStateError as e:
        return _AGENT_FLIPPED.format(e=e) + _PLAIN
    if goal.agent_key != frame['agent_key']:
        # Tin này đã gắn một mục tiêu có từ trước của trợ lý khác: không lộ nó, không ghi thêm gì.
        return 'ERROR: Tin này đã gắn với một mục tiêu không thuộc trợ lý này.' + _PLAIN
    return _summary(goal, 'Đã lập mục tiêu') + _scope_note(store, p, goal, frame['message_ref'])


def _update_goal(R, RS, store, p, args, frame) -> str:
    goal_id = str(args.get('goal_id') or '')
    try:
        expected = int(args.get('expected_revision'))
    except (TypeError, ValueError):
        return 'ERROR: update cần expected_revision (số revision bạn đang thấy).'
    current = store.get(p, goal_id)
    if current is None or current.agent_key != frame['agent_key']:
        # Kiểm chủ sở hữu TRƯỚC mọi lần đọc hay so: mục tiêu của agent khác coi như không có,
        # không để lộ nội dung.
        return 'ERROR: Không có mục tiêu này trong các mục tiêu của trợ lý. Gọi op=list để xem.'
    try:
        # Đọc revision hiện tại trước khi soát, nên hạn và chỉ tiêu người dùng nêu ở tin trước
        # được giữ nguyên.
        goal, relation, kept = R.revise_goal(
            store, p, goal_id, expected, _proposal(args), _revise_request(args, frame)
        )
    except RS.ConflictError as e:
        return f'ERROR: Mục tiêu đã đổi trước đó ({e}). Gọi op=list để xem revision hiện tại.'
    except RS.ScopeError as e:
        return f'ERROR: {e}.'
    except RS.AgentStateError as e:
        return _AGENT_FLIPPED.format(e=e) + _PLAIN
    except R.GoalRejected as e:
        return f'ERROR: Chưa cập nhật được mục tiêu: {e}.'
    head = 'Đã cập nhật mục tiêu'
    if relation == 'none':
        head = 'KHÔNG có thay đổi nào được áp dụng, mục tiêu giữ nguyên'
    reply = _summary(goal, head) + _scope_note(store, p, goal, frame['message_ref'])
    if kept:
        reply += (
            '\nHost giữ nguyên chỉ dẫn cũ, phần sau CHƯA áp dụng (bản này chưa hỗ trợ). Nói rõ với '
            'người dùng là chưa đổi được, đừng báo là đã đổi:\n'
            + '\n'.join('- ' + item for item in kept)
        )
    return reply


async def naota_goal(args, ctx):
    import resonance as R
    import resonance_store as RS

    args = args or {}
    vault = getattr(ctx, 'vault_root', None)
    op = str(args.get('op') or '').strip().lower()
    if op not in _OPS:
        return 'ERROR: op phải là create, update hoặc list.'
    if not vault:
        return 'ERROR: Không xác định được brain.' + _PLAIN
    turn = _turn(vault)
    if isinstance(turn, str):
        return turn
    store, agent, session, message, user_text, authority = turn
    p = RS.Principal('agent', agent['key'], _brain_id(vault))
    if op == 'list':
        return _list_goals(store, p, agent['key'])

    frame = {
        'message_ref': R.message_ref(session, message),
        'session_id': session,
        'message_id': message,
        'user_text': user_text,
        'constraints': [str(x) for x in args.get('constraints') or () if str(x).strip()],
        'user_unsure': bool(args.get('user_unsure')),
        'agent_key': agent['key'],
        'agent_version': agent.get('config_version'),
        'authority_seq': authority,
    }
    if op == 'create':
        return await _create_goal(R, RS, store, p, args, frame, vault)
    return _update_goal(R, RS, store, p, args, frame)


_DESC = (
    'Lập hoặc cập nhật MỤC TIÊU bền (Hệ thống cộng hưởng). op=create CHỈ khi người dùng giao trách '
    'nhiệm theo đuổi kết quả SAU lượt chat này (làm, tự kiểm, sửa theo phản hồi, duy trì, theo dõi, '
    'chờ sự kiện, giữ việc mở tới khi đạt) và nói được cách nhận biết xong (criteria) cùng chân trời '
    '(horizon). KHÔNG gọi cho: câu hỏi, tư vấn, lập kế hoạch, việc làm xong ngay trong lượt, hay kế '
    'hoạch do chính bạn đề xuất. Việc nền một lần, xong là hết trách nhiệm: naota_task. Nhắc giờ cố '
    'định: naota_schedule. relevant_quote phải trích NGUYÊN VĂN lời người dùng. Không bịa hạn chót '
    'hay chỉ tiêu: người dùng không nêu hạn thì horizon.kind=review (mốc xem lại nội bộ). Người '
    'dùng nói chưa biết muốn gì thì user_unsure=true, stage=discovery. Người dùng bổ sung ý cho mục '
    'tiêu đang mở: op=update với goal_id và expected_revision (xem bằng op=list); chỉ gửi trường '
    'thay đổi, trường bỏ trống giữ như cũ. Bản này CHƯA đổi hay bỏ được hạn chót, chỉ tiêu và ràng '
    'buộc người dùng đã nêu: host giữ nguyên và báo lại; khi đó nói rõ với người dùng là bạn không '
    'đổi được, người dùng tự bỏ bằng nút Bỏ trên thẻ mục tiêu trong khung chat. Thêm chỉ tiêu hay '
    'ràng buộc mới thì được.'
)


def _text(description=None) -> dict:
    field = {'type': 'string'}
    if description:
        field['description'] = description
    return field


def _choice(*values) -> dict:
    return {'type': 'string', 'enum': list(values)}


def _texts() -> dict:
    return {'type': 'array', 'items': {'type': 'string'}}


_CRITERION = {
    'type': 'object',
    'properties': {
        'description': _text('Điều cần kiểm, cụ thể. Rỗng thì host từ chối.'),
        'evaluator': _choice('artifact_contract', 'human_confirmation'),
        'params': {
            'type': 'object',
            'description': 'artifact_contract: path (tương đối trong brain), min_chars, must_contain',
        },
    },
    'required': ['description', 'evaluator'],
}
_GUARD = {
    'type': 'object',
    'properties': {
        'description': _text(),
        'evaluator': _choice('artifact_contract'),
        'params': {'type': 'object'},
    },
    'required': ['description', 'evaluator'],
}
_HORIZON = {
    'type': 'object',
    'properties': {
        'kind': _choice('deadline', 'review', 'event', 'maintain'),
        'at_iso': _text('Thời điểm ISO 8601 cho deadline/review.'),
        'from_user': {'type': 'boolean'},
        'quote': _text('Trích đoạn người dùng nêu hạn (bắt buộc với deadline).'),
        'event': _text(),
        'reason': _text(),
    },
}
_SCHEMA = {
    'type': 'object',
    'properties': {
        'op': _choice(*_OPS),
        'understanding': _text('Kết quả cần tạo, một câu. Rỗng nếu chưa rõ.'),
        'criteria': {
            'type': 'array',
            'description': 'Cách nhận biết xong. Ít nhất một mục.',
            'items': _CRITERION,
        },
        'relevant_quote': _text('Trích nguyên văn một đoạn lời người dùng làm căn cứ.'),
        'horizon': _HORIZON,
        'stage': _choice('discovery', 'delivery'),
        'mode': _choice('achieve', 'maintain'),
        'assumptions': _texts(),
        'constraints': dict(
            _texts(), description='Ràng buộc người dùng đã nêu (ví dụ: không xoá gì).'
        ),
        'targets': {
            'type': 'array',
            'items': {'type': 'object', 'properties': {'text': _text(), 'quote': _text()}},
        },
        'open_questions': _texts(),
        'guards': {
            'type': 'array',
            'description': (
                'Điều kiện bảo vệ host tự kiểm định kỳ bằng code; nhảy thì dừng mục tiêu và báo '
                "người dùng. Ví dụ ràng buộc 'không xoá ghi chú cũ': artifact_contract với path "
                'của ghi chú đó.'
            ),
            'items': _GUARD,
        },
        'user_unsure': {'type': 'boolean'},
        'goal_id': _text(),
        'expected_revision': {'type': 'integer'},
        'reason': _text(),
    },
    'required': ['op'],
}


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
        deps = R.GoalDeps(
            engine_factory=_quiet_model,
            budget=R.CallBudget(0),
            store=RS.shared(),
            principal=RS.Principal('agent', 'naota', brain),
            brain_root=brain,
        )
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
    ctx.register_tool(
        name='naota_goal',
        description=_DESC,
        handler=naota_goal,
        min_mode='safe',
        schema=_SCHEMA,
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
