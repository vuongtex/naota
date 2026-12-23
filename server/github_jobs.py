"""The job runner's public face: turns come in, a loop follows every job until it is merged."""
import asyncio
import functools
import inspect
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor

from github_common import ERROR_CHARS, MARK, TAIL_CHARS, GitHubError, HubError
from github_follow import EARLY_S, Follow
from github_ship import Ship
from github_words import NEXT_CHARS, add_lesson, clean_task, lesson_path, read_lessons

ROUNDS = 3               # imposed: fix turns per job
TICK = 3                 # s between looks at the ledger; with FAST it stays inside the imposed 30 s
FAST, SLOW = 20, 110     # s between questions to GitHub: the imposed 30 and 120 less TICK and 7 for a slow connection
DAY = 86400
OLD = 1080               # s between questions after a day of waiting: 500 such chats stay within GitHub's 5,000 an hour
THREADS = 32             # 8 chats of 2 repositories, each with its two questions about checks at once
log = logging.getLogger("naota.github")


class JobRunner(Ship, Follow):
    """app, review_gate and the rest are listed in cach-noi.md."""

    def __init__(self, store, desk, api, checker, settings, app, pick, mask_secrets=lambda t: t, clock=time.time):
        self.store, self.desk, self.api, self.checker = store, desk, api, checker
        self.settings, self.app, self._pick, self._clock = settings, app, pick, clock
        self._mask_secrets = mask_secrets
        self.review_gate = lambda sid, name: {"state": "clear", "count": 0}      # XD1, set by the hub
        self.review_dismissed = None                                            # XD2, awaited, set by the hub
        self._pool = ThreadPoolExecutor(THREADS, thread_name_prefix="github")
        self._loop = self._main = self._wake = None
        self._locks, self._repo_locks, self._merging, self._due = {}, {}, {}, {}
        self._tasks, self._required, self._retried = set(), {}, set()
        self._reconnected, self._troubles = False, {}

    # ---- plumbing

    def _use_loop(self):
        loop = asyncio.get_running_loop()
        if loop is not self._loop:
            self._loop, self._wake = loop, asyncio.Event()
            self._locks, self._repo_locks, self._merging, self._tasks = {}, {}, {}, set()

    async def _run(self, func, *args, **kwargs):
        return await asyncio.get_running_loop().run_in_executor(self._pool, functools.partial(func, *args, **kwargs))

    async def _app(self, name, *args):
        """A call into the app: plain ones run in a thread, async ones here."""
        func = getattr(self.app, name)
        out = func(*args) if inspect.iscoroutinefunction(func) else await self._run(func, *args)
        return await out if inspect.isawaitable(out) else out

    def _spawn(self, job):
        task = asyncio.get_running_loop().create_task(job)
        self._tasks.add(task)
        task.add_done_callback(self._ended)
        return task

    def _ended(self, task):
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() and not isinstance(task.exception(), HubError):
            log.warning("GitHub job failed: %s", self.mask(repr(task.exception())))

    def _lock(self, sid, name):
        return self._locks.setdefault((str(sid), name.lower()), asyncio.Lock())

    def mask(self, text):
        text = self.desk.git.mask(text)
        try:
            return self._mask_secrets(text)
        except Exception:
            return "***"

    def _wake_up(self):
        """From any thread, also before the loop runs."""
        try:
            self._loop.call_soon_threadsafe(self._wake.set)
        except (AttributeError, RuntimeError):
            pass

    async def _session(self, sid):
        try:
            return await self._app("session", sid) or {}
        except Exception:
            return {}

    async def _repo_of(self, row):
        """The chat's folder for this job, or None when it was detached."""
        rows = await self._run(self.desk.session_repos, row["sid"], row["brain"])
        return next((r for r in rows if r["full_name"].lower() == row["full_name"].lower() and r["worktree"]), None)

    # ---- the loop

    def start(self):
        self._use_loop()
        self._main = asyncio.get_running_loop().create_task(self.run())
        return self._main

    async def stop(self):
        tasks = [t for t in (self._main, *self._tasks) if t]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._main = None

    async def run(self):
        self._use_loop()
        await self.recover()
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("GitHub loop")
            try:
                await asyncio.wait_for(self._wake.wait(), TICK)
            except asyncio.TimeoutError:
                pass
            self._wake.clear()

    async def settle(self):
        """Wait for everything already begun."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)
            await asyncio.sleep(0)               # finished tasks leave the set only when the loop turns

    async def tick(self):
        """Start whatever is due, each repository on its own; nothing here waits for them."""
        self._use_loop()
        now, again = self._clock(), self._reconnected
        self._reconnected = False
        rows = await self._run(self.store.every, "(pr_number>0 AND integ IN ('pr_open','ready','conflict','merge_failed')) "
                                                 "OR post_merge='pending' OR gate LIKE '%ship_failed%'")
        for row in rows:
            key = (row["sid"], row["full_name"].lower())
            if self._lock(*key).locked():
                self._reconnected = self._reconnected or (again and "ship_failed" in row["gate"])
                continue
            debt = row["gate"].get("ship_failed")
            debt = debt if isinstance(debt, dict) else None
            next_at = (debt or {}).get("next_at") or 0
            if debt and (again or 0 < next_at <= now):
                self._spawn(self._retry_push(row))
            elif self._due.get(key, 0) <= now and (row["pr_number"] or row["post_merge"] == "pending"):
                self._due[key] = now + self._pace(row, now)
                self._spawn(self._visit(row["sid"], row["full_name"]))
        for sid in await self._run(self.store.queue_sids):
            self._spawn(self.maybe_next(sid))

    @staticmethod
    def _pace(row, now):
        gate = row["gate"]
        age = now - max(row["pushed_at"], gate.get("ci_since") or 0, gate.get("merged_at") or 0)
        if age < EARLY_S:
            return FAST
        waiting = row["ci"] in ("pending", "running") or row["post_merge"] == "pending"
        return SLOW if waiting or age < DAY else OLD

    async def _visit(self, sid, name):
        async with self._lock(sid, name):
            await self.look(sid, name)

    async def recover(self):
        """After a restart no turn is running: whatever claimed to be under way is told to the owner."""
        for row in await self._run(self.store.every, "exec='running'"):
            sid, name = row["sid"], row["full_name"]
            if row["integ"] == "merged" or (row["pr_number"] and row["ci"] in ("pending", "running", "none")
                                            and not row["gate"].get("ship_failed")):
                self.store.save(sid, name, exec="done")
                continue
            reason = self._pick("Naota khởi động lại khi đang làm dở. Nhắn một câu để làm tiếp.",
                                "Naota restarted in the middle of this. Send a message to go on.")
            self.store.save(sid, name, exec="stuck", stuck_reason=row["stuck_reason"] or reason)
            await self.notify(sid, f"**{name}**\n{reason}", False,
                              f"notify:stuck:{sid}:{name}:restart:{row['head_sha']}:{int(row['updated_at'])}")
        for key in await self._run(self.store.half_done, "next:"):
            self.store.mark(key, "lost")
            _next, sid, item = key.split(":", 2)
            await self._next_not_opened(sid, item, self.store.queue_last_started(sid))

    # ---- turns

    async def turn_saved(self, sid, brain, text=""):
        """After every turn of a chat, and after a group finished a job. Never raises."""
        try:
            self._use_loop()
            repos = await self._run(self.desk.session_repos, sid, brain)
            if not repos:
                return
            info = await self._session(sid)
            auto, task = str(text or "").startswith(MARK), clean_task(text)
            if auto:
                queued = self.store.queue_last_started(sid)
                if queued and queued in text:            # the next job the owner lined up is a job of theirs
                    auto, task = False, queued
            elif not task:
                task = clean_task(info.get("task")) or str(info.get("title") or "")
            done = await asyncio.gather(*(self._ship_turn(sid, brain, r, task, auto, info) for r in repos),
                                        return_exceptions=True)
            for repo, out in zip(repos, done):
                if isinstance(out, Exception):
                    await self._broke(sid, repo["full_name"], out)
                elif self._troubles.pop((str(sid), repo["full_name"]), None) or self.store.step(
                        f"notify:broke:{sid}:{repo['full_name']}"):
                    self.store.release(f"notify:broke:{sid}:{repo['full_name']}")      # over: the next one is news again
            await self.maybe_next(sid, after_turn=True)
        except Exception as exc:
            log.warning("GitHub after a turn: %s", self.mask(repr(exc)))

    async def _broke(self, sid, name, exc):
        reason = str(exc) if isinstance(exc, HubError) else self._pick("Naota gặp lỗi khi xử lý kho này: ",
                                                                      "Naota hit an error with this repository: ") + repr(exc)
        reason = self.mask(reason)[:ERROR_CHARS]
        try:
            self.store.save(sid, name, exec="stuck", stuck_reason=reason)
            told = self.store.step(f"notify:broke:{sid}:{name}")
        except Exception:                                # the ledger itself is broken: all the more reason to speak up
            told = None
        same = re.sub(r"[0-9a-f]{7,}|\d+", "#", reason)  # ids and times differ from turn to turn, the trouble does not
        if same in (told, self._troubles.get((str(sid), name))):
            return
        self._troubles[(str(sid), name)] = same
        try:
            self.store.release(f"notify:broke:{sid}:{name}")
            self.store.claim(f"notify:broke:{sid}:{name}", same)
        except Exception as exc:
            log.warning("GitHub ledger: %s", self.mask(repr(exc)))
        await self.notify(sid, f"**{name}**\n{reason}", False)

    async def _ship_turn(self, sid, brain, repo, task, auto, info):
        async with self._lock(sid, repo["full_name"]):       # a retry under way finishes first, then this turn is seen
            if not auto and self.store.row(sid, repo["full_name"]):
                self.store.save(sid, repo["full_name"], fix_rounds=0)
            await self.ship(sid, brain, repo, task, auto, info)

    # ---- telling the owner (TL3)

    async def notify(self, sid, text, good, key=""):
        try:
            if key and not self.store.claim(key):
                return
            text = self.mask(text)
            group = await self._app("group_of", sid)
            if group:
                await self._app("group_line", group["id"], text)
                await self._app("inbox", sid, text, good)
            else:
                await self._app("tell_owner", sid, text, good)
        except Exception as exc:
            log.warning("GitHub message not delivered: %s", self.mask(repr(exc)))

    # ---- fix turns (TL4)

    async def open_fix(self, sid, name, why, detail, kind, key):
        self._use_loop()
        row, C, K = self.store.row(sid, name), str(sid), name
        if not row:
            return False
        short = key[4:] if key.startswith("fix:") else key
        if row["fix_rounds"] >= ROUNDS:
            reason = self._pick("Đã tự sửa {n} vòng mà chưa được: ", "Still failing after {n} fix rounds: ").replace(
                "{n}", str(ROUNDS)) + why
            self.store.save(C, K, gate={"stuck_head": row["head_sha"] or None}, exec="stuck", stuck_reason=self.mask(reason))
            await self.notify(C, f"**{K}**\n{reason}", False, "notify:stuck:" + short)
            return False
        if not self.store.claim(key, "started"):
            return False
        round_no, job = row["fix_rounds"] + 1, dict(row["gate"].get("job") or {})
        before = (row["exec"], row["stuck_reason"], job)
        job = {**job, "rounds": max(job.get("rounds") or 0, row["fix_rounds"]) + 1}
        self.store.save(C, K, gate={"fix": {"kind": kind, "head": row["head_sha"]}, "job": job}, exec="running",
                        fix_rounds=round_no, stuck_reason="")
        text = self.mask(f"{MARK} {why}\nKho {K}, vòng sửa {round_no}/{ROUNDS}.\n\n{detail}")
        opened = False
        try:
            group = await self._app("group_of", C)
            if not group:
                opened = await self._app("open_turn", C, text)
            elif group.get("active"):
                opened = await self._app("give_group", group["id"], text, key)
        except Exception as exc:
            log.warning("fix turn not opened: %s", self.mask(repr(exc)))
        if opened:
            self.store.mark(key, "ok")
            return True
        reason = self._pick("chưa tự mở được lượt sửa. Nhắn một câu trong cuộc này để làm tiếp.",
                            "a fix turn could not be opened. Send a message in this chat to go on.")
        self.store.save(C, K, gate={"job": before[2] or None}, exec="stuck", fix_rounds=row["fix_rounds"],
                        stuck_reason=self.mask(f"{why}: {reason}"))
        if key.endswith(":person"):
            self.store.release(key)                      # the owner may press again
        else:
            self.store.mark(key, "not opened")
        await self.notify(C, f"**{K}**\n{why}: {reason}\n\n{detail[-TAIL_CHARS:]}", False, "notify:nofix:" + short)
        return False

    # ---- what the owner orders (TL5, TL6)

    def _need_row(self, sid, name, pull=True):
        row = self.store.row(sid, name)
        if not row or (pull and not row["pr_number"]):
            raise HubError(self._pick("Kho này chưa có PR nào trong cuộc chat.", "This repository has no pull request here yet.")
                           if row else self._pick("Cuộc này chưa có việc GitHub cho kho đó.",
                                                  "This chat has no GitHub job for that repository yet."), "no_job")
        if row["integ"] == "merged":
            raise HubError(self._pick("PR này đã gộp rồi.", "This pull request is already merged."), "merged")
        return row

    def is_merging(self, sid, name):
        return (str(sid), str(name).lower()) in self._merging

    async def merge_now(self, sid, name):
        self._use_loop()
        key = (str(sid), str(name).lower())
        if key not in self._merging:
            row = self._need_row(sid, name)
            if row["ci"] not in ("green", "no_ci"):
                raise HubError(self._pick("CI chưa xanh nên chưa gộp được.", "CI is not green, so it cannot merge yet."), "ci")
            self._merging[key] = self._spawn(self._human_merge(row))
            self._merging[key].add_done_callback(lambda _t: self._merging.pop(key, None))
        await asyncio.shield(self._merging[key])         # closing the page does not stop a merge
        return self.store.row(sid, name)

    async def push_now(self, sid, name):
        self._use_loop()
        row = self._need_row(sid, name, pull=False)
        if self._lock(sid, row["full_name"]).locked():
            raise HubError(self._pick("Đang đẩy rồi, chờ một chút.", "Already pushing, one moment."), "busy")
        repo = await self._repo_of(row)
        if not repo:
            raise HubError(self._pick("Kho này không còn gắn vào cuộc chat.", "This repository is no longer attached."), "detached")
        async with self._lock(sid, row["full_name"]):
            if row["gate"].get("ship_failed"):
                await self.push_again(row, repo)
            else:
                await self.ship(row["sid"], row["brain"], repo, row["gate"].get("task") or row["title"], False,
                                await self._session(sid))
        row = self.store.row(sid, name) or row
        if row["exec"] == "stuck":
            raise HubError(row["stuck_reason"] or self._pick("Vẫn chưa đẩy được.", "It still cannot be pushed."), "push")
        return row

    async def rerun_now(self, sid, name):
        self._use_loop()
        row = self._need_row(sid, name)
        async with self._lock(sid, row["full_name"]):
            return await self._rerun(self._need_row(sid, name))

    # ---- next jobs (TL7)

    def queue_add(self, sid, text):
        text = str(text or "").strip()
        if not text:
            raise ValueError(self._pick("Chưa có nội dung việc kế tiếp.", "The next job has no text."))
        if not self.store.rows(sid) and not self.desk.session_repos(sid, (self.app.session(sid) or {}).get("brain") or ""):
            raise ValueError(self._pick("Cuộc chat này không gắn kho GitHub nào.", "This chat has no GitHub repository."))
        return self.store.queue_add(sid, text[:NEXT_CHARS])

    def queue_cancel(self, sid, item):
        try:
            return self.store.queue_move(sid, int(item), "cancelled")
        except (TypeError, ValueError):
            return False

    def queue_list(self, sid):
        return [{"id": q["id"], "text": q["text"]} for q in self.store.queue_waiting(sid)]

    async def maybe_next(self, sid, after_turn=False):
        """Start the next job once every pull request is merged and the base branch did not turn red."""
        waiting = self.store.queue_waiting(sid)
        if not waiting:
            return
        rows = self.store.rows(sid)
        merged = [r for r in rows if r["integ"] == "merged"]
        if any(r["integ"] != "merged" and (r["pr_number"] or r["exec"] in ("running", "stuck")) for r in rows) \
                or any(r["post_merge"] in ("pending", "red") for r in merged):
            return
        last = max([r["gate"].get("merged_at") or r["updated_at"] for r in merged], default=0)
        if not after_turn and last < waiting[0]["created_at"]:
            return                                       # lined up during a turn that has yet to end
        item = waiting[0]
        if not self.store.queue_move(sid, item["id"], "started"):
            return
        key = f"next:{sid}:{item['id']}"
        self.store.claim(key, "started")
        text, opened = f"{MARK} Việc kế tiếp chủ đã giao:\n{item['text']}", False
        try:
            group = await self._app("group_of", sid)
            if not group:
                opened = await self._app("open_turn", sid, text)
            elif group.get("active"):
                opened = await self._app("give_group", group["id"], text, key)
        except Exception as exc:
            log.warning("next job not opened: %s", self.mask(repr(exc)))
        self.store.mark(key, "ok" if opened else "not opened")
        if not opened:
            await self._next_not_opened(sid, item["id"], item["text"])

    async def _next_not_opened(self, sid, item, text):
        names = ", ".join(f"**{r['full_name']}**" for r in self.store.rows(sid))
        await self.notify(sid, (names and names + "\n") + self._pick("Tới việc kế tiếp nhưng chưa tự mở được lượt. Nhắn lại câu này để làm: ",
                                          "It is time for the next job, but no turn could be opened. Send this to start: ")
                          + text, False, f"notify:next:{item}")

    # ---- small doors for the other parts

    def recheck(self, sid, name):
        """TL8."""
        self._due[(str(sid), str(name).lower())] = 0
        self._wake_up()

    def connected(self):
        """TL12."""
        self._reconnected = True
        self._wake_up()

    def patch_review(self, sid, name, cells):
        """TL2."""
        cells = {k: v for k, v in cells.items() if k == "reviewer" or k.startswith("review")}
        return self.store.save(sid, name, gate=cells)

    def lessons(self, brain, name):
        """TL10."""
        try:
            return read_lessons(lesson_path(self.app.brain_dir(brain), name))
        except Exception:
            return []

    def _learn(self, row, text):
        try:
            add_lesson(lesson_path(self.app.brain_dir(row["brain"]), row["full_name"]), self.mask(text))
        except Exception as exc:
            log.warning("lesson not kept: %s", self.mask(repr(exc)))

    def users_of(self, brain, name):
        """TL11."""
        rows = self.store.every("full_name=? COLLATE NOCASE AND integ<>'merged' AND (exec='running' OR "
                                "(pr_number>0 AND ci IN ('pending','running')))", (str(name),))
        return [r["title"] or r["branch"] or r["sid"] for r in rows if self.desk.book.same(r["brain"], brain)]

    def forget(self, sid):
        """The chat was deleted."""
        self.store.forget(sid)

    async def _github(self, func, *args):
        """An API call whose failure becomes a sentence for the owner."""
        try:
            return await self._run(func, *args)
        except GitHubError as exc:
            raise HubError(exc.message, "github", {"status": exc.status}) from exc
