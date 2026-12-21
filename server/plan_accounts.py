"""Several accounts behind one subscription plan card (ChatGPT via Codex, Grok Build, Claude Code, Antigravity).

Spec: model-routing-spec sections 2.2 and 6.3.

Account 1 ("main") is just the login the machine already holds in `~/.codex`, `~/.grok` or `~/.claude`. None of it
moves, so a machine with one account behaves exactly as it did before this module. Each extra account gets a private
config folder at `STATE_DIR/accounts/<id>/<kind>/`; a run on that account sends the CLI there through `CODEX_HOME`,
`GROK_HOME` or `CLAUDE_CONFIG_DIR`, and the CLI keeps and refreshes its own login inside it.

Accounts are tried in order. The first one that is switched on, signed in and not resting runs. When its quota runs
out it rests (model_routing.mark_rest) and the next one takes over; once the rest is over it is back at the front. A
card uses up all its accounts before the next card in the usage order is tried. Chat turns, background work, team
turns and workflow steps all pick this way. (Team turns and workflow steps only since 10/11/2026: until then they
always used account 1, so a team kept answering "You've hit your weekly limit" while another account on the same card
still had quota.) The ChatGPT model list asks that same account (`current`), so the model picker shows what the
answering account can really use.

What an extra account does not cover, as the guide also says: the plan usage meters, image generation and the ChatGPT
paths over plain HTTP (chat without tools, bots) stay on account 1. ChatGPT Live calls do rotate, because every account
gets its own Codex app-server (codex_realtime) and a call that runs dry rests that account. A conversation that moves to
another account cannot resume the old account's CLI thread, so that turn starts a new thread and rebuilds the history
(the usual resume fallback).
"""

import json
import os
import shutil
import sys
import time
from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path

import config as cfgmod
import model_routing
import plan_ban

MAIN = 'main'
# Provider id -> the CLI family whose config folder an account owns.
KIND = {
    'openai-oauth': 'codex',
    'grok-cli': 'grok',
    'anthropic-cli': 'claude',
    'antigravity-cli': 'agy',
}
# CLI family -> the environment variable that relocates its config folder.
ENV = {'codex': 'CODEX_HOME', 'grok': 'GROK_HOME', 'claude': 'CLAUDE_CONFIG_DIR', 'agy': 'HOME'}
# Account 1's folder name under the user's home, per CLI family (agy uses the home itself).
_DEFAULT_FOLDER = {'codex': '.codex', 'grok': '.grok', 'claude': '.claude'}

# Antigravity rotation. `agy` usually keeps one Google login per machine in the OS keyring, so an extra account cannot
# simply get its own folder. On Linux, GEMINI_FORCE_FILE_STORAGE=true makes it write the token to a file under its HOME
# instead (~/.gemini/antigravity-cli/), which is what community multi-account tools for agy rely on. An extra account
# therefore runs `agy` with its own HOME plus that variable. macOS and Windows still allow one keyring login per
# machine, so the card offers extra Google accounts only on Linux (VPS, Docker). This was NOT tried against a real
# `agy` here (no binary was at hand when it was written); the owner checks it on a VPS first.
AGY_FILE_STORAGE = 'GEMINI_FORCE_FILE_STORAGE'
_AGY_TOKEN_SUBDIR = ('.gemini', 'antigravity-cli')

