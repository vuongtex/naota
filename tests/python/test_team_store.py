"""The team store: upgrades, backups, limits, log."""
import json
import sqlite3
import threading
import time

from team_world import Room, refused, run

import team_caps
import team_db
from team_store import TeamStore

OLD = """CREATE TABLE teams(team_id TEXT PRIMARY KEY, brain_id TEXT NOT NULL, name TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '', session_id TEXT NOT NULL, leader_key TEXT,
 leader_mode TEXT NOT NULL DEFAULT 'limited', status TEXT NOT NULL DEFAULT 'active',
 caps_json TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE team_members(team_id TEXT NOT NULL, agent_key TEXT NOT NULL,
 slug_at_join TEXT NOT NULL DEFAULT '', role TEXT NOT NULL DEFAULT 'member',
 status TEXT NOT NULL DEFAULT 'active', managed_by_team INTEGER NOT NULL DEFAULT 0,
 joined_at REAL NOT NULL, left_at REAL, PRIMARY KEY(team_id, agent_key));
INSERT INTO teams(team_id, brain_id, name, session_id, caps_json, created_at, updated_at)
 VALUES('tm_old', 'B', 'Cũ', 's9', '{"task_turns": 30, "daily_turns": 7}', 5, 6);
INSERT INTO team_members(team_id, agent_key, slug_at_join, joined_at) VALUES('tm_old','k1','an',5);
"""


def old_file(room, extra=""):
    path = room.folder / "old.sqlite3"
    con = sqlite3.connect(path)
    con.executescript("PRAGMA journal_mode=WAL;" + OLD + extra)
    con.commit()
    return path, con


def test_no_team_reads_nothing_and_creates_nothing():  # T45, L3-T7, T35
    with Room() as room:
        assert room.views.list(room.world.brain) == {"teams": [], "next": None}
        assert room.views.unread_teams(room.world.brain) == 0 == room.views.unread_teams(None)
        assert room.store.members("x") == [] == room.store.events("x")
        assert not room.store.exists() and not room.store.db.path.exists()
        opened = []
        migrate = room.store.db._migrate
        room.store.db._migrate = lambda con: (opened.append(1), time.sleep(0.05), migrate(con))
        threads = [threading.Thread(target=room.store.add_event, args=("x", "a"))
                   for _ in range(8)]
        [t.start() for t in threads], [t.join() for t in threads]
        assert opened == [1] and room.store.exists() and len(room.store.events("x")) == 8


def test_oldest_store_upgrades_and_reads():  # L3-T18, T34, T5
    with Room() as room:
        path, con = old_file(room)
        con.close()
        store = TeamStore(path, lambda: 1000.0)
        team = store.get("tm_old")
        assert team["read_at"] == 1000.0 and team["work_mode"] == "gated" and team["tags"] == []
        assert team["caps"]["task_turns"] == 30 and team["caps"]["daily_turns"] is None
        assert store.members("tm_old")[0]["identity"] is None
        assert store.owner_caps("tm_old") == {}
        store.close()
        before = path.read_bytes()
        again = TeamStore(path, lambda: 2000.0)
        assert again.get("tm_old") == team
        again.close()
        assert path.read_bytes() == before


def test_cap_settings_without_event_id():  # L3-T18, T25
    with Room() as room:
        path, con = old_file(room, "CREATE TABLE team_cap_settings(team_id TEXT NOT NULL,"
                             "cap TEXT NOT NULL, set_at REAL NOT NULL, PRIMARY KEY(team_id,cap));"
                             "INSERT INTO team_cap_settings VALUES('tm_old','task_turns',3);")
        con.close()
        store = TeamStore(path)
        assert store.owner_caps("tm_old") == {"task_turns": {"set_at": 3.0, "event_id": 0}}
        assert store.owner_caps("tm_old", 0) == {}
        store.close()


def test_backup_before_upgrade_includes_wal():  # T49, T50
    with Room() as room:
        path, con = old_file(room)  # still open: its rows live in the WAL
        store = TeamStore(path)
        store.get("tm_old")
        store.close()
        con.close()
        for suffix in (".pre-gate", ".pre-acceptance"):
            copy = sqlite3.connect(str(path) + suffix)
            assert copy.execute("SELECT name FROM teams").fetchall() == [("Cũ",)]
            columns = [row[1] for row in copy.execute("PRAGMA table_info(teams)")]
            assert "work_mode" not in columns
            copy.close()
        assert not list(path.parent.glob("*.part-*"))


def test_backup_never_overwrites_and_skips_new_files():  # T50
    with Room() as room:
        path, con = old_file(room)
        con.close()
        kept = path.parent / "old.sqlite3.pre-gate"
        kept.write_text("giữ")
        backup = team_db.backup_before_upgrade
        assert backup(path, ".pre-gate", "teams", column="work_mode") is False
        assert kept.read_text() == "giữ"
        assert backup(path, ".x", "teams", column="name") is False
        assert backup(path, ".x", "nothing", new_table="b") is False
        assert backup(path, ".x", "teams", new_table="new") is True
        assert backup(path, ".x", "teams", new_table="new") is False
        empty = path.parent / "empty.sqlite3"
        empty.touch()
        assert backup(empty, ".x", "teams", column="q") is False
        assert backup(path.parent / "none", ".x", "teams", column="q") is False
        room.team()
        assert not list(room.folder.glob("team.sqlite3.*pre*"))


