"""The job runner (viec-github.md) on real git and a pretend GitHub."""
import asyncio
import json
import os
import sqlite3
import sys
import time

from github_fakes import TOKEN, case, finish, fresh, git, make_hub, pick, read, write
from github_common import HubError
from github_ci import gather, machine_broke, verdict
from github_ship import RETRY_AFTER
from github_words import SLUG_CHARS, add_lesson, clean_task, fixed_lesson, push_failure, read_lessons, slug_of, title_of
from github_work_store import WorkStore

W, HAI, SID = "ancoffee/web", "ancoffee/hai", "chataaaa1"
PY = f'"{sys.executable}"'
# the repository's own check: red while gia.js holds the word HONG
CHECK = f"{PY} -c \"t=open('gia.js').read();print('Error: gia sai');raise SystemExit(int('HONG' in t))\""


def world(checks=True, repos=(W,), attach=(SID,), **more):
    hub = make_hub(**more)
    for name in repos:
        hub.github.add_repo(name, {"gia.js": "1\n", "README.md": "x\n"})
        for sid in attach:
            hub.desk.add("brain", sid, name)
        hub.desk.set_setting("brain", name, "checks", [{"run": CHECK}] if checks else [])
    return hub


def tree(hub, name=W, sid=SID):
    return next(r for r in hub.desk.session_repos(sid, "brain") if r["full_name"] == name)


def row(hub, name=W, sid=SID):
    return hub.store.row(sid, name)


async def turn(hub, text="Đổi giá", files=None, name=W, sid=SID):
    for path, body in (files or {}).items():
        write(tree(hub, name, sid)["worktree"], path, body)
    await hub.jobs.turn_saved(sid, "brain", text)
    await hub.jobs.settle()


async def follow(hub, seconds=21, times=1):
    for _ in range(times):
        hub.clock.now += seconds
        await hub.jobs.tick()
        await hub.jobs.settle()


async def shipped(hub, files=None, name=W, **kw):
    """A job pushed and waiting for CI; returns its commit."""
    await turn(hub, files=files or {"gia.js": "2\n"}, name=name, **kw)
    out = row(hub, name)
    assert out["ci"] == "pending", (out["stuck_reason"], hub.app.told)
    return out["head_sha"]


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
async def whole_way():
    """Example 1, H1 H2 H4 H5 H11 H22 H23 H30 H33 H34: words, check, push, draft PR, green, merge, a clean new branch"""
    hub = world()
    await hub.jobs.turn_saved("khac", "brain", "x")
    await turn(hub, "chỉ hỏi thôi")
    assert not row(hub) and not hub.app.told and not [c for c in hub.github.calls if "/pulls" in c[1]]
    await turn(hub, "[Ngữ cảnh: file\n[đang] mở]\n\U0001F4CE anh.png\nThêm nút gọi điện\nở trang đầu", {"gia.js": "2\n"})
    now, pull = row(hub), hub.github.pulls[1]
    assert now["branch"] == "naota/them-nut-goi-dien-chataa" == tree(hub)["branch"] and now["title"] == "Thêm nút gọi điện"
    assert pull["draft"] and pull["title"] == "Thêm nút gọi điện" and pull["base"]["ref"] == "main"
    for part in ("ở trang đầu", "passed", "claude", "opus"):
        assert part in pull["body"], part
    assert (now["exec"], now["ci"], now["integ"], now["pr_number"]) == ("done", "pending", "pr_open", 1)
    who = git(tree(hub)["worktree"], "log", "-1", "--format=%an %ae %cn")
    assert who == "ancoffee 77+ancoffee@users.noreply.github.com ancoffee"
    assert "GIT_AUTHOR_NAME" not in os.environ and TOKEN not in repr(dict(os.environ))
    hub.github.check(W, now["head_sha"], None, status="in_progress")
    await follow(hub)
    assert row(hub)["ci"] == "running"
    hub.github.checks.clear()
    hub.github.check(W, now["head_sha"], "success")
    await follow(hub)
    now = row(hub)
    assert now["integ"] == "merged" and now["post_merge"] == "pending" and now["merged_sha"] == hub.github.sha(W, "main")
    assert hub.github.show(W, "main", "gia.js") == "2" and len(hub.app.told) == 2, hub.app.told
    new = tree(hub)
    assert new["branch"] == "naota/chataaaa" and git(new["worktree"], "rev-parse", "HEAD") == now["merged_sha"]
    assert "naota/them-nut" not in git(new["clone"], "branch", "--list")
    metric = hub.store.metrics(W)[0]
    assert (metric["engine"], metric["model"], metric["first_push_green"], metric["fix_rounds"], metric["outcome"]) == (
        "claude", "opus", 1, 0, "merged") and metric["seconds"] == 42
    hub.github.check(W, now["merged_sha"], "success")
    await follow(hub, 30, 3)
    assert row(hub)["post_merge"] == "green" and len(hub.app.told) == 2
    await turn(hub, "Thêm nút gọi điện", {"gia.js": "3\n"})
    now = row(hub)
    assert now["branch"] == "naota/them-nut-goi-dien-chataa-2" and now["pr_number"] == 2, "H6: a new job, a new name"
    assert "review_open" not in now["gate"] and now["fix_rounds"] == 0


@case
async def big_files():
    """L2-A4: GitHub wants the big files first; without Git LFS here nothing is run and the reason says to install it"""
    hub = world(checks=False)
    log = os.path.join(hub.state, "ran").replace("\\", "/")
    git(tree(hub)["worktree"], "config", "alias.lfs", f"!env >> \"{log}\"; true")
    hook = write(hub.github.repos[W]["_bare"], "hooks/pre-receive",
                 "#!/bin/sh\necho 'GH008: Your push referenced at least 1 unknown Git LFS object' >&2\nexit 1\n")
    os.chmod(hook, 0o755)
    real = hub.git._go
    hub.git._go = lambda folder, args, *more, **kw: real(folder, args if "list-cmds" not in args[0] else ["version"], *more, **kw)
    await turn(hub, files={"gia.js": "2\n"})
    now = row(hub)
    assert now["exec"] == "stuck" and "cài Git LFS" in now["stuck_reason"] and told(hub, "git-lfs.com"), now["stuck_reason"]
    assert not os.path.exists(log) and now["gate"]["ship_failed"]["next_at"], "tried again later by itself"


