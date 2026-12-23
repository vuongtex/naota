"""Everything the team units need from the rest of the server, in one place.

The app subclasses TeamPorts (or assigns the attributes). Methods that only feed the
display answer "nothing" by default; methods the units cannot work without raise.
`brain` is always the brain id, which is also the path of its folder. A method marked
(async ok) may return an awaitable; it then runs on the main loop.
"""
import inspect
import logging
import threading
import time

log = logging.getLogger("naota.team")


def safe(call, *args, default=None):
    """Best effort: a failing helper is logged and answers `default`."""
    try:
        value = call(*args)
        return default if value is None else value
    except Exception:
        log.exception("team helper failed: %s", getattr(call, "__name__", call))
        return default


class TeamPorts:
    def __init__(self):
        # Held while a team's result is accepted; the same thread may take it again.
        self.accept_lock = threading.RLock()
        self.profile_lock = threading.RLock()

    # ---- general
    def pick(self, vi, en):
        return vi

    def now(self):
        return time.time()

    def broadcast(self, packet):  # (async ok)
        """Send a packet to every open page."""

    def spawn(self, work):
        """Run a function on its own thread, or an awaitable on the main loop."""
        raise NotImplementedError

    # ---- brains and agents
    def brain_path(self, name):
        """Brain id for the name in an address, or None."""
        raise NotImplementedError

    def agents(self, brain):
        """[{slug, name, avatar, title, role, model, model_label, model_main}]"""
        raise NotImplementedError

    def issue_key(self, brain, slug):
        """{agent_key, slug, status, enabled}: the lasting key of the agent now at a slug."""
        raise NotImplementedError

    def lookup_keys(self, brain, keys):
        """{agent_key: {agent_key, slug, status, enabled}} for many keys at once."""
        raise NotImplementedError

    # ---- chat
    def create_session(self, brain, team_id, title, channel):
        raise NotImplementedError

    def delete_session(self, session_id):
        pass

    def last_messages(self, session_ids):
        """{session_id: {author_kind, author_ref, content, ts}}"""
        return {}

    def unread_counts(self, since):
        """{session_id: {n, at}} for {session_id: time}; agent and system messages only."""
        return {}

    def pinned_messages(self, session_id, limit):
        """The newest pinned ones: [{id, ts, author_kind, author_ref, content}], oldest first."""
        return []

    def post_system(self, session_id, text, meta, dedup=None, task_id=None):
        """Add a system line; the same `dedup` never adds a second one. Returns its id."""
        raise NotImplementedError

    def edit_meta(self, message_id, patch):
        """Merge into a message's meta and push it to open pages."""

    def message(self, message_id):
        """{id, content} or None"""
        return None

    def send_job(self, team_id, text, assignee_key, message_id, via_core):
        """The owner's Assign button: post the message, open the job.

        {task_id, new}; the same message id answers the job it opened the first time.
        """
        raise NotImplementedError

    # ---- jobs
    def task(self, task_id):
        """{id, team_id, title, status, block_kind, revision, contract_version, ready,
        created_at, created_by, source, result, reason, metadata} or None

        `reason`: why it is blocked or was cancelled, possibly empty."""
        raise NotImplementedError

    def task_counts(self, team_ids):
        """{team_id: {running, waiting, blocked}}"""
        return {}

    def running_tasks(self, team_id):
        """[{id, title}]"""
        return []

    def waiting_tasks(self, team_id):
        """Ids of the team's jobs that are neither running nor over."""
        return []

    def checking_tasks(self):
        """Ids of the jobs blocked as acceptance_checking."""
        return []

    def cancel_team_tasks(self, team_id):
        raise NotImplementedError

    def resume_team(self, team_id):
        pass

    def requeue_leaderless(self, team_id):
        """Jobs blocked for want of a leader go back to where they were in the queue."""

    def wake_dispatcher(self):
        pass

    # The three job changes take the expected revision and the decision's key. They answer
    # the state before the change, "applied" when that key was applied already, or None
    # when the job is no longer in a state that allows it.
    def finish_task(self, task_id, result, revision, key):
        raise NotImplementedError

    def requeue_task(self, task_id, revision, key):
        raise NotImplementedError

    def block_task(self, task_id, kind, reason, revision, key):
        raise NotImplementedError

    def decision_applied(self, task_id, key):
        raise NotImplementedError

    def team_required(self, team_id):
        """Whether the job store believes the team demands criteria."""
        raise NotImplementedError

    def set_team_required(self, team_id, enabled):
        raise NotImplementedError

    def mark_ready(self, task_id, revision, contract_version, ready=True):
        """Open (or shut) the gate that lets a job be claimed, for this revision."""
        raise NotImplementedError

    def task_closed(self, task_id):
        """Tell the rest that a job is over; may repeat after a crash."""

    def result_step(self, task_id, message_id):
        """The step that produced the result: {step_id, kind, agent, brief, inputs, parent}"""
        return None

    def add_repair_step(self, con, task_id, old_step_id, new_step_id, repair):
        """Inside our transaction: old step becomes `continued`, one new step waits.

        Answers "added", "exists" for a known id, or "cap" when the job has no steps
        left (then one cap_blocked log line holds what is needed to add it later).
        """
        raise NotImplementedError

    def task_steps(self, team_id, task_id):
        """[{agent, kind, status}] in order; agent is a display name"""
        return []

    # ---- acceptance
    run_command = None  # (cwd, command, timeout_s) -> {exit, output, error, timed_out}

    def signal(self, team_id, task_id, kind, good, source_id):
        """A learning signal for the contributors; the ledger drops a repeated source id."""

    # ---- shown on the team page
    def busy(self, agent_keys):
        """{agent_key: team_id that holds the agent now}"""
        return {}

    def typing(self, team_id):
        return []

    def authority(self, team_id):
        return None

    def turns_today(self, team_id):
        return 0

    def quality_policy(self, team_id):
        return None

    def acceptance_template(self, team_id):
        return None

    def mandate(self, team_id):
        return None

    def agent_name(self, brain, ref):
        return ""

    def owner_name(self):
        return ""

    def avatar_ok(self, name):
        """Whether the name is that of an uploaded picture."""
        return False

    # ---- other effects of team changes
    def revoke_authority(self, con, team_id, by, reason):
        """Inside our transaction: take back what the leader was allowed to decide."""

    def add_documents(self, team_id, attachments, links):
        """{files, links, failed}"""
        raise NotImplementedError

    def clean_github(self, team_id):
        """Remove the team's code folder unless it holds work that was not pushed."""

    # ---- telling the owner
    def inbox(self, item):  # (async ok)
        """{kind, level, label, source, text, chat, brain, ref}; one letter per ref."""

    def phone(self, item):  # (async ok)
        """Same shape as inbox."""

    def mark_ref_read(self, ref):
        """Mark every letter with the ref as read; returns how many."""
        return 0

    def refresh_bell(self):  # (async ok)
        pass

    # ---- agent profiles
    def agents_dir(self, brain):
        raise NotImplementedError

    def read_profile(self, path):
        """(front matter dict, body), or None when the front matter cannot be read"""
        raise NotImplementedError

    def write_profile(self, path, front, body):
        raise NotImplementedError

    def make_slug(self, name):
        raise NotImplementedError

    def reserved_slugs(self, brain):
        return ()

    def clean_tags(self, tags):
        return list(tags or [])

    def providers(self):
        """Provider ids that can be used now."""
        return []

    def choose_model(self, name, role, tags, prompt):
        """(model, provider), both possibly empty"""
        return "", ""

    def today(self):
        return time.strftime("%Y-%m-%d")

    def set_auto(self, brain, slug, on, by):
        raise NotImplementedError

    def wake_goals(self, brain, slug):
        pass

    # ---- the tool and the reports
    def current_turn(self):
        """{kenh, la_chu, chat_id, session_id, message_id, job, team_gate}; {} for none"""
        return {}

    def find_task(self, team_id, correlation_id):
        """The job of a team whose `core.correlation_id` matches, like task(), or None"""
        return None

    def tracked_tasks(self, limit):
        """Jobs with `core` and without `core_closed`, like task()"""
        return []

    def write_core(self, task_id, values):
        """Merge core, core_said, core_closed into the job; a `core` already there stays."""
        raise NotImplementedError

    def send_report(self, item):  # (async ok)
        """{to, full, short, brain, dedup, kind, label, source}

        True, or False, or (False, reason). `to` empty means the brain's own chat.
        """
        raise NotImplementedError

    def wait(self, awaitable):
        """From a worker thread: run an awaitable on the main loop and return its result."""
        raise NotImplementedError

    # ---- shared helper
    def fire(self, call, *args):
        """Best-effort call of an (async ok) method."""
        value = safe(call, *args)
        if inspect.isawaitable(value):
            safe(self.spawn, value)
