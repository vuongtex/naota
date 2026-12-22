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
import urllib.error
import urllib.request
from pathlib import Path

# ---------------------------------------------------------------- where things live

HOME = Path(os.environ.get('NAOTA_SYNC_HOME') or (Path.home() / '.naota-sync'))
CONFIG = HOME / 'config.json'
STATE = HOME / 'state.json'
LOG = HOME / 'sync.log'
INSTALLED_SCRIPT = HOME / 'naota_sync.py'
CLAUDE_SETTINGS = Path(
    os.environ.get('NAOTA_SYNC_CLAUDE_SETTINGS') or (Path.home() / '.claude' / 'settings.json')
)
_CODEX_HOME = Path(os.environ.get('CODEX_HOME') or (Path.home() / '.codex'))
CODEX_CONFIG = Path(os.environ.get('NAOTA_SYNC_CODEX_CONFIG') or (_CODEX_HOME / 'config.toml'))

# ---------------------------------------------------------------- limits

TIMEOUT_S = 5  # seconds per request: the agent waits on us
BACKOFF_S = 60  # after a failure, stay off the network this long so a dead server costs nothing
BATCH = 50  # turns per request, the server's own cap
MAX_TEXT = 8000  # same cut the server applies; cutting early keeps the request small
MAX_PENDING = 300  # Codex turns held while Naota cannot be reached
MAX_LOG_BYTES = 200_000
STALE_SESSION_S = 30 * 86400  # Claude sessions not seen for this long are dropped from the state
MARK = 'naota_sync.py'  # substring that marks our own entries in the agents' config files

_INTERRUPTED = ('[Request interrupted by user', '[Request cancelled')
_LOCAL_CMD = ('<local-command-stdout>', '<local-command-stderr>', '<bash-stdout>', '<bash-stderr>')
_OFF_VALUES = ('1', 'true', 'yes', 'on')


# ---------------------------------------------------------------- files

def log(msg: str) -> None:
    """Append one timestamped line to sync.log, rotating it when large. Never raises."""
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > MAX_LOG_BYTES:
            LOG.replace(LOG.with_suffix('.log.1'))
        stamp = time.strftime('%Y-%m-%d %H:%M:%S ')
        with LOG.open('a', encoding='utf-8') as fh:
            fh.write(stamp + msg.rstrip() + '\n')
    except Exception:  # noqa: BLE001 - the log is best effort, the hook must go on
        pass


