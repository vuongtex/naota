"""Seeing, ordering and cross review (xem-va-duyet-github.md), and the web addresses of all parts."""
import asyncio
import json
import os

from github_fakes import TOKEN, case, finish, fresh, git, make_hub, small_repo, write
from github_common import HubError
from github_panel import (TOOL_MODE, TOOL_NAME, TOOL_PARAMS, TOOL_TEXT, commands_to_text, icon_of, repo_settings,
                          text_to_commands)
from github_review import FINDINGS, PROMPT_CHARS, build_prompt, parse_findings
from github_routes import ROUTES, GitHubRoutes

W, HAI, SID = "ancoffee/web", "ancoffee/hai", "chataaaa1"
BUG = {"file": "gia.js", "line": 1, "problem": "giá âm", "scenario": "khi giảm 100%"}
CARDS = [{"provider": "codex", "label": "ChatGPT", "model": "gpt", "usable": True, "toolless": False, "background": True},
         {"provider": "claude", "label": "Claude Code", "model": "sonnet", "usable": True, "toolless": True, "effort": "high"},
         {"provider": "groq", "label": "Groq", "model": "llama", "usable": True, "toolless": True},
         {"provider": "gemini", "label": "Gemini", "model": "flash", "usable": True, "toolless": True, "limited": True}]


def answer(*findings):
    return "Đây là kết quả:\n```json\n" + json.dumps({"findings": list(findings)}) + "\n```\nhết"


async def world(repos=(W,), review=True, push=True):
    hub = make_hub()
    hub.app.cards = [dict(c) for c in CARDS]
    for name in repos:
        hub.github.add_repo(name, {"gia.js": "1\n"})
        hub.desk.add("brain", SID, name)
        hub.desk.set_setting("brain", name, "checks", [])
        if review:
            hub.desk.set_setting("brain", name, "review", {"on": True, "provider": ""})
    if push:
        await edit(hub, "2\n", *repos)
    return hub


async def edit(hub, text, *repos, say="Đổi giá"):
    for repo in hub.desk.session_repos(SID, "brain"):
        if not repos or repo["full_name"] in repos:
            write(repo["worktree"], "gia.js", text)
    await hub.jobs.turn_saved(SID, "brain", say)


async def follow(hub, seconds=21, times=1):
    for _ in range(times):
        hub.clock.now += seconds
        await hub.jobs.tick()
        await rest(hub)


async def rest(hub):
    await hub.jobs.settle()
    while hub.reviewer._running:
        await asyncio.gather(*hub.reviewer._running.values(), return_exceptions=True)
        await asyncio.sleep(0)
    await hub.jobs.settle()


async def green(hub, name=W):
    hub.github.check(name, row(hub, name)["head_sha"], "success")
    await follow(hub)


def row(hub, name=W):
    return hub.store.row(SID, name)


def told(hub, word):
    return [t for t, _g in hub.app.told if word in t]


async def refused(job, word=""):
    try:
        await job
    except HubError as exc:
        assert word in str(exc), str(exc)
        return exc
    raise AssertionError("not refused")


@case
async def example():
    """Example 2, H9 H13 H14 L3-4 L3-11 H16: held, the owner says fix, a new commit, a clean second read, merged; 2 found"""
    hub = await world()
    hub.app.answers = [answer(BUG, {**BUG, "line": "7-9"}), answer()]
    await green(hub)
    now = row(hub)
    assert now["ci"] == "green" and now["integ"] != "merged" and len(now["gate"]["review_open"]) == 2
    assert "giá âm" in told(hub, "tìm ra 2 điều")[0] and "Claude Code (opus)" in told(hub, "tìm ra")[0] and not hub.app.turns
    prompt, engine, model, effort, files = hub.app.asked[0]
    assert (engine, model, effort, files) == ("claude", "opus", "high", []) and "Đổi giá" in prompt and "+2" in prompt
    await follow(hub, 21, 2)
    assert row(hub)["integ"] == "ready" and len(hub.app.asked) == 1
    assert await hub.reviewer.gate(SID, W) == {"state": "held", "count": 2}
    await hub.reviewer.fix(SID, W)
    text = hub.app.turns[0]
    assert text.startswith("[Naota GitHub]") and "giá âm" in text and "khi giảm 100%" in text
    await refused(hub.reviewer.fix(SID, W))
    await edit(hub, "3\n", say=text)
    assert await hub.reviewer.gate(SID, "khac/kho") == {"state": "clear", "count": 0} and not hub.reviewer.open_findings(row(hub))
    await green(hub)
    await follow(hub, 1)
    assert told(hub, "không thấy lỗi") and row(hub)["integ"] == "merged" and hub.store.metrics(W)[0]["review_findings"] == 2


