"""Host hooks of the improvement system and of learning from chat.

The improvement_*.py modules keep their own logic and storage; they reach the rest of Naota
through hooks main.py hands them when it registers their routes. Those hooks live here: which
store to read or write, which brain and assistant a request names, which engine answers a
text-only question, which skills a run must leave alone, the services behind activation,
canaries, routing, bundles, team trials and governance, and the AutoLearner that lets skills,
assistants and workflows learn from real mistakes in chat.

What rebinds a module-level service with `global` (the owner trial, experiment and candidate
services and their shutdown) stays in main.py. main.py hands its namespace over in `wire()` and
every main-family name is read through `host` when it is used, so a test that replaces
`main.<name>` (`_reply_policy_sandbox_engine`, `_team_agent_info`, `BRAINS_DIR`...) reaches the
code here too.
"""
import asyncio
import json
import os
import secrets
import sys
import threading
from pathlib import Path

import aux_engine
import claude_cli
import config as cfgmod
import default_brain
import improvement_activation
import improvement_api
import resonance_store
import skill_router
import team_engines
from team_engine import Reader
from team_host import MainNames

host = MainNames()

TEXT_TIMEOUT_S = 300   # a hung engine must not hold a run forever
SOLVE_PROMPT = ('You are a Naota assistant. Follow the skill below exactly.\n\n'
                '<skill>\n{skill}\n</skill>\n\n'
                'Answer only in the format the skill asks for.')
IMPROVE_PROMPT = ("You improve skills for the Naota assistant. "
                  "Keep the skill's language and style.")
# The parts of a team job's acceptance criteria both arms of a team trial are judged on.
CONTRACT_FIELDS = ('criteria', 'expected_outputs', 'fix_rounds')
LEARNING_KINDS = ('skill', 'agent', 'workflow')

# Lazily built services, one per process: [service | None], each behind its own lock.
LOOP_RUNS = [None]
LOOP_RUNS_LOCK = threading.Lock()
AUTO_LEARNER = [None]
AUTO_LEARNER_LOCK = threading.Lock()
# Set while a learning step runs on a worker thread: [bool].
AUTO_LEARNING_BUSY = [False]


def wire(namespace):
    """Read main.py's names from `namespace` (its globals()) from now on."""
    host.names = namespace


def _auto_learning():
    import auto_learning   # loaded on first use, not at startup
    return auto_learning


def _improvement_agent():
    import improvement_agent
    return improvement_agent


def _improvement_store():
    import improvement_store
    return improvement_store


def _state_dir():
    return Path(cfgmod.STATE_DIR)


def _packs_state():
    return _state_dir() / 'packs-state'


def _settings():
    return cfgmod.read_settings() or {}


# ---- stores ----

def revision_blobs():
    return host.RevisionBlobs(_state_dir() / 'improvement')


def write_store():
    return host.ImprovementStore(host._resonance_store(), host._improvement_revision_blobs())


def read_store():
    """The improvement store if its database exists; None otherwise (nothing gets created)."""
    return host._read_improvement_existing(_state_dir() / 'resonance.sqlite3',
                                           host._improvement_revision_blobs())


def strict_brain(value):
    return improvement_api.strict_brain(
        value, default_root=default_brain.path(host.BRAINS_DIR), brains_root=Path(host.BRAINS_DIR))


def activation_agent(root, slug):
    """The identity of an assistant whose file lives in this brain ('' for anything else); it is
    registered when it has none yet."""
    in_brain = skill_router.valid_file_slug(slug) and (host._agents_dir(root) / f'{slug}.md').is_file()
    return (host._agent_jobs_key(root, slug, register=True) or '') if in_brain else ''


# ---- team trials (M7) ----

def read_team(root, team_id):
    """(team, members) of an active team of this brain, for an M7 pin; any other team is
    unavailable."""
    teams = host._TEAM_API.teams() if host._TEAM_API.exists() else None
    team = teams.get(team_id) if teams is not None else None
    if not team or team.get('brain_id') != root or team.get('status') != 'active':
        raise PermissionError('team_unavailable')
    members = teams.members(team_id)
    return team, members


