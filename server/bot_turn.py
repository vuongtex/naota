"""One turn of a customer bot: from the customer's message to what the customer gets."""
import asyncio
import os
import random
import time
from collections import OrderedDict

import bot_money as money
import stock_check
from bot_bells import may_leave_to_owner
from bot_marks import has_media, is_stuck
from bot_profile import (SPEAK_AUTO, ZALO_PERSONAL, chat_type_of, docs_only, field, is_above, level_of, place_of,
                         speak_when)
from bot_reply import Reply, ReplyReader
from bot_text import (Parts, as_dict, as_list, as_number, as_text, attempt, attempt_now, one_line, plain_copy,
                      short_name)
from bot_words import say

STUCK_IN_A_ROW = 2
PLUGIN_WAIT = 3.0
STUCK_CHATS = 5000

LEFT_TO_OWNER, SILENT = "bot_bao_chu", "bot_tu_im"
PRIVATE_ONLY, REACTED = "bot_private_reply_only", "bot_reacted_only"
TAKEN, TYPED_MORE = "taken_over_while_waiting", "khach_nhan_them"
NO_DOCS, BROKEN_AUTO = "khong_co_tai_lieu", "loi_tu_dong"


class TurnParts(Parts):
    """What a turn needs. Each may be plain or async unless noted; plain ones marked (t)
    run in a worker thread. place is a bot_profile.Place."""

    NAMES = (
        # Units of this group: Gate, PromptBuilder, ChatMemory, Bells, TurnLog, ToolFigures.
        "gate", "prompts", "memory", "bells", "ledger", "figures",
        # call_ai(request, progress) -> object {text, canh_bao, need_human}, or a string: the error.
        "call_ai",
        # Inbox. write_row(row) -> row id, 0 for a repeat. attach_sends(place, sends): beside the
        # newest customer row. set_draft(place, text, message_id).
        "write_row", "attach_sends", "set_draft",
        # People. staff_busy(bot, place). owner_typed_after(place, since) -> bool. newer_text(place, seq) -> bool.
        # redo_limit: number. ceiling(channel) -> level or None (plain).
        "staff_busy", "owner_typed_after", "newer_text", "redo_limit", "ceiling",
        # Group judge. judge_on(bot). judge(bot, text, meta) -> {speak, reason, reaction, docs}.
        # judge_undo(verdict, place, code). judge_said(bot, place, text, asks). looks_like_question(text).
        # judge_skipped(bot, text, meta, code): the judge was never asked, and why.
        "judge_on", "judge", "judge_undo", "judge_said", "judge_skipped", "looks_like_question",
        # find_docs(bot, text, scopes, place) -> {co, khoi, nguon, links, notes} (t).
        # see_hear(bot, text, meta) -> {text, images, notes, remember} (t). plugin_lines(payload) (t).
        # read_agent({brain, slug}) -> {name}, memory_store(bot, place, draft) -> dict, time_line(meta) -> text, brain_dir(bot): plain.
        "find_docs", "see_hear", "plugin_lines", "read_agent", "memory_store", "time_line", "brain_dir",
        # Tools of this turn. take_sends(bot, place, since), take_orders(bot, place, since): each once.
        "take_sends", "take_orders", "save_orders",
        # Used by bot_reply, plain: split_text(text) -> chunks; split_mark: text; is_plan_notice(text);
        # take_private(text) and take_reaction(text) -> (text, found); not_sent_yet(text, files, sends)
        # -> (text, files); disclose(bot, place, question, text, reached) -> text; server_folders(bot) -> paths.
        # choose_images(text, who) -> (text without embeds, files) (t).
        "split_text", "split_mark", "is_plan_notice", "take_private", "take_reaction", "choose_images",
        "not_sent_yet", "disclose", "server_folders",
        # customer_words(answer) -> what in it is meant for the customer; holding_line(bot, place, count)
        # -> "we are checking" or "". sold_out(bot, place, text, since) -> items called in stock though
        # the tools showed none. All plain.
        "customer_words", "holding_line", "sold_out",
        # emoji_of(reaction) -> emoji, reason_words(code) -> text: for the log, plain.
        # delay_range(bot, place) -> (low, high) seconds. note_answer(bot_id), uniform(low, high): plain.
        "emoji_of", "reason_words", "delay_range", "note_answer", "clock", "sleep", "uniform", "pick")
    REQUIRED = ("gate", "prompts", "memory", "bells", "ledger", "call_ai", "write_row")


