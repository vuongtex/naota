"""Curator dọn MEMORY.md: gỡ dòng mục lục đã hết giá trị.

Vì sao đây là việc đáng làm nhất trong "chống rác tri thức": MEMORY.md được nạp
TRƯỚC MỌI câu hỏi. Nhánh `supersedes` của learn đã biết ghi `superseded_by:` vào
fact cũ, nhưng CHƯA AI gỡ dòng mục lục của nó, nên một thông tin đã nghỉ hưu vẫn
chảy vào ngữ cảnh từng lượt và vẫn chiếm chỗ trong trần ~150 dòng.

Hai loại được gỡ, cả hai đều có bằng chứng cứng: fact đã bị thay thế, và dòng
trỏ vào file không còn tồn tại. Cố ý KHÔNG gỡ theo TUỔI - "chủ làm nước mắm
truyền thống" mười năm sau vẫn đúng, y như lập luận một chiều của `skill_usage`.

Và không bao giờ xoá file fact: chỉ gỡ dòng mục lục."""

from _paths import ROOT, SERVER  # noqa: E402,F401

from learn import LearnDeps, LearnFeature, _da_bi_thay


def _write_fn(path, text) -> None:
    from pathlib import Path

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding='utf-8')


def _feature_fn(tmp_path):
    requirements = LearnDeps(
        build_system_prompt=lambda b: '',
        brain_root=lambda b: str(tmp_path),
        brain_memory_dir=lambda b: tmp_path / 'memory',
        resolve_subfolder=lambda a, b, c: str(tmp_path / 'Wiki'),
        aux_model=lambda: None,
        atomic_write_text=_write_fn,
        sessions_store=None,
        state_dir=tmp_path,
        readonly_tools=['Read'],
    )
    return LearnFeature(requirements)


def _datum(tmp_path, short_id, replaced_by_by='') -> None:
    sup = f'superseded_by: {replaced_by_by}\n' if replaced_by_by else ''
    _write_fn(
        tmp_path / 'memory' / 'facts' / f'{short_id}.md',
        f'---\ntype: business\ncreated: 2026-01-01\n{sup}---\nNội dung.\n',
    )


def _index_fn(tmp_path, *dong_val):
    fp_val = tmp_path / 'memory' / 'MEMORY.md'
    _write_fn(fp_val, '# Ký ức\n\n' + '\n'.join(dong_val) + '\n')
    return fp_val


# == _da_bi_thay ==


def test_nhan_dien_datum_da_bi_thay(tmp_path) -> None:
    _datum(tmp_path, 'gia-cu', replaced_by_by='gia-moi')
    _datum(tmp_path, 'gia-moi')
    entry = tmp_path / 'memory' / 'facts'
    assert _da_bi_thay(entry / 'gia-cu.md')
    assert not _da_bi_thay(entry / 'gia-moi.md')


def test_replaced_by_by_rong_khong_tinh_la_da_thay(tmp_path) -> None:
    """Frontmatter có khoá nhưng bỏ trống thì chưa ai thay thế nó cả."""
    _datum(tmp_path, 'a', replaced_by_by='""')
    assert not _da_bi_thay(tmp_path / 'memory' / 'facts' / 'a.md')


def test_document_hong_hoac_khong_co_thi_tra_False_chu_khong_no(tmp_path) -> None:
    assert not _da_bi_thay(tmp_path / 'memory' / 'facts' / 'khong-ton-tai.md')


# == gỡ dòng mục lục ==


def test_go_dong_cua_datum_da_bi_thay(tmp_path) -> None:
    feature_val = _feature_fn(tmp_path)
    _datum(tmp_path, 'gia-cu', replaced_by_by='gia-moi')
    _datum(tmp_path, 'gia-moi')
    idx_val = _index_fn(
        tmp_path,
        '- [Giá cũ](facts/gia-cu.md) - bảng giá 2025',
        '- [Giá mới](facts/gia-moi.md) - bảng giá 2026',
    )
    ket_val = feature_val._curator_retire_memory(idx_val)
    text = idx_val.read_text(encoding='utf-8')
    assert ket_val['n'] == 1
    assert 'gia-cu.md' not in text
    assert 'gia-moi.md' in text


