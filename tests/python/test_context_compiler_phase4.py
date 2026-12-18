from _paths import ROOT, SERVER  # noqa: E402,F401

import json
import sqlite3

from capability_registry import CapabilityRegistry
from context_compiler import (
    CORE_CONTRACT,
    CompileRequest,
    ContextCompiler,
    DeterministicQualityGate,
    GenericChatRenderer,
    HeuristicTokenizer,
)
from context_runtime import ObserveRuntime

# Ghim đồng hồ: capsule mang theo giờ thật, nên thời điểm biên soạn cũng là
# một đầu vào của capsule hash. Không ghim thì hai lần biên soạn rơi hai bên
# mốc phút sẽ ra hai hash khác nhau và bất biến dưới đây thỉnh thoảng đỏ -
# loại đỏ tệ nhất vì chạy lại là xanh.
import context_compiler as _cc
from datetime import datetime as _dt, timedelta as _td, timezone as _tz

_cc._DONG_HO_NOW = lambda: _dt(2026, 8, 3, 21, 34, tzinfo=_tz(_td(hours=7)))


def _utility(label, description_val, layout=None):
    return {
        'fn': label,
        'name': label,
        'server': 'synthetic',
        'description': description_val,
        'schema': layout or {'type': 'object', 'properties': {'q': {'type': 'string'}}},
    }


def _catalog_reg(tmp_path, additional=0):
    catalog_reg = CapabilityRegistry(tmp_path)
    tools = [
        _utility(
            'calendar_list',
            'Đọc lịch hôm nay',
            {'type': 'object', 'properties': {'date': {'type': 'string'}}, 'required': ['date']},
        ),
        _utility('vault_write', 'Ghi note vào vault'),
    ]
    endpoint = {
        'calendar_list': {
            'source_type': 'mcp',
            'source_id': 'calendar',
            'effect': 'read',
            'required_mode': 'readonly',
            'health': 'healthy',
        },
        'vault_write': {
            'source_type': 'builtin',
            'source_id': 'naota',
            'effect': 'write',
            'required_mode': 'safe',
            'health': 'healthy',
        },
    }
    for idx in range(additional):
        label = f'irrelevant_{idx:04d}'
        tools.append(_utility(label, f'Unrelated synthetic capability {idx}'))
        endpoint[label] = {
            'source_type': 'plugin',
            'source_id': f'p{idx}',
            'effect': 'read',
            'required_mode': 'readonly',
            'health': 'healthy',
        }
    catalog_reg.refresh_tools('brain-a', tools, endpoint)
    catalog_reg.refresh_model_profile('groq', 'model-a', 'api', True, {'observed': True})
    return catalog_reg


def _request_fn(**swap):
    content_data = dict(
        task_id='task-1',
        step_id='step-1',
        objective='Xem lịch hôm nay',
        brain='brain-a',
        channel='dashboard',
        provider='groq',
        model='model-a',
        model_kind='api',
    )
    content_data.update(swap)
    return CompileRequest(**content_data)


def _chosen(catalog_reg, label='calendar_list'):
    entry = catalog_reg.search(label, 'brain-a')[0]
    return {'selected': [{'capability_id': entry['capability_id'], 'name': entry['name']}]}


def test_core_agreement_is_small_and_supplier_independent(tmp_path) -> None:
    setup_obj = json.loads(
        (ROOT / 'tests/fixtures/context_compiler_contract.json').read_text(encoding='utf-8')
    )
    assert len(CORE_CONTRACT) < 1800
    for term_val in setup_obj['required_terms']:
        assert term_val in CORE_CONTRACT
    for term_val in setup_obj['forbidden_terms']:
        assert term_val not in CORE_CONTRACT

    catalog_reg = _catalog_reg(tmp_path)
    assembler = ContextCompiler(catalog_reg)
    for provider in setup_obj['providers']:
        outcome = assembler.compile_shadow(
            _request_fn(provider=provider, model=f'{provider}-model'), {'selected': []}
        )
        assert outcome.status == 'compiled'
        system = outcome.capsule.rendered_request['messages'][0]['content']
        assert all(term_val in system for term_val in setup_obj['required_terms'])


