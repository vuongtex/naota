"""Team management: rules, views and addresses."""
import asyncio
import logging
import threading
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
from team_world import Room, refused, run

import team_background
import team_routes
from acceptance_service import DecisionError
from team_texts import TeamError


def kinds(room, tid):
    return [event["kind"] for event in reversed(room.store.events(tid))]


def test_create_checks_everything_first():  # T1
    with Room() as room:
        brain = room.world.brain
        for bad in (("", ["an"]), ("  ", ["an"]), ("Tết", []), ("Tết", None), ("Tết", [1]),
                    ({}, ["an"]), ("Tết", ["an"], ["x"])):
            assert refused(room.service.create, brain, *bad).status == 400
        error = refused(room.service.create, brain, "Tết", ["an", "la", "ma"], "xa")
        assert all(slug in error.text() for slug in ("la", "ma", "xa"))
        assert not room.world.sessions and not room.store.exists()


def test_create_leader_and_duplicates():  # T2, T5, example 1
    with Room() as room:
        team = room.team("Tết 2027", ["an", "an"], "binh")
        rows = room.store.members(team["team_id"])
        assert [(r["slug_at_join"], r["role"]) for r in rows] == [("an", "member"),
                                                                ("binh", "leader")]
        assert team["leader_key"] == rows[1]["agent_key"]
        assert team["caps"]["task_turns"] is None and team["caps"]["task_steps"] is None
        assert room.world.sessions["s1"] == {"title": "Tết 2027",
                                             "channel": f"team:{team['team_id']}"}
        assert kinds(room, team["team_id"]) == ["created"]
        assert team["work_mode"] == "gated" and team["team_id"].startswith("tm_")


def test_same_request_makes_one_team():  # T3, T47, example 2
    with Room() as room:
        made = []
        threads = [threading.Thread(target=lambda: made.append(room.service.create(
            room.world.brain, "Tết", ["an"], client_req_id="r1"))) for _ in range(6)]
        [t.start() for t in threads], [t.join() for t in threads]
        assert len({one["team"]["team_id"] for one in made}) == 1 == len(room.world.sessions)
        assert sum(not one["duplicate"] for one in made) == 1
        other = room.service.create("B2", "Tết", ["an"], client_req_id="r1")
        assert not other["duplicate"]
        ids = {room.team(client_req_id="d" * 90 + end)["team_id"] for end in "ab"}
        assert len(ids) == 2


def test_failed_create_leaves_no_chat():  # T4
    with Room() as room:
        room.team()
        room.service._join = lambda *_: 1 / 0
        refused(room.team, "Hỏng")
        assert list(room.world.sessions) == ["s1"]
        assert len(room.store.of_brain(room.world.brain)) == 1


def test_race_with_another_process():  # T3
    with Room() as room:
        first = room.team(client_req_id="r")
        real, looks = room.store.by_request, []
        # The first look comes before the other process has written.
        room.store.by_request = lambda *a: real(*a) if looks else looks.append(1)
        made = room.service.create(room.world.brain, "Tết", ["an"], client_req_id="r")
        assert made["duplicate"] and made["team"]["team_id"] == first["team_id"]
        assert list(room.world.sessions) == ["s1"]


def test_update_rules():  # T6, T7, T8, T41, example 3
    with Room() as room:
        tid = room.team()["team_id"]
        update = room.service.update
        for bad in ({"name": " "}, {"status": "ngủ"}, {"avatar_image": "x.png"}, {"tags": 5},
                    {"tags": [1]}):
            assert refused(update, tid, bad).status == 400, bad
        team = update(tid, {"description": "d", "avatar_image": "anh.png", "lạ": 1, "name": None,
                            "tags": "  Tết ,tết, Hàng   mới,"})
        assert team["tags"] == ["Tết", "Hàng mới"] and team["avatar_image"] == "anh.png"
        assert team["name"] == "Tết" and team["description"] == "d"
        event = room.store.events(tid)[0]
        assert event["after"]["tags"] == ["Tết", "Hàng mới"] and event["before"]["tags"] == []
        count, at = len(room.store.events(tid)), team["updated_at"]
        assert update(tid, {"name": "Tết", "status": None})["updated_at"] == at
        assert len(room.store.events(tid)) == count
        team = update(tid, {"description": "", "avatar_image": None,
                            "tags": [str(n) * 50 for n in range(10)]})
        assert team["description"] == "" == team["avatar_image"]
        assert len(team["tags"]) == 8 and all(len(tag) == 40 for tag in team["tags"])
        assert update(tid, {"tags": []})["tags"] == []


