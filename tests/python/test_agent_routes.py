"""Web addresses of the Auto page (cong-tac-auto 8). A = that file."""
import asyncio
import json
import os
import time
import types

import _goal_pulse_kit as kit  # first: it puts server/ on the path
from _goal_pulse_kit import NOW

from fastapi import FastAPI

import agent_roster as files
from routes.resonance_agents import AgentPage, build_router


def app_for(w):
    """The rest of the app, as the page needs it, and the web app around the router."""
    app = types.SimpleNamespace(sent=[], packs={}, sessions={}, reads=[])

    def read_agents(brain):
        folder = os.path.join(brain, "agents")
        app.reads += sorted(os.listdir(folder))
        return [{"slug": f[:-3], "name": f[:-3].title()} for f in sorted(os.listdir(folder))]
    app.find_brain = lambda raw: {"main": w.brain}.get(raw)
    app.read_agents = read_agents
    app.read_core = lambda brain: {"name": "Naota Core"}
    app.main_model = lambda: ("openai", "gpt")
    app.provider_of = lambda model, row: row.get("provider") or (
        "grok-cli" if model == "grok" else "")
    app.provider_label = lambda provider: provider.upper()
    app.tool_support = lambda provider: {"submit_tool": True, "observed_write": False}
    app.packs_of = lambda brain: app.packs
    app.pack_names = lambda pack: {"shop": ("Gói Shop", "Shop pack")}[pack]
    app.pick = lambda vi, en: vi
    app.load_session = lambda sid: app.sessions.get(sid)
    app.goal_card = lambda goal_id, brain: {"id": goal_id, "card": True}
    app.broadcast = app.sent.append
    page = AgentPage(w.registry, w.sessions, app)
    router = build_router(page)
    web = FastAPI()
    web.include_router(router)
    return app, web, router


async def ask(web, method, path, body=None, raw=None, kind="application/json"):
    """One request straight through ASGI, with no client library."""
    path, _, query = path.partition("?")
    data = raw if raw is not None else json.dumps(body or {}).encode()
    sent = []

    async def receive():
        return {"type": "http.request", "body": data, "more_body": False}

    async def send(message):
        sent.append(message)
    await web({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
               "method": method, "path": path, "raw_path": path.encode(), "root_path": "",
               "scheme": "http", "query_string": query.encode(), "server": ("test", 80),
               "client": ("test", 1), "headers": [(b"content-type", kind.encode())]},
              receive, send)
    text = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return sent[0]["status"], json.loads(text)


def get(web, path):
    return asyncio.run(ask(web, "GET", path + ("&" if "?" in path else "?") + "brain=main"))


def post(web, path, **body):
    return asyncio.run(ask(web, "POST", path + "?brain=main", body))


def test_A8_1_no_brain_is_404_everywhere(world):
    _, web, _ = app_for(world)
    for method, path in (("GET", "/resonance/agents"), ("POST", "/resonance/agents/toggle"),
                         ("POST", "/resonance/agents/confirm"), ("POST", "/goals/g1/assign"),
                         ("GET", "/resonance/settings"), ("POST", "/resonance/settings")):
        status, reply = asyncio.run(ask(web, method, path + "?brain=nowhere"))
        assert status == 404 and reply["ok"] is False and reply["error"]


def test_A8_1_listing_without_a_store_creates_none(world):
    app, web, _ = app_for(world)
    world.agent_file("lan")
    os.remove(world.path)
    status, reply = get(web, "/resonance/agents?slug=lan&session_id=s1")
    assert status == 200 and not os.path.exists(world.path)
    assert [a["slug"] for a in reply["agents"]] == ["naota-core", "lan"]
    assert {a["status"] for a in reply["agents"]} == {"unregistered"}
    assert reply["session"] == "needs_new_session" and app.sent == []
    status, reply = post(web, "/resonance/agents/toggle", slug="lan", enabled=False)
    assert (status, reply) == (200, {"ok": True, "agent": None, "session": None})
    assert post(web, "/resonance/agents/confirm", agent_key="ag_1", same=True)[0] == 404
    assert post(web, "/goals/g1/assign", agent_key="ag_1", expected_revision=1)[0] == 404
    assert not os.path.exists(world.path)