# Copied from account 1 into an extra account before each run, so both share the same configuration and MCP servers:
# Codex `config.toml` and Naota's hub profile, Grok `config.toml`, Claude `settings.json`, and the MCP files agy reads
# from HOME (Naota's hub). Logins and history are never among them.
_COPIED_FROM_MAIN = {
    'codex': ('*.toml',),
    'grok': ('config.toml',),
    'claude': ('settings.json',),
    'agy': ('.gemini/config/mcp_config.json', '.gemini/antigravity-cli/mcp_config.json'),
}
# Login files, never copied from one account to another.
_LOGIN_FILES = ('auth.json', '.credentials.json')
# Claude Code keeps user-scope MCP servers (`--scope user`) in `.claude.json`, NEXT TO the config folder and together
# with the login's account data; only its `mcpServers` entry is carried over (_share_claude_mcp).
_SIGNED_IN_MARK = '.naota-signed-in'
# Since 2026-11-22 (the owner asked for it) an extra Claude account signs in with a long-lived `claude setup-token`
# token, as account 1 can (claude_auth.TOKEN), so its login never runs out in the middle of work. The token is kept
# encrypted in the account's own folder and goes away with it when the account is removed.
_CLAUDE_TOKEN = '.naota-claude-token.json'


def _kind(provider: str) -> str:
    return KIND[provider]


def available(provider: str) -> bool:
    """Whether this machine can keep extra accounts for the card. Only Antigravity is restricted (Linux only, see
    AGY_FILE_STORAGE); all other plan cards work anywhere."""
    if provider != 'antigravity-cli':
        return provider in KIND
    return sys.platform.startswith('linux')


def supported(provider: str) -> bool:
    return available(provider) if provider in KIND else False


def _home_dir() -> Path:
    home_variable = 'USERPROFILE' if os.name == 'nt' else 'HOME'
    configured = os.environ.get(home_variable)
    return Path(configured) if configured else Path.home()


def default_home(provider: str) -> Path:
    """Account 1's folder: where the CLI already keeps the machine's own login."""
    kind = _kind(provider)
    moved_to = (os.environ.get(ENV[kind]) or '').strip()
    if moved_to:
        return Path(moved_to).expanduser()
    user_home = _home_dir()
    return user_home if kind == 'agy' else user_home / _DEFAULT_FOLDER.get(kind, '.claude')


def root() -> Path:
    return Path(cfgmod.STATE_DIR) / 'accounts'


def _safe_id(account_id: str) -> str:
    kept = [char for char in str(account_id) if char.isalnum() or char in '_-']
    return ''.join(kept)[:40]


def home(provider: str, account_id: str, create: bool = True) -> Path | None:
    """An extra account's config folder; None for account 1, which keeps the CLI's own default."""
    extra = supported(provider) and account_id and account_id != MAIN
    folder_name = _safe_id(account_id) if extra else ''
    if not folder_name:
        return None
    folder = root() / folder_name / _kind(provider)
    made = not create or _make_private_folder(folder)
    return folder if made else None


def _make_private_folder(folder: Path) -> bool:
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    _owner_only(folder)
    return True


def _owner_only(folder: Path) -> None:
    """Limit an account folder, and the folders above it up to `root()`, to the user Naota runs as.

    The folder carries that account's login (a Codex `auth.json`, a Google token file) and `mkdir` leaves it open to
    every user of the machine. Windows has no such permission bits, so nothing happens there. Best effort."""
    if os.name == 'nt':
        return
    accounts_root = root()
    for target in (folder, folder.parent, accounts_root):
        with suppress(OSError):
            if target == accounts_root or accounts_root in target.parents:
                os.chmod(target, 0o700)


def _extra_kind(provider: str, folder) -> str | None:
    """The CLI family when `folder` belongs to an extra account on a supported card, else None (account 1)."""
    if folder and supported(provider):
        return _kind(provider)
    return None


def env_for(provider: str, folder) -> dict:
    """Variables that point the CLI at an account's folder; {} for account 1."""
    kind = _extra_kind(provider, folder)
    if kind == 'agy':
        return {'HOME': str(folder), AGY_FILE_STORAGE: 'true'}
    return {} if kind is None else {ENV[kind]: str(folder)}


def _copy_if_newer(source: Path, target: Path) -> None:
    # When the folder cannot be created that raises first, so nothing gets copied.
    with suppress(OSError):
        target.parent.mkdir(parents=True, exist_ok=True)
        stale = not target.exists() or source.stat().st_mtime > target.stat().st_mtime
        if stale:
            shutil.copy2(source, target)