def team_contract(root, team_id, task_id):
    """Hash of the named job's acceptance criteria: the contract both arms of a
    trial are judged on."""
    criteria = host._TEAM_API.acceptance.contract_of(task_id)
    if not criteria or criteria.get('team_id') != team_id:
        raise PermissionError('team_task_unavailable')
    return _improvement_store()._hash({field: criteria.get(field) for field in CONTRACT_FIELDS})


def engine_spec(model, provider, settings):
    """The engine a text turn of the team would pick for this model, falling back to the main one."""
    note, main = '', host._effective_main(settings)
    if model:
        card = host._agent_model_provider(model, provider or '')
        own = {'provider': card, 'model': model, 'source': 'agent', 'note': ''}
        ready, why = (aux_engine.availability(own, settings) if team_engines.text_only_supported(card)
                      else (False, 'chưa chạy được lượt nhóm chỉ chữ (còn công cụ native không tắt riêng được)'))
        if ready:
            return own
        note = (f"Model riêng của trợ lý ({card}) chưa dùng được: {str(why or '').strip().rstrip('.')}. "
                'Lượt này chạy bằng model chính.')
    return {'provider': main.get('provider') or aux_engine.CLAUDE, 'model': main.get('model') or '',
            'source': 'main', 'note': note}


def text_only_engine(spec, sandbox, tag, settings):
    engine, locked = team_engines.text_engine(spec['provider'], spec.get('model') or '', sandbox, tag, settings)
    if not locked:
        raise team_engines.EngineUnavailable('engine Claude không có cổng chặn công cụ')
    return engine


def main_spec(settings):
    return engine_spec('', '', settings)


def _granted_skill_hashes(root, granted):
    hashes = {}
    for name in (str(item) for item in granted):
        asset = skill_router.read_skill_asset(Path(root), name)
        hashes[name] = asset.content_hash if asset else ''
    return hashes


def team_member(root, agent_key):
    """What the team runner really runs for one member (M7 pin): hashes of the assistant file and
    of the owner rules, the procedure overlay on the team surface, each granted skill's content
    hash, and the provider and model `_team_engine_for` would choose (main-model fallback
    included). The whole prompt is not hashed because its lessons keep growing."""
    info = host._team_agent_info(root, agent_key)
    agent_file = host._agent_md_path(root, info.get('slug') or '') if info else None
    if agent_file is None:
        return None
    slug = info['slug']
    agent_text = agent_file.read_text(encoding='utf-8')
    memory_file = host._brain_memory_dir(root) / 'agents' / slug / 'MEMORY.md'
    memory_text = memory_file.read_text(encoding='utf-8') if memory_file.is_file() else ''
    granted = (host._read_md(agent_file)[0] or {}).get('skills') or []
    skills = _granted_skill_hashes(root, granted)
    picked = engine_spec(info.get('model') or '', info.get('model_provider') or '',
                         cfgmod.read_settings() or {})
    return {
        'slug': slug,
        'agent_hash': _improvement_store()._hash(agent_text),
        'owner_rules_hash': _improvement_agent().owner_rules_hash(agent_text, memory_text),
        'procedure': host._agent_overlay(root, slug, 'team', agent_key)[0],
        'skills': skills,
        'provider': picked.get('provider') or '',
        'model': picked.get('model') or '',
        'reasoning': info.get('reasoning') or '',
    }


# ---- text-only engine calls ----

