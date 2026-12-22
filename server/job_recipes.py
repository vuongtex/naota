"""Recipes: a recurring job should not have to rediscover each morning how to read its own data.

Take a reminder like "7 am: yesterday's sales". Every day it walks the same path: find the tool,
read how to call it, call it, call the next one. Only the dates move. This module records the READ
calls of a recurring job; once the same path has been seen on different days, Naota walks it itself
before the model starts and gives the model the results. The model goes straight to judging and
writing. Anything that acts on the world (sending, posting, ordering) remains the model's decision,
made in that run, every time.

Why this is safe to leave running alone:

  Proof instead of guesses. A recipe is only used after two runs on different days produced the
  same path. For every date found in the arguments, Naota keeps ALL explanations that still fit
  every observed run ("yesterday", "this week's Monday", "a fixed date", ...). On a given day the
  recipe is replayed only if all surviving explanations agree on one date. If they disagree (the
  first Monday, the first of a month) the job runs normally, and that run becomes new evidence that
  rules the wrong explanations out.

  Reads only, and declared ones. Only calls that are DECLARED reads get recorded (listed as such in
  the catalogue, or named get/list/search/report... by the tool itself), and each one is checked
  again before replay; anything else stops the replay. A tool nobody described is never repeated.

  Only what can be moved. Dates are understood as YYYY-MM-DD. A path whose arguments carry a
  period written any other way (a month "2026-11", a week number, "01/11/2026", a timestamp) is not
  learned, because Naota would not know how to shift it to the next day.

  It corrects itself. If, after a replay, the model calls one of the recipe's tools again, the
  prefetch missed what the job needed; that counts against the recipe like a failed replay.

  Failures fall back. An erroring step, an edited task text, a vanished tool: the job runs exactly
  as it did before recipes existed. Two failed replays in a row delete the recipe.

  Out in the open. One JSON file per job under <brain>/Naota/recipes/; deleting the file forgets it.

The model sees the arguments of every prefetched call, so a wrong period is visible to it, and it
is told it may call any tool again.
"""

import calendar
import hashlib
import json
import os
import re
import threading
import time
from contextlib import suppress
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

VERSION = 1
MAX_STEPS = 12  # a recording that grows past this is marked bad
MAX_ARGS_CHARS = 6000
# Prefetch hands over nothing once results pass 24k characters in all or 8k in one step.
PREFETCH_TOTAL_CHARS = 24_000
PREFETCH_STEP_CHARS = 8_000
MIN_OBSERVATIONS = 2  # sightings before a recipe counts as confirmed
MAX_FAILS = 2
QUERY_TOOL = 'naota_query'

# A 20xx-MM-DD date standing on its own (no digit glued to either side).
_ISO_DATE = re.compile(r'(?<!\d)(20\d\d)-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?!\d)')
_DATE_SLOT = re.compile(r'\{\{d(\d+)\}\}')
_RESULT_REF = re.compile(r'tr_[0-9a-f]{24}')
_REF_SLOT = r'\{\{ref(\d+)\}\}'
# Tools that only describe how to call other tools; repeating them would just burn characters.
_HELP_TOOL = re.compile(r'(describe|schema|introspect|help|usage_guide|list_actions)', re.I)

_lock = threading.RLock()
# The run being recorded for each job: its steps, which step made each result ref, and flags.
_live: dict = {}

_SWITCH_ON = ('1', 'true', 'on', 'yes')
_SWITCH_OFF = ('0', 'false', 'off', 'no')


def enabled() -> bool:
    """Whether recipes are on: NAOTA_RECIPES=0|1 wins, else setting `mcp.recipes` (on unless false)."""
    forced = (os.getenv('NAOTA_RECIPES') or '').strip().lower()
    if forced in _SWITCH_OFF or forced in _SWITCH_ON:
        return forced in _SWITCH_ON
    try:
        import config

        section = config.read_settings().get('mcp') or {}
        switched_off = section.get('recipes', True) is False
    except Exception:  # noqa: BLE001 - unreadable settings leave the default
        return True
    return not switched_off


