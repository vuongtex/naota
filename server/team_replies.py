"""Who still owes the owner an answer: running, merging, retrying and restarting replies."""

import asyncio
import re

import team_prompts as prompts
from team_chat import ChatEffects, quota_left, typed_text
from team_kit import LEADER_ROW, TEXT_KEEP, Refused, resume_enabled
from team_turn import TurnRequest
from team_turn_store import ReplyStore

STALE_S = 600
IMAGES_WAIT_S = 120
RELAYED = re.compile(r"^\[#(\d+)\]")


class Live:
    """One reply being worked on in this process."""

    def __init__(self, team_id, agent_key, message_id, turn_id, kind):
        self.team_id, self.agent_key, self.message_id = team_id, agent_key, message_id
        self.turn_id, self.kind = turn_id, kind  # kind: reply, retry or volunteer
        self.mids, self.steered = [message_id], []
        self.begun = self.answered = False
        self.merged_into = None
        self.wait_told = self.task = self.request = self.pick = None


class ReplyEffects(ChatEffects):
    """Chat commands, plus closing the row in the same breath as the message is posted."""

    def __init__(self, service, live, *args):
        super().__init__(*args)
        self.service, self.live = service, live

    def before_post(self, result):
        if self.service.owns(self.live):
            super().before_post(result)
        elif any(op["op"] in ("open_job", "propose_job") and not op["admin"] for op in result.ops):
            result.notes.append(self.service.kit.say("job_late"))  # a later try answers this message

    def after_post(self, result):
        super().after_post(result)
        self.service.change(self.live, status="done", reason="", detail="", result_msg_id=result.message_id)


