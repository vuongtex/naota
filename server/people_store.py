"""Staff accounts, the groups they talk in and the tasks they hand each other.

One SQLite file (`people.sqlite3`) and one folder of attachments (`people.sqlite3-files`) in the state folder;
both names fall under the .gitignore patterns every released version already has, so going back to an older version
leaves its work tree clean. Neither exists until the owner invites somebody, so a machine used by one person carries
nothing of this.

Nothing here knows about HTTP. Every public call takes the ACTOR, the person asking, and decides from the stored
rows what that person may see or change; the routes add no permission of their own. The rules in one place:

- a member reads a group from the message that was newest when they joined (`since_id`). History, search, quoted
  replies, attachments and task cards all go through the same bound;
- the owner reads every group and is never listed as a member;
- a private task shows to its own creator only, not even to the owner (who sees how many there are);
- the owner is "Chủ" ("Owner") everywhere here: the sign-in name is half of a login and never leaves this module;
- refusals say "not found" for anything the actor may not know about.

Secrets (invite links, session cookies) are stored as SHA-256 only."""

from __future__ import annotations

import calendar
import contextlib
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import config as cfgmod
import localefmt
import sqlite_tune

OWNER = 'owner'
OWNER_HANDLES = ('chu', 'owner')
AI = 'ai'
AI_HANDLE = 'troly'   # what people type after "@" to ask the assistant
INVITE_TTL_S = 3 * 86400
RESET_TTL_S = 86400
SESSION_IDLE_S = 30 * 86400
SESSION_TOUCH_S = 300
PASSWORD_MIN = 8
PASSWORD_MAX = 200
NAME_MAX = 60
TEXT_MAX = 8000
TITLE_MAX = 300
NOTE_MAX = 4000
FILES_MAX = 10
FILES_QUOTA = 2 * 1024 ** 3   # attachments one staff member may keep in the groups
ORPHAN_AGE_S = 3600          # an upload still being written has no row yet
PAGE = 50
STATUSES = ('todo', 'doing', 'blocked', 'done', 'cancelled')
REPEATS = ('', 'day', 'week', 'month')
OPEN = ('todo', 'doing', 'blocked')

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, pass_hash TEXT NOT NULL DEFAULT '',
  salt TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, created REAL NOT NULL, last_seen REAL);
CREATE TABLE IF NOT EXISTS invites(
  hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL, created REAL NOT NULL, expires REAL NOT NULL,
  used_at REAL, revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
  hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, created REAL NOT NULL, last REAL NOT NULL);
CREATE TABLE IF NOT EXISTS groups(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, created REAL NOT NULL, archived REAL, ai_on INTEGER NOT NULL DEFAULT 0,
  ai_folder TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS members(
  group_id TEXT NOT NULL, user_id TEXT NOT NULL, lead INTEGER NOT NULL DEFAULT 0, since_id INTEGER NOT NULL,
  joined REAL NOT NULL, PRIMARY KEY(group_id, user_id));
CREATE TABLE IF NOT EXISTS marks(
  group_id TEXT NOT NULL, user_id TEXT NOT NULL, last_read INTEGER NOT NULL DEFAULT 0,
  muted INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(group_id, user_id));
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, group_id TEXT NOT NULL, user_id TEXT NOT NULL, kind TEXT NOT NULL,
  text TEXT NOT NULL DEFAULT '', folded TEXT NOT NULL DEFAULT '', reply_to INTEGER, mentions TEXT NOT NULL DEFAULT '[]',
  meta TEXT NOT NULL DEFAULT '{}', task_id TEXT, created REAL NOT NULL, removed_at REAL, removed_by TEXT);
