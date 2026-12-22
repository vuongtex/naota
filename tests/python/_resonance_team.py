"""Shared world for the Resonance A5 tests: a team of one maker agent and one reviewer agent.

Everything runs on a real SQLite store, with a clock the test moves by hand and a FAKE engine
that plays both roles; the system prompt decides which role answers (review turns carry
`R.REVIEW_SYSTEM`). Goals come from the real `form_goal`, which is also what the naota_goal tool
and /goal-requests use, and they move through the real `R.tick` and `R.advance`. Nothing here can
ever reach a real model.
"""

import asyncio
import dataclasses
import hashlib
import json
import tempfile
from pathlib import Path

import resonance as resonance_mod
import resonance_store as store_mod
import _resonance_agent as agent_helper

DELIV = 'Inbox/ban-tom-tat.md'
GOOD = '# Tóm tắt\n\nMột bản tóm tắt đủ dài để qua tiêu chí, có mục Kết luận.\n\n## Kết luận\n\nXong.\n'
BAD = '# Tóm tắt\n\nChưa có phần chốt.\n'
USER = (
    'Em lo giúp anh bản tóm tắt cuộc họp tới khi anh thấy dùng được. Ghi vào Inbox/ban-tom-tat.md.'
)
MAKER = 'nguoi-lam'
REVIEWER = 'nguoi-duyet'
QUOTE = 'Em lo giúp anh bản tóm tắt cuộc họp'
FAKE_ENGINE_INFO = {'provider': 'fake', 'model': 'fake-1', 'text_only': True}
SUMMARY = 'Bản tóm tắt cuộc họp'
HUMAN_CHECK = {'description': 'Anh thấy dùng được', 'evaluator': 'human_confirmation'}


def verdict(v='pass', oks=(True,), fixes=''):
    """What the reviewer answers: the overall verdict, one row per criterion, the fixes asked."""
    rows = [{'index': position, 'ok': ok, 'reason': 'x'} for position, ok in enumerate(oks)]
    return json.dumps({'verdict': v, 'criteria': rows, 'fixes': fixes}, ensure_ascii=False)


PASS = verdict('pass')
CHANGES = verdict('needs_changes', (False,), 'Thêm mục Kết luận rõ hơn')


class Clock:
    """A clock that only moves when a test assigns a new value to `t`."""

    def __init__(self, start_time=1_800_000_000.0):
        self.t = start_time

    def __call__(self):
        return self.t


class Engine:
    """Fake engine for one role. It answers with the entries of `script` in turn and keeps
    repeating the last one when the script is used up. A dict {"error": ...} entry turns that
    answer into an error event."""

    def __init__(self, *script):
        self.script = list(script) or [GOOD]
        self.queries = 0
        self.prompts = []
        self.max_wall_s = None
        self.available = True
        self.hook = None

    def is_available(self):
        return self.available

    def _take_reply(self, prompt):
        """Note the prompt and hand out the next scripted answer (the last one sticks)."""
        self.prompts.append(prompt)
        position, self.queries = self.queries, self.queries + 1
        return self.script[-1] if position >= len(self.script) else self.script[position]

    async def _run_hook(self):
        # The hook (plain or async) lets a test look at or meddle with the engine mid-turn.
        if self.hook is None:
            return
        outcome = self.hook(self)
        if asyncio.iscoroutine(outcome):
            await outcome

    async def query(self, prompt):
        reply = self._take_reply(prompt)
        await self._run_hook()
        failure = isinstance(reply, dict) and reply.get('error')
        if failure:
            yield {'type': 'error', 'content': failure}
        else:
            yield {'type': 'final', 'content': reply, 'tokens_in': 1, 'tokens_out': 1}


@dataclasses.dataclass(eq=False)
class Evidence:
    """Evidence kept in memory. Setting `fail` makes every write raise."""

    items: dict = dataclasses.field(default_factory=dict)
    fail: bool = False

    def put(self, goal, label, text, meta):
        """Store `text` under the next `ev_<n>` id and return that id."""
        if self.fail:
            raise OSError('kho bằng chứng hỏng')
        digest = hashlib.sha256(text.encode('utf-8')).hexdigest()
        new_id = 'ev_%d' % (len(self.items) + 1)
        self.items[new_id] = {'text': text, 'content_hash': digest}
        return new_id

    def valid(self, event_id):
        return self.items.get(event_id)