@case
async def local_red():
    """H2 H3 L3-4 H32: red here means no commit, one fix turn, unchanged code is not checked twice, then a lesson"""
    hub = world()
    before = git(tree(hub)["worktree"], "rev-parse", "HEAD")
    await turn(hub, "Đổi giá", {"gia.js": "HONG\n"})
    assert git(tree(hub)["worktree"], "rev-parse", "HEAD") == before and not hub.github.pulls
    text = hub.app.turns[0]
    assert text.startswith("[Naota GitHub]") and "gia sai" in text and "1/3" in text and row(hub)["exec"] == "running"
    seen, real = [], hub.checker.check
    hub.jobs.checker = type("C", (), {"check": lambda _s, *a: seen.append(a) or real(*a), "summary": hub.checker.summary})()
    await turn(hub, "sao rồi?")
    assert not seen and row(hub)["exec"] == "running"
    await turn(hub, text)
    assert row(hub)["exec"] == "stuck" and "không đổi gì" in row(hub)["stuck_reason"] and len(hub.app.turns) == 1
    await turn(hub, "sửa tiếp đi", {"gia.js": "5\n"})
    assert row(hub)["title"] == "Đổi giá" and row(hub)["ci"] == "pending"
    lessons = hub.jobs.lessons(hub.app.brains["brain"], W)
    assert len(lessons) == 1 and "gia sai" in lessons[0] and "gia.js" in lessons[0]
    assert os.path.exists(os.path.join(hub.app.brains["brain"], "Naota", "learned", "repos", "ancoffee__web.md"))


@case
async def secret_blocks():
    """H3 and privacy: a key means no commit, and its value reaches neither chat, turn nor lesson"""
    hub, key = world(), "sk-" + "a1B2" * 8
    await turn(hub, files={"k.py": f"K='{key}'\n"})
    assert not hub.github.pulls and len(hub.app.turns) == 1 and "k.py:1" in hub.app.turns[0]
    assert key not in repr(hub.app.turns) + repr(hub.app.told) + repr(row(hub))
    assert not hub.jobs.lessons("brain", W)


@case
async def commit_hook():
    """Privacy: commit hooks run as usual, without token or secrets; a refusing hook is a fix turn"""
    hub = world(checks=False)
    log = os.path.join(fresh("log"), "e").replace("\\", "/")
    hook = write(tree(hub)["clone"], ".git/hooks/pre-commit", f"#!/bin/sh\nenv > \"{log}\"\necho hook noi khong\nexit 1\n")
    os.chmod(hook, 0o755)
    os.environ["A_SECRET"] = "1"
    await turn(hub, files={"gia.js": "2\n"})
    env = read("", log)
    assert TOKEN not in env and "A_SECRET" not in env and "hook noi khong" in hub.app.turns[0] and not hub.github.pulls


@case
async def branch_names():
    """H6 H7 L3-7 L3-13: taken names are passed over, foreign branches stay, two engines keep their own names"""
    hub = world(attach=(SID, "chatbbbb2"))
    other = hub.github.commit(W, {"x": "x"}, branch="naota/doi-gia-chataa")
    git(tree(hub)["clone"], "branch", "naota/doi-gia-chataa-2")
    hub.store.begin(SID, W, brain="brain", branch="naota/doi-gia-chataa", title="Đổi giá", exec="stuck")
    await shipped(hub)
    assert row(hub)["branch"] == "naota/doi-gia-chataa-3" and hub.github.sha(W, "naota/doi-gia-chataa") == other
    hub.app.chat = {"engine": "groq", "model": "llama"}
    await turn(hub, files={"gia.js": "9\n"}, sid="chatbbbb2")
    assert "groq" in hub.github.pulls[2]["body"] and "groq" not in hub.github.pulls[1]["body"]
    await turn(hub, "Đổi tiếp tên khác", {"README.md": "y\n"})
    assert row(hub)["branch"] == "naota/doi-gia-chataa-3" and len(hub.github.pulls) == 2 and row(hub)["title"] == "Đổi giá"


@case
async def push_fails():
    """H9 H10 L3-5 L3-6 TL12 example 3: said once, retried on schedule, by hand, and when GitHub is connected again"""
    hub = world()
    hub.github.token = "expired"
    await turn(hub, files={"gia.js": "2\n"})
    now, head = row(hub), git(tree(hub)["worktree"], "rev-parse", "HEAD")
    debt = now["gate"]["ship_failed"]
    assert now["exec"] == "stuck" and debt["kind"] == "auth" and debt["task"] == "Đổi giá" and "Kết nối" in now["stuck_reason"]
    assert 0 < debt["next_at"] - hub.clock.now <= 120 and len(hub.app.told) == 1
    checks = []
    hub.checker.check = lambda *a: checks.append(a)
    await follow(hub, 61)
    assert row(hub)["gate"]["ship_failed"]["tries"] == 2 and len(hub.app.told) == 1
    await refused(hub.jobs.push_now(SID, W), "Kết nối")
    hub.github.token = TOKEN
    hub.jobs.connected()
    await follow(hub, 0)
    now = row(hub)
    assert "ship_failed" not in now["gate"] and now["head_sha"] == head and now["title"] == "Đổi giá" and not checks
    assert len(told(hub, "Đã đẩy nhánh")) == 1 and hub.github.sha(W, now["branch"]) == head
    await refused(hub.jobs.push_now("la", W), "chưa có việc GitHub")
    async with hub.jobs._lock(SID, W):
        await refused(hub.jobs.push_now(SID, W), "Đang đẩy")
    hub.desk.detach("brain", SID, W)
    await refused(hub.jobs.push_now(SID, W), "không còn gắn")


@case
def retry_schedule():
    """Imposed: first retry within 2 minutes, never more than 32 apart, for at least 13 hours"""
    assert RETRY_AFTER[0] <= 120 and max(RETRY_AFTER) <= 32 * 60 and sum(RETRY_AFTER) >= 13 * 3600