CREATE INDEX IF NOT EXISTS messages_group ON messages(group_id, id);
CREATE TABLE IF NOT EXISTS files(
  id TEXT PRIMARY KEY, group_id TEXT NOT NULL, message_id INTEGER NOT NULL, name TEXT NOT NULL, size INTEGER NOT NULL,
  image TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS files_message ON files(message_id);
CREATE TABLE IF NOT EXISTS tasks(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', creator TEXT NOT NULL,
  assignee TEXT NOT NULL, group_id TEXT NOT NULL DEFAULT '', message_id INTEGER, status TEXT NOT NULL DEFAULT 'todo',
  reason TEXT NOT NULL DEFAULT '', due REAL, remind REAL, reminded INTEGER NOT NULL DEFAULT 0,
  overdue_told INTEGER NOT NULL DEFAULT 0, repeat TEXT NOT NULL DEFAULT '', repeated INTEGER NOT NULL DEFAULT 0,
  parent_id TEXT NOT NULL DEFAULT '', private INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL,
  updated REAL NOT NULL, done_at REAL);
CREATE INDEX IF NOT EXISTS tasks_group ON tasks(group_id);
CREATE INDEX IF NOT EXISTS tasks_assignee ON tasks(assignee, status);
CREATE INDEX IF NOT EXISTS tasks_parent ON tasks(parent_id);
CREATE TABLE IF NOT EXISTS notices(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, kind TEXT NOT NULL, by_id TEXT NOT NULL DEFAULT '',
  group_id TEXT NOT NULL DEFAULT '', message_id INTEGER, task_id TEXT NOT NULL DEFAULT '', created REAL NOT NULL,
  read_at REAL);
CREATE INDEX IF NOT EXISTS notices_user ON notices(user_id, id);
CREATE TABLE IF NOT EXISTS ai_uses(user_id TEXT NOT NULL, day TEXT NOT NULL, n INTEGER NOT NULL,
  PRIMARY KEY(user_id, day));
"""


class PeopleError(Exception):
    """A refusal in the words of the person reading it, with the HTTP status the route answers."""

    def __init__(self, status: int, vi: str, en: str):
        super().__init__(vi)
        self.status, self.vi, self.en = status, vi, en

    def text(self) -> str:
        return localefmt.chu(self.vi, self.en)


def missing() -> PeopleError:
    return PeopleError(404, 'Không tìm thấy.', 'Not found.')


def forbidden() -> PeopleError:
    return PeopleError(403, 'Bạn không có quyền làm việc này.', 'You are not allowed to do this.')


def invalid(vi: str, en: str) -> PeopleError:
    return PeopleError(400, vi, en)


# ---- The file, opened late ------------------------------------------------------------------
_lock = threading.RLock()
_open: dict = {'path': None, 'conn': None}


def db_path() -> Path:
    return Path(cfgmod.STATE_DIR) / 'people.sqlite3'


def files_dir() -> Path:
    return Path(cfgmod.STATE_DIR) / 'people.sqlite3-files'


def exists() -> bool:
    return db_path().is_file()


def _connection() -> sqlite3.Connection:
    path = db_path()
    if _open['conn'] is None or _open['path'] != path:
        close()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), check_same_thread=False, timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        sqlite_tune.wal_normal(conn)
        conn.executescript(_SCHEMA)
        with contextlib.suppress(OSError):
            path.chmod(0o600)
        _hide_owner_name(conn)
        _open.update(path=path, conn=conn)
    return _open['conn']


def _hide_owner_name(conn) -> None:
    """Once per file: lines written while the owner still answered to the sign-in name lose it."""
    if conn.execute("SELECT 1 FROM meta WHERE k = 'owner_hidden'").fetchone():
        return
    login = str((cfgmod.read_settings().get('auth') or {}).get('username') or 'admin')
    old = re.sub(r'[^a-z0-9]+', '', fold(login)) or 'chu'
    handle = re.compile(rf'(?<!\w)@{re.escape(old)}(?!\w)', re.IGNORECASE)
    name = re.compile(rf'(?<!\w){re.escape(login)}(?!\w)')
    conn.execute('BEGIN IMMEDIATE')
    try:
        for row in conn.execute("SELECT id, kind, text FROM messages WHERE kind IN ('text', 'ai')").fetchall():
            text = handle.sub('@chu', row['text'])
            if row['kind'] == 'ai':   # the assistant was given the name with the talk and may have repeated it
                text = name.sub('Chủ', text)
            if text != row['text']:
                conn.execute('UPDATE messages SET text = ?, folded = ? WHERE id = ?', (text, fold(text), row['id']))
        conn.execute("INSERT INTO meta(k, v) VALUES('owner_hidden', '1')")
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    conn.execute('COMMIT')


def close() -> None:
    with _lock:
        if _open['conn'] is not None:
            _open['conn'].close()
        _open.update(path=None, conn=None)


@contextlib.contextmanager
def _reading():
    with _lock:
        yield _connection()


@contextlib.contextmanager
def _writing():
    """One transaction. Every change moves `rev`, which open pages poll."""
    with _lock:
        conn = _connection()
        conn.execute('BEGIN IMMEDIATE')
        try:
            yield conn
            conn.execute("INSERT INTO meta(k, v) VALUES('rev', '1') "
                         "ON CONFLICT(k) DO UPDATE SET v = CAST(v AS INTEGER) + 1")
        except BaseException:
            conn.execute('ROLLBACK')
            raise
        conn.execute('COMMIT')


def _one(conn, sql: str, *args):
    return conn.execute(sql, args).fetchone()


def _all(conn, sql: str, *args) -> list:
    return conn.execute(sql, args).fetchall()


def rev() -> int:
    if not exists():
        return 0
    with _reading() as conn:
        row = _one(conn, "SELECT v FROM meta WHERE k = 'rev'")
        return int(row['v']) if row else 0


def get_setting(name: str, default=None):
    if not exists():
        return default
    with _reading() as conn:
        row = _one(conn, 'SELECT v FROM meta WHERE k = ?', 'set:' + name)
    return json.loads(row['v']) if row else default


def put_setting(name: str, value) -> None:
    with _writing() as conn:
        conn.execute('INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)', ('set:' + name, json.dumps(value)))


# ---- Words ----------------------------------------------------------------------------------
def fold(text) -> str:
    """Lower case without accents, for search and names."""
    apart = unicodedata.normalize('NFD', str(text or '').casefold().replace('đ', 'd'))
    return ''.join(ch for ch in apart if not unicodedata.combining(ch))


def _clean_line(text, limit: int) -> str:
    printable = ''.join(ch if ch.isprintable() else ' ' for ch in str(text or ''))
    return ' '.join(printable.split())[:limit]


def _clean_text(text, limit: int, what=('Tin', 'The message')) -> str:
    body = str(text or '').replace('\r\n', '\n').replace('\x00', '').strip()
    if len(body) > limit:
        raise invalid(f'{what[0]} dài quá {limit} chữ cái.', f'{what[1]} is longer than {limit} characters.')
    return body


def _digest(token: str) -> str:
    return hashlib.sha256(str(token or '').encode('utf-8')).hexdigest()


def _new_id(prefix: str) -> str:
    return prefix + secrets.token_hex(8)


# ---- People ---------------------------------------------------------------------------------
def owner_actor() -> dict:
    return {'id': OWNER, 'name': localefmt.chu('Chủ', 'Owner'), 'username': owner_handle()}


def owner_handle() -> str:
    """What the staff type after "@" to call the owner, in the reader's language; both words always work."""
    return localefmt.chu(*OWNER_HANDLES)


def is_owner(actor: dict) -> bool:
    return actor['id'] == OWNER


def _need_owner(actor: dict) -> None:
    if not is_owner(actor):
        raise forbidden()


def _free_username(conn, name: str) -> str:
    base = re.sub(r'[^a-z0-9]+', '', fold(name))[:24] or 'nhanvien'
    taken = {row['username'] for row in _all(conn, 'SELECT username FROM users')}
    # Never a word the chat reads as somebody else. The owner's sign-in name is not on the list: a "2" after it
    # would tell the staff what it is.
    taken |= {*OWNER_HANDLES, AI, 'admin', 'naota', AI_HANDLE}
    candidate, n = base, 1
    while candidate in taken:
        n += 1
        candidate = f'{base}{n}'
    return candidate


def _fresh_link(conn, user_id: str, kind: str) -> dict:
    conn.execute('UPDATE invites SET revoked = 1 WHERE user_id = ? AND used_at IS NULL', (user_id,))
    token, now = secrets.token_urlsafe(24), time.time()
    expires = now + (INVITE_TTL_S if kind == 'join' else RESET_TTL_S)
    conn.execute('INSERT INTO invites(hash, user_id, kind, created, expires) VALUES(?, ?, ?, ?, ?)',
                 (_digest(token), user_id, kind, now, expires))
    return {'token': token, 'expires': expires, 'kind': kind}


def invite(actor: dict, name: str) -> dict:
    """A new account waiting for its password, and the one link that sets it."""
    _need_owner(actor)
    shown = _clean_line(name, NAME_MAX)
    if not shown:
        raise invalid('Bạn chưa ghi tên nhân viên.', 'Enter the staff member\'s name.')
    with _writing() as conn:
        user_id, username = _new_id('u'), _free_username(conn, shown)
        conn.execute("INSERT INTO users(id, username, name, status, created) VALUES(?, ?, ?, 'invited', ?)",
                     (user_id, username, shown, time.time()))
        return {'id': user_id, 'username': username, 'name': shown, 'link': _fresh_link(conn, user_id, 'join')}


def _user(conn, user_id: str):
    row = _one(conn, "SELECT * FROM users WHERE id = ? AND status != 'deleted'", user_id)
    if row is None:
        raise missing()
    return row


def reset_link(actor: dict, user_id: str) -> dict:
    """A new link for the same account. The old password and every open session stop at once."""
    _need_owner(actor)
    with _writing() as conn:
        row = _user(conn, user_id)
        if row['status'] == 'locked':
            raise invalid('Mở khoá người này trước đã.', 'Unlock this person first.')
        conn.execute("UPDATE users SET pass_hash = '', salt = '' WHERE id = ?", (user_id,))
        conn.execute('DELETE FROM sessions WHERE user_id = ?', (user_id,))
        kind = 'join' if row['status'] == 'invited' else 'reset'
        return {'id': user_id, 'username': row['username'], 'name': row['name'],
                'link': _fresh_link(conn, user_id, kind)}


def set_locked(actor: dict, user_id: str, locked: bool) -> None:
    _need_owner(actor)
    with _writing() as conn:
        row = _user(conn, user_id)
        if locked:
            conn.execute("UPDATE users SET status = 'locked' WHERE id = ?", (user_id,))
            conn.execute('DELETE FROM sessions WHERE user_id = ?', (user_id,))
            conn.execute('UPDATE invites SET revoked = 1 WHERE user_id = ? AND used_at IS NULL', (user_id,))
        elif row['status'] == 'locked':
            conn.execute('UPDATE users SET status = ? WHERE id = ?',
                         ('active' if row['pass_hash'] else 'invited', user_id))


def delete_user(actor: dict, user_id: str) -> None:
    """The account ends; what the person wrote stays in the groups under their name."""
    _need_owner(actor)
    with _writing() as conn:
        _user(conn, user_id)
        conn.execute("UPDATE users SET status = 'deleted', username = ?, pass_hash = '', salt = '' WHERE id = ?",
                     ('#' + user_id, user_id))
        conn.execute('DELETE FROM sessions WHERE user_id = ?', (user_id,))
        conn.execute('DELETE FROM members WHERE user_id = ?', (user_id,))
        conn.execute('DELETE FROM notices WHERE user_id = ?', (user_id,))
        conn.execute('UPDATE invites SET revoked = 1 WHERE user_id = ? AND used_at IS NULL', (user_id,))


def list_users(actor: dict) -> list:
    _need_owner(actor)
    if not exists():
        return []
    with _reading() as conn:
        rows = _all(conn, "SELECT * FROM users WHERE status != 'deleted' ORDER BY created")
        return [{'id': row['id'], 'name': row['name'], 'username': row['username'], 'status': row['status'],
                 'created': row['created'], 'last_seen': row['last_seen']} for row in rows]


def live_accounts() -> int:
    """Accounts that can sign in now or through an open link."""
    if not exists():
        return 0
    with _reading() as conn:
        return _one(conn, "SELECT COUNT(*) AS n FROM users WHERE status IN ('active', 'invited')")['n']


# ---- Links and sign-in ----------------------------------------------------------------------
def _invite_row(conn, token: str):
    return _one(conn, 'SELECT i.*, u.name, u.username, u.status AS user_status FROM invites i '
                      'JOIN users u ON u.id = i.user_id WHERE i.hash = ?', _digest(token))


def link_state(token: str) -> dict:
    """What the page behind a link shows. Reading it never uses the link up."""
    if not exists():
        return {'state': 'gone'}
    with _reading() as conn:
        row = _invite_row(conn, token)
    if row is None or row['revoked'] or row['user_status'] in ('locked', 'deleted'):
        return {'state': 'gone'}
    if row['used_at']:
        return {'state': 'used', 'username': row['username']}
    if row['expires'] < time.time():
        return {'state': 'expired'}
    return {'state': 'open', 'kind': row['kind'], 'name': row['name'], 'username': row['username']}


def _checked_password(password) -> str:
    cleaned = cfgmod.clean_password(password)
    if len(cleaned) < PASSWORD_MIN:
        raise invalid('Mật khẩu cần ít nhất 8 ký tự.', 'The password needs at least 8 characters.')
    if len(cleaned) > PASSWORD_MAX:
        raise invalid('Mật khẩu dài quá.', 'The password is too long.')
    return cleaned


def accept_link(token: str, password: str) -> str:
    """Set the password behind an open link and sign in. Two people pressing at once: one wins."""
    cleaned = _checked_password(password)
    if link_state(token)['state'] != 'open':
        raise PeopleError(410, 'Link này không còn dùng được. Hãy xin chủ máy link mới.',
                          'This link no longer works. Ask the owner for a new one.')
    digest, salt = cfgmod.hash_password(cleaned)
    with _writing() as conn:
        now = time.time()
        row = _invite_row(conn, token)
        claimed = conn.execute('UPDATE invites SET used_at = ? WHERE hash = ? AND used_at IS NULL AND revoked = 0 '
                               'AND expires > ?', (now, _digest(token), now)).rowcount
        if not claimed or row['user_status'] not in ('invited', 'active'):
            raise PeopleError(410, 'Link này không còn dùng được. Hãy xin chủ máy link mới.',
                              'This link no longer works. Ask the owner for a new one.')
        conn.execute("UPDATE users SET pass_hash = ?, salt = ?, status = 'active' WHERE id = ?",
                     (digest, salt, row['user_id']))
        conn.execute('DELETE FROM sessions WHERE user_id = ?', (row['user_id'],))
        return _open_session(conn, row['user_id'])


def _open_session(conn, user_id: str) -> str:
    token, now = secrets.token_urlsafe(32), time.time()
    conn.execute('INSERT INTO sessions(hash, user_id, created, last) VALUES(?, ?, ?, ?)',
                 (_digest(token), user_id, now, now))
    conn.execute('UPDATE users SET last_seen = ? WHERE id = ?', (now, user_id))
    return token


_NOBODY_SALT = secrets.token_hex(16)


def sign_in(username: str, password: str) -> str:
    """A session token, or '' when the name or the password is wrong."""
    row = None
    if exists():
        with _reading() as conn:
            row = _one(conn, "SELECT * FROM users WHERE username = ? AND status = 'active' AND pass_hash != ''",
                       fold(username).strip())
    # An unknown name costs the same time as a wrong password, so names cannot be found by timing.
    account = {'password_hash': row['pass_hash'] if row else '0' * 64, 'salt': row['salt'] if row else _NOBODY_SALT}
    if not cfgmod.verify_password(str(password or '')[:PASSWORD_MAX * 2], {'auth': account}) or row is None:
        return ''
    with _writing() as conn:
        # Locked or reset while the password was being checked: nobody gets in.
        now_row = _one(conn, "SELECT pass_hash FROM users WHERE id = ? AND status = 'active'", row['id'])
        if now_row is None or now_row['pass_hash'] != row['pass_hash']:
            return ''
        return _open_session(conn, row['id'])


def user_of_session(token: str):
    """The active staff member holding this cookie, or None. Read on every request, so a lock is immediate."""
    if not token or not exists():
        return None
    key, now = _digest(token), time.time()
    with _reading() as conn:
        row = _one(conn, "SELECT u.id, u.name, u.username, s.last FROM sessions s JOIN users u ON u.id = s.user_id "
                         "WHERE s.hash = ? AND u.status = 'active'", key)
        if row is None:
            return None
        if now - row['last'] > SESSION_IDLE_S:
            conn.execute('DELETE FROM sessions WHERE hash = ?', (key,))
            return None
        if now - row['last'] > SESSION_TOUCH_S:
            conn.execute('UPDATE sessions SET last = ? WHERE hash = ?', (now, key))
            conn.execute('UPDATE users SET last_seen = ? WHERE id = ?', (now, row['id']))
        return {'id': row['id'], 'name': row['name'], 'username': row['username']}


def sign_out(token: str) -> None:
    # Anybody may call this, and every write makes the open pages load again: only a real session writes.
    if user_of_session(token):
        with _writing() as conn:
            conn.execute('DELETE FROM sessions WHERE hash = ?', (_digest(token),))


def change_password(actor: dict, token: str, current: str, new: str) -> None:
    """The staff member's own change: their other devices are signed out."""
    cleaned = _checked_password(new)
    with _reading() as conn:
        row = _user(conn, actor['id'])
    if not cfgmod.verify_password(current, {'auth': {'password_hash': row['pass_hash'], 'salt': row['salt']}}):
        raise PeopleError(403, 'Mật khẩu hiện tại không đúng.', 'The current password is wrong.')
    digest, salt = cfgmod.hash_password(cleaned)
    with _writing() as conn:
        # The owner may have locked the person or taken the password away while this one was being hashed.
        if not conn.execute("UPDATE users SET pass_hash = ?, salt = ? WHERE id = ? AND status = 'active' "
                            'AND pass_hash = ?', (digest, salt, actor['id'], row['pass_hash'])).rowcount:
            raise PeopleError(401, 'Bạn cần đăng nhập.', 'Please sign in.')
        conn.execute('DELETE FROM sessions WHERE user_id = ? AND hash != ?', (actor['id'], _digest(token)))


# ---- Groups ---------------------------------------------------------------------------------
def _access(conn, actor: dict, group_id: str, *, manage: bool = False) -> dict:
    """The group with the actor's standing in it, or a refusal. `since` bounds every read."""
    group = _one(conn, 'SELECT * FROM groups WHERE id = ? AND archived IS NULL', group_id)
    if group is None:
        raise missing()
    if is_owner(actor):
        return {'group': group, 'since': 0, 'lead': True, 'owner': True}
    member = _one(conn, 'SELECT * FROM members WHERE group_id = ? AND user_id = ?', group_id, actor['id'])
    if member is None:
        raise missing()
    if manage and not member['lead']:
        raise forbidden()
    return {'group': group, 'since': member['since_id'], 'lead': bool(member['lead']), 'owner': False}


def _names(conn) -> dict:
    names = {row['id']: row['name'] for row in _all(conn, 'SELECT id, name FROM users')}
    names[OWNER] = owner_actor()['name']
    return names


def _newest(conn, group_id: str) -> int:
    row = _one(conn, 'SELECT MAX(id) AS n FROM messages WHERE group_id = ?', group_id)
    return row['n'] or 0


def _post(conn, group_id: str, user_id: str, kind: str, text: str = '', *, reply_to=None, mentions=(), meta=None,
          task_id=None) -> int:
    return conn.execute(
        'INSERT INTO messages(group_id, user_id, kind, text, folded, reply_to, mentions, meta, task_id, created) '
        'VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (group_id, user_id, kind, text, fold(text) if kind != 'system' else '', reply_to, json.dumps(list(mentions)),
         json.dumps(meta or {}, ensure_ascii=False), task_id, time.time())).lastrowid