def text_call(system, prompt, tag, spec=None):
    """One text-only answer from the brain's selected engine (or from `spec`): an empty folder,
    no MCP, every tool refused, the sandbox judges and text-only team turns use. Works with any
    provider already set up."""
    settings = _settings()
    sandbox = host._reply_policy_sandbox_engine(system, tag, cwd_name='improvement_loop_cwd',
                                                bare=False)
    engine = text_only_engine(spec or main_spec(settings), sandbox, tag, settings)
    effort = (settings.get('model') or {}).get('reasoning') or host.AGENT_REASONING_DEFAULT
    question = host._team_reasoning(engine, effort, prompt)

    async def answer():
        collected = Reader()
        async for event in engine.query(question):
            collected.feed(event)
        result = collected.answer()[0]
        if not result.ok or collected.tools:
            raise RuntimeError(result.error or result.kind or 'engine gọi công cụ trong lượt chỉ chữ')
        return result.text

    async def within_limit():
        try:
            return await asyncio.wait_for(answer(), timeout=TEXT_TIMEOUT_S)
        except asyncio.TimeoutError:
            # stop the engine processes this call started before giving up
            await asyncio.to_thread(claude_cli.cancel_all, tag)
            raise

    return asyncio.run(within_limit())


def probe(spec, tag, settings):
    """Build (and drop) a text-only engine, so one that cannot run fails before any run starts."""
    sandbox = host._reply_policy_sandbox_engine('probe', tag, cwd_name='improvement_loop_cwd')
    try:
        text_only_engine(spec, sandbox, tag, settings)
    except team_engines.EngineUnavailable as refusal:
        raise PermissionError(f'engine_unavailable: {refusal}') from None


def loop_engines(root):
    """(solve, improve) for one self-learning run on the brain's selected engine, text only. It
    raises before any run when that engine has no text-only answer (Grok Build, Antigravity), so
    no made-up verdict is reported."""
    settings = _settings()
    probe(main_spec(settings), 'improvement-loop-probe', settings)

    def solve_with(skill, prompt):
        system = SOLVE_PROMPT.replace('{skill}', skill)
        tag = host._improvement_run_tag('improvement-loop-solve-')
        return host._improvement_text_call(system, prompt, tag)

    def improve_with(instructions):
        tag = host._improvement_run_tag('improvement-loop-improve-')
        return host._improvement_text_call(IMPROVE_PROMPT, instructions, tag)

    return solve_with, improve_with


def skill_protected(root, slug):
    """System and pack skills belong to their maintainers: a run may read them but never applies
    a change to them. A skill whose owner cannot be told counts as protected."""
    from improvement_assets import capture_source
    from system_sync import is_system_skill
    if is_system_skill(slug):
        return True
    try:
        capture_source(Path(root), 'skill', slug, pack_state_dir=_packs_state())
    except Exception:  # noqa: BLE001 - unknown ownership counts as not ours
        return True
    return False


def loop_runs():
    """The one LoopRuns service, built under a lock so two first requests cannot start two."""
    with LOOP_RUNS_LOCK:
        if LOOP_RUNS[0] is None:
            import improvement_loop_runs
            LOOP_RUNS[0] = improvement_loop_runs.LoopRuns(
                _state_dir(), engines=loop_engines, protected=skill_protected)
        return LOOP_RUNS[0]


# ---- learning from chat: skills, assistants and workflows learn from real mistakes ----

def principal(root):
    return resonance_store.Principal('owner', 'owner', str(Path(root).resolve(strict=True)))


def learning_allowed(root):
    """Learning follows the brain's improvement policy, where mode "off" stops it. With no schema
    yet the default (on) applies; a policy that cannot be read means no learning."""
    try:
        db = host._improvement_read_store()
        if db is None:
            return True
        return db.get_policy(principal(root)).get('mode') != 'off'
    except Exception as exc:  # noqa: BLE001
        host._report_failure('auto-learning policy', exc)
        return False


def _background_model(settings):
    """The background model the Models page sets for "tự học", when it is available and can
    answer text-only; None otherwise."""
    spec = aux_engine.read_spec(settings, tag='auto-learning')
    if not team_engines.text_only_supported(spec.get('provider')):
        return None
    if not aux_engine.availability(spec, settings)[0]:
        return None
    return {'provider': spec['provider'], 'model': spec.get('model') or '', 'source': 'aux',
            'note': ''}


