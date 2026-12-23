"""The frame of a goal: how the assistant's proposal is checked, revised, trimmed and read back.

Pure functions. The owner's words are the only source of authority here: a deadline or a target
counts as the owner's only when its quote is found in the owner's own message.
"""
import datetime as dt
import math
import unicodedata

from goal_text import clip, dumps, has_quote, norm

UNDERSTANDING, QUOTE, LINE, TARGET, REASON = 500, 300, 300, 200, 500
MAX_LINES, MAX_QUESTIONS, MAX_GUARDS = 20, 3, 5
MAX_PATH, MAX_PHRASES, MAX_PHRASE, MAX_CHARS = 260, 10, 200, 200_000
MACHINE, HUMAN = "artifact_contract", "human_confirmation"
HORIZONS = ("deadline", "review", "event", "maintain")
FIELDS = ("understanding", "criteria", "relevant_quote", "horizon", "stage", "mode", "assumptions",
          "constraints", "targets", "open_questions", "guards", "guard_seq")


class FrameError(ValueError):
    """The proposal cannot be used; the text says what to fix."""


# ---------------------------------------------------------------- small parts

def clean_path(raw):
    """A relative, unambiguous path inside the brain, or FrameError with the reason."""
    if not isinstance(raw, str) or not raw.strip():
        raise FrameError("path must be a non-empty relative path")
    path = unicodedata.normalize("NFC", raw.strip().replace("\\", "/"))
    if len(path) > MAX_PATH:
        raise FrameError("path is longer than %d characters" % MAX_PATH)
    if path.startswith("/") or any(ch in '<>:"|?*' or ord(ch) < 32 for ch in path):
        raise FrameError("path must be relative to the brain, without a drive or special characters")
    for part in path.split("/"):
        # Windows drops a trailing dot or space, so such a name would point at another file.
        if part in ("", ".", "..") or part != part.rstrip(". "):
            raise FrameError("path must not contain empty, '.' or '..' parts")
    return path


def clean_params(evaluator, raw, who):
    """Checked parameters. Anything unknown or out of range is an error: dropping it would
    silently change what the goal is judged on."""
    if raw is None or raw == "":
        raw = {}
    if not isinstance(raw, dict):
        raise FrameError("%s: params must be an object" % who)
    given = {k: v for k, v in raw.items() if v is not None}
    if evaluator == HUMAN:
        if given:
            raise FrameError("%s: human_confirmation takes no params" % who)
        return {}
    unknown = sorted(set(map(str, given)) - {"path", "min_chars", "must_contain"})
    if unknown:
        raise FrameError("%s: unknown params %s" % (who, ", ".join(unknown)))
    out = {}
    if "path" in given:
        try:
            out["path"] = clean_path(given["path"])
        except FrameError as error:
            raise FrameError("%s: %s" % (who, error)) from None
    if "min_chars" in given:
        count = given["min_chars"]
        if isinstance(count, float) and count.is_integer():
            count = int(count)
        if type(count) is not int or not 0 <= count <= MAX_CHARS:
            raise FrameError("%s: min_chars must be a whole number from 0 to %d" % (who, MAX_CHARS))
        out["min_chars"] = count
    if "must_contain" in given:
        phrases = given["must_contain"]
        phrases = [phrases] if isinstance(phrases, str) else phrases
        if not isinstance(phrases, list) or len(phrases) > MAX_PHRASES:
            raise FrameError("%s: must_contain is a list of up to %d phrases" % (who, MAX_PHRASES))
        for phrase in phrases:
            if not isinstance(phrase, str) or not norm(phrase) or len(phrase.strip()) > MAX_PHRASE:
                raise FrameError("%s: every must_contain phrase needs 1 to %d characters"
                                 % (who, MAX_PHRASE))
        if phrases:
            out["must_contain"] = [phrase.strip() for phrase in phrases]
    return out


def _items(raw):
    if raw is None or raw == "":
        return []
    return raw if isinstance(raw, list) else [raw]


def _text_of(item, field="description"):
    value = item.get(field) if isinstance(item, dict) else None
    return value.strip() if isinstance(value, str) else ""


