"""Repositories of a chat (kho-github.md): choosing, attaching, leaving, stored data."""
import json
import os
import shutil
import threading

from github_fakes import FakeApp, FakeGitHub, case, finish, fresh, git, make_hub, read, write
from github_brief import build_brief
from github_common import HubError, valid_branch, valid_repo

W = "ancoffee/web"
FILES = {"gia.js": "let gia = 1;\n", "README.md": "web\n", "a/b.txt": "x\n"}


def world(**more):
    hub = make_hub(**more)
    hub.github.add_repo(W, FILES)
    hub.github.branch(W, "thu-nghiem")
    return hub


def tree(hub, sid="chat-aaaa-1", name=W, brain="brain"):
    return next(r for r in hub.desk.session_repos(sid, brain) if r["full_name"] == name)


def refused(call, *args, **kw):
    try:
        call(*args, **kw)
    except HubError as exc:
        return exc
    raise AssertionError("not refused")


@case
def attach():
    """H8 H9 H10 H13 KH1 L3-2: two chats, two folders, two branches, the download untouched"""
    hub = world()
    ran = os.path.join(hub.state, "ran")
    hub.github.commit(W, {"package.json": json.dumps({"scripts": {"postinstall": f"touch {ran}"}})})
    rows = hub.desk.add("brain", "chat-aaaa-1", W)
    hub.desk.add("brain", "chat-bbbb-2", W)
    one, two = tree(hub), tree(hub, "chat-bbbb-2")
    assert set(rows[0]) == {"full_name", "folder_id", "clone", "worktree", "branch", "default_branch", "repo_id",
                            "base_branch", "can_push"}
    assert one["branch"] == "naota/chataaaa" and two["branch"] == "naota/chatbbbb", (one, two)
    assert os.path.basename(one["worktree"]) == f"gh-{one['repo_id']}-chataaaa"
    assert one["clone"].replace("\\", "/").endswith("repos/brain/ancoffee/web")
    write(one["worktree"], "gia.js", "let gia = 2;\n")
    assert read(two["worktree"], "gia.js") == read(one["clone"], "gia.js") == FILES["gia.js"]
    assert git(one["worktree"], "config", "user.email") == "77+ancoffee@users.noreply.github.com"
    assert git(one["worktree"], "config", "branch.naota/chataaaa.naotaBase") == "main"
    assert not os.path.exists(ran) and one["base_branch"] == "main" and one["can_push"]
    entry = hub.desk.entry("brain", "ANCOFFEE/WEB")
    assert entry["merge_methods"] == ["squash", "merge"] and entry["added_at"] and entry["folder_id"] == one["folder_id"]


@case
def attach_together():
    """H14: two chats attach the same new repository at the same moment"""
    hub, bad = world(), []

    def go(sid):
        try:
            hub.desk.add("brain", sid, W)
        except Exception as exc:
            bad.append(exc)
    threads = [threading.Thread(target=go, args=(s,)) for s in ("aaaaaaaa1", "bbbbbbbb1", "cccccccc1")]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not bad, bad
    assert all(tree(hub, s)["worktree"] for s in ("aaaaaaaa1", "bbbbbbbb1", "cccccccc1"))
    assert len(hub.book.read()["repos"]) == 1


@case
def attach_edges():
    """H11 H12 L3-1 L3-11: wrong names, no access, no chat id, pinned folder first, add touches nothing else"""
    hub = world()
    hub.github.add_repo("khac/web", {"k.txt": "k"})
    for bad in ("../x", "-a/b", "a/..", "a b/c", "x"):
        refused(hub.desk.add, "brain", "chat-aaaa-1", bad)
    assert refused(hub.desk.add, "brain", "chat-aaaa-1", "ancoffee/none").code == "no_access"
    assert hub.desk.session_repos("chat-aaaa-1", "brain") == []
    refused(hub.desk.add, "brain", "", W)
    pin = hub.app.folders.add("brain", "/pinned", "user", "")
    hub.app.folders.set_session("brain", "chat-aaaa-1", [pin])
    hub.desk.add("brain", "chat-aaaa-1", W)
    write(tree(hub)["worktree"], "gia.js", "dirty")
    hub.github.calls.clear()
    hub.desk.add("brain", "chat-aaaa-1", "khac/web")
    assert not [c for c in hub.github.calls if W in c[1]], "the repository already there was asked about"
    assert read(tree(hub)["worktree"], "gia.js") == "dirty"
    ids = hub.app.folders.chats["chat-aaaa-1"]
    assert ids[0] == pin and len(ids) == 3
    assert tree(hub)["worktree"] != tree(hub, name="khac/web")["worktree"]
    before = hub.github.calls[:]
    hub.desk.add("brain", "chat-aaaa-1", W)
    assert hub.github.calls == before


