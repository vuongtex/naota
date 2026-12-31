"""Engine for xAI's Grok Build CLI (binary `grok`), billed to the user's SuperGrok / X Premium+ plan.

Naota never holds a Grok token. It launches the `grok` found on this machine and relies on the
sign-in that the CLI itself keeps under `~/.grok/`.

Two things make this engine simpler than the Antigravity one:

- The sign-in lives in a readable file (`~/.grok/auth.json`, mode 0600), not in the OS keyring,
  so `auth_status()` is a disk read and the Models page can state the truth without spawning a
  process.
- MCP servers are read from the working folder (`<cwd>/.grok/config.toml`). Naota always runs
  `grok` with cwd = the brain root, so each brain gets its own hub entry and the user's personal
  `~/.grok/config.toml` is never touched.

It also has something Antigravity lacks: `grok login --device-auth` prints a link and a code, so
the dashboard can sign a VPS in with one button.

Flags: this CLI is young and renames flags often, and an unknown flag makes it exit before the
turn starts. Every optional flag below is therefore checked against `grok --help` first
(`co_co`). An old build then just loses the feature instead of the whole chat turn.

The event stream was measured on a real machine (`grok -p ... --output-format streaming-json`),
not guessed from docs. Its tail looks like:

    {"type":"text","data":" nay"}
    {"type":"available_commands","tools":[...],"commands":[...]}
    {"type":"usage","usage":{"input_tokens":9028,"output_tokens":54,
                             "cache_read_input_tokens":4352,"reasoning_tokens":32}}
    {"type":"end","stopReason":"end_turn","sessionId":"01a04b69-...","usage":{...}}

Things that bit earlier versions: the answer text is under `data` (not `text`), usage numbers are
nested one level down under `usage`, and `available_commands` (a tool listing, sent at both ends
of the stream) is not part of the answer. Section 12 of `tests/python/test_grok_cli.py` holds this
sample; run it before touching the event translation.

Still taken from the vendor docs and worth re-checking on a real build: `-p/--single` and
`--prompt-file` for headless runs, `--output-format json` returning one object with
`text`/`sessionId`/`usage`, `-r/--resume <ID>` for sessions, `--permission-mode` plus
`--allow`/`--deny` rules, `--max-turns N`, and `[mcp_servers.<name>]` tables with `url` + `headers`.
"""

from __future__ import annotations

import asyncio, contextlib, errno, json, os, re  # noqa: E401
import subprocess, sys, tempfile, threading, time, uuid  # noqa: E401
from collections import deque
from pathlib import Path
from typing import AsyncIterator, Optional

import child_env, localefmt, own_writes  # noqa: E401
from claude_cli import _home_dir, _no_window, tim_binary

try:  # stdlib on 3.11+, read-only
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Naota needs 3.11; this only keeps imports alive
    tomllib = None  # type: ignore[assignment]

# Shown only until the CLI can be asked for its live list. Kept short on purpose and kept out of
# PROVIDER_DEFS: xAI renames models often, and a hand-kept table goes stale without a sound.
FALLBACK_MODELS = ['grok-4.6', 'grok-4.5']

INSTALL_COMMAND_UNIX = 'curl -fsSL https://x.ai/cli/install.sh | bash'
INSTALL_COMMAND_WINDOWS = 'irm https://x.ai/cli/install.ps1 | iex'

# Carries the running turn's hub key into one `grok` process (see `hub_entry`). The name avoids the
# endings _KEY and _TOKEN, which one build was reported to leave unexpanded.
TURN_VARIABLE = 'NAOTA_TURN'

# Naota permission level -> Grok `--deny` rules (see `permission_cho_mode`).
#
# These must be GROK tool names. A copy of Claude Code's list once carried `NotebookEdit(*)`, which
# Grok does not have, and Grok rejects the whole run on an unknown prefix. Only the Models card's
# test turn runs at `suggest`, so that card alone went red while real chats (at `full`, no deny
# rules) worked. test_grok_cli guards every name added here.
_LUAT_CHAN = {
    'suggest': ('Write(*)', 'Edit(*)', 'Bash(*)'),  # read only
    'auto': ('Bash(*)',),  # may write drafts, may not run commands
    'full': (),  # nothing blocked at the CLI layer
}


def _config_dir(home=None) -> Path:
    """Grok's config folder: an extra plan account's folder, else GROK_HOME, else ~/.grok."""
    if not home:
        override = (os.environ.get('GROK_HOME') or '').strip()
        return Path(override).expanduser() if override else _home_dir() / '.grok'
    return Path(home)


def _quietly(action, *args):
    """`action(*args)`, or None when it raises: for calls whose failure changes nothing."""
    try:
        return action(*args)
    except Exception:
        return None


def _load_json(path: Path):
    return _quietly(lambda: json.loads(path.read_text(encoding='utf-8')))


def _exists(path) -> bool:
    return bool(_quietly(lambda: Path(path).exists()))


def find_grok_cli() -> Optional[str]:
    """Path of the `grok` binary, or None. NAOTA_GROK_BIN wins for unusual installs."""
    pinned = (os.environ.get('NAOTA_GROK_BIN') or '').strip()
    if pinned and _exists(pinned):
        return pinned
    found = tim_binary('grok')
    if found:
        return found
    # A server started before the installer refreshed PATH still finds it in the usual spots.
    user_home = _home_dir()
    programs = Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs'
    spots = (
        user_home / '.local' / 'bin' / 'grok',
        user_home / '.grok' / 'bin' / 'grok',
        user_home / '.grok' / 'bin' / 'grok.exe',
        programs / 'grok' / 'grok.exe',
    )
    return next((str(spot) for spot in spots if _exists(spot)), None)


def lenh_cai() -> str:
    on_windows = os.name == 'nt'
    return INSTALL_COMMAND_WINDOWS if on_windows else INSTALL_COMMAND_UNIX


def _not_installed_text() -> str:
    command = lenh_cai()
    return localefmt.chu(
        f'Chưa cài Grok CLI ({command}).', f'Grok CLI is not installed ({command}).'
    )


def _mark_env(env, tag):
    """Env with the tien_trinh_nen mark of turn `tag`; on any failure `env` comes back as is."""
    # The mark is a convenience; whatever goes wrong with it, the turn must still start.
    with contextlib.suppress(Exception):
        from tien_trinh_nen import mark_env

        return mark_env(env, tag)
    return env


def _grok_env(home=None) -> dict:
    """Environment for one `grok` process: the server's (minus Naota secrets), no self-update.

    An update that starts mid-turn may write somewhere read-only or print into the NDJSON stream.
    Both guards are used: this variable, and `--no-auto-update` when `--help` lists it. An old
    build ignores the variable but dies on an unknown flag, so each covers the other's gap.
    """
    env = child_env.for_engine()
    env.setdefault('GROK_DISABLE_AUTOUPDATER', '1')
    if home:
        env['GROK_HOME'] = str(home)
    return env


# ---- `grok --help`, cached ------------------------------------------------------------------
_HELP_CACHE: dict = {'path': None, 'text': '', 'ts': 0.0}
# A good answer is reused for 5 minutes, so a chat does not spawn `--help` each turn yet a CLI
# upgrade is noticed without a restart. An empty answer is cached too, for 2 minutes: a broken
# binary should not cost 20 seconds on every turn.
_HELP_FRESH_FOR = 300.0
_HELP_EMPTY_FRESH_FOR = 120.0


