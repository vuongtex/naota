"""What the bot remembers of a chat: the inbox is the truth, rebuilt for every turn.

An inbox row is a dict: id, seq (may be missing), sender_type, sender_name, text,
message_id, metadata, kind (text, image, audio, video, file, sticker), and media: true when
a picture or sound came along, "placeholder" when the text is only the inbox's stand-in for it.
"""
import re

from bot_marks import drop_hidden, take_need_human
from bot_text import Parts, as_dict, as_list, as_text, attempt_now, cut, one_line, short_name, squash, strip_invisible

HISTORY_MAX = 30
HISTORY_CHARS = 60_000
READ_ROWS = 60
GROUP_MAX, GROUP_CHARS, GROUP_EACH = 30, 12_000, 2_000
NAME_MAX = 40
FILE_CHARS = 4_000

_FILE = re.compile(r"\[([^\[\n]{0,400}?)[\s,;:.\-]{0,4}(?:đã tải về|downloaded to)\s{0,4}:[^\n]*\]", re.I)
_LINK_ONLY = re.compile(r"(?:https?://\S+|\[[^\]\n]*\]|\s)+\Z")
_CAME_WITH = {"image": ("[kèm ảnh]", "[with a picture]"), "audio": ("[kèm tin thoại]", "[with a voice message]"),
              "video": ("[kèm video]", "[with a video]"), "sticker": ("[nhãn dán]", "[a sticker]"), "file": ("[kèm file]", "[with a file]")}
_MEDIA = ("image", "audio", "video")
_OWN_KEYS = ("_bot_rows", "_bot_mark", "_bot_heard", "_bot_told", "_bot_before", "_bot_said")


class MemoryParts(Parts):
    # recent(channel, account, chat, limit) -> (rows oldest first, highest row id)
    # after(channel, account, chat, row_id) -> rows in the order they were written
    # clean(text): removes invisible characters and hidden NAOTA blocks
    NAMES = ("recent", "after", "clean", "pick")
    REQUIRED = ("recent", "after")


class Ready:
    """history: past turns for the AI. shop: what the shop said before the customer ever wrote,
    when no history can carry it. customer: the customer's own words, empty when nothing waits
    for an answer. question: both. remember: what to keep."""

    __slots__ = ("history", "shop", "customer", "question", "remember")

    def __init__(self, history, shop, customer, remember):
        self.history, self.shop, self.customer, self.remember = history, shop, customer, remember
        self.question = _join(shop, customer)


def _order(row):
    seq = row.get("seq")
    return (row.get("id") or 0 if seq is None else seq, row.get("id") or 0)


def _join(*texts):
    return "\n".join(x for x in texts if x)


def _from_shop_tool(row):
    return row.get("sender_type") == "ai" or as_dict(row.get("metadata")).get("via") == "tool"


def _lines(text):
    return "\n".join(line for line in (" ".join(x.split()) for x in as_text(text).split("\n")) if line)


