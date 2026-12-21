"""Đọc biên nhận ngữ nghĩa đã lưu. Tạo đối tượng chỉ giữ tham chiếu, không chụp, không di trú dữ
liệu và không dò gì cả."""

import json
from contextlib import closing

import improvement_candidate_records as candidates
import improvement_store as IM
from improvement_trial_records import _brain

# bảng biên nhận có từ schema version 6; store cũ hơn coi như chưa có biên nhận nào
_MIN_SCHEMA = 6
_LIST_SQL = (
    'SELECT * FROM improvement_semantic_receipts '
    'WHERE candidate_id=? AND brain_id=? ORDER BY created_at, id'
)
# cột được đưa ra ngoài giữ nguyên tên, đứng sau receipt_id
_EXPOSED = (
    'candidate_id',
    'experiment_id',
    'operation_id',
    'result_id',
    'binding_hash',
    'assessment_hash',
    'blob_hash',
    'created_at',
)


def _same_as_written(stored, value, binding, candidate_id) -> bool:
    """Biên nhận còn khớp từng mã băm và từng id như lúc ghi không; kiểm lần lượt, sai là dừng."""
    checks = (
        lambda: IM._hash(value) == stored['blob_hash'],
        lambda: IM._hash(binding) == stored['binding_hash'],
        lambda: value.get('binding') == binding,
        lambda: IM._hash(value.get('assessment')) == stored['assessment_hash'],
        lambda: value.get('candidate_id') == candidate_id,
        lambda: value.get('operation_id') == stored['operation_id'],
        lambda: value.get('result_id') == stored['result_id'],
    )
    return all(check() for check in checks)


def _caller_brain(principal, candidate_id):
    """Kiểm người gọi rồi kiểm id ứng viên; trả bộ não của người gọi."""
    owner = _brain(principal)
    candidates.identifier(candidate_id)
    return owner


def _candidate_receipts(db, brain_id, candidate_id):
    """Mọi biên nhận của ứng viên (ứng viên phải tồn tại), cũ trước mới sau."""
    candidates.CandidateRecords._row(db, brain_id, candidate_id)
    return db.execute(_LIST_SQL, (candidate_id, brain_id)).fetchall()


def _public_view(row):
    """Dạng đưa ra ngoài của một dòng biên nhận: receipt_id rồi tới các cột trong _EXPOSED."""
    view = {'receipt_id': row['id']}
    view.update((name, row[name]) for name in _EXPOSED)
    return view


class SemanticReceipts:
    """Lớp đọc biên nhận ngữ nghĩa của một ImprovementStore thật."""

    public = staticmethod(_public_view)

    def __init__(self, assets):
        concrete = type(assets) is IM.ImprovementStore
        if not concrete:
            raise TypeError('concrete_semantic_store_required')
        self.assets = assets
        self.store = assets.store
        self.blobs = assets.blobs

    def _open(self):
        return closing(self.store._conn())

    def _blob_json(self, principal, digest):
        return json.loads(self.blobs.read(_brain(principal), digest))

    def row(self, connection, principal, candidate_id, receipt_id=None):
        """Đúng một biên nhận của ứng viên (hoặc đúng `receipt_id` nếu có), không thì từ chối."""
        brain = _caller_brain(principal, candidate_id)
        matches = _candidate_receipts(connection, brain, candidate_id)
        if receipt_id is None:
            chosen = matches
        else:
            wanted = candidates.identifier(receipt_id)
            chosen = [item for item in matches if item['id'] == wanted]
        if len(chosen) != 1:
            raise PermissionError('semantic_receipt_unavailable')
        return chosen[0]

    def history(self, principal, candidate_id):
        """Danh sách công khai mọi biên nhận của ứng viên; rỗng khi schema còn quá cũ."""
        brain = _caller_brain(principal, candidate_id)
        listing = []
        if IM._schema_version(self.store) >= _MIN_SCHEMA:
            with self._open() as connection:
                found = _candidate_receipts(connection, brain, candidate_id)
                listing = [self.public(item) for item in found]
        return listing

    def read(self, principal, candidate_id, receipt_id=None):
        """Đọc một biên nhận và nội dung của nó, kiểm lại toàn vẹn trước khi trả."""
        with self._open() as connection:
            stored = self.row(connection, principal, candidate_id, receipt_id)
        value = self._blob_json(principal, stored['blob_hash'])
        binding = self._blob_json(principal, stored['binding_blob_hash'])
        if not _same_as_written(stored, value, binding, candidate_id):
            raise IM.ConflictError('semantic_receipt_changed')
        return self.public(stored), value
