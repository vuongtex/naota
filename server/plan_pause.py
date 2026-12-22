"""The server's one plan breaker (plan_breaker), joined to settings, the inbox and the UI language.

Every caller asks here, so the whole process shares a single breaker. Questions (`paused`,
`banned`, `refusal`, `is_ban`) are cheap and may be asked on the event loop. `report`,
`turned_off` and `chosen` write to disk: async callers use `report_async`.

Only an engine's own error may be reported, never an answer the model wrote.
"""

from __future__ import annotations

import asyncio
import sys
import threading

import config
import plan_breaker

_guard = threading.Lock()
_shared: tuple[str, plan_breaker.PlanBreaker] | None = None


def _accounts(plan: str) -> list:
    import plan_accounts  # imported late: plan_accounts asks this module too

    return plan_accounts.accounts(config.read_settings().get('model') or {}, plan)


def _notice(text: str, key: str) -> None:
    import inbox

    inbox.add(text, kind='system', dedup=key)


def _language() -> str:
    import localefmt

    return localefmt.ngon_ngu_giao_dien()


def breaker() -> plan_breaker.PlanBreaker:
    """The breaker of the current state folder, built on first use."""
    global _shared
    folder = str(config.STATE_DIR)
    with _guard:
        if _shared is None or _shared[0] != folder:
            _shared = (folder, plan_breaker.PlanBreaker(folder, _accounts, _notice, _language))
        return _shared[1]


def paused(plan) -> bool:
    return breaker().is_paused(str(plan or ''))


def banned(plan) -> set[str]:
    """Ids of the plan's accounts that their provider banned."""
    return {ban.account for ban in breaker().bans(str(plan or ''))}


def refusal(plan) -> str:
    """What a direct call answers instead of running a paused plan; "" when it may run."""
    return breaker().refusal(str(plan or ''))


def is_ban(engine_error) -> bool:
    """True when an engine's own error carries a provider's ban sentence. Records nothing."""
    return bool(plan_breaker.ban_words(engine_error))


def report(plan, account, engine_error) -> bool:
    """Tell the breaker about an engine's own error. True: do not try the plan's next account.

    Never raises, so a failed record cannot fail the turn that met the ban.
    """
    try:
        return breaker().report_engine_error(str(plan or ''), account, engine_error=engine_error)
    except Exception as error:  # noqa: BLE001
        print(f'[plan pause] report {plan}: {type(error).__name__}', file=sys.stderr)
        return is_ban(engine_error)


async def report_async(plan, account, engine_error) -> bool:
    """`report` off the event loop."""
    return await asyncio.to_thread(report, plan, account, engine_error)


def turned_off(plan, account_ids) -> None:
    """The owner switched these accounts off or removed them."""
    shared = breaker()
    for account in account_ids or ():
        shared.account_turned_off(str(plan or ''), str(account))


def chosen(plan) -> bool:
    """The owner picked the plan by hand. True when that reopened a paused plan."""
    shared = breaker()
    was_paused = shared.is_paused(str(plan or ''))
    shared.plan_chosen(str(plan or ''))
    return was_paused
