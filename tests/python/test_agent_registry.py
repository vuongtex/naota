"""Lasting keys, the Auto switch, sessions and the gate (cong-tac-auto). A = that file."""
import json
import os
import sqlite3

import _goal_pulse_kit as kit
from _goal_pulse_kit import HOUR, NOW, Actor, refused, together


def events(w, key):
    return [e["kind"] for e in w.registry.history(w.brain, key)]


def sync(w, packs=None, now=NOW, names=None):
    folder = os.path.join(w.brain, "agents")
    names = [f[:-3] for f in os.listdir(folder)] if names is None else names
    return w.registry.reconcile(w.brain, names, {} if packs is None else packs, now)


def pulse(w, key):
    return {r["context_ref"]: r for r in w.rows("SELECT * FROM agent_pulse WHERE agent_key=?", key)}


def test_A2_first_switch_on_gives_key_and_version_one(world):
    agent = world.agent()
    assert agent["agent_key"].startswith("ag_") and int(agent["agent_key"][3:], 16)
    assert agent["enabled"] is True and agent["config_version"] == 1 and agent["status"] == "active"
    assert set(agent) == {"agent_key", "brain_id", "slug", "status", "enabled", "config_version",
                          "created_at", "updated_at"}
    line = world.registry.history(world.brain, agent["agent_key"])[0]
    assert line["version_before"] is None and line["version_after"] == 1
    assert line["payload"] == {"slug": "lan", "enabled": True} and line["by"] == "owner:owner"


def test_A2_key_only_keeps_auto_off_and_returns_same_key_even_missing(world):
    agent = world.agent(on=False)
    assert agent["enabled"] is False
    assert world.registry.history(world.brain, agent["agent_key"])[0]["payload"]["reason"] \
        == "team_member"
    world.registry.mark_missing(world.brain, agent["agent_key"])
    again = world.registry.grant_key(world.owner, "lan")["agent"]
    assert again["agent_key"] == agent["agent_key"] and again["status"] == "missing"
    assert refused(world.registry.grant_key, world.owner, "  ").kind == "invalid"


def test_A2_only_owner_switches(world):
    world.agent_file("lan")
    bot = Actor("agent", "naota", world.brain)
    for call in (lambda: world.registry.set_enabled(bot, "lan", True),
                 lambda: world.registry.grant_key(bot, "lan"),
                 lambda: world.registry.retire(bot, "lan")):
        assert refused(call).kind == "not_owner"
    assert world.count("resonance_agents") == 0


def test_A2_version_moves_only_on_real_change(world):
    key = world.agent()["agent_key"]
    same = world.registry.set_enabled(world.owner, "lan", True)
    assert same["agent"]["config_version"] == 1 and same["woke"] is None
    off = world.registry.set_enabled(world.owner, "lan", False)["agent"]
    assert (off["enabled"], off["config_version"]) == (False, 2)
    line = world.registry.history(world.brain, key)[-1]
    assert (line["kind"], line["version_before"], line["version_after"]) == ("disabled", 1, 2)
    assert events(world, key) == ["registered", "disabled"]


def test_A2_missing_can_go_off_not_on(world):
    key = world.agent()["agent_key"]
    world.registry.mark_missing(world.brain, key)
    turned_away = refused(world.registry.set_enabled, world.owner, "lan", True)
    assert turned_away.kind == "agent_state" and turned_away.agent["enabled"] is True
    assert world.registry.set_enabled(world.owner, "lan", False)["agent"]["enabled"] is False


def test_A2_retire_keeps_row_and_newcomer_inherits_nothing(world):
    old = world.agent()["agent_key"]
    gone = world.registry.retire(world.owner, "lan")
    assert (gone["status"], gone["enabled"]) == ("retired", False)
    assert world.registry.history(world.brain, old)[-1]["payload"] == {"reason": "deleted"}
    assert world.registry.retire(world.owner, "nobody") is None
    assert world.agent()["agent_key"] != old
    assert len(world.registry.all(world.brain)) == 1
    assert len(world.registry.all(world.brain, retired=True)) == 2


def test_A2_core_is_never_off(world):
    r = refused(world.registry.set_enabled, world.owner, "naota-core", False)
    assert r.code == "core_always_on"


def test_L3_1_two_threads_one_key(world):
    world.agent_file("lan")
    got = together(*[lambda: world.registry.grant_key(world.owner, "lan")["agent"]] * 6)
    assert len({a["agent_key"] for a in got}) == 1 and world.count("resonance_agents") == 1