def test_long_texts():  # L3-T1
    with Room() as room:
        team = room.team("n" * 120, description="d" * 2000)
        tid = team["team_id"]
        assert len(team["name"]) == 120 and len(team["description"]) == 2000
        assert "240" in refused(room.service.update, tid, {"name": "n" * 241}).text()
        assert "4000" in refused(room.service.update, tid, {"description": "d" * 4001}).text()
        with room.store.write() as con:
            con.execute("UPDATE teams SET name=?", ("m" * 900,))
        assert room.service.update(tid, {"description": "x"})["name"] == "m" * 900


def test_archive_pause_resume():  # T9, T10
    with Room() as room:
        tid = room.team()["team_id"]
        room.service.update(tid, {"status": "paused"})
        assert "cancel_team_tasks" not in room.world.calls
        room.service.update(tid, {"status": "active"})
        room.service.update(tid, {"status": "active"})
        assert room.world.calls.count("resume_team") == 1
        room.service.update(tid, {"status": "archived"})
        assert room.world.calls.count("cancel_team_tasks") == 1
        assert room.views.list(room.world.brain)["teams"] == []
        assert room.store.of_brain(room.world.brain, archived=True) and not room.store.all_open()


def test_delete():  # T11, T12, T13, T14, L3-T20
    with Room() as room:
        tid, other = room.team()["team_id"], room.team("Khác")["team_id"]
        assert refused(room.service.delete, tid).status == 400
        room.service.update(tid, {"status": "archived"})
        with room.store.write() as con:
            con.execute("CREATE TABLE agent_busy(team_id TEXT, lease_until REAL)")
            con.execute("CREATE TABLE team_steps(team_id TEXT)")
            con.execute("CREATE TABLE odd(team_id TEXT)")
            con.executemany("INSERT INTO agent_busy VALUES(?,?)",
                            [(tid, room.world.clock + 50), (other, 1)])
            con.executemany("INSERT INTO team_steps VALUES(?)", [(tid,), (other,)])
            con.execute("INSERT INTO odd VALUES(?)", (tid,))
        assert refused(room.service.delete, tid).status == 409
        room.world.clock += 60
        room.world.delete_session = lambda sid: 1 / 0
        cleaned = []
        room.world.clean_github = cleaned.append
        room.service.delete(tid)
        assert cleaned == [tid]
        assert room.world.packets[-1] == {"type": "team_state", "team_id": tid, "deleted": True}
        count = {table: room.store.db.one(f"SELECT COUNT(*) FROM {table} WHERE team_id=?",
                                          (tid,))[0]
                 for table in ("teams", "team_members", "team_events", "team_cap_settings",
                               "agent_busy", "team_steps", "odd")}
        assert count.pop("odd") == 1 and not any(count.values())
        assert room.store.get(other) and refused(room.service.delete, tid).status == 404


def test_delete_is_all_or_nothing():  # T12
    with Room() as room:
        tid = room.team()["team_id"]
        room.service.update(tid, {"status": "archived"})
        with room.store.write() as con:
            con.execute("CREATE TRIGGER stop BEFORE DELETE ON teams BEGIN SELECT"
                        " RAISE(ABORT, 'no'); END")
        refused(room.service.delete, tid)
        assert room.store.members(tid) and room.store.events(tid) and "s1" in room.world.sessions


def test_members_join_leave_return():  # T15, T16, T17, T20
    with Room() as room:
        tid = room.team(leader="an")["team_id"]
        assert "la" in refused(room.service.add_member, tid, "la").text()
        room.service.add_member(tid, "binh")
        count = len(room.store.events(tid))
        room.service.add_member(tid, "binh")
        assert len(room.store.events(tid)) == count
        key = room.world.key("an")
        assert room.world.keys[key]["enabled"] is False
        with room.store.write() as con:
            con.execute("UPDATE teams SET leader_mode='full'")
            con.execute("UPDATE team_members SET managed_by_team=1")
        team = room.service.remove_member(tid, "an")
        assert team["leader_key"] is None and team["leader_mode"] == "limited"
        assert room.world.revoked[-1] == (tid, "owner", "leader_left")
        assert kinds(room, tid)[-2:] == ["leader_removed", "member_removed"]
        assert refused(room.service.remove_member, tid, "an").status == 404
        left = room.store.member(tid, key)
        assert left["status"] == "removed" and left["left_at"] and not left["managed_by_team"]
        room.service.add_member(tid, "an")
        back = room.store.member(tid, key)
        assert (back["role"], back["status"], back["left_at"]) == ("member", "active", None)
        assert back["joined_at"] > left["joined_at"]


