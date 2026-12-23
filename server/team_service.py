"""What the owner can do with a team: the rules, and what follows from each change.

Lock order: the accept lock first, then the store. Effects outside the store (chat,
pages, jobs) run after the store has committed.
"""
import hashlib
import secrets
import sqlite3
import threading

import team_caps
from team_ports import safe
from team_store import FOLLOWERS, OWN, dumps
from team_texts import TeamError, say

NAME_MAX = 240
DESCRIPTION_MAX = 4000
TAGS_MAX, TAG_CHARS = 8, 40
TITLE_CHARS = 120
REQUEST_ID_CHARS = 80
STATUSES = ("active", "paused", "archived")
WORK_MODES = ("gated", "full")


def clean_text(value, field):
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise TeamError("team.not_text", field=field)
    return str(value).strip()


def clean_name(value):
    name = " ".join(clean_text(value, "name").split())
    if not name:
        raise TeamError("team.name_empty")
    if len(name) > NAME_MAX:
        raise TeamError("team.name_long", top=NAME_MAX)
    return name


def clean_description(value):
    text = clean_text(value, "description")
    if len(text) > DESCRIPTION_MAX:
        raise TeamError("team.description_long", top=DESCRIPTION_MAX)
    return text


def clean_tags(value):
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list) or not all(isinstance(tag, str) for tag in value):
        raise TeamError("team.tags_kind")
    kept = {}
    for tag in value:
        tag = " ".join(tag.split())[:TAG_CHARS].strip()
        if tag:
            kept.setdefault(tag.casefold(), tag)
    return list(kept.values())[:TAGS_MAX]


def clean_slugs(value):
    if isinstance(value, str):
        value = [value]
    value = value or []
    if not isinstance(value, list) or not all(isinstance(slug, str) for slug in value):
        raise TeamError("team.members_kind")
    return list(dict.fromkeys(slug.strip() for slug in value if slug.strip()))


def request_key(value):
    text = clean_text(value, "client_req_id")
    # Cutting a long id could make two requests look the same; its digest cannot.
    return text if len(text) <= REQUEST_ID_CHARS else hashlib.sha256(text.encode()).hexdigest()