def _tell(conn, user_id: str, kind: str, by: str, *, group_id='', message_id=None, task_id='') -> None:
    if user_id == by and kind not in ('reminder', 'overdue'):
        return
    conn.execute('INSERT INTO notices(user_id, kind, by_id, group_id, message_id, task_id, created) '
                 'VALUES(?, ?, ?, ?, ?, ?, ?)', (user_id, kind, by, group_id, message_id, task_id, time.time()))


def _group_name(name) -> str:
    shown = _clean_line(name, NAME_MAX)
    if not shown:
        raise invalid('Bạn chưa đặt tên nhóm.', 'Enter a group name.')
    return shown


def create_group(actor: dict, name: str, user_ids: list, lead: str = '') -> str:
    _need_owner(actor)
    shown = _group_name(name)
    with _writing() as conn:
        group_id = _new_id('g')
        conn.execute('INSERT INTO groups(id, name, created) VALUES(?, ?, ?)', (group_id, shown, time.time()))
        for user_id in dict.fromkeys(user_ids):
            _join(conn, actor, group_id, user_id, lead=user_id == lead)
        return group_id


def _join(conn, actor: dict, group_id: str, user_id: str, lead: bool = False) -> None:
    row = _user(conn, user_id)
    if row['status'] == 'locked':
        raise invalid('Người này đang bị khoá.', 'This person is locked.')
    if _one(conn, 'SELECT 1 FROM members WHERE group_id = ? AND user_id = ?', group_id, user_id):
        return
    # The bound is taken before the "joined" line, so a newcomer's history starts with their own arrival.
    since = _newest(conn, group_id)
    conn.execute('INSERT INTO members(group_id, user_id, lead, since_id, joined) VALUES(?, ?, ?, ?, ?)',
                 (group_id, user_id, int(lead), since, time.time()))
    conn.execute('INSERT OR REPLACE INTO marks(group_id, user_id, last_read, muted) VALUES(?, ?, ?, 0)',
                 (group_id, user_id, since))
    _post(conn, group_id, actor['id'], 'system', meta={'op': 'join', 'name': row['name']})
    _tell(conn, user_id, 'added', actor['id'], group_id=group_id)