def learning_spec():
    """Learning runs on the brain's selected engine (None: `text_call` picks it). When that engine
    has no text-only path (Grok Build, Antigravity) the background model set for "tự học" is used,
    so nobody has to change a setting."""
    settings = _settings()
    if team_engines.text_only_supported(host._effective_main(settings).get('provider')):
        return None
    return _background_model(settings)


def background_spec():
    """Judging, writing cases, grading and drafting revisions use the background model ("Mô hình
    nền", the one the Models page sets for loops, Kanban and learning); when it cannot answer
    text-only, the learning engine instead."""
    return _background_model(_settings()) or learning_spec()


def learning_engine_ready(root):
    spec = learning_spec()
    if spec is None:
        loop_engines(root)  # raises engine_unavailable when the main engine has no text-only path
        return
    probe(spec, 'auto-learning-probe', _settings())


def learning_settings(root):
    """The "Tự học" page drives learning from chat: on or off, write mode, and the Skill / Agent /
    Workflow switches."""
    saved = host.learn_feature.read_config()
    switches = saved.get('capabilities') or {}
    return {'enabled': bool(saved.get('enabled')), 'mode': str(saved.get('mode') or 'auto'),
            'kinds': {kind for kind in LEARNING_KINDS if switches.get(kind)}}


def agent_procedure(root, slug):
    """The assistant's live learned or owner procedure: text, overlay id, generation and surfaces;
    {} when it has none."""
    procedures = host._improvement_agents()
    owner = principal(root)
    agent_key = procedures.key(owner, slug)
    if not agent_key:
        return {}
    active = [item for item in procedures.overlays(owner, agent_key=agent_key)
              if item['state'] == 'active']
    if not active:
        return {}
    live = active[0]
    stored = procedures.procedure(owner, live['procedure_id'])
    if stored is None:
        raise _auto_learning().ConflictError('agent_procedure_unreadable')
    result = {'text': stored['text']}
    for field in ('overlay_id', 'procedure_id', 'generation', 'surfaces'):
        result[field] = live[field]
    return result


def _swap(root, slug, out_overlay, in_procedure, surfaces, tag):
    """Revert `out_overlay` (it may be {}) and apply `in_procedure` on `surfaces`. When the apply
    fails, the reverted overlay's procedure is applied again, so the assistant never ends up with
    none. Returns the new overlay."""
    procedures = host._improvement_agents()
    owner = principal(root)
    # Reverting has no policy gate but applying has, and a procedure written against older owner
    # rules cannot be applied: both are checked before anything changes, so nothing is lost
    # halfway.
    if not learning_allowed(root):
        raise PermissionError('improvement_disabled')
    rules = _improvement_agent().owner_rules_hash(*host._improvement_read_agent(root, slug))
    involved = [in_procedure] + ([out_overlay['procedure_id']] if out_overlay else [])
    for procedure_id in involved:
        stored = procedures.procedure(owner, procedure_id)
        if stored is None or stored['owner_rules_hash'] != rules:
            raise _auto_learning().ConflictError('agent_owner_rules_changed')
    if out_overlay:
        procedures.revert(owner, out_overlay['overlay_id'],
                          expected_generation=out_overlay['generation'],
                          event_key=f'auto-learn-revert-{tag}')
    try:
        return procedures.apply(owner, in_procedure, surfaces, owner_confirmed=True,
                                event_key=f'auto-learn-apply-{tag}')
    except Exception:
        if out_overlay:
            # bring the reverted procedure back so the assistant is never left without one
            procedures.apply(owner, out_overlay['procedure_id'], out_overlay['surfaces'],
                             owner_confirmed=True, event_key=f'auto-learn-putback-{tag}')
        raise


