"""Team members may react with an emoji to someone else's message, when the judge says so.

    python tests/run.py judge_reactions -v

Rules pinned below (only the owner's own reactions ever teach anything):
- no new model call: the judge batch already running gains a `react` field for each member;
- while reactions are on for a team, an emotional message ("cảm ơn", "tuyệt vời", or just an emoji)
  counts as a signal by itself;
- per message the host places emoji from at most `react_k` members (2 by default, 0 turns it off),
  best score first, skipping the member's own message and any message they already reacted to;
- an emoji placed by an assistant is inert: it wakes nobody, gets no judge label, feeds no pulse, and
  a reaction alone is never passed to a teammate's next turn as feedback.
"""

import json, os

os.environ.pop('NAOTA_RESONANCE_CALL_CEILING', None)

from _judge_world import World, check, finish, keys_in  # noqa: E402
import agent_judge as AJ, agent_ledger as AL, team_caps  # noqa: E402

ROLES = {
    'lan': 'Điều phối',
    'minh': 'Quảng cáo Facebook',
    'hoa': 'Kho hàng',
    'an': 'Chăm sóc khách',
}


def picks(**by_key):
    """JSON batch: by_key = {agent_key: (verdict, score, react)}."""
    return json.dumps(
        {
            'decisions': [
                {'agent_key': k, 'verdict': v[0], 'score': v[1], 'reason': 'r', 'react': v[2]}
                for k, v in by_key.items()
            ]
        },
        ensure_ascii=False,
    )


def refuses_cap(value):
    try:
        team_caps.clean({'react_k': value})
    except team_caps.TeamError:
        return True
    return False


def next_prompt(world, slug):
    """The prompt of the member's next turn, after the owner calls them by name."""
    world.send('Báo lại giúp mình nhé', mentions=[slug])
    return [c['prompt'] for c in world.eng.calls if c['agent'] == world.k(slug)][-1]


# ═════ pure parts ═════
check('emotive: thanks and praise', AJ.emotive('Cảm ơn cả nhóm nhé') and AJ.emotive('Tuyệt vời!'))
check('emotive: an emoji in the message', AJ.emotive('Xong rồi 🎉'))
check('emotive: a plain request is not', not AJ.emotive('Gửi báo cáo tồn kho tuần này'))
check(
    'emotive: a symbol that is not an emoji (°C, ©, ✓) is no feeling',
    not AJ.emotive('Nhiệt độ kho 25°C') and not AJ.emotive('© Naota ✓'),
)
check(
    "emotive: 'tuyệt đối' and 'chức năng' are not praise",
    not AJ.emotive('Tuyệt đối không giảm giá') and not AJ.emotive('Chức năng mới chạy chưa'),
)
m0 = {'agent_key': 'x', 'name': 'X', 'role_text': 'Kho hàng'}
check(
    'prefilter: emotive is a signal only while reactions are on',
    AJ.prefilter('Cảm ơn mọi người', m0, react=True)[0]
    and not AJ.prefilter('Cảm ơn mọi người', m0)[0],
)
c = AJ.parse_batch(
    picks(a=('silent', 0.2, 'love'), b=('silent', 0.2, 'heart'), d=('speak', 0.9, '')),
    ['a', 'b', 'd'],
)
check(
    'parse: a known emoji is kept, an unknown one dropped without losing the decision',
    c['a']['react'] == 'love'
    and c['b']['react'] == ''
    and c['b']['verdict'] == 'silent'
    and c['d']['react'] == '',
    c,
)
p_on = AJ.build_batch_prompt(
    team_name='Đội',
    message={'text': 'Cảm ơn', 'author_kind': 'owner'},
    candidates=[],
    addressed=[],
    history=[],
    kind='message',
    react=True,
)
p_off = AJ.build_batch_prompt(
    team_name='Đội',
    message={'text': 'Cảm ơn', 'author_kind': 'owner'},
    candidates=[],
    addressed=[],
    history=[],
    kind='message',
)
check(
    'prompt: the emoji rule and the react field only when reactions are on',
    '"react"' in p_on and 'Emoji:' in p_on and '"react"' not in p_off and 'Emoji:' not in p_off,
)
check(
    'team cap react_k: default 2, owner may change it, at most 8',
    team_caps.effective({})['react_k'] == 2
    and team_caps.clean({'react_k': 8}) == {'react_k': 8}
    and refuses_cap(9),
)

