"""One bot with every real unit of this group and fakes for the rest of the app."""
import atexit
import re
import shutil
import tempfile

from _bot_room import Clock, vi
from bot_bells import Bells
from bot_gate import Gate
from bot_ledger import TurnLog
from bot_memory import ChatMemory
from bot_money import ToolFigures
from bot_profile import FIELD
from bot_turn import TurnEngine
from bot_waiting import WaitingList
from _bot_prompt_stub import PromptBuilder
from test_bot_memory import Inbox


class Says:
    def __init__(self, text, **more):
        self.text = text
        self.__dict__.update(more)


class Fail(str):
    """What call_ai gives when the engine failed: a bare string."""


def take(pattern):
    def cut(text):
        found = re.search(pattern, text)
        return (text.replace(found[0], ""), found[1]) if found else (text, "")
    return cut


class World:
    """says: text, Says, Fail or a function of the request. during: runs while the bot waits."""

    def __init__(self, says="Dạ còn ạ", bot=None, **here):
        self.dir = tempfile.mkdtemp()
        atexit.register(shutil.rmtree, self.dir, True)
        self.clock, self.box = Clock(), Inbox()
        self.bot = {"id": "b", "name": "Mây", "icon": "🌸", "enabled": True, FIELD["scope"]: "all",
                    FIELD["level"]: "suggest", FIELD["agent"]: {"brain": "B", "slug": "may"}, **(bot or {})}
        self.says, self.mode, self.exc, self.choice, self.off = says, "ai", None, {}, False
        self.verdict, self.docs, self.alive, self.during, self.store = None, {"co": False}, True, None, {}
        self.can, self.off_rules = {"images", "split", "reactions"}, set()
        self.sends, self.orders, self.asked, self.rung, self.judged, self.disclosed = [], [], [], [], [], []
        self.pictures, self.skipped, self.typed = [], [], False
        self.drafts, self.attached, self.saved_orders, self.answered, self.scopes, self.who = [], [], [], [], [], []
        self.log = TurnLog(self.dir, exists=lambda b: self.bot is not None, clock=self.clock)
        self.bells = Bells(notify=lambda text, link: self.rung.append(text), find_conversation=lambda *k: "c", recent=lambda i: [],
                           exists=lambda b: self.bot is not None, pick=vi, clock=self.clock, sleep=self.clock.sleep)
        gate = Gate(WaitingList(self.clock), get_bot=lambda b: self.bot if b == "b" else None, exception_for=lambda b, p: self.exc,
                    chat_choices=lambda p, m: self.choice, chat_off=lambda b, p: self.off, chat_mode=lambda p: self.mode,
                    name_called=lambda b, t, m: "Mây ơi" in t and not m.get("react_to"),
                    saw_picture=lambda b, t, m: self.pictures.append(t), pick=vi, clock=self.clock)
        prompts = PromptBuilder(
            read_agent=self.agent,
            rule_on=lambda b, code: code not in self.off_rules, channel_can=lambda ch, what: what in self.can,
            words=lambda n: f"<<{n}>>", profile=lambda *k: "hồ sơ " + "/".join(k), pick=vi)
        self.figures = ToolFigures()
        self.parts = dict(
            gate=gate, prompts=prompts, memory=ChatMemory(recent=self.box.recent, after=self.box.after, pick=vi), bells=self.bells,
            ledger=self.log, figures=self.figures, call_ai=self.call_ai, write_row=self.write_row,
            attach_sends=lambda p, s: self.attached.append(s), set_draft=lambda p, t, m: self.drafts.append((p.key, t, m)),
            judge_on=lambda b: self.verdict is not None, judge=lambda b, t, m: self.verdict,
            judge_undo=lambda v, p, c: self.judged.append(c), judge_said=lambda b, p, t, asks: self.judged.append(asks),
            judge_skipped=lambda b, t, m, code: self.skipped.append((t, code)), read_agent=self.agent,
            owner_typed_after=lambda p, since: self.typed, looks_like_question=lambda t: t.endswith("?"), find_docs=self.find_docs, memory_store=lambda b, p, draft: self.store,
            brain_dir=lambda b: "/srv/naota/brain", take_sends=lambda b, p, since: self._take("sends", since),
            take_orders=lambda b, p, since: self._take("orders", since), save_orders=lambda p, o: self.saved_orders.append(o),
            split_text=lambda t: t.split("[CHIA]"), split_mark="[CHIA]", take_private=take(r"\[RIENG:(.*?)\]"),
            take_reaction=take(r"\[TIM:(.*?)\]"), choose_images=self.choose, not_sent_yet=self.rest, disclose=self.disclose,
            server_folders=lambda b: ["/srv/naota"], delay_range=lambda b, p: (7, 7), uniform=lambda a, b: a,
            note_answer=self.answered.append, clock=self.clock, sleep=self.sleep, pick=vi)
        self.parts.update(here)
        self.engine = TurnEngine(**self.parts)

    async def sleep(self, seconds):
        if self.during:
            self.during()
        await self.clock.sleep(seconds)

    def _take(self, name, since):
        got = [x for x in getattr(self, name) if x.get("ts", since) >= since]
        setattr(self, name, [])
        return got

    def tool(self, text="", chat="7", ok=True, files=(), **more):
        self.sends.append({"channel": "telegram", "account_id": "a", "chat_id": chat, "ok": ok, "text": text,
                           "files": list(files), "ts": self.clock(), **more})

    async def call_ai(self, request, progress):
        self.asked.append(request)
        self.rows_when_asked = len(self.box.rows)
        says = self.says(request) if callable(self.says) else self.says
        says = await says if hasattr(says, "__await__") else says
        return Says(says) if type(says) is str else says

    @staticmethod
    def agent(agent):
        return {"name": {"may": "Mây", "khac": "Cộng Sự"}[agent["slug"]], "body": f"vai {agent['slug']} ở {agent['brain']}"}

    def find_docs(self, bot, text, scopes, place):
        self.scopes.append((text, scopes))
        return self.docs

    def write_row(self, row):
        mid = row.get("message_id")
        if mid and any(r["message_id"] == mid for r in self.box.rows):
            return 0
        return self.box.add(row["sender_type"], row["text"], mid, row["chat_id"], full=row, metadata=row["metadata"])["id"]

    def choose(self, text, who):
        self.who.append(who)
        paths = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)
        return re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text), [{"path": p} for p in paths if "khach" not in p]

    @staticmethod
    def rest(text, files, sends):
        for s in sends:
            text = text.replace(s["text"], "").strip() if s["text"] else text
            files = [f for f in files if f["path"] not in s["files"]]
        return text, files

    def disclose(self, bot, place, question, text, reached):
        self.disclosed.append(reached)
        return text + " (AI)" if "là ai" in text + question else text

    async def turn(self, text="còn không", chat="7", private=True, **meta):
        base = {"chat_id": chat, "chat_type": "private" if private else "group", "account_id": "a", "_kenh": "telegram",
                "user_name": "Vy", "user_id": "u1", "username": "vy", "message_id": f"m{len(self.box.rows)}"}
        return await self.engine.answer("b", text, {**base, **meta}, None, lambda: self.alive)

    def ai_rows(self):
        return [r for r in self.box.rows if r["sender_type"] == "ai"]

    def last(self):
        return self.log.rows("b")[-1]
