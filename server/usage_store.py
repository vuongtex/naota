"""Token and cost ledger measured by Naota itself, across every provider.

Every reply Naota handles (Claude Code CLI, Codex, OpenRouter, OpenAI, Anthropic) carries its input and
output token counts, so this ledger is uniform no matter whether a provider exposes its quota. It is not
the account quota of a subscription plan, which most providers do not offer through an API.

Stored in STATE_DIR/usage.json:
    {"days":  {"YYYY-MM-DD": {"<provider>|<model>": {in, out, turns, cost}}},
     "total": {"<provider>|<model>": {in, out, turns, cost}}}
- one bucket per day (the last 30 days are kept) plus a running lifetime total;
- cost is the provider's own figure when it sends one (Claude Code CLI total_cost_usd). Otherwise a
  per-token API provider (usage_parsers.PER_TOKEN_PROVIDERS) is priced from usage_pricing.json, and a
  model missing from that table is logged with cost null in usage-events.jsonl (unknown, not free).
  Plan-based engines stay at 0."""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
import time
import uuid
from collections import OrderedDict
from contextlib import suppress
from datetime import datetime, timedelta, timezone

import localefmt  # configured time zone instead of a hard-coded UTC+7
import quota_scheduler  # shared TPM ledger; it does not import this module back
import usage_parsers  # price table helpers (pure: no config, no DB)
from config import STATE_DIR

_PATH = STATE_DIR / 'usage.json'
# Append-only event log read by the token dashboard.
_EVENTS_PATH = STATE_DIR / 'usage-events.jsonl'
# One lock for every read-modify-write of usage.json and for the in-memory error counters.
_LEDGER_LOCK = threading.Lock()
_DAYS_KEPT = 30
# {run key: number of usage events that could not be written}
_TELEMETRY_ERRORS: dict = {}

# Replay snapshots for TEAM observations live in this process only, not in usage.json (2026-11-13).
# A snapshot is what lets one observation arrive twice (some providers report a request's tokens more
# than once) and still be counted once. They used to be written to usage.json and kept for 30 days, and
# every record() re-read the file, filtered all snapshots and rewrote it. A busy Team adds a snapshot
# per model call (per tool round on API engines), so the file kept growing and every model call of any
# chat, team or background job stalled the event loop longer: 100 ms per call at 50,000 snapshots,
# 520 ms at 200,000. Open pages dropped their connection whenever a Team was working (a customer report).
# A team observation is keyed by the `execution_id` of its run, a random id created when the member's
# turn begins (main._team_engine_for). It can only recur inside that run of this process: a restart
# ends the run and a retry gets a new id. Holding these in memory, evicting the oldest first, therefore
# loses nothing. Other executions (improvement work, whose ids survive restarts) stay in the file.
_TEAM_SNAPSHOTS_MAX = 20_000
_TEAM_SNAPSHOTS: 'OrderedDict[tuple, dict]' = OrderedDict()
# Prefixes of the snapshot keys that belong in usage.json; a bare hash is a team leftover from before.
_EXECUTION_PREFIX = 'execution:'
_IMPROVEMENT_PREFIX = 'improvement:'
_FILE_SNAPSHOT_PREFIXES = (_IMPROVEMENT_PREFIX, _EXECUTION_PREFIX)
_CLI_EXPERIMENT_PROVIDERS = frozenset({'anthropic-cli', 'cli', 'claude'})


def _zero_row() -> dict:
    """A fresh ledger row: in, out, turns, cost (this key order is what usage.json shows)."""
    return dict(zip(('in', 'out', 'turns', 'cost'), (0, 0, 0, 0.0)))


# Lost usage events, counted per run so a report can say how complete its numbers are


def _error_key(execution):
    """Counter key for a run's metadata, or None when the run is not one we track."""
    import turn_context

    meta = execution or (turn_context.current() or {}).get('execution') or {}
    if 'operation_id' in meta:
        checked = turn_context.execution_metadata(meta)
        if checked is None:
            return None
        return ('improvement_operation',) + tuple(
            checked[part] for part in ('experiment_id', 'operation_id', 'execution_id')
        )
    if meta.get('team_id'):
        run_id = meta.get('execution_id') or meta.get('turn_id')
        return (meta['team_id'], meta.get('task_id'), run_id)
    trial = meta.get('trial_id') if meta.get('experiment_id') else None
    if trial:
        return ('improvement', meta['experiment_id'], trial, meta.get('execution_id'))
    return None


