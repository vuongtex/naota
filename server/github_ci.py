"""Reading the checks of a commit: one verdict, and whose fault a red one is."""
import re

RED = {"failure", "timed_out", "startup_failure", "action_required", "error"}
CANCELLED = {"cancelled", "stale"}
IDLE = {"skipped", "neutral"}
_MACHINE = re.compile(
    r"No space left on device|runner has received a shutdown signal|lost communication with the server|"
    r"hosted runner (encountered an error|lost)|runner (has been|was) (terminated|stopped|preempted)|"
    r"The operation was canceled because the runner|Failed to (initialize|allocate) (the )?runner|"
    r"Job is (about to be|being) (cancelled|stopped) due to (the )?runner|OSError: \[Errno 28\]|ENOSPC", re.I)


def gather(runs, statuses):
    """Both kinds of GitHub checks as one list; a run done again replaces the earlier one."""
    last = {}
    for run in runs:
        key = (run.get("name"), (run.get("app") or {}).get("id"), (run.get("check_suite") or {}).get("id"))
        if key not in last or (run.get("id") or 0) > (last[key].get("id") or 0):
            last[key] = run
    out = []
    for run in last.values():
        url = str(run.get("html_url") or run.get("details_url") or "")
        actions = (run.get("app") or {}).get("slug") == "github-actions" or "/actions/runs/" in url
        done = run.get("status") == "completed"
        out.append({"name": str(run.get("name") or "?"), "status": "completed" if done else "running", "url": url,
                    "conclusion": str(run.get("conclusion") or "") if done else "",
                    "job_id": run.get("id") if actions else None})      # only Actions has logs and can run again
    seen = set()
    for state in statuses:                       # GitHub lists the newest first
        name = str(state.get("context") or "?")
        if name in seen:
            continue
        seen.add(name)
        waiting = state.get("state") == "pending"
        out.append({"name": name, "status": "running" if waiting else "completed", "job_id": None,
                    "conclusion": "" if waiting else str(state.get("state") or ""),
                    "url": str(state.get("target_url") or "")})
    return out


def that_count(items, required):
    """Only the checks the branch insists on, when it insists on any."""
    return [i for i in items if i["name"] in required] if required else items


def verdict(items, required=None):
    """pending (nothing or not all seen), running, red, cancelled, no_ci (all skipped), green."""
    counted = that_count(items, required)
    if not counted or (required and set(required) - {i["name"] for i in counted}):
        return "running" if any(i["status"] != "completed" for i in counted) else "pending"
    if any(i["status"] != "completed" for i in counted):
        return "running"
    ends = {i["conclusion"] for i in counted}
    if ends & RED:
        return "red"
    if ends & CANCELLED:
        return "cancelled"
    return "no_ci" if ends <= IDLE else "green"


def machine_broke(log):
    return bool(_MACHINE.search(log))


def error_line(text):
    """The most telling line of a failing output, for a lesson."""
    lines = [re.sub(r"\x1b\[[0-9;]*m|^\S+Z ", "", ln).strip() for ln in str(text).splitlines()]
    lines = [ln for ln in lines if ln]
    hits = [ln for ln in lines if re.search(r"error|fail|assert|exception|cannot|not found", ln, re.I)]
    return (hits or lines or [""])[-1]