def _help_text() -> str:
    """Text of `grok --help` (stdout and stderr), cached; '' when it cannot run."""
    binary = find_grok_cli()
    if not binary:
        return ''
    asked_at = time.time()
    cache = _HELP_CACHE
    if cache['path'] == binary:
        ttl = _HELP_FRESH_FOR if cache['text'] else _HELP_EMPTY_FRESH_FOR
        if asked_at - cache['ts'] < ttl:
            return cache['text']
    try:
        # stdin is closed, so a CLI that opens an interactive prompt quits instead of hanging.
        done = subprocess.run(
            [binary, '--help'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=20,
            creationflags=_no_window(),
            env=_grok_env(),
            stdin=subprocess.DEVNULL,
        )
    except Exception:
        text = ''
    else:
        text = f'{done.stdout or ""}\n{done.stderr or ""}'
    cache.update(path=binary, text=text, ts=asked_at)
    return text


def co_co(*flags: str) -> bool:
    """True when `grok --help` mentions any of `flags`. Unreadable help counts as "no"."""
    help_text = _help_text()
    return bool(help_text) and any(flag in help_text for flag in flags)


# Effort flags. Stricter than `co_co`: a real `--effort` that only accepts low|high still kills the
# turn when handed "medium", so both the flag AND the value must appear in `--help`. Otherwise
# nothing is passed and the depth falls back to a line in the prompt.
_EFFORT_FLAGS = ('--effort', '--reasoning-effort')


def co_effort(level: Optional[str]) -> list:
    """['--effort', level] when this build's help lists both the flag and the value, else []."""
    if not level:
        return []
    help_text = _help_text()
    value = str(level)
    if not help_text or not re.search(r'\b' + re.escape(value) + r'\b', help_text):
        return []
    flag = next((f for f in _EFFORT_FLAGS if f in help_text), None)
    return [flag, value] if flag else []


def phien_moi() -> str:
    return str(uuid.uuid4())


def permission_cho_mode(mode: Optional[str]) -> list:
    """Grok permission flags for a Naota level; anything unknown gets the strictest level.

    A typo in a mode string must never turn into full write and shell access. The real fence is
    the `X-Naota-Mode` header the MCP hub enforces; these flags only cover Grok's own native tools,
    which the hub cannot see.
    """
    level = str(mode or '').strip().lower()
    blocked = _LUAT_CHAN.get(level, _LUAT_CHAN['suggest'])
    flags: list = []
    if co_co('--permission-mode'):
        # Nobody answers an approval prompt in a headless run, so the run would just hang.
        flags += ['--permission-mode', 'bypassPermissions']
    if co_co('--deny'):
        flags += [part for rule in blocked for part in ('--deny', rule)]
    return flags


# Used only when this CLI build lacks `--permission-mode` (see `GrokCLI.turn_cap`).
NO_PERMISSION_FLAG_CAP = 900.0


def turn_cap_seconds() -> float:
    """NAOTA_GROK_TIMEOUT in seconds; unset, zero, negative or unparsable means no cap."""
    raw = os.environ.get('NAOTA_GROK_TIMEOUT') or 0
    try:
        seconds = float(raw)
    except ValueError:
        seconds = 0.0
    # NaN fails this comparison too, so it also means "no cap".
    return seconds if seconds > 0 else 0.0


# ---- A tiny TOML writer, enough to round-trip Grok's config.toml -----------------------------
# The repo keeps its dependency list short and stdlib `tomllib` cannot write, so this serializer
# covers what is needed: strings, bools, numbers, lists and nested tables. A round trip drops
# comments, which is fine: the file lives in `<brain>/.grok/`, a folder Naota itself creates.
_BARE_KEY_EXTRA = frozenset('_-')


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if isinstance(value, (list, tuple)):
        return '[' + ', '.join(map(_toml_value, value)) + ']'
    # A JSON string literal is also a valid TOML basic string.
    return json.dumps(str(value), ensure_ascii=False)


def _toml_key(key) -> str:
    """Bare key when TOML allows it (A-Z a-z 0-9 _ -), quoted otherwise, so the file stays readable."""
    text = str(key)
    is_bare = text and all(ch.isascii() and (ch.isalnum() or ch in _BARE_KEY_EXTRA) for ch in text)
    return text if is_bare else json.dumps(text, ensure_ascii=False)


def _toml_header(path: tuple) -> str:
    return '[' + '.'.join(_toml_key(part) for part in path) + ']\n'


def _toml_render(table: dict, path: tuple = ()) -> str:
    scalars = [
        f'{_toml_key(k)} = {_toml_value(v)}' for k, v in table.items() if not isinstance(v, dict)
    ]
    text = ''
    if scalars:
        if path:
            text = _toml_header(path)
        text += '\n'.join(scalars) + '\n'
    for key, sub in table.items():
        if not isinstance(sub, dict):
            continue
        sub_path = path + (key,)
        body = _toml_render(sub, sub_path)
        separator = '\n' if text.strip() else ''
        # An empty table still needs its header, or it would vanish from the file.
        text += separator + (body if body.strip() else _toml_header(sub_path))
    return text


def _doc_toml(path: Path) -> dict:
    """TOML for reading only (listings, status), where a broken file reads as an empty one.

    Code about to overwrite the file goes through `_read_toml_for_write` instead."""
    # An unsafe file always comes back with {}, so the data half is enough here.
    return _read_toml_for_write(path)[1]


def _read_toml_for_write(path: Path) -> tuple:
    """(safe_to_write, data).

    Missing file -> (True, {}); parsed file -> (True, data); file that will not parse ->
    (False, {}). The last case must never be overwritten: treating it like a missing file would
    silently wipe a user's whole Grok config the first time it had a typo, or syntax newer than
    `tomllib` understands.
    """
    present = _quietly(path.exists)
    if present is False:
        return True, {}
    parsed = None
    if present and tomllib is not None:
        try:
            with open(path, 'rb') as handle:
                parsed = tomllib.load(handle)
        except Exception as exc:
            print(
                f'[grok mcp settings] cannot parse `{path}`, left untouched: {exc}', file=sys.stderr
            )
    if parsed is None:
        # Existence unknown, no parser, or a parse error: in every case, not safe to overwrite.
        return False, {}
    return True, parsed if isinstance(parsed, dict) else {}


# ---- MCP: point the brain's own .grok/config.toml at Naota's hub -----------------------------
def hub_entry(url: str, headers: Optional[dict] = None) -> dict:
    """One HTTP MCP entry in the shape Grok reads (`url`, optional `headers`).

    Entries with headers also say whose turn is calling (turn_context). The file is shared by every
    `grok` running in the brain, a customer bot's included, so it only names a variable: Grok fills
    in `${VAR:-default}` from its OWN environment, where `_pump` puts the key of its own turn."""
    # Made here beside the engine, not by hand in main.py: each CLI names the key differently (agy
    # `serverUrl`, Gemini `httpUrl`) and a wrong key is ignored silently, leaving no Naota tools.
    if not headers:
        return {'url': url}
    import turn_context

    return {'url': url, 'headers': {**headers, turn_context.HEADER: f'${{{TURN_VARIABLE}:-}}'}}


def mcp_config_path(vault_root) -> Path:
    return Path(vault_root).expanduser() / '.grok' / 'config.toml'


def ghi_mcp_settings(vault_root, hub: Optional[dict]) -> Optional[str]:
    """Write the `naota` MCP entry into `<vault>/.grok/config.toml`; `hub=None` removes it.

    The brain folder, not ~/.grok: the home file is the user's own and is shared by every brain, so
    writing there would leak one brain's headers into another. Other entries in the file are kept.
    Returns the path written, or None.
    """
    try:
        path = mcp_config_path(vault_root)
        safe, config = _read_toml_for_write(path)
        if safe:
            servers = config.get('mcp_servers')
            if not isinstance(servers, dict):
                servers = {}
            if hub:
                servers['naota'] = hub
            else:
                servers.pop('naota', None)
            if servers:
                config['mcp_servers'] = servers
            else:
                config.pop('mcp_servers', None)
            path.parent.mkdir(parents=True, exist_ok=True)
            # Flagged as the server's own write, so no gated team step gets blamed for it.
            with own_writes.server_write(path):
                path.write_text(_toml_render(config), encoding='utf-8')
                _quietly(os.chmod, path, 0o600)  # the hub token lives in this file
            return str(path)
        # A config that will not parse is the user's: losing Naota's tools beats wiping it, and
        # `trang_thai_mcp` then reports co_naota=False so the Models page shows the hub missing.
    except Exception as exc:
        print(f'[grok mcp settings] {exc}', file=sys.stderr)
    return None


def trang_thai_mcp(vault_root) -> dict:
    """Read back the file just written: "the write succeeded" proves nothing, the content does."""
    path = mcp_config_path(vault_root)
    status = {'file': str(path), 'ton_tai': False, 'co_naota': False, 'url': '', 'so_header': 0}
    present = _quietly(path.exists)
    if not present:
        return status
    status['ton_tai'] = present
    entry = (_doc_toml(path).get('mcp_servers') or {}).get('naota')
    if isinstance(entry, dict):
        headers = entry.get('headers')
        status.update(
            co_naota=True,
            url=str(entry.get('url') or ''),
            so_header=len(headers) if isinstance(headers, dict) else 0,
        )
    return status


# ---- Sign-in state ---------------------------------------------------------------------------
# xAI does not document the layout of auth.json, and the first version guessed it wrong (it
# demanded a top-level access_token), so users who had signed in stayed "not signed in" forever.
# The file is therefore searched by shape: any key that sounds like a token, holding a string of
# some length, anywhere in the tree.
_KHOA_TOKEN = (
    'access_token',
    'accesstoken',
    'refresh_token',
    'refreshtoken',
    'id_token',
    'idtoken',
    'session_token',
    'sessiontoken',
    'token',
    'api_key',
    'apikey',
    'credential',
    'credentials',
    'bearer',
    'jwt',
)
# Only weeds out obvious junk ('', 'none', 'Bearer'). Kept low on purpose: too loose shows a green
# card that the Re-check button's real turn will correct; too strict locks a signed-in user out
# with nothing to explain why.
_TOKEN_DAI_TOI_THIEU = 8
# Session file names tried first; `auth.json` is the documented one, the rest are cheap guesses.
_SESSION_FILE_NAMES = ('auth.json', 'credentials.json', 'session.json', 'tokens.json', 'oauth.json')
_MAX_DEPTH = 6
_MAX_LIST_ITEMS = 20


def _token_key(node, depth: int = 0) -> str:
    """Name of the first token-looking key in a JSON tree, or ''.

    Only the NAME ever leaves this function: the diagnostics built on it are shown on screen, and
    the value is a live credential.
    """
    if depth > _MAX_DEPTH:
        return ''
    if isinstance(node, dict):
        for key, value in node.items():
            if _holds_token(key, value):
                return str(key)
            deeper = _token_key(value, depth + 1)
            if deeper:
                return deeper
        return ''
    items = node[:_MAX_LIST_ITEMS] if isinstance(node, list) else ()
    hits = (_token_key(item, depth + 1) for item in items)
    return next((hit for hit in hits if hit), '')


def _holds_token(key, value) -> bool:
    """A token-sounding key ('Access-Token' counts as access_token) with a long enough string."""
    name = str(key).lower().replace('-', '_')
    if name not in _KHOA_TOKEN or not isinstance(value, str):
        return False
    return len(value.strip()) >= _TOKEN_DAI_TOI_THIEU


def _first_string(node, keys, depth: int = 0) -> str:
    """First non-blank string under any of `keys`, this level before deeper ones; '' if none."""
    if depth > _MAX_DEPTH:
        return ''
    if isinstance(node, list):
        children = node[:_MAX_LIST_ITEMS]
    elif isinstance(node, dict):
        for key, value in node.items():
            if str(key).lower() in keys and isinstance(value, str) and value.strip():
                return value.strip()
        children = list(node.values())
    else:
        return ''
    hits = (_first_string(child, keys, depth + 1) for child in children)
    return next((hit for hit in hits if hit), '')


def _session_candidates(folder: Path) -> list:
    known = [folder / name for name in _SESSION_FILE_NAMES]
    # Should the CLI rename its file one day, any other json in the folder still gets a look.
    listing = _quietly(lambda: sorted(folder.glob('*.json'))[:20]) or []
    return known + [path for path in listing if path.name not in _SESSION_FILE_NAMES]


def _doc_phien(home=None) -> tuple:
    """(path, parsed) of the first file in Grok's folder that holds a token, else (None, None)."""
    for candidate in _session_candidates(_config_dir(home)):
        small_file = _quietly(lambda: candidate.is_file() and candidate.stat().st_size <= 4_000_000)
        parsed = _load_json(candidate) if small_file else None
        if isinstance(parsed, (dict, list)) and _token_key(parsed):
            return candidate, parsed
    return None, None


def _signed_out(error: str = '') -> dict:
    return {'connected': False, 'method': '', 'account': '', 'plan': '', 'error': error}


def auth_status(home=None) -> dict:
    """{connected, method, account, plan, error} from the files on disk, without running the CLI.

    Same order as the vendor's "Auth Precedence": a session in the config folder wins, and
    XAI_API_KEY is the fallback when there is none.
    """
    if not find_grok_cli():
        return _signed_out(_not_installed_text())
    session_file, session = _doc_phien(home)
    if session is not None:
        method = _first_string(session, ('issuer', 'method', 'provider')) or 'oauth'
        account = _first_string(session, ('email', 'account', 'username', 'handle', 'user', 'name'))
        plan = _first_string(session, ('plan', 'subscription', 'tier'))
        return dict(
            connected=True,
            method=method,
            account=account,
            plan=plan,
            error='',
            file=str(session_file),
        )
    if home:
        # A second plan account is signed in only by its own file, never by the server's key.
        return _signed_out()
    if (os.environ.get('XAI_API_KEY') or '').strip():
        return {**_signed_out(), 'connected': True, 'method': 'xai-api-key'}
    # "Files but no token we recognise" and "never signed in" call for different fixes, so the
    # message names the one that applies.
    names = [item['ten'] for item in _list_config_dir()]
    if names:
        folder = str(_config_dir())
        listed = ', '.join(names[:6])
        return _signed_out(
            localefmt.chu(
                f'Thư mục {folder} đã có file ({listed}) nhưng Naota không nhận ra token đăng '
                'nhập trong đó. Bấm "Kiểm tra lại" để xem chi tiết.',
                f'The folder {folder} has files ({listed}) but Naota does not recognize a sign-in '
                'token in them. Click "Re-check" for details.',
            )
        )
    return _signed_out(
        localefmt.chu(
            'Đã cài Grok CLI nhưng chưa đăng nhập. Bấm "Đăng nhập" ngay trên thẻ này.',
            'Grok CLI is installed but not signed in. Click "Sign in" on this card.',
        )
    )


def _list_config_dir() -> list:
    """Name and size of each entry in Grok's config folder (-1 for folders); contents unread."""
    children = _quietly(lambda: sorted(_config_dir().iterdir())[:40]) or []
    return [{'ten': child.name, 'bytes': _entry_size(child)} for child in children]


def _entry_size(child) -> int:
    size = _quietly(lambda: child.stat().st_size if child.is_file() else -1)
    return -1 if size is None else size


def chan_doan() -> dict:
    """Everything needed to answer "why does the Grok card still say signed out", minus secrets.

    Binary path, config folder, file names in it, top-level key NAMES of the session file and the
    last lines `grok login` printed. Never a value: the values are the credentials.
    """
    folder = _config_dir()
    report = {
        'cli_path': find_grok_cli() or '',
        'home': str(folder),
        'home_ton_tai': False,
        'files': [],
        'file_phien': '',
        'khoa_cap_cao': [],
        'co_token': False,
        'khoa_token': '',
        'xai_api_key': bool((os.environ.get('XAI_API_KEY') or '').strip()),
        'nhat_ky': nhat_ky_dang_nhap(),
    }
    report['home_ton_tai'] = bool(_quietly(folder.is_dir))
    report['files'] = _list_config_dir()
    session_file, session = _doc_phien()
    if session_file is None:
        # No token found: the top-level keys of each json show how this CLI lays out its files.
        for item in report['files']:
            name = item['ten']
            parsed = _load_json(folder / name) if name.endswith('.json') else None
            if isinstance(parsed, dict):
                report['khoa_cap_cao'] += [f'{name}:{k}' for k in list(parsed)[:20]]
        return report
    report.update(file_phien=str(session_file), co_token=True, khoa_token=_token_key(session))
    if isinstance(session, dict):
        report['khoa_cap_cao'] = [str(k) for k in list(session)[:40]]
    return report


def login_huong_dan() -> dict:
    return {
        'cai': lenh_cai(),
        'dang_nhap': 'grok login --device-auth',
        'ghi_chu': localefmt.chu(
            'Cách khác: chạy `grok login` trong terminal. Qua SSH thì thêm '
            '`--device-auth`, nó in ra một link và một mã để mở trên máy bạn. '
            'Naota nhận ra cả tài khoản đăng nhập kiểu đó.',
            'Alternatively: run `grok login` in a terminal. Over SSH add '
            '`--device-auth`; it prints a link and a code to open on your own machine. '
            'Naota recognizes accounts signed in that way too.',
        ),
    }


# ---- Device-code sign-in driven from the dashboard -------------------------------------------
# `grok login --device-auth` prints a link and a code and then polls xAI by itself until the user
# confirms on the web. Naota has nothing to hand back: it starts the process, picks the link and
# code out of its output for the UI, lets it keep running and watches for the session file.
_LOGIN: dict = {
    'proc': None,
    'url': '',
    'code': '',
    'loi': '',
    'bat_dau': 0.0,
    'log': None,
    'ma_thoat': None,
}
NHAT_KY_TOI_DA = 60  # CLI lines kept: enough to read, not a heap in RAM

_LINK_PATTERN = re.compile(r'https?://[^\s"\'<>]+')
_DEVICE_CODE_PATTERN = re.compile(r'\b[A-Z0-9]{4,}(?:-[A-Z0-9]{4,})+\b')
# A long run of token characters that does not start like a device code (ABCD-...).
_SECRET_PATTERN = re.compile(r'\b(?![A-Z0-9]{4,}-)[A-Za-z0-9_\-]{32,}\b')


def _che_bi_mat(line: str) -> str:
    """Hide token-like runs in a line before it reaches the on-screen log."""
    # People screenshot that log. A line with the device link stays whole, since the user has to
    # click it, but once the exchange is done the CLI may print a token too.
    return line if '://' in line else _SECRET_PATTERN.sub('[đã che]', line)


def _ghi_nhat_ky(line: str) -> None:
    log = _LOGIN.get('log')
    masked = '' if log is None else _che_bi_mat(line.strip())
    if masked:
        log.append(masked)


def nhat_ky_dang_nhap() -> list:
    """What `grok login` has printed so far, masked; [] before any run."""
    # Kept because the first version dropped the output once it had the link, and a login that
    # stalled after the user confirmed then left nothing to look at.
    return list(_LOGIN.get('log') or ())


def _bat_url_code(line: str) -> None:
    """Keep the first link and the first device code the CLI prints, wherever they appear."""
    link = None if _LOGIN['url'] else _LINK_PATTERN.search(line)
    if link:
        _LOGIN['url'] = link.group(0).rstrip('.,);')
    # The code is also looked for inside the link (`?user_code=N3FJ-B2J7`): the page may ask again.
    code = None if _LOGIN['code'] else _DEVICE_CODE_PATTERN.search(line)
    if code:
        _LOGIN['code'] = code.group(0)


def _take_line(text: str) -> None:
    _bat_url_code(text)
    _ghi_nhat_ky(text)


def _follow_login_output(proc) -> None:
    """Read the login process output one character at a time, splitting on both \\n and \\r.

    Spinners redraw with a bare \\r, and `readline` would sit on the line holding the link until
    the next \\n. The output of a login is tiny, so per-character reads cost nothing.
    """
    chars: list = []

    def flush():
        text = ''.join(chars)
        chars.clear()
        if text.strip():
            _take_line(text)

    try:
        for char in iter(lambda: proc.stdout.read(1), ''):
            if char not in '\r\n':
                chars.append(char)
                if len(chars) <= 4000:
                    continue
            # End of a line, or a line so long it is cut here instead of growing without end.
            flush()
    except Exception as exc:
        _ghi_nhat_ky(f'[Naota đọc output lỗi] {_describe(exc)}')
    flush()
    with contextlib.suppress(Exception):
        _LOGIN['ma_thoat'] = proc.wait(timeout=5)
        _ghi_nhat_ky(f'[grok login kết thúc, mã thoát {_LOGIN["ma_thoat"]}]')


def login_start(cho_giay: float = 30.0, home=None) -> dict:
    """Start `grok login --device-auth` and return {ok, url, code} for the UI.

    The process keeps running after this returns, polling xAI until the user confirms; the UI
    follows it with `login_trang_thai()`.
    """
    binary = find_grok_cli()
    if not binary:
        return {'ok': False, 'error': _not_installed_text()}
    logout_huy_tien_trinh()
    device_flow = co_co('--device-auth', '--device-code')
    command = [binary, 'login', *(['--device-auth'] if device_flow else [])]
    try:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace',
            bufsize=1,
            creationflags=_no_window(),
            env=_grok_env(home),
            start_new_session=(os.name != 'nt'),
        )
    except Exception as exc:
        return {'ok': False, 'error': _describe(exc)}
    fresh_log = deque(maxlen=NHAT_KY_TOI_DA)
    _LOGIN.update(proc=proc, url='', code='', loi='', bat_dau=time.time(), log=fresh_log)
    _LOGIN['ma_thoat'] = None
    # The command goes in the log: on a build without --device-auth a bare `grok login` fails
    # in its own way.
    _ghi_nhat_ky('[Naota chạy] ' + ' '.join(command[1:]))
    reader = threading.Thread(
        target=_follow_login_output, args=(proc,), name='naota-grok-login', daemon=True
    )
    reader.start()
    give_up_at = time.time() + cho_giay
    while time.time() < give_up_at and not _LOGIN['url'] and proc.poll() is None:
        time.sleep(0.2)
    link = _LOGIN['url']
    if link:
        return dict(ok=True, xong=False, url=link, code=_LOGIN['code'], nhat_ky=nhat_ky_dang_nhap())
    if proc.poll() is not None and auth_status(home).get('connected'):
        return dict(ok=True, xong=True, url='', code='')
    waited = int(cho_giay)
    message = localefmt.chu(
        f'Grok CLI không in ra link đăng nhập trong {waited}s. '
        'Thử chạy `grok login --device-auth` trong terminal của máy chủ.',
        f'Grok CLI printed no sign-in link within {waited}s. '
        "Try running `grok login --device-auth` in the server's terminal.",
    )
    return {'ok': False, 'error': message, 'nhat_ky': nhat_ky_dang_nhap()}


