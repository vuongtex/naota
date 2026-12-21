"""When Naota rotates a long Claude thread, the next turn should land on a process opened early.

Real numbers behind it: 38% of Claude turns began cold right after a rotation, because a turn
with no session id never consulted the warm pool. This file drives the real
`claude_warm._query` against a fake `claude` client and checks that:

  - a chat's first turn is cold and says why ("new_thread");
  - the second turn resumes on the process kept from the first, so it is warm;
  - `prepare_new_thread` shuts that process before it opens the next one, so there are never two;
  - the rotated turn (no session) is warm and picks up its new session id, also when its system
    prompt differs from the turn before (true for 70% of rotations in real history), the same
    as any other warm turn;
  - a rotated turn that carries its context in the system prompt (a non-text prompt) does NOT
    take the early process, and the event names what changed.

Run it alone with: python tests/run.py warm_new_thread_turn
"""

import _paths  # noqa: F401  - puts server/ on sys.path before the imports below
import asyncio
import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-warm-turn-')
# Enough memory budget for one Claude process and no more.
os.environ['NAOTA_WARM_BUDGET_MB'] = '400'

import claude_warm  # noqa: E402
import warm_pool  # noqa: E402
from claude_cli import claude_engine  # noqa: E402

CHAT_ID = 'conv-1'
COLD_BECAUSE_NEW = {'type': 'warm', 'warm': False, 'cold': 'new_thread'}
WARM = {'type': 'warm', 'warm': True}
WARM_FROM_EARLY_OPEN = {'type': 'warm', 'warm': True, 'opened_ahead': True}

failed_labels = []


def report(label, passed, seen=None):
    """Print one ok/FAIL line; on failure also show what was actually observed."""
    suffix = f'  -> {seen!r}' if not passed and seen is not None else ''
    print(f'{"ok  " if passed else "FAIL"} {label}{suffix}')
    if not passed:
        failed_labels.append(label)


engine = claude_engine(system_prompt='rules v1', cwd=tempfile.mkdtemp(), tag='chat:abc:1')
if type(engine).__name__ != 'ClaudeSDK':
    print('skip: claude-agent-sdk not installed')
    raise SystemExit(0)

from claude_agent_sdk import ResultMessage  # noqa: E402

# Lines like "open p1 resume=-" and "close p1", in the order the fake processes did them.
process_log = []
fresh_session_ids = iter(f'S{number}' for number in range(1, 50))


def opened_count():
    return len([line for line in process_log if line.startswith('open')])


class FakeClaudeProcess:
    """Enough of ClaudeSDKClient for the warm pool: query, one result per turn, disconnect."""

    def __init__(self, options):
        self.name = f'p{opened_count() + 1}'
        self.resume = getattr(options, 'resume', None)
        # Without --resume the thread only gets an id once the first turn runs.
        self.session = self.resume or None
        self.accepting = True

    async def query(self, prompt):
        if not self.accepting:
            raise RuntimeError('closed')

    async def receive_response(self):
        if self.session is None:
            self.session = next(fresh_session_ids)
        yield ResultMessage(
            subtype='success',
            duration_ms=1,
            duration_api_ms=1,
            is_error=False,
            num_turns=1,
            session_id=self.session,
            result='ok',
        )

    async def disconnect(self):
        self.accepting = False
        process_log.append(f'close {self.name}')

    async def interrupt(self):
        """Nothing is ever running long enough to interrupt."""


async def open_fake_process(options, handle):
    process = FakeClaudeProcess(options)
    process_log.append(f'open {process.name} resume={process.resume or "-"}')
    handle.client = process
    return handle


claude_warm._open = open_fake_process


def warm_event(events):
    return next(event for event in events if event['type'] == 'warm')


async def send_turn(prompt='hi'):
    """Run one owner-chat turn; return its warm event and the full event list."""
    stream = claude_warm._query(engine, prompt, CHAT_ID, allow_warm=True)
    events = [event async for event in stream]
    return warm_event(events), events


async def rotate_thread():
    """What main does before a rotated turn: ask for the next thread's process, let it boot."""
    asked = await claude_warm.prepare_new_thread(CHAT_ID)
    await asyncio.sleep(0.05)
    return asked


async def rotate_without_session():
    # main forgets the session id when it rotates the thread.
    await rotate_thread()
    engine.session_id = None