# ═════ owner's message: the judge picks, the host puts at most react_k ═════
w = World('react-owner', members=('lan', 'minh', 'hoa', 'an'), roles=ROLES)
w.jeng.decide = lambda p: picks(
    **{
        w.k('minh'): ('silent', 0.3, 'love'),
        w.k('hoa'): ('silent', 0.5, 'like'),
        w.k('an'): ('silent', 0.2, 'haha'),
    }
)
w.send('Cảm ơn cả nhóm, tuần này làm tốt lắm!')
check(
    'an emotional message with no role match still reaches ONE batch',
    len(w.jeng.prompts) == 1,
    w.jeng.prompts,
)
check(
    'the batch asks for the emoji', '"react"' in w.jeng.prompts[0] and 'Emoji:' in w.jeng.prompts[0]
)
sid = w.team['session_id']
owner_mid = [m for m in w.messages() if m['author_kind'] == 'owner'][-1]['id']
rows = w.tm.agent_reactions_for(sid, [owner_mid]).get(owner_mid) or []
got = {r['reactor']: r for r in rows}
check(
    'react_k = 2: the two highest scores react, the third does not',
    set(got) == {f"agent:{w.k('hoa')}", f"agent:{w.k('minh')}"},
    got,
)
hoa_r = got.get(f"agent:{w.k('hoa')}") or {}
check(
    "the emoji is stored as the member's, emoji only, about no assistant",
    hoa_r.get('value') == 'like'
    and hoa_r.get('source_kind') == 'member'
    and hoa_r.get('agent_key') == ''
    and hoa_r.get('reasons') == []
    and hoa_r.get('comment') == '',
    hoa_r,
)
check("the owner's own reaction slot is untouched", w.tm.reaction_of(sid, owner_mid) is None)
dec = {d['agent_key']: d for d in w.decisions(kind='message') if d['ledger_ref']}
check(
    'decision history: who reacted, and who was over the cap',
    dec[w.k('hoa')]['features'].get('reacted') == 'like'
    and dec[w.k('minh')]['features'].get('reacted') == 'love'
    and dec[w.k('an')]['features'].get('react_skipped') == 'react_cap',
    {k: v['features'] for k, v in dec.items()},
)
pub = AJ.public_decision(dec[w.k('hoa')])
check(
    'public decision carries react and reacted',
    pub['react'] == 'like' and pub['reacted'] == 'like',
    pub,
)
view = w.runner.message_view(w.team, w.ss.team_message(sid, owner_mid))
check(
    "the owner's message shows the two members' chips",
    sorted(a['value'] for a in view['agent_reactions']) == ['like', 'love']
    and all(a['source_kind'] == 'member' for a in view['agent_reactions']),
    view['agent_reactions'],
)
check('no volunteer turn: a reaction is not a reply', w.eng.roles('member_volunteer') == [])

# Reactions on must never add replies: a member let in only by the emoji signal stays silent even when judged "speak".
we = World('react-only', members=('lan', 'minh', 'hoa'), roles=ROLES)
we.jeng.decide = lambda p: picks(
    **{we.k('minh'): ('speak', 0.95, 'love'), we.k('hoa'): ('silent', 0.1, '')}
)
we.send('Cảm ơn cả nhóm nhé!')
dm_ = [d for d in we.decisions('minh', 'message') if d['ledger_ref']]
check(
    'emoji-only signal + speak: silent/react_only, no volunteer turn, the emoji still put',
    dm_
    and dm_[0]['verdict'] == 'silent'
    and dm_[0]['silence_code'] == 'react_only'
    and we.eng.roles('member_volunteer') == []
    and dm_[0]['features'].get('reacted') == 'love',
    dm_,
)

