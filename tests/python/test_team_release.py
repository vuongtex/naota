"""Release check for team chat: a team database left behind by an older build (the T1 layout,
before several columns were introduced) must be migrated where it sits as soon as the release
code opens it. Nothing stored may be lost and every newer call must still work against it.

Run it with: python tests/run.py team_release -v

What came after T1: `teams.pinned_at` for pinning, `team_members.identity_json` for the identity
an agent_key had when it joined, and `team_turns.committed_at` so a lesson is only written once.
The old layout is pasted in below, which keeps the test independent of git history. Everything
runs against a disposable SQLite file.
"""

from _paths import ROOT  # noqa: E402
import os, sqlite3, subprocess, tempfile, time
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-team-release-')

import sessions, task_store, ui_targets  # noqa: E402
import _team_harness as team_store  # noqa: E402

failed_names = []


def check(name, cond, extra=''):
    if cond:
        print('ok   ' + name)
        return
    tail = '  ' + str(extra)[:400] if extra else ''
    print('FAIL ' + name + tail)
    failed_names.append(name)


# How the team store looked when T1 shipped. Columns are listed one by one, in the order T1 created
# them; the joined result is run once to build an old file that the current store must upgrade.
_T1_TABLES = (
    ('teams', (
        'team_id TEXT PRIMARY KEY',
        'brain_id TEXT NOT NULL',
        'name TEXT NOT NULL',
        "description TEXT NOT NULL DEFAULT ''",
        'session_id TEXT NOT NULL',
        'leader_key TEXT',
        "leader_mode TEXT NOT NULL DEFAULT 'limited'",
        "status TEXT NOT NULL DEFAULT 'active'",
        "caps_json TEXT NOT NULL DEFAULT '{}'",
        'created_at REAL NOT NULL',
        'updated_at REAL NOT NULL',
    )),
    ('team_members', (
        'team_id TEXT NOT NULL',
        'agent_key TEXT NOT NULL',
        "slug_at_join TEXT NOT NULL DEFAULT ''",
        "role TEXT NOT NULL DEFAULT 'member'",
        "status TEXT NOT NULL DEFAULT 'active'",
        'managed_by_team INTEGER NOT NULL DEFAULT 0',
        'joined_at REAL NOT NULL',
        'left_at REAL',
        'PRIMARY KEY(team_id, agent_key)',
    )),
    ('team_events', (
        'id INTEGER PRIMARY KEY AUTOINCREMENT',
        'team_id TEXT NOT NULL',
        'kind TEXT NOT NULL',
        "by TEXT NOT NULL DEFAULT ''",
        "before_json TEXT NOT NULL DEFAULT '{}'",
        "after_json TEXT NOT NULL DEFAULT '{}'",
        'created_at REAL NOT NULL',
    )),
    ('team_steps', (
        'step_id TEXT PRIMARY KEY',
        'task_id TEXT NOT NULL',
        'team_id TEXT NOT NULL',
        'seq INTEGER NOT NULL',
        'kind TEXT NOT NULL',
        'agent_key TEXT NOT NULL',
        'job_revision INTEGER NOT NULL',
        "brief TEXT NOT NULL DEFAULT ''",
        "input_refs_json TEXT NOT NULL DEFAULT '[]'",
        "status TEXT NOT NULL DEFAULT 'queued'",
        'parent_step TEXT',
        'result_msg_id INTEGER',
        'applied INTEGER NOT NULL DEFAULT 0',
        "note TEXT NOT NULL DEFAULT ''",
        'created_at REAL NOT NULL',
        'updated_at REAL NOT NULL',
        'UNIQUE(task_id, seq)',
    )),
    ('team_turns', (
        'turn_id TEXT PRIMARY KEY',
        'team_id TEXT NOT NULL',
        'task_id TEXT',
        'step_id TEXT',
        'agent_key TEXT NOT NULL',
        'role TEXT NOT NULL',
        "engine TEXT NOT NULL DEFAULT ''",
        "model TEXT NOT NULL DEFAULT ''",
        "status TEXT NOT NULL DEFAULT 'reserved'",
        'engine_at REAL',
        'tokens_in INTEGER',
        'tokens_out INTEGER',
        'cost_usd REAL',
        'created_at REAL NOT NULL',
        'settled_at REAL',
    )),
    ('agent_busy', (
        'agent_key TEXT PRIMARY KEY',
        'team_id TEXT NOT NULL',
        'turn_id TEXT NOT NULL',
        'lease_until REAL NOT NULL',
    )),
)

