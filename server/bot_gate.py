"""Decides, before any AI call, whether a message may go on, and answers customer commands."""
import time

from bot_profile import (SPEAK_ALL, SPEAK_AUTO, SPEAK_CALLED, TELEGRAM, ZALO_PERSONAL, chat_in, field,
                         for_chat, group_allowed, has_staff, is_private, place_of, same_group_key, scope_of, speak_when)
from bot_text import Parts, as_dict, as_list, as_text, attempt, attempt_now, one_line
from bot_words import say

CHAT_OFF, PERSON, GROUP = "chat_tat", "nguoi_chua_chon", "nhom_chua_bat"
NOT_CALLED, TAGGED, OFF_HOURS = "khong_goi_ten", "tag_bo_qua", "ngoai_gio_truc"
REPORTED_ROOM = 1000
_ALIASES = {"start": "help", "nhan_vien": "nhanvien", "human": "nhanvien"}


class GateParts(Parts):
    # get_bot(bot_id). exception_for(bot, place) -> {muc_quyen, ten}, private chats only.
    # chat_choices(place, meta) -> {agent, speak_when}. agent_exists({brain, slug}). chat_off(bot, place). chat_mode(place).
    # tagged(bot, meta). on_duty(bot, now). name_called(bot, text, meta). write_customer(bot, meta, text).
    # write_bot(bot, meta, text). save_groups(bot_id, ids). staff_reply(bot, text, meta): true when
    # it was an answer to the bot's own question. saw_picture(bot, text, meta): every group
    # message that does not call the bot, it picks out those with a picture. bell_customer(bot, place,
    # words): rings the owner. record_staff(bot_id, info).
    NAMES = ("get_bot", "exception_for", "chat_choices", "agent_exists", "chat_off", "chat_mode", "tagged",
             "on_duty", "name_called", "write_customer", "write_bot", "save_groups", "staff_reply",
             "saw_picture", "bell_customer", "record_staff", "pick", "clock")
    REQUIRED = ("get_bot",)


