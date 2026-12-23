"""Following a pull request: CI, whose fault a red one is, conflicts, the merge, what comes after.
A base class of JobRunner. Every method here runs with the job's lock held."""
import asyncio
import re

from github_ci import RED, CANCELLED, error_line, gather, machine_broke, that_count, verdict
from github_common import (BUSY_WAITS, FRESH_S, NAME_CHARS, TAIL_CHARS, TURN_CHARS, GitHubError, HubError,
                           listed)

APPEAR_S = 180           # imposed: this long without any check means the repository has no CI
SLOW_S = 3600            # imposed: CI longer than this is reported
EARLY_S = 600            # imposed: the first ten minutes, when GitHub is asked often. An old answer counts as late until then
RED_JOBS = TURN_CHARS // TAIL_CHARS      # 5 logs, all that one fix turn holds (imposed: at least 3)


class Follow:
    async def look(self, sid, name):
        """Ask GitHub where the pull request is and take the next step."""
        row = await self.ledger(self.store.row, sid, name)
        if not row:
            return
        if row["integ"] == "merged":
            await self._after_merge(row)
            return
        if not row["pr_number"]:
            return
        try:
            pull = await self._run(self.api.pull, name, row["pr_number"])
            if pull.get("merged") or pull.get("merged_at"):
                await self._merged(row, str(pull.get("merge_commit_sha") or ""))
                return
            if pull.get("state") == "closed":
                await self._closed(row)
                return
            head = str((pull.get("head") or {}).get("sha") or "")
            if head and head != row["head_sha"]:
                row = await self._new_head(row, head)
                if not row:
                    return
            if pull.get("mergeable") is False and pull.get("mergeable_state") == "dirty":
                await self._conflict(row)
                return
            if row["integ"] == "conflict":
                row = await self._save(row, integ="pr_open", exec="done", stuck_reason="")
                if not row:
                    return
            items, required = await self._checks(row, row["head_sha"], row["base_branch"])
            await self._judge(row, pull, items, required)
        except GitHubError:
            return                               # GitHub is silent: everything stays, the next round asks again

    async def _checks(self, row, sha, base):
        name = row["full_name"]
        runs, states = await asyncio.gather(self._run(self.api.check_runs, name, sha),
                                            self._run(self.api.statuses, name, sha))
        key, now = (name.lower(), base), self._clock()
        kept = self._required.get(key)
        if base and not (kept and 0 <= now - kept[0] < FRESH_S):
            kept = self._required[key] = (now, await self._run(self.api.required_checks, name, base))
        return gather(runs, states), kept[1] if base else None

    async def _new_head(self, row, head):
        """Someone pushed: start over with that commit. None while GitHub merely lags behind our own push."""
        name, now = row["full_name"], self._clock()
        repo = await self._repo_of(row)
        if repo and now - row["pushed_at"] < EARLY_S and not (await self._run(
                self.desk.git.plain, repo["worktree"], ["merge-base", "--is-ancestor", head, row["head_sha"]], check=False)).code:
            return None
        ours = row["gate"].get("updating")
        row = await self._save(row, head_sha=head, pushed_at=now, ci="pending", checks_summary=[], rerun_used=0,
                               integ="pr_open", gate={"ci_since": now, "reruns": None, "rerun_ids": None, "updating": None,
                                                      "hub_tip": head if ours else None})
        if row and repo:
            try:
                await self._run(self.desk.sync, repo, row["branch"])
            except HubError:
                pass
        return row

    async def _closed(self, row):
        reason = self._pick("PR đã bị đóng trên GitHub mà chưa gộp. Việc sau đẩy lên sẽ mở PR mới.",
                            "The pull request was closed on GitHub without merging. The next push opens a new one.")
        row = await self._save(row, integ="no_pr", exec="stuck", stuck_reason=reason, ci="none",
                               gate={"closed_head": row["gate"].get("passed") or row["head_sha"], "ship_failed": None})
        if row:
            await self.notify(row["sid"], f"**{row['full_name']}**\n{reason}", False,
                              f"notify:closed:{row['sid']}:{row['full_name']}:{row['pr_number']}")

    # ---- the verdict

    async def _judge(self, row, pull, items, required):
        sid, name, gate, now = row["sid"], row["full_name"], row["gate"], self._clock()
        since = gate.get("ci_since") or row["pushed_at"]
        old = set(gate.get("rerun_ids") or [])
        for item in items:                       # asked to run again: its old result no longer counts
            if item["job_id"] in old and now - since < EARLY_S:
                item.update(status="running", conclusion="")
        result = verdict(items, required)
        if (result == "pending" and not items or result == "no_ci") and now - since >= APPEAR_S:
            result = "no_ci"
        elif result == "no_ci":
            result = "pending"
        await self.ledger(self.store.keep_checks, name, row["head_sha"], items)
        shown = [{"name": i["name"], "conclusion": i["conclusion"] or i["status"], "url": i["url"]} for i in items]
        row = await self._save(row, ci=result, checks_summary=shown)
        if not row:
            return
        tail = f"{sid}:{name}:{row['head_sha']}"
        again = f":rerun{gate['reruns']}" if gate.get("reruns") else ""
        if result in ("pending", "running"):
            if now - since >= SLOW_S and row["exec"] != "stuck":
                reason = self._pick("CI chạy quá 60 phút chưa xong. Xem trên GitHub.",
                                    "CI has been running for over 60 minutes. Have a look on GitHub.")
                if await self._save(row, exec="stuck", stuck_reason=reason, gate={"slow": row["head_sha"]}):
                    await self.notify(sid, f"**{name}**\n{reason}", False, f"notify:slow:{tail}{again}")
            return
        if gate.get("slow"):
            row = await self._save(row, exec="done", stuck_reason="", gate={"slow": None})
            if not row:
                return
        job = dict(gate.get("job") or {})
        if "first" not in job:
            job["first"] = result == "green" and (job.get("pushes") or 1) == 1
            row = await self._save(row, gate={"job": job})
            if not row:
                return
        if gate.get("stuck_head") == row["head_sha"]:
            return                               # out of rounds on this commit: only the owner moves it on
        if result == "red":
            await self._red(row, that_count(items, required), again)
        elif result == "cancelled":
            reason = self._pick("CI bị huỷ giữa chừng. Cần thì bảo Naota chạy lại CI.",
                                "CI was cancelled. Ask Naota to run it again if needed.")
            if await self._save(row, exec="stuck", stuck_reason=reason):
                await self.notify(sid, f"**{name}**\n{reason}", False, f"notify:cancel:{tail}{again}")
        elif result == "no_ci":
            if row["integ"] != "merge_failed" and not await self._save(row, exec="done", integ="pr_open", stuck_reason=""):
                return
            await self.notify(sid, f"**{name}**\n" + self._pick(
                "Kho này không có CI nên Naota không tự gộp. Xem PR rồi bấm Gộp: ",
                "This repository has no CI, so Naota does not merge by itself. Look at the PR, then press Merge it: ") + row["pr_url"],
                True, f"notify:noci:{tail}")
        else:
            await self._green(row, pull)

    # ---- red

    async def _red(self, row, items, again):
        sid, name, head = row["sid"], row["full_name"], row["head_sha"]
        key = f"fix:{sid}:{name}:ci:{head}{again}"
        if await self.ledger(self.store.step, key) is not None:
            return
        failing = [i for i in items if i["conclusion"] in RED]
        names = listed(i["name"] for i in failing)
        tail = f"{sid}:{name}:{head}{again}"
        if await self._base_is_red_too(row, failing):
            reason = self._pick("CI đỏ, nhưng nhánh gốc {b} cũng đỏ đúng các kiểm này ({c}) nên không phải lỗi của việc "
                                "đang làm. Naota dừng, không sửa lan.",
                                "CI is red, but {b} fails the same checks ({c}), so this job did not cause it. Naota stops here.")
            reason = reason.replace("{b}", row["base_branch"]).replace("{c}", names)
            if await self._save(row, exec="stuck", stuck_reason=reason):
                await self.notify(sid, f"**{name}**\n{reason}", False, f"notify:basered:{tail}")
            return
        parts, broken_machine, line = [], [], ""
        for item in failing[:RED_JOBS]:
            if not item["job_id"]:
                parts.append(f"### {item['name']}\nKhông phải việc của GitHub Actions nên không có nhật ký. Xem: {item['url']}")
                broken_machine.append(False)
                continue
            try:
                text = await self._run(self.api.job_log, name, item["job_id"])
                broken_machine.append(not text.strip() or machine_broke(text))
                line = line or error_line(text)
                parts.append(f"### {item['name']}\n```\n{self.mask(text)[-TAIL_CHARS:]}\n```")
            except GitHubError as exc:
                broken_machine.append(exc.status in (404, 410))
                parts.append(f"### {item['name']}\n" + (
                    "Việc này không hề chạy nên không có nhật ký." if exc.status in (404, 410) else
                    "Không đọc được nhật ký: tài khoản GitHub thiếu quyền Actions. Đừng đoán lỗi trong mã; tái hiện trên máy "
                    "hoặc nói chủ cấp quyền." if exc.status in (401, 403) else
                    f"Tải nhật ký không được ({exc.message}). Đừng đoán lỗi trong mã, hãy tái hiện trên máy."))
        if all(broken_machine) and len(failing) <= RED_JOBS and not again and not row["rerun_used"]:
            if await self._claim(f"rerun:{sid}:{name}:{head}", "started"):
                try:
                    await self._run_again(row, failing, rerun_used=1)
                    return
                except GitHubError as exc:
                    parts.append(f"Máy chạy CI hỏng nhưng không tự chạy lại được: {exc.message}")
        if not await self._save(row, gate={"red_note": {"what": ("CI " + names)[:NAME_CHARS], "line": self.mask(line), "head": head}}):
            return
        await self.notify(sid, f"**{name}**\n" + self._pick("CI đỏ: ", "CI is red: ") + names, False, f"notify:red:{tail}")
        await self.open_fix(sid, name, self._pick("CI đỏ: ", "CI is red: ") + names, "\n\n".join(parts) + "\n\n" + self.HOW_TO_FIX,
                            "ci", key)

    async def _base_is_red_too(self, row, failing):
        base = row["base_branch"]
        try:
            sha = await self._run(self.api.branch_head, row["full_name"], base) if base else ""
            if not sha:
                return False
            items, _req = await self._checks(row, sha, base)
        except GitHubError:
            return False
        red = {i["name"] for i in items if i["conclusion"] in RED}
        return bool(failing) and {i["name"] for i in failing} <= red

    async def _run_again(self, row, items, cells=None, **fields):
        """The row afterwards, None when it moved on meanwhile."""
        ids = [i["job_id"] for i in items if i["job_id"]]
        for job in ids:
            await self._run(self.api.rerun_job, row["full_name"], job)
        now = self._clock()
        return await self._save(row, ci="pending", exec="done", stuck_reason="", sure=True, **fields,
                                gate={"rerun_ids": ids, "ci_since": now, **(cells or {})})

    async def _rerun(self, row):
        """The owner asked for CI again: what follows is a new result with its own messages and fix turns."""
        sid, name = row["sid"], row["full_name"]
        if row["ci"] in ("pending", "running"):
            raise HubError(self._pick("CI còn đang chạy.", "CI is still running."), "ci")
        try:
            items, _req = await self._checks(row, row["head_sha"], row["base_branch"])
            bad = [i for i in items if i["conclusion"] in RED | CANCELLED and i["job_id"]]
            if any(i["status"] != "completed" for i in items):
                raise HubError(self._pick("CI còn đang chạy.", "CI is still running."), "ci")
            if not bad:
                raise HubError(self._pick("Không có việc kiểm nào đỏ hay bị huỷ để chạy lại.",
                                          "No failed or cancelled check can be run again."), "ci")
            now = await self._run_again(row, bad, {"reruns": (row["gate"].get("reruns") or 0) + 1, "stuck_head": None},
                                        fix_rounds=0, rerun_used=1)
        except GitHubError as exc:
            text = self._pick("Tài khoản GitHub thiếu quyền Actions (đọc và ghi) nên không chạy lại được.",
                              "The GitHub account lacks the Actions permission (read and write).")
            raise HubError(text if exc.status == 403 else exc.message, "github") from exc
        row = now or await self.ledger(self._need_row, sid, name)
        self._due[(sid, name.lower())] = 0
        return row, [i["name"] for i in bad]

    # ---- green

    async def _green(self, row, pull):
        sid, name, head = row["sid"], row["full_name"], row["head_sha"]
        note = row["gate"].get("red_note")
        if isinstance(note, dict):
            repo = await self._repo_of(row)
            await self._run(self._lesson_fixed, row, repo["worktree"] if repo else ".", note if repo else {**note, "head": ""}, head)
            row = await self._save(row, gate={"red_note": None})
            if not row:
                return
        if pull.get("draft"):
            try:
                await self._run(self.api.mark_ready, row["pr_node_id"] or pull.get("node_id"))
                pull = await self._run(self.api.pull, name, row["pr_number"])
            except GitHubError as exc:
                await self._cannot_merge(row, exc.message)
                return
        review = await self.review_gate(sid, name)
        if review["state"] == "reviewing":
            return
        settings = self.settings(await self._run(self.desk.entry, row["brain"], name))
        if row["integ"] == "merge_failed":
            return                               # told already; a new commit or the owner starts it again
        if review["state"] == "held":
            if row["exec"] != "running":         # the owner ordered the fix: that turn is still under way
                await self._save(row, exec="done", integ="ready", stuck_reason="")
            return
        reasons = self.for_the_owner(row, settings)
        state = pull.get("mergeable_state")
        if state == "behind" and not reasons:
            await self._update_branch(row)
            return
        if state == "blocked":
            reasons.append(self._pick("kho còn đòi điều kiện khác, thường là người duyệt",
                                      "the repository asks for more, usually an approving review"))
        row = await self._save(row, exec="done", integ="ready", stuck_reason="")
        if not row:
            return
        if reasons:
            await self.notify(sid, f"**{name}**\n" + self._pick("CI xanh. Naota chưa tự gộp vì ", "CI is green. Naota did not merge because ")
                              + "; ".join(reasons) + f".\n{row['pr_url']}", True, f"notify:green:{sid}:{name}:{head}")
            return
        if pull.get("mergeable") is None or pull.get("draft"):       # GitHub is still working it out
            self._due[(sid, name.lower())] = 0
            return
        try:
            await self._merge(row)
        except HubError:
            pass                                 # already told, or looked at again soon

    def for_the_owner(self, row, settings):
        """Why only a person may merge this one; empty when Naota may."""
        reasons = []
        if not settings["auto_merge"]:
            reasons.append(self._pick("tự gộp đang tắt cho kho này", "merging by itself is off for this repository"))
        if row["merge_block"]:
            what = listed(f"{b.get('path')} ({b.get('kind')})" for b in row["merge_block"])
            reasons.append(self._pick("có thay đổi cần người xem: ", "changes that need a look: ") + what)
        if row["ci"] == "no_ci":
            reasons.append(self._pick("kho này không có CI", "this repository has no CI"))
        return reasons

    async def _update_branch(self, row):
        sid, name, head = row["sid"], row["full_name"], row["head_sha"]
        key = f"update:{name}:{head}"
        if not await self._claim(key, "started") and key in self._retried:
            return
        self._retried.add(key)                   # a mark left by an earlier run is tried once more: GitHub checks the head
        row = await self._save(row, gate={"updating": head})
        if not row:
            return
        try:
            await self._run(self.api.update_branch, name, row["pr_number"], head)
        except GitHubError as exc:
            if exc.status and exc.status < 500:
                await self._cannot_merge(row, exc.message)
            return
        await self._save(row, ci="pending", gate={"ci_since": self._clock()})
        await self.notify(sid, f"**{name}**\n" + self._pick("Nhánh gốc có mã mới, đã nhờ GitHub cập nhật nhánh, CI chạy lại.",
                                                        "The base branch moved on, GitHub is updating ours, CI runs again."),
                          True, f"notify:update:{sid}:{name}:{head}")

    async def _conflict(self, row):
        """Two people changed the same lines: have everything here, then one fix turn joins them."""
        sid, name, head = row["sid"], row["full_name"], row["head_sha"]
        key, base = f"fix:{sid}:{name}:conflict:{head}", row["base_branch"]
        if await self.ledger(self.store.step, key) is not None:
            return
        row = await self._save(row, integ="conflict")
        if not row:
            return
        repo = await self._repo_of(row)
        try:
            if not repo:
                raise HubError(self._pick("kho không còn gắn vào cuộc này", "the repository is no longer attached"))
            await self._run(self.desk.ready_to_merge, repo, f"refs/remotes/origin/{base}")
        except HubError as exc:
            reason = self._pick("PR xung đột với nhánh gốc, chưa tải được nhánh gốc về nên sẽ thử lại: ",
                                "The PR conflicts with its base; the base could not be fetched, trying again: ") + str(exc)
            if await self._save(row, exec="stuck", stuck_reason=self.mask(reason)):
                await self.notify(sid, f"**{name}**\n{reason}", False, f"notify:conflict-wait:{sid}:{name}:{head}")
            return
        await self.notify(sid, f"**{name}**\n" + self._pick("PR xung đột với nhánh gốc, Naota mở lượt gộp lại.",
                                                        "The PR conflicts with its base, Naota opens a turn to join them."),
                          False, f"notify:conflict:{sid}:{name}:{head}")
        await self.open_fix(sid, name, self._pick("PR xung đột với nhánh gốc ", "The PR conflicts with ") + base,
                            f"Trong thư mục của kho, chạy: git merge origin/{base}\nMọi thứ cần đã có sẵn trên máy. Xử lý từng "
                            "chỗ xung đột sao cho giữ ý của cả hai bên, chạy lại bài kiểm, rồi commit phần gộp. Không bỏ bài "
                            "kiểm, không sửa file CI. Không tự đẩy.", "conflict", key)

    # ---- merging

    async def _cannot_merge(self, row, text):
        sid, name = row["sid"], row["full_name"]
        reason = self.mask(self._pick("Chưa gộp được, GitHub nói: ", "Not merged, GitHub says: ") + text)
        if await self._save(row, integ="merge_failed", exec="stuck", stuck_reason=reason):
            await self.notify(sid, f"**{name}**\n{reason}", False, f"notify:mergefail:{sid}:{name}:{row['head_sha']}")
        return reason

    def _start_merge(self, row, key):
        """Ledger step: the row as it is now, None when it is no longer the one that was judged."""
        with self.store.together():
            row = self.store.save_if(row)
            if row:
                self.store.claim(key, "started")
            return row

    async def _owner_objects(self, row):
        """Asked again right before the merge: the switch may have been turned, or a review begun, since the verdict."""
        review = await self.review_gate(row["sid"], row["full_name"])
        entry = await self._run(self.desk.entry, row["brain"], row["full_name"])
        return review["state"] != "clear" or self.for_the_owner(row, self.settings(entry))

    async def _merge(self, row, person=False):
        """Merge exactly the commit that was judged. Raises HubError when it did not happen."""
        name, head, number = row["full_name"], row["head_sha"], row["pr_number"]
        async with self._repo_locks.setdefault(name.lower(), asyncio.Lock()):
            key = f"merge:{name}:{head}"
            entry = await self._run(self.desk.entry, row["brain"], name) or {}
            seen, row = row, await self.ledger(self._start_merge, row, key)
            if not row or not person and await self._owner_objects(row):
                if row:
                    await self.ledger(self.store.release, key)
                self._due[(seen["sid"], name.lower())] = 0
                raise HubError(self._pick("Việc này vừa có thay đổi, Naota xem lại rồi mới gộp.",
                                          "This job just changed, Naota looks at it again before merging."), "moved")
            methods = [m for m in entry.get("merge_methods") or [] if m in ("squash", "merge", "rebase")]
            text, waits = "", list(BUSY_WAITS)
            queue = methods or ["squash", "merge", "rebase"]
            while queue:
                try:
                    done = await self._run(self.api.merge, name, number, head, queue[0])
                    await self.ledger(self.store.mark, key, "ok", sure=True)
                    await self._merged(row, str(done.get("sha") or ""))
                    return
                except GitHubError as exc:
                    text = exc.message
                    if exc.status == 409:        # the branch moved: CI decides again
                        await self.ledger(self.store.release, key)
                        self._due[(row["sid"], name.lower())] = 0
                        await self._save(row, ci="pending", integ="pr_open", gate={"ci_since": self._clock()})
                        raise HubError(self._pick("Nhánh vừa có commit mới, chờ CI lại.",
                                                  "The branch just got a new commit, waiting for CI."), "moved") from exc
                    if exc.status == 0 or exc.status >= 500:       # it may have worked all the same
                        try:
                            pull = await self._run(self.api.pull, name, number)
                        except GitHubError:
                            raise HubError(text, "github") from exc
                        if pull.get("merged") or pull.get("merged_at"):
                            await self._merged(row, str(pull.get("merge_commit_sha") or ""))
                            return
                        raise HubError(text, "github") from exc
                    if re.search("base branch was modified", text, re.I) and waits:
                        await asyncio.sleep(waits.pop(0))
                        continue
                    if exc.status != 405:
                        break
                    queue = queue[1:]
            await self.ledger(self.store.mark, key, "failed")
            raise HubError(await self._cannot_merge(row, text), "merge")

    async def _human_merge(self, sid, name):
        name = (await self.ledger(self._may_merge, sid, name))["full_name"]
        async with self._lock(sid, name):
            row = await self.ledger(self._may_merge, sid, name)       # CI may have started over while this waited
            pull = await self._github(self.api.pull, name, row["pr_number"])
            if pull.get("merged"):
                await self._merged(row, str(pull.get("merge_commit_sha") or ""))
                return
            head = str((pull.get("head") or {}).get("sha") or "")
            if head and head != row["head_sha"]:
                await self._new_head(row, head)
                raise HubError(self._pick("Nhánh vừa có commit mới, chờ CI xong rồi gộp.",
                                          "The branch just got a new commit, wait for its CI."), "moved")
            if pull.get("draft"):
                await self._github(self.api.mark_ready, row["pr_node_id"] or pull.get("node_id"))
            await self._merge(row, person=True)

    def _note_merge(self, row, sha):
        """Ledger step: merged and counted, both or neither. None when it was noted before or the chat is gone."""
        sid, name, now, store = row["sid"], row["full_name"], self._clock(), self.store
        with store.together():
            before = store.row(sid, name)
            if not before or before["integ"] == "merged":
                return None
            row = store.save(sid, name, integ="merged", merged_sha=sha, exec="done", stuck_reason="",
                             post_merge="pending" if sha else "", gate={
                                 "merged_at": now, "ship_failed": None, "stuck_head": None, "red_mark": None, "fix": None})
            if store.claim(f"metric:{sid}:{name}:{row['pr_number']}"):
                job, found = before["gate"].get("job") or {}, before["gate"].get("review_found")
                first = job["first"] if "first" in job else row["ci"] == "green" and not row["fix_rounds"] and not row["rerun_used"]
                store.add_metric(row, first, max(job.get("rounds") or 0, row["fix_rounds"]),
                                 found if isinstance(found, int) else 0, max(0, now - (row["created_at"] or now)))
            return row

    async def _merged(self, row, sha):
        row = await self.ledger(self._note_merge, row, sha, sure=True)
        if not row:
            return
        sid, name = row["sid"], row["full_name"]
        self._due[(sid, name.lower())] = 0
        await self.notify(sid, f"**{name}**\n" + self._pick("Đã gộp vào ", "Merged into ") + f"{row['base_branch']}.\n{row['pr_url']}",
                          True, f"notify:merged:{sid}:{name}:{row['pr_number']}")
        repo = await self._repo_of(row)
        if repo and not (await self._session(sid)).get("busy"):      # never move files under a running turn
            try:
                await self._run(self.desk.start_over, row["brain"], repo, sid, row["pr_number"], row["head_sha"])
            except HubError:
                pass                             # the next job then starts from the old branch and is carried over

    async def _after_merge(self, row):
        """Checks of the base branch after the merge; red ones keep the next job waiting."""
        if row["post_merge"] != "pending":
            return
        sid, name, age = row["sid"], row["full_name"], self._clock() - (row["gate"].get("merged_at") or row["updated_at"])
        try:
            items, _req = await self._checks(row, row["merged_sha"], "")
        except GitHubError:
            return
        result = verdict(items)
        if result in ("pending", "running"):
            if age < (SLOW_S if items else APPEAR_S):
                return
            result = ""
        if result == "red":
            if not await self._save(row, post_merge="red"):
                return
            names = ", ".join(i["name"] for i in items if i["conclusion"] in RED)
            await self.notify(sid, f"**{name}**\n" + self._pick(
                "Đã gộp, nhưng kiểm trên nhánh gốc sau khi gộp bị đỏ ({c}). Việc kế tiếp tạm dừng.",
                "Merged, but checks on the base branch turned red ({c}). The next job waits.").replace("{c}", names),
                False, f"notify:postred:{sid}:{name}:{row['merged_sha']}")
            return
        await self._save(row, post_merge="green" if result == "green" else "")
        await self.maybe_next(sid)
