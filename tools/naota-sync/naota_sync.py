#!/usr/bin/env python3
"""Naota Sync: every Claude Code and Codex turn lands in Naota by itself.

Why it exists: the Naota Gate tools only store what an outside AI decides to send, and a coding agent
deep in a task hardly ever decides to. So this one file sits on the machine that runs the agent and
does the sending for it:

- Claude Code calls it as a **Stop hook** after every answer. It reads the session transcript from
  where it stopped last time and sends each new turn: what the owner typed and the agent's final
  answer, leaving out the tool calls in between.
- Codex calls it as its **notify** program after every turn, passing the prompt and the last answer.

Turns are posted to `POST /chat/external`. Naota files them into one conversation per outside session
("From Claude Code: <project>: <first prompt>") through its usual save path (History,
memory/conversations, the learning queue) and runs no model for them.

One-time setup per machine (Python 3.8 or newer, nothing to pip install):

    python3 naota_sync.py install --url https://your-naota.example.com --token jvs_...

Make the token in Naota under Integrations, tab API tokens; scope "chat" is enough. `install` copies
this script into ~/.naota-sync/, stores the URL and token there (mode 600), adds the Stop hook to
~/.claude/settings.json and the notify line to ~/.codex/config.toml. A notify program Codex already had
is not lost: it is called first, then this one. Also: `status`, `uninstall`. Turn it off for one shell
with NAOTA_SYNC_OFF=1, or for some folders with "exclude" in the config file.

A hook that crashes would break the agent, so this one never does: problems go to
~/.naota-sync/sync.log and the exit code is 0. Whatever could not be sent waits for the next run, and
Naota ignores turns it already holds.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from urllib import error as urlerror
from urllib import request as urlrequest

# ---------------------------------------------------------------- where things live

_ENV = os.environ.get
HOME = Path(_ENV('NAOTA_SYNC_HOME') or Path.home().joinpath('.naota-sync'))
CONFIG, STATE, LOG = (HOME / name for name in ('config.json', 'state.json', 'sync.log'))
INSTALLED_SCRIPT = HOME / 'naota_sync.py'
CLAUDE_SETTINGS = Path(
    _ENV('NAOTA_SYNC_CLAUDE_SETTINGS') or Path.home().joinpath('.claude', 'settings.json')
)
CODEX_CONFIG = Path(
    _ENV('NAOTA_SYNC_CODEX_CONFIG')
    or Path(_ENV('CODEX_HOME') or Path.home().joinpath('.codex')).joinpath('config.toml')
)

# ---------------------------------------------------------------- limits

TIMEOUT_S = 5  # seconds per request: the agent waits on us
BACKOFF_S = 60  # after a failure, stay off the network this long so a dead server costs nothing
BATCH = 50  # turns per request, the server's own cap
MAX_TEXT = 8000  # same cut the server applies; cutting early keeps the request small
MAX_PENDING = 300  # Codex turns held while Naota cannot be reached
MAX_LOG_BYTES = 200 * 1000  # sync.log is moved aside to sync.log.1 past this size
STALE_SESSION_S = 30 * 24 * 3600  # Claude sessions not seen for this long are dropped from the state
MARK = 'naota_sync.py'  # substring that marks our own entries in the agents' config files

# A user line starting with one of these is Claude Code talking, not the owner.
_NOT_TYPED = (
    '<local-command-stdout>', '<local-command-stderr>', '<bash-stdout>', '<bash-stderr>',
    '[Request interrupted by user', '[Request cancelled',
)
_SWITCHED_OFF = {'1', 'true', 'yes', 'on'}


# ---------------------------------------------------------------- files

def log(msg: str) -> None:
    """Append one timestamped line to sync.log, rotating it when large. Never raises."""
    line = '%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg.rstrip())
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        if LOG.is_file() and LOG.stat().st_size > MAX_LOG_BYTES:
            os.replace(LOG, LOG.with_name(LOG.name + '.1'))
        with open(LOG, 'a', encoding='utf-8') as out:
            out.write(line)
    except Exception:  # noqa: BLE001 - the log is best effort, the hook must go on
        return


def read_json(path: Path, default):
    """The JSON in `path` when it parses and has the same type as `default`, else `default`."""
    try:
        with open(path, encoding='utf-8') as src:
            found = json.load(src)
    except (OSError, ValueError):
        found = default
    return found if isinstance(found, type(default)) else default


def write_json(path: Path, data, private: bool = False) -> None:
    """Replace `path` atomically; `private` makes it readable by the owner only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_name(path.name + '.tmp')
    text = json.dumps(data, ensure_ascii=False, indent=2)
    with open(staging, 'w', encoding='utf-8') as out:
        out.write(text)
    if private:
        _owner_only(staging)
    os.replace(staging, path)