def test_A8_1_listing_rows(world):
    app, web, _ = app_for(world)
    key = world.agent()["agent_key"]
    gone = world.agent("gone")["agent_key"]
    world.goal("g1", agent=key)
    world.goal("g2", agent=key, status="succeeded")
    world.goal("g3")
    os.remove(os.path.join(world.brain, "agents", "gone.md"))
    app.packs = {"lan": "shop"}
    reply = get(web, "/resonance/agents")[1]
    row = reply["agents"][1]
    assert row == {
        "slug": "lan", "name": "Lan", "support": {
            "provider": "openai", "goal": True, "chat_output": True, "submit_tool": True,
            "observed_write": False, "background": True},
        "registered": True, "agent_key": key, "enabled": True, "status": "active",
        "config_version": 1, "goals_open": 1, "reviewer": None, "pack": "shop",
        "pack_name": "Gói Shop"}
    assert reply["orphans"] == [{"slug": "gone", "agent_key": gone, "status": "missing",
                                 "enabled": True, "goals_open": 0}]
    assert reply["unassigned"] == 1 and reply["session"] is None
    assert reply["legacy_brain_switch"] is False
    for pack in ("odd", "../x", "a/b"):
        app.packs = {"lan": pack}
        assert get(web, "/resonance/agents")[1]["agents"][1]["pack_name"] == pack
    app.packs = None  # unreadable: the list still comes out
    assert get(web, "/resonance/agents")[1]["agents"][1]["pack"] == ""


def test_A2_core_first_and_once(world):
    _, web, _ = app_for(world)
    world.agent_file("aaa")
    world.agent("naota-core")
    slugs = [a["slug"] for a in get(web, "/resonance/agents")[1]["agents"]]
    assert slugs == ["naota-core", "aaa"]
    assert world.registry.find(world.brain, "naota-core")["status"] == "active"


def test_A8_1_toggle_statuses(world):
    app, web, _ = app_for(world)
    toggle = "/resonance/agents/toggle"
    assert post(web, toggle, enabled=True)[0] == 400
    assert post(web, toggle, slug="lan", enabled=True)[0] == 404
    assert post(web, toggle, slug="naota-core", enabled="0")[0] == 403
    assert app.sent == []
    world.agent_file("lan")
    status, reply = post(web, toggle, slug="lan", enabled=" ON ")
    assert status == 200 and reply["agent"]["enabled"] is True and reply["session"] is None
    assert app.sent == [{"type": "resonance_agents"}]
    for word in ("no", "", None, "2"):
        assert post(web, toggle, slug="lan", enabled=word)[1]["agent"]["enabled"] is False
    post(web, toggle, slug="lan", enabled=True)
    path = os.path.join(world.brain, "agents", "lan.md")
    os.remove(path)
    assert post(web, toggle, slug="lan", enabled=True)[0] == 404
    assert world.registry.find(world.brain, "lan")["status"] == "missing"
    world.agent_file("lan")
    status, reply = post(web, toggle, slug="lan", enabled=True)
    assert status == 409 and reply["agent"]["status"] == "missing"
    assert post(web, toggle, slug="lan")[0] == 200  # off always works


def test_A8_1_forms_and_broken_bodies(world):
    _, web, _ = app_for(world)
    world.agent_file("lan")
    toggle = "/resonance/agents/toggle?brain=main"
    assert asyncio.run(ask(web, "POST", toggle, raw=b"{broken"))[0] == 400
    assert asyncio.run(ask(web, "POST", toggle, raw=b"[1]"))[0] == 400
    status, reply = asyncio.run(ask(web, "POST", toggle, raw=b"slug=lan&enabled=yes",
                                    kind="application/x-www-form-urlencoded"))
    assert status == 200 and reply["agent"]["enabled"] is True