def base_job(job: str) -> str:
    """'reminder:<id>' for any 'reminder:<id>:<slot>', so every firing of one reminder shares its
    recipe; '' for anything else."""
    head, _, rest = str(job or '').partition(':')
    reminder_id = rest.split(':', 1)[0]
    if head != 'reminder' or not reminder_id:
        return ''
    return f'reminder:{reminder_id}'


def today(tz=None) -> date:
    zone = tz
    try:
        if zone is None:
            import localefmt

            zone = localefmt.tz()
        moment = datetime.now(zone)
    except Exception:  # noqa: BLE001 - no usable time zone: the machine's own calendar day
        return date.today()
    return moment.date()


# ---- dates and what they could mean -----------------------------------------------------------


def _shift_months(anchor: date, offset: int) -> date:
    """The 1st of the month lying `offset` months from `anchor`'s month."""
    year, month_index = divmod(anchor.year * 12 + anchor.month - 1 + offset, 12)
    return date(year, month_index + 1, 1)


def _last_of(month_start: date) -> date:
    days_in_month = calendar.monthrange(month_start.year, month_start.month)[1]
    return month_start.replace(day=days_in_month)


def _monday_of(run_day: date) -> date:
    return run_day - timedelta(days=run_day.weekday())


def _quarter_first(run_day: date, offset: int) -> date:
    first_month = 3 * ((run_day.month - 1) // 3) + 1
    return _shift_months(date(run_day.year, first_month, 1), 3 * offset)


def _same_day_in(run_day: date, offset: int) -> date:
    # The run day's day of month, moved into another month and clipped to that month's length.
    target = _shift_months(run_day.replace(day=1), offset)
    return target.replace(day=min(run_day.day, _last_of(target).day))


def _business_day_before(run_day: date) -> date:
    # The closest weekday (Monday to Friday) earlier than the run day.
    candidate = run_day - timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate -= timedelta(days=1)
    return candidate


_RULES = {
    'literal': lambda k, run_day: date.fromisoformat(k),
    'day': lambda k, run_day: run_day + timedelta(days=int(k)),
    'week_start': lambda k, run_day: _monday_of(run_day) + timedelta(days=7 * int(k)),
    'week_end': lambda k, run_day: _monday_of(run_day) + timedelta(days=7 * int(k) + 6),
    'month_start': lambda k, run_day: _shift_months(run_day.replace(day=1), int(k)),
    'month_end': lambda k, run_day: _last_of(_shift_months(run_day.replace(day=1), int(k))),
    'year_start': lambda k, run_day: date(run_day.year + int(k), 1, 1),
    'year_end': lambda k, run_day: date(run_day.year + int(k), 12, 31),
    'quarter_start': lambda k, run_day: _quarter_first(run_day, int(k)),
    'quarter_end': lambda k, run_day: _last_of(_shift_months(_quarter_first(run_day, int(k)), 2)),
    'month_same_day': lambda k, run_day: _same_day_in(run_day, int(k)),
    'prev_business_day': lambda k, run_day: _business_day_before(run_day),
}


def _compute(kind, k, run_day: date):
    """What one explanation resolves to on `run_day`; None when its kind is unknown. Can raise."""
    rule = _RULES.get(kind)
    return None if rule is None else rule(k, run_day)


# The explanations offered for each date, in the order a recipe file lists them. Inside one group
# the kinds take turns for every offset (week_start -8, week_end -8, week_start -7, ...). The
# second batch goes through `evaluate`, which turns a failed computation into "no match".
_DIRECT_GROUPS = (
    (('week_start', 'week_end'), range(-8, 2)),
    (('month_start', 'month_end'), range(-13, 2)),
    (('year_start', 'year_end'), (-1, 0)),
)
_GUARDED_GROUPS = (
    (('quarter_start',), range(-5, 2)),
    (('quarter_end',), range(-5, 2)),
    (('month_same_day',), range(-12, 0)),
    (('prev_business_day',), (0,)),
)


def _matching(groups, found: date, resolve) -> list:
    return [
        [kind, offset]
        for kinds, offsets in groups
        for offset in offsets
        for kind in kinds
        if resolve(kind, offset) == found
    ]


def explain(found: date, run_day: date) -> list:
    """All explanations under which `found` would appear in a call made on `run_day`."""
    gap = (found - run_day).days
    reasons = [['literal', found.isoformat()]]
    if -400 <= gap <= 400:
        reasons.append(['day', gap])
    reasons += _matching(_DIRECT_GROUPS, found, lambda kind, k: _compute(kind, k, run_day))
    reasons += _matching(_GUARDED_GROUPS, found, lambda kind, k: evaluate([kind, k], run_day))
    return reasons


def evaluate(explanation: list, run_day: date) -> date | None:
    kind = explanation[0]
    offset = explanation[1]
    with suppress(ValueError, TypeError, OverflowError):
        return _compute(kind, offset, run_day)
    return None


def skeleton(steps: list) -> tuple:
    """(the steps as JSON where every date became a numbered slot, those dates by slot number)."""
    found_dates = []

    def as_slot(match):
        found_dates.append(date(*(int(part) for part in match.groups())))
        return '{{d%d}}' % (len(found_dates) - 1)

    encoded = json.dumps(steps, ensure_ascii=False, sort_keys=True)
    return _ISO_DATE.sub(as_slot, encoded), found_dates


# Argument names that look like they carry a period, in English or Vietnamese.
_PERIOD_KEY_RE = re.compile(
    r'(^|_)(month|year|week|quarter|day|date|period|thang|nam|tuan|quy|ngay|ky|since|until|from|to|start|end|'
    r'after|before)(_|$)',
    re.I,
)
# Ways of writing a period that Naota cannot move to another day. _UNIX_TIME relies on index 4.
_PERIOD_TEXT_RES = (
    # only a year and a month: 2026-11, 2026/11
    re.compile(r'(?<![\d-])20\d\d[-/.](0?[1-9]|1[0-2])(?![\d-])'),
    # the day written first: 01/11/2026, 1.11.26
    re.compile(r'(?<!\d)\d{1,2}[/.]\d{1,2}[/.](20)?\d\d(?!\d)'),
    # the year first, split by slashes or dots: 2026/11/01
    re.compile(r'(?<!\d)20\d\d[/.]\d{1,2}[/.]\d{1,2}(?!\d)'),
    # no separators at all: 20261110
    re.compile(r'(?<!\d)20\d\d(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)'),
    # a Unix timestamp, seconds or milliseconds
    re.compile(r'(?<!\d)1[6-9]\d{8}(\d{3})?(?!\d)'),
    # a week number with its year: 46/2026, W46-2026
    re.compile(r'(?<![\w-])W?(0?[1-9]|[1-4]\d|5[0-3])[-/]20\d\d(?![\w-])'),
)
_UNIX_TIME = _PERIOD_TEXT_RES[4]


def _period_in(node, key: str) -> str:
    """The first period in `node` (sitting under argument name `key`) that cannot be moved; ''."""
    match node:
        case dict():
            pairs = [(child, str(name)) for name, child in node.items()]
        case list():
            pairs = [(child, key) for child in node]
        case _:
            return _period_in_scalar(node, key)
    hits = (_period_in(child, child_key) for child, child_key in pairs)
    return next((hit for hit in hits if hit), '')


def _period_in_scalar(node, key: str) -> str:
    if node is None or isinstance(node, bool):
        return ''
    named_like_period = bool(key) and _PERIOD_KEY_RE.search(key) is not None
    if isinstance(node, int | float):
        # A plain number under a period-like name (month 11, week 46), or a timestamp.
        if named_like_period or _UNIX_TIME.fullmatch(str(int(node))):
            return f'{key}={node}'
        return ''
    text = str(node)
    rest = _ISO_DATE.sub('', text)
    if any(pattern.search(rest) for pattern in _PERIOD_TEXT_RES):
        return f'{key}={text[:40]}'
    if named_like_period and re.fullmatch(r'\s*\d{1,4}\s*', rest):
        return f'{key}={rest.strip()}'
    return ''


def unmovable_period(steps: list) -> str:
    """'' when the only periods in the arguments are YYYY-MM-DD dates; otherwise a short note on the
    first period that could not be recomputed for another day (that path never becomes a recipe)."""
    return _period_in([step.get('args') for step in steps if isinstance(step, dict)], '')


def fill(skel: str, dates: list) -> list:
    restored = _DATE_SLOT.sub(lambda match: dates[int(match.group(1))].isoformat(), skel)
    return json.loads(restored)


# ---- recording a run --------------------------------------------------------------------------


def _new_recording(run_day: date) -> dict:
    return dict(
        steps=[],
        refs={},
        replayed=False,
        bad=False,
        paused=False,
        replay_failed=False,
        recalled=False,
        recipe_tools=set(),
        run_day=run_day,
    )


def begin(job: str, run_day: date | None = None) -> None:
    """Start recording one run. The day is fixed here: a job that starts at 23:58 and finishes
    after midnight meant the dates of its starting day."""
    job_key = base_job(job)
    if job_key and enabled():
        fresh = _new_recording(run_day or today())
        with _lock:
            _live[job_key] = fresh


def _swap_refs(args: Any, ref_steps: dict, recording: dict) -> Any:
    """Replace each stored-result reference with the step that made it. A reference this run never
    produced (from another run, or made up) cannot be replayed, so the recording turns bad."""

    def as_slot(match):
        result_ref = match.group(0)
        if result_ref not in ref_steps:
            recording['bad'] = True
            return result_ref
        return '{{ref%d}}' % ref_steps[result_ref]

    encoded = json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)
    return json.loads(_RESULT_REF.sub(as_slot, encoded))


