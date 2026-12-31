"""Which chats spent the most tokens in a period (the Usage page).

Two sources, joined on the chat id:
  - the transcripts Claude Code and Codex keep, already indexed per file: a file belongs to a chat through the
    engine thread the chat used. These reach back to before this table existed;
  - the usage events Naota writes, which name the chat (`chat`) since this table exists: the only source for
    engines without a transcript (API keys, Grok Build, Antigravity).
A Claude or Codex turn is in both, so per chat and engine the larger of the two counts, never the sum.

Only the owner's own chats, those a click can open: a bot's customers, the assistant panel of the inbox and team
rooms are left out, and so is a chat that was deleted.
"""

import re
import sqlite3

import brain_paths
import sessions
import usage_index
import usage_parsers

LIMIT = 8
_LEFT_OUT = sessions.KENH_BOT + sessions.KENH_TEAM + sessions.INBOX_AGENT_CHANNELS
_UUID = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', re.I)
_LOGGED = ('claude', 'codex')  # engines whose transcripts Naota indexes


def _chats() -> tuple[dict, dict]:
    """({chat id: row}, {engine thread id: chat id}) from the conversation store, read only."""
    db_file = usage_index._conversations_db()
    if not db_file.exists():
        return {}, {}
    conn = sqlite3.connect(f'file:{db_file}?mode=ro', uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            'SELECT id, title, brain, channel, cli_session_id, codex_thread_id FROM sessions'
        ).fetchall()
        chats = {
            row['id']: dict(row)
            for row in rows
            if not str(row['channel'] or '').startswith(_LEFT_OUT)
        }
        threads = {}
        for row in conn.execute('SELECT cli_session_id, session_id FROM cli_session_history'):
            threads[row[0].lower()] = row[1]
        for row in rows:
            for thread in (row['cli_session_id'], row['codex_thread_id']):
                if thread:
                    threads[thread.lower()] = row['id']
        return chats, threads
    finally:
        conn.close()


def _first_words(ids: list) -> dict:
    """{chat id: the owner's first words} for chats that have no title yet."""
    if not ids:
        return {}
    conn = sqlite3.connect(f'file:{usage_index._conversations_db()}?mode=ro', uri=True, timeout=5.0)
    try:
        found = {}
        for sid in ids:
            row = conn.execute(
                "SELECT substr(content, 1, 80) FROM messages WHERE session_id=? AND role='user' "
                'ORDER BY ts, id LIMIT 1',
                (sid,),
            ).fetchone()
            found[sid] = ' '.join(str((row or [''])[0] or '').split())
        return found
    finally:
        conn.close()


def _chat_of(path: str, threads: dict) -> str:
    """The chat a transcript file belongs to: the thread id is in its name, or in the folder of a sub-agent."""
    for part in reversed(re.split(r'[\\/]', path)):
        for thread in _UUID.findall(part):
            if thread.lower() in threads:
                return threads[thread.lower()]
    return ''


def _totals(start: str, end: str, provider: str | None, threads: dict) -> dict:
    """{chat id: [tokens, dollars at API prices]}"""
    prices = usage_parsers.load_prices()
    conn = usage_index._connect()
    try:
        rows = usage_index._rows_between(conn, start, end, provider)
        where, args = 'day BETWEEN ? AND ?', [start, end]
        if provider:
            where, args = where + ' AND provider=?', [*args, provider]
        events = conn.execute(
            f'SELECT chat, provider, model, SUM(input), SUM(output) FROM chat_daily WHERE {where} '
            'GROUP BY chat, provider, model',
            args,
        ).fetchall()
    finally:
        conn.close()
    owners: dict = {}
    logs: dict = {}
    for row in rows:
        path = row[usage_index._PATH] or ''
        if row[1] not in _LOGGED:
            continue
        if path not in owners:
            owners[path] = _chat_of(path, threads)
        if owners[path]:
            sums = logs.setdefault((owners[path], row[1]), [0, 0.0])
            sums[0] += usage_index._row_tokens(row)
            sums[1] += usage_index._row_cost(row, prices)
    journal: dict = {}
    for chat, engine, model, tokens_in, tokens_out in events:
        used = {
            'model': model, 'input': tokens_in or 0, 'output': tokens_out or 0,
            'cache_read': 0, 'cache_create': 0,
        }  # fmt: skip
        sums = journal.setdefault((chat, engine), [0, 0.0])
        sums[0] += used['input'] + used['output']
        sums[1] += usage_parsers.estimate_cost(used, prices)
    totals: dict = {}
    for key in {*logs, *journal}:
        tokens, cost = max(logs.get(key, [0, 0.0]), journal.get(key, [0, 0.0]))
        sums = totals.setdefault(key[0], [0, 0.0])
        sums[0] += tokens
        sums[1] += cost
    return totals


def top_chats(start: str, end: str, provider: str | None = None, limit: int = LIMIT) -> list:
    """[{session_id, title, channel, brain_ui, tokens, cost}], most tokens first."""
    chats, threads = _chats()
    if not chats:
        return []
    totals = _totals(start, end, provider if provider != 'all' else None, threads)
    ranked = sorted(
        ((sid, sums) for sid, sums in totals.items() if sid in chats and sums[0] > 0),
        key=lambda item: -item[1][0],
    )[:limit]
    words = _first_words([sid for sid, _ in ranked if not str(chats[sid]['title'] or '').strip()])
    return [
        {
            'session_id': sid,
            'title': str(chats[sid]['title'] or '').strip() or words.get(sid, ''),
            'channel': chats[sid]['channel'] or '',
            'brain_ui': brain_paths.picker_value(chats[sid]['brain']),
            'tokens': sums[0],
            'cost': round(sums[1], 4),
        }
        for sid, sums in ranked
    ]