@case
async def nothing_changed():
    """H14 XD2: the AI refutes everything: findings let go, with a message, and the merge goes on"""
    hub = await world()
    hub.app.answers = [answer(BUG)]
    await green(hub)
    await hub.reviewer.fix(SID, W)
    await hub.jobs.turn_saved(SID, "brain", hub.app.turns[0])
    await follow(hub, 1)
    assert told(hub, "không cần sửa") and row(hub)["integ"] == "merged"


@case
async def skipping():
    """H15: skipping merges at once, or says what is missing; without findings nothing is said to be skipped"""
    hub = await world()
    hub.app.answers = [answer(BUG)]
    await green(hub)
    now, note = await hub.reviewer.skip(SID, W)
    assert now["integ"] == "merged" and "bỏ qua" in note
    hub = await world(review=False)
    hub.app.answers = [answer(BUG)]
    assert (await hub.reviewer.start(SID, W)) == {"started": True, "reviewer": "Claude Code (opus)"}
    await refused(hub.reviewer.start(SID, W), "Đang duyệt")
    await refused(hub.reviewer.skip(SID, W), "Đang duyệt")
    await rest(hub)
    now, note = await hub.reviewer.skip(SID, W)
    assert "bỏ qua" in note and "chưa xanh" in note and now["integ"] == "pr_open" and not hub.reviewer.open_findings(now)
    assert "bỏ qua" not in str(await refused(hub.reviewer.skip(SID, W)))


async def held(hub):
    hub.app.live, hub.app.answers = [SID], [answer(BUG)]
    await hub.reviewer.start(SID, W, "groq")
    await rest(hub)
    assert hub.reviewer.open_findings(row(hub))


@case
async def skipping_by_words():
    """L2-B1: the AI's review_skip drops the findings only; what the owner decides still waits for the owner's button"""
    def off(hub):
        hub.desk.set_setting("brain", W, "auto_merge", False)

    def look(hub):
        hub.store.save(SID, W, merge_block=[{"path": "ci.yml", "line": 1, "kind": "sửa file CI"}])
    for barrier, word, ci in ((off, "tự gộp đang tắt", "success"), (look, "ci.yml", "success"), (lambda _h: None, "không có CI", "")):
        hub = await world(review=False)
        barrier(hub)
        await held(hub)
        if ci:
            hub.github.check(W, row(hub)["head_sha"], ci)
        await follow(hub, 200)
        out = await hub.tool.run("brain", "review_skip")
        now = row(hub)
        assert now["integ"] != "merged" and hub.github.pulls[1]["state"] == "open", word
        assert not hub.reviewer.open_findings(now) and "Đã bỏ qua các phát hiện" in out
        assert word in out and "Chưa gộp" in out and "bấm Gộp" in out, out
        await follow(hub, 200, 2)
        assert row(hub)["integ"] != "merged", "nor later"
        again = await hub.tool.run("brain", "review_skip")
        assert "Không có phát hiện nào" in again and row(hub)["integ"] != "merged"
        assert (await hub.reviewer.skip(SID, W))[0]["integ"] == "merged", "the owner's own button still does"
    hub = await world(review=False)
    await held(hub)
    out = await hub.tool.run("brain", "review_skip")
    assert "CI chưa xanh" in out and "tự gộp" in out and "bấm Gộp" not in out
    await green(hub)
    assert row(hub)["integ"] == "merged", "nothing in the way: the usual way merges it"