def test_L3_2_every_way_on_moves_pulse_and_wakes_in_callers_transaction(world):
    agent = world.agent(on=False)
    world.goal(agent=agent["agent_key"])
    with world.store.writing() as c:
        opened = world.opened
        change = world.registry.set_enabled(world.owner, "lan", True, conn=c, now=NOW)
        assert world.opened == opened  # shared: no other connection
    assert pulse(world, agent["agent_key"])["*"]["state"] == "awake"
    assert world.pending() == []
    assert world.registry.follow_up(change, NOW)["woke"] is True
    assert world.pending() == ["agent_enabled"]
    try:
        with world.store.writing() as c:
            world.registry.set_enabled(world.owner, "lan", False, conn=c)
            raise RuntimeError("caller fails")
    except RuntimeError:
        pass
    assert world.registry.find(world.brain, "lan")["enabled"] is True
    assert pulse(world, agent["agent_key"])["*"]["state"] == "awake"


def test_L3_3_listeners_after_commit_and_silent_for_a_replacement(world):
    heard = []
    world.registry.on_new_key(lambda *a: 1 / 0)
    world.registry.on_new_key(lambda b, s, k: heard.append(
        (s, world.registry.get(b, k)["agent_key"] == k)))
    key = world.agent()["agent_key"]
    assert heard == [("lan", True)]
    world.registry.mark_missing(world.brain, key)
    world.registry.confirm(world.owner, key, False)
    assert len(heard) == 1


def test_A3_same_agent_keeps_key_and_switch_and_wakes(world):
    key = world.agent()["agent_key"]
    world.goal(agent=key)
    world.registry.mark_missing(world.brain, key)
    world.registry.mark_missing(world.brain, key)
    change = world.registry.confirm(world.owner, key, True)
    assert change["agent"]["agent_key"] == key and change["agent"]["enabled"] is True
    assert events(world, key) == ["registered", "missing", "confirmed_same"]
    assert change["woke"] is True and world.pending() == ["agent_enabled"]


def test_A3_new_agent_gets_new_key_auto_off(world):
    key = world.agent()["agent_key"]
    world.registry.mark_missing(world.brain, key)
    new = world.registry.confirm(world.owner, key, False)["agent"]
    assert new["agent_key"] != key and new["enabled"] is False
    assert world.registry.get(world.brain, key)["status"] == "retired"
    assert world.registry.history(world.brain, key)[-1]["payload"] == {"reason": "replaced"}
    assert world.registry.history(world.brain, new["agent_key"])[0]["payload"]["replaces"] == key


def test_A3_only_waiting_agents_are_confirmed(world):
    key = world.agent()["agent_key"]
    assert refused(world.registry.confirm, world.owner, key, True).agent["agent_key"] == key
    assert refused(world.registry.confirm, world.owner, "ag_0", True).kind == "not_found"
    world.registry.mark_missing(world.brain, key)
    os.remove(os.path.join(world.brain, "agents", "lan.md"))
    assert refused(world.registry.confirm, world.owner, key, True).code == "agent_file_missing"


def test_L3_4_origin_written_on_change_only_without_version(world):
    key = world.agent()["agent_key"]
    sync(world, {"lan": "shop"})
    sync(world, {"lan": "shop"})
    line = world.registry.history(world.brain, key)[-1]
    assert line["kind"] == "origin" and line["payload"] == {"origin": "pack:shop"}
    assert line["version_before"] == line["version_after"] == 1
    sync(world)  # the owner edited the file: it is theirs now
    assert world.registry.history(world.brain, key)[-1]["payload"] == {"origin": ""}
    assert events(world, key) == ["registered", "origin", "origin"]


def test_A3_pack_reinstall_nine_agents_no_question(world):
    names = ["a%d" % i for i in range(9)]
    keys = {n: world.agent(n)["agent_key"] for n in names}
    packs = dict.fromkeys(names, "shop")
    world.goal(agent=keys["a0"])
    sync(world, packs)
    before = world.count("resonance_agent_events")
    lost, _ = sync(world, {}, names=[])
    assert len(lost) == 9
    _, back = sync(world, packs)
    assert len(back) == 9 and all(a["enabled"] for a in back)
    assert world.count("resonance_agent_events") - before == 18
    assert world.registry.history(world.brain, keys["a0"])[-1]["payload"] == {
        "reason": "same_origin", "origin": "pack:shop"}
    assert world.pending() == ["agent_enabled"]  # L3-7


