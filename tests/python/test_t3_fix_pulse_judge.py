"""T3 review, part J, P1: when a pulse scan picks `say`, the REAL judge is the one asked.

Run with: python tests/run.py t3_fix_pulse_judge -v

The bug: the pulse host handed `judge_proactive` an `engine=lambda: deps.engine_for(...)` that
took no arguments and returned a triple, while the judge expects
`async (prompt, purpose, started) -> str`. `_run_engine` then raised TypeError, every `say` turned
into `silent/policy_error`, and the turn was billed anyway. In this file `PulseHost` keeps its
default adapter (no fake judge is injected) and talks to the REAL `agent_judge.Judge`, backed by a
real judge store and a real call ledger. Only the question put to the model is FAKE, flagged
with `mark_test_fake`, so no real model ever runs.
"""

import _paths  # noqa: F401  (server/ on sys.path, test switches on)
import asyncio
import itertools
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-fix-pj-')
os.environ.pop('NAOTA_RESONANCE_CALL_CEILING', None)
WORKDIR = Path(tempfile.mkdtemp(prefix='naota-fix-pj-w-'))

import agent_judge  # noqa: E402
import agent_judge_store  # noqa: E402
import agent_ledger  # noqa: E402
import agent_pulse  # noqa: E402
import agent_pulse_host  # noqa: E402
import resonance_store  # noqa: E402

# On code from before the fix there is no mark_test_fake; an identity stand-in keeps this file
# runnable there, which shows it goes red for the engine-signature bug and nothing else.
mark_fake = getattr(agent_judge, 'mark_test_fake', lambda fn: fn)
failures = []
DAY = 86400.0
START = 2_000_000_000.0
SAY_HELLO = '{"action": "say", "source_ref": "goal:g1", "text": "Anh ơi"}'
SPEAK_VERDICT = '{"verdict":"speak","score":0.95,"reason":"đúng lúc"}'
SENT_MESSAGE_ID = 501
folder_numbers = itertools.count(1)


def check(name, cond, extra=''):
    line = ('ok   ' if cond else 'FAIL ') + name
    if not cond:
        failures.append(name)
        if extra:
            line += f'  {str(extra)[:500]}'
    print(line)


class ManualClock:
    """A clock that only moves when the test sets `now`."""

    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class FakeScanEngine:
    """FAKE scan engine: every turn replies with the same `say` action."""

    def __init__(self, reply_text):
        self.reply_text = reply_text
        self.turns = 0

    def engine_for(self, key, ctx, purpose):
        async def scan_turn(request):
            await request['engine_started']()
            self.turns += 1
            return {'text': self.reply_text, 'tokens_in': 1, 'tokens_out': 1}

        return 'fake-scan', 'fake-model', scan_turn


class FakeJudgeQuestion:
    """FAKE model question for the judge, shaped `async (prompt, purpose, started) -> str`."""

    def __init__(self, reply=SPEAK_VERDICT, boom_before_start=None):
        self.answer = reply
        self.error = boom_before_start
        self.purposes = []

    async def __call__(self, prompt, purpose, started):
        if self.error is None:
            started()
            self.purposes.append(purpose)
            return self.answer
        raise self.error  # raised BEFORE the engine mark, so the model was never reached


@dataclass
class World:
    store: object
    judge_store: object
    agent_key: str
    context: str
    host: object
    sent: list
    scan_engine: FakeScanEngine


GOAL_WAITING = {
    'source_ref': 'goal:g1',
    'version': '1',
    'kind': 'goal_waiting',
    'summary': 'Mục tiêu đang chờ',
}


def build_world(context_for, ask, judge_payload=lambda ctx: {}, scan_text=SAY_HELLO):
    """One agent whose pulse row in `context_for(agent_key)` is due, a real judge, a fake send."""
    folder = WORKDIR / f'{next(folder_numbers):02d}'
    folder.mkdir()
    store = resonance_store.GoalStore(folder / 'resonance.sqlite3')
    owner = resonance_store.Principal('owner', 'owner', str(folder))
    agent_key = store.agent_set_enabled(owner, 'a0', True)['agent_key']
    agent_pulse.set_state(store, agent_key, '*', 'on', at=START)
    context = context_for(agent_key)
    clock = ManualClock(START)
    judge_store = agent_judge_store.JudgeStore(folder / 'agent_judge.sqlite3')
    agent_judge.wire(
        agent_judge.Judge(
            store=judge_store,
            ledger=lambda: agent_ledger.CallLedger(store),
            wake=lambda: agent_ledger.WakeReasons(store),
            ask=mark_fake(ask),
            engine_label=lambda: ('fake-aux', 'fake-judge'),
            try_spend=lambda key, purpose: (True, ''),
            clock=clock,
            timeout_s=3.0,
        )
    )
    outbox = []
    scan_engine = FakeScanEngine(scan_text)

    def contexts(key):
        private = f'dm:{key}'
        return [context] if context == private else [private, context]

    def send(key, ctx, text, meta):
        outbox.append((key, ctx, text, meta))
        return {'session_id': 's1', 'message_id': SENT_MESSAGE_ID}

    deps = agent_pulse_host.PulseHostDeps(
        store=lambda: store,
        agents=lambda: [{'agent_key': agent_key, 'brain_id': str(folder)}],
        contexts=contexts,
        busy=lambda key: False,
        try_busy=lambda key, token: True,
        release_busy=lambda key, token: None,
        opportunities=lambda key, ctx, interval: [GOAL_WAITING] if ctx == context else [],
        persona=lambda key: 'Bạn là trợ lý.',
        engine_for=scan_engine.engine_for,
        send=send,
        clock=clock,
        spawn=asyncio.ensure_future,
    )
    deps.judge_payload = judge_payload
    # Leaving out the judge argument makes the host use its default adapter: the code under test.
    host = agent_pulse_host.PulseHost(deps, budget=lambda key, purpose, at=None: (True, ''))
    agent_pulse.ensure_row(store, agent_key, context, at=START)
    with store._Tx(store) as tx:
        tx.execute(
            'UPDATE agent_pulse SET next_due_at=? WHERE agent_key=? AND context_ref=?',
            (START + 10, agent_key, context),
        )
    clock.now = START + DAY + 1
    return World(store, judge_store, agent_key, context, host, outbox, scan_engine)