def clean_criteria(raw):
    """(criteria, notes). Broken entries are skipped and reported; none left is an error."""
    kept, notes, vague = [], [], False
    for index, item in enumerate(_items(raw), 1):
        who, text = "criterion %d" % index, _text_of(item)
        evaluator = item.get("evaluator") if isinstance(item, dict) else None
        if evaluator not in (MACHINE, HUMAN):
            notes.append("%s skipped: unknown evaluator" % who)
            continue
        params = clean_params(evaluator, item.get("params"), "%s (%s)" % (who, clip(text, 60)))
        if not text or (evaluator == MACHINE and not params):
            vague = True
            notes.append("%s skipped: it does not say what to check" % who)
            continue
        kept.append({"id": "c%d" % (len(kept) + 1), "description": clip(text, LINE),
                     "evaluator": evaluator, "params": params})
    if kept:
        return kept, notes
    if vague:
        raise FrameError("the criteria do not say what to check: give each one a description, and "
                         "artifact_contract at least one of path, min_chars, must_contain")
    raise FrameError("no checkable criterion: give at least one with evaluator artifact_contract "
                     "or human_confirmation")


def clean_guards(raw):
    out = []
    for index, item in enumerate(_items(raw), 1):
        text = _text_of(item)
        who = "guard %d (%s)" % (index, clip(text, 60))
        if not text:
            raise FrameError("guard %d needs a description" % index)
        evaluator = item.get("evaluator") or MACHINE
        if not isinstance(evaluator, str):
            raise FrameError("%s: evaluator must be text" % who)
        if evaluator == MACHINE:
            params = clean_params(evaluator, item.get("params"), who)
            if "path" not in params:
                raise FrameError("%s: a guard that reads a file needs params.path" % who)
        else:
            # Kept as given: a later version may read it. Until then it is judged "unknown".
            params = item.get("params") or {}
            if not isinstance(params, dict):
                raise FrameError("%s: params must be an object" % who)
        out.append({"description": clip(text, LINE), "evaluator": evaluator, "params": params})
    return out


def _unique(texts):
    seen, out = set(), []
    for text in texts:
        if norm(text) not in seen:
            seen.add(norm(text))
            out.append(text)
    return out


def clean_lines(raw, limit=LINE):
    """Short texts without repeats, in order."""
    return _unique([text for text in (clip(item, limit) for item in _items(raw)
                                      if isinstance(item, str)) if text])


def merge_lines(*lists):
    return _unique([text for lines in lists for text in lines])


def parse_time(raw, tz):
    """Epoch seconds. A time without an offset is the owner's local time; a bare date is the
    end of that day, which is what a person means by "by March 31"."""
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if math.isfinite(raw) else None
    text = str(raw).strip()
    if len(text) > 8 and text.replace(".", "", 1).isdecimal():
        return float(text)            # epoch seconds stored as text by an earlier version
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"   # Python 3.10 does not read the letter
    try:
        moment = dt.datetime.fromisoformat(text)
        if len(text) == 10:
            moment = moment.replace(hour=23, minute=59, second=59)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=tz)
        return moment.timestamp()
    except (ValueError, OverflowError):
        return None


def clean_horizon(raw, message, ref, tz):
    """(horizon, note). A deadline without the owner's words becomes an internal review point."""
    if not isinstance(raw, dict) or raw.get("kind") not in HORIZONS:
        raise FrameError("horizon.kind is required: deadline, review, event or maintain")
    kind, note = raw["kind"], ""
    out = {"kind": kind, "from_user": False, "quote": "", "reason": clip(raw.get("reason"), LINE)}
    quote = raw.get("quote") if isinstance(raw.get("quote"), str) else ""
    quoted = raw.get("from_user") is not False and has_quote(message, quote)
    if kind in ("deadline", "review"):
        at = parse_time(raw.get("at_iso"), tz)
        if at is None:
            raise FrameError("horizon.at_iso is required for %s, as an ISO date and time" % kind)
        out["at"] = at
        if kind == "deadline" and quoted:
            out.update(from_user=True, quote=clip(quote, QUOTE, ""), source=ref)
        elif kind == "deadline":
            out["kind"] = "review"
            note = "the deadline is not in the owner's words, so it is only an internal review point"
    elif kind == "event":
        out["event"] = clip(raw.get("event"), LINE)
        if not out["event"]:
            raise FrameError("horizon.event must describe the event to wait for")
    return out, note