def test_speedy_capsule_has_origin_map_and_is_within_last_allowance(tmp_path) -> None:
    assembler = ContextCompiler(_catalog_reg(tmp_path))
    outcome = assembler.compile_shadow(_request_fn(), {'selected': []})
    assert outcome.status == 'compiled'
    assert outcome.capsule.path == 'fast'
    assert outcome.capsule.capabilities == ()
    assert (
        outcome.trace_report['estimated_input_tokens'] <= outcome.trace_report['max_input_tokens']
    )
    assert outcome.trace_report['preflight_decision'] == 'would_allow'
    assert outcome.trace_report['observe_only'] is True
    # "time" là món bắt buộc từ khi đó: đường tắt không phát tool nào nên nếu
    # capsule không mang theo giờ thì model không có cách nào biết bây giờ mấy
    # giờ, và nó sẽ bịa lý do.
    assert set(outcome.capsule.source_map) == {
        'core',
        'identity',
        'channel',
        'time',
        'output',
        'objective',
    }
    assert outcome.trace_report['source_map_hash']


def test_renderer_bridge_is_counted_later_last_render(tmp_path) -> None:
    class ProviderRenderer(GenericChatRenderer):
        revision = 'provider-demo-v1'

        def render(self, system, user, tools):
            body_data = super().render(system, user, tools)
            body_data['response_format'] = {'type': 'text'}
            return body_data

    assembler = ContextCompiler(_catalog_reg(tmp_path), renderer=ProviderRenderer())
    outcome = assembler.compile_shadow(_request_fn(), {'selected': []})
    assert outcome.status == 'compiled'
    assert outcome.trace_report['renderer_revision'] == 'provider-demo-v1'
    wanted = HeuristicTokenizer('groq', 'model-a').count_rendered(outcome.capsule.rendered_request)
    assert wanted.input_tokens == outcome.trace_report['estimated_input_tokens']


def test_utility_capsule_uses_exact_chosen_layout_only(tmp_path) -> None:
    catalog_reg = _catalog_reg(tmp_path)
    outcome = ContextCompiler(catalog_reg).compile_shadow(_request_fn(), _chosen(catalog_reg))
    assert outcome.status == 'compiled'
    assert outcome.capsule.path == 'tool'
    assert len(outcome.capsule.capabilities) == 1
    callable_obj = outcome.capsule.capabilities[0]['function']
    assert callable_obj['name'] == 'calendar_list'
    assert callable_obj['parameters']['required'] == ['date']
    assert 'vault_write' not in json.dumps(outcome.capsule.rendered_request)
    assert outcome.trace_report['tool_tokens'] > 0
    assert outcome.trace_report['selection_reason'] == 'resolver_rank_then_budget_fit'
    assert (
        outcome.trace_report['estimated_input_tokens'] <= outcome.trace_report['max_input_tokens']
    )


def test_required_entries_too_big_yields_explicit_failure_not_silent_trim(tmp_path) -> None:
    catalog_reg = _catalog_reg(tmp_path)
    catalog_reg.refresh_model_profile(
        'tiny', 'tiny-model', 'api', True, {'max_input_tokens': 120, 'reserved_output_tokens': 50}
    )
    assembler = ContextCompiler(catalog_reg)
    outcome = assembler.compile_shadow(
        _request_fn(provider='tiny', model='tiny-model', objective='x' * 5000), {'selected': []}
    )
    assert outcome.status == 'required_items_too_large'
    assert outcome.capsule is None
    assert outcome.trace_report['preflight_decision'] == 'would_reject'


def test_irrelevant_capabilities_do_not_change_capsule_or_credentials(tmp_path) -> None:
    root_value_catalog_reg = _catalog_reg(tmp_path / 'base')
    big_catalog_reg = _catalog_reg(tmp_path / 'large', additional=400)
    root_value = ContextCompiler(root_value_catalog_reg).compile_shadow(
        _request_fn(), _chosen(root_value_catalog_reg)
    )
    big = ContextCompiler(big_catalog_reg).compile_shadow(_request_fn(), _chosen(big_catalog_reg))
    assert root_value.capsule.capsule_hash == big.capsule.capsule_hash
    assert (
        root_value.trace_report['estimated_input_tokens']
        == big.trace_report['estimated_input_tokens']
    )
    assert root_value.trace_report['selected_count'] == big.trace_report['selected_count'] == 1