def test_A3_edited_pack_file_with_open_goal_is_asked(world):
    edited, plain = world.agent("hoa")["agent_key"], world.agent("mai")["agent_key"]
    world.goal(agent=edited)
    packs = {"hoa": "shop", "mai": "shop"}
    sync(world, packs)
    sync(world, {"mai": "shop"})
    sync(world, {}, names=[])
    _, back = sync(world, packs)
    assert [a["agent_key"] for a in back] == [plain]
    assert world.registry.get(world.brain, edited)["status"] == "missing"


def test_L3_5_pack_file_over_owners_agent_is_asked(world):
    key = world.agent(on=False)["agent_key"]
    sync(world)
    sync(world, names=[])
    assert sync(world, {"lan": "shop"})[1] == []
    assert world.registry.get(world.brain, key)["status"] == "missing"


def test_A3_auto_off_and_nothing_open_returns_by_itself(world):
    key = world.agent(on=False)["agent_key"]
    sync(world, names=[])
    assert len(sync(world)[1]) == 1
    restored = [e for e in world.registry.history(world.brain, key) if e["kind"] == "restored"]
    assert restored[0]["payload"]["reason"] == "nothing_open"
    world.goal(agent=key)
    sync(world, names=[])
    assert sync(world)[1] == []


def test_L3_6_unreadable_packs_and_no_store(world):
    key = world.agent()["agent_key"]
    sync(world, {"lan": "shop"})
    world.registry.reconcile(world.brain, ["lan"], None)
    assert events(world, key)[-1] == "origin" and events(world, key).count("origin") == 1
    os.remove(world.path)
    assert world.registry.reconcile(world.brain, [], {}) == ([], [])
    assert not os.path.exists(world.path)


def test_L3_6_nothing_changed_takes_no_write_lock(world):
    world.agent()
    sync(world)
    del world.asked[:]
    sync(world)
    assert not any(q.startswith("BEGIN") for q in world.asked)


def test_A3_whole_pack_confirmed_at_once(world):
    a, b = world.agent("a")["agent_key"], world.agent("b")["agent_key"]
    world.agent("c")
    for key in (a, b):
        world.registry.mark_missing(world.brain, key)
    os.remove(os.path.join(world.brain, "agents", "b.md"))
    packs = {"a": "shop", "b": "shop", "c": "shop"}
    assert world.registry.confirm_pack(world.owner, "odd", packs) == []
    assert [x["agent_key"] for x in world.registry.confirm_pack(world.owner, "shop", packs)] == [a]


def session(w, slug="lan", sid="s1", brain=None, opened=NOW):
    return {"id": sid, "brain": brain or w.brain, "slug": slug, "opened_at": opened}


def test_A4_session_pinned_once_and_never_moves(world):
    key = world.agent()["agent_key"]
    s = session(world)
    assert world.sessions.agent_of(s, probe=True)["agent_key"] == key
    assert world.count("session_agents") == 0
    got = together(*[lambda: world.sessions.agent_of(s)] * 4)
    assert {a["agent_key"] for a in got} == {key}
    line = [e for e in world.registry.history(world.brain, key) if e["kind"] == "session_pinned"]
    assert len(line) == 1 and line[0]["payload"] == {"session_id": "s1"}
    assert line[0]["version_before"] == line[0]["version_after"] == 1
    assert set(world.sessions.pin("s1")) == {"session_id", "brain_id", "agent_key", "created_at"}
    world.registry.set_enabled(world.owner, "lan", False)
    assert world.sessions.agent_of(s)["agent_key"] == key  # Auto off is still that agent
    world.registry.retire(world.owner, "lan")
    world.agent(now=NOW + 5)
    assert world.sessions.agent_of(s) is None


def test_A4_untied_session_needs_certainty(world):
    world.agent(now=NOW)
    world.registry.retire(world.owner, "lan")
    key = world.agent(now=NOW + 100)["agent_key"]
    assert world.sessions.agent_of(session(world, opened=NOW + 99)) is None
    assert world.sessions.agent_of(session(world, sid="s2", opened=None)) is None
    assert world.sessions.agent_of(session(world, sid="s3", opened=NOW + 100))["agent_key"] == key


def test_A4_old_session_of_an_only_holder_is_his(world):
    key = world.agent(now=NOW)["agent_key"]
    assert world.sessions.agent_of(session(world, opened=NOW - 999))["agent_key"] == key


def test_A9_hundreds_of_sessions_one_connection(world):
    key = world.agent()["agent_key"]
    for i in range(1000):
        if i % 100 == 0:
            world.sessions.agent_of(session(world, sid="s%d" % i))
    before = world.opened
    found = world.sessions.pinned_keys(["s%d" % i for i in range(1000)])
    assert len(found) == 10 and set(found.values()) == {key} and world.opened == before + 1


