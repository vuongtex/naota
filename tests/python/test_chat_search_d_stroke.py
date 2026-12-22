"""Finding old chats without typing accents.

SQLite's default full-text index folds a letter with one mark ("phạt" is found by "phat") but not
"ề" or "ợ", and never "đ". So "khoan phat" found a message about "điều khoản phạt" while "dieu khoan
phat" and "hop dong" found nothing. The same went for the recall of earlier chats, which looks words
up without accents. Renaming a chat is covered here too: it must not count as new activity.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import sqlite3
import tempfile
from pathlib import Path

import chat_recall
import sessions
from sessions import SessionStore


def ids(rows):
    return {row['session_id'] for row in rows}


def main():
    with tempfile.TemporaryDirectory() as folder:
        store = SessionStore(Path(folder) / 's.db')
        try:
            run(store)
        finally:
            store.close()
        upgrade(Path(folder) / 'old.db')
    print('OK - test_chat_search_d_stroke: all pass')


def run(store):
    contract = store.create_session(brain='brain', channel='web')
    store.append_message(contract, 'user', 'Xem giúp điều khoản phạt trong hợp đồng thuê mặt bằng Đống Đa')
    shoes = store.create_session(brain='brain', channel='web')
    store.append_message(shoes, 'user', 'Bảng giá dép da mùa hè, giao trong 3-5 ngày')

    for typed in (
        'dieu',
        'dieu khoan phat',
        'điều khoản',
        'đieu khoan',
        'DIEU KHOAN',
        'hop dong thue',
        'dong da',
        '"hop dong"',
        'khoan phat',
    ):
        assert ids(store.search(typed)) == {contract}, typed
    assert ids(store.search('dep da')) == {shoes}
    # All the words are still required, and what people type with signs keeps working.
    assert not store.search('dieu khoan dep')
    assert ids(store.search('3-5 ngày')) == {shoes}
    assert ids(store.search('mùa hè, giao')) == {shoes}
    assert ids(store.search('phat*')) == {contract}
    # Explicit operators keep their meaning.
    assert ids(store.search('khoan OR dep')) == {contract, shoes}

    hits = chat_recall.recall(store, 'nhắc lại các điều khoản hợp đồng đó cho anh', brain='brain')
    assert [hit['session_id'] for hit in hits] == [contract]
    hits = chat_recall.recall(store, 'chuyện đống điều kia thế nào', brain='brain')
    assert [hit['session_id'] for hit in hits] == [contract]

    # Without the index (a SQLite built without FTS5) every word still counts, in any order.
    store._fts_enabled = False
    assert ids(store.search('phạt hợp đồng')) == {contract}
    store._fts_enabled = True

    before = store.get_session(contract)['updated_at']
    assert before < store.get_session(shoes)['updated_at']
    store.rename(contract, 'Hợp đồng thuê')
    chat = store.get_session(contract)
    assert chat['title'] == 'Hợp đồng thuê'
    assert chat['updated_at'] == before, 'renaming moved the chat to the top'


def upgrade(path):
    """A store made by an earlier version: its index is rebuilt once, and nothing else changes."""
    store = SessionStore(path)
    chat = store.create_session(brain='brain', channel='web')
    store.append_message(chat, 'user', 'Hợp đồng thuê')
    store.append_message(chat, 'assistant', 'Dạ đã xem')
    store.close()
    db = sqlite3.connect(path)
    db.execute('DROP TABLE messages_fts')
    db.execute('CREATE VIRTUAL TABLE messages_fts USING fts5(content)')
    db.execute('INSERT INTO messages_fts(rowid, content) SELECT id, content FROM messages')
    db.commit()
    db.close()

    store = SessionStore(path)
    try:
        assert ids(store.search('hop dong')) == {chat}
        store.append_message(chat, 'user', 'giá thuê tầng trệt')
        assert ids(store.search('tang tret')) == {chat}
        assert [m['content'] for m in store.get_messages(chat)][:2] == ['Hợp đồng thuê', 'Dạ đã xem']
        rebuilt = []
        store._conn.set_trace_callback(lambda sql: rebuilt.append(sql) if 'DROP TABLE' in sql else None)
        store._fold_all_marks()
        assert not rebuilt, 'the index is rebuilt at every start'
        store.delete(chat)
        assert not store.search('hop dong')
        # A store too big to rebuild during a start keeps the index it has, and still searches.
        store._conn.execute('DROP TABLE messages_fts')
        store._conn.execute('CREATE VIRTUAL TABLE messages_fts USING fts5(content)')
        limit, sessions._FTS_REBUILD_MAX = sessions._FTS_REBUILD_MAX, 1
        rebuilt.clear()
        store._fold_all_marks()
        sessions._FTS_REBUILD_MAX = limit
        assert not rebuilt, 'a very big store is rebuilt during the start'
    finally:
        store.close()


if __name__ == '__main__':
    main()
