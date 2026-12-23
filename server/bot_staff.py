"""Messages the shop's staff sent from the channel's own app: write them to the inbox."""
import asyncio
import inspect

from bot_text import Parts, as_dict, as_list, as_number, as_text, attempt, cut, one_line
from bot_words import say

FILES_MAX = 10
CONTENT_MAX = 4_000
_PICTURE = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic")
APPS = {"zalo_oa": "Zalo OA", "messenger": "Messenger"}


class StaffParts(Parts):
    # get_bot(bot_id). write(row): true when written, false for a repeat.
    # read_file(path, kind, words sent along) -> (could it be read, text). last_customer_ts(channel, account, chat).
    # yielded(bot, message, last customer time): starts the time the bot stays out.
    NAMES = ("get_bot", "write", "read_file", "last_customer_ts", "yielded", "pick")
    REQUIRED = ("get_bot", "write")


class StaffInbox:
    def __init__(self, **parts):
        self.parts = StaffParts(**parts)

    async def record(self, bot_id, message):
        """Returns how many inbox rows were written. Never raises."""
        parts, pick, message = self.parts, self.parts.pick, as_dict(message)
        bot = await attempt("bot", parts.get_bot, bot_id)
        chat, channel = as_text(message.get("chat_id")), as_text(message.get("platform"))
        account = as_text(message.get("account_id")) or as_text(bot_id)
        text = as_text(message.get("text")).strip()
        files = [f for f in as_list(message.get("files")) if isinstance(f, dict) and as_text(f.get("path"))][:FILES_MAX]
        if not bot or not chat or not (text or files):
            return 0
        app = APPS.get(channel, channel)
        # Asked before writing: afterwards nobody could tell a person from an auto reply.
        last = await attempt("last customer message", parts.last_customer_ts, channel, account, chat)
        contents = await asyncio.gather(*(self._read(f, text) for f in files))
        base, written = as_text(message.get("message_id")), 0
        for number in range(max(1, len(files))):
            meta, words, kind = {"staff_app": app}, text if number == 0 else "", "text"
            if files:
                path = as_text(files[number].get("path"))
                name = one_line(files[number].get("name"), 200) or path.replace("\\", "/").rsplit("/", 1)[-1]
                name = name.replace("[", "(").replace("]", ")")
                meta.update(file_name=name, file_read=contents[number][0], file_content=contents[number][1])
                kind = "image" if as_text(files[number].get("kind")) == "image" or path.lower().endswith(_PICTURE) else "file"
                words = f"{say('staff_' + kind, pick, app=app, path=path)}\n{words}".strip()
            row = {"channel": channel, "account_id": account, "chat_id": chat, "sender_type": "human",
                   "sender_id": "", "sender_name": say("staff_name", pick), "kind": kind, "text": words, "bot_id": as_text(bot_id),
                   "message_id": f"{base}#{number + 1}" if base and number else base,
                   "sent_at": as_number(message.get("ts")) or None, "metadata": meta,
                   "chat_title": one_line(message.get("customer_name"), 200)}
            written += bool(await attempt("inbox write", parts.write, row, default=False))
        if written:
            await attempt("yield to staff", parts.yielded, bot, message, last)
        return written

    async def _read(self, item, words):
        """(could it be read, text). An unreadable file may still come with words saying why."""
        reader = self.parts.read_file
        found = await attempt("file read", reader, as_text(item.get("path")), as_text(item.get("kind")), words,
                              heavy=not inspect.iscoroutinefunction(reader))
        ok, text = found if isinstance(found, (tuple, list)) and len(found) == 2 else (False, "")
        return bool(ok), cut(as_text(text).strip(), CONTENT_MAX)