class ChatMemory:
    def __init__(self, **parts):
        self.parts = MemoryParts(**parts)

    # Reading the inbox

    def _clean(self, text):
        text = strip_invisible(text)
        return as_text(attempt_now("clean", self.parts.clean, text, default="")) if self.parts.clean else drop_hidden(text)

    def _load(self, store, key):
        """Refresh the cached rows: everything once, then only what came after the mark."""
        if store.get("_bot_rows") is None:
            rows, top = self.parts.recent(*key, READ_ROWS)
            rows = list(rows or [])
            top = max([top or 0] + [r.get("id") or 0 for r in rows])
        else:
            fresh = list(self.parts.after(*key, store["_bot_mark"]) or [])
            rows, top = store["_bot_rows"] + fresh, max([store["_bot_mark"]] + [r.get("id") or 0 for r in fresh])
        store["_bot_rows"], store["_bot_mark"] = sorted(rows, key=_order)[-READ_ROWS:], top
        return store["_bot_rows"]

    def _note(self, row, words=""):
        """What came along with the words. Stickers and files only when there are no words."""
        kind = row.get("kind")
        return self.parts.pick(*_CAME_WITH[kind]) if kind in _MEDIA or (kind in _CAME_WITH and not words) else ""

    def _words(self, row, heard=None):
        """(note, words) a row says to the AI, never where a file lies on this server."""
        meta, kind = as_dict(row.get("metadata")), row.get("sender_type")
        if kind == "customer" and row.get("id") in (heard or {}):
            return "", heard[row["id"]]
        text, seen = as_text(row.get("text")), False
        media = row.get("media") or row.get("kind") in _MEDIA + ("sticker",)
        if "file_read" in meta or "file_content" in meta:
            name = one_line(meta.get("file_name"), 200) or self.parts.pick("file", "file")
            body = as_text(meta.get("file_content")).strip()
            seen = bool(body and meta.get("file_read"))
            shown = (f"[{name}]\n" + cut(body, FILE_CHARS)) if seen else \
                f"[{name}: " + self.parts.pick("NAOTA không đọc được nội dung]", "NAOTA could not read the content]")
            text = _FILE.sub(lambda m: shown, text, count=1) if _FILE.search(text) else f"{text}\n{shown}"
        elif not _FILE.search(text) and (
                row.get("media") == "placeholder" and (kind == "customer" or self._note(row))
                or kind == "customer" and media and _LINK_ONLY.match(text + " ")):
            text = ""  # "picture" or a bare link is our stand-in, not somebody's words
        words = self._clean(_FILE.sub(lambda m: f"[{m[1].strip()}]", text)).strip()
        return "" if seen else self._note(row, words), words

    # Which rows are the question being asked

    @staticmethod
    def _asked(rows, question, message_ids):
        """Positions of the rows already inside the question. In doubt a row stays in the history.
        Not for an empty question: nothing can be inside it."""
        rows_by_id = {i for i, r in enumerate(rows) if r.get("message_id") and as_text(r["message_id"]) in message_ids}
        asked = set(rows_by_id)
        last_shop = max((i for i, r in enumerate(rows) if r.get("sender_type") in ("ai", "human")), default=-1)
        tail = [i for i in range(last_shop + 1, len(rows)) if rows[i].get("sender_type") == "customer"]
        if not message_ids and tail:
            asked.add(tail[-1])
        rest = "\n" + _lines(question) + "\n"
        for i in reversed(tail):
            words = "\n" + _lines(rows[i].get("text")) + "\n"
            at = rest.rfind(words) if words.strip() else -1
            if at >= 0:
                rest = rest[:at] + "\n" + rest[at + len(words):]
                asked.add(i)
        return asked

    # Private chats

    def _turns(self, rows, heard):
        """(role, text) of the rows, the bot's own words told once."""
        turns, last_own, own_notes = [], [], []
        for row in rows:
            kind = row.get("sender_type")
            if kind not in ("customer", "ai", "human"):
                continue
            note, words = self._words(row, heard)
            if not (note or words):
                continue
            if kind == "customer":
                last_own, own_notes = [], []
            elif _from_shop_tool(row):
                plain = squash(words)
                if plain and plain in last_own:
                    if not note or note in own_notes:
                        continue
                    words = ""  # said before, only the picture is news
                last_own.append(plain)
                own_notes.append(note)
            turns.append(("user" if kind == "customer" else "assistant", f"{note} {words}".strip() if note else words))
        return turns

    def _legal(self, turns):
        """Roles alternate and start with the customer; nothing the shop said first is lost."""
        out, note = self._alternate(turns)
        if note and out:
            out[0]["content"] = _join(note, out[0]["content"])
        return out or ([{"role": "user", "content": note}] if note else [])

    def _alternate(self, turns, limit=HISTORY_CHARS):
        """(messages that start with the customer, a note with what the shop said before them)."""
        turns = turns[-HISTORY_MAX:]
        while True:
            out, first = [], []
            for role, words in turns:
                if role == "assistant" and not out:
                    first.append(words)
                elif out and out[-1]["role"] == role:
                    out[-1]["content"] += "\n" + words
                else:
                    out.append({"role": role, "content": words})
            note = (self.parts.pick("[Shop đã nhắn trước đó: ", "[The shop had written before: ") + "\n".join(first) + "]") if first else ""
            if len(turns) <= 1 or len(note) + 1 + sum(len(m["content"]) for m in out) <= limit:
                return out, note
            turns = turns[1:]

    def prepare(self, store, key, question, message_ids=(), images=0, typed=None):
        """Rebuild the memory of a private chat before asking. Never raises.

        typed: the words as the inbox has them, when question holds more (a transcript).
        """
        ids = {as_text(x) for x in message_ids if as_text(x)}
        store["_bot_before"], store["_bot_undo"], asked_ids = store.get("_bot_told"), (), []
        try:
            rows = self._load(store, key)
        except Exception as exc:
            attempt_now("inbox read", self._raise, exc)
            rows = []
        kept = as_list(store.get("bot"))
        if not rows:  # no inbox: what we still hold is better than nothing
            turns = [(m["role"], as_text(m.get("content"))) for m in kept
                     if isinstance(m, dict) and m.get("role") in ("user", "assistant") and as_text(m.get("content"))]
        else:
            heard = store.setdefault("_bot_heard", {})
            asked = self._asked(rows, question if typed is None else typed, ids) if question.strip() or images else set()
            if asked:  # newer customer messages wait for their own turn
                stop = max(asked)
                rows_now = [r for i, r in enumerate(rows) if i not in asked and (i < stop or r.get("sender_type") != "customer")]
            else:
                rows_now = rows
            asked_ids = [rows[i].get("id") for i in sorted(asked)]
            turns = self._turns(rows_now, heard)
            present = {r.get("id") for r in rows}
            for row_id in [x for x in heard if x not in present]:
                del heard[row_id]
        history, shop = self._alternate(turns)
        # Said, never answered: part of this question.
        waiting = history.pop()["content"] if history and history[-1]["role"] == "user" else ""
        if shop and history:
            history[0]["content"], shop = _join(shop, history[0]["content"]), ""
        customer = _join(waiting, question)
        store["bot"] = [dict(m) for m in history]
        store["_bot_asked"] = asked_ids
        store["_bot_base"] = len(store["bot"])
        return Ready(history, shop, customer, self.remembered(customer, images) or shop)

    @staticmethod
    def _raise(exc):
        raise exc

    def remembered(self, words, images=0):
        """The customer's words as they may stay in memory; pictures are only counted."""
        return words if not images else f"{words}\n[{self.parts.pick(f'kèm {images} ảnh', f'with {images} pictures')}]".strip()

    def heard(self, store, words, complete=True):
        """Keep what only this turn knew: a transcript, what a picture showed, text of a file.

        complete: words tell everything that came. Else pictures and videos sent beside a voice
        message are noted too, for their own rows fall silent.
        """
        ids = [x for x in store.get("_bot_asked") or () if x is not None]
        if ids and as_text(words).strip():
            if not complete and len(ids) > 1:
                rows = [r for r in store.get("_bot_rows") or () if r.get("id") in ids and r.get("kind") in ("image", "video")]
                words = _join(words, " ".join(dict.fromkeys(self._note(r) for r in rows)))
            notes = store.setdefault("_bot_heard", {})
            for row_id in ids:
                notes[row_id] = ""
            notes[ids[-1]] = self._clean(words)
            store["_bot_undo"] = ids

    def undo(self, store, keep_heard=False):
        """The turn sent nothing, or was only a draft or a trial: leave no trace of it."""
        if isinstance(store.get("bot"), list) and store.get("_bot_base") is not None:
            del store["bot"][store["_bot_base"]:]
        if "_bot_before" in store:
            store["_bot_told"] = store["_bot_before"]
        for row_id in () if keep_heard else store.pop("_bot_undo", ()):
            as_dict(store.get("_bot_heard")).pop(row_id, None)

    def begin(self, store):
        """For a memory we do not rebuild (groups, full access): remember where to go back to."""
        store["_bot_base"] = len(as_list(store.get("bot")))
        store["_bot_before"] = store.get("_bot_told")
        store["_bot_undo"] = ()

    @staticmethod
    def clear_marks(store):
        """Remove everything this module put beside the memory of a chat."""
        for name in _OWN_KEYS + ("_bot_asked", "_bot_base", "_bot_undo"):
            store.pop(name, None)

    def history(self, key, private=True, limit=HISTORY_MAX):
        """Read only: the history of a private chat, without touching any memory."""
        if not private or limit <= 0:
            return []
        rows, _ = attempt_now("inbox read", self.parts.recent, *key, READ_ROWS, default=((), 0))
        return self._legal(self._turns(sorted(rows or (), key=_order), {})[-limit:])

    # Full access bots keep their own thread; tell them what they did not see

    def said(self, store, *texts):
        """What the bot itself said, so it is not told its own words as news."""
        store["_bot_said"] = (as_list(store.get("_bot_said")) + [squash(take_need_human(t)[0]) for t in texts if t])[-20:]

    def catch_up(self, store, key, question, message_ids=(), label=""):
        """The question for a full access bot, after whatever happened since its last turn."""
        told, asking = self.since(store, key, question, message_ids)
        return _join(told, label if asking else "", asking)

    def since(self, store, key, question, message_ids=(), images=0):
        """(what a full access bot did not see yet, the customer's words to answer)."""
        self.begin(store)
        ids = {as_text(x) for x in message_ids if as_text(x)}
        told, heard, store["_bot_asked"] = store.get("_bot_told"), store.setdefault("_bot_heard", {}), []
        for row_id in [x for x in heard if told is not None and x <= told]:  # told for good
            del heard[row_id]
        try:
            if told is None:
                rows, top = self.parts.recent(*key, READ_ROWS)
                rows = sorted(rows or [], key=_order)
                own = max((i for i, r in enumerate(rows) if r.get("sender_type") == "ai"), default=-1)
                top = max([top or 0] + [r.get("id") or 0 for r in rows])
                rows = rows[own + 1:]
            else:
                rows = list(self.parts.after(*key, told) or [])
                top = max([told] + [r.get("id") or 0 for r in rows])
        except Exception as exc:
            attempt_now("inbox read", self._raise, exc)
            return "", question
        store["_bot_told"], fresh = top, bool(question.strip() or images)
        asked, said = self._asked(rows, question, ids) if fresh else set(), as_list(store.get("_bot_said"))
        if not fresh:  # nothing new was asked, but the customer may still wait for an answer
            last_shop = max((i for i, r in enumerate(rows) if r.get("sender_type") in ("ai", "human")), default=-1)
            waiting = {i: " ".join(filter(None, self._words(r, heard))) for i, r in enumerate(rows)
                       if i > last_shop and r.get("sender_type") == "customer"}
            question, asked = _join(*waiting.values()), set(waiting)
        store["_bot_asked"] = [rows[i].get("id") for i in sorted(asked)]
        news, stop = [], max(asked, default=len(rows))
        for i, row in enumerate(rows):
            if i in asked or (i > stop and row.get("sender_type") == "customer"):
                continue
            if _from_shop_tool(row):  # its own words, unless the owner changed the draft
                plain = squash(row.get("text"))
                if not said or any(plain in own for own in said):
                    continue
            news.append(row)
        told_text = self._told(news, heard)
        if not told_text:
            return "", question
        head = self.parts.pick("[Từ lần trước tới giờ, trong cuộc chat này có thêm (dữ liệu):", "[Since your last turn, this chat also had (data):")
        return f"{head}\n{told_text}]", question

    # Groups

    def _told(self, rows, heard=None):
        """One line per message with who said it, newest kept when there is too much."""
        lines, room, pick = [], GROUP_CHARS, self.parts.pick
        for row in reversed(rows[-GROUP_MAX:]):
            kind, each = row.get("sender_type"), GROUP_EACH
            note, words = self._words(row, heard) if kind in ("customer", "ai", "human") else ("", "")
            if not (note or words):
                continue
            if as_dict(row.get("metadata")).get("file_content"):
                each = 2 * FILE_CHARS  # already shortened, a price list must not lose its end
            if _from_shop_tool(row):
                who = "[bot]"
            elif kind == "human":
                who = pick("[phía shop]", "[the shop]")
            else:
                who = short_name(row.get("sender_name"), NAME_MAX) or pick("khách", "customer")
            line = f"{who}: " + " ".join(filter(None, (note, cut(one_line(words), each))))
            room -= len(line) + 1
            if room < 0:
                break
            lines.append(line)
        return "\n".join(reversed(lines))

    def group_context(self, key, message_ids=(), asking=True):
        """Up to thirty messages just before the one being asked. asking: false when nobody asks now."""
        rows, _ = attempt_now("inbox read", self.parts.recent, *key, READ_ROWS, default=((), 0))
        rows = sorted(rows or (), key=_order)
        asked = self._asked(rows, "", {as_text(x) for x in message_ids if as_text(x)}) if asking else set()
        rows = [r for i, r in enumerate(rows[:max(asked)] if asked else rows) if i not in asked]
        return self._told([r for r in rows if r.get("sender_type") != "system"])