def add_member(actor: dict, group_id: str, user_id: str) -> None:
    with _writing() as conn:
        _access(conn, actor, group_id, manage=True)
        _join(conn, actor, group_id, user_id)


def remove_member(actor: dict, group_id: str, user_id: str) -> None:
    """A leader takes somebody out, or a member leaves. Only the owner takes out another leader."""
    with _writing() as conn:
        leaving = user_id == actor['id']
        access = _access(conn, actor, group_id, manage=not leaving)
        target = _one(conn, 'SELECT * FROM members WHERE group_id = ? AND user_id = ?', group_id, user_id)
        if target is None:
            raise missing()
        if target['lead'] and not leaving and not access['owner']:
            raise forbidden()
        conn.execute('DELETE FROM members WHERE group_id = ? AND user_id = ?', (group_id, user_id))
        conn.execute('DELETE FROM notices WHERE group_id = ? AND user_id = ?', (group_id, user_id))
        _post(conn, group_id, actor['id'], 'system',
              meta={'op': 'left' if leaving else 'out', 'name': _names(conn).get(user_id, '')})


def set_lead(actor: dict, group_id: str, user_id: str, lead: bool) -> None:
    _need_owner(actor)
    with _writing() as conn:
        _access(conn, actor, group_id)
        changed = conn.execute('UPDATE members SET lead = ? WHERE group_id = ? AND user_id = ? AND lead != ?',
                               (int(lead), group_id, user_id, int(lead))).rowcount
        if changed and lead:
            _post(conn, group_id, actor['id'], 'system',
                  meta={'op': 'lead', 'name': _names(conn).get(user_id, '')})


def update_group(actor: dict, group_id: str, *, name=None, ai_on=None, ai_folder=None) -> None:
    with _writing() as conn:
        _access(conn, actor, group_id, manage=True)
        if name is not None:
            conn.execute('UPDATE groups SET name = ? WHERE id = ?', (_group_name(name), group_id))
        if ai_on is not None or ai_folder is not None:
            _need_owner(actor)
            if ai_on is not None:
                conn.execute('UPDATE groups SET ai_on = ? WHERE id = ?', (int(bool(ai_on)), group_id))
            if ai_folder is not None:
                conn.execute('UPDATE groups SET ai_folder = ? WHERE id = ?', (str(ai_folder), group_id))


def close_group(actor: dict, group_id: str) -> None:
    _need_owner(actor)
    with _writing() as conn:
        _access(conn, actor, group_id)
        conn.execute('UPDATE groups SET archived = ? WHERE id = ?', (time.time(), group_id))
        conn.execute('DELETE FROM notices WHERE group_id = ?', (group_id,))


def set_muted(actor: dict, group_id: str, muted: bool) -> None:
    with _writing() as conn:
        _access(conn, actor, group_id)
        conn.execute('INSERT INTO marks(group_id, user_id, muted) VALUES(?, ?, ?) ON CONFLICT(group_id, user_id) '
                     'DO UPDATE SET muted = excluded.muted', (group_id, actor['id'], int(muted)))


def mark_read(actor: dict, group_id: str, upto: int) -> None:
    with _writing() as conn:
        _access(conn, actor, group_id)
        upto = min(int(upto), _newest(conn, group_id))
        conn.execute('INSERT INTO marks(group_id, user_id, last_read) VALUES(?, ?, ?) ON CONFLICT(group_id, user_id) '
                     'DO UPDATE SET last_read = MAX(last_read, excluded.last_read)', (group_id, actor['id'], upto))
        conn.execute('UPDATE notices SET read_at = ? WHERE user_id = ? AND group_id = ? AND read_at IS NULL '
                     "AND kind IN ('mention', 'added') AND (message_id IS NULL OR message_id <= ?)",
                     (time.time(), actor['id'], group_id, upto))


def _groups_of(conn, actor: dict) -> list:
    if is_owner(actor):
        return _all(conn, 'SELECT g.*, 0 AS since_id, 1 AS lead FROM groups g WHERE archived IS NULL ORDER BY created')
    return _all(conn, 'SELECT g.*, m.since_id, m.lead FROM groups g JOIN members m ON m.group_id = g.id '
                      'WHERE g.archived IS NULL AND m.user_id = ? ORDER BY g.created', actor['id'])


def groups(actor: dict) -> list:
    """The groups the actor is in, the one with the newest message first."""
    if not exists():
        return []
    with _reading() as conn:
        names, shown = _names(conn), []
        for group in _groups_of(conn, actor):
            mark = _one(conn, 'SELECT * FROM marks WHERE group_id = ? AND user_id = ?', group['id'], actor['id'])
            seen = max(group['since_id'], mark['last_read'] if mark else 0)
            unread = _one(conn, "SELECT COUNT(*) AS n FROM messages WHERE group_id = ? AND id > ? AND user_id != ? "
                                "AND kind != 'system' AND removed_at IS NULL", group['id'], seen, actor['id'])['n']
            last = _one(conn, "SELECT * FROM messages WHERE group_id = ? AND id > ? AND kind != 'system' "
                              'AND removed_at IS NULL ORDER BY id DESC LIMIT 1', group['id'], group['since_id'])
            shown.append({
                'id': group['id'], 'name': group['name'], 'lead': bool(group['lead']), 'unread': unread,
                'muted': bool(mark and mark['muted']), 'ai_on': bool(group['ai_on']),
                'last': None if last is None else {'name': names.get(last['user_id'], ''), 'kind': last['kind'],
                                                   'text': last['text'][:120], 'at': last['created']},
                'at': last['created'] if last else group['created'],
            })
        return sorted(shown, key=lambda group: -group['at'])


