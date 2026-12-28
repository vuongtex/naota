"""Text-only turns on Grok Build (`GrokCLI.text_only`): no tool of any kind runs.

For every turn whose prompt holds words the owner did not write: a customer bot's answer, the group
reply judge, a title or summary of such a chat. The model may only answer in text. The layers, each
standing without the others:

1. Every tool class is denied by a CLI rule (`DENIED`). xAI documents that a deny rule wins over
   every permission mode and every allow rule, and that file reads and searches run unasked unless
   a deny rule names them, so blocking only writes and the shell is not enough. Rules are bare
   names on purpose: they match every call, while `Read(*)` is a path pattern.
2. No blanket approval: `dontAsk` when this build knows it, else no permission mode at all.
3. The built-in tools are also taken out of the model's sight when the build has the flags.
4. An empty working folder, made for the turn and removed after it, and Naota's own GROK_HOME, so
   the owner's rules, skills, plugins, hooks and MCP servers are not loaded. The sign-in stays the
   one file the CLI refreshes (GROK_AUTH_PATH), never a copy: a second copy would sign the owner
   out at the next refresh.
5. A tripwire: any tool event ends the process, and nothing of that try reaches the reader. The
   question is asked once more with a stricter line; a second trip ends in a notice for the owner.

A build with no `--deny` flag cannot give layer 1, so the turn stops with a request to update Grok. So
does one that refuses these rules. If it refuses only the catch-all '*', which xAI's page does not
spell out, the turn runs with every named class denied.
The flags, names and variables follow xAI's published docs and source (September 2026); they have
not been measured on a signed-in CLI.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import hashlib
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import AsyncIterator

import config as cfgmod
import localefmt

DENIED = ('*', 'Bash', 'Read', 'Edit', 'Write', 'Grep', 'WebFetch', 'WebSearch', 'MCPTool')
_HIDDEN_TOOLS = (
    'run_terminal_cmd,read_file,grep,list_dir,search_replace,web_search,web_fetch,Agent'
)
# Switches of the CLI for what it would otherwise pick up from the owner's home folder.
_SWITCHED_OFF = {
    **{
        f'GROK_{vendor}_{part}_ENABLED': 'false'
        for vendor in ('CLAUDE', 'CURSOR')
        for part in ('AGENTS', 'HOOKS', 'MCPS', 'RULES', 'SKILLS')
    },
    'GROK_MEMORY': '0',
    'GROK_SUBAGENTS': '0',
}
_SESSIONS_KEPT_S = 24 * 3600.0
# A CLI that refuses a deny rule names the flag, the rule or the '*' in its error. Naota's own "no
# answer" message lists the flags it passed at the end; that part says nothing about a refusal.
_RULE_REFUSED = re.compile(r"""--deny\b|permission rule|['"`]\*['"`]""", re.I)
_FLAGS_LISTED = re.compile(r'Cờ đã truyền|Flags passed')
_RULE = (
    '\n\n# === TOOLS IN THIS CHAT ===\n{again}You have no tools here. Do not try to read files, '
    'search, open the web or run commands: reaching for a tool ends the turn without an answer. '
    'Answer from the text you were given.'
)
_AGAIN = 'Your previous attempt reached for a tool, so it was stopped and nobody got an answer. '


def can_lock() -> bool:
    """Whether this build has deny rules, without which a text-only turn never starts."""
    import grok_cli

    return grok_cli.co_co('--deny')


def permission_flags(catch_all: bool = True) -> list:
    """The CLI flags of layers 1 to 3."""
    import grok_cli

    has = grok_cli.co_co
    flags: list = []
    if has('--permission-mode') and has('dontAsk'):
        flags += ['--permission-mode', 'dontAsk']
    for rule in DENIED if catch_all else DENIED[1:]:
        flags += ['--deny', rule]
    if has('--disallowed-tools'):
        flags += ['--disallowed-tools', _HIDDEN_TOOLS]
    if has('--disable-web-search'):
        flags.append('--disable-web-search')
    if has('--no-subagents'):
        flags.append('--no-subagents')
    return flags


def native_step(event) -> str:
    """The name of the tool an event is about, '' for any other event."""
    if not isinstance(event, dict):
        return ''
    kind = str(event.get('type') or '').lower()
    if not any(word in kind for word in ('tool', 'permission', 'web_search')):
        return ''
    for key in ('toolName', 'name', 'tool_name', 'tool', 'title'):
        if event.get(key):
            return str(event[key])[:60]
    return kind[:60]


def _sign_in_file(account_home) -> Path:
    import grok_cli

    override = '' if account_home else (os.environ.get('GROK_AUTH_PATH') or '').strip()
    return Path(override) if override else grok_cli._config_dir(account_home) / 'auth.json'


def _own_home(sign_in: Path) -> Path:
    """Naota's GROK_HOME for these turns, one per sign-in, with old transcripts swept out."""
    name = hashlib.sha1(str(sign_in).encode('utf-8')).hexdigest()[:12]
    home = Path(cfgmod.STATE_DIR) / 'grok_text_home' / name
    home.mkdir(parents=True, exist_ok=True)
    limit = time.time() - _SESSIONS_KEPT_S
    with contextlib.suppress(OSError):
        for entry in (home / 'sessions').iterdir():
            if entry.is_dir() and entry.stat().st_mtime < limit:
                shutil.rmtree(entry, ignore_errors=True)
    return home