def half_place(hub):
    """Where a download is while it runs."""
    seen, real = [], hub.git.clone
    hub.git.clone = lambda url, target: seen.append(target) or (_ for _ in ()).throw(HubError("đứt mạng"))
    refused(hub.desk.download, "brain", W)
    hub.git.clone = real
    return seen[0]


@case
def half_done():
    """H11 and error cases: a cut download starts clean, a failed attach leaves the chat as it was"""
    hub = world()
    part = half_place(hub)
    write(part, "junk", "junk")
    write(os.path.join(hub.state, "repos", "brain", "ancoffee", "web"), "junk", "junk")
    hub.github.server.answer, real = (lambda h, _b: h._answer(500, {})), hub.github.server.answer
    refused(hub.desk.add, "brain", "chat-aaaa-1", W)
    assert hub.desk.session_repos("chat-aaaa-1", "brain") == [] and not hub.desk.entry("brain", W)
    hub.github.server.answer = real
    hub.desk.add("brain", "chat-aaaa-1", W)
    assert read(tree(hub)["worktree"], "gia.js") == FILES["gia.js"] and not os.path.exists(part)


@case
def names_that_look_half_done():
    """L2-B2: downloading x leaves x.part alone, a repository like any other, with the work in it"""
    hub = world()
    other = W + ".part"
    hub.github.add_repo(other, {"quy.txt": "quý\n"})
    hub.desk.add("brain", "chat-pppp-1", other)
    there = tree(hub, "chat-pppp-1", other)
    write(there["worktree"], "quy.txt", "chưa lưu\n")
    git(there["clone"], "tag", "dau")
    hub.desk.add("brain", "chat-aaaa-1", W)
    assert git(there["clone"], "tag") == "dau" and read(there["worktree"], "quy.txt") == "chưa lưu\n"
    assert hub.desk.entry("brain", other)["path"] != hub.desk.entry("brain", W)["path"]
    part, clones = half_place(world()), os.path.join(hub.state, "repos")
    assert os.sep + "repos" + os.sep not in part and "web" not in os.path.basename(part)
    assert not os.path.exists(clones + ".part") and not os.listdir(os.path.join(hub.state, "repos-half"))


@case
def worktree_deleted_by_hand():
    """Error case: the folder comes back from its old branch, with its commits; L3-9 old downloads get an identity"""
    hub = world()
    hub.desk.add("brain", "chat-aaaa-1", W)
    old = tree(hub)
    write(old["worktree"], "gia.js", "let gia = 5;\n")
    git(old["worktree"], "commit", "-qam", "mine")
    git(old["worktree"], "branch", "-m", "naota/doi-gia")
    git(old["clone"], "config", "--unset", "user.email")
    shutil.rmtree(old["worktree"], onerror=lambda f, p, _e: (os.chmod(p, 0o700), f(p)))
    assert tree(hub)["worktree"] == ""
    hub.desk.repair("chat-aaaa-1", "brain")
    now = tree(hub)
    assert now["branch"] == "naota/doi-gia" and read(now["worktree"], "gia.js") == "let gia = 5;\n"
    assert git(now["worktree"], "config", "user.email").startswith("77+")
    git(now["clone"], "config", "user.email", "own@x")
    hub.desk.set_identity(now["worktree"])
    assert git(now["worktree"], "config", "user.email") == "own@x"