def group_view(actor: dict, group_id: str) -> dict:
    with _reading() as conn:
        access = _access(conn, actor, group_id)
        group = access['group']
        people = [{'id': row['id'], 'name': row['name'], 'username': row['username'], 'lead': bool(row['lead']),
                   'locked': row['status'] == 'locked'}
                  for row in _all(conn, 'SELECT u.*, m.lead FROM members m JOIN users u ON u.id = m.user_id '
                                        'WHERE m.group_id = ? ORDER BY m.joined', group_id)]
        mark = _one(conn, 'SELECT muted FROM marks WHERE group_id = ? AND user_id = ?', group_id, actor['id'])
        view = {'id': group['id'], 'name': group['name'], 'lead': access['lead'], 'members': people,
                'owner': {'id': OWNER, 'name': owner_actor()['name'], 'username': owner_handle()},
                'muted': bool(mark and mark['muted']), 'ai_on': bool(group['ai_on'])}
        if access['lead']:
            inside = {person['id'] for person in people}
            view['others'] = [{'id': row['id'], 'name': row['name']} for row in
                              _all(conn, "SELECT id, name FROM users WHERE status IN ('active', 'invited') "
                                         'ORDER BY name') if row['id'] not in inside]
        if access['owner']:
            view['ai_folder'] = group['ai_folder']
        return view


# ---- Messages -------------------------------------------------------------------------------
def _mentioned(conn, group_id: str, text: str) -> list:
    """The people named with @username. The owner's sign-in name calls nobody, or a guess would be confirmed."""
    called = {fold(word) for word in re.findall(r'(?<!\w)@([\w.\-]{1,40})', text)}
    if not called:
        return []
    found = [row['id'] for row in _all(conn, 'SELECT u.id, u.username FROM members m JOIN users u '
                                             'ON u.id = m.user_id WHERE m.group_id = ?', group_id)
             if row['username'] in called]
    if called & set(OWNER_HANDLES):
        found.append(OWNER)
    return found


def send(actor: dict, group_id: str, text: str, *, reply_to=None, files=()) -> int:
    """`files` are already stored: [{'id', 'name', 'size', 'image'}]. Returns the message id."""
    body = _clean_text(text, TEXT_MAX)
    if not body and not files:
        raise invalid('Tin đang trống.', 'The message is empty.')
    with _writing() as conn:
        access = _access(conn, actor, group_id)
        if reply_to is not None:
            quoted = _one(conn, 'SELECT id FROM messages WHERE id = ? AND group_id = ? AND id > ?',
                          int(reply_to), group_id, access['since'])
            reply_to = quoted['id'] if quoted else None
        if files and not access['owner']:
            kept = _one(conn, 'SELECT COALESCE(SUM(f.size), 0) AS n FROM files f JOIN messages m ON m.id = f.message_id '
                              'JOIN groups g ON g.id = f.group_id WHERE m.user_id = ? AND g.archived IS NULL', actor['id'])
            if kept['n'] + sum(item['size'] for item in files) > FILES_QUOTA:
                raise PeopleError(413, 'Bạn đã gửi đủ dung lượng tệp. Nhờ chủ xoá bớt tệp cũ.',
                                  'You have used up your file space. Ask the owner to delete some old files.')
        mentions = _mentioned(conn, group_id, body)
        message_id = _post(conn, group_id, actor['id'], 'text', body, reply_to=reply_to, mentions=mentions)
        for item in files:
            conn.execute('INSERT INTO files(id, group_id, message_id, name, size, image) VALUES(?, ?, ?, ?, ?, ?)',
                         (item['id'], group_id, message_id, item['name'], item['size'], item['image']))
        for user_id in mentions:
            _tell(conn, user_id, 'mention', actor['id'], group_id=group_id, message_id=message_id)
        conn.execute('INSERT INTO marks(group_id, user_id, last_read) VALUES(?, ?, ?) ON CONFLICT(group_id, user_id) '
                     'DO UPDATE SET last_read = excluded.last_read', (group_id, actor['id'], message_id))
        return message_id


def _may_remove(actor: dict, access: dict, row) -> bool:
    """One's own messages; a leader those of the group too, except the owner's; the owner all."""
    return row['user_id'] == actor['id'] or access['owner'] or (access['lead'] and row['user_id'] != OWNER)


def _message_views(conn, actor: dict, access: dict, rows: list) -> list:
    names, views = _names(conn), []
    for row in rows:
        gone = row['removed_at'] is not None
        view = {'id': row['id'], 'by': row['user_id'], 'name': names.get(row['user_id'], ''), 'kind': row['kind'],
                'text': '' if gone else row['text'], 'at': row['created'], 'removed': gone,
                'mentions': [] if gone else json.loads(row['mentions']), 'meta': json.loads(row['meta']), 'files': [],
                'can_remove': not gone and row['kind'] in ('text', 'ai')
                and _may_remove(actor, access, row)}
        if not gone:
            view['files'] = [{'id': item['id'], 'name': item['name'], 'size': item['size'],
                              'image': bool(item['image'])}
                             for item in _all(conn, 'SELECT * FROM files WHERE message_id = ?', row['id'])]
        if row['reply_to'] and not gone:
            quoted = _one(conn, 'SELECT * FROM messages WHERE id = ? AND id > ?', row['reply_to'], access['since'])
            if quoted is not None:
                hidden = quoted['removed_at'] is not None
                view['reply'] = {'id': quoted['id'], 'name': names.get(quoted['user_id'], ''), 'removed': hidden,
                                 'text': '' if hidden else quoted['text'][:200]}
        if row['task_id']:
            task = _one(conn, 'SELECT * FROM tasks WHERE id = ?', row['task_id'])
            if task is not None:
                view['task'] = _task_view(conn, actor, task, names)
        views.append(view)
    return views


def messages(actor: dict, group_id: str, before: int = 0) -> dict:
    with _reading() as conn:
        access = _access(conn, actor, group_id)
        rows = _all(conn, 'SELECT * FROM messages WHERE group_id = ? AND id > ? AND id < ? ORDER BY id DESC LIMIT ?',
                    group_id, access['since'], int(before) or 1 << 62, PAGE + 1)
        return {'messages': _message_views(conn, actor, access, rows[:PAGE][::-1]), 'more': len(rows) > PAGE}


def search(actor: dict, group_id: str, words: str) -> list:
    wanted = fold(_clean_line(words, 100))
    with _reading() as conn:
        access = _access(conn, actor, group_id)
        if len(wanted) < 2:
            return []
        pattern = '%' + re.sub(r'([\\%_])', r'\\\1', wanted) + '%'
        rows = _all(conn, "SELECT DISTINCT m.* FROM messages m LEFT JOIN files f ON f.message_id = m.id "
                          "WHERE m.group_id = ? AND m.id > ? AND m.removed_at IS NULL AND m.kind != 'system' "
                          "AND (m.folded LIKE ? ESCAPE '\\' OR f.name LIKE ? ESCAPE '\\') ORDER BY m.id DESC LIMIT 50",
                    group_id, access['since'], pattern, pattern)
        return _message_views(conn, actor, access, rows)