def _shared_files(main_home: Path, pattern: str) -> list[Path]:
    with suppress(OSError):
        return [
            match
            for match in main_home.glob(pattern)
            if match.is_file() and match.name not in _LOGIN_FILES
        ]
    return []


def prepare(provider: str, folder) -> None:
    """Copy account 1's shared settings into an extra account's folder whenever they are newer. Best effort."""
    kind = _extra_kind(provider, folder)
    if kind is None:
        return
    main_home = default_home(provider)
    destination = Path(folder)
    for pattern in _COPIED_FROM_MAIN[kind]:
        for source in _shared_files(main_home, pattern):
            # agy's files keep their place under HOME; the other folders are flat.
            relative = source.relative_to(main_home) if kind == 'agy' else source.name
            _copy_if_newer(source, destination / relative)
    if kind == 'claude':
        _share_claude_mcp(main_home, destination)


def _json_dict(path: Path):
    """The JSON object at `path`; None when the file is missing, unreadable, not JSON, or holds something other than
    an object. An empty document (null, 0, "") counts as {}."""
    try:
        parsed = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if isinstance(parsed, dict):
        return parsed
    return None if parsed else {}


def _share_claude_mcp(src_home: Path, folder: Path) -> None:
    """Copy account 1's user-scope MCP servers into an extra Claude account's `.claude.json`, leaving the rest of that
    file (the account's own data) untouched. Best effort."""
    beside_settings = src_home / '.claude.json'
    origin = beside_settings if beside_settings.is_file() else src_home.parent / '.claude.json'
    servers = (_json_dict(origin) or {}).get('mcpServers')
    if not isinstance(servers, dict):
        return
    target = folder / '.claude.json'
    with suppress(OSError, ValueError):
        existing = json.loads(target.read_text(encoding='utf-8')) if target.is_file() else {}
        if not isinstance(existing, dict) or existing.get('mcpServers') == servers:
            return
        existing['mcpServers'] = servers
        target.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding='utf-8')


def mark_signed_in(provider: str, folder) -> None:
    """Record that Naota saw this account finish signing in. Claude on macOS needs it: the token sits in the Keychain
    and nothing in the folder reveals the login."""
    if folder:
        note = json.dumps({'provider': provider, 'at': time.time()})
        with suppress(OSError):
            (Path(folder) / _SIGNED_IN_MARK).write_text(note, encoding='utf-8')


def claude_token(folder) -> str:
    """The long-lived token an extra Claude account signed in with; "" when there is none or it is unreadable."""
    stored = _json_dict(Path(folder) / _CLAUDE_TOKEN) if folder else None
    if stored is None:
        return ''
    import secrets_store

    try:
        plain = secrets_store.decrypt(stored.get('token') or '')
    except (OSError, ValueError, AttributeError):
        return ''
    return str(plain or '').strip()


def save_claude_token(folder, token: str) -> bool:
    """Keep an extra Claude account's token in its folder, encrypted and readable by this user only. True when it
    worked."""
    if not (folder and token):
        return False
    import secrets_store

    destination = Path(folder) / _CLAUDE_TOKEN
    temporary = destination.with_name(f'{destination.name}.tmp')
    try:
        sealed = secrets_store.encrypt(str(token).strip())
        temporary.write_text(
            json.dumps({'token': sealed, 'at': int(time.time())}), encoding='utf-8'
        )
        with suppress(OSError):
            os.chmod(temporary, 0o600)
        os.replace(temporary, destination)
    except OSError:
        return False
    return True


def claude_token_info(folder, now: float | None = None) -> dict:
    """What the card shows about an extra account's token (never the token): that it is set, and when it expires."""
    if not claude_token(folder):
        return {}
    stored = _json_dict(Path(folder) / _CLAUDE_TOKEN) or {}
    try:
        saved_at = float(stored.get('at') or 0)
    except ValueError:
        saved_at = 0.0
    import claude_auth

    if not saved_at:
        return {'token_set': True}
    moment = time.time() if now is None else now
    expires = saved_at + claude_auth.TOKEN_DAYS * 86400
    return {
        'token_set': True,
        'token_expires_at': int(expires),
        'token_days_left': claude_auth.token_days_left(expires, moment),
        'token_expired': expires <= moment,
    }