def test_failed_backup_still_opens():  # T50
    with Room() as room:
        path, con = old_file(room)
        con.close()

        def full_disk(*_):
            raise OSError("no space")
        real = team_db.os.link, team_db.os.replace
        team_db.os.link = team_db.os.replace = full_disk
        try:
            store = TeamStore(path)
            assert store.get("tm_old")["name"] == "Cũ"
        finally:
            team_db.os.link, team_db.os.replace = real
        store.close()
        assert not list(path.parent.glob("old.sqlite3.*pre*"))
        bad = path.parent / "bad.sqlite3"
        bad.write_text("không phải sqlite " * 100)
        assert team_db.backup_before_upgrade(bad, ".x", "teams", column="q") is False


def test_damaged_json_keeps_the_list():  # L3-T19, T39
    with Room() as room:
        team = room.team()
        with room.store.write() as con:
            con.execute("UPDATE teams SET tags_json='{', caps_json='[1'")
            con.execute("UPDATE team_members SET identity_json='nope'")
        row = room.views.list(room.world.brain)["teams"][0]
        assert row["tags"] == [] and row["caps"]["task_turns"] == 12
        assert row["faces"][0]["name"] == "An" and row["team_id"] == team["team_id"]


def test_busy_store_waits_and_rolls_back():  # T46, T47
    with Room() as room:
        team = room.team()["team_id"]
        other = sqlite3.connect(room.store.db.path, isolation_level=None,
                                check_same_thread=False)
        other.execute("BEGIN IMMEDIATE")
        threading.Timer(0.4, other.execute, ("COMMIT",)).start()
        assert room.service.update(team, {"name": "Mới"})["name"] == "Mới"
        time.sleep(0.1)
        other.close()
        try:
            with room.store.write() as con:
                con.execute("UPDATE teams SET name='hỏng'")
                raise RuntimeError
        except RuntimeError:
            pass
        assert room.store.get(team)["name"] == "Mới"
        assert team_db.BUSY_S >= 3


def test_caps_table_and_values():  # T22, T23, T24
    clean = team_caps.clean
    assert team_caps.effective({}) == {
        "auto_jobs": 5, "busy_wait_s": 1800, "help_depth": 2, "judge_daily": 40,
        "judge_off_batch": 1, "mentions": 3, "react_k": 2, "reply_parallel": 1, "task_steps": 8,
        "task_turns": 12, "volunteer_k": 1, "daily_turns": None, "running_jobs": None,
        "no_progress": 2}
    for name, top in {"auto_jobs": 50, "judge_off_batch": 1, "react_k": 8, "reply_parallel": 1,
                      "volunteer_k": 5}.items():
        assert clean({name: top}) == {name: top}
        assert refused(clean, {name: top + 1}).status == 400
        assert refused(clean, {name: None}).key == "caps.no_unlimited"
    for name in ("help_depth", "judge_daily", "task_steps", "task_turns"):
        assert clean({name: None}) == {name: None} == clean({name: {"unlimited": True}})
    assert clean({"mentions": "12", "task_turns": 7.9, "busy_wait_s": "2.5"}) == {
        "mentions": 12, "task_turns": 7, "busy_wait_s": 2.5}
    assert clean({"task_turns": None, "daily_turns": 200}) == {"task_turns": None}
    for bad in (-1, -0.5, "chữ", True, float("inf"), float("nan"), 10 ** 400, 10 ** 30, [1],
                "9" * 5000, {"unlimited": False}, ""):
        assert refused(clean, {"task_turns": bad}).status == 400, bad
    for name in ("running_jobs", "no_progress", "lạ"):
        assert name in refused(clean, {name: 1}).text()
    refused(clean, [1])


def test_caps_saved_with_owner_mark():  # T5, T22, T25, L3-T11
    with Room() as room:
        team = room.team()
        tid = team["team_id"]
        assert team["caps"]["task_turns"] is None is team["caps"]["task_steps"]
        assert room.store.owner_caps(tid) == {}
        refused(room.service.set_caps, tid, {"task_turns": 5, "mentions": -1})
        assert room.store.get(tid)["caps"]["task_turns"] is None
        room.service.set_caps(tid, {"mentions": 4}, by="host", owner_choice=False)
        assert room.store.owner_caps(tid) == {} and room.store.events(tid)[0]["by"] == "host"
        mark = room.store.latest_event_id(tid)
        room.service.set_caps(tid, {"task_turns": 9}, by="host", kind="caps_extended")
        event = room.store.events(tid)[0]
        assert event["kind"] == "caps_extended" and event["after"] == {
            "task_turns": 9, "task_steps": None, "mentions": 4}
        assert set(room.store.owner_caps(tid, mark)) == {"task_turns"}
        assert room.store.owner_caps(tid, event["id"]) == {}
        room.service.set_caps(tid, {"daily_turns": 3})
        assert room.store.events(tid)[0]["id"] == event["id"]


def test_log_answers_after_thousands_of_lines():  # T41, T42, T43
    with Room() as room:
        store = room.store
        store.add_event("t", "strange", "leader:k1", None, {"task_id": "a", "n": 1})
        store.add_event("t", "strange", "chat:k1", None, {"task_id": "a", "n": 2})
        store.add_event("t", "blocked_reminder", "host", None, {"task_id": "a", "blocked_at": 5.5})
        with store.write() as con:
            con.executemany("INSERT INTO team_events(team_id,kind,after_json,created_at)"
                            " VALUES('t','strange',?,1)",
                            [("null" if n % 2 else json.dumps({"task_id": "b"}),)
                             for n in range(5000)])
        assert store.last_event("t", "strange", "a")["after"]["n"] == 2
        assert store.last_event("t", "strange", "a")["by"] == "chat:k1"
        assert store.last_event("t", "none", "a") is None
        assert store.was_reminded("t", "a", 5.5) and not store.was_reminded("t", "a", 6)
        assert len(store.events("t", 3)) == 3 and store.events("t", 1)[0]["after"] == {}


if __name__ == "__main__":
    run(globals())
