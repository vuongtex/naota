"""The bot record: field names, access levels, and what one chat changes about it."""
import re

from bot_text import as_dict, as_list, as_text, attempt_now, plain_copy

LEVELS = ("suggest", "read_docs", "auto", "full")
OUTSIDE_LEVELS = ("auto", "full")
TELEGRAM, ZALO_PERSONAL, ZALO_BOT = "telegram", "zalo_personal", "zalo"

# Names in the stored bot record.
FIELD = {
    "id": "id", "name": "name", "icon": "icon", "agent": "agent", "enabled": "enabled",
    "level": "muc_quyen", "source": "nguon_tra_loi", "channel": "channel",
    "accounts": "accounts", "scope": "audience", "people": "people",
    "groups": "groups", "speak_when": "reply_when", "staff": "staff_contact",
}
SPEAK_CALLED, SPEAK_ALL, SPEAK_AUTO = "mention", "always", "auto"
SPEAK_VALUES = (SPEAK_CALLED, SPEAK_ALL, SPEAK_AUTO)
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")


def field(bot, name, default=None):
    value = as_dict(bot).get(FIELD[name])
    return default if value is None else value


def safe_id(value):
    """An id that can be part of a file name, or nothing."""
    text = as_text(value)
    return text if _SAFE_ID.match(text) else ""


def level_of(bot):
    return as_text(field(bot, "level")) or "suggest"


def is_above(level, limit):
    """Is this level over the limit? What we do not know counts as over."""
    if limit not in LEVELS or level not in LEVELS:
        return True
    return LEVELS.index(level) > LEVELS.index(limit)


def docs_only(bot):
    return as_dict(bot).get(FIELD["source"]) == "tai_lieu"


def speak_when(bot):
    return as_text(field(bot, "speak_when")) or SPEAK_CALLED


def has_staff(bot):
    """Is there a colleague the bot may ask? {account_id, chat_id}, empty when none."""
    return bool(as_text(as_dict(field(bot, "staff")).get("chat_id")).strip())


def chat_type_of(meta):
    """A channel that does not say is talking about a private chat."""
    return as_text(as_dict(meta).get("chat_type")) or "private"


def is_private(meta):
    return chat_type_of(meta) == "private"


class Place:
    """The one chat a turn belongs to. Every lookup uses channel, account and chat."""

    __slots__ = ("channel", "account", "chat", "private", "title", "customer", "bot_id", "_meta")

    def __init__(self, channel, account, chat, private=True, title="", customer="", bot_id="", meta=None):
        self.channel, self.account, self.chat = channel, account, chat
        self.private, self.title, self.customer, self.bot_id = private, title, customer, bot_id
        self._meta = plain_copy(as_dict(meta))

    @property
    def meta(self):
        """What came with the message. A fresh copy each time: changing it changes nothing."""
        return plain_copy(self._meta)

    @property
    def key(self):
        return (self.channel, self.account, self.chat)


def place_of(bot, meta, default_channel=TELEGRAM):
    """Which account and channel. Stored chats are keyed by this, keep the order."""
    meta = as_dict(meta)
    accounts = [a if isinstance(a, dict) else {"id": as_text(a)} for a in as_list(field(bot, "accounts"))]
    bot_id = as_text(field(bot, "id"))
    account = as_text(meta.get("account_id"))
    if not account and accounts:
        account = as_text(accounts[0].get("account_id") or accounts[0].get("id"))
    account = account or bot_id
    own = next((a for a in accounts if as_text(a.get("account_id") or a.get("id")) == account), {})
    channel = (as_text(meta.get("_kenh")) or as_text(own.get("channel"))
               or as_text(field(bot, "channel")) or default_channel)
    return Place(channel, account, as_text(meta.get("chat_id")), is_private(meta),
                 as_text(meta.get("chat_title")),
                 as_text(meta.get("user_name")) or as_text(meta.get("username")), bot_id, meta)


def agent_slug(agent):
    """An Agent is stored as {brain, slug}."""
    return as_text(agent.get("slug") if isinstance(agent, dict) else agent)


def chosen_colleague(bot, choice, agent_exists=None):
    """The Agent speaking instead of the bot's own, as {brain, slug}, or None.

    Only the slug changes: the colleague lives in the same brain.
    """
    choice = as_dict(choice)
    slug = safe_id(choice.get("slug"))
    own = as_dict(bot).get("_own_agent", field(bot, "agent"))
    if not slug or slug == agent_slug(own) or as_text(choice.get("bot_id")) != as_text(field(bot, "id")):
        return None
    agent = {**as_dict(own), "slug": slug}
    if agent_exists is not None and not attempt_now("agent lookup", agent_exists, agent, default=False):
        return None
    return agent


def for_chat(bot, meta, choices=None, exception=None, agent_exists=None):
    """A copy of the bot as this chat sees it. The stored record stays untouched.

    choices holds "agent" and "speak_when", from the message or a chat row.
    Applying twice gives the same as once: we always start from the bot's own values.
    """
    bot, choices = dict(as_dict(bot)), as_dict(choices)
    own_agent = bot.setdefault("_own_agent", field(bot, "agent"))
    own_level = bot.setdefault("_own_level", level_of(bot))
    own_speak = bot.setdefault("_own_speak_when", speak_when(bot))
    colleague = chosen_colleague(bot, choices.get("agent"), agent_exists)
    bot["_colleague"], bot[FIELD["agent"]] = colleague, colleague or own_agent
    when = as_dict(choices.get("speak_when"))
    fits = (not is_private(meta) and when.get("value") in SPEAK_VALUES
            and as_text(when.get("bot_id")) == as_text(field(bot, "id")))
    bot[FIELD["speak_when"]] = when["value"] if fits else own_speak
    exception = as_dict(exception)
    level = as_text(exception.get("muc_quyen"))
    bot[FIELD["level"]] = level or own_level
    raised = bool(level) and level in LEVELS and is_above(level, own_level)
    bot["_raised"] = {"name": as_text(exception.get("ten")), "level": level} if raised else None
    return bot


def scope_of(bot):
    value = field(bot, "scope")
    if value in (None, ""):
        return "nhom"
    return value if value in ("all", "nhom", "chon") else "chon"


def same_group_key(chat_id):
    """Telegram gives an upgraded group a new id: -123 becomes -100123."""
    text = as_text(chat_id).strip()
    return "-" + text[4:] if text.startswith("-100") and len(text) > 4 else text


def chat_in(chat_id, listed):
    wanted = same_group_key(chat_id)
    return bool(wanted) and any(
        same_group_key(x.get("chat_id") if isinstance(x, dict) else x) == wanted for x in as_list(listed))


def group_allowed(bot, chat_id):
    return scope_of(bot) == "all" or chat_in(chat_id, field(bot, "groups"))