def test_agent_deleted_everywhere():  # T18
    with Room() as room:
        one, two = room.team("A", leader="an")["team_id"], room.team("B")["team_id"]
        room.service.update(two, {"status": "archived"})
        key = room.world.key("an")
        room.world.drop_agent("an")
        hit = room.service.agent_deleted(room.world.brain, key)
        assert {team["team_id"] for team in hit} == {one, two}
        assert room.store.member(one, key)["status"] == "agent_gone"
        assert room.store.get(one)["leader_key"] is None
        assert room.store.events(two)[0]["kind"] == "member_agent_gone"
        assert room.service.agent_deleted(room.world.brain, key) == []


def test_names_of_members():  # L3-T2, T38, example 4 and 5
    with Room() as room:
        tid = room.team(members=["an", "binh"])["team_id"]
        old = room.world.key("an")
        room.world.drop_agent("an")
        room.service.agent_deleted(room.world.brain, old)
        new = room.world.add_agent("an", "An Mới")
        find = room.service.find_member
        assert find(tid, "an")["agent_key"] == old
        detail = room.views.detail(tid)
        assert [m["agent_key"] for m in detail["members"]] == [room.world.key("binh")]
        assert detail["authors"][old]["name"] == "An"
        room.service.add_member(tid, "an")
        assert find(tid, "an")["agent_key"] == new and find(tid, old)["agent_key"] == old
        detail = room.views.detail(tid)
        assert {detail["authors"][k]["name"] for k in (old, new)} == {"An", "An Mới"}
        room.service.remove_member(tid, "an")
        assert not room.store.is_active(tid, new)
        room.world.keys[room.world.key("binh")]["slug"] = "binh-moi"
        room.world.people["binh-moi"] = {**room.world.people.pop("binh"), "slug": "binh-moi"}
        assert find(tid, "binh-moi")["agent_key"] == find(tid, "binh")["agent_key"]
        assert "ma" in refused(find, tid, "ma").text()


def test_leader_changes():  # T19, T20, T21
    with Room() as room:
        tid = room.team(members=["an", "binh"], leader="an")["team_id"]
        refused(room.service.set_leader, tid, "chi")
        count = len(room.world.revoked)
        room.service.set_leader(tid, "an")
        assert len(room.world.revoked) == count and "requeue_leaderless" not in room.world.calls
        team = room.service.set_leader(tid, room.world.key("binh"))
        assert team["leader_key"] == room.world.key("binh") and len(room.world.revoked) == count + 1
        assert [m["role"] for m in room.store.members(tid)] == ["member", "leader"]
        assert room.world.calls[-2:] == ["requeue_leaderless", "wake_dispatcher"]
        assert room.service.set_leader(tid, None)["leader_key"] is None
        assert room.store.events(tid)[0]["kind"] == "leader_removed"


def test_leader_change_and_revoke_are_one_write():  # T20, T41
    with Room() as room:
        tid = room.team(members=["an", "binh"], leader="an")["team_id"]
        room.world.revoke_authority = lambda *a: 1 / 0
        refused(room.service.set_leader, tid, "binh")
        assert room.store.get(tid)["leader_key"] == room.world.key("an")
        assert kinds(room, tid) == ["created"]


def test_pin_mute_open_leave_the_order():  # T26, T27, T28, T29, T35
    with Room() as room:
        a, b, c = (room.team(name)["team_id"] for name in "abc")
        before = {tid: room.store.get(tid)["updated_at"] for tid in (a, b, c)}

        def order():
            return [t["team_id"] for t in room.views.list(room.world.brain)["teams"]]
        room.service.pin(a, True)
        room.service.pin(b, True)
        room.service.mute(c, True)
        room.service.opened(c)
        assert order() == [b, a, c]
        room.service.pin(a, False)
        room.service.pin(b, False)
        assert order() == [c, b, a]
        assert before == {tid: room.store.get(tid)["updated_at"] for tid in (a, b, c)}
        assert kinds(room, a) == ["created", "pinned", "unpinned"]
        assert kinds(room, c) == ["created", "muted"]
        assert {"type": "team_read", "team_id": c} in room.world.packets
        team = room.store.get(c)
        assert team["read_at"] == team["owner_at"] > team["created_at"]
        room.world.unread[team["session_id"]] = {"n": 2, "at": 0}
        assert room.views.unread_teams(room.world.brain) == 1  # muted still counts