def note_telemetry_error(execution=None) -> None:
    """Count a lost usage event in memory, so coverage stays honest even when the log is unwritable."""
    with suppress(Exception):
        key = _error_key(execution)
        if key is not None:
            with _LEDGER_LOCK:
                _TELEMETRY_ERRORS[key] = _TELEMETRY_ERRORS.get(key, 0) + 1


def _sum_errors(width: int, fixed: tuple, optional: tuple) -> int:
    """Total of the counters whose key has `width` parts, starts with `fixed`, and then agrees with
    every part of `optional` that is not None (None there means any value)."""

    def matches(key):
        if len(key) != width or not all(a == b for a, b in zip(key, fixed)):
            return False
        rest = key[len(fixed) :]
        return all(want is None or have == want for have, want in zip(rest, optional))

    with _LEDGER_LOCK:
        return sum(count for key, count in _TELEMETRY_ERRORS.items() if matches(key))


def telemetry_errors(team_id, task_id=None, execution_id=None) -> int:
    return _sum_errors(3, (team_id,), (task_id, execution_id))


def improvement_telemetry_errors(experiment_id, trial_id=None, execution_id=None) -> int:
    return _sum_errors(4, ('improvement', experiment_id), (trial_id, execution_id))


def operation_telemetry_errors(experiment_id, operation_id, execution_id=None) -> int:
    return _sum_errors(4, ('improvement_operation', experiment_id, operation_id), (execution_id,))


def _today() -> str:
    return localefmt.now().strftime('%Y-%m-%d')


def _cutoff_day(count: int) -> str:
    then = localefmt.now() - timedelta(days=count)
    return then.strftime('%Y-%m-%d')


# Price table

_PRICE_CACHE = {'mtime': None, 'prices': {}}


def _price_table() -> dict:
    """The price table, reloaded only when usage_pricing.json changes (record() runs every turn)."""
    mtime = None
    with suppress(OSError):
        mtime = os.path.getmtime(usage_parsers._PRICING_PATH)
    if mtime != _PRICE_CACHE['mtime'] or not _PRICE_CACHE['prices']:
        _PRICE_CACHE['prices'] = usage_parsers.load_prices()
        _PRICE_CACHE['mtime'] = mtime
    return _PRICE_CACHE['prices']


def _turn_cost(provider: str, model: str, tin: int, tout: int, cost: float):
    """Cost of one turn.

    The provider's figure wins when there is one. A per-token API provider is priced from the table
    (None when the model is not listed); anything else is a plan turn at 0.0. Before this, every API
    turn was saved at 0.0 because no engine reports a bill, which made DeepSeek background work look
    free in both usage-events.jsonl and usage.json."""
    per_token = str(provider or '').lower() in usage_parsers.PER_TOKEN_PROVIDERS
    if cost <= 0 and per_token:
        priced = None
        with suppress(Exception):
            priced = usage_parsers.cost_or_none(model, tin, tout, _price_table())
        return priced
    return cost if cost > 0 else 0.0


# Writing to disk


def _append_event(provider: str, model: str, tin: int, tout: int, cost, **metadata) -> None:
    """Add one line to usage-events.jsonl for the token dashboard's indexer.

    Best effort: a failure is counted, never raised into the chat. API engines (OpenRouter, OpenAI,
    Anthropic) have no raw logs, so this is their only source; Claude and Codex are indexed from their
    own logs and the indexer skips their lines here to avoid counting twice."""
    try:
        entry = {
            'ts': int(datetime.now(timezone.utc).timestamp()),
            'day': _today(),
            'provider': provider or '?',
            'model': model or '?',
            'in': int(tin or 0),
            'out': int(tout or 0),
            # null means a per-token API model that usage_pricing.json does not list
            'cost': round(float(cost), 8) if cost is not None else None,
        }
        entry.update(metadata)
        text = json.dumps(entry, ensure_ascii=False) + '\n'
        with open(_EVENTS_PATH, 'a', encoding='utf-8') as journal:
            journal.write(text)
    except Exception:
        note_telemetry_error(metadata.get('execution'))