def test_khong_bao_gio_xoa_document_datum(tmp_path) -> None:
    """Chỉ gỡ dòng mục lục. File vẫn nằm đó, vẫn đọc được, git vẫn hoàn tác
    được."""
    feature_val = _feature_fn(tmp_path)
    _datum(tmp_path, 'gia-cu', replaced_by_by='gia-moi')
    idx_val = _index_fn(tmp_path, '- [Giá cũ](facts/gia-cu.md) - bảng giá 2025')
    feature_val._curator_retire_memory(idx_val)
    assert (tmp_path / 'memory' / 'facts' / 'gia-cu.md').is_file()


def test_go_dong_tro_vao_document_da_xoa(tmp_path) -> None:
    feature_val = _feature_fn(tmp_path)
    idx_val = _index_fn(tmp_path, '- [Đã xoá tay](facts/khong-con.md) - gì đó')
    ket_val = feature_val._curator_retire_memory(idx_val)
    assert ket_val['n'] == 1
    assert 'khong-con.md' not in idx_val.read_text(encoding='utf-8')


def test_khong_go_theo_tuoi_fn(tmp_path) -> None:
    """Fact cũ mà vẫn đúng thì phải ở lại. Vắng tín hiệu không phải bằng chứng
    vô dụng."""
    feature_val = _feature_fn(tmp_path)
    _datum(tmp_path, 'nghe-nghiep')
    idx_val = _index_fn(tmp_path, '- [Nghề](facts/nghe-nghiep.md) - làm nước mắm truyền thống')
    assert feature_val._curator_retire_memory(idx_val) is None
    assert 'nghe-nghiep.md' in idx_val.read_text(encoding='utf-8')


def test_giu_nguyen_dong_khong_phai_muc_luc_fn(tmp_path) -> None:
    feature_val = _feature_fn(tmp_path)
    _datum(tmp_path, 'a', replaced_by_by='b')
    _datum(tmp_path, 'b')
    idx_val = _index_fn(
        tmp_path,
        '## Nhóm kinh doanh',
        '- [A](facts/a.md) - cũ',
        '- [B](facts/b.md) - mới',
        '_ghi chú chủ viết tay_',
    )
    feature_val._curator_retire_memory(idx_val)
    text = idx_val.read_text(encoding='utf-8')
    assert '## Nhóm kinh doanh' in text
    assert '_ghi chú chủ viết tay_' in text


def test_chuan_hoa_gach_dai_cu_fn(tmp_path) -> None:
    """MEMORY.md nạp trước mọi câu hỏi, nên gạch dài ở đây vào cả ngữ cảnh lẫn
    giọng đọc. Luật 8 của CLAUDE.md cấm tuyệt đối, mà bản trước đây lại ghi ra
    đúng dấu đó."""
    feature_val = _feature_fn(tmp_path)
    _datum(tmp_path, 'nghe')
    idx_val = _index_fn(tmp_path, '- [Nghề](facts/nghe.md) \u2014 làm nước mắm')
    feature_val._curator_retire_memory(idx_val)
    text = idx_val.read_text(encoding='utf-8')
    assert '\u2014' not in text
    assert '- [Nghề](facts/nghe.md) - làm nước mắm' in text


# == reindex không kéo lại thứ vừa gỡ ==


def test_rebuild_index_khong_keo_lai_datum_da_bi_thay(tmp_path) -> None:
    """Không có rào này thì hai vòng curator đá nhau mãi: một bên gỡ, một bên
    thêm lại."""
    feature_val = _feature_fn(tmp_path)
    _datum(tmp_path, 'gia-cu', replaced_by_by='gia-moi')
    _datum(tmp_path, 'gia-moi')
    idx_val = _index_fn(tmp_path, '- [Giá mới](facts/gia-moi.md) - bảng giá 2026')
    feature_val._curator_reindex_memory('brain', str(tmp_path))
    text = idx_val.read_text(encoding='utf-8')
    assert 'gia-cu.md' not in text
    assert 'gia-moi.md' in text


def test_rebuild_index_van_bo_sung_datum_binh_thuong_con_thieu(tmp_path) -> None:
    feature_val = _feature_fn(tmp_path)
    _datum(tmp_path, 'khach-lon')
    idx_val = _index_fn(tmp_path, '_(Chưa có ký ức nào)_')
    feature_val._curator_reindex_memory('brain', str(tmp_path))
    assert 'khach-lon.md' in idx_val.read_text(encoding='utf-8')


if __name__ == '__main__':
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        raise SystemExit(0)
    raise SystemExit(pytest.main([__file__, '-q']))