def _called_tool(tool: str, args: Any):
    if tool != QUERY_TOOL or not isinstance(args, dict):
        return tool
    return args.get('tool')


def _record_step(recording: dict, tool: str, args: Any, ref: str) -> None:
    if len(recording['steps']) >= MAX_STEPS:
        recording['bad'] = True
        return
    cleaned = _swap_refs(args if isinstance(args, dict) else {}, recording['refs'], recording)
    too_long = len(json.dumps(cleaned, ensure_ascii=False, default=str)) > MAX_ARGS_CHARS
    if too_long:
        recording['bad'] = True
        return
    recording['steps'].append({'tool': str(tool), 'args': cleaned})
    if ref and ref not in recording['refs']:
        recording['refs'][ref] = len(recording['steps']) - 1


def note_call(job: str, tool: str, args: Any, *, ok: bool, ref: str = '') -> None:
    """Record one read the model made inside a recurring job (called from the hub)."""
    job_key = base_job(job)
    if not job_key:
        return
    with _lock:
        recording = _live.get(job_key)
        if recording is None or recording['paused']:
            return
        if recording['replayed']:
            # Asking a prefetched source again means the prefetch missed what this run wanted
            # (the wrong period, a page left out).
            called = _called_tool(tool, args)
            if called and called in recording['recipe_tools']:
                recording['recalled'] = True
            return
        # Failed attempts are not the path that worked, and help calls are not worth repeating.
        if ok and not _HELP_TOOL.search(str(tool or '')):
            _record_step(recording, tool, args, ref)


