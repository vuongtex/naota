"""The real engines behind team turns: which card can run, how one is built, plan accounts, usage and lessons.

`team_engine.ModelRunner` decides and runs; everything here only knows this server's engines. The names of main.py
are read through `host` (`team_host.MainNames`) at call time, so a test that replaces one reaches this code too.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import os
import time
import uuid

import agent_lessons
import agent_rules
import aux_engine
import claude_cli
import config as cfgmod
import limit_glue
import localefmt
import mcp_hub
import openai_oauth
import plan_accounts
import routing_book
import steer_inbox
import team_gate
import turn_context
import usage_store
from team_engine import SUBSCRIPTIONS
from team_kit import log

CLAUDE, CODEX = aux_engine.CLAUDE, aux_engine.CODEX
TOOL_CARDS = (CLAUDE, CODEX, aux_engine.GROK_CLI, aux_engine.ANTIGRAVITY)
WORK_MODE = 'full'  # a step with tools runs at the level of a private chat with that assistant
NO_ENGINE = 'NAOTA_NO_REAL_TEAM_ENGINE: không dựng engine nhóm thật'


class EngineUnavailable(RuntimeError):
    """No engine could be built, so no model was called; the sentence is for the owner."""


class EngineFailed(RuntimeError):
    """The model was called and gave no usable answer."""

    def __init__(self, answer):
        super().__init__(answer.error or answer.kind or 'engine')
        self.kind, self.detail, self.team_tool_calls = answer.kind, answer.error, answer.tools


def is_api(provider):
    return provider in aux_engine.API_PROVIDERS


def text_only_supported(provider):
    """Cards that can be shut to text only: Claude (a gate), Codex (its text-only recipe), API engines."""
    return provider in (CLAUDE, CODEX) or is_api(provider)


def tools_supported(provider):
    return provider in TOOL_CARDS or is_api(provider)


def text_engine(provider, model, sandbox, tag, settings):
    """`(engine, locked)`: a text-only engine. `sandbox` is the caller's shut-in Claude engine (empty folder, no MCP,
    a gate refusing every tool); other cards borrow its prompt and folder."""
    if provider == CLAUDE:
        sandbox.model = model or None
        return sandbox, bool(getattr(sandbox, 'allowed_tools', None))
    if not text_only_supported(provider):
        raise EngineUnavailable(localefmt.chu(
            '{p} chưa chạy được lượt nhóm chỉ chữ (còn công cụ native không tắt riêng cho lượt này được). Đổi model '
            'của trợ lý ở trang Cộng sự sang Claude, ChatGPT (Codex) hay một model API',
            '{p} cannot run text-only team turns (some of its own tools cannot be switched off). Switch this '
            'assistant to Claude, ChatGPT (Codex) or an API model on the Partners page', p=provider))
    _require_ready(provider, model, settings)
    prompt = getattr(sandbox, 'system_prompt', None)
    if provider == CODEX:
        engine = claude_cli.codex_text_only(claude_cli.CodexCLI(
            cwd=getattr(sandbox, 'cwd', None), tag=tag, model=model or None, instructions=prompt))
        return engine, claude_cli.codex_is_text_only(engine)
    engine = aux_engine._ApiAuxEngine(
        provider=provider, model=model, system_prompt=prompt, vault_root=None, mode='suggest', tag=tag)
    engine.no_tools = True
    return engine, engine.no_tools is True


def _require_ready(provider, model, settings):
    ready, why = aux_engine.availability({'provider': provider, 'model': model}, settings)
    if not ready:
        raise EngineUnavailable(str(why or 'provider chưa sẵn sàng'))


def _started(engine, provider):
    ready = getattr(engine, 'is_available', None)
    if callable(ready) and not ready():
        raise EngineUnavailable(f'engine {provider} chưa sẵn sàng (kiểm tra trang Models)')
    return engine


def _real_engines_allowed():
    """The test suite sets this so that a test that forgot its fake stops here instead of starting a real CLI."""
    if os.environ.get('NAOTA_NO_REAL_TEAM_ENGINE') == '1':
        raise EngineUnavailable(NO_ENGINE)


def _said(build):
    """Whatever keeps an engine from being built reaches the owner as one sentence."""

    @functools.wraps(build)
    def wrapped(*args, **kwargs):
        try:
            return build(*args, **kwargs)
        except Exception as problem:
            raise EngineUnavailable(localefmt.chu(
                'Không dựng được engine: {e}', 'Could not build the engine: {e}', e=str(problem)[:300])) from problem

    return wrapped


class Running:
    """One built engine in the shape the runner wants, bound to its place in the usage books."""

    def __init__(self, engines, engine, provider):
        self.engines, self.engine, self.provider = engines, engine, provider
        self.tag = getattr(engine, 'tag', '') or ''

    def set_account(self, account):
        if plan_accounts.in_use(self.provider):
            plan_accounts.use(self.engine, self.provider, account['id'])

    def set_effort(self, level):
        """Codex, Grok Build and Antigravity take it as a setting, Claude Code as a flag or a word in the prompt,
        API engines as `reasoning`."""
        return apply_effort(self.engines.host, self.engine, level, '', self.provider)

    async def run(self, prompt):
        surrounding = turn_context.current()
        context = dict(surrounding or self.engines.place(self.label))
        if not context.get('execution'):
            context['execution'] = self.engines.execution(self.label)
        token = turn_context.bind(context)
        try:
            async for event in self.engine.query(prompt):
                yield event
        finally:
            with contextlib.suppress(ValueError):  # closed from another context: that one is over anyway
                turn_context.reset(token)
            self.engines.requests[self.label] = getattr(self.engine, 'usage_request_count', None)
            if self.engines.executions.get(self.label):
                # Every attempt starts a session of its own; the CLI's logs are matched by its id.
                self.engines.executions[self.label].update(
                    cli_session_id=getattr(self.engine, 'session_id', None), cli_session_new=True)


def apply_effort(host, engine, level, prompt, provider=''):
    """Make `engine` think at `level` and give back the prompt to send."""
    if provider in (CODEX, aux_engine.GROK_CLI, aux_engine.ANTIGRAVITY):
        host._link_effort(engine, provider, level)
    elif hasattr(engine, 'effort'):
        return host._cli_do_sau(engine, level, prompt)
    elif hasattr(engine, 'reasoning'):
        with contextlib.suppress(Exception):
            engine.reasoning = level
    return prompt


class Engines:
    def __init__(self, host, api):
        self.host, self.api = host, api
        self.executions, self.requests = {}, {}

    # which card

    @staticmethod
    def _settings():
        return cfgmod.read_settings() or {}

    def main(self):
        spec = self.host._effective_main(self._settings())
        return spec['provider'], spec.get('model') or ''

    def priority(self):
        settings = self._settings()
        models = settings.get('model') or {}
        connected = self.host._routing_connected_ids(settings)
        cards = [card for card in self.host._routing_order(models, connected) if card in connected]
        return [(card, routing_book.card(models, card).get('model') or '') for card in cards]

    def ready(self, provider, tools, own=False):
        """Whether a card can take a turn now. An assistant's own model is still tried when its plan ran out: the
        turn then says when the plan opens again. As a main or stand-in card it is passed over."""
        fits = tools_supported if tools else text_only_supported
        if not fits(provider):
            return False, ''
        settings = self._settings()
        ok, why = own_model_available(self.host, {'provider': provider, 'model': ''}, settings)
        if ok and not own and not self.host._route_ready(settings.get('model') or {}, provider):
            return False, localefmt.chu('đang hết lượt hay chưa sẵn sàng', 'out of quota or not ready')
        return ok, str(why or '').strip().rstrip('.')

    def provider_of(self, model):
        return self.host._agent_model_provider(model, '')

    def effort(self, provider):
        return self.host._chat_reasoning(self._settings().get('model') or {}, provider)

    def label(self, provider):
        return self.host._route_name(provider)

    # building

    def _running(self, engine, provider, label):
        running = Running(self, engine, provider)
        running.label = label
        return running

    @_said
    def build_text(self, provider, model, system, label, cwd=None):
        _real_engines_allowed()
        # bare=False: member turns keep the preset their sessions and gate hooks were checked with.
        sandbox = self.host._reply_policy_sandbox_engine(system, label, cwd_name='team_cwd', bare=False)
        engine, locked = text_engine(provider, model, sandbox, label, self._settings())
        return self._running(_started(engine, provider), provider, label), locked

    @_said
    def build_tools(self, provider, model, system, label, cwd, brain, mode=WORK_MODE, gate_id=None, steerable=False):
        """An engine WITH tools, as in a private chat: the hub at the step's level, brain files through the vault.
        Behind a gate Codex and Grok Build keep their `auto` limits, and the hub asks the gate."""
        _real_engines_allowed()
        if not tools_supported(provider):
            raise EngineUnavailable(f'{provider} chưa dựng được lượt làm việc có công cụ')
        host, settings, gated = self.host, self._settings(), bool(gate_id)
        root = str(host._brain_root(brain))
        shell = host.claude_engine(system_prompt=system, cwd=cwd, tag=label)
        host._apply_mcp(shell, mode=team_gate.HUB_MODE if gated else WORK_MODE, brain=brain)
        level = WORK_MODE
        if gated:
            shell.team_gate = gate_id
            team_gate.set_roots(gate_id, [cwd, root])
            level = 'auto' if provider in (CODEX, aux_engine.GROK_CLI) else team_gate.HUB_MODE
        engine = self._with_tools(provider, model, shell, label, settings, level)
        if provider == CODEX:
            if gated:
                mcp_hub.dat_codex_team_gated(engine.extra_config, tat_server=host._codex_user_mcp_servers())
                engine.hub_turn = True
            with contextlib.suppress(Exception):  # Codex reports a sign-in problem by itself
                openai_oauth.write_codex_auth()
        if steerable and provider == CLAUDE:
            # The hook finds the step by its tag; claude_sdk_engine.py itself keeps the bytes a test pins.
            engine._steer_on = lambda: steer_inbox.INBOX.has_tag(label)
        return self._running(_started(engine, provider), provider, label)

    def _with_tools(self, provider, model, shell, tag, settings, level):
        if provider == CLAUDE:
            shell.model = model or None
            return shell
        _require_ready(provider, model, settings)
        spec = {'provider': provider, 'model': model}
        if provider == CODEX:
            return aux_engine._build_codex(spec, shell, level, tag, self.host._write_codex_profile)
        build = {aux_engine.GROK_CLI: aux_engine._build_grok, aux_engine.ANTIGRAVITY: aux_engine._build_antigravity}
        return build.get(provider, aux_engine._build_api)(spec, shell, level, tag)

    def stop(self, label):
        claude_cli.cancel_all(label)

    # the usage books

    def place(self, label):
        turn = self._turn(label)
        return turn_context.make('team', chat_id=turn.get('team_id') or '')

    def _turn(self, label):
        return (self.api.teams().turn(label) if self.api.exists() else None) or {}

    def _attempt(self, turn):
        """Which run of its step this turn is, counted over the turns already in the ledger."""
        if not turn.get('step_id'):
            return 1
        done = self.api.teams()._read_one(
            'SELECT COUNT(*) FROM team_turns WHERE step_id=? AND created_at<=?', (turn['step_id'], turn['created_at']))
        return max(1, done[0])

    def execution(self, label):
        """The ids every model call of one attempt is booked under."""
        turn = self._turn(label)
        ids = {name: turn.get(name) for name in ('team_id', 'task_id', 'step_id', 'turn_id', 'role')}
        if turn.get('step_id'):
            ids['job_revision'] = (self.api.teams().step(turn['step_id']) or {}).get('job_revision')
        made = turn_context.execution_metadata(
            dict(ids, purpose=turn.get('role'), attempt=self._attempt(turn), execution_id=uuid.uuid4().hex))
        self.executions[label] = made
        return made


def own_model_available(host, spec, settings=None):
    """`aux_engine.availability` that also honours the signed-out mark: a plan card known to have lost its sign-in
    cannot run, and the reason goes into the note under the message."""
    import plan_pause

    card = str((spec or {}).get('provider') or '')
    if not host._signed_out_until(card):
        return aux_engine.availability(spec, settings)
    name = host._route_name(card)
    if plan_pause.paused(card):
        return False, f'{name} tạm ngắt vì một tài khoản bị nhà cung cấp khoá, xem trang Models'
    if card == 'anthropic-cli' and not float(host._SIGNED_OUT.get(card, 0) or 0) > time.time():
        # The CLI says "not signed in", which may mean it never was.
        return False, f'{name} chưa đăng nhập, cần đăng nhập ở trang Models'
    return False, f'{name} mất đăng nhập, cần đăng nhập lại ở trang Models'


class Accounts:
    """Plan accounts of the subscription cards: who runs now, who rests, who lost its sign-in."""

    def __init__(self, host, limit_hit):
        self.host, self._limit_hit = host, limit_hit

    @staticmethod
    def _models():
        return cfgmod.read_settings().get('model') or {}

    def current(self, provider):
        if provider not in SUBSCRIPTIONS:
            return None
        chosen = plan_accounts.current(self._models(), provider)
        return self._account(provider, chosen)

    def _account(self, provider, account_id):
        number, label = self.host._route_account_no(self._models(), provider, account_id)
        name = label or localefmt.chu('tài khoản {n}', 'account {n}', n=number or 1)
        return {'id': account_id, 'name': f'{self.host._route_name(provider)} ({name})'}

    def limit_of(self, provider, text):
        hit, reset_at = self._limit_hit(provider, text)
        if not hit:
            return None
        found = limit_glue.plan_limit(text, engine_hint=self.host._NHA_SANG_ENGINE[provider])
        return {'until': reset_at or None, 'text': str(getattr(found, 'reset_text', None) or '').strip()}

    def printed_limit(self, provider, text):
        """Claude Code may print its out-of-quota sentence as if it were the answer."""
        return self.limit_of(provider, text) if self.host._het_luot_ap_dao(text) else None

    def rest(self, provider, account, until, text):
        self.host._note_pin_limit(self.host._NHA_SANG_ENGINE[provider], until or 0.0, account=account['id'])
        models = self._models()
        if not (plan_accounts.in_use(provider) and plan_accounts.has_extra(models, provider)):
            return None
        fresh = plan_accounts.pick(models, provider)
        return self._account(provider, fresh['id']) if fresh and fresh['id'] != account['id'] else None

    def is_signed_out(self, provider, text):
        return self.host._signin_lost_text(provider, text)

    def signed_out(self, provider, text):
        self.host._note_signin_lost(provider, account=(self.current(provider) or {}).get('id'), text=text)

    def max_hops(self):
        return self.host.REROUTE_MAX_HOPS


class Usage:
    """Settings > Usage: a member's turn counts like a chat turn. API engines write a line per call themselves, so
    for them only the turn as a whole is noted."""

    STATUS = {'ok': 'completed', 'interrupted': 'cancelled'}

    def __init__(self, engines):
        self.engines = engines

    def record(self, entry):
        label, card, model = entry.get('turn_id') or '', entry['provider'], entry['model'] or '?'
        ids, asked = self.engines.executions.pop(label, None), self.engines.requests.pop(label, None)
        status = self.STATUS.get(entry['status'], entry['status'])
        try:
            if not entry['run_only']:
                usage_store.record(
                    card, model, entry['tokens_in'], entry['tokens_out'], entry['cost_usd'], execution=ids,
                    event_kind='cli_fallback', status=status)
            elif ids:
                missed = usage_store.telemetry_errors(ids['team_id'], ids.get('task_id'), ids.get('execution_id'))
                usage_store.record(
                    card, model, None, None, execution=ids, event_kind='execution', status=status,
                    expected_requests=asked, telemetry_errors=missed)
        except Exception as exc:  # noqa: BLE001 - a broken ledger never fails the turn
            usage_store.note_telemetry_error(ids)
            log.warning('team usage: %s: %s', type(exc).__name__, exc)

    def for_task(self, task_id):
        import team_usage

        job = self.engines.api.deps.task_store().get_task(task_id) or {}
        return team_usage.task_usage(job.get('team_id') or '', task_id)


class Lessons:
    """NAOTA_LESSON and NAOTA_RULE lines of an accepted answer, kept in the team's own scope."""

    def __init__(self, host, api):
        self.host, self.api = host, api

    def extract(self, text):
        rules, rest = agent_rules.extract_rules(text)
        lessons, clean = self.host._boc_bai_hoc(rest)
        return clean, list(lessons), list(rules)

    def has_evidence(self, rule, facts):
        return bool(self.host._rules_without_owner([rule], f"team {facts.get('slug') or ''}"))

    def save(self, lessons, rules, facts):
        refs = [f'{name}:{facts[field]}' for name, field in (
            ('turn', 'turn_id'), ('task', 'task_id'), ('step', 'step_id')) if facts.get(field)]
        agent_lessons.record_self_lessons(
            self.host._resonance_store(), agent_key=facts['agent_key'], context_ref=f"team:{facts['team_id']}",
            lessons_=[*lessons, *rules], source_refs=refs)
        learning = self.api.runner().learning
        if learning is not None:
            learning.link(f"turn:{facts['turn_id']}", facts['message_id'])

    def log_run(self, facts):
        message = self.api.room.kit.ports.sessions.get(facts['message_id']) if facts.get('message_id') else None
        profile = self.api.room.kit.ports.agents.get(facts['agent_key']) or {}
        if facts['status'] == 'ok' and message and profile.get('slug'):
            brain = self.api.brain_of_agent(facts['agent_key'])
            self.host._log_agent_run(brain, profile['slug'], '', message.get('content') or '')