class ReplyService:
    def __init__(self, kit, turns):
        self.kit, self.ports, self.turns = kit, kit.ports, turns
        self.store = ReplyStore(kit)
        self.chat = None  # set by the room: chat and replies need each other
        self._open, self._all = {}, {}
        turns.on_steered = self._was_steered

    def change(self, live, **fields):
        if "detail" in fields:
            fields["detail"] = str(fields["detail"])[:TEXT_KEEP]
        return self.store.update(live.turn_id, live.team_id, live.message_id, live.agent_key, **fields)

    def owns(self, live):
        row = self.store.get(live.team_id, live.message_id, live.agent_key)
        return bool(row) and row["turn_id"] == live.turn_id and row["status"] in ("queued", "running")

    def push(self, team_id, message_id):
        rows = self.store.of(team_id, [message_id]).get(message_id, [])
        self.kit.push({"type": "team_replies", "team_id": team_id, "message_id": message_id, "replies": rows})
        return rows

    def _set(self, live, **fields):
        if self.change(live, **fields):
            self.push(live.team_id, live.message_id)

    # answering a message

    def launch(self, team_id, message_id, turns, files=(), text="", consider=False, in_turn=False):
        """Start the replies to one owner message. Runs on the loop."""
        kit = self.kit
        images = kit.spawn(self._describe(team_id, files, text)) if files and turns else None
        started = []
        for agent_key, turn_id in turns.items():
            live = Live(team_id, agent_key, message_id, turn_id, "reply")
            waits = [images] if images else []
            before = self._open.get((team_id, agent_key))
            if before and not before.answered:
                # The owner added something before the answer came: one turn reads it all.
                live.mids, live.steered = before.mids + live.mids, before.steered
                before.merged_into = message_id
                before.task.cancel()
                waits.append(before.task)
            if in_turn and started:
                waits.append(started[-1])
            self._open[(team_id, agent_key)] = live
            started.append(self._start(live, waits))
        if consider and self.ports.judge:
            kit.spawn(self._consider(team_id, message_id, started))

    def _start(self, live, waits=()):
        live.task = self.kit.spawn(self._run(live, waits), f"team-reply-{live.turn_id}")
        self._all[live.turn_id] = live
        live.task.add_done_callback(lambda _: self._ended(live))
        return live.task

    def _ended(self, live):
        self._all.pop(live.turn_id, None)
        if self._open.get((live.team_id, live.agent_key)) is live:
            del self._open[(live.team_id, live.agent_key)]
        if not live.begun:  # cut before its first step, so nothing in _run could close the row
            self.kit.spawn(self.kit.io(self._cut, live))

    async def _describe(self, team_id, files, text):
        """Turn images into words first; slow or broken, the answer goes ahead anyway."""
        work = asyncio.get_running_loop().run_in_executor(None, lambda: self.kit.quiet("docs", "describe", team_id, files, text))
        await asyncio.wait({work}, timeout=IMAGES_WAIT_S)

    async def _consider(self, team_id, message_id, started):
        if started:
            await asyncio.wait(started)
        await self.kit.io(self.kit.quiet, "judge", "consider", team_id, message_id)

    async def _run(self, live, waits):
        kit = self.kit
        live.begun = True
        try:
            if live.kind == "reply":
                await kit.io(self._relay, live)
            for task in waits:
                await asyncio.wait({task})
            live.request = await kit.io(self._request, live)
            if live.request:
                result = await self.turns.run(live.request)
                await kit.io(self._finish, live, result)
        except asyncio.CancelledError:
            await kit.io(self._cut, live)
            raise
        except Exception as exc:
            await kit.io(self._set, live, status="error", reason="internal", detail=str(exc) or type(exc).__name__)
            raise

    def _request(self, live):
        kit, ports = self.kit, self.ports
        team, message = ports.teams.get(live.team_id), ports.sessions.get(live.message_id)
        if not team or not message:
            self._set(live, status="error", reason="internal", detail=kit.say("msg_missing"))
            return None
        by_owner = message.get("author_kind") == "owner"
        texts = {m["id"]: m.get("content") or "" for m in ports.sessions.many(live.mids)}
        leader = team.get("leader_key") == live.agent_key
        if live.kind == "volunteer":
            who = "Chủ" if by_owner else kit.name_or_gone(message.get("author_ref"))
            role, asked = "member_volunteer", False
            instruction = prompts.volunteer_prompt(who, live.message_id, bool(live.pick.get("clarify")), live.pick.get("missing"))
        else:
            role, asked = "leader_reply" if leader else "member_reply", by_owner

            def instruction():
                may_open = quota_left(kit, live.team_id)[0] > 0
                return prompts.reply_prompt(live.mids, live.steered, may_open, leader and not may_open)

        def answered():
            live.answered = True

        return TurnRequest(
            live.team_id, live.agent_key, role, instruction, query="\n".join(texts.values()), message_ids=list(live.mids),
            reply_to=live.message_id, owner_asked=asked, turn_id=live.turn_id, on_answer=answered,
            effects=ReplyEffects(self, live, self.chat, team, live.agent_key, live.message_id, asked),
            on_start=lambda provider, model: kit.io(self._set, live, status="running", reason="answering", detail="",
                                                    engine=provider, model=model),
            on_wait=lambda row: self._waiting(live, row))

    async def _waiting(self, live, row):
        if row["team_id"] != live.wait_told and not live.steered:
            live.wait_told = row["team_id"]
            await self.kit.io(self._say_waiting, live, row["team_id"])

    def _say_waiting(self, live, holder):
        other = self.ports.teams.get(holder) if holder != live.team_id else None
        self._set(live, status="running", reason="waiting_busy", detail=(other or {}).get("name") or "")

    def _finish(self, live, result):
        status, reason, detail = row_outcome(result)
        self.change(live, status=status, reason=reason, detail=detail, result_msg_id=result.message_id)
        self.push(live.team_id, live.message_id)
        if live.kind == "volunteer":
            self.kit.quiet("judge", "outcome", live.team_id, live.message_id, live.agent_key, result.message_id)
        self.kit.quiet("judge", "event", live.team_id, "turn_done", {"agent_key": live.agent_key, "message_id": result.message_id})

    def _cut(self, live):
        if live.merged_into:
            self._set(live, status="done", reason="merged", detail=live.merged_into)
        else:
            self._set(live, status="error", reason="interrupted", detail="")
        if live.kind == "volunteer":
            self.kit.quiet("judge", "outcome", live.team_id, live.message_id, live.agent_key, None)

    # a message for somebody in the middle of a step

    def _relay(self, live):
        message = self.ports.sessions.get(live.message_id)
        if message and self.ports.steer:
            self.kit.quiet("steer", "send", f"team:{live.team_id}:{live.agent_key}", f"[#{live.message_id}] {message.get('content') or ''}")

    def _was_steered(self, team_id, agent_key, texts):
        """Called by the relay box, on any thread, when the running step has read these."""
        read = [int(hit.group(1)) for hit in (RELAYED.match(str(text)) for text in texts) if hit]
        self.kit.on_loop(self._mark_steered, team_id, agent_key, read)

    def _mark_steered(self, team_id, agent_key, read):
        live = self._open.get((team_id, agent_key))
        if not live:
            return
        live.steered += [mid for mid in read if mid in live.mids and mid not in live.steered]
        if live.message_id in read:
            self.kit.spawn(self.kit.io(self._set, live, status="running", reason="steered", detail=""))

    # speaking up unasked

    def run_volunteers(self, team_id, message_id, picks):
        """Let the chosen members speak one after another. Callable from any thread.

        picks: [{agent_key, clarify, missing}].
        """
        self.kit.spawn(self._volunteers(team_id, message_id, list(picks)))

    async def _volunteers(self, team_id, message_id, picks):
        by_key = {pick["agent_key"]: pick for pick in picks}
        turns = await self.kit.io(self.store.add, team_id, message_id, list(by_key))
        for agent_key, turn_id in turns.items():
            live = Live(team_id, agent_key, message_id, turn_id, "volunteer")
            live.pick = by_key[agent_key]
            await asyncio.wait({self._start(live)})

    # trying again

    async def retry(self, team_id, message_id, agent_key, brain=None):
        self.kit.bind()
        done, live = await self.kit.io(self._retry, team_id, message_id, agent_key, brain)
        self._go(live)
        return done

    def _go(self, live, files=(), text=""):
        if live:
            old = [other for other in self._all.values() if (other.team_id, other.message_id, other.agent_key) ==
                   (live.team_id, live.message_id, live.agent_key)]
            for other in old:  # a try that waited too long; its late result cannot touch the row
                other.task.cancel()
            images = self.kit.spawn(self._describe(live.team_id, files, text)) if files else None
            self._start(live, [other.task for other in old] + ([images] if images else []))

    def _retry(self, team_id, message_id, agent_key, brain=None):
        kit, ports = self.kit, self.ports
        with kit.lock:
            team = self.chat.team(team_id, brain, writing=True)
            message, row = self.chat.message(team, message_id), self.store.get(team_id, message_id, agent_key)
            if not message or not row:
                raise Refused(409, kit.say("retry_none"))
            live = None
            if self._can_retry(row):
                pick = None
                if agent_key != LEADER_ROW:
                    if not ports.teams.is_member(team_id, agent_key):
                        raise Refused(409, kit.say("retry_gone"))
                    pick = kit.quiet("judge", "volunteer_info", team_id, message_id, agent_key)
                    if not pick and message.get("author_kind") != "owner":
                        raise Refused(409, kit.say("retry_none"))
                    turn_id = self.store.again(row, STALE_S)
                else:
                    agent_key = team.get("leader_key")
                    if not agent_key or not ports.teams.is_member(team_id, agent_key):
                        raise Refused(409, kit.say("retry_no_leader"))
                    turn_id = None
                    if self.store.close_row(row, "done", "handed_to_leader"):
                        turn_id = self.store.add(team_id, message_id, [agent_key]).get(agent_key)
                if turn_id:
                    live = Live(team_id, agent_key, message_id, turn_id, "volunteer" if pick else "retry")
                    live.pick = pick
            return {"ok": True, "retried": live is not None, "replies": self.push(team_id, message_id)}, live

    def _can_retry(self, row):
        # A second try starts its wait when it was asked for, or a double press would start two.
        since = row["created_at"] if row["attempt"] == 1 else row["updated_at"]
        waiting = row["status"] == "queued" or (row["status"], row["reason"]) == ("running", "waiting_busy")
        return row["status"] == "error" or (waiting and since <= self.kit.now() - STALE_S)

    async def recover(self):
        """Rows a dead process left open: say so, then run each once more if the owner allows."""
        for live, files, text in await self.kit.io(self._recover):
            self._go(live, files, text)

    def _recover(self):
        again, on = [], resume_enabled()
        for row in self.store.open_rows():
            if self.kit.process.turn_alive(row["turn_id"]) or not self.store.close_row(row, "error", "restart"):
                continue
            if on:
                try:
                    _, live = self._retry(row["team_id"], row["message_id"], row["agent_key"])
                    message = self.ports.sessions.get(row["message_id"]) or {}
                    files = (message.get("meta") or {}).get("files") or []
                    again.append((live, [f for f in files if f.get("image")], typed_text(message)))
                except Refused:
                    pass
        return again


def row_outcome(result):
    """(status, reason, detail) of a reply row for a finished turn."""
    if result.message_id and result.kind != "internal":
        return "done", "" if result.applied else result.status, ""
    if result.status == "cap":
        return ("error", "server_ceiling", "") if result.reason == "server_ceiling" else ("error", "cap", result.reason)
    if result.status == "busy_long":
        return "error", "busy", ""
    if result.status != "error":
        return "error", result.status, ""
    if result.kind:
        return "error", result.kind, result.error
    return "error", "engine" if result.touched else "engine_unavailable", result.error