def test_work_mode():  # T30, T31, L3-T3
    with Room() as room:
        tid = room.team()["team_id"]
        room.world.pick = lambda vi, en: en
        assert refused(room.service.set_work_mode, tid, "free").status == 400
        room.service.set_work_mode(tid, "gated")
        assert not room.world.lines("work_mode") and kinds(room, tid) == ["created"]
        assert room.service.set_work_mode(tid, "full") == "full"
        line, = room.world.lines("work_mode")
        assert line["meta"] == {"kind": "work_mode", "work_mode": "full"}
        assert line["content"].startswith("The owner lets the team")
        assert room.store.events(tid)[0]["after"] == {"work_mode": "full"}
        assert room.world.packets[-1]["type"] == "team_state"


def walk(room, limit):
    seen, before = [], None
    while True:
        page = room.views.list(room.world.brain, before, limit)
        seen += [team["team_id"] for team in page["teams"]]
        assert len(page["teams"]) <= limit + (2 if before is None else 0)
        before = page["next"]
        if before is None:
            return seen


def test_pages_lose_no_team():  # T32, L3-T4
    with Room() as room:
        ids = [room.team(str(n))["team_id"] for n in range(23)]
        for tid in ids[:2]:
            room.service.pin(tid, True)
        with room.store.write() as con:
            con.execute("UPDATE teams SET updated_at=7 WHERE name>'12'")
        for limit in (1, 3, 5, 21, 22):
            seen = walk(room, limit)
            assert sorted(seen) == sorted(ids) and seen[:2] == [ids[1], ids[0]], limit
        assert len(room.views.list(room.world.brain, None, 0)["teams"]) == 3
        assert room.views.list(room.world.brain, None, 21)["next"] is None
        assert room.views.list(room.world.brain, -999, 200)["teams"]
        assert len(room.views.list(room.world.brain, None, 9999)["teams"]) == 23


def test_list_row():  # T33, T34
    with Room(("an", "binh", "chi", "dung", "em")) as room:
        team = room.team(members=["an", "binh", "chi", "dung", "em"], leader="em")
        tid, sid = team["team_id"], team["session_id"]
        room.world.say("dòng một\n  dòng hai " + "x" * 200, ref=room.world.key("binh"), sid=sid)
        room.world.unread[sid] = {"n": 150, "at": 3}
        room.world.task_counts = lambda ids: {tid: {"running": 2}}
        row = room.views.list(room.world.brain)["teams"][0]
        assert row["counts"] == {"running": 2, "waiting": 0, "blocked": 0}
        assert row["last"]["author"] == "Binh" and row["last"]["author_kind"] == "agent"
        assert row["last"]["text"].startswith("dòng một dòng hai x")
        assert len(row["last"]["text"]) == 120
        assert row["unread"] == {"n": 99, "at": 3} and row["member_count"] == 5
        assert [face["slug"] for face in row["faces"]] == ["em", "an", "binh", "chi"]
        assert room.world.since == {sid: team["read_at"]}
        with room.store.write() as con:
            con.execute("UPDATE teams SET read_at=NULL")
        room.views.list(room.world.brain)
        assert room.world.since == {sid: team["created_at"]}


def test_list_asks_the_registry_once():  # L3-T17
    with Room(tuple(f"a{n}" for n in range(8))) as room:
        slugs = list(room.world.people)
        for n in range(300):
            room.team(str(n), slugs)
        room.world.calls.clear()
        start = time.perf_counter()
        room.views.list(room.world.brain, None, 200)
        spent = time.perf_counter() - start
        assert room.world.calls.count("lookup_keys") == 1 == room.world.calls.count("agents")
        assert spent < 0.5, spent
        tid = room.store.of_brain(room.world.brain)[0]["team_id"]
        with room.store.write() as con:
            con.executemany("INSERT INTO team_events(team_id,kind,created_at) VALUES(?,'x',1)",
                            [(tid,)] * 3000)
        asked = []
        real = room.store.db.all
        room.store.db.all = lambda *a: asked.append(a) or real(*a)
        room.views.page(tid)
        assert len(asked) <= 4, len(asked)