def _owner_only(path: Path) -> None:
    try:
        path.chmod(0o600)
    except OSError:
        return  # Windows and some network drives refuse; the file is still written


def load_config() -> dict:
    """config.json, with NAOTA_SYNC_URL / NAOTA_SYNC_TOKEN from the environment taking priority."""
    overrides = {key: _ENV(var) for key, var in (('url', 'NAOTA_SYNC_URL'), ('token', 'NAOTA_SYNC_TOKEN'))}
    merged = read_json(CONFIG, {})
    merged.update({key: value for key, value in overrides.items() if value})
    return merged


# ---------------------------------------------------------------- small rules

def clip(text: str) -> str:
    """Trimmed text, cut at MAX_TEXT characters with a note of how much was left out."""
    whole = str(text or '').strip()
    if len(whole) <= MAX_TEXT:
        return whole
    return '%s\n\n[... %d more characters]' % (whole[:MAX_TEXT].rstrip(), len(whole) - MAX_TEXT)


def _canonical(folder: str) -> str:
    return os.path.normcase(os.path.abspath(os.path.expanduser(folder)))


def excluded(cfg: dict, cwd: str) -> bool:
    """True when syncing is off for this shell (NAOTA_SYNC_OFF) or `cwd` sits in an excluded folder."""
    if (_ENV('NAOTA_SYNC_OFF') or '').strip().lower() in _SWITCHED_OFF:
        return True
    here = os.path.normcase(os.path.abspath(cwd or '.'))
    for listed in cfg.get('exclude') or []:
        root = _canonical(str(listed))
        if here == root or here.startswith(root.rstrip(os.sep) + os.sep):
            return True
    return False


def project_name(cwd: str) -> str:
    """The last folder name of `cwd`, used as the project label in Naota."""
    return os.path.basename(os.path.normpath(cwd or '')) or ''


# ---------------------------------------------------------------- the Naota side

class SendError(Exception):
    """Naota could not be reached, or it refused what was sent."""


def _describe_http_error(err: urlerror.HTTPError) -> str:
    detail = ''
    try:
        reply = json.loads(err.read().decode('utf-8') or '{}')
        detail = str(reply.get('error') or '')
    except Exception:  # noqa: BLE001 - an unreadable error body just means no detail
        pass
    head = 'HTTP %s' % err.code
    if err.code == 401:
        head += ' (check the API token)'
    return head + ': ' + detail if detail else head


def post(cfg: dict, body: dict) -> dict:
    """POST `body` to <url>/chat/external and return the JSON reply. Any failure is a SendError."""
    base = str(cfg.get('url') or '').rstrip('/')
    if not base:
        raise SendError('no Naota URL configured (run: naota_sync.py install --url ... --token ...)')
    req = urlrequest.Request(base + '/chat/external', data=json.dumps(body).encode('utf-8'), method='POST')
    req.add_header('Content-Type', 'application/json')
    req.add_header('User-Agent', 'naota-sync/1')
    token = cfg.get('token')
    if token:
        req.add_header('Authorization', 'Bearer %s' % token)
    try:
        with urlrequest.urlopen(req, timeout=TIMEOUT_S) as resp:
            raw = resp.read().decode('utf-8')
        return json.loads(raw or '{}')
    except urlerror.HTTPError as err:
        raise SendError(_describe_http_error(err))
    except (urlerror.URLError, OSError, ValueError) as err:
        raise SendError('cannot reach %s: %s' % (base, err))