@case
def base_branch():
    """H16 L3-8 L3-7: change of base, refusals, back to the default leaves no trace, new files arrive"""
    hub = world()
    hub.desk.add("brain", "chat-aaaa-1", W)
    hub.github.commit(W, {"moi.txt": "file mới\n"}, branch="thu-nghiem")
    rows = hub.desk.change_base("brain", "chat-aaaa-1", W, "thu-nghiem")
    assert rows[0]["base_branch"] == "thu-nghiem" and rows[0]["branch"] == "naota/chataaaa"
    assert read(rows[0]["worktree"], "moi.txt") == "file mới\n"
    assert hub.book.read()["bases"] == {"chat-aaaa-1": {W: "thu-nghiem"}}
    refused(hub.desk.change_base, "brain", "chat-aaaa-1", W, "khong-co")
    refused(hub.desk.change_base, "brain", "chat-aaaa-1", W, "x.lock")
    refused(hub.desk.change_base, "brain", "chat-aaaa-1", "khac/web", "main")
    hub.desk.change_base("brain", "chat-aaaa-1", W, "main")
    assert hub.book.read()["bases"] == {} and tree(hub)["base_branch"] == "main"
    write(tree(hub)["worktree"], "gia.js", "x")
    assert "1 file" in str(refused(hub.desk.change_base, "brain", "chat-aaaa-1", W, "thu-nghiem"))
    git(tree(hub)["worktree"], "commit", "-qam", "own")
    assert "1 commit" in str(refused(hub.desk.change_base, "brain", "chat-aaaa-1", W, "thu-nghiem"))
    hub.book.change(lambda d: d["bases"].update({"chat-cccc-3": {W: "tinh/nang"}}))
    hub.github.branch(W, "tinh/nang", "thu-nghiem")
    hub.desk.add("brain", "chat-cccc-3", W)
    assert tree(hub, "chat-cccc-3")["base_branch"] == "tinh/nang"
    assert read(tree(hub, "chat-cccc-3")["worktree"], "moi.txt") == "file mới\n"


@case
def branch_list():
    """H15: default first, the rest by name, chat branches hidden"""
    hub = world()
    for name in ("zeta", "Alpha", "naota/x-1"):
        hub.github.branch(W, name)
    assert hub.desk.branches(W) == {"default": "main", "items": ["main", "Alpha", "thu-nghiem", "zeta"]}


@case
def detach():
    """H17 H20: unsaved and unpushed work is asked about first; the download and other chats stay"""
    hub = world()
    hub.desk.add("brain", "chat-aaaa-1", W)
    hub.desk.add("brain", "chat-bbbb-2", W)
    place = tree(hub)["worktree"]
    write(place, "new.txt", "x")
    err = refused(hub.desk.detach, "brain", "chat-aaaa-1", W)
    assert err.code == "work_at_risk" and err.data == {"risk": "dirty", "count": 1, "full_name": W} and place in str(err)
    git(place, "add", "-A")
    git(place, "commit", "-qm", "c")
    err = refused(hub.desk.detach, "brain", "chat-aaaa-1", W)
    assert err.data["risk"] == "unpushed" and err.data["count"] == 1
    assert hub.desk.detach("brain", "chat-aaaa-1", W, force=True) is True
    assert not os.path.exists(place) and hub.desk.session_repos("chat-aaaa-1", "brain") == []
    assert os.path.isdir(tree(hub, "chat-bbbb-2")["worktree"]) and hub.desk.detach("brain", "chat-aaaa-1", W) is False
    hub.desk.add("brain", "chat-aaaa-1", W)
    assert read(tree(hub)["worktree"], "new.txt") == "x", "commits come back with the chat"
    os.unlink(os.path.join(tree(hub)["worktree"], ".git"))
    assert refused(hub.desk.detach, "brain", "chat-aaaa-1", W).data["count"] == -1, "cannot tell counts as work"


@case
def whole_list():
    """L3-2: the whole list with a busy repository missing changes nothing at all; order is kept"""
    hub = world()
    hub.github.add_repo("khac/hai", {"h": "h"})
    hub.desk.set_all("brain", "chat-aaaa-1", [W])
    write(tree(hub)["worktree"], "gia.js", "x")
    refused(hub.desk.set_all, "brain", "chat-aaaa-1", ["khac/hai"])
    assert [r["full_name"] for r in hub.desk.session_repos("chat-aaaa-1", "brain")] == [W]
    rows = hub.desk.set_all("brain", "chat-aaaa-1", ["khac/hai", W, W.upper()])
    assert [r["full_name"] for r in rows] == ["khac/hai", W]
    git(tree(hub)["worktree"], "checkout", "-q", "gia.js")
    refused(hub.desk.set_all, "brain", "chat-aaaa-1", ["khac/hai", "khac/none"])
    assert len(hub.desk.session_repos("chat-aaaa-1", "brain")) == 2
    assert hub.desk.set_all("brain", "chat-aaaa-1", []) == []