def remove_message(actor: dict, group_id: str, message_id: int) -> None:
    """Take a message back: its words and attachments are erased, a line stays in its place."""
    with _writing() as conn:
        access = _access(conn, actor, group_id)
        row = _one(conn, "SELECT * FROM messages WHERE id = ? AND group_id = ? AND id > ? AND kind IN ('text', 'ai')",
                   int(message_id), group_id, access['since'])
        if row is None:
            raise missing()
        if not _may_remove(actor, access, row):
            raise forbidden()
        stored = [item['id'] for item in _all(conn, 'SELECT id FROM files WHERE message_id = ?', row['id'])]
        conn.execute("UPDATE messages SET text = '', folded = '', mentions = '[]', removed_at = ?, removed_by = ? "
                     'WHERE id = ?', (time.time(), actor['id'], row['id']))
        conn.execute('DELETE FROM files WHERE message_id = ?', (row['id'],))
        conn.execute('DELETE FROM notices WHERE message_id = ? AND group_id = ?', (row['id'], group_id))
    for file_id in stored:
        with contextlib.suppress(OSError):
            (files_dir() / file_id).unlink()


def sweep_files() -> int:
    """Delete stored attachments no message owns: Windows keeps a file somebody is downloading while its message is
    taken back, and a crash may leave one behind. Returns how many went."""
    if not exists() or not files_dir().is_dir():
        return 0
    old, gone = time.time() - ORPHAN_AGE_S, 0
    with _reading() as conn:
        known = {row['id'] for row in _all(conn, 'SELECT id FROM files')}
    for path in files_dir().iterdir():
        with contextlib.suppress(OSError):
            if re.fullmatch(r'f[0-9a-f]{32}', path.name) and path.name not in known and path.stat().st_mtime < old:
                path.unlink()
                gone += 1
    return gone


def file_for(actor: dict, file_id: str) -> dict:
    with _reading() as conn:
        row = _one(conn, 'SELECT * FROM files WHERE id = ?', file_id)
        if row is None:
            raise missing()
        if row['message_id'] <= _access(conn, actor, row['group_id'])['since']:
            raise missing()
        return {'path': files_dir() / row['id'], 'name': row['name'], 'image': row['image']}


# ---- Tasks ----------------------------------------------------------------------------------
def _task_standing(conn, actor: dict, task) -> dict:
    """{'can_edit', 'can_status'} for somebody who may see the task; a refusal for everybody else."""
    mine = task['creator'] == actor['id']
    if task['private']:
        if not mine:
            raise missing()
        return {'can_edit': True, 'can_status': True}
    if task['group_id']:
        access = _access(conn, actor, task['group_id'])
        holder = actor['id'] in (task['creator'], task['assignee'])
        top = task
        if task['parent_id']:
            top = _one(conn, 'SELECT * FROM tasks WHERE id = ?', task['parent_id']) or task
        if not holder and (top['message_id'] or 0) <= access['since']:
            raise missing()
        changes = mine or access['lead']
        return {'can_edit': changes, 'can_status': changes or task['assignee'] == actor['id']}
    if is_owner(actor) or mine or task['assignee'] == actor['id']:
        return {'can_edit': mine or is_owner(actor), 'can_status': True}
    raise missing()


def _may_see(conn, actor: dict, task) -> bool:
    try:
        _task_standing(conn, actor, task)
    except PeopleError:
        return False
    return True


def _task_view(conn, actor: dict, task, names: dict) -> dict:
    now = time.time()
    view = {name: task[name] for name in ('id', 'title', 'note', 'creator', 'assignee', 'group_id', 'status', 'reason',
                                          'due', 'remind', 'repeat', 'parent_id', 'updated', 'done_at')}
    view.update(private=bool(task['private']), creator_name=names.get(task['creator'], ''),
                assignee_name=names.get(task['assignee'], ''),
                overdue=bool(task['due'] and task['due'] < now and task['status'] in OPEN))
    try:
        view.update(_task_standing(conn, actor, task))
    except PeopleError:
        view.update(can_edit=False, can_status=False)
    children = _all(conn, "SELECT * FROM tasks WHERE parent_id = ? AND status != 'cancelled' ORDER BY created",
                    task['id'])
    view['children'] = [_task_view(conn, actor, child, names) for child in children]
    return view


def _clean_when(value):
    if value in (None, '', 0):
        return None
    try:
        when = float(value)
    except (TypeError, ValueError):
        when = 0.0
    if not 946684800 <= when <= 4102444800:   # 2000 to 2100; also turns away NaN and infinity
        raise invalid('Ngày giờ chưa đúng.', 'The date is not valid.')
    return when


def _task_title(value) -> str:
    title = _clean_line(value, TITLE_MAX)
    if not title:
        raise invalid('Bạn chưa ghi việc cần làm.', 'Write what has to be done.')
    return title


def _task_repeat(value) -> str:
    repeat = str(value or '')
    if repeat not in REPEATS:
        raise invalid('Kiểu lặp chưa đúng.', 'Unknown repeat.')
    return repeat


def _check_assignee(conn, actor: dict, group_id: str, assignee: str) -> None:
    if group_id:
        inside = assignee == OWNER or _one(
            conn, "SELECT 1 FROM members m JOIN users u ON u.id = m.user_id WHERE m.group_id = ? AND m.user_id = ? "
                  "AND u.status IN ('active', 'invited')", group_id, assignee)
        if not inside:
            raise invalid('Người nhận việc phải ở trong nhóm.', 'The person must be in the group.')
    elif assignee != actor['id']:
        if not is_owner(actor):
            raise invalid('Muốn giao cho người khác thì giao trong nhóm.', 'To hand a task to somebody, use a group.')
        if _user(conn, assignee)['status'] == 'locked':
            raise invalid('Người này đang bị khoá.', 'This person is locked.')


def create_task(actor: dict, data: dict) -> str:
    title, note = _task_title(data.get('title')), _clean_text(data.get('note'), NOTE_MAX, ('Ghi chú', 'The note'))
    due, remind, repeat = _clean_when(data.get('due')), _clean_when(data.get('remind')), _task_repeat(data.get('repeat'))
    group_id, private = str(data.get('group_id') or ''), bool(data.get('private'))
    assignee, parent_id = str(data.get('assignee') or actor['id']), str(data.get('parent_id') or '')
    if repeat and not due:
        raise invalid('Việc lặp lại cần có hạn.', 'A repeating task needs a due date.')
    with _writing() as conn:
        if parent_id:
            parent = _one(conn, 'SELECT * FROM tasks WHERE id = ?', parent_id)
            if parent is None:
                raise missing()
            if not _task_standing(conn, actor, parent)['can_status']:
                raise forbidden()
            if parent['parent_id']:
                raise invalid('Việc con không chia nhỏ thêm được.', 'A subtask cannot be split further.')
            group_id, private, repeat = parent['group_id'], bool(parent['private']), ''
        if group_id:
            _access(conn, actor, group_id)
            if private and not parent_id:
                raise invalid('Việc trong nhóm không đặt riêng tư được.', 'A group task cannot be private.')
        if private and assignee != actor['id']:
            raise invalid('Việc riêng tư chỉ dành cho chính bạn.', 'A private task is only for yourself.')
        _check_assignee(conn, actor, group_id, assignee)
        return _insert_task(conn, actor['id'], title=title, note=note, assignee=assignee, group_id=group_id, due=due,
                            remind=remind, repeat=repeat, parent_id=parent_id, private=private)


