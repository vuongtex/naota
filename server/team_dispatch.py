"""Hand one job to a team from any chat, once, and remember where to report back."""
import hashlib
import re
import threading

from team_ports import safe
from team_texts import TeamError

OBJECTIVE_MAX = 8000
CORRELATION_CHARS = 80
SAME_JOB_S = 1800
BACKGROUND = ("reminder", "kanban", "pulse")


def clean_correlation(value):
    return re.sub(r"[^A-Za-z0-9_.:-]", "", str(value or ""))[:CORRELATION_CHARS]


def report_target(turn):
    """Where the answer belongs, read from the running turn; "" when it is not known."""
    if turn.get("kenh") == "dashboard":
        session = str(turn.get("session_id") or "")
        return f"web:{session}" if session else ""
    chat = str(turn.get("chat_id") or "")
    return "" if chat == "default" else chat


def may_dispatch(turn):
    """The owner on any channel, or background work the owner set up; never a team's own
    step, or teams would keep passing jobs to each other."""
    if turn.get("team_gate") or turn.get("kenh") == "team":
        return False
    return turn.get("la_chu") is True or turn.get("kenh") in BACKGROUND


class Dispatcher:
    def __init__(self, service):
        self.service = service
        self.ports = service.ports
        self._lock = threading.Lock()  # a repeat waits until the first call has its job

    def check_caller(self, turn):
        if not may_dispatch(turn):
            raise TeamError("dispatch.not_allowed", 403)

    def dispatch(self, turn, team, objective, assignee=None, request_id=None):
        """{task, team, correlation_id, new, report_to}"""
        self.check_caller(turn)
        text = str(objective or "").strip()
        if not text:
            raise TeamError("dispatch.empty")
        if len(text) > OBJECTIVE_MAX:
            raise TeamError("dispatch.too_long", top=OBJECTIVE_MAX)
        if team["status"] == "archived":
            raise TeamError("dispatch.archived")
        team_id = team["team_id"]
        if assignee:
            key = self.service.active_member(team_id, assignee)["agent_key"]
        elif team["leader_key"]:
            key = None
        else:
            raise TeamError("dispatch.no_leader")
        with self._lock:
            old, correlation = self._known(turn, team_id, text, clean_correlation(request_id))
            new = False
            if not old:
                sent = self.ports.send_job(
                    team_id, text, key, f"core:{correlation}",
                    {"correlation_id": correlation, "kenh": turn.get("kenh") or ""})
                new = bool(sent["new"])
                old = self.ports.task(sent["task_id"])
            core = (old.get("metadata") or {}).get("core")
            if not core:  # also when a crash came between the message and this note
                core = {"correlation_id": correlation, "report_to": report_target(turn),
                        "kenh": turn.get("kenh") or "", "brain": team["brain_id"],
                        "at": self.ports.now()}
                self.ports.write_core(old["id"], {"core": core})
        if new:
            safe(self.ports.wake_dispatcher)
        return {"task": old, "team": team, "correlation_id": correlation, "new": new,
                "report_to": core.get("report_to") or ""}

    def _known(self, turn, team_id, text, given):
        """The job this call repeats, if any, and the correlation id to use."""
        if given:
            return self.ports.find_task(team_id, given), given
        place = [str(turn.get(name) or "") for name in ("kenh", "chat_id", "session_id")]
        body = " ".join(text.split())

        def make(*scope):
            seed = "\0".join([*place, team_id, body, *scope])
            return "auto-" + hashlib.sha256(seed.encode("utf-8", "surrogatepass")).hexdigest()[:32]

        if turn.get("message_id"):
            correlation = make("message", str(turn["message_id"]))
            return self.ports.find_task(team_id, correlation), correlation
        # No message id: equal words within half an hour are one job. Looking into the
        # previous window too makes the edge between two windows harmless.
        window = int(self.ports.now() // SAME_JOB_S)
        ids = [make("window", str(turn.get("job") or ""), str(number))
               for number in (window, window - 1)]
        for correlation in ids:
            old = self.ports.find_task(team_id, correlation)
            if old:
                return old, correlation
        return None, ids[0]
