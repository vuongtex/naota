"""Small talk takes the lean fast path, whatever the engine.

Run with: python tests/run.py small_talk_fast_path

On Claude Code a plain "chào em" was measured at about 48k input tokens on the full path, and
still 27,665 on the old fast path: Claude Code kept sending every tool schema and the skill list
even though no tool is allowed to run there. Two promises are held here:
  1. A message made ONLY of a greeting or a thank-you goes the fast way at every saving level,
     and nothing that carries a real request slips in with it ("ok làm đi", "chào em, doanh thu
     hôm nay?").
  2. The no-tool path of Claude Code offers no tool at all (`disallowed_tools=["*"]`, measured at
     183 input tokens).
"""

import _paths  # noqa: F401  (server/ on sys.path, test switches on)
import os, tempfile
from pathlib import Path
from unittest import mock

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-smalltalk-'))
# Các module server dưới đây chỉ được nạp sau khi đã đặt thư mục trạng thái tạm ở trên.
import fast_path_runtime as fp  # noqa: E402
import capability_registry, capability_resolver, context_compiler, context_runtime  # noqa: E402

failures = []


def check(name, cond, extra=''):
    if cond:
        print('ok   ' + name)
        return
    print('FAIL ' + name + (f'  [{extra}]' if extra else ''))
    failures.append(name)


# Part 1: which messages count as small talk at all.
SMALL_TALK = [
    'chào em',
    'Chào em 👋',
    'cảm ơn em nhé',
    'Cảm ơn nhiều ạ',
    'hi Naota',
    'thanks!',
    'Xin chào',
    'chào buổi sáng anh',
    'Thank you so much',
    'em cảm ơn ạ',
]
NOT_SMALL_TALK = [
    'ok',
    'ok làm đi',
    'ok cảm ơn',
    'chào em, doanh thu hôm nay thế nào?',
    'cảm ơn, gửi tin cho Lan nhé',
    'cảm ơn em, nhắc anh 7h sáng mai',
    'em ơi',
    'hi, đọc file báo cáo giúp anh',
    'chào ' * 20,
    '',
    'chào em\nxóa lịch họp mai',
    'thanks, now delete the draft',
]
for text in SMALL_TALK:
    check(f'small talk: {text!r}', fp.is_small_talk(text))
for text in NOT_SMALL_TALK:
    check(f'not small talk: {text[:40]!r}', not fp.is_small_talk(text))


# Part 2: with the saving level switched OFF, Claude Code still takes the fast path.
def build_gate(settings):
    """Registry, runtime and canary in a new temp folder. Returns (brain, turn, canary)."""
    workdir = Path(tempfile.mkdtemp(prefix='naota-smalltalk-stack-'))
    brain = workdir / 'brain'
    registry = capability_registry.CapabilityRegistry(workdir / 'registry')
    registry.refresh_tools(brain, [], {})

    def read_settings():
        return settings

    runtime = context_runtime.ObserveRuntime(workdir / 'runtime', settings_reader=read_settings)
    turn = runtime.start_turn('session-small-talk', str(brain), 'dashboard')
    turn.registry_revision = registry.revision(brain)
    canary = fp.FastPathCanary(
        registry,
        capability_resolver.DeterministicResolver(registry),
        context_compiler.ContextCompiler(registry),
        runtime,
        settings_reader=read_settings,
    )
    return brain, turn, canary


# "Off" on the Usage page is stored as mode "shadow" (see config.py), which is also the default.
SAVING_OFF = {'context_runtime': {'mode': 'shadow'}}
CLAUDE_CODE = ('anthropic-cli', 'claude-opus-5-5', 'cli')


def plan_for(text, channel='dashboard', engine=CLAUDE_CODE, attached=False):
    brain, turn, canary = build_gate(SAVING_OFF)
    provider, model, kind = engine
    return canary.prepare(turn, text, str(brain), channel, provider, model, kind, attached, '', '')


plan = plan_for('chào em')
check('greeting with saving level off: fast path executes', plan.action == 'execute', plan)
lengths = [len(str(message.get('content') or '')) for message in plan.messages]
last_content = plan.messages[-1].get('content', '') if plan.messages else ''
check(
    'the capsule carries the greeting and a small system prompt',
    plan.messages and last_content.endswith('chào em') and sum(lengths) < 6_000,
    lengths,
)

plan = plan_for('chào em, doanh thu hôm nay thế nào?')
check(
    'a real question with saving level off stays on the full path',
    (plan.action, plan.reason) == ('legacy', 'mode_not_canary'),
    plan,
)

plan = plan_for('cảm ơn em', attached=True)
check('a greeting with an attachment stays on the full path', plan.action == 'legacy', plan)

plan = plan_for('thanks!', channel='telegram', engine=('groq', 'llama-3.3-70b', 'api'))
check('other channels and API engines too', plan.action == 'execute', plan)


# Part 3: the no-tool path of Claude Code ships no tool schema.
import main  # noqa: E402

conversation = [{'role': 'system', 'content': 'x'}, {'role': 'user', 'content': 'chào em'}]
with mock.patch.object(main, '_claude_sub_doc', lambda cli, prompt, model: cli):
    cli = main._claude_sub_stream('', conversation, tiet_kiem=True)
check(
    'Claude Code no-tool path disallows every tool',
    cli.disallowed_tools == ['*'],
    cli.disallowed_tools,
)
blocked = getattr(cli._options(), 'disallowed_tools', None)
check('...and the SDK options carry it', '*' in (blocked or []), blocked)
check('...with the bare system prompt (no claude_code preset)', cli.system_prompt_raw is True)

if failures:
    print()
    raise SystemExit(f'FAIL {len(failures)}: ' + '; '.join(failures[:4]))
print('\nAll green.')
