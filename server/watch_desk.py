"""Watch web pages for the owner: keep the list, visit on time, speak only when it matters."""
import asyncio
import contextvars
import hashlib
import json
import logging
import math
import threading
import time
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import money_text
import page_diff
import page_fetch
import page_report
import page_text
import watch_alert
from fill_text import fill
from watch_store import WatchStore
from web_address import PageError, without_password

log = logging.getLogger("naota.watch")

KINDS = ("change", "contains", "price_below")
MIN_MINUTES, MAX_MINUTES, USUAL_MINUTES = 5, 7 * 24 * 60, 60     # imposed
STRIKES = 5                   # imposed; the pauses before it are 2, 4, 8, 16 minutes
TICK = 5
SLOTS = 6
HOLD_SECONDS = 120            # after an accident of our own, such as a locked database
VISIT_SECONDS = 150
ERROR_CHARS = 500


class WatchError(ValueError):
    """A sentence for the owner about a request that cannot be done."""


class Visit:
    """What one look at a page brought back."""

    def __init__(self, url="", text="", error="", login="", signed_out=False):
        self.url, self.text, self.error, self.login, self.signed_out = url, text, error, login, signed_out


def minutes(value):
    try:
        number = float(value)
        return USUAL_MINUTES if math.isnan(number) else int(min(MAX_MINUTES, max(MIN_MINUTES, number)))
    except (TypeError, ValueError, OverflowError):
        return USUAL_MINUTES


def _truth(value):
    return value.strip().lower() in ("1", "true", "yes", "on") if isinstance(value, str) else bool(value)


def _one_line(value):
    return " ".join(str(value or "").split())


def _same_value(kind, a, b):
    if kind == "price_below":
        return money_text.read_threshold(a) == money_text.read_threshold(b)
    a, b = (unicodedata.normalize("NFC", _one_line(v)).casefold() for v in (a, b))
    return kind == "change" or a == b


def public_view(row):
    view = {name: value for name, value in row.items() if name != "lines_json"}
    view["summarize"], view["matched"] = bool(row["summarize"]), bool(row["matched"])
    view["status"] = "active" if row["status"] == "active" else "paused"
    return view


