"""The Usage page's list of chats that spent the most tokens.

    python tests/run.py usage_top_chats     (no network, no model call)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import datetime
import json
import os
import tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-usage-chats-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)
os.environ['NAOTA_CLAUDE_PROJECTS_DIR'] = str(STATE / 'projects')
os.environ['NAOTA_CODEX_SESSIONS_DIR'] = str(STATE / 'codex')

import sessions  # noqa: E402
import turn_context  # noqa: E402
import usage_chats  # noqa: E402
import usage_index  # noqa: E402
import usage_store  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  {str(extra)[:500]}' if not cond else ''))
    if not cond:
        fails.append(name)


store = sessions.SessionStore(db_path=STATE / 'conversations.db')
today = usage_index._today_local().isoformat()
stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
OLD, NOW = 'aaaaaaaa-1111-4111-8111-111111111111', 'bbbbbbbb-1111-4111-8111-111111111111'


def transcript(name, tokens):
    path = STATE / 'projects' / 'p' / name
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {
        'type': 'assistant',
        'timestamp': stamp,
        'sessionId': name[:36],
        'requestId': 'r' + name,
        'message': {
            'id': 'm' + name,
            'model': 'claude-opus-5',
            'usage': {'input_tokens': tokens, 'output_tokens': 1},
        },
    }
    path.write_text(json.dumps(line) + '\n', encoding='utf-8')


def spend(sid, provider, tokens):
    bound = turn_context.bind(turn_context.make('dashboard', la_chu=True, session_id=sid))
    try:
        usage_store.record(provider, 'model-x', tokens, 0)
    finally:
        turn_context.reset(bound)


claude = store.create_session(brain='brain', channel='web', title='Kế hoạch tháng')
store.set_cli_session_id(claude, OLD)
store.set_cli_session_id(claude, NOW)
transcript(OLD + '.jsonl', 5000)
transcript(NOW + '.jsonl', 3000)
transcript(f'{NOW}/subagents/agent-a1.jsonl', 1000)
spend(claude, 'cli', 7000)  # the same turns, seen a second time by Naota's own ledger

api = store.create_session(brain='kho', channel='agent:lan')
store.append_message(api, 'user', 'Viết bài  giúp anh')
spend(api, 'openrouter', 20000)
spend(api, 'openrouter', 1000)

bot = store.create_session(brain='brain', channel='bot:shop', title='Khách')
spend(bot, 'openrouter', 90000)
gone = store.create_session(brain='brain', channel='web', title='Đã xoá')
spend(gone, 'openrouter', 80000)
store.delete(gone)
usage_store.record('openrouter', 'model-x', 70000, 0)  # background work, no chat

usage_index.refresh()
rows = usage_chats.top_chats(today, today)
got = {row['session_id']: row for row in rows}
check('most tokens first', [row['session_id'] for row in rows] == [api, claude], rows)
check('an API chat adds its turns up', got[api]['tokens'] == 21000, got.get(api))
check(
    'a Claude Code chat adds every thread and sub-agent, not counted twice',
    got[claude]['tokens'] == 9003,
    got.get(claude),
)
check(
    'a chat with no title shows its first words, and what is needed to open it',
    got[api]['title'] == 'Viết bài giúp anh'
    and got[api]['channel'] == 'agent:lan'
    and got[api]['brain_ui'] == 'path:kho',
    got.get(api),
)
usage_index.refresh()
check('reading again adds nothing', usage_chats.top_chats(today, today) == rows)
check('one engine only', [r['session_id'] for r in usage_chats.top_chats(today, today, 'claude')] == [claude])
check('another day is empty', usage_chats.top_chats('2020-01-01', '2020-01-02') == [])

print('FAIL' if fails else 'PASS', len(fails))
raise SystemExit(1 if fails else 0)