def _backing_off(state: dict) -> bool:
    last = float(state.get('last_fail') or 0)
    return time.time() - last < BACKOFF_S


def push_turns(cfg: dict, state: dict, source: str, session: str, project: str, turns: list) -> bool:
    """Send `turns` in batches. True once Naota holds all of them; False (and logged) otherwise.
    A recent failure recorded in `state` makes this skip the network until BACKOFF_S has passed."""
    if not turns:
        return True
    if _backing_off(state):
        return False
    batches = (turns[at:at + BATCH] for at in range(0, len(turns), BATCH))
    try:
        for batch in batches:
            answer = post(cfg, dict(source=source, session=session, project=project, turns=batch))
            if not answer.get('ok'):
                raise SendError(str(answer.get('error') or 'Naota refused the turns'))
    except SendError as err:
        state['last_fail'] = time.time()
        log('%s %s: %s' % (source, session[:12], err))
        return False
    state.pop('last_fail', None)
    return True


# ---------------------------------------------------------------- reading a Claude Code transcript

_COMMAND_NAME = re.compile(r'<command-name>(.*?)</command-name>', re.S)
_COMMAND_ARGS = re.compile(r'<command-args>(.*?)</command-args>', re.S)


def _content_blocks(message) -> list:
    """The content of a transcript message as a list of block dicts; plain text becomes one block."""
    content = (message or {}).get('content')
    if isinstance(content, str):
        return [{'type': 'text', 'text': content}]
    return [block for block in (content or []) if isinstance(block, dict)]


def _as_typed(text: str) -> str:
    """Claude Code wraps a slash command in tags; give it back the way the owner typed it."""
    name = _COMMAND_NAME.search(text)
    if name is None:
        return text
    args = _COMMAND_ARGS.search(text)
    typed = name.group(1).strip()
    if args is not None:
        typed += ' ' + args.group(1).strip()
    return typed.strip() or text


def _owner_prompt(entry: dict):
    """What the owner typed on this line, or None when the line is something else (a tool result,
    meta text, a summary, local command output, an interrupt notice)."""
    if entry.get('type') != 'user' or entry.get('toolUseResult') is not None:
        return None
    if entry.get('isSidechain') or entry.get('isMeta') or entry.get('isCompactSummary'):
        return None
    blocks = _content_blocks(entry.get('message'))
    if any(block.get('type') == 'tool_result' for block in blocks):
        return None
    words = '\n'.join(str(b.get('text') or '') for b in blocks if b.get('type') == 'text').strip()
    pictures = sum(1 for block in blocks if block.get('type') == 'image')
    if not words and not pictures:
        return None
    if words.startswith(_NOT_TYPED):
        return None
    words = _as_typed(words)
    if pictures:
        note = '[%d image(s) attached]' % pictures
        words = words + '\n\n' + note if words else note
    return words


class _OpenTurn:
    """One prompt and the agent's writing after it.

    The answer kept is what the agent wrote after its last tool call. When the turn ends right on a
    tool call there is no such text, so the last thing it wrote at all stands in."""

    def __init__(self, turn_id, prompt: str):
        self.turn_id = str(turn_id or '')
        self.prompt = prompt
        self.after_last_tool: list = []
        self.last_text = ''

    def tool_called(self) -> None:
        self.after_last_tool = []

    def wrote(self, text: str) -> None:
        self.last_text = text
        self.after_last_tool.append(text)

    def finished(self):
        parts = self.after_last_tool
        answer = clip('\n\n'.join(parts) if parts else self.last_text)
        if not (self.prompt or answer):
            return None
        return {'id': self.turn_id, 'user': self.prompt, 'assistant': answer}


def _entries(lines: list):
    """Transcript lines as dicts, skipping unreadable ones and sub-agent (sidechain) lines."""
    for raw in lines:
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        if isinstance(entry, dict) and not entry.get('isSidechain'):
            yield entry