@case
async def push_fails_otherwise():
    """H7 H9 L3-5 B24: no write access, foreign commits, the guard's own words, the network; red again clears the debt"""
    hub = world()
    hub.github.blocked_push = "403"
    await turn(hub, files={"gia.js": "2\n"})
    assert row(hub)["gate"]["ship_failed"]["kind"] == "perm" and "quyền ghi" in row(hub)["stuck_reason"]
    hub.github.blocked_push = ""
    await turn(hub, "đẩy lên đi")
    now = row(hub)
    assert now["ci"] == "pending" and now["title"] == "Đổi giá"
    theirs = hub.github.commit(W, {"khac.txt": "x"}, branch=now["branch"])
    await turn(hub, "tiếp", {"gia.js": "3\n"})
    assert row(hub)["gate"]["ship_failed"]["kind"] == "diverged" and hub.github.sha(W, now["branch"]) == theirs
    git(tree(hub)["worktree"], "config", "http.proxy", "http://127.0.0.1:1")
    await turn(hub, "tiếp", {"gia.js": "4\n"})
    assert "http.proxy" in row(hub)["stuck_reason"] and told(hub, "http.proxy")
    git(tree(hub)["worktree"], "config", "--unset-all", "http.proxy")
    await turn(hub, "tiếp", {"gia.js": "HONG\n"})
    assert "ship_failed" not in row(hub)["gate"]
    for text, kind in (("fatal: Authentication failed for", "auth"), ("could not read Username for", "auth"),
                       (" ! [rejected] a -> a (fetch first)", "diverged"), ("Could not resolve host: github.com", "other"),
                       ("The requested URL returned error: 403", "perm")):
        assert push_failure(text) == kind, text


@case
async def two_repos():
    """H8 example 8: one stuck repository does not hold the other; the next job waits for both"""
    hub = world(repos=(W, HAI))
    write(tree(hub)["worktree"], "gia.js", "HONG\n")
    await turn(hub, files={"gia.js": "2\n"}, name=HAI)
    assert row(hub)["exec"] == "running" and row(hub, HAI)["ci"] == "pending"
    hub.jobs.queue_add(SID, "đổi màu")
    hub.github.check(HAI, row(hub, HAI)["head_sha"], "success")
    await follow(hub)
    assert row(hub, HAI)["integ"] == "merged"
    await follow(hub, 200)
    assert row(hub, HAI)["post_merge"] == "" and hub.jobs.queue_list(SID)


@case
def verdicts():
    """H12 H13: the answers for one commit, both kinds of checks, repeats, required ones"""
    def run(name, end, number=1, status="completed", **more):
        return {"id": number, "name": name, "status": status, "conclusion": end, **more}
    of = lambda runs, states=(), need=None: verdict(gather(runs, list(states)), need)
    assert of([]) == "pending" and of([run("a", "success")]) == "green"
    assert of([run("a", "skipped"), run("b", "neutral")]) == "no_ci" and of([run("a", "skipped"), run("b", "success")]) == "green"
    for end in ("failure", "timed_out", "startup_failure", "action_required"):
        assert of([run("a", end), run("b", "success")]) == "red"
    assert of([run("a", "cancelled"), run("b", "success")]) == "cancelled" and of([run("a", "failure"), run("b", None, 2, "queued")]) == "running"
    assert of([run("a", "failure", 1), run("a", "success", 2)]) == "green", "the last one counts"
    states = [{"context": "s", "state": "success"}, {"context": "s", "state": "failure"}]
    assert of([], states) == "green" and of([], [{"context": "s", "state": "pending"}]) == "running"
    assert of([run("a", "success")], [{"context": "s", "state": "error"}]) == "red"
    assert of([run("a", "success"), run("b", "failure")], need=["a"]) == "green" and of([run("a", "success")], need=["z"]) == "pending"
    assert machine_broke("x\n##[error]No space left on device") and not machine_broke("AssertionError")


@case
async def ci_red():
    """Example 2, H16 H18 H19 H32: a fix turn with the masked log, new commit, lesson; three rounds, then stuck for good"""
    hub = world(checks=False)
    head = await shipped(hub)
    hub.github.check(W, head, "failure", log="dài " * 9000 + f"\nError: giá sai {TOKEN} sk-{'a' * 20}\n")
    await follow(hub)
    text = hub.app.turns[0]
    assert "Error: giá sai *** [key]" in text and TOKEN not in text and "1/3" in text and 6000 < len(text) < 8500
    assert row(hub)["exec"] == "running" and len(told(hub, "CI đỏ")) == 1
    await follow(hub, 21, 3)
    assert len(hub.app.turns) == 1
    for number in (2, 3):
        await turn(hub, hub.app.turns[-1], {"gia.js": f"{number + 1}\n"})
        assert row(hub)["fix_rounds"] == number - 1
        hub.github.check(W, row(hub)["head_sha"], "failure", log="Error: vẫn sai")
        await follow(hub)
        assert f"{number}/3" in hub.app.turns[-1]
    await turn(hub, hub.app.turns[-1], {"gia.js": "8\n"})
    head = row(hub)["head_sha"]
    hub.github.check(W, head, "failure", log="Error: vẫn sai")
    await follow(hub)
    assert row(hub)["exec"] == "stuck" and len(hub.app.turns) == 3 and told(hub, "3 vòng")
    hub.github.checks[(W, head)].clear()
    hub.github.check(W, head, "success")
    await follow(hub, 21, 2)
    now = row(hub)
    assert now["ci"] == "green" and now["exec"] == "stuck" and now["integ"] == "pr_open", "H19: no way out by itself"
    await turn(hub, "Thử cách khác", {"gia.js": "9\n"})
    assert row(hub)["fix_rounds"] == 0
    hub.github.check(W, row(hub)["head_sha"], "success")
    await follow(hub)
    metric = hub.store.metrics(W)[0]
    assert row(hub)["integ"] == "merged" and metric["fix_rounds"] == 3 and metric["first_push_green"] == 0, "H33: the whole job"
    assert any("vẫn sai" in line for line in hub.jobs.lessons("brain", W))


