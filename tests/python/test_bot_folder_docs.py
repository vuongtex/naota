"""An Agent's attached FOLDER is read whole (sub-folders and files added later included), and internal
files never reach a customer, not even from inside that folder.

    python tests/run.py bot_folder_docs      (no network)
"""

from _paths import SERVER  # noqa: E402,F401  (also puts server/ on sys.path)
import asyncio
import os
import zipfile
from pathlib import Path

import bot_images
import chatbot_doc_tools
import chatbot_grounding
import chatbot_runtime
import mcp_hub
import turn_context

FILES = {
    'cua-hang/bang-gia.md': '# Bảng giá\nÁo lụa Hà Đông giá 320.000đ một chiếc.\n',
    'cua-hang/chinh-sach/doi-tra.md': '# Đổi trả\nĐổi trả trong 7 ngày kể từ lúc nhận hàng.\n',
    'cua-hang/gia-nhap.md': '# Nhập\nÁo lụa Hà Đông nhập 111.000đ.\n',
    'cua-hang/Bảng giá nhập tháng 12.md': '# Nhập\nÁo lụa Hà Đông nhập 112.000đ.\n',
    'cua-hang/Nội bộ/luong.md': '# Lương\nÁo lụa Hà Đông thưởng 5% mỗi chiếc.\n',
    'cua-hang/ghi-chu.md': '---\nnoi_bo: true\n---\n# Ghi chú\nÁo lụa Hà Đông bớt tối đa 70.000đ.\n',
    'cua-hang/CLAUDE.md': '# Lời dặn trợ lý\nÁo lụa Hà Đông: đừng nói giá sàn.\n',
    'cua-hang/huong-dan/gia nhập hội viên.md': '# Hội viên\nThẻ hội viên được giảm 5%.\n',
    'rieng.md': '# Riêng\nKhông gắn vào Agent.\n',
}
OPEN = [
    'cua-hang/bang-gia.md',
    'cua-hang/chinh-sach/doi-tra.md',
    'cua-hang/huong-dan/gia nhập hội viên.md',
]


def make_brain(tmp_path: Path) -> Path:
    brain = tmp_path / 'brain'
    for relative, text in FILES.items():
        target = brain / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
    chatbot_grounding.xoa_cache()
    return brain


def listed(brain, files=('cua-hang',)):
    return sorted(chatbot_grounding.ds_tai_lieu(brain, None, files))


def test_a_folder_gives_its_files_and_sub_folders(tmp_path):
    brain = make_brain(tmp_path)
    assert listed(brain) == sorted(OPEN)
    assert chatbot_grounding.thu_thap(brain, 'áo lụa Hà Đông giá bao nhiêu', files=('cua-hang',))['nguon'] == [
        str(Path('cua-hang/bang-gia.md'))
    ]


def test_a_file_added_or_replaced_later_is_read_on_the_next_question(tmp_path):
    brain = make_brain(tmp_path)
    question = 'khăn len đan tay giá bao nhiêu'
    assert not chatbot_grounding.thu_thap(brain, question, files=('cua-hang',))['co']
    later = brain / 'cua-hang/moi/khan.md'
    later.parent.mkdir()
    later.write_text('# Khăn\nKhăn len đan tay giá 95.000đ.\n', encoding='utf-8')
    assert '95.000đ' in chatbot_grounding.thu_thap(brain, question, files=('cua-hang',))['khoi']
    # Replaced by a copy with an OLDER date (restored from a USB stick, a zip...).
    later.write_text('# Khăn\nKhăn len đan tay giá 88.000đ.\n', encoding='utf-8')
    os.utime(later, (1_600_000_000, 1_600_000_000))
    assert '88.000đ' in chatbot_grounding.thu_thap(brain, question, files=('cua-hang',))['khoi']


def test_word_files_in_the_folder_are_read_too(tmp_path):
    brain = make_brain(tmp_path)
    with zipfile.ZipFile(brain / 'cua-hang/bao-hanh.docx', 'w') as package:
        package.writestr('word/document.xml', '<w:p><w:t>Bảo hành máy khâu 24 tháng.</w:t></w:p>')
    found = chatbot_grounding.thu_thap(brain, 'bảo hành máy khâu mấy tháng', files=('cua-hang',))
    assert '24 tháng' in found['khoi']


def test_internal_files_stay_out_even_when_listed_one_by_one(tmp_path):
    brain = make_brain(tmp_path)
    internal = [name for name in FILES if name not in OPEN and name != 'rieng.md']
    assert listed(brain, tuple(internal)) == []
    assert [name for name in listed(brain, None) if name in internal] == []