# Only the owner teaches: no wake reason, no judge label, no pulse signal from an assistant's emoji.
check("an assistant's emoji opens no wake reason", AL.WakeReasons(w.gs).reasons() == [])
check(
    "an assistant's emoji puts no label on any decision", all(not d['label'] for d in w.decisions())
)
st = [w.tm.reaction_of(sid, owner_mid, r) for r in got]
check(
    'the projector stores it as received (agent reaction route)',
    all(x and x['status'] == 'received' for x in st),
    st,
)
import agent_pulse as AP  # noqa: E402

sigs = [s for k in (w.k('minh'), w.k('hoa'), w.k('an'), w.k('lan')) for s in AP.signals(w.gs, k)]
check("no pulse signal from an assistant's emoji", sigs == [], sigs)

# Running the same decisions again (a retried batch, a second tab) writes nothing twice.
n_log = len(w.tm.reaction_log(sid, owner_mid))
again = w.do(
    w.runner._judge_reactions,
    w.team_id,
    owner_mid,
    [AJ.public_decision(d) for d in w.decisions(kind='message') if d['ledger_ref']],
)
check(
    "replaying the batch's decisions puts nothing again",
    again == [] and len(w.tm.reaction_log(sid, owner_mid)) == n_log,
    (again, n_log),
)

# ═════ react_k = 0 turns it off: no emotive signal, no batch, no emoji ═════
w0 = World('react-off', members=('lan', 'minh', 'hoa'), roles=ROLES)
w0.tm.set_caps(w0.team_id, {'react_k': 0})
w0.jeng.decide = lambda p: picks(**{k: ('silent', 0.5, 'love') for k in keys_in(p)})
w0.send('Cảm ơn cả nhóm, tuần này làm tốt lắm!')
check(
    'react_k = 0: an emotional message alone opens no batch', w0.jeng.prompts == [], w0.jeng.prompts
)
w0.send('Mọi người ơi, tuần này nên làm gì với kho hàng?')
mid0 = [m for m in w0.messages() if m['author_kind'] == 'owner'][-1]['id']
check(
    'react_k = 0: a batch that runs anyway does not ask for an emoji and puts none',
    w0.jeng.prompts
    and '"react"' not in w0.jeng.prompts[-1]
    and not w0.tm.agent_reactions_for(w0.team['session_id'], [mid0]),
    w0.jeng.prompts[-1:],
)

# ═════ a teammate's message: never the member's own, never over their own review ═════
w2 = World('react-agent', members=('lan', 'minh', 'hoa'), roles=ROLES)
T2 = w2.team
mid_m, _ = w2.ss.append_team_message(
    T2['session_id'],
    'assistant',
    'Báo cáo ads tuần này: ROAS 3,2',
    author_kind='agent',
    author_ref=w2.k('minh'),
    meta={'role': 'member_reply', 'status': 'done', 'applied': True},
)
w2.do(
    w2.runner._agent_react,
    w2.team_id,
    w2.k('lan'),
    {'op': 'react', 'message_id': mid_m, 'value': 'wow', 'reasons': ['on_point'], 'comment': 'Rõ'},
    [],
    't#rx0',
)
fake = [
    {'decision_id': 0, 'agent_key': w2.k('minh'), 'react': 'love', 'score': 0.9},
    {'decision_id': 0, 'agent_key': w2.k('lan'), 'react': 'like', 'score': 0.8},
    {'decision_id': 0, 'agent_key': w2.k('hoa'), 'react': 'haha', 'score': 0.1},
]
placed = w2.do(w2.runner._judge_reactions, w2.team_id, mid_m, fake)
r2 = {
    r['reactor']: r for r in w2.tm.agent_reactions_for(T2['session_id'], [mid_m]).get(mid_m) or []
}
check(
    "never on the member's own message; never over a review the member already left; others may react",
    placed == [w2.k('hoa')]
    and r2[f"agent:{w2.k('lan')}"]['value'] == 'wow'
    and r2[f"agent:{w2.k('lan')}"]['reasons'] == ['on_point']
    and f"agent:{w2.k('minh')}" not in r2
    and r2[f"agent:{w2.k('hoa')}"]['value'] == 'haha'
    and r2[f"agent:{w2.k('hoa')}"]['agent_key'] == w2.k('minh'),
    (placed, r2),
)
check(
    "a teammate's emoji on an assistant's message opens no wake reason for its author",
    AL.WakeReasons(w2.gs).reasons(agent_key=w2.k('minh')) == [],
)
prompt2 = next_prompt(w2, 'minh')
peer = [line for line in prompt2.splitlines() if f'tin #{mid_m} "' in line]
check(
    "Minh's next turn sees Lan's review but not Hoa's bare emoji",
    len(peer) == 1 and 'Rõ' in peer[0] and 'Lan' in peer[0] and 'Hoa' not in peer[0],
    peer or prompt2,
)