@case
async def ci_machine_broke():
    """H16 H17: a broken machine or a job that never ran is repeated once, then it counts; no right to read logs is no reason"""
    hub = world(checks=False)
    head = await shipped(hub)
    first = hub.github.check(W, head, "failure", log="##[error]No space left on device")
    await follow(hub)
    assert hub.github.reruns == [first] and not hub.app.turns and row(hub)["rerun_used"] == 1
    await follow(hub)
    assert row(hub)["ci"] == "running" and not hub.app.turns, "the old red result does not count any more"
    hub.github.check(W, head, "failure")
    await follow(hub)
    assert len(hub.github.reruns) == 1 and "không hề chạy" in hub.app.turns[0]
    hub = world(checks=False)
    hub.github.check(W, await shipped(hub), "failure", log="x")
    hub.github.fail["GET /logs$"] = 403
    await follow(hub)
    assert not hub.github.reruns and "thiếu quyền Actions" in hub.app.turns[0]


@case
async def base_red():
    """H16: the base branch fails the same checks: said, stopped, nothing spread"""
    hub = world(checks=False)
    hub.github.check(W, await shipped(hub), "failure", log="Error")
    hub.github.check(W, hub.github.sha(W, "main"), "failure")
    await follow(hub, 21, 2)
    assert not hub.app.turns and row(hub)["exec"] == "stuck" and len(told(hub, "nhánh gốc main cũng đỏ")) == 1


@case
async def no_ci():
    """H14 H24 H28: three minutes without a check; never merged by itself, the draft stays, a person merges"""
    hub = world()
    await shipped(hub)
    await follow(hub, 170)
    assert row(hub)["ci"] == "pending"
    await follow(hub, 21, 3)
    now = row(hub)
    assert now["ci"] == "no_ci" and now["integ"] == "pr_open" and hub.github.pulls[1]["draft"] and len(told(hub, "không có CI")) == 1
    out = await hub.jobs.merge_now(SID, W)
    assert out["integ"] == "merged" and hub.github.pulls[1]["merged"]
    await refused(hub.jobs.merge_now(SID, W), "đã gộp")


@case
async def slow_and_silent():
    """H12 H14 H15: a required check that never shows is not green; over 60 minutes is said; GitHub silent changes nothing"""
    hub = world()
    hub.github.required[W] = ["test", "lint"]
    head = await shipped(hub)
    hub.github.check(W, head, "success")
    await follow(hub, 21, 2)
    assert row(hub)["ci"] == "pending"
    hub.github.fail["GET /pulls/1$"] = 0
    before = row(hub)
    await follow(hub, 101)
    assert row(hub) == before
    hub.github.fail.clear()
    await follow(hub, 3600, 2)
    assert row(hub)["exec"] == "stuck" and len(told(hub, "60 phút")) == 1
    hub.github.check(W, head, "success", "lint")
    await follow(hub, 111)
    assert row(hub)["integ"] == "merged"
    job = {"pushed_at": 1000, "gate": {}, "ci": "pending", "post_merge": ""}
    assert hub.jobs._pace(job, 1599) + 3 <= 30 and hub.jobs._pace(job, 5000) + 3 <= 120


@case
async def held_back():
    """H23 example 5: switched off, a changed CI file, an approval still wanted: said once, with the reason"""
    hub = world(checks=False)
    head = await shipped(hub, {".github/workflows/ci.yml": "on: push\n"})
    hub.github.check(W, head, "success")
    await follow(hub, 21, 3)
    now = row(hub)
    assert now["integ"] == "ready" and now["merge_block"][0]["path"] == ".github/workflows/ci.yml"
    assert len(told(hub, "chưa tự gộp vì có thay đổi cần người xem: .github")) == 1 and not hub.github.pulls[1]["draft"]
    hub = world(checks=False)
    hub.desk.set_setting("brain", W, "auto_merge", False)
    hub.github.check(W, await shipped(hub), "success")
    await follow(hub)
    assert told(hub, "tự gộp đang tắt") and row(hub)["integ"] == "ready"
    hub.panel.save_auto_merge(hub.app.brains["brain"], W, True)
    await follow(hub, 1)
    assert row(hub)["integ"] == "merged", "L3-15 and the switch acts at once"
    hub = world(checks=False)
    hub.github.check(W, await shipped(hub), "success")
    hub.github.pulls[1]["_state"] = "blocked"
    await follow(hub)
    assert told(hub, "người duyệt") and row(hub)["integ"] == "ready"


@case
async def merge_ways():
    """H25: the ledger's order, the next way when one is refused, GitHub's words when none works, no blind repeat"""
    hub = world(checks=False)
    hub.github.methods_refused = {"squash": "Squash merges are not allowed on this repository."}
    hub.github.check(W, await shipped(hub), "success")
    await follow(hub)
    ways = [json.loads(c[3])["merge_method"] for c in hub.github.calls if c[1].endswith("/merge")]
    assert ways == ["squash", "merge"] and row(hub)["integ"] == "merged"
    hub = world(checks=False)
    hub.github.fail["PUT /merge$"] = (403, {"message": "Luật của kho chặn"})
    hub.github.check(W, await shipped(hub), "success")
    await follow(hub, 21, 3)
    assert row(hub)["integ"] == "merge_failed" and "Luật của kho chặn" in row(hub)["stuck_reason"] and len(told(hub, "Luật của kho")) == 1
    assert sum(c[1].endswith("/merge") for c in hub.github.calls) == 1
    await refused(hub.jobs.merge_now(SID, W), "Luật")
    hub.github.fail.clear()
    assert (await hub.jobs.merge_now(SID, W))["integ"] == "merged", "H28: pressing again is a new decision"


