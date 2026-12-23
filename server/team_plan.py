"""Pure rules about jobs: wording that means "in order", plan parts, retry timing, step keys."""

import hashlib
import json
import re
import unicodedata

from team_directives import text_of

BRIEF_MAX = 4000
PART_MAX = 40
_GAP = r"[^.!?\n]{0,80}?"
_ENGLISH = (r"\b(?:after|once|until)\s+(?:step|part|task)s?\s+\d+|\bin\s+sequence\b|\bone\s+after\s+(?:another|the\s+other)\b|"
            r"\bone\s+at\s+a\s+time\b|\bonly\s+(?:after|once)\b|\bsequentially\b|\bstep\s+by\s+step\b|"
            r"\b(?:after|once)\b" + _GAP + r"\b(?:is|are|has|have)\s+(?:been\s+)?(?:done|finished|completed?)\b")
_MARKED = (r"\bđợi\b" + _GAP + r"\bxong\b|\bchờ\b" + _GAP + r"\bxong\b|\blần\s+lượt\b|"
           r"\bsau\s+khi\b" + _GAP + r"\b(?:hoàn\s+thành|hoàn\s+tất|kết\s+thúc|xong)\b|\btheo\s+thứ\s+tự\b|\btuần\s+tự\b|"
           r"\btừng\s+bước\s+một\b|\bxong\s*,?\s*(?:rồi\s+|thì\s+)?mới\b")
_BARE = (r"\bdoi\b" + _GAP + r"\bxong\b|\blan\s+luot\b|"
         r"\bsau\s+khi\b" + _GAP + r"\b(?:hoan\s+thanh|hoan\s+tat|ket\s+thuc|xong)\b|\btheo\s+thu\s+tu\b|\btuan\s+tu\b|"
         r"\btung\s+buoc\s+mot\b|\bxong\s*,?\s*(?:roi\s+|thi\s+)?moi\b")
_NOT = re.compile(r"\b(?:không|khong|đừng|khỏi|not|no\s+need|don't|never)\b(?:\s+\w+){0,2}\s*$")
IN_ORDER = re.compile(f"{_ENGLISH}|{_MARKED}")
IN_ORDER_BARE = re.compile(f"{_ENGLISH}|{_BARE}")


def says_in_order(text):
    """Does the text say its parts must run one after another?

    Typing without marks is matched only when the whole text has none: without marks
    "đợi" (wait) and "đội" (team) look the same.
    """
    text = unicodedata.normalize("NFC", str(text or "")).lower()
    bare = text.isascii()
    pattern = IN_ORDER_BARE if bare else IN_ORDER
    return any(not _NOT.search(text[max(0, hit.start() - 40):hit.start()]) for hit in pattern.finditer(text))


def build_parts(assigns, find, in_order=False, taken=()):
    """Turn `assign` commands into steps that can always reach an end.

    find(who) -> agent key or None. Returns (parts, [(note key, slots)]).
    """
    parts, notes, by_number, by_name = [], [], {}, {}
    used = {str(name).casefold() for name in taken}
    for number, op in enumerate(assigns, 1):
        agent, brief = find(op.get("agent")), text_of(op.get("brief"), BRIEF_MAX)
        if not agent or not brief:
            notes.append(("plan_dropped_brief", {}) if agent else ("plan_dropped_agent", {"who": text_of(op.get("agent"), 60) or "?"}))
            continue
        said = " ".join(text_of(op.get("id"), PART_MAX).split())
        name, extra = said or f"part-{number}", 2
        while name.casefold() in used:
            tail = f"-{extra}"
            name, extra = (said or f"part-{number}")[: PART_MAX - len(tail)] + tail, extra + 1
        used.add(name.casefold())
        after = op.get("after")
        refs = after if isinstance(after, list) else [] if after in (None, "", False) else [after]
        waits = []
        for ref in refs:
            label = text_of(ref, PART_MAX)
            target = by_name.get(label.casefold()) or (by_number.get(int(label)) if label.isdecimal() else None)
            if not target:
                notes.append(("plan_dropped_after", {"part": name, "ref": label or "?"}))
            elif target not in waits:
                waits.append(target)
        if str(op.get("wait")).strip().lower() in ("true", "1", "yes") or says_in_order(brief):
            waits = [part["part"] for part in parts]
        elif in_order and parts and parts[-1]["part"] not in waits:
            waits.append(parts[-1]["part"])
        parts.append({"kind": "work", "agent": agent, "brief": brief, "part": name, "after": waits, "held": bool(waits)})
        by_number[number] = name
        if said:
            by_name.setdefault(said.casefold(), name)
    return parts, notes


def step_key(task_id, step):
    """The do-once key shared by every run of the same step. Customers' stores hold keys in this exact form."""
    parts = (str(step["kind"]), str(step["agent_key"]), str(step["brief"]), str(int(step["job_revision"])))
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8", "replace")).hexdigest()
    return f"team:{task_id}:{digest[:16]}"


