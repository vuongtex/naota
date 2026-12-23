"""News for the owner (bao-tin-muc-tieu). B = that file."""
import json
import os
import re

import _goal_pulse_kit as kit  # first: it puts server/ on the path
from _goal_pulse_kit import DAY, NOW

import goal_notices as notices
from goal_phrases import PHRASES


def tell(w, kind, payload=None, detail="full", goal="g1"):
    return w.notices.compose(goal, kind, {} if payload is None else payload, detail)


def test_B2_every_kind_names_the_goal(world):
    world.goal()
    for kind in notices.LINES:
        if kind != notices.METHOD:
            assert "Bản tin" in tell(world, kind), kind
    world.faces["g1"] = {"quote": "lời chủ"}
    assert "lời chủ" in tell(world, "goal.failed")
    world.faces["g1"] = {}
    assert "g1" in tell(world, "goal.failed")


def test_B2_success_lines(world):
    world.goal()
    text = tell(world, "goal.succeeded", {"evidence_ids": ["a", "b"], "deliverable": "tin/b.md"})
    assert "[tin/b.md](tin/b.md)" in text and " 2 " in text
    assert "[tin/a.md](tin/a.md)" in tell(world, "goal.succeeded")
    world.faces["g1"] = {"understanding": "X", "criteria_count": 4}
    text = tell(world, "goal.succeeded")
    assert "4 tiêu chí" in text and "Sản phẩm" not in text


def test_B2_blocked_five_cases(world):
    world.goal(budget=6, used=6)

    def blocked(**payload):
        return tell(world, "goal.blocked", payload)
    assert "6/6" in blocked(code="budget")
    assert "giữ giá" in blocked(code="guard_unknown", detail="giữ giá")
    for code in ("engine_blocked", "engine_build"):
        text = blocked(code=code, detail="Traceback secret")
        assert "Mô hình" in text and "3 ngày" in text and "secret" not in text
    text = blocked(code="odd", detail="mất\n mạng", final=True)
    assert "mất mạng" in text and "thôi tự thử" in text
    assert "tự thử lại sau" in blocked(reason="network") and "network" in blocked(reason="network")


def test_B2_publish_conflict_three_cases(world):
    world.goal()

    def conflict(**payload):
        return tell(world, "goal.publish_conflict", dict(payload, path="a/b.md"))
    texts = [conflict(drift=True), conflict(had_baseline=False), conflict(had_baseline=True)]
    assert all("[a/b.md](a/b.md)" in t for t in texts) and len(set(texts)) == 3
    assert ["vùng làm việc" in t for t in texts] == [False, True, True]
    assert "có sẵn từ trước" in texts[1] and "giữ nguyên" in texts[0]


def test_B2_other_kinds_say_their_part(world):
    world.goal(used=4)
    assert "3 ngày" in tell(world, "goal.expired")
    assert "5 ngày" in tell(world, "goal.expired", {"days": 5})
    assert "4 lượt" in tell(world, "goal.stalled")
    assert "xác nhận: chữ ký" in tell(world, "goal.waiting_human", {"criteria": "chữ ký"})
    assert "Điều kiện: giá" in tell(world, "goal.guard", {"guards": "giá"})
    lost = tell(world, "goal.monitoring_lost", {"reason": "agent_off", "guards": "giá"})
    assert "giá" in lost and "Auto của trợ lý đang tắt" in lost
    assert tell(world, "goal.method_changed") == "Đổi cách làm g1"
    world.notices.method_sentence = lambda g, p: 1 / 0
    assert "hoàn tác" in tell(world, "goal.method_changed")


def test_L3_1_odd_cells_still_give_a_clean_sentence(world):
    world.goal()
    names = ("code", "detail", "final", "reason", "criteria", "days", "deliverable", "guards",
             "path", "had_baseline", "drift", "calls_used", "budget_calls", "evidence_ids")
    for kind in notices.LINES:
        for odd in (None, "", "None", [], {}, [None], {"a": 1}, float("nan"), -3, True, "x\ny"):
            for detail in ("full", "brief"):
                text = tell(world, kind, dict.fromkeys(names, odd), detail)
                assert text.strip() and "None" not in text and "nan" not in text
                assert not re.search(r"\(\)|\[\]|“”|: *$|\{", text, re.M), text
        assert tell(world, kind, "not a dict")
    world.notices.describe = lambda g: 1 / 0
    assert "g1" in tell(world, "goal.failed")


def test_B2_english_and_app_phrases(world):
    world.goal()
    world.notices.pick = lambda vi, en: en
    assert tell(world, "goal.failed") == "“Bản tin” could not be done."
    world.notices.phrases["failed"] = ("", "Sorry: {name}")
    assert tell(world, "goal.failed") == "Sorry: Bản tin"
    for vi, en in PHRASES.values():
        assert "\u2014" not in vi + en
        assert sorted(re.findall(r"\{\w+\}", vi)) == sorted(re.findall(r"\{\w+\}", en))


