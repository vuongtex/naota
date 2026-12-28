"""A webhook's settings: defaults, ranges, and what may be saved. No disk, no network."""
from webhook_json import is_number, whole

# name: (lowest, highest, default). Imposed: owners see these numbers on the page.
LIMITS = {
    "per_minute": (1, 6000, 300), "burst": (1, 1000, 100), "per_hour": (0, 100000, 0), "per_day": (0, 1000000, 0),
    "backlog": (1, 100000, 10000), "backlog_mb": (1, 1024, 256), "body_kb": (1, 2048, 256),
}
DEFAULT_BODY_KB = LIMITS["body_kb"][2]  # quoted in the customer guide
AI_PER_HOUR_DEFAULT = 30  # imposed, quoted in the customer guide
NUMBERS = {
    "ai_per_hour": (0, 1000, AI_PER_HOUR_DEFAULT), "ai_per_day": (0, 20000, 0), "retention_days": (1, 365, 30),
    "expire_after_h": (0, 720, 0),
}
RETRY = {"max_attempts": (1, 10, 4), "deadline_h": (1, 720, 24)}
DELAYS_S, JITTER = [60, 300, 1800], 0.2
LEVELS = ("suggest", "auto", "full")
NOTIFY = ("all", "errors_only", "daily_digest", "none")
TARGETS = ("workflow", "task", "tool")
DEFAULT_TOKEN_HEADER = "X-Naota-Token"
KEPT_HEADERS = (
    "content-type", "user-agent", "x-github-event", "x-github-delivery", "x-github-hook-id", "x-shopify-topic",
    "x-shopify-webhook-id", "x-shopify-event-id", "x-shopify-triggered-at", "x-shopify-shop-domain",
    "x-shopify-api-version", "x-webhook-event", "x-webhook-message-id", "x-webhook-attempt-id", "x-request-id",
    "idempotency-key",
)
BANNED_TOKEN_HEADERS = KEPT_HEADERS + ("authorization", "cookie", "content-length", "host", "x-forwarded-for")
DOTS = "••••"


class ConfigProblem(ValueError):
    """`key` names a sentence in webhook_words.ADMIN; `slots` fill it."""

    def __init__(self, key, status=400, **slots):
        super().__init__(key)
        self.key, self.status, self.slots = key, status, slots


def _number_or(value, low, high, default):
    number = whole(value)
    return number if number is not None and low <= number <= high else default


def limits_of(config):
    """Every limit, with defaults where the owner set nothing."""
    given = config.get("limits") if isinstance(config.get("limits"), dict) else {}
    return {name: _number_or(given.get(name), *row) for name, row in LIMITS.items()}


def number_of(config, name):
    return _number_or(config.get(name), *NUMBERS[name])


def retry_of(config):
    given = config.get("retry") if isinstance(config.get("retry"), dict) else {}
    out = {name: _number_or(given.get(name), *row) for name, row in RETRY.items()}
    delays = given.get("delays_s")
    good = isinstance(delays, list) and 1 <= len(delays) <= 6 and all(whole(d) and 1 <= d <= 86400 for d in delays)
    out["delays_s"] = [int(d) for d in delays] if good else list(DELAYS_S)
    jitter = given.get("jitter_ratio")
    out["jitter_ratio"] = float(jitter) if is_number(jitter) and 0 <= jitter <= 0.5 else JITTER
    return out


def level_of(config):
    return config.get("level") if config.get("level") in LEVELS else "full"


def lower_level(a, b):
    return LEVELS[min(LEVELS.index(a), LEVELS.index(b))]


def triage_of(config, legacy):
    return config["ai_triage"] if isinstance(config.get("ai_triage"), bool) else bool(legacy)


def notify_of(config):
    """Settings saved without a choice come from a version that told everything."""
    return config["notify"] if config.get("notify") in NOTIFY else "all"


def check_numbers(name, value, table):
    low, high = table[name][:2]
    number = whole(value)
    if number is None or not low <= number <= high:
        raise ConfigProblem("limit_range" if table is LIMITS else "value_range", name=name, low=low, high=high)
    return number


def check_limits(raw):
    if raw is None:
        return {}
    if not isinstance(raw, dict) or any(k not in LIMITS for k in raw):
        raise ConfigProblem("bad_limits")
    return {name: check_numbers(name, value, LIMITS) for name, value in raw.items()}


def check_retry(raw):
    if raw is None:
        return {}
    if not isinstance(raw, dict) or any(k not in ("delays_s", "jitter_ratio", "max_attempts", "deadline_h") for k in raw):
        raise ConfigProblem("bad_retry")
    out = {}
    for name, value in raw.items():
        if name in RETRY:
            out[name] = check_numbers(name, value, RETRY)
        elif name == "delays_s":
            if not isinstance(value, list) or not 1 <= len(value) <= 6 or any(
                    whole(v) is None or not 1 <= v <= 86400 for v in value):
                raise ConfigProblem("bad_delays")
            out[name] = [whole(v) for v in value]
        else:
            if not is_number(value) or not 0 <= value <= 0.5:
                raise ConfigProblem("bad_jitter")
            out[name] = float(value)
    return out


def zone_of(name):
    """A time zone by name, or None when unknown."""
    from zoneinfo import ZoneInfo
    try:
        return ZoneInfo(name) if name else None
    except Exception:  # bad names raise several kinds of errors, one per platform
        return None