def test_A8_1_broken_broadcast_or_wake_is_not_an_error(world):
    app, web, _ = app_for(world)
    app.broadcast = lambda packet: 1 / 0
    world.agent_file("lan")
    world.book.wake_agent = lambda *a, **k: 1 / 0
    status, reply = post(web, "/resonance/agents/toggle", slug="lan", enabled=True)
    assert status == 200 and reply["wake_failed"] is True


def test_A8_1_session_answers(world):
    app, web, _ = app_for(world)
    app.sessions = {
        "mine": {"id": "mine", "brain": world.brain, "slug": "lan", "opened_at": 1},
        "other": {"id": "other", "brain": world.brain, "slug": "minh", "opened_at": 1},
        "plain": {"id": "plain", "brain": world.brain, "slug": "", "opened_at": 1},
        "away": {"id": "away", "brain": "x", "slug": "lan", "opened_at": 1}}
    world.agent()

    def state(sid):
        return get(web, "/resonance/agents?slug=lan&session_id=" + sid)[1]["session"]
    assert state("mine") == "ready" and world.count("session_agents") == 0
    assert {state(s) for s in ("other", "plain", "away")} == {"not_this_agent"}
    reply = post(web, "/resonance/agents/toggle", slug="lan", enabled=1, session_id="mine")[1]
    assert reply["session"] == "ready" and world.count("session_agents") == 1
    world.registry.retire(world.owner, "lan")
    world.agent()
    assert state("mine") == "needs_new_session"


def test_A8_1_confirm_statuses(world):
    app, web, _ = app_for(world)
    confirm = "/resonance/agents/confirm"
    key = world.agent()["agent_key"]
    assert post(web, confirm, agent_key="ag_9", same=1)[0] == 404
    status, reply = post(web, confirm, agent_key=key, same=1)
    assert status == 409 and reply["agent"]["agent_key"] == key
    path = os.path.join(world.brain, "agents", "lan.md")
    os.remove(path)
    world.registry.mark_missing(world.brain, key)
    status, reply = post(web, confirm, agent_key=key, same=1)
    assert status == 409 and "agent" not in reply and app.sent == []
    world.agent_file("lan")
    status, reply = post(web, confirm, agent_key=key, same="true")
    assert status == 200 and reply["agent"]["agent_key"] == key and len(app.sent) == 1
    world.registry.mark_missing(world.brain, key)
    assert post(web, confirm, agent_key=key)[1]["agent"]["agent_key"] != key


def test_A8_1_confirm_a_pack_sends_one_packet(world):
    app, web, _ = app_for(world)
    for slug in ("a", "b"):
        world.registry.mark_missing(world.brain, world.agent(slug)["agent_key"])
    app.packs = {"a": "shop", "b": "shop"}
    assert post(web, "/resonance/agents/confirm", pack="odd")[1]["confirmed"] == 0
    del app.sent[:]
    reply = post(web, "/resonance/agents/confirm", pack="shop")[1]
    assert reply["confirmed"] == 2 and len(reply["agents"]) == 2 and len(app.sent) == 1


def test_A8_1_assign_statuses(world):
    _, web, _ = app_for(world)
    key = world.agent()["agent_key"]
    world.goal(revision=4)
    path = "/goals/g1/assign"
    assert post(web, path, agent_key=key)[0] == 400
    assert post(web, path, expected_revision=4)[0] == 400
    assert post(web, path, agent_key="ag_9", expected_revision=4)[0] == 400
    assert post(web, "/goals/g9/assign", agent_key=key, expected_revision=4)[0] == 404
    status, reply = post(web, path, agent_key=key, expected_revision=3)
    assert status == 409 and reply["goal"]["card"] is True
    status, reply = post(web, path, agent_key=key, expected_revision="4")
    assert (status, reply) == (200, {"ok": True, "goal": {"id": "g1", "card": True}})
    assert post(web, path, agent_key=key, expected_revision=4)[0] == 409