def run_pulse(world):
    async def one_tick():
        await world.host.tick()
        await world.host.wait_idle()

    asyncio.run(one_tick())


def judge_batch_rows(world):
    rows = agent_ledger.CallLedger(world.store).rows()
    return [row for row in rows if row['purpose'] == 'judge_batch']


def decisions(world):
    return world.judge_store.decisions(world.agent_key, world.context, 5)


def latest_scan_result(world):
    events = agent_pulse.events(
        world.store, world.agent_key, world.context, kinds=('scan',), limit=5
    )
    payload = (events[0].get('payload') or {}) if events else {}
    return payload.get('result') or {}


def dm_context(key):
    return f'dm:{key}'


# 1. Private chat: say, then the real Judge, then speak, then the message goes out.
question = FakeJudgeQuestion()
private = build_world(dm_context, question)
run_pulse(private)
check(
    'chuẩn bị: lượt quét đã chạy và chọn say',
    private.scan_engine.turns == 1,
    private.scan_engine.turns,
)
check(
    'bộ phán xử THẬT được gọi đúng một lần qua đường hỏi của chính nó (purpose agent_judge)',
    question.purposes == ['agent_judge'],
    question.purposes,
)
recorded = decisions(private)
first = recorded[0] if recorded else {}
check(
    "quyết định proactive 'speak' được ghi trong kho phán xử",
    recorded
    and first['verdict'] == 'speak'
    and first['kind'] == 'proactive'
    and (first.get('features') or {}).get('origin') == 'pulse',
    recorded,
)
check(
    'tin được gửi đúng một lần kèm decision_id',
    len(private.sent) == 1
    and private.sent[0][2] == 'Anh ơi'
    and private.sent[0][3].get('decision_id') == recorded[0]['id'],
    private.sent,
)
batch_rows = judge_batch_rows(private)
check(
    'một dòng judge_batch, đã qua mốc engine, chốt ok',
    len(batch_rows) == 1
    and batch_rows[0]['status'] == 'ok'
    and batch_rows[0]['engine'] == 'fake-aux',
    batch_rows,
)
result = latest_scan_result(private)
check(
    'kết quả lượt quét: say/speak có message_id',
    result.get('action') == 'say'
    and result.get('verdict') == 'speak'
    and result.get('message_id') == SENT_MESSAGE_ID,
    result,
)

# 2. Team chat: the team's own judge_daily makes it into the judge payload.
capped_question = FakeJudgeQuestion()
payload_contexts = []


def zero_daily_for_teams(context):
    payload_contexts.append(context)
    return {'judge_daily': 0} if context.startswith('team:') else {}


capped = build_world(lambda key: 'team:tA', capped_question, judge_payload=zero_daily_for_teams)
run_pulse(capped)
capped_decisions = decisions(capped)
check(
    'nhóm có judge_daily=0: phán xử dừng ở trần của NHÓM (judge_cap), không gọi model, không gửi',
    capped_decisions
    and capped_decisions[0]['silence_code'] == 'judge_cap'
    and capped_question.purposes == []
    and capped.sent == [],
    (capped_decisions, capped_question.purposes, capped.sent),
)
check(
    'host hỏi payload phán xử cho đúng ngữ cảnh nhóm',
    'team:tA' in payload_contexts,
    payload_contexts,
)

open_question = FakeJudgeQuestion()
unlimited = build_world(
    lambda key: 'team:tB', open_question, judge_payload=lambda ctx: {'judge_daily': None}
)
run_pulse(unlimited)
check(
    'nhóm Không giới hạn (None): phán xử chạy và gửi',
    open_question.purposes == ['agent_judge'] and len(unlimited.sent) == 1,
    (open_question.purposes, unlimited.sent),
)

# 3. Failing before the engine mark: say nothing and give the turn back.
failing_question = FakeJudgeQuestion(boom_before_start=TypeError('sai chữ ký'))
failing = build_world(dm_context, failing_question)
run_pulse(failing)
failing_decisions = decisions(failing)
check(
    'lỗi ném trước started(): im với engine_unavailable (không phải policy_error), không gửi',
    failing_decisions
    and failing_decisions[0]['verdict'] == 'silent'
    and failing_decisions[0]['silence_code'] == 'engine_unavailable'
    and failing.sent == [],
    (failing_decisions, failing.sent),
)
refund_rows = judge_batch_rows(failing)
check(
    'lỗi ném trước started(): dòng judge_batch được hoàn (không tính trần ngày)',
    len(refund_rows) == 1 and refund_rows[0]['status'] == 'refunded',
    refund_rows,
)

if failures:
    print(f'\n{len(failures)} FAIL')
    raise SystemExit(1)
print('\nOK')
