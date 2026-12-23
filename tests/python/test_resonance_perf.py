"""The goal card API keeps the event loop free, and answers carry Server-Timing.

    python tests/run.py resonance_perf -v
"""

import _paths  # noqa: F401  - puts server/ on sys.path
import asyncio, os, sys, tempfile, time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-perf-')

import httpx, goal_card, main, resonance_store  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

failures = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'  {extra}'))
    if not cond:
        failures.append(name)


brain = main._brain_key(tempfile.mkdtemp(prefix='brain-perf-'))
resonance_store.shared().authority_seq()  # the store file exists from here on


def slow_card(cards, brain_id, goal_id):
    time.sleep(0.2)  # a slow SQLite read or file hash: it blocks whichever thread runs it
    return {'goal_id': goal_id, 'revision': 1}


async def five_cards_at_once():
    late = []

    async def timer():
        for _ in range(10):
            started = time.perf_counter()
            await asyncio.sleep(0.01)
            late.append(time.perf_counter() - started - 0.01)

    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url='http://127.0.0.1:8080') as client:
        ticking = asyncio.create_task(timer())
        started = time.perf_counter()
        answers = await asyncio.gather(
            *(client.get('/goals/g_x', params={'brain': brain}) for _ in range(5))
        )
        took = time.perf_counter() - started
        await ticking
    return answers, max(late), took


goal_card.Cards.get = slow_card
answers, worst, took = asyncio.run(five_cards_at_once())
check(
    'five cards answer 200',
    all(a.status_code == 200 for a in answers),
    [a.text[:120] for a in answers],
)
check('a 10 ms timer keeps time meanwhile (under 0.1 s late)', worst < 0.1, round(worst, 3))
check('the five run side by side, not queued (under 0.8 s)', took < 0.8, round(took, 3))

health = TestClient(main.app, base_url='http://127.0.0.1:8080').get('/health')
timing = health.headers.get('server-timing', '')
check('the response carries Server-Timing: app;dur=<ms>', timing.startswith('app;dur='), timing)

if failures:
    print(f'\n{len(failures)} FAIL:', failures)
    sys.exit(1)
print('\nOK')
