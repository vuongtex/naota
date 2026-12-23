"""The goal cluster put together. The app builds one GoalService from its Ports and uses only this."""
import goal_check
import goal_engine
import goal_prompt
from goal_card import Cards
from goal_check import Files
from goal_handoff import ChatWrites, Handoff
from goal_intake import Intake, message_ref
from goal_owner import Owner
from goal_step import Step
from goal_store import GoalStore
from goal_tool import GoalTool
from goal_work import Work


class GoalService:
    def __init__(self, ports):
        self.p = ports
        self.store = GoalStore(ports)
        self.work = Work(ports, self.store)
        self.step = Step(ports, self.store, self.work, self)
        self.intake = Intake(ports, self.store)
        self.tool = GoalTool(ports, self.intake)
        self.cards = Cards(ports, self.store, self.step)
        self.owner = Owner(ports, self.store, self.intake, self.step, self.cards)
        self.writes = ChatWrites(ports)
        self.handoff = Handoff(ports, self.store, self.step, self.writes)

    # The pulse
    async def wake(self, goal_id, kind="work"):
        return await self.step.wake(goal_id, kind)

    # The chat server
    def see_tool(self, brain_id, ref, event):
        self.writes.see(brain_id, ref, event)

    def after_turn(self, turn):
        """At the end of every chat turn, off the event loop. Never raises."""
        try:
            return self.intake.after_turn(turn, self.handoff.finish)
        finally:
            self.writes.forget(turn.get("brain_id"), message_ref(turn.get("session_id"),
                                                                 turn.get("message_id")))

    # Units that try another way, publish or watch
    def may_act(self, goal_id):
        """'' when Naota may act on this goal right now, else why not."""
        goal = self.store.get(goal_id)
        return self.step.may_act(goal, None)() if goal else "gone"

    def guards(self, goal):
        return goal_check.judge_guards(goal["frame"], Files(self.p.brain_root(goal["brain_id"])),
                                       self.p.pick)

    def judge_text(self, text, params):
        return goal_check.judge_text(text, params, self.p.pick)

    def compose(self, goal, base="", method="", info=None, words=None):
        """(prompt, kept head); see goal_prompt.compose."""
        with self.p.open_read() as conn:
            return goal_prompt.compose(self.p, conn, goal, base, method,
                                       self.p.engines.input_limit(info or {}), words)

    async def ask(self, prompt, before_call=None, system=goal_prompt.RULES, label="goal-trial"):
        """One text-only call whose budget the caller keeps."""
        return await goal_engine.ask(self.p, prompt, system, label, before_call)