def room_ports(host, api, gate_support, gate_names, limit_hit):
    """Everything of the room's ports that touches a real engine."""
    import team_links

    engines = Engines(host, api)
    return {
        'engines': engines, 'accounts': Accounts(host, limit_hit), 'usage': Usage(engines),
        'gate': team_links.Gate(api, gate_support, lambda: gate_names('', cfgmod.read_settings() or {})),
        'steer': team_links.Steer(lambda provider: provider == CLAUDE or is_api(provider)),
        'tool_scope': team_links.tool_scope, 'lessons': Lessons(host, api),
    }


# ---------------------------------------------------------------- the same engines for one assistant outside a team turn


def engine_for(host, api, team, agent_key, role):
    """`(provider, model, run)` for a look around or a self-review of one assistant (`pulse_glue.engine_for`).

    `run(req)` takes `prompt`, `system`, `turn_id`, `tool_turn` and `engine_started`, and gives back the answer with
    the lessons in it and a `commit()` that keeps them."""
    runner = api.room.turns.runner
    brain = team['brain_id']
    info = host._team_agent_info(brain, agent_key) or {}
    profile = {'model': info.get('model') or '', 'provider': info.get('model_provider') or '',
               'effort': info.get('reasoning')}
    choice = runner.choose(profile, False)

    async def run(req):
        tools = None
        used = choice
        if req.get('tool_turn'):
            used = await asyncio.to_thread(runner.choose, profile, True)
            folder = str(host._brain_root(brain))
            tools = {'cwd': folder, 'brain': brain, 'folder_key': folder, 'gate_id': None, 'steerable': False}

        async def started(provider, model):
            if req.get('engine_started'):
                await req['engine_started'](provider, model)

        tag = f"team-{str(req.get('team_id') or team.get('team_id'))[-8:]}-{str(req.get('turn_id') or '')[-10:]}"
        answer = await runner.run(
            used, req.get('system') or '', req['prompt'], tag, tools=tools, on_start=started,
            record={'turn_id': tag, 'role': role})
        if not answer.ok:
            raise EngineFailed(answer) if answer.touched else EngineUnavailable(answer.error)
        lessons = Lessons(host, api)
        text, learned, rules = await asyncio.to_thread(lessons.extract, answer.text)
        rules = [rule for rule in rules if lessons.has_evidence(rule, {'slug': info.get('slug')})]

        def commit():
            now = (host._team_agent_info(brain, agent_key) or {}).get('slug')
            if not now or now != info.get('slug'):
                raise RuntimeError('agent đã đổi danh tính, không ghi bài học')
            host._log_agent_run(brain, now, '', text)

        return {
            'text': text, 'tokens_in': answer.tokens_in, 'tokens_out': answer.tokens_out, 'cost_usd': answer.cost_usd,
            'lessons': [*learned, *rules], 'commit': commit, 'engine_note': ' '.join(answer.notes),
        }

    run.marks_engine = True
    return choice.provider, choice.model, run