class WatchDesk:
    """All parts from outside are handed in; see cach-noi.md for each one."""

    def __init__(self, *, state_dir, brain_root, send, words, pick, find_login=None, open_with_login=None,
                 ask_ai=None, missing_channels=None, ledger=None, current_chat=None,
                 check_address=page_fetch.approve_async, load_page=page_fetch.load_page, clock=time.time):
        self.store = WatchStore(state_dir)
        self.brain_root, self.send, self.words, self.pick = brain_root, send, words, pick
        self.find_login, self.open_with_login, self.ask_ai = find_login, open_with_login, ask_ai
        self.missing_channels, self.ledger, self.current_chat = missing_channels, ledger, current_chat
        self.check_address, self.load_page, self.clock = check_address, load_page, clock
        # The shared pool may be full of hung name lookups; the database must not wait for them.
        self._pool = ThreadPoolExecutor(4, thread_name_prefix="watch")
        self._guard = threading.Lock()
        self._busy = {}               # id -> True once the owner touched it during the visit
        self._held = {}               # id -> do not try again before
        self._visits, self._telling = set(), set()
        self._loop_task = self._wake = None

    # ---- the list -------------------------------------------------------------------------

    def _run(self, function, *args):
        here = contextvars.copy_context()     # it knows the language of whoever is asking
        return asyncio.get_running_loop().run_in_executor(self._pool, here.run, function, *args)

    def _say(self, key, **values):
        return fill(self.words(key), **values)

    async def root_of(self, brain):
        try:
            root = await watch_alert.call(self.brain_root, brain or "brain")
        except Exception:
            root = None
        if not root:
            raise WatchError(self.pick("Không tìm thấy bộ não này.", "This brain was not found."))
        return str(root)

    async def list(self, brain=None):
        root = await self.root_of(brain) if brain else None
        return [public_view(row) for row in await self._run(self.store.list, root)]

    async def channels_missing(self):
        """Which outside channels are missing, in words; "" when the owner can be reached."""
        if self.missing_channels is None:
            return ""
        try:
            enough, missing = await watch_alert.call(self.missing_channels)
            return "" if enough else str(missing or "?")
        except Exception:
            log.warning("could not ask which channels are missing", exc_info=True)
            return ""

    async def create(self, *, brain=None, url="", cond="change", value="", title="", interval_min=None,
                     owner_chat="", summarize=False, login_id=""):
        """Check everything the owner typed, then add the watch. Returns its public view."""
        root = await self.root_of(brain)
        cond, value, url = _one_line(cond) or "change", str(value or "").strip(), str(url or "").strip()
        if cond not in KINDS:
            raise WatchError(self._say("ww.e.cond"))
        if cond == "contains" and not value:
            raise WatchError(self._say("ww.e.phrase"))
        if cond == "price_below" and money_text.read_threshold(value) is None:
            raise WatchError(self._say("ww.e.price"))
        value = "" if cond == "change" else value
        try:
            await watch_alert.call(self.check_address, url)
        except PageError as err:
            raise WatchError(str(err)) from None
        login = await self._login_id(url, _one_line(login_id))
        now = self.clock()
        fields = {
            "brain": root, "url": url, "cond": cond, "value": value,
            "title": _one_line(title)[:watch_alert.TITLE_CHARS] or urlsplit(url).hostname or "web",
            "interval_min": minutes(interval_min), "owner_chat": str(owner_chat or "").strip(),
            "summarize": int(_truth(summarize)), "login_id": login, "status": "active", "next_at": now,
            "created_at": now}
        row, added = await self._run(self.store.add, fields, lambda twin: (
            twin["url"].strip() == url and _same_value(cond, twin["value"], value)))
        if not added:
            raise WatchError(self._say("ww.e.same", id=row["id"]))
        self._hurry()
        return public_view(row)

    async def _login_id(self, url, wanted):
        if not wanted:
            return ""
        found = {}
        if self.find_login is not None:
            try:
                found = await watch_alert.call(self.find_login, url, wanted) or {}
            except Exception as err:
                found = {"error": str(err)}
        if not found.get("id"):
            raise WatchError(found.get("error") or self._say("ww.e.logins"))
        return str(found["id"])

    # ---- what the owner can do ------------------------------------------------------------

    async def act(self, watch_id, action, brain=None):
        """pause, resume, delete or check_now. brain limits it to the watches of one brain.

        check_now adds "result": alerted, quiet, baseline, failed, busy or dropped."""
        watch_id = str(watch_id or "")
        root = await self.root_of(brain) if brain is not None else None

        def mine(row):
            return root is None or row["brain"] == root

        def resumed(row):
            return {"status": "active", "failures": 0, "last_error": "", "next_at": self.clock()} if mine(row) else None

        if action not in ("pause", "resume", "delete", "check_now"):
            raise WatchError(self._say("ww.e.action"))
        if action == "delete":
            row = await self._run(self.store.get, watch_id)
            row = row if row and mine(row) and await self._run(self.store.delete, watch_id) else None
        else:
            decide = resumed if action != "pause" else lambda row: {"status": "paused"} if mine(row) else None
            row = await self._run(self.store.update, watch_id, decide)
        if row is None:
            raise WatchError(self._say("ww.e.missing"))
        self._touch(watch_id)
        self._hurry()
        if action == "delete":
            return {"id": watch_id, "deleted": True}
        if action != "check_now":
            return public_view(row)
        # Its own task: a closed browser tab must not stop a visit half way.
        result = await asyncio.shield(self._start(watch_id))
        row = await self._run(self.store.get, watch_id)
        return {**(public_view(row) if row else {"id": watch_id, "deleted": True}), "result": result}

    def _touch(self, watch_id):
        with self._guard:
            self._held.pop(watch_id, None)
            if watch_id in self._busy:
                self._busy[watch_id] = True

    # ---- the rounds -----------------------------------------------------------------------

    def start(self):
        """Begin the rounds. Calling it again changes nothing."""
        if self._loop_task is None or self._loop_task.done():
            self._wake = asyncio.Event()
            self._loop_task = asyncio.get_running_loop().create_task(self._rounds())

    def _hurry(self):
        if self._wake is not None:
            self._wake.set()

    async def stop(self):
        """End the rounds. A message already on its way gets a moment to leave."""
        loop_task, self._loop_task = self._loop_task, None
        ending = [t for t in self._visits if t not in self._telling]
        for task in [loop_task, *ending]:
            if task is not None:
                task.cancel()
        if self._telling:
            await asyncio.wait(set(self._telling), timeout=TICK)
        left = [t for t in [loop_task, *ending, *self._telling] if t is not None]
        for task in left:
            task.cancel()
        if left:
            await asyncio.wait(left, timeout=TICK)
        await self._run(self.store.close)

    async def _rounds(self):
        while True:
            self._wake.clear()
            try:
                await self.round()
            except Exception:
                log.exception("a round of page watching failed")
                await asyncio.sleep(TICK)
            try:
                await asyncio.wait_for(self._wake.wait(), TICK)
            except asyncio.TimeoutError:
                pass

    async def round(self):
        """Start the visits that are due, as far as there are free slots. Returns the tasks."""
        now = self.clock()
        with self._guard:
            self._held = {k: t for k, t in self._held.items() if t > now}
            away = set(self._busy) | set(self._held)
        free = SLOTS - len(self._visits)
        if free <= 0:
            return []
        due = await self._run(self.store.due, now, free + len(away))
        return [self._start(row["id"]) for row in due if row["id"] not in away][:free]

    def _start(self, watch_id):
        task = asyncio.get_running_loop().create_task(self._visit(watch_id))
        self._visits.add(task)

        def ended(_):
            self._visits.discard(task)
            self._telling.discard(task)
            self._hurry()             # a slot is free
        task.add_done_callback(ended)
        return task

    async def _visit(self, watch_id):
        """One complete visit of one watch; only one at a time for each."""
        with self._guard:
            if watch_id in self._busy:
                return "busy"
            self._busy[watch_id] = False
        try:
            row = await self._run(self.store.get, watch_id, True)
            if row is None or row["status"] != "active":
                return "dropped"
            visit = await self._look(row)
            self._telling.add(asyncio.current_task())
            result, message = await self._run(self._settle, row, visit)
            if message is not None:
                await self._tell(row, message)
            return result
        except Exception:
            log.exception("page watch %s failed", watch_id)
            with self._guard:
                self._held[watch_id] = self.clock() + HOLD_SECONDS
            return "failed"
        finally:
            with self._guard:
                self._busy.pop(watch_id, None)

    async def _look(self, row):
        """Load the page, with the owner's account when the watch has one."""
        try:
            if not row["login_id"]:
                page = await watch_alert.bounded(watch_alert.call(self.load_page, row["url"]), VISIT_SECONDS)
                return Visit(page["url"], page["text"])
            if self.open_with_login is None:
                return Visit(error=self._say("ww.e.logins"))
            page = await watch_alert.bounded(
                watch_alert.call(self.open_with_login, row["url"], row["login_id"]), VISIT_SECONDS)
            login = page.get("login") or row["login_id"]
            login = login.get("name") or row["login_id"] if isinstance(login, dict) else str(login)
            if page.get("ok"):
                return Visit(page.get("final_url") or row["url"], page.get("text") or "")
            return Visit(error=str(page.get("error") or self._say("ww.e.logins")), login=login,
                         signed_out=bool(page.get("signed_out")))
        except PageError as err:
            return Visit(error=str(err))
        except asyncio.TimeoutError:
            return Visit(error=self._say("ww.e.load", why=self.pick("quá giờ", "timed out")))
        except Exception as err:
            log.warning("page watch %s could not load: %s", row["id"], type(err).__name__)
            return Visit(error=self._say("ww.e.load", why=type(err).__name__))

    # ---- judging a visit (worker threads) --------------------------------------------------

    def _settle(self, row, visit):
        """Judge a visit and store the outcome: (result, message or None).

        Stored before anything is sent: a crash in between loses one message, never doubles it."""
        fields, message = ({}, None) if visit.error else self._judge(row, visit)
        if "last_error" in fields:    # the watch itself cannot be judged
            visit, fields = Visit(error=fields["last_error"]), {}
        made = [message]
        url = visit.url or without_password(row["url"])

        def outcome(fresh):
            now = self.clock()
            if fresh["status"] != "active":
                return None           # paused meanwhile: the owner's word stands
            every = {"last_at": now, **fields}
            if visit.error:
                with self._guard:
                    if self._busy.get(row["id"]):
                        return None   # this failure is older than the owner's restart
                every.update(self._strike(fresh, visit, url, now, made))
            else:
                every.update(failures=0, last_error="", checks=fresh["checks"] + 1, timeless_hash="",
                             next_at=now + 60 * minutes(fresh["interval_min"]))
            if made[0]:
                every.update(alert_seq=fresh["alert_seq"] + 1, last_alert=made[0].kept(), last_alert_at=now)
            return every

        if self.store.update(row["id"], outcome) is None:
            return "dropped", None
        if visit.error:
            return "failed", made[0]
        return ("alerted" if message else "quiet" if row["last_hash"] else "baseline"), message

    def _strike(self, fresh, visit, url, now, made):
        failures = fresh["failures"] + 1
        fields = {"failures": failures, "last_error": visit.error[:ERROR_CHARS]}
        if visit.signed_out:
            made[0] = watch_alert.signed_out_message(fresh, visit.login, url, self.words)
        elif failures >= STRIKES:
            made[0] = watch_alert.failing_message(fresh, fields["last_error"], failures, url, self.words)
        else:
            return {**fields, "next_at": now + 60 * 2 ** failures}
        return {**fields, "status": "paused", "fail_streak": fresh["fail_streak"] + 1}

    def _judge(self, row, visit):
        """Fields to store for a page that loaded, and the message if there is news."""
        lines, pick = page_text.stored_lines(visit.text), self.pick
        mark = hashlib.sha256("\n".join(lines).encode("utf-8", "replace")).hexdigest()[:16]
        if row["cond"] == "change":
            fields = {"last_hash": mark, "lines_json": json.dumps(lines, ensure_ascii=False)}
            before = self._lines_before(row)
            if before is None:
                return fields, None
            diff = page_diff.compare(before, lines)
            report = page_report.describe(diff, before, lines, pick, self.words)
            return fields, watch_alert.change_message(row, report, visit.url, self.words) if report else None
        fields, message = {"last_hash": mark, "lines_json": "[]"}, None
        if row["cond"] == "contains" and row["value"].strip():
            near = watch_alert.phrase_near(visit.text, row["value"])
            if near is not None:
                message = watch_alert.phrase_message(row, near, visit.url, self.words)
        elif row["cond"] == "price_below" and (level := money_text.read_threshold(row["value"])):
            price = money_text.lowest_below(visit.text, level)
            if price:
                message = watch_alert.price_message(
                    row, money_text.write_price(price), money_text.write_price(level, price),
                    page_report.price_context(lines, price), visit.url, self.words)
        else:
            return {"last_error": pick("Mục này thiếu cụm chữ hoặc mức giá đọc được. Hãy xoá rồi tạo lại.",
                                       "This item has no readable words or price. Delete it and create it again.")}, None
        fields["matched"] = int(message is not None)
        return fields, None if row["matched"] else message

    @staticmethod
    def _lines_before(row):
        """The lines of the last visit, or None when this visit has to become the first."""
        if not row["last_hash"]:
            return None
        try:
            lines = json.loads(row["lines_json"])
        except ValueError:
            return None
        if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
            return None
        # An older NAOTA wrote [] when it could not read the page at all.
        return None if not lines and row["timeless_hash"] else lines

    # ---- telling the owner ----------------------------------------------------------------

    async def _tell(self, row, message):
        if self.ask_ai is not None and row["summarize"] and not message.paused:
            try:
                message.remark = await watch_alert.remark(self.ask_ai, row, message, self.pick)
            except asyncio.CancelledError:
                pass                  # the server is stopping: send without the remark
        fresh = await self._run(self.store.get, row["id"])
        with self._guard:
            touched = self._busy.get(row["id"])
        # The owner may have stopped, removed or restarted it while the page or the AI was slow.
        if fresh is None or (touched if message.paused else fresh["status"] != "active"):
            return
        status = "blocked" if message.paused else "done"
        try:
            await watch_alert.bounded(watch_alert.call(
                self.send, to=row["owner_chat"], text=message.full(),
                card={"kind": "watch", "status": status, "title": row["title"], "id": row["id"]},
                web_text=message.for_web(), brain=row["brain"], dedupe_key=f"pagewatch/{row['id']}/{uuid.uuid4().hex}"),
                watch_alert.SEND_SECONDS)
        except Exception:
            log.exception("message of page watch %s was not sent", row["id"])
        if self.ledger is not None and row["brain"]:
            try:
                await watch_alert.bounded(watch_alert.call(
                    self.ledger, kind="watch", id=row["id"], title=row["title"],
                    status="fail" if message.paused else "ok", brain=row["brain"]), watch_alert.SEND_SECONDS)
            except Exception:
                log.exception("page watch %s was not counted", row["id"])


_current = None


def install(desk):
    """Make a desk the one the chat tool and the routes talk to; None takes it away."""
    global _current
    _current = desk


def current():
    return _current