def read_json(path: Path, default):
    """The JSON in `path` when it parses and has the same type as `default`, else `default`."""
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def write_json(path: Path, data, private: bool = False) -> None:
    """Replace `path` atomically; `private` makes it readable by the owner only."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    if private:
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
    tmp.replace(path)


def load_config() -> dict:
    """config.json, with NAOTA_SYNC_URL / NAOTA_SYNC_TOKEN from the environment taking priority."""
    cfg = read_json(CONFIG, {})
    for key, env in (('url', 'NAOTA_SYNC_URL'), ('token', 'NAOTA_SYNC_TOKEN')):
        if os.environ.get(env):
            cfg[key] = os.environ[env]
    return cfg


# ---------------------------------------------------------------- small rules

def clip(text: str) -> str:
    text = str(text or '').strip()
    extra = len(text) - MAX_TEXT
    if extra <= 0:
        return text
    return text[:MAX_TEXT].rstrip() + f'\n\n[... {extra} more characters]'


def _inside(folder: str, root: str) -> bool:
    return folder == root or folder.startswith(root.rstrip(os.sep) + os.sep)


def excluded(cfg: dict, cwd: str) -> bool:
    """True when syncing is off for this shell (NAOTA_SYNC_OFF) or `cwd` sits in an excluded folder."""
    if os.environ.get('NAOTA_SYNC_OFF', '').strip().lower() in _OFF_VALUES:
        return True
    here = os.path.normcase(os.path.abspath(cwd or '.'))
    roots = (os.path.normcase(os.path.abspath(os.path.expanduser(str(x)))) for x in cfg.get('exclude') or [])
    return any(_inside(here, root) for root in roots)


def project_name(cwd: str) -> str:
    return os.path.basename(os.path.normpath(cwd or '')) or ''


# ---------------------------------------------------------------- the Naota side

class SendError(Exception):
    pass


def _http_error_text(err: urllib.error.HTTPError) -> str:
    try:
        detail = json.loads(err.read().decode('utf-8') or '{}').get('error') or ''
    except Exception:  # noqa: BLE001 - an unreadable error body just means no detail
        detail = ''
    hint = ' (check the API token)' if err.code == 401 else ''
    return f'HTTP {err.code}{hint}: {detail}'.rstrip(': ')


def post(cfg: dict, body: dict) -> dict:
    """POST `body` to <url>/chat/external and return the JSON reply. Any failure is a SendError."""
    base = str(cfg.get('url') or '').rstrip('/')
    if not base:
        raise SendError('no Naota URL configured (run: naota_sync.py install --url ... --token ...)')
    headers = {'Content-Type': 'application/json', 'User-Agent': 'naota-sync/1'}
    if cfg.get('token'):
        headers['Authorization'] = 'Bearer ' + str(cfg['token'])
    request = urllib.request.Request(
        base + '/chat/external', data=json.dumps(body).encode('utf-8'), headers=headers, method='POST'
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as resp:
            return json.loads(resp.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as err:
        raise SendError(_http_error_text(err))
    except (urllib.error.URLError, OSError, ValueError) as err:
        raise SendError(f'cannot reach {base}: {err}')


def push_turns(cfg: dict, state: dict, source: str, session: str, project: str, turns: list) -> bool:
    """Send `turns` in batches. True once Naota holds all of them; False (and logged) otherwise.
    A recent failure recorded in `state` makes this skip the network until BACKOFF_S has passed."""
    if not turns:
        return True
    if time.time() - float(state.get('last_fail') or 0) < BACKOFF_S:
        return False
    try:
        for start in range(0, len(turns), BATCH):
            body = {'source': source, 'session': session, 'project': project,
                    'turns': turns[start:start + BATCH]}
            reply = post(cfg, body)
            if not reply.get('ok'):
                raise SendError(str(reply.get('error') or 'Naota refused the turns'))
    except SendError as err:
        state['last_fail'] = time.time()
        log(f'{source} {session[:12]}: {err}')
        return False
    state.pop('last_fail', None)
    return True


# ---------------------------------------------------------------- reading a Claude Code transcript

def _blocks(content) -> list:
    if isinstance(content, str):
        return [{'type': 'text', 'text': content}]
    return [b for b in content or [] if isinstance(b, dict)]


def _is_plain_user_line(entry: dict) -> bool:
    if entry.get('type') != 'user' or entry.get('toolUseResult') is not None:
        return False
    return not any(entry.get(flag) for flag in ('isSidechain', 'isMeta', 'isCompactSummary'))


def _slash_command(text: str):
    """'/name args' when `text` is Claude Code's wrapper around a slash command, else None."""
    name = re.search(r'<command-name>(.*?)</command-name>', text, re.S)
    if not name:
        return None
    args = re.search(r'<command-args>(.*?)</command-args>', text, re.S)
    return (name.group(1).strip() + ' ' + (args.group(1).strip() if args else '')).strip()


def _prompt_text(entry: dict):
    """What the owner typed on this line, or None when the line is something else (a tool result,
    meta text, a summary, local command output, an interrupt notice)."""
    if not _is_plain_user_line(entry):
        return None
    blocks = _blocks((entry.get('message') or {}).get('content'))
    kinds = [b.get('type') for b in blocks]
    if 'tool_result' in kinds:
        return None
    text = '\n'.join(str(b.get('text') or '') for b in blocks if b.get('type') == 'text').strip()
    images = kinds.count('image')
    if not (text or images):
        return None
    if text.startswith(_LOCAL_CMD + _INTERRUPTED):
        return None
    text = _slash_command(text) or text
    if images:
        text = (text + '\n\n' if text else '') + f'[{images} image(s) attached]'
    return text