class Gate:
    def __init__(self, waiting, **parts):
        self.parts, self.waiting = GateParts(**parts), waiting
        self._clock = self.parts.clock or time.time
        self._reported = {}

    def bot_for(self, bot_id, meta):
        """The newest record with what this chat changes about it, or None."""
        bot = attempt_now("bot", self.parts.get_bot, bot_id)
        return self.applied(bot, meta) if bot else None

    def applied(self, bot, meta):
        parts, place = self.parts, place_of(bot, meta)
        return for_chat(bot, meta, attempt_now("chat choices", parts.chat_choices, place, meta, default={}),
                        self._exception(bot, place), parts.agent_exists)

    def _exception(self, bot, place):
        """What the owner set for this one private chat, on this one account."""
        return attempt_now("exception", self.parts.exception_for, bot, place) if place.private else None

    def is_called(self, bot, meta, text):
        """Private, @mention, reply to the bot, or its plain name."""
        return bool(is_private(meta) or meta.get("mentioned") or meta.get("reply_to_bot")
                    or attempt_now("name check", self.parts.name_called, bot, text, meta, default=False))

    def not_called(self, bot, text, meta, late=False):
        """Tell the picture memory about a group message that does not call the bot.

        late: a turn is running; quiet when check() already told about this message.
        """
        place = place_of(bot, meta)
        ids = [as_text(x) for x in [meta.get("message_id")] + as_list(meta.get("message_ids")) if as_text(x)]
        keys = [(place.bot_id, *place.key, x) for x in ids or [("no id", text)]]
        if late:
            if any([self._reported.pop(key, False) for key in keys]):
                return
        else:
            self._reported.update(dict.fromkeys(keys, True))
            while len(self._reported) > REPORTED_ROOM:
                del self._reported[next(iter(self._reported))]
        attempt_now("picture memory", self.parts.saw_picture, bot, text, meta)

    def forget(self, bot_id):
        self.waiting.forget(bot_id)
        self._reported = {k: v for k, v in self._reported.items() if k[0] != bot_id}

    def why_silent(self, bot, meta, text="", now=None):
        """Reason code the bot stays silent, or empty. No side effects.

        bot: any record, best after applied(). The first reason is the one to fix first.
        """
        parts, meta = self.parts, as_dict(meta)
        place, private = place_of(bot, meta), is_private(meta)
        if attempt_now("chat switch", parts.chat_off, bot, place, default=False):
            return CHAT_OFF
        if self._stranger(bot, place, meta):
            return PERSON if private else GROUP
        if not private:
            when = speak_when(bot)
            if not (meta.get("member_join") or when in (SPEAK_ALL, SPEAK_AUTO)
                    or when == SPEAK_CALLED and self.is_called(bot, meta, text)):
                return NOT_CALLED
        if (attempt_now("labels", parts.tagged, bot, meta, default=False)
                and not self._exception(bot, place)):
            return TAGGED
        if not attempt_now("hours", parts.on_duty, bot, self._clock() if now is None else now, default=True):
            return OFF_HOURS
        return ""

    def check(self, bot_id, text, meta):
        """None: go on. {}: silent. {"reply": words}: silent, but send these words."""
        parts, text, meta = self.parts, as_text(text), as_dict(meta)
        bot = self.bot_for(bot_id, meta)
        if bot is None:
            return {}
        if has_staff(bot) and attempt_now("staff reply", parts.staff_reply, bot, text, meta, default=False):
            return {}
        place, private, join = place_of(bot, meta), is_private(meta), bool(meta.get("member_join"))
        called = not join and self.is_called(bot, meta, text)
        if not private and not called and not join:
            self.not_called(bot, text, meta)
        reason = self.why_silent(bot, meta, text)
        if not reason:
            return None
        if reason in (CHAT_OFF, OFF_HOURS):
            allowed = reason == OFF_HOURS or not self._stranger(bot, place, meta)
            if allowed and not join and (called or speak_when(bot) == SPEAK_ALL):
                attempt_now("inbox write", parts.write_customer, bot, meta, text)
        elif reason == PERSON:
            self.waiting.called(place.bot_id, place.chat, "private", place.customer, text)
        elif reason == GROUP:
            if not called:
                self.waiting.seen(place.bot_id, place.chat, place.title)
                return {}
            self.waiting.called(place.bot_id, place.chat, "group", place.title, text)
            if self.waiting.tell_once(place.bot_id, place.chat) and place.channel != ZALO_PERSONAL:
                return {"reply": say("group_not_enabled", parts.pick)}
        return {}

    @staticmethod
    def _stranger(bot, place, meta):
        """Not someone, or not a group, the owner lets this bot talk to."""
        if not place.private:
            return not group_allowed(bot, place.chat)
        people = field(bot, "people")
        return scope_of(bot) == "chon" and not (
            chat_in(place.chat, people) or chat_in(meta.get("user_id"), people) or as_dict(bot).get("_raised"))

    # Events from the connectors

    async def event(self, bot_id, kind, info):
        info = as_dict(info)
        chat, title = as_text(info.get("chat_id")), as_text(info.get("chat_title"))
        if kind == "staff_sent":
            await attempt("staff message", self.parts.record_staff, bot_id, info)
        elif not chat:
            return
        elif kind == "roi_nhom":
            self.waiting.left(bot_id, chat)
        elif kind in ("vao_nhom", "thay_nhom"):
            bot = attempt_now("bot", self.parts.get_bot, bot_id)
            if bot and not group_allowed(bot, chat):
                self.waiting.seen(bot_id, chat, title)
        elif kind == "nhom_nang_cap" and as_text(info.get("chat_id_moi")):
            self._moved(bot_id, chat, as_text(info["chat_id_moi"]))

    def _moved(self, bot_id, old, new):
        self.waiting.moved(bot_id, old, new)
        groups = as_list(field(attempt_now("bot", self.parts.get_bot, bot_id), "groups"))
        keys, out, done = {same_group_key(old), same_group_key(new)}, [], False
        for item in groups:
            if same_group_key(item.get("chat_id") if isinstance(item, dict) else item) not in keys:
                out.append(item)
            elif not done:  # same place in the list, and only once
                done = True
                out.append({**item, "chat_id": new} if isinstance(item, dict) else new)
        if done and out != groups:
            attempt_now("save groups", self.parts.save_groups, bot_id, out)

    # Commands a customer may type

    def menu(self):
        return [{"command": command, "description": say(key, self.parts.pick)}
                for command, key in (("help", "menu_help"), ("nhanvien", "menu_person"), ("id", "menu_id"))]

    async def command(self, bot_id, cmd, arg, chat, meta, account=None):
        """Always a dict with "reply": without one the connector would hand the text to the AI."""
        parts, pick = self.parts, self.parts.pick
        meta = {**as_dict(meta), "chat_id": as_text(as_dict(meta).get("chat_id")) or as_text(chat)}
        bot = self.bot_for(bot_id, meta)
        if bot is None:
            return {"reply": ""}
        place = place_of(bot, meta)
        name = as_text(cmd).strip().lstrip("/").split("@")[0].lower()
        words = f"/{name} {as_text(arg).strip()}".strip()
        await attempt("inbox write", parts.write_customer, bot, meta, words)
        name = _ALIASES.get(name, name)
        quiet = (bool(attempt_now("chat switch", parts.chat_off, bot, place, default=False))
                 or attempt_now("chat mode", parts.chat_mode, place, default="ai") == "human")
        if name == "help":
            reply = say("hello", pick, name=one_line(field(bot, "name"), 80) or say("no_name", pick))
        elif name == "nhanvien":
            told = await attempt("bell", parts.bell_customer, bot, place, as_text(arg), default=False)
            reply = say("person_told" if told else "person_not_told", pick)
        elif name == "id":
            reply = say("chat_id", pick, chat=place.chat)
            if not place.private:
                more = [say(key, pick) for key in self._diagnose(bot, place, as_dict(account))]
                reply, quiet = "\n\n".join([reply] + more), False
        else:
            reply = say("other_command", pick)
        if quiet:
            return {"reply": ""}
        await attempt("inbox write", parts.write_bot, bot, meta, reply)
        return {"reply": reply}

    @staticmethod
    def _diagnose(bot, place, account):
        """Why a bot can be deaf in this group. account: status of the account that got the command."""
        keys = ["group_open" if group_allowed(bot, place.chat) else "group_closed"]
        if place.channel == TELEGRAM:
            if not account.get("da_hoi_telegram"):
                keys.append("no_identity")  # until it knows itself, the rest is only a guess
            elif account.get("doc_moi_tin_nhom") is False:
                keys += ["privacy_on", "privacy_fix"]
        return keys
