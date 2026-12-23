"""The owner's side of the team chat: sending, history, search, pins, proposals."""

import threading

from team_directives import fold, text_of
from team_kit import LEADER_ROW, Refused, page_message, sha_text

TITLE_FROM_TEXT, TITLE_MAX, BRIEF_MAX = 80, 120, 4000
FILES_KEPT = 10
SEARCH_DEPTH, SEARCH_PAGE, QUERY_MAX, SNIPPET = 20000, 1000, 200, 200
IN_CHAT = "chat:"
CLIP = "📎 "


def job_title(text):
    """The first paragraph on one line; later paragraphs are usually acceptance criteria."""
    lines = []
    for line in text.strip().splitlines():
        if not line.strip():
            break
        lines.append(line)
    return " ".join(" ".join(lines).split())[:TITLE_FROM_TEXT].rstrip()


def typed_text(message):
    """What the owner typed, without the line of file names added at the end."""
    text, files = message.get("content") or "", (message.get("meta") or {}).get("files")
    at = text.rfind(f"{CLIP}{files[0]['name']}") if files else -1
    return text[:at].rstrip() if at >= 0 else text


class ChatService:
    def __init__(self, kit, replies, start_jobs):
        self.kit, self.ports = kit, kit.ports
        self.replies, self.start_jobs = replies, start_jobs
        self._sending, self._gate = {}, threading.Lock()

    def team(self, team_id, brain=None, writing=False):
        team = self.ports.teams.get(team_id)
        if not team or (brain is not None and team.get("brain") != brain):
            raise Refused(404, self.kit.say("no_team"))
        if writing and team.get("status") == "archived":
            raise Refused(409, self.kit.say("archived"))
        return team

    def message(self, team, message_id):
        found = self.ports.sessions.get(message_id)
        return found if found and found.get("session_id") == team["session_id"] else None

    # sending

    async def send(self, team_id, text="", mentions=(), mention_all=False, as_job=False, client_msg_id="", attachments=(),
                   approval_id=None, via=None, brain=None):
        self.kit.bind()
        sent, run = await self.kit.io(self._one_at_a_time, client_msg_id, self._send, team_id, text, mentions, mention_all, as_job,
                                      client_msg_id, attachments, approval_id, via, brain)
        if run:
            if sent["task_id"]:
                self.start_jobs()
            self.replies.launch(**run)
        return sent

    def _one_at_a_time(self, client_msg_id, fn, *args):
        """Two sends with the same id take turns, so files are never taken in twice."""
        with self._gate:
            entry = self._sending.setdefault(client_msg_id, [threading.Lock(), 0])
            entry[1] += 1
        try:
            with entry[0]:
                return fn(*args)
        finally:
            with self._gate:
                entry[1] -= 1
                if not entry[1]:
                    self._sending.pop(client_msg_id, None)

    def _send(self, team_id, text, mentions, mention_all, as_job, client_msg_id, attachments, approval_id, via, brain):
        kit, ports = self.kit, self.ports
        team = self.team(team_id, brain, writing=True)
        if not client_msg_id:
            raise Refused(400, kit.say("no_client_id"))
        if not ports.sessions.exists(team["session_id"]):
            raise Refused(409, kit.say("no_session"))
        text, mentions = str(text or "").strip(), list(dict.fromkeys(str(k) for k in mentions or ()))
        message = ports.sessions.by_client(team["session_id"], client_msg_id)
        created = message is None
        files = []
        if created:
            members = [m["agent_key"] for m in ports.teams.members(team_id)]
            limits = ports.teams.limits(team_id)
            called = [k for k in mentions if k in members]
            if not mention_all and limits.get("mentions") is not None and len(called) > limits["mentions"]:
                raise Refused(400, kit.say("too_many", max=limits["mentions"]))
            if not text and not attachments:
                raise Refused(400, kit.say("empty"))
            notes = []
            gone = [k for k in mentions if k not in members]
            if gone and not mention_all:
                notes.append(kit.say("gone_names", names=", ".join(kit.name_or_gone(k) for k in gone)))
            files, file_notes = self._take_files(team, attachments, client_msg_id)
            if not text and not files:
                raise Refused(400, " ".join(file_notes) or kit.say("empty"))
            if files:
                text = f"{text}\n\n{CLIP}{', '.join(f['name'] for f in files)}".strip()
            keys, status, reason, detail = self._answerers(team, mentions, mention_all, as_job)
            code = {"team_paused": "team_paused", "no_leader": "no_leader", "cap": "daily_cap"}.get(reason)
            notes += file_notes + ([code] if code else [])
            meta = {"mentions": mentions, "as_job": bool(as_job), "mention_all": bool(mention_all), "notes": notes}
            if files:
                meta["files"] = [{"name": f["name"], "path": f.get("path"), "image": bool(f.get("image"))} for f in files][:FILES_KEPT]
            if via:
                meta["via_core"] = via
            hint = kit.quiet("judge", "hint", team_id, text, called)
            if hint:
                meta["judge_hint"] = hint
            message_id = kit.post(team_id, "owner", text, meta=meta, client_msg_id=client_msg_id)
            message = ports.sessions.get(message_id)
            kit.quiet("teams", "owner_seen", team_id, message_id)
            if approval_id:
                kit.quiet("approval", "asked", approval_id, team_id)
        else:
            meta = message.get("meta") or {}
            mentions, mention_all, as_job = meta.get("mentions") or [], meta.get("mention_all"), meta.get("as_job")
            files = meta.get("files") or []
            # Only a send that died before writing its rows still needs an answer to who replies.
            keys, status, reason, detail = self._answerers(team, mentions, mention_all, as_job)
        message_id, task_id, mine = message["id"], None, {}
        rows = self.replies.store.of(team_id, [message_id]).get(message_id, [])
        fresh = created or not rows
        if as_job:
            # The job finds its message through source_ref, so asking again gives the same job back.
            task_id, opened = self._make_job(team, message, mentions[:1] if mentions and not mention_all else keys[:1] if mention_all else [])
            fresh = created or opened
        elif not rows:
            mine = self.replies.store.add(team_id, message_id, keys, status, reason, detail)
            rows = self.replies.store.of(team_id, [message_id]).get(message_id, [])
            if rows:
                self.replies.push(team_id, message_id)  # who will answer shows at once, before any model starts
        sent = {"ok": True, "team_id": team_id, "session_id": team["session_id"], "text": message["content"], "message_id": message_id,
                "created": created, "task_id": task_id, "replies": [r["agent_key"] for r in rows], "notes": meta.get("notes") or []}
        if not fresh:
            return sent, None
        addressed = [k for k in keys if k != LEADER_ROW]
        kit.quiet("judge", "addressed", team_id, message_id, addressed)
        kit.quiet("judge", "event", team_id, "owner_message", {"message_id": message_id})
        for key in addressed:
            kit.quiet("signals", "wake", key, team_id, bool(as_job))
        if ports.judge:
            sent["addressed"] = addressed
            if meta.get("judge_hint"):
                sent["judge"] = meta["judge_hint"]
        run = {"team_id": team_id, "message_id": message_id, "turns": {k: t for k, t in mine.items() if t},
               "files": [f for f in files if f.get("image")], "text": typed_text(message), "consider": team.get("status") == "active",
               "in_turn": ports.teams.limits(team_id).get("reply_parallel") == 0}
        return sent, run

    def _answerers(self, team, mentions, mention_all, as_job):
        """(row keys, status, reason, detail) for a message, whether or not anybody can run now."""
        members, leader = [m["agent_key"] for m in self.ports.teams.members(team["id"])], team.get("leader_key")
        leader = leader if leader in members else None
        if mention_all:
            keys = ([leader] if leader else []) + [k for k in members if k != leader]
        elif mentions:
            keys = [k for k in mentions if k in members]
            if not keys:
                return [], "queued", "", ""  # everyone called has left; the note says so, nobody steps in
        else:
            keys = [leader] if leader else []
        if as_job:
            return keys, "queued", "", ""
        if team.get("status") != "active":
            return keys or [LEADER_ROW], "error", "team_paused", ""
        if not keys:
            return [LEADER_ROW], "error", "no_leader", ""
        used = self.replies.turns.store.used_today(team["id"], self.kit.day_start())
        caps = [self.ports.teams.limits(team["id"], key).get("daily_turns") for key in keys]
        if all(cap is not None and used >= cap for cap in caps):
            return keys, "error", "cap", "daily_turns"
        return keys, "queued", "", ""

    def _take_files(self, team, attachments, client_msg_id):
        if not attachments:
            return [], []
        docs, kit = self.ports.docs, self.kit
        room = kit.quiet("docs", "room", team["id"]) or {}
        files = kit.quiet("docs", "take", team, list(attachments), client_msg_id) or []
        lost = len(attachments) - len(files)
        if lost <= 0:
            return files, []
        full = docs and room.get("max") is not None and room.get("used", 0) + len(files) >= room["max"]
        return files, [kit.say("files_full", n=lost, max=room["max"]) if full else kit.say("files_lost", n=lost)]

    def _make_job(self, team, message, assignee):
        ports = self.ports
        task_id, opened = ports.jobs.enqueue(
            team, title=job_title(message["content"]), intent=message["content"], source_ref=f"msg:{team['session_id']}:{message['id']}",
            assignee_key=assignee[0] if assignee else "", coordinator_key=team.get("leader_key") or "",
            created_by="owner")
        if opened:
            self.kit.push_state(team["id"])
        return task_id, opened

    # reading back

    def history(self, team_id, before_ts=None, before_id=None, limit=30, brain=None):
        team = self.team(team_id, brain)
        limit = max(1, min(200, limit))
        found = self.ports.sessions.page(team["session_id"], before_ts=before_ts, before_id=before_id, limit=limit + 1)
        return {"ok": True, "messages": self.dress(team_id, found[-limit:]), "has_more": len(found) > limit}

    def dress(self, team_id, messages):
        """Messages as the page wants them, with a fixed number of reads for any page size."""
        ids = [m["id"] for m in messages]
        moods = self.kit.quiet("feedback", "on_messages", ids) or {}
        rows = self.replies.store.of(team_id, ids)
        task_ids = sorted({m["task_id"] for m in messages if m.get("task_id")})
        titles = self.ports.jobs.titles(team_id, task_ids) if task_ids else {}
        shown = []
        for message in messages:
            item = {**(moods.get(message["id"]) or {}), **page_message(message)}
            if message["id"] in rows:
                item["replies"] = rows[message["id"]]
            if message.get("task_id") in titles:
                item["task_title"] = titles[message["task_id"]]
            shown.append(item)
        return shown

    def search(self, team_id, query, limit=50, brain=None):
        team = self.team(team_id, brain)
        words = fold(str(query or "").strip()[:QUERY_MAX]).split()
        if len("".join(words)) < 2:
            raise Refused(400, self.kit.say("search_short"))
        limit, found, cursor = max(1, min(200, limit)), [], {}
        for _ in range(SEARCH_DEPTH // SEARCH_PAGE):
            page = self.ports.sessions.page(team["session_id"], limit=SEARCH_PAGE, **cursor)
            for message in reversed(page):
                folded = fold(message.get("content") or "")
                if all(word in folded for word in words):
                    found.append({"id": message["id"], "ts": message["ts"], "author_kind": message.get("author_kind"),
                                  "author_ref": message.get("author_ref"), "task_id": message.get("task_id"), "content_sha": sha_text(message.get("content") or ""),
                                  "snippet": snippet(message["content"], words)})
                    if len(found) == limit:
                        return {"ok": True, "results": found}
            if len(page) < SEARCH_PAGE:
                break
            cursor = {"before_ts": page[0]["ts"], "before_id": page[0]["id"]}
        return {"ok": True, "results": found}

    def turns(self, team_id, since=0.0, limit=500, brain=None):
        self.team(team_id, brain)
        return {"ok": True, "turns": self.replies.turns.store.recent(team_id, since, max(1, min(2000, limit)))}

    # pins and proposals

    def decide(self, team_id, message_id, on, brain=None):
        team = self.team(team_id, brain)
        message = self.message(team, message_id)
        if not message:
            raise Refused(404, self.kit.say("msg_missing"))
        self.kit.patch_message(team_id, message_id, {"decision": bool(on)})
        source = f"decision:{message_id}"
        if message.get("author_kind") == "agent":
            if on:
                self.kit.quiet("signals", "emit", True, {message["author_ref"]: 1.0}, source, team_id)
            else:
                self.kit.quiet("signals", "retract", source)
        return {"ok": True}

    def _proposal(self, team, message_id, status):
        message = self.message(team, message_id)
        meta = (message or {}).get("meta") or {}
        if not meta.get("proposal"):
            raise Refused(status, self.kit.say("not_proposal"))
        return message, meta

    def accept(self, team_id, message_id, brain=None):
        team = self.team(team_id, brain, writing=True)
        with self.kit.lock:
            message, meta = self._proposal(team, message_id, 400)
            if meta.get("proposal_status") == "rejected":
                raise Refused(400, self.kit.say("proposal_rejected"))
            if meta.get("proposal_task"):
                return {"ok": True, "task_id": meta["proposal_task"]}
            task_id, _ = self.ports.jobs.enqueue(
                team, title=meta["proposal"]["title"], intent=meta["proposal"].get("brief") or meta["proposal"]["title"],
                source_ref=f"proposal:{team['session_id']}:{message_id}", assignee_key="",
                coordinator_key=team.get("leader_key") or "", created_by="owner")
            self.kit.patch_message(team_id, message_id, {"proposal_status": "accepted", "proposal_task": task_id})
        self.kit.quiet("signals", "emit", True, {message["author_ref"]: 1.0}, f"proposal:{message_id}", team_id)
        self.kit.push_state(team_id)
        self.start_jobs()
        return {"ok": True, "task_id": task_id}

    def reject(self, team_id, message_id, brain=None):
        team = self.team(team_id, brain)
        with self.kit.lock:
            message, meta = self._proposal(team, message_id, 409)
            if meta.get("proposal_status") == "accepted":
                raise Refused(409, self.kit.say("proposal_taken"))
            if meta.get("proposal_status") == "rejected":
                return {"ok": True, "rejected": True, "changed": False}
            self.kit.patch_message(team_id, message_id, {"proposal_status": "rejected"})
        self.kit.quiet("signals", "emit", False, {message["author_ref"]: 1.0}, f"proposal:{message_id}", team_id)
        return {"ok": True, "rejected": True, "changed": True}


class ChatEffects:
    """What an answer to the owner may do: open one job, or propose one."""

    def __init__(self, chat, team, agent_key, message_id, owner_asked):
        self.chat, self.team, self.agent_key = chat, team, agent_key
        self.message_id, self.owner_asked, self.opened = message_id, owner_asked, None

    def before_post(self, result):
        kit, proposals = self.chat.kit, 0
        for op in result.ops:
            title, brief = text_of(op.get("title"), TITLE_MAX), text_of(op.get("brief"), BRIEF_MAX)
            title = " ".join(title.split())
            if op["op"] == "open_job" and not op["admin"]:
                self._open(result, title, brief)
            elif op["op"] == "propose_job":
                proposals += 1
                if proposals > 1:
                    result.notes.append(kit.say("one_proposal"))
                elif not title:
                    proposals = 0
                    result.notes.append(kit.say("job_no_title"))
                else:
                    result.meta["proposal"] = {"title": title, "brief": brief}

    def _open(self, result, title, brief):
        kit, ports, team = self.chat.kit, self.chat.ports, self.team
        if not self.owner_asked:
            return result.notes.append(kit.say("job_not_owner"))
        if not title:
            return result.notes.append(kit.say("job_no_title"))
        if self.opened:
            return result.notes.append(kit.say("job_already"))
        left, most = quota_left(kit, team["id"])
        if left <= 0:
            return result.notes.append(kit.say("job_quota", max=most) if most else kit.say("job_quota_off"))
        task_id, created = ports.jobs.enqueue(
            team, title=title, intent=brief or title, source_ref=f"{IN_CHAT}{team['session_id']}:{self.message_id}", assignee_key="",
            coordinator_key=team.get("leader_key") or "", created_by=f"agent:chat:{self.agent_key}")
        if not created:
            return result.notes.append(kit.say("job_already"))
        self.opened = {"task_id": task_id, "title": title}
        ports.teams.log(team["id"], "job_opened", f"{IN_CHAT}{self.agent_key}", None, self.opened)
        # Posted now, so the chat reads "opened the job" first and the answer about it after.
        kit.attempt(lambda: kit.post(team["id"], "system", kit.say("job_opened", name=kit.name_or_gone(self.agent_key), title=title),
                                     task_id=task_id, meta={"kind": "job_opened", "from_chat": True}))

    def after_post(self, result):
        if self.opened:
            self.chat.kit.push_state(self.team["id"])
            self.chat.start_jobs()


def quota_left(kit, team_id):
    """(jobs assistants may still open from chat today, the daily number)."""
    most = kit.ports.teams.limits(team_id).get("auto_jobs") or 0
    used = kit.ports.teams.count_events(team_id, "job_opened", by_prefix=IN_CHAT, since=kit.day_start()) if most else 0
    return most - used, most


def snippet(text, words):
    """About 200 characters around the first hit, in the original spelling."""
    folded, where = [], []
    for index, char in enumerate(text):
        piece = fold(char)
        folded.append(piece)
        where += [index] * len(piece)
    hit = min((at for at in ("".join(folded).find(word) for word in words) if at >= 0), default=0)
    at = where[hit] if where else 0
    start = max(0, min(at - SNIPPET // 3, len(text) - SNIPPET))
    end = min(len(text), start + SNIPPET)
    # Do not start or end between a letter and its loose accent.
    while 0 < start and not fold(text[start]) and not text[start].isspace():
        start -= 1
    while end < len(text) and not fold(text[end]) and not text[end].isspace():
        end += 1
    return ("..." if start else "") + " ".join(text[start:end].split()) + ("..." if end < len(text) else "")