def agent_apply(root, slug, text, started_from):
    """Make a learned procedure the assistant's live overlay, on the surfaces the current one
    covered (all of them when there is none). The current one is reverted first and remembered for
    undo. If the owner changed the procedure while the run worked, nothing is applied. The owner
    allowed automatic learning, so the apply counts as confirmed."""
    current = agent_procedure(root, slug)
    origin = started_from or {}
    unchanged = all(current.get(field) == origin.get(field) for field in ('overlay_id', 'generation'))
    if not unchanged:
        raise _auto_learning().ConflictError('target_changed')
    tag = secrets.token_hex(8)
    staged = host._improvement_agents().stage(principal(root), slug, text, source='learn',
                                              event_key=f'auto-learn-stage-{tag}')
    surfaces = current.get('surfaces') or sorted(_improvement_agent().SURFACES)
    made = _swap(root, slug, current, staged['procedure_id'], surfaces, tag)
    return {'slug': slug, 'overlay_id': made['overlay_id'], 'procedure_id': staged['procedure_id'],
            'surfaces': surfaces, 'previous': current.get('procedure_id'),
            'previous_surfaces': current.get('surfaces')}


def agent_undo(root, info):
    """Go back to the procedure from before the learned one, or to none. When restoring fails the
    learned one stays live."""
    slug = info['slug']
    current = agent_procedure(root, slug)
    if current.get('overlay_id') != info['overlay_id']:
        raise _auto_learning().ConflictError('changed_since')
    tag = secrets.token_hex(8)
    before = info.get('previous')
    if not before:
        host._improvement_agents().revert(principal(root), info['overlay_id'],
                                          expected_generation=current['generation'],
                                          event_key=f'auto-learn-undo-{tag}')
        return
    _swap(root, slug, current, before, info.get('previous_surfaces') or current['surfaces'], tag)


def owner_reaction(session_id, message_id):
    """The owner's reaction on a private-chat message as one line ('' when there is none)."""
    try:
        found = host.get_store().dm_reaction_of(session_id, int(message_id))
    except Exception:  # noqa: BLE001
        return ''
    if not found:
        return ''
    reasons = ', '.join(str(item) for item in found.get('reasons') or [])
    comment = found.get('comment')
    return f"{found.get('value', '')} {reasons}" + (f' ({comment})' if comment else '')


def workflow_run(run_id):
    import workflow_runs
    if not run_id:
        return None
    run = workflow_runs.get_store().lay(run_id)
    if not run:
        return None
    steps = run.get('steps')
    if not isinstance(steps, list):
        steps = json.loads(run.get('steps_json') or '[]')
    return dict(run, steps=steps)


def agent_text(root, slug):
    agent_file = host._agent_md_path(root, slug)
    return '' if agent_file is None else agent_file.read_text(encoding='utf-8')


def auto_learner():
    with AUTO_LEARNER_LOCK:
        if AUTO_LEARNER[0] is None:
            AUTO_LEARNER[0] = _build_learner()
        return AUTO_LEARNER[0]


def _build_learner():
    """The process-wide AutoLearner with its host hooks. Called once, under AUTO_LEARNER_LOCK."""
    import auto_learning
    folder = _state_dir() / 'improvement'

    def ask(system, prompt):
        tag = host._improvement_run_tag('auto-learning-')
        return host._improvement_text_call(system, prompt, tag, learning_spec())

    def ask_background(system, prompt):
        tag = host._improvement_run_tag('auto-learning-bg-')
        return host._improvement_text_call(system, prompt, tag, background_spec())

    hooks = auto_learning.Host(
        text_call=ask, background_call=ask_background, engine_ready=learning_engine_ready,
        policy_on=learning_allowed, skill_protected=skill_protected,
        workflows_dir=host._workflows_dir, agent_text=agent_text, agent_procedure=agent_procedure,
        agent_apply=agent_apply, agent_undo=agent_undo, reaction=owner_reaction,
        workflow_run=workflow_run, backups=folder / 'auto-learning-backups',
        settings=learning_settings)
    learner = auto_learning.AutoLearner(auto_learning.Store(folder / 'auto_learning.sqlite3'), hooks)

    def note_use(root, session_id, slug):
        return AUTO_LEARNER[0].note_skill_use(host._brain_key(root), session_id, slug)

    auto_learning.SKILL_USE_HOOK[0] = note_use
    return learner


