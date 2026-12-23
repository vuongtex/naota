"""The server's one reader of provider refusals, joined to the places that ask.

limit_reader.py answers two questions about a refusal and remembers the ceilings it learns. This
file owns the single memory and the single plan reader of the process, and turns their answers
into the shapes the rest of the server already stores and sends:

- the `limit_exceeded` event of the API engines (field names are read by the chat, the voice
  brain and the bot account rotation);
- the rows of the Diagnostics page;
- the plan record (`engine`, `scope`, `reset_epoch`, `reset_text`) that Kanban jobs keep on disk
  and that the waiting card, the team retry and the usage ring read.

The one rule every caller relies on: `read_and_learn` returning None means "not a limit error",
and the engine then treats the failure as a passing one and sends the call again by itself. The
HTTP status is never handed to the reader, so a 429 alone can never turn a passing error into a
limit.
"""
from __future__ import annotations

from dataclasses import dataclass

import limit_reader
from limit_reader import ENGINE_OF_PROVIDER  # noqa: F401  (provider code -> engine name)

MEMORY = limit_reader.CeilingMemory()
READER = limit_reader.PlanReader()


# ---- API key limits ------------------------------------------------------------------------


def _model_name(model) -> str:
    return str(model or '').strip()


def read_and_learn(provider, model, body):
    """The limit this error body states, remembered for the pair; None when it is not a limit."""
    limit = limit_reader.read_api_limit(body)
    if limit is not None:
        MEMORY.learn(str(provider or ''), _model_name(model), limit)
    return limit


def remembered_ceiling(provider, model) -> int:
    """Tokens one call to this model may hold, as the provider last said; 0 when unknown."""
    return MEMORY.single_call_ceiling(str(provider or ''), _model_name(model))


def remembered_kind(provider, model) -> str:
    limit = MEMORY.recall(str(provider or ''), _model_name(model))
    return limit.kind if limit else ''


def _target_under(ceiling: int) -> int:
    """Tokens to aim for under a ceiling known to cap one call; 0 when there is no ceiling."""
    if ceiling <= 0:
        return 0
    known = limit_reader.ApiLimit(kind='context', action='shrink', unit='tokens', ceiling=ceiling)
    return limit_reader.retry_token_target(known)


def remembered_target(provider, model) -> int:
    """Tokens to aim for when the error at hand named no size: taken from the ceiling the
    provider gave last time. 0 when nothing usable is remembered."""
    return _target_under(remembered_ceiling(provider, model))


def resend_target(limit) -> int:
    """Tokens the chat aims for when it sends the turn once more.

    The reader gives a target only when shrinking is the cure. The chat also sends once more,
    smaller, after a full per-minute window it did not sit out, so a ceiling that caps one call
    still yields a target there. Counts of calls and daily totals never do."""
    target = limit_reader.retry_token_target(limit)
    if target or limit.kind not in ('tpm', 'context'):
        return target
    return _target_under(limit.ceiling)


def earlier_calls_filled_window(limit) -> bool:
    """This call fits under the ceiling; what was spent before it is what filled the window."""
    return limit.used > 0 and 0 < limit.requested <= limit.ceiling


def limit_event(provider, model, limit, detailed: bool = False) -> dict:
    """The `limit_exceeded` event. `detailed` adds what was used and the wait asked for."""
    event = {
        'type': 'limit_exceeded',
        'provider': provider,
        'model': model,
        'kind': limit.kind,
        'limit': limit.ceiling,
        'requested': limit.requested,
    }
    if detailed:
        event.update(
            used=limit.used,
            window_full=earlier_calls_filled_window(limit),
            retry_after=limit.wait_seconds,
        )
    event.update(
        shrink_to=resend_target(limit),
        remedy=limit.action,
        raw=limit.quote,
    )
    return event


def diagnostics_rows() -> dict:
    """Every ceiling still remembered, keyed `provider|model`, for the Diagnostics page."""
    rows = {}
    for entry in MEMORY.snapshot():
        learned = MEMORY.recall(entry['provider'], entry['model'])
        rows[f"{entry['provider']}|{entry['model']}"] = {
            'kind': entry['kind'],
            'limit': entry['ceiling'],
            'requested_khi_hoc': learned.requested if learned else 0,
            'hoc_cach_day_giay': int(entry['age_seconds']),
            'dem_token': entry['unit'] == 'tokens',
            'viec_can_lam': entry['action'],
        }
    return rows


# ---- monthly plans -------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanHit:
    """A plan that ran out, in the field names stored with Kanban jobs and read across the app."""

    engine: str = ''
    scope: str = ''            # "5 giờ" | "tuần" | "ngày" | ""
    reset_epoch: float = 0.0   # 0 = the provider did not say
    reset_text: str = ''       # the provider's words about the time, never a bare number
    span: tuple | None = None  # where the notice sits in the text that was read


def plan_limit(text, engine_hint: str = '', now=None) -> PlanHit | None:
    """The plan refusal in `text`, or None. A known engine is always passed on: many notices do
    not say whose they are."""
    found = READER.read(text, engine_hint or '', now)
    if found is None:
        return None
    return PlanHit(
        engine=found.engine,
        scope=found.window,
        reset_epoch=float(found.resets_at),
        reset_text=found.reset_phrase,
        span=found.span,
    )


def known_plan(engine='', scope='', reset_epoch=0.0, reset_text='') -> PlanHit:
    """The same record for a refusal another step already read (stored job metadata)."""
    known = READER.known_limit(str(engine or ''), str(scope or ''), reset_epoch)
    return PlanHit(
        engine=known.engine,
        scope=known.window,
        reset_epoch=float(known.resets_at),
        reset_text=str(reset_text or ''),
    )


def is_only_notice(text) -> bool:
    """True when the whole text is the plan refusal itself, not writing that quotes one."""
    return READER.is_only_notice(text)


def stated_reset(text, now=None) -> float:
    """Epoch at which the text says the plan reopens, notice or not; 0.0 when it does not say."""
    return float(READER.reset_time(text, now)[0])


class PlanRefusal(str):
    """A turn's error text that is the plan refusing to go on, so whoever closes the turn can rest
    the plan and tell the owner even when part of an answer was kept."""


def said_before(streamed, refused) -> str:
    """What the assistant had already written when the engine closed the run with `refused`.

    `refused` is the text of a final the engine itself flagged as an error. Engines stream that
    text as well, so it is taken off the end of `streamed`; everything before it is a real answer
    and is kept. "" when nothing but the refusal was ever written."""
    kept, ending = str(streamed or '').rstrip(), str(refused or '').strip()
    if ending and kept.endswith(ending):
        kept = kept[: -len(ending)].rstrip()
    if ending.startswith(kept.strip()) or READER.is_only_notice(kept):
        return ''
    return kept