def login_trang_thai(home=None) -> dict:
    """Where the sign-in begun by `login_start` stands; the UI polls this."""
    # The CLI's own lines travel along (`nhat_ky`), so a CLI that froze or died shows up as such
    # rather than as a spinner that never stops.
    proc = _LOGIN.get('proc')
    running = bool(proc and proc.poll() is None)
    status = auth_status(home)
    if not status.get('connected') and proc is not None and not running:
        # A process that has just quit may still be writing its session file: check again.
        time.sleep(0.6)
        status = auth_status(home)
    connected = bool(status.get('connected'))
    error = '' if connected or running else _login_failure_text(status)
    return {
        'connected': connected,
        'dang_cho': running,
        'url': _LOGIN.get('url', ''),
        'code': _LOGIN.get('code', ''),
        'account': status.get('account', ''),
        'plan': status.get('plan', ''),
        'ma_thoat': _LOGIN.get('ma_thoat'),
        'nhat_ky': nhat_ky_dang_nhap(),
        'error': error,
    }


def _login_failure_text(status: dict) -> str:
    """Why a sign-in that is no longer running did not succeed, with the CLI's last word."""
    text = status.get('error') or localefmt.chu('Đăng nhập chưa xong.', 'Sign-in not finished.')
    code = _LOGIN.get('ma_thoat')
    if code not in (None, 0):
        prefix = localefmt.chu(
            f'`grok login` thoát với mã {code}. ', f'`grok login` exited with code {code}. '
        )
        text = prefix + text
    said = [line for line in nhat_ky_dang_nhap() if not line.startswith('[')]
    if said:
        text += localefmt.chu(' CLI nói: ', ' CLI says: ') + said[-1][:200]
    return text