def test_L3_8_turn_identity(world):
    key = world.agent()["agent_key"]
    world.sessions.ensure_core = lambda b: 1 / 0
    who = world.sessions.turn_identity(session(world), world.brain)
    assert who == {"key": key, "slug": "lan", "config_version": 1, "authority_seq": 7,
                   "provider": "openai"}
    nobody = [session(world, slug=""), None, session(world, brain="elsewhere"),
              session(world, slug="unknown"), session(world, slug="naota-core"), {"slug": "x"}]
    assert all(world.sessions.turn_identity(s, world.brain) is None for s in nobody)
    os.remove(os.path.join(world.brain, "agents", "lan.md"))
    assert world.sessions.turn_identity(session(world), world.brain) is None
    assert world.registry.get(world.brain, key)["status"] == "missing"
    os.remove(world.path)
    assert world.sessions.turn_identity(session(world), world.brain) is None
    assert not os.path.exists(world.path)


def test_L3_8_core_is_built_before_answering(world):
    def build(brain):
        world.agent_file("naota-core")
        world.registry.set_enabled(world.owner, "naota-core", True)
    world.sessions.ensure_core = build
    who = world.sessions.turn_identity(session(world, slug="naota-core"), world.brain)
    assert who["slug"] == "naota-core"


def test_L3_9_agent_file_without_key(world):
    world.agent_file("lan")
    assert world.sessions.agent_file(session(world), world.brain) == "lan"
    assert world.sessions.agent_file(session(world, brain="x"), world.brain) == ""
    assert world.sessions.agent_file(session(world, slug="gone"), world.brain) == ""


def test_A5_off_and_on_move_the_pulse(world):
    key = world.agent()["agent_key"]
    world.run("INSERT INTO agent_pulse(agent_key,context_ref,state,tier,max_tier,last_change_dir,"
              "next_due_at,updated_at) VALUES(?,'shop','awake',1,NULL,1,5,?)", key, NOW)
    world.run("INSERT INTO agent_pulse(agent_key,context_ref,state,tier,max_tier,updated_at) "
              "VALUES(?,'ads','awake',6,5,?)", key, NOW)
    world.registry.set_enabled(world.owner, "lan", False, now=NOW + 1)
    assert {r["state"] for r in pulse(world, key).values()} == {"off"}
    world.registry.set_enabled(world.owner, "lan", True, now=NOW + 9)
    rows = pulse(world, key)
    assert {(r["state"], r["resumed_at"], r["last_change_at"], r["last_change_dir"], r["score"])
            for r in rows.values()} == {("awake", NOW + 9, NOW + 9, 0, 0.5)}
    assert rows["shop"]["tier"] == 3 and rows["shop"]["next_due_at"] == NOW + 9 + 3 * HOUR
    assert rows["ads"]["tier"] == 5 and rows["ads"]["next_due_at"] == NOW + 9 + 5 * HOUR  # L3-10
    assert rows["*"]["next_due_at"] is None


def test_A5_running_rows_keep_their_rhythm_when_the_agent_returns(world):
    key = world.agent()["agent_key"]
    world.run("INSERT INTO agent_pulse(agent_key,context_ref,state,tier,next_due_at,updated_at) "
              "VALUES(?,'shop','paused',1,77,?)", key, NOW)
    world.registry.mark_missing(world.brain, key)
    assert pulse(world, key)["shop"]["state"] == "paused"
    world.registry.confirm(world.owner, key, True, now=NOW + 50)
    shop = pulse(world, key)["shop"]
    assert (shop["state"], shop["tier"], shop["next_due_at"], shop["resumed_at"]) == (
        "paused", 1, 77, NOW + 50)
    assert world.registry.last_on(key, "shop") == NOW + 50


def test_L3_11_overall_row_added_on_open(world):
    on, off = world.agent("a")["agent_key"], world.agent("b", on=False)["agent_key"]
    world.run("DELETE FROM agent_pulse")
    world.registry.fill_pulse(now=NOW + 3)
    assert pulse(world, on)["*"]["state"] == "awake" and world.registry.last_on(on) == NOW + 3
    assert pulse(world, off)["*"]["state"] == "off" and world.registry.last_on(off) is None
    world.registry.fill_pulse(now=NOW + 8)
    assert world.registry.last_on(on) == NOW + 3


def test_A5_failed_wake_leaves_auto_on_and_says_so(world):
    world.agent(on=False)
    world.book.wake_agent = lambda *a, **k: 1 / 0
    change = world.registry.set_enabled(world.owner, "lan", True)
    assert change["woke"] is False and world.registry.find(world.brain, "lan")["enabled"] is True


