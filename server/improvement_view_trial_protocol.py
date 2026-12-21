"""Hình dạng và danh tính đóng của Trial v4; không mang quyền về nguồn, cấp phép, SQL hay native."""

from improvement_cases import _fields as _exact_fields
from improvement_experiment_protocol import _digest, _freeze, _id, validate_request_v2
from improvement_store import _hash as _stable_hash, _json as _canonical_json

_V4_KEYS = frozenset(
    (
        'version pins case_set_id case_id variant repeat engine_config baseline_context_hash'
        ' target_generations deadline_at lineage view'
    ).split()
)
# Request v4 được phép có thêm đúng một khoá này (trial của comparison 'final').
_V4_KEYS_QUALIFIED = _V4_KEYS | {'qualification_id'}
_MAX_REQUEST_BYTES = 64 * 1024
_VIEW_FIELDS = ('view_id', 'view_hash', 'binding_hash')

# Thứ tự các phần tạo nên khoá logic của một trial v4: (nhóm trong request, tên trường).
_IDENTITY = (
    ('pins', 'experiment_id'),
    ('lineage', 'comparison_id'),
    ('lineage', 'comparison_hash'),
    ('lineage', 'arm_hash'),
    ('lineage', 'pair_id'),
    ('lineage', 'cell_position'),
    (None, 'case_set_id'),
    (None, 'case_id'),
    (None, 'repeat'),
    (None, 'variant'),
    ('view', 'view_id'),
    ('view', 'view_hash'),
    ('view', 'binding_hash'),
)


def _looks_like_v4(candidate):
    """Đúng khi đây là dict có đủ bộ khoá v4 (có hay không qualification_id) và version là số 4."""
    if type(candidate) is not dict or set(candidate) not in (_V4_KEYS, _V4_KEYS_QUALIFIED):
        return False
    marker = candidate.get('version')
    return type(marker) is int and marker == 4


def _validate_view(view):
    _exact_fields(view, set(_VIEW_FIELDS))
    first, *hashes = _VIEW_FIELDS
    _id(view[first])
    for name in hashes:
        _digest(view[name])


def validate_request_v4(value):
    frozen = _freeze(value)
    if not _looks_like_v4(frozen):
        raise ValueError('invalid_view_trial_request')
    view = frozen['view']
    _validate_view(view)
    # Phần kiểm hình dạng thuần được mượn từ v2 qua một bản sao tạm. Bản sao ấy không bao giờ đi tới
    # hash của request, ô logic, cơ sở dữ liệu, quyền của host hay nơi dùng lúc chạy.
    borrowed = {name: part for name, part in frozen.items() if name != 'view'}
    borrowed['version'] = 2
    normalized = validate_request_v2(borrowed)
    normalized.update(version=4, view=view)
    size = len(_canonical_json(normalized).encode('utf-8'))
    if size > _MAX_REQUEST_BYTES:
        raise ValueError('view_trial_request_too_large')
    return normalized


def logical_key_v4(value):
    checked = validate_request_v4(value)
    pieces = ['improvement-trial-v4']
    pieces.extend(
        (checked if group is None else checked[group])[field] for group, field in _IDENTITY
    )
    return _stable_hash(pieces)