def _strip_team_leftovers(ledger: dict) -> int:
    """Remove the team snapshots that versions before 2026-11-13 kept in usage.json; return how many.

    The runs that wrote them ended with their process, so none can come back (see _TEAM_SNAPSHOTS).
    The next save writes the file without them."""
    snapshots = ledger.get('event_snapshots')
    if not (isinstance(snapshots, dict) and snapshots):
        return 0
    survivors = {}
    for key, value in snapshots.items():
        if isinstance(key, str) and key.startswith(_FILE_SNAPSHOT_PREFIXES):
            survivors[key] = value
    dropped = len(snapshots) - len(survivors)
    if dropped:
        ledger['event_snapshots'] = survivors
    return dropped


def _read_ledger():
    """Parsed usage.json, or None when it is missing or unreadable."""
    parsed = None
    with suppress(Exception):
        if _PATH.exists():
            parsed = json.loads(_PATH.read_text(encoding='utf-8'))
    return parsed


def _load() -> dict:
    """usage.json ready to update: both buckets present and old team snapshots gone."""
    stored = _read_ledger()
    if isinstance(stored, dict):
        with suppress(Exception):
            stored.setdefault('days', {})
            stored.setdefault('total', {})
            _strip_team_leftovers(stored)
            return stored
    return {'days': {}, 'total': {}}


def compact() -> int:
    """Rewrite usage.json without the team snapshots an older version left there; return how many.

    The server runs this once at startup on a worker thread, so a file that grew to many megabytes is
    small again before the first chat turn reads it. Otherwise the first record() does the same work."""
    with _LEDGER_LOCK:
        stored = _read_ledger()
        dropped = _strip_team_leftovers(stored) if isinstance(stored, dict) else 0
        if dropped:
            stored.setdefault('days', {})
            stored.setdefault('total', {})
            _write_ledger(stored)
        return dropped


def _write_ledger(ledger: dict) -> None:
    """Replace usage.json through a temporary file; a failed write keeps the old file."""
    with suppress(Exception):
        tmp_path = _PATH.with_suffix('.json.tmp')
        tmp_path.write_text(json.dumps(ledger, ensure_ascii=False), encoding='utf-8')
        tmp_path.replace(_PATH)


def _drop_old_days(ledger: dict) -> None:
    days = ledger['days']
    for stale in sorted(days)[:-_DAYS_KEPT]:
        days.pop(stale, None)


def _live_snapshots(snapshots: dict) -> dict:
    """Improvement snapshots stay forever; any other only while its day is still kept."""
    oldest = _cutoff_day(_DAYS_KEPT)
    kept = {}
    for key, value in snapshots.items():
        if key.startswith(_IMPROVEMENT_PREFIX) or value['day'] >= oldest:
            kept[key] = value
    return kept


# Improvement runs on Claude Code: rebuilt from request observations


def _observation_slot(event: dict) -> str:
    if event['event_kind'] == 'cli_fallback':
        return 'summary'
    request = event.get('request_id')
    return 'request:' + request if request else usage_parsers.observation_key(event)


def _projection_totals(result: dict, events: list) -> dict:
    money = result['money']
    spent = 0
    for part in ('reported_usd', 'estimated_usd', 'subscription_equivalent_usd'):
        spent = spent + (money.get(part) or 0)
    turns = result['requests']
    if turns is None:
        turns = int(any(item.get('tokens_known') for item in events))
    return {
        'in': result['tokens_in'] or 0,
        'out': result['tokens_out'] or 0,
        'cost': spent,
        'turns': turns,
    }


def _add_projection(ledger: dict, day: str, row_key: str, now: dict, before: dict) -> None:
    """Move the day bucket and the lifetime total from the old projection `before` to `now`."""
    for bucket in (ledger['days'].setdefault(day, {}), ledger['total']):
        row = bucket.setdefault(row_key, {'in': 0, 'out': 0, 'cost': 0.0, 'turns': 0})
        for name in now:
            row[name] += now[name] - before.get(name, 0)