def test_A6_gate_codes_and_L3_12_same_inside(world):
    key = world.agent()["agent_key"]
    other = world.agent("minh", on=False)["agent_key"]

    def both(k, version=None, brain=None):
        outside = world.registry.gate(brain or world.brain, k, version)[1]
        with world.store.writing() as c:
            inside = world.registry.gate_on(c, brain or world.brain, k, version)[1]
        assert outside == inside
        return outside
    assert both("") == "unassigned" and both("ag_1") == "agent_unknown"
    assert both(key, brain="elsewhere") == "agent_unknown"
    assert both(key) == "" and both(key, 1) == "" and both(key, 2) == "agent_changed"
    assert both(other) == "agent_off"
    os.remove(os.path.join(world.brain, "agents", "lan.md"))
    assert both(key) == "agent_missing"
    assert world.registry.get(world.brain, key)["status"] == "missing"
    world.registry.retire(world.owner, "lan")
    assert both(key) == "agent_retired"


def test_A6_unplugged_brain_refuses_without_marking(world):
    key = world.agent()["agent_key"]
    os.rename(world.brain, world.brain + "-away")
    assert world.registry.gate(world.brain, key)[1] == "agent_missing"
    assert world.registry.reconcile(world.brain, [], {}) == ([], [])
    assert world.registry.get(world.brain, key)["status"] == "active"


def test_A7_assign_once(world):
    lan, minh = world.agent()["agent_key"], world.agent("minh", on=False)["agent_key"]
    world.goal(revision=4, run_state="blocked", block="unassigned", guards=["giữ giá"])
    assign = world.registry.assign_goal
    assert refused(assign, world.owner, "g1", minh, 3).kind == "changed"
    assert refused(assign, world.owner, "g1", "ag_9", 4).kind == "agent_state"
    assert refused(assign, world.owner, "g9", minh, 4).kind == "not_found"
    assert refused(assign, Actor("owner", "owner", "x"), "g1", minh, 4).kind == "not_found"
    assert world.count("goal_agents") == world.count("goal_events") == 0
    assign(world.owner, "g1", minh, 4, now=NOW)  # Auto off is fine
    event = world.rows("SELECT * FROM goal_events")[0]
    assert (event["kind"], event["source"], event["idempotency_key"]) == (
        "agent_assigned", "owner", "agent_assigned")
    assert json.loads(event["payload_json"]) == {"agent_key": minh, "slug": "minh"}
    goal = world.rows("SELECT * FROM goals")[0]
    assert (goal["run_state"], goal["block_reason"]) == ("ready", "")
    assert world.synced == ["g1"]
    assert world.book.state_of("g1", "assigned", "ev:%d" % event["id"]) == "pending"
    assert world.due() == NOW and world.due(kind="observe") == NOW
    assert refused(assign, world.owner, "g1", lan, 4).code == "already_assigned"


def test_A7_other_blocks_stay(world):
    key = world.agent()["agent_key"]
    world.goal(run_state="blocked", block="budget")
    world.registry.assign_goal(world.owner, "g1", key, 1)
    assert world.rows("SELECT block_reason FROM goals")[0]["block_reason"] == "budget"


def test_A9_bind_goal_in_the_creating_transaction(world):
    key = world.agent()["agent_key"]
    with world.store.writing() as c:
        assert world.registry.bind_goal(c, world.owner, "g1", key, 9) == "agent_changed"
        assert world.registry.goal_owner("g1", c) == ""
        assert world.registry.bind_goal(c, world.owner, "g1", key, 1) == ""
        assert world.registry.goal_owner("g1", c) == key


def test_A9_lookups_hide_other_brains(world):
    key = world.agent()["agent_key"]
    assert world.registry.get("x", key) is None and world.registry.get_any(key)
    assert world.registry.get_many("x", [key]) == {}
    assert list(world.registry.get_many(world.brain, [key, "ag_1"])) == [key]
    assert world.registry.history("x", key) == []


def test_A8_4_old_file_only_gains_empty_tables(world):
    old = kit.World(prepared=False)
    try:
        old.create_app_tables()
        old.goal()
        try:
            with old.store.writing() as c:
                old.registry.prepare(c)
                raise RuntimeError
        except RuntimeError:
            pass
        c = sqlite3.connect(old.path)
        assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='goal_agents'").fetchone()
        c.close()
        old.prepare()
        old.prepare()
        assert old.registry.goal_owner("g1") == "" and old.count("resonance_agents") == 0
    finally:
        old.close()


if __name__ == "__main__":
    kit.main(globals())
