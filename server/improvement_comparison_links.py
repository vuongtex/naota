"""Quyết định một comparison dùng bảng liên kết lượt thử nào, chỉ bằng truy vấn SQL.

File này không kiểm quyền, không đọc nguồn và không hỏi native đã sẵn sàng chưa."""

from improvement_experiment_protocol import _id
import improvement_store as IM

_LEGACY_LINKS = 'improvement_experiment_trial_links'
_VIEW_LINKS = 'improvement_view_trial_links'
_PREPARATION_LINKS = 'improvement_preparation_trial_links'

_TABLE_EXISTS_SQL = "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?"
_VIEW_BINDING_SQL = (
    'SELECT 1 FROM improvement_comparison_views WHERE comparison_id=? AND brain_id=?'
)
# Mã lỗi. Comparison đã chạy theo một kiểu liên kết thì không được đổi sang kiểu kia giữa chừng.
_SWITCHED_RUNTIME = 'comparison_runtime_changed'
_NO_VIEW_LINKS = 'view_trial_links_unavailable'
_NO_TRIAL_SCOPE = 'experiment_trial_scope_unavailable'
_VIEW_REQUIRED = 'view_trial_version_required'
_COMPOSED_ARM_SQL = 'SELECT 1 FROM improvement_comparisons WHERE id=? AND brain_id=? AND ordinal=3'


def _any_row(db, query, args) -> bool:
    return db.execute(query, args).fetchone() is not None


def _table_exists(db, name) -> bool:
    return _any_row(db, _TABLE_EXISTS_SQL, (name,))


def _comparison_uses(db, link_table, brain, comparison_id) -> bool:
    """Có hàng nào của comparison này nằm trong bảng liên kết `link_table` chưa."""
    query = f'SELECT 1 FROM {link_table} WHERE comparison_id=? AND brain_id=? LIMIT 1'
    return _any_row(db, query, (comparison_id, brain))


def comparison_tables(connection):
    """Những bảng liên kết đang có, cùng chia một giới hạn số ô comparison."""
    return tuple(name for name in (_LEGACY_LINKS, _VIEW_LINKS) if _table_exists(connection, name))


def experiment_trial_scope(connection, brain, experiment_id):
    """Trả (câu SQL nối bằng UNION ALL, tham số) để lọc lượt thử của một experiment.

    Phạm vi luôn là một câu truy vấn, không bao giờ là một danh sách id dài tuỳ ý."""
    sources = comparison_tables(connection)
    if _table_exists(connection, _PREPARATION_LINKS):
        sources += (_PREPARATION_LINKS,)
    if not sources:
        raise PermissionError(_NO_TRIAL_SCOPE)
    select = 'SELECT trial_id,brain_id FROM {} WHERE brain_id=? AND experiment_id=?'
    sql = ' UNION ALL '.join(select.format(name) for name in sources)
    return sql, (brain, experiment_id) * len(sources)


def comparison_table(connection, brain, comparison_id):
    """Trả bảng liên kết đã chốt cho comparison. Đã gắn view thì không quay về bảng kiểu cũ."""
    view_table_ready = _table_exists(connection, _VIEW_LINKS)
    bound = has_view_binding(connection, brain, comparison_id)
    if bound and not view_table_ready:
        raise IM.ConflictError(_NO_VIEW_LINKS)
    # bảng được chọn và bảng kia; comparison đã có hàng ở bảng kia tức là đã đổi kiểu giữa chừng
    chosen, other = (_VIEW_LINKS, _LEGACY_LINKS) if bound else (_LEGACY_LINKS, _VIEW_LINKS)
    if view_table_ready and _comparison_uses(connection, other, brain, comparison_id):
        raise IM.ConflictError(_SWITCHED_RUNTIME)
    return chosen


def has_view_binding(connection, brain, comparison_id):
    """Comparison đã được gắn một view chưa (id sai thì báo ValueError trước khi truy vấn)."""
    _id(comparison_id)
    return _table_exists(connection, 'improvement_comparison_views') and _any_row(
        connection, _VIEW_BINDING_SQL, (comparison_id, brain)
    )


def _is_composed_arm(db, brain, comparison_id) -> bool:
    """Comparison này là nhánh ghép (ordinal 3) hay không."""
    if not _table_exists(db, 'improvement_comparisons'):
        return False
    return _any_row(db, _COMPOSED_ARM_SQL, (comparison_id, brain))


def require_legacy_comparison(connection, brain, comparison_id):
    # Đã gắn view, hoặc là nhánh ghép, thì phải đi đường view đã duyệt. Nhánh ghép cần view riêng
    # kể cả với baseline đối ứng khi chưa công bố view nào, để đường baseline kiểu cũ không lặng
    # lẽ bỏ qua bước kiểm độc lập rồi đi dò hay gọi native.
    if has_view_binding(connection, brain, comparison_id) or _is_composed_arm(
        connection, brain, comparison_id
    ):
        raise PermissionError(_VIEW_REQUIRED)