@case
async def human_merge():
    """H25 H28 TL6 example 6: not before green, goes on when the caller leaves, a second press joins the first"""
    hub = world(checks=False)
    head = await shipped(hub)
    await refused(hub.jobs.merge_now(SID, W), "chưa xanh")
    hub.desk.set_setting("brain", W, "auto_merge", False)
    hub.github.check(W, head, "success")
    await follow(hub)
    real = hub.api.merge
    hub.api.merge = lambda *a: time.sleep(0.4) or real(*a)
    call = asyncio.create_task(hub.jobs.merge_now(SID, W))
    await asyncio.sleep(0.1)
    assert hub.jobs.is_merging(SID, W)
    call.cancel()
    await hub.jobs.merge_now(SID, W)
    assert row(hub)["integ"] == "merged" and sum(c[1].endswith("/merge") for c in hub.github.calls) == 1
    assert not hub.jobs.is_merging(SID, W)


@case
async def foreign_commit():
    """H11 H25: someone else's commit starts CI over; a head that moves during the merge goes back to waiting"""
    hub = world(checks=False)
    hub.github.check(W, await shipped(hub), "success")
    new = hub.github.commit(W, {"khac.txt": "x"}, branch=row(hub)["branch"])
    await follow(hub)
    now = row(hub)
    assert now["head_sha"] == new and now["ci"] == "pending" and read(tree(hub)["worktree"], "khac.txt") == "x"
    hub.github.check(W, new, "success")
    hub.github.fail["PUT /merge$"] = (409, {"message": "Head branch was modified"})
    await follow(hub)
    assert row(hub)["ci"] == "pending" and row(hub)["integ"] == "pr_open" and not told(hub, "Chưa gộp")


@case
async def behind():
    """H26 L3-8: GitHub updates the branch, the worktree has that commit before the AI goes on, also when it was busy"""
    hub = world(checks=False)
    head = await shipped(hub)
    hub.github.commit(W, {"main.txt": "m\n"})
    hub.github.behind.add(1)
    hub.github.check(W, head, "success")
    await follow(hub)
    assert told(hub, "cập nhật nhánh") and row(hub)["ci"] == "pending"
    write(tree(hub)["worktree"], "gia.js", "dở\n")
    await follow(hub)
    assert row(hub)["head_sha"] != head and not os.path.exists(os.path.join(tree(hub)["worktree"], "main.txt"))
    await turn(hub, "tiếp")
    now = row(hub)
    assert "ship_failed" not in now["gate"] and read(tree(hub)["worktree"], "main.txt") == "m\n"
    assert hub.github.sha(W, now["branch"]) == now["head_sha"] and hub.github.show(W, now["branch"], "gia.js") == "dở"
    hub.github.check(W, now["head_sha"], "success")
    await follow(hub)
    assert row(hub)["integ"] == "merged" and tree(hub)["branch"] == "naota/chataaaa"


@case
async def conflict():
    """H27: everything for the merge is fetched, one turn, no network needed; when the fetch fails it waits and says so"""
    hub = world(checks=False)
    await shipped(hub)
    hub.github.commit(W, {"gia.js": "main\n", "moi.txt": "m\n"})
    git(tree(hub)["clone"], "config", "http.proxy", "x")
    await follow(hub)
    assert not hub.app.turns and row(hub)["integ"] == "conflict" and told(hub, "http.proxy")
    git(tree(hub)["clone"], "config", "--unset-all", "http.proxy")
    await follow(hub, 21, 2)
    assert len(hub.app.turns) == 1 and "git merge origin/main" in hub.app.turns[0] and row(hub)["exec"] == "running"
    hub.github.server.seen.clear()
    place = tree(hub)["worktree"]
    git(place, "merge", "origin/main", check=False)
    assert not hub.github.server.seen and read(place, "moi.txt") == "m\n"
    await turn(hub, hub.app.turns[0])
    assert "xung đột" in hub.app.turns[1] and row(hub)["ci"] == "pending", "conflict marks are never committed"
    write(place, "gia.js", "cả hai\n")
    git(place, "add", "gia.js")
    await turn(hub, hub.app.turns[1])
    now = row(hub)
    assert len(git(place, "log", "-1", "--format=%P").split()) == 2
    hub.github.check(W, now["head_sha"], "success")
    await follow(hub)
    assert row(hub)["integ"] == "merged" and hub.github.show(W, "main", "gia.js") == "cả hai"


@case
async def done_on_github():
    """H29 L3-11 L3-12: merged or closed on the web is noticed; the next push after a close opens a new pull request"""
    hub = world(checks=False)
    await shipped(hub)
    hub.github._pull_json(hub.github.pulls[1])
    hub.github._merge(hub.github.pulls[1])
    await follow(hub)
    assert row(hub)["integ"] == "merged" and hub.jobs.users_of("brain", W) == [] and told(hub, "Đã gộp")
    hub = world(checks=False)
    await shipped(hub)
    assert hub.jobs.users_of(hub.app.brains["brain"], W.upper()) == ["Đổi giá"]
    hub.github.pulls[1]["state"] = "closed"
    await follow(hub)
    assert row(hub)["exec"] == "stuck" and row(hub)["integ"] == "no_pr" and told(hub, "bị đóng")
    await turn(hub, "ok")
    assert len(hub.github.pulls) == 1
    await turn(hub, "làm tiếp", {"gia.js": "7\n"})
    assert row(hub)["pr_number"] == 2 and row(hub)["exec"] == "done"


@case
async def rerun():
    """H21: failed jobs run again, new messages and turns; nothing red, still running, merged, no right: refused"""
    hub = world(checks=False)
    head = await shipped(hub)
    await refused(hub.jobs.rerun_now(SID, W), "còn đang chạy")
    job = hub.github.check(W, head, "cancelled")
    await follow(hub, 21, 2)
    assert row(hub)["exec"] == "stuck" and len(told(hub, "bị huỷ")) == 1 and row(hub)["ci"] == "cancelled"
    hub.github.fail["POST /rerun$"] = 403
    await refused(hub.jobs.rerun_now(SID, W), "Actions")
    hub.github.fail.clear()
    out, names = await hub.jobs.rerun_now(SID, W)
    assert names == ["test"] and hub.github.reruns == [job] and out["ci"] == "pending" and out["exec"] == "done"
    hub.github.check(W, head, "failure", log="Error: thật")
    await follow(hub)
    assert len(hub.app.turns) == 1 and hub.store.step(f"fix:{SID}:{W}:ci:{head}:rerun1") == "ok"
    hub.github.check(W, head, "success")
    await follow(hub)
    assert row(hub)["integ"] == "merged"
    await refused(hub.jobs.rerun_now(SID, W), "đã gộp")