@case
async def not_all_was_read():
    """L2-B4: a change cut for its length, or files left out: the message says what was not read instead of "no defect\""""
    hub = await world(review=False)
    tree = hub.desk.session_repos(SID, "brain")[0]["worktree"]
    for name in ("a.js", "b.js", "c.js"):
        write(tree, name, "let a = 1;\n" * 3000)
    write(tree, "package-lock.json", "{}\n")
    await edit(hub, "5\n")
    for reply, word in ((answer(), "chưa thấy lỗi nào trong phần đã đọc"), (answer(BUG), "tìm ra 1 điều")):
        hub.app.told.clear()
        hub.app.answers = [reply]
        await hub.reviewer.start(SID, W)
        await rest(hub)
        text = told(hub, word)[0]
        assert "không thấy lỗi" not in text and "60000 ký tự đầu" in text and "bỏ qua 1 file" in text and "package-lock.json" in text, text
        assert row(hub)["gate"]["review_partial"] == {"unread": 3, "skipped": 1}, row(hub)["gate"]["review_partial"]
    for name in ("a.js", "b.js", "c.js"):
        write(tree, name, "let a = 1;\n")
    os.unlink(os.path.join(tree, "package-lock.json"))
    await edit(hub, "6\n")
    hub.app.answers = [answer()]
    await hub.reviewer.start(SID, W)
    await rest(hub)
    assert told(hub, "đã đọc phần thay đổi và không thấy lỗi") and "review_partial" not in row(hub)["gate"]


@case
async def another_brain():
    """L2-B3: a chat id of another brain is refused, also when the asking brain runs nothing; an unknown brain only while it runs"""
    hub = await world(review=False)
    hub.app.brains["khac"] = fresh("khac")
    run = lambda brain, **kw: hub.tool.run(brain, "next", text="việc lạ", **kw)
    hub.app.live = []
    hub.app.chat = {"brain": "khac"}
    assert "chỉ dùng" in await run("brain", chat_id="web:" + SID) and not hub.jobs.queue_list(SID)
    hub.app.live = [SID]
    assert "chỉ dùng" in await run("brain", chat_id="web:" + SID) and "chỉ dùng" in await run("brain")
    for unknown in ("", None):
        hub.app.chat, hub.app.live = {"brain": unknown}, []
        assert "chỉ dùng" in await run("brain", chat_id="web:" + SID) and not hub.jobs.queue_list(SID)
        hub.app.live = [SID]
        assert "Đã xếp" in await run("brain", chat_id="web:" + SID)
        hub.jobs.queue_cancel(SID, hub.jobs.queue_list(SID)[0]["id"])
    hub.app.chat, hub.app.live = {"brain": "path:" + hub.app.brain_path("brain")}, []
    assert "Đã xếp" in await run("brain", chat_id="web:" + SID), "the same brain in other words"


@case
async def who_reads():
    """H10 H11 L3-5 L3-6 L3-13 example 3: order of choice, never one with tools, fall back only when nobody was named"""
    hub = await world(review=False)
    assert hub.reviewer.reviewers() == [{"provider": "claude", "label": "Claude Code (sonnet)"}, {"provider": "groq", "label": "Groq (llama)"}]
    of = lambda wanted="", pinned="": [(c["provider"], c["model"]) for c in hub.reviewer._candidates(SID, wanted, pinned)[0]]
    assert of() == [("claude", "opus"), ("groq", "llama")] and of(pinned="groq")[0] == ("groq", "llama")
    assert of(wanted="groq") == [("groq", "llama")]
    for name, word in (("codex", "không công cụ"), ("gemini", "hạn mức"), ("la", "Không có thẻ")):
        await refused(hub.reviewer.start(SID, W, name), word)
    hub.app.chat = {"engine": "codex", "model": "gpt"}
    assert of() == [("claude", "sonnet"), ("groq", "llama")]
    hub.app.cards[1].update(usable=False, why="thiếu chương trình")
    hub.app.cards[2].update(limited=None)
    hub.app.answers = [answer()]
    await hub.reviewer.start(SID, W)
    await rest(hub)
    assert told(hub, "Groq (llama) đã đọc")
    hub.app.cards[2]["model"] = ""
    err = await refused(hub.reviewer.start(SID, W), "khoá API")
    assert "không công cụ" in str(err)
    hub.app.cards = [{**CARDS[2], "background": True, "model": "nền"}, *CARDS[1:3]]
    assert [r["label"] for r in hub.reviewer.reviewers()] == ["Groq (nền)", "Claude Code (sonnet)"]


