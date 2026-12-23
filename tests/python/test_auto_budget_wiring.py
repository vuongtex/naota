"""The daily allowance of self-started turns inside the app: stores, pulse, judge, card and route.

    python tests/python/test_auto_budget_wiring.py

Real stores and the real shared call ledger. No engine can be built, so no model is ever called.
"""

from _paths import SERVER  # noqa: F401
import asyncio
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest import mock

WORK = Path(tempfile.mkdtemp(prefix='naota-allowance-'))
os.environ['NAOTA_STATE_DIR'] = str(WORK / 'state')
os.environ.pop('NAOTA_RESONANCE_CALL_CEILING', None)
(WORK / 'state').mkdir()
BRAIN = (WORK / 'brain-one').resolve()
(BRAIN / 'agents').mkdir(parents=True)
(BRAIN / 'agents' / 'mai.md').write_text(
    '---\nname: Mai\nrole: Writer\n---\nYou are Mai.\n', encoding='utf-8'
)

import agent_jobs  # noqa: E402
import agent_judge  # noqa: E402
import agent_ledger  # noqa: E402
import agent_pulse_host  # noqa: E402
import agent_review  # noqa: E402
import auto_budget  # noqa: E402
import auto_budget_store  # noqa: E402
import main  # noqa: E402
import resonance_store  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def no_engine(*_args, **_kwargs):
    raise AssertionError('a test must not build a real engine')


main._pulse_engine_for = main._team_engine_for = main._resonance_engine = no_engine
http = TestClient(main.app, base_url='http://127.0.0.1:8080')
NOON = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0).timestamp()
DAY = 86400

# The two tables as release 1.176.0 created them, with what it wrote for four assistants.
OLD_TABLES = """
CREATE TABLE agent_budget(
  agent_key TEXT PRIMARY KEY, daily_calls INTEGER, unlimited INTEGER NOT NULL DEFAULT 0,
  by TEXT NOT NULL DEFAULT '', updated_at REAL NOT NULL);
CREATE TABLE agent_budget_waits(
  agent_key TEXT NOT NULL, reason_ref TEXT NOT NULL, day TEXT NOT NULL, at REAL NOT NULL,
  PRIMARY KEY(agent_key, reason_ref, day));
"""
OLD_CAPS = [('ten', 10, 0), ('zero', 0, 0), ('free', None, 1), ('waited', 6, 0)]


def english(_vi, en):
    return en


def new_store(name):
    return resonance_store.GoalStore(WORK / f'{name}.sqlite3')


def record(goals, purpose, ref, key='k', at=NOON, status='ok', ctx=None):
    ledger = agent_ledger.CallLedger(goals)
    call = ledger.reserve(
        purpose=purpose,
        reason_ref=ref,
        agent_key=key,
        context_ref=ctx or f'dm:{key}',
        obligation=False,
        now=at,
    )
    if status == 'refunded':
        ledger.refund(call, now=at)
    else:
        ledger.mark_engine(call, now=at)
        ledger.settle(call, status, now=at)


class Unreadable:
    path = 'nowhere'

    def _conn(self):
        raise sqlite3.OperationalError('disk I/O error')

    _Tx = _conn


