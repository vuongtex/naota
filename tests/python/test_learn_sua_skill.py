"""Self-learning may now EDIT a skill that already exists (op=update), not just add new ones.

`_promote_sync` once refused every skill whose slug was taken ("exists, will not overwrite").
When a conversation revealed a mistake in a skill, the learning pass therefore had two bad
options: drop the fix, or create a near-identical slug beside the original. Agents and workflows
already supported `op=update` behind four guards checked in Python. Skills now follow the same
pattern, plus TWO guards that only skills need:

  5. SYSTEM skills that ship with the app may not be touched. Editing one stops the app from
     updating it, and a built-in capability is silently lost.
  6. Skills the user has DISABLED may not be touched, neither by create nor by update.

Removing any one guard breaks something different, so every guard gets a test of its own.
"""

import _paths  # noqa: F401

import importlib.util
import sys
from pathlib import Path

import yaml

import skill_router
import system_sync
from learn import LearnDeps
from learn import LearnFeature

# These tests switch on skill promotion and nothing else.
SKILL_ONLY_CAPS = {
    'memory': False,
    'wiki': False,
    'skill': True,
    'task': False,
    'agent': False,
    'workflow': False,
}

ORIGINAL_BODY = '## Khi nào dùng\nKhi cần chốt đơn.\n\n## Quy trình\n1. Bước cũ.'
IMPROVED_BODY = ORIGINAL_BODY + '\n2. Bước còn thiếu.'
ADDED_STEP = 'Bước còn thiếu'
SKILL_FRONTMATTER = (
    'name: Chốt đơn\n'
    'description: Chốt đơn cho khách đã hỏi giá.\n'
    'group: Sales\n'
    'status: active\n'
    'created: 2026-01-01\n'
    'model: sonnet\n'
)


def _write_file(path, text):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')


def build_learner(brain_dir):
    """A LearnFeature whose brain, memory, wiki and state all live under `brain_dir`."""
    return LearnFeature(
        LearnDeps(
            build_system_prompt=lambda _name: '',
            brain_root=lambda _name: str(brain_dir),
            brain_memory_dir=lambda _name: brain_dir / 'memory',
            resolve_subfolder=lambda _root, _key, _default: str(brain_dir / 'Wiki'),
            aux_model=lambda: None,
            atomic_write_text=_write_file,
            sessions_store=None,
            state_dir=brain_dir,
            readonly_tools=['Read'],
        )
    )


def write_existing_skill(brain_dir, slug='chot-don', extra_frontmatter='', body=ORIGINAL_BODY):
    """Write skills/<slug>/SKILL.md with the standard frontmatter plus `extra_frontmatter`."""
    skill_file = brain_dir / 'skills' / slug / 'SKILL.md'
    _write_file(skill_file, f'---\n{SKILL_FRONTMATTER}{extra_frontmatter}---\n{body}\n')
    return skill_file


def proposal(**overrides):
    """What the learning fork would hand back for one skill; an update unless overridden."""
    suggested = {
        'op': 'update',
        'slug': 'chot-don',
        'name': 'Chốt đơn',
        'description': 'Chốt đơn cho khách đã hỏi giá.',
        'group': 'Sales',
        'body': IMPROVED_BODY,
        'reason': 'Làm theo skill cũ bị sót bước xác nhận địa chỉ',
        'confidence': 3,
    }
    suggested.update(overrides)
    return suggested


def promote(learner, *proposals, allow_write=True):
    batch = {'skills': list(proposals)}
    config = learner.read_config()
    return learner._promote_sync('brain', batch, config, SKILL_ONLY_CAPS, allow_write=allow_write)


def file_text(skill_file):
    return skill_file.read_text(encoding='utf-8')


def read_skill(skill_file):
    """Split a SKILL.md into (frontmatter as a dict, body without surrounding whitespace)."""
    _before, frontmatter, body = file_text(skill_file).split('---\n', 2)
    return yaml.safe_load(frontmatter), body.strip()


def blocked_for(report, phrase):
    return any(phrase in reason for reason in report['blocked'])


def was_refused(report, skill_file, phrase):
    """True when the skill still has its old body and the report gives `phrase` as the reason."""
    return ADDED_STEP not in file_text(skill_file) and blocked_for(report, phrase)