class _Turn:
    """Everything one turn knows. Never shared, so two turns of one bot cannot mix."""

    def __init__(self, bot, meta, text, clock):
        # Nothing callable may travel on to the AI, the inbox or the log.
        self.meta = plain_copy(as_dict(meta))
        self.on_compose = as_dict(meta).get("_on_compose")
        self.bot, self.text, self.place = bot, as_text(text), place_of(bot, meta)
        self.said = self.text  # what the customer said, also when it was a voice
        self.start, self.figures_from = clock(), 0
        self.called = self.judged = self.split = self.trial = self.draft = False
        self.verdict, self.docs, self.store = None, None, {}
        self.order = self.staff_answer = self.asked = self.recent = ""
        self.stage = None
        self.sources, self.chat, self.notes = [], [], []
        self.alive, self.was_on, self.was_off = None, False, False

    @property
    def scopes(self):
        given = self.meta.get("doc_scopes")
        return list(given) if isinstance(given, (list, tuple)) else [self.place.chat]


def _nothing(**extra):
    return {"text": "", "files": [], "im_lang": True, **extra}


class TurnEngine:
    def __init__(self, **parts):
        self.parts = parts = TurnParts(**parts)
        self._clock, self._sleep = parts.clock or time.time, parts.sleep or asyncio.sleep
        self.reader = ReplyReader(parts, parts.prompts.rule_on, parts.prompts.can)
        self._stuck = OrderedDict()

    # A real turn

    async def answer(self, bot_id, text, meta, progress=None, alive=None):
        """What the channel sends to the customer. alive(): false once the connector was stopped."""
        parts, meta = self.parts, as_dict(meta)
        bot = parts.gate.bot_for(bot_id, meta)
        if bot is None:
            return _nothing()
        t = _Turn(bot, meta, text, self._clock)
        t.alive, t.was_on = alive, field(bot, "enabled") is True
        called, join = parts.gate.is_called(bot, t.meta, t.text), bool(t.meta.get("member_join"))
        if not t.place.private and not called and not join:
            parts.gate.not_called(bot, t.text, t.meta, late=True)
        ceiling = self._ceiling(t)
        if ceiling is not None and is_above(level_of(bot), ceiling):
            return _nothing(refused="permission_ceiling")
        if t.meta.get("log_only"):
            await self.write_customer(bot, t.meta, t.text)
            return _nothing()
        if parts.gate.why_silent(bot, t.meta, t.text):
            return _nothing()
        t.was_off = self._chat_off(t)
        t.called = called or join
        t.judged = not t.called and speak_when(bot) == SPEAK_AUTO
        if await self._person_here(t):
            await self.write_customer(bot, t.meta, t.text)
            if t.judged:
                await attempt("judge", parts.judge_skipped, bot, t.text, t.meta, "taken_over")
            return _nothing()
        if t.judged:
            silent = await self._judge(t)
            if silent is not None:
                return silent
        await self.write_customer(bot, t.meta, t.text)
        await attempt("typing sign", t.on_compose)
        try:
            return await self._finish(t, await self._ask(t, progress))
        except asyncio.CancelledError:
            parts.memory.undo(t.store, keep_heard=True)
            if t.verdict:
                attempt_now("judge", self._undo_later, t)
            raise
        except Exception as exc:
            reply = Reply()
            reply.error = f"{type(exc).__name__}: {exc}"
            return await self._broken(t, reply)

    def _undo_later(self, t):
        """The turn is being cancelled and may not wait: hand the note to the loop."""
        asyncio.get_running_loop().create_task(attempt("judge", self.parts.judge_undo, t.verdict, t.place, "turn_failed"))

    def _ceiling(self, t):
        if self.parts.ceiling is None:
            return None
        return attempt_now("ceiling", self.parts.ceiling, t.place.channel, default="unknown")

    async def _judge(self, t):
        """None when the bot may speak, else the silent result."""
        parts = self.parts
        if await attempt("judge switch", parts.judge_on, t.bot, default=False):
            verdict = as_dict(await attempt("judge", parts.judge, t.bot, t.text, t.meta))
            if verdict.get("speak") is True:
                t.verdict, t.docs = verdict, verdict.get("docs")
                return None
            if as_text(verdict.get("reason")):
                self._skipped(t, verdict["reason"])
            sign = as_text(verdict.get("reaction"))
            return _nothing(reaction=sign) if sign and self._may_react(t) else _nothing()
        if not await attempt("question check", parts.looks_like_question, t.text, default=False):
            return _nothing()
        t.docs = as_dict(await attempt("documents", parts.find_docs, t.bot, t.text, t.scopes, t.place, heavy=True))
        if t.docs.get("co"):
            return None
        self._skipped(t, NO_DOCS)
        return _nothing()

    def _skipped(self, t, code):
        reason = as_text(attempt_now("reason", self.parts.reason_words, code)) or code
        self._log(t, bo_qua=code, dap=self._say("log_skipped", reason=reason))

    def _say(self, key, **fields):
        return say(key, self.parts.pick, **fields)

    def _may_react(self, t):
        return self.reader.can(t.place.channel, "reactions") and self.reader.rule_on(t.bot, "reactions")

    # Getting ready and asking the AI

    async def _ask(self, t, progress=None):
        parts, place, bot, meta = self.parts, t.place, t.bot, t.meta
        t.figures_from = parts.figures.mark() if parts.figures else 0
        store = attempt_now("memory", parts.memory_store, bot, place, t.draft)
        store = store if isinstance(store, dict) else {}
        # A draft works on a copy: a real turn may be running in the same chat.
        t.store = plain_copy(store) if t.draft else store
        ids = [as_text(x) for x in [meta.get("message_id")] + as_list(meta.get("message_ids")) if as_text(x)]
        if has_media(t.text, meta):
            await attempt("stage", t.stage, "image")
        elif t.docs is None:
            await attempt("stage", t.stage, "docs")
        seeing = asyncio.ensure_future(attempt("pictures and voice", parts.see_hear, bot, t.text, meta, heavy=True))

        async def documents():
            if t.docs is not None:
                return t.docs
            # A voice message has no words to search with until it was heard.
            words = t.text if t.text.strip() else as_text(as_dict(await asyncio.shield(seeing)).get("text"))
            return await attempt("documents", parts.find_docs, bot, words or t.order or t.asked or t.recent, t.scopes, place,
                                 heavy=True)

        async def group():
            asks = bool(t.text.strip() or has_media(t.text, meta))
            return "" if place.private else await attempt("group", parts.memory.group_context, place.key, ids, asks, default="", heavy=True)

        seen, docs, facts, address, plugin, context = await asyncio.gather(
            seeing, documents(), attempt("customer facts", parts.prompts.private_facts, place, meta, default=("", {}), heavy=True),
            attempt("address", parts.prompts.address_hint, bot, place, meta, default=""), self._plugin(t), group())
        seen, t.docs = as_dict(seen), as_dict(docs)
        t.notes = [as_text(n) for n in as_list(seen.get("notes")) + as_list(t.docs.get("notes")) if as_text(n)]
        public = bool(meta.get("private_reply_allowed")) and not place.private
        t.split = not public and self.reader.can(place.channel, "split")
        system = await asyncio.to_thread(
            parts.prompts.compose, bot, place, called=t.called, hard_ok=may_leave_to_owner(bot, meta), split=t.split,
            docs=t.docs, profile=facts[0], ad=facts[1], address=address, labels=as_list(meta.get("zalo_labels")),
            plugin=plugin, group=context, order=t.order, staff_answer=t.staff_answer, asked=t.asked)

        words, images, told = as_text(seen.get("text")) or t.text, as_list(seen.get("images")), ""
        t.said, remember = words, parts.memory.remembered(words, len(images))
        # What this turn heard or saw. Without a description of the pictures their number is kept.
        learned = seen.get("remember") or (remember if words != t.text else "")
        if place.private and level_of(bot) != "full":
            ready = parts.memory.prepare(t.store, place.key, words, ids, len(images), typed=t.text)
            parts.memory.heard(t.store, learned, complete=bool(seen.get("remember")))
            history, told, words, remember = ready.history, ready.shop, ready.customer, ready.remember
            asking = words
        else:
            asking = words
            name = "" if place.private or meta.get("member_join") else short_name(meta.get("user_name") or meta.get("username"))
            if name and remember:  # one memory for many people: it must know who said what
                asking, remember = f"[{name}] {words}".strip(), f"[{name}] {remember}"
            if place.private:
                told, asking = parts.memory.since(t.store, place.key, words, ids, len(images))
                parts.memory.heard(t.store, learned)
                if asking != words:
                    words, remember = asking, asking
            else:
                parts.memory.begin(t.store)
            history = [dict(m) for m in as_list(t.store.get("bot")) if isinstance(m, dict)]
        t.sources = [system]
        t.chat = [told, words, context, t.asked, t.staff_answer] + [as_text(m.get("content")) for m in history[-30:]]
        # A picture without a word is a message too.
        question = self._question(t, told, asking if words or not images else remember)
        request = {"bot": bot, "place": place, "meta": {k: v for k, v in meta.items() if not k.startswith("_")},
                   "system": system, "history": history, "question": question, "remember": remember,
                   "images": images, "memory": t.store, "level": level_of(bot)}
        await attempt("stage", t.stage, "think")
        try:
            return await parts.call_ai(request, progress)
        except Exception as exc:
            return one_line(f"{type(exc).__name__}: {exc}", 500)

    def _question(self, t, told, asking):
        """Only for the AI: the inbox and the log keep the customer's words as they are.
        The label stands before the customer's words and nothing else; a real person is read last."""
        prompts, data = self.parts.prompts, t.meta.get("attached_data")
        out = [as_text(attempt_now("time line", self.parts.time_line, t.meta)), as_text(t.meta.get("ghi_chu_dau")), told]
        if data:
            out.append(prompts.attached(data if isinstance(data, str) else money.flatten(data)))
        out += [prompts.customer_label(), asking] if asking.strip() else [prompts.next_message()]
        if t.order:  # what stands last is what the AI follows best
            out.append(prompts.order_reminder(t.order))
        return "\n".join(x for x in out if x)

    async def _plugin(self, t):
        bot, place, meta = t.bot, t.place, t.meta
        if self.parts.plugin_lines is None:
            return []
        # An old bot has no account of its own; its id stands in for one everywhere else.
        payload = {"channel": place.channel, "account_id": "" if place.account == place.bot_id else place.account,
                   "bot_id": place.bot_id, "chat_type": chat_type_of(meta), "chat_id": place.chat,
                   "sender_id": "" if meta.get("member_join") else as_text(meta.get("user_id")),
                   "vault_root": str(attempt_now("brain", self.parts.brain_dir, bot) or ""), "trial": t.trial}
        try:
            return as_list(await asyncio.wait_for(attempt("plugin", self.parts.plugin_lines, payload, heavy=True), PLUGIN_WAIT))
        except asyncio.TimeoutError:
            return []

    async def _read(self, t, raw):
        parts = self.parts
        sends = await attempt("sends", parts.take_sends, t.bot, t.place, t.start) or ()
        orders = await attempt("orders", parts.take_orders, t.bot, t.place, t.start)
        if orders and t.place.private and not t.trial:
            await attempt("orders", parts.save_orders, t.place, orders)
        reply = await self.reader.read(
            t.bot, t.place, raw, question=t.text, scopes=t.scopes, links=as_list(as_dict(t.docs).get("links")),
            split=t.split, private_ok=bool(t.meta.get("private_reply_allowed")), sends=list(sends),
            hold="try" if t.trial else "" if t.draft else "send")
        reply.warnings = [as_text(w) for w in reply.warnings] + t.notes
        reply.sources = [as_text(name) for name in as_list(as_dict(t.docs).get("nguon")) if as_text(name)]
        return reply

    async def _prices(self, t, reply):
        """Prices nothing explains. A fault here never holds a reply back."""
        figures = self.parts.figures.take((t.place.bot_id, t.place.chat), t.figures_from) if self.parts.figures else ()
        if reply.error or not reply.text:
            return []
        return await attempt("price check", money.unseen_prices, t.bot, reply.text, t.sources, t.chat, figures,
                             default=[], heavy=True)

    async def _sold_out(self, t, reply):
        if reply.error or not reply.text or not self.parts.sold_out:
            return []
        return as_list(await attempt("stock check", self.parts.sold_out, t.bot, t.place, reply.text, t.start, default=[]))

    # Ending the turn: the one place that decides what leaves

    async def _finish(self, t, raw):
        parts, place = self.parts, t.place
        reply = await self._read(t, raw)
        reply.prices, reply.sold_out = await self._prices(t, reply), await self._sold_out(t, reply)
        if reply.error:
            return await self._broken(t, reply)
        parts.bells.healthy(place.bot_id)
        speaks, by_tool = bool(reply.text or reply.files) and not reply.kind, self._by_tool(reply)
        if speaks and reply.text and not reply.doubtful and await self._mode(t) != "draft":
            await self._pace(t)
        need_rang, end = False, await self._overtaken(t, speaks)
        if not end and reply.need is not None and (speaks or by_tool):
            need_rang = await attempt("bell", parts.bells.ring, t.bot, place,
                                      parts.bells.need_reason(reply.need, t.text), default=False)
            end = await self._overtaken(t, speaks)  # ringing took time, look again
        draft = not end and await self._mode(t) == "draft"
        if end:
            return await self._dropped(t, reply, end)
        if draft or reply.doubtful:
            reply.reaction = reply.private = ""
        if speaks and (draft or reply.doubtful):
            return await self._held(t, reply, draft, need_rang)
        if speaks or by_tool:
            return await self._sent(t, reply, need_rang, by_tool)
        return await self._quiet(t, reply)

    @staticmethod
    def _by_tool(reply):
        """Tools already gave the customer everything there was to say."""
        return bool(reply.sent_text or reply.sent_files) and not (reply.text or reply.files) and reply.kind != "owner"

    async def _pace(self, t):
        """Wait like a person would; the time spent writing counts."""
        if os.environ.get("NAOTA_NO_REPLY_DELAY") == "1" or self._ceiling(t) is not None:
            return
        low, high = await attempt("delay", self.parts.delay_range, t.bot, t.place) or (0, 0)
        wait = (self.parts.uniform or random.uniform)(as_number(low), as_number(high)) - (self._clock() - t.start)
        if wait > 0:
            await self._sleep(wait)

    def _chat_off(self, t):
        return bool(attempt_now("chat switch", self.parts.gate.parts.chat_off, t.bot, t.place, default=False))

    async def _mode(self, t):
        return await attempt("chat mode", self.parts.gate.parts.chat_mode, t.place, default="ai")

    async def _person_here(self, t):
        if await self._mode(t) == "human":
            return True
        return t.place.private and bool(await attempt("staff", self.parts.staff_busy, t.bot, t.place, default=False))

    async def _overtaken(self, t, speaks):
        """The last look before anything leaves: a reason code when it must not."""
        zalo = t.place.channel == ZALO_PERSONAL and t.place.private
        if zalo and await attempt("owner typing", self.parts.owner_typed_after, t.place, t.start, default=False):
            return TAKEN
        more = (zalo and speaks and t.meta.get("seq_cuoi") is not None
                and as_number(t.meta.get("bo_do_n")) < as_number(self.parts.redo_limit, 1)
                and await attempt("newer message", self.parts.newer_text, t.place, t.meta["seq_cuoi"], default=False))
        if await self._person_here(t) or (t.alive is not None and not t.alive()):
            return TAKEN
        try:
            now = self.parts.gate.parts.get_bot(t.place.bot_id)
        except Exception:  # cannot ask: nobody switched it off
            now = t.bot
        if not now or (t.was_on and field(now, "enabled") is not True) or (not t.was_off and self._chat_off(t)):
            return TAKEN
        return TYPED_MORE if more else ""

    def _log(self, t, reply=None, **row):
        docs = as_dict(t.docs)
        self.parts.ledger.record(t.place.bot_id, **{
            "ts": self._clock(), "chat_id": t.place.chat, "chat_type": chat_type_of(t.meta),
            "user_name": t.place.customer, "hoi": t.text, "co_tai_lieu": bool(docs.get("co")),
            "nguon": as_list(docs.get("nguon")), "muc_quyen": level_of(t.bot),
            "canh_bao": " · ".join(reply.warnings) if reply else "", **row})

    async def _not_said(self, t, reply, code):
        """The turn told the customer nothing: put memory and the judge right."""
        self.parts.memory.undo(t.store, keep_heard=True)
        if t.verdict:
            await attempt("judge", self.parts.judge_undo, t.verdict, t.place, code)
        if reply.elsewhere:
            await attempt("sends", self.parts.attach_sends, t.place, reply.elsewhere)

    async def _broken(self, t, reply):
        self._count_stuck(t, True)
        self._log(t, reply, loi=reply.error, bi=True,
                  dap=reply.sent_text or self._say("log_broken_auto" if t.judged else "log_broken"), bo_qua=BROKEN_AUTO if t.judged else "")
        await self._not_said(t, reply, "turn_failed")
        await attempt("bell", self.parts.bells.failed, t.bot, t.place, reply.error, bool(reply.sent_text or reply.sent_files))
        return _nothing(failed=True)

    async def _dropped(self, t, reply, code):
        self._log(t, reply, bo_qua=code, dap=reply.sent_text or self._say("log_taken" if code == TAKEN else "log_typed_more"))
        await self._not_said(t, reply, "taken_over")
        if code == TAKEN and (reply.kind == "owner" or reply.need is not None):
            # A person is on it, but may not have seen what the AI was missing.
            await attempt("bell", self.parts.bells.hard_question, t.bot, t.place, t.text, reply.note or reply.need or "", t.start)
        return _nothing(khach_nhan_them=True) if code == TYPED_MORE else _nothing()

    async def _held(self, t, reply, draft, need_rang):
        """The reply waits for the owner; the customer gets nothing."""
        parts, rang = self.parts, need_rang
        self.reader.disclose(t.bot, t.place, t.said, reply, False)
        await attempt("draft", parts.set_draft, t.place, reply.text, as_text(t.meta.get("message_id")))
        if reply.doubtful:
            words = self.held_words(t.place.customer, reply)
            rang = await attempt("bell", parts.bells.ring, t.bot, t.place, words, default=False) or rang
        self._log(t, reply, dap=reply.text, chuyen_nguoi=rang, bi=self._is_stuck(t, reply))
        await self._not_said(t, reply, "owner_review")
        why = {k: True for k, found in (("price_held", reply.prices), ("stock_held", reply.sold_out)) if found}
        return _nothing(**(why or {"draft": True}))

    def held_words(self, customer, reply):
        """The owner's bell for a reply that waits."""
        notes = [money.alert(customer, reply.prices, self.parts.pick)] if reply.prices else []
        if reply.sold_out:
            notes.append(stock_check.owner_note(reply.sold_out, customer))
        return "\n".join(notes)

    async def _quiet(self, t, reply):
        """Nothing in words for the customer, on purpose."""
        parts, extra, rang = self.parts, {}, False
        if reply.reaction:
            extra["reaction"] = reply.reaction
        if reply.private:
            extra["private_reply"] = reply.private
        if reply.kind == "owner" or reply.need is not None:
            code, extra["bao_chu"] = LEFT_TO_OWNER, True
            rang = await attempt("bell", parts.bells.hard_question, t.bot, t.place, t.text,
                                 reply.note or reply.need or "", t.start, default=False)
        else:
            code = SILENT if reply.kind or not extra else PRIVATE_ONLY if reply.private else REACTED
        note = reply.note or reply.need
        if code == LEFT_TO_OWNER:
            said = self._say("log_left_note", note=note) if note else self._say("log_left")
        elif code == PRIVATE_ONLY:
            said = self._say("log_private", text=reply.private[:300])
        elif code == REACTED:
            said = self._say("log_reacted", emoji=as_text(attempt_now("emoji", parts.emoji_of, reply.reaction)) or reply.reaction)
        else:
            said = self._say("log_silent")
        self._log(t, reply, bo_qua=code, dap=reply.sent_text or said, chuyen_nguoi=rang, bi=reply.need is not None)
        self._count_stuck(t, False)
        await self._not_said(t, reply, "agent_silent")
        attempt_now("answer count", parts.note_answer, t.place.bot_id)
        return _nothing(**extra)

    async def _sent(self, t, reply, need_rang, by_tool):
        parts, place = self.parts, t.place
        result, row_id = _nothing(delivered=True) if by_tool else {}, 0
        if not by_tool:
            self.reader.disclose(t.bot, place, t.said, reply, True)
            result = {"text": reply.channel_text, "files": reply.files, "im_lang": False}
            if not t.meta.get("_defer_delivery"):
                sending = place.channel == ZALO_PERSONAL
                row_id = await self.write_bot(t.bot, place, reply.text, reply.files, sends=reply.elsewhere, sending=sending)
                if sending and row_id:
                    result["_zalo_delivery_row_id"] = row_id
        if reply.elsewhere and not row_id:
            await attempt("sends", parts.attach_sends, place, reply.elsewhere)
        reaction = reply.reaction or (as_text(as_dict(t.verdict).get("reaction")) if self._may_react(t) else "")
        if reaction:
            result["reaction"] = reaction
        if reply.private:
            result["private_reply"] = reply.private
        if reply.sent_text or reply.sent_files:
            what = one_line(reply.sent_text, 200) or ", ".join(os.path.basename(as_text(f)) for f in reply.sent_files)
            reply.warnings.append(f"{self._say('already_sent')} {what}")
        if reply.warnings:
            result["canh_bao"] = " · ".join(reply.warnings)
        said, stuck = "\n".join(x for x in (reply.sent_text, reply.text) if x), self._is_stuck(t, reply)
        rang = await self._stuck_bell(t, reply, stuck) or need_rang
        self._log(t, reply, dap=said, chuyen_nguoi=rang, bi=stuck)
        parts.memory.said(t.store, reply.sent_text, reply.text)
        if not place.private and speak_when(t.bot) == SPEAK_AUTO:
            await attempt("judge", parts.judge_said, t.bot, place, said, "?" in said)
        attempt_now("answer count", parts.note_answer, place.bot_id)
        return result

    # Stuck twice in a row

    def _is_stuck(self, t, reply):
        return is_stuck(f"{reply.sent_text}\n{reply.text}", need_human=reply.need is not None, docs_only=docs_only(t.bot),
                        reads_docs=level_of(t.bot) == "read_docs", found=bool(as_dict(t.docs).get("co")))

    def _count_stuck(self, t, stuck):
        """How many turns in a row this chat has been stuck. Turns nobody asked for do not count."""
        key = (t.place.bot_id, *t.place.key)
        if t.judged:
            return 0
        count = self._stuck.pop(key, 0) + 1
        if not stuck:
            return 0
        self._stuck[key] = count
        if len(self._stuck) > STUCK_CHATS:
            self._stuck.popitem(last=False)
        return count

    async def _stuck_bell(self, t, reply, stuck):
        # With a note from the AI the owner was told at once, so the count starts over.
        count = self._count_stuck(t, stuck and reply.need is None)
        if count < STUCK_IN_A_ROW:
            return False
        self._count_stuck(t, False)
        return await attempt("bell", self.parts.bells.ring, t.bot, t.place,
                             self.parts.bells.stuck_reason(count, t.text), default=False)

    def forget(self, bot_id):
        for key in [k for k in self._stuck if k[0] == bot_id]:
            del self._stuck[key]

    # Used from outside a turn

    async def draft(self, bot_id, meta, text, order="", staff_answer="", asked="", trial=False, *,
                    bot=None, docs=None, recent=(), progress=None, stage=None):
        """Write a reply for the owner to read (order, trial) or for a colleague's answer.

        bot: a record with everything applied, then the store is not read. docs: what find_docs gave
        earlier. recent: words of the last messages, to search with when there is nothing else.
        stage(code): "image" or "docs", then "think".
        Returns a bot_reply.Reply, None when the bot is gone. Nothing is written anywhere; call
        finish() when the reply leaves. Prices are checked for a colleague's answer only.
        """
        bot = bot or self.parts.gate.bot_for(bot_id, as_dict(meta))
        if bot is None:
            return None
        t = _Turn(bot, meta, text, self._clock)
        t.called, t.draft, t.trial, t.docs, t.stage = True, True, trial, docs, stage
        t.order, t.staff_answer, t.asked = as_text(order), as_text(staff_answer), as_text(asked)
        t.recent = recent if isinstance(recent, str) else "\n".join(as_text(x) for x in recent or ())
        reply = await self._read(t, await self._ask(t, progress))
        if staff_answer:
            reply.prices, reply.sold_out = await self._prices(t, reply), await self._sold_out(t, reply)
        return reply

    def finish(self, bot_id, meta, reply, reached, question="", bot=None):
        """Add the AI disclosure. reached: the customer gets it now, not only the owner.

        question: what the customer just asked, so "are you a person?" gets an honest answer.
        """
        bot = bot or self.parts.gate.bot_for(bot_id, as_dict(meta))
        if bot:
            self.reader.disclose(bot, place_of(bot, meta), as_text(question), reply, reached)
        return reply

    async def write_customer(self, bot, meta, text):
        meta, place = as_dict(meta), place_of(bot, meta)
        username = as_text(meta.get("username"))
        return await attempt("inbox write", self.parts.write_row, {
            "channel": place.channel, "account_id": place.account, "chat_id": place.chat, "bot_id": place.bot_id,
            "chat_type": chat_type_of(meta), "chat_title": place.title, "sender_type": "customer",
            "sender_id": as_text(meta.get("user_id")) or username, "sender_name": as_text(meta.get("user_name")) or username,
            "text": as_text(text), "message_id": as_text(meta.get("message_id")), "sent_at": meta.get("sent_at"),
            "received_at": meta.get("received_at"), "avatar": as_text(meta.get("user_avatar")),
            "metadata": {"username": username}, "conversation_metadata": as_dict(meta.get("conversation_metadata")),
        }, default=0) or 0

    async def write_bot(self, bot, place, text, files=(), error="", sends=(), sending=False):
        """One row of the bot. Returns its id, 0 when there was nothing to write."""
        paths = [as_text(f.get("path") if isinstance(f, dict) else f) for f in files or ()]
        paths = [p for p in paths if p][:10]
        if not as_text(text).strip() and not paths:
            return 0
        meta = {"loi": as_text(error)[:300], "files": paths, "sends": list(sends or ()),
                "bot_icon": as_text(field(bot, "icon"))[:40], "zalo_delivery": {"state": "sending"} if sending else None}
        name = as_text(field(bot, "name"))
        if bot.get("_colleague"):
            agent = attempt_now("agent", self.parts.read_agent, bot["_colleague"])
            name = one_line(as_dict(agent).get("name"), 80) or name
        return await attempt("inbox write", self.parts.write_row, {
            "channel": place.channel, "account_id": place.account, "chat_id": place.chat, "bot_id": place.bot_id,
            "chat_type": "private" if place.private else "group", "chat_title": place.title, "sender_type": "ai",
            "sender_id": place.bot_id, "sender_name": name, "text": as_text(text), "message_id": "",
            "metadata": {k: v for k, v in meta.items() if v},
        }, default=0) or 0