class AllowanceInTheApp(unittest.TestCase):
    def tearDown(self):
        auto_budget_store.wire(main._pulse_store)

    def test_a_store_of_the_previous_release_is_read_and_written(self):
        goals = new_store('old')
        with closing(sqlite3.connect(goals.path)) as conn, conn:
            conn.executescript(OLD_TABLES)
            for key, calls, unlimited in OLD_CAPS:
                row = (key, calls, unlimited, 'owner', NOON - DAY)
                conn.execute('INSERT INTO agent_budget VALUES (?, ?, ?, ?, ?)', row)
            yesterday = auto_budget.day_name(NOON - DAY)
            wait = ('waited', 'wr:77', yesterday, NOON - DAY)
            conn.execute('INSERT INTO agent_budget_waits VALUES (?, ?, ?, ?)', wait)
        access = auto_budget_store.access(goals)
        caps = [auto_budget.read_cap(key, access) for key in ('ten', 'zero', 'free', 'waited', 'x')]
        self.assertEqual(caps, [10, 0, None, 6, 6])
        record(goals, 'reaction_review', 'wr:77', key='waited', status='error')
        for ref, answer in (('wr:77', (False, 'backlog_once')), ('wr:78', (True, ''))):
            said = auto_budget.can_run('waited', 'reaction_review', ref, store=access, now=NOON)
            self.assertEqual(said, answer)
        auto_budget.set_cap('ten', 20, english, store=access)
        self.assertEqual(auto_budget.read_cap('ten', access), 20)

    def test_one_access_per_store_even_when_the_file_is_reopened(self):
        first, second = new_store('same'), new_store('same')
        access = auto_budget_store.access(first)
        self.assertIs(auto_budget_store.access(first), access)
        self.assertIsNot(auto_budget_store.access(second), access)
        self.assertIsNone(auto_budget_store.access(None))

    def test_the_number_on_the_card_matches_the_jobs_tab(self):
        goals = new_store('card')
        record(goals, 'scan', 'a')
        record(goals, 'review', 'b', status='error')
        record(goals, 'scan', 'c', status='refunded')
        record(goals, 'judge_batch', 'd', key='', ctx='team:t')
        record(goals, 'judge_batch', 'e')
        wake = agent_ledger.WakeReasons(goals)
        related = wake.add_source('k', 'team:t', 'related_review', 'msg:team:1')
        record(goals, 'judge_batch', f'wr:{related}')
        budget = auto_budget.usage('k', auto_budget_store.access(goals), NOON)
        self.assertEqual((budget['used'], budget['reserved_used'], budget['left']), (4, 1, 2))
        owner = resonance_store.Principal('owner', 'owner', str(BRAIN))
        tab = agent_jobs.collect('k', 'mai', str(BRAIN), goals=goals, principal=owner)
        runs = [job for job in tab['jobs'] if job['id'].startswith('run:')]
        self.assertEqual(len(runs), 4, tab['errors'])

    def test_pulse_and_judge_ask_the_default_store_and_a_broken_one_refuses(self):
        goals = new_store('gate')
        auto_budget_store.wire(lambda: goals)
        auto_budget.set_cap('k', 0, english, store=auto_budget_store.access(goals))
        self.assertEqual(agent_pulse_host._spend_budget('k', 'scan', NOON), (False, 'agent_daily_calls'))
        self.assertEqual(agent_judge._default_try_spend('k', 'proactive_judge'), (False, 'agent_daily_calls'))
        auto_budget.set_cap('k', 10, english, store=auto_budget_store.access(goals))
        self.assertEqual(agent_pulse_host._spend_budget('k', 'scan', NOON), (True, ''))
        self.assertEqual(agent_judge._default_try_spend('k', 'proactive_judge'), (True, ''))
        auto_budget_store.wire(Unreadable)
        allowed, why = agent_pulse_host._spend_budget('k', 'scan', NOON)
        self.assertEqual((allowed, why.partition(':')[0]), (False, 'budget_error'))
        self.assertEqual(agent_judge._default_try_spend('k', 'scan'), (False, 'budget_error'))

    def test_a_reaction_in_a_private_chat_needs_room_for_two_turns(self):
        goals = new_store('two')
        spend = agent_review._budget_from_module(goals)
        for n in range(5):
            record(goals, 'scan', f's{n}')
        self.assertEqual(spend('k', 'reaction_review', NOON, 'wr:1', 2), (False, 'agent_daily_calls'))
        self.assertEqual(spend('k', 'reaction_review', NOON, 'wr:2', 1), (True, ''))

    def test_the_pulse_serves_reactions_first_then_the_oldest(self):
        codes = ('wait_unblocked', 'related_review', 'reaction_review', 'reaction_review')
        waiting = [
            {'id': 9 - n, 'code': code, 'agent_key': 'k', 'context_ref': 'dm:k'}
            for n, code in enumerate(codes)
        ]
        host = agent_pulse_host.PulseHost(deps=None)
        order = host._servable_reasons(waiting, {'k': {}}, lambda *_: True, lambda _: False)
        self.assertEqual([reason['id'] for reason in order], [6, 7, 8, 9])

    def test_an_old_self_review_is_served_before_newer_scans(self):
        waiting = [
            {'id': ident, 'code': code, 'agent_key': 'k', 'context_ref': 'dm:k'}
            for ident, code in ((8, 'scan'), (5, 'scan'), (3, 'review'), (9, 'reaction_review'))
        ]
        serves = dict.fromkeys(('scan', 'review'), lambda *_: None)
        host = agent_pulse_host.PulseHost(deps=None)
        with mock.patch.dict(agent_pulse_host._REASON_HANDLERS, serves):
            order = host._servable_reasons(waiting, {'k': {}}, lambda *_: True, lambda _: False)
        self.assertEqual([reason['id'] for reason in order], [9, 3, 5, 8])

    def test_tomorrow_opens_at_the_next_local_midnight(self):
        self.assertEqual(agent_review._next_day(NOON), auto_budget.day_start(NOON + DAY))

    def test_the_owner_changes_the_allowance_through_the_card(self):
        query = {'brain': str(BRAIN)}

        def choose(body, slug='mai'):
            return http.post(f'/agents/{slug}/budget', params=query, json=body)

        self.assertEqual(choose({'daily_calls': 1}, 'ghost').status_code, 404)
        self.assertEqual(choose({'daily_calls': 1}).status_code, 409)
        turned_on = http.post(
            '/resonance/agents/toggle', params=query, json={'slug': 'mai', 'enabled': True}
        )
        key = turned_on.json()['agent']['agent_key']
        for value, cap in ((4, 4), ('20', 20), (0, 0), ('unlimited', None)):
            reply = choose({'daily_calls': value})
            said = reply.json()
            self.assertEqual((reply.status_code, said['ok'], said['result']), (200, True, {'daily_calls': cap}))
            self.assertEqual((said['view']['name'], said['view']['budget']['cap']), ('lessons', cap))
            access = auto_budget_store.access(main._resonance_store())
            self.assertEqual(auto_budget.read_cap(key, access), cap)
        for body in ({}, {'daily_calls': ''}, {'daily_calls': -5}, {'daily_calls': 201}, ['x']):
            reply = choose(body)
            self.assertEqual((reply.status_code, reply.json()['ok']), (400, False), body)
            self.assertTrue(reply.json()['error'])
        shown = http.get('/agents/mai/pulse', params=query).json()['parts']['lessons']['budget']
        self.assertIsNone(shown['cap'])
        self.assertEqual(shown['reserved'], 2)

    def test_the_team_limits_table_carries_the_allowance(self):
        members = {'name': 'Shop', 'members': ['mai'], 'leader_slug': 'mai'}
        made = http.post('/teams', params={'brain': str(BRAIN)}, json=members).json()
        table = main._TEAM_API.runner().limits_table(made['team']['team_id'])
        rows = [row for row in table if row['key'] == 'agent_daily_calls']
        self.assertEqual([(r['category'], r['value'], r['unlimited_ok'], r['reserved']) for r in rows],
                         [('owner', 6, True, 2)])


