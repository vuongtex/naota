"""Team chat steering (18/11/2026): an owner message typed while a member is still busy reaches that
member at once instead of queueing behind the earlier one.

Run with `python tests/run.py team_steer_merge`.

The owner asked for this in the team chat: a message added on top should land in the member's
context right away, so the deputy can change course; and an approval question that has been
answered should stop ringing by itself. What is pinned here:

1. A newer owner message to a member stops that member's unanswered reply to the earlier message,
   and one turn answers both with the newest last. The stopped reply ends `done` with reason
   `merged`, never as an error with a Try again button.
2. A reply whose answer has already come back (sealed) is left alone: it posts, and the newer
   message is answered after it.
3. A member busy in a tool step of a job reads the owner's words at its next tool call
   (steer_inbox), the waiting reply says so, and the reply turn after the step only confirms.
4. In the team settings the deputy row stands out (dashboard).
5. An approval notice is filed under its own key; a Reply (Ask) on the card, or any decision that
   closes the request, marks that notice read.

Only scripted engines, no model is called.
"""

from _paths import ROOT, SERVER  # also puts server/ on sys.path; must precede tempfile
import asyncio, json, os, tempfile, threading, types
from pathlib import Path
from unittest.mock import patch

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-team-steer-')
STATE = Path(os.environ['NAOTA_STATE_DIR'])

import main, sessions, steer_inbox, task_store, team_links, team_prompts  # noqa: E402
import _team_harness as team_store, _team_harness as TR  # noqa: E402

# agent key -> (slug, display name); An is the deputy of every team built here.
TEAM_AGENTS = {'ag_an': ('an', 'An'), 'ag_binh': ('binh', 'Binh')}
NEW_WORDS = ('teams.leader_role', 'teams.reply.steered', 'teams.reply.merged')

fails = []  # names of the checks that failed, filled by check()


def check(name, cond, extra=''):
    shown = f'  {str(extra)[:400]}' if extra and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + shown)
    if not cond:
        fails.append(name)


class GatedEngine:
    """Records each request. An agent with gates queued waits on the next gate before answering."""

    def __init__(self):
        self.calls = []
        self.gates = {}  # agent_key -> asyncio.Event list, one per upcoming call
        self.during = None  # async fn(request) awaited before every answer

    def engine_for(self, team, agent_key, role):
        async def answer(req):
            self.calls.append(req)
            pending = self.gates.get(agent_key) or []
            if pending:
                await pending.pop(0).wait()
            if self.during:
                await self.during(req)
            text = f'{agent_key} answer {len(self.calls)}'
            return {'text': text, 'tokens_in': 1, 'tokens_out': 1}

        return 'fake', 'fake-model', answer


def build_team(name):
    """Fresh stores in their own folder, a runner on the gated engine, and one team (An leads)."""
    folder = STATE / name
    folder.mkdir()
    ss = sessions.SessionStore(db_path=folder / 'sessions.db')
    ts = task_store.TaskStore(folder / 'kanban.sqlite3')
    tm = team_store.TeamStore(folder / 'team.sqlite3')
    engine = GatedEngine()
    cleared = []  # keys of the notices taken back

    def agent_info(brain, key):
        slug, display = TEAM_AGENTS[key]
        return {'slug': slug, 'name': display, 'system': f'You are {display}.'}

    runner = TR.TeamRunner(
        teams=tm,
        tasks=ts,
        sessions=ss,
        engine_for=engine.engine_for,
        agent_info=agent_info,
        publish=lambda ev: None,
        notify=lambda team_id, text: None,
        steer=team_links.Steer(lambda provider: True),
        notice_done=cleared.append,
    )
    team_id = team_store.new_team_id()
    session_id = ss.create_session(brain='B', channel=f'team:{team_id}', title=name)
    tm.create_team('B', name, '', session_id, team_id=team_id)
    for key, (slug, _display) in TEAM_AGENTS.items():
        tm.add_member(team_id, key, slug)
    tm.set_leader(team_id, 'ag_an')
    return types.SimpleNamespace(
        ss=ss, tm=tm, engine=engine, runner=runner, team=tm.get(team_id), cleared=cleared
    )


def agent_messages(ss, team):
    page = ss.get_team_messages_page(team['session_id'], limit=200)['messages']
    return [m for m in page if m.get('author_kind') == 'agent']


async def wait_for_condition(condition, attempts=400):
    for _ in range(attempts):
        if condition():
            return True
        await asyncio.sleep(0.01)
    return False


