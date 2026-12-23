"""Scripted engines for the team room, shared by the tests and the benches in this folder.

`install(api, engine_for)` puts them in place of the real ones of a `team_api.TeamApi`. An engine is
`engine_for(team, agent_key, role) -> (provider, model, async fn(request) -> {"text": ...})`; the function may raise
`EngineUnavailable` (no model was reached) or any other error (the model failed).
"""

import re

import team_gate
import team_links
import turn_context


class EngineUnavailable(RuntimeError):
    """Raised by a scripted engine that never reached a model."""


class EngineOutcomeError(RuntimeError):
    def __init__(self, kind, detail=''):
        super().__init__(f'{kind}: {detail}' if detail else kind)
        self.kind, self.detail = kind, detail


class ScriptedRun:
    """One engine of the test, in the shape `team_engine.ModelRunner` wants."""

    def __init__(self, engines, label, system, tools):
        self.engines, self.label, self.system, self.tools = engines, label, system, tools

    def set_account(self, account):
        pass

    def set_effort(self, level):
        return ''

    async def run(self, prompt):
        api = self.engines.api
        turn = api.teams().turn(self.label) or {}
        team = api.team_row(turn.get('team_id')) or {}
        answer = self.engines.engine_for(team, turn.get('agent_key'), turn.get('role'))[2]
        async def started(*_names):
            return None

        context = turn_context.current() or {}
        request = dict(
            turn, prompt=prompt, system=f"{self.system}\n{prompt}", tool_turn=bool(self.tools), engine_started=started,
            work_mode=team.get('work_mode'), team_gate=(self.tools or {}).get('gate_id') or '',
            once_key=context.get('job') or '', tools=[] if not self.tools else None)
        try:
            got = await answer(request)
        except EngineOutcomeError as failure:
            yield {'type': 'error', 'content': failure.detail or failure.kind,
                   'subtype': 'auth' if failure.kind == 'auth' else ''}
            return
        got = dict(got or {})
        self.engines.kept[self.label] = got.get('commit')
        lines = ''.join(f'\nNAOTA_LESSON: {one}' for one in got.get('lessons') or ())
        yield {'type': 'final', 'content': str(got.get('text') or '') + lines, 'tokens_in': got.get('tokens_in'),
               'tokens_out': got.get('tokens_out'), 'cost_usd': got.get('cost_usd')}


class ScriptedEngines:
    def __init__(self, api, engine_for):
        self.api, self.engine_for, self.kept = api, engine_for, {}

    def main(self):
        try:
            return self.engine_for({'team_id': '', 'brain_id': ''}, '', 'work')[:2]
        except Exception:  # noqa: BLE001 - a script that only knows its own members
            return 'fake', 'fake-model'

    def priority(self):
        return []

    def ready(self, provider, tools, own=False):
        return True, ''

    def provider_of(self, model):
        return self.main()[0]

    def effort(self, provider):
        return ''

    def label(self, provider):
        return provider

    def build_text(self, provider, model, system, label, cwd=None):
        return ScriptedRun(self, label, system, None), True

    def build_tools(self, provider, model, system, label, cwd, brain, mode='full', gate_id=None, steerable=False):
        if gate_id:
            team_gate.set_roots(gate_id, [cwd, brain])
        return ScriptedRun(self, label, system, {'gate_id': gate_id})

    def stop(self, label):
        pass


class ScriptedLessons:
    def __init__(self, engines):
        self.engines = engines

    def extract(self, text):
        found = re.findall(r'^NAOTA_LESSON: (.*)$', text, re.M)
        return re.sub(r'\n?^NAOTA_LESSON: .*$', '', text, flags=re.M), found, []

    def has_evidence(self, rule, facts):
        return False

    def save(self, lessons, rules, facts):
        commit = self.engines.kept.get(facts['turn_id'])
        if commit:
            commit()

    def log_run(self, facts):
        pass


def install(api, engine_for):
    ports = api.room.kit.ports
    engines = ports.engines = ScriptedEngines(api, engine_for)
    ports.lessons = ScriptedLessons(engines)
    ports.accounts = ports.usage = None
    ports.gate = team_links.Gate(api, lambda provider: {'ok': True}, lambda: [])
    return engines