def test_B3_written_with_the_change_or_not_at_all(world):
    world.goal(revision=3)
    try:
        with world.store.writing() as c:
            opened = world.opened
            world.notices.post("g1", "goal.failed", {}, "failed:3", conn=c)
            assert world.opened == opened
            raise RuntimeError
    except RuntimeError:
        pass
    assert world.count("outbox") == 0
    assert world.notices.post("g1", "goal.failed", {"a": 1}, "failed:3", now=NOW) is True
    row = world.rows("SELECT id FROM outbox")[0]
    row = world.notices.read(row["id"])
    assert row["payload"] == {"a": 1, "revision": 3} and row["brain_id"] == world.brain
    assert row["idem"] == "failed:3" and world.notices.read(99) is None


def test_B3_key_blocks_a_repeat_even_long_after_delivery(world):
    world.goal()
    world.notices.post("g1", "goal.blocked", {"code": "odd"}, "blocked:odd:1", now=NOW)
    assert world.deliver() == 1
    assert world.notices.post("g1", "goal.blocked", {}, "blocked:odd:1", now=NOW + DAY) is False
    assert world.notices.post("g1", "goal.blocked", {}, now=NOW) is True
    assert world.notices.post("g1", "goal.blocked", {}, now=NOW) is True


def test_B3_same_story_same_revision_told_once(world):
    world.goal()
    world.notices.post("g1", "goal.succeeded", now=NOW)  # an early row without a key
    world.deliver()
    world.notices.post("g1", "goal.succeeded", idem="succeeded:1", now=NOW)
    assert world.deliver() == 0 and world.count("outbox", "delivered_at IS NULL") == 0
    world.notices.post("g1", "goal.succeeded", idem="succeeded:2", revision=2, now=NOW)
    assert world.deliver() == 1


def test_B3_order_retry_and_one_message_each(world):
    world.goal()
    for n in range(4):
        world.notices.post("g1", "goal.blocked", {"code": "e%d" % n}, now=NOW)
    world.send_result = False
    assert world.deliver() == 0
    world.send_result = True
    assert world.deliver() == 4 and world.deliver() == 0
    assert [m["report"] for m in world.sent] == ["outbox:%d" % n for n in (1, 2, 3, 4)]
    message = world.sent[0]
    assert message["card"] == [{"goal_id": "g1", "revision": 1, "report": "outbox:1"}]
    assert message["session_id"] == "s1" and message["quiet"] is False


def receipt(goal="g1", report="outbox:1", role="assistant", marked=None):
    return {"role": role, "content": [{"goal_id": goal, "report": report}]
            if marked is None else marked}


def test_B3_example_2_posted_but_not_marked(world):
    world.goal()
    world.notices.post("g1", "goal.failed", now=NOW)
    world.receipts["s1", "outbox:1", "g1"] = receipt()
    assert world.deliver() == 0 and world.sent == []
    assert world.notices.read(1)["delivered_at"] == NOW
    assert world.notices.posted("g1", "outbox:1") is True


def test_L3_2_what_does_not_prove_posting(world):
    world.goal()
    key = ("s1", "turn:5", "g1")
    for found in (None, receipt(role="user", report="turn:5"), receipt(marked="turn:5"),
                  receipt(report="outbox:9"), receipt(goal="g2", report="turn:5"), {"role": 1}):
        world.receipts[key] = found
        assert world.notices.posted("g1", "turn:5") is False
    world.receipts[key] = receipt(report="turn:5")
    assert world.notices.posted("g1", "turn:5") is True
    assert world.notices.posted("g2", "turn:5") is False
    world.notices.receipt = lambda *a: 1 / 0
    assert world.notices.posted("g1", "turn:5") is False


def test_L3_3_example_5_rows_that_cannot_go_are_closed(world):
    world.goal("quiet", session=None)
    world.goal()
    for _ in range(60):
        world.notices.post("quiet", "goal.failed", now=NOW)
    world.notices.post("nobody", "goal.failed", now=NOW)
    for kind in ("goal.created", "goal.revised", "goal.review_exhausted", "goal.review_blocked"):
        world.notices.post("g1", kind, now=NOW)
    world.notices.post("g1", "goal.failed", now=NOW)
    assert world.deliver() == 1 and len(world.sent) == 1
    assert world.count("outbox", "delivered_at IS NULL") == 0