def _project_improvement(provider, model, metadata):
    """Recompute the legacy and TPM projections of one attempt from its observations.

    Interrupted CLI runs work too: every new observation replaces the snapshot before it."""
    from usage_execution import _aggregate, _attempt_key, quota_points

    parts = [provider, model, *_attempt_key(metadata)]
    digest = hashlib.sha256(json.dumps(parts, separators=(',', ':')).encode()).hexdigest()
    attempt_key = _IMPROVEMENT_PREFIX + digest
    event = {'provider': provider, 'model': model, 'ts': time.time(), 'day': _today(), **metadata}
    slot = _observation_slot(event)
    with _LEDGER_LOCK:
        ledger = _load()
        snapshots = ledger.setdefault('event_snapshots', {})
        before = snapshots.get(attempt_key) or {}
        observations = before.get('observations') or {}
        first_seen = observations.get(slot)
        if first_seen:
            event['ts'], event['day'] = first_seen['ts'], first_seen['day']
        observations[slot] = event
        collected = list(observations.values())
        now = _projection_totals(_aggregate(collected), collected)
        day = before.get('day') or event['day']
        _add_projection(ledger, day, provider + '|' + model, now, before)
        snapshots[attempt_key] = {'day': day, **now, 'observations': observations}
        # The lifetime totals outlive the daily window, so this replay evidence has to as well:
        # without it a late correction from the provider would count as a new bill and a new TPM sample.
        ledger['event_snapshots'] = _live_snapshots(snapshots)
        _drop_old_days(ledger)
        _write_ledger(ledger)
        quota_scheduler.observe_snapshot(provider, model, attempt_key, quota_points(collected))


# Recording one turn


def _clean_reported(cost):
    """The provider's cost as a float, or None when absent, negative or not a finite number."""
    if cost is not None:
        figure = float(cost)
        if math.isfinite(figure) and figure >= 0:
            return figure
    return None


def _estimate(model, tin, tout, cache_read, cache_create):
    table = _price_table()
    flat = usage_parsers.cost_or_none(model, tin, tout, table)
    if flat is None or not (cache_read or cache_create):
        return flat
    hits, writes = cache_read or 0, cache_create or 0
    event = {
        'model': model,
        'input': max(0, tin - int(hits) - int(writes)),
        'output': tout,
        'cache_read': hits,
        'cache_create': writes,
    }
    return usage_parsers.estimate_cost(event, table)


def _billing_mode(provider, requested):
    if requested:
        return requested
    if provider in usage_parsers.PER_TOKEN_PROVIDERS:
        return 'api'
    return 'local' if provider == 'ollama-local' else 'subscription'


def _money(mode, reported, estimate, price_version) -> dict:
    if mode == 'local':
        amount, provenance = 0.0, 'local'
    else:
        amount = reported if reported is not None else estimate
        if mode != 'api':
            provenance = 'subscription_equivalent' if amount is not None else 'subscription'
        elif reported is not None:
            provenance = 'provider_reported'
        else:
            provenance = 'estimated' if amount is not None else 'unknown'
    # A figure taken from usage_pricing.json names the table version it came from.
    from_table = reported is None and provenance in ('estimated', 'subscription_equivalent')
    version = None
    if from_table:
        version = price_version or f'usage_pricing.json:{_PRICE_CACHE["mtime"]}'
    return {
        'currency': 'USD',
        'amount': amount,
        'provenance': provenance,
        'billing_mode': mode,
        'price_version': version,
    }


def _remember(ledger: dict, ex, metadata, provider, day, tin, tout, cost):
    """Store this observation's snapshot and return what it replaces as (day, in, out, cost), or
    None the first time. A team run keeps it in memory (_TEAM_SNAPSHOTS), any other in usage.json."""
    observation = usage_parsers.observation_key({'provider': provider, **metadata})
    team_run = bool(ex.get('team_id'))
    if team_run:
        key, store = (str(_PATH), observation), _TEAM_SNAPSHOTS
    else:
        key, store = _EXECUTION_PREFIX + observation, ledger.setdefault('event_snapshots', {})
    earlier = store.get(key)
    replaced = None
    if earlier:
        replaced = tuple(earlier[name] for name in ('day', 'in', 'out', 'cost'))
        day = replaced[0]
    store[key] = {'day': day, 'in': tin, 'out': tout, 'cost': cost}
    if team_run:
        store.move_to_end(key)
        while len(store) > _TEAM_SNAPSHOTS_MAX:
            store.popitem(last=False)
    else:
        ledger['event_snapshots'] = _live_snapshots(store)
    return replaced


