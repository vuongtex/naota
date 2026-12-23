"""How the Connect form uses the key exchange (credential_exchange.py through connect_exchange.py).

    python tests/run.py credential_exchange_wiring      (offline: Google, Apify and the check are faked)

Checked from the outside, the way an owner meets it at POST /connect/add:
  - what is typed once (App Password, oauth_token) never reaches the disk nor the child process;
  - a key Apify refuses is shown on the form and saves nothing;
  - the error comes in the language of the browser that pressed Connect;
  - the shipped Google Keep card declares the exchange the app runs;
  - both generations of the Facebook monitor pack get their key checked;
  - a connection saved by an earlier release still opens as it was.
"""

from _paths import SERVER  # noqa: F401  (must come before tempfile and the server modules)
import contextlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

STATE = Path(tempfile.mkdtemp(prefix='naota-keyswap-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import connect_exchange  # noqa: E402
import localefmt  # noqa: E402
import main  # noqa: E402
import mcp_catalog  # noqa: E402
import mcp_hub  # noqa: E402
import mcp_store  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

main.cfgmod.gate_active = lambda: False

APP_PASSWORD = 'zzqk wmxv trbn plcd'
COOKIE = 'oauth2_4/one-time-cookie'
# The card of naota.facebook-monitor as its zip files declare it (1.0.0, then 1.0.1 and later).
# Neither has an exchange entry: the app has to know that this key needs a check.
PACK_CARDS = [
    {
        'id': 'facebook-monitor',
        'name': 'Theo dõi Facebook (Apify)',
        'transport': 'http',
        'url': '',
        'auth': {
            'type': 'apikey',
            'fields': [{'key': 'apify_token', 'label': label, 'env': 'APIFY_TOKEN'}],
        },
        'tool_meta': {'read': ['fb_monitor']},
        'default_perm': 'readonly',
    }
    for label in ('Apify API token', 'Token API của Apify')
]


class FakeGoogle(types.ModuleType):
    """Stands in for the gpsoauth library."""

    def __init__(self, reply):
        super().__init__('gpsoauth')
        self.reply, self.calls = reply, []

    def perform_master_login(self, email, password, device):
        self.calls.append(('password', email, password))
        return self.reply

    def exchange_token(self, email, cookie, device):
        self.calls.append(('cookie', email, cookie))
        return self.reply


async def _accepted(_conn_id):
    return {'ok': True, 'label': '', 'tools': 27, 'error': ''}


def files_on_disk():
    """Everything written under the state folder, as one text."""
    parts = []
    for path in STATE.rglob('*'):
        if path.is_file():
            with contextlib.suppress(OSError):
                parts.append(path.read_bytes().decode('utf-8', 'replace'))
    return '\n'.join(parts)


class ConnectForm(unittest.TestCase):
    def press_connect(self, connector_id, fields, language='vi'):
        client = TestClient(
            main.app, base_url='http://127.0.0.1:7777', cookies={'naota_lang': language}
        )
        with patch.object(mcp_hub, 'validate_connection', _accepted):
            return client.post(
                '/connect/add', json={'connector_id': connector_id, 'fields': fields}
            ).json()

    def saved(self):
        return {conn['id'] for conn in mcp_store.resolved(enabled_only=False)}

    def keep_form(self, **typed):
        blank = dict.fromkeys(('app_password', 'oauth_token', 'master_token', 'unsafe_mode'), '')
        return {'google_email': 'me@gmail.com', **blank, **typed}

    def connect_keep(self, reply, language='vi', **typed):
        google = FakeGoogle(reply)
        with patch.dict(sys.modules, {'gpsoauth': google}):
            return self.press_connect('google-keep', self.keep_form(**typed), language), google

    def test_app_password_becomes_a_master_token_and_is_gone(self):
        answer, google = self.connect_keep({'Token': 'aas_et/fresh'}, app_password=APP_PASSWORD)
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(google.calls, [('password', 'me@gmail.com', APP_PASSWORD.replace(' ', ''))])
        conn = next(c for c in mcp_store.resolved(enabled_only=False) if c['id'] == answer['id'])
        self.assertEqual(conn['env']['GOOGLE_MASTER_TOKEN'], 'aas_et/fresh')
        self.assertEqual(conn['env']['GOOGLE_EMAIL'], 'me@gmail.com')
        self.assertNotIn('app_password', mcp_store.connection_secrets(answer['id']))
        disk = files_on_disk()
        self.assertIn(answer['id'], disk)
        for typed in (APP_PASSWORD, APP_PASSWORD.replace(' ', '')):
            self.assertNotIn(typed, disk + json.dumps(conn, default=str, ensure_ascii=False))

    def test_the_password_check_above_can_fail(self):
        # The same form through a card that forgot to drop the password: it must show up.
        card = json.loads(json.dumps(mcp_catalog.get('google-keep')))
        card['auth']['exchange']['drop'] = []
        with patch.dict(sys.modules, {'gpsoauth': FakeGoogle({'Token': 't'})}):
            kept, error = connect_exchange.exchange_fields(
                card, self.keep_form(app_password=APP_PASSWORD)
            )
        self.assertEqual((kept.get('app_password'), error), (APP_PASSWORD, ''))

    def test_oauth_cookie_route(self):
        answer, google = self.connect_keep(
            {'Token': 'aas_et/cookie'}, oauth_token=COOKIE, app_password=APP_PASSWORD
        )
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(google.calls, [('cookie', 'me@gmail.com', COOKIE)])
        self.assertEqual(
            {'google_email', 'master_token'},
            {k for k, v in mcp_store.connection_secrets(answer['id']).items() if v},
        )

    def test_a_pasted_master_token_never_calls_google(self):
        answer, google = self.connect_keep({}, master_token='aas_et/mine', app_password=APP_PASSWORD)
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(google.calls, [])
        self.assertNotIn('app_password', mcp_store.connection_secrets(answer['id']))

    def test_refusal_is_shown_in_the_language_of_the_browser_and_saves_nothing(self):
        # Offline words of both languages; the machine setting is the other one each time.
        for language, setting, word in (('vi', 'en', 'Thử lần lượt'), ('en', 'vi', 'Try in order')):
            before = self.saved()
            with patch.object(localefmt, '_setting_language', lambda _key, code=setting: code):
                answer, _ = self.connect_keep(
                    {'Error': 'BadAuthentication'}, language, app_password=APP_PASSWORD
                )
            self.assertFalse(answer['ok'])
            self.assertIn(word, answer['error'])
            self.assertIn('accounts.google.com/EmbeddedSetup', answer['error'])
            self.assertIn('oauth_token', answer['error'])
            self.assertNotIn(APP_PASSWORD.replace(' ', ''), answer['error'].replace(' ', ''))
            self.assertEqual(self.saved(), before)

    def test_missing_email_names_the_box_of_the_card(self):
        answer, google = self.connect_keep({}, google_email='  ', app_password=APP_PASSWORD)
        label = next(
            f['label']
            for f in mcp_catalog.get('google-keep')['auth']['fields']
            if f['key'] == 'google_email'
        )
        self.assertIn(label, answer['error'])
        self.assertEqual(google.calls, [])

    def test_facebook_monitor_key_is_checked_before_anything_is_saved(self):
        for card in PACK_CARDS:
            asked = []

            def apify(url, headers=None, timeout=None, asked=asked):
                asked.append((url, headers['Authorization']))
                good = headers['Authorization'] == 'Bearer apify_api_good'
                return types.SimpleNamespace(status_code=200 if good else 401)

            with patch.object(mcp_catalog, 'get', lambda _cid, card=card: card):
                before = self.saved()
                with patch('httpx.get', apify):
                    refused = self.press_connect('facebook-monitor', {'apify_token': 'bad'})
                    self.assertFalse(refused['ok'])
                    self.assertIn('console.apify.com/settings/integrations', refused['error'])
                    self.assertEqual(self.saved(), before)
                    accepted = self.press_connect(
                        'facebook-monitor', {'apify_token': ' apify_api_good '}
                    )
                self.assertTrue(accepted['ok'], accepted)
                secrets = mcp_store.connection_secrets(accepted['id'])
            self.assertEqual(secrets.get('apify_token'), 'apify_api_good')
            self.assertEqual(
                asked,
                [
                    ('https://api.apify.com/v2/users/me', 'Bearer bad'),
                    ('https://api.apify.com/v2/users/me', 'Bearer apify_api_good'),
                ],
            )

    def test_other_cards_pass_through(self):
        given = {'page_id': '1', 'api_key': 'k'}
        self.assertEqual(
            connect_exchange.exchange_fields(mcp_catalog.get('botcake'), given), (given, '')
        )
        self.assertEqual(connect_exchange.exchange_fields(None, None), ({}, ''))

    def test_handlers_added_by_the_app(self):
        card = {
            'id': 'x',
            'auth': {
                'fields': [{'key': 'typed'}],
                'exchange': {'handler': 'mine', 'inputs': ['typed'], 'output': 'key'},
            },
        }
        self.assertIn('Naota', connect_exchange.exchange_fields(card, {'typed': 'a'})[1])
        with patch.dict(connect_exchange.EXTRA_HANDLERS, {'mine': lambda ctx: ('swapped', '')}):
            kept, error = connect_exchange.exchange_fields(card, {'typed': 'a'})
        self.assertEqual((kept, error), ({'typed': 'a', 'key': 'swapped'}, ''))


class ShippedCard(unittest.TestCase):
    def test_google_keep_card(self):
        auth = mcp_catalog.get('google-keep')['auth']
        boxes = {field['key']: field for field in auth['fields']}
        swap = auth['exchange']
        self.assertEqual((swap['handler'], swap['output']), ('google_master_token', 'master_token'))
        for once in ('app_password', 'oauth_token'):
            self.assertIn(once, swap['inputs'])
            self.assertIn(once, swap['drop'])
            self.assertIs(boxes[once]['optional'], True)
            self.assertNotIn('env', boxes[once])  # it cannot reach the child process
        self.assertIs(boxes['master_token']['optional'], True)
        links = [link.get('url') or '' for link in auth['setup']['links']]
        self.assertTrue(any('apppasswords' in url for url in links))
        self.assertTrue(any('EmbeddedSetup' in url for url in links))

    def test_password_given_by_mistake_stays_out_of_the_child_process(self):
        env = mcp_catalog.build_env(
            mcp_catalog.get('google-keep'),
            {'google_email': 'a@b.c', 'app_password': APP_PASSWORD, 'master_token': 'aas_et/x'},
        )
        self.assertNotIn(APP_PASSWORD, str(env))


class EarlierRelease(unittest.TestCase):
    def test_fields_saved_by_an_earlier_release(self):
        # Recorded by running 1.176.0: the fields it handed to the store.
        recorded = {'google_email': 'me@gmail.com', 'master_token': 'aas_et/OLD', 'unsafe_mode': ''}
        google = FakeGoogle({'Token': 'must not be asked'})
        with patch.dict(sys.modules, {'gpsoauth': google}):
            kept, error = connect_exchange.exchange_fields(mcp_catalog.get('google-keep'), recorded)
        self.assertEqual((kept, error, google.calls), (recorded, '', []))


if __name__ == '__main__':
    unittest.main()