def _codex_signed_in(folder: Path) -> bool:
    tokens = (_json_dict(folder / 'auth.json') or {}).get('tokens') or {}
    return isinstance(tokens, dict) and bool(
        tokens.get('access_token') or tokens.get('refresh_token')
    )


def _grok_signed_in(folder: Path) -> bool:
    with suppress(Exception):
        import grok_cli

        return bool(grok_cli.auth_status(home=folder).get('connected'))
    return False


def _claude_signed_in(folder: Path) -> bool:
    has_login = bool(claude_token(folder)) or (folder / '.credentials.json').exists()
    # Only macOS hides the Claude token in the Keychain, out of reach of any file. Elsewhere a missing credentials file
    # means the account is signed out, whatever Naota recorded before.
    return has_login or (sys.platform == 'darwin' and (folder / _SIGNED_IN_MARK).exists())


def _folder_on_disk(provider: str, account_id: str) -> Path | None:
    """An extra account's folder once it exists; None for account 1 or a folder never created."""
    existing = home(provider, account_id, create=False)
    if existing is None or not existing.exists():
        return None
    return existing


def _agy_signed_in(folder: Path) -> bool:
    return agy_token_file(folder) is not None


_SIGN_IN_CHECKS = {
    'codex': _codex_signed_in,
    'grok': _grok_signed_in,
    'agy': _agy_signed_in,
    'claude': _claude_signed_in,
}


def signed_in(provider: str, account_id: str) -> bool:
    """Whether an account can run. Account 1 always does: its own card already says when it cannot."""
    if account_id == MAIN:
        return True
    folder = _folder_on_disk(provider, account_id)
    if folder is None:
        return False
    return _SIGN_IN_CHECKS[_kind(provider)](folder)


def agy_token_file(folder) -> Path | None:
    """Where an extra Antigravity account stores its Google token (file storage mode); None if nowhere."""
    token_dir = Path(folder).joinpath(*_AGY_TOKEN_SUBDIR)
    try:
        return next(
            (
                item
                for item in token_dir.iterdir()
                if item.is_file() and 'token' in item.name.lower()
            ),
            None,
        )
    except OSError:
        return None


def _entry(account: dict, account_id: str) -> dict:
    label = str(account.get('label') or '')[:60]
    return {'id': account_id, 'label': label, 'enabled': account.get('enabled') is not False}


def _main_entry() -> dict:
    return {'id': MAIN, 'label': '', 'enabled': True}


def _first_of_each(rows, wanted=lambda account_id: True) -> dict:
    """Clean entries by id, in order. A row is skipped when it is not a dict, has no id, repeats an id seen before, or
    has an id `wanted` refuses."""
    kept: dict = {}
    for row in rows:
        row_id = str(row.get('id') or '') if isinstance(row, dict) else ''
        if not row_id or row_id in kept or not wanted(row_id):
            continue
        kept[row_id] = _entry(row, row_id)
    return kept


def accounts(m: dict, provider: str) -> list[dict]:
    """[{'id', 'label', 'enabled'}] in the owner's order. Account 1 is always there, even before any list is saved."""
    saved_rows = ((m or {}).get('accounts') or {}).get(provider) or []
    by_id = _first_of_each(saved_rows)
    ordered = list(by_id.values())
    return ordered if MAIN in by_id else [_main_entry(), *ordered]


def _ready(provider: str, account: dict, now) -> bool:
    if not account['enabled']:
        return False
    if model_routing.resting_until(provider, account['id'], now):
        return False
    return bool(signed_in(provider, account['id']))