@case
def chat_deleted():
    """H19 N2: clean folders go, folders with work stay and are reported; the chat's choices are forgotten"""
    hub = world()
    hub.github.add_repo("khac/hai", {"h": "h"})
    hub.desk.seed("brain", "chat-aaaa-1", [W, "khac/hai"])
    hub.desk.change_base("brain", "chat-aaaa-1", W, "thu-nghiem")
    clean, busy = tree(hub)["worktree"], tree(hub, name="khac/hai")["worktree"]
    git(busy, "commit", "-q", "--allow-empty", "-m", "one")
    kept = hub.chat_deleted("brain", "chat-aaaa-1")
    assert not os.path.exists(clean) and os.path.isdir(busy)
    assert kept == [{"full_name": "khac/hai", "path": busy, "dirty": 0, "unpushed": 1}]
    data = hub.book.read()
    assert data["bases"] == {} and data["seeded"] == {}
    assert "naota/chataaaa" in git(hub.desk.entry("brain", W)["path"], "branch", "--list", "naota/*")


@case
def remove_from_brain():
    """H18 L3-10 B25: refuses while anything could be lost, never deletes outside its own place"""
    hub = world()
    hub.desk.add("brain", "chat-aaaa-1", W)
    hub.desk.add("brain", "chat-bbbb-2", W)
    path, place = hub.desk.entry("brain", W)["path"], tree(hub)["worktree"]
    elsewhere = os.path.join(fresh("own"), "tay")
    git(path, "worktree", "add", "-q", "--detach", elsewhere)
    write(place, "x", "x")
    git(tree(hub, "chat-bbbb-2")["worktree"], "commit", "-q", "--allow-empty", "-m", "c")
    hub.desk.busy_jobs = lambda _b, _n: ["đổi giá"]
    err = str(refused(hub.desk.remove, "brain", W))
    assert os.path.normcase(place) in os.path.normcase(err) and "naota/chatbbbb" in err and "đổi giá" in err
    hub.desk.busy_jobs = lambda _b, _n: []
    os.unlink(os.path.join(place, "x"))
    git(tree(hub, "chat-bbbb-2")["worktree"], "reset", "-q", "--hard", "origin/main")
    assert hub.desk.remove("brain", W) == W
    assert not os.path.exists(path) and not os.path.exists(place) and os.path.isdir(elsewhere)
    assert hub.desk.local("brain") == [] and hub.desk.session_repos("chat-aaaa-1", "brain") == []
    refused(hub.desk.remove, "brain", W)
    outside = write(fresh("mine"), "keep/me.txt", "x")
    hub.desk.add("brain", "chat-aaaa-1", W)
    hub.book.change(lambda d: d["repos"][0].update(path=os.path.dirname(outside)))
    hub.app.folders.trees.clear()
    hub.desk.remove("brain", W)
    assert os.path.exists(outside)


@case
def symlink_out():
    """B25: a link inside our place that leads out is not followed"""
    from github_common import remove_tree
    hub, out = world(), fresh("out")
    write(out, "a", "a")
    link = os.path.join(hub.state, "repos", "l")
    os.makedirs(os.path.dirname(link))
    try:
        os.symlink(out, link, target_is_directory=True)
    except OSError:
        print("     (no right to make links on this machine: only the path check was tried)")
        assert not remove_tree(out, os.path.join(hub.state, "repos"))
        return
    assert not remove_tree(link, os.path.join(hub.state, "repos")) and os.path.exists(os.path.join(out, "a"))


@case
def seeds():
    """H21 H22: project repositories arrive once, a detached one does not return, a broken one is retried"""
    hub = world()
    hub.github.add_repo("khac/hai", {"h": "h"})
    out = hub.desk.seed("brain", "chat-aaaa-1", [W, "khac/sau"])
    assert out["attached"] == [W] and out["failed"][0]["full_name"] == "khac/sau" and out["failed"][0]["error"]
    assert hub.desk.seeded("chat-aaaa-1") == [W]
    hub.desk.detach("brain", "chat-aaaa-1", W)
    hub.github.add_repo("khac/sau", {"s": "s"})
    assert hub.desk.seed("brain", "chat-aaaa-1", [W, "khac/sau"])["attached"] == ["khac/sau"]
    hub.desk.add("brain", "chat-aaaa-1", "khac/hai")
    out = hub.desk.seed("brain", "chat-aaaa-1", [W, "khac/sau", "khac/hai"])
    assert out == {"attached": [], "failed": []} and "khac/hai" in hub.desk.seeded("chat-aaaa-1")


@case
def prepare():
    """H23: GitHub's spelling, once each; a broken name stops the save and is named"""
    hub = world()
    assert hub.desk.prepare("brain", ["ANCOFFEE/web", W, " "]) == [W]
    assert "khac/none" in str(refused(hub.desk.prepare, "brain", [W, "khac/none"]))