# Index name -> (table, indexed columns), as T1 had them.
_T1_INDEXES = {
    'teams_brain': ('teams', 'brain_id, updated_at'),
    'team_members_agent': ('team_members', 'agent_key, status'),
    'team_events_team': ('team_events', 'team_id, id'),
    'team_turns_team': ('team_turns', 'team_id, created_at'),
    'team_turns_task': ('team_turns', 'task_id'),
}


def _t1_script():
    parts = [f"CREATE TABLE IF NOT EXISTS {table}({', '.join(cols)});" for table, cols in _T1_TABLES]
    parts += [
        f'CREATE INDEX IF NOT EXISTS {name} ON {table}({cols});'
        for name, (table, cols) in _T1_INDEXES.items()
    ]
    return '\n'.join(parts)


T1_SCHEMA = _t1_script()


def query(path, run):
    """Open the SQLite file, hand the connection to `run`, close it whatever happens."""
    conn = sqlite3.connect(str(path))
    try:
        return run(conn)
    finally:
        conn.close()


def seed_t1_store(path, stamp):
    """Lay down a T1 database holding one team: its leader, a member who has since left, one
    finished turn and the event that recorded the team being created."""
    caps = '\'{"daily_turns": 40, "task_turns": 30}\''
    inserts = [
        (
            "INSERT INTO teams VALUES('tm_old','B','Nhóm cũ','mô tả','s1','ag_lan','limited',"
            f"'active',{caps},?,?)",
            (stamp - 100, stamp - 100),
        ),
        (
            "INSERT INTO team_members VALUES('tm_old','ag_lan','lan','leader','active',0,?,NULL)",
            (stamp - 100,),
        ),
        (
            "INSERT INTO team_members VALUES('tm_old','ag_cu','cu','member','removed',0,?,?)",
            (stamp - 100, stamp - 50),
        ),
        (
            'INSERT INTO team_turns(turn_id,team_id,agent_key,role,status,created_at) '
            "VALUES('tu_1','tm_old','ag_lan','leader_reply','ok',?)",
            (stamp - 90,),
        ),
        (
            'INSERT INTO team_events(team_id,kind,by,created_at) '
            "VALUES('tm_old','created','owner',?)",
            (stamp - 100,),
        ),
    ]

    def fill(conn):
        conn.executescript(T1_SCHEMA)
        for statement, args in inserts:
            conn.execute(statement, args)
        conn.commit()

    query(path, fill)


def column_names(path):
    def read(conn):
        found = {}
        for table in ('teams', 'team_members', 'team_turns'):
            rows = conn.execute(f'PRAGMA table_info({table})').fetchall()
            found[table] = {row[1] for row in rows}
        return found

    return query(path, read)


def check_upgrade(store, path, stamp):
    cols = column_names(path)
    added = (
        'pinned_at' in cols['teams']
        and 'identity_json' in cols['team_members']
        and 'committed_at' in cols['team_turns']
    )
    check('the T1 file gains pinned_at, identity_json and committed_at on open', added, cols)

    team = store.get('tm_old')
    intact = (
        team
        and team['name'] == 'Nhóm cũ'
        and team['leader_key'] == 'ag_lan'
        and team['caps']['task_turns'] == 30
        and team['pinned_at'] is None
    )
    check('the legacy team keeps its name, leader and edited cap, and is not pinned', intact, team)
    check(
        'the daily cap of 40 saved back then is dropped (17/11/2026), so it reads as unlimited',
        team['caps']['daily_turns'] is None,
        team['caps'],
    )

    people = store.members('tm_old', include_removed=True)
    statuses = {person['agent_key']: person['status'] for person in people}
    check(
        'both legacy members survive, the departed one included, and neither has an identity yet',
        statuses == {'ag_lan': 'active', 'ag_cu': 'removed'}
        and all(person['identity'] is None for person in people),
        people,
    )
    check(
        'the legacy turn is still counted against the daily cap',
        store.count_team_turns('tm_old', stamp - 1000) == 1,
    )
    listed = [row['team_id'] for row in store.list_teams('B')]
    check('listing the teams of the brain works', listed == ['tm_old'])