def pause(job: str) -> None:
    """Stop recording while the recipe's own calls run, so they do not end up in it."""
    with _lock:
        recording = _live.get(base_job(job))
        if recording is not None:
            recording['paused'] = True


def _inner_tool(step: dict):
    # naota_query names the tool it really reaches inside its own arguments.
    if step.get('tool') != QUERY_TOOL:
        return None
    return (step.get('args') or {}).get('tool')


def _tools_of(steps) -> set:
    names = set()
    for step in steps or []:
        names.add(str(step.get('tool') or ''))
        reached = _inner_tool(step)
        names.update([str(reached)] if reached else [])
    return names - {QUERY_TOOL}


def replay_done(
    vault_root: str, job: str, ok: bool, reason: str = '', steps: list | None = None
) -> None:
    """Say how a replay went. On success the run counts as replayed. On failure the recipe takes a
    strike and the run goes on the usual way, recorded from scratch. reason="too_big" means the data
    cannot fit in a prompt: not a failure, and it will be the same tomorrow, so the recipe is turned
    off instead of retried."""
    job_key = base_job(job)
    with _lock:
        recording = _live.get(job_key)
        if recording is None:
            return
        recording['paused'] = False
        if ok:
            recording['replayed'] = True
            recording['recipe_tools'] |= _tools_of(steps)
            return
        recording.update(steps=[], refs={}, bad=False, replay_failed=reason != 'too_big')
    recipe = load(vault_root, job)
    if recipe is None:
        return
    if reason == 'too_big':
        recipe['disabled'] = 'too_big'
        _save(vault_root, job_key, recipe)
        return
    recipe['fails'] = 1 + int(recipe.get('fails') or 0)
    if recipe['fails'] >= MAX_FAILS:
        forget(vault_root, job)
    else:
        _save(vault_root, job_key, recipe)


