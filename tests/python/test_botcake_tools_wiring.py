"""How the app reaches Botcake: the Connect card, the session pool, and the levels of its tools.

    python tests/run.py botcake_tools_wiring      (offline: the HTTP client answers from memory)

Checked from the outside:
  - every tool a chat is offered can be called through the same pool the hub uses;
  - the Test button turns red with Botcake's own words, and green with the page's name;
  - a key Botcake refuses keeps no half-made connection;
  - what the module calls read-only is what the card lets a Read only connection do;
  - a connection saved by an earlier release works with the same two fields.
"""

from _paths import SERVER  # noqa: F401  (must come before tempfile and the server modules)
import asyncio
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-botcake-')
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import httpx  # noqa: E402

import botcake_tools  # noqa: E402
import main  # noqa: E402
import mcp_catalog  # noqa: E402
import mcp_client  # noqa: E402
import mcp_hub  # noqa: E402
import mcp_store  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

main.cfgmod.gate_active = lambda: False
PAGE_URL = 'https://botcake.io/api/public_api/v1/pages/104857600123456'
FIELDS = {'page_id': '104857600123456', 'api_key': 'abc123def456'}
ARGUMENTS = {'page': 2, 'psid': '77', 'flow_id': '9', 'field_name': 'city', 'value': 'Huế'}
REAL_CLIENT = httpx.AsyncClient


class Botcake:
    """Answers every request of the module's HTTP client and keeps what was asked."""

    def __init__(self, status=200, reply=None):
        self.status, self.reply, self.asked = status, reply or {'data': []}, []

    def answer(self, request):
        self.asked.append(request)
        text = json.dumps(self.reply, ensure_ascii=False)
        return httpx.Response(self.status, content=text.encode('utf-8'))

    def __enter__(self):
        def client(**options):
            return REAL_CLIENT(**options, transport=httpx.MockTransport(self.answer))

        self.patch = patch.object(httpx, 'AsyncClient', client)
        self.patch.start()
        return self

    def __exit__(self, *_exc):
        self.patch.stop()


def add(fields=None):
    conn_id, error = mcp_store.add_connection('botcake', {'label': '', 'fields': fields or FIELDS})
    assert conn_id and not error, error
    return conn_id


def resolved(conn_id):
    return next(c for c in mcp_store.resolved(enabled_only=False) if c['id'] == conn_id)


class Discovery(unittest.TestCase):
    def test_a_chat_is_offered_thirteen_tools_and_each_can_be_called(self):
        async def offer_and_call():
            offered, route = await mcp_client.discover_resolved([conn])
            for tool in offered:
                target = route[tool['fn']]
                wanted = target['tool']
                schema = next(t for t in await botcake_tools.list_tools() if t['name'] == wanted)
                args = {name: ARGUMENTS[name] for name in schema['inputSchema']['properties']}
                text = await mcp_client.pool.call_tool(target['spec'], wanted, args)
                self.assertEqual(json.loads(text), {'data': []}, wanted)
            return [route[tool['fn']]['tool'] for tool in offered]

        conn = resolved(add())
        with Botcake() as botcake:
            names = asyncio.run(offer_and_call())
        self.assertEqual(sorted(names), sorted(botcake_tools.TOOL_NAMES))
        self.assertEqual(len(botcake.asked), 13)
        for request in botcake.asked:
            self.assertTrue(str(request.url).startswith(PAGE_URL + '/'), request.url)
            self.assertEqual(request.headers['access-token'], FIELDS['api_key'])
        sent = [json.loads(r.content) for r in botcake.asked if r.method == 'POST']
        self.assertCountEqual(
            sent, [{'field_name': 'city', 'value': 'Huế'}, {'psid': '77', 'flow_id': '9'}]
        )


class Card(unittest.TestCase):
    def test_levels_of_the_card_match_what_each_tool_does(self):
        card = mcp_catalog.get('botcake')
        for tool in asyncio.run(botcake_tools.list_tools()):
            name = tool['name']
            hinted = mcp_catalog.with_server_hints(card, tool.get('annotations'))
            level = mcp_catalog.classify(hinted, name)
            self.assertEqual(level, mcp_catalog.classify(card, name), name)
            self.assertEqual(level == 'read', botcake_tools.is_read_only(name), name)
        self.assertEqual(mcp_catalog.classify(card, 'botcake_send_flow'), 'danger')
        self.assertEqual(mcp_catalog.classify(card, 'botcake_customer_fields_set'), 'write')
        self.assertIn(card['validate']['tool'], botcake_tools.TOOL_NAMES)
        self.assertEqual({f['key'] for f in card['auth']['fields']}, {'page_id', 'api_key'})


class ConnectForm(unittest.TestCase):
    def press_connect(self, fields=FIELDS):
        client = TestClient(main.app, base_url='http://127.0.0.1:7777')
        payload = {'connector_id': 'botcake', 'fields': fields}
        return client.post('/connect/add', json=payload).json()

    def test_page_name_becomes_the_account_name(self):
        with Botcake(reply={'page_name': 'Tiệm Bánh Huế', 'data': [{'name': 'VIP'}]}) as botcake:
            answer = self.press_connect()
        self.assertEqual((answer['ok'], answer['label'], answer['tools']), (True, 'Tiệm Bánh Huế', 13))
        self.assertEqual([str(r.url) for r in botcake.asked], [PAGE_URL + '/get_list_tag'])

    def test_refused_key_shows_botcakes_words_and_keeps_nothing(self):
        before = {c['id'] for c in mcp_store.resolved(enabled_only=False)}
        with Botcake(401, {'message': 'Token không hợp lệ'}):
            answer = self.press_connect()
        self.assertFalse(answer['ok'])
        self.assertIn('401', answer['error'])
        self.assertIn('Token không hợp lệ', answer['error'])
        self.assertNotIn(FIELDS['api_key'], answer['error'])
        self.assertEqual({c['id'] for c in mcp_store.resolved(enabled_only=False)}, before)

    def test_a_connection_without_a_key_calls_nobody(self):
        conn = resolved(add({'page_id': '1', 'api_key': 'k'}))
        with Botcake() as botcake:
            text = asyncio.run(
                mcp_client.pool.call_tool(
                    {**mcp_client._conn_spec(conn), 'key': 'no-key', 'secrets': {'page_id': '1'}},
                    'botcake_tags',
                    {},
                )
            )
        self.assertTrue(text.startswith('ERROR: '), text)
        self.assertIn('Kết nối', text)
        self.assertEqual(botcake.asked, [])


class EarlierRelease(unittest.TestCase):
    def test_saved_connection_needs_no_new_field(self):
        # The two secrets as 1.176.0 kept them, one with a page id saved as a number.
        for page_id in ('104857600123456', 104857600123456):
            conn_id = add({'page_id': page_id, 'api_key': 'abc123def456'})
            with Botcake() as botcake:
                outcome = asyncio.run(mcp_hub.validate_connection(conn_id))
            self.assertTrue(outcome['ok'], outcome)
            self.assertEqual(outcome['tools'], 13)
            self.assertEqual(str(botcake.asked[0].url), PAGE_URL + '/get_list_tag')


if __name__ == '__main__':
    unittest.main()