def test_A8_1_reviewer_address_is_retired(world):
    _, web, _ = app_for(world)
    path = "/resonance/agents/reviewer"
    assert post(web, path) == (200, {"ok": True, "pair": None, "removed": True})
    status, reply = post(web, path, reviewer_slug="lan")
    assert status == 410 and reply["removed"] is True and reply["ok"] is False


def test_A8_5_legacy_switch_file(world):
    _, web, _ = app_for(world)
    assert get(web, "/resonance/settings")[1] == {"ok": True, "enabled": False, "legacy": True}
    folder = os.path.join(world.brain, "Naota")
    os.makedirs(folder)
    path = os.path.join(folder, "resonance.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"enabled": 1, "khác": "giữ"}')
    assert files.legacy_switch(world.brain) is False  # only a real true counts
    assert post(web, "/resonance/settings", enabled="on")[1] == {"ok": True, "enabled": True}
    with open(path, encoding="utf-8") as f:
        assert json.load(f) == {"enabled": True, "khác": "giữ"}
    with open(path, "w") as f:
        f.write("{broken")
    assert files.legacy_switch(world.brain) is False
    post(web, "/resonance/settings", enabled="1")
    assert files.legacy_switch(world.brain) is True and os.listdir(folder) == ["resonance.json"]


def test_A8_5_agent_paths(world):
    world.agent_file("lan")
    assert files.has_file(world.brain, "lan") is True
    for bad in ("../agents/lan", "a/lan", "a\\lan", "..", "", None):
        assert files.has_file(world.brain, bad) is False
    old = os.path.join(world.dir, "old")
    os.makedirs(os.path.join(old, "Naota", "agents"))
    with open(os.path.join(old, "Naota", "agents", "mai.md"), "w") as f:
        f.write("x")
    assert files.has_file(old, "mai") is True
    os.makedirs(os.path.join(old, "agents"))
    assert files.has_file(old, "mai") is False


def test_A8_2_support_table(world):
    def tools(provider):
        return {"submit_tool": True, "observed_write": provider == "anthropic-cli"}
    api = ("openrouter anthropic-api openai gemini groq deepseek ollama ollama-local "
           "openai-compat anthropic-compat").split()
    want = dict.fromkeys(api + ["openai-oauth"], (True, True, True, False))
    want["anthropic-cli"] = (True, True, True, True)
    want.update(dict.fromkeys(("grok-cli", "antigravity-cli", "odd", ""), (False,) * 4))
    for provider, cells in want.items():
        s = files.support(provider, tools)
        assert (s["goal"], s["chat_output"], s["submit_tool"], s["observed_write"]) == cells
        assert s["background"] is True and s["provider"] == provider


def test_A8_3_roster(world):
    rows = [{"slug": "naota-core"}, {"slug": "lan", "title": "x" * 200, "avatar": "a.png"},
            {"slug": "minh", "name": "Minh", "model": "grok"}]
    seams = (lambda: ("openai", "gpt"), lambda m, row: "grok-cli", lambda p: p.upper())
    lan, minh = files.roster(rows, *seams)
    assert lan == {"slug": "lan", "name": "lan", "provider": "openai", "avatar": "a.png",
                   "title": "x" * 120, "model": "gpt", "model_label": "OPENAI", "model_main": True}
    assert (minh["provider"], minh["model"], minh["model_main"]) == ("grok-cli", "grok", False)
    lan = files.roster(rows, lambda: 1 / 0, *seams[1:])[0]
    assert (lan["provider"], lan["model"]) == ("", "")
    full = files.roster_with_core(rows, lambda: {"name": "Core", "model": "grok"}, *seams)
    assert full[0] == {"slug": "naota-core", "name": "Core", "provider": "grok-cli", "avatar": "",
                       "title": "", "system": True}
    assert [r["slug"] for r in full] == ["naota-core", "lan", "minh"]
    assert len(files.roster_with_core(rows, lambda: 1 / 0, *seams)) == 2


def test_noi_N1_same_model_name_at_two_providers(world):
    rows = [{"slug": "lan", "model": "gpt", "provider": "openai"},
            {"slug": "minh", "model": "gpt", "provider": "openrouter"}, {"slug": "mai"}]
    core = {"name": "Core", "model": "gpt", "provider": "groq"}
    asked = []

    def provider_of(model, row):
        asked.append((model, row["slug"]))
        return row["provider"]
    seams = (lambda: ("main", "m"), provider_of, str)
    assert [r["provider"] for r in files.roster(rows, *seams)] == ["openai", "openrouter", "main"]
    assert asked == [("gpt", "lan"), ("gpt", "minh")]
    full = files.roster_with_core(rows, lambda: core, *seams)
    assert [r["provider"] for r in full] == ["groq", "openai", "openrouter", "main"]
    app, web, _ = app_for(world)
    app.read_agents, app.read_core = lambda brain: rows, lambda brain: core
    agents = get(web, "/resonance/agents")[1]["agents"]
    assert [a["support"]["provider"] for a in agents] == ["groq", "openai", "openrouter", "openai"]


def test_noi_N2_session_the_app_cannot_find(world):
    _, web, _ = app_for(world)
    world.agent()
    path = "/resonance/agents?slug=lan&session_id=nowhere"
    assert get(web, path)[1]["session"] == "not_this_agent"
    reply = post(web, "/resonance/agents/toggle", slug="lan", enabled=1, session_id="nowhere")[1]
    assert reply["session"] == "not_this_agent" and world.count("session_agents") == 0
    os.remove(world.path)
    assert get(web, path)[1]["session"] == "needs_new_session"


def test_A8_1_pack_install_tells_pages_only_on_change(world):
    app, web, router = app_for(world)
    key = world.agent()["agent_key"]
    asyncio.run(router.packs_changed(world.brain))
    assert app.sent == []
    os.remove(os.path.join(world.brain, "agents", "lan.md"))
    lost, _ = asyncio.run(router.packs_changed(world.brain))
    assert [a["agent_key"] for a in lost] == [key] and len(app.sent) == 1


def test_L3_13_locked_store_does_not_stall_other_pages(world):
    app, web, _ = app_for(world)
    world.agent()

    async def run():
        ready = asyncio.Event()
        loop = asyncio.get_running_loop()

        def hold():
            with world.store.writing():
                loop.call_soon_threadsafe(ready.set)
                time.sleep(1)
        holding = asyncio.create_task(asyncio.to_thread(hold))
        await ready.wait()
        lag, (status, _) = await kit.worst_lag(ask(
            web, "POST", "/resonance/agents/toggle?brain=main", {"slug": "lan", "enabled": 0}))
        await holding
        return lag, status
    lag, status = asyncio.run(run())
    assert status == 200 and lag < 0.1, lag


def test_L3_14_big_brain_same_connections_each_file_once(world):
    app, web, _ = app_for(world)
    app.sessions = {"s": {"id": "s", "brain": world.brain, "slug": "a0", "opened_at": 1}}

    def cost():
        get(web, "/resonance/agents")
        world.opened, app.reads = 0, []
        get(web, "/resonance/agents?slug=a0&session_id=s")
        assert len(app.reads) == len(set(app.reads))
        return world.opened
    first = world.agent("a0")["agent_key"]
    small = cost()
    for n in range(1, 60):
        world.agent("a%d" % n)
    for n in range(300):
        world.goal("g%d" % n, agent=first if n % 2 else None)
    assert cost() == small


if __name__ == "__main__":
    kit.main(globals())