# Updating works, and in place -----------------------------------------------


def test_sua_tai_cho_khong_de_ra_ban_sao(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    report = promote(learner, proposal())
    assert report['skills_updated'] == ['chot-don'], report
    assert report['skills'] == []
    # No second slug appears beside the original.
    assert list((tmp_path / 'skills').iterdir()) == [skill_file.parent]
    _, body = read_skill(skill_file)
    assert ADDED_STEP in body


def test_giu_nguyen_thu_cua_chu(tmp_path):
    """name, group, status, created and ANY custom field the owner added belong to the OWNER.
    Learning may only change the expertise itself; otherwise every edit would erase choices
    the user made."""
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path, extra_frontmatter='uu_tien: cao\n')
    promote(learner, proposal(name='Tên fork tự đặt', group='Nhóm fork tự đặt'))
    meta, _ = read_skill(skill_file)
    assert meta['name'] == 'Chốt đơn'
    assert meta['group'] == 'Sales'
    assert meta['status'] == 'active'
    # Checked on the raw text: PyYAML turns an unquoted date into datetime.date,
    # while what must survive is the exact line on disk.
    assert 'created: 2026-01-01' in file_text(skill_file)
    assert meta['model'] == 'sonnet'
    assert meta['uu_tien'] == 'cao'
    assert meta['learned_updated']


def test_de_trong_description_la_giu_nguyen_khong_phai_xoa(tmp_path):
    """An empty description would leave the skill unroutable, so a blank from the fork
    means "leave it alone"."""
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    promote(learner, proposal(description=''))
    meta, _ = read_skill(skill_file)
    assert meta['description'] == 'Chốt đơn cho khách đã hỏi giá.'


