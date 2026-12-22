"""The Skills and Workflows pages never lose what the owner has in the files.

- A new skill or workflow whose name is taken is refused: it used to replace the existing one.
- Saving a skill keeps the keys its form does not show (license, allowed-tools, learn_lock).
- Switching a skill on or off while another folder has the same name keeps both.
- Saving a workflow keeps the notes and history in the body of its file.
- A file whose header cannot be read is left alone, not rewritten without its header.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import asyncio
import json
import os
import tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-cap-'))

import main  # noqa: E402
from routes import notes_share, studio  # noqa: E402

BRAIN = Path(tempfile.mkdtemp(prefix='naota-brain-cap-'))
SKILLS = BRAIN / 'skills'
WORKFLOWS = BRAIN / 'workflows'


def run(coroutine):
    """(status, answer) of a route called directly."""
    reply = asyncio.run(coroutine)
    if isinstance(reply, dict):
        return 200, reply
    return reply.status_code, json.loads(reply.body)


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    return path


def save_skill(name, slug='', **fields):
    form = {'description': 'Trả lời khách', 'group': 'Chung', 'body': 'Nội dung mới', **fields}
    return run(studio.save_skill(name=name, slug=slug, brain=str(BRAIN), **form))


def toggle(slug, on):
    return run(studio.skill_toggle(slug=slug, enabled='1' if on else '0', brain=str(BRAIN)))


def save_workflow(name, slug='', **fields):
    form = {'description': 'Mô tả', 'steps': '[]', 'status': 'active', 'group': 'Chung', **fields}
    return run(notes_share.save_workflow(name=name, slug=slug, brain=str(BRAIN), **form))


def test_new_skill_never_replaces_one():
    first = put(SKILLS / 'tra-loi' / 'SKILL.md', '---\nname: Trả lời\n---\n\nBí quyết cũ\n')
    parked = put(SKILLS / '.disabled' / 'cat' / 'SKILL.md', '---\nname: Cất\n---\n\nĐang tắt\n')
    for name in ('Trả lời', 'Cất'):
        status, answer = save_skill(name)
        assert status == 409 and answer['error'], (name, answer)
    assert 'Bí quyết cũ' in first.read_text(encoding='utf-8')
    assert 'Đang tắt' in parked.read_text(encoding='utf-8')
    assert save_skill('Trả lời', slug='tra-loi')[0] == 200, 'editing it still works'
    assert save_skill('Hoàn toàn mới') == (200, {'ok': True, 'slug': 'hoan-toan-moi'})


def test_skill_save_keeps_unknown_keys():
    path = put(
        SKILLS / 'chuan' / 'SKILL.md',
        '---\nname: chuan\nlicense: MIT\nallowed-tools: [Read, Grep]\nlearn_lock: true\n'
        'description_en: Answers\n---\n\nThân\n',
    )
    assert save_skill('Chuẩn', slug='chuan')[0] == 200
    meta = main._read_md(path)[0]
    assert meta['license'] == 'MIT' and meta['allowed-tools'] == ['Read', 'Grep']
    assert meta['learn_lock'] is True and meta['description_en'] == 'Answers'
    assert (meta['name'], meta['description']) == ('Chuẩn', 'Trả lời khách')
    # A header that YAML refuses but a person reads fine keeps its keys as well.
    path.write_text('---\nname: a\ndescription: Dùng: khi\nlicense: MIT\n---\n\nThân\n', 'utf-8')
    assert save_skill('Chuẩn', slug='chuan')[0] == 200
    assert main._read_md(path)[0]['license'] == 'MIT'


def test_switching_keeps_both_folders():
    for on in (False, True):
        slug = f'hai-ban-{on}'.lower()
        live = put(SKILLS / slug / 'SKILL.md', '---\nname: x\n---\n\nBản đang bật\n')
        parked = put(SKILLS / '.disabled' / slug / 'SKILL.md', '---\nname: x\n---\n\nBản đang tắt\n')
        assert toggle(slug, on)[0] == 200
        moved = (live if on else parked).read_text(encoding='utf-8')
        assert ('Bản đang tắt' if on else 'Bản đang bật') in moved
        other = 'Bản đang bật' if on else 'Bản đang tắt'
        kept = [p for p in SKILLS.rglob(f'{slug}*/SKILL.md') if other in p.read_text(encoding='utf-8')]
        assert [p.parent.name for p in kept] == [f'{slug}-2'] and '.disabled' in str(kept[0])
    # The same content twice (a mirror that came back) is not worth a second copy.
    live = put(SKILLS / 'giong' / 'SKILL.md', '---\nname: x\n---\n\nMột\n')
    put(SKILLS / '.disabled' / 'giong' / 'SKILL.md', '---\nname: x y\n---\n\nMột\n')
    assert toggle('giong', False)[0] == 200
    assert not live.exists() and not (SKILLS / '.disabled' / 'giong-2').exists()


def test_skill_in_the_oldest_folder_can_be_switched_and_edited():
    for slug in ('xua-tat', 'xua-sua'):
        put(BRAIN / '.agents' / slug / 'SKILL.md', '---\nname: x\nlicense: MIT\n---\n\nThân\n')
        put(BRAIN / '.agents' / slug / 'mau.txt', 'mẫu')
    assert toggle('xua-tat', False)[0] == 200
    assert (SKILLS / '.disabled' / 'xua-tat' / 'mau.txt').is_file()
    assert not (BRAIN / '.agents' / 'xua-tat').exists()
    assert toggle('xua-tat', True)[0] == 200 and (SKILLS / 'xua-tat' / 'mau.txt').is_file()
    assert save_skill('Xưa', slug='xua-sua')[0] == 200
    assert main._read_md(SKILLS / 'xua-sua' / 'SKILL.md')[0]['license'] == 'MIT'
    assert (SKILLS / 'xua-sua' / 'mau.txt').is_file()


def test_new_workflow_never_replaces_one():
    path = put(WORKFLOWS / 'viet-bai.md', '---\nname: Viết bài\nsteps: [{agent: a}]\n---\n\nx\n')
    status, answer = save_workflow('Viết bài')
    assert status == 409 and answer['error']
    assert main._read_md(path)[0]['steps'] == [{'agent': 'a'}]


def test_workflow_save_keeps_the_body():
    path = WORKFLOWS / 'lich-su.md'
    put(path, '---\nname: L\ndescription: Cũ\n---\n\nCũ\n\n## Lịch sử (tự học)\n- sửa bước 2\n')
    assert save_workflow('L', slug='lich-su', description='Mới')[0] == 200
    body = main._read_md(path)[1]
    assert body.startswith('Mới') and 'sửa bước 2' in body
    put(path, '---\nname: L\ndescription: Cũ\n---\n\nGhi chú tay\n')
    assert save_workflow('L', slug='lich-su', description='Mới')[0] == 200
    assert main._read_md(path)[1] == 'Ghi chú tay'


def test_unreadable_header_is_left_alone():
    broken = '---\nname: a\n  - lệch: [\nsteps:\n- x\n---\n\nThân\n'
    workflow = put(WORKFLOWS / 'hong.md', broken)
    skill = put(SKILLS / 'hong' / 'SKILL.md', broken)
    where = {'slug': 'hong', 'brain': str(BRAIN)}
    for reply in (
        save_workflow('a', slug='hong'),
        run(notes_share.toggle_workflow(**where)),
        save_skill('a', slug='hong'),
        run(studio.skill_set_group(group='B', **where)),
    ):
        assert reply[0] == 422 and reply[1]['error'], reply
    assert workflow.read_text(encoding='utf-8') == skill.read_text(encoding='utf-8') == broken


if __name__ == '__main__':
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith('test_') and callable(test):
            try:
                test()
                print(f'ok   {name}')
            except AssertionError as exc:
                failed += 1
                print(f'FAIL {name}: {exc!r}')
    raise SystemExit(1 if failed else 0)