def _environments(cli) -> list:
    """The environments to try, best first. An old build that ignores GROK_AUTH_PATH looks signed
    out in Naota's own home, so the account's home follows; every other layer holds there too."""
    account_home = getattr(cli, 'grok_home', None)
    in_place = dict(_SWITCHED_OFF)
    sign_in = _sign_in_file(account_home)
    if not sign_in.is_file():
        return [in_place]
    try:
        own = {'GROK_HOME': str(_own_home(sign_in)), 'GROK_AUTH_PATH': str(sign_in.absolute())}
    except OSError as exc:
        print(f'[grok text only] own home: {type(exc).__name__}: {exc}', file=sys.stderr)
        return [in_place]
    return [{**in_place, **own}, in_place]


def _signed_out(events) -> bool:
    import grok_cli

    errors = [str(event.get('content') or '') for event in events if event.get('type') == 'error']
    return any(
        text == grok_cli.signed_out_text() or grok_cli._looks_signed_out(text) for text in errors
    )


def _rules_refused(events) -> bool:
    """Whether the CLI ended without an answer because it would not take a deny rule."""
    if any(event.get('type') in ('text', 'delta', 'final') for event in events):
        return False
    return any(
        event.get('type') == 'error'
        and _RULE_REFUSED.search(_FLAGS_LISTED.split(str(event.get('content') or ''))[0])
        for event in events
    )


def _cannot_lock_text() -> str:
    return localefmt.chu(
        'Bản Grok CLI trên máy chưa có cờ chặn công cụ (`--deny`), thứ Naota cần để trả lời khách '
        'mà không chạm vào file hay lệnh của máy. Cập nhật Grok (cài lại bằng lệnh trên trang '
        'Models) rồi nhắn lại.',
        'This Grok CLI has no flag to block tools (`--deny`), which Naota needs to answer '
        "customers without touching this machine's files or commands. Update Grok (reinstall with "
        'the command on the Models page), then send the message again.',
    )


def is_outdated_notice(text) -> bool:
    """True for the answer of `_cannot_lock_text`, in either language."""
    plain = str(text or '').lstrip('⚠ ').strip()
    return plain.startswith(('Bản Grok CLI trên máy chưa có cờ', 'This Grok CLI has no flag to block'))


def tell_owner_outdated() -> None:
    """One inbox notice a day: customers are served by another model, or by nobody, until Grok is
    updated. Never raises."""
    try:
        import inbox

        inbox.add(
            localefmt.chu(
                'Grok Build trên máy này đã cũ nên bot không dùng nó để trả lời khách được. Còn '
                'model khác đã kết nối thì bot tự chuyển sang; không có thì khách chưa nhận được '
                'câu trả lời. Vào trang Chọn Models, thẻ Grok, chạy lại lệnh cài để cập nhật.',
                'Grok Build on this machine is too old for bots to answer customers with. If '
                'another model is connected, bots move to it by themselves; if not, customers get '
                'no answer. Open the Models page, Grok card, and run the install command again to '
                'update it.',
            ),
            dedup=f'grok-outdated:{time.strftime("%Y-%m-%d")}',
            kind='system',
            fault='grok-outdated',
        )
    except Exception as exc:  # noqa: BLE001 - a lost notice never fails the turn
        print(f'[grok text only] owner notice: {type(exc).__name__}: {exc}', file=sys.stderr)


def _tripped_text(step: str) -> str:
    return localefmt.chu(
        f'Grok CLI dừng lượt này hai lần vì model cố dùng công cụ riêng của CLI ({step}), thứ '
        'không được dùng khi trả lời khách. Khách chưa nhận câu trả lời nào. Ghi rõ trong vai trò '
        'của Agent là chỉ trả lời từ tài liệu, rồi nhắn thử lại.',
        f"Grok CLI stopped this turn twice because the model reached for the CLI's own tools "
        f'({step}), which are not allowed when answering customers. The customer got no answer. '
        "Say in the Agent's role to answer only from its documents, then try again.",
    )


async def _one_try(cli, prompt: str, environment: dict, again: bool, catch_all: bool) -> tuple:
    """(events, tripped step) of one run in its own empty folder."""
    turn = copy.copy(cli)
    turn.text_only, turn.locked = False, True
    turn.session_id, turn.extra_args, turn.tripped = None, [], ''
    turn.environment = environment
    turn.deny_all = catch_all
    turn.instructions = str(cli.instructions or '') + _RULE.format(again=_AGAIN if again else '')
    # The system temp folder, not Naota's state folder: that one may sit inside a git clone whose
    # project files the CLI would read as rules.
    turn.cwd = tempfile.mkdtemp(prefix='naota-grok-text-')
    try:
        events = [event async for event in turn.query(prompt)]
    finally:
        await asyncio.to_thread(shutil.rmtree, turn.cwd, True)
    return events, turn.tripped


async def run(cli, prompt: str) -> AsyncIterator[dict]:
    """One text-only turn. Events are held until the try is known to be clean."""
    if not await asyncio.to_thread(can_lock):
        yield {'type': 'error', 'content': _cannot_lock_text()}
        return
    environments = await asyncio.to_thread(_environments, cli)
    step = ''
    catch_all = True
    for again in (False, True):
        while True:
            events, step = await _one_try(cli, prompt, environments[0], again, catch_all)
            if not step and _rules_refused(events):
                if not catch_all:
                    yield {'type': 'error', 'content': _cannot_lock_text()}
                    return
                catch_all = False
                continue
            if step or len(environments) == 1 or not _signed_out(events):
                break
            environments.pop(0)
        if not step:
            for event in events:
                yield event
            return
        print(f'[grok text only] {cli.tag}: tool {step!r}, turn stopped', file=sys.stderr)
    yield {'type': 'error', 'content': _tripped_text(step)}