def split_targets(raw, message, ref, old=()):
    """(new targets, texts that become assumptions). `old` targets keep their first source and
    cannot lend their quote to a different target."""
    known = {norm(t["text"]) for t in old}
    lent = {norm(t["quote"]) for t in old if t["quote"]}
    targets, loose = [], []
    for item in _items(raw):
        text = clip(item if isinstance(item, str) else _text_of(item, "text"), TARGET)
        quote = _text_of(item, "quote")
        if not text or norm(text) in known:
            continue
        known.add(norm(text))
        if has_quote(message, quote) and norm(quote) not in lent:
            targets.append({"text": text, "quote": clip(quote, TARGET, ""), "source": ref})
        else:
            loose.append(text)
    return targets, loose


def _choice(args, name, allowed):
    value = args.get(name)
    if value in (None, ""):
        return ""
    if value not in allowed:
        raise FrameError("%s must be one of: %s" % (name, ", ".join(allowed)))
    return value


def small_step_note(pick):
    return pick("Đang bắt đầu bằng một bước nhỏ, sửa được, vì chủ còn phân vân.",
                "Starting with one small step that can be changed, because the owner is unsure.")


# ---------------------------------------------------------------- create

def build(args, message, ref, tz, pick, stated=()):
    """(frame, notes) for a new goal. `stated` are constraints the host itself found."""
    quote = args.get("relevant_quote")
    if not isinstance(quote, str) or not has_quote(message, quote):
        raise FrameError("relevant_quote must be copied word for word from the owner's message; "
                         "if the owner did not ask for this, answer normally instead")
    criteria, notes = clean_criteria(args.get("criteria"))
    horizon, note = clean_horizon(args.get("horizon"), message, ref, tz)
    if note:
        notes.append(note)
    understanding = clip(args.get("understanding"), UNDERSTANDING)
    unsure = args.get("user_unsure") is True
    stage = _choice(args, "stage", ("discovery", "delivery"))
    if unsure or not understanding:
        stage = "discovery"
    mode = _choice(args, "mode", ("achieve", "maintain")) or "achieve"
    targets, loose = split_targets(args.get("targets"), message, ref)
    if loose:
        notes.append("not in the owner's words, kept as assumptions: %s" % "; ".join(loose))
    constraints = merge_lines(clean_lines(list(stated)), clean_lines(args.get("constraints")))
    if len(constraints) > MAX_LINES:
        raise FrameError("at most %d constraints: join the ones that belong together" % MAX_LINES)
    guards = clean_guards(args.get("guards"))
    if len(guards) > MAX_GUARDS:
        raise FrameError("at most %d guards" % MAX_GUARDS)
    assumptions = merge_lines([small_step_note(pick)] if unsure else [], loose,
                              clean_lines(args.get("assumptions")))
    frame = {
        "understanding": understanding, "criteria": criteria,
        "relevant_quote": clip(quote, QUOTE, ""), "horizon": horizon,
        "stage": stage or "delivery",
        "mode": "maintain" if horizon["kind"] == "maintain" else mode,
        "assumptions": assumptions[:MAX_LINES], "constraints": constraints, "targets": targets,
        "open_questions": [] if unsure else clean_lines(args.get("open_questions"))[:MAX_QUESTIONS],
        "guards": [dict(guard, id="gd%d" % n) for n, guard in enumerate(guards, 1)],
        "guard_seq": len(guards),
    }
    return frame, notes


# ---------------------------------------------------------------- update

def _guard_key(guard):
    return norm(guard["description"]), guard["evaluator"], dumps(sorted(guard["params"].items()))


def _same_horizon(was, new):
    """Sent back as the tool shows it: times to the minute, and without the reason."""
    at, seen = was.get("at"), new.get("at")
    return (new["kind"] == was.get("kind") and (new["reason"] or was.get("reason") or "") ==
            (was.get("reason") or "") and new.get("event") == was.get("event")
            and (seen == at or at is not None and seen == at - at % 60))


def _revise_horizon(old, new, args, message, ref, tz, refused, notes):
    """True when the owner's deadline blocked the change; stage and mode then stay as well."""
    if not args.get("horizon"):
        return False
    horizon, note = clean_horizon(args["horizon"], message, ref, tz)
    was = old["horizon"]
    if was.get("kind") == "deadline":
        at = was.get("at")
        if horizon.get("at") is not None and at is not None and horizon["at"] in (at, at - at % 60):
            return False                      # restated: the first quote and its message stay
        if horizon["kind"] != "deadline" or horizon["at"] > was.get("at", math.inf):
            return True
    if horizon["kind"] == "deadline" or not _same_horizon(was, horizon):
        new["horizon"] = horizon
    if note:
        notes.append(note)
    return False