def merge_section():
    """1. The newer message stops the earlier reply; one turn answers both."""
    env = build_team('merge')
    runner, tm, engine = env.runner, env.tm, env.engine
    tid = env.team['team_id']

    async def two_messages_in_a_row():
        still_writing = asyncio.Event()
        engine.gates['ag_an'] = [still_writing]  # the first answer hangs, the model is mid-reply
        first = runner.submit(
            tid, 'Text on the images should be short and in English', client_msg_id='m1'
        )
        first_run = asyncio.ensure_future(runner.run_replies(first))
        await wait_for_condition(lambda: len(engine.calls) == 1)
        second = runner.submit(tid, 'It is an international project', client_msg_id='m2')
        second_run = asyncio.ensure_future(runner.run_replies(second))
        await asyncio.gather(first_run, second_run)
        return first, second

    first, second = asyncio.run(two_messages_in_a_row())
    stopped = tm.reply(tid, first['message_id'], 'ag_an')
    answered = tm.reply(tid, second['message_id'], 'ag_an')
    check(
        '1 the earlier reply ends done, reason merged, pointing at the newer message',
        stopped['status'] == 'done'
        and stopped['reason'] == 'merged'
        and stopped['detail'] == str(second['message_id']),
        stopped,
    )
    check(
        '1 the newer reply is answered',
        answered['status'] == 'done' and answered['result_msg_id'],
        answered,
    )
    check(
        '1 two model calls: the stopped one and the one that answers',
        len(engine.calls) == 2,
        len(engine.calls),
    )
    prompt = engine.calls[-1]['prompt']
    check(
        '1 the answering turn reads both messages, oldest first',
        'Text on the images should be short' in prompt
        and 'international project' in prompt
        and prompt.index('Text on the images') < prompt.index('international project'),
        prompt[-600:],
    )
    posted = agent_messages(env.ss, env.team)
    check(
        '1 exactly one answer posted, as a reply to the newer message',
        len(posted) == 1 and posted[0]['reply_to'] == second['message_id'],
        [(m['id'], m['reply_to']) for m in posted],
    )
    turn_statuses = [t['status'] for t in tm.turns(tid)]
    check('1 the stopped turn is not counted as ok', turn_statuses.count('ok') == 1, turn_statuses)

def sealed_section():
    """2. An answer that has already come back is posted, not thrown away."""
    env = build_team('sealed')
    runner, tm, engine = env.runner, env.tm, env.engine
    tid = env.team['team_id']

    async def answer_already_in():
        first = runner.submit(tid, 'First question', client_msg_id='s1')
        # The engine has answered but posting waits for the lock of the owner's changes, and a newer
        # message shows up in that gap.
        lock = runner.room.kit.lock
        letting_go, held = threading.Event(), threading.Event()

        def hold_the_lock():
            with lock:
                held.set()
                letting_go.wait(20)

        still_writing = asyncio.Event()
        engine.gates['ag_an'] = [still_writing]
        first_run = asyncio.ensure_future(runner.run_replies(first))
        await wait_for_condition(lambda: engine.calls)
        threading.Thread(target=hold_the_lock, daemon=True).start()
        await asyncio.to_thread(held.wait, 20)
        still_writing.set()
        live = next(iter(runner.room.replies._all.values()))
        check('2 setup: the answer is in, its post is not', await wait_for_condition(lambda: live.answered))
        second_sent = asyncio.create_task(asyncio.to_thread(runner.submit, tid, 'Second question', client_msg_id='s2'))
        await asyncio.sleep(0.05)
        letting_go.set()
        second = await second_sent
        await asyncio.gather(first_run, runner.run_replies(second))
        return first, second

    first, second = asyncio.run(answer_already_in())
    first_row = tm.reply(tid, first['message_id'], 'ag_an')
    check(
        '2 the sealed answer is posted (not merged)',
        first_row['status'] == 'done' and first_row['reason'] != 'merged',
        first_row,
    )
    check(
        '2 the newer message gets its own answer',
        len(agent_messages(env.ss, env.team)) == 2
        and tm.reply(tid, second['message_id'], 'ag_an')['status'] == 'done',
    )
    newest_prompt = engine.calls[-1]['prompt']
    check(
        '2 the newer turn only carries its own message',
        f"Tin #{second['message_id']} của chủ đang chờ" in newest_prompt,
        newest_prompt[-400:],
    )