# ═════ the `react` op may now put an emoji on the owner's message, emoji only ═════
notes: list = []
owner2, _ = w2.ss.append_team_message(
    T2['session_id'], 'user', 'Cố lên cả nhà', author_kind='owner', author_ref=''
)
w2.do(
    w2.runner._agent_react,
    w2.team_id,
    w2.k('hoa'),
    {'op': 'react', 'message_id': owner2, 'value': 'love', 'reasons': ['on_point'], 'comment': 'x'},
    notes,
    't#rx1',
)
ro = w2.tm.reaction_of(T2['session_id'], owner2, f"agent:{w2.k('hoa')}")
check(
    "react op on the owner's message: the emoji only, about no assistant",
    ro
    and ro['value'] == 'love'
    and ro['reasons'] == []
    and ro['comment'] == ''
    and ro['agent_key'] == '',
    (ro, notes),
)

# react_k = 0: the `react` op may not put an emoji on the owner's message either.
w2.tm.set_caps(w2.team_id, {'react_k': 0})
notes0: list = []
owner3, _ = w2.ss.append_team_message(
    T2['session_id'], 'user', 'Xong rồi', author_kind='owner', author_ref=''
)
w2.do(
    w2.runner._agent_react,
    w2.team_id,
    w2.k('hoa'),
    {'op': 'react', 'message_id': owner3, 'value': 'like'},
    notes0,
    't#rx2',
)
check(
    "react_k = 0: no emoji on the owner's message from the react op, with a note",
    w2.tm.reaction_of(T2['session_id'], owner3, f"agent:{w2.k('hoa')}") is None and notes0,
    notes0,
)

# Frequent bare emoji never crowd a real teammate review out of the next turn (filtered in SQL, not after the limit).
wf = World('react-crowd', members=('lan', 'minh', 'hoa'), roles=ROLES)
TF = wf.team
first, _ = wf.ss.append_team_message(
    TF['session_id'],
    'assistant',
    'Bản nháp đầu',
    author_kind='agent',
    author_ref=wf.k('minh'),
    meta={'role': 'member_reply', 'status': 'done', 'applied': True},
)
wf.do(
    wf.runner._agent_react,
    wf.team_id,
    wf.k('lan'),
    {
        'op': 'react',
        'message_id': first,
        'value': 'like',
        'reasons': ['missing'],
        'comment': 'Thiếu số liệu',
    },
    [],
    'c#0',
)
for i in range(20):
    mi, _ = wf.ss.append_team_message(
        TF['session_id'],
        'assistant',
        f'Tin {i}',
        author_kind='agent',
        author_ref=wf.k('minh'),
        meta={'role': 'member_reply', 'status': 'done', 'applied': True},
    )
    wf.do(
        wf.runner._judge_reactions,
        wf.team_id,
        mi,
        [{'decision_id': 0, 'agent_key': wf.k('hoa'), 'react': 'like', 'score': 0.5}],
    )
peer2 = next_prompt(wf, 'minh')
check(
    "twenty bare emoji later, Lan's review still reaches Minh",
    'Thiếu số liệu' in peer2,
    peer2,
)

finish()
