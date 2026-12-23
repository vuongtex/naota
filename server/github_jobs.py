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
        self.review_gate = None                                                  # XD1, awaited, set by the hub
        self.review_dismissed = None                                            # XD2, awaited, set by the hub
        self._pool = ThreadPoolExecutor(THREADS, thread_name_prefix="github")
        self._books = ThreadPoolExecutor(1, thread_name_prefix="github-ledger")      # one: steps happen in the order asked
        self._loop = self._main = self._wake = self._ready = None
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

    async def ledger(self, func, *args, undo=None, sure=False, **kwargs):
        """One step on the ledger, off the event loop, whole. Cancelled before its turn it never happens. Under way it ends
        by itself, and undo(answer) runs right after it, because the caller can no longer act on the answer.
        sure: it notes something that did happen outside, so it is written in any case."""
        job = self._books.submit(functools.partial(func, *args, **kwargs))
        try:
            answer = asyncio.wrap_future(job)
            return await (asyncio.shield(answer) if sure else answer)
        except asyncio.CancelledError:
            if not sure and not job.cancel() and undo:
                self._later(lambda: job.exception() or undo(job.result()))
            raise

    def _later(self, func, *args):
        """A ledger step nobody waits for, except stop()."""
        self._books.submit(func, *args).add_done_callback(
            lambda job: job.exception() and log.warning("GitHub ledger: %s", self.mask(repr(job.exception()))))

    async def _save(self, row, gate=None, **fields):
        """The next state of a job, judged from `row`. None, and nothing written, when it moved on or was deleted meanwhile."""
        out = await self.ledger(self.store.save_if, row, gate, **fields)
        if not out:
            self._due[(row["sid"], row["full_name"].lower())] = 0        # look again, at what it is now
        return out

    async def _whole(self, job):
        """Goes on when the one who asked leaves; only stop() ends it."""
        return await asyncio.shield(self._spawn(job))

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

    def start(self, first=None):
        """first: a ledger step to take before anything is followed."""
        self._use_loop()
        self._ready = asyncio.Event()
        self._main = asyncio.get_running_loop().create_task(self.run(first))
        return self._main

    async def stop(self):
        tasks = [t for t in (self._main, *self._tasks) if t]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._main = None
        await self.ledger(lambda: None)          # what was under way, or handed in on the way out, is written

    async def run(self, first=None):
        self._use_loop()
        begun = False
        while True:
            try:
                if not begun:
                    if first:
                        await self.ledger(first)
                    await self.recover()
                    begun = True
                await self.tick()
            except Exception:
                log.exception("GitHub loop")
                if self._ready:
                    self._ready.set()            # turns go on, and say themselves what is wrong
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
        rows = await self.ledger(self.store.every, "(pr_number>0 AND integ IN ('pr_open','ready','conflict','merge_failed')) "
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
                self._spawn(self._retry_push(row, again))
            elif self._due.get(key, 0) <= now and (row["pr_number"] or row["post_merge"] == "pending"):
                self._due[key] = now + self._pace(row, now)
                self._spawn(self._visit(row["sid"], row["full_name"]))
        for sid in await self.ledger(self.store.queue_sids):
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
        rows = await self.ledger(self.store.every, "exec='running'")
        lost = await self.ledger(self.store.half_done, "next:")
        if self._ready:
            self._ready.set()                    # what turns write from here on is newer than these rows
        for row in rows:
            sid, name = row["sid"], row["full_name"]
            reason = self._pick("Naota khởi động lại khi đang làm dở. Nhắn một câu để làm tiếp.",
                                "Naota restarted in the middle of this. Send a message to go on.")
            if not self._lock(sid, name).locked() and await self.ledger(self._stopped_half_way, row, reason):
                await self.notify(sid, f"**{name}**\n{reason}", False,
                                  f"notify:stuck:{sid}:{name}:restart:{row['head_sha']}:{int(row['updated_at'])}")
        for key in lost:
            _next, sid, item = key.split(":", 2)
            text = await self.ledger(self._lost_next, key, sid)
            await self._next_not_opened(sid, item, text)

    def _stopped_half_way(self, row, reason):
        """Ledger step. True when the owner has to be told."""
        with self.store.together():
            now = self.store.row(row["sid"], row["full_name"])
            if not now or now["exec"] != "running" or now["updated_at"] != row["updated_at"]:
                return False                     # a turn took it up again
            goes_on = row["integ"] == "merged" or (row["pr_number"] and row["ci"] in ("pending", "running", "none")
                                                   and not row["gate"].get("ship_failed"))
            state = {"exec": "done"} if goes_on else {"exec": "stuck", "stuck_reason": row["stuck_reason"] or reason}
            self.store.save(row["sid"], row["full_name"], **state)
            return not goes_on

    def _lost_next(self, key, sid):
        with self.store.together():
            self.store.mark(key, "lost")
            return self.store.queue_last_started(sid)

    # ---- turns

    async def turn_saved(self, sid, brain, text=""):
        """After every turn of a chat, and after a group finished a job. Never raises, and goes on when the caller leaves."""
        self._use_loop()
        await asyncio.wait([self._spawn(self._turn(sid, brain, text))])

    async def _turn(self, sid, brain, text):
        try:
            repos = await self._run(self.desk.session_repos, sid, brain)
            if not repos:
                return
            if self._ready:
                await self._ready.wait()
            info = await self._session(sid)
            auto, task = str(text or "").startswith(MARK), clean_task(text)
            if auto:
                queued = await self.ledger(self.store.queue_last_started, sid)
                if queued and queued in text:            # the next job the owner lined up is a job of theirs
                    auto, task = False, queued
            elif not task:
                task = clean_task(info.get("task")) or str(info.get("title") or "")
            await asyncio.gather(*(self._ship_turn(sid, brain, r, task, auto, info) for r in repos))
            await self.maybe_next(sid, after_turn=True)
        except Exception as exc:
            log.warning("GitHub after a turn: %s", self.mask(repr(exc)))

    async def _ship_turn(self, sid, brain, repo, task, auto, info):
        name = repo["full_name"]
        async with self._lock(sid, name):                    # a retry under way finishes first, then this turn is seen
            try:
                if not auto:
                    await self.ledger(self.store.save, sid, name, fix_rounds=0)
                await self.ship(sid, brain, repo, task, auto, info)
                self._troubles.pop((str(sid), name), None)
                await self.ledger(self._trouble_over, f"notify:broke:{sid}:{name}")
            except Exception as exc:
                await self._broke(sid, name, exc)

    def _trouble_over(self, key):
        """Ledger step: the next one is news again."""
        if self.store.step(key) is not None:
            self.store.release(key)

    async def _broke(self, sid, name, exc):
        reason = str(exc) if isinstance(exc, HubError) else self._pick("Naota gặp lỗi khi xử lý kho này: ",
                                                                      "Naota hit an error with this repository: ") + repr(exc)
        reason, key, here = self.mask(reason)[:ERROR_CHARS], f"notify:broke:{sid}:{name}", (str(sid), name)
        same = re.sub(r"[0-9a-f]{7,}|\d+", "#", reason)  # ids and times differ from turn to turn, the trouble does not
        try:
            news = await self.ledger(self._new_trouble, sid, name, reason, key, same)
        except Exception as trouble:                     # the ledger itself is broken: all the more reason to speak up
            log.warning("GitHub ledger: %s", self.mask(repr(trouble)))
            news, key = True, ""
        if news and self._troubles.get(here) != same:
            self._troubles[here] = same
            await self.notify(sid, f"**{name}**\n{reason}", False, key, same)

    def _new_trouble(self, sid, name, reason, key, same):
        """Ledger step. True when this trouble was not told yet."""
        with self.store.together():
            self.store.save(sid, name, exec="stuck", stuck_reason=reason)
            if self.store.step(key) == same:
                return False
            self.store.release(key)
            return True

    # ---- telling the owner (TL3)

    async def notify(self, sid, text, good, key="", mark=""):
        mine = told = False
        try:
            if key:
                mine = await self._claim(key, mark)
                if not mine:
                    return
            text = self.mask(text)
            group = await self._app("group_of", sid)
            told = True
            if group:
                await self._app("group_line", group["id"], text)
                await self._app("inbox", sid, text, good)
            else:
                await self._app("tell_owner", sid, text, good)
        except asyncio.CancelledError:
            if mine and not told:
                self._later(self.store.release, key)     # nobody heard it: it may be told after the restart
            raise
        except Exception as exc:
            log.warning("GitHub message not delivered: %s", self.mask(repr(exc)))

    async def _claim(self, key, result=""):
        """True for the first caller only. A caller cancelled before hearing so did nothing: the key is free again."""
        return await self.ledger(self.store.claim, key, result, undo=lambda mine: mine and self._trouble_over(key))

    # ---- fix turns (TL4)

    async def open_fix(self, sid, name, why, detail, kind, key):
        self._use_loop()
        sid, short, asked = str(sid), key[4:] if key.startswith("fix:") else key, False
        answer, row = await self.ledger(self._start_fix, sid, name, why, kind, key, undo=lambda out: self._undo_fix(*out, key))
        if answer == "spent":
            await self.notify(sid, f"**{name}**\n{row['stuck_reason']}", False, "notify:stuck:" + short)
        if answer != "go":
            return False
        text = self.mask(f"{MARK} {why}\nKho {name}, vòng sửa {row['fix_rounds'] + 1}/{ROUNDS}.\n\n{detail}")
        opened = False
        try:
            group = await self._app("group_of", sid)
            asked = True
            if not group:
                opened = await self._app("open_turn", sid, text)
            elif group.get("active"):
                opened = await self._app("give_group", group["id"], text, key)
        except asyncio.CancelledError:
            if not asked:
                self._later(self._undo_fix, answer, row, key)
            raise
        except Exception as exc:
            log.warning("fix turn not opened: %s", self.mask(repr(exc)))
        if opened:
            await self.ledger(self.store.mark, key, "ok", sure=True)
            return True
        reason = f"{why}: " + self._pick("chưa tự mở được lượt sửa. Nhắn một câu trong cuộc này để làm tiếp.",
                                         "a fix turn could not be opened. Send a message in this chat to go on.")
        await self.ledger(self._fix_not_opened, row, key, self.mask(reason), sure=True)
        await self.notify(sid, f"**{name}**\n{reason}\n\n{detail[-TAIL_CHARS:]}", False, "notify:nofix:" + short)
        return False

    def _start_fix(self, sid, name, why, kind, key):
        """Ledger step: ("go", the row before), ("spent", the row now) when out of rounds, ("", None) when there is nothing
        to open: done before, merged or deleted meanwhile, or the owner just let the findings go."""
        store = self.store
        with store.together():
            row = store.row(sid, name)
            if not row or row["integ"] == "merged" or (kind == "review" and not row["gate"].get("review_open")):
                return "", None
            if row["fix_rounds"] >= ROUNDS:
                reason = self._pick("Đã tự sửa {n} vòng mà chưa được: ", "Still failing after {n} fix rounds: ").replace(
                    "{n}", str(ROUNDS)) + why
                return "spent", store.save(sid, name, gate={"stuck_head": row["head_sha"] or None}, exec="stuck",
                                           stuck_reason=self.mask(reason))
            if not store.claim(key, "started"):
                return "", None
            job = dict(row["gate"].get("job") or {})
            job["rounds"] = max(job.get("rounds") or 0, row["fix_rounds"]) + 1
            store.save(sid, name, gate={"fix": {"kind": kind, "head": row["head_sha"]}, "job": job}, exec="running",
                       fix_rounds=row["fix_rounds"] + 1, stuck_reason="")
            return "go", row

    def _round_back(self, row, **fields):
        """A round that did not take place is not counted, unless the owner began something else meanwhile."""
        now = self.store.row(row["sid"], row["full_name"])
        if now and (now["exec"], now["fix_rounds"], now["head_sha"]) == ("running", row["fix_rounds"] + 1, row["head_sha"]):
            self.store.save(row["sid"], row["full_name"], fix_rounds=row["fix_rounds"], **{
                "gate": {"job": row["gate"].get("job")}, **fields})

    def _undo_fix(self, answer, row, key):
        """Ledger step: stopped before anyone was asked, so it is as if it had not begun."""
        if answer == "go":
            with self.store.together():
                self._round_back(row, exec=row["exec"], stuck_reason=row["stuck_reason"],
                                 gate={"job": row["gate"].get("job"), "fix": row["gate"].get("fix")})
                self.store.release(key)

    def _fix_not_opened(self, row, key, reason):
        with self.store.together():
            self._round_back(row, exec="stuck", stuck_reason=reason)
            if key.endswith(":person"):
                self.store.release(key)                  # the owner may press again
            else:
                self.store.mark(key, "not opened")

    # ---- what the owner orders (TL5, TL6)

    def _need_row(self, sid, name, pull=True):
        """Ledger step."""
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

    def _may_merge(self, sid, name):
        """Ledger step."""
        row = self._need_row(sid, name)
        if row["ci"] not in ("green", "no_ci"):
            raise HubError(self._pick("CI chưa xanh nên chưa gộp được.", "CI is not green, so it cannot merge yet."), "ci")
        return row

    async def merge_now(self, sid, name):
        self._use_loop()
        key = (str(sid), str(name).lower())
        if key not in self._merging:                     # taken before anything is read: a second press joins this one
            self._merging[key] = self._spawn(self._human_merge(sid, name))
            self._merging[key].add_done_callback(lambda _t: self._merging.pop(key, None))
        await asyncio.shield(self._merging[key])         # closing the page does not stop a merge
        return await self.ledger(self._need_row_after, sid, name)

    def _need_row_after(self, sid, name):
        """Ledger step: the row to show once the owner's order was carried out; the chat may be gone by now."""
        return self.store.row(sid, name) or self._need_row(sid, name)

    async def push_now(self, sid, name):
        self._use_loop()
        return await self._whole(self._push_again_now(sid, name))

    async def _push_again_now(self, sid, name):
        row = await self.ledger(self._need_row, sid, name, pull=False)
        lock = self._lock(sid, row["full_name"])
        busy = self._pick("Đang đẩy rồi, chờ một chút.", "Already pushing, one moment.")
        if lock.locked():
            raise HubError(busy, "busy")
        repo = await self._repo_of(row)
        if not repo:
            raise HubError(self._pick("Kho này không còn gắn vào cuộc chat.", "This repository is no longer attached."), "detached")
        if lock.locked():                                # someone was faster
            raise HubError(busy, "busy")
        async with lock:
            row = await self.ledger(self._need_row, sid, name, pull=False)
            if row["gate"].get("ship_failed"):
                await self.push_again(row, repo)
            else:
                await self.ship(row["sid"], row["brain"], repo, row["gate"].get("task") or row["title"], False,
                                await self._session(sid))
        row = await self.ledger(self._need_row_after, sid, name)
        if row["exec"] == "stuck":
            raise HubError(row["stuck_reason"] or self._pick("Vẫn chưa đẩy được.", "It still cannot be pushed."), "push")
        return row

    async def rerun_now(self, sid, name):
        self._use_loop()
        return await self._whole(self._rerun_locked(sid, name))

    async def _rerun_locked(self, sid, name):
        row = await self.ledger(self._need_row, sid, name)
        async with self._lock(sid, row["full_name"]):
            return await self._rerun(await self.ledger(self._need_row, sid, name))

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

    def _take_next(self, sid, after_turn):
        """Ledger step: looking and taking are one, so a job starts once and a dropped one never does."""
        store = self.store
        if not store.queue_waiting(sid):
            return None
        with store.together():
            waiting, rows = store.queue_waiting(sid), store.rows(sid)
            merged = [r for r in rows if r["integ"] == "merged"]
            if not waiting or any(r["integ"] != "merged" and (r["pr_number"] or r["exec"] in ("running", "stuck")) for r in rows) \
                    or any(r["post_merge"] in ("pending", "red") for r in merged):
                return None
            last = max([r["gate"].get("merged_at") or r["updated_at"] for r in merged], default=0)
            if not after_turn and last < waiting[0]["created_at"]:
                return None                              # lined up during a turn that has yet to end
            if not store.queue_move(sid, waiting[0]["id"], "started"):
                return None
            store.claim(f"next:{sid}:{waiting[0]['id']}", "started")
            return waiting[0]

    def _next_back(self, sid, item):
        """Ledger step: stopped before anyone was asked, so it is still waiting."""
        if item:
            with self.store.together():
                self.store.queue_back(sid, item["id"])
                self.store.release(f"next:{sid}:{item['id']}")

    async def maybe_next(self, sid, after_turn=False):
        """Start the next job once every pull request is merged and the base branch did not turn red."""
        item = await self.ledger(self._take_next, sid, after_turn, undo=lambda out: self._next_back(sid, out))
        if not item:
            return
        key, asked = f"next:{sid}:{item['id']}", False
        text, opened = f"{MARK} Việc kế tiếp chủ đã giao:\n{item['text']}", False
        try:
            group = await self._app("group_of", sid)
            asked = True
            if not group:
                opened = await self._app("open_turn", sid, text)
            elif group.get("active"):
                opened = await self._app("give_group", group["id"], text, key)
        except asyncio.CancelledError:
            if not asked:
                self._later(self._next_back, sid, item)
            raise
        except Exception as exc:
            log.warning("next job not opened: %s", self.mask(repr(exc)))
        await self.ledger(self.store.mark, key, "ok" if opened else "not opened", sure=True)
        if not opened:
            await self._next_not_opened(sid, item["id"], item["text"])

    async def _next_not_opened(self, sid, item, text):
        names = ", ".join(f"**{r['full_name']}**" for r in await self.ledger(self.store.rows, sid))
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
        """TL2. Ledger step."""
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
        """The chat was deleted. Ledger step."""
        self.store.forget(sid)

    async def _github(self, func, *args):
        """An API call whose failure becomes a sentence for the owner."""
        try:
            return await self._run(func, *args)
        except GitHubError as exc:
            raise HubError(exc.message, "github", {"status": exc.status}) from exc
