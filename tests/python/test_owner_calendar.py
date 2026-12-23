"""GET /my-tasks/calendar with the reader, the connection store and the MCP pool joined together.

    python tests/python/test_owner_calendar.py
"""

from _paths import ROOT  # noqa: F401  - puts server/ on sys.path
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

import mcp_client
import mcp_store
import my_tasks
import owner_calendar

TEXT = {'type': 'string'}
ZONE = timezone(timedelta(hours=7))
NOON = datetime.now(ZONE).replace(hour=12, minute=0, second=0, microsecond=0)

# The tools of calendar servers customers are known to have linked: name -> its parameters.
SERVERS = {
    'list_events': {'calendarId': TEXT, 'timeMin': TEXT, 'timeMax': TEXT},
    'list-events': {'calendarId': TEXT, 'timeMin': TEXT, 'timeMax': TEXT, 'timeZone': TEXT},
    'get_events': {'user_google_email': TEXT, 'time_min': TEXT, 'time_max': TEXT},
    'events_list': {'calendar_id': TEXT, 'start_time': TEXT, 'end_time': TEXT},
    'list_calendar_events': {'startTime': TEXT, 'endTime': TEXT, 'max_results': {}},
    'googlecalendar_events_list': {'time_start': TEXT, 'time_end': TEXT, 'limit': {}},
    'googlecalendar_find_event': {'timeMin': TEXT, 'timeMax': TEXT, 'single_events': {}},
    'search_events': {'min_time': TEXT, 'max_time': TEXT, 'max_events': {}},
    'get_upcoming_events': {'from': TEXT, 'to': TEXT},
}


def connection(**fields):
    base = {'id': 'c1', 'connector_id': 'google-calendar', 'label': 'Lịch shop', 'slug': 'lich'}
    return {**base, 'url': 'http://127.0.0.1:1/mcp', 'env': {}, **fields}


def event(title, start=NOON, **more):
    end = start + timedelta(hours=1)
    return {
        'id': title,
        'summary': title,
        'start': {'dateTime': start.isoformat()},
        'end': {'dateTime': end.isoformat()},
        **more,
    }


class Calendar(unittest.TestCase):
    def ask(self, connections, reply, tools=None):
        """The answer of the route and the tool calls it caused."""
        calls = []

        async def list_tools(spec, fresh=False):
            listed = tools or [{'name': 'list_events', 'properties': SERVERS['list_events']}]
            return [
                {'name': t['name'], 'inputSchema': {'properties': t['properties']}} for t in listed
            ]

        async def call_tool(spec, name, args):
            calls.append((spec['key'], name, args))
            return reply if isinstance(reply, str) else json.dumps(reply)

        def resolved(enabled_only=False):
            self.assertTrue(enabled_only)
            return connections

        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(mcp_store, 'resolved', resolved),
            mock.patch.object(mcp_client.pool, 'list_tools', list_tools),
            mock.patch.object(mcp_client.pool, 'call_tool', call_tool),
        ):
            feature = my_tasks.MyTasks(
                my_tasks.MyTasksDeps(
                    brain_root=lambda name: folder,
                    atomic_write_text=lambda path, text: Path(path).write_text(text, 'utf-8'),
                    tz=lambda: ZONE,
                    calendar=owner_calendar.events,
                )
            )
            app = FastAPI()
            app.include_router(feature.router)
            page = TestClient(app)
            answer = page.get('/my-tasks/calendar', params={'brain': 'b', 'days': 14}).json()
        return answer, calls

    def test_events_reach_the_page(self):
        rows = [event('Họp'), event('Bỏ', status='cancelled'), event('Năm sau', NOON.replace(year=2099))]
        answer, calls = self.ask([connection(), connection(id='g', connector_id='gmail')], {'items': rows})
        self.assertEqual([row['title'] for row in answer['events']], ['Họp'])
        self.assertEqual(
            set(answer['events'][0]),
            {'id', 'title', 'start', 'end', 'all_day', 'location', 'link', 'source'},
        )
        self.assertEqual((answer['ok'], answer['connected'], answer['error']), (True, True, ''))
        self.assertEqual((answer['sources'], len(calls), calls[0][0]), (['Lịch shop'], 1, 'c1'))

    def test_every_known_server_gets_the_whole_window(self):
        midnight = NOON.replace(hour=0)
        window = {midnight.isoformat(), (midnight + timedelta(days=14)).isoformat()}
        env = {'USER_GOOGLE_EMAIL': 'chu@shop.vn'}
        for name, properties in SERVERS.items():
            with self.subTest(name):
                tools = [
                    {'name': 'create_event', 'properties': {}},
                    {'name': name, 'properties': properties},
                ]
                answer, calls = self.ask([connection(env=env)], {'events': [event('Họp')]}, tools)
                self.assertEqual([call[1] for call in calls], [name], answer)
                sent = calls[0][2]
                self.assertLessEqual(window, {v for v in sent.values() if isinstance(v, str)}, sent)
                self.assertEqual(sent.get('user_google_email', 'chu@shop.vn'), 'chu@shop.vn')
                self.assertEqual(len(answer['events']), 1)

    def test_a_custom_connection_known_only_by_its_slug(self):
        custom = connection(connector_id='custom', label='Của tôi', slug='my-gcal')
        answer, _calls = self.ask([custom], {'items': [event('Họp')]})
        self.assertEqual(answer['events'][0]['source'], 'Của tôi')

    def test_a_window_of_300_events_and_a_300_character_title_reach_the_page_whole(self):
        long_title = 'Họp ' + 'x' * 296  # release 1.176.0 showed 300 events and 300 characters of a title
        rows = [event(long_title)] + [event(f'Việc {n:03}', NOON + timedelta(minutes=n)) for n in range(1, 300)]
        answer, _calls = self.ask([connection()], {'items': rows})
        self.assertEqual(len(answer['events']), 300)
        self.assertEqual(answer['events'][0]['title'], long_title)
        self.assertEqual(answer['events'][-1]['title'], 'Việc 299')

    def test_nothing_linked_and_a_failing_server(self):
        answer, calls = self.ask([connection(connector_id='gmail')], {})
        self.assertEqual((answer['ok'], answer['connected'], calls), (True, False, []))
        answer, _calls = self.ask([connection()], 'ERROR: token expired')
        self.assertEqual((answer['ok'], answer['connected'], answer['events']), (False, True, []))
        self.assertIn('token expired', answer['error'])


if __name__ == '__main__':
    sys.exit(not unittest.main(exit=False).result.wasSuccessful())