def revise(old, args, message, ref, tz, pick, standing=()):
    """(frame, refused, notes). What the owner already fixed can only grow here; the parts that
    could not be applied are listed so the assistant can say so. `standing`: every constraint the
    owner has given so far."""
    new, refused, notes = dict(old), [], []
    on_card = "only the owner removes it, with the Drop button on the goal card"
    quote = args.get("relevant_quote")
    if isinstance(quote, str) and quote.strip() and norm(quote) != norm(old["relevant_quote"]):
        if not has_quote(message, quote):
            raise FrameError("relevant_quote must be copied word for word from the owner's message")
        new["relevant_quote"] = clip(quote, QUOTE, "")
    stage = _choice(args, "stage", ("discovery", "delivery"))
    mode = _choice(args, "mode", ("achieve", "maintain"))
    unsure = args.get("user_unsure") is True

    if clip(args.get("understanding"), UNDERSTANDING):
        new["understanding"] = clip(args["understanding"], UNDERSTANDING)
        if not old["understanding"]:
            new["stage"] = "delivery"
    if _items(args.get("criteria")):
        new["criteria"], dropped = clean_criteria(args["criteria"])
        notes += dropped
    if _revise_horizon(old, new, args, message, ref, tz, refused, notes):
        refused.append("horizon (with stage and mode): the owner's deadline stays; " + on_card)
    else:
        new["stage"] = ("discovery" if unsure else stage) or new["stage"]
        new["mode"] = "maintain" if new["horizon"].get("kind") == "maintain" else mode or new["mode"]

    if args.get("remove_targets"):
        refused.append("remove_targets: a target cannot be removed this way; " + on_card)
    for name in ("targets", "constraints", "guards"):
        if args.get(name) == [] and old[name]:
            refused.append("%s: an empty list removes nothing; %s" % (name, on_card))
    added, loose = split_targets(args.get("targets"), message, ref, old["targets"])
    new["targets"] = old["targets"] + added
    if loose:
        notes.append("not in the owner's words of this message, kept as assumptions: %s"
                     % "; ".join(loose))
    if args.get("assumptions") is not None:
        new["assumptions"] = clean_lines(args["assumptions"])
    held = set(map(norm, new["assumptions"]))         # a line already there keeps its place
    fresh = [line for line in ([small_step_note(pick)] if unsure else []) + loose
             if norm(line) not in held]
    new["assumptions"] = merge_lines(fresh, new["assumptions"])
    if fresh:
        new["assumptions"] = new["assumptions"][:MAX_LINES]
    if args.get("open_questions") is not None or unsure:
        asked = [] if unsure else args["open_questions"]
        new["open_questions"] = clean_lines(asked)[:MAX_QUESTIONS]
    if not new["understanding"]:
        new["stage"] = "discovery"

    # Earlier data may already hold more than the limit; nothing of the owner's is ever cut.
    held = merge_lines(old["constraints"], standing)
    wanted = merge_lines(held, clean_lines(args.get("constraints")))
    room = max(MAX_LINES, len(held))
    if wanted[room:]:
        refused.append("constraints beyond %d: %s" % (MAX_LINES, "; ".join(wanted[room:])))
    new["constraints"] = wanted[:room]

    guards, seen = list(old["guards"]), {_guard_key(guard) for guard in old["guards"]}
    for guard in clean_guards(args.get("guards")):
        if _guard_key(guard) in seen:
            continue
        if len(guards) >= MAX_GUARDS:
            refused.append("guard beyond %d: %s" % (MAX_GUARDS, guard["description"]))
            continue
        seen.add(_guard_key(guard))
        new["guard_seq"] += 1
        guards.append(dict(guard, id="gd%d" % new["guard_seq"]))
    new["guards"] = guards
    return new, refused, notes


def difference(old, new):
    """What changed, {} for nothing. Every update quotes the owner's newest message, so a new
    quote alone is not a change: a revision for it would cost a model call."""
    diff = {name: {"from": old.get(name), "to": new.get(name)}
            for name in FIELDS if old.get(name) != new.get(name)}
    return {} if set(diff) == {"relevant_quote"} else diff