def test_allowance_explains_excluded_layout(tmp_path) -> None:
    catalog_reg = _catalog_reg(tmp_path)
    huge_val = _utility(
        'huge_tool',
        'Huge schema',
        {
            'type': 'object',
            'properties': {
                f'field_{idx}': {'type': 'string', 'description': 'z' * 200} for idx in range(150)
            },
        },
    )
    tools = [huge_val]
    endpoint = {
        'huge_tool': {
            'source_type': 'mcp',
            'source_id': 'huge',
            'effect': 'read',
            'required_mode': 'readonly',
            'health': 'healthy',
        }
    }
    catalog_reg.refresh_tools('brain-b', tools, endpoint)
    catalog_reg.refresh_model_profile(
        'tiny', 'budgeted', 'api', True, {'max_input_tokens': 700, 'reserved_output_tokens': 100}
    )
    ceiling_cap = catalog_reg.search('huge', 'brain-b')[0]
    request = _request_fn(
        task_id='t2', step_id='s2', brain='brain-b', provider='tiny', model='budgeted'
    )
    outcome = ContextCompiler(catalog_reg).compile_shadow(
        request, {'selected': [{'capability_id': ceiling_cap['capability_id']}]}
    )
    assert outcome.status == 'compiled'
    assert outcome.trace_report['selected_count'] == 0
    assert outcome.trace_report['excluded'][ceiling_cap['capability_id']] == 'budget'
    assert outcome.trace_report['estimated_input_tokens'] <= 700


def test_grade_guard_baselines_old_style_emitted_without_changing_it() -> None:
    guard = DeterministicQualityGate()
    assert guard.evaluate('q', 'Câu trả lời bình thường', 'dashboard').status == 'pass'
    assert guard.evaluate('q', '', 'dashboard').status == 'fail'
    leaked = guard.evaluate('q', '[NAOTA_ASK] raw control', 'dashboard')
    assert leaked.status == 'revise' and 'control_block_leak' in leaked.reasons
    blocked = guard.evaluate(
        'q', 'Em không có tool để đọc lịch', 'dashboard', compiler_report={'selected_count': 1}
    )
    assert blocked.status == 'gather_more'
    assert guard.evaluate('q', 'x' * 9000, 'telegram').status == 'revise'


def test_assembler_and_grade_footprint_are_descriptor_only(tmp_path) -> None:
    rt_core = ObserveRuntime(
        tmp_path / 'runtime',
        settings_reader=lambda: {'context_runtime': {'mode': 'shadow', 'retention_days': 14}},
    )
    footprint = rt_core.start_turn('sid', 'brain-a', 'dashboard')
    hidden = 'PRIVATE OBJECTIVE MUST NOT PERSIST'
    summary = {
        'status': 'compiled',
        'path': 'fast',
        'capsule_hash': 'abc',
        'estimated_input_tokens': 100,
        'max_input_tokens': 8000,
        'selected_ids': [],
        'excluded': {},
        'preflight_decision': 'would_allow',
    }
    rt_core.record_compiler_shadow(footprint, summary)
    rt_core.record_quality_shadow(
        footprint,
        {'status': 'pass', 'reason_codes': [], 'confidence': 0.9, 'response_chars': len(hidden)},
    )
    rt_core.finish(footprint)
    rt_core.close()
    unparsed = (tmp_path / 'runtime' / 'runtime.db').read_bytes()
    assert hidden.encode() not in unparsed
    database = sqlite3.connect(tmp_path / 'runtime' / 'runtime.db')
    kinds = [
        xval[0]
        for xval in database.execute(
            'SELECT event_type FROM runtime_events WHERE task_id=? ORDER BY seq',
            (footprint.task_id,),
        )
    ]
    assert 'compiler.shadow' in kinds
    assert 'quality.shadow' in kinds


