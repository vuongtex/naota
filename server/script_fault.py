"""A scheduled script that breaks: say why in plain words, report it once, and close it when it works again.

A script job runs a file the owner placed in Naota/scripts. When it broke, every firing posted the raw
tail of its error output, so a job running each 5 minutes filled the chat with tracebacks that read as
if Naota itself were broken. Now:

- `explain` turns the error output into one sentence, and `compose` leads the message with it, names the
  script as the place of the fault and keeps the technical output apart (the chat folds it away);
- `due_again` decides whether this firing is news: the first failure, another cause, a changed script,
  a run started by hand, or nearly a day since the owner was last told;
- `settle` runs at the first good firing: the bell entry and the failed cards in the chats say it works
  again, and the next failure counts as new.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sys
import time

import inbox
import localefmt

# Just under a day, so a script that runs every morning is mentioned every morning.
REMIND_AGAIN_S = 23 * 3600
DETAILS_MAX = 1500
_SAID_MAX = 200

_EXCEPTION_LINE = re.compile(r'^(?:[\w.]+\.)?([A-Z]\w*(?:Error|Exception|Interrupt|Exit))\b:?\s*(.*)$')
_QUOTED = re.compile(r'''['"]([^'"]{1,120})['"]''')
_NODE_MODULE = re.compile(r'''Cannot find (?:module|package) ['"]([^'"]{1,120})['"]''')
_NO_NETWORK = re.compile(
    r'ConnectionError|ConnectionRefused|ConnectionReset|ConnectTimeout|ReadTimeout|URLError|getaddrinfo'
    r'|Name or service not known|ECONNREFUSED|ECONNRESET|ENOTFOUND|ETIMEDOUT|fetch failed',
    re.I,
)
_REFUSED = re.compile(r'\b(?:401|403)\b.{0,40}(?:Unauthorized|Forbidden|Client Error)', re.I)


def _rows(text) -> list[str]:
    return [row.strip() for row in str(text or '').splitlines() if row.strip()]


def explain(stdout: str, stderr: str, code: int) -> str:
    """One plain sentence, without a full stop, saying why the script stopped."""
    output = str(stderr or '').strip() or str(stdout or '').strip()
    rows = _rows(output)
    if code == -1 and rows:
        return rows[-1].rstrip('.')  # Naota's own sentence: file gone, runner missing, out of time
    if not rows:
        return localefmt.chu(
            f'Script dừng giữa chừng mà không nói lý do (mã {code})',
            f'The script stopped without saying why (code {code})',
        )
    kind, said = '', rows[-1]
    for row in reversed(rows):
        found = _EXCEPTION_LINE.match(row)
        if found:
            kind, said = found.group(1), found.group(2).strip()
            break
    quoted = _QUOTED.search(said)
    named = quoted.group(1) if quoted else ''
    missing = _NODE_MODULE.search(output)
    if missing or kind == 'ModuleNotFoundError':
        library = missing.group(1) if missing else named
        return localefmt.chu(f'Script thiếu thư viện {library}', f'The script needs the library {library}')
    if kind == 'FileNotFoundError' and named:
        return localefmt.chu(f'Script không tìm thấy file {named}', f'The script cannot find the file {named}')
    if kind == 'PermissionError' and named:
        return localefmt.chu(
            f'Script không được phép mở file {named}', f'The script may not open the file {named}'
        )
    if kind in ('SyntaxError', 'IndentationError', 'TabError'):
        return localefmt.chu('Mã trong script viết sai', 'The code of the script is written wrong')
    if _REFUSED.search(output):
        return localefmt.chu(
            'Script bị từ chối đăng nhập', 'The script was refused when signing in'
        )
    if _NO_NETWORK.search(output):
        return localefmt.chu('Script không kết nối được ra mạng', 'The script could not reach the network')
    if kind == 'KeyError' and named:
        return localefmt.chu(f'Script không thấy mục {named} trong dữ liệu', f'The script found no {named} in the data')
    said = (said or kind)[:_SAID_MAX].rstrip('. ')
    return localefmt.chu(f'Script báo lỗi: {said}', f'The script reports: {said}')


def compose(reason: str, script: str, name: str, output: str) -> dict:
    """{message, web, title, summary} of a failed firing. `message` suits a plain text channel; `web`
    adds the raw output in a code block, which the chat card folds."""
    job = name or script
    where = localefmt.chu(
        f'Lỗi nằm ở script {script} của việc "{job}", không phải ở Naota.',
        f'The fault is in the script {script} of the job "{job}", not in Naota.',
    )
    details = str(output or '').strip()[-DETAILS_MAX:].replace('```', "'''")
    web = f'**{reason}.** {where}'
    if details:
        web += f'\n\n```text\n{details}\n```'
    return {'message': f'⚠ {reason}. {where}', 'web': web, 'title': reason, 'summary': where}


def fingerprint(path) -> str:
    """Content hash of the script file, '' when it cannot be read."""
    try:
        with open(path, 'rb') as handle:
            return hashlib.sha256(handle.read()).hexdigest()[:16]
    except OSError:
        return ''


def cause_key(reason: str, code: int) -> str:
    return hashlib.sha256(f'{code}\n{inbox.fault_text(reason, True)}'.encode('utf-8', 'replace')).hexdigest()[:16]


def due_again(previous, cause: str, sha: str, now: float, by_hand: bool = False) -> bool:
    """Whether the owner should be told about this failure. `previous` is the state kept on the job."""
    if by_hand or not isinstance(previous, dict) or not previous.get('told_at'):
        return True
    if previous.get('cause') != cause or previous.get('sha') != sha:
        return True
    return now - float(previous.get('told_at') or 0) >= REMIND_AGAIN_S


def next_state(previous, cause: str, sha: str, now: float, told: bool) -> dict:
    """The state to keep on the job after this failure."""
    old = previous if isinstance(previous, dict) else {}
    state = {
        'cause': cause,
        'sha': sha,
        'since': float(old.get('since') or now),
        'count': int(old.get('count') or 0) + 1,
        'told_at': now if told else float(old.get('told_at') or 0),
    }
    return state


def dedup_prefix(rid: str) -> str:
    return f'rem:{rid}:'


async def settle(rid: str, name: str, since: float, store, runtime) -> None:
    """The script ran well again: its bell entry and its failed chat cards say so. Never raises."""
    title = localefmt.chu(f'Đã chạy lại được: {name}', f'Working again: {name}')
    try:
        if await asyncio.to_thread(inbox.settle_fault, dedup_prefix(rid), title):
            await runtime.publish({'type': 'inbox', 'session_id': '', 'cleared': True})
    except Exception as exc:  # noqa: BLE001
        print(f'[script fault] bell: {type(exc).__name__}: {exc}', file=sys.stderr)
    try:
        for sid in await asyncio.to_thread(store.mark_job_cards_fixed, rid, since - 5):
            await runtime.publish({'type': 'job_fixed', 'session_id': sid, 'job_id': rid})
    except Exception as exc:  # noqa: BLE001
        print(f'[script fault] cards: {type(exc).__name__}: {exc}', file=sys.stderr)


_CARD = re.compile(r'^<!-- NAOTA_VIEC: (\{.*?\}) -->')


def fixed_card(content: str, rid: str) -> str:
    """The message with its failed card marked fixed, '' when it is not a failed card of this job."""
    found = _CARD.match(content or '')
    if not found:
        return ''
    try:
        card = json.loads(found.group(1))
    except ValueError:
        return ''
    if card.get('kind') != 'reminder' or card.get('id') != rid or card.get('status') != 'failed':
        return ''
    card['status'] = 'fixed'
    card['at'] = str(int(time.time()))
    head = f'<!-- NAOTA_VIEC: {json.dumps(card, ensure_ascii=False)} -->'
    return head + content[found.end() :]