def check_new_operations(store, path):
    desk = team_store.TeamRunner(
        teams=store,
        tasks=task_store.TaskStore(path.parent / 'kanban.sqlite3'),
        sessions=sessions.SessionStore(db_path=path.parent / 'chat.db'),
        engine_for=None,
        agent_info=lambda root, key: None,
    ).api
    desk.service.pin('tm_old', True)
    store.book.save_identities({'ag_cu': {'slug': 'cu', 'name': 'Cũ', 'avatar': None}})
    gone = [p for p in store.members('tm_old', include_removed=True) if p['agent_key'] == 'ag_cu']
    check(
        'pinning and saving an identity both work on the migrated file',
        store.get('tm_old')['pinned_at'] is not None and gone[0]['identity']['name'] == 'Cũ',
    )
    page = desk.views.detail('tm_old')
    check(
        'the page of the migrated team opens, with the departed member still named as an author',
        [m['agent_key'] for m in page['members']] == ['ag_lan']
        and page['authors']['ag_cu']['name'] == 'Cũ',
        page,
    )
    shown = {row['turn_id']: row['status'] for row in store.turns('tm_old')}
    check('the legacy turn is still in the book of turns', shown == {'tu_1': 'ok'}, shown)
    second = team_store.TeamStore(path)
    check(
        'a second open raises nothing and sees the data written after the upgrade',
        second.get('tm_old')['pinned_at'] is not None,
    )


def check_leftovers_ignored():
    # Each upgraded store (every chat and every job lives in one) leaves a snapshot and a kept
    # copy beside it. With the default state folder server/ those must never show up in git,
    # otherwise a fork is dirty right after the first start.
    candidates = []
    for store_file in ('conversations.db', 'kanban.sqlite3', 'team.sqlite3'):
        for tail in ('.pre-team-chat', '.post-team-chat-20261014-120000'):
            candidates.append(f'server/{store_file}{tail}')
    not_ignored = []
    for name in candidates:
        probe = subprocess.run(['git', 'check-ignore', '-q', name], cwd=str(ROOT))
        if probe.returncode != 0:
            not_ignored.append(name)
    check(
        'git ignores the .pre-team-chat snapshot and .post-team-chat-* copy of all three stores',
        not not_ignored,
        not_ignored,
    )


# A plain "nhom" alias for the Teams page once matched inside longer phrases and stole requests
# meant for sidebar GROUPS ("nhóm việc", "nhóm code"...). Those still go where they always went;
# only a real request for the Teams page lands there. "việc" now means "tasks", because the
# Kanban page was renamed to Tasks (same screen, new id).
SIDEBAR_GROUP_PAGES = {
    'nhóm việc': 'tasks',
    'nhóm code': 'terminal',
    'mở nhóm trợ lý': 'workspace',
    'nhóm hệ thống': '',
    'nhóm kết nối': 'mcp',
    'nhóm bộ não': 'models',
    'mở cộng sự': 'workspace',
    'trang việc': 'tasks',
}
ASKS_FOR_TEAMS = (
    'nhóm',
    'mở trang nhóm',
    'trang nhóm',
    'nhóm chat',
    'mở nhóm chat',
    'team',
    'teams',
    'mở trang teams',
)


def check_voice_targets():
    got = {phrase: ui_targets.resolve_page(phrase) for phrase in SIDEBAR_GROUP_PAGES}
    moved = {}
    for phrase, page in got.items():
        if page != SIDEBAR_GROUP_PAGES[phrase]:
            moved[phrase] = (page, SIDEBAR_GROUP_PAGES[phrase])
    check(
        'voice: sidebar group phrases still open the page they used to',
        got == SIDEBAR_GROUP_PAGES,
        moved,
    )

    got = {phrase: ui_targets.resolve_page(phrase) for phrase in ASKS_FOR_TEAMS}
    check(
        'voice: a request for the Teams page opens the Teams page',
        all(page == 'teams' for page in got.values()),
        got,
    )


def main():
    stamp = time.time()
    path = Path(tempfile.mkdtemp(prefix='naota-team-release-store-')) / 'team.sqlite3'
    seed_t1_store(path, stamp)
    store = team_store.TeamStore(path)
    check_upgrade(store, path, stamp)
    check_new_operations(store, path)
    check_leftovers_ignored()
    check_voice_targets()
    print(f'\n{"FAIL" if failed_names else "PASS"} - test_team_release: {len(failed_names)} lỗi')
    raise SystemExit(1 if failed_names else 0)


main()