def steer_section():
    """3. A running tool step reads the owner's message."""
    env = build_team('steer')
    runner, tm = env.runner, env.tm
    tid = env.team['team_id']
    words = 'Use English text on every image'
    note, waiting = [], []

    async def step_reads_mid_way(req):
        if req['role'] != 'work':
            return
        sid, tag = f"team:{tid}:{req['agent_key']}", req['turn_id']
        check('3 the hook of Claude Code finds the step by its tag', steer_inbox.INBOX.has_tag(tag))
        check('3 the tools of an API engine find it by the turn', steer_inbox.current_sid() == sid)
        sent = runner.submit(tid, words, client_msg_id='t1')
        waiting.append(sent['message_id'])
        relayed = asyncio.create_task(runner.run_replies(sent))
        env.relayed = relayed
        await wait_for_condition(lambda: (tm.reply(tid, sent['message_id'], 'ag_an') or {})['reason'] == 'waiting_busy')
        note.append(steer_inbox.INBOX.take_note_for_tag(tag))
        steered = await wait_for_condition(
            lambda: tm.reply(tid, sent['message_id'], 'ag_an')['reason'] == 'steered'
        )
        row = tm.reply(tid, sent['message_id'], 'ag_an')
        check('3 the waiting reply says it was read mid-way', steered and row['status'] == 'running', row)
        env.tag, env.sid = tag, sid

    async def message_during_step():
        env.engine.during = step_reads_mid_way
        runner.submit(tid, 'Make five images', mentions=['ag_an'], as_job=True, client_msg_id='j1')
        await runner.dispatch_once()
        await env.relayed

    asyncio.run(message_during_step())
    check("3 the step reads the owner's own words", note and words in note[0], note)
    after = [call for call in env.engine.calls if call['role'] != 'work']
    confirm = team_prompts.REPLY_STEERED.format(mids=f'#{waiting[0]}')
    check(
        '3 the reply after the step only confirms',
        len(after) == 1 and confirm in after[0]['prompt'],
        [call['prompt'][-300:] for call in after],
    )
    check(
        '3 the inbox closes with the step',
        not steer_inbox.INBOX.running(env.sid) and not steer_inbox.INBOX.has_tag(env.tag),
    )

    # The Claude engine file is held to its native form (test_plan_limits CANARY), so the team step
    # turns the steer hook on per engine, and the hook reads by tag.
    engines = main._TEAM_API.room.kit.ports.engines
    folder = str(STATE)
    os.environ['NAOTA_NO_REAL_TEAM_ENGINE'] = '0'  # building the engine object calls no model
    with patch('claude_cli.find_claude_cli', return_value='claude'):  # the machine may have no Claude
        step_engine = engines.build_tools(
            'anthropic-cli', '', 'SYS', 'tu_steer', cwd=folder, brain=folder, steerable=True
        ).engine
    before_open = step_engine._steer_on()
    token = steer_inbox.INBOX.open('team:t:a', tag='tu_steer')
    check(
        '3 the team step switches the Claude steer hook on for its own engine, while its inbox is open',
        before_open is False and step_engine._steer_on() is True,
    )
    steer_inbox.INBOX.close('team:t:a', tag='tu_steer', token=token)
    claude_source = (SERVER / 'claude_sdk_engine.py').read_text(encoding='utf-8')
    check(
        '3 the Claude steer hook reads the turn by its tag',
        'take_note_for_tag(self.tag)' in claude_source,
    )
    token = steer_inbox.INBOX.open('team:x:y')
    steer_inbox.INBOX.attach_tag('team:x:y', 'team-zzz-turn9')
    steer_inbox.INBOX.put('team:x:y', 'change the plan')
    check(
        '3 a note put for the step is read by the engine tag',
        'change the plan' in steer_inbox.INBOX.take_note_for_tag('team-zzz-turn9'),
    )
    steer_inbox.INBOX.close('team:x:y', token=token)
    check('3 closing the step forgets its tag', not steer_inbox.INBOX.has_tag('team-zzz-turn9'))


def dashboard_text(*parts):
    return (ROOT / 'dashboard' / Path(*parts)).read_text(encoding='utf-8')