def parse_claude(lines: list) -> list:
    """[{"id", "user", "assistant"}] from raw transcript lines, sidechains (sub-agents) left out."""
    finished: list = []
    current = None

    def close(turn):
        result = turn.finished() if turn is not None else None
        if result is not None:
            finished.append(result)

    for entry in _entries(lines):
        prompt = _owner_prompt(entry)
        kind = entry.get('type')
        if prompt is not None:
            close(current)
            current = _OpenTurn(entry.get('uuid'), clip(prompt))
        elif kind == 'assistant':
            if current is None:
                # Agent output with no prompt since the last saved turn: a hook or a background job woke it.
                current = _OpenTurn(entry.get('uuid'), '(continued)')
            for block in _content_blocks(entry.get('message')):
                if block.get('type') == 'tool_use':
                    current.tool_called()
                elif block.get('type') == 'text' and str(block.get('text') or '').strip():
                    current.wrote(str(block['text']).strip())
        elif kind == 'user' and current is not None:
            current.tool_called()  # a tool result: whatever came before it was not the final answer
    close(current)
    return [turn for turn in finished if turn['id']]


def _read_new_lines(path: Path, offset: int):
    """(bytes of complete lines after `offset`, the offset used). A file now shorter than `offset`
    was rewritten, so reading starts again from 0 (Naota drops what it already has)."""
    start = offset if offset <= path.stat().st_size else 0
    with open(path, 'rb') as src:
        src.seek(start)
        tail = src.read()
    end = tail.rfind(b'\n') + 1  # 0 when there is no complete line yet
    return tail[:end], start


def _hook_input() -> dict:
    """The JSON object Claude Code passes on stdin; {} when it is missing or not an object."""
    try:
        payload = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _hold_back_unanswered(chunk: bytes, start: int, turns: list):
    """(turns to send, offset to resume from). The newest prompt may have no answer on disk yet: the
    transcript can trail the hook, or the owner pressed Esc. That turn waits for the next run, which
    will see its answer or the next prompt."""
    resume = start + len(chunk)
    if not turns or turns[-1]['assistant']:
        return turns, resume
    where = chunk.rfind(turns[-1]['id'].encode('utf-8'))
    if where < 0:
        return turns, resume
    return turns[:-1], start + chunk.rfind(b'\n', 0, where) + 1


def run_claude(cfg: dict) -> None:
    """The Stop hook: send the turns added to this session's transcript since the last run."""
    hook = _hook_input()
    session = str(hook.get('session_id') or '')
    transcript = Path(str(hook.get('transcript_path') or ''))
    cwd = str(hook.get('cwd') or os.getcwd())
    if not session or not transcript.is_file() or excluded(cfg, cwd):
        return
    state = read_json(STATE, {})
    sessions = state.setdefault('claude', {})
    mine = sessions.get(session) or {}
    chunk, start = _read_new_lines(transcript, int(mine.get('offset') or 0))
    if not chunk:
        return
    turns = parse_claude(chunk.decode('utf-8', 'replace').splitlines())
    turns, resume = _hold_back_unanswered(chunk, start, turns)
    if push_turns(cfg, state, 'claude-code', session, project_name(cwd), turns):
        mine['offset'] = resume
    now = time.time()
    mine['seen_at'] = now
    sessions[session] = mine
    for sid, record in list(sessions.items()):
        if now - float((record or {}).get('seen_at') or 0) > STALE_SESSION_S:
            del sessions[sid]
    write_json(STATE, state)


# ---------------------------------------------------------------- Codex notify

def _pick(event: dict, keys: tuple, default=''):
    """The first truthy value among `keys`: Codex has spelt its fields with dashes and underscores."""
    return next((event[key] for key in keys if event.get(key)), default)


def _codex_item(cfg: dict, event):
    """The pending entry for one finished Codex turn, or None when there is nothing to keep."""
    if not isinstance(event, dict) or event.get('type') != 'agent-turn-complete':
        return None
    cwd = str(event.get('cwd') or os.getcwd())
    if excluded(cfg, cwd):
        return None
    asked = _pick(event, ('input-messages', 'input_messages'), default=[])
    asked = [asked] if isinstance(asked, str) else asked
    prompt = clip('\n\n'.join(str(text) for text in asked if text))
    answer = clip(_pick(event, ('last-assistant-message', 'last_assistant_message')))
    if not prompt and not answer:
        return None
    turn_id = _pick(event, ('turn-id', 'turn_id')) or 't%.6f' % time.time()
    return {
        'session': str(_pick(event, ('thread-id', 'thread_id', 'session-id')) or 'codex'),
        'project': project_name(cwd),
        'turn': {'id': str(turn_id), 'user': prompt, 'assistant': answer},
    }