async def first_two_turns():
    warm, events = await send_turn()
    report('turn 1 (new chat) is cold and says it had no thread', warm == COLD_BECAUSE_NEW, warm)
    report('turn 1 learned its session', engine.session_id == 'S1', engine.session_id)
    event_types = [event['type'] for event in events]
    report('turn 1 answered', 'final' in event_types, event_types)

    warm = (await send_turn())[0]
    report('turn 2 resumes on the kept process', warm == WARM, warm)
    report('still one process', process_log == ['open p1 resume=-'], process_log)


async def rotated_turn_is_warm():
    report(
        "the next turn will rotate: the new thread's process is asked for", await rotate_thread()
    )
    report(
        'the old process closed BEFORE the new one opened, and the new one resumes nothing',
        process_log == ['open p1 resume=-', 'close p1', 'open p2 resume=-'],
        process_log,
    )
    pool = warm_pool.POOL.status()
    report('one slot, same RAM', pool['used_mb'] == 300, pool)

    engine.session_id = None
    warm = (await send_turn())[0]
    report(
        'the rotated turn is served warm, and says a process was opened ahead for it',
        warm == WARM_FROM_EARLY_OPEN,
        warm,
    )
    report('no third process was started for it', opened_count() == 2, process_log)
    report('the rotated turn learned the NEW session', engine.session_id == 'S2', engine.session_id)

    warm = (await send_turn())[0]
    report(
        'the turn after resumes the new thread on the same process',
        warm['warm'] is True and opened_count() == 2,
        (warm, process_log),
    )


async def rotation_corner_cases():
    # A new system prompt on a rotated turn is allowed, exactly like on any warm turn.
    await rotate_without_session()
    engine.system_prompt = 'rules v2'
    warm = (await send_turn())[0]
    report(
        'another system prompt on the rotated turn: still served by the process opened ahead',
        warm.get('warm') is True and warm.get('opened_ahead') is True,
        warm,
    )

    # A structured prompt puts its context into the system prompt, so it needs a fresh process.
    await rotate_without_session()
    opened_before = opened_count()
    warm = (await send_turn([{'type': 'text', 'text': 'hi'}]))[0]
    report(
        'a prompt that is not plain text: the process opened ahead is not used, and the event'
        ' says which part',
        warm.get('warm') is False
        and warm.get('cold') == 'config_changed'
        and warm.get('cold_parts') == ['new_thread_prompt'],
        warm,
    )
    report(
        'that turn ran on a process of its own', opened_count() == opened_before + 1, process_log
    )

    # If the forecast was wrong and the turn resumes after all, the price is one cold start.
    await rotate_thread()
    warm = (await send_turn())[0]
    report(
        'a wrong forecast: the resumed turn runs cold and says the process was opened for a new'
        ' thread',
        warm.get('warm') is False
        and warm.get('cold') == 'config_changed'
        and 'resume' in warm.get('cold_parts', []),
        warm,
    )


async def refused_message_reruns_cold():
    warm_pool.POOL.peek(CHAT_ID).handle.client.accepting = False
    try:
        await send_turn()
        report('a refused message raises for the cold rerun', False)
    except claude_warm._WarmStartFailed:
        rerun = claude_warm._query(engine, 'hi', CHAT_ID, allow_warm=False)
        warm = warm_event([event async for event in rerun])
        report(
            'the cold rerun says the warm start failed',
            warm.get('cold') == 'warm_start_failed',
            warm,
        )
    await warm_pool.POOL.close_all()


async def whole_chat():
    await first_two_turns()
    await rotated_turn_is_warm()
    await rotation_corner_cases()
    await refused_message_reruns_cold()


asyncio.run(whole_chat())

# A background engine can never own a warm process, and it says so in its very first event.
engine.tag = 'loop:x'


async def background_events():
    async def cold_query_with_no_output(cli, prompt):
        return
        yield

    claude_warm.cold_query = cold_query_with_no_output
    return [event async for event in claude_warm.query(engine, 'hi', 'conv-2')]


first_events = asyncio.run(background_events())
report(
    'background work is told apart from a pool miss',
    first_events[:1] == [{'type': 'warm', 'warm': False, 'cold': 'not_owner_chat'}],
    first_events,
)

print()
print('FAIL' if failed_labels else 'PASS', f'({len(failed_labels)} failed)')
raise SystemExit(1 if failed_labels else 0)
