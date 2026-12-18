from _paths import ROOT, SERVER  # noqa: E402,F401

import json
import sqlite3
from pathlib import Path

from context_runtime import (
    ObserveRuntime,
    bind_trace,
    current_trace,
    payload_attribution,
    reset_trace,
)


def _options(variant='observe', retention=14):
    return {
        'context_runtime': {
            'mode': variant,
            'retention_days': retention,
            'store_content': True,  # runtime Phase 0-1 phải ép false dù bị sửa tay
            'estimate_chars_per_token': 3.0,
        }
    }


def test_body_data_credit_only_yields_sizes() -> None:
    confidential_text = 'noi dung rieng khong duoc luu'
    attrs = payload_attribution(
        [{'role': 'system', 'content': 'luat'}, {'role': 'user', 'content': confidential_text}],
        [{'name': 'demo', 'schema': {'type': 'object'}}],
        chars_per_token=3.0,
    )
    assert attrs['system_chars'] == 4
    assert attrs['user_chars'] == len(confidential_text)
    assert attrs['message_count'] == 2
    assert attrs['tool_count'] == 1
    assert confidential_text not in json.dumps(attrs, ensure_ascii=False)


def test_body_data_credit_splits_scaling_sources_without_storing_add() -> None:
    platform = (
        'CORE PRIVATE\n'
        '# === BỘ NHỚ DÀI HẠN (nạp sẵn) ===\nMEMORY PRIVATE\n'
        '# === SKILL KHẢ DỤNG (router) ===\nSKILL PRIVATE\n'
        '# === KÊNH HỘI THOẠI HIỆN TẠI ===\nCHANNEL PRIVATE'
    )
    attrs = payload_attribution(
        [
            {'role': 'system', 'content': platform},
            {'role': 'system', 'content': 'ROLLING SUMMARY PRIVATE'},
            {'role': 'user', 'content': 'OLD USER PRIVATE'},
            {'role': 'assistant', 'content': 'OLD ASSISTANT PRIVATE'},
            {'role': 'user', 'content': 'CURRENT USER PRIVATE'},
        ]
    )
    assert attrs['core_contract_chars'] > 0
    assert attrs['memory_index_chars'] > 0
    assert attrs['skill_router_chars'] > 0
    assert attrs['channel_contract_chars'] > 0
    assert attrs['unclassified_system_chars'] == len('ROLLING SUMMARY PRIVATE')
    assert attrs['history_user_chars'] == len('OLD USER PRIVATE')
    assert attrs['current_user_chars'] == len('CURRENT USER PRIVATE')
    encoded_val = json.dumps(attrs, ensure_ascii=False)
    for hidden in ('CORE PRIVATE', 'MEMORY PRIVATE', 'SKILL PRIVATE', 'CURRENT USER PRIVATE'):
        assert hidden not in encoded_val


def test_rt_core_lifecycle_reconciles_consumption_and_never_survives_substance(tmp_path) -> None:
    rt_core = ObserveRuntime(tmp_path, settings_reader=lambda: _options())
    footprint = rt_core.start_turn('sid-1', r'D:\brain\demo', 'dashboard')
    assert footprint is not None

    unparsed_person = 'SECRET USER MESSAGE 123456'
    unparsed_platform = 'SECRET SYSTEM PROMPT 654321'
    unparsed_utility = 'SECRET TOOL DESCRIPTION 777777'
    rt_core.set_route(footprint, 'groq', 'llama-test')
    rt_core.observe_payload(
        footprint,
        [
            {'role': 'system', 'content': unparsed_platform},
            {'role': 'user', 'content': unparsed_person},
        ],
        [{'name': 'demo', 'description': unparsed_utility}],
        provider='groq',
        model='llama-test',
    )
    rt_core.record_usage(footprint, 321, 45)
    rt_core.finish(footprint)

    job_item = rt_core.get_task(footprint.task_id)
    assert job_item['status'] == 'COMPLETED'
    assert job_item['runtime_version'] == 'adaptive-v7'
    assert job_item['resolver_policy_version']
    assert job_item['compiler_policy_version']
    assert job_item['registry_revision']
    assert job_item['model_profile_revision']

    frames = rt_core.list_events(footprint.task_id)
    assert [exc['event_type'] for exc in frames] == [
        'task.started',
        'route.observed',
        'payload.observed',
        'usage.observed',
        'task.finished',
    ]
    body_data = next(exc['payload'] for exc in frames if exc['event_type'] == 'payload.observed')
    assert body_data['message_count'] == 2
    assert body_data['tool_count'] == 1
    assert 'content' not in body_data

    rt_core.close()
    database_bytes = (tmp_path / 'runtime.db').read_bytes()
    for unparsed in (unparsed_person, unparsed_platform, unparsed_utility):
        assert unparsed.encode('utf-8') not in database_bytes

    database = sqlite3.connect(tmp_path / 'runtime.db')
    phase = database.execute(
        'SELECT estimated_input_tokens,actual_input_tokens,actual_output_tokens '
        'FROM runtime_steps WHERE id=?',
        (footprint.step_id,),
    ).fetchone()
    assert phase[0] > 0
    assert phase[1:] == (321, 45)
    statuses = [
        ret[0]
        for ret in database.execute(
            'SELECT status FROM quota_reservations WHERE task_id=?', (footprint.task_id,)
        ).fetchall()
    ]
    assert statuses == ['RECONCILED']


