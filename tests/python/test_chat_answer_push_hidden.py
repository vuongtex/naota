"""A chat answer kept out of the bell still rings the phone.

    python tests/python/test_chat_answer_push_hidden.py

An earlier change keeps a notice out of the bell when its content sits in a chat
with its own red dot. The push went with it, so a long answer, a background
job's follow-up and a Gate task stopped ringing a phone in a pocket, where no
red dot can be seen. With "notify every answer" on, a short answer rang and a
long one did not.

- a chat turn's answer (push_if_away) pushes when the notice would have rung, or when "notify every answer" is on;
- it still leaves nothing in the bell, names its chat (the device showing that chat stays quiet) and opens it on a tap;
- the default (only urgent notices ring, switch off) is unchanged: no push;
- a job result reported into a chat (no push_if_away) and a muted partner stay as that change left them: no push."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-chat-answer-push-')

import inbox  # noqa: E402
import main  # noqa: E402
import notify_policy  # noqa: E402
import webpush  # noqa: E402

breaks = []


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (('  [' + str(additional)[:300] + ']') if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


pushes_val = []


async def stub_deliver(*a, **k):
    pushes_val.append((a, k))
    return 1, 0, []


main.webpush.gui_het = stub_deliver
webpush.so_sub = lambda: 1
main.cfgmod.gate_active = lambda: False
repo = main.get_store()
FOLLOWUP_val = main.turn_done_notice.FOLLOWUP_HEAD


def assign_deliver(**kv_val) -> None:
    st_val = main.cfgmod.read_settings()
    pth = dict(st_val.get('push') or {})
    for k, val in kv_val.items():
        if val is None:
            pth.pop(k, None)
        else:
            pth[k] = val
    st_val['push'] = pth
    main.cfgmod.write_settings(st_val)


async def execute() -> None:
    sess_id = repo.create_session('Chat', channel='web')
    sess_id = sess_id['id'] if isinstance(sess_id, dict) else sess_id
    repo.rename(sess_id, 'Video render')

    async def round(marker, ask_item, reply, secs, brand_new=True):
        if brand_new:
            main.push_policy.reset()  # one buzz per chat per 10 minutes: each scenario starts clean
        pushes_val.clear()
        await main._bao_luot_dai_xong(sess_id, 'brain', marker, ask_item, reply, secs)
        await asyncio.sleep(0.05)
        return list(pushes_val)

    received = await round('t1', 'render the video', 'The video is done.', 400)
    verify('default: a long answer does not push', received == [], received)

    assign_deliver(turn_done='all')
    chime_earlier = len(inbox.danh_sach(50))
    received = await round('t2', 'render the video again', 'The second video is done.', 400)
    verify('every answer: a long answer pushes once', len(received) == 1, received)
    a, k = received[0] if received else ((), {})
    verify(
        'the push names its chat and stays quiet where that chat is on screen',
        k.get('quiet_if_visible') is True and k.get('session_id') == sess_id,
        k,
    )
    verify('a tap opens the chat', len(a) > 2 and a[2] == f'/?mo_phien={sess_id}', a)
    verify('the push carries the answer', len(a) > 1 and 'second video' in a[1], a)
    verify('nothing is added to the bell', len(inbox.danh_sach(50)) == chime_earlier)
    received = await round('t2b', 'one more thing', 'Done too.', 400, brand_new=False)
    verify(
        'a second answer in the same chat within 10 minutes stays quiet', received == [], received
    )
    received = await round('t3', FOLLOWUP_val + ' ffmpeg', 'The audio is added.', 5)
    verify("every answer: a background job's follow-up pushes", len(received) == 1, received)
    verify(
        "the push is titled with the chat, not 'Naota'",
        received and received[0][0][0] == 'Video render',
        received,
    )
    received = await round('t3', FOLLOWUP_val + ' ffmpeg', 'The audio is added.', 5)
    verify('the same turn does not push twice', received == [], received)
    notify_policy.set_mode('answer', 'off')
    received = await round('t3b', 'render once more', 'Another video is done.', 400)
    verify('chat answers turned off in the filter: no push', received == [], received)
    notify_policy.set_mode('answer', 'all')

    assign_deliver(preview='hidden')
    received = await round('t4', 'render a third', 'A secret result.', 400)
    verify(
        'hidden preview: the push does not carry the text',
        len(received) == 1 and 'secret' not in received[0][0][1],
        received,
    )
    assign_deliver(preview=None, turn_done=None)

    # 3. Switch off, but the owner lets job results ring: a long answer pushes, as earlier.
    for gen_item in notify_policy.GROUPS:
        notify_policy.set_mode(gen_item, 'important')
    received = await round('t5', 'render a fourth', 'The fourth video is done.', 400)
    verify('job results ring: a long answer pushes', len(received) == 1, received)

    pushes_val.clear()
    await main._notify_owner(main.WEB_CHAT_PREFIX + sess_id, "Job 'Price list' is done.")
    await asyncio.sleep(0.05)
    verify('a job result reported into a chat still does not push', pushes_val == [], pushes_val)
    pushes_val.clear()
    await main._notify_owner(
        main.WEB_CHAT_PREFIX + sess_id, "Job 'Budget ramp' is blocked.", level='urgent'
    )
    await asyncio.sleep(0.05)
    verify('an urgent notice still pushes', len(pushes_val) == 1, pushes_val)

    worker_sess_id = repo.create_session('Partner', channel='agent:writer')
    worker_sess_id = worker_sess_id['id'] if isinstance(worker_sess_id, dict) else worker_sess_id
    real_val = main._partner_muted
    main._partner_muted = lambda row: True
    try:
        pushes_val.clear()
        await main._bo_vao_hom_thu(
            main.WEB_CHAT_PREFIX + worker_sess_id,
            'The draft is done.',
            kind='answer',
            source='job',
            push_if_away=True,
        )
        await asyncio.sleep(0.05)
        verify("a muted partner's answer does not push", pushes_val == [], pushes_val)
    finally:
        main._partner_muted = real_val


asyncio.run(execute())

if breaks:
    print(f"\nFAIL - test_chat_answer_push_hidden: {len(breaks)}: {', '.join(breaks)}")
    raise SystemExit(1)
print('\nOK - test_chat_answer_push_hidden: all pass')