def usable(m: dict, provider: str, now: float | None = None) -> list[dict]:
    # A card with an account the provider has locked waits for the owner as a whole (plan_ban).
    card_paused = plan_ban.paused(provider)
    if card_paused:
        return []
    return [account for account in accounts(m, provider) if _ready(provider, account, now)]


def has_extra(m: dict, provider: str) -> bool:
    return any(entry['id'] != MAIN for entry in accounts(m, provider))


def pick(m: dict, provider: str) -> dict | None:
    """The account a run should use now, or None when none can run (all off, resting or signed out)."""
    return next(iter(usable(m, provider)), None)


def fallback(m: dict, provider: str) -> dict | None:
    """What runs when no account is usable: the first account switched on and signed in, even if it is resting (the
    provider then reports the quota itself). An account the owner switched off is never picked; None when all are off.

    While the card is paused because the provider locked one of its accounts (plan_ban), the answer is that LOCKED
    account. A caller that runs the card anyway (the last card left for a chat turn, a lone background link, a voice
    call) is then refused by the provider again, instead of landing on a healthy account of the card such as the
    owner's main one."""
    locked = plan_ban.locked(provider)
    if locked:
        candidates = (entry for entry in accounts(m, provider) if entry['id'] in locked)
    else:
        candidates = (
            entry
            for entry in accounts(m, provider)
            if entry['enabled'] and signed_in(provider, entry['id'])
        )
    return next(candidates, None)


def save(m: dict, provider: str, items: list, removed: Iterable | None = None) -> None:
    """Store the account list (order, label, on/off).

    Only accounts named in `removed` are deleted, along with their login folder. An account that is simply missing from
    `items` (say a page drawn before that account signed in) stays and goes to the end. Account 1 is never removed."""
    before = accounts(m, provider)
    known_ids = {entry['id'] for entry in before}
    deleted = {str(item) for item in (removed or []) if str(item) != MAIN} & known_ids
    keep_ids = known_ids - deleted
    chosen = _first_of_each(items or [], lambda account_id: account_id in keep_ids)
    ordered = list(chosen.values())
    if MAIN not in chosen:
        main_before = next((dict(entry) for entry in before if entry['id'] == MAIN), None)
        ordered.insert(0, main_before or _main_entry())
    placed = set(chosen) | {MAIN}
    # Missing from a stale page without being deleted: it stays.
    ordered += [
        dict(entry) for entry in before if entry['id'] not in placed and entry['id'] not in deleted
    ]
    m.setdefault('accounts', {})[provider] = ordered
    for account_id in deleted:
        remove_folder(provider, account_id)
        model_routing.clear_rest(provider, account_id)
    # A locked account that is now off or gone stops holding the card back (plan_ban).
    turned_off = [entry['id'] for entry in ordered if not entry['enabled']]
    plan_ban.forget(provider, turned_off + sorted(deleted))


def add(m: dict, provider: str, account_id: str, label: str = '') -> None:
    """Append an account that has just signed in at the END of the card's list (spec 2.2.6)."""
    current_list = accounts(m, provider)
    if account_id in (entry['id'] for entry in current_list):
        return
    current_list.append({'id': account_id, 'label': str(label or '')[:60], 'enabled': True})
    m.setdefault('accounts', {})[provider] = current_list


def remove_folder(provider: str, account_id: str) -> None:
    kind_folder = home(provider, account_id, create=False)
    if not kind_folder:
        return
    # When the kind kind_folder sits right under `accounts/<id>`, that whole kind_folder goes.
    doomed = kind_folder.parent if kind_folder.parent.parent == root() else kind_folder
    with suppress(OSError):
        shutil.rmtree(doomed, ignore_errors=True)


def _claude_email(folder: Path, plan_limits) -> str | None:
    # Claude Code caches this login's profile in `.claude.json`; no token is kept there.
    for candidate in plan_limits._file_claude_json(folder):
        stored = _json_dict(candidate)
        if stored is None:
            continue
        profile = stored.get('oauthAccount') or {}
        if isinstance(profile, dict) and profile.get('emailAddress'):
            return str(profile['emailAddress']).strip()[:120]
    return None