def relation(old, new):
    """`replace` when the owner's earlier deadline or a target is no longer intact."""
    if old["horizon"].get("kind") == "deadline" and new["horizon"] != old["horizon"]:
        return "replace"
    return "amend" if all(t in new["targets"] for t in old["targets"]) else "replace"


# ---------------------------------------------------------------- the owner's own changes

def drop(frame, constraints, field, key):
    """(frame, constraints, text of what was dropped) after the owner removed one directive."""
    new, kept = dict(frame), list(constraints)
    if field == "deadline":
        old = frame["horizon"]
        if old.get("kind") != "deadline":
            raise FrameError("no_directive")
        new["horizon"] = {"kind": "review", "from_user": False, "quote": "", "reason": ""}
        if old.get("at") is not None:
            new["horizon"]["at"] = old["at"]
        return new, kept, old.get("quote") or ""
    if field == "target":
        new["targets"] = [t for t in frame["targets"] if t["text"] != key]
        if len(new["targets"]) == len(frame["targets"]):
            raise FrameError("no_directive")
    elif field == "constraint":
        if key not in frame["constraints"] and key not in kept:
            raise FrameError("no_directive")
        new["constraints"] = [c for c in frame["constraints"] if norm(c) != norm(key)]
        kept = [c for c in kept if norm(c) != norm(key)]
    elif field == "guard":
        hits = [g for g in frame["guards"] if g["id"] == key]
        if len(hits) != 1:
            raise FrameError("ambiguous_directive" if hits else "no_directive")
        new["guards"] = [g for g in frame["guards"] if g["id"] != key]
        return new, kept, hits[0]["description"]
    else:
        raise FrameError("bad_field")
    return new, kept, key


# ---------------------------------------------------------------- reading stored frames

def read(raw, tz=dt.timezone.utc):
    """A stored frame of any age, with every field present. Missing parts read as empty."""
    src = raw if isinstance(raw, dict) else {}

    def text(name):
        return src[name] if isinstance(src.get(name), str) else ""

    def lines(name):
        return [item for item in _items(src.get(name)) if isinstance(item, str) and item.strip()]

    def checks(name, prefix):
        found = [item for item in _items(src.get(name)) if isinstance(item, dict)]
        return [{"id": str(item.get("id") or "%s%d" % (prefix, n)),
                 "description": str(item.get("description") or ""),
                 "evaluator": str(item.get("evaluator") or ""),
                 "params": item["params"] if isinstance(item.get("params"), dict) else {}}
                for n, item in enumerate(found, 1)]

    horizon = dict(src["horizon"]) if isinstance(src.get("horizon"), dict) else {}
    at = parse_time(horizon.pop("at", None) or horizon.pop("at_iso", None), tz)
    horizon.pop("at_iso", None)
    if at is not None:
        horizon["at"] = at
    targets = []
    for item in _items(src.get("targets")):
        item = {"text": item} if isinstance(item, str) else item
        if _text_of(item, "text"):
            targets.append({"text": item["text"], "quote": str(item.get("quote") or ""),
                            "source": str(item.get("source") or "")})
    guards = checks("guards", "gd")
    numbers = [int(g["id"][2:]) for g in guards if g["id"][:2] == "gd" and g["id"][2:].isdecimal()]
    seq = src.get("guard_seq")
    return {
        "understanding": text("understanding"), "criteria": checks("criteria", "c"),
        "relevant_quote": text("relevant_quote"), "horizon": horizon,
        "stage": text("stage") or ("delivery" if text("understanding") else "discovery"),
        "mode": text("mode") or ("maintain" if horizon.get("kind") == "maintain" else "achieve"),
        "assumptions": lines("assumptions"), "constraints": lines("constraints"),
        "targets": targets, "open_questions": lines("open_questions"), "guards": guards,
        "guard_seq": max([seq if type(seq) is int else 0] + numbers),
    }


def main_path(frame):
    """The file this goal delivers into, or '' when the product is the output of a turn."""
    for item in frame["criteria"]:
        path = item["params"].get("path")
        if item["evaluator"] == MACHINE and isinstance(path, str) and path:
            return path
    return ""