def test_identity_snapshots():  # T39, T40
    with Room() as room:
        one, two = room.team("A")["team_id"], room.team("B")["team_id"]
        key = room.world.key("an")
        events, at = len(room.store.events(one)), room.store.get(one)["updated_at"]
        room.world.people["an"].update(name="An Đổi", title="Kho", model="haiku",
                                       model_label="Haiku", model_main=False)
        member = room.views.detail(one)["members"][0]
        assert member["name"] == "An Đổi" and member["title"] == "Kho"
        assert member["model"] == {"model": "haiku", "label": "Haiku", "main": False}
        assert (member["agent_status"], member["managed"], member["role"]) == (
            "active", False, "member")
        assert len(room.store.events(one)) == events
        assert room.store.get(one)["updated_at"] == at
        saved, real = [], room.store.save_identities
        room.store.save_identities = saved.append
        room.views.detail(one)
        assert saved == []  # nothing changed, nothing written
        room.store.save_identities = real
        room.world.drop_agent("an")
        room.world.add_agent("an", "Người khác")
        member = room.views.detail(two)["members"][0]  # B learnt the last name through A
        assert member["name"] == "An Đổi" and member["model"] is None and member["title"] == ""
        assert member["agent_status"] == "missing" and "avatar_seed" not in member
        with room.store.write() as con:
            con.execute("UPDATE team_members SET identity_json=NULL")
        member = room.views.detail(two)["members"][0]
        assert (member["name"], member["avatar"], member["avatar_seed"]) == ("an", None, key)


def test_detail_survives_broken_helpers():  # T36, T37
    with Room() as room:
        tid = room.team()["team_id"]
        for name in ("owner_name", "busy", "authority", "turns_today", "mandate", "typing",
                     "quality_policy", "acceptance_template", "running_tasks", "task_counts",
                     "pinned_messages", "lookup_keys"):
            setattr(room.world, name, lambda *a: 1 / 0)
        page = room.views.page(tid)
        team = page["team"]
        assert team["creator"] == {"kind": "owner", "you": True, "name": ""}
        assert page["pinned"] == [] == page["typing"]
        assert team["usage"] == {"today": 0, "cap": None}
        assert team["members"][0]["name"] == "An" and "cost" not in team
        room.world.owner_name = lambda: "Vương"
        room.world.pinned_messages = lambda sid, limit: [
            {"id": n, "ts": n, "author_kind": "agent", "author_ref": "k", "content": "c" * 500}
            for n in range(25)]
        page = room.views.page(tid)
        assert page["team"]["creator"]["name"] == "Vương"
        assert [p["id"] for p in page["pinned"]] == list(range(5, 25))
        assert len(page["pinned"][0]["content"]) == 400


def test_notices():  # L3-T5, L3-T6, T27
    with Room() as room:
        tid = room.team()["team_id"]
        assert room.service.notify_owner(tid, "Hỏi", True, "r1")
        letter = room.world.letters[0]
        assert (letter["kind"], letter["level"], letter["label"], letter["source"],
                letter["chat"]) == ("question", "urgent", "Team", "team", "web:s1")
        room.world.phone = lambda item: 1 / 0
        room.service.notify_owner(tid, "Kẹt", False)
        assert (room.world.letters[1]["kind"], room.world.letters[1]["level"]) == (
            "team", "important")
        room.service.settle_notices("r1")
        assert room.world.calls[-1] == "bell"
        room.world.calls.clear()
        room.service.settle_notices("none")
        room.service.settle_notices(None)
        assert "bell" not in room.world.calls
        room.service.mute(tid, True)
        assert not room.service.notify_owner(tid, "Hỏi", True) and len(room.world.letters) == 2