def _record_one(ledger: dict, row_key: str, day: str, ex, metadata, provider, tin, tout, cost):
    """Apply one turn to the ledger and return the (input, output) token deltas it added."""
    delta = {'in': tin, 'out': tout, 'turns': 1, 'cost': cost}
    if ex:
        # A replaceable projection, not a second source of bills: the same observation arriving
        # again leaves the legacy Telegram totals as they were, the way the index treats it.
        replaced = _remember(ledger, ex, metadata, provider, day, tin, tout, cost)
        if replaced:
            day = replaced[0]
            for name, before in zip(('in', 'out', 'cost'), replaced[1:]):
                delta[name] -= before
            delta['turns'] = 0
    for bucket in (ledger['days'].setdefault(day, {}), ledger['total']):
        row = bucket.setdefault(row_key, _zero_row())
        for name in ('in', 'out', 'turns', 'cost'):
            row[name] += delta[name]
    return delta['in'], delta['out']


def _journal(ex, provider, model, tin, tout, cost, metadata) -> None:
    try:
        _append_event(provider, model, tin, tout, cost, **metadata)
    except Exception:
        note_telemetry_error(ex)


def _event_meta(run, provider, model, tin, tout, reported, options) -> dict:
    """The metadata block a usage event of a tracked run carries."""
    known_in, known_out = options['known']
    both = known_in and known_out
    estimate = None
    if both:
        estimate = _estimate(model, tin, tout, options['cache_read'], options['cache_create'])
    mode = _billing_mode(provider, options['billing_mode'])
    event_id, request_id = options['event_id'], options['request_id']
    complete = options['usage_complete']
    return {
        'schema': 1,
        'event_id': str(event_id or request_id or uuid.uuid4().hex),
        'request_id': str(request_id) if request_id else None,
        'source_id': str(options['source_id'] or provider),
        'event_kind': options['event_kind'],
        'status': options['status'],
        'execution': run,
        'tokens_known': both,
        'in': tin if known_in else None,
        'out': tout if known_out else None,
        'cache_read': options['cache_read'],
        'cache_create': options['cache_create'],
        'expected_requests': options['expected_requests'],
        'telemetry_errors': int(options['telemetry_errors'] or 0),
        'usage_complete': complete if type(complete) is bool else None,
        'money': _money(mode, reported, estimate, options['price_version']),
    }


def record(
    provider: str,
    model: str,
    tin=0,
    tout=0,
    cost=None,
    *,
    execution=None,
    event_id=None,
    request_id=None,
    source_id=None,
    event_kind='request',
    status=None,
    billing_mode=None,
    price_version=None,
    cache_read=0,
    cache_create=0,
    expected_requests=None,
    telemetry_errors=0,
    usage_complete=None,
) -> None:
    """Add one turn to today's bucket and the lifetime total; a turn with nothing to count is skipped."""
    import turn_context

    if (model or '?') in ('?', 'mặc định'):
        import engine

        model = engine.model_in_use(provider) or model
    run = turn_context.execution_metadata(
        execution or (turn_context.current() or {}).get('execution')
    )
    counts = event_kind != 'execution'
    known = (counts and tin is not None, counts and tout is not None)
    reported = _clean_reported(cost)
    tin, tout = max(0, int(tin or 0)), max(0, int(tout or 0))
    paid = float(reported or 0.0)
    if not (run or tin > 0 or tout > 0 or paid > 0):
        return
    event_cost = _turn_cost(provider, model, tin, tout, paid)
    meta = {}
    if run:
        options = {
            'known': known,
            'event_id': event_id,
            'request_id': request_id,
            'source_id': source_id,
            'event_kind': event_kind,
            'status': status,
            'billing_mode': billing_mode,
            'price_version': price_version,
            'cache_read': cache_read,
            'cache_create': cache_create,
            'expected_requests': expected_requests,
            'telemetry_errors': telemetry_errors,
            'usage_complete': usage_complete,
        }
        meta = _event_meta(run, provider, model, tin, tout, reported, options)
    if run and run.get('experiment_id') and provider in _CLI_EXPERIMENT_PROVIDERS:
        _journal(run, provider, model, tin, tout, event_cost, meta)
        try:
            _project_improvement(provider, model, meta)
        except Exception:
            note_telemetry_error(run)
        return
    if run and (not all(known) or event_kind == 'cli_detail'):
        _journal(run, provider, model, tin, tout, event_cost, meta)
        return
    with _LEDGER_LOCK:
        ledger = _load()
        row_key = '%s|%s' % (provider or '?', model or '?')
        added_in, added_out = _record_one(
            ledger, row_key, _today(), run, meta, provider, tin, tout, float(event_cost or 0.0)
        )
        _drop_old_days(ledger)
        _write_ledger(ledger)
    chat = str((turn_context.current() or {}).get('session_id') or '')
    if chat and not run:
        meta = {**meta, 'chat': chat}  # the Usage page's list of chats (usage_chats.py)
    _journal(run, provider, model, tin, tout, event_cost, meta)
    # The shared TPM ledger. Every model call passes through record() (chat, loops, background
    # tasks, reminders, Telegram, CLI, Codex) while admit_quota sees only the four canary paths.
    # Without this hook the ACCOUNT quota would drain unseen and the canary would believe more
    # tokens are left than really are.
    quota_scheduler.observe(provider, model, max(0, added_in + added_out))


