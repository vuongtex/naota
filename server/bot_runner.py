"""Runs the channel connectors of every bot: start, stop, honest status."""
import asyncio
import time
from pathlib import Path

from bot_profile import TELEGRAM, ZALO_BOT, ZALO_PERSONAL, field, has_staff
from bot_text import Parts, as_dict, as_list, as_text, attempt, attempt_now, one_line
from bot_words import say

CLOSE_WAIT = 60.0  # a long poll of the old connector ends well before this
_WORST = ("error", "starting", "running")


class RunnerParts(Parts):
    # get_bot(bot_id), all_bots(). accounts(bot) -> [{account_id, channel, token}].
    # connector(channel) -> class or factory, None when there is none.
    # owner_tokens() -> tokens the owner's own channels use. brain_dir(bot) -> folder.
    # answer(bot_id, text, meta, progress, alive) -> what the customer gets.
    # quiet_wait(bot, meta) -> seconds. zalo_policy(bot_id, account_id).
    # resume_staff(bot_id): finish answers left open before a restart. forgotten: callables(bot_id).
    # channel_name(channel) -> how the owner knows the channel.
    NAMES = ("get_bot", "all_bots", "accounts", "connector", "channel_name", "owner_tokens", "brain_dir", "answer",
             "quiet_wait", "zalo_policy", "resume_staff", "forgotten", "pick", "clock")


class _Line:
    """One account of one bot."""

    def __init__(self, account_id, channel, token):
        self.account_id, self.channel, self.token = account_id, channel, token
        self.link, self.error, self.closed, self.waiting = None, "", False, None

    def state(self):
        link = self.link
        if self.waiting is not None:
            return "starting"
        if link is None or self.closed:
            return "error"
        status = as_text(getattr(link, "status", ""))
        if status in ("conflict", "error", "stopped"):
            return "error"
        known = hasattr(link, "_task") or hasattr(link, "webhook_active")
        task = getattr(link, "_task", None)
        alive = getattr(link, "webhook_active", False) or (task is not None and not task.done())
        if known and not alive:
            return "error"
        return "running" if status == "polling" else "starting"

    def report(self):
        link, state = self.link, self.state()
        return {"account_id": self.account_id, "running": state != "error", "state": state,
                "raw": as_text(getattr(link, "status", "")),
                "last_error": self.error or as_text(getattr(link, "last_error", "")),
                "doc_moi_tin_nhom": getattr(link, "doc_moi_tin_nhom", None),
                "da_hoi_telegram": bool(getattr(link, "bot_id", None)),
                "loi_danh_tinh": as_text(getattr(link, "loi_danh_tinh", "")),
                "loi_menu_lenh": as_text(getattr(link, "loi_menu_lenh", ""))}


class _Running:
    def __init__(self, lines, now):
        self.lines, self.started_at, self.answered, self.last_at = lines, now, 0, 0