@case
async def next_job():
    """H31 example 7: starts once, after the merge and a base that is not red; cancel; red base stops it"""
    hub = world(checks=False)
    head = await shipped(hub)
    one, two = hub.jobs.queue_add(SID, "đổi màu nút sang vàng"), hub.jobs.queue_add(SID, "việc hai")
    assert hub.jobs.queue_cancel(SID, two) and not hub.jobs.queue_cancel(SID, two) and not hub.jobs.queue_cancel("khac", one)
    hub.github.check(W, head, "success")
    await follow(hub)
    assert not hub.app.turns
    hub.github.check(W, row(hub)["merged_sha"], "success")
    await follow(hub, 21, 3)
    assert len(hub.app.turns) == 1 and "đổi màu nút sang vàng" in hub.app.turns[0] and not hub.jobs.queue_cancel(SID, one)
    await turn(hub, hub.app.turns[0], {"gia.js": "vàng\n"})
    assert row(hub)["title"] == "đổi màu nút sang vàng" and row(hub)["pr_number"] == 2
    hub.jobs.queue_add(SID, "ba")
    hub.github.check(W, row(hub)["head_sha"], "success")
    await follow(hub)
    hub.github.check(W, row(hub)["merged_sha"], "failure")
    await follow(hub, 21, 3)
    assert row(hub)["post_merge"] == "red" and row(hub)["integ"] == "merged" and len(hub.app.turns) == 1 and len(told(hub, "sau khi gộp")) == 1
    for sid, text in ((SID, " "), ("khac", "x")):
        try:
            hub.jobs.queue_add(sid, text)
            raise AssertionError
        except ValueError as exc:
            assert str(exc)


@case
async def no_turn():
    """H20: a turn that cannot be opened is said with the details, and costs no round"""
    hub = world()
    hub.app.can_open = False
    await turn(hub, files={"gia.js": "HONG\n"})
    assert row(hub)["exec"] == "stuck" and row(hub)["fix_rounds"] == 0 and "gia sai" in told(hub, "Nhắn một câu")[0]
    hub.store.save(SID, W, integ="merged", exec="done", gate={"merged_at": hub.clock.now + 9})
    hub.jobs.queue_add(SID, "kế")
    await hub.jobs.maybe_next(SID)
    assert told(hub, "Nhắn lại câu này") and not hub.jobs.queue_list(SID)


@case
async def group():
    """L3-1: a system line and an inbox copy, a fix as a group job with its key, an archived group opens nothing"""
    hub = world()
    hub.app.group = {"id": "g1", "active": True}
    await turn(hub, files={"gia.js": "HONG\n"})
    assert not hub.app.told and hub.app.lines and hub.app.inboxed[0][1] is False
    assert hub.app.turns[0][0].startswith(f"fix:{SID}:{W}:gate:")
    hub = world()
    hub.app.group = {"id": "g1", "active": False}
    await turn(hub, files={"gia.js": "HONG\n"})
    assert not hub.app.turns and row(hub)["exec"] == "stuck"


@case
async def turn_during_push():
    """L3-3: a turn that ends while a push is being repeated is looked at right after"""
    hub = world(checks=False)
    hub.github.blocked_push = "500"
    await turn(hub, files={"gia.js": "2\n"})
    hub.github.blocked_push = ""
    real = hub.api.find_pull
    hub.api.find_pull = lambda *a: time.sleep(0.5) or real(*a)
    hub.clock.now += 61
    await hub.jobs.tick()
    await asyncio.sleep(0.2)
    await turn(hub, "tiếp", {"gia.js": "3\n"})
    assert hub.github.show(W, row(hub)["branch"], "gia.js") == "3" and len(hub.github.pulls) == 1


@case
async def not_blocking():
    """L3-9: a repository in a slow call does not hold back another"""
    hub = world(checks=False, repos=(W, HAI))
    write(tree(hub)["worktree"], "gia.js", "2\n")
    await shipped(hub, name=HAI)
    real = hub.api.pull
    hub.api.pull = lambda name, number: (time.sleep(1.5) if name == W else None) or real(name, number)
    hub.github.check(HAI, row(hub, HAI)["head_sha"], "failure", log="Error")
    hub.clock.now += 21
    begun = time.monotonic()
    await hub.jobs.tick()
    while not hub.app.turns and time.monotonic() - begun < 1.4:
        await asyncio.sleep(0.02)
    assert hub.app.turns
    await hub.jobs.settle()


@case
async def restart():
    """Example 4, H34 L3-10: waiting goes on, no second PR, no message twice; whatever stopped half way is said"""
    hub = world(checks=False)
    head = await shipped(hub)
    hub.store.save(SID, W, pr_number=0, pr_url="", integ="no_pr", exec="running", ci="pending")   # cut before the PR was noted
    hub.store.begin("chatzzzz9", W, brain="brain", exec="running", title="kiểm dở")
    hub.store.close()
    again = make_hub(hub.github, hub.state, hub.app, hub.clock)
    await again.jobs.recover()
    assert row(again, sid="chatzzzz9")["exec"] == "stuck" and len(told(again, "khởi động lại")) == 2
    await turn(again, "tiếp")
    assert row(again)["pr_number"] == 1 and len(hub.github.pulls) == 1 and row(again)["exec"] == "done"
    again.store.claim(f"merge:{W}:{head}", "started")
    again.store.claim(f"notify:merged:{SID}:{W}:1x")
    hub.github.check(W, head, "success")
    await follow(again)
    assert row(again)["integ"] == "merged", "a mark without the deed does not stop the merge"
    again.store.claim(f"next:{SID}:7", "started")
    await again.jobs.recover()
    assert told(again, "việc kế tiếp nhưng")