@case
async def all_fail():
    """H12 H16 L3-2 L3-3: unreadable is not "no defect"; who was tried and why; once per commit; the PR is not held"""
    hub = await world()
    hub.app.answers = ["tôi thấy ổn", RuntimeError(f"hỏng {TOKEN}")]
    await green(hub)
    await follow(hub, 21, 2)
    text = told(hub, "Chưa duyệt chéo được")[0]
    assert "Claude Code (opus): trả lời không đọc được" in text and "Groq (llama): hỏng ***" in text
    assert len(hub.app.asked) == 2 and row(hub)["integ"] == "merged" and "review_running" not in row(hub)["gate"]
    hub = await world()
    hub.app.cards = CARDS[:1]
    await green(hub)
    await follow(hub, 1)
    assert "khoá API" in told(hub, "Chưa duyệt")[0] and row(hub)["integ"] == "merged"
    hub = await world(review=False)
    hub.reviewer._wait = 0.05

    async def slow():
        await asyncio.sleep(5)
    hub.app.answers = [slow]
    await hub.reviewer.start(SID, W, "groq")
    await rest(hub)
    assert told(hub, "quá lâu") and len(hub.app.asked) == 1


@case
async def moves_meanwhile():
    """L3-4 L3-7: a commit during the review makes its answer void; a lost folder asks no model"""
    hub = await world(review=False)

    async def late():
        await edit(hub, "9\n", say="tiếp")
        return answer(BUG)
    hub.app.answers = [late]
    await hub.reviewer.start(SID, W)
    await rest(hub)
    assert "review_open" not in row(hub)["gate"] and not told(hub, "tìm ra")
    hub.desk.detach("brain", SID, W)
    await hub.reviewer.start(SID, W)
    await rest(hub)
    assert len(hub.app.asked) == 1 and told(hub, "không còn trên máy")


@case
async def restart():
    """L3-2: a review cut by a restart leaves no mark and the commit is read again"""
    hub = await world()
    head = row(hub)["head_sha"]
    hub.jobs.patch_review(SID, W, {"review_running": True, "reviewed_sha": head, "la": 1})
    assert "la" not in row(hub)["gate"], "TL2 takes review cells only"
    hub.store.claim(f"review:{W}:{head}")
    hub.reviewer.recover()
    assert "review_running" not in row(hub)["gate"]
    hub.app.answers = [answer()]
    await green(hub)
    assert len(hub.app.asked) == 1


@case
async def before_a_pull():
    """L3-1: no pull request, or merged already: refused with the reason"""
    hub = await world(push=False)
    await refused(hub.reviewer.start(SID, W), "chưa có việc")
    hub.store.begin(SID, W, brain="brain")
    await refused(hub.reviewer.start(SID, W), "chưa có PR")
    hub.store.save(SID, W, pr_number=1, integ="merged")
    await refused(hub.reviewer.start(SID, W), "đã gộp")


@case
def answers():
    """H12 and privacy: text around the data, missing fields, foreign files, limits; the instructions' size and fence"""
    assert parse_findings(answer(BUG), {"gia.js"}) == [BUG] and parse_findings(answer()) == []
    assert parse_findings("không có gì") is None and parse_findings('{"findings": "x"}') is None and parse_findings(json.dumps([BUG])) == [BUG]
    assert parse_findings(answer({**BUG, "scenario": ""}, {**BUG, "file": "khac.js"}, {**BUG, "line": None}), {"gia.js"}) == []
    assert parse_findings(answer({**BUG, "file": "b/gia.js"}), {"gia.js"})[0]["file"] == "gia.js"
    many = parse_findings(answer(*[{**BUG, "problem": "x" * 900}] * 40))
    assert len(many) == FINDINGS == 21 and len(many[0]["problem"]) == 500
    diff = "d" * 60_000
    prompt = build_prompt("giao " * 900, diff)
    assert diff in prompt and len(prompt) - len(diff) <= PROMPT_CHARS + 40 and "was cut" not in prompt
    assert "was cut" in build_prompt("", diff + "d") and build_prompt("", "x")[-20:] != build_prompt("", "x")[-20:]


@case
def settings():
    """XD3: defaults, saved values, a ledger edited by hand"""
    assert repo_settings(None) == {"auto_merge": True, "checks": None, "review": {"on": False, "provider": ""}}
    out = repo_settings({"auto_merge": False, "checks": [], "review": {"on": True, "provider": "groq"}})
    assert out == {"auto_merge": False, "checks": [], "review": {"on": True, "provider": "groq"}}
    odd = repo_settings({"auto_merge": "false", "checks": ["npm test", {"run": "a\nb"}, {"x": 1}, 5], "review": "on"})
    assert odd["auto_merge"] is False and [c["name"] for c in odd["checks"]] == ["npm test", "a"] and not odd["review"]["on"]
    assert repo_settings({"auto_merge": [], "checks": 5, "review": {"on": [], "provider": 7}}) == repo_settings({})