def _run_chain(chain: list, payload: str) -> None:
    """Start the notify program the owner had before us, with the same argument. Fire and forget."""
    try:
        import subprocess

        quiet = subprocess.DEVNULL
        subprocess.Popen([*chain, payload], stdin=quiet, stdout=quiet, stderr=quiet)
    except Exception as err:  # noqa: BLE001 - their program failing must not stop ours
        log('codex chain %s: %s' % (chain[:1], err))


def _decode_event(payload: str):
    if not payload:
        return {}
    try:
        return json.loads(payload)
    except ValueError:
        return {}


def run_codex(cfg: dict, argv: list) -> None:
    """Codex notify: queue this turn with any still waiting, then send them session by session."""
    payload = argv[-1] if argv else ''
    event = _decode_event(payload)
    chain = cfg.get('codex_chain') or []
    if chain and payload:
        _run_chain(chain, payload)
    state = read_json(STATE, {})
    waiting = list(state.get('codex_pending') or [])
    item = _codex_item(cfg, event)
    if item:
        waiting.append(item)
    waiting = waiting[-MAX_PENDING:]
    by_session: dict = {}
    for entry in waiting:
        where = (entry.get('session') or 'codex', entry.get('project') or '')
        by_session.setdefault(where, []).append(entry)
    left = []
    for (session, project), entries in by_session.items():
        sent = push_turns(cfg, state, 'codex', session, project, [entry['turn'] for entry in entries])
        if not sent:
            left += entries
    state['codex_pending'] = left
    write_json(STATE, state)


# ---------------------------------------------------------------- install / uninstall

_NEEDS_QUOTES = re.compile(r'[\s"\'$`\\]')


def _python() -> str:
    return sys.executable or 'python3'


def _quote(s: str) -> str:
    """`s` ready for a shell command line: always quoted on Windows, elsewhere only when needed."""
    if os.name != 'nt' and not _NEEDS_QUOTES.search(s):
        return s
    return '"%s"' % s.replace('"', '\\"')


def claude_command() -> str:
    return ' '.join((_quote(_python()), _quote(INSTALLED_SCRIPT.as_posix()), 'claude'))


def _is_ours(hook) -> bool:
    return MARK in str((hook or {}).get('command') or '')


def _without_ours(groups: list) -> list:
    """Stop hook groups with our own commands taken out; groups left empty disappear."""
    remaining = []
    for group in groups:
        if isinstance(group, dict):
            group['hooks'] = [hook for hook in group.get('hooks') or [] if not _is_ours(hook)]
            if group['hooks']:
                remaining.append(group)
    return remaining


def _backup(path: Path) -> None:
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + '.bak'))


def _claude_settings():
    """settings.json as a dict ({} when absent or blank), or None when it is not a JSON object."""
    if not CLAUDE_SETTINGS.exists():
        return {}
    text = CLAUDE_SETTINGS.read_text(encoding='utf-8')
    if not text.strip():
        return {}
    try:
        found = json.loads(text)
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def install_claude() -> str:
    settings = _claude_settings()
    if settings is None:
        return 'Claude Code: skipped, %s is not valid JSON. Fix it and run install again.' % CLAUDE_SETTINGS
    hooks = settings.setdefault('hooks', {})
    ours = {'hooks': [{'type': 'command', 'command': claude_command(), 'timeout': 30}]}
    hooks['Stop'] = _without_ours(hooks.get('Stop') or []) + [ours]
    _backup(CLAUDE_SETTINGS)
    write_json(CLAUDE_SETTINGS, settings)
    return 'Claude Code: Stop hook added to %s' % CLAUDE_SETTINGS


_TABLE_START = re.compile(r'^\s*\[')
_NOTIFY_KEY = re.compile(r'^\s*notify\s*=')


def _bracket_depth(text: str) -> int:
    return text.count('[') - text.count(']')