@case
def brief():
    """H24 H25 H26: folders, branches, real state, rules and lessons; nothing for a chat without repositories"""
    hub = world()
    reads = hub.app.folders.reads
    assert hub.brief("empty", "brain") == "" and hub.app.folders.reads == reads + 1
    hub.github.commit(W, {"AGENTS.md": "Luật riêng ở đây\n"})
    hub.desk.add("brain", "chat-aaaa-1", W)
    row = hub.store.begin("chat-aaaa-1", W, brain="brain")
    hub.store.save("chat-aaaa-1", W, gate={"ship_failed": {"kind": "auth"}}, stuck_reason="chưa đăng nhập")
    hub.jobs._learn({**row, "full_name": W, "brain": "brain"}, "Chạy npm ci trước")
    text = hub.brief("chat-aaaa-1", "brain")
    for part in (tree(hub)["worktree"], "naota/chataaaa", "main", "Luật riêng ở đây", "Chạy npm ci trước", "chưa đăng nhập",
                 "HỎNG", "git push", "CI"):
        assert part in text, part
    assert build_brief("chat-aaaa-1", "brain", None, None, None, None, None) == ""


@case
def account_list():
    """H2 L3-13: 250 repositories, search, downloaded mark, 140 characters; a rename stays one repository"""
    hub = world()
    for i in range(250):
        hub.github.repos[f"khac/r{i}"] = {"id": i, "full_name": f"khac/r{i}", "_bare": ""}
    hub.desk.add("brain", "chat-aaaa-1", W)
    items = hub.desk.account_repos("", "brain")
    assert len(items) == 251 and items[0]["cloned"] and items[0]["can_push"] and len(items[0]["description"]) == 140
    assert set(items[0]) == {"full_name", "private", "default_branch", "pushed_at", "description", "can_push", "cloned"}
    assert [i["full_name"] for i in hub.desk.account_repos("R249", "brain")] == ["khac/r249"]
    old = hub.github.repos[W]
    hub.github.repos["ancoffee/moi"] = {**old, "full_name": "ancoffee/moi"}
    hub.github.repos[W] = {**old, "_moved": "ancoffee/moi"}
    hub.desk.add("brain", "chat-bbbb-2", "ancoffee/moi")
    assert len(hub.book.read()["repos"]) == 1 and tree(hub, "chat-bbbb-2")["worktree"]
    assert hub.desk.account_repos("", "brain", refresh=True)[-1]["full_name"] == W


@case
def renamed_on_github():
    """L3-13 B1: git may not follow the redirect; the new address comes from GitHub's API, then the push goes through"""
    hub = world()
    hub.desk.add("brain", "chat-aaaa-1", W)
    old = hub.github.repos[W]
    bare = os.path.join(hub.github.root, "ancoffee", "moi.git")
    shutil.copytree(old["_bare"], bare)
    hub.github.repos["ancoffee/moi"] = {**old, "full_name": "ancoffee/moi", "_bare": bare,
                                        "clone_url": old["clone_url"].replace("web.git", "moi.git")}
    hub.github.repos[W] = {**old, "_moved": "ancoffee/moi"}
    hub.github.git_moved[W] = "ancoffee/moi"
    git(tree(hub)["worktree"], "commit", "-q", "--allow-empty", "-m", "x")
    hub.git.with_token(tree(hub)["worktree"], ["push", "origin", "HEAD:refs/heads/x"])
    assert hub.github.sha("ancoffee/moi", "refs/heads/x") and hub.desk.entry("brain", W)["clone_url"].endswith("/moi.git")


@case
def brains():
    """H28 L3-12 L3-15: spellings of one brain, an unknown one, two with the same folder name"""
    state = fresh("state")
    app = FakeApp(state)
    app.brains = {"brain": os.path.join(state, "b1", "nao"), "hai": os.path.join(state, "b2", "nao")}
    hub = world(state=state, app=app)
    hub.desk.add("brain", "chat-aaaa-1", W)
    alias = "path:" + app.brains["brain"]
    assert hub.desk.entry(alias, W) and hub.desk.local(app.brains["brain"]) and not hub.desk.entry("la", W)
    hub.desk.add("hai", "chat-bbbb-2", W)
    one, two = hub.desk.entry("brain", W)["path"], hub.desk.entry("hai", W)["path"]
    assert one != two and os.path.isdir(one) and os.path.isdir(two)
    hub.desk.remove("hai", W)
    assert os.path.isdir(one) and not os.path.exists(two)
    hub.book.change(lambda d: d["repos"].append({**d["repos"][0], "brain": "hai", "folder_id": ""}))   # old shared path
    hub.desk.remove("hai", W)
    assert os.path.isdir(one) and hub.desk.entry("brain", W)