@case
def command_text():
    """H18: a line is a command, a backslash goes on, and any list survives being opened and saved"""
    assert [c["run"] for c in text_to_commands("npm ci\n\nnpm test \\\n  --x\n")] == ["npm ci", "npm test \\\n  --x"]
    items = [{"name": "Kiểm", "run": "cd 'a b' || exit 1\nif x; then\n\n  y\nfi"}, {"name": "t", "run": "pytest \\\n -q"},
             {"name": "u", "run": "echo a\\\\\nb"}, {"name": "v", "run": "npm test"}, {"name": "w", "run": "x\ny"}, {"name": "w2", "run": "x \\\ny"}]
    text = commands_to_text(items)
    assert text.startswith("cd 'a b' || exit 1 \\\nif x; then \\\n \\\n  y \\\nfi\npytest \\\n -q\n")
    assert text_to_commands(text, items) == items and text_to_commands(text.replace("\n", "\r\n") + "\r\n", items) == items
    known = [{"name": "Web", "run": "cd web\nnpm run build"}]
    out = text_to_commands("cd web \\\nnpm run prod \\\n  --x\nnpm test", known)
    assert [c["run"] for c in out] == ["cd web\nnpm run prod \\\n  --x", "npm test"], "the untouched line keeps its line break"


@case
async def saving_checks():
    """D8 H18 and limits: own list, back to what CI says, any number of commands as long as a machine takes, unknown repository"""
    hub = await world(push=False)
    path = hub.desk.entry("brain", W)["path"]
    write(path, "package.json", json.dumps({"scripts": {"test": "x"}}))
    hub.desk.set_setting("brain", W, "checks", None)
    out = hub.panel.checks("brain", W)
    assert not out["custom"] and out["checks"] == out["suggested"] == [{"name": "npm test", "run": "npm test"}]
    out = hub.panel.save_checks("brain", W, "x" * 8191 + "\nb" * 99)
    assert out["custom"] and len(out["checks"]) == 100 and len(out["checks"][0]["name"]) == 80
    for bad in ("x" * 8192,):
        try:
            hub.panel.save_checks("brain", W, bad)
            raise AssertionError
        except HubError:
            pass
    assert hub.panel.save_checks("brain", W, "")["checks"] == [] and hub.panel.save_checks("brain", W, reset=True)["custom"] is False


def job(**more):
    return {"sid": "s", "full_name": "a/b", "exec": "done", "ci": "pending", "integ": "pr_open", "pr_number": 1, "post_merge": "",
            "gate": {}, "merge_block": [], "head_sha": "h", **more}


@case
def icons():
    """H1 L3-10 XD4: every state, the worst one wins, what does not count"""
    none, merged = job(exec="idle", ci="none", integ="no_pr", pr_number=0), job(integ="merged", ci="pending")
    ready, clash = job(integ="ready", ci="green"), job(integ="conflict", ci="green")
    for rows, state, sub in (([job()], "working", "waiting_ci"), ([job(exec="running", integ="no_pr", pr_number=0)], "working", ""),
                             ([job(exec="stuck", integ="no_pr", pr_number=0)], "broken", "stuck"), ([job(ci="red")], "broken", ""),
                             ([job(gate={"ship_failed": {"kind": "auth"}})], "broken", ""), ([ready], "ready", ""), ([job(ci="no_ci")], "ready", ""),
                             ([job(ci="green", merge_block=[{}])], "ready", "waiting_review"),
                             ([job(ci="green", gate={"review_open": [BUG]})], "ready", "waiting_review"),
                             ([merged], "merged", ""), ([merged, none], "merged", ""), ([merged, ready], "ready", ""),
                             ([ready, clash], "broken", ""), ([ready, job()], "working", "waiting_ci")):
        out = icon_of(rows)
        assert (out["state"], out["sub"]) == (state, sub), rows
    assert icon_of([none]) is None and icon_of([]) is None and icon_of([job(), job()])["running"] == 2
    assert icon_of([job(integ="merged", post_merge="red")])["merged_warning"] is True
    assert icon_of([ready], lambda _r: True)["state"] == "working"