class _TurnCollector:
    """Builds turns line by line. The answer kept for a turn is the text written after the agent's last
    tool call; a turn that ended on a tool call falls back to the last text the agent wrote."""

    def __init__(self):
        self.done = []
        self.turn = None
        self.since_tool = []
        self.latest = ''

    def _close(self):
        if self.turn is None:
            return
        self.turn['assistant'] = clip('\n\n'.join(self.since_tool) if self.since_tool else self.latest)
        if self.turn['user'] or self.turn['assistant']:
            self.done.append(self.turn)

    def _open(self, uuid, prompt):
        self._close()
        self.turn = {'id': str(uuid or ''), 'user': prompt, 'assistant': ''}
        self.since_tool, self.latest = [], ''

    def prompt(self, entry, text):
        self._open(entry.get('uuid'), clip(text))

    def assistant(self, entry):
        if self.turn is None:
            # Output with no prompt of its own since the last saved turn (a hook or background job woke the agent).
            self._open(entry.get('uuid'), '(continued)')
        for block in _blocks((entry.get('message') or {}).get('content')):
            kind = block.get('type')
            if kind == 'tool_use':
                self.since_tool = []
            elif kind == 'text' and str(block.get('text') or '').strip():
                self.latest = str(block['text']).strip()
                self.since_tool.append(self.latest)

    def other_user_line(self):
        # A tool result or similar: whatever came before it was not the final answer.
        if self.turn is not None:
            self.since_tool = []

    def result(self):
        self._close()
        self.turn = None
        return [t for t in self.done if t['id']]


def parse_claude(lines: list) -> list:
    """[{"id", "user", "assistant"}] from raw transcript lines, sidechains (sub-agents) left out."""
    collector = _TurnCollector()
    for raw in lines:
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get('isSidechain'):
            continue
        text = _prompt_text(entry)
        if text is not None:
            collector.prompt(entry, text)
        elif entry.get('type') == 'assistant':
            collector.assistant(entry)
        elif entry.get('type') == 'user':
            collector.other_user_line()
    return collector.result()


def _read_new_lines(path: Path, offset: int):
    """(bytes of complete lines after `offset`, the offset used). A file now shorter than `offset`
    was rewritten, so reading starts again from 0 (Naota drops what it already has)."""
    if offset > path.stat().st_size:
        offset = 0
    with path.open('rb') as fh:
        fh.seek(offset)
        data = fh.read()
    cut = data.rfind(b'\n')
    return (data[:cut + 1] if cut >= 0 else b''), offset


def run_claude(cfg: dict) -> None:
    try:
        hook = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        hook = {}
    if not isinstance(hook, dict):
        hook = {}
    session = str(hook.get('session_id') or '')
    transcript = Path(str(hook.get('transcript_path') or ''))
    cwd = str(hook.get('cwd') or os.getcwd())
    if not session or not transcript.is_file() or excluded(cfg, cwd):
        return

    state = read_json(STATE, {})
    known = state.setdefault('claude', {})
    record = known.get(session) or {}
    chunk, offset = _read_new_lines(transcript, int(record.get('offset') or 0))
    if not chunk:
        return
    turns = parse_claude(chunk.decode('utf-8', 'replace').splitlines())
    upto = offset + len(chunk)
    if turns and not turns[-1]['assistant']:
        # The newest prompt has no answer on disk yet (the transcript can trail the hook, or the owner
        # pressed Esc). Hold it back: the next run will see its answer or the next prompt.
        pos = chunk.rfind(turns[-1]['id'].encode('utf-8'))
        if pos >= 0:
            upto = offset + chunk.rfind(b'\n', 0, pos) + 1
            turns = turns[:-1]
    if push_turns(cfg, state, 'claude-code', session, project_name(cwd), turns):
        record['offset'] = upto
    now = time.time()
    record['seen_at'] = now
    known[session] = record
    for old in [k for k, v in known.items() if now - float((v or {}).get('seen_at') or 0) > STALE_SESSION_S]:
        known.pop(old, None)
    write_json(STATE, state)