def _path(vault_root: str, job_key: str) -> Path:
    safe_name = re.sub(r'[^A-Za-z0-9_.-]', '_', job_key)[:120]
    return Path(vault_root, 'Naota', 'recipes', f'{safe_name}.json')


def load(vault_root: str, job: str) -> dict | None:
    job_key = base_job(job)
    if not (job_key and vault_root):
        return None
    recipe = None
    with suppress(OSError, ValueError):
        recipe = json.loads(_path(vault_root, job_key).read_text(encoding='utf-8'))
    current = isinstance(recipe, dict) and recipe.get('version') == VERSION
    return recipe if current else None


def _save(vault_root: str, job_key: str, recipe: dict) -> None:
    destination = _path(vault_root, job_key)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix('.json.tmp')
    partial.write_text(json.dumps(recipe, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(partial, destination)


def forget(vault_root: str, job: str) -> None:
    job_key = base_job(job)
    if job_key and vault_root:
        with suppress(OSError):
            _path(vault_root, job_key).unlink()


def task_sha(text: str, mode: str) -> str:
    collapsed = ' '.join(str(text or '').split())
    digest = hashlib.sha256(f'{mode or ""}\n{collapsed}'.encode())
    return digest.hexdigest()[:24]


def _after_replay(vault_root, job, key, recipe, rec, ok, run_day) -> str:
    outcome = 'recalled' if rec['recalled'] else 'replayed'
    if recipe is None:
        return outcome
    recipe['replays'] = 1 + int(recipe.get('replays') or 0)
    recipe['last_replay'] = run_day.isoformat()
    went_well = ok and not rec['recalled']
    recipe['fails'] = 0 if went_well else 1 + int(recipe.get('fails') or 0)
    if recipe['fails'] >= MAX_FAILS:
        forget(vault_root, job)
        return 'dropped'
    _save(vault_root, key, recipe)
    return outcome


def _narrow(previous: list, current: list):
    """Keep, for each date, only the explanations today's run also allows; None once a date has
    none left."""
    kept = [[reason for reason in old if reason in new] for old, new in zip(previous, current)]
    return None if any(not reasons for reasons in kept) else kept


def _fresh_recipe(key: str, fingerprint: str, mode: str, skel: str, slots: list, day: str) -> dict:
    return {
        'version': VERSION,
        'job': key,
        'task_sha': fingerprint,
        'mode': str(mode or ''),
        'skeleton': skel,
        'slots': slots,
        'days': [day],
        'observations': 1,
        'replays': 0,
        'fails': 0,
        'recorded_at': int(time.time()),
        'note': (
            'Read calls Naota repeats for this recurring job before the model starts. '
            'Delete this file to forget it.'
        ),
    }


def _matches_recipe(recipe, fingerprint: str, skel: str, slots: list) -> bool:
    if recipe is None or recipe.get('task_sha') != fingerprint:
        return False
    return recipe.get('skeleton') == skel and len(recipe.get('slots') or []) == len(slots)


def _observe_again(vault_root, key, recipe, rec, slots, day: str) -> str | None:
    """Fold one more run over the same path into `recipe`; None means start it again."""
    narrowed = _narrow(recipe['slots'], slots)
    if narrowed is None:
        return None
    recipe['slots'] = narrowed
    recipe['days'] = [*(recipe.get('days') or [])[-9:], day]
    recipe['observations'] = 1 + int(recipe.get('observations') or 1)
    if not rec.get('replay_failed'):
        recipe['fails'] = 0
    _save(vault_root, key, recipe)
    return 'confirmed' if recipe['observations'] == MIN_OBSERVATIONS else 'narrowed'


def finish(
    vault_root: str, job: str, *, ok: bool, task: str, mode: str, run_day: date | None = None
) -> str:
    """End one run's recording and say what happened, for logs and tests: "" | replayed |
    recalled | dropped | skipped | learned | confirmed | narrowed | reset."""
    job_key = base_job(job)
    if not job_key:
        return ''
    with _lock:
        rec = _live.pop(job_key, None)
    if rec is None or not vault_root or not enabled():
        return ''
    run_day = run_day or rec.get('run_day') or today()
    fingerprint = task_sha(task, mode)
    recipe = load(vault_root, job)
    if rec['replayed']:
        return _after_replay(vault_root, job, job_key, recipe, rec, ok, run_day)
    if not (ok and rec['steps']) or rec['bad']:
        return ''
    if unmovable_period(rec['steps']):
        # An older recipe of this job must not outlive what this run just showed.
        forget(vault_root, job)
        return 'skipped'
    skel, dates = skeleton(rec['steps'])
    slots = [explain(found, run_day) for found in dates]
    day = run_day.isoformat()
    if _matches_recipe(recipe, fingerprint, skel, slots):
        # Still too big to hand over, or a second run on a day already seen: nothing new.
        if recipe.get('disabled') or day in (recipe.get('days') or []):
            return ''
        outcome = _observe_again(vault_root, job_key, recipe, rec, slots, day)
        if outcome is not None:
            return outcome
        # Some date lost every explanation: the recipe starts over.
        recipe = None
    _save(vault_root, job_key, _fresh_recipe(job_key, fingerprint, mode, skel, slots, day))
    return 'learned' if recipe is None else 'reset'


# ---- replaying --------------------------------------------------------------------------------


def _usable(recipe, task: str, mode: str) -> bool:
    seen_enough = int(recipe.get('observations') or 0) >= MIN_OBSERVATIONS
    healthy = int(recipe.get('fails') or 0) < MAX_FAILS and not recipe.get('disabled')
    return recipe.get('task_sha') == task_sha(task, mode) and seen_enough and healthy


def _single_date(reasons, day: date):
    """The one date all explanations agree on today; None when they differ or one fails."""
    results = {evaluate(reason, day) for reason in reasons}
    if len(results) != 1 or None in results:
        return None
    return results.pop()


def plan(recipe: dict | None, task: str, mode: str, run_day: date | None = None) -> list | None:
    """The concrete steps for `run_day`, or None when the recipe should sit today out."""
    if not recipe or not enabled() or not _usable(recipe, task, mode):
        return None
    day = run_day or today()
    chosen = []
    for reasons in recipe.get('slots') or []:
        agreed = _single_date(reasons, day)
        # Explanations that disagree today, or cannot be worked out, mean: do not guess.
        if agreed is None:
            return None
        chosen.append(agreed)
    try:
        steps = fill(recipe['skeleton'], chosen)
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    return (steps or None) if isinstance(steps, list) else None


def _declared_read(entry: dict, args: dict) -> bool:
    try:
        import tool_result_tools

        verdict = tool_result_tools.is_plain_read(entry, args)
    except Exception:  # noqa: BLE001 - a read nobody proved stays unrun
        return False
    return verdict


def _is_read(routes: dict, tool: str, args: dict) -> bool:
    # naota_query checks its own source, so it always passes here.
    return tool == QUERY_TOOL or _declared_read(routes.get(tool) or {}, args)


def _resolve_refs(args_text: str, produced: dict):
    """The step's arguments with earlier result refs filled in; None when one is not there yet."""
    wanted = [int(number) for number in re.findall(_REF_SLOT, args_text)]
    if not all(number in produced for number in wanted):
        return None
    return json.loads(re.sub(_REF_SLOT, lambda match: produced[int(match.group(1))], args_text))


async def replay(steps: list, route: dict) -> tuple:
    """Run the steps through the guarded route. ([(tool, args, result)], '') when it worked, else
    (None, reason): "failed" for a missing step, one that is not a plain read, or an error;
    "too_big" when the results would overflow a prompt (not a failure, and tomorrow is no better)."""
    import mcp_client
    import tool_result_shaper

    # The tool search can hide a recorded tool; naota_query's entry holds the whole route list.
    routes = (route.get(QUERY_TOOL) or {}).get('full_route') or route
    collected = []
    produced = {}
    used_chars = 0
    for position, step in enumerate(steps):
        tool = str(step.get('tool') or '')
        args = _resolve_refs(json.dumps(step.get('args') or {}, ensure_ascii=False), produced)
        if args is None or tool not in routes or not _is_read(routes, tool, args):
            return None, 'failed'
        try:
            with tool_result_shaper.for_model():
                answer = str(await mcp_client.call_route(routes, tool, args))
        except Exception:  # noqa: BLE001
            return None, 'failed'
        if answer.lstrip().startswith('ERROR:'):
            return None, 'failed'
        found_ref = _RESULT_REF.search(answer[:600])
        if found_ref:
            produced[position] = found_ref.group(0)
        used_chars += len(answer)
        # Half a result is never handed over.
        if used_chars > PREFETCH_TOTAL_CHARS or len(answer) > PREFETCH_STEP_CHARS:
            return None, 'too_big'
        collected.append((tool, args, answer))
    return collected, ''


_PREFETCH_INTRO = (
    'DỮ LIỆU NAOTA ĐÃ LẤY SẴN ({day}): đây là các lệnh ĐỌC mà việc này đã tự gọi ở những lần '
    'chạy trước, Naota vừa chạy lại cho kỳ hiện tại. Dùng luôn, không cần tìm tool hay gọi lại. '
    'KIỂM TRA tham số (nhất là ngày) của từng lệnh có khớp việc được giao không; sai kỳ hoặc thiếu '
    'dữ liệu thì cứ gọi tool như bình thường. Mọi hành động ra ngoài (gửi, đăng, tạo) vẫn do bạn '
    'quyết định và tự làm.'
)


def prompt_block(results: list, run_day: date | None = None) -> str:
    """The prefetched data in the form the model reads it (Vietnamese, like the job prompt)."""
    intro = _PREFETCH_INTRO.format(day=(run_day or today()).isoformat())
    entries = [
        f'\n[{number}] {tool} {json.dumps(args, ensure_ascii=False)}\n{result}'
        for number, (tool, args, result) in enumerate(results, start=1)
    ]
    return '\n'.join(['', '', intro, *entries])
