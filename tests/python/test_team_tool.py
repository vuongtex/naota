"""The naota_team tool and the agent profiles it writes."""
import asyncio
import importlib.util
import json
import re
import threading
import time
import unicodedata

from team_world import ROOT, Room, refused, run

import team_background
import team_tool
from agent_profiles import AgentProfiles
from team_dispatch import Dispatcher
from team_report import TeamReports

OWNER = {"kenh": "dashboard", "la_chu": True, "session_id": "web1", "message_id": "m1"}


class Desk(Room):
    """A room with the tool, and with the ports only the tool and the reports use."""

    def __init__(self, agents=("an", "binh", "chi")):
        super().__init__(agents)
        w = self.world
        w.turn, w.sent, w.auto = dict(OWNER), {}, []
        w.current_turn = lambda: w.turn
        w.agents_dir = lambda brain: f"{brain}/agents"
        w.read_profile, w.write_profile = self.read, self.save
        w.make_slug = lambda name: re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize(
            "NFD", name.lower().replace("đ", "d")).encode("ascii", "ignore").decode()).strip("-")
        w.reserved_slugs = lambda brain: ("naota",)
        w.providers = lambda: ["openrouter", "groq"]
        w.choose_model = lambda *a: ("auto-model", "groq")
        w.today = lambda: "2027-01-02"
        w.set_auto = lambda *a: w.auto.append(a)
        w.send_job, w.write_core = self.send_job, self.write_core
        w.find_task = self.find_task
        w.tracked_tasks = lambda limit: [dict(t) for t in list(w.tasks.values()) if t[
            "metadata"].get("core") and not t["metadata"].get("core_closed")][:limit]
        w.send_report = self.send_report
        self.profiles = AgentProfiles(w)
        self.loop = team_background.MainLoop()
        self.tool = team_tool.TeamTool(self.service, self.views, self.profiles,
                                       Dispatcher(self.service), self.loop, self.acceptance)
        self.reports = TeamReports(self.service, self.acceptance.outcome)

    @staticmethod
    def read(path):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---"):
            return None
        front, body = text[3:].split("---", 1)
        return json.loads(front), body

    def save(self, path, front, body):
        path.write_text(f"---{json.dumps(front, ensure_ascii=False)}---{body}", encoding="utf-8")
        if front["slug"] not in self.world.people:
            self.world.add_agent(front["slug"], front["name"], model=front["model"],
                                 model_main=not front["model"], role=front["role"])

    def send_job(self, tid, text, key, message_id, via):
        sent = self.world.sent
        new = message_id not in sent
        if new:
            sent[message_id] = (self.world.job(tid, title=text), text, key, via)
        return {"task_id": sent[message_id][0], "new": new}

    def find_task(self, tid, correlation):
        return next((dict(task) for task in self.world.tasks.values()
                     if task["team_id"] == tid and task["metadata"].get("core", {}).get(
                         "correlation_id") == correlation), None)

    def write_core(self, task_id, values):
        meta = self.world.tasks[task_id]["metadata"]
        meta.update({k: v for k, v in values.items() if k != "core" or "core" not in meta})

    def send_report(self, item):
        self.world.reports.append(item)
        return self.world.report_answer

    def __call__(self, op, brain=True, **args):
        return asyncio.run(self.tool.call({"op": op, **args}, self.world.brain if brain else None))

    def tick(self):
        self.reports.tick()
        for _ in range(400):
            if not self.reports._sending:
                return
            time.sleep(0.005)

    def given(self, text="Tính giá vốn", **turn):
        """Dispatch a job to the team Bánh and return it as the job store has it."""
        self.world.turn.update(turn)
        self("dispatch", team="Bánh", objective=text)
        return list(self.world.tasks.values())[-1]


