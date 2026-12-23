"""Look at a source with plain code, and tell what is new since the last look. No model, no writes.

Two halves: read() touches the world and takes as long as it takes; judge() is pure and quick,
so the engine can run it while holding the team's lock.
"""
import hashlib
import json
import os
import re
import stat

from mandate_spec import KIND_OF, path_parts
from mandate_words import benefit, clip, cut, folder_name, reason, with_error
from vault_paths import is_inside

FILES_MAX = 1000
RAISE_GAP_S = 3600  # one opportunity per source per hour
JOBS_PER_LOOK = 20
EVIDENCE_LINES = 10
MARK = "n1"  # names this way of building version keys; a key without it came from an older app
KEY_CHARS = 16  # of a sha256: enough that two states of one source never meet
_JUNCTION = 0xA0000003  # Windows: IO_REPARSE_TAG_MOUNT_POINT
# What differs between two runs of the very same failure: clock times, durations, addresses.
_VOLATILE = re.compile(r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d)?(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)?"
                       r"|\b\d{1,2}:\d\d:\d\d(?:[.,]\d+)?|\b0x[0-9a-fA-F]+"
                       r"|\b\d+(?:[.,]\d+)?\s*(?:ms|milliseconds?|s|secs?|seconds?|giây|phút)\b")


def digest(value):
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:KEY_CHARS]


def _calm(text):
    return " ".join(_VOLATILE.sub("~", str(text or "")).split())


# -- reading

def read(kind, ref, brain, since, ports):
    """One source as it is now. {'missing': why} when it cannot be read; never raises."""
    pick = ports["pick"]
    try:
        if kind == "folder":
            return read_folder(ports["brain_dir"](brain), ref, pick)
        if kind == "kanban":
            jobs = ports["failed_jobs"](brain, since)
            return {"missing": pick("không đọc được bảng việc", "the job board cannot be read")
                    } if jobs is None else {"jobs": list(jobs)}
        if kind == "mcp":
            state = ports["connection"](ref) or {}
            if not state.get("known"):
                return {"missing": pick(f"chưa có kết nối '{ref}'", f"there is no connection '{ref}' yet")}
            return {"label": str(state.get("label") or ref), "ok": bool(state.get("ok")),
                    "error": str(state.get("error") or "")}
        if kind == "test":
            ran = ports["run_command"](ref, ports["brain_dir"](brain)) or {}
            if not ran.get("ran"):
                return {"missing": cut(ran.get("error")) or pick("lệnh không chạy được", "the command could not run")}
            code = ran.get("exit")
            return {"exit": -1 if code is None else int(code), "output": str(ran.get("output") or ""),
                    "error": str(ran.get("error") or "")}
        return {"missing": pick("loại nguồn này không còn được hỗ trợ", "this kind of source is not supported")}
    except Exception as err:  # one broken source must not cost the owner the others
        return {"missing": with_error(pick("không đọc được nguồn này", "this source cannot be read"), err)}


def read_folder(root, ref, pick):
    top = os.path.join(root, *path_parts(ref))
    if any(p.startswith(".") for p in path_parts(ref)) or not os.path.isdir(top) or not is_inside(top, root):
        return {"missing": pick(f"không có thư mục '{ref}' trong bộ não", f"there is no folder '{ref}' in the brain")}
    listing, unreadable = {}, []
    full = _walk(top, "", listing, unreadable)
    if "" in unreadable:
        return {"missing": pick(f"không mở được thư mục '{ref}'", f"the folder '{ref}' cannot be opened")}
    return {"listing": listing, "truncated": full, "unreadable": unreadable}


def _walk(folder, prefix, listing, unreadable):
    """Fill listing depth first in name order, so a cut-off always falls at the same place."""
    try:
        with os.scandir(folder) as found:
            entries = sorted(found, key=lambda e: e.name)
    except FileNotFoundError:
        return False
    except OSError:
        unreadable.append(prefix)
        return False
    for entry in entries:
        try:
            info = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if entry.name.startswith(".") or _is_hidden_or_link(info):
            continue
        path = prefix + entry.name
        if stat.S_ISDIR(info.st_mode):
            if _walk(entry.path, path + "/", listing, unreadable):
                return True
        elif stat.S_ISREG(info.st_mode):
            if len(listing) >= FILES_MAX:
                return True
            listing[path] = [info.st_size, int(info.st_mtime)]
    return False


def _is_hidden_or_link(info):
    # Not every Windows reparse point is a link: files kept in the cloud are ones too.
    return (stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == _JUNCTION
            or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN))


# -- judging

def judge(kind, ref, reading, base, at, outcome, pick, seen):
    """(version_key, ok, summary, findings) of one reading.

    base: the last readable look, or None. seen(ref) -> {'at', 'has'}: when something was last
    raised for that ref, and whether a version key was raised already.
    """
    if "missing" in reading:
        return "missing", 0, {"missing": reading["missing"]}, []
    if kind == "kanban":
        return _judge_jobs(reading, at, outcome, pick, seen)
    key, summary, finding = (_judge_folder(ref, reading, base, pick) if kind == "folder" else
                             {"mcp": _judge_connection, "test": _judge_test}[kind](ref, reading, base, at))
    if finding and at - seen(ref)["at"] < RAISE_GAP_S:
        summary, finding = {**summary, "suppressed": True}, None
    return key, 1, summary, [_finding(kind, ref, key, outcome, pick, *finding)] if finding else []


