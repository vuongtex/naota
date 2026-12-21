"""Two consumers of the task skill pin: the lazy skill loader and the hub tool naota_use_skill.
Both must serve the pinned baseline and never slip back to the live file the owner can edit."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import ast
import hashlib
import unittest
from contextlib import ExitStack, contextmanager
from unittest.mock import AsyncMock, patch

import test_improvement_task_skill_scope as scope_fixture
from lazy_skill_runtime import LazySkillSource
import mcp_hub
import skill_router

SCOPE_GONE = 'ERROR: task_skill_scope_unavailable'
NO_SCOPE_DECISION = ('none', 'task_scope_unavailable')
REPORT_REQUEST = {'name': 'report'}
FROZEN_DESCRIPTION = 'Frozen task description'


def tool_description(tools, fn_name='naota_use_skill'):
    return next(tool['description'] for tool in tools if tool['fn'] == fn_name)


def load_function_from_main(name):
    """Compile a single top level function of server/main.py without importing main itself."""
    tree = ast.parse((ROOT / 'server' / 'main.py').read_text(encoding='utf-8'))
    wanted = next(
        node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name
    )
    lone_module = ast.fix_missing_locations(ast.Module(body=[wanted], type_ignores=[]))
    return compile(lone_module, '<actual-shadow-scheduler>', 'exec')


@contextmanager
def offline_discovery(*extra_patches):
    """Keep hub discovery offline: empty cache, no stored connectors, no tool hooks."""
    with ExitStack() as stack:
        for active in (
            patch.object(mcp_hub, '_cache', {}),
            patch('mcp_store.resolved', return_value=[]),
            *extra_patches,
            patch('plugins_host.has_tool_hooks', return_value=False),
        ):
            stack.enter_context(active)
        yield


class TaskSkillConsumerTests(unittest.TestCase):
    # Reuse the real scope fixture so both files drive the same stores and turn plumbing.
    setUp = scope_fixture.TaskSkillScopeTests.setUp
    new_turn = scope_fixture.TaskSkillScopeTests.new_turn
    reset_turns = scope_fixture.TaskSkillScopeTests.reset_turns
    close_scopes = scope_fixture.TaskSkillScopeTests.close_scopes
    open = scope_fixture.TaskSkillScopeTests.open
    events = scope_fixture.TaskSkillScopeTests.events

    def bind_for_test(self):
        """Open a scope and leave it bound for the rest of the test."""
        opened = self.open()
        self.addCleanup(self.m.reset, self.m.bind(opened))
        return opened

    def use_skill_tool(self):
        _, routes = mcp_hub._builtin_tools('full', self.brain)
        return routes['naota_use_skill']['call']

    @contextmanager
    def bound_while_inside(self):
        opened = self.open()
        token = self.m.bind(opened)
        try:
            yield opened
        finally:
            self.m.reset(token)

    def write_body(self, body):
        """Swap the body of the skill file and keep its header."""
        self.path.write_bytes(self.header + body)

    def edit_original(self, old, new):
        self.path.write_bytes(self.original.replace(old, new))

    def pin_events(self):
        return self.events('ordinary_task_skill_asset')

    def scope_events(self):
        return self.events('ordinary_task_skill_scope')

    def resolve_report(self):
        return LazySkillSource(self.registry).resolve(self.brain, 'report')

    def call_tool(self, use_skill, request=REPORT_REQUEST):
        return asyncio.run(use_skill(request))

    def call_watching_usage(self, use_skill):
        """Call the tool with skill_usage.bump mocked; return the answer and that mock."""
        with patch('skill_usage.bump') as bump:
            return self.call_tool(use_skill), bump

    def assert_no_scope(self, decision, answer, bump):
        self.assertEqual((decision.action, decision.reason), NO_SCOPE_DECISION)
        self.assertEqual(answer, SCOPE_GONE)
        bump.assert_not_called()

    def test_lazy_loader_and_hub_return_the_same_pinned_bytes(self):
        use_skill = self.use_skill_tool()
        revision_at_start = self.registry.revision(self.brain)
        opened = self.bind_for_test()
        no_refresh = AssertionError('private source')
        with patch.object(self.registry, 'refresh_skills', side_effect=no_refresh):
            decision = LazySkillSource(self.registry).resolve(self.brain, 'report')
            self.assertEqual(decision.action, 'load')
            # The file changes after pinning, yet the hub still has to return the pinned text.
            self.write_body(b'New mutable body.')
            answer, bump = self.call_watching_usage(use_skill)
            bump.assert_called_once_with(self.brain, 'report')
        self.assertEqual(answer, self.original.decode().replace('\r\n', '\n'))
        item = decision.context_item
        self.assertTrue(item.source_ref.endswith(hashlib.sha256(self.original).hexdigest()))
        self.assertEqual(item.metadata['task_scope_hash'], opened.scope_hash)
        self.assertEqual(len(self.pin_events()), 1)
        self.assertEqual(self.registry.revision(self.brain), revision_at_start)

    def test_router_list_inside_a_task_uses_the_frozen_header_only(self):
        self.bind_for_test()
        self.edit_original(b'English report', b'Changed English title')
        no_full_read = AssertionError('mutable full reader')
        with patch.object(skill_router, 'list_skills', side_effect=no_full_read):
            entries = skill_router.list_enabled_meta(self.brain, 'en')
        self.assertEqual(entries[0]['name'], 'English report')
        self.assertTrue(entries[0]['enabled'])
        self.assertNotIn('Private original body', str(entries))
        self.assertEqual(self.pin_events(), [])

    def test_closed_scope_gives_no_fallback_and_no_usage_count(self):
        use_skill = self.use_skill_tool()
        self.bind_for_test().close()
        no_live_read = AssertionError('mutable read')
        with patch.object(skill_router, 'read_skill_asset', side_effect=no_live_read):
            decision = self.resolve_report()
            answer, bump = self.call_watching_usage(use_skill)
        self.assert_no_scope(decision, answer, bump)

    def test_deleted_sealed_pin_does_not_bring_back_the_old_loader(self):
        use_skill = self.use_skill_tool()
        pin = self.bind_for_test().read('report')
        self.assets.blobs._path(self.owner.brain_id, pin.content_hash).unlink()
        with patch('skill_usage.bump') as bump:
            decision = self.resolve_report()
            answer = self.call_tool(use_skill)
        self.assert_no_scope(decision, answer, bump)

    def test_skill_with_no_body_resolves_to_an_explicit_empty_answer(self):
        self.write_body(b'')
        self.bind_for_test()
        outcome = self.resolve_report()
        self.assertEqual((outcome.action, outcome.reason), ('none', 'body_empty'))

    def test_unclear_request_preloads_nothing_and_keeps_frozen_metadata(self):
        self.bind_for_test()
        loader = LazySkillSource(self.registry)
        outcome = loader.resolve(self.brain, 'use skill unknown', min_score=1)
        # Vague requests are left to router names and turn hints, so nothing gets loaded.
        self.assertEqual(outcome.action, 'none')
        self.edit_original(b'Bao cao du lieu', b'Changed description')
        listed = skill_router.list_enabled_meta(self.brain)
        self.assertEqual(listed[0]['description'], 'Bao cao du lieu')

    def test_without_a_bound_task_the_hub_reads_the_current_file(self):
        use_skill = self.use_skill_tool()
        self.write_body(b'Latest ordinary body.')
        answer, _ = self.call_watching_usage(use_skill)
        self.assertIn('Latest ordinary body.', answer)
        self.assertEqual(self.scope_events(), [])

    def test_hub_checks_the_scope_again_after_the_usage_update(self):
        use_skill = self.use_skill_tool()
        opened = self.bind_for_test()
        with patch('skill_usage.bump', side_effect=lambda *args: opened.close()):
            answer = self.call_tool(use_skill)
        self.assertEqual(answer, SCOPE_GONE)

    def test_task_discovery_uses_its_own_cache_and_never_the_global_one(self):
        where = {'vault_root': self.brain, 'include_plugins': False}

        async def scenario():
            await mcp_hub.discover_all(**where)
            global_cache = dict(mcp_hub._cache)
            self.edit_original(b'Bao cao du lieu', FROZEN_DESCRIPTION.encode())
            with self.bound_while_inside() as opened:
                tools, routes = await mcp_hub.discover_all(**where)
                # Skill names sit in the tool text, descriptions come via find=; both from the pin.
                self.assertIn('report', tool_description(tools))
                lookup = await routes['naota_use_skill']['call']({'find': 'report du lieu'})
                self.assertIn(FROZEN_DESCRIPTION, lookup)
                self.assertEqual(
                    mcp_hub._cache,
                    global_cache,
                    'private descriptor must never update global cache',
                )
                repeat_tools, repeat_routes = await mcp_hub.discover_all(**where)
                self.assertIs(repeat_tools, tools)
                self.assertIs(repeat_routes, routes)
                listed, _ = mcp_hub.registry_inventory(**where)
                self.assertIn('report', tool_description(listed))
                opened.close()
                with self.assertRaises(self.m.ScopeUnavailable):
                    await mcp_hub.discover_all(**where)

        def pass_through(tools, route, *args, **kwargs):
            return tools, route

        no_connectors = patch('mcp_client.discover_resolved', new=AsyncMock(return_value=([], {})))
        with offline_discovery(no_connectors):
            with patch.object(mcp_hub, '_apply_lazy', side_effect=pass_through):
                asyncio.run(scenario())

    def test_scope_closed_during_connector_discovery_publishes_nothing(
        self,
    ):
        async def scenario():
            with self.bound_while_inside() as opened:

                async def closes_scope_midway(*args, **kwargs):
                    opened.close()
                    return [], {}

                with patch('mcp_client.discover_resolved', new=closes_scope_midway):
                    with self.assertRaises(self.m.ScopeUnavailable):
                        await mcp_hub.discover_all(vault_root=self.brain, include_plugins=False)
                self.assertEqual(mcp_hub._cache, {})

        with offline_discovery():
            asyncio.run(scenario())

    def test_shadow_scheduler_skips_live_and_closed_task_data(self):
        scheduled_runs = []

        def note_and_discard(coroutine):
            scheduled_runs.append(True)
            coroutine.close()

        namespace = {'_track_shadow_task': note_and_discard}
        exec(load_function_from_main('_schedule_registry_shadow'), namespace)
        schedule = namespace['_schedule_registry_shadow']
        arguments = (self.trace, str(self.brain), [], {}, 'query', 'openai', 'inert')

        schedule(*arguments)
        self.assertEqual(scheduled_runs, [True])
        with self.bound_while_inside() as opened:
            schedule(*arguments)
            opened.close()
            schedule(*arguments)
        self.assertEqual(
            scheduled_runs,
            [True],
            'neither live nor dead task data may enter global derived source',
        )


if __name__ == '__main__':
    unittest.main()
