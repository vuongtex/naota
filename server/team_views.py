"""What the owner sees: the list of teams, one team, and who its members are."""
from team_ports import safe

PAGE_DEFAULT, PAGE_MAX = 50, 200
UNREAD_MAX = 99
LAST_CHARS = 120
FACES = 4
PINNED_MAX, PINNED_CHARS = 20, 400
NO_COUNTS = {"running": 0, "waiting": 0, "blocked": 0}


class TeamViews:
    def __init__(self, service):
        self.service = service
        self.store = service.store
        self.ports = service.ports

    # ---- identity

    def identities(self, brain_id, members):
        """{agent_key: {slug, name, avatar, avatar_seed?, profile, entry}}

        The lasting key says who someone is. Only a key still in force may take its name
        and picture from today's profile; any other key shows the last picture taken of it.
        """
        keys = sorted({member["agent_key"] for member in members})
        if not keys:
            return {}
        entries = safe(self.ports.lookup_keys, brain_id, keys, default={})
        profiles = {agent["slug"]: agent for agent in
                    safe(self.ports.agents, brain_id, default=[])}
        known, fresh = {}, {}
        for member in members:
            key, snap = member["agent_key"], member["identity"]
            entry = entries.get(key) or {}
            profile = profiles.get(entry.get("slug")) if entry.get("status") == "active" else None
            if profile:
                now = {"slug": profile["slug"], "name": profile.get("name") or profile["slug"],
                       "avatar": profile.get("avatar")}
                if snap != now:
                    fresh[key] = now
                snap = now
            elif not snap and key in known:
                continue  # another team keeps a picture of this very person
            who = {"slug": member["slug_at_join"], "name": member["slug_at_join"], "avatar": None}
            if snap:
                who = {**who, **{name: snap[name] for name in who if snap.get(name)}}
            else:
                who["avatar_seed"] = key
            known[key] = {**who, "profile": profile, "entry": entry}
        if fresh:
            safe(self.store.save_identities, fresh)
        return known

    @staticmethod
    def _public(who):
        return {key: who[key] for key in ("slug", "name", "avatar", "avatar_seed") if key in who}

    # ---- the list

    def list(self, brain_id, before=None, limit=None):
        limit = PAGE_DEFAULT if limit is None else min(max(limit, 1), PAGE_MAX)
        teams, cursor = self.store.page(brain_id, before, limit)
        if not teams:
            return {"teams": [], "next": None}
        members = self.store.members_of_brain(brain_id)
        who = self.identities(brain_id, members)
        active = {}
        for member in members:
            if member["status"] == "active":
                active.setdefault(member["team_id"], []).append(member["agent_key"])
        counts = safe(self.ports.task_counts, [team["team_id"] for team in teams], default={})
        last = safe(self.ports.last_messages, [team["session_id"] for team in teams], default={})
        unread = self._unread(teams)
        for team in teams:
            keys = active.get(team["team_id"], [])
            leader = [key for key in keys if key == team["leader_key"]]
            faces = (leader + [key for key in keys if key not in leader])[:FACES]
            team["counts"] = {**NO_COUNTS, **counts.get(team["team_id"], {})}
            team["last"] = self._last(team, last.get(team["session_id"]), who)
            team["unread"] = unread[team["team_id"]]
            team["faces"] = [self._public(who[key]) for key in faces]
            team["member_count"] = len(keys)
        return {"teams": teams, "next": cursor}

    def _unread(self, teams):
        since = {team["session_id"]: team["created_at"] if team["read_at"] is None
                 else team["read_at"] for team in teams}
        found = safe(self.ports.unread_counts, since, default={}) if since else {}
        return {team["team_id"]: {name: min(found.get(team["session_id"], {}).get(name, 0),
                                            UNREAD_MAX) for name in ("n", "at")}
                for team in teams}

    def _last(self, team, message, who):
        if not message:
            return None
        ref = message.get("author_ref") or ""
        author = ""
        if message.get("author_kind") == "agent":
            author = (who[ref]["name"] if ref in who
                      else safe(self.ports.agent_name, team["brain_id"], ref, default=""))
        text = " ".join(str(message.get("content") or "").split())[:LAST_CHARS]
        return {"author_kind": message.get("author_kind"), "author": author,
                "text": text, "ts": message.get("ts")}

    def unread_teams(self, brain_id):
        """How many open teams have something the owner has not read, muted ones included."""
        teams = self.store.of_brain(brain_id) if brain_id else []
        return sum(1 for count in self._unread(teams).values() if count["n"])

    # ---- one team

    def detail(self, team_id):
        team = self.service.team(team_id)
        ports, brain_id = self.ports, team["brain_id"]
        rows = self.store.members(team_id, gone=True)
        who = self.identities(brain_id, rows)
        active = [row for row in rows if row["status"] == "active"]
        team["members"] = [self._member(row, who[row["agent_key"]]) for row in active]
        team["authors"] = {key: self._public(one) for key, one in who.items()}
        team["creator"] = {"kind": team["created_by"], "you": True,
                           "name": safe(ports.owner_name, default="")}
        team["counts"] = {**NO_COUNTS,
                          **safe(ports.task_counts, [team_id], default={}).get(team_id, {})}
        team["running"] = safe(ports.running_tasks, team_id, default=[])
        team["busy"] = safe(ports.busy, [row["agent_key"] for row in active], default={})
        team["authority"] = safe(ports.authority, team_id)
        team["usage"] = {"today": safe(ports.turns_today, team_id, default=0),
                         "cap": team["caps"]["daily_turns"]}
        team["quality_policy"] = safe(ports.quality_policy, team_id)
        team["acceptance_template"] = safe(ports.acceptance_template, team_id)
        team["mandate"] = safe(ports.mandate, team_id)
        return team

    def _member(self, row, who):
        profile, entry = who["profile"], who["entry"]
        model = {"model": profile.get("model") or "", "label": profile.get("model_label") or "",
                 "main": bool(profile.get("model_main"))} if profile else None
        return {"agent_key": row["agent_key"], **self._public(who), "model": model,
                "title": (profile or {}).get("title") or "", "role": row["role"],
                "status": row["status"], "agent_status": entry.get("status") or "missing",
                "resonance_enabled": bool(entry.get("enabled")), "joined_at": row["joined_at"],
                "managed": bool(row["managed_by_team"])}

    def page(self, team_id):
        """Everything the page of one team opens with."""
        team = self.detail(team_id)
        pinned = safe(self.ports.pinned_messages, team["session_id"], PINNED_MAX, default=[])
        return {"team": team, "typing": safe(self.ports.typing, team_id, default=[]),
                "pinned": [{**{key: message.get(key) for key in
                               ("id", "ts", "author_kind", "author_ref")},
                            "content": str(message.get("content") or "")[:PINNED_CHARS]}
                           for message in pinned[-PINNED_MAX:]]}