def test_mo_ta_chu_viet_thi_dung_yen(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    promote(learner, proposal(description='Mô tả máy tự nghĩ.'))
    meta, _ = read_skill(skill_file)
    assert meta['description'] == 'Chốt đơn cho khách đã hỏi giá.'


# Only ever adding ------------------------------------------------------------


def test_phan_cu_dung_yen_dieu_moi_nam_o_cuoi(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    # The rewrite slips the new step in the middle; the old text must not move for it.
    middle = ORIGINAL_BODY.replace('## Quy trình', '## Quy trình\n0. Bước còn thiếu.')
    promote(learner, proposal(body=middle))
    _, body = read_skill(skill_file)
    assert body.startswith(ORIGINAL_BODY), body
    added = body.split('## Bổ sung (tự học)', 1)[1]
    assert 'Quy trình:\n0. Bước còn thiếu.' in added


def test_ban_viet_lai_thieu_mot_dong_cu_thi_bo(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    before = file_text(skill_file)
    report = promote(learner, proposal(body=IMPROVED_BODY.replace('Khi cần chốt đơn.\n', '')))
    assert file_text(skill_file) == before
    assert report['skills_updated'] == []
    assert blocked_for(report, 'thiếu 1 dòng'), report['blocked']


def test_add_rules_noi_vao_cuoi_va_khong_lap(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    for _ in range(2):
        promote(learner, proposal(body='', add_rules=['Hỏi lại địa chỉ trước khi lên đơn.']))
    promote(learner, proposal(body='', add_rules=['Đơn trên 2 triệu thì xin cọc.']))
    _, body = read_skill(skill_file)
    assert body.startswith(ORIGINAL_BODY)
    assert body.count('- Hỏi lại địa chỉ trước khi lên đơn.') == 1
    assert '- Đơn trên 2 triệu thì xin cọc.' in body


def test_khong_co_gi_moi_thi_khong_ghi(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    before = file_text(skill_file)
    report = promote(learner, proposal(body=ORIGINAL_BODY))
    assert file_text(skill_file) == before and report['skills_updated'] == []


def test_ghi_lai_lich_su_sua(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    promote(learner, proposal())
    _, body = read_skill(skill_file)
    assert 'sót bước xác nhận địa chỉ' in body


def test_description_co_dau_hai_cham_van_doc_lai_duoc(tmp_path):
    """The most common way skill frontmatter breaks (see the note on `_skill_frontmatter`):
    a Vietnamese description with a colon, written unquoted, parses as a mapping. The
    forgiving router then returns {} and the skill silently loses ALL of its frontmatter.
    The update path goes through `dump_fm`, not `_skill_frontmatter`, so it needs its own
    check."""
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    with_colon = 'Chốt đơn: khách đã hỏi giá nhưng chưa chốt'
    emptied = file_text(skill_file).replace('Chốt đơn cho khách đã hỏi giá.', "''")
    _write_file(skill_file, emptied)
    promote(learner, proposal(description=with_colon))
    meta = skill_router.split_frontmatter(file_text(skill_file))[0]
    assert meta.get('description') == with_colon


# The six guards -------------------------------------------------------------


def test_rao1_khong_co_file_thi_khong_am_tham_tao_moi(tmp_path):
    learner = build_learner(tmp_path)
    report = promote(learner, proposal(slug='chua-ton-tai'))
    assert not (tmp_path / 'skills' / 'chua-ton-tai').exists()
    assert blocked_for(report, 'chưa có skill'), report['blocked']


def test_rao2_sua_ma_khong_neu_ly_do_thi_chan(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    report = promote(learner, proposal(reason='  '))
    assert was_refused(report, skill_file, 'không nêu lý do'), report['blocked']


def test_rao4_learn_lock_la_cam_dung(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path, extra_frontmatter='learn_lock: true\n')
    report = promote(learner, proposal())
    assert was_refused(report, skill_file, 'learn_lock'), report['blocked']


def test_rao5_skill_he_thong_la_cam(tmp_path):
    """naota-builder ships with the app and updates itself. Editing it would turn that copy
    into the user's own, the app would stop updating it, and a default capability would
    quietly go stale."""
    assert system_sync.is_system_skill('naota-builder')
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path, slug='naota-builder')
    report = promote(learner, proposal(slug='naota-builder'))
    assert was_refused(report, skill_file, 'hệ thống'), report['blocked']


def test_rao6_skill_user_da_tat_thi_khong_hoi_sinh(tmp_path):
    learner = build_learner(tmp_path)
    _write_file(
        tmp_path / 'skills' / '.disabled' / 'chot-don' / 'SKILL.md', '---\nname: x\n---\ncũ'
    )
    report = promote(learner, proposal())
    assert not (tmp_path / 'skills' / 'chot-don').exists()
    assert blocked_for(report, 'đã tắt'), report['blocked']


def test_op_create_van_khong_bao_gio_de_skill_da_co(tmp_path):
    """Create behaves exactly as before: a slug that already exists stops it, no overwrite."""
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    report = promote(learner, proposal(op='create'))
    assert was_refused(report, skill_file, 'đã tồn tại'), report['blocked']


def test_tao_moi_van_chay_binh_thuong(tmp_path):
    learner = build_learner(tmp_path)
    report = promote(learner, proposal(op='create', slug='viet-email'))
    assert report['skills'] == ['viet-email']
    meta, _ = read_skill(tmp_path / 'skills' / 'viet-email' / 'SKILL.md')
    assert meta['origin'] == 'naota-learned'


# Dry run: list the change, write nothing ------------------------------------


def test_dry_run_khong_ghi_gi(tmp_path):
    learner = build_learner(tmp_path)
    skill_file = write_existing_skill(tmp_path)
    report = promote(learner, proposal(), allow_write=False)
    assert report['skills_updated'] == ['chot-don']
    assert ADDED_STEP not in file_text(skill_file)


# The prompt must SHOW which skills can be edited ----------------------------


def test_prompt_liet_ke_skill_da_co_va_dan_nhan_cam(tmp_path):
    learner = build_learner(tmp_path)
    write_existing_skill(tmp_path)
    write_existing_skill(tmp_path, slug='naota-builder')
    write_existing_skill(tmp_path, slug='da-khoa', extra_frontmatter='learn_lock: true\n')
    prompt = learner._build_prompt(SKILL_ONLY_CAPS, 'brain', 'hội thoại')
    for expected in ('SKILL ĐÃ CÓ', '- chot-don', '[hệ thống, cấm sửa]', '[chủ đã khoá]'):
        assert expected in prompt, expected


if __name__ == '__main__':
    if importlib.util.find_spec('pytest') is None:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    import pytest

    sys.exit(pytest.main([__file__, '-q']))
