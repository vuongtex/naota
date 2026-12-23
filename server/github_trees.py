"""Git work on downloads and on the one worktree each chat has. A base class of RepoDesk."""
import os

from github_common import HubError, inside, remove_tree, session_key

HEADS = "+refs/heads/*:refs/remotes/origin/*"     # spelled out: the repository's own refspec is not trusted


class WorkTrees:
    """Uses self.git, self.book, self._folders, self._pick, self._trees and self._lock of RepoDesk."""

    def fetch(self, folder):
        return self.git.with_token(folder, ["fetch", "--prune", "origin", HEADS])

    def fetch_objects(self, folder, revs):
        """Bring in every file of these commits, so later git commands need neither network nor token."""
        listed = self.git.plain(folder, ["rev-list", "--objects", "--no-walk", "--missing=print", *revs])
        missing = [line[1:] for line in listed.out.splitlines() if line.startswith("?")]
        if missing:
            self.git.with_token(folder, ["-c", "fetch.negotiationAlgorithm=noop", "fetch", "--no-recurse-submodules",
                                         "--no-tags", "--no-write-fetch-head", "--filter=blob:none", "origin",
                                         "--stdin"], data="\n".join(missing) + "\n")

    def _listed_trees(self, clone):
        """{real path: branch} of every worktree git knows, also those deleted by hand."""
        out, path = {}, ""
        for line in self.git.plain(clone, ["worktree", "list", "--porcelain"]).out.splitlines():
            if line.startswith("worktree "):
                path = os.path.normcase(os.path.realpath(line[9:]))
                out[path] = ""
            elif line.startswith("branch refs/heads/"):
                out[path] = line[18:]
        return out

    def _config(self, folder, key):
        return self.git.plain(folder, ["config", "--get", key], check=False).out.strip()

    def _own_commits(self, folder, rev, base):
        """Commits the base branch does not have; -1 when that cannot be told."""
        found = self.git.plain(folder, ["rev-list", "--count", rev, "--not", f"refs/remotes/origin/{base}"], check=False)
        return int(found.out) if found.out.strip().isdigit() else -1

    def _pick_branch(self, clone, sid, base, used, resume=True):
        """(name, keep): the branch this chat still has work on, else a free name for a new one."""
        found = self.git.plain(clone, ["for-each-ref", "--sort=-committerdate", "--format=%(refname:short)",
                                       "refs/heads/naota/"]).out.splitlines()
        key, free = session_key(sid), [b for b in found if b not in used]
        owner = {b: self._config(clone, f"branch.{b}.naotaSession") for b in free}
        for branch in free if resume else []:
            mine = owner[branch] == str(sid) or (not owner[branch] and branch == f"naota/{key}")
            if mine and self._own_commits(clone, branch, base):
                return branch, True
        turn, name = 1, f"naota/{key}"
        while name in found and not (owner.get(name) in ("", str(sid)) and self._own_commits(clone, name, base) == 0):
            turn += 1
            name = f"naota/{key}-{turn}"
        return name, False

    def _make_tree(self, brain, sid, entry):
        clone, name = entry["path"], entry["full_name"]
        known = self._folders.get_worktree(brain, sid, entry["folder_id"]) or ""
        if known and os.path.isfile(os.path.join(known, ".git")):
            return known, self._folders.current_branch(known) or ""
        listed = self._listed_trees(clone)
        key, turn = f"gh-{entry.get('id')}-{session_key(sid)}", 1
        path = known if known and inside(known, self._trees) else os.path.join(self._trees, key)
        while os.path.isfile(os.path.join(path, ".git")):          # left behind by a deleted chat
            branch = listed.get(os.path.normcase(os.path.realpath(path)), "")
            if branch and self._config(clone, f"branch.{branch}.naotaSession") == str(sid):
                return path, branch
            turn += 1
            path = os.path.join(self._trees, f"{key}-{turn}")
        lost = listed.get(os.path.normcase(os.path.realpath(path)), "")
        self.git.plain(clone, ["worktree", "prune"])
        base = self._base(self.book.read(), sid, name) or entry["default_branch"]
        in_use = {b for p, b in listed.items() if b and os.path.isdir(p)}
        branch, keep = (lost, True) if lost and lost not in in_use else self._pick_branch(clone, sid, base, in_use)
        os.makedirs(self._trees, exist_ok=True)
        if not remove_tree(path, self._trees):
            raise HubError(self._pick("Không dọn được thư mục làm việc cũ: ", "Cannot clear the old folder: ") + path)
        try:
            self.git.with_token(clone, ["worktree", "add", *(
                [path, branch] if keep else ["--no-track", "-B", branch, path, f"origin/{base}"])])
        except BaseException:
            remove_tree(path, self._trees)
            self.git.plain(clone, ["worktree", "prune"], check=False)
            raise
        self._label(clone, branch, sid, base, only_new=keep)
        self.set_identity(path)
        return path, branch

    def _label(self, folder, branch, sid, base, only_new=False):
        for key, value in (("naotaBase", base), ("naotaSession", str(sid))):
            if not (only_new and self._config(folder, f"branch.{branch}.{key}")):
                self.git.plain(folder, ["config", f"branch.{branch}.{key}", value])

    def _move_base(self, row, sid, branch):
        tree = row["worktree"]
        dirty, own = self.risk(tree)[0], self._own_commits(tree, "HEAD", row["base_branch"])
        if dirty or own:
            raise HubError(self._pick(
                "Chưa đổi nhánh được: cuộc này còn {a} file sửa chưa lưu và {b} commit riêng. "
                "Gộp hoặc bỏ phần đó trước, hay mở cuộc chat mới.",
                "The branch cannot change yet: this chat has {a} unsaved files and {b} commits of its own. "
                "Merge or drop them first, or open a new chat.")
                .replace("{a}", self.count(dirty)).replace("{b}", self.count(own)), "work_in_progress")
        self.fetch(tree)
        self.git.with_token(tree, ["reset", "--hard", f"origin/{branch}"])
        if row["branch"]:
            self._label(tree, row["branch"], sid, branch)

    @staticmethod
    def count(value):
        return "?" if value < 0 else str(value)

    def risk(self, tree):
        """(unsaved files, commits GitHub does not have); -1 is "could not tell", which counts as work."""
        status = self.git.inspect(tree, ["status", "--porcelain", "-z", "--untracked-files=normal",
                                         "--ignore-submodules=none"], check=False)
        ahead = self.git.plain(tree, ["rev-list", "--count", "HEAD", "--not", "--remotes=origin"], check=False)
        dirty = -1 if status.code else len([p for p in status.out.split("\0") if p])
        return dirty, int(ahead.out) if not ahead.code and ahead.out.strip().isdigit() else -1

    def _drop_tree(self, clone, tree):
        if tree and inside(tree, self._trees):              # the owner's own folders are never touched
            if os.path.isdir(clone):
                self.git.plain(clone, ["worktree", "remove", "--force", "--force", tree], check=False)
            remove_tree(tree, self._trees)
        if os.path.isdir(clone):
            self.git.plain(clone, ["worktree", "prune"], check=False)

    def _branches_at_risk(self, clone):
        found = self.git.plain(clone, ["for-each-ref", "--format=%(refname)", "refs/heads/", "refs/stash"], check=False)
        if found.code:
            return [self._pick("không đọc được kho ở ", "cannot read the repository in ") + clone]
        tips = {r: r.replace("refs/heads/", "").replace("refs/stash", "git stash") for r in found.out.splitlines()}
        out = []
        for ref, label in tips.items():
            count = self.git.plain(clone, ["rev-list", "--count", ref, "--not", "--remotes=origin"],
                                   check=False).out.strip()
            if count != "0":
                out.append(self._pick("{c} commit chưa đẩy ở nhánh {b}", "{c} unpushed commits on {b}")
                           .replace("{c}", count or "?").replace("{b}", label))
        for tree, branch in self._listed_trees(clone).items():
            if not branch and os.path.isdir(tree) and self.risk(tree)[1]:      # a detached HEAD has no branch above
                out.append(self._pick("commit chưa đẩy ở ", "unpushed commits in ") + tree)
        return out

    # ---- moves the job runner needs

    def sync(self, row, branch):
        """Fast-forward a clean worktree to its branch on GitHub. False when it could not move."""
        self.fetch(row["clone"])
        if self.risk(row["worktree"])[0]:
            return False
        return self.git.with_token(row["worktree"], ["merge", "--ff-only", f"origin/{branch}"], check=False).code == 0

    def ready_to_merge(self, row, rev):
        """Have rev here with every file a merge of it into the worktree may need."""
        self.fetch(row["clone"])
        common = self.git.plain(row["worktree"], ["merge-base", "--all", "HEAD", rev], check=False).out.split()
        self.fetch_objects(row["worktree"], ["HEAD", rev, *common])

    def start_over(self, brain, row, sid, number, head):
        """After a merge: a clean worktree moves to a new branch from the newest base. False when left alone."""
        with self._lock(row["full_name"]):
            tree, old, base = row["worktree"], row["branch"], f"refs/remotes/origin/{row['base_branch']}"
            self.fetch(row["clone"])                        # the pull request keeps its head after the branch is gone
            self.git.with_token(row["clone"], ["fetch", "origin", f"refs/pull/{int(number)}/head"], check=False)
            here = not self.git.plain(tree, ["cat-file", "-e", f"{head}^{{commit}}"], check=False).code
            left = self.git.plain(tree, ["rev-list", "--count", "HEAD", "--not", base, *([head] if here else [])],
                                  check=False)
            if self.risk(tree)[0] or left.out.strip() != "0":
                return False
            branch, _keep = self._pick_branch(row["clone"], sid, row["base_branch"],
                                              set(self._listed_trees(row["clone"]).values()), resume=False)
            self.git.with_token(tree, ["checkout", "--no-track", "-B", branch, base])
            self._label(tree, branch, sid, row["base_branch"])
            if old:                                         # merged: its commits live on in the base branch
                self.git.plain(tree, ["branch", "-D", old], check=False)
            self._folders.set_worktree(brain, sid, row["folder_id"], tree, branch)
            return True
