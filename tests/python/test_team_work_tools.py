"""In a team job, Work and Help steps use the member's own toolkit; chat replies remain text only.

    python tests/run.py team_work_tools

Requirement: a team needs the full set of permissions to get work done. The test goes through the
REAL engines of main.py (`team_engines.Engines`; only the provider's own engine is swapped for a
fake one) and real SQLite stores in a temp folder. No model is ever called.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, contextlib, os, tempfile
from pathlib import Path
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-team-tools-')
TEMP = Path(tempfile.mkdtemp(prefix='naota-team-tools-w-'))

import main, aux_engine, sessions, task_store, team_engines, team_host, team_prompts  # noqa: E402
import _team_harness as TR  # noqa: E402
import _team_harness as team_store  # noqa: E402

MAIN_CARD = ('anthropic-cli', '')

failed = []


def check(label, passed, info=''):
    tail = f'  {str(info)[:400]}' if info and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + tail)
    if not passed:
        failed.append(label)


def member(slug, name):
    return {
        'slug': slug,
        'name': name,
        'system': f'You are {name}.',
        'model': '',
        'model_provider': '',
    }


INFO = {'agent-one': member('one', 'One'), 'agent-two': member('two', 'Two')}


def ident(root, key):
    """Stands in for main._team_agent_info: the fixed card of a known agent, None otherwise."""
    return INFO[key] if key in INFO else None


class Engine:
    def __init__(self, events):
        self.events = events
        self.prompts = []

    def is_available(self):
        return True

    async def query(self, prompt):
        self.prompts.append(prompt)
        for event in self.events:
            yield event


made = 0


def world(label, engine_for=None, work_mode='full', work_dir=None):
    """Without `engine_for` the runner gets the engine ports of main.py. work_mode 'full': these cases check the private-chat permission level, which the owner picks
    (`teams.work_mode`); test_team_gate_factory_0207.py covers the gated default."""
    global made
    made += 1
    folder = TEMP / f'{made:02d}-{label}'
    agents = folder / 'agents'
    agents.mkdir(parents=True)
    for info in INFO.values():
        card = f'---\nname: {info["name"]}\nrole: Helper\n---\n'
        (agents / f'{info["slug"]}.md').write_text(card, encoding='utf-8', newline='\n')
    chats = sessions.SessionStore(db_path=folder / 'chat.db')
    tasks = task_store.TaskStore(folder / 'kanban.sqlite3')
    teams = team_store.TeamStore(folder / 'team.sqlite3')
    team_id = add_team(teams, chats, folder, label)
    if work_mode:
        teams.set_work_mode(team_id, work_mode)
    runner = TR.TeamRunner(
        teams=teams,
        tasks=tasks,
        sessions=chats,
        engine_for=engine_for,
        agent_info=ident,
        work_dir=work_dir or main._team_pinned_cwd,
    )
    if engine_for is None:
        for port, value in team_host.room_ports(runner.api).items():
            setattr(runner.room.kit.ports, port, value)
    return runner, teams, tasks, chats, teams.get(team_id), folder


def add_team(teams, chats, folder, label):
    team_id = team_store.new_team_id()
    chat_id = chats.create_session(brain=str(folder), channel=f'team:{team_id}')
    teams.create_team(str(folder), label, '', chat_id, team_id=team_id)
    for key, info in INFO.items():
        teams.add_member(team_id, key, info['slug'])
    teams.set_leader(team_id, 'agent-one')
    return team_id


TOOL_RUN = [
    {'type': 'tool_call', 'name': 'Write', 'input': {'file_path': 'web/index.html'}},
    {'type': 'tool_result', 'content': 'ok'},
    {'type': 'usage', 'input_tokens': 9, 'output_tokens': 4},
    {'type': 'final', 'content': 'Đã ghi web/index.html và deploy, link: https://x.pages.dev'},
]

# === the real engines: Work steps are made by build_tools with the member's toolkit
text_builds, tool_builds = [], []


def fake_text_engine(provider, model, sandbox, tag, settings):
    text_builds.append(sandbox)
    return Engine(TOOL_RUN), True


def fake_with_tools(engines, provider, model, shell, tag, settings, level):
    tool_builds.append({'base': shell, 'mode': level, 'provider': provider})
    return Engine(TOOL_RUN)


def fake_engines(*more, allowed=True):
    """Swap the provider engines and clear the records; `allowed` lifts the guard against real engines."""
    text_builds.clear()
    tool_builds.clear()
    stack = contextlib.ExitStack()
    stack.enter_context(patch.object(main, '_team_agent_info', side_effect=ident))
    stack.enter_context(patch.dict(os.environ, {'NAOTA_NO_REAL_TEAM_ENGINE': '0' if allowed else '1'}))
    stack.enter_context(patch.object(team_engines.Engines, 'main', lambda self: MAIN_CARD))
    stack.enter_context(patch.object(team_engines, 'text_engine', fake_text_engine))
    stack.enter_context(patch.object(team_engines.Engines, '_with_tools', fake_with_tools))
    for extra in more:
        stack.enter_context(extra)
    return stack


def brain_of(team):
    return Path(main._brain_root(team['brain_id'])).resolve()


def one_job(runner, team, text, msg_id):
    job = runner.submit(
        team['team_id'], text, mentions=['agent-two'], as_job=True, client_msg_id=msg_id
    )
    asyncio.run(runner.dispatch_once())
    return job['task_id']


runner, teams, tasks, chats, team, folder = world('work')
with fake_engines():
    job = one_job(runner, team, 'Làm trang bán hàng rồi deploy', 'w1')
task = tasks.get_task(job)
check(
    'a Work step that uses tools and ends with a final closes the job',
    task['status'] == 'done' and 'pages.dev' in (task['result'] or ''),
    task,
)
check(
    'the Work step came from build_tools, never the text-only build',
    len(tool_builds) >= 1 and text_builds == [],
    (len(tool_builds), len(text_builds)),
)
base = tool_builds[0]['base'] if tool_builds else None
check(
    'the tool engine works in the brain (no pinned folder), just like a private chat',
    base is not None and Path(base.cwd).resolve() == brain_of(team),
    getattr(base, 'cwd', None),
)
check(
    'the tool engine has the hub at the private-chat level (full) and knows its brain',
    base is not None
    and base.naota_mode == 'full'
    and tool_builds[0]['mode'] == 'full'
    and Path(base.naota_vault).resolve() == brain_of(team)
    and not getattr(base, 'allowed_tools', None),
    (getattr(base, 'naota_mode', None), getattr(base, 'allowed_tools', None)),
)
check(
    'the tool engine is not the empty team sandbox',
    base is not None and 'team_cwd' not in str(base.cwd),
)
prompt = (base.system_prompt or '') if base is not None else ''
check(
    'the Work prompt has the tool note and not the text-only note',
    base is not None and team_prompts.WITH_TOOLS in prompt and team_prompts.NO_TOOLS not in prompt,
)
turns = teams.turns(team['team_id'])
work_turns = [(x['role'], x['status'], x['tokens_in']) for x in turns if x['role'] == 'work']
check(
    'the Work turn is closed as ok with its token count', work_turns == [('work', 'ok', 9)], turns
)

# With a pinned working folder the Work step runs inside it.
runner, teams, tasks, chats, team, folder = world('folder')
project = folder / 'du-an'
(project / 'web').mkdir(parents=True)
pin = patch.object(main.coding_store, 'cwd_cua_phien', side_effect=lambda sid: str(project))
with fake_engines(pin):
    job = one_job(runner, team, 'Sửa trang', 'f1')
check(
    'with a pinned folder the Work step runs in it while files still belong to the brain',
    tool_builds
    and Path(tool_builds[0]['base'].cwd) == project
    and Path(tool_builds[0]['base'].naota_vault).resolve() == brain_of(team),
    [getattr(x['base'], 'cwd', None) for x in tool_builds],
)

# Chat replies remain text only: made by the text-only builder, and a tool call breaks the turn.
runner, teams, tasks, chats, team, folder = world('reply')
with fake_engines():
    outs = asyncio.run(
        runner.run_replies(runner.submit(team['team_id'], 'Chào', client_msg_id='r1'))
    )
check('a chat reply comes from the text-only build', text_builds and tool_builds == [])
check(
    'a chat reply that calls a tool is still an error (text only)',
    [out['status'] for out in outs] == ['error'],
    outs,
)
check(
    'the chat reply engine sits in the empty sandbox, not the brain',
    text_builds and 'team_cwd' in str(text_builds[0].cwd),
    getattr(text_builds[0], 'cwd', None) if text_builds else None,
)

# Test guard: with the switch on, not even a builder gets to run.
runner, teams, tasks, chats, team, folder = world('guard')
with fake_engines(allowed=False):
    job = one_job(runner, team, 'Làm', 'g1')
check(
    'NAOTA_NO_REAL_TEAM_ENGINE also blocks a real tool engine (job blocked, nothing built)',
    tasks.get_task(job)['status'] == 'team_blocked' and not tool_builds,
    tasks.get_task(job),
)


# === team_engines: which providers do tool turns, and how they are built
real = main._TEAM_API.room.turns.runner
engines = main._TEAM_API.room.kit.ports.engines
grok_member = {'model': 'grok-4', 'provider': 'grok-cli'}
ready = patch.object(aux_engine, 'availability', return_value=(True, ''))
claude_main = patch.object(team_engines.Engines, 'main', lambda self: MAIN_CARD)
with ready, claude_main:
    with_tools, text_only = real.choose(grok_member, True), real.choose(grok_member, False)
check(
    'a tool turn leaves a Grok Build member on Grok Build',
    (with_tools.provider, with_tools.model, with_tools.notes) == ('grok-cli', 'grok-4', []),
    with_tools,
)
check(
    'a text turn still moves Grok Build to the main model (text-only contract), and says so',
    text_only.provider == 'anthropic-cli' and 'grok-4' in ' '.join(text_only.notes),
    text_only,
)

brain_folder = str(TEMP / 'brain')
os.makedirs(brain_folder, exist_ok=True)
allowed = patch.dict(os.environ, {'NAOTA_NO_REAL_TEAM_ENGINE': '0'})


def tool_engine(provider, model):
    """A tool engine as a full-mode step gets it; constructing it calls no model."""
    with patch('claude_cli.find_claude_cli', return_value='claude'):  # the machine may have no Claude
        return engines.build_tools(provider, model, 'SYS', 't', cwd=brain_folder, brain=brain_folder).engine


with ready, allowed:
    claude = tool_engine('anthropic-cli', 'claude-x')
check(
    "Claude: Claude Code itself, with the member's model and prompt, in the step's folder",
    type(claude) is type(main.claude_engine(tag='t'))
    and (claude.model, claude.system_prompt, claude.tag) == ('claude-x', 'SYS', 't')
    and Path(claude.cwd) == Path(brain_folder),
    vars(claude),
)
with ready, allowed, patch.object(aux_engine, 'api_key_for', return_value='test-key'):
    built = tool_engine('openrouter', 'm')
check(
    'an API: a tool-calling API engine on the brain at the full level',
    isinstance(built, aux_engine._ApiAuxEngine)
    and not getattr(built, 'no_tools', False)
    and built.naota_mode == 'full'
    and Path(built.vault_root) == Path(brain_folder),
    vars(built),
)
codex_calls = []


def codex_spy(spec, base, level, tag, profile):
    codex_calls.append((spec, level, profile))
    return Engine(TOOL_RUN)


with (
    ready,
    allowed,
    patch.object(aux_engine, '_build_codex', codex_spy),
    patch.object(main.openai_oauth, 'write_codex_auth', return_value=None),
):
    tool_engine('openai-oauth', 'gpt')
check(
    'Codex: the background Codex builder, given the Naota hub profile and the level',
    codex_calls
    and codex_calls[0][1:] == ('full', main._write_codex_profile)
    and codex_calls[0][0]['model'] == 'gpt',
    codex_calls,
)
with allowed, patch.object(aux_engine, 'availability', return_value=(False, 'chưa đăng nhập')):
    try:
        tool_engine('openai-oauth', 'gpt')
        reason = None
    except team_engines.EngineUnavailable as ex:
        reason = str(ex)
check(
    'a provider that is not ready explains why (no quiet fallback)',
    reason == 'Không dựng được engine: chưa đăng nhập',
    reason,
)


# === runner: tool turns of one team wait for each other
class Overlap:
    def __init__(self):
        self.live = self.peak = 0
        self.roles = []

    def engine_for(self, team, key, role):
        async def turn(req):
            self.roles.append((role, bool(req.get('tool_turn'))))
            self.live += 1
            if self.live > self.peak:
                self.peak = self.live
            await asyncio.sleep(0.15)  # long enough for a second turn to start if one may
            self.live -= 1
            return {'text': f'{key} xong'}

        return 'fake', 'fake', turn


def two_jobs(label, slots=None, own_folders=False):
    """Two teams in the SAME brain with one job each; the pool runs them next to each other (each
    team already runs one job at a time)."""
    watch = Overlap()

    def folder_of(row):
        # every team has pinned a working folder of its own
        own = TEMP / f"{label}-{row['team_id']}"
        own.mkdir(exist_ok=True)
        return str(own)

    runner, teams, tasks, chats, team, folder = world(
        label, engine_for=watch.engine_for, work_dir=folder_of if own_folders else None
    )
    second = add_team(teams, chats, folder, label + '-2')
    teams.set_work_mode(second, 'full')
    # Distinct members, because a member already runs one turn at a time (its busy lock); the lock
    # under test here is the one on the brain.
    for i, (team_id, who) in enumerate([(team['team_id'], 'agent-two'), (second, 'agent-one')]):
        runner.submit(
            team_id, f'Việc {i}', mentions=[who], as_job=True, client_msg_id=f'{label}{i}'
        )
    with patch.dict(os.environ, {'NAOTA_TEAM_TOOL_SLOTS': str(slots)} if slots else {}):
        asyncio.run(runner.dispatch_once())
    return watch


# Tool slots go by working folder (the pinned one, else the brain).
default = two_jobs('slots-default')
single = two_jobs('slots-one', slots=1)
separate = two_jobs('slots-one-own-folders', slots=1, own_folders=True)
check(
    'by default, Work steps of two teams in one brain run at the same time',
    default.peak == 2,
    (default.peak, default.roles),
)
check(
    'with one slot (NAOTA_TEAM_TOOL_SLOTS=1), Work steps in one folder run one after another',
    single.peak == 1 and len(single.roles) >= 2,
    (single.peak, single.roles),
)
check(
    'with one slot but a pinned folder per team, they still run at the same time',
    separate.peak == 2,
    (separate.peak, separate.roles),
)
tool_turns = [tool_turn for role, tool_turn in single.roles if role == 'work']
check('both Work steps were tool turns', all(tool_turns) and len(tool_turns) >= 2, single.roles)

LONG_DASHES = (chr(0x2014), chr(0x2013))
for path in sorted((ROOT / 'server').glob('team_*.py')):
    source = path.read_text(encoding='utf-8')
    check(f'{path.name} has no long dash', not any(dash in source for dash in LONG_DASHES))

print()
print(('FAIL - ' + str(len(failed)) + ' check(s)') if failed else 'PASS - test_team_work_tools')
raise SystemExit(1 if failed else 0)