def _claude_identity(folder: Path, found: dict, plan_limits) -> None:
    email = _claude_email(folder, plan_limits)
    if email is not None:
        found['email'] = email
    found['plan'] = plan_limits.ten_goi_claude(folder, found['email'])


def _codex_identity(folder: Path, found: dict, plan_limits) -> None:
    import openai_oauth

    auth = json.loads((folder / 'auth.json').read_text(encoding='utf-8')) or {}
    id_token = str((auth.get('tokens') or {}).get('id_token') or '')
    claims = openai_oauth._decode_jwt_claims(id_token)
    found['email'] = str(claims.get('email') or '').strip()[:120]
    openai_claims = claims.get('https://api.openai.com/auth') or {}
    found['plan'] = plan_limits.ten_goi(str(openai_claims.get('chatgpt_plan_type') or ''), 'codex')


def _grok_identity(folder: Path, found: dict, plan_limits) -> None:
    import grok_cli

    reported = grok_cli.auth_status(home=folder)
    found['email'] = str(reported.get('account') or '').strip()[:120]
    found['plan'] = plan_limits.ten_goi(str(reported.get('plan') or ''), 'grok')


_IDENTITY_READERS = {'claude': _claude_identity, 'codex': _codex_identity, 'grok': _grok_identity}


def identity(provider: str, account_id: str) -> dict:
    """{'email', 'plan'} of an EXTRA account, as its CLI wrote them into its folder ("" where not known).

    The card's status line names the account running now. It used to show account 1's e-mail and plan whichever account
    ran, so a card running on a Max account still read "Pro" (owner's video, 10/11/2026). Account 1 is the card's own
    login, which the card reads already, so it gets {}. No CLI is launched and nothing is guessed."""
    if account_id == MAIN:
        return {}
    found = {'email': '', 'plan': ''}
    folder = _folder_on_disk(provider, account_id)
    if folder is not None:
        try:
            import plan_limits

            reader = _IDENTITY_READERS.get(_kind(provider))
            if reader is not None:
                reader(folder, found, plan_limits)
        except Exception as e:  # noqa: BLE001 - without a name the status line is merely shorter
            print(f'[plan accounts] identity {provider}: {type(e).__name__}: {e}', file=sys.stderr)
    return found


def _main_claude_token_dates() -> dict:
    """Token dates of Claude account 1, from the card's own long-lived token; {} when it runs some other way."""
    try:
        import claude_auth

        if claude_auth.che_do() != claude_auth.TOKEN:
            return {}
        details = claude_auth.token_info()
        if details.get('set') and details.get('expires_at'):
            return {
                'token_set': True,
                'token_expires_at': details['expires_at'],
                'token_days_left': details.get('days_left', 0),
                'token_expired': bool(details.get('expired')),
            }
        return {}
    except Exception:  # noqa: BLE001
        return {}


def _view_row(provider: str, account: dict, locked) -> dict:
    account_id = account['id']
    row = dict(
        id=account_id,
        label=account['label'],
        enabled=account['enabled'],
        main=account_id == MAIN,
        signed_in=signed_in(provider, account_id),
        resting_until=model_routing.resting_until(provider, account_id),
        locked=account_id in locked,
    )
    if row['signed_in']:
        row.update(identity(provider, account_id))
    if KIND.get(provider) == 'claude':
        if account_id == MAIN:
            row.update(_main_claude_token_dates())
        else:
            row.update(claude_token_info(home(provider, account_id, create=False)))
    return row


def view(m: dict, provider: str) -> list[dict]:
    """Rows the Models page draws for a plan card's accounts. `locked`: the provider has locked it (plan_ban)."""
    locked = plan_ban.locked(provider)
    return [_view_row(provider, account, locked) for account in accounts(m, provider)]


# ---------------------------------------------------------------- pointing engines at an account


