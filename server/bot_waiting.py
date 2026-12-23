"""Chats waiting for the owner's permission, per bot, in memory only."""
import itertools

from bot_profile import same_group_key
from bot_text import as_text, one_line

ROOM = 50
TOLD_ROOM = 500


class WaitingList:
    def __init__(self, clock, room=ROOM):
        self._clock, self._room = clock, room
        self._bots, self._told = {}, {}
        self._order = itertools.count(1)

    def _put(self, bot_id, chat_id, kind, name, called, words=""):
        rows, key = self._bots.setdefault(bot_id, {}), same_group_key(chat_id)
        if not key:
            return
        row, name = rows.get(key), one_line(name, 80)
        if row is None:
            if len(rows) >= self._room:  # those never called go first, then the longest silent
                del rows[min(rows, key=lambda k: (rows[k]["lan"] > 0, rows[k]["_at"]))]
            row = rows[key] = {"chat_id": as_text(chat_id), "loai": kind, "ten": name, "ts": self._clock(),
                               "lan": 0, "cau": "", "_at": next(self._order)}
        row["ten"] = name or row["ten"]
        if called:
            row.update(ts=self._clock(), lan=row["lan"] + 1, cau=one_line(words, 200), _at=next(self._order))

    def seen(self, bot_id, chat_id, name=""):
        """The bot is in this group; nobody called it yet."""
        self._put(bot_id, chat_id, "group", name, False)

    def called(self, bot_id, chat_id, kind, name, words):
        self._put(bot_id, chat_id, kind, name, True, words)

    def rows(self, bot_id):
        """Most recently called first."""
        rows = sorted(self._bots.get(bot_id, {}).values(), key=lambda r: (r["lan"] > 0, r["_at"]), reverse=True)
        return [{k: v for k, v in r.items() if k != "_at"} for r in rows]

    def remove(self, bot_id, chat_ids=None):
        """Allowed or dismissed: one id, several, or everything."""
        rows = self._bots.get(bot_id, {})
        if chat_ids is None:
            rows.clear()
            return
        for chat_id in [chat_ids] if isinstance(chat_ids, (str, int)) else chat_ids:
            rows.pop(same_group_key(chat_id), None)

    def moved(self, bot_id, old, new):
        rows = self._bots.get(bot_id, {})
        row = rows.pop(same_group_key(old), None)
        if row is not None:
            rows[same_group_key(new)] = {**row, "chat_id": as_text(new)}
        if self._told.get(bot_id, {}).pop(same_group_key(old), None):
            self._told[bot_id][same_group_key(new)] = True

    def tell_once(self, bot_id, chat_id):
        """True the first time only: may the bot say it is not enabled in this group?"""
        told, key = self._told.setdefault(bot_id, {}), same_group_key(chat_id)
        if told.pop(key, None):
            told[key] = True  # keep the ones in use, drop the oldest
            return False
        told[key] = True
        if len(told) > TOLD_ROOM:
            del told[next(iter(told))]
        return True

    def left(self, bot_id, chat_id):
        self.remove(bot_id, as_text(chat_id))
        self._told.get(bot_id, {}).pop(same_group_key(chat_id), None)

    def forget(self, bot_id):
        self._bots.pop(bot_id, None)
        self._told.pop(bot_id, None)