@case
async def numbers():
    """H20 TL9: by engine and model, most jobs first"""
    hub = await world(push=False)
    for i in range(3):
        for engine in ("claude", "groq")[:2 if i else 1]:
            hub.store.add_metric({"sid": "s", "full_name": W, "engine": engine, "model": "m"}, i != 1, i, i, 60 * i)
    rows = hub.panel.metrics(W.upper())
    assert rows[0] == {"engine": "claude", "model": "m", "jobs": 3, "first_push_green_pct": 67, "avg_fix_rounds": 1.0,
                       "review_findings": 3, "avg_minutes": 1.0} and rows[1]["jobs"] == 2
    assert hub.panel.metrics("a/b") == [] and len(hub.panel.metrics()) == 2
    for _ in range(510):
        hub.store.add_metric({"sid": "s", "full_name": HAI, "engine": "", "model": ""}, True, 0, 0, 0)
    assert len(hub.store.metrics()) == 500


@case
async def tool():
    """H21 H23 H24 L3-9 example 4 6: one chat only, names, asking back, status, next, cancel, rerun, review, skip"""
    hub = await world(repos=(W, HAI), review=False)
    run = lambda op="status", **kw: hub.tool.run("brain", op, **kw)
    assert "chỉ dùng trong cuộc chat web" in await run()
    hub.app.live = ["khac"]
    assert "chỉ dùng" in await run() and "chỉ dùng" in await run(chat_id="web:" + SID) and "chỉ dùng" in await run(chat_id="telegram:5")
    hub.app.live = [SID]
    text = await run()
    assert W in text and HAI in text and "ci=pending" in text and "/pull/1" in text
    out = await run("next", text="đổi màu")
    number = int("".join(c for c in out if c.isdigit()))
    assert f"{number}: đổi màu" in await run() and "Đã bỏ" in await run("cancel", id=number) and "Không bỏ được" in await run("cancel", id=number)
    assert "không gắn" not in await run("next", text="") and "op phải là" in await run("xoa")
    for op in ("review", "review_skip", "rerun"):
        out = await run(op)
        assert "hỏi lại chủ" in out and W in out and HAI in out
    hub.app.answers = [answer(BUG)]
    assert "Claude Code (opus) đang đọc" in await run("review", repo="WEB")
    assert "đang duyệt chéo" in await run()
    await rest(hub)
    assert "gia.js:1: giá âm" in await run() and "không có PR" in await run("review", repo="la")
    assert "còn đang chạy" in await run("rerun", repo=HAI)
    hub.github.check(W, row(hub)["head_sha"], "success")
    await follow(hub)
    assert "Đã gộp" in await run("review_skip", repo=W)
    text = [line for line in (await run()).split("\n") if line.startswith(W)][0]
    assert "merge=merged" in text and "ci=" not in text
    assert "chưa xanh" in await run("review_skip"), "one open pull request is left: no need to name it"
    hub.store.save(SID, HAI, integ="merged")
    assert "không có PR nào đang mở" in await run("rerun")
    assert TOOL_NAME == "naota_github" and TOOL_MODE == "safe" and len(TOOL_TEXT) <= 1300
    assert set(TOOL_PARAMS["properties"]) == {"op", "repo", "provider", "text", "id", "chat_id"}
    assert hub.tool_spec()[0] == TOOL_NAME