def in_use(provider: str) -> bool:
    """Whether the account list drives this provider's runs at the moment. False for Claude Code on an Anthropic API
    key: the key pays, so there is no plan account to pick or move on to."""
    if not supported(provider):
        return False
    if provider != 'anthropic-cli':
        return True
    try:
        import claude_auth

        key_pays = claude_auth.che_do() == claude_auth.API_KEY
    except Exception:  # noqa: BLE001 - unknown mode: the plan list stays in charge
        key_pays = False
    return not key_pays


def current(m: dict, provider: str) -> str:
    """Id of the account a run on this provider uses now. MAIN when account 1 runs, when the card has no extra
    account, or when nothing can run (the turn then shows the provider's own error, as before).

    `apply` points engines at this account and the ChatGPT model list asks the same one, so the picker always shows the
    models of the account that will answer. The list used to come from account 1 every time: with a Free account 1
    switched off and a Plus account on, the picker offered 3 models while turns ran on Plus."""
    if not in_use(provider) or not has_extra(m, provider):
        return MAIN
    chosen = pick(m, provider) or fallback(m, provider)
    return MAIN if not chosen else chosen['id']


def _folder_for(provider: str, account_id: str):
    if account_id == MAIN:
        return None
    return home(provider, account_id)


def run_env(m: dict, provider: str) -> tuple:
    """(account id, environment) for a CLI launched directly (a model list, say) on the account that runs now
    (`current`). The variables point the CLI at that account's account_folder; {} for account 1, which runs as is."""
    running_id = current(m or {}, provider)
    account_folder = _folder_for(provider, running_id)
    prepare(provider, account_folder)
    return running_id, env_for(provider, account_folder)


def apply(engine, provider: str, m: dict):
    """Point an engine at the account that should run now and return its id (see `current`)."""
    if engine is None or not in_use(provider):
        return MAIN
    running_id = current(m, provider)
    use(engine, provider, running_id)
    return running_id


def _with_claude_account(env: dict, config_dir: str, own_token: str) -> dict:
    # The CLI reads CLAUDE_CODE_OAUTH_TOKEN before its config folder, so account 1's long-lived token
    # (claude_auth.TOKEN) would run every extra account on account 1's plan; only the account's own token may stay.
    adjusted = {key: value for key, value in env.items() if key != 'CLAUDE_CODE_OAUTH_TOKEN'}
    adjusted['CLAUDE_CONFIG_DIR'] = config_dir
    if own_token:
        adjusted['CLAUDE_CODE_OAUTH_TOKEN'] = own_token
    return adjusted


def claude_env(m: dict, base_env: dict) -> dict:
    """Environment for a `claude` process that builds its own SDK options (a voice call, for example), on the Claude
    account that should run now.

    For account 1 it is `base_env` as given (which already holds claude_auth.env_cho_cli()). An extra account gets its
    own config account_folder and its own long-lived token, never account 1's: once, with account 1 switched off, a voice call
    still ran on it."""
    account_folder = _folder_for('anthropic-cli', current(m or {}, 'anthropic-cli'))
    if not account_folder:
        return base_env
    return _with_claude_account(base_env, str(account_folder), claude_token(account_folder))


_ENGINE_HOME_FIELD = {'codex': 'codex_home', 'grok': 'grok_home', 'agy': 'agy_home'}


def use(engine, provider: str, account_id: str):
    """Point `engine` at one given account. Background work makes one link per account through this."""
    account_folder = home(provider, account_id)
    prepare(provider, account_folder)
    engine.account_provider = provider
    engine.account_id = account_id
    field = _ENGINE_HOME_FIELD.get(_kind(provider))
    if field is not None:
        setattr(engine, field, str(account_folder) if account_folder else None)
    else:
        _claude_use(engine, account_folder)
        _claude_drop_foreign_thread(engine, account_folder)
    return engine


_SESSION_ID_CHARS = frozenset('0123456789abcdefABCDEF-')