@case
def old_ledger():
    """Stored data: missing fields, two spellings of one brain, a base kept only in git, a broken file"""
    hub = world()
    hub.desk.add("brain", "chat-aaaa-1", W)
    row = hub.book.read()["repos"][0]
    git(row["path"], "config", "branch.naota/chataaaa.naotaBase", "thu-nghiem")
    old = {k: row[k] for k in ("id", "brain", "full_name", "path", "default_branch", "clone_url", "folder_id")}
    alias = {**old, "brain": hub.app.brains["brain"], "default_branch": "alias"}
    with open(hub.book.path, "w", encoding="utf-8") as handle:
        json.dump({"version": 1, "repos": [alias, old], "bases": {}}, handle)
    assert hub.desk.entry("brain", W)["default_branch"] == "main"
    assert len(hub.desk.local("brain")) == 1 and hub.desk.local("brain")[0]["auto_merge"] is True
    assert tree(hub)["base_branch"] == "thu-nghiem"
    assert hub.desk.set_setting("brain", W.upper(), "auto_merge", False)["auto_merge"] is False
    hub.desk.download("brain", W)
    assert hub.desk.entry("brain", W)["auto_merge"] is False, "KH3: a new download keeps settings"
    assert "auto_merge" not in hub.desk.set_setting("brain", W, "auto_merge", None)
    refused(hub.desk.set_setting, "brain", "a/b", "checks", [])
    with open(hub.book.path, "w", encoding="utf-8") as handle:
        handle.write("{broken")
    assert hub.desk.local("brain") == [] and os.path.exists(hub.book.path + ".broken") and os.path.isdir(row["path"])
    assert tree(hub)["full_name"] == W, "the folder ledger alone still shows it"
    hub.desk.add("brain", "chat-aaaa-1", W)
    hub.desk.download("brain", W)
    assert hub.desk.entry("brain", W)["path"] == row["path"]
    hub.app.folders.items.clear()
    assert hub.desk.remove("brain", W) == W, "the other ledger lost its row: still removable"


@case
def no_id():
    """A3: two repositories whose answers from GitHub lack the id stay two; a missing id is filled in once it is known"""
    hub = world()
    hub.github.add_repo("ancoffee/hai", {"b": "b"})
    for name in (W, "ancoffee/hai"):
        hub.github.repos[name].pop("id")
    hub.desk.add("brain", "chat-aaaa-1", W)
    hub.desk.add("brain", "chat-aaaa-1", "ancoffee/hai")
    rows = hub.desk.session_repos("chat-aaaa-1", "brain")
    assert [r["full_name"] for r in rows] == [W, "ancoffee/hai"] and len({r["clone"] for r in rows} | {r["worktree"] for r in rows}) == 4
    assert [i["full_name"] for i in hub.desk.account_repos(brain="brain")] == [W, "ancoffee/hai"]
    hub.github.repos[W]["id"] = 5
    assert hub.desk.download("brain", W)["id"] == 5


@case
def empty_repo():
    """N1: a repository without any branch is said in words"""
    hub = make_hub()
    hub.github.add_repo("ancoffee/trong")
    assert "chưa có nhánh" in str(refused(hub.desk.add, "brain", "chat-aaaa-1", "ancoffee/trong"))


@case
def no_git():
    """Error case: a machine without git is told where to install it"""
    hub = world()
    hub.git._has_git = lambda: False
    assert refused(hub.desk.add, "brain", "chat-aaaa-1", W).code == "no_git"


@case
def names():
    """B26: repository and branch names"""
    assert valid_repo("a/b.c-d_e") and valid_branch("a/" + "b" * 198) and valid_branch("tính-năng/ổn")
    for bad in ("-a/b", "a/..", "a/b/c", "a/b c", "a\n/b", "a/", ""):
        assert not valid_repo(bad), bad
    for bad in ("-x", "a..b", "a.lock", "a/b.lock/c", "a.", "/a", "a/", "a b", "a~1", "a:b", "a\\b", "@{x", "a@{u}", "", "x" * 201):
        assert not valid_branch(bad), bad


finish()