def load_plugin():
    path = ROOT / "system/plugins/naota-team/__init__.py"
    spec = importlib.util.spec_from_file_location("naota_team_plugin", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    tools = []

    class Context:
        vault_root = "B"

        def register_tool(self, **tool):
            tools.append(tool)
    module.register(Context())
    tool, = tools
    return tool, Context()


def told(node):
    """Characters of every parameter description in a schema."""
    if isinstance(node, list):
        return sum(told(item) for item in node)
    if not isinstance(node, dict):
        return 0
    return sum(len(value) if name == "description" and isinstance(value, str) else told(value)
               for name, value in node.items())


def test_plugin():  # G8, G31, L3-T12, sections 6 and 8
    tool, ctx = load_plugin()
    assert (tool["name"], tool["min_mode"], tool["emoji"]) == ("naota_team", "safe", "👥")
    team_tool.install(None)
    assert "chưa sẵn sàng" in asyncio.run(tool["handler"]({"op": "list"}, ctx))
    about, props = tool["description"], tool["schema"]["properties"]
    assert len(about) <= 2000 and told(props) <= 900
    for word in ("chủ muốn", "nói rõ", "TỰ VỀ", "Đừng hứa", '"Xong" khác "đạt"'):
        assert word in about, word
    assert set(props) == {"op", *"""team name description members new_agents leader slug member role
        prompt model model_provider tags include_archived confirm client_req_id objective assignee
        request_id task""".split()}
    assert props["leader"]["type"] == ["string", "boolean"]
    with Desk() as desk:
        assert set(props["op"]["enum"]) == set(desk.tool.ops)
        team_tool.install(desk.tool)
        ctx.vault_root = desk.world.brain
        assert "chưa có team" in asyncio.run(tool["handler"]({"op": "list"}, ctx))
        team_tool.install(None)


def test_errors_are_words():  # G1, G2, G5
    with Desk() as desk:
        assert desk("nhảy").startswith("ERROR: ") and "dispatch" in desk("nhảy")
        assert "bộ não" in desk("list", brain=False)
        assert asyncio.run(desk.tool.call(None, desk.world.brain)).startswith("ERROR:")
        desk.team("Bánh")
        assert desk("update", team="Bánh").startswith("ERROR:")
        desk.world.agents = lambda brain: 1 / 0
        assert desk("list_agents").startswith("ERROR:")
        for op in desk.tool.ops:
            assert isinstance(desk(op), str), op


def test_create_team_with_new_agents():  # G4, G9, G10, G35, example 1
    with Desk() as desk:
        got = desk("create", name="Tiệm bánh", leader="thảo", members="an", new_agents=[
            {"name": "Thảo", "model": "haiku"}, {"name": "Kiên", "role": "Giữ kho"}])
        assert not got.startswith("ERROR") and "thao" in got and "kien" in got and "tm_" in got
        team = desk.store.of_brain(desk.world.brain)[0]
        assert team["leader_key"] == desk.world.key("thao")
        front, body = desk.read(desk.world.path("agents/kien.md"))
        assert list(front) == ["type", "name", "slug", "role", "skills", "model",
                               "model_provider", "tags", "updated"]
        assert front["type"] == "agent" and front["tags"] == ["Nhóm"] and body == "Giữ kho"
        assert (front["model"], front["model_provider"]) == ("auto-model", "groq")


def test_create_refuses_before_making_agents():  # L3-G2, G4
    with Desk() as desk:
        fresh = [{"name": "Thảo"}]
        for bad in ({"name": ""}, {"members": ["la"]}, {"new_agents": [{"role": "x"}]},
                    {"new_agents": "x"}, {"leader": "ai"}, {"description": "d" * 4001},
                    {"new_agents": [{"name": "Hà"}, {"name": "Hà"}], "leader": "Hà"}):
            got = desk("create", **{"name": "Bánh", "new_agents": fresh, **bad})
            assert got.startswith("ERROR:"), bad
        assert len(desk.world.people) == 3 and not desk.store.exists()
        assert desk("create", name="Bánh").startswith("ERROR:")
        first = desk("create", name="Bánh", new_agents=fresh, client_req_id="r")
        again = desk("create", name="Bánh", new_agents=fresh, client_req_id="r")
        assert "đã có" in again and "đã có" not in first and len(desk.world.people) == 4
        desk.world.people["an2"] = {**desk.world.people["an"], "slug": "an2"}
        assert "nhiều người" in desk("create", name="K", members=["binh"], leader="An ")
        desk.service.create = lambda *a: 1 / 0
        got = desk("create", name="Khác", new_agents=[{"name": "Lan"}])
        assert got.startswith("ERROR:") and "lan" in got


def test_finding_teams():  # G3
    with Desk() as desk:
        one = desk.team("Bánh")["team_id"]
        away = desk.service.create("B2", "Xa", ["an"])["team"]["team_id"]
        assert one in desk("get", team="  bÁNH ") and one in desk("get", team=one.upper())
        assert desk("get", team=away) == desk("get", team="tm_khong").replace("tm_khong", away)
        desk.service.update(one, {"status": "archived", "description": "Bán bánh"})
        assert "Bán bánh" in desk("get", team="bánh") and "lưu trữ" in desk("get", team="bánh")
        two = desk.team("Bánh")["team_id"]
        got = desk("get", team="bánh")
        assert got.startswith("ERROR:") and one in got and two in got and "lưu trữ" in got
        assert one not in desk("list") and one in desk("list", include_archived=True)


def test_long_lists_are_cut():  # L3-G1
    with Desk(tuple(f"a{n:03}" for n in range(85))) as desk:
        for n in range(33):
            desk.team(f"T{n}", ["a001"])
        got = desk("list")
        assert got.count("tm_") == 30 and "còn 3" in got
        got = desk("list_agents")
        assert got.count("- a") == 80 and "còn 5" in got and "model chính" in got


def test_edit_teams():  # G1, G6, G31, example 5
    with Desk() as desk:
        desk.team("Bánh", ["an", "binh"])
        tid = desk.store.of_brain(desk.world.brain)[0]["team_id"]
        assert "chi" in desk("add_member", team="Bánh", slug="chi")
        assert "trưởng nhóm)" in desk("set_leader", team="Bánh", slug="Chi")
        assert desk.store.get(tid)["leader_key"] == desk.world.key("chi")
        assert "trưởng nhóm)" not in desk("set_leader", team="Bánh")
        assert "binh" not in desk("remove_member", team="Bánh", slug="binh")
        assert desk("remove_member", team="Bánh", member="binh").startswith("ERROR:")
        old = desk.world.key("an")
        desk.world.drop_agent("an")
        desk.service.agent_deleted(desk.world.brain, old)
        new = desk.world.add_agent("an")
        desk("add_member", team="Bánh", member="an")
        assert desk.store.is_active(tid, new)
        desk("remove_member", team="Bánh", member="an")
        assert not desk.store.is_active(tid, new)
        assert "Bột" in desk("update", team="Bánh", name="Bột")
        assert "lưu trữ" in desk("delete", team="Bột", confirm=True)
        assert "Đã lưu trữ" in desk("archive", team="Bột")
        assert "Đã mở lại" in desk("unarchive", team="Bột")
        desk("archive", team="Bột")
        for confirm in ({}, {"confirm": "true"}, {"confirm": 1}):
            assert "nói rõ" in desk("delete", team="Bột", **confirm)
        assert "Đã xoá" in desk("delete", team="Bột", confirm=True)
        assert not desk.store.get(tid) and "chi" in desk.world.people


def test_create_agent_into_a_team():  # G31, L3-G2
    with Desk() as desk:
        tid = desk.team("Bánh")["team_id"]
        got = desk("create_agent", name="Thảo", team="Bánh", leader=True)
        assert "thao" in got and desk.store.get(tid)["leader_key"] == desk.world.key("thao")
        people = len(desk.world.people)
        assert desk("create_agent", name="Lan", leader=True).startswith("ERROR:")
        assert desk("create_agent", name="Lan", team="Lạ").startswith("ERROR:")
        assert len(desk.world.people) == people
        assert "lan" in desk("create_agent", name="Lan")


def test_slugs_never_overwrite():  # G9
    with Desk() as desk:
        make, brain = desk.profiles.create, desk.world.brain
        assert [make(brain, "Thảo", prompt=str(n)) for n in range(3)] == ["thao", "thao-2",
                                                                         "thao-3"]
        assert make(brain, "Naota") == "naota-2"
        assert desk.read(desk.world.path("agents/thao.md"))[1] == "0"
        refused(make, brain, " ")


def test_models_of_agents():  # G11, G12, G13
    with Desk() as desk:
        brain, path = desk.world.brain, desk.world.path("agents/lan.md")
        slug = desk.profiles.create(brain, "Lan", model="haiku", provider="lạ")
        front = desk.read(path)[0]
        assert front["model"] == "haiku" and "model_provider" not in front
        front.update(ghi_chu="giữ", updated="cũ")
        desk.save(path, front, "\nlời dặn\n")
        assert "x-1" in desk("set_agent_model", slug=slug, model="x-1", model_provider="groq")
        now, body = desk.read(path)
        assert now == {**front, "model": "x-1", "model_provider": "groq",
                       "updated": "2027-01-02"} and body == "\nlời dặn\n"
        got = desk("set_agent_model", slug=slug, model="x", model_provider="lạ")
        assert got.startswith("ERROR:") and "openrouter, groq" in got
        assert "model chính" in desk("set_agent_model", slug=slug, model="")
        now = desk.read(path)[0]
        assert now["model"] == "" and "model_provider" not in now
        for ref in ("ma", "../lan", ""):
            assert desk("set_agent_model", slug=ref, model="x").startswith("ERROR:")
        path.write_text("không có phần đầu", encoding="utf-8")
        assert desk("set_agent_model", slug=slug, model="x").startswith("ERROR:")
        assert path.read_text(encoding="utf-8") == "không có phần đầu"


def test_leader_powers_over_profiles():  # G14
    with Desk() as desk:
        brain, profiles = desk.world.brain, desk.profiles
        slug = profiles.create(brain, "Lan", role="Kho")
        profiles.set_prompt(brain, slug, "Lời mới")
        front, body = desk.read(desk.world.path("agents/lan.md"))
        assert front["role"] == "Kho" and body == "Lời mới"
        refused(profiles.set_prompt, brain, slug, " ")
        assert profiles.set_auto(brain, slug, True, "leader:k1") == {"on": True, "wake_error": ""}
        assert desk.world.auto == [(brain, slug, True, "leader:k1")]

        def broken(*_):
            raise RuntimeError("kẹt")
        desk.world.wake_goals = broken
        assert profiles.set_auto(brain, slug, True, "x") == {"on": True, "wake_error": "kẹt"}
        refused(profiles.set_auto, brain, "ma", True, "x")
        assert len(desk.world.auto) == 2


def test_profile_writes_do_not_lose_each_other():  # G15
    with Desk() as desk:
        brain = desk.world.brain
        desk.profiles.create(brain, "Lan")
        read = desk.world.read_profile
        desk.world.read_profile = lambda path: (read(path), time.sleep(0.05))[0]

        class Never:
            def __enter__(self):
                raise AssertionError("accept lock taken while editing a profile")
        desk.world.accept_lock = Never()
        jobs = [threading.Thread(target=desk.profiles.set_model, args=(brain, "lan", "m9")),
                threading.Thread(target=desk.profiles.set_prompt, args=(brain, "lan", "p9"))]
        [job.start() for job in jobs], [job.join() for job in jobs]
        front, body = desk.read(desk.world.path("agents/lan.md"))
        assert front["model"] == "m9" and body == "p9"


if __name__ == "__main__":
    run(globals())