def _take_notify(text: str):
    """Split config.toml into (its lines minus the top-level `notify = ...`, that value's text or "").
    Only keys above the first [table] are top level. An array value may span lines; it ends where its
    brackets balance."""
    kept: list = []
    value = ''
    pending = text.splitlines()
    in_tables = False
    index = 0
    while index < len(pending):
        line = pending[index]
        index += 1
        in_tables = in_tables or bool(_TABLE_START.match(line))
        if in_tables or not _NOTIFY_KEY.match(line):
            kept.append(line)
            continue
        collected = [line.split('=', 1)[1]]
        depth = _bracket_depth(collected[0])
        while depth > 0 and index < len(pending):
            collected.append(pending[index])
            depth += _bracket_depth(pending[index])
            index += 1
        value = '\n'.join(collected).strip()
    return kept, value


_QUOTED_ITEM = re.compile(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'')


def _parse_array(value: str) -> list:
    """A TOML array of strings as a list. Uses tomllib when present (3.11+); older Pythons get a small
    reader for "double" and 'single' quoted items, the form Codex configs use."""
    if not value:
        return []
    try:
        import tomllib

        return list(tomllib.loads('v = ' + value)['v'])
    except Exception:  # noqa: BLE001 - no tomllib, or a value it rejects: read the strings by hand
        pass
    items = []
    for double, single in _QUOTED_ITEM.findall(value):
        # A double-quoted item may hold escapes, which JSON string rules decode the same way.
        items.append(single if single and not double else json.loads('"%s"' % double))
    return items


def _notify_line(argv: list) -> str:
    return 'notify = [%s]' % ', '.join(json.dumps(arg) for arg in argv)


def _write_toml(lines: list) -> None:
    CODEX_CONFIG.write_text('\n'.join(lines).rstrip('\n') + '\n', encoding='utf-8')


def install_codex(cfg: dict) -> str:
    existing = CODEX_CONFIG.read_text(encoding='utf-8') if CODEX_CONFIG.exists() else ''
    others, old_value = _take_notify(existing)
    before = [str(arg) for arg in _parse_array(old_value)]
    if before and all(MARK not in arg for arg in before):
        cfg['codex_chain'] = before  # their program keeps running, called just before ours
    _backup(CODEX_CONFIG)
    CODEX_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    ours = _notify_line([_python(), INSTALLED_SCRIPT.as_posix(), 'codex']) + '  # Naota Sync'
    _write_toml([ours, *others])
    chain = cfg.get('codex_chain') or []
    still = ' (your previous notify program still runs: %s)' % chain[0] if chain else ''
    return 'Codex: notify set in %s%s' % (CODEX_CONFIG, still)


def _uninstall_claude() -> str:
    if not CLAUDE_SETTINGS.exists():
        return ''
    settings = read_json(CLAUDE_SETTINGS, {})
    stop = (settings.get('hooks') or {}).get('Stop') or []
    if not any(MARK in json.dumps(group) for group in stop):
        return ''
    remaining = _without_ours(stop)
    if remaining:
        settings['hooks']['Stop'] = remaining
    else:
        del settings['hooks']['Stop']
    write_json(CLAUDE_SETTINGS, settings)
    return 'Claude Code: Stop hook removed from %s' % CLAUDE_SETTINGS


def _uninstall_codex(cfg: dict) -> str:
    if not CODEX_CONFIG.exists():
        return ''
    others, value = _take_notify(CODEX_CONFIG.read_text(encoding='utf-8'))
    if MARK not in value:
        return ''
    chain = cfg.get('codex_chain') or []
    restored = [_notify_line(chain)] if chain else []
    _write_toml(restored + others)
    return 'Codex: notify removed from %s%s' % (CODEX_CONFIG, ' (previous program restored)' if chain else '')


def uninstall(cfg: dict) -> list:
    """Take our hook and notify line back out; returns one line per agent that changed."""
    removed = [msg for msg in (_uninstall_claude(), _uninstall_codex(cfg)) if msg]
    return removed or ['Nothing to remove.']


# ---------------------------------------------------------------- command line