# Reports


def _rollup(bucket: dict) -> dict:
    """Turn `<provider>|<model>` keys into a list of rows plus a grand total."""
    grand = _zero_row()
    rows = []

    def weight(item):
        return -(item[1]['in'] + item[1]['out'])

    for key, counts in sorted(bucket.items(), key=weight):
        provider, _sep, model = key.partition('|')
        rows.append({'provider': provider, 'model': model, **counts})
        for name in grand:
            grand[name] += counts.get(name, 0)
    return {'items': rows, 'total': grand}


def daily(n: int = 14) -> list:
    """The last `n` days, oldest first, with empty days filled in so a chart axis stays continuous.

    Each entry is {day, in, out, cost, turns}."""
    days = _load().get('days', {})
    today = datetime.now(localefmt.tz()).date()
    result = []
    for offset in reversed(range(n)):
        label = (today - timedelta(days=offset)).strftime('%Y-%m-%d')
        entry = {'day': label, 'in': 0, 'out': 0, 'cost': 0.0, 'turns': 0}
        for counts in days.get(label, {}).values():
            for name, zero in (('in', 0), ('out', 0), ('cost', 0.0), ('turns', 0)):
                entry[name] += counts.get(name, zero)
        result.append(entry)
    return result


# Provider names Claude Code CLI records under; it costs real money only when signed in with an API key.
CLAUDE_CLI_PROVIDERS = frozenset({'cli', 'anthropic-cli', 'claude'})


def billed_day(day: str, claude_on_api_key: bool = False) -> dict:
    """Money really charged on `day`, for screens that show spending (the Office page).

    For plan engines usage.json also stores their own price figure (Claude Code's total_cost_usd,
    Grok's) as `cost`, meaning what the turn WOULD cost on the API, not a charge. Only per-token API
    providers count here, plus Claude Code on an API key; all other turns are plan turns at $0 that
    still count in `turns`. Returns {cost, turns, plan_turns}."""
    paid_providers = set(usage_parsers.PER_TOKEN_PROVIDERS)
    if claude_on_api_key:
        paid_providers |= CLAUDE_CLI_PROVIDERS
    spent, all_turns, free_turns = 0.0, 0, 0
    rows = _load().get('days', {}).get(day, {})
    for key, counts in rows.items():
        turns_here = int(counts.get('turns', 0) or 0)
        all_turns += turns_here
        if key.partition('|')[0].lower() in paid_providers:
            spent += float(counts.get('cost', 0.0) or 0.0)
        else:
            free_turns += turns_here
    return {'cost': round(spent, 4), 'turns': all_turns, 'plan_turns': free_turns}


def summary() -> dict:
    ledger = _load()
    today = _today()
    return {
        'day': today,
        'today': _rollup(ledger['days'].get(today, {})),
        'all_time': _rollup(ledger.get('total', {})),
    }
