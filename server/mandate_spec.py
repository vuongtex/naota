"""What an owner may write in a team mandate: limits, defaults, and refusals that name the field."""
import re

from said_error import SaidError

OUTCOME_MAX = SCOPE_MAX = 1000
METRICS_MAX, METRIC_MAX = 12, 300
SOURCES_MAX, SOURCE_MAX = 20, 400
OBSERVE_PER_DAY, JOBS_PER_DAY, PER_DAY_MAX = 48, 3, 1000
CADENCE_DEFAULT, CADENCE_MIN, CADENCE_MAX = 60, 5, 7 * 24 * 60
LEVELS = ("act", "approve", "propose")  # freest first: the first one naming a kind wins
KIND_OF = {"folder": "file_changed", "kanban": "job_failed",
           "mcp": "connection_down", "test": "test_failing"}
EDIT_STATUSES = ("off", "active", "paused")
STATUSES = EDIT_STATUSES + ("revoked",)
FIELDS = ("outcome", "metrics", "sources", "scope", "budget", "cadence_min", "autonomy", "stop")


def bad(vi, en):
    return SaidError(f"Mục tiêu chưa hợp lệ: {vi}", f"The mandate is not valid: {en}", status=400)


def split_source(source):
    """'folder:a/b' -> ('folder', 'a/b'). The board has no address, so its name stands in for one."""
    kind, colon, ref = source.partition(":")
    kind = kind.strip()
    return kind, "kanban" if kind == "kanban" and not colon else ref.strip()


def path_parts(ref):
    return [p for p in re.split(r"[\\/]+", ref) if p not in ("", ".")]


def clean_mandate(body):
    """The mandate fields of a request body, checked and complete. Raises SaidError."""
    if not isinstance(body, dict):
        raise bad("nội dung không đúng dạng", "the body must be an object")
    outcome = _text(body, "outcome", OUTCOME_MAX)
    if not outcome:
        raise bad("thiếu mục tiêu (outcome)", "the outcome is missing")
    budget = _group(body, "budget")
    autonomy = _group(body, "autonomy")
    ceiling = _number(_group(body, "stop"), "max_open_jobs", None, 0, None, "giới hạn việc mở phải là số",
                      "the limit of open jobs must be a number")
    cadence = _cadence(body, None, None) and _cadence(body, CADENCE_MIN, CADENCE_MAX)
    return {
        "outcome": outcome,
        "metrics": _metrics(body.get("metrics")),
        "sources": _sources(body.get("sources")),
        "scope": _text(body, "scope", SCOPE_MAX),
        "budget": {name: _number(budget, name, default, 0, PER_DAY_MAX, f"ngân sách {name} phải là số",
                                 f"the budget {name} must be a number")
                   for name, default in (("observe_per_day", OBSERVE_PER_DAY), ("jobs_per_day", JOBS_PER_DAY))},
        "cadence_min": cadence or CADENCE_DEFAULT,
        "autonomy": _autonomy(autonomy),
        "stop": {} if ceiling is None else {"max_open_jobs": ceiling},
    }


def clean_edit_status(value):
    if value in (None, ""):
        return None
    if value not in EDIT_STATUSES:
        raise bad("sửa mục tiêu chỉ đặt được trạng thái tắt, bật hay tạm dừng; thu hồi dùng nút Thu hồi",
                  "an edit can only set the status to off, on or paused; to revoke, use the Revoke button")
    return value


def level_for(autonomy, kind):
    return next((lv for lv in LEVELS if kind in (autonomy.get(lv) or [])), "")


def _text(body, field, limit):
    value = body.get(field)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise bad(f"{field} phải là chữ", f"{field} must be text")
    return _fits(value.strip(), field, limit)


def _fits(value, where, limit):
    if len(value) > limit:
        raise bad(f"{where} dài {len(value)} ký tự, tối đa {limit}",
                  f"{where} is {len(value)} characters long, the limit is {limit}")
    return value


def _group(body, field):
    value = body.get(field)
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise bad(f"{field} không đúng dạng", f"{field} must be an object")
    return value


def _lines(value, field, most):
    if value in (None, ""):
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise bad(f"{field} phải là danh sách các dòng chữ", f"{field} must be a list of text lines")
    lines = [v.strip() for v in value if v.strip()]
    if len(lines) > most:
        raise bad(f"{field} có {len(lines)} dòng, tối đa {most}",
                  f"{field} has {len(lines)} lines, the limit is {most}")
    return lines


def _metrics(value):
    return [_fits(line, f"metrics[{i}]", METRIC_MAX)
            for i, line in enumerate(_lines(value, "metrics", METRICS_MAX), 1)]


def _sources(value):
    lines, seen = [], set()
    for i, line in enumerate(_lines(value, "sources", len(value) if isinstance(value, list) else 0), 1):
        _check_source(_fits(line, f"sources[{i}]", SOURCE_MAX))
        kind, ref = split_source(line)
        same = (kind, "/".join(path_parts(ref)) if kind == "folder" else ref)
        if same not in seen:
            seen.add(same)
            lines.append(kind if kind == "kanban" else f"{kind}:{ref}")
    if not lines:
        raise bad("cần ít nhất một nguồn được giao", "at least one source is needed")
    return _lines(lines, "sources", SOURCES_MAX)


def _check_source(source):
    kind, ref = split_source(source)
    outside = kind == "folder" and (re.match(r"[\\/~]|[A-Za-z]:", ref) or ".." in path_parts(ref) or "\0" in ref)
    if kind not in KIND_OF or not ref or outside or (kind == "kanban" and ":" in source):
        raise bad(f"nguồn không hợp lệ: {source}", f"invalid source: {source}")


def _cadence(body, low, high):
    return _number(body, "cadence_min", 0, low, high, "chu kỳ quan sát phải là số phút",
                   "the time between looks must be a number of minutes")


def _number(group, field, default, low, high, vi, en):
    """A whole number pulled into its range; (vi, en) is what to say when it is no number at all."""
    value = group.get(field)
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        if isinstance(value, bool):
            raise ValueError
        number = float(value)
        if high is not None:
            number = min(number, high)
        if low is not None:
            number = max(number, low)
        return int(number)  # refuses nan and infinity
    except (TypeError, ValueError, OverflowError):
        raise bad(vi, en) from None


def _autonomy(group):
    known, taken, clean = set(KIND_OF.values()), set(), {}
    for level in LEVELS:
        value = group.get(level)
        kinds = [value] if isinstance(value, str) else value if isinstance(value, (list, tuple)) else []
        clean[level] = [k for k in dict.fromkeys(k for k in kinds if isinstance(k, str))
                        if k in known and k not in taken]
        taken.update(clean[level])
    return clean