def _arg(argv: list, name: str) -> str:
    """Value of `--name value` or `--name=value`, "" when absent."""
    prefix = name + '='
    for at, item in enumerate(argv):
        if item.startswith(prefix):
            return item[len(prefix):]
        if item == name and at + 1 < len(argv):
            return argv[at + 1]
    return ''


def _connection_ok(cfg: dict):
    """None when Naota answers the check request, else the SendError explaining why not."""
    try:
        post(cfg, {'check': True})
    except SendError as err:
        return err
    return None


def cmd_install(argv: list) -> int:
    cfg = read_json(CONFIG, {})
    url = (_arg(argv, '--url') or cfg.get('url') or '').rstrip('/')
    if not url:
        print('Usage: naota_sync.py install --url https://your-naota --token jvs_... [--claude] [--codex]')
        return 2
    cfg.update(url=url, token=_arg(argv, '--token') or cfg.get('token') or '')
    cfg.setdefault('exclude', [])
    problem = None if '--no-check' in argv else _connection_ok(cfg)
    if problem is not None:
        print('Naota did not accept the connection: %s\nNothing was installed. Fix the URL or token, '
              'or pass --no-check to install anyway.' % problem)
        return 1
    HOME.mkdir(parents=True, exist_ok=True)
    this_file = Path(__file__).resolve()
    if this_file != INSTALLED_SCRIPT.resolve():
        shutil.copy2(this_file, INSTALLED_SCRIPT)
    # --claude or --codex alone limits the install to that agent; neither, or both, means both.
    want_claude = '--claude' in argv or '--codex' not in argv
    want_codex = '--codex' in argv or '--claude' not in argv
    report = ['Connected to %s. Script and settings saved in %s' % (url, HOME)]
    installed = []
    if want_claude:
        installed.append(install_claude())
    if want_codex:
        installed.append(install_codex(cfg))
    report.extend(installed)
    write_json(CONFIG, cfg, private=True)
    report.append(
        'Done. From the next answer on, each Claude Code / Codex turn appears in Naota History as '
        "'From Claude Code: ...' or 'From Codex: ...'. Open sessions pick the hook up after a restart."
    )
    print('\n'.join(report))
    return 0


def cmd_status() -> int:
    cfg = load_config()
    hooks = read_json(CLAUDE_SETTINGS, {}).get('hooks') or {}
    codex_text = CODEX_CONFIG.read_text(encoding='utf-8') if CODEX_CONFIG.exists() else ''
    waiting = read_json(STATE, {}).get('codex_pending') or []
    flag = {True: 'installed', False: 'not installed'}
    print('Config: %s (%s)' % (CONFIG, 'found' if CONFIG.exists() else 'missing'))
    print('Naota:  %s  token: %s' % (cfg.get('url') or '(not set)', 'set' if cfg.get('token') else 'not set'))
    print('Claude Code hook: ' + flag[MARK in json.dumps(hooks)])
    print('Codex notify:     ' + flag[MARK in _take_notify(codex_text)[1]])
    print('Codex turns waiting to send: %d' % len(waiting))
    problem = _connection_ok(cfg)
    print('Connection: OK' if problem is None else 'Connection: FAILED, %s' % problem)
    return 0 if problem is None else 1


def _run_hook(kind: str, argv: list) -> int:
    """Claude/Codex entry point: whatever happens, log it and exit 0 so the agent carries on."""
    try:
        cfg = load_config()
        if kind == 'claude':
            run_claude(cfg)
        else:
            run_codex(cfg, argv)
    except Exception as err:  # noqa: BLE001 - a crashing hook would break the agent
        log('%s: %s: %s' % (kind, type(err).__name__, err))
    return 0


_HELP_WORDS = ('', '-h', '--help', 'help')


def main(argv: list) -> int:
    command, rest = (argv[0], argv[1:]) if argv else ('', [])
    if command in ('claude', 'codex'):
        return _run_hook(command, rest)
    if command == 'install':
        return cmd_install(rest)
    if command == 'status':
        return cmd_status()
    if command == 'uninstall':
        print('\n'.join(uninstall(read_json(CONFIG, {}))))
        return 0
    print(__doc__)
    return 0 if command in _HELP_WORDS else 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
