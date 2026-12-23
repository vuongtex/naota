"""Muting an assistant inside the running app: the page's addresses, the inbox, other tabs, old files.

    python tests/python/test_agent_mute_wiring.py

agent_notify.json starts as release 1.176.0 wrote it. No model is called.
"""

from _paths import SERVER  # noqa: F401
import asyncio
import json
import os
import re
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

STATE = Path(tempfile.mkdtemp(prefix='naota-mute-state-'))
BRAINS = Path(tempfile.mkdtemp(prefix='naota-mute-brains-')).resolve()
os.environ['NAOTA_STATE_DIR'] = str(STATE)
os.environ['NAOTA_BRAINS_DIR'] = str(BRAINS)
NOTES = STATE / 'agent_notify.json'

import main  # noqa: E402
import improvement_loops  # noqa: E402
import localefmt  # noqa: E402
import routes.team_share as team_share  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

http = TestClient(main.app, base_url='http://127.0.0.1:8080')
HOME = main._brain_key('brain')
for slug in ('mai', 'nam', 'noi'):
    card = Path(main._brain_root('brain')) / 'agents' / f'{slug}.md'
    card.parent.mkdir(parents=True, exist_ok=True)
    card.write_text(f'---\nname: {slug.title()}\n---\nYou are {slug}.\n', encoding='utf-8')
READ = 1766300000.0
# Rows written by 1.176.0, plus one whose row lost its fields.
OLD_FILE = {
    f'{HOME}|mai': {'read_at': READ, 'muted_until': 0.0},
    f'{HOME}|nam': {'read_at': READ, 'muted_until': -1.0},
    f'{HOME}|noi': {'read_at': READ, 'muted_until': 1766300000.0},
    f'{HOME}|broken': {'muted_until': 'x'},
    'elsewhere|mai': {'read_at': READ, 'muted_until': -1.0},
}


def chat(slug, *replies, brain=None):
    session = main.get_store().create_session(brain=brain or HOME, channel=f'agent:{slug}')
    for reply in replies:
        main.get_store().append_message(session, 'assistant', reply)
    return session


def unread(**query):
    return http.get('/agents/unread', params={'brain': 'brain', **query}).json()


def mute(slug, choice, brain='brain'):
    return http.post('/agents/mute', data={'brain': brain, 'slug': slug, 'choice': choice})


def rows():
    return json.loads(NOTES.read_text(encoding='utf-8'))


class MuteInTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first, cls.second = chat('mai', 'one', 'two'), chat('mai', 'three')
        chat('nam', 'hello')

    def setUp(self):
        NOTES.write_text(json.dumps(OLD_FILE), encoding='utf-8')
        self.packets = []

        async def publish(packet):
            self.packets.append(packet)

        patch = mock.patch.object(main._CHAT_RUNTIME, 'publish', publish)
        patch.start()
        self.addCleanup(patch.stop)

    def test_marks_of_the_previous_release_still_hold_and_nobody_turns_red(self):
        before = main.get_store().channel_unread(main._brain_keys('brain'))
        listed = unread()['agents']
        self.assertEqual({s: listed[s]['muted_until'] for s in ('mai', 'nam')}, {'mai': 0, 'nam': -1})
        self.assertEqual((listed['mai']['n'], listed['mai']['chats'], listed['nam']['n']), (3, 2, 1))
        main.get_store().mark_read(self.first)
        self.addCleanup(main.get_store().mark_unread, self.first)
        self.assertEqual((unread()['agents']['mai']['n'], unread()['agents']['mai']['chats']), (1, 1))
        self.assertEqual(before['agent:mai']['chats'], 2)
        self.assertGreater(listed['mai']['last_at'], 1.7e9)

    def test_chats_on_screen_are_left_out_and_batch_reads_the_same(self):
        self.assertEqual(unread(skip=self.second)['agents']['mai']['chats'], 1)
        reply = http.post('/batch', json={'paths': ['/agents/unread?brain=brain']})
        self.assertIn('muted_until', reply.text)

    def test_a_click_keeps_every_other_row_and_the_read_mark(self):
        self.assertEqual(mute('mai', 'forever').json(), {'ok': True, 'muted_until': -1})
        saved = rows()
        self.assertEqual(saved[f'{HOME}|mai'], {'read_at': READ, 'muted_until': -1})
        for key in set(OLD_FILE) - {f'{HOME}|mai'}:
            self.assertEqual(saved[key], OLD_FILE[key])
        mute('fresh', '1h')
        self.assertAlmostEqual(rows()[f'{HOME}|fresh']['read_at'], time.time(), delta=30)

    def test_other_tabs_hear_of_it_and_then_read_the_new_state(self):
        states = []

        async def publish(packet):
            states.append((packet, team_share.assistant_mutes.active('brain').get('mai')))

        with mock.patch.object(main._CHAT_RUNTIME, 'publish', publish):
            mute('mai', 'forever')
        self.assertEqual(states, [({'type': 'agent_read', 'slug': 'mai', 'brain': HOME}, -1)])
        mute('mai', '2h')
        mute('a|b', 'off')
        self.assertEqual(self.packets, [])

    def test_morning_follows_the_zone_in_settings(self):
        try:
            ZoneInfo('America/New_York')
        except ZoneInfoNotFoundError:
            self.skipTest('this Python has no time zone data')
        for name in ('America/New_York', 'Asia/Ho_Chi_Minh'):
            with mock.patch.object(localefmt, '_cau_hinh', lambda name=name: {'tz': name}):
                until = mute('mai', '8am').json()['muted_until']
            wakes = datetime.fromtimestamp(until, ZoneInfo(name))
            self.assertEqual((wakes.hour, wakes.minute, wakes.second), (8, 0, 0), name)
            self.assertTrue(0 < until - time.time() <= 25 * 3600)

    def test_a_zone_the_machine_cannot_load_still_mutes(self):
        with mock.patch.object(localefmt, '_cau_hinh', lambda: {'tz': 'Nowhere/Land'}):
            until = mute('mai', '8am').json()['muted_until']
        self.assertEqual(datetime.fromtimestamp(until, localefmt.FALLBACK_ZONE).hour, 8)

    def test_a_muted_assistants_report_does_not_ring(self):
        quiet = {}

        async def ring(_item, _verdict, session, _body, **how):
            quiet[session] = how['muted']

        expected = {}
        with mock.patch.object(improvement_loops, '_after_filing', ring):
            for slug, muted in (('nam', True), ('mai', False), ('noi', False)):
                session = chat(slug, 'done')
                self.addCleanup(main.get_store().archive, session)
                expected[session] = muted
                filed = improvement_loops.file_inbox_entry(f'web:{session}', f'Report of {slug}')
                self.assertIsNotNone(asyncio.run(filed))
        self.assertEqual(quiet, expected)
        self.assertFalse(main._partner_muted(None))
        self.assertFalse(main._partner_muted({'channel': 'web', 'brain': 'brain'}))

    def test_reports_ask_from_threads_while_the_owner_keeps_clicking(self):
        wrong, stop = [], threading.Event()

        def ask():
            while not stop.is_set():
                if not main._partner_muted({'channel': 'agent:nam', 'brain': 'brain'}):
                    wrong.append(1)
                    return

        askers = [threading.Thread(target=ask) for _ in range(3)]
        [asker.start() for asker in askers]
        try:
            answers = [mute('mai', choice).json()['ok'] for choice in ('forever', 'off') * 15]
        finally:
            stop.set()
            [asker.join() for asker in askers]
        self.assertEqual((answers, wrong), ([True] * 30, []))

    def test_a_page_opened_before_the_update_still_marks_reading(self):
        reply = http.post('/agents/opened', data={'brain': 'brain', 'slug': 'nam'}).json()
        self.assertTrue(reply['ok'])
        self.assertEqual(rows()[f'{HOME}|nam'], {'read_at': reply['read_at'], 'muted_until': -1.0})
        self.assertEqual(self.packets, [{'type': 'agent_read', 'slug': 'nam', 'brain': HOME}])

    def test_refusals_and_a_damaged_file(self):
        for slug, choice in (('mai', '2h'), ('mai', ''), ('', 'off'), ('a|b', 'off')):
            reply = mute(slug, choice)
            self.assertNotEqual(reply.json().get('ok'), True)
        self.assertEqual(rows(), OLD_FILE)
        NOTES.write_text('{"cut', encoding='utf-8')
        self.assertEqual(unread()['agents']['nam']['muted_until'], 0)
        self.assertTrue(mute('nam', 'forever').json()['ok'])

    def test_the_list_is_quick_with_dozens_of_assistants(self):
        for n in range(40):
            chat(f'many-{n}', *['x'] * 20)
        unread()
        spent = []
        for _ in range(9):
            start = time.perf_counter()
            self.assertGreaterEqual(len(unread()['agents']), 42)
            spent.append(time.perf_counter() - start)
        self.assertLess(sorted(spent)[4], 0.25, spent)  # tens of ms here; room for a busy machine

    def test_the_addresses_come_before_the_one_named_by_slug(self):
        docs = main.app.openapi()['paths']
        for path in ('/agents/unread', '/agents/mute', '/agents/opened'):
            self.assertTrue(re.search(r'\w', next(iter(docs[path].values()))['description']), path)


if __name__ == '__main__':
    unittest.main()
