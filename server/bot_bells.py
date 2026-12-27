"""Rings the owner: a customer needs a person, a hard question, or the bot is down."""
import asyncio
import time

from bot_profile import field, is_private, speak_when, SPEAK_AUTO
from bot_text import Parts, as_dict, as_number, as_text, attempt, attempt_now, one_line
from bot_words import say

GAP_DEFAULT = 10
GAP_MAX = 240
HELD_CHATS = 2000


def gap_minutes(bot):
    value = as_dict(bot).get("bell_gap_min")
    if value is None or value == "" or isinstance(value, bool):
        return GAP_DEFAULT
    number = as_number(value, -1)
    return min(number, GAP_MAX) if number >= 0 else GAP_DEFAULT


def may_leave_to_owner(bot, meta):
    """May this turn stay silent on a hard question and tell the owner instead?"""
    if not is_private(meta):
        return False
    # Off until the owner ticks it: a bot that goes quiet in the middle of a sale costs the shop the order.
    return as_dict(bot).get("escalate_private") is True


class _Held:
    __slots__ = ("rang_at", "count", "question", "note", "asked_at", "timer", "bot", "place")

    def __init__(self):
        self.rang_at, self.count, self.question, self.note = None, 0, "", ""
        self.asked_at, self.timer, self.bot, self.place = 0.0, None, None, None


class BellParts(Parts):
    # notify(text, link): the owner's bell. False or an error means not received.
    # find_conversation(channel, account, chat): inbox id. recent(id): newest rows with
    # sender_type, ts, metadata. trouble(text): "login", "quota", "model" or "". exists(bot_id).
    NAMES = ("notify", "find_conversation", "recent", "trouble", "exists", "pick", "clock", "sleep")
    REQUIRED = ("notify",)


class Bells:
    def __init__(self, **parts):
        self.parts = BellParts(**parts)
        self._clock = self.parts.clock or time.time
        self._sleep = self.parts.sleep or asyncio.sleep
        self._held = {}
        self._down = set()

    def _gone(self, bot_id):
        return not attempt_now("bot lookup", self.parts.exists, bot_id, default=True)

    def _say(self, key, **fields):
        return say(key, self.parts.pick, **fields)

    def _names(self, bot, place):
        """(bot, customer, where) as the owner knows them. where is empty in a private chat."""
        where = "" if place.private else self._say("broken_where", group=one_line(place.title, 80) or place.chat)
        return one_line(field(bot, "name"), 80) or "Bot", one_line(place.customer, 80) or self._say("someone"), where

    async def _notify(self, place, words):
        if self._gone(place.bot_id):
            return False
        inbox_id = await attempt("inbox lookup", self.parts.find_conversation, *place.key)
        link = f"chatbot-chat:{inbox_id}" if inbox_id else ""
        return await attempt("bell", self.parts.notify, words, link, default=False) is not False

    async def ring(self, bot, place, reason):
        """One bell about one chat. True only when the bell took it."""
        name, who, where = self._names(bot, place)
        return await self._notify(place, self._say("bell", bot=name, who=who + where, reason=reason))

    def need_reason(self, note, question):
        return note or self._say("need_default", latest=one_line(question, 200))

    def stuck_reason(self, count, question):
        return self._say("stuck", count=count, latest=one_line(question, 200))

    async def customer_asks(self, bot, place, words=""):
        """The customer asked for a person. Returns whether the owner was told."""
        return await self.ring(bot, place, f"{self._say('person_reason')} {one_line(words, 300)}".strip())

    # The bot is down

    async def failed(self, bot, place, error, reached=False):
        """Ring on the first broken turn only, until healthy() is called."""
        if place.bot_id in self._down:
            return False
        self._down.add(place.bot_id)
        name, who, where = self._names(bot, place)
        trouble = as_text(attempt_now("error kind", self.parts.trouble, as_text(error), default=""))
        rang = await self._notify(place, self._say(
            "broken", bot=name, who=who, where=where, error=one_line(error, 300),
            nothing="" if reached else self._say("broken_nothing"), fix=self._say("broken_fix_" + trouble) if trouble else ""))
        if not rang:
            self._down.discard(place.bot_id)
        return rang

    def healthy(self, bot_id):
        self._down.discard(bot_id)

    # A hard question left to the owner

    async def hard_question(self, bot, place, question, note="", asked_at=None):
        """One bell per chat per gap; the rest is counted and told once later."""
        if self._gone(place.bot_id):
            return False
        key, gap, now = (place.bot_id, *place.key), gap_minutes(bot) * 60, self._clock()
        full = key not in self._held and sum(1 for h in self._held.values() if h.count) >= HELD_CHATS
        held = _Held() if full else self._held.setdefault(key, _Held())
        held.count += 1
        held.question, held.note = one_line(question, 300), one_line(note, 300)
        held.asked_at, held.bot, held.place = asked_at or now, bot, place
        if held.rang_at is not None and gap and 0 <= now - held.rang_at < gap:
            self._arm(key, held, held.rang_at + gap - now)
            return False
        rang = await self._ring_held(held, now)
        if not full:
            self._arm(key, held, max(gap, 60))
            self._tidy(now)
        return rang

    async def _ring_held(self, held, now):
        count, before = held.count, held.rang_at
        # Taken before the bell answers, so a message arriving meanwhile does not ring twice.
        held.count, held.rang_at = 0, now
        reason = self._say("hard_one" if count == 1 else "hard_more", count=count, asked=held.question,
                           note=self._say("hard_note", note=held.note) if held.note else "")
        rang = False
        try:
            rang = await self.ring(held.bot, held.place, reason)
        finally:
            if not rang:
                held.count, held.rang_at = held.count + count, before
        return rang

    def _arm(self, key, held, delay):
        """Make sure someone comes back for the messages still waiting."""
        if not held.count or (held.timer is not None and not held.timer.done()):
            return
        held.timer = asyncio.get_running_loop().create_task(self._later(key, held, delay))

    async def _later(self, key, held, delay):
        while held.count and self._held.get(key) is held and not self._gone(key[0]):
            await self._sleep(delay)
            if not held.count or self._held.get(key) is not held:
                return
            if await self._answered(held):
                held.count = 0
                return
            await self._ring_held(held, self._clock())
            delay = max(gap_minutes(held.bot) * 60, 60)

    async def _answered(self, held):
        """Did a person answer after the last hard message? In doubt, no."""
        inbox_id = await attempt("inbox lookup", self.parts.find_conversation, *held.place.key)
        rows = await attempt("inbox read", self.parts.recent, inbox_id, default=()) if inbox_id else ()
        return any(row.get("sender_type") == "human" and as_dict(row.get("metadata")).get("via") != "tool"
                   and as_number(row.get("ts")) > held.asked_at
                   for row in rows or () if isinstance(row, dict))

    def _tidy(self, now):
        """Forget quiet chats whose gap is long over."""
        if len(self._held) > HELD_CHATS:
            for key, held in list(self._held.items()):
                if not held.count and now - (held.rang_at or 0) > GAP_MAX * 60:
                    del self._held[key]

    def forget(self, bot_id):
        self._down.discard(bot_id)
        for key in [k for k in self._held if k[0] == bot_id]:
            held = self._held.pop(key)
            held.count = 0
            if held.timer is not None and not held.timer.done():
                attempt_now("timer", held.timer.cancel)
