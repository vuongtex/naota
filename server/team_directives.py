"""Command blocks an assistant can put in an answer: reading, gating, normalising."""

import json
import re
import unicodedata

OPENER = re.compile(r"<!--\s*NAOTA_TEAM\s*:", re.IGNORECASE)
CUT_OPENER = re.compile(r"<!--\s*(?:N[A-Z_]*\s*)?$")

LEADER_ROLES = ("leader_reply", "plan", "synthesize")
REPLY_ROLES = ("leader_reply", "member_reply")
VOLUNTEER = "member_volunteer"
TOOL_ROLES = ("work", "help")
CHAT_ROLES = REPLY_ROLES + (VOLUNTEER,)

ADMIN_OPS = ("add_member", "create_agent", "edit_agent", "interrupt", "open_job", "remove_member", "reprioritize",
             "set_cap", "set_resonance")
ANYWHERE = ("react", "peer_feedback", "ask_peer")
ROLE_OPS = {
    "leader_reply": ("propose_job", "open_job"),
    "member_reply": ("open_job",),
    "member_volunteer": (),
    "plan": ("assign", "ask_approval"),
    "work": ("request_help", "ask_approval", "done"),
    "help": ("request_help", "ask_approval", "done"),
    "synthesize": ("ask_approval",),
}
KNOWN = set(ADMIN_OPS) | set(ANYWHERE) | {op for ops in ROLE_OPS.values() for op in ops}
ADMIN_MAX = 10
PER_TURN = {"react": 10, "peer_feedback": 3, "ask_peer": 3}


def split_blocks(text):
    """Cut every command block out of an answer. Returns (clean text, commands, malformed count)."""
    text, kept, ops, bad, at = str(text or ""), [], [], 0, 0
    while True:
        found = OPENER.search(text, at)
        if not found:
            kept.append(CUT_OPENER.sub("", text[at:]))
            break
        kept.append(text[at:found.start()])
        start = found.end() + len(text[found.end():]) - len(text[found.end():].lstrip())
        value, end = None, start
        try:
            value, end = json.JSONDecoder(strict=False).raw_decode(text, start)
        except (ValueError, RecursionError):
            pass
        close = text.find("-->", end)
        whole = close >= 0 and not text[end:close].strip()
        if whole and isinstance(value, dict) and isinstance(value.get("op"), str) and value["op"].strip():
            ops.append(dict(value, op=value["op"].strip()))
        else:
            bad += 1
        if close < 0:
            break
        at = close + 3
    return re.sub(r"\n{3,}", "\n\n", "".join(kept)).strip(), ops, bad


def gate_ops(ops, role, turn_id, admin=False, judge=False):
    """Keep what this role may use. Returns (allowed ops, [(note key, slots)])."""
    allowed, notes, counts = [], [], {}

    def note(key, **slots):
        if (key, slots) not in notes:
            notes.append((key, slots))

    for index, op in enumerate(ops):
        name = op["op"]
        is_admin = admin and role in LEADER_ROLES and name in ADMIN_OPS
        if name not in KNOWN:
            note("op_unknown")
            continue
        if not (is_admin or name in ROLE_OPS.get(role, ()) or (name in ANYWHERE and (name != "ask_peer" or judge))):
            note("op_refused", op=name)
            continue
        bucket, limit = ("admin", ADMIN_MAX) if is_admin else (name, PER_TURN.get(name))
        counts[bucket] = counts.get(bucket, 0) + 1
        if limit and counts[bucket] > limit:
            note("op_extra", op=name, max=limit)
            continue
        # The nonce lets whoever writes the effect recognise the same command twice.
        allowed.append(dict(op, nonce=f"{turn_id}#op{index}", admin=is_admin))
    return allowed, notes


def text_of(value, size):
    return str(value).strip()[:size] if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def read_report(ops):
    """The first usable `done` block as {outcome, summary, files}, or None."""
    for op in ops:
        if op["op"] != "done":
            continue
        files = op.get("files")
        files = [files] if isinstance(files, str) else files if isinstance(files, list) else []
        clean = list(dict.fromkeys(f for f in (text_of(item, 300) for item in files) if f))[:20]
        report = {"outcome": "failed" if str(op.get("outcome")).strip().lower() == "failed" else "succeeded",
                  "summary": text_of(op.get("summary"), 800), "files": clean}
        if report["outcome"] == "failed" or report["summary"] or clean:
            return report
    return None


def fold(text):
    """Lower case without Vietnamese marks, for matching only."""
    text = "".join(c for c in unicodedata.normalize("NFD", str(text)) if not unicodedata.combining(c))
    return text.casefold().replace("đ", "d")


def _plain(text):
    return " ".join(unicodedata.normalize("NFC", str(text or "")).casefold().lstrip("@").split())


def find_agent(members, name, who):
    """An active member's key from a key, joining slug, current slug or display name."""
    wanted = _plain(str(who or "").strip())
    if not wanted:
        return None
    for read in (lambda m: (m["agent_key"],), lambda m: (m.get("slug"), name(m["agent_key"], "slug")),
                 lambda m: (name(m["agent_key"], "name"),)):
        for member in members:
            if wanted in [_plain(value) for value in read(member) if value]:
                return member["agent_key"]
    return None