# ---------------------------------------------------------------- Codex notify

def _first(event: dict, *keys, default=''):
    for key in keys:
        if event.get(key):
            return event[key]
    return default


def _codex_item(cfg: dict, event):
    """The pending entry for one finished Codex turn, or None when there is nothing to keep."""
    if not isinstance(event, dict) or event.get('type') != 'agent-turn-complete':
        return None
    cwd = str(event.get('cwd') or os.getcwd())
    if excluded(cfg, cwd):
        return None
    prompts = _first(event, 'input-messages', 'input_messages', default=[])
    if isinstance(prompts, str):
        prompts = [prompts]
    turn = {
        'id': str(_first(event, 'turn-id', 'turn_id') or f't{time.time():.6f}'),
        'user': clip('\n\n'.join(str(p) for p in prompts if p)),
        'assistant': clip(_first(event, 'last-assistant-message', 'last_assistant_message')),
    }
    if not (turn['user'] or turn['assistant']):
        return None
    session = str(_first(event, 'thread-id', 'thread_id', 'session-id') or 'codex')
    return {'session': session, 'project': project_name(cwd), 'turn': turn}


def _run_chain(chain: list, payload: str) -> None:
    """Start the notify program the owner had before us, with the same argument. Fire and forget."""
    try:
        import subprocess

        subprocess.Popen(
            list(chain) + [payload],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as err:  # noqa: BLE001
        log(f'codex chain {chain[:1]}: {err}')


def run_codex(cfg: dict, argv: list) -> None:
    payload = argv[-1] if argv else ''
    try:
        event = json.loads(payload) if payload else {}
    except ValueError:
        event = {}
    chain = cfg.get('codex_chain') or []
    if chain and payload:
        _run_chain(chain, payload)

    state = read_json(STATE, {})
    queue = state.setdefault('codex_pending', [])
    item = _codex_item(cfg, event)
    if item:
        queue.append(item)
    del queue[:-MAX_PENDING]

    # Send everything waiting, one request group per session, oldest first; keep what fails.
    groups: dict = {}
    for entry in queue:
        key = (entry.get('session') or 'codex', entry.get('project') or '')
        groups.setdefault(key, []).append(entry)
    unsent = []
    for (session, project), entries in groups.items():
        if not push_turns(cfg, state, 'codex', session, project, [e['turn'] for e in entries]):
            unsent.extend(entries)
    state['codex_pending'] = unsent
    write_json(STATE, state)


# ---------------------------------------------------------------- install / uninstall

def _python() -> str:
    return sys.executable or 'python3'


def _quote(s: str) -> str:
    needs = os.name == 'nt' or re.search(r'[\s"\'$`\\]', s)
    return '"' + s.replace('"', '\\"') + '"' if needs else s


def claude_command() -> str:
    return f'{_quote(_python())} {_quote(INSTALLED_SCRIPT.as_posix())} claude'


def _without_ours(groups: list) -> list:
    """Stop hook groups with our own commands taken out; groups left empty disappear."""
    kept = []
    for group in groups:
        if not isinstance(group, dict):
            continue
        group['hooks'] = [h for h in (group.get('hooks') or [])
                          if MARK not in str((h or {}).get('command') or '')]
        if group['hooks']:
            kept.append(group)
    return kept


def install_claude() -> str:
    settings = {}
    if CLAUDE_SETTINGS.exists():
        text = CLAUDE_SETTINGS.read_text(encoding='utf-8')
        if text.strip():
            try:
                settings = json.loads(text)
            except ValueError:
                settings = None
            if not isinstance(settings, dict):
                return f'Claude Code: skipped, {CLAUDE_SETTINGS} is not valid JSON. Fix it and run install again.'
    hooks = settings.setdefault('hooks', {})
    stop = _without_ours(hooks.get('Stop') or [])
    stop.append({'hooks': [{'type': 'command', 'command': claude_command(), 'timeout': 30}]})
    hooks['Stop'] = stop
    if CLAUDE_SETTINGS.exists():
        shutil.copy2(CLAUDE_SETTINGS, CLAUDE_SETTINGS.with_name(CLAUDE_SETTINGS.name + '.bak'))
    write_json(CLAUDE_SETTINGS, settings)
    return f'Claude Code: Stop hook added to {CLAUDE_SETTINGS}'


_TABLE_RE = re.compile(r'^\s*\[')
_NOTIFY_RE = re.compile(r'^\s*notify\s*=')


def _take_notify(text: str):
    """Split config.toml into (its lines minus the top-level `notify = ...`, that value's text or "").
    Only keys above the first [table] are top level. An array value may span lines; it ends where its
    brackets balance."""
    rest, value = [], ''
    lines = iter(text.splitlines())
    top_level = True
    for line in lines:
        if _TABLE_RE.match(line):
            top_level = False
        if not (top_level and _NOTIFY_RE.match(line)):
            rest.append(line)
            continue
        pieces = [line.split('=', 1)[1]]
        open_brackets = pieces[0].count('[') - pieces[0].count(']')
        while open_brackets > 0:
            nxt = next(lines, None)
            if nxt is None:
                break
            pieces.append(nxt)
            open_brackets += nxt.count('[') - nxt.count(']')
        value = '\n'.join(pieces).strip()
    return rest, value


def _parse_array(value: str) -> list:
    """A TOML array of strings as a list. Uses tomllib when present (3.11+); older Pythons get a small
    reader for "double" and 'single' quoted items, the form Codex configs use."""
    if not value:
        return []
    try:
        import tomllib

        return list(tomllib.loads('v = ' + value)['v'])
    except Exception:  # noqa: BLE001
        items = []
        for dq, sq in re.findall(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'', value):
            items.append(json.loads('"' + dq + '"') if (dq or not sq) else sq)
        return items


def _notify_line(argv: list) -> str:
    return 'notify = [' + ', '.join(json.dumps(a) for a in argv) + ']'


def _write_toml(lines: list) -> None:
    CODEX_CONFIG.write_text('\n'.join(lines).rstrip('\n') + '\n', encoding='utf-8')


def install_codex(cfg: dict) -> str:
    text = CODEX_CONFIG.read_text(encoding='utf-8') if CODEX_CONFIG.exists() else ''
    rest, old_value = _take_notify(text)
    previous = [str(a) for a in _parse_array(old_value)]
    if previous and not any(MARK in a for a in previous):
        cfg['codex_chain'] = previous
    ours = _notify_line([_python(), INSTALLED_SCRIPT.as_posix(), 'codex']) + '  # Naota Sync'
    if CODEX_CONFIG.exists():
        shutil.copy2(CODEX_CONFIG, CODEX_CONFIG.with_name(CODEX_CONFIG.name + '.bak'))
    CODEX_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    _write_toml([ours] + rest)
    chain = cfg.get('codex_chain') or []
    note = f' (your previous notify program still runs: {chain[0]})' if chain else ''
    return f'Codex: notify set in {CODEX_CONFIG}{note}'


def uninstall(cfg: dict) -> list:
    done = []
    if CLAUDE_SETTINGS.exists():
        settings = read_json(CLAUDE_SETTINGS, {})
        stop = (settings.get('hooks') or {}).get('Stop') or []
        if any(MARK in json.dumps(g) for g in stop):
            remaining = _without_ours(stop)
            if remaining:
                settings['hooks']['Stop'] = remaining
            else:
                settings['hooks'].pop('Stop')
            write_json(CLAUDE_SETTINGS, settings)
            done.append(f'Claude Code: Stop hook removed from {CLAUDE_SETTINGS}')
    if CODEX_CONFIG.exists():
        rest, value = _take_notify(CODEX_CONFIG.read_text(encoding='utf-8'))
        if MARK in value:
            chain = cfg.get('codex_chain') or []
            _write_toml(([_notify_line(chain)] if chain else []) + rest)
            restored = ' (previous program restored)' if chain else ''
            done.append(f'Codex: notify removed from {CODEX_CONFIG}{restored}')
    return done or ['Nothing to remove.']


# ---------------------------------------------------------------- command line

def _arg(argv: list, name: str) -> str:
    """Value of `--name value` or `--name=value`, "" when absent."""
    for i, item in enumerate(argv):
        if item == name and i + 1 < len(argv):
            return argv[i + 1]
        if item.startswith(name + '='):
            return item.split('=', 1)[1]
    return ''


def cmd_install(argv: list) -> int:
    cfg = read_json(CONFIG, {})
    url = (_arg(argv, '--url') or cfg.get('url') or '').rstrip('/')
    if not url:
        print('Usage: naota_sync.py install --url https://your-naota --token jvs_... [--claude] [--codex]')
        return 2
    cfg['url'] = url
    cfg['token'] = _arg(argv, '--token') or cfg.get('token') or ''
    cfg.setdefault('exclude', [])
    if '--no-check' not in argv:
        try:
            post(cfg, {'check': True})
        except SendError as err:
            print(
                f'Naota did not accept the connection: {err}\nNothing was installed. Fix the URL or token, or pass '
                '--no-check to install anyway.'
            )
            return 1
    # Neither flag, or both: install for both agents.
    only_claude, only_codex = '--claude' in argv, '--codex' in argv
    HOME.mkdir(parents=True, exist_ok=True)
    me = Path(__file__).resolve()
    if me != INSTALLED_SCRIPT.resolve():
        shutil.copy2(me, INSTALLED_SCRIPT)
    lines = [f'Connected to {url}. Script and settings saved in {HOME}']
    if only_claude or not only_codex:
        lines.append(install_claude())
    if only_codex or not only_claude:
        lines.append(install_codex(cfg))
    write_json(CONFIG, cfg, private=True)
    lines.append(
        'Done. From the next answer on, each Claude Code / Codex turn appears in Naota History as '
        "'From Claude Code: ...' or 'From Codex: ...'. Open sessions pick the hook up after a restart."
    )
    print('\n'.join(lines))
    return 0


def cmd_status() -> int:
    cfg = load_config()
    settings = read_json(CLAUDE_SETTINGS, {})
    codex_text = CODEX_CONFIG.read_text(encoding='utf-8') if CODEX_CONFIG.exists() else ''

    def mark(flag: bool) -> str:
        return 'installed' if flag else 'not installed'

    print(f"Config: {CONFIG} ({'found' if CONFIG.exists() else 'missing'})")
    print(f"Naota:  {cfg.get('url') or '(not set)'}  token: {'set' if cfg.get('token') else 'not set'}")
    print('Claude Code hook: ' + mark(MARK in json.dumps(settings.get('hooks') or {})))
    print('Codex notify:     ' + mark(MARK in _take_notify(codex_text)[1]))
    print(f"Codex turns waiting to send: {len(read_json(STATE, {}).get('codex_pending') or [])}")
    try:
        post(cfg, {'check': True})
    except SendError as err:
        print(f'Connection: FAILED, {err}')
        return 1
    print('Connection: OK')
    return 0


def _run_hook(kind: str, argv: list) -> int:
    """Claude/Codex entry point: whatever happens, log it and exit 0 so the agent carries on."""
    try:
        cfg = load_config()
        if kind == 'claude':
            run_claude(cfg)
        else:
            run_codex(cfg, argv)
    except Exception as err:  # noqa: BLE001
        log(f'{kind}: {type(err).__name__}: {err}')
    return 0


def main(argv: list) -> int:
    cmd, rest = (argv[0], argv[1:]) if argv else ('', [])
    if cmd in ('claude', 'codex'):
        return _run_hook(cmd, rest)
    if cmd == 'install':
        return cmd_install(rest)
    if cmd == 'status':
        return cmd_status()
    if cmd == 'uninstall':
        print('\n'.join(uninstall(read_json(CONFIG, {}))))
        return 0
    print(__doc__)
    return 0 if cmd in ('', '-h', '--help', 'help') else 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
