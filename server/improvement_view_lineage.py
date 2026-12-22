"""Lần theo dòng dõi SQL và blob v4 của một view đã khai báo rõ. Việc xem host hiện tại có còn khớp
không là một cổng kiểm riêng, không nằm ở đây."""

import improvement_store as IM
from improvement_blobs import AssetUnavailable
from improvement_experiment_lineage import (
    _comparison_proof,
    _row,
    _same,
    current_fences,
)
from improvement_view_trial_protocol import validate_request_v4
from improvement_view_history import load_history

# dữ liệu lưu bị hỏng (JSON lỗi, thiếu khoá, sai kiểu...) đều được báo là tài sản không dùng được
_CORRUPTION = (TypeError, ValueError, KeyError, UnicodeError, RecursionError)
_BINDING_SQL = (
    'SELECT binding_hash FROM improvement_comparison_views WHERE comparison_id=? AND brain_id=?'
)
_LINK_SQL = (
    'SELECT * FROM improvement_view_trial_links '
    'WHERE comparison_id=? AND brain_id=? AND cell_position=?'
)


def _one_or_refuse(connection, sql, params, refusal):
    """Dòng đầu tiên của truy vấn; không có dòng nào thì từ chối bằng mã `refusal`."""
    record = connection.execute(sql, params).fetchone()
    if record is None:
        raise PermissionError(refusal)
    return record


def _stored_binding(connection, brain, comparison_id):
    """Mã băm binding đã lưu cho bộ view của comparison."""
    params = (comparison_id, brain)
    return _one_or_refuse(connection, _BINDING_SQL, params, 'comparison_views_unavailable')[0]


def _link_expectation(request, proof):
    """Những gì dòng liên kết trial-view của ô phải mang."""
    wanted = dict(
        experiment_id=proof['definition']['experiment_id'],
        request_hash=IM._hash(request),
    )
    for extra in (proof['cell'], request['view']):
        wanted.update(extra)
    return wanted


def _trial_moved(trial, link, request, trial_id) -> bool:
    """Trial mà liên kết trỏ tới có còn đúng trial được hỏi và đúng request đã ghi không."""
    other_trial = trial_id is not None and trial['id'] != trial_id
    if trial['request_hash'] != link['request_hash']:
        return True
    return trial['request_json'] != IM._json(request) or other_trial


def _check_link(connection, brain, request, proof, trial_id):
    """Ô này phải có liên kết trial-view, khớp request và trỏ đúng trial đã ghi."""
    lookup = (proof['comparison']['id'], brain, request['lineage']['cell_position'])
    link = _one_or_refuse(connection, _LINK_SQL, lookup, 'view_trial_link_unavailable')
    _same(_link_expectation(request, proof), link)
    recorded = _row(connection, 'improvement_trials', brain, link['trial_id'])
    if _trial_moved(recorded, link, request, trial_id):
        raise IM.ConflictError('view_trial_link_changed')


def _qualification(connection, brain, request, proof, blobs):
    """Bằng chứng đạt chuẩn chỉ có ở comparison 'final'; request khác mà đòi thì bị từ chối."""
    is_final = proof['comparison']['kind'] == 'final'
    if is_final:
        from improvement_view_qualification_history import load_qualification

        return load_qualification(connection, brain, request, proof, blobs=blobs)
    if request.get('qualification_id'):
        raise PermissionError('unexpected_qualification_claim')
    return None


def _trace(connection, brain, request, *, blobs, current, require_link, trial_id):
    """Dựng dòng dõi đầy đủ: bằng chứng comparison, view, liên kết, đạt chuẩn và rào hiện tại."""
    evidence = _comparison_proof(connection, brain, request, blobs=blobs, current=current)
    history = load_history(connection, brain, evidence, blobs=blobs)
    view = history[request['variant']]
    claimed = {}
    claimed['view_id'] = view['view_id']
    claimed['view_hash'] = view['manifest_hash']
    claimed['binding_hash'] = _stored_binding(connection, brain, evidence['comparison']['id'])
    _same(claimed, request['view'])
    if require_link:
        _check_link(connection, brain, request, evidence, trial_id)
    qualification = _qualification(connection, brain, request, evidence, blobs)
    if current:
        current_fences(connection, brain, evidence)
    result = {**evidence, 'view': view}
    if qualification is not None:
        result['qualification'] = qualification
    return result


def _modes_are_explicit(current, require_link, trial_id) -> bool:
    """`current` và `require_link` phải là bool thật; có `trial_id` thì phải đòi liên kết."""
    if type(current) is not bool or type(require_link) is not bool:
        return False
    return trial_id is None or require_link


def load_view_lineage(connection, brain, value, *, blobs, current, require_link, trial_id=None):
    if not _modes_are_explicit(current, require_link, trial_id):
        raise ValueError('explicit_view_lineage_mode_required')
    checked = validate_request_v4(value)
    options = dict(blobs=blobs, current=current, require_link=require_link, trial_id=trial_id)
    try:
        return _trace(connection, brain, checked, **options)
    except _CORRUPTION as problem:
        # lỗi xung đột hay từ chối giữ nguyên, kể cả khi cùng là ValueError
        if isinstance(problem, (IM.ConflictError, PermissionError)):
            raise
        raise AssetUnavailable('view_lineage_corrupt') from problem