class TeamService:
    def __init__(self, store, ports):
        self.store = store
        self.ports = ports
        self._creating = threading.Lock()

    # ---- finding

    def team(self, team_id):
        team = self.store.get(team_id)
        if not team:
            raise TeamError("team.missing", 404)
        return team

    def in_brain(self, brain_id, team_id):
        """The team, or the same refusal whether it is unknown or lives in another brain."""
        team = self.team(team_id)
        if team["brain_id"] != brain_id:
            raise TeamError("team.missing", 404)
        return team

    def find_member(self, team_id, ref):
        """A member by lasting key, by the slug it has now, or by the slug it joined with.

        Someone active always wins over someone who left.
        """
        ref = ref.strip() if isinstance(ref, str) else ""
        rows = self.store.members(team_id, gone=True)
        known = {}
        if ref and rows and all(member["agent_key"] != ref for member in rows):
            known = safe(self.ports.lookup_keys, self.team(team_id)["brain_id"],
                         [member["agent_key"] for member in rows], default={})
        matches = []
        for member in rows if ref else ():
            entry = known.get(member["agent_key"]) or {}
            current = entry.get("status") == "active" and entry.get("slug") == ref
            exact = member["agent_key"] == ref
            if exact or current or member["slug_at_join"] == ref:
                rank = (exact, member["status"] == "active", current, member["joined_at"])
                matches.append((rank, member))
        if not matches:
            raise TeamError("member.missing", 404, ref=str(ref)[:80])
        return max(matches, key=lambda match: match[0])[1]

    def active_member(self, team_id, ref):
        member = self.find_member(team_id, ref)
        if member["status"] != "active":
            raise TeamError("member.missing", 404, ref=str(ref)[:80])
        return member

    # ---- creating

    def create(self, brain_id, name, members, leader=None, description="", client_req_id=None,
               attachments=None, links=None):
        """Returns {team, duplicate, documents}; `documents` is None unless some were sent."""
        request_id = request_key(client_req_id)
        with self._creating:  # two copies of one request must not open two chats
            team = self.store.by_request(brain_id, request_id)
            if team:
                return {"team": team, "duplicate": True, "documents": None}
            team_id, duplicate = self._create(brain_id, clean_name(name), clean_slugs(members),
                                              clean_text(leader, "leader"),
                                              clean_description(description), request_id)
        documents = None
        if not duplicate and (attachments or links):
            documents = safe(self.ports.add_documents, team_id, attachments or [], links or [])
            if documents is None:
                asked = [item for group in (attachments, links) if isinstance(group, list)
                         for item in group]
                documents = {"files": [], "links": [], "failed": asked}
        self.changed(team_id)
        return {"team": self.team(team_id), "duplicate": duplicate, "documents": documents}

    def check_slugs(self, brain_id, slugs):
        profiles = {agent["slug"] for agent in self.ports.agents(brain_id)}
        unknown = [slug for slug in slugs if slug not in profiles]
        if unknown:
            raise TeamError("team.unknown_agents", slugs=", ".join(unknown))

    def _create(self, brain_id, name, slugs, leader, description, request_id):
        if not slugs:
            raise TeamError("team.no_members")
        if leader and leader not in slugs:
            slugs = [*slugs, leader]
        self.check_slugs(brain_id, slugs)
        keys = {slug: self.ports.issue_key(brain_id, slug)["agent_key"] for slug in slugs}
        team_id = "tm_" + secrets.token_hex(8)
        session_id = self.ports.create_session(brain_id, team_id, name[:TITLE_CHARS],
                                               f"team:{team_id}")
        now = self.ports.now()
        try:
            with self.store.write() as con:
                con.execute(
                    "INSERT INTO teams(team_id, brain_id, name, description, session_id,"
                    " leader_key, caps_json, created_at, updated_at, read_at,"
                    " client_req_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (team_id, brain_id, name, description, session_id, keys.get(leader),
                     dumps(team_caps.NEW_TEAM), now, now, now, request_id or None))
                for slug, key in keys.items():
                    self._join(con, team_id, key, slug, now,
                               "leader" if slug == leader else "member")
                self.store.add_event(team_id, "created", "owner", {}, {"name": name})
        except BaseException as error:
            safe(self.ports.delete_session, session_id)
            existing = (self.store.by_request(brain_id, request_id)
                        if isinstance(error, sqlite3.IntegrityError) else None)
            if existing:  # another process answered the same request first
                return existing["team_id"], True
            raise
        self._remember(brain_id, keys)
        return team_id, False

    @staticmethod
    def _join(con, team_id, key, slug, now, role="member"):
        con.execute(
            "INSERT INTO team_members(team_id, agent_key, slug_at_join, role, joined_at)"
            " VALUES(?,?,?,?,?) ON CONFLICT(team_id, agent_key) DO UPDATE SET"
            " slug_at_join=excluded.slug_at_join, role=excluded.role, status='active',"
            " managed_by_team=0, joined_at=excluded.joined_at, left_at=NULL",
            (team_id, key, slug, role, now))

    def _remember(self, brain_id, keys):
        """Keep the name and picture of a newcomer, in case the profile is deleted later."""
        profiles = {agent["slug"]: agent for agent in
                    safe(self.ports.agents, brain_id, default=[])}
        safe(self.store.save_identities, {
            key: {"slug": slug, "name": profiles[slug].get("name") or slug,
                  "avatar": profiles[slug].get("avatar")}
            for slug, key in keys.items() if slug in profiles})

    # ---- changing

    def update(self, team_id, fields, by="owner"):
        """Name, description, status, picture, tags; unknown and null items are ignored."""
        wanted = {}
        if fields.get("name") is not None:
            wanted["name"] = clean_name(fields["name"])
        if fields.get("description") is not None:
            wanted["description"] = clean_description(fields["description"])
        if fields.get("status") is not None:
            if fields["status"] not in STATUSES:
                raise TeamError("team.status")
            wanted["status"] = fields["status"]
        if "avatar_image" in fields:
            image = clean_text(fields["avatar_image"], "avatar_image")
            if image and not self.ports.avatar_ok(image):
                raise TeamError("team.avatar")
            wanted["avatar_image"] = image
        if fields.get("tags") is not None:
            wanted["tags"] = clean_tags(fields["tags"])
        with self.ports.accept_lock:
            with self.store.write() as con:
                old = self.team(team_id)
                changed = {key: value for key, value in wanted.items() if value != old[key]}
                if changed:
                    columns = {**changed}
                    if "tags" in columns:
                        columns["tags_json"] = dumps(columns.pop("tags"))
                    con.execute(
                        f"UPDATE teams SET {', '.join(f'{c}=?' for c in columns)}, updated_at=?"
                        " WHERE team_id=?", (*columns.values(), self.ports.now(), team_id))
                    self.store.add_event(team_id, "updated", by,
                                         {key: old[key] for key in changed}, changed)
            if changed:
                self.changed(team_id)
            if wanted.get("status") == "archived":
                # Ordered again on a repeat, so a failed cancel can be retried.
                self.ports.cancel_team_tasks(team_id)
            elif changed.get("status") == "active":
                safe(self.ports.resume_team, team_id)
        return self.team(team_id)

    def delete(self, team_id):
        with self.ports.accept_lock:
            with self.store.write() as con:
                team = self.team(team_id)
                if team["status"] != "archived":
                    raise TeamError("team.archive_first")
                tables = {row[0] for row in
                          con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "agent_busy" in tables and con.execute(
                        "SELECT 1 FROM agent_busy WHERE team_id=? AND lease_until>?",
                        (team_id, self.ports.now())).fetchone():
                    raise TeamError("team.still_running", 409)
                for table in (*FOLLOWERS, *OWN):
                    if table in tables:
                        con.execute(f"DELETE FROM {table} WHERE team_id=?", (team_id,))
        safe(self.ports.delete_session, team["session_id"])
        safe(self.ports.clean_github, team_id)
        self.ports.fire(self.ports.broadcast,
                        {"type": "team_state", "team_id": team_id, "deleted": True})

    def add_member(self, team_id, slug, by="owner"):
        team = self.team(team_id)
        slug = clean_text(slug, "slug")
        if not slug:
            raise TeamError("team.no_members")
        self.check_slugs(team["brain_id"], [slug])
        key = self.ports.issue_key(team["brain_id"], slug)["agent_key"]
        with self.store.write() as con:
            self.team(team_id)  # may have been deleted since
            joined = not self.store.is_active(team_id, key)
            if joined:
                self._join(con, team_id, key, slug, self.ports.now())
                self.store.touch(team_id)
                self.store.add_event(team_id, "member_added", by, {},
                                     {"agent_key": key, "slug": slug})
        if joined:
            self._remember(team["brain_id"], {slug: key})
            self.changed(team_id)
        return self.team(team_id)

    def remove_member(self, team_id, ref, by="owner"):
        with self.ports.accept_lock:
            with self.store.write() as con:
                self.team(team_id)
                self._leave(con, team_id, self.active_member(team_id, ref)["agent_key"],
                            "removed", by)
            self.changed(team_id)
        return self.team(team_id)

    def agent_deleted(self, brain_id, agent_key, by="owner"):
        """The agent is gone from Naota: it leaves every team. Returns the teams affected."""
        with self.ports.accept_lock:
            ids = self.store.teams_of(agent_key)
            teams = [team for team in self.store.of_brain(brain_id, archived=True)
                     if team["team_id"] in ids]
            if teams:
                with self.store.write() as con:
                    for team in teams:
                        self._leave(con, team["team_id"], agent_key, "agent_gone", by)
            for team in teams:
                self.changed(team["team_id"])
        return [{"team_id": team["team_id"], "name": team["name"]} for team in teams]

    def _leave(self, con, team_id, key, status, by):
        con.execute("UPDATE team_members SET status=?, role='member', managed_by_team=0,"
                    " left_at=? WHERE team_id=? AND agent_key=?",
                    (status, self.ports.now(), team_id, key))
        if self.team(team_id)["leader_key"] == key:
            self._lead(con, team_id, None, by, "leader_left")
        self.store.touch(team_id)
        kind = "member_removed" if status == "removed" else "member_agent_gone"
        self.store.add_event(team_id, kind, by, {"agent_key": key}, {})

    def _lead(self, con, team_id, key, by, reason):
        """Trust is given to a person, not to the post: it ends with the change."""
        old = self.team(team_id)["leader_key"]
        self.ports.revoke_authority(con, team_id, by, reason)
        con.execute("UPDATE team_members SET role=CASE WHEN agent_key=? THEN 'leader'"
                    " ELSE 'member' END WHERE team_id=?", (key or "", team_id))
        con.execute("UPDATE teams SET leader_key=?, leader_mode='limited', updated_at=?"
                    " WHERE team_id=?", (key, self.ports.now(), team_id))
        self.store.add_event(team_id, "leader_set" if key else "leader_removed", by,
                             {"leader_key": old}, {"leader_key": key})

    def set_leader(self, team_id, ref, by="owner"):
        ref = clean_text(ref, "leader")
        with self.ports.accept_lock:
            with self.store.write() as con:
                old = self.team(team_id)["leader_key"]
                key = self.active_member(team_id, ref)["agent_key"] if ref else None
                if key != old:
                    self._lead(con, team_id, key, by, "leader_changed")
            if key != old:
                self.changed(team_id)
                if key:
                    safe(self.ports.requeue_leaderless, team_id)
                    safe(self.ports.wake_dispatcher)
        return self.team(team_id)

    def set_caps(self, team_id, values, by="owner", kind="caps_set", owner_choice=True):
        """`owner_choice` marks the limits as the owner's own, whoever carries it out."""
        values = team_caps.clean(values)
        with self.store.write() as con:
            row = con.execute("SELECT caps_json FROM teams WHERE team_id=?",
                              (team_id,)).fetchone()
            if not row:
                raise TeamError("team.missing", 404)
            if values:
                old = team_caps.stored(row[0])
                new = {**old, **values}
                now = self.ports.now()
                con.execute("UPDATE teams SET caps_json=?, updated_at=? WHERE team_id=?",
                            (dumps(new), now, team_id))
                event = self.store.add_event(team_id, kind, by, old, new)
                if owner_choice:
                    con.executemany(
                        "INSERT OR REPLACE INTO team_cap_settings(team_id, cap, set_at, event_id)"
                        " VALUES(?,?,?,?)", [(team_id, name, now, event) for name in values])
        if values:
            self.changed(team_id)
        return self.team(team_id)

    # ---- the owner's own view of a team: none of this counts as editing it

    def pin(self, team_id, on):
        with self.store.write() as con:
            old = self.team(team_id)["pinned_at"]
            if on != (old is not None):
                at = self.ports.now() if on else None
                con.execute("UPDATE teams SET pinned_at=? WHERE team_id=?", (at, team_id))
                self.store.add_event(team_id, "pinned" if on else "unpinned", "owner",
                                     {"pinned_at": old}, {"pinned_at": at})
        return on

    def mute(self, team_id, on):
        with self.store.write() as con:
            changed = on != self.team(team_id)["muted"]
            if changed:
                con.execute("UPDATE teams SET muted=? WHERE team_id=?", (int(on), team_id))
                self.store.add_event(team_id, "muted" if on else "unmuted", "owner",
                                     {"muted": not on}, {"muted": on})
        if changed:
            self.changed(team_id)
        return on

    def opened(self, team_id):
        """The owner opened the team or wrote in it: read up to now."""
        self.team(team_id)
        now = self.ports.now()
        with self.store.write() as con:
            con.execute("UPDATE teams SET owner_at=?, read_at=? WHERE team_id=?",
                        (now, now, team_id))
        self.ports.fire(self.ports.broadcast, {"type": "team_read", "team_id": team_id})

    def set_work_mode(self, team_id, mode, by="owner"):
        if mode not in WORK_MODES:
            raise TeamError("team.work_mode")
        with self.store.write() as con:
            team = self.team(team_id)
            old = team["work_mode"]
            if old != mode:
                con.execute("UPDATE teams SET work_mode=?, updated_at=? WHERE team_id=?",
                            (mode, self.ports.now(), team_id))
                self.store.add_event(team_id, "work_mode", by, {"work_mode": old},
                                     {"work_mode": mode})
        if old != mode:
            safe(self.ports.post_system, team["session_id"],
                 say(self.ports.pick, "team.mode_" + mode),
                 {"kind": "work_mode", "work_mode": mode})
            self.changed(team_id)
        return mode

    def changed(self, team_id):
        self.ports.fire(self.ports.broadcast, {"type": "team_state", "team_id": team_id})

    # ---- telling the owner

    def notify_owner(self, team_id, text, waiting, ref=None):
        """A letter to the inbox and the phone, unless the owner muted the team."""
        team = self.store.get(team_id)
        if not team or team["muted"]:
            return False
        item = {"kind": "question" if waiting else "team",
                "level": "urgent" if waiting else "important", "label": "Team",
                "source": "team", "text": text, "chat": f"web:{team['session_id']}",
                "brain": team["brain_id"], "ref": ref}
        self.ports.fire(self.ports.inbox, item)
        self.ports.fire(self.ports.phone, {**item, "level": "urgent"})
        return True

    def settle_notices(self, ref):
        """The question was answered: its letters are read, and open pages update the bell."""
        if ref and safe(self.ports.mark_ref_read, ref, default=0):
            self.ports.fire(self.ports.refresh_bell)
