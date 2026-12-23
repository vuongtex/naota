"""Shared setup for the Resonance tests written from A1 on: Resonance is switched on per AGENT.

The M1 to M5 tests used to enable it by writing `<brain>/Naota/resonance.json`. That file is now
ignored, because Resonance runs only for a brain that has at least one enabled agent. The helpers
below repeat what a user does through the host (create the agent, enable it, hand it a goal,
switch it off), so the older tests keep checking exactly the same things.
"""

import contextlib
from pathlib import Path

import _goal_world
import luot_dang_chay
import resonance_store as store_mod
import turn_context

SLUG = 'tro-ly-thu'


def _brain_id(brain) -> str:
    return str(Path(brain).resolve())


def owner(brain) -> store_mod.Principal:
    return store_mod.Principal('owner', 'owner', _brain_id(brain))


def _set_enabled(store, brain, slug, on):
    return store.agent_set_enabled(owner(brain), slug, on)


def enable(store, brain, slug: str = SLUG) -> dict:
    """Create `agents/<slug>.md` when it is missing, then turn Resonance on for it like a user."""
    profile = Path(brain) / 'agents' / f'{slug}.md'
    profile.parent.mkdir(parents=True, exist_ok=True)
    if not profile.exists():
        profile.write_text(
            f'---\nname: {slug}\n---\nTrợ lý thử {slug}\n', encoding='utf-8', newline='\n'
        )
    return _set_enabled(store, brain, slug, True)


def disable(store, brain, slug: str = SLUG):
    return _set_enabled(store, brain, slug, False)


def assign(store, brain, goal_id: str, agent_key: str):
    """Hand an unassigned goal to an agent as the user would, guarded by the goal's revision."""
    principal = owner(brain)
    revision = store.get(principal, goal_id).revision
    return store.assign_goal(principal, goal_id, agent_key, revision)


def ctx(agent: dict) -> dict:
    """What form_goal and revise_goal need in order to bind a goal to `agent`."""
    return {'agent_key': agent['agent_key'], 'agent_version': agent['config_version']}


def _permission_seq(store):
    # A4: an assistant turn takes the store's permission sequence before its engine starts,
    # exactly as main.run_turn does.
    return (store or store_mod.GoalStore()).authority_seq()


@contextlib.contextmanager
def turn(
    agent: dict,
    session_id: str,
    message_id: int,
    user_text: str,
    brain,
    slug: str = SLUG,
    store=None,
    seq=None,
):
    """Play one chat turn of `agent` the way run_turn sets it up: the turn context carries the
    agent, and the running-turn ledger records the user's message."""
    authority = _permission_seq(store) if seq is None else seq
    context = turn_context.make(
        'dashboard',
        chat_id=session_id,
        la_chu=True,
        session_id=session_id,
        message_id=message_id,
        agent={'key': agent['agent_key'], 'slug': slug, 'config_version': agent['config_version']},
        authority_seq=authority,
    )
    binding = turn_context.bind(context)
    running = luot_dang_chay.bat_dau(
        f'web:{session_id}', brain, msg_id=message_id, user_text=user_text
    )
    with contextlib.ExitStack() as cleanup:
        # Callbacks run last-in first-out: the ledger entry closes, then the context is reset.
        cleanup.callback(turn_context.reset, binding)
        cleanup.callback(luot_dang_chay.ket_thuc, running)
        yield


def pin(store, brain, slug: str = SLUG) -> dict:
    """The assistant's key and config version as the host stamps them on an action intent or an
    experiment; every begin_action / begin_experiment for its goals has to carry both."""
    record = store.agent(_brain_id(brain), slug) or store.agent(str(brain), slug)
    return {'agent_key': record['agent_key'], 'agent_config_version': record['config_version']}


def approve(store, brain, goal_id: str) -> dict:
    """Press Allow on the goal's waiting scope card through the host command, with the newest
    draft that waits for scope attached when one exists. Gives {} if nothing is waiting."""
    import resonance as resonance_mod

    principal = owner(brain)
    scope = store.scope_state(principal, goal_id)
    request = scope.get('request') or {}
    if scope.get('state') != 'pending' or not request:
        return {}
    goal = store.get(principal, goal_id)
    waiting = store.submissions(
        principal, goal_id, limit=1, statuses=('awaiting_scope',), revision=goal.revision
    )
    command = {'request_id': request['id'], 'path': resonance_mod._deliverable_rel(goal)}
    if waiting:
        command.update(submission_id=waiting[0]['id'], sha256=waiting[0]['sha256'])
    return resonance_mod._approve_scope(store, principal, goal_id, command, _brain_id(brain))


def _auto_approved(writer, brain_and_goal):
    """The owner's Allow follows a write; a failed approve is ignored."""

    def wrapper(*args, **kw):
        result = writer(*args, **kw)
        store, brain, goal_id = brain_and_goal(result, args)
        with contextlib.suppress(Exception):
            approve(store, brain, goal_id)
        return result

    return wrapper


def preapprove():
    """Let every goal path be used at once, which is what the tests from before A4 assume.

    From A4 on a new deliverable path waits for the owner's permission. This makes the owner press
    Allow right after a goal is made or revised, for every store in the process. The chat turn that
    creates a goal still gets no permission: the new grant appears after that turn's snapshot was
    taken, so the order rule is still tested for real.
    """
    from goal_intake import Intake

    if getattr(Intake, '_preapproved', False):
        return

    def made(result, args):
        goal, intake = result[0], args[0]
        return intake.p.scope.u.db(), goal['brain_id'], goal['id']

    def revised(result, args):
        goal, intake = result[1], args[0]
        return intake.p.scope.u.db(), goal['brain_id'], goal['id']

    Intake._create = _auto_approved(Intake._create, made)
    Intake.update = _auto_approved(Intake.update, revised)
    assign_goal = store_mod.GoalStore.assign_goal

    def assigned(self, p, goal_id, *rest):
        found = assign_goal(self, p, goal_id, *rest)
        with contextlib.suppress(Exception):
            approve(self, p.brain_id, goal_id)
        return found

    store_mod.GoalStore.assign_goal = assigned
    Intake._preapproved = True
