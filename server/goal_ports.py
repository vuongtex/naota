"""Everything the goal modules borrow from the rest of the app, in one place.

The app subclasses these and hands one `Ports` object to `goal_service.GoalService`. The defaults
are the safe answer when a unit is absent: Auto is off, no write permission, nothing scheduled.

Rules for every method whose first argument is `conn`: use that open connection, never commit,
raise to cancel the whole write. "code" means "" for yes, or a refusal code for no.
`goal` is the record of `goal_store.GoalStore.load`.
"""
import datetime as dt
import os
import secrets
import time


class Switch:
    """The Auto switch of each assistant, and which goal belongs to whom."""

    def gate(self, brain_id, agent_key):
        """(code, version): code is agent_off, agent_missing, agent_retired or agent_unknown."""
        return "agent_unknown", 0

    def any_enabled(self, brain_id):
        return False

    def check(self, conn, brain_id, agent_key, version, goal_id=""):
        """Still allowed at exactly this version, and (with goal_id) the goal is this agent's."""
        return "agent_unknown"

    def bind(self, conn, brain_id, agent_key, version, goal_id):
        return "agent_unknown"

    def agents_of(self, conn, goal_ids):
        """{goal_id: agent_key} for the goals that have an assistant. At most 900 ids a call."""
        return {}


class Scope:
    """Write permission, drafts and publishing. Asked only for goals that deliver into a file."""

    def sync(self, conn, goal, message_ref, agent_key, version, order_mark, by):
        """New frame revision: permission follows it, older drafts and handoffs end."""

    def note(self, goal, message_ref):
        """Sentence for the assistant about write permission; may be empty."""
        return ""

    def standing(self, conn, goal):
        """code: scope_pending, scope_denied, grant_revoked, grant_missing or path_rejected."""
        return "grant_missing"

    def ask(self, conn, goal):
        """Create the missing question to the owner. Returns the standing afterwards."""
        return "grant_missing"

    def attach(self, conn, goal, action_id):
        return "grant_missing"

    def submit(self, goal, action_id, text, evidence_id):
        """Turn one finished output into a submission. Returns its id; the same action again gives
        the same submission."""
        return ""

    def publish(self, goal, submission_id, may_act):
        """{status, reason, sha256, guards?: ids that this version would break}. Calls may_act()
        (a code) right before it replaces the file."""
        return {"status": "none", "reason": "", "sha256": ""}

    def republishable(self, conn, goal):
        """Submission of this revision worth publishing without a model call, or ''. Includes the
        version already published when its file has disappeared."""
        return ""

    def settling(self, conn, goal):
        return False

    def settle(self, goal):
        """Finish a publish that was already decided. Same answer as publish."""
        return {"status": "none", "reason": "", "sha256": ""}

    def baseline(self, conn, goal, path):
        """{sha256} of the version Naota last published or adopted at this path, or None."""
        return None

    def adopt(self, conn, goal, message_ref, path, sha256, evidence_id):
        """The chat turn's own file becomes the published baseline. code when not allowed."""
        return "grant_missing"

    def seal(self, conn, goal, message_ref):
        """Stop taking submissions from this chat turn. Returns its newest valid one, or ''."""
        return ""

    def regrant(self, conn, goal, by):
        return ""

    def command(self, goal, command, body, by):
        """approve_scope, deny_scope, revoke_grant: the answer is passed on unchanged."""
        return {"ok": False, "status": "no_scope"}

    def recover(self, goal, action):
        """A `publish` action left running by a dead process."""

    def card(self, conn, goal):
        """{status: none|unknown|granted|pending|revoked|denied|..., path, budget,
        request?: {request_id, path, submission_id, sha256, bytes}, drafts_waiting?, draft_conflict?}"""
        return {"status": "none"}


