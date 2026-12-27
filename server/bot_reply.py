"""Turns what the AI wrote into what a customer may receive. Shared by real turns,
drafts for the owner, trials and answers passed on from staff."""
import re

import bot_marks as marks
from bot_text import as_list, as_text, attempt, attempt_now
from bot_words import say


_EMBED = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")


class Reply:
    """text: one block without marks. channel_text: may keep split marks. error: why the
    turn is broken. kind: "", "silent" or "owner". need: note for the owner, None if none.
    sources: names of the documents that were found."""

    __slots__ = ("text", "channel_text", "files", "error", "kind", "note", "need", "reaction",
                 "private", "warnings", "elsewhere", "sent_text", "sent_files", "prices", "sold_out", "sources", "said")

    def __init__(self):
        self.text = self.channel_text = self.error = self.kind = self.note = ""
        self.reaction = self.private = self.sent_text = ""
        self.need, self.files, self.warnings, self.elsewhere, self.sent_files = None, [], [], [], []
        self.prices, self.sold_out, self.sources, self.said = [], [], [], None

    @property
    def doubtful(self):
        """A price nobody gave, or an item called in stock that is not: the owner looks first."""
        return bool(self.prices or self.sold_out)


def get(thing, name, default=None):
    return thing.get(name, default) if isinstance(thing, dict) else getattr(thing, name, default)


class ReplyReader:
    """parts: the TurnParts handed to the engine; rule_on(bot, code), can(channel, what)."""

    def __init__(self, parts, rule_on, can):
        self.parts, self.rule_on, self.can = parts, rule_on, can

    def flat(self, text):
        """One block, whatever the split marks."""
        chunks = attempt_now("split", self.parts.split_text, text, default=None)
        chunks = [marks.drop_hidden(as_text(c)).strip() for c in chunks] if chunks else [marks.drop_hidden(text).strip()]
        return [c for c in chunks if c]

    def _set_text(self, reply, text, split):
        chunks = self.flat(text)
        reply.text = "\n\n".join(chunks)
        mark = as_text(self.parts.split_mark)
        reply.channel_text = f"\n{mark}\n".join(chunks) if split and mark and len(chunks) > 1 else reply.text

    async def read(self, bot, place, raw, *, question="", scopes=(), links=(), split=False, private_ok=False, sends=(), hold=""):
        """sends: what tools sent since the turn began, each {channel, account_id, chat_id, ok, text, files}.
        hold: "send" lets the customer hear "we are checking" when only the owner was told, "try" shows
        that line without counting it as told."""
        parts, reply = self.parts, Reply()
        here = [s for s in sends if s.get("ok") and place.key == tuple(as_text(s.get(k)) for k in ("channel", "account_id", "chat_id"))]
        reply.elsewhere = [s for s in sends if place.key != tuple(as_text(s.get(k)) for k in ("channel", "account_id", "chat_id"))]
        reply.sent_text = "\n".join(as_text(s.get("text")) for s in here if as_text(s.get("text")))
        reply.sent_files = [f for s in here for f in as_list(s.get("files"))]
        if raw is None or isinstance(raw, str):
            reply.error = as_text(raw).strip() or say("empty_reply", parts.pick)
            return reply
        text = as_text(get(raw, "text"))
        reply.warnings = [w for w in ([get(raw, "canh_bao")] if isinstance(get(raw, "canh_bao"), str) else as_list(get(raw, "canh_bao"))) if as_text(w)]
        if attempt_now("machine notice", marks.is_machine_notice, text, parts.is_plan_notice, default=False):
            reply.error = text.strip()
            return reply

        text, private = attempt_now("private reply mark", parts.take_private, text, default=None) or (text, "")
        text, reaction = attempt_now("reaction mark", parts.take_reaction, text, default=None) or (text, "")
        text, need = marks.take_need_human(text)
        early = get(raw, "need_human")
        need = early if isinstance(early, str) and (early or need is None) else need
        whole = text
        text, reply.kind, reply.note = marks.take_silence(text)
        if need is not None and self.rule_on(bot, "call_owner"):
            reply.need = " ".join(need.split())[:marks.NEED_LIMIT]
        elif need is not None and not text.strip() and not reply.kind:
            reply.kind = "silent"  # the owner turned the bell off, and there is nothing to say
        if place.private and (reply.kind == "owner" or reply.need is not None):
            self._answer_customer(reply, bot, place, whole, hold if not (here or private) else "")
            text = text if reply.said is None else reply.said
        if reaction and self.can(place.channel, "reactions") and self.rule_on(bot, "reactions"):
            reply.reaction = as_text(reaction)
        if private and private_ok:
            reply.private = "\n\n".join(self.flat(as_text(private)))
        if not reply.kind:
            who = {"place": place, "scopes": scopes, "question": question, "links": list(links), "bot": bot}
            chosen = await attempt("pictures", parts.choose_images, text, who, default=None, heavy=True)
            if chosen:
                text, files = chosen
                if self.can(place.channel, "images"):
                    reply.files = [f for f in as_list(files) if isinstance(f, dict) and as_text(f.get("path"))]
            else:
                text = _EMBED.sub("", as_text(text))  # nobody approved these pictures
            if here and (text.strip() or reply.files):
                text, reply.files = attempt_now("already sent", parts.not_sent_yet, text, reply.files, here, default=None) or (text, reply.files)
            self._set_text(reply, text, split and self.rule_on(bot, "split_messages"))
        folders = list(attempt_now("server folders", parts.server_folders, bot, default=()) or ())
        if marks.leaked_folder(reply.text, folders):  # only the lines that name a folder go
            safe = "\n".join(x for x in reply.channel_text.splitlines() if not marks.leaked_folder(x, folders))
            if safe.strip() and not marks.leaked_folder(safe, folders):
                self._set_text(reply, safe, reply.channel_text != reply.text)
        leak = marks.leaked_folder("\n".join([reply.text, reply.private] + [as_text(f.get("caption")) for f in reply.files]), folders)
        if leak:
            reply.error = say("leak", parts.pick, folder=leak)
        elif not (reply.text or reply.files or reply.kind or reply.need is not None or reply.reaction or reply.private or here):
            reply.error = say("empty_reply", parts.pick)
        return reply

    def _answer_customer(self, reply, bot, place, whole, hold):
        """The owner is told, and the customer still hears something: the words meant for them, or a
        short "we are checking" unless the owner asked for silence."""
        parts = self.parts
        said = as_text(attempt_now("customer words", parts.customer_words, whole, default="")) if parts.customer_words else ""
        if not said and hold and parts.holding_line:
            said = as_text(attempt_now("holding line", parts.holding_line, bot, place, hold == "send", default=""))
        if not said:
            return
        if reply.kind == "owner" and reply.need is None and self.rule_on(bot, "call_owner"):
            reply.need = as_text(reply.note)[:marks.NEED_LIMIT]
        reply.said, reply.kind = said, ""

    def disclose(self, bot, place, question, reply, reached):
        """Add the "I am an AI" words the law asks for, just before the reply leaves."""
        if not reply.text:
            return
        added = attempt_now("AI disclosure", self.parts.disclose, bot, place, question, reply.text, reached, default=None)
        if as_text(added) and added != reply.text:
            split = reply.channel_text != reply.text
            # The unit adds words before or after the reply: put them around the split text too.
            before, found, after = added.partition(reply.text)
            reply.channel_text = before + reply.channel_text + after if split and found else added
            reply.text = added
