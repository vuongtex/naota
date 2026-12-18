"""Lazy-loading and hub consumers share one owned baseline and never drop to a mutable fallback."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import ast
import copy
import hashlib
import unittest
from contextlib import contextmanager
from unittest.mock import patch, AsyncMock

import test_improvement_task_skill_scope as fixture
from lazy_skill_runtime import LazySkillSource
import mcp_hub
import skill_router


class JobSkillConsumerTests(unittest.TestCase):
    setUp = fixture.JobSkillRealmTests.setUp
    new_turn = fixture.JobSkillRealmTests.new_turn
    restart_rounds = fixture.JobSkillRealmTests.restart_rounds
    close_realms = fixture.JobSkillRealmTests.close_realms
    open = fixture.JobSkillRealmTests.open
    events = fixture.JobSkillRealmTests.events

    def bound(self):
        realm = self.open()
        token = self.m.bind(realm)
        self.addCleanup(self.m.reset, token)
        return realm

    def handler(self):
        _, endpoints = mcp_hub._builtin_tools('full', self.brain)
        return endpoints['naota_use_skill']['call']

    @contextmanager
    def attached_here(self):
        realm = self.open()
        token = self.m.bind(realm)
        try:
            yield realm
        finally:
            self.m.reset(token)

    def test_lazy_and_warmed_hub_share_raw_hash_without_global_registry_write(self):
        responder = self.handler()
        prior = self.registry.revision(self.brain)
        realm = self.bound()
        origin = LazySkillSource(self.registry)
        with patch.object(
            self.registry, 'refresh_skills', side_effect=AssertionError('private source')
        ):
            chosen = origin.resolve(self.brain, 'report')
            self.assertEqual(chosen.action, 'load')
            self.path.write_bytes(self.header + b'New mutable body.')
            with patch('skill_usage.bump') as bump:
                observed = asyncio.run(responder({'name': 'report'}))
            bump.assert_called_once_with(self.brain, 'report')
        self.assertEqual(observed, self.original.decode().replace('\r\n', '\n'))
        checksum = hashlib.sha256(self.original).hexdigest()
        self.assertTrue(chosen.context_item.source_ref.endswith(checksum))
        self.assertEqual(chosen.context_item.metadata['task_scope_hash'], realm.scope_hash)
        self.assertEqual(len(self.events('ordinary_task_skill_asset')), 1)
        self.assertEqual(self.registry.revision(self.brain), prior)

    def test_router_metadata_is_frozen_and_header_only_in_bound_task(self):
        self.bound()
        self.path.write_bytes(self.original.replace(b'English report', b'Changed English title'))
        with patch.object(
            skill_router, 'list_skills', side_effect=AssertionError('mutable full reader')
        ):
            records = skill_router.list_enabled_meta(self.brain, 'en')
        self.assertEqual(records[0]['name'], 'English report')
        self.assertTrue(records[0]['enabled'])
        self.assertNotIn('Private original body', str(records))
        self.assertEqual(self.events('ordinary_task_skill_asset'), [])

    def test_closed_bound_lazy_scope_never_falls_back_and_hub_never_counts(self):
        responder = self.handler()
        realm = self.bound()
        realm.close()
        with patch.object(
            skill_router, 'read_skill_asset', side_effect=AssertionError('mutable read')
        ):
            chosen = LazySkillSource(self.registry).resolve(self.brain, 'report')
            with patch('skill_usage.bump') as bump:
                observed = asyncio.run(responder({'name': 'report'}))
        self.assertEqual((chosen.action, chosen.reason), ('none', 'task_scope_unavailable'))
        self.assertEqual(observed, 'ERROR: task_skill_scope_unavailable')
        bump.assert_not_called()

    def test_missing_encrypted_pin_cannot_restore_legacy_loader(self):
        responder = self.handler()
        realm = self.bound()
        resource = realm.read('report')
        self.assets.blobs._path(self.owner.brain_id, resource.content_hash).unlink()
        with patch('skill_usage.bump') as bump:
            chosen = LazySkillSource(self.registry).resolve(self.brain, 'report')
            observed = asyncio.run(responder({'name': 'report'}))
        self.assertEqual((chosen.action, chosen.reason), ('none', 'task_scope_unavailable'))
        self.assertEqual(observed, 'ERROR: task_skill_scope_unavailable')
        bump.assert_not_called()

    def test_bound_empty_body_is_explicit_none_not_legacy_fallback(self):
        self.path.write_bytes(self.header)
        self.bound()
        chosen = LazySkillSource(self.registry).resolve(self.brain, 'report')
        self.assertEqual((chosen.action, chosen.reason), ('none', 'body_empty'))

    def test_ambiguous_bound_selection_keeps_frozen_router_metadata(self):
        self.bound()
        chosen = LazySkillSource(self.registry).resolve(
            self.brain, 'use skill unknown', min_score=1
        )
        # A vague request no longer drops back to the old router: nothing is preloaded, and the router
        # (names) plus the turn suggestions keep control.
        self.assertEqual(chosen.action, 'none')
        self.path.write_bytes(self.original.replace(b'Bao cao du lieu', b'Changed description'))
        self.assertEqual(
            skill_router.list_enabled_meta(self.brain)[0]['description'], 'Bao cao du lieu'
        )

    def test_unbound_warmed_hub_still_reads_new_ordinary_bytes(self):
        responder = self.handler()
        self.path.write_bytes(self.header + b'Latest ordinary body.')
        with patch('skill_usage.bump'):
            observed = asyncio.run(responder({'name': 'report'}))
        self.assertIn('Latest ordinary body.', observed)
        self.assertEqual(self.events('ordinary_task_skill_scope'), [])

    def test_hub_rechecks_scope_after_async_usage_before_returning_body(self):
        responder = self.handler()
        realm = self.bound()

        def withdraw(*args):
            realm.close()

        with patch('skill_usage.bump', side_effect=withdraw):
            observed = asyncio.run(responder({'name': 'report'}))
        self.assertEqual(observed, 'ERROR: task_skill_scope_unavailable')

    def test_actual_discovery_uses_private_task_cache_and_inventory_not_global_warm_metadata(self):
        async def exercise():
            settings = {'vault_root': self.brain, 'include_plugins': False}
            await mcp_hub.discover_all(**settings)
            global_memo = dict(mcp_hub._cache)
            self.path.write_bytes(
                self.original.replace(b'Bao cao du lieu', b'Frozen task description')
            )
            with self.attached_here() as realm:
                tools, endpoints = await mcp_hub.discover_all(**settings)
                description = next(
                    tool['description'] for tool in tools if tool['fn'] == 'naota_use_skill'
                )
                # The tool lists skill names, while descriptions arrive through find=; both read the frozen scope.
                self.assertIn('report', description)
                found = await endpoints['naota_use_skill']['call']({'find': 'report du lieu'})
                self.assertIn('Frozen task description', found)
                self.assertEqual(
                    mcp_hub._cache,
                    global_memo,
                    'private descriptor must never update global cache',
                )
                next_tools, next_endpoints = await mcp_hub.discover_all(**settings)
                self.assertIs(next_tools, tools)
                self.assertIs(next_endpoints, endpoints)
                stock, _ = mcp_hub.registry_inventory(**settings)
                self.assertIn(
                    'report',
                    next(t['description'] for t in stock if t['fn'] == 'naota_use_skill'),
                )
                realm.close()
                with self.assertRaises(self.m.ScopeUnavailable):
                    await mcp_hub.discover_all(**settings)

        with (
            patch.object(mcp_hub, '_cache', {}),
            patch('mcp_store.resolved', return_value=[]),
            patch('mcp_client.discover_resolved', new=AsyncMock(return_value=([], {}))),
            patch('plugins_host.has_tool_hooks', return_value=False),
            patch.object(
                mcp_hub, '_apply_lazy', side_effect=lambda tools, route, *a, **kw: (tools, route)
            ),
        ):
            asyncio.run(exercise())

    def test_discovery_revoked_during_async_connector_read_cannot_publish_or_return_task_tools(
        self,
    ):
        async def exercise():
            with self.attached_here() as realm:

                async def withdraw(*args, **kwargs):
                    realm.close()
                    return [], {}

                with patch('mcp_client.discover_resolved', new=withdraw):
                    with self.assertRaises(self.m.ScopeUnavailable):
                        await mcp_hub.discover_all(vault_root=self.brain, include_plugins=False)
                self.assertEqual(mcp_hub._cache, {})

        with (
            patch.object(mcp_hub, '_cache', {}),
            patch('mcp_store.resolved', return_value=[]),
            patch('plugins_host.has_tool_hooks', return_value=False),
        ):
            asyncio.run(exercise())

    def test_actual_shadow_scheduler_suppresses_live_and_dead_task_projection_publication(self):
        tree = ast.parse((ROOT / 'server' / 'main.py').read_text(encoding='utf-8'))
        function = next(
            copy.deepcopy(node)
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == '_schedule_registry_shadow'
        )
        planned = []

        def track(coroutine):
            planned.append(True)
            coroutine.close()

        env = {'_track_shadow_task': track}
        exec(
            compile(
                ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[])),
                '<actual-shadow-scheduler>',
                'exec',
            ),
            env,
        )

        def trigger():
            env['_schedule_registry_shadow'](
                self.trace, str(self.brain), [], {}, 'query', 'openai', 'inert'
            )

        trigger()
        self.assertEqual(planned, [True])
        with self.attached_here() as realm:
            trigger()
            realm.close()
            trigger()
        self.assertEqual(
            planned, [True], 'neither live nor dead task data may enter global derived source'
        )


if __name__ == '__main__':
    unittest.main()