def test_tokenizer_counts_last_rendered_body_data_and_rt_core_calibrates(tmp_path) -> None:
    cred = HeuristicTokenizer('groq', 'model-a', chars_per_token=3.0)
    estimate_val = cred.count_request('system', 'user', [{'name': 'tool'}])
    assert estimate_val.input_tokens >= estimate_val.system_tokens + estimate_val.user_tokens

    rt_core = ObserveRuntime(
        tmp_path,
        settings_reader=lambda: {'context_runtime': {'mode': 'shadow', 'retention_days': 14}},
    )
    footprint = rt_core.start_turn('sid', 'brain', 'dashboard')
    rt_core.set_route(footprint, 'groq', 'model-a')
    rt_core.observe_payload(
        footprint, [{'role': 'user', 'content': 'x' * 300}], provider='groq', model='model-a'
    )
    rt_core.record_usage(footprint, 120, 10)
    stats = rt_core.token_estimate_stats('groq', 'model-a')
    assert stats['samples'] == 1
    assert stats['median_abs_pct_error'] >= 0


def test_phase4_is_overlay_only_by_construction() -> None:
    origin = (SERVER / 'context_compiler.py').read_text(encoding='utf-8')
    main_origin = (SERVER / 'main.py').read_text(encoding='utf-8')
    assert 'def generate(' not in origin
    assert 'observe_only' in origin
    assert '_CONTEXT_COMPILER.compile_shadow' in main_origin
    assert 'await asyncio.to_thread(' in main_origin


def test_unresolved_conflicts_are_surfaced_not_silently_merged_fn(tmp_path) -> None:
    """`conflicts_with` do memory index ghi ra và trước đây KHÔNG ai đọc.

    Nghĩa là hai fact mâu thuẫn cùng vào prompt mà model không biết chúng mâu
    thuẫn - nó sẽ chọn đại một bên và nói chắc nịch."""
    from context_compiler import ContextItem

    catalog_reg = CapabilityRegistry(tmp_path / 'reg')
    assembler = ContextCompiler(catalog_reg)
    entries = (
        ContextItem(
            'mem_a',
            'memory_fact',
            'Giá sỉ là 100k',
            'file:a.md#L1',
            20,
            1.0,
            1.0,
            1.0,
            1.0,
            False,
            'memory_source',
            conflicts_with=('mem_b',),
        ),
        ContextItem(
            'mem_b',
            'memory_fact',
            'Giá sỉ là 120k',
            'file:b.md#L1',
            20,
            1.0,
            1.0,
            1.0,
            1.0,
            False,
            'memory_source',
            conflicts_with=('mem_a',),
        ),
    )
    outcome = assembler.compile_shadow(
        CompileRequest(
            task_id='t',
            step_id='s',
            objective='giá sỉ bao nhiêu',
            brain=str(tmp_path),
            channel='dashboard',
            provider='groq',
            model='m',
            context_items=entries,
        ),
        {'selected': []},
    )
    assert outcome.status == 'compiled'
    system = outcome.capsule.rendered_request['messages'][0]['content']
    assert '100k' in system and '120k' in system
    assert 'CONTRADICT' in system
    assert outcome.trace_report['unresolved_conflicts'] == [['mem_a', 'mem_b']]


def test_quantitative_facts_need_proof(tmp_path) -> None:
    """Spec 16.2. Con số là thứ người dùng hành động theo - nói số mà không có
    nguồn là dạng bịa nguy hiểm nhất."""
    from context_compiler import DeterministicQualityGate

    guard = DeterministicQualityGate()
    pointer = 'evidence://task/t/step/s/ev_1'

    no_origin = guard.evaluate(
        'doanh thu?',
        'Doanh thu hôm qua là 999 triệu, tăng 45%.',
        'dashboard',
        expected_evidence_ref=pointer,
    )
    assert 'quantitative_fact_without_evidence' in no_origin.reasons

    with_origin = guard.evaluate(
        'doanh thu?',
        f'Doanh thu hôm qua là 999 triệu. Nguồn: {pointer}',
        'dashboard',
        expected_evidence_ref=pointer,
    )
    assert 'quantitative_fact_without_evidence' not in with_origin.reasons

    explaining = guard.evaluate(
        'giải thích', 'Quy trình này gồm 3 bước chính.', 'dashboard', expected_evidence_ref=pointer
    )
    assert 'quantitative_fact_without_evidence' not in explaining.reasons

    dialog = guard.evaluate('giải thích', 'Lãi suất thường quanh 8%/năm.', 'dashboard')
    assert 'quantitative_fact_without_evidence' not in dialog.reasons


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