def _insert_task(conn, creator: str, *, title, note, assignee, group_id, due, remind, repeat, parent_id, private) -> str:
    task_id, now, message_id = _new_id('t'), time.time(), None
    if group_id and not parent_id:
        message_id = _post(conn, group_id, creator, 'task', title, task_id=task_id)
    conn.execute('INSERT INTO tasks(id, title, note, creator, assignee, group_id, message_id, due, remind, repeat, '
                 'parent_id, private, created, updated) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                 (task_id, title, note, creator, assignee, group_id, message_id, due, remind, repeat, parent_id,
                  int(private), now, now))
    if assignee != creator:
        _tell(conn, assignee, 'assigned', creator, group_id=group_id, message_id=message_id, task_id=task_id)
    if parent_id:
        _follow_children(conn, parent_id)
    return task_id


def update_task(actor: dict, task_id: str, data: dict) -> None:
    with _writing() as conn:
        task = _one(conn, 'SELECT * FROM tasks WHERE id = ?', task_id)
        if task is None:
            raise missing()
        standing, fields = _task_standing(conn, actor, task), {}
        if 'title' in data:
            fields['title'] = _task_title(data['title'])
        if 'note' in data:
            fields['note'] = _clean_text(data['note'], NOTE_MAX, ('Ghi chú', 'The note'))
        if 'due' in data:
            fields.update(due=_clean_when(data['due']), overdue_told=0)
        if 'remind' in data:
            fields.update(remind=_clean_when(data['remind']), reminded=0)
        if 'repeat' in data and not task['parent_id']:
            fields['repeat'] = _task_repeat(data['repeat'])
        if 'assignee' in data and str(data['assignee']) != task['assignee']:
            fields['assignee'] = str(data['assignee'])
            if task['private']:
                raise invalid('Việc riêng tư chỉ dành cho chính bạn.', 'A private task is only for yourself.')
            _check_assignee(conn, actor, task['group_id'], fields['assignee'])
        if fields and not standing['can_edit']:
            raise forbidden()
        if fields.get('repeat', task['repeat']) and not fields.get('due', task['due']):
            raise invalid('Việc lặp lại cần có hạn.', 'A repeating task needs a due date.')
        if 'status' in data:
            if data['status'] not in STATUSES:
                raise invalid('Trạng thái chưa đúng.', 'Unknown status.')
            if not standing['can_status'] or (data['status'] == 'cancelled' and not standing['can_edit']):
                raise forbidden()
            reason = _clean_line(data.get('reason'), 500)
            if data['status'] == 'blocked' and not reason:
                raise invalid('Bạn ghi giúp đang kẹt gì.', 'Say what is in the way.')
            fields.update(status=data['status'], reason=reason if data['status'] == 'blocked' else '')
        if not fields:
            return
        _write_task(conn, task, fields, actor['id'])


def _write_task(conn, task, fields: dict, by: str) -> None:
    now = time.time()
    fields['updated'] = now
    status = fields.get('status', task['status'])
    changed = status != task['status']
    if changed:
        fields['done_at'] = now if status == 'done' else None
    names = list(fields)
    conn.execute(f'UPDATE tasks SET {", ".join(name + " = ?" for name in names)} WHERE id = ?',   # names are ours
                 (*fields.values(), task['id']))
    after = _one(conn, 'SELECT * FROM tasks WHERE id = ?', task['id'])
    if 'title' in fields and task['message_id']:
        conn.execute('UPDATE messages SET text = ?, folded = ? WHERE id = ?',
                     (after['title'], fold(after['title']), task['message_id']))
    where = {'group_id': after['group_id'], 'message_id': after['message_id'], 'task_id': after['id']}
    if after['assignee'] != task['assignee']:
        _tell(conn, after['assignee'], 'assigned', by, **where)
    if not changed:
        return
    if status in ('done', 'blocked'):
        for user_id in {after['creator'], *([OWNER] if status == 'blocked' and not after['private'] else [])}:
            _tell(conn, user_id, status, by, **where)
    if status == 'done' and after['repeat'] and not after['repeated']:
        _repeat_task(conn, after)
    if after['parent_id']:
        _follow_children(conn, after['parent_id'])


def _follow_children(conn, parent_id: str) -> None:
    """A task split into parts takes its state from them: started with the first, done with the last."""
    parent = _one(conn, 'SELECT * FROM tasks WHERE id = ?', parent_id)
    states = [row['status'] for row in _all(conn, "SELECT status FROM tasks WHERE parent_id = ? "
                                                  "AND status != 'cancelled'", parent_id)]
    if parent is None or parent['status'] == 'cancelled' or not states:
        return
    if all(state == 'done' for state in states):
        wanted = 'done'
    elif parent['status'] == 'done' or (parent['status'] == 'todo' and any(s in ('doing', 'done') for s in states)):
        wanted = 'doing'
    else:
        return
    if wanted != parent['status']:
        _write_task(conn, parent, {'status': wanted, 'reason': ''}, '')


def next_due(due: float, repeat: str, now: float) -> float:
    """The next date after now, at the same wall-clock hour in the machine's time zone."""
    start = datetime.fromtimestamp(due, localefmt.tz())
    steps = 0
    while True:
        steps += 1
        if repeat == 'month':
            months = start.month - 1 + steps
            year, month = start.year + months // 12, months % 12 + 1
            when = start.replace(year=year, month=month, day=min(start.day, calendar.monthrange(year, month)[1]))
        else:
            day = datetime.fromordinal(start.toordinal() + steps * (7 if repeat == 'week' else 1))
            when = start.replace(year=day.year, month=day.month, day=day.day)
        if when.timestamp() > now or steps > 5000:
            return when.timestamp()


def _repeat_task(conn, task) -> None:
    conn.execute('UPDATE tasks SET repeated = 1 WHERE id = ?', (task['id'],))
    due = next_due(task['due'], task['repeat'], max(time.time(), task['due']))
    remind = due - (task['due'] - task['remind']) if task['remind'] else None
    assignee = task['assignee']
    if task['group_id'] and assignee != OWNER and not _one(
            conn, 'SELECT 1 FROM members WHERE group_id = ? AND user_id = ?', task['group_id'], assignee):
        assignee = task['creator']   # the person left: the next round goes back to whoever handed it out
    new_id = _insert_task(conn, task['creator'], title=task['title'], note=task['note'], assignee=assignee,
                          group_id=task['group_id'], due=due, remind=remind, repeat=task['repeat'], parent_id='',
                          private=bool(task['private']))
    for child in _all(conn, "SELECT * FROM tasks WHERE parent_id = ? AND status != 'cancelled' ORDER BY created",
                      task['id']):
        _insert_task(conn, child['creator'], title=child['title'], note=child['note'], assignee=child['assignee'],
                     group_id=child['group_id'], due=None, remind=None, repeat='', parent_id=new_id,
                     private=bool(child['private']))


def tasks(actor: dict, group_id: str = '') -> list:
    """A group's tasks, or the actor's own list: what they do and what they handed out. Open ones first."""
    if not exists():
        return []
    with _reading() as conn:
        if group_id:
            _access(conn, actor, group_id)
            rows = _all(conn, "SELECT * FROM tasks WHERE group_id = ? AND parent_id = '' AND status != 'cancelled'",
                        group_id)
        else:
            rows = _all(conn, "SELECT * FROM tasks WHERE (assignee = ? OR creator = ?) AND status != 'cancelled' "
                              "AND (parent_id = '' OR assignee = ?)", actor['id'], actor['id'], actor['id'])
            shown = {row['id'] for row in rows}
            rows = [row for row in rows if row['parent_id'] not in shown]
        names, recent = _names(conn), time.time() - 14 * 86400
        views = [_task_view(conn, actor, row, names) for row in rows
                 if _may_see(conn, actor, row) and (row['status'] in OPEN or (row['done_at'] or 0) > recent)]
    order = {'blocked': 0, 'doing': 1, 'todo': 1, 'done': 3}
    return sorted(views, key=lambda t: (order[t['status']], t['due'] or 1 << 62, -t['updated']))[:300]