def note_tool(brain, conv_sid, event):
    """Claude Code loads skills itself (the Skill tool, or reading SKILL.md), so those loads never
    pass the hub; its tool events are noted here instead."""
    with host._failure_logged('auto-learning note'):  # learning never breaks a turn
        used = _auto_learning().skill_from_tool(event.get('name') or '', event.get('input') or {})
        if used:
            host._auto_learner().note_skill_use(host._brain_key(brain), conv_sid, used)


async def learning_tick():
    """Scheduler hook: one unit of learning work (judging a few turns, or one learning run) on a
    worker thread."""
    if AUTO_LEARNING_BUSY[0] or os.environ.get('NAOTA_AUTO_LEARNING_PAUSED') == '1':
        return
    if host._side_work_paused():   # the plan allowance is nearly used up: wait
        return
    AUTO_LEARNING_BUSY[0] = True
    try:
        await asyncio.to_thread(host._auto_learner().step)
    except Exception as exc:  # noqa: BLE001
        host._report_failure('auto-learning tick', exc)
    finally:
        AUTO_LEARNING_BUSY[0] = False


# ---- services behind the activation routes ----

def activations():
    return improvement_activation.Activations(host._improvement_write_store(),
                                              agent_key=activation_agent)


def canaries():
    import improvement_canary
    return improvement_canary.Canaries(host._improvement_activations())


def after_report(owner, report_id):
    # M3: a qualified final opens canaries only in scopes the owner granted; otherwise nothing
    return host._improvement_canaries().auto_apply_for_report(owner, report_id)


def suspend_skill(brain, slug):
    """A disabled or deleted skill invalidates its applied overlays at once, so turning it on
    again revives none. Bookkeeping must never fail the skill toggle."""
    try:
        root = str(Path(host._brain_root(brain)).resolve(strict=True))
        if host._improvement_read_store() is not None:
            owner = resonance_store.Principal('owner', 'owner', root)
            host._improvement_activations().suspend_source(owner, slug)
    except Exception as exc:  # noqa: BLE001
        line = f'[improvement activation] suspend {slug}: {type(exc).__name__}: {exc}'
        print(line, file=sys.stderr)


def routing():
    import improvement_routing
    return improvement_routing.Routing(host._improvement_write_store(),
                                       registry=host._CAPABILITY_REGISTRY)


def bundles():
    import improvement_bundle
    store = host._improvement_write_store()
    return improvement_bundle.Bundles(store, activations=host._improvement_activations(),
                                      procedures=host._improvement_agents())


def team_trials():
    import improvement_team
    return improvement_team.TeamTrials(host._improvement_write_store(), read_team=read_team,
                                       member_info=host._improvement_team_member,
                                       contract=team_contract)


def recipe_transfers():
    import improvement_team
    return improvement_team.RecipeTransfers(host._improvement_write_store())


def governance():
    import improvement_library
    store = host._improvement_write_store()
    return improvement_library.Governance(
        store, activations=host._improvement_activations(), procedures=host._improvement_agents(),
        routing=host._improvement_routing(), bundles=host._improvement_bundles(),
        canaries=host._improvement_canaries())


def imports():
    import improvement_library
    return improvement_library.Imports(host._improvement_write_store())


def export(owner, ids):
    import improvement_library
    store = host._improvement_write_store()
    return improvement_library.export_procedures(store, owner, ids, version=host._read_version())


