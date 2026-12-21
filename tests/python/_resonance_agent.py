"""Shared setup for the Resonance tests written from A1 on: Resonance is switched on per AGENT.

The M1 to M5 tests used to enable it by writing `<brain>/Naota/resonance.json`. That file is now
ignored, because Resonance runs only for a brain that has at least one enabled agent. The helpers
below repeat what a user does through the host (create the agent, enable it, hand it a goal,
switch it off), so the older tests keep checking exactly the same things.
"""

import contextlib
from pathlib import Path

import luot_dang_chay
import resonance_store as store_mod
import turn_context

SLUG = 'tro-ly-thu'

# GoalStore methods after which preapprove() presses Allow on the new deliverable path.
_GOAL_WRITERS = ('create', 'revise', 'assign_goal', 'drop_directive')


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
    return resonance_mod.apply_command(
        store, principal, goal_id, 'approve_scope', command, _brain_id(brain)
    )


def _with_auto_approve(original, method_name):
    """Wrap a GoalStore writer so the user's Allow follows it; a failed approve is ignored."""

    def wrapper(self, p, *args, **kw):
        result = original(self, p, *args, **kw)
        goal = result[0] if method_name == 'create' else result
        with contextlib.suppress(Exception):
            approve(self, p.brain_id, goal.id)
        return result

    return wrapper


def preapprove():
    """Let every goal path be used at once, which is what the tests from before A4 assume.

    From A4 on a new deliverable path waits for the user's permission (D1). This patches GoalStore
    so that the user "presses Allow" right after each create, revise, assign or directive drop, for
    every store in the process, reopened ones too. The chat turn that creates a goal still gets no
    permission, since the new root appears after that turn's snapshot was taken, so the
    permission-order rule is still tested for real.
    """
    goal_store = store_mod.GoalStore
    if not getattr(goal_store, '_preapproved', False):
        for method_name in _GOAL_WRITERS:
            patched = _with_auto_approve(getattr(goal_store, method_name), method_name)
            setattr(goal_store, method_name, patched)
        goal_store._preapproved = True