@case
async def web():
    """The contract of every address: answers, fields and the shape of an error"""
    hub = await world(review=False)
    routes = GitHubRoutes(hub)

    async def ask(method, path, **params):
        return await routes.handle(method, path, params, {"source": "session"})
    good = {"brain": "brain", "full_name": W}
    here = f"/github/session/{SID}"
    status, body = await ask("GET", here, brain="brain")
    assert status == 200 and body["ok"] and body["repos"][0]["full_name"] == W and body["icon"]["state"] == "working" and body["queue"] == []
    work = body["work"][0]
    assert set(work) == {"full_name", "branch", "head_sha", "pr_number", "pr_url", "exec", "ci", "integ", "post_merge", "stuck_reason",
                         "fix_rounds", "merge_block", "checks_summary", "gate", "updated_at", "merging", "reviewing", "review_open", "review_on"}
    assert (await ask("GET", "/github/icons", sids=SID + ",khac,"))[1]["icons"] == {SID: body["icon"]}
    out = (await ask("GET", "/github/status"))[1]
    assert out["connected"] and out["source"] == "app" and out["install_url"].endswith("/apps/naota/installations/new")
    assert (await ask("GET", "/github/repos", q="web", brain="brain"))[1]["items"][0]["full_name"] == W
    assert (await ask("GET", "/github/branches", full_name=W))[1]["default"] == "main"
    local = (await ask("GET", "/github/local", brain="brain"))[1]["items"][0]
    assert set(local) == {"full_name", "path", "exists", "default_branch", "chats", "auto_merge", "review", "fetched_at"} and local["chats"] == 1
    assert (await ask("GET", "/github/local/checks", **good))[1]["custom"] is True
    assert (await ask("POST", "/github/local/checks", **good, commands="a\nb"))[1]["checks"][1] == {"name": "b", "run": "b"}
    assert (await ask("POST", "/github/local/automerge", **good, on="0"))[1] == {"ok": True, "full_name": W, "auto_merge": False}
    out = (await ask("POST", "/github/local/review", **good, on="1", provider="groq"))[1]
    assert out == {"ok": True, "full_name": W, "review": {"on": True, "provider": "groq"}}
    assert (await ask("GET", "/github/reviewers"))[1]["items"] and (await ask("GET", "/github/local/metrics", full_name=W))[1]["rows"] == []
    out = (await ask("POST", here + "/next", text="kế"))[1]
    assert out["queue"] == [{"id": out["id"], "text": "kế"}]
    assert (await ask("POST", here + "/next", cancel=str(out["id"])))[1] == {"ok": True, "cancelled": True, "queue": []}
    assert (await ask("POST", here + "/next", cancel=str(out["id"])))[0] == 400
    for tail in ("/merge", "/push", "/review/fix", "/review/skip"):
        status, body = await ask("POST", here + tail, **good)
        assert (status, body["ok"]) == ((200, True) if tail == "/push" else (400, False)) and (body.get("row") or body["error"]), tail
    hub.app.answers = [answer()]
    assert (await ask("POST", here + "/review", **good, provider="groq"))[1] == {"ok": True, "started": True, "reviewer": "Groq (llama)"}
    await rest(hub)
    assert (await ask("POST", here + "/base", **good, branch="khong"))[0] == 400
    write(hub.desk.session_repos(SID, "brain")[0]["worktree"], "x", "x")
    status, body = await ask("POST", here + "/detach", **good)
    assert status == 400 and (body["code"], body["risk"], body["count"], body["full_name"]) == ("work_at_risk", "dirty", 1, W)
    assert (await ask("POST", here + "/repos", brain="brain", repos=""))[0] == 400
    assert (await ask("POST", here + "/detach", **good, force="1"))[1] == {"ok": True, "detached": True}
    assert (await ask("POST", here + "/repos", brain="brain", add=W))[1]["repos"][0]["full_name"] == W
    assert (await ask("POST", here + "/repos", brain="brain", repos=W))[1]["repos"][0]["worktree"]
    hub.store.save(SID, W, integ="merged", exec="done")
    out = await ask("POST", "/github/local/remove", **good)
    if out[0] == 400:
        assert "naota/" in out[1]["error"], out
    else:
        assert out[1] == {"ok": True, "removed": W, "github_untouched": True}
    assert (await ask("GET", "/github/la"))[0] == 404 and (await ask("GET", here + "/repos"))[0] == 404
    for path in ("start", "poll", "cancel"):
        assert (await ask("POST", "/github/oauth/" + path))[0] in (200, 400)
    assert (await ask("POST", "/github/connect", token="sai"))[0] == 400
    assert (await ask("POST", "/github/disconnect"))[1]["connected"] is False
    assert ("GET", "/github/icons") in ROUTES and len(set(ROUTES)) == 27


@case
def no_language_branch():
    """The code never looks at a language code, uses no long dash, and every module loads alone without side effects"""
    import os
    import re
    import subprocess
    import sys
    server = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "server")
    doors = ("github_app.py", "github_repos.py", "github_work.py", "github_gate.py")     # these reach into the app
    names = [n for n in os.listdir(server) if n.startswith("github_") and n.endswith(".py") and n not in doors]
    for name in names:
        text = open(os.path.join(server, name), encoding="utf-8").read()
        assert "\u2014" not in text and "\u2013" not in text, name
        assert not re.search(r"""==\s*["'](vi|en)["']|dataclass|from \.""", text), name
    folder = small_repo({"x": "x"})
    for name in names:
        done = subprocess.run([sys.executable, "-B", "-c", f"import {name[:-3]}"], cwd=folder, env={**os.environ, "PYTHONPATH": server})
        assert done.returncode == 0, name
    assert git(folder, "status", "--porcelain") == "" and fresh


finish()
