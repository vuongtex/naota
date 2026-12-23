"""Resonance M2: phân luồng bốn nhánh, tự hình thành mục tiêu, kho SQLite có revision.

    python tests/run.py resonance_mvp_core -v

Không gọi model thật: đường framer dùng engine giả. Việc tạo hay nối mục tiêu do bộ não tự quyết bằng tool `naota_goal`
ngay trong lượt chat; route_request chỉ ĐỌC những gì lượt đó đã thật sự làm (sự kiện trong kho mục tiêu, việc Kanban đã
giao), không gọi thêm model, không dò từ khoá.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

_STATE = tempfile.mkdtemp(prefix='naota-resonance-m2-')
os.environ['NAOTA_STATE_DIR'] = _STATE

import resonance as R  # noqa: E402
import _goal_world  # noqa: E402,F401
import resonance_store as RS  # noqa: E402

failures = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        failures.append(name)


def raises(exc, fn):
    """Đúng khi `fn()` ném `exc`; ném loại khác thì in ra để dễ dò rồi trả False."""
    try:
        fn()
    except exc:
        return True
    except Exception as other:  # noqa: BLE001
        print(f'     (ném sai loại: {type(other).__name__}: {other})')
        return False
    return False


def temp_brain(prefix):
    return str(Path(tempfile.mkdtemp(prefix=prefix)).resolve())


BRAIN = temp_brain('brain-a-')
OTHER = temp_brain('brain-b-')
OWNER = RS.Principal(kind='owner', id='owner', brain_id=BRAIN)
NAOTA = RS.Principal(kind='agent', id='naota', brain_id=BRAIN)
STRANGER = RS.Principal(kind='owner', id='owner', brain_id=OTHER)

USER_TEXT = (
    'Mỗi sáng gom giúp anh các việc đang dở thành một ghi chú trong Dashboard, '
    'làm tới hết tuần này rồi báo anh.'
)
KEEP_OLD_NOTES = 'không xoá ghi chú cũ'


def proposal(**overrides):
    """Đề xuất mục tiêu mẫu, đủ SMART; `overrides` thay từng trường."""
    base = {
        'understanding': 'Một ghi chú tổng hợp việc đang dở, cập nhật mỗi sáng',
        'criteria': [
            {
                'description': 'Ghi chú tổng hợp tồn tại và có danh sách việc',
                'evaluator': 'artifact_contract',
                'params': {'path': '00 - Dashboard/viec-dang-do.md', 'min_chars': 50},
            },
            {
                'description': 'Anh xác nhận ghi chú dùng được',
                'evaluator': 'human_confirmation',
                'params': {},
            },
        ],
        'relevant_quote': 'gom giúp anh các việc đang dở thành một ghi chú',
        'horizon': {
            'kind': 'deadline',
            'at_iso': '2026-10-11T23:00:00+07:00',
            'from_user': True,
            'quote': 'hết tuần này',
        },
        'stage': 'delivery',
        'mode': 'maintain',
        'assumptions': ['Dashboard là thư mục 00 - Dashboard'],
        'constraints': [],
        'targets': [],
        'open_questions': [],
    }
    return {**base, **overrides}


def validated(**overrides):
    return R.validate_proposal(proposal(**overrides), USER_TEXT)


def rejected(**overrides):
    return raises(R.GoalRejected, lambda: validated(**overrides))


store = RS.GoalStore(Path(_STATE) / 'resonance.sqlite3')


# ───────────────────────────── luật SMART của host ─────────────────────────────
def check_smart_rules():
    # test_ambiguous_goal_smart
    frame = validated()
    check(
        'SMART: đề xuất đủ M và T được nhận',
        frame['stage'] == 'delivery' and len(frame['criteria']) == 2,
    )
    check('SMART: tiêu chí có id ổn định', [c['id'] for c in frame['criteria']] == ['c1', 'c2'])
    check(
        'test_ambiguous_goal_smart: chưa rõ kết quả (thiếu S) thì về stage discovery',
        validated(understanding='', stage='delivery')['stage'] == 'discovery',
    )
    check('SMART: thiếu M (không tiêu chí kiểm được) bị từ chối', rejected(criteria=[]))
    mixed = [
        {'description': 'chấm bằng model', 'evaluator': 'rubric', 'params': {}},
        {'description': 'anh xác nhận', 'evaluator': 'human_confirmation', 'params': {}},
    ]
    kept = [c['evaluator'] for c in validated(criteria=mixed)['criteria']]
    check('SMART: evaluator lạ bị loại, còn lại vẫn giữ', kept == ['human_confirmation'])
    check('SMART: thiếu T bị từ chối', rejected(horizon={}))

    # R: câu căn cứ phải nằm trong lời người dùng (chặn mục tiêu do agent tự nghĩ ra).
    check(
        'test_proposed_plan_does_not_schedule: câu căn cứ không có trong lời người dùng thì từ chối',
        rejected(relevant_quote='em đề xuất tuần sau mình dọn wiki'),
    )
    loose_quote = validated(relevant_quote='  GOM giúp anh   các việc đang dở ')
    check('R: so khớp bỏ qua hoa thường và khoảng trắng thừa', loose_quote['stage'] == 'delivery')


def check_no_invented_targets():
    # test_no_invented_target_or_deadline
    horizon = validated()['horizon']
    check(
        'hạn người dùng nêu (có trích dẫn) được giữ là deadline',
        horizon['kind'] == 'deadline' and horizon['from_user'] is True,
    )
    unquoted_deadline = {
        'kind': 'deadline',
        'at_iso': '2026-10-20T09:00:00+07:00',
        'from_user': True,
        'quote': 'trước thứ Hai tuần sau',
    }
    horizon = validated(horizon=unquoted_deadline)['horizon']
    check(
        'test_no_invented_target_or_deadline: hạn không trích được từ lời người dùng thành mốc xem lại',
        horizon['kind'] == 'review' and horizon['from_user'] is False,
    )
    frame = validated(targets=[{'text': 'giảm 30% việc tồn', 'quote': 'giảm 30%'}])
    check(
        'chỉ tiêu không có căn cứ trong lời người dùng không thành chỉ tiêu',
        frame['targets'] == [] and any('giảm 30% việc tồn' in a for a in frame['assumptions']),
    )
    frame = validated(targets=[{'text': 'hết tuần này', 'quote': 'hết tuần này'}])
    check('chỉ tiêu có căn cứ thì giữ', [t['text'] for t in frame['targets']] == ['hết tuần này'])


def check_user_unsure():
    # test_user_unsure_discovers
    frame = R.validate_proposal(
        proposal(understanding='', open_questions=['Anh muốn gom từ những nguồn nào?']),
        USER_TEXT,
        user_unsure=True,
    )
    check(
        'test_user_unsure_discovers: người dùng chưa rõ thì vẫn lập mục tiêu khám phá',
        frame['stage'] == 'discovery',
    )
    check(
        'test_user_unsure_discovers: không hỏi lại câu người dùng đã nói chưa biết',
        frame['open_questions'] == [],
    )
    check(
        'test_user_unsure_discovers: ghi lại giả định thay cho câu hỏi',
        any('chưa rõ' in a for a in frame['assumptions']),
    )


check_smart_rules()
check_no_invented_targets()
check_user_unsure()


# ───────────────────────────── form_goal ─────────────────────────────
class FakeEngine:
    """Engine giả: phát lần lượt `events`, đếm số lần gọi và nhớ prompt cuối."""

    def __init__(self, events, available=True):
        self.events = list(events)
        self.available = available
        self.max_wall_s = None
        self.prompts = []

    @property
    def queries(self):
        return len(self.prompts)

    @property
    def last_prompt(self):
        return self.prompts[-1]

    def is_available(self):
        return self.available

    async def query(self, prompt):
        self.prompts.append(prompt)
        for event in self.events:
            yield event


def deps_with(engine, calls=3, info=None):
    return R.GoalDeps(
        engine_factory=lambda s, t: (engine, dict(info or {'provider': 'fake'})),
        budget=R.CallBudget(calls),
        store=store,
    )


def ctx(msg_id, text, **extra):
    return {
        'principal': NAOTA,
        'brain_root': BRAIN,
        'session_id': 's2',
        'message_id': msg_id,
        'user_text': text,
        'constraints': [],
        'budget_calls': 4,
        **extra,
    }


def form(ref, context, deps):
    return asyncio.run(R.form_goal(ref, context, deps))


def check_form_goal():
    # Đề xuất đến từ chính bộ não (tool naota_goal): KHÔNG gọi thêm model.
    idle = FakeEngine([])
    idle_deps = deps_with(idle)
    from_brain = form('msg:s2:1', ctx(1, USER_TEXT, proposal=proposal()), idle_deps)
    check(
        'form_goal với đề xuất của bộ não: tạo mục tiêu',
        from_brain.revision == 1 and from_brain.status == 'active',
    )
    check(
        'form_goal với đề xuất: không gọi model, không tốn lượt',
        idle.queries == 0,
    )
    check(
        'form_goal: vùng đầu ra nằm trong brain, theo id mục tiêu',
        Path(from_brain.output_root).resolve().is_relative_to(Path(BRAIN))
        and from_brain.id in from_brain.output_root,
    )
    repeat = form('msg:s2:1', ctx(1, USER_TEXT, proposal=proposal()), idle_deps)
    check('form_goal cùng tin nhắn hai lần: một mục tiêu', repeat.id == from_brain.id)

    # Không có đề xuất: framer gọi engine một lượt chỉ chữ.
    fenced = '```json\n' + json.dumps(proposal(), ensure_ascii=False) + '\n```'
    framer = FakeEngine([{'type': 'final', 'content': fenced, 'tokens_in': 300, 'tokens_out': 120}])
    framer_deps = deps_with(framer)
    framed = form('msg:s2:2', ctx(2, USER_TEXT), framer_deps)
    check(
        'form_goal không có đề xuất: framer tạo được mục tiêu',
        framed.revision == 1 and framed.id != from_brain.id,
    )
    check(
        'form_goal framer: gọi model đúng một lượt',
        framer.queries == 1,
    )
    check(
        'form_goal framer: prompt chứa lời người dùng như DỮ LIỆU',
        USER_TEXT in framer.last_prompt and '<owner-' in framer.last_prompt,
    )

    garbage = FakeEngine([{'type': 'final', 'content': 'không phải json'}])
    garbage_deps = deps_with(garbage)
    check(
        'form_goal framer trả rác: từ chối, không tạo mục tiêu',
        raises(R.GoalRejected, lambda: form('msg:s2:3', ctx(3, USER_TEXT), garbage_deps)),
    )
    check(
        'form_goal framer trả rác: không có mục tiêu cho tin đó',
        not any(x.request_ref == 'msg:s2:3' for x in store.list_open(OWNER)),
    )

    blocked_deps = R.GoalDeps(
        engine_factory=lambda s, t: (None, {'blocked': 'engine không chỉ chữ'}),
        budget=R.CallBudget(1),
        store=store,
    )
    check(
        'form_goal engine bị chặn: từ chối',
        raises(R.GoalRejected, lambda: form('msg:s2:4', ctx(4, USER_TEXT), blocked_deps)),
    )

    # Người dùng nêu ràng buộc: mục tiêu phải mang theo, đề xuất không được bỏ.
    constrained = form(
        'msg:s2:5',
        ctx(5, USER_TEXT, constraints=['không gửi tin cho ai'], proposal=proposal(constraints=[])),
        idle_deps,
    )
    check(
        'ràng buộc của người dùng luôn nằm trong mục tiêu',
        'không gửi tin cho ai' in constrained.constraints,
    )


check_form_goal()


if failures:
    print(f'\n{len(failures)} FAIL:', failures)
    sys.exit(1)
print('\nOK')
