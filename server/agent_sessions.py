"""Which agent stands behind a private chat session. A session is a dict
`{id, brain, slug, opened_at}`; `slug` is empty for ordinary and workflow chats."""
import logging

from agent_registry import add_event, as_agent
from agent_roster import CORE, brain_present, has_file
from goal_base import HOST, batches, clock, marks

log = logging.getLogger(__name__)

READY, NEEDS_NEW, OTHER = "ready", "needs_new_session", "not_this_agent"


class AgentSessions:
    """`ensure_core(brain)` builds Naota Core's file and turns its Auto on if needed.
    `authority_seq(brain, key)` and `provider_of(brain, slug)` complete an identity."""

    def __init__(self, registry, ensure_core, authority_seq, provider_of):
        self.registry, self.store = registry, registry.store
        self.ensure_core = ensure_core
        self.authority_seq, self.provider_of = authority_seq, provider_of

    def pin(self, session_id, conn=None):
        return self.store.row("SELECT session_id, brain_id, agent_key, created_at "
                              "FROM session_agents WHERE session_id=?", (session_id,), conn)

    def pinned_keys(self, session_ids):
        """{session id: agent key} for the pinned ones, over one connection."""
        found = {}
        if self.store.exists():
            with self.store.reading() as c:
                for part in batches(session_ids):
                    found.update((r["session_id"], r["agent_key"]) for r in self.store.rows(
                        "SELECT session_id, agent_key FROM session_agents WHERE session_id IN (%s)"
                        % marks(part), part, c))
        return found

    def agent_of(self, session, probe=False, by=HOST, now=None):
        """The active agent this session belongs to, or None. Ties an untied session
        unless `probe`."""
        if not session or not session.get("slug") or not self.store.exists():
            return None
        with self.store.reading() as c:
            agent, tied = self._resolve(session, c)
        if agent is None or tied or probe:
            return agent
        now = clock(now)
        with self.store.writing() as c:
            agent, tied = self._resolve(session, c)
            if agent and not tied:
                c.execute("INSERT INTO session_agents(session_id,brain_id,agent_key,by,created_at)"
                          " VALUES(?,?,?,?,?)",
                          (session["id"], agent["brain_id"], agent["agent_key"], by, now))
                version = agent["config_version"]
                add_event(c, agent, "session_pinned", by, now, version, version,
                          session_id=session["id"])
        return agent

    def _resolve(self, session, conn):
        """(agent or None, already tied)."""
        brain, slug = session["brain"], session["slug"]
        pin = self.pin(session["id"], conn)
        if pin:
            agent = self.registry.get(pin["brain_id"], pin["agent_key"], conn)
            mine = agent and (agent["status"], agent["brain_id"], agent["slug"]) == (
                "active", brain, slug)
            return (agent if mine else None), True
        holders = [as_agent(r) for r in self.store.rows(
            "SELECT * FROM resonance_agents WHERE brain_id=? AND slug=?", (brain, slug), conn)]
        agent = next((a for a in holders if a["status"] == "active"), None)
        opened = session.get("opened_at")
        sure = agent and (len(holders) == 1
                          or (opened is not None and opened >= agent["created_at"]))
        return (agent if sure else None), False

    def state(self, session_id, session, brain, slug, pin=False, by=HOST, now=None):
        """What the page shows about a session next to agent `slug`; None if not asked."""
        if not session_id or not slug:
            return None
        if not self.store.exists():
            return NEEDS_NEW
        if session is None or session.get("brain") != brain or session.get("slug") != slug:
            return OTHER
        return READY if self.agent_of(session, not pin, by, now) else NEEDS_NEW

    def turn_identity(self, session, brain, now=None):
        """Who the coming chat turn speaks as. Any trouble means nobody."""
        try:
            if not session or not session.get("slug") or session["brain"] != brain:
                return None
            slug = session["slug"]
            if slug == CORE:
                self.ensure_core(brain)
            agent = self.agent_of(session, now=now)
            if agent is None:
                return None
            if not has_file(brain, slug):
                if brain_present(brain):
                    self.registry.mark_missing(brain, agent["agent_key"], now)
                return None
            return {"key": agent["agent_key"], "slug": slug,
                    "config_version": agent["config_version"],
                    "authority_seq": self.authority_seq(brain, agent["agent_key"]),
                    "provider": self.provider_of(brain, slug)}
        except Exception:
            log.exception("no identity for this chat turn")
            return None

    @staticmethod
    def agent_file(session, brain):
        """File name of the session's agent, with or without a key; "" when there is none."""
        if not session or not session.get("slug") or session.get("brain") != brain:
            return ""
        return session["slug"] if has_file(brain, session["slug"]) else ""