class Runner:
    def __init__(self, gate):
        self.gate, self.parts = gate, None
        self._bots, self._closing = {}, {}

    def wire(self, **parts):
        """Hand in the rest of the app, once, at startup."""
        self.parts = RunnerParts(**parts)

    # Starting and stopping. Callable from inside the loop, nothing here waits.

    def start(self, bot_id):
        """(started, reason). Started with a broken account still gives the reason."""
        parts = self.parts
        if parts is None or parts.connector is None:
            return False, say("not_ready", self.gate.parts.pick)
        pick, bot = parts.pick, attempt_now("bot", parts.get_bot, bot_id)
        if not bot:
            return False, say("no_bot", pick)
        listed = [a for a in attempt_now("accounts", parts.accounts, bot, default=[]) or [] if isinstance(a, dict)]
        accounts = [a for a in listed if as_text(a.get("token")).strip()]
        if not accounts:
            channels = [c for a in listed if (c := as_text(a.get("channel")))] or [as_text(field(bot, "channel")) or TELEGRAM]
            return False, say("no_key", pick, channel=", ".join(dict.fromkeys(map(self._channel, channels))))
        before = self._bots.get(bot_id)
        self._close(bot_id)
        self._bots[bot_id] = run = _Running([], parts.clock() if parts.clock else time.time())
        if before:
            run.answered, run.last_at = before.answered, before.last_at
        owner = {as_text(t).strip() for t in attempt_now("owner keys", parts.owner_tokens, default=()) or ()}
        for account in accounts:
            line = _Line(as_text(account.get("account_id")) or as_text(bot_id), as_text(account.get("channel")) or TELEGRAM, account["token"].strip())
            run.lines.append(line)
            line.error = self._open(bot_id, bot, line, owner)
        reasons = "; ".join(f"{self._channel(line.channel)} ({line.account_id}): {self._why(line)}"
                            for line in run.lines if line.error or line.state() == "error")
        if not self.is_running(bot_id):
            self._close(bot_id)  # nothing lives: the bot is off, not half on
            return False, reasons
        if has_staff(bot) and parts.resume_staff:
            self._later(attempt("resume staff answers", parts.resume_staff, bot_id))
        return True, reasons

    def _channel(self, channel):
        return as_text(attempt_now("channel name", self.parts.channel_name, channel)) or channel

    def _failed(self, line):
        return say("start_failed", self.parts.pick, channel=self._channel(line.channel))

    def _why(self, line):
        return line.error or as_text(getattr(line.link, "last_error", "")) or self._failed(line)

    @staticmethod
    def _later(coro):
        try:
            return asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            coro.close()
            return None

    def _open(self, bot_id, bot, line, owner):
        """Connect one account. Returns why it could not, or empty."""
        pick = self.parts.pick
        if line.token in owner:
            return self._owner_reason(line)
        holder = next((other for other, run in self._bots.items() for x in run.lines
                       if x is not line and x.token == line.token and not x.closed and (x.link or x.waiting)), None)
        if holder is not None:
            return say("key_in_use", pick)
        factory = attempt_now("connector", self.parts.connector, line.channel)
        if factory is None:
            return say("no_connector", pick, channel=self._channel(line.channel))
        old = [t for t in self._closing.pop(line.token, ()) if not t.done()]
        if old:
            # The old connector is still letting go of this key: two readers would lose messages.
            self._closing[line.token] = old
            line.waiting = self._later(self._open_after(old, bot_id, bot, line, factory))
            if line.waiting:
                return ""
        return self._connect(bot_id, bot, line, factory)

    async def _open_after(self, old, bot_id, bot, line, factory):
        _, late = await asyncio.wait(old, timeout=CLOSE_WAIT)
        if line.closed:
            return
        line.waiting = None
        line.error = say("old_not_stopped", self.parts.pick) if late else self._connect(bot_id, bot, line, factory)

    def _connect(self, bot_id, bot, line, factory):
        try:
            line.link = link = factory(line.token, [], *self._calls(bot_id, line), **self._extras(bot_id, bot, line))
            link.account_id, link.naota_bot_id = line.account_id, bot_id
            link.quiet_wait_fn = lambda chat, meta=None: self._quiet_wait(bot_id, line, chat, meta)
            if line.channel == TELEGRAM and hasattr(link, "keep_updates"):
                link.keep_updates(line.account_id)
            link.start()
            return ""
        except Exception as exc:
            self._stop_link(line)
            line.link = None
            words = one_line(str(exc), 300)
            if isinstance(exc, ValueError) and words:  # the connector says what is wrong with the settings
                return words
            return f"{self._failed(line)} {words or type(exc).__name__}"

    def _owner_reason(self, line):
        return say("owner_key", self.parts.pick, channel=self._channel(line.channel))

    # What a connector gets

    def _meta(self, line, meta, chat=None):
        meta = {**as_dict(meta), "account_id": line.account_id, "_kenh": line.channel}
        if chat is not None and not meta.get("chat_id"):
            meta["chat_id"] = as_text(chat)
        return meta

    def _calls(self, bot_id, line):
        silent = {"text": "", "files": [], "im_lang": True}

        async def answer(text, meta=None, progress=None):
            if line.closed:
                return silent
            result = await self.parts.answer(bot_id, text, self._meta(line, meta), progress, lambda: not line.closed)
            return silent if line.closed else result

        async def command(cmd, arg="", chat=None, meta=None):
            reply = await attempt("command", self.gate.command, bot_id, cmd, arg, chat, self._meta(line, meta, chat), line.report())
            return {"reply": ""} if line.closed or not isinstance(reply, dict) or "reply" not in reply else reply

        return answer, command

    def _extras(self, bot_id, bot, line):
        parts = self.parts

        def download_dir(chat=None):
            return Path(parts.brain_dir(parts.get_bot(bot_id) or bot)) / "inbox" / "khach"

        def precheck(text, meta=None):
            return {} if line.closed else attempt_now("precheck", self.gate.check, bot_id, text, self._meta(line, meta), default={})

        async def event(kind, info=None):
            if not line.closed:
                await attempt("event", self.gate.event, bot_id, kind, self._meta(line, info))

        extras = {"download_dir": download_dir, "commands": self.gate.menu(), "precheck_fn": precheck,
                  "event_fn": event, "giau_trang_thai": True}
        if line.channel == TELEGRAM:
            extras["callback_fn"] = None
        if line.channel in (ZALO_PERSONAL, ZALO_BOT):
            extras["cfg_fn"] = lambda: attempt_now("bot", parts.get_bot, bot_id) or {}
        if line.channel == ZALO_PERSONAL:
            extras["policy"] = attempt_now("group policy", parts.zalo_policy, bot_id, line.account_id)
        return extras

    def _quiet_wait(self, bot_id, line, chat, meta):
        meta = self._meta(line, meta, chat)
        bot = self.gate.bot_for(bot_id, meta)
        return attempt_now("quiet wait", self.parts.quiet_wait, bot, meta, default=0) or 0 if bot else 0

    # Stopping

    def _stop_link(self, line):
        link = line.link
        if link is None:
            return
        task = getattr(link, "_task", None)  # before stop(), which may clear it
        stopped = attempt_now("connector stop", lambda: (link.stop(), True)[1], default=False)
        if task is not None and not task.done():
            if not stopped or getattr(task, "cancelling", lambda: 1)() == 0:
                attempt_now("connector stop", task.cancel)
            self._closing.setdefault(line.token, []).append(task)

    def _close_line(self, line):
        line.closed = True
        if line.waiting is not None:
            line.waiting.cancel()
            line.waiting = None
        self._stop_link(line)

    def _close(self, bot_id):
        run = self._bots.pop(bot_id, None)
        for line in run.lines if run else ():
            self._close_line(line)
        self._closing = {k: left for k, v in self._closing.items() if (left := [t for t in v if not t.done()])}

    def stop(self, bot_id):
        """Returns whether it was running."""
        was = self.is_running(bot_id)
        self._close(bot_id)
        return was

    def stop_all(self):
        for bot_id in list(self._bots):
            self._close(bot_id)

    def forget(self, bot_id):
        """The bot was deleted: no trace of it stays in memory anywhere in this group of parts."""
        self._close(bot_id)
        self.gate.forget(bot_id)
        for job in as_list(self.parts.forgotten) if self.parts else ():
            attempt_now("forget", job, bot_id)

    def sync(self):
        """Make what runs match the owner's switches."""
        bots = attempt_now("bots", self.parts.all_bots, default=None)
        errors = {}
        if bots is None:
            return {"running": self._live(), "errors": errors}
        wanted = {as_text(field(b, "id")) for b in bots if field(b, "enabled") is True}
        for bot_id in [b for b in self._bots if b not in wanted]:
            self._close(bot_id)
        for bot_id in wanted:
            if self.is_running(bot_id):
                continue
            try:
                ok, reason = self.start(bot_id)
            except Exception as exc:  # one broken bot must not hold back the others
                ok, reason = False, one_line(str(exc), 300) or type(exc).__name__
            if not ok:
                errors[bot_id] = reason
        return {"running": self._live(), "errors": errors}

    def _live(self):
        return sum(self.is_running(bot_id) for bot_id in self._bots)

    def release_key(self, token):
        """The owner's own channel takes this key. Returns the bots that had to let go."""
        token, touched = as_text(token).strip(), []
        for bot_id, run in self._bots.items():
            for line in run.lines:
                if token and line.token == token and not line.closed and (line.link or line.waiting):
                    self._close_line(line)
                    line.error = self._owner_reason(line)
                    touched.append(bot_id)
        touched = list(dict.fromkeys(touched))
        for bot_id in touched:
            if not self.is_running(bot_id):
                self._close(bot_id)
        return touched

    # Status: memory only, the page asks all the time

    def is_running(self, bot_id):
        run = self._bots.get(bot_id)
        return bool(run) and any(line.state() != "error" for line in run.lines)

    def note_answer(self, bot_id):
        run = self._bots.get(bot_id)
        if run:
            run.answered, run.last_at = run.answered + 1, self.parts.clock() if self.parts.clock else time.time()

    def status(self, bot_id):
        run = self._bots.get(bot_id)
        if run is None:
            return {"running": False, "state": "off", "last_error": "", "answered": 0, "accounts": []}
        accounts = [line.report() for line in run.lines]
        worst = min(accounts, key=lambda a: _WORST.index(a["state"]))
        first = lambda name: worst[name] or next((a[name] for a in accounts if a[name]), "")
        named = [a["da_hoi_telegram"] for a, line in zip(accounts, run.lines) if line.channel == TELEGRAM or a["da_hoi_telegram"]]
        reads = [a["doc_moi_tin_nhom"] for a in accounts if a["doc_moi_tin_nhom"] is not None]
        return {"running": any(a["running"] for a in accounts), "state": worst["state"], "raw": worst["raw"],
                "last_error": first("last_error"), "doc_moi_tin_nhom": all(reads) if reads else None,
                "da_hoi_telegram": bool(named) and all(named),
                "loi_danh_tinh": first("loi_danh_tinh"), "loi_menu_lenh": first("loi_menu_lenh"),
                "answered": run.answered, "started_at": run.started_at, "last_at": run.last_at, "accounts": accounts}