async def drain_close(finish):
    """Run `finish()` as its own task and wait for it through `_drain`, so a cancelled shutdown
    still lets it end; the cancellation, or the task's own error, is raised afterwards."""
    from improvement_trial_runner import _drain as drain
    task = asyncio.create_task(finish())
    outcomes, cancelled = await drain(asyncio.gather(task, return_exceptions=True))
    if cancelled:
        raise cancelled
    if isinstance(outcomes[0], BaseException):
        raise outcomes[0]


# ---- the deps of each improvement route group, built where main.py registers the group ----
# Every hook is main.py's name as it is when the deps are built, as the keyword lists main.py
# used to spell out took them.

# The owner-guarded store hooks the trial, candidate and experiment routes share: field: name.
_STORE_HOOKS = {
    'read_store': '_improvement_read_store',
    'write_store': '_improvement_write_store',
    'resolve_brain': '_improvement_strict_brain',
    'owner_session': '_doi_phien_that',
}
_ACTIVATION_HOOKS = {
    'activations': '_improvement_activations', 'canaries': '_improvement_canaries',
    'routing': '_improvement_routing', 'agents': '_improvement_agents',
    'bundles': '_improvement_bundles', 'team_trials': '_improvement_team_trials',
    'recipe_transfers': '_improvement_recipe_transfers',
    'governance': '_improvement_governance', 'imports': '_improvement_imports',
    'loop_runs': '_improvement_loop_runs', 'auto_learning': '_auto_learner',
    'export': '_improvement_export', 'review_proposals': '_agent_review_proposals',
}


def _taken(table, *fields):
    """main.py's hooks for `fields` (all of `table` when none are named)."""
    return {field: getattr(host, table[field]) for field in (fields or table)}


def api_deps(deps_type):
    """improvement_api.ImprovementApiDeps: the status routes, with no owner-session hook."""
    def registered_key(root, slug):
        return host._agent_jobs_key(root, slug, register=True)

    hooks = _taken(_STORE_HOOKS, 'read_store', 'write_store', 'resolve_brain')
    return deps_type(**hooks, agent_key=registered_key)


def activation_api_deps(deps_type):
    """improvement_activation_api.ActivationApiDeps: the M2E manual activation routes."""
    hooks = _taken(_STORE_HOOKS, 'read_store', 'owner_session', 'resolve_brain')
    return deps_type(**hooks, **_taken(_ACTIVATION_HOOKS))


def trial_api_deps(deps_type):
    """improvement_trial_api.TrialApiDeps: owner trials, on main.py's lazy service."""
    return deps_type(**_taken(_STORE_HOOKS), capture_host=host._improvement_trial_host,
                     service=host._improvement_trial_service,
                     active_service=host._improvement_trial_active_service)


def candidate_api_deps(deps_type):
    """improvement_candidate_api.CandidateApiDeps: writing skill candidates."""
    return deps_type(**_taken(_STORE_HOOKS), operations=host._improvement_candidate_operations,
                     pack_state_dir=_packs_state)


def experiment_api_deps(deps_type):
    """improvement_experiment_api.ExperimentApiDeps: experiment history and its writes."""
    return deps_type(**_taken(_STORE_HOOKS), service=host._improvement_experiment_service,
                     after_report=host._improvement_after_report)


def configure_activation():
    """Point the activation resolver at the resonance database and the revision blobs; main.py
    calls this right before it registers the activation routes."""
    improvement_activation.configure(_state_dir() / 'resonance.sqlite3', host._improvement_revision_blobs())


def new_experiment_service(trials):
    """The experiment service over the owner trial service `trials`, its skill candidates kept in
    the packs-state folder. main.py builds it lazily, under its lock."""
    from improvement_comparison_plans import ExperimentPlans
    from improvement_experiment_service import ExperimentService
    from improvement_skill_candidates import SkillCandidates
    candidates = SkillCandidates(trials.assets, pack_state_dir=_packs_state())
    return ExperimentService(ExperimentPlans(trials.host, candidates), trials)
