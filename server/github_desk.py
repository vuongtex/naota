"""Repositories of a chat: downloads kept outside the brain, and which chat uses which."""
import hashlib
import os
import re
import threading
import time
import uuid

from github_common import FRESH_S, GitHubError, HubError, inside, number, remove_tree, valid_branch, valid_repo, when_free
from github_trees import WorkTrees

LABEL_CHARS = 60         # imposed: the brain's part of a download path
TEXT_CHARS = 140         # imposed for a description; also the longest repository name
SETTINGS = ("auto_merge", "checks", "review")


class RepoDesk(WorkTrees):
    """folders is the app's ledger of working folders; its calls are listed in cach-noi.md."""

    def __init__(self, state_dir, book, git, folders, api, account, pick, brain_path,
                 settings, busy_jobs=lambda brain, name: [], clock=time.time):
        self.book, self.git, self._folders, self._api, self._account = book, git, folders, api, account
        self._pick, self._brain_path, self._settings = pick, brain_path, settings
        self.busy_jobs, self._clock = busy_jobs, clock
        self._clones = os.path.join(state_dir, "repos")
        self._trees = os.path.join(state_dir, "worktrees")
        self._parts = os.path.join(state_dir, "repos-half")      # half downloads: never beside a repository of that name
        self._locks, self._locks_guard, self._listed = {}, threading.Lock(), None
        git.moved = self._moved

    def _lock(self, name):
        with self._locks_guard:
            return self._locks.setdefault(str(name).lower(), threading.RLock())

    # ---- asking GitHub

    def _ask(self, name):
        if not valid_repo(name):
            raise HubError(self._pick("Tên kho không hợp lệ: ", "Invalid repository name: ") + str(name)[:TEXT_CHARS])
        try:
            return self._api.repo(name)
        except GitHubError as exc:
            if exc.status in (403, 404):
                raise HubError(self._pick(
                    "Kho {n} không có trên GitHub, hoặc tài khoản đang nối không có quyền vào kho này.",
                    "{n} does not exist on GitHub, or the connected account has no access to it.").replace("{n}", name),
                    "no_access") from exc
            raise HubError(f"{name}: {exc.message}", "github") from exc

    def account_repos(self, query="", brain="", refresh=False):
        login = self._account()[0]
        kept, now = self._listed, self._clock()
        if refresh or not kept or kept[0] != login or not 0 <= now - kept[1] < FRESH_S:
            try:
                kept = self._listed = (login, now, self._api.repos())
            except GitHubError as exc:
                raise HubError(exc.message, "github") from exc
        local = self.book.of_brain(brain)
        names = {str(r["full_name"]).lower() for r in local}
        by_id = {str(r["id"]): r["full_name"] for r in local if r.get("id")}
        items, want = [], query.strip().lower()
        for repo in kept[2]:
            name = by_id.get(str(repo.get("id"))) or str(repo.get("full_name") or "")   # renamed ones keep our name
            if want and want not in name.lower():
                continue
            items.append({"full_name": name, "private": bool(repo.get("private")),
                          "default_branch": repo.get("default_branch") or "", "pushed_at": repo.get("pushed_at") or "",
                          "description": str(repo.get("description") or "")[:TEXT_CHARS],
                          "can_push": bool((repo.get("permissions") or {}).get("push")),
                          "cloned": name.lower() in names})
        return items

    def branches(self, name):
        default = str(self._ask(name).get("default_branch") or "")
        try:
            names = self._api.branches(name)
        except GitHubError as exc:
            raise HubError(exc.message, "github") from exc
        rest = sorted({n for n in names if n and n != default and not n.startswith("naota/")}, key=str.lower)
        return {"default": default, "items": ([default] if default else []) + rest}

    # ---- downloads

    def _clone_path(self, brain, full_name):
        folder = os.path.normpath(self._brain_path(brain))
        label = re.sub(r"[^A-Za-z0-9_.-]", "_", os.path.basename(folder))[:LABEL_CHARS]
        label = label if label.strip(".") else "brain"
        path = os.path.join(self._clones, label, *full_name.split("/"))
        taken = [r for r in self.book.read()["repos"]
                 if os.path.normcase(str(r.get("path"))) == os.path.normcase(path)]
        if any(not self.book.same(r.get("brain"), brain) for r in taken):   # another brain with the same folder name
            mark = hashlib.sha256(os.path.realpath(folder).encode()).hexdigest()[:8]
            path = os.path.join(self._clones, f"{label[:LABEL_CHARS - len(mark) - 1]}-{mark}", *full_name.split("/"))
        return path

    def _renamed(self, brain, info):
        """GitHub renames a repository without changing its id or, for us, its place."""
        if not info.get("id"):                             # no id to go by: two such answers are not the same repository
            return None
        for row in self.book.of_brain(brain):
            if str(row.get("id")) == str(info["id"]):
                return row
            if not str(row.get("id")).isdigit():          # a ledger that kept its own ids: compare through GitHub
                try:
                    if self._api.repo(row["full_name"]).get("id") == info.get("id"):
                        return row
                except GitHubError:
                    continue
        return None

    def download(self, brain, name):
        """Have the repository here with the newest commits. Returns its ledger row."""
        with self._lock(name):
            entry = self.book.entry(brain, name)
            info = self._ask(entry["full_name"] if entry else name)
            entry = entry or self._renamed(brain, info)
            url, local = str(info.get("clone_url") or ""), entry["full_name"] if entry else str(info["full_name"])
            if not url or not valid_repo(local):
                raise HubError(self._pick("GitHub trả về kho không có địa chỉ tải.", "GitHub gave no download address."))
            path = entry["path"] if entry else self._clone_path(brain, local)
            fresh = not self._usable(path)
            if fresh:
                part = os.path.join(self._parts, uuid.uuid5(uuid.NAMESPACE_URL, path).hex)
                if not (remove_tree(part, self._parts) and remove_tree(path, self._clones)):
                    raise HubError(self._pick("Không dọn được thư mục tải dở: ", "Cannot clear a half download: ") + part)
                self.git.clone(url, part)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                when_free(lambda: os.rename(part, path))
            else:                                          # whatever the address became, it is GitHub's again first
                self.git.plain(path, ["config", "--replace-all", "remote.origin.url", url])
            entry = self._remember(brain, local, path, url, info)
            if not fresh:
                self.fetch(path)
            base = f"refs/remotes/origin/{entry['default_branch']}"
            if self.git.plain(path, ["rev-parse", "--verify", "--quiet", base], check=False).code:
                raise HubError(self._pick("Kho {n} chưa có nhánh nào. Tạo file đầu tiên trên GitHub rồi thử lại.",
                                          "{n} has no branch yet. Create a first file on GitHub, then try again.")
                               .replace("{n}", local), "empty")
            self.set_identity(path)
            return entry

    def _moved(self, entry):
        """git is not allowed to follow a redirect, so a renamed repository gets its new address from the API."""
        try:
            info = self._ask(entry["full_name"])
        except HubError:
            return False
        url = str(info.get("clone_url") or "")
        if not url or url == entry["clone_url"]:
            return False
        self.git.plain(entry["path"], ["config", "--replace-all", "remote.origin.url", url])
        self._remember(entry["brain"], entry["full_name"], entry["path"], url, info)
        return True

    def _usable(self, path):
        if not os.path.isdir(os.path.join(path, ".git")):
            return False
        found = self.git.plain(path, ["for-each-ref", "--count=1"], check=False)
        return bool(found.code or found.out.strip())      # unreadable is not empty: never thrown away here

    def _remember(self, brain, name, path, url, info):
        rights = info.get("permissions") or {}
        methods = [m for m, key in (("squash", "allow_squash_merge"), ("merge", "allow_merge_commit"),
                                    ("rebase", "allow_rebase_merge")) if info.get(key, True) is not False]

        def edit(data):
            row = self.book.find(data, brain, name)
            if row is None:
                row = {"id": info.get("id"), "brain": brain, "full_name": name, "added_at": int(self._clock())}
                data["repos"].append(row)
            row["id"] = row.get("id") or info.get("id")
            row.update(path=path, clone_url=url, private=bool(info.get("private")), can_push=bool(rights.get("push")),
                       default_branch=str(info.get("default_branch") or row.get("default_branch") or "main"),
                       merge_methods=methods or ["squash", "merge", "rebase"], fetched_at=int(self._clock()))
            row["folder_id"] = self._folders.add(row["brain"], path, "github", row["full_name"])
            return dict(row)
        return self.book.change(edit)

    # KH6, KH7
    def identity(self):
        login, user_id = self._account()
        if not login:
            return "Naota", "naota@users.noreply.github.com"
        return login, f"{user_id}+{login}@users.noreply.github.com"

    def set_identity(self, folder):
        try:
            if not self._account()[0]:
                return
            for key, value in zip(("user.name", "user.email"), self.identity()):
                if self.git.plain(folder, ["config", "--local", "--get", key], check=False).code:
                    self.git.plain(folder, ["config", "--local", key, value])
        except Exception:
            pass

    # ---- the repositories of a chat

    def _rows(self, brain, sid):
        return [f for f in self._folders.of_session(brain, sid) if f.get("source") == "github"]

    def session_repos(self, sid, brain):
        """KH1."""
        rows = self._rows(brain, sid)
        if not rows:
            return []
        data, out = self.book.read(), []
        mine = [r for r in data["repos"] if self.book.same(r.get("brain"), brain)]
        for folder in rows:
            entry = (next((r for r in mine if r.get("folder_id") == folder["id"]), None)
                     or self.book.find(data, brain, folder.get("repo") or "") or {})
            name = entry.get("full_name") or folder.get("repo") or ""
            tree = self._folders.get_worktree(brain, sid, folder["id"]) or ""
            tree = tree if tree and os.path.isdir(tree) else ""
            branch = (self._folders.current_branch(tree) or "") if tree else ""
            default = entry.get("default_branch") or "main"
            out.append({"full_name": name, "folder_id": folder["id"], "worktree": tree, "branch": branch,
                        "clone": entry.get("path") or folder.get("path") or "",
                        "default_branch": default, "repo_id": entry.get("id"),
                        "base_branch": self._base(data, sid, name, tree, branch) or default,
                        "can_push": bool(entry.get("can_push"))})
        return out

    def _base(self, data, sid, name, tree="", branch=""):
        chosen = data["bases"].get(str(sid))
        chosen = chosen.get(name.lower()) if isinstance(chosen, dict) else ""
        if not chosen and tree and branch:
            chosen = self._config(tree, f"branch.{branch}.naotaBase")
        return chosen if chosen and valid_branch(chosen) else ""

    def _one(self, sid, brain, name):
        rows = self.session_repos(sid, brain)
        return next((r for r in rows if r["full_name"].lower() == str(name).lower()), None)

    def _order(self, brain, sid, ids):
        """Folders the owner pinned stay in front, repositories follow."""
        repos = {f["id"] for f in self._rows(brain, sid)} | set(ids)
        pinned = [f["id"] for f in self._folders.of_session(brain, sid) if f["id"] not in repos]
        self._folders.set_session(brain, sid, pinned + ids)

    def _need_sid(self, sid):
        if not str(sid or "").strip():
            raise HubError(self._pick("Cuộc chat chưa có mã. Gửi tin đầu rồi gắn kho.",
                                      "This chat has no id yet. Send the first message, then attach."))

    def add(self, brain, sid, name):
        """Attach one more; the ones already there are neither asked about nor touched."""
        self._need_sid(sid)
        have = self.session_repos(sid, brain)
        if any(r["full_name"].lower() == str(name).lower() and r["worktree"] for r in have):
            return have
        entry = self.download(brain, name)
        if not any(r["folder_id"] == entry["folder_id"] and r["worktree"] for r in have):
            self._attach(brain, sid, entry)
        return self.session_repos(sid, brain)

    def _attach(self, brain, sid, entry):
        with self._lock(entry["full_name"]):
            before = [f["id"] for f in self._rows(brain, sid)]
            fid = entry["folder_id"]
            try:
                tree, branch = self._make_tree(brain, sid, entry)
                if fid not in before:
                    self._order(brain, sid, before + [fid])
                self._folders.set_worktree(brain, sid, fid, tree, branch)
            except BaseException:
                self._order(brain, sid, before)
                raise

    def set_all(self, brain, sid, names):
        """The whole list at once: all of it happens or none of it."""
        self._need_sid(sid)
        have = self.session_repos(sid, brain)
        want = {str(n).strip().lower(): str(n).strip() for n in names if str(n).strip()}
        gone = [r for r in have if r["full_name"].lower() not in want]
        for row in gone:
            self._stop_if_risky(row)
        known = {r["full_name"].lower() for r in have}
        entries, added = [self.download(brain, name) for low, name in want.items() if low not in known], []
        try:
            for entry in entries:
                self._attach(brain, sid, entry)
                added.append(entry)
        except BaseException:
            for entry in added:
                self.detach(brain, sid, entry["full_name"], force=True)
            raise
        for row in gone:
            self.detach(brain, sid, row["full_name"])
        rows, rank = self.session_repos(sid, brain), {n: i for i, n in enumerate(want)}
        rows.sort(key=lambda r: rank.get(r["full_name"].lower(), len(rank)))
        self._order(brain, sid, [r["folder_id"] for r in rows])
        return self.session_repos(sid, brain)

    def repair(self, sid, brain):
        """Each turn: worktrees deleted by hand come back, old downloads get a git identity. Returns KH1 rows."""
        rows = self.session_repos(sid, brain)
        for row in rows:
            entry = self.book.entry(brain, row["full_name"])
            if row["worktree"]:
                self.set_identity(row["worktree"])
            elif entry and os.path.isdir(row["clone"]):
                try:
                    self._attach(brain, sid, {**entry, "folder_id": row["folder_id"]})
                except HubError:
                    continue
        return self.session_repos(sid, brain) if any(not r["worktree"] for r in rows) else rows

    def change_base(self, brain, sid, name, branch):
        self._need_sid(sid)
        row = self._one(sid, brain, name)
        if not row:
            raise HubError(self._pick("Kho này không gắn vào cuộc chat.", "This repository is not attached to the chat."))
        if not valid_branch(branch):
            raise HubError(self._pick("Tên nhánh không hợp lệ.", "Invalid branch name."))
        try:
            head = self._api.branch_head(row["full_name"], branch)
        except GitHubError as exc:
            raise HubError(exc.message, "github") from exc
        if not head:
            raise HubError(self._pick("Nhánh này không có trên GitHub: ", "This branch is not on GitHub: ") + branch)
        with self._lock(row["full_name"]):
            if row["worktree"]:
                self._move_base(row, sid, branch)
            self.book.change(lambda data: self.book.set_base(
                data, sid, row["full_name"], branch if branch != row["default_branch"] else ""))
        return self.session_repos(sid, brain)

    # ---- leaving

    def _stop_if_risky(self, row):
        dirty, unpushed = self.risk(row["worktree"]) if row["worktree"] else (0, 0)
        if not dirty and not unpushed:
            return
        kind, count = ("dirty", dirty) if dirty else ("unpushed", unpushed)
        text = self._pick("{n}: còn {c} file sửa chưa lưu ở {p}. Gỡ là mất hẳn phần này.",
                          "{n}: {c} unsaved files in {p}. Detaching loses them for good.") if dirty else self._pick(
            "{n}: còn {c} commit chưa đẩy lên GitHub ở {p}. Gỡ thì chúng vẫn còn trên máy này.",
            "{n}: {c} commits not on GitHub yet in {p}. They stay on this machine after detaching.")
        raise HubError(text.replace("{n}", row["full_name"]).replace("{c}", self.count(count))
                       .replace("{p}", row["worktree"]), "work_at_risk",
                       {"risk": kind, "count": count, "full_name": row["full_name"]})

    def detach(self, brain, sid, name, force=False):
        row = self._one(sid, brain, name)
        if not row:
            return False
        with self._lock(row["full_name"]):
            if not force:
                self._stop_if_risky(row)
            self._drop_tree(row["clone"], row["worktree"])
            self._folders.clear_worktree(brain, sid, row["folder_id"])
            self._order(brain, sid, [f["id"] for f in self._rows(brain, sid) if f["id"] != row["folder_id"]])
            self.book.change(lambda data: self.book.set_base(data, sid, row["full_name"], ""))
        return True

    def forget_session(self, brain, sid):
        """The chat is deleted. Returns the worktrees kept because they still hold work."""
        kept = []
        for row in self.session_repos(sid, brain):
            dirty, unpushed = self.risk(row["worktree"]) if row["worktree"] else (0, 0)
            if dirty or unpushed:
                kept.append({"full_name": row["full_name"], "path": row["worktree"], "dirty": dirty,
                             "unpushed": unpushed})
            else:
                with self._lock(row["full_name"]):
                    self._drop_tree(row["clone"], row["worktree"])
        self._folders.forget_session(sid)
        data, sid = self.book.read(), str(sid)
        if sid in data["bases"] or sid in data["seeded"]:
            def edit(book):
                book["bases"].pop(sid, None)
                book["seeded"].pop(sid, None)
            self.book.change(edit)
        return kept

    def remove(self, brain, name):
        """Take a repository off this machine, unless anything anywhere could be lost."""
        entry = self.book.entry(brain, name)
        if not entry:
            raise HubError(self._pick("Bộ não này không có kho ", "This brain has no repository ") + str(name))
        home, fid, path = entry["brain"], entry.get("folder_id"), str(entry.get("path") or "")
        with self._lock(entry["full_name"]):
            other = any(os.path.normcase(str(r.get("path"))) == os.path.normcase(path)
                        and not self.book.same(r.get("brain"), brain) for r in self.book.read()["repos"])
            sids = list(self._folders.sessions_of(home, fid)) if fid else []
            trees = [t for t in (self._folders.get_worktree(home, s, fid) for s in sids) if t and os.path.isdir(t)]
            here = os.path.isdir(os.path.join(path, ".git"))
            reasons = [self._pick("đang chạy: ", "still running: ") + str(j)
                       for j in self.busy_jobs(brain, entry["full_name"])]
            if here and not other:                          # also worktrees the owner made elsewhere by hand
                trees += [t for t in self._listed_trees(path) if os.path.isdir(t)]
                reasons += self._branches_at_risk(path)
            for tree in {os.path.normcase(os.path.realpath(t)): t for t in trees}.values():
                dirty = self.risk(tree)[0]
                if dirty:
                    reasons.append(self._pick("{c} file sửa chưa lưu ở {p}", "{c} unsaved files in {p}")
                                   .replace("{c}", self.count(dirty)).replace("{p}", tree))
            if reasons:
                raise HubError(self._pick("Chưa gỡ được vì còn việc dở: ", "Not removed, there is unfinished work: ")
                               + "; ".join(reasons), "work_at_risk", {"full_name": entry["full_name"]})
            for tree in trees:
                self._drop_tree(path, tree)
            if not other and inside(path, self._clones) and not remove_tree(path, self._clones):
                raise HubError(self._pick("Có file đang mở nên chưa xoá hết: ", "Some files are in use: ") + path)
            if fid:
                self._folders.remove(home, fid)

            def edit(data):
                data["repos"] = [r for r in data["repos"] if not (
                    str(r["full_name"]).lower() == entry["full_name"].lower() and self.book.same(r.get("brain"), brain))]
                for sid in sids:
                    self.book.set_base(data, sid, entry["full_name"], "")
            self.book.change(edit)
        return entry["full_name"]

    # ---- repositories a project or an assistant brings along

    def prepare(self, brain, names):
        """Before a project keeps its list: every repository is reachable and downloaded."""
        out = []
        for name in dict.fromkeys(str(n).strip() for n in names if str(n).strip()):
            try:
                full = self.download(brain, name)["full_name"]
            except HubError as exc:
                raise HubError(str(exc) if name in str(exc) else f"{name}: {exc}", exc.code, exc.data) from exc
            if full not in out:
                out.append(full)
        return out

    def seeded(self, sid):
        kept = self.book.read()["seeded"].get(str(sid))
        return [str(n) for n in kept] if isinstance(kept, list) else []

    def seed(self, brain, sid, names):
        """Bring listed repositories into the chat, each once ever. A broken one is tried again next turn."""
        out = {"attached": [], "failed": []}
        names = [str(n).strip() for n in names or [] if str(n).strip()]
        if not names or not sid:
            return out
        try:
            done = set(self.seeded(sid))
            todo = [n for n in dict.fromkeys(names) if n.lower() not in done]
            have = {r["full_name"].lower() for r in self.session_repos(sid, brain)} if todo else set()
        except Exception:
            return out
        for name in todo:
            try:
                if name.lower() not in have:
                    self.add(brain, sid, name)
                    out["attached"].append(name)
                self.book.change(lambda data, n=name: self.book.mark_seeded(data, sid, n))
            except Exception as exc:
                text = str(exc) if isinstance(exc, HubError) else self._pick("không gắn được", "could not be attached")
                out["failed"].append({"full_name": name, "error": text})
        return out

    # ---- the ledger for others

    def entry(self, brain, name):
        """KH2."""
        return self.book.entry(brain, name)

    def set_setting(self, brain, name, field, value):
        """KH3. value None drops the field."""
        if field not in SETTINGS:
            raise HubError(self._pick("Ô cài đặt không hợp lệ.", "Unknown setting."))

        def edit(data):
            rows = [r for r in data["repos"] if str(r["full_name"]).lower() == str(name).lower()
                    and self.book.same(r.get("brain"), brain)]
            for row in rows:                    # old ledgers may hold the brain twice: both spellings must agree
                row.pop(field, None)
                if value is not None:
                    row[field] = value
            return dict(rows[0]) if rows else None
        row = self.book.change(edit)
        if row is None:
            raise HubError(self._pick("Bộ não này không có kho ", "This brain has no repository ") + str(name))
        return row

    def local(self, brain):
        out = []
        for row in self.book.of_brain(brain):
            settings, path = self._settings(row), str(row.get("path") or "")
            try:
                chats = len(self._folders.sessions_of(row["brain"], row["folder_id"])) if row.get("folder_id") else 0
            except Exception:
                chats = 0
            out.append({"full_name": row["full_name"], "path": path, "exists": os.path.isdir(path), "chats": chats,
                        "default_branch": row.get("default_branch") or "", "fetched_at": number(row.get("fetched_at")),
                        "auto_merge": settings["auto_merge"], "review": settings["review"]})
        return out
