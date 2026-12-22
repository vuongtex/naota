"""The "Theo dõi Facebook" plugin (Apify), checked offline. Run it by hand or in CI:

    python tests/run.py fb_monitor

No network is touched: the Apify token and the actor run are both replaced by stand-ins.

What is checked: the plugin registers exactly one read-only tool, refuses to work before a token
exists, splits a URL list, reads the share count under its several field names, normalises a
post, and the tool itself sends Page links and Group links to their own actors, drops posts
under `min_shares`, puts the most shared first and folds actor errors into one answer.

The connector template `facebook-monitor` is not checked here any more. It moved out of
`system/mcp-catalog.json` into the `naota.facebook-monitor` pack of the store repo
(vuongtex/naota-store), whose `tools/kiem-tra.py` checks its shape on every pull request. That
data can change in the store without a new Naota release, so a copy checked here would only
guard a snapshot, not what users actually install. The plugin below is app code and stays.
"""

from _paths import ROOT  # noqa: F401 - also puts server/ on sys.path
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-fbmon-'))

PLUGIN_FILE = ROOT / 'system' / 'plugins' / 'fb-monitor-apify' / 'plugin.py'
TOKEN = 'APIFYTOK'
PAGE = 'https://fb.com/pageA'
GROUP = 'https://fb.com/groups/123'


def load_plugin():
    loader_spec = importlib.util.spec_from_file_location('fb_monitor_under_test', str(PLUGIN_FILE))
    module = importlib.util.module_from_spec(loader_spec)
    loader_spec.loader.exec_module(module)
    return module


fb = load_plugin()


class ToolCollector:
    """Takes the place of the plugin context and only remembers what was registered."""

    def __init__(self):
        self.registered = []

    def register_tool(self, name, description, handler, schema=None, min_mode='readonly', **rest):
        self.registered.append((name, min_mode))


class Registration(unittest.TestCase):
    def test_one_read_only_tool_named_fb_monitor(self):
        collector = ToolCollector()
        fb.register(collector)
        self.assertEqual(collector.registered, [('fb_monitor', 'readonly')])

    def test_check_blocks_until_a_token_is_connected(self):
        with mock.patch.object(fb, '_connected_id', lambda: None):
            self.assertIn('Chưa kết nối', fb._check() or '')


class PureHelpers(unittest.TestCase):
    def test_url_text_with_commas_and_newlines_becomes_a_list(self):
        raw = 'https://fb.com/a,\n https://fb.com/groups/b'
        self.assertEqual(fb._split_urls(raw), ['https://fb.com/a', 'https://fb.com/groups/b'])

    def test_share_count_is_read_from_either_field_name(self):
        self.assertEqual(fb._shares({'shareCount': '1,234'}), 1234)
        self.assertEqual(fb._shares({'shares': 7}), 7)

    def test_a_raw_post_is_normalised(self):
        raw = {
            'text': 'hello',
            'postUrl': 'u1',
            'shares': 50,
            'likesCount': 10,
            'commentsCount': 3,
            'author': {'name': 'Ann'},
            'groupTitle': 'Deal Hot',
        }
        post = fb._norm(raw)
        self.assertEqual(
            (post['shares'], post['reactions'], post['author'], post['source']),
            (50, 10, 'Ann', 'Deal Hot'),
        )


class FakeApify:
    """Answers each actor run from `replies` (actor -> items, or one value for every actor) and
    writes down (actor, start urls, results limit, token) for every run."""

    def __init__(self, replies):
        self.replies = replies
        self.runs = []

    async def __call__(self, actor, token, input_obj):
        start_urls = [entry['url'] for entry in input_obj['startUrls']]
        self.runs.append((actor, start_urls, input_obj['resultsLimit'], token))
        if isinstance(self.replies, dict) and not self.replies.get('__error'):
            return self.replies.get(actor, [])
        return self.replies


class MonitorTool(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for name, value in (('_connected_id', lambda: 'cfm'), ('_token', lambda: TOKEN)):
            patcher = mock.patch.object(fb, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def call(self, apify, args):
        with mock.patch.object(fb, '_run', apify):
            return await fb._monitor(args, None)

    async def test_pages_and_groups_go_to_their_own_actor_and_results_are_ranked(self):
        apify = FakeApify(
            {
                fb.PAGES_ACTOR: [
                    {'text': 'page viral', 'postUrl': 'p1', 'shares': 300, 'likesCount': 20},
                    {'text': 'page nhẹ', 'postUrl': 'p2', 'shares': 5},
                ],
                fb.GROUPS_ACTOR: [
                    {'text': 'group hot', 'url': 'g1', 'shares': 999, 'groupTitle': 'G'}
                ],
            }
        )
        answer = json.loads(
            await self.call(apify, {'urls': f'{PAGE}, {GROUP}', 'min_shares': 10, 'limit': 25})
        )
        self.assertEqual({run[0] for run in apify.runs}, {fb.PAGES_ACTOR, fb.GROUPS_ACTOR})
        group_run = next(run for run in apify.runs if run[0] == fb.GROUPS_ACTOR)
        self.assertEqual(group_run[1:3], ([GROUP], 25))
        self.assertTrue(all(run[3] == TOKEN for run in apify.runs))
        # The 5-share post falls under min_shares; the rest come most shared first.
        self.assertEqual([post['shares'] for post in answer['posts']], [999, 300])
        self.assertEqual(answer['posts'][0]['text'], 'group hot')

    async def test_error_rows_in_a_dataset_are_reported_not_counted_as_posts(self):
        blocked = {
            'error': 'not_available',
            'errorDescription': 'login required',
            'url': 'https://fb.com/blocked',
        }
        real = {'text': 'real post', 'postUrl': 'p3', 'shares': 20}
        answer = json.loads(await self.call(FakeApify([blocked, real]), {'urls': PAGE}))
        self.assertEqual([post['text'] for post in answer['posts']], ['real post'])
        self.assertTrue(any('not_available' in line for line in answer['errors']))

    async def test_missing_urls_is_an_error(self):
        answer = await self.call(FakeApify([]), {})
        self.assertTrue(answer.startswith('ERROR'))

    async def test_apify_failing_everywhere_gives_one_error_with_the_reason(self):
        answer = await self.call(FakeApify({'__error': 'token sai'}), {'urls': PAGE})
        self.assertTrue(answer.startswith('ERROR'))
        self.assertIn('token sai', answer)


if __name__ == '__main__':
    unittest.main()