@case
async def loop_life():
    """The loop starts, picks things up by itself, and stops cleanly; TL12 before it runs is harmless"""
    hub = world(checks=False)
    hub.jobs.connected()
    hub.jobs.recheck(SID, W)
    await shipped(hub)
    hub.github.check(W, row(hub)["head_sha"], "success")
    hub.clock.now += 30
    hub.start()
    for _ in range(400):
        await asyncio.sleep(0.02)
        if row(hub)["integ"] == "merged" and len(hub.app.told) == 2:
            break
    assert row(hub)["integ"] == "merged"
    await hub.jobs.stop()
    assert not hub.jobs._tasks


@case
async def merged_while_busy():
    """H30: unfinished work stays where it is; the next job carries only the new commits onto the new base"""
    hub = world(checks=False)
    hub.github.check(W, await shipped(hub), "success")
    write(tree(hub)["worktree"], "README.md", "dở\n")
    await follow(hub)
    assert row(hub)["integ"] == "merged" and read(tree(hub)["worktree"], "README.md") == "dở\n"
    await turn(hub, "Sửa README")
    now = row(hub)
    assert now["pr_number"] == 2 and now["title"] == "Sửa README" and now["branch"].startswith("naota/sua-readme")
    bare = hub.github.repos[W]["_bare"]
    assert git(bare, "rev-list", "--count", f"main..{now['branch']}") == "1"


@case
async def chat_deleted():
    """L3-14: the job and its queue go, the numbers stay, a job still running does not write itself back"""
    hub = world(checks=False)
    hub.github.check(W, await shipped(hub), "success")
    await follow(hub)
    hub.jobs.queue_add(SID, "x")
    hub.chat_deleted("brain", SID)
    assert hub.store.rows(SID) == [] and hub.jobs.queue_list(SID) == [] and len(hub.store.metrics()) == 1
    assert hub.store.save(SID, W, exec="running") is None and hub.store.begin(SID, W) is None
    hub = world(checks=False)
    real = hub.checker.check
    hub.checker.check = lambda *a: hub.jobs.forget(SID) or real(*a)
    await turn(hub, files={"gia.js": "2\n"})
    assert not hub.store.rows(SID) and not hub.github.pulls


@case
async def draft_not_offered():
    """H4: a plan without draft pull requests gets an ordinary one, and what the checks left behind is not shipped"""
    hub = world(checks=False)
    hub.desk.set_setting("brain", W, "checks", [{"run": f"{PY} -c \"open('ra.log','w').write('x')\""}])
    hub.github.draft_ok = False
    await shipped(hub)
    assert not hub.github.pulls[1]["draft"] and "ra.log" not in git(tree(hub)["worktree"], "ls-files")
    count = len(hub.github.server.seen)
    await turn(hub, "ok")
    assert len(hub.github.server.seen) == count and len(hub.app.told) == 1


def old_database(folder):
    """github_work.db as the description gives it, made by hand."""
    path = os.path.join(folder, "github_work.db")
    db = sqlite3.connect(path)
    text = "brain branch worktree base_branch head_sha pr_url pr_node_id exec ci integ stuck_reason merged_sha post_merge title engine model notified merge_block checks_summary gate"
    db.execute("CREATE TABLE work (sid TEXT, full_name TEXT, " + ", ".join(c + " TEXT" for c in text.split())
               + ", pr_number INTEGER, fix_rounds INTEGER, rerun_used INTEGER, pushed_at REAL, created_at REAL, updated_at REAL, PRIMARY KEY (sid, full_name))")
    db.execute("CREATE TABLE steps (key TEXT PRIMARY KEY, done_at REAL, result TEXT)")
    db.execute("CREATE TABLE queue (id INTEGER PRIMARY KEY, sid TEXT, text TEXT, state TEXT, created_at REAL, started_at REAL)")
    return path, db


@case
async def old_rows():
    """Stored data: rows, steps and queue of an earlier version go on, nothing done is done again, odd cells stay"""
    hub = world(checks=False)
    head = await shipped(hub)
    now, state = row(hub), hub.state
    hub.store.close()
    for name in ("github_work.db", "github_work.db-wal", "github_work.db-shm"):
        if os.path.exists(os.path.join(state, name)):
            os.unlink(os.path.join(state, name))
    path, db = old_database(state)
    db.execute("INSERT INTO work (sid, full_name, brain, branch, worktree, base_branch, head_sha, exec, ci, integ, title, pr_number, pushed_at, "
               "merge_block, checks_summary, gate) VALUES (?,?,?,?,?,'main',?,'running','red','pr_open','Đổi giá',1,?,'{hỏng','',?)",
               (SID, W, hub.app.brains["brain"], now["branch"], now["worktree"], head, hub.clock.now, json.dumps({"la": 1, "reviewer": "x"})))
    db.execute("INSERT INTO steps VALUES (?, 1, NULL)", (f"fix:{SID}:{W}:ci:{head}",))
    db.execute("INSERT INTO steps VALUES (?, 1, '')", (f"notify:pushed:{SID}:{W}:{head}",))
    db.execute("INSERT INTO queue VALUES (4, ?, 'kế', 'waiting', 1, NULL)", (SID,))
    db.commit()
    db.close()
    again = make_hub(hub.github, state, hub.app, hub.clock)
    old = row(again)
    assert old["merge_block"] == [] and old["gate"]["la"] == 1 and old["pr_url"] == "" and old["fix_rounds"] == 0
    hub.github.check(W, head, "failure", log="Error")
    turns = len(hub.app.turns)
    await again.jobs.recover()
    await follow(again)
    assert len(hub.app.turns) == turns and row(again)["exec"] == "stuck", "told already; it does not hang as busy"
    await turn(again, "sửa rồi", {"gia.js": "6\n"})
    hub.github.check(W, row(again)["head_sha"], "success")
    await follow(again)
    assert row(again)["integ"] == "merged" and "la" in row(again)["gate"]
    await follow(again, 200)
    assert "kế" in hub.app.turns[-1]