def test_L3_3_hundreds_of_failing_rows_do_not_delay_news_even_after_restart(world):
    world.goal()
    world.goal("g2", session="s2")
    for n in range(300):
        world.notices.post("g1", "goal.blocked", {"code": "e%d" % n}, now=NOW)
    world.send_result = lambda m: m["goal_id"] == "g2"
    world.deliver()
    world.notices._tried = {}  # a new process remembers nothing
    world.notices.post("g2", "goal.failed", now=NOW)
    order = []
    world.send_result = lambda m: order.append(m["goal_id"]) or m["goal_id"] == "g2"
    assert world.deliver() == 1 and order[0] == "g2"
    assert len(order) == 1 + notices.RETRIES_A_PASS
    seen = set()
    world.send_result = lambda m: seen.add(m["report"]) and False
    for _ in range(300 // notices.RETRIES_A_PASS + 1):
        world.deliver()
    assert len(seen) == 300  # everyone gets another turn


def test_L3_4_one_bad_row_does_not_stop_the_rest(world):
    for g in ("g1", "g2", "g3"):
        world.goal(g)
        world.notices.post(g, "goal.failed", now=NOW)
    card = world.notices.make_card
    world.notices.make_card = lambda g, r, p: 1 / 0 if g == "g1" else card(g, r, p)
    world.send_result = lambda m: 1 / 0 if m["goal_id"] == "g2" else True
    assert world.deliver() == 1 and world.sent[0]["goal_id"] == "g3"
    assert world.count("outbox", "delivered_at IS NULL") == 2


def test_B4_style_only_for_good_news(world):
    world.goal(agent="ag_1")
    world.styles["ag_1"] = {"detail": "brief", "quiet": True}
    for kind in notices.LINES:
        world.notices.post("g1", kind, {"code": "x"}, now=NOW)
    world.deliver()
    shown = {m["kind"]: m for m in world.sent}
    assert len(shown) == 13
    assert [k for k, m in shown.items() if m["quiet"]] == ["goal.maintained"]
    assert shown["goal.succeeded"]["text"] == "Đã đạt: “Bản tin”.\n[tin/a.md](tin/a.md)"
    kept = {r["kind"]: json.loads(r["payload_json"]) for r in world.rows("SELECT * FROM outbox")}
    assert kept["goal.succeeded"]["presentation"] == {"detail": "brief", "quiet": False}
    assert kept["goal.maintained"]["presentation"] == {"detail": "brief", "quiet": True}
    assert kept["goal.deadline_passed"]["presentation"] == {"detail": "full", "quiet": False}
    assert kept["goal.blocked"]["code"] == "x"


def test_B4_unknown_style_is_full_and_loud(world):
    world.goal(agent="ag_1")
    world.goal("g2")
    world.notices.style = lambda *a: 1 / 0
    world.notices.post("g1", "goal.maintained", now=NOW)
    world.notices.post("g2", "goal.maintained", now=NOW)
    world.deliver()
    assert [m["quiet"] for m in world.sent] == [False, False]
    assert all("định kỳ" in m["text"] for m in world.sent)


def test_B6_first_generation_outbox_gains_its_column(world):
    old = kit.World(prepared=False)
    try:
        old.create_app_tables()
        old.run("CREATE TABLE outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT NOT NULL,"
                "kind TEXT NOT NULL, payload_json TEXT DEFAULT '{}', created_at REAL NOT NULL,"
                "delivered_at REAL)")
        old.goal()
        old.run("INSERT INTO outbox(goal_id,kind,created_at) VALUES('g1','goal.failed',1)")
        old.prepare()
        old.prepare()
        assert old.rows("SELECT idem FROM outbox") == [{"idem": None}] and old.deliver() == 1
        old.run("INSERT INTO outbox(goal_id,kind,created_at) VALUES('g1','goal.guard',1)")
    finally:
        old.close()


def test_B6_nothing_new_costs_one_cheap_question(world):
    world.goal()
    for _ in range(300):
        world.run("INSERT INTO outbox(goal_id,kind,created_at,delivered_at) "
                  "VALUES('g1','goal.failed',1,1)")
    del world.asked[:]
    assert world.deliver() == 0 and len(world.asked) == 1
    plan = world.rows("EXPLAIN QUERY PLAN " + notices.PENDING)
    assert "outbox_waiting" in plan[0]["detail"]


def test_B6_paused_process_sends_nothing(world):
    world.goal()
    world.notices.post("g1", "goal.failed", now=NOW)
    os.environ["NAOTA_RESONANCE_TICK_PAUSED"] = "1"
    try:
        assert world.deliver() == 0
    finally:
        del os.environ["NAOTA_RESONANCE_TICK_PAUSED"]
    assert world.deliver() == 1


def test_noi_N1_lengths_are_used_whole_and_paths_never_cut(world):
    world.goal()
    long = "x" * 5000
    world.faces["g1"] = {"understanding": long}
    text = tell(world, "goal.succeeded", {"deliverable": long})
    assert "[%s](%s)" % (long, long) in text
    text = tell(world, "goal.guard", {"guards": long})
    assert sorted(len(run) for run in re.findall(r"x+\.\.\.", text)) == [
        notices.NAME_LIMIT, notices.LIST_LIMIT]
    assert "9" * 12 in tell(world, "goal.expired", {"days": int("9" * 12)})
    assert "3 ngày" in tell(world, "goal.expired", {"days": float("inf")})


if __name__ == "__main__":
    kit.main(globals())