async def _notes(goal, note_kind, text, card=''):
    return True


class Team:
    """A single store and brain holding two enabled assistants, paired as maker and reviewer
    unless `pair` is False."""

    # Per-instance counters and switches start from these class defaults.
    mid = 0
    factory_raise = False

    def __init__(self, state: Path, member_name: str, pair: bool = True):
        self._folder = Path(tempfile.mkdtemp(prefix=f'brain-a5-{member_name}-')).resolve()
        (self._folder / 'Naota').mkdir(parents=True)
        self.brain = str(self._folder)
        self.state = state
        self.name = member_name
        self.sid = f's-{member_name}'
        self.store = self._open_store()
        self.maker = agent_helper.enable(self.store, self.brain, MAKER)
        self.reviewer = agent_helper.enable(self.store, self.brain, REVIEWER)
        self.owner = agent_helper.owner(self.brain)
        if pair:
            self.store.team_pair_set(
                self.owner, self.maker['agent_key'], self.reviewer['agent_key']
            )
        self.p = self._agent_principal(self.maker)
        self.clock = Clock()
        self.work = Engine(GOOD)
        self.rev = Engine(PASS)
        self.ev = Evidence()

    def _open_store(self):
        store = store_mod.GoalStore(self.state / f'{self.name}.sqlite3')
        # Fresh goals stopped getting a fixed reviewer. The A5 tests still build goals the old way,
        # with a team, to keep the old review path covered; test_review_removed_0142.py covers the
        # new behaviour.
        store.attach_reviewer_teams = True
        return store

    def factory(self, system_prompt, tag):
        is_review = system_prompt == resonance_mod.REVIEW_SYSTEM
        if is_review and self.factory_raise:
            raise RuntimeError('không dựng được engine review')
        return (self.rev if is_review else self.work), dict(FAKE_ENGINE_INFO)

    def deps(self):
        return resonance_mod.GoalDeps(
            engine_factory=self.factory,
            budget=resonance_mod.CallBudget(0),
            clock=self.clock,
            store=self.store,
            principal=store_mod.Principal('agent', 'naota', self.brain),
            brain_root=self.brain,
            evidence=self.ev,
            notify=_notes,
        )

    def reopen(self):
        """Open the store file a second time, the way a restarted process would."""
        self.store = self._open_store()
        return self.store

    def ag(self, slug=MAKER):
        return self.store.agent(self.brain, slug)

    def next(self):
        self.mid += 1
        return self.mid, resonance_mod.message_ref(self.sid, self.mid)

    def _agent_principal(self, record):
        return store_mod.Principal('agent', record['agent_key'], self.brain)

    def _agent_context(self, record):
        return {
            'authority_seq': self.store.authority_seq(),
            'agent_key': record['agent_key'],
            'agent_version': record['config_version'],
        }

    def proposal(self, human=False, path=DELIV):
        must_conclude = {
            'description': 'Có mục Kết luận',
            'evaluator': 'artifact_contract',
            'params': {'path': path, 'must_contain': ['Kết luận']},
        }
        return {
            'understanding': SUMMARY,
            'relevant_quote': QUOTE,
            'criteria': [must_conclude, dict(HUMAN_CHECK)] if human else [must_conclude],
            'horizon': {'kind': 'review', 'at_iso': '2027-01-20T09:00:00+07:00'},
            'stage': 'delivery',
            'mode': 'achieve',
        }

    def create(self, message_id=None, ref=None, human=False, approve=True, slug=MAKER):
        if message_id is None:
            message_id, ref = self.next()
        # Forming a goal never calls a model, so this factory hands back no engine at all.
        forming_deps = resonance_mod.GoalDeps(
            engine_factory=lambda s, start_time: (None, {}),
            budget=resonance_mod.CallBudget(0),
            store=self.store,
        )
        record = self.ag(slug)
        request = {
            'principal': self._agent_principal(record),
            'brain_root': self.brain,
            'session_id': self.sid,
            'message_id': message_id,
            'user_text': USER,
            'constraints': [],
            'budget_calls': 4,
            'proposal': self.proposal(human),
            'hold_until': None,
        }
        request.update(self._agent_context(record))
        goal = asyncio.run(resonance_mod.form_goal(ref, request, forming_deps))
        if approve:
            agent_helper.approve(self.store, self.brain, goal.id)
        return goal

    def chat_update(self, g, content, understanding=SUMMARY + ', bản sửa trong chat'):
        """A maker chat turn on the real A4 path: revise the goal (a new revision that carries a
        handoff), submit the deliverable, close the turn, then run the end-of-turn handoff."""
        from turn_context import current as current_turn

        message_id, ref = self.next()
        record = self.ag()
        changes = {
            'understanding': understanding,
            'relevant_quote': QUOTE,
            'criteria': self.proposal()['criteria'],
        }
        with agent_helper.turn(
            record, self.sid, message_id, USER, self.brain, slug=MAKER, store=self.store
        ):
            revision = self.g(g).revision
            context = {
                'message_ref': ref,
                'session_id': self.sid,
                'message_id': message_id,
                'user_text': USER,
                'constraints': [],
                'user_unsure': False,
                'reason': 'góp ý',
                'hold_until': self.clock() + resonance_mod.HANDOFF_HOLD_S,
            }
            context.update(self._agent_context(record))
            revised = resonance_mod.revise_goal(
                self.store, self._agent_principal(record), g.id, revision, changes, context
            )[0]
            submitted = resonance_mod.submit_deliverable(
                current_turn(), {'path': DELIV, 'content': content}, self.deps()
            )
        handed_off = resonance_mod.handoff_after_turn(g.id, ref, self.deps())
        return revised, submitted, handed_off

    def wake(self, g):
        return asyncio.run(resonance_mod.advance(g.id, {'kind': 'wake'}, self.deps()))

    def tick(self):
        return asyncio.run(resonance_mod.tick(self.store, self.clock(), lambda bid: self.deps()))

    def run(self, g, n=12, step=0.0):
        """Keep waking the goal while work is due, for at most `n` rounds. With `step` set, a wake
        planned for later is reached by pushing the clock past it, so retry backoff can expire."""
        rounds_left = n
        while rounds_left > 0:
            rounds_left -= 1
            due = [float(w['due_at']) for w in self._of_goal('wakes', g) if w['kind'] == 'work']
            if not due:
                return
            first_due = due[0]
            if first_due > self.clock():
                if not step:
                    return
                self.clock.t = max(self.clock.t, first_due + 1)
            self.wake(g)

    def _of_goal(self, store_method, g, **options):
        """Call a GoalStore reader for goal `g` as the owner."""
        return getattr(self.store, store_method)(self.owner, g.id, **options)

    def g(self, g):
        return self._of_goal('get', g)

    def st(self, g):
        return self._of_goal('run_state', g) or {}

    def team(self, g):
        return self._of_goal('goal_team', g)

    def calls(self, g):
        """(maker calls used, reviewer calls used, goal calls used)."""
        by_role = (self.team(g) or {'calls': {}})['calls']
        maker_used = by_role.get('maker', {}).get('used')
        reviewer_used = by_role.get('reviewer', {}).get('used')
        return maker_used, reviewer_used, self.g(g).calls_used

    def reviews(self, g):
        # The store lists the newest first; tests read them oldest first.
        return self._of_goal('reviews', g, limit=50)[::-1]

    def reasons(self, g, state='pending'):
        return [
            (row['code'], row['source_ref']) for row in self._of_goal('reasons', g, state=state)
        ]

    def target(self):
        return self._folder / DELIV

    def actions(self, g, note_kind=None):
        return [
            row
            for row in self._of_goal('actions', g)
            if note_kind is None or row['kind'] == note_kind
        ]

    def events(self, g, note_kind):
        return [row for row in self._of_goal('events', g) if row['kind'] == note_kind]