@case
async def old_schema():
    """A1: the ledger as customers have it, columns that must hold a value: first turn to merge, a next job dropped, numbers, chat deleted"""
    state = fresh("state")
    db = sqlite3.connect(os.path.join(state, "github_work.db"))
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixtures", "github_ledger_1_177.sql"), encoding="utf-8") as handle:
        db.executescript(handle.read())
    db.close()
    hub = world(checks=False, state=state)
    head = await shipped(hub)
    hub.jobs.queue_add(SID, "một")
    two = hub.jobs.queue_add(SID, "hai")
    assert hub.jobs.queue_cancel(SID, two) and [q["text"] for q in hub.jobs.queue_list(SID)] == ["một"]
    hub.github.check(W, head, "success")
    await follow(hub)
    assert row(hub)["integ"] == "merged" and row(hub)["created_at"] and len(hub.store.metrics(W)) == 1
    hub.github.check(W, row(hub)["merged_sha"], "success")
    await follow(hub, 21, 2)
    assert "một" in hub.app.turns[-1]
    hub.chat_deleted("brain", SID)
    assert not hub.store.rows(SID) and not hub.jobs.queue_list(SID) and len(hub.store.metrics(W)) == 1


@case
async def trouble_told():
    """A2: a surprise before there is a job row reaches the owner with repository and reason, once; news again after a good turn"""
    hub = world(checks=False)
    real, count = hub.jobs._state, []
    hub.jobs._state = lambda *a, **k: count.append(1) or (_ for _ in ()).throw(ValueError(f"lạ {len(count) * 1000} {TOKEN}"))
    await turn(hub, files={"gia.js": "2\n"})
    await turn(hub, "nữa")
    assert not row(hub) and len(count) == 2 and len(hub.app.told) == 1
    text, good = hub.app.told[0]
    assert text.startswith(f"**{W}**\n") and "lạ 1000 ***" in text and not good
    again = make_hub(hub.github, hub.state, hub.app, hub.clock)
    again.jobs._state = hub.jobs._state
    await turn(again, "nữa")
    assert len(hub.app.told) == 1, "not repeated after a restart either"
    again.jobs._state = real
    await turn(again, "nữa")
    again.jobs._state = hub.jobs._state
    await turn(again, "nữa")
    assert len(told(hub, "lạ")) == 2


@case
async def message_shape():
    """C2: the first line is the repository in bold; nobody is called em or anh chị, the product is Naota"""
    import re
    hub = world(checks=False)
    head = await shipped(hub, {".github/workflows/ci.yml": "on: push\n"})
    hub.github.check(W, head, "success")
    hub.jobs.queue_add(SID, "kế")
    await follow(hub, 21, 2)
    await hub.jobs.merge_now(SID, W)
    hub.app.can_open = False
    await follow(hub, 200)
    red = world()
    await turn(red, files={"gia.js": "HONG\n"})
    red.app.can_open = False
    await turn(red, "tiếp", {"gia.js": "HONG 2\n"})
    texts = [t for t, _g in hub.app.told + red.app.told]
    assert len(texts) >= 7 and all(t.startswith(f"**{W}**\n") and t.split("\n")[1][0].isupper() for t in texts), texts
    server = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "server")
    for name in os.listdir(server):
        if name.startswith("github_") and name.endswith(".py"):
            source = read(server, name)
            assert not re.search(r"\b[Ee]m\b|anh chị|\bNAOTA\b(?!_)", source), name


@case
async def old_review_turn():
    """Stored data: a cross-review fix turn opened by the earlier version ends without changes: findings let go"""
    hub = world(checks=False)
    await shipped(hub)
    hub.store.save(SID, W, exec="running", gate={"review_open": [{"file": "gia.js", "line": 1, "problem": "p", "scenario": "s"}]})
    await turn(hub, "[Naota GitHub] Review chéo tìm ra 1 lỗi")
    assert row(hub)["exec"] == "done" and "review_open" not in row(hub)["gate"] and told(hub, "không cần sửa")


@case
def store_speed():
    """500 chats asked at once among 5,000 rows: under 100 ms"""
    store = WorkStore(os.path.join(fresh("db"), "w.db"))
    store.begin("s0", "a/b")
    with store._lock:
        store._db.execute("BEGIN")
        for i in range(1, 5000):
            store._db.execute("INSERT INTO work (sid, full_name, gate, checks_summary) VALUES (?, 'a/b', '{\"a\": 1}', '[]')", (f"s{i}",))
        store._db.execute("COMMIT")
    begun = time.perf_counter()
    rows = store.rows([f"s{i * 10}" for i in range(500)])
    spent = time.perf_counter() - begun
    print(f"     ({spent * 1000:.0f} ms)")
    assert len(rows) == 500 and spent < 0.1
    store.close()


@case
def words():
    """H5 and lessons: what counts as the task, names, 30 lessons of 300 characters, the owner's lines kept"""
    assert clean_task("[a\n[b] c]\n\n[d]\nLàm đi") == "Làm đi" and clean_task("[Naota GitHub] x") == ""
    assert clean_task("[xem](http://a) giúp") == "[xem](http://a) giúp" and clean_task("[chưa đóng") == "[chưa đóng"
    assert slug_of("Đổi MÀU nút!") == "doi-mau-nut" and slug_of("日本") == "viec" and len(slug_of("rat dai " * 20)) <= SLUG_CHARS == 36
    assert len(title_of("a" * 300)) == 120 and title_of("\n\n b\nc") == "b"
    path = os.path.join(fresh("les"), "a.md")
    write("", path.replace("\\", "/"), "# Của chủ\nghi chú\n- chủ viết\n")
    add_lesson(path, "mới " * 200)
    add_lesson(path, "mới " * 200)
    kept = read_lessons(path)
    assert kept[0] == "chủ viết" and len(kept) == 2 and len(kept[1]) <= 300 and "ghi chú" in read("", path)
    for i in range(40):
        add_lesson(path, f"bài {i}")
    long = fixed_lesson("w" * 99, "e" * 999, ["a" * 50, "b" * 20, "c" * 50], pick)
    assert len(long) == 300 and long.startswith("w" * 80 + " từng đỏ: e") and long.endswith("Đã sửa ở " + "a" * 50 + ", " + "b" * 20)
    assert fixed_lesson("CI test", "sai", [], pick) == "CI test từng đỏ: sai."
    assert len(read_lessons(path)) == 30 and read_lessons(path)[-1] == "bài 39" and read_lessons(path + "x") == []


finish()
