"""Bookmarks of the Browser page: saving, folders, and the files other browsers export."""

import json

import _paths  # noqa: F401
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import browser_bookmarks as bm
from routes import browser as routes

CHROME = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks</H1>
<DL><p>
    <DT><H3 ADD_DATE="1" PERSONAL_TOOLBAR_FOLDER="true">Thanh dấu trang</H3>
    <DL><p>
        <DT><A HREF="https://shopee.vn/a?x=1&amp;y=2" ICON="data:image/png;base64,AA==">Shopee &amp; bạn</A>
        <DT><H3>Bán hàng</H3>
        <DL><p>
            <DT><A HREF="https://ban.vn/">Bán</A>
            <DT><H3>Kho</H3>
            <DL><p>
                <DT><A HREF="https://kho.vn/"></A>
            </DL><p>
        </DL><p>
        <DT><A HREF="javascript:alert(1)">Xấu</A>
        <DT><A HREF="chrome://settings">Cài đặt</A>
    </DL><p>
    <DT><A HREF="https://ngoai.vn/">Ngoài</A>
</DL><p>
"""
FIREFOX = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<TITLE>Bookmarks</TITLE><H1>Bookmarks Menu</H1>
<DL><p>
    <DT><H3 ADD_DATE="1" PERSONAL_TOOLBAR_FOLDER="true">Bookmarks Toolbar</H3>
    <DL><p><DT><A HREF="https://a.vn/" TAGS="x">A</A>
        <DD>A long description
    </DL><p>
    <HR>    <DT><A HREF="place:sort=8">Recent</A>
    <DT><H3 UNFILED_BOOKMARKS_FOLDER="true">Other</H3>
    <DL><p><DT><A HREF="https://b.vn/">B</A></DL><p>
</DL>
"""


def shape(data):
    names = {row['id']: row['name'] for row in data['folders']}
    return [(names.get(row['folder'], ''), row['title'], row['url']) for row in data['items']]


def test_a_chrome_export(tmp_path):
    data, added = bm.import_html(tmp_path, CHROME.encode())
    assert added == 4
    assert shape(data) == [
        ('', 'Shopee & bạn', 'https://shopee.vn/a?x=1&y=2'),
        ('Bán hàng', 'Bán', 'https://ban.vn/'),
        ('Bán hàng / Kho', 'https://kho.vn/', 'https://kho.vn/'),
        ('', 'Ngoài', 'https://ngoai.vn/'),
    ]
    again, added = bm.import_html(tmp_path, b'\xef\xbb\xbf' + CHROME.encode())
    assert added == 0
    assert shape(again) == shape(data)


def test_a_firefox_export(tmp_path):
    data, added = bm.import_html(tmp_path, FIREFOX.encode())
    assert added == 2
    assert shape(data) == [('', 'A', 'https://a.vn/'), ('Other', 'B', 'https://b.vn/')]


def test_save_change_and_folders(tmp_path):
    data, one = bm.save_item(tmp_path, '', 'https://a.vn/', '  A  \n a ', '', 'Việc')
    folder = data['folders'][0]['id']
    data, same = bm.save_item(tmp_path, '', 'https://a.vn/', 'A2', folder, '')
    assert same == one
    assert shape(data) == [('Việc', 'A2', 'https://a.vn/')]
    data, _ = bm.save_item(tmp_path, '', 'https://b.vn/', '', '', 'việc')
    assert len(data['folders']) == 1, 'the same name must not make a second folder'
    assert bm.rename_folder(tmp_path, folder, 'Mới')['folders'][0]['name'] == 'Mới'
    data = bm.remove_folder(tmp_path, folder)
    assert shape(data) == [('', 'A2', 'https://a.vn/'), ('', 'https://b.vn/', 'https://b.vn/')]
    assert shape(bm.remove_item(tmp_path, one)) == [('', 'https://b.vn/', 'https://b.vn/')]
    with pytest.raises(bm.BookmarkError):
        bm.save_item(tmp_path, one, '', 'x')


def test_a_damaged_file_is_never_overwritten(tmp_path):
    path = tmp_path / 'browser-bookmarks.json'
    path.write_text('{"items": [', encoding='utf-8')
    with pytest.raises(ValueError):
        bm.save_item(tmp_path, '', 'https://a.vn/', 'A')
    assert path.read_text(encoding='utf-8') == '{"items": ['


@pytest.fixture
def client(tmp_path, monkeypatch):
    signed = {'in': True}
    deps = routes.BrowserDeps(
        has_session=lambda _conn: signed['in'],
        brain_root=lambda _brain: tmp_path,
        kept_files=lambda _root: set(),
        state_dir=lambda: tmp_path,
        naota_port=lambda: 1,
    )
    app = FastAPI()
    routes.register(app, deps)
    api = TestClient(app)
    api.signed = signed
    return api


def test_routes(client, tmp_path):
    saved = client.post('/browser/bookmarks', json={'op': 'save', 'url': 'https://a.vn/', 'title': 'A'}).json()
    assert saved['ok'] and saved['items'][0]['id'] == saved['result']
    bad = client.post('/browser/bookmarks', json={'op': 'save', 'url': 'javascript:1', 'title': 'A'})
    assert bad.status_code == 400 and bad.json()['error']
    assert client.post('/browser/bookmarks', json={'op': 'save', 'url': 'file:///c:/a'}).status_code == 400
    got = client.post('/browser/bookmarks/import', content=CHROME.encode()).json()
    assert got['ok'] and got['result'] == 4 and len(got['items']) == 5
    assert client.post('/browser/bookmarks/import', content=b'<p>hello').status_code == 400
    big = client.post('/browser/bookmarks/import', content=b'x' * (bm.MAX_IMPORT_BYTES + 5))
    assert big.json()['code'] == 'big'
    assert len(client.get('/browser/bookmarks').json()['items']) == 5
    assert len(json.loads((tmp_path / 'browser-bookmarks.json').read_text('utf-8'))['items']) == 5


def test_a_sign_in_is_required(client):
    client.signed['in'] = False
    assert client.get('/browser/bookmarks').status_code == 401
    assert client.post('/browser/bookmarks', json={'op': 'remove'}).status_code == 401
    assert client.post('/browser/bookmarks/import', content=b'').status_code == 401