def _claude_thread_in(folder: Path, session_id: str) -> bool:
    """Whether a Claude config folder holds the transcript of `session_id` (projects/<cwd>/<id>.jsonl)."""
    transcripts = Path(folder, 'projects')
    try:
        return any(transcripts.glob(f'*/{session_id}.jsonl'))
    except OSError:
        return False


def _all_claude_folders() -> list[Path]:
    folders = [default_home('anthropic-cli')]
    with suppress(OSError):
        extra_folders = [child / 'claude' for child in root().iterdir() if child.is_dir()]
        folders.extend(extra_folders)
    return folders


def _own_claude_folder(folder) -> Path:
    return Path(folder) if folder else default_home('anthropic-cli')


def claude_thread_owner(session_id: str, folder=None):
    """The account folder that holds a Claude thread: `folder` itself if it does (None meaning account 1), the one
    other account's folder that does, or "" when none has it (Claude Code reports that itself)."""
    thread = str(session_id or '')
    well_formed = 0 < len(thread) <= 80 and _SESSION_ID_CHARS.issuperset(thread)
    if not well_formed:
        return ''
    mine = _own_claude_folder(folder)
    if _claude_thread_in(mine, thread):
        return mine
    others = (other for other in _all_claude_folders() if other != mine)
    return next((other for other in others if _claude_thread_in(other, thread)), '')


def _claude_drop_foreign_thread(engine, folder) -> None:
    """Stop a chat that moved to another Claude account from resuming the thread of the account it was on.

    Claude Code saves a thread in the config folder of the account that wrote it, so `--resume` from another account
    finds nothing and exits with code 1 at once. That happened when account 1 ran out and the chat moved to account 2:
    every turn died with "SDK engine: ProcessError: Command failed with exit code 1". Clearing the id here sends the
    turn down the normal "no thread" path, which seeds a new thread from the saved history. The id is cleared only on
    firm evidence: the transcript is in another account's folder and not in this one."""
    thread = getattr(engine, 'session_id', None)
    if not thread:
        return
    try:
        holder = claude_thread_owner(thread, folder)
        if not holder or holder == _own_claude_folder(folder):
            return
        engine.session_id = None
        print(
            f'[plan accounts] claude: thread {str(thread)[:8]} belongs to another account, priming a new one',
            file=sys.stderr,
        )
    except Exception as e:  # noqa: BLE001 - choosing an account must never block a turn
        print(f'[plan accounts] claude thread check: {type(e).__name__}: {e}', file=sys.stderr)


def _claude_use(engine, account_folder) -> None:
    """Point a Claude engine at an account.

    Claude runs through claude-agent-sdk, which builds fresh options for each run, so the account's folder must reach
    the environment the SDK hands to the `claude` process. The engine file is pinned (improvement profile) and stays
    unedited; the options it builds are wrapped here instead. An extra account that signed in with a long-lived token
    gets that token, never account 1's."""
    engine.claude_config_dir = str(account_folder) if account_folder else None
    engine.claude_account_token = claude_token(account_folder) if account_folder else ''
    # One wrapper PER INSTANCE. Background work clones the chat's engine (copy.copy) for a second account, and the
    # clone must build options from its own attributes, not through the original's closure.
    if getattr(engine, '_naota_wrap_owner', None) is engine:
        return
    engine_type = type(engine)
    unbound = getattr(engine_type, '_options', None)
    if unbound is None:
        return
    build_options = unbound.__get__(engine, engine_type)

    def _options(*args, **kwargs):
        built = build_options(*args, **kwargs)
        config_dir = getattr(engine, 'claude_config_dir', None)
        if config_dir and hasattr(built, 'env'):
            starting_env = dict(getattr(built, 'env', None) or {}) or dict(os.environ)
            own_token = getattr(engine, 'claude_account_token', '') or ''
            built.env = _with_claude_account(starting_env, config_dir, own_token)
        return built

    engine._options = _options
    engine._naota_wrap_owner = engine
