from _paths import ROOT, SERVER  # noqa: E402,F401

import json
import sqlite3
import time

from capability_registry import CapabilityRegistry, brain_scope
from capability_resolver import ActorPolicy, DeterministicResolver
from context_runtime import ObserveRuntime
import mcp_hub


def _utility(label, description, aliases_val=()):
    return {
        'fn': label,
        'server': 'synthetic',
        'name': label,
        'description': description,
        'aliases': list(aliases_val),
        'schema': {'type': 'object', 'properties': {'q': {'type': 'string'}}},
    }


def _capture():
    utilities = [
        _utility(
            'calendar_list', 'Xem lịch và danh sách sự kiện hôm nay', ['xem lịch', 'đọc lịch']
        ),
        _utility('calendar_delete', 'Xóa sự kiện khỏi lịch', ['xóa lịch', 'hủy sự kiện']),
        _utility('vault_write', 'Ghi note vào vault', ['ghi note']),
    ]
    endpoint = {
        'calendar_list': {
            'source_type': 'mcp',
            'source_id': 'calendar-demo',
            'effect': 'read',
            'required_mode': 'readonly',
            'health': 'healthy',
        },
        'calendar_delete': {
            'source_type': 'mcp',
            'source_id': 'calendar-demo',
            'effect': 'danger',
            'required_mode': 'full',
            'health': 'healthy',
        },
        'vault_write': {
            'source_type': 'builtin',
            'source_id': 'naota-core',
            'effect': 'write',
            'required_mode': 'safe',
            'health': 'healthy',
        },
    }
    return utilities, endpoint


def _rt_core_options():
    return {'context_runtime': {'mode': 'shadow', 'retention_days': 14}}


def test_catalog_reg_reload_is_stepwise_steady_and_knowledge_limited(tmp_path) -> None:
    catalog_reg = CapabilityRegistry(tmp_path)
    utilities, endpoint = _capture()
    initial = catalog_reg.refresh_tools('brain-a', utilities, endpoint)
    assert initial['capability_count'] == 3
    assert initial['source_count'] == 2
    assert initial['changed_sources'] == 2
    identifiers_earlier = [xval['capability_id'] for xval in catalog_reg.search('lịch', 'brain-a')]
    edition_earlier = initial['revision']

    other = catalog_reg.refresh_tools('brain-a', utilities, endpoint)
    assert other['changed_sources'] == 0
    assert other['revision'] == edition_earlier
    catalog_reg.close()

    opened_again = CapabilityRegistry(tmp_path)
    assert [
        xval['capability_id'] for xval in opened_again.search('lịch', 'brain-a')
    ] == identifiers_earlier
    assert opened_again.revision('brain-a') == edition_earlier
    assert opened_again.search('lịch', 'brain-b') == []

    modified = [dict(xval) for xval in utilities]
    modified[2] = dict(modified[2], description='Ghi note hoặc báo cáo vào vault')
    refresh = opened_again.refresh_tools('brain-a', modified, endpoint)
    assert refresh['changed_sources'] == 1
    assert refresh['revision'] != edition_earlier
    verify = opened_again.integrity_check('brain-a')
    assert verify['ok'] is True
    assert verify['capabilities'] == 3
    assert verify['duplicate_names'] == 0


def test_native_origin_bridge_hits_center_capture(tmp_path) -> None:
    archive = tmp_path / 'vault'
    archive.mkdir()
    utilities, endpoint = mcp_hub._builtin_tools('full', str(archive))
    assert utilities
    assert set(endpoint) == {utility['fn'] for utility in utilities}
    assert all(endpoint[label]['source_type'] == 'builtin' for label in endpoint)
    assert endpoint['naota_write_file']['effect'] == 'write'
    catalog_reg = CapabilityRegistry(tmp_path / 'state')
    outcome = catalog_reg.refresh_tools(str(archive), utilities, endpoint)
    assert outcome['capability_count'] == len(utilities)
    assert catalog_reg.integrity_check(str(archive))['capabilities'] == len(utilities)


