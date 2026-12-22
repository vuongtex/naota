"""Every Claude family gets the thinking type its own documentation accepts.

    python tests/python/test_claude_thinking_by_model.py       (no network)

Table "Thinking types by model", read 2026-12-23:
https://platform.claude.com/docs/en/build-with-claude/thinking/reference/configuration
Effort levels: https://platform.claude.com/docs/en/build-with-claude/effort
A wrong type is a 400, so the person only saw an error once a thinking level was on.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-thinking-')

import engine  # noqa: E402

failures = []


def check(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


ADAPTIVE = (
    'claude-fable-5-2 claude-mythos-5-2 claude-fable-5-1 claude-fable-5 claude-mythos-5 '
    'claude-opus-5-6 claude-opus-5-5 claude-opus-5 claude-sonnet-5-6 claude-sonnet-5-5 '
    'claude-sonnet-5 claude-haiku-5-5 claude-opus-4-8 claude-opus-4-7 claude-opus-4-6 '
    'claude-sonnet-4-6 '
    # the same models as gateways spell them
    'anthropic/claude-opus-4.8 claude-sonnet-4.6'
).split()
BUDGET = (
    'claude-opus-4-5 claude-opus-4-5-20251101 claude-haiku-4-5 claude-haiku-4-5-20251001 '
    'claude-sonnet-4-5 anthropic/claude-opus-4.5'
).split()
LEVELS = ('low', 'medium', 'high', 'xhigh', 'ultra')
# Only these know effort; the other extended-thinking models refuse the field.
WITH_EFFORT = 'opus-4'

for model in ADAPTIVE:
    sent = [engine._anthropic_reasoning(model, level) for level in LEVELS]
    check(f'{model}: adaptive', all(p['thinking']['type'] == 'adaptive' for p in sent), sent[0])
    top = sent[-1]['output_config']['effort']
    check(f'{model}: the top level is max', top == 'max', top)

for model in BUDGET:
    for level in LEVELS:
        sent = engine._anthropic_reasoning(model, level)
        thinking = sent['thinking']
        check(f'{model} {level}: a token budget', thinking['type'] == 'enabled', sent)
        budget = thinking.get('budget_tokens', 0)
        check(f'{model} {level}: budget in range', 1024 <= budget < sent['max_tokens'] <= 64000)
        effort = (sent.get('output_config') or {}).get('effort')
        if WITH_EFFORT in model:
            check(f'{model} {level}: an effort it knows', effort in ('low', 'medium', 'high'), effort)
        else:
            check(f'{model} {level}: no effort field', effort is None, effort)

for model in (*ADAPTIVE, *BUDGET):
    check(f'{model}: off sends nothing', engine._anthropic_reasoning(model, 'off') == {})

print('\n' + (f'{len(failures)} FAILED: {failures}' if failures else 'all passed'))
raise SystemExit(1 if failures else 0)
