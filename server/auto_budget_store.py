"""Hands the resonance store to auto_budget, which opens no file of its own."""

from contextlib import closing

import auto_budget

# Path of a resonance store -> (the store object, the access built for it). auto_budget creates its
# tables once per access, so each store must keep getting the same one.
_known: dict = {}


def access(goals):
    """The `auto_budget.Store` of a GoalStore; None when there is no store."""
    if goals is None:
        return None
    place = str(getattr(goals, 'path', '') or id(goals))
    owner, built = _known.get(place, (None, None))
    if owner is not goals:
        built = auto_budget.Store(
            read=lambda: closing(goals._conn()), write=lambda: goals._Tx(goals)
        )
        _known[place] = (goals, built)
    return built


def wire(find_goals) -> None:
    """Startup: the store used by callers that name none (the pulse and the judge)."""
    auto_budget.set_default_store(lambda: access(find_goals()))