def test_document_tools_read_the_folder_and_refuse_internal_files(tmp_path, monkeypatch):
    brain = make_brain(tmp_path)
    monkeypatch.setattr(chatbot_runtime, 'bot_doc_files_by_id', lambda bot_id, partner='': ('cua-hang',))
    _specs, routes = chatbot_doc_tools.build(brain)

    def run(name, args):
        token = turn_context.bind(dict(turn_context.make('zalo_personal', chat_id='5'), bot_id='b1'))
        try:
            return asyncio.run(routes[name]['call'](args))
        finally:
            turn_context.reset(token)

    assert '7 ngày' in run('naota_docs_read', {'path': 'cua-hang/chinh-sach/doi-tra.md'})
    assert 'ERROR' in run('naota_docs_read', {'path': 'cua-hang/gia-nhap.md'})
    found = run('naota_docs_search', {'query': 'áo lụa Hà Đông'}) + run('naota_docs_list', {})
    for secret in ('111.000', '112.000', '70.000', 'thưởng', 'gia-nhap', 'Nội bộ', 'CLAUDE'):
        assert secret not in found, secret


def test_file_tools_of_a_customer_bot_do_not_open_internal_files(tmp_path):
    brain = make_brain(tmp_path)
    bot = mcp_hub._BuiltinKit('auto', str(brain), None, None, True, False, 'vi')
    owner = mcp_hub._BuiltinKit('auto', str(brain), None, None, False, False, 'vi')

    def call(kit, name, **args):
        return asyncio.run(getattr(kit, name)(args))

    assert '320.000' in call(bot, 'read_file', path='cua-hang/bang-gia.md')
    for name in ('cua-hang/gia-nhap.md', 'cua-hang/Nội bộ/luong.md', 'cua-hang/ghi-chu.md', 'cua-hang/CLAUDE.md'):
        answer = call(bot, 'read_file', path=name)
        assert answer.startswith('ERROR') and FILES[name].splitlines()[-1] not in answer, name
        assert not call(owner, 'read_file', path=name).startswith('ERROR'), name
    folder = call(bot, 'list_dir', path='cua-hang')
    assert 'bang-gia.md' in folder and 'gia-nhap' not in folder and 'Nội bộ' not in folder
    hits = call(bot, 'search_files', pattern='Áo lụa')
    assert '320.000' in hits
    for secret in ('111.000', '112.000', '70.000', 'thưởng'):
        assert secret not in hits, secret
    assert '111.000' in call(owner, 'search_files', pattern='Áo lụa')
    edited = call(bot, 'edit_file', path='cua-hang/gia-nhap.md', old_string='Áo lụa', new_string='Áo lụa')
    assert '111.000' not in edited


def test_a_picture_from_an_internal_folder_is_not_sent(tmp_path):
    brain = make_brain(tmp_path)
    for name in ('cua-hang/Nội bộ/bang.jpg', 'cua-hang/ao.jpg'):
        (brain / name).write_bytes(b'x')
    assert bot_images._local_image_path('cua-hang/ao.jpg', str(brain))
    assert bot_images._local_image_path('cua-hang/Nội bộ/bang.jpg', str(brain)) == ''


def test_a_linked_google_file_named_internal_is_left_out(monkeypatch):
    import bot_linked_docs

    def copy(label, title):
        return {'path': label, 'title': label, 'source_title': title, 'text': 'x'}

    found = [copy('Bảng giá', 'Bảng giá'), copy('Giá nhập', 'Bảng'), copy('Bảng', 'Bảng giá nhập')]
    monkeypatch.setattr(bot_linked_docs, 'links_of_agent', lambda *a: [{'url': 'x', 'label': ''}])
    monkeypatch.setattr(bot_linked_docs, 'collect', lambda links: {'docs': found, 'warnings': []})
    monkeypatch.setitem(chatbot_runtime._deps, 'read_agent', lambda *a: ({}, ''))
    docs = chatbot_runtime._linked_docs({'agent': {'slug': 'a'}})['docs']
    assert [d['title'] for d in docs] == ['Bảng giá']


def test_claude_own_tools_refuse_internal_files_in_a_customer_turn():
    import claude_secret_hook

    def ask(name, tool_input, bot=True):
        turn = dict(turn_context.make('zalo_personal', chat_id='5'), **({'bot_id': 'b1'} if bot else {}))
        token = turn_context.bind(turn)
        try:
            request = {'tool_name': name, 'tool_input': tool_input, 'cwd': 'D:/Nội bộ công ty/brain'}
            return bool(asyncio.run(claude_secret_hook.secret_guard_hook(request, None, None)))
        finally:
            turn_context.reset(token)

    secret = {'file_path': 'D:\\Nội bộ công ty\\brain\\cua-hang\\gia-nhap.md'}
    assert ask('Read', secret) and ask('Bash', {'command': 'cat "cua-hang/Bảng giá nhập.md"'})
    assert not ask('Read', secret, bot=False)
    assert not ask('Read', {'file_path': 'D:/Nội bộ công ty/brain/cua-hang/bang-gia.md'})


if __name__ == '__main__':
    import sys

    import pytest

    sys.exit(pytest.main([__file__, '-q']))