def _finding(kind, ref, key, outcome, pick, detail, evidence):
    kind = KIND_OF[kind]
    return {"ref": ref, "version_key": key, "kind": kind, "evidence": evidence[:EVIDENCE_LINES],
            "reason": reason(kind, detail, outcome, pick), "benefit": benefit(kind, pick)}


def _order(path):
    return path.split("/")


def _judge_folder(ref, reading, base, pick):
    now = dict(reading["listing"])
    old = (base or {}).get("summary", {}).get("listing")
    old = old if isinstance(old, dict) else None
    for blocked in reading["unreadable"]:  # unreadable is not deleted: keep what was known of it
        now.update({p: v for p, v in (old or {}).items() if p.startswith(blocked)})
    key = f"{MARK}:{digest(now)}"
    summary = {"files": len(now), "listing": now, "truncated": reading["truncated"]}
    old_cut = bool(old is not None and base["summary"].get("truncated"))
    if old is None or (old_cut and not base["version_key"].startswith(MARK)):
        return key, summary, None  # a first look, or a cut-off list walked in an order unknown here
    # Past the point where either list was cut, absence means "not looked at", not "gone".
    ends = [max(map(_order, files)) for files, short in ((now, reading["truncated"]), (old, old_cut)) if short and files]
    within = [p for p in {*now, *old} if not ends or _order(p) <= min(ends)]
    changed = sorted(p for p in within if p not in old or p not in now or _whole(now[p]) != _whole(old[p]))
    if not changed:
        return key, summary, None
    folder, gone = folder_name(ref), pick(" (đã xoá)", " (deleted)")
    return key, summary, (
        (f"{len(changed)} tệp trong '{cut(folder)}' thay đổi", f"{len(changed)} file(s) in '{cut(folder)}' changed"),
        [clip(f"{folder}/{p}") + ("" if p in now else gone) for p in changed[:EVIDENCE_LINES]])


def _whole(pair):
    """Size and time to the second; None for a broken stored entry."""
    try:
        return [int(n) for n in pair]
    except (TypeError, ValueError):
        return None


def _outage_key(prefix, error, base, healthy, at):
    """(version_key, is it news). The start time inside the key sets one outage apart from the next."""
    mine = f"{prefix}:{MARK}:{digest(_calm(error))}:"
    before = (base or {}).get("version_key") or "ok"
    if healthy(before):
        return f"{mine}{int(at)}", True
    if before.startswith(mine):
        return before, False
    if f":{MARK}:" in before:
        return mine + before.rsplit(":", 1)[1], True
    # An older app's key: the texts cannot be compared, so the same outage is taken over in silence.
    return f"{mine}{int(at)}", not before.startswith(prefix + ":")


def _judge_connection(ref, reading, base, at):
    label = reading["label"]
    summary = {"label": label, "ok": reading["ok"]}
    if reading["ok"]:
        return "ok", summary, None
    key, news = _outage_key("down", reading["error"], base, lambda k: k == "ok", at)
    return key, summary, news and (
        (f"kết nối {cut(label)} đang lỗi", f"the connection {cut(label)} is failing"),
        [f"mcp:{ref} {cut(reading['error'])}".strip()])


def _judge_test(ref, reading, base, at):
    code = reading["exit"]
    if code == 0:
        return "exit:0:", {"exit": 0}, None
    text = f"{reading['output']}\n{reading['error']}"
    key, news = _outage_key(f"exit:{code}", text, base, lambda k: k == "ok" or k.startswith("exit:0:"), at)
    lines = [cut(line) for line in text.splitlines() if line.strip()]
    return key, {"exit": code}, news and (
        (f"lệnh kiểm tra `{cut(ref)}` trả mã {code}", f"the check command `{cut(ref)}` returned code {code}"),
        [f"test:{cut(ref)} exit {code}"] + lines[1 - EVIDENCE_LINES:])


def _judge_jobs(reading, at, outcome, pick, seen):
    """Every failed job is its own source: own key, own hourly gap. The oldest go first."""
    jobs = sorted((j for j in reading["jobs"] if j.get("id")), key=lambda j: (j.get("at") or 0, str(j["id"])))
    findings = []
    for job in jobs:
        ref, failed_at, error = str(job["id"]), job.get("at") or 0, str(job.get("error") or "")
        key = f"{MARK}:{digest([int(failed_at), _calm(error)])}"
        past = seen(ref)
        already = past["has"](key) or (past["foreign"] and past["at"] >= failed_at)
        if already or at - past["at"] < RAISE_GAP_S or len(findings) >= JOBS_PER_LOOK:
            continue
        title = cut(job.get("title") or ref)
        findings.append(_finding("kanban", ref, key, outcome, pick, (
            with_error(f"việc \"{title}\" đang lỗi", error), with_error(f"the job \"{title}\" is failing", error)),
            [f"kanban:{ref} {cut(error)}".strip()]))
    key = f"{MARK}:{digest(sorted(str(j['id']) for j in jobs))}"
    return key, 1, {"failed": len(jobs), "since": reading.get("since")}, findings