def test_questions_of_other_parts():  # L3-T8, L3-T9, L3-T10, L3-T11
    with Room() as room:
        store, brain = room.store, room.world.brain
        a, b = room.team("A", ["an", "binh"])["team_id"], room.team("B")["team_id"]
        c = room.service.create("B2", "C", ["an"])["team"]["team_id"]
        an, binh = room.world.key("an"), room.world.key("binh")
        assert store.by_session("s2")["team_id"] == b and store.by_session("x") is None
        assert {t["team_id"] for t in store.all_open()} == {a, b, c}
        room.service.remove_member(a, "an")
        assert store.teams_of(an) == {b, c} and not store.is_active(a, an)
        assert len(store.members(a)) == 1 and len(store.members(a, gone=True)) == 2
        both = store.teams_ever([an, binh, "x"])
        assert [t["team_id"] for t in both[an]] == [a, c, b] and both["x"] == []
        assert both[binh] == store.teams_ever([binh])[binh]
        room.service.update(a, {"status": "archived"})
        assert [t["team_id"] for t in store.teams_ever([an])[an]] == [c, b]
        count = len(store.events(b))
        store.touch(b)
        assert store.of_brain(brain)[0]["team_id"] == b and len(store.events(b)) == count
        room.service.update(b, {"name": "Máy đổi"}, by="host")
        assert store.events(b)[0]["by"] == "host"


def test_changes_hold_the_accept_lock_first():  # T48
    with Room() as room:
        tid = room.team(members=["an", "binh"], leader="an")["team_id"]
        real, order = room.world.accept_lock, []

        class Lock:
            def __enter__(self):
                assert not (room.store.db._con and room.store.db._con.in_transaction)
                real.acquire()
                order.append("in")

            def __exit__(self, *_):
                real.release()
        room.world.accept_lock = Lock()
        room.service.update(tid, {"name": "x"})
        room.service.set_leader(tid, "binh")
        room.service.remove_member(tid, "an")
        room.service.agent_deleted(room.world.brain, room.world.key("binh"))
        with real:  # the same thread may already hold it
            room.service.update(tid, {"status": "archived"})
        room.service.delete(tid)
        assert len(order) == 6


def web(room):
    loop = team_background.MainLoop()
    app = FastAPI()
    app.include_router(team_routes.build_router(room.service, room.views, loop))
    return TestClient(app)


def test_addresses():  # T12, T22, T24, T44, example 6
    with Room() as room, web(room) as http:
        made = http.post("/teams", json={"name": "Tết", "members": ["an"], "leader_slug": "binh",
                                         "client_req_id": "r"}).json()
        tid = made["team"]["team_id"]
        assert made["ok"] and "duplicate" not in made and "documents" not in made
        again = http.post("/teams", json={"name": "Tết", "members": ["an"], "links": ["l"],
                                          "client_req_id": "r"}).json()
        assert again["duplicate"] is True and "documents" not in again
        assert http.get("/teams/unread").json() == {"ok": True, "teams": 0}
        assert http.get("/teams/unread?brain=la").json() == {"ok": True, "teams": 0}
        assert http.get("/teams?before=abc&limit=x").json()["teams"][0]["team_id"] == tid
        assert set(http.get(f"/teams/{tid}").json()) == {"ok", "team", "typing", "pinned"}
        one = f"/teams/{tid}"
        caps = http.post(one + "/caps", json={"caps": {"task_turns": None, "daily_turns": 200}})
        assert caps.status_code == 200 and caps.json()["team"]["caps"]["daily_turns"] is None
        assert http.post(one + "/caps", json={"caps": {"react_k": 9}}).status_code == 400
        assert http.patch(one, json={"name": "Mới"}).json()["team"]["name"] == "Mới"
        assert len(http.post(one + "/members",
                             json={"slug": "chi"}).json()["team"]["members"]) == 3
        key = room.world.key("an")
        assert len(http.delete(f"{one}/members/{key}").json()["team"]["members"]) == 2
        assert http.post(one + "/leader", json={"agent_key": None}).json()["team"][
            "leader_key"] is None
        assert http.post(one + "/pin", json={"on": True}).json() == {"ok": True, "pinned": True}
        assert http.post(one + "/mute", json={"on": False}).json() == {"ok": True, "muted": False}
        assert http.post(one + "/opened").json() == {"ok": True}
        assert http.post(one + "/work_mode", json={"mode": "full"}).json()["work_mode"] == "full"
        assert http.delete(one).status_code == 400
        http.patch(one, json={"status": "archived"})
        assert http.delete(one).json() == {"ok": True, "deleted": tid}