class LessonRoutesAndTheEngineGuard(unittest.TestCase):
    """The rest of the same card: lessons withdrawn or widened, and no real engine in tests."""

    @classmethod
    def setUpClass(cls):
        cls.query = {'brain': str(BRAIN)}
        (BRAIN / 'agents' / 'nam.md').write_text(
            '---\nname: Nam\nrole: Sales\n---\nYou are Nam.\n', encoding='utf-8'
        )
        reply = http.post(
            '/resonance/agents/toggle', params=cls.query, json={'slug': 'nam', 'enabled': True}
        )
        cls.key = reply.json()['agent']['agent_key']

    def lesson(self, key, scope):
        import agent_lessons

        text = f'Keep it short for {scope}.'
        return agent_lessons.add(
            main._resonance_store(), agent_key=key, scope=scope, kind='method', text=text, source='self'
        )

    def press(self, lesson_id, action):
        return http.post(f'/agents/nam/lessons/{lesson_id}/{action}', params=self.query)

    def test_a_lesson_is_withdrawn_once_and_only_by_its_own_assistant(self):
        import agent_lessons

        def status(lesson_id):
            return agent_lessons.get(main._resonance_store(), lesson_id)['status']

        mine, other = self.lesson(self.key, f'dm:{self.key}'), self.lesson('someone', 'team:t')
        self.assertEqual((self.press(mine, 'revoke').status_code, status(mine)), (200, 'revoked'))
        self.assertEqual(self.press(mine, 'revoke').status_code, 409)
        self.assertEqual((self.press(other, 'revoke').status_code, status(other)), (409, 'active'))

    def test_a_lesson_can_be_used_everywhere(self):
        import agent_lessons

        reply = self.press(self.lesson(self.key, f'dm:{self.key}'), 'promote')
        self.assertEqual(reply.status_code, 200, reply.text)
        widened = agent_lessons.get(main._resonance_store(), reply.json()['result']['lesson_id'])
        self.assertEqual(widened['scope'], '*')

    def test_a_reaction_review_stops_before_a_real_engine(self):
        self.assertEqual(os.environ.get('NAOTA_NO_REAL_JUDGE_ENGINE'), '1')
        chats, goals = main.get_store(), main._resonance_store()
        chat = chats.create_session(brain=str(BRAIN), channel='agent:nam')
        message = chats.append_message(chat, 'assistant', 'A reply')
        pressed = chats.set_dm_reaction(chat, message, value='sad', nonce='n1', agent_key=self.key)
        main._feedback_projector().project('dm', pressed['log_id'])
        wake = agent_ledger.WakeReasons(goals)
        reason = wake.reasons(agent_key=self.key, status='pending', code='reaction_review')[0]
        result = asyncio.run(agent_review.default().serve_reaction_review(reason))
        self.assertEqual(result.get('outcome'), 'engine_error')
        self.assertEqual(wake.get(reason['id'])['status'], 'pending')
        calls = agent_ledger.CallLedger(goals).rows(reason_ref=f'wr:{reason["id"]}')
        self.assertEqual(calls[0]['status'], 'refunded')


if __name__ == '__main__':
    unittest.main()