def test_taken_out_origin_is_deactivated_without_affecting_alternate_extent(tmp_path) -> None:
    catalog_reg = CapabilityRegistry(tmp_path)
    utilities, endpoint = _capture()
    catalog_reg.refresh_tools('brain-a', utilities, endpoint)
    catalog_reg.refresh_tools('brain-b', utilities, endpoint)
    only_native = [xval for xval in utilities if xval['fn'] == 'vault_write']
    catalog_reg.refresh_tools('brain-a', only_native, {'vault_write': endpoint['vault_write']})
    assert catalog_reg.search('lịch', 'brain-a') == []
    assert catalog_reg.search('lịch', 'brain-b')


def test_llm_persona_edition_is_steady_until_descriptor_diffs(tmp_path) -> None:
    catalog_reg = CapabilityRegistry(tmp_path)
    first2 = catalog_reg.refresh_model_profile(
        'groq', 'llama-demo', 'api', True, {'supports_tools': True}
    )
    second2 = catalog_reg.refresh_model_profile(
        'groq', 'llama-demo', 'api', True, {'supports_tools': True}
    )
    assert first2 == second2
    prior = catalog_reg.model_revision()
    catalog_reg.refresh_model_profile('groq', 'llama-demo', 'api', True, {'supports_tools': False})
    assert catalog_reg.model_revision() != prior


def test_locator_reference_rigid_sieves_and_is_repeatable(tmp_path) -> None:
    catalog_reg = CapabilityRegistry(tmp_path)
    utilities, endpoint = _capture()
    catalog_reg.refresh_tools('brain-a', utilities, endpoint)
    locator = DeterministicResolver(catalog_reg)
    setup_obj = json.loads(
        (ROOT / 'tests/fixtures/capability_resolver_gold.json').read_text(encoding='utf-8')
    )
    for scenario_item in setup_obj['cases']:
        performer = ActorPolicy(mode=scenario_item['actor_mode'], channel='dashboard')
        single = locator.resolve(scenario_item['query'], 'brain-a', performer)
        pair = locator.resolve(scenario_item['query'], 'brain-a', performer)
        labels = [xval['name'] for xval in single['selected']]
        assert labels == [xval['name'] for xval in pair['selected']], scenario_item['id']
        for wanted in scenario_item.get('expected', []):
            assert wanted in labels, scenario_item['id']
        for banned in scenario_item.get('forbidden', []):
            assert banned not in labels, scenario_item['id']
        if scenario_item.get('expected_miss'):
            assert single['miss_class'] == scenario_item['expected_miss'], scenario_item['id']
        assert single['query_hash'] and scenario_item['query'] not in json.dumps(
            single, ensure_ascii=False
        )


def test_locator_has_no_popularity_tilt_and_summaries_vector_intersection(tmp_path) -> None:
    catalog_reg = CapabilityRegistry(tmp_path)
    utilities, endpoint = _capture()
    catalog_reg.refresh_tools('brain-a', utilities, endpoint)
    goal = catalog_reg.search('ghi note', 'brain-a')[0]['capability_id']

    class FakeEmbedding:
        def search(self, query, brain, limit):
            return [(goal, 0.99), ('cap_missing', 0.8)]

    locator = DeterministicResolver(catalog_reg, embedding=FakeEmbedding())
    summary = locator.resolve('ghi note vào vault', 'brain-a', ActorPolicy(mode='safe'))
    assert summary['selected'][0]['name'] == 'vault_write'
    assert summary['embedding_candidate_count'] == 2
    assert summary['embedding_lexical_overlap'] == 1