class Pulse:
    """When a goal wakes, why, and whether a wake may use a model."""

    def add_reason(self, conn, goal_id, brain_id, code, source, at, revision):
        """One reason, once per (goal, code, source)."""

    def sync_watch(self, conn, goal_id, brain_id, wanted):
        """Exactly one guard watch while wanted, none otherwise."""

    def watch_lost(self, conn, goal, code):
        """Watching stopped because the assistant may not run: tell the owner once."""

    def recompute(self, conn, goal_id):
        """The goal was paused or rejected: work out the schedule again, keep the guard watch."""

    def clear(self, conn, goal_id):
        """Drop every reason and schedule except finishing a publish already decided."""

    def due(self, conn, goal_id):
        """[{id, code, source}] reasons that are due now."""
        return []

    def defer(self, conn, goal_id, reason_ids, at):
        """These reasons stay unserved and come back at `at`; None: together with the next new
        reason, because the goal cannot act before the owner or another unit does something."""

    def consume(self, conn, goal_id, reason_ids):
        """These reasons were looked at and need nothing more."""

    def schedule(self, conn, goal, code, at):
        """Come back at `at` for our own reason; the same code again replaces the time."""

    def retry(self, conn, goal, code, error="", at=None):
        """Next try: code retry_not_met, or error_retry with the error code and, when the provider
        named a time, `at`.
        Returns the time, or None when there will be no further try."""
        return None

    def review(self, conn, goal):
        """Next periodic look at a maintained goal."""

    def rest(self, conn, goal):
        """The goal now waits for its owner: drop the planned retries and reviews. Reasons already
        noted, the guard watch and a publish already decided stay."""

    def next_at(self, conn, goal_id):
        return None

    def decide(self, conn, goal, situation):
        """{action: work|trial|none|exhausted, why, seen: [reason ids]}. `situation`: reasons,
        first_time, verdict, only_human, calls_left, held_call, can_trial."""
        return {"action": "none", "why": "", "seen": []}

    def open_attempt(self, conn, goal, action_id, reason_ids, recover_at):
        """The reasons are being served; look again at recover_at in case the process dies."""

    def release_attempt(self, conn, goal, action_id):
        """The model was never reached: the reasons wait again, nothing counts as a failure."""

    def close_attempt(self, conn, goal, action_id, met, error="", held=False):
        """met: number of criteria met, or None."""

    def log(self, conn, goal, kind, decision, why, action_id="", model_calls=0, met=None, error=""):
        """One line of the wake diary."""

    def card(self, conn, goal):
        """{next_wake: {at, reason, code}|None, watch_at, wakes_recent: 5 lines, oldest first}"""
        return {"next_wake": None, "watch_at": None, "wakes_recent": []}


class Method:
    """Trying another way of working."""

    def current(self, conn, goal):
        """{ref, text}: the method in force for this revision and its extra instructions."""
        return {"ref": goal.get("method_ref") or "work.v1", "text": ""}

    def held_call(self, conn, goal):
        """A call reserved earlier for this goal, or ''."""
        return ""

    def use_held(self, conn, goal, hold_id, action_id):
        return False

    def return_held(self, conn, goal, hold_id):
        pass

    def spend_held(self, conn, goal, hold_id):
        pass

    def can_trial(self, conn, goal):
        return False

    def open_trial(self, conn, goal):
        """An unfinished trial left behind."""
        return False

    def recover(self, goal, action=None):
        pass

    async def run_trial(self, goal, service):
        """One trial. Returns {calls: number of model calls used}."""
        return {"calls": 0}

    def propose(self, conn, goal, why):
        """The goal got stuck: a suggestion may be written."""

    def close(self, conn, goal_id, revision, why):
        """Return held calls and close lessons. revision None means all; why: reframed, goal_closed."""

    def revert(self, goal, by):
        return {"ok": False, "status": "no_method"}

    def card(self, conn, goal):
        """{method: {ref, label, prev_ref, checked_revision}, learning: {status, lesson_id, to,
        to_label, reason}, experiments: newest 3}"""
        return {}


