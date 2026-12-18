"""Claude Code's leftover background work is adopted and reported back.

A long video render or edit started from the chat finished and nothing said so,
in the chat or the bell. Claude Code's `claude` stays warm between turns and its
Bash tool runs every command in a new session, so the process group check the
other CLI engines rely on never saw what it left running. The engine now carries
an environment mark (tien_trinh_nen.ENV_MARK); these tests rebuild the real
process layout with real processes.

    python tests/run.py claude_bg_adopt"""

import os
import subprocess
import sys
import tempfile
import time

from _paths import ROOT, SERVER  # noqa: E402,F401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-cbga-')
import asyncio  # noqa: E402

import tien_trinh_nen as T  # noqa: E402
import turn_done_notice as N  # noqa: E402
import warm_pool  # noqa: E402

breaks = []


def verify(label, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  [{additional}]' if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


# == turn_done_notice (every platform) ==
os.environ.pop('NAOTA_LONG_TURN_NOTIFY_S', None)
verify('a short turn does not ring', not N.should_notify(30, 'hi', 'answer'))
verify(
    'a turn of 3 minutes or more rings', N.should_notify(200, 'make the video', 'Here is the video')
)
verify('an empty answer never rings', not N.should_notify(900, 'x', '  '))
verify(
    "a background job's follow-up rings however short",
    N.should_notify(5, N.FOLLOWUP_HEAD + ' ffmpeg (4 phút).\nLàm tiếp: ...', 'Done, link below'),
)
os.environ['NAOTA_LONG_TURN_NOTIFY_S'] = '0'
verify(
    'NAOTA_LONG_TURN_NOTIFY_S=0 keeps only follow-ups',
    not N.should_notify(5000, 'x', 'y') and N.should_notify(1, N.FOLLOWUP_HEAD, 'y'),
)
os.environ['NAOTA_LONG_TURN_NOTIFY_S'] = 'nonsense'
verify('a broken threshold falls back to the default', N.threshold_s() == N.DEFAULT_THRESHOLD_S)
os.environ.pop('NAOTA_LONG_TURN_NOTIFY_S', None)
verify('a long answer is cut for the bell', len(N.notice_text('a' * 5000)) <= N.MAX_BODY + 3)
code_text_main = (SERVER / 'main.py').read_text(encoding='utf-8')
verify(
    'the follow-up turn opens with the shared head',
    'turn_done_notice.FOLLOWUP_HEAD} {mo_ta}' in code_text_main,
)
verify(
    'run_turn rings the bell for a long turn',
    'await _bao_luot_dai_xong(conv_sid, brain, turn_tag' in code_text_main,
)
verify(
    'the long-turn push stays quiet on a device showing Naota',
    'push_if_away=True' in code_text_main,
)
sw = (ROOT / 'dashboard' / 'sw.js').read_text(encoding='utf-8')
verify(
    'the service worker honours quiet_if_visible', 'd.quiet_if_visible' in sw and 'c.focused' in sw
)


# == warm_pool.detach keeps the process ==
class _H(warm_pool.Handle):
    kind = 'claude'

    def __init__(self) -> None:
        self.closed = False

    def alive(self):
        return not self.closed

    async def close(self) -> None:
        self.closed = True


async def _discard():
    os.environ['NAOTA_WARM_BUDGET_MB'] = '4000'
    group_pool = warm_pool.Pool()
    hdr = _H()
    slot_val = group_pool.admit('conv1', 'claude', 'fp', hdr)
    earlier = group_pool.peek('conv1') is slot_val
    group_pool.detach(slot_val)
    await asyncio.sleep(0.05)
    del os.environ['NAOTA_WARM_BUDGET_MB']
    return earlier, group_pool.peek('conv1'), hdr.closed


earlier, remaining, shut = asyncio.run(_discard())
verify('detach takes the slot out of the pool', earlier and remaining is None, (earlier, remaining))
verify('detach does not close the process', shut is False)


# == claude_warm: the mark rides on the engine's options, and the process lingers for its tasks ==
import claude_warm  # noqa: E402


class _Opts:
    def __init__(self) -> None:
        self.env = {'ANTHROPIC_API_KEY': 'k'}


class _Cli:
    tag = 'chat:abc:1'

    def __init__(self) -> None:
        self.calls = 0

    def _options(self):
        self.calls += 1
        return _Opts()


cli_val = _Cli()
claude_warm.mark_background(cli_val, 'sess-1')
claude_warm.mark_background(cli_val, 'sess-1')
obj = cli_val._options()
if T.POSIX:
    verify(
        'the engine starts with the mark in its environment',
        obj.env.get(T.ENV_MARK) == 'sess-1',
        obj.env,
    )
    verify('its own environment is kept', obj.env.get('ANTHROPIC_API_KEY') == 'k')
    verify('marking twice wraps once', cli_val.calls == 1)
    verify("the turn's tag knows its mark", T._MARKS_BY_TAG.get('chat:abc:1') == ['sess-1'])
    T.bo_tag('chat:abc:1')
    verify('bo_tag forgets the mark', 'chat:abc:1' not in T._MARKS_BY_TAG)

from claude_agent_sdk import SystemMessage  # noqa: E402
import claude_sdk_engine as eng  # noqa: E402


class _Client:
    def __init__(self, msgs) -> None:
        self.msgs = msgs

    async def receive_messages(self):
        for mat in self.msgs:
            await asyncio.sleep(0.01)
            yield mat
        await asyncio.sleep(3600)


class _LH:
    def __init__(self, msgs) -> None:
        self.client = _Client(msgs)
        self.closed = False

    async def close(self) -> None:
        self.closed = True


async def _linger_fn(msgs, cap=5.0):
    comp_val = eng._CompletionWatch(None)
    comp_val.tasks.add('t1')
    hdr = _LH(msgs)
    claude_warm._linger(hdr, comp_val, cap=cap)
    t0_val = time.time()
    while not hdr.closed and time.time() - t0_val < cap + 2:
        await asyncio.sleep(0.02)
    return hdr.closed, time.time() - t0_val


shut, took_val = asyncio.run(
    _linger_fn([SystemMessage('task_notification', {'task_id': 't1', 'status': 'completed'})])
)
verify(
    'a lingering process closes once its background task completes', shut and took_val < 2, took_val
)
shut, took_val = asyncio.run(_linger_fn([], cap=0.3))
verify('a lingering process closes at its cap', shut and took_val < 2, took_val)
bw = (SERVER / 'claude_warm.py').read_text(encoding='utf-8')
verify(
    'a turn that ends with tasks running lingers instead of closing',
    'elif linger and handle.alive():' in bw and '_linger(handle, completion)' in bw,
)

# == every CLI engine carries the mark, not only Claude Code ==
verify(
    "a dashboard turn's mark is its conversation", T.mark_for('chat:abc123:9f8e') == 'chat:abc123'
)
verify('other tags keep their own mark', T.mark_for('telegram:42') == 'telegram:42')
if T.POSIX:
    exc = T.mark_env({'PATH': '/bin'}, 'chat:conv9:t1')
    verify(
        "mark_env adds the conversation's mark and keeps the env",
        exc.get(T.ENV_MARK) == 'chat:conv9' and exc.get('PATH') == '/bin',
    )
    verify(
        'mark_env notes the mark for the turn',
        T._MARKS_BY_TAG.get('chat:conv9:t1') == ['chat:conv9'],
    )
    T.bo_tag('chat:conv9:t1')
    verify(
        "mark_env with no env starts from the server's",
        T.mark_env(None, 'x:1').get('PATH') == os.environ.get('PATH'),
    )
    T.bo_tag('x:1')
for handle2, needle in (
    ('claude_cli.py', 'env=_mark_env(codex_env('),
    ('codex_steer.py', 'env = cc._mark_env(env, tag)'),
    ('codex_steer.py', 'tien_trinh_nen.note_mark(cli.tag, tien_trinh_nen.mark_for(cli.tag))'),
    ('grok_cli.py', 'env=_mark_env(_grok_env('),
    ('antigravity_cli.py', 'tien_trinh_nen.mark_env(base, self.tag)'),
):
    verify(
        f'{handle2} starts its engine with the mark',
        needle in (SERVER / handle2).read_text(encoding='utf-8'),
    )

if not T.POSIX:
    print('SKIPPED the process tests: Windows has no process groups.')
    if breaks:
        raise SystemExit(f'\nFAIL - test_claude_bg_adopt: {len(breaks)}')
    print('\nOK - test_claude_bg_adopt')
    raise SystemExit(0)

WD = tempfile.mkdtemp(prefix='naota-cbga-wd-')


def marked_env_fn(mark_val):
    return {**os.environ, T.ENV_MARK: mark_val}


# == 1. `nohup cmd &` from Claude Code's Bash tool: the shell (own session) exits, the command is orphaned ==
sh_val = subprocess.Popen(
    ['sh', '-c', '(sleep 1.5; echo x > render.mp4) &\nexit 0'],
    cwd=WD,
    start_new_session=True,
    env=marked_env_fn('conv-A'),
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
sh_val.wait()
time.sleep(0.2)
verify(
    'the orphaned command is found by its mark',
    len(T.groups_left_by_mark('conv-A')) == 1,
    T.groups_left_by_mark('conv-A'),
)
verify("another conversation's mark sees nothing", T.groups_left_by_mark('conv-B') == [])
T.note_mark('chat:A:1', 'conv-A')
T.dat_loi_dan('web:A', 'add the audio and send the video')
verify('co_nhom_song sees the marked work', T.co_nhom_song('chat:A:1'))
ds = T.nhan_nuoi_theo_tag('chat:A:1', WD, 'web:A')
verify('the end of the turn adopts it', len(ds) == 1, ds)
verify(
    'naota_job op=then is no longer dropped for Claude Code',
    bool(ds)
    and ds[0].get('sau_khi_xong') == 'add the audio and send the video'
    and ds[0].get('noi_tiep'),
)
verify('an adopted group is not adopted twice', T.groups_left_by_mark('conv-A') == [])
done_val = []
t0_val = time.time()
while not done_val and time.time() - t0_val < 8:
    time.sleep(0.3)
    done_val = T.kiem_mot_luot()
verify(
    'it is reported done when it ends',
    len(done_val) == 1 and done_val[0]['trang_thai'] == 'xong',
    done_val,
)
verify(
    'the report lists the new file',
    bool(done_val) and any(handle2.endswith('render.mp4') for handle2 in done_val[0]['file_moi']),
)

# == 2. A process still owned by a live engine (an MCP server) is not the owner's background work ==
driver = (
    'import subprocess,sys,time\n'
    'p = subprocess.Popen(sys.argv[1:], start_new_session=True)\n'
    'time.sleep(2.5)\n'
    'p.terminate()\n'
)
driver_name_p = subprocess.Popen(
    [sys.executable, '-c', driver, 'sleep', '30'], env=marked_env_fn('conv-C')
)
time.sleep(0.4)
verify(
    'a server child of a live engine is left alone',
    T.groups_left_by_mark('conv-C') == [],
    T.groups_left_by_mark('conv-C'),
)
verify(
    "the engine itself (in the server's own group) is left alone",
    all(gen_item != os.getpgrp() for gen_item in T.groups_left_by_mark('conv-C')),
)

# == 3. A turn that ended while Claude Code still runs a background task: its shell is adopted ==
driver_name_queue_obj = subprocess.Popen(
    [sys.executable, '-c', driver, 'bash', '-c', 'sleep 1.8; true'], env=marked_env_fn('conv-D')
)
time.sleep(0.4)
verify(
    'a background task shell of a live engine is adopted',
    len(T.groups_left_by_mark('conv-D')) == 1,
    T.groups_left_by_mark('conv-D'),
)
driver_name_p.wait()
driver_name_queue_obj.wait()

# == 4. The report names the real command, not Claude Code's shell wrapper ==
wrapped = (
    '/bin/bash -c source /root/.claude/shell-snapshots/snapshot-bash-1-x.sh 2>/dev/null || true && '
    "eval 'ffmpeg -i in.mp4 -c:v libx264 out.mp4' < /dev/null && pwd -P >| /tmp/claude-ab12-cwd"
)
verify(
    "Claude Code's shell wrapper is unwrapped in the description",
    T.mo_ta_lenh([{'cmd': wrapped}]) == 'ffmpeg -i in.mp4 -c:v libx264 out.mp4',
    T.mo_ta_lenh([{'cmd': wrapped}]),
)

# == 5. Single quotes inside the wrapper read as typed, not as '"'"' runs ==
quoted = (
    '/bin/bash -c source /root/.claude/shell-snapshots/snapshot-bash-1-x.sh 2>/dev/null || true && '
    "eval 'cd /data && python3 - <<'\"'\"'EOF'\"'\"' p='\"'\"'server.py'\"'\"'' < /dev/null "
    '&& pwd -P >| /tmp/claude-ab12-cwd'
)
verify(
    'single quotes in a wrapped command are shown as typed',
    T.mo_ta_lenh([{'cmd': quoted}]) == "cd /data && python3 - <<'EOF' p='server.py'",
    T.mo_ta_lenh([{'cmd': quoted}]),
)
quoted2 = (
    '/bin/bash -c source /root/.claude/shell-snapshots/snapshot-bash-1-x.sh 2>/dev/null || true && '
    "eval 'cat > a.sh <<'\\''EOF'\\''' < /dev/null && pwd -P >| /tmp/claude-ab12-cwd"
)
verify(
    "the '\\'' quote form is shown as typed too",
    T.mo_ta_lenh([{'cmd': quoted2}]) == "cat > a.sh <<'EOF'",
    T.mo_ta_lenh([{'cmd': quoted2}]),
)

if breaks:
    raise SystemExit(f'\nFAIL - test_claude_bg_adopt: {len(breaks)}')
print('\nOK - test_claude_bg_adopt')