PASSING = re.compile(
    r"overloaded|over(?:\s|-)?capacity|rate.?limit|too many requests|\b(?:429|500|502|503|504|520|521|522|524|529)\b|"
    r"internal server error|server error|service unavailable|temporarily unavailable|bad gateway|gateway time-?out|"
    r"connection (?:error|reset|refused|aborted|closed|timed out)|connect(?:ion)? time-?out|network (?:error|is unreachable)|"
    r"econn(?:reset|refused|aborted)|etimedout|enotfound|eai_again|getaddrinfo|name resolution|name or service not known|"
    r"fetch failed|socket hang ?up|remote end closed|stream (?:closed|disconnected)|can'?t assign requested address|"
    r"eaddrnotavail|nodename nor servname|read timed out|timed out while reading|try again|api_error|network connection lost|"
    r"temporary failure|\bepipe\b|broken pipe", re.IGNORECASE)
# Waiting cures none of these, however politely the provider says "try again": no money, bad key, signed out, wrong model.
LASTING = re.compile(
    r"insufficient[ _](?:quota|balance|credits?|funds)|exceeded your current quota(?!.*retry in)|credit balance|out of (?:credits?|funds)|"
    r"(?:not enough|more) credits|payment required|\b402\b|billing_(?:hard_limit|not_active|error)|hết tiền|"
    r"(?:invalid|incorrect|wrong|missing|expired|revoked|no)\b.{0,20}\bapi[ _-]?key|"
    r"api[ _-]?key\b.{0,30}\b(?:invalid|not valid|incorrect|wrong|expired|missing|not found|not set|required|revoked|disabled)|sai kh(?:oá|óa)|"
    r"\b401\b|authentication_error|unauthori[sz]ed|unauthenticated|not authenticated|(?:invalid|expired) (?:auth\w* |bearer |access |oauth )?(?:token|credentials)|"
    r"not (?:logged|signed) in|(?:log|sign|logging|signing) ?in (?:again|required|first|to continue)|(?:please|must|need to) (?:log|sign) ?in|"
    r"run /login|login required|chưa đăng nhập|đăng nhập lại|"
    r"\bmodels?\b.{0,80}(?:(?<!host )not found|not exist|n't exist|not supported|not a valid)|(?:unknown|invalid|unsupported|no such) model|"
    r"model_not_found|not_found_error|not a valid model|sai tên model", re.IGNORECASE | re.DOTALL)
FIRST_RETRY_S, LAST_RETRY_S = 60, 3600
QUOTA_GUESS_S, QUOTA_PAD_S, QUOTA_WAIT_MAX_S = 3600, 45, 86400


def retry_at(error, tries, max_tries, now):
    """When a failed step may run again by itself: (time, "limit" or "transient"), or None.

    error: {kind, text, touched, tools, limit}; tools is None when unknown,
    limit is None or {"until": time or None}.
    """
    if tries >= max_tries or error.get("kind") or not error.get("touched") or error.get("tools") != 0:
        return None
    limit = error.get("limit")
    if limit:
        until = limit.get("until")
        at = max(until, now) + QUOTA_PAD_S if until else now + QUOTA_GUESS_S * 2 ** tries
        return (at, "limit") if at - now <= QUOTA_WAIT_MAX_S else None
    text = str(error.get("text") or "").replace("\u2019", "'")
    if PASSING.search(text) and not LASTING.search(text):
        return now + min(LAST_RETRY_S, FIRST_RETRY_S * 4 ** tries), "transient"
    return None


INPUT_MAX, INPUT_HEAD, INPUT_TAIL = 4000, 1400, 2300


def shorten(text, head, tail, note):
    return text if len(text) <= head + tail + len(note) + 4 else f"{text[:head].rstrip()}\n{note}\n{text[-tail:].lstrip()}"


def result_for_next(message):
    """What a later step reads of an earlier result; a shortened one always says so."""
    text, report = message.get("content") or "", (message.get("meta") or {}).get("report")
    if len(text) <= INPUT_MAX:
        return text
    where = f"[Đã rút ngắn, bản đầy đủ ở tin #{message['id']}]"
    if report and (report.get("summary") or report.get("files")):
        files = "\nFile: " + ", ".join(report["files"]) if report.get("files") else ""
        return f"{report.get('summary') or ''}{files}\n{where}".strip()
    return shorten(text, INPUT_HEAD, INPUT_TAIL, where)


AMEND_MARK = re.compile(r"\n\n\[Sửa yêu cầu, bản \d+\] ")


def split_intent(intent):
    """(original request, [later changes])."""
    first, *changes = AMEND_MARK.split(intent or "")
    return first, changes


def dump(value):
    return json.dumps(value, ensure_ascii=False)