def logout_huy_tien_trinh() -> None:
    running = _LOGIN.get('proc')
    if running is not None and running.poll() is None:
        _quietly(running.kill)
    _LOGIN.update(proc=None, url='', code='', loi='', bat_dau=0.0)


def logout() -> dict:
    """Run `grok logout`. Unlike agy (keyring token), Grok has its own sign-out command."""
    logout_huy_tien_trinh()
    binary = find_grok_cli()
    if not binary:
        missing = localefmt.chu('Chưa cài Grok CLI.', 'Grok CLI is not installed.')
        return {'ok': False, 'error': missing}
    try:
        done = subprocess.run(
            [binary, 'logout'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=30,
            creationflags=_no_window(),
            env=_grok_env(),
            stdin=subprocess.DEVNULL,
        )
    except Exception as exc:
        return {'ok': False, 'error': _describe(exc)}
    code = done.returncode
    if code == 0:
        return {'ok': True}
    said = (done.stderr or done.stdout or '').strip()[:300]
    return {'ok': False, 'error': said or localefmt.chu(f'Thoát mã {code}', f'Exit code {code}')}


def _models_from_cli(binary: str) -> list:
    """Model ids reported by `grok models --json`; [] on any problem."""
    ids: list = []
    # Any failure keeps whatever was collected so far.
    with contextlib.suppress(Exception):
        done = subprocess.run(
            [binary, 'models', '--json'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=20,
            creationflags=_no_window(),
            env=_grok_env(),
            stdin=subprocess.DEVNULL,
        )
        listed = json.loads((done.stdout or '').strip() or '[]') if done.returncode == 0 else []
        if isinstance(listed, dict):
            listed = listed.get('models') or listed.get('data') or []
        for item in listed if isinstance(listed, list) else []:
            name = (item.get('id') or item.get('name')) if isinstance(item, dict) else item
            if isinstance(name, str) and name.strip() and name not in ids:
                ids.append(name.strip())
    return ids


def list_models() -> Optional[list]:
    """Picker models: the CLI's own list if it gives one, else FALLBACK_MODELS; None if absent."""
    # The default from ~/.grok/config.toml is put first, so a machine set to a preview model
    # still finds the name it runs on.
    binary = find_grok_cli()
    if not binary:
        return None
    live = _models_from_cli(binary) if co_co('models') else []
    names = live or list(FALLBACK_MODELS)
    settings = _doc_toml(_config_dir() / 'config.toml')
    preferred = str((settings.get('models') or {}).get('default') or '').strip()
    if preferred and preferred not in names:
        names.insert(0, preferred)
    return names


# ---- Per-turn diagnostics --------------------------------------------------------------------
# Raw stdout kept for one turn, split between the HEAD and the TAIL. Keeping only the first 40
# lines once hid exactly the part that mattered: the answer comes last, after the tool listing and
# a run of `thought` events.
_CHAN_DAU_TOI_DA = 20
_CHAN_DUOI_TOI_DA = 20
_MAX_EVENT_TYPES = 40  # distinct event types remembered
_MAX_SALVAGED = 60  # text fragments salvaged from unknown events

# Flags whose value is the user's prompt: that value must never appear in an error message.
_PROMPT_FLAGS = frozenset(('-p', '--single', '--prompt', '--prompt-file'))


def _flags_for_display(argv: list) -> list:
    """The flags of a run, for an error message, without the prompt or any long value.

    The prompt is the whole system prompt plus brain context: private and huge. Only tokens that
    start with '-' are kept, plus a SHORT value right after a flag. A prompt flag's value is
    replaced by '<prompt>' whatever its length, since a short prompt is still a prompt.
    """
    shown: list = []
    flag = ''  # the flag right before this token, '' when the token before was a value
    for token in map(str, argv[1:]):
        is_flag = token.startswith('-')
        if is_flag:
            shown.append(token)
        elif flag in _PROMPT_FLAGS:
            shown.append('<prompt>')
        elif flag and _short_plain_value(token):
            shown.append(token)
        flag = token if is_flag else ''
    return shown[:16]


def _short_plain_value(token: str) -> bool:
    """One short line that does not look like a path."""
    return len(token) <= 40 and '\n' not in token and not token.startswith(('/', '\\'))


def _chan_moi() -> dict:
    return {
        'raw': [],
        'duoi': deque(maxlen=_CHAN_DUOI_TOI_DA),
        'loai': set(),
        'vot': [],
        'ma_thoat': None,
        'stderr': '',
        'args': [],
        'qua_file': False,
        'lan_hai': False,
        'so_dong': 0,
    }


# Keys that carry human-readable text. `tools`, `commands` and `name` are deliberately absent: they
# belong to tool listings, not answers.
_TEXT_KEYS = frozenset(
    (
        'data',
        'text',
        'content',
        'delta',
        'response',
        'output',
        'answer',
        'message',
        'reply',
        'result',
        'completion',
    )
)
# Event types that are never the answer, even when salvaging: reasoning, bookkeeping and the tool
# listing (salvaging that would paste tool names where the reply should be).
_NOT_ANSWER_TYPES = frozenset(
    (
        'thought',
        'usage',
        'available_commands',
        'tool_call',
        'tool_call_update',
        'ping',
        'heartbeat',
        'init',
        'system',
    )
)


def _is_not_answer(node: dict) -> bool:
    return str(node.get('type') or '') in _NOT_ANSWER_TYPES


def _salvage_text(event) -> list:
    """Every readable text fragment in one event, whatever its schema; [] if none.

    Used for event types `_doi_su_kien` does not know. Matching on shape instead of type names
    keeps working when xAI adds a type.
    """
    found: list = []

    def walk(node, depth):
        if depth > _MAX_DEPTH or len(found) >= 20:
            return
        if isinstance(node, list):
            for item in node[:_MAX_LIST_ITEMS]:
                walk(item, depth + 1)
        # Inner blocks have a `type` of their own (a thought block, for one): skip those too.
        elif isinstance(node, dict) and not _is_not_answer(node):
            for key, value in node.items():
                readable = isinstance(value, str) and value.strip()
                if readable and str(key).lower() in _TEXT_KEYS:
                    found.append(value)
                else:
                    walk(value, depth + 1)

    if not _is_not_answer(event or {}):
        walk(event, 0)
    return found


def _chan_dong(chan: dict) -> list:
    """Raw lines to show: head plus tail, with a marker for the lines skipped in between."""
    head = list(chan.get('raw') or [])
    tail = list(chan.get('duoi') or [])
    skipped = int(chan.get('so_dong') or 0) - len(head) - len(tail)
    middle = [f'... (lược {skipped} dòng giữa) ...'] if skipped > 0 else []
    return head + middle + tail


def _keep_salvage(diag: Optional[dict], event) -> None:
    bucket = None if diag is None else diag.setdefault('vot', [])
    if bucket is not None and len(bucket) < _MAX_SALVAGED:
        bucket.extend(_salvage_text(event))


def _looks_signed_out(message: str) -> bool:
    lowered = message.lower()
    return any(s in lowered for s in ('xai_api_key', 'not authenticated', 'unauthorized'))


def signed_out_text() -> str:
    return localefmt.chu(
        'Grok CLI chưa đăng nhập. Mở trang Models bấm "Đăng nhập", '
        'hoặc chạy `grok login --device-auth` trong terminal.',
        'Grok CLI is not signed in. Open the Models page and click "Sign in", '
        'or run `grok login --device-auth` in a terminal.',
    )


_DONE_STATUSES = frozenset(('completed', 'success', 'failed', 'error'))


# ----------------------------------------------------------------------------------------------
class GrokCLI:
    """One headless `grok` turn, speaking the same event contract as the other engines.

    query() yields {"type": "tool_call" | "tool_result" | "delta" | "final" | "error" | "usage"}
    so callers (dashboard chat, Telegram, background work) never need to know the engine.
    """

    def __init__(
        self,
        cwd: Optional[str] = None,
        tag: str = 'chat',
        model: Optional[str] = None,
        instructions: Optional[str] = None,
    ):
        self.cli_path = find_grok_cli()
        self.cwd = cwd if cwd else os.getcwd()
        self.tag, self.model, self.instructions = tag, model, instructions
        self.extra_args: list = []  # filled per turn, so never shared through the class
        # Wall-clock cap of one turn in seconds, 0 = none. Read it through `turn_cap()`.
        self.timeout = turn_cap_seconds()

    # Defaults of the settings main assigns per turn; an instance assignment overrides them.
    session_id = None  # a thread id -> `--resume <id>`; None -> a fresh session
    mode = 'full'
    max_turns = 0  # 0 leaves the limit to the CLI
    # Thinking depth from main._cli_do_sau_khac; passed only when `co_effort` allows it.
    effort = None
    # Folder of an extra plan account (plan_accounts.use); None means ~/.grok.
    grok_home = None
    # True: the model may only answer in text, no tool runs (grok_text_only.py).
    text_only = False
    # Set by grok_text_only on its own copy of the engine: the locked flags and environment, and
    # the tool the model reached for, which ends the run.
    locked = False
    deny_all = True
    environment: Optional[dict] = None
    tripped = ''

    def turn_cap(self) -> float:
        """Seconds this turn may really run, 0 for no limit."""
        # A build without `--permission-mode` cannot be told to skip approvals, and a run that
        # waits for one never ends, so only such a build falls back to NO_PERMISSION_FLAG_CAP.
        configured = self.timeout
        if configured and configured > 0:
            return float(configured)
        if self.locked:
            return NO_PERMISSION_FLAG_CAP  # no blanket approval here, so never wait forever
        return 0.0 if co_co('--permission-mode') else NO_PERMISSION_FLAG_CAP

    def is_available(self) -> bool:
        """True when find_grok_cli located a binary at construction."""
        found = self.cli_path
        return found is not None

    def _build_args(
        self,
        prompt_file: Optional[str] = None,
        prompt_argv: Optional[str] = None,
        output_format: str = 'streaming-json',
    ) -> list:
        argv = [self.cli_path]
        if self.model and co_co('--model'):
            argv.extend(['--model', self.model])
        if self.locked:
            import grok_text_only

            argv.extend(grok_text_only.permission_flags(self.deny_all))
        else:
            argv.extend(permission_cho_mode(self.mode))
        argv.extend(co_effort(self.effort))
        if self.max_turns and co_co('--max-turns'):
            argv.extend(['--max-turns', str(int(self.max_turns))])
        if co_co('--output-format'):
            argv.extend(['--output-format', output_format])
        if co_co('--no-auto-update'):
            argv.append('--no-auto-update')
        # Resume a known session; a new one gets no id from us. Grok's ids are UUIDv7 and a uuid4
        # of ours would fail the first turn, so the CLI picks one and we read it back from events.
        if self.session_id and co_co('--resume'):
            argv.extend(['--resume', self.session_id])
        argv.extend(self.extra_args)
        # The prompt goes in a file when possible: system prompt plus brain context easily passes
        # Windows' 32767-character command line (36k measured on an empty brain).
        via_file = bool(prompt_file) and co_co('--prompt-file')
        inline = '' if prompt_argv is None else prompt_argv
        argv += ['--prompt-file', prompt_file] if via_file else ['-p', inline]
        return argv

    async def query(self, prompt: str) -> AsyncIterator[dict]:
        if not self.cli_path:
            yield {
                'type': 'error',
                'content': localefmt.chu(
                    f'Không tìm thấy Grok CLI. Cài bằng `{lenh_cai()}` rồi chạy '
                    '`grok login` một lần để đăng nhập.',
                    f'Grok CLI not found. Install it with `{lenh_cai()}`, then run '
                    '`grok login` once to sign in.',
                ),
            }
            return
        import outside_text

        prompt = outside_text.for_cli(self, prompt)
        if self.text_only:
            import grok_text_only

            async for event in grok_text_only.run(self, prompt):
                yield event
            return
        # Headless Grok has no separate system prompt, so it goes in front, as for Codex.
        full_prompt = f'{self.instructions.strip()}\n\n{prompt}' if self.instructions else prompt
        prompt_path = _write_prompt_file(full_prompt)
        # Warm the help cache off the event loop: `_build_args` asks it for every flag, and a cold
        # cache would run `grok --help` right here and freeze the loop for seconds.
        await asyncio.to_thread(_help_text)
        argv = self._build_args(prompt_file=prompt_path, prompt_argv=full_prompt)
        diag = _chan_moi()
        diag['qua_file'] = bool(prompt_path and '--prompt-file' in argv)
        pieces: list = []
        failed = False
        async for event in self._mot_lan(argv, pieces, diag, xoa_tep=prompt_path):
            failed = failed or event.get('type') == 'error'
            yield event
        if self.tripped:
            return
        answer = ''.join(pieces).strip()

        # No text came back. Two very different causes hide behind that:
        #  a) JSON did arrive, but only in event types not recognised here -> salvage by shape;
        #  b) nothing arrived and exit 0: some builds treat `-p` as the headless switch and
        #     `--prompt-file` as mere content, so without `-p` they go interactive, see no stdin
        #     and quit -> retry once with the prompt on argv.
        if not answer and not failed:
            answer = self._vot_chu(diag)
        if not answer and not failed:
            # The retry is keyed on "no text yet", not "no output": a real case printed 40 lines of
            # tool listing and thoughts. `json` returns a single object, simpler to salvage, and
            # is the format `kiem_tra_nhanh` uses.
            retry_argv = self._build_args(prompt_argv=full_prompt, output_format='json')
            retry_diag = _chan_moi()
            retry_diag['lan_hai'] = True
            retry_pieces: list = []
            async for event in self._mot_lan(retry_argv, retry_pieces, retry_diag):
                failed = failed or event.get('type') == 'error'
                yield event
            if self.tripped:
                return
            answer = ''.join(retry_pieces).strip() or self._vot_chu(retry_diag)
            if not answer:
                # The error message then covers the event types of both attempts.
                retry_diag['loai'] |= set(diag.get('loai') or ())
            if answer:
                print(
                    '[grok] streaming-json gave no text but json on argv did: this build emits '
                    'events Naota does not map yet.',
                    file=sys.stderr,
                )
            diag = retry_diag

        if answer:
            yield {'type': 'final', 'content': answer}
        elif not failed:
            yield {'type': 'error', 'content': self._loi_trong(diag)}

    async def _mot_lan(
        self, args: list, cac_manh: list, chan: dict, xoa_tep: Optional[str] = None
    ) -> AsyncIterator[dict]:
        """Run ONE `grok` process and yield contract events.

        Split from `query` so the retry can reuse it. `chan` collects raw lines, event types,
        exit code and stderr: what `_loi_trong` needs to tell the truth.
        """
        chan['args'] = _flags_for_display(args)
        # Asked for here, inside the turn: the worker thread below has no turn of its own.
        import turn_context

        # A text-only run (a customer's words) has no tools, so it gets no name to call them with.
        turn_key = '' if self.locked else turn_context.issue_key() or ''
        loop = asyncio.get_running_loop()
        inbox: asyncio.Queue = asyncio.Queue()
        finished = object()

        def post(item):
            loop.call_soon_threadsafe(inbox.put_nowait, item)

        threading.Thread(
            target=self._pump,
            args=(args, chan, post, finished, xoa_tep, turn_key),
            name=f'naota-grok-{self.tag}',
            daemon=True,
        ).start()

        import text_breaks

        after_tool = False  # set by a tool call: the next text starts a new paragraph
        while (event := await inbox.get()) is not finished:
            if self.locked:
                import grok_text_only

                self.tripped = grok_text_only.native_step(event)
                if self.tripped:
                    await self._stop_run(chan, inbox, finished)
                    return
            start = len(cac_manh)
            for out in self._doi_su_kien(event, cac_manh, chan):
                after_tool = after_tool or out.get('type') == 'tool_call'
                yield out
            # Non-JSON lines (`_raw`) may be stray logs, so they never reach the live preview.
            if len(cac_manh) <= start or '_raw' in event:
                continue
            if after_tool:
                # Text on either side of a tool call once arrived glued together (2026-11-16).
                text_breaks.break_after_tool(cac_manh, start)
                after_tool = False
            # Piece-by-piece preview only; the answer that counts is the `final` at the end.
            for piece in filter(None, cac_manh[start:]):
                yield {'type': 'delta', 'content': piece}

    @staticmethod
    async def _stop_run(diag: dict, inbox: asyncio.Queue, finished) -> None:
        """End the process and everything it started, then let the reader thread finish."""
        from claude_cli import _kill_tree

        proc = diag.get('proc')
        if proc is not None:
            await asyncio.to_thread(_kill_tree, proc)

        async def drain():
            while await inbox.get() is not finished:
                pass

        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(drain(), 10)

    def _pump(self, argv, diag, post, finished, prompt_path, turn_key='') -> None:
        """Worker thread: run the process, push each stdout line, then one closing marker."""
        proc = None
        watchdog = None
        timed_out = threading.Event()
        try:
            env = _mark_env(_grok_env(self.grok_home), self.tag)
            env.update(self.environment or {})
            # Always set, empty outside a turn: an inherited value must not speak for anyone.
            env[TURN_VARIABLE] = turn_key
            proc = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=self.cwd,
                text=True,
                encoding='utf-8',
                errors='replace',
                bufsize=1,
                creationflags=_no_window(),
                env=env,
                start_new_session=(os.name != 'nt'),
            )
            diag['proc'] = proc
            # Commands that Grok leaves running get followed up once the turn is over.
            with contextlib.suppress(Exception):
                import tien_trinh_nen

                tien_trinh_nen.ghi_nhom(self.tag, proc.pid)

            def kill_when_late():
                # Only a kill gets out: a silent CLI parks this thread in readline(), so a
                # `proc.wait(timeout=...)` further down would never even start.
                still_running = proc.poll() is None
                if still_running:
                    timed_out.set()
                    _quietly(proc.kill)

            cap = self.turn_cap()
            watchdog = threading.Timer(cap, kill_when_late) if cap > 0 else None
            if watchdog is not None:
                watchdog.daemon = True
                watchdog.start()
            for raw_line in iter(proc.stdout.readline, ''):
                line = raw_line.strip()
                if line:
                    _record_line(diag, line)
                    try:
                        post(json.loads(line))
                    except json.JSONDecodeError:
                        # An old build without streaming-json, or a warning on stdout: keep it.
                        post({'_raw': line})
            stderr_text = (_quietly(proc.stderr.read) or '').strip()
            exit_code = proc.wait()
            diag['ma_thoat'] = exit_code
            diag['stderr'] = stderr_text[:1000]
            if timed_out.is_set():
                post({'_exit': -1, '_err': _timeout_text(cap)})
            elif exit_code != 0:
                post({'_exit': exit_code, '_err': stderr_text})
            elif stderr_text:
                # Exit 0 with stderr is not a failure: headless logs go to stderr (RUST_LOG adds
                # more). Keep it in the server log only.
                print(f'[grok stderr] {stderr_text[:2000]}', file=sys.stderr)
        except OSError as exc:
            too_long = getattr(exc, 'errno', None) in (errno.E2BIG, errno.ENAMETOOLONG)
            post({'_exit': -1, '_err': _argv_too_long_text() if too_long else _describe(exc)})
        except Exception as exc:
            post({'_exit': -1, '_err': _describe(exc)})
        finally:
            if watchdog:
                watchdog.cancel()
            if proc:
                _quietly(_terminate_if_running, proc)
            # Removed here, not by the reader: this thread always finishes, even when the tab was
            # closed and nobody drains the queue any more.
            if prompt_path:
                _quietly(os.unlink, prompt_path)
            post(finished)

    # -- when a turn produced no text ------------------------------------------------------
    @staticmethod
    def _vot_chu(chan: dict) -> str:
        """Text salvaged from events `_doi_su_kien` did not recognise.

        Only reached when the normal path came back empty, so nothing is counted twice. A stray
        log line shown by mistake is obvious to the user; an empty box leads nowhere. Fragments
        salvaged during the stream come first (the raw buffer is capped and the answer is at the
        end); re-parsing raw lines serves callers that build `chan` by hand, like
        `kiem_tra_nhanh` with its single JSON object.
        """
        salvaged = [piece for piece in chan.get('vot') or [] if str(piece).strip()]
        if not salvaged:
            kept_lines = list(chan.get('raw') or []) + list(chan.get('duoi') or [])
            # A line that is not JSON reads as None, and None holds no text.
            for parsed in (_quietly(json.loads, line) for line in kept_lines):
                salvaged.extend(_salvage_text(parsed))
        return '\n'.join(salvaged).strip()

    @staticmethod
    def _loi_trong(chan: dict) -> str:
        """Error for a turn with no text, stating what was actually seen.

        "Printed nothing" and "printed a lot Naota could not read" need different fixes, so the
        message tells them apart and shows the first and LAST raw line (the answer, if any, is at
        the end; the first line is always the tool listing).
        """
        lines = _chan_dong(chan)
        count = int(chan.get('so_dong') or 0) or len(lines)
        exit_code = chan.get('ma_thoat')
        if count:
            vi = [
                f'Grok CLI in ra {count} dòng nhưng Naota không nhận ra loại sự kiện nào là câu trả lời'
            ]
            en = [
                f'Grok CLI printed {count} lines but Naota recognized no event type as the answer'
            ]
            types = sorted(t for t in chan.get('loai') or [] if t)
            if types:
                seen = ', '.join(types[:12])
                vi.append(f' (thấy: {seen})')
                en.append(f' (seen: {seen})')
            vi.append('.')
            en.append('.')
            if lines:
                vi.append('\nDòng đầu: ' + lines[0][:250])
                en.append('\nFirst line: ' + lines[0][:250])
            if len(lines) > 1:
                vi.append('\nDòng cuối: ' + lines[-1][:400])
                en.append('\nLast line: ' + lines[-1][:400])
        else:
            vi = [f'Grok CLI chạy xong (mã thoát {exit_code}) nhưng KHÔNG in ra gì cả']
            en = [f'Grok CLI finished (exit code {exit_code}) but printed NOTHING']
            if chan.get('lan_hai'):
                vi.append(', kể cả khi thử lại với prompt đưa thẳng qua dòng lệnh')
                en.append(', even when retried with the prompt passed directly on the command line')
            vi.append(
                '. Thử chạy tay trên máy chủ để xem nó nói gì:\n'
                '`grok -p "chào" --output-format streaming-json`'
            )
            en.append(
                '. Try running it by hand on the server to see what it says:\n'
                '`grok -p "hello" --output-format streaming-json`'
            )
        stderr_text = chan.get('stderr')
        if stderr_text:
            vi.append('\nCLI báo ở stderr: ' + stderr_text[:300])
            en.append('\nCLI stderr: ' + stderr_text[:300])
        flags = chan.get('args')
        if flags:
            vi.append('\nCờ đã truyền: ' + ' '.join(flags))
            en.append('\nFlags passed: ' + ' '.join(flags))
        return localefmt.chu(''.join(vi), ''.join(en))

    # -- event translation -----------------------------------------------------------------
    @staticmethod
    def _lay(event: dict, *names, default=''):
        """First non-empty value among a few plausible key names, else `default`."""
        # The field names are undocumented and change between builds. A wrong guess at a tool
        # label costs only the label; missing the answer text would cost the whole turn.
        return next((event[k] for k in names if event.get(k) not in (None, '')), default)

    def _remember_session(self, event: dict) -> None:
        # The id may ride on several event types; any of them will do for the next `--resume`.
        session = str(self._lay(event, 'sessionId', 'session_id') or '').strip()
        meta = event.get('metadata')
        if not session and isinstance(meta, dict):
            session = str(meta.get('sessionId') or meta.get('session_id') or '').strip()
        if session:
            self.session_id = session

    @staticmethod
    def _exit_events(event: dict) -> list:
        message = str(event.get('_err') or '').strip()
        code = event.get('_exit')
        if code == 0 and not message:
            return []
        if _looks_signed_out(message):
            return [{'type': 'error', 'content': signed_out_text()}]
        message = message or localefmt.chu(
            f'Grok CLI thoát với mã {code}.', f'Grok CLI exited with code {code}.'
        )
        return [{'type': 'error', 'content': message[:1500]}]

    def _doi_su_kien(self, event: dict, pieces: list, diag: Optional[dict] = None) -> list:
        """Translate one Grok NDJSON line into 0..n Naota events."""
        if '_raw' in event:
            pieces.append(str(event['_raw']))
            return []
        if '_exit' in event:
            return self._exit_events(event)

        kind = str(event.get('type') or '')
        if diag is not None and kind:
            seen = diag.setdefault('loai', set())
            if len(seen) < _MAX_EVENT_TYPES:
                seen.add(kind)
        self._remember_session(event)

        if kind == 'text':
            # `data` first: that is the key measured on a real machine. Reading only text/content
            # once turned every correct answer into an empty box.
            pieces.append(str(self._lay(event, 'data', 'text', 'content', 'delta', 'value')))
            return []
        if kind == 'thought':
            return []  # internal reasoning, never part of the answer
        call_id = str(self._lay(event, 'id', 'tool_call_id', 'toolCallId'))
        if kind == 'tool_call':
            return [
                {
                    'type': 'tool_call',
                    'name': str(self._lay(event, 'name', 'tool_name', 'tool')),
                    'id': call_id,
                    'input': self._lay(event, 'input', 'parameters', 'arguments', default={}),
                }
            ]
        if kind == 'tool_call_update':
            state = str(self._lay(event, 'status', 'state'))
            if state not in _DONE_STATUSES:
                return []  # progress of a running tool, not its result
            output = str(self._lay(event, 'output', 'result', 'content'))
            return [
                {'type': 'tool_result', 'id': call_id, 'status': state, 'content': output[:2000]}
            ]
        usage = event.get('usage')
        if kind == 'usage':
            # The real stream nests the numbers: {"type":"usage","usage":{...}}.
            return [self._usage(usage if isinstance(usage, dict) else event)]
        if kind == 'end':
            events = [self._usage(usage)] if isinstance(usage, dict) else []
            # Some builds put the whole answer in the end event. It goes to the salvage pile, used
            # only if no `text` events came.
            _keep_salvage(diag, event)
            reason = str(self._lay(event, 'stopReason', 'stop_reason'))
            if reason in ('error', 'max_turns'):
                detail = str(self._lay(event, 'error', 'message'))
                events.append(
                    {
                        'type': 'error',
                        'content': detail
                        or localefmt.chu(
                            f'Grok CLI kết thúc sớm ({reason}).',
                            f'Grok CLI ended early ({reason}).',
                        ),
                    }
                )
            return events
        if kind == 'error':
            detail = str(self._lay(event, 'message', 'error', 'content'))
            return [
                {
                    'type': 'error',
                    'content': detail or localefmt.chu('Grok CLI lỗi.', 'Grok CLI error.'),
                }
            ]
        # Unknown type: never treated as the answer on the main path (every turn would carry junk),
        # but its text is salvaged now, while the line is at hand. The raw buffer is capped and the
        # answer sits at the end, exactly where an older cap cut it off.
        _keep_salvage(diag, event)
        return []

    @staticmethod
    def _usage(numbers: dict) -> dict:
        """Token counts of a turn, read under the measured key names and a few older guesses."""
        # Measured: {"input_tokens":9028,"output_tokens":54,"cache_read_input_tokens":4352,
        # "reasoning_tokens":32,"total_tokens":13434}

        def pick(*keys):
            return next((numbers.get(k) for k in keys if numbers.get(k)), 0)

        tokens_in = int(pick('input_tokens', 'input', 'inputTokens'))
        tokens_out = int(pick('output_tokens', 'output', 'outputTokens'))
        cached = int(pick('cache_read_input_tokens', 'cache_read', 'cacheRead', 'cached'))
        total = int(pick('total_tokens', 'total') or (tokens_in + tokens_out))
        return {
            'type': 'usage',
            'input_tokens': tokens_in,
            'output_tokens': tokens_out,
            'total_tokens': total,
            'cached': cached,
        }


def _write_prompt_file(text: str) -> Optional[str]:
    """Put the prompt in a temp file for `--prompt-file`; None when that fails."""

    def write() -> str:
        handle, path = tempfile.mkstemp(prefix='naota-grok-', suffix='.txt')
        with os.fdopen(handle, 'w', encoding='utf-8') as out:
            out.write(text)
        return path

    return _quietly(write)


def _record_line(diag: dict, line: str) -> None:
    diag['so_dong'] += 1
    # The head fills up first; after that the tail deque keeps only the latest lines.
    head_full = len(diag['raw']) >= _CHAN_DAU_TOI_DA
    diag['duoi' if head_full else 'raw'].append(line[:1000])


def _terminate_if_running(proc) -> None:
    exited = proc.poll() is not None
    if not exited:
        proc.terminate()


def _describe(exc: BaseException) -> str:
    return f'{type(exc).__name__}: {exc}'


def _timeout_text(cap: float) -> str:
    seconds = int(cap)
    return localefmt.chu(
        f'Grok CLI chạy quá {seconds}s nên bị cắt. Nếu việc thật sự dài thì nâng biến môi '
        'trường NAOTA_GROK_TIMEOUT, hoặc đặt 0 để bỏ trần.',
        f'Grok CLI ran over {seconds}s and was cut off. If the job really is long, raise the '
        'environment variable NAOTA_GROK_TIMEOUT, or set it to 0 for no cap.',
    )


def _argv_too_long_text() -> str:
    # Only on builds without --prompt-file, where the prompt falls back to argv: there is no other
    # route, so say what the user can do instead of "Argument list too long".
    return localefmt.chu(
        'Hội thoại đã quá dài so với trần dòng lệnh của hệ điều hành, mà bản '
        'Grok CLI trên máy này chưa có `--prompt-file` để đi đường khác. '
        'Nâng cấp Grok CLI (' + lenh_cai() + ') hoặc mở một hội thoại mới.',
        "The conversation is longer than the operating system's command-line limit, and the "
        'Grok CLI on this machine has no `--prompt-file` to take another route. '
        'Upgrade Grok CLI (' + lenh_cai() + ') or start a new conversation.',
    )


# ----------------------------------------------------------------------------------------------
def kiem_tra_nhanh(timeout: float = 30.0) -> dict:
    """Run one tiny real turn to learn whether the CLI and the sign-in actually work.

    auth.json survives an expired token with a broken refresh, and Grok Build access belongs to
    the PLAN, not the binary, so "can it chat" is only answered by chatting.
    """
    binary = find_grok_cli()
    if not binary:
        return {'ok': False, 'error': _not_installed_text()}
    argv = [binary, *permission_cho_mode('suggest')]
    if co_co('--output-format'):
        argv.extend(['--output-format', 'json'])
    if co_co('--no-auto-update'):
        argv.append('--no-auto-update')
    argv.extend(['-p', 'Trả lời đúng một chữ: ok'])
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
            creationflags=_no_window(),
            env=_grok_env(),
            cwd=str(Path.home()),
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        late = localefmt.chu('Grok CLI không trả lời kịp.', 'Grok CLI did not answer in time.')
        return {'ok': False, 'error': late}
    except Exception as exc:
        return {'ok': False, 'error': _describe(exc)}
    if done.returncode != 0:
        return {'ok': False, 'error': _quick_check_error(done)}
    printed = (done.stdout or '').strip()
    try:
        parsed = json.loads(printed or '{}')
    except json.JSONDecodeError:
        # Not JSON but some text: an old build without --output-format. It still works.
        if printed:
            return {'ok': True, 'reply': printed[:200]}
        return {
            'ok': False,
            'error': localefmt.chu(
                'Grok CLI thoát 0 nhưng không in ra gì cả. Thử chạy tay trên máy chủ: '
                '`grok -p "chào" --output-format json`',
                'Grok CLI exited 0 but printed nothing. Try running it by hand on the server: '
                '`grok -p "hello" --output-format json`',
            ),
        }
    # A different JSON shape: salvage before giving up, and when giving up show the raw output
    # instead of reporting "usable" while chats come back empty.
    reply = str(parsed.get('text') or parsed.get('response') or '').strip()
    reply = reply or GrokCLI._vot_chu({'raw': [printed]}).strip()
    if reply:
        return {'ok': True, 'reply': reply[:200]}
    return {
        'ok': False,
        'error': localefmt.chu(
            'Grok CLI chạy xong nhưng Naota không đọc ra câu trả lời trong thứ nó in ra. '
            'Nguyên văn: ' + printed[:300],
            'Grok CLI finished but Naota could not read an answer from its output. '
            'Raw output: ' + printed[:300],
        ),
    }


def _quick_check_error(done) -> str:
    said = (done.stderr or done.stdout or '').strip()
    lowered = said.lower()
    if _looks_signed_out(said):
        said = localefmt.chu(
            'Chưa đăng nhập. Bấm "Đăng nhập" trên thẻ này, hoặc chạy `grok login --device-auth`.',
            'Not signed in. Click "Sign in" on this card, or run `grok login --device-auth`.',
        )
    elif any(s in lowered for s in ('subscription', 'not eligible', 'forbidden')):
        said = localefmt.chu(
            'Tài khoản đăng nhập không có quyền dùng Grok Build. Nó đi kèm gói SuperGrok '
            'hoặc X Premium+, không phải cứ có API key là chạy được.',
            'The signed-in account has no access to Grok Build. It comes with a SuperGrok '
            'or X Premium+ plan; an API key alone is not enough.',
        )
    return said[:400] or localefmt.chu(
        f'Thoát mã {done.returncode}', f'Exit code {done.returncode}'
    )