def overview(actor: dict) -> list:
    """Who is doing what, what is stuck and what is late, one row per person. Private tasks only count."""
    _need_owner(actor)
    if not exists():
        return []
    with _reading() as conn:
        names, rows, now = _names(conn), [], time.time()
        people = _all(conn, "SELECT * FROM users WHERE status IN ('active', 'invited', 'locked') ORDER BY name")
        for person in people:
            open_tasks = _all(conn, "SELECT * FROM tasks WHERE assignee = ? AND status IN ('todo', 'doing', 'blocked') "
                                    'ORDER BY due IS NULL, due', person['id'])
            shown = [_task_view(conn, actor, task, names) for task in open_tasks if not task['private']]
            shown = [task for task in shown if task['can_status']]   # a closed group's tasks are over
            rows.append({
                'id': person['id'], 'name': person['name'], 'status': person['status'],
                'last_seen': person['last_seen'], 'private': sum(1 for task in open_tasks if task['private']),
                'late': [t for t in shown if t['due'] and t['due'] < now],
                'blocked': [t for t in shown if t['status'] == 'blocked'],
                'doing': [t for t in shown if t['status'] == 'doing'], 'todo': [t for t in shown if t['status'] == 'todo'],
            })
        return rows


# ---- Notices --------------------------------------------------------------------------------
def tick(now: float | None = None) -> int:
    """Turn reminders and passed due dates into notices, each once. Returns how many were made."""
    if not exists():
        return 0
    now = time.time() if now is None else now
    with _reading() as conn:
        due = _all(conn, "SELECT * FROM tasks WHERE status IN ('todo', 'doing', 'blocked') AND "
                         '((remind IS NOT NULL AND remind <= ? AND reminded = 0) OR '
                         '(due IS NOT NULL AND due <= ? AND overdue_told = 0))', now, now)
    if not due:
        return 0
    made = 0
    with _writing() as conn:
        for task in due:
            where = {'group_id': task['group_id'], 'message_id': task['message_id'], 'task_id': task['id']}
            if task['remind'] and task['remind'] <= now and not task['reminded']:
                _tell(conn, task['assignee'], 'reminder', '', **where)
                made += 1
            if task['due'] and task['due'] <= now and not task['overdue_told']:
                for user_id in {task['assignee'], task['creator']}:
                    _tell(conn, user_id, 'overdue', '', **where)
                    made += 1
            conn.execute('UPDATE tasks SET reminded = reminded OR (remind IS NOT NULL AND remind <= ?), '
                         'overdue_told = overdue_told OR (due IS NOT NULL AND due <= ?) WHERE id = ?',
                         (now, now, task['id']))
    return made


def notices(actor: dict) -> list:
    if not exists():
        return []
    with _reading() as conn:
        names, shown = _names(conn), []
        muted = {row['group_id'] for row in _all(conn, 'SELECT group_id FROM marks WHERE user_id = ? AND muted = 1',
                                                 actor['id'])}
        for row in _all(conn, 'SELECT * FROM notices WHERE user_id = ? ORDER BY id DESC LIMIT 60', actor['id']):
            view = {'id': row['id'], 'kind': row['kind'], 'by': names.get(row['by_id'], ''), 'at': row['created'],
                    'read': row['read_at'] is not None, 'group_id': row['group_id'], 'task_id': row['task_id'],
                    'message_id': row['message_id'], 'group': '', 'title': '',
                    'quiet': row['group_id'] in muted and row['kind'] == 'added'}
            try:
                if row['group_id']:
                    view['group'] = _access(conn, actor, row['group_id'])['group']['name']
                if row['task_id']:
                    task = _one(conn, 'SELECT * FROM tasks WHERE id = ?', row['task_id'])
                    _task_standing(conn, actor, task)
                    view['title'] = task['title']
            except PeopleError:
                continue   # no longer in that group
            shown.append(view)
        return shown


def read_notices(actor: dict) -> None:
    with _writing() as conn:
        conn.execute('UPDATE notices SET read_at = ? WHERE user_id = ? AND read_at IS NULL',
                     (time.time(), actor['id']))


# ---- What the assistant may read for one question ---------------------------------------------
def ai_begin(actor: dict, group_id: str, question_id: int, model: str, per_day: int) -> int:
    """Claim one answer: the "thinking" line of the assistant, or a refusal. One at a time per group."""
    day = localefmt.now().strftime('%Y-%m-%d')
    with _writing() as conn:
        access = _access(conn, actor, group_id)
        if not access['group']['ai_on']:
            raise forbidden()
        busy = _one(conn, "SELECT meta, created FROM messages WHERE group_id = ? AND kind = 'ai' "
                          'ORDER BY id DESC LIMIT 1', group_id)
        if busy and json.loads(busy['meta']).get('state') == 'thinking' and time.time() - busy['created'] < 600:
            raise PeopleError(409, 'Trợ lý đang trả lời câu trước.', 'The assistant is still answering.')
        used = _one(conn, 'SELECT n FROM ai_uses WHERE user_id = ? AND day = ?', actor['id'], day)
        if not is_owner(actor) and used and used['n'] >= per_day:
            raise PeopleError(429, 'Hôm nay bạn đã hỏi trợ lý đủ số lần. Mai hỏi tiếp nhé.',
                              'You have used today\'s questions. Try again tomorrow.')
        conn.execute('INSERT INTO ai_uses(user_id, day, n) VALUES(?, ?, 1) ON CONFLICT(user_id, day) '
                     'DO UPDATE SET n = n + 1', (actor['id'], day))
        return _post(conn, group_id, AI, 'ai', reply_to=question_id,
                     meta={'state': 'thinking', 'model': model, 'asked_by': actor['id']})


def ai_finish(message_id: int, text: str, state: str) -> None:
    with _writing() as conn:
        row = _one(conn, 'SELECT * FROM messages WHERE id = ? AND removed_at IS NULL', message_id)
        if row is None:
            return
        meta = {**json.loads(row['meta']), 'state': state}
        conn.execute('UPDATE messages SET text = ?, folded = ?, meta = ? WHERE id = ?',
                     (text, fold(text), json.dumps(meta, ensure_ascii=False), message_id))


def ai_context(actor: dict, group_id: str, upto: int, limit: int = 40) -> dict:
    """Recent talk and open tasks for one question. Everybody in the group reads the answer, so the talk
    starts where the member who joined LAST starts, never earlier."""
    with _reading() as conn:
        access = _access(conn, actor, group_id)
        latest = _one(conn, 'SELECT MAX(since_id) AS n FROM members WHERE group_id = ?', group_id)['n'] or 0
        since, names = max(access['since'], latest), _names(conn)
        rows = _all(conn, "SELECT * FROM messages WHERE group_id = ? AND id > ? AND id <= ? AND removed_at IS NULL "
                          "AND kind IN ('text', 'ai') AND text != '' ORDER BY id DESC LIMIT ?",
                    group_id, since, upto, limit)
        todo = _all(conn, "SELECT * FROM tasks WHERE group_id = ? AND status IN ('todo', 'doing', 'blocked') "
                          "AND parent_id = '' AND message_id > ? ORDER BY due IS NULL, due LIMIT 40", group_id, since)
        return {'group': access['group']['name'], 'folder': access['group']['ai_folder'],
                'talk': [(names.get(row['user_id'], 'assistant'), row['text'][:1500]) for row in rows[::-1]],
                'tasks': [{'title': row['title'], 'who': names.get(row['assignee'], ''), 'status': row['status'],
                           'reason': row['reason'], 'due': row['due']} for row in todo]}


def ai_unfinished() -> list:
    with _reading() as conn:
        return [row['id'] for row in _all(conn, "SELECT id, meta FROM messages WHERE kind = 'ai' AND removed_at IS NULL "
                                                "ORDER BY id DESC LIMIT 200")
                if json.loads(row['meta']).get('state') == 'thinking']