def test_documents_never_cost_the_team():  # contract: documents
    with Room() as room, web(room) as http:
        body = {"name": "A", "members": ["an"], "attachments": ["f"], "links": ["l"]}
        bad = http.post("/teams", json=body).json()
        assert bad["ok"] and bad["documents"] == {"files": [], "links": [], "failed": ["f", "l"]}
        room.world.add_documents = lambda team, files, links: {"files": files, "links": links,
                                                               "failed": []}
        assert http.post("/teams", json=body).json()["documents"]["files"] == ["f"]


def test_frame_errors():  # L3-T13, L3-T14, T44
    with Room() as room, web(room) as http:
        tid = room.team()["team_id"]
        away = room.service.create("B2", "Xa", ["an"])["team"]["team_id"]
        assert http.get("/teams?brain=la").status_code == 404
        gone, hidden = http.get("/teams/none"), http.get(f"/teams/{away}")
        assert gone.status_code == 404 == hidden.status_code and gone.json() == hidden.json()
        for raw in (b"", b"{hong", b"[1]", b"\xff", b"[" * 100000):
            got = http.post("/teams", content=raw)
            assert got.status_code == 400 and got.json()["ok"] is False
            assert http.patch(f"/teams/{tid}", content=raw).status_code == 200
        room.world.pick = lambda vi, en: en
        assert http.get("/teams/none").json()["error"] == "Team not found"
        room.views.page = lambda tid: 1 / 0
        assert http.get(f"/teams/{tid}").json()["ok"] is False


def test_work_off_the_loop_and_background():  # L3-T15, L3-T16
    async def scene():
        loop = team_background.MainLoop()
        loop.bind()
        done, threads = [], []

        def slow_write():
            threads.append(threading.current_thread())
            time.sleep(0.1)
            done.append("written")
        task = asyncio.create_task(loop.off_loop(slow_write))
        await asyncio.sleep(0.03)
        task.cancel()  # the page closed
        await asyncio.sleep(0.2)
        assert done == ["written"] and threads[0] is not threading.main_thread()

        async def job(value):
            await asyncio.sleep(0.02)
            assert threading.current_thread() is threading.main_thread()
            done.append(value)
            if value == "bad":
                raise RuntimeError
            return value
        await asyncio.to_thread(loop.spawn, job("bad"))
        await asyncio.to_thread(loop.spawn, job("good"))
        loop.spawn(lambda: done.append("thread"))
        assert await asyncio.to_thread(loop.wait, job("waited")) == "waited"
        await asyncio.sleep(0.05)
        assert {"bad", "good", "thread", "waited"} <= set(done) and not loop._running
    asyncio.run(scene())
    team_background.MainLoop().spawn(asyncio.sleep(0))  # not bound: logged, not raised


def test_new_team_has_no_owner_time():  # LN1
    with Room() as room:
        first, second = (room.team(name)["team_id"] for name in ("Một", "Hai"))
        assert room.store.get(first)["owner_at"] is None
        assert room.store.get(first)["read_at"] == room.store.get(first)["created_at"]

        def listed():
            return room.views.list(room.world.brain)["teams"]
        assert [(t["team_id"], t["owner_at"]) for t in listed()] == [(second, None), (first, None)]
        room.service.opened(first)
        assert room.store.get(first)["owner_at"] > room.store.get(first)["created_at"]
        assert [t["team_id"] for t in listed()] == [second, first]


def test_refusal_in_the_background_leaves_no_trace():  # LN5
    seen = []

    class Keep(logging.Handler):
        def emit(self, record):
            seen.append((record.levelno, bool(record.exc_info)))

    def refuse(error):
        raise error

    async def refuse_later(error):
        raise error

    async def scene(error):
        loop = team_background.MainLoop()
        loop.bind()
        seen.clear()
        loop.spawn(lambda: refuse(error))
        loop.spawn(refuse_later(error))
        try:
            await loop.off_loop(refuse, error)
        except type(error):
            pass
        await asyncio.sleep(0.05)
        return list(seen)
    log, keep = logging.getLogger("naota.team"), Keep()
    level = log.level
    log.addHandler(keep)
    log.setLevel(logging.INFO)
    try:
        for error in (TeamError("team.missing", 404), DecisionError("stale_card")):
            assert asyncio.run(scene(error)) == [(logging.INFO, False)] * 3
        assert asyncio.run(scene(ValueError("x"))) == [(logging.ERROR, True)] * 3
    finally:
        log.removeHandler(keep)
        log.setLevel(level)


if __name__ == "__main__":
    run(globals())