class Legacy:
    """Data of the removed fixed-reviewer feature."""

    def needs_review(self, conn, goal_id):
        return False

    def recover(self, goal, action):
        pass

    def detach(self, goal, by):
        return {"ok": False, "status": "no_team"}

    def card(self, conn, goal):
        """None for ordinary goals, else {maker: {slug}, reviewer: {slug}, legacy, detached: false
        or {by}}."""
        return None

    def reviewed_by(self, conn, brain_id, agent_key):
        return []

    def review_removed(self, conn, goal_ids):
        """The goals paused by the upgrade that removed their reviewer."""
        return []


class Chat:
    def message(self, session_id, message_id):
        """{role, text}: the message as stored, or None."""
        return None

    def session(self, session_id):
        """{brain_id, agent_key, version, ready} or None. ready False: opened before Auto."""
        return None

    def strip_context(self, text):
        """The owner's words without the context block the page puts in front of them."""
        return text

    def post(self, session_id, text, key):
        """Add an assistant message to a conversation."""

    def tasks_queued(self, brain_id, session_id, since):
        """Was a background task queued for this conversation since this time?"""
        return False


class Evidence:
    def put(self, goal_id, label, text, meta):
        """Keep a text for 90 days. Returns its id; raises when it cannot."""
        raise OSError("no evidence store")

    def get(self, evidence_id):
        """(text, sha256) or None once it is gone."""
        return None


class Engines:
    def build(self, system, label):
        """(engine or None, info) for the background model the owner chose; see goal_engine.pick."""
        return None, {"blocked": "no background model"}

    def provider_message(self, text):
        """'engine_auth' or 'engine_error' when the text is a provider's own notice, else ''."""
        return ""

    def quota_reset(self, text):
        """The time a quota error says it ends, or None."""
        return None

    def input_limit(self, info):
        """Characters this model takes in one prompt, or None when unknown."""
        return None


class Ports:
    """One attribute per unit, plus a few plain functions."""

    def __init__(self, open_read, open_write, **given):
        """open_read() / open_write() are context managers giving a sqlite3 connection; open_read
        gives None while there is no store. open_write holds the write lock from the start,
        commits on a clean exit and rolls everything back on an error."""
        self.open_read, self.open_write = open_read, open_write
        self.switch, self.scope, self.pulse = Switch(), Scope(), Pulse()
        self.method, self.legacy, self.chat = Method(), Legacy(), Chat()
        self.evidence, self.engines = Evidence(), Engines()
        self.process_mark = secrets.token_hex(8)     # new for every start of the app
        for name, value in given.items():
            if not hasattr(type(self), name) and name not in self.__dict__:
                raise TypeError("unknown port: %s" % name)
            setattr(self, name, value)

    now = staticmethod(time.time)

    @staticmethod
    def pick(vi, en):
        return vi

    @staticmethod
    def tz():
        """The owner's time zone as a tzinfo."""
        return dt.timezone.utc

    @staticmethod
    def current_turn():
        """The chat turn this call runs in, or None. {brain_id, session_id, message_id (the message
        that started it, also after a retry), agent_key, version, order_mark, done, constraints?}"""
        return None

    @staticmethod
    def turn_alive(message_ref):
        return False

    @staticmethod
    def calls_left(conn, wanted):
        """Is there room for this many more calls under the ceiling shared by the whole machine?"""
        return True

    @staticmethod
    def notify(conn, goal, kind, key, data):
        """Queue one report to the owner, once per key."""

    @staticmethod
    def outcome(goal_id, revision, met, agent_key, context):
        """Tell the assistant's own pulse how a goal ended."""

    @staticmethod
    def event(name, data):
        """One operational event."""

    @staticmethod
    def brain_root(brain_id):
        """Folder of a brain. The id is already its real path."""
        return os.fspath(brain_id)