def dashboard_section():
    """4. The deputy stands out, and the new reply states have words in both languages."""
    script = dashboard_text('teams.js')
    styles = dashboard_text('console.css')
    vi = json.loads(dashboard_text('i18n', 'vi.json'))
    en = json.loads(dashboard_text('i18n', 'en.json'))
    check(
        '4 the deputy row has its own class and badge',
        'tm-mrow-lead' in script
        and 'doi-lead-huy' in script
        and '.tm-mrow-lead' in styles
        and '.doi-lead-huy' in styles,
    )
    check(
        '4 the deputy is listed first among members',
        'other.agent_key === teamObj.leader_key' in script,
    )
    for key in NEW_WORDS:
        check(f'4 i18n {key} in vi and en', bool(vi.get(key)) and bool(en.get(key)))
    check(
        '4 merged replies keep one quiet line',
        "it.reason === 'merged'" in script and '.tm-reply-merged' in styles,
    )
    long_dashes = ('\u2014', '\u2013')
    check(
        'no em dash in the new words',
        not any(
            dash in str(catalog.get(key, ''))
            for catalog in (vi, en)
            for key in NEW_WORDS
            for dash in long_dashes
        ),
    )
    return script


def approval_section(script):
    """5. An answered approval request stops ringing."""
    env = build_team('approval')
    runner, team = env.runner, env.team
    sent, cleared = [], env.cleared
    runner._notify_fn = lambda team_id, text, ref='': sent.append((team_id, text, ref))
    request = runner.approvals.create(
        team_id=team['team_id'],
        task_id='job1',
        step_id='st1',
        team_rev=1,
        requested_by='ag_an',
        kind='question',
        title='Swap 3 product photos',
        action='Replace the photos',
    )
    approval_id = request['approval_id']
    runner._approval_card(team, 'job1', 'st1', None, request)
    ref = runner.approval_ref(approval_id)
    check('5 the approval notice is filed under its own key', sent and sent[-1][2] == ref, sent)
    check(
        '5 a Reply (Ask) on the card clears its notice',
        runner.approval_answered(team['team_id'], approval_id) and cleared == [ref],
        cleared,
    )
    check(
        '5 a card of another team is not touched',
        not runner.approval_answered('tm_other', approval_id),
    )
    cleared.clear()
    runner._refresh_card(team, runner.approvals.get(approval_id))
    check('5 a pending card that is redrawn keeps its notice', cleared == [], cleared)
    runner.approvals.close_task('job1', 'cancelled', 'job ended', ('pending',))
    runner._refresh_card(team, runner.approvals.get(approval_id))
    check('5 a closed request clears its notice', cleared == [ref], cleared)

    import inbox

    this_one = inbox.add('Team asks for approval: A', dedup=ref)
    other_one = inbox.add('Team asks for approval: B', dedup='team-approval:other')
    check(
        "5 the bell marks only that request's notice read",
        inbox.read_by_dedup(ref) == 1
        and inbox.lay(this_one['id']).get('read')
        and not inbox.lay(other_one['id']).get('read'),
    )
    check('5 an empty key clears nothing', inbox.read_by_dedup('') == 0)
    check('5 the dashboard sends the card id with a Reply', 'approval_id: data.ap' in script)

    # The host's own letter box, on the running server.
    main._TEAM_API.deps.phone = None
    brain = STATE / 'host-brain'
    (brain / 'agents').mkdir(parents=True)
    (brain / 'agents' / 'an.md').write_text('---\nname: An\nrole: Deputy\n---\nYou are An.\n', encoding='utf-8')
    with TR.LiveHost(main, env.engine.engine_for) as host:
        made = host.client.post(
            '/teams', params={'brain': str(brain)}, json={'name': 'Host', 'members': ['an'], 'leader_slug': 'an'}
        ).json()['team']
        host_runner = host.api.runner()
        card = host_runner.approvals.create(
            team_id=made['team_id'], task_id='job9', step_id='st9', team_rev=1,
            requested_by=made['leader_key'], kind='question', title='Swap 5 photos', action='Replace them',
        )
        host_runner._approval_card(made, 'job9', 'st9', None, card)

        def letters():
            return [one for one in inbox.danh_sach() if 'Swap 5 photos' in str(one)]

        async def arrived():
            return await wait_for_condition(letters)

        host.run(arrived)
        check('5 the host files the letter in the owner inbox, unread', [bool(x.get('read')) for x in letters()] == [False], letters())
        host_runner.approval_answered(made['team_id'], card['approval_id'])
        check('5 and takes it back once the card is answered', [bool(x.get('read')) for x in letters()] == [True], letters())


merge_section()
sealed_section()
steer_section()
approval_section(dashboard_section())

print(f"\n{'FAIL' if fails else 'OK'}: {len(fails)} failed")
raise SystemExit(1 if fails else 0)