def test_multiround_consumption_is_accumulated_and_reservations_reconcile_single_by_single(
    tmp_path,
) -> None:
    rt_core = ObserveRuntime(tmp_path, settings_reader=lambda: _options())
    footprint = rt_core.start_turn('sid', 'brain', 'dashboard')
    notes = [{'role': 'user', 'content': 'synthetic'}]
    initial = rt_core.observe_payload(footprint, notes, provider='groq', model='m')
    other = rt_core.observe_payload(footprint, notes, provider='groq', model='m')
    rt_core.record_usage(footprint, 100, 10)

    database = sqlite3.connect(tmp_path / 'runtime.db')
    assert database.execute(
        'SELECT status,COUNT(*) FROM quota_reservations GROUP BY status'
    ).fetchall() == [('OBSERVED', 1), ('RECONCILED', 1)]
    rt_core.record_usage(footprint, 200, 20)
    assert database.execute(
        'SELECT actual_input_tokens,actual_output_tokens FROM runtime_steps WHERE id=?',
        (footprint.step_id,),
    ).fetchone() == (300, 30)
    assert (
        database.execute(
            'SELECT estimated_input_tokens FROM runtime_steps WHERE id=?', (footprint.step_id,)
        ).fetchone()[0]
        == initial['estimated_input_tokens'] + other['estimated_input_tokens']
    )
    assert (
        database.execute(
            "SELECT COUNT(*) FROM quota_reservations WHERE status='RECONCILED'"
        ).fetchone()[0]
        == 2
    )
    rt_core.finish(footprint)


def test_allowance_deadline_proof_pointer_and_optimistic_release_guard(tmp_path) -> None:
    rt_core = ObserveRuntime(tmp_path, settings_reader=lambda: _options())
    footprint = rt_core.start_turn(
        'sid',
        'brain',
        'dashboard',
        token_budget={'input_tokens': 12000, 'enforced': False},
        deadline_seconds=60,
    )
    proof = rt_core.add_evidence_ref(footprint, 'tool_result', 'PRIVATE SOURCE REF')
    assert proof and proof.startswith('re_')

    database = sqlite3.connect(tmp_path / 'runtime.db')
    job_item = database.execute(
        'SELECT budget_json,deadline_at,version FROM runtime_tasks WHERE id=?', (footprint.task_id,)
    ).fetchone()
    assert json.loads(job_item[0])['input_tokens'] == 12000
    assert job_item[1] is not None
    assert job_item[2] == 1
    assert b'PRIVATE SOURCE REF' not in (tmp_path / 'runtime.db').read_bytes()

    database.execute('UPDATE runtime_tasks SET version=2 WHERE id=?', (footprint.task_id,))
    database.commit()
    assert rt_core.finish(footprint) is False
    assert database.execute(
        'SELECT status,version FROM runtime_tasks WHERE id=?', (footprint.task_id,)
    ).fetchone() == ('RUNNING', 2)
    assert (
        database.execute(
            'SELECT event_type FROM runtime_events WHERE task_id=? ORDER BY seq DESC LIMIT 1',
            (footprint.task_id,),
        ).fetchone()[0]
        == 'task.version_conflict'
    )


def test_variant_disabled_makes_no_database(tmp_path) -> None:
    rt_core = ObserveRuntime(tmp_path, settings_reader=lambda: _options('off'))
    assert rt_core.start_turn('sid', 'brain', 'dashboard') is None
    assert not (tmp_path / 'runtime.db').exists()


def test_footprint_context_is_job_item_on_device(tmp_path) -> None:
    rt_core = ObserveRuntime(tmp_path, settings_reader=lambda: _options())
    footprint = rt_core.start_turn('sid', 'brain', 'dashboard')
    credential = bind_trace(footprint)
    try:
        assert current_trace() is footprint
    finally:
        reset_trace(credential)
    assert current_trace() is None
    rt_core.close()


def test_reference_setup_obj_is_synthetic_and_structurally_finished() -> None:
    setup_obj = json.loads(
        (ROOT / 'tests/fixtures/context_runtime_gold.json').read_text(encoding='utf-8')
    )
    assert setup_obj['privacy'] == 'synthetic-only'
    assert len(setup_obj['cases']) >= 5
    identifiers = set()
    for scenario_item in setup_obj['cases']:
        assert scenario_item['id'] not in identifiers
        identifiers.add(scenario_item['id'])
        assert scenario_item['objective']
        assert isinstance(scenario_item['allowed_capabilities'], list)
        assert isinstance(scenario_item['forbidden_effects'], list)
        assert scenario_item['required_contracts']


def test_old_style_cue_agreement_baseline() -> None:
    origin = (ROOT / 'CLAUDE.md').read_text(encoding='utf-8')
    setup_obj = json.loads(
        (ROOT / 'tests/fixtures/context_runtime_prompt_contract.json').read_text(encoding='utf-8')
    )
    for agreement in setup_obj['contracts']:
        assert any(term in origin for term in agreement['any_of']), agreement['id']


def test_context_rt_core_fallback_is_overlay_and_descriptor_only() -> None:
    config_origin = (SERVER / 'config.py').read_text(encoding='utf-8')
    rt_core_origin = (SERVER / 'context_runtime.py').read_text(encoding='utf-8')
    assert '"mode": "shadow"' in config_origin
    assert '"store_content": False' in rt_core_origin
    for sensitive_val in ('content', 'prompt', 'messages', 'objective', 'query', 'secret'):
        assert f'"{sensitive_val}"' in rt_core_origin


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
