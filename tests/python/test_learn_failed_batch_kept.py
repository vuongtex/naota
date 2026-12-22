"""A learning batch that fails gives its messages back.

The queue is emptied when a batch starts reading. When the engine then failed (error, timeout, plan
allowance used up) or answered nonsense, those messages were gone: never learned, never read again.
Now they wait for a later owner turn, at growing distances, and a part no engine can handle is
dropped after a few tries without taking newer messages with it.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import asyncio
import json
import time

from learn import LearnDeps, LearnFeature
from test_learn_tu_viec_nen import save_text

GOOD = json.dumps({'facts': [], 'wiki': [], 'notes': 'Không có gì mới.'})
LONG = 'Shop đổi giờ mở cửa sang 8 giờ sáng, nghỉ thứ Hai, giao hàng nội thành miễn phí từ 300 nghìn.'


class Chats:
    def __init__(self):
        self.messages = {}

    def say(self, sid, number):
        self.messages.setdefault(sid, []).extend(
            [
                {'role': 'user', 'content': f'cau-{number} {LONG}'},
                {'role': 'assistant', 'content': f'dap-{number} {LONG}'},
            ]
        )

    def get_session(self, sid):
        return {'id': sid, 'channel': 'web'}

    def get_messages(self, sid):
        return list(self.messages.get(sid, []))

    def list_sessions(self, **_kw):
        return []


def make(tmp_path, chats, replies):
    """A learner whose engine answers from `replies` (an exception instance is raised)."""
    learner = LearnFeature(
        LearnDeps(
            build_system_prompt=lambda name: '',
            brain_root=lambda name: str(tmp_path),
            brain_memory_dir=lambda name: tmp_path / 'memory',
            resolve_subfolder=lambda root, key, default: str(tmp_path / 'wiki'),
            aux_model=lambda: None,
            atomic_write_text=save_text,
            sessions_store=chats,
            state_dir=tmp_path,
            readonly_tools=['Read'],
        )
    )
    learner.prompts = []

    async def engine(brain, prompt, conf, tag='learn'):
        learner.prompts.append(prompt)
        reply = replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    learner._spawn_readonly = engine
    return learner


async def owner_says(learner, chats, number, sid='c1'):
    chats.say(sid, number)
    learner._launch_batch = lambda brain: learner.started.append(brain)
    learner.started = []
    await learner.enqueue('brain', sid, f'cau-{number} {LONG}', LONG)
    return learner.started


def batch(learner):
    try:
        return asyncio.run(learner.run_once('brain', reason='auto'))
    except (OSError, asyncio.CancelledError) as exc:
        return exc


def make_due(learner):
    """The waiting time after a failure has passed."""
    learner._pending['brain']['failed']['retry_at'] = time.time() - 1


def test_messages_of_a_failed_batch_are_read_again_once(tmp_path):
    failures = ('__ERROR__ usage limit reached', '', 'xin lỗi, tôi không hiểu', OSError('disk'))
    for n, failure in enumerate(failures):
        home = tmp_path / str(n)
        home.mkdir()
        chats = Chats()
        learner = make(home, chats, [failure, GOOD])
        asyncio.run(owner_says(learner, chats, 1))
        asyncio.run(owner_says(learner, chats, 2))
        batch(learner)
        assert 'brain' in learner._pending, f'{failure!r}: the messages are gone'
        asyncio.run(owner_says(learner, chats, 3))
        assert batch(learner)['ok']
        again = learner.prompts[1]
        assert all(again.count(f'cau-{k} ') == 1 for k in (1, 2, 3)), failure
        # Learned: nothing is left to read a third time.
        assert not learner._pending and not learner._turns


def test_background_job_of_a_failed_batch_comes_back(tmp_path):
    learner = make(tmp_path, Chats(), ['', GOOD])
    asyncio.run(learner.enqueue_job('brain', 'Báo cáo tuần', '', LONG))
    batch(learner)
    assert batch(learner)['ok']
    assert 'Báo cáo tuần' in learner.prompts[1]


def test_the_retry_waits_and_then_follows_the_owner(tmp_path):
    chats = Chats()
    learner = make(tmp_path, chats, ['', GOOD])
    asyncio.run(owner_says(learner, chats, 1))
    batch(learner)
    assert asyncio.run(owner_says(learner, chats, 2)) == [], 'a broken engine is not hammered'
    learner.started = []
    learner._after_batch()
    assert learner.started == [], 'nor by a batch of another brain that ends'
    make_due(learner)
    assert asyncio.run(owner_says(learner, chats, 3)) == ['brain']


def test_remember_this_does_not_wait_for_the_retry(tmp_path):
    chats = Chats()
    learner = make(tmp_path, chats, [''])
    asyncio.run(owner_says(learner, chats, 1))
    batch(learner)
    chats.say('c1', 2)
    learner.started = []
    asyncio.run(learner.enqueue('brain', 'c1', 'Ghi nhớ giúp: ' + LONG, LONG))
    assert learner.started == ['brain']


def test_poison_batch_is_dropped_but_newer_messages_stay(tmp_path):
    chats = Chats()
    learner = make(tmp_path, chats, ['không phải JSON'] * 3 + [GOOD])
    asyncio.run(owner_says(learner, chats, 1))
    for _ in range(2):
        batch(learner)
        make_due(learner)
    asyncio.run(owner_says(learner, chats, 2))
    batch(learner)
    assert batch(learner)['ok']
    last = learner.prompts[-1]
    assert 'cau-2 ' in last and 'cau-1 ' not in last
    # With nothing newer, the queue ends up empty instead of being retried for good.
    learner = make(tmp_path / 'x', chats, ['không phải JSON'] * 9)
    asyncio.run(owner_says(learner, chats, 3))
    for _ in range(9):
        if 'brain' not in learner._pending:
            break
        batch(learner)
        if learner._pending:
            make_due(learner)
    assert not learner._pending and len(learner.prompts) == 3


def test_server_stopped_mid_batch_keeps_the_messages(tmp_path):
    chats = Chats()
    learner = make(tmp_path, chats, [])
    asyncio.run(owner_says(learner, chats, 1))
    on_disk = {}

    async def killed(*_a, **_k):
        # What a power cut at this point leaves on the disk.
        on_disk['queue'] = learner.queue_path.read_text(encoding='utf-8')
        return GOOD

    learner._spawn_readonly = killed
    assert batch(learner)['ok']
    # Finished normally: a restart finds nothing to learn again.
    assert not make(tmp_path, chats, [])._pending
    learner.queue_path.write_text(on_disk['queue'], encoding='utf-8')
    revived = make(tmp_path, chats, [GOOD])
    assert revived._pending['brain']['convs'] == {'c1'}
    assert batch(revived)['ok'] and 'cau-1 ' in revived.prompts[0]


def test_brain_locked_by_another_writer_keeps_the_messages(tmp_path):
    chats = Chats()
    learner = make(tmp_path, chats, [GOOD, GOOD])
    asyncio.run(owner_says(learner, chats, 1))
    real = learner._promote_sync

    def locked(*_a, **_k):
        report = {key: [] for key in learner._REPORT_KEYS}
        return {**report, 'commit': None, 'lock_busy': True}

    learner._promote_sync = locked
    batch(learner)
    learner._promote_sync = real
    assert 'brain' in learner._pending
    assert batch(learner)['ok'] and 'cau-1 ' in learner.prompts[1]


def test_part_that_did_not_fit_is_not_counted_twice(tmp_path):
    chats = Chats()
    learner = make(tmp_path, chats, [''])
    learner.DIGEST_MAX = 600
    for k in range(1, 7):
        asyncio.run(owner_says(learner, chats, k))
    batch(learner)
    assert learner._turns == {('brain', 'c1'): 6}


def test_a_locked_chat_database_is_not_an_empty_chat(tmp_path):
    chats = Chats()
    learner = make(tmp_path, chats, [GOOD])
    asyncio.run(owner_says(learner, chats, 1))
    real, chats.get_messages = chats.get_messages, None  # every read raises
    try:
        asyncio.run(learner.run_once('brain', reason='auto'))
    except TypeError:
        pass
    chats.get_messages = real
    assert batch(learner)['ok'] and 'cau-1 ' in learner.prompts[0]


if __name__ == '__main__':
    import tempfile
    from pathlib import Path

    for name, test in list(globals().items()):
        if name.startswith('test_') and callable(test):
            with tempfile.TemporaryDirectory() as folder:
                test(Path(folder))
            print(f'ok  {name}')