def test_rigid_sieves_span_vitality_outcome_effect_and_origin_type(tmp_path) -> None:
    catalog_reg = CapabilityRegistry(tmp_path)
    utilities, endpoint = _capture()
    sick_endpoint = {label: dict(attrs) for label, attrs in endpoint.items()}
    sick_endpoint['calendar_list']['health'] = 'degraded'
    catalog_reg.refresh_tools('brain-a', utilities, sick_endpoint)
    locator = DeterministicResolver(catalog_reg)

    vitality = locator.resolve('xem lịch', 'brain-a', ActorPolicy(mode='full'))
    assert vitality['miss_class'] == 'health'
    outcome_effect = locator.resolve(
        'xóa lịch', 'brain-a', ActorPolicy(mode='full', allowed_effects=frozenset({'none', 'read'}))
    )
    assert outcome_effect['miss_class'] == 'side_effect'
    origin = locator.resolve(
        'xóa lịch', 'brain-a', ActorPolicy(mode='full', allowed_source_types=frozenset({'builtin'}))
    )
    assert origin['miss_class'] == 'source_type'


def test_overlay_reload_is_disabled_warm_location_and_locator_delay_is_capped(tmp_path) -> None:
    main_origin = (SERVER / 'main.py').read_text(encoding='utf-8')
    assert '_track_shadow_task(_job())' in main_origin
    assert 'await asyncio.to_thread(' in main_origin

    catalog_reg = CapabilityRegistry(tmp_path)
    utilities, endpoint = _capture()
    for idx in range(250):
        label = f'unrelated_{idx:03d}'
        utilities.append(_utility(label, f'Synthetic unrelated capability number {idx}'))
        endpoint[label] = {
            'source_type': 'plugin',
            'source_id': f'p{idx}',
            'effect': 'read',
            'required_mode': 'readonly',
            'health': 'healthy',
        }
    catalog_reg.refresh_tools('brain-a', utilities, endpoint)
    locator = DeterministicResolver(catalog_reg)
    launched = time.perf_counter()
    summaries = [
        locator.resolve('ghi note vào vault', 'brain-a', ActorPolicy(mode='safe'))
        for _ in range(30)
    ]
    spent = time.perf_counter() - launched
    assert all(ret['selected'][0]['name'] == 'vault_write' for ret in summaries)
    assert spent < 2.0


def test_overlay_summary_survives_no_question_or_layout(tmp_path) -> None:
    catalog_reg = CapabilityRegistry(tmp_path / 'registry')
    utilities, endpoint = _capture()
    catalog_reg.refresh_tools('brain-a', utilities, endpoint)
    summary = DeterministicResolver(catalog_reg).resolve(
        'PRIVATE QUERY MUST NOT PERSIST ghi note', 'brain-a', ActorPolicy(mode='safe')
    )
    rt_core = ObserveRuntime(tmp_path / 'runtime', settings_reader=_rt_core_options)
    footprint = rt_core.start_turn('sid', 'brain-a', 'dashboard')
    rt_core.record_shadow_resolution(footprint, summary)
    rt_core.finish(footprint)
    rt_core.close()
    unparsed = (tmp_path / 'runtime' / 'runtime.db').read_bytes()
    assert b'PRIVATE QUERY MUST NOT PERSIST' not in unparsed
    assert b'"properties"' not in unparsed
    database2 = sqlite3.connect(tmp_path / 'runtime' / 'runtime.db')
    body_data = database2.execute(
        "SELECT payload_json FROM runtime_events WHERE event_type='resolver.shadow'"
    ).fetchone()[0]
    assert 'query_hash' in body_data
    assert 'selected_ids' in body_data


def test_damaged_catalog_reg_is_quarantined_and_regenerated(tmp_path) -> None:
    location = tmp_path / 'capability_registry.db'
    location.write_bytes(b'not-a-sqlite-database')
    catalog_reg = CapabilityRegistry(tmp_path)
    verify = catalog_reg.integrity_check('brain-a')
    assert verify['ok'] is True
    assert list(tmp_path.glob('capability_registry.db.corrupt-*'))


if __name__ == '__main__':
    # CI chạy TỪNG FILE như script (`python tests/python/test_x.py`), không
    # gọi pytest. Thiếu block này thì file chỉ định nghĩa hàm rồi thoát 0 -
    # test "xanh" mà chưa từng chạy một assertion nào.
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        raise SystemExit(0)
    raise SystemExit(pytest.main([__file__, '-q']))
