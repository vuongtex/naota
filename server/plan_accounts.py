"""More than one account behind a single subscription plan card.

Covers ChatGPT via Codex, Grok Build, Claude Code and Antigravity. Spec: model-routing-spec
sections 2.2 and 6.3.

Account 1 ("main") is simply the login the machine already has in `~/.codex`, `~/.grok` or
`~/.claude`. Nothing of it is moved, so a machine with a single account works exactly as it did
before this module existed. Every extra account owns a private config folder at
`STATE_DIR/accounts/<id>/<kind>/`; a run on it points the CLI there with `CODEX_HOME`,
`GROK_HOME` or `CLAUDE_CONFIG_DIR`, and the CLI stores and refreshes its own login in that folder.

Accounts are tried in order: the first that is switched on, signed in and not resting runs. Once
its quota is spent it rests (model_routing.mark_rest) and the next one steps in; when the rest
ends it is back at the front. A card exhausts all its accounts before the next card in the usage
order gets a turn. Chat turns, background work, team turns and workflow steps all choose this
way. (Team turns and workflow steps only since 10/11/2026; before that they always took account
1, so a team kept replying "You've hit your weekly limit" while another account of the same card
still had quota.) The ChatGPT model list queries that same account (`current`), so the model
picker lists what the answering account can actually use.

What an extra account leaves out, as the guide says too: the plan usage meters, image generation
and the ChatGPT paths over plain HTTP (chat without tools, bots) remain on account 1. ChatGPT Live
calls do rotate, since each account gets its own Codex app-server (codex_realtime) and a call that
runs dry rests that account. A conversation moved to another account cannot resume the CLI thread
of the old one, so that turn opens a new thread and rebuilds the history (the usual resume
fallback).
"""

import json, os, shutil, sys, time  # noqa: E401
from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path

import config as cfgmod, model_routing, plan_ban  # noqa: E401

MAIN = 'main'
# Provider id -> the CLI family whose config folder an account owns.
KIND = {
    'openai-oauth': 'codex',
    'grok-cli': 'grok',
    'anthropic-cli': 'claude',
    'antigravity-cli': 'agy',
}
# CLI family -> the environment variable that moves its config folder.
ENV = {'codex': 'CODEX_HOME', 'grok': 'GROK_HOME', 'claude': 'CLAUDE_CONFIG_DIR', 'agy': 'HOME'}
# Folder of account 1 under the user's home, per CLI family (agy uses the home itself).
_DEFAULT_FOLDER = {'codex': '.codex', 'grok': '.grok', 'claude': '.claude'}

# Antigravity rotation. `agy` normally keeps a single Google login per machine in the OS
# keyring, so an extra account cannot just have a folder of its own. On Linux,
# GEMINI_FORCE_FILE_STORAGE=true makes it store the token in a file under its HOME instead
# (~/.gemini/antigravity-cli/), which is what community multi-account tools for agy build on. An
# extra account therefore runs `agy` with its own HOME plus that variable. macOS and Windows still
# allow one keyring login per machine, so the card only offers extra Google accounts on Linux (VPS,
# Docker). This was NOT tested against a real `agy` here (no binary was available when it was
# written); the owner verifies it on a VPS first.
AGY_FILE_STORAGE = 'GEMINI_FORCE_FILE_STORAGE'
_AGY_TOKEN_SUBDIR = ('.gemini', 'antigravity-cli')

# Copied from account 1 into an extra account before every run, so both share one configuration
# and the same MCP servers: Codex `config.toml` and Naota's hub profile, Grok `config.toml`, Claude
# `settings.json`, and the MCP files agy reads from HOME (Naota's hub). Never logins or history.
_COPIED_FROM_MAIN = {
    'codex': ('*.toml',),
    'grok': ('config.toml',),
    'claude': ('settings.json',),
    'agy': ('.gemini/config/mcp_config.json', '.gemini/antigravity-cli/mcp_config.json'),
}
# Login files, which never travel from one account to another.
_LOGIN_FILES = ('auth.json', '.credentials.json')
# Claude Code stores user-scope MCP servers (`--scope user`) in `.claude.json`, BESIDE the config
# folder and mixed with the login's account data; only its `mcpServers` entry is carried over
# (_share_claude_mcp).
_SIGNED_IN_MARK = '.naota-signed-in'
# From 2026-11-22 (at the owner's request) an extra Claude account can sign in with a long-lived
# `claude setup-token` token, as account 1 can (claude_auth.TOKEN), so its login never lapses in
# the middle of work. The token is stored encrypted in the account's own folder and is removed
# with it when the account goes.
_CLAUDE_TOKEN = '.naota-claude-token.json'


def _kind(provider: str) -> str:
    return KIND[provider]


def available(provider: str) -> bool:
    """Whether this machine can hold extra accounts for the card. Only Antigravity is limited
    (Linux only, see AGY_FILE_STORAGE); every other plan card works everywhere."""
    if provider == 'antigravity-cli':
        return sys.platform.startswith('linux')
    return provider in KIND


def supported(provider: str) -> bool:
    return False if provider not in KIND else available(provider)


def default_home(provider: str) -> Path:
    """Account 1's folder: where the CLI already keeps the machine's own login."""
    kind = _kind(provider)
    override = (os.environ.get(ENV[kind]) or '').strip()
    if override:
        return Path(override).expanduser()
    home_variable = 'USERPROFILE' if os.name == 'nt' else 'HOME'
    configured = os.environ.get(home_variable)
    base = Path(configured) if configured else Path.home()
    if kind == 'agy':
        return base
    return base / _DEFAULT_FOLDER.get(kind, '.claude')


def root() -> Path:
    return Path(cfgmod.STATE_DIR) / 'accounts'


def _safe_id(account_id: str) -> str:
    return ''.join(char for char in str(account_id) if char.isalnum() or char in '_-')[:40]


def home(provider: str, account_id: str, create: bool = True) -> Path | None:
    """An extra account's config folder; None for account 1, which keeps the CLI's own default.

    A folder that cannot be made is returned all the same: the CLI then reports its own error.
    None would point the run, or a sign-in, at account 1 instead."""
    is_extra = supported(provider) and account_id and account_id != MAIN
    name = _safe_id(account_id) if is_extra else ''
    folder = root() / name / _kind(provider) if name else None
    if folder is not None and create and not _make_private_folder(folder):
        print(f'[plan accounts] cannot open the folder of {provider} {name}', file=sys.stderr)
    return folder


def _make_private_folder(folder: Path) -> bool:
    with suppress(OSError):
        folder.mkdir(parents=True, exist_ok=True)
        _owner_only(folder)
        return True
    return False


def _owner_only(folder: Path) -> None:
    """Restrict an account folder, and the folders above it up to `root()`, to the user Naota runs
    as.

    The folder holds that account's login (a Codex `auth.json`, a Google token file) and `mkdir`
    leaves it open to every user of the machine. Windows has no such permission bits, so this does
    nothing there. Best effort."""
    if os.name == 'nt':
        return
    accounts_root = root()
    for target in (folder, folder.parent, accounts_root):
        with suppress(OSError):
            if target == accounts_root or accounts_root in target.parents:
                os.chmod(target, 0o700)


def _extra_kind(provider: str, folder) -> str | None:
    """The CLI family when `folder` is an extra account's on a supported card, else None."""
    return _kind(provider) if folder and supported(provider) else None


def env_for(provider: str, folder) -> dict:
    """Variables that point the CLI at an account's folder; {} for account 1."""
    kind = _extra_kind(provider, folder)
    if kind is None:
        return {}
    variables = {ENV[kind]: str(folder)}
    if kind == 'agy':
        variables[AGY_FILE_STORAGE] = 'true'
    return variables


def _copy_if_newer(source: Path, target: Path) -> None:
    # If the folder cannot be made, that fails first and nothing is copied.
    with suppress(OSError):
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and source.stat().st_mtime <= target.stat().st_mtime:
            return
        shutil.copy2(source, target)


def _shared_files(main_home: Path, pattern: str) -> list[Path]:
    found = []
    with suppress(OSError):
        found = [
            candidate
            for candidate in main_home.glob(pattern)
            if candidate.is_file() and candidate.name not in _LOGIN_FILES
        ]
    return found


def _copy_shared(kind: str, main_home: Path, destination: Path) -> None:
    for pattern in _COPIED_FROM_MAIN[kind]:
        for source in _shared_files(main_home, pattern):
            # agy's files keep their path under HOME; the other folders are flat.
            relative = source.relative_to(main_home) if kind == 'agy' else source.name
            _copy_if_newer(source, destination / relative)
    if kind == 'claude':
        _share_claude_mcp(main_home, destination)


def prepare(provider: str, folder) -> None:
    """Copy account 1's shared settings into an extra account's folder when they are newer. Best
    effort."""
    kind = _extra_kind(provider, folder)
    if kind is not None:
        _copy_shared(kind, default_home(provider), Path(folder))


def _json_dict(path: Path):
    """The JSON object at `path`; None when the file is absent, unreadable, not JSON, or holds
    something other than an object. An empty document (null, 0, "") counts as {}."""
    found = None
    with suppress(OSError, ValueError):
        parsed = json.loads(Path(path).read_text(encoding='utf-8'))
        if isinstance(parsed, dict):
            found = parsed
        elif not parsed:
            found = {}
    return found


def _merge_mcp_servers(target: Path, servers: dict) -> None:
    with suppress(OSError, ValueError):
        current = json.loads(target.read_text(encoding='utf-8')) if target.is_file() else {}
        if isinstance(current, dict) and current.get('mcpServers') != servers:
            current['mcpServers'] = servers
            target.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding='utf-8')


def _share_claude_mcp(main_home: Path, destination: Path) -> None:
    """Copy account 1's user-scope MCP servers into an extra Claude account's `.claude.json`, and
    leave the rest of that file (the account's own data) as it is. Best effort."""
    inside = main_home / '.claude.json'
    origin = inside if inside.is_file() else main_home.parent / '.claude.json'
    servers = (_json_dict(origin) or {}).get('mcpServers')
    if isinstance(servers, dict):
        _merge_mcp_servers(destination / '.claude.json', servers)


def mark_signed_in(provider: str, folder) -> None:
    """Note that Naota saw this account finish signing in. Claude on macOS depends on it: the token
    lives in the Keychain and nothing in the folder shows the login."""
    if folder:
        note = json.dumps({'provider': provider, 'at': time.time()})
        with suppress(OSError):
            Path(folder, _SIGNED_IN_MARK).write_text(note, encoding='utf-8')


def claude_token(folder) -> str:
    """The long-lived token an extra Claude account signed in with; "" when there is none or it
    cannot be read."""
    stored = _json_dict(Path(folder, _CLAUDE_TOKEN)) if folder else None
    plain = ''
    if stored is not None:
        import secrets_store

        with suppress(OSError, ValueError, AttributeError):
            plain = secrets_store.decrypt(stored.get('token') or '')
    return str(plain or '').strip()


def save_claude_token(folder, token: str) -> bool:
    """Store an extra Claude account's token in its folder, encrypted and readable by this user
    only. True when that worked."""
    if not (folder and token):
        return False
    import secrets_store

    target = Path(folder, _CLAUDE_TOKEN)
    staging = target.with_name(f'{target.name}.tmp')
    with suppress(OSError):
        record = {'token': secrets_store.encrypt(str(token).strip()), 'at': int(time.time())}
        staging.write_text(json.dumps(record), encoding='utf-8')
        with suppress(OSError):
            os.chmod(staging, 0o600)
        os.replace(staging, target)
        return True
    return False


def claude_token_info(folder, now: float | None = None) -> dict:
    """What the card shows about an extra account's token (never the token itself): that it is set
    and when it expires."""
    if not claude_token(folder):
        return {}
    stored = _json_dict(Path(folder, _CLAUDE_TOKEN)) or {}
    saved_at = 0.0
    with suppress(ValueError):
        saved_at = float(stored.get('at') or 0)
    import claude_auth

    info = {'token_set': True}
    if saved_at:
        moment = time.time() if now is None else now
        expires = saved_at + claude_auth.TOKEN_DAYS * 86400
        info['token_expires_at'] = int(expires)
        info['token_days_left'] = claude_auth.token_days_left(expires, moment)
        info['token_expired'] = expires <= moment
    return info


def _codex_signed_in(folder: Path) -> bool:
    tokens = (_json_dict(folder / 'auth.json') or {}).get('tokens') or {}
    if not isinstance(tokens, dict):
        return False
    return bool(tokens.get('access_token') or tokens.get('refresh_token'))


def _grok_signed_in(folder: Path) -> bool:
    connected = False
    with suppress(Exception):
        from grok_cli import auth_status

        connected = bool(auth_status(home=folder).get('connected'))
    return connected


def _claude_signed_in(folder: Path) -> bool:
    if claude_token(folder) or (folder / '.credentials.json').exists():
        return True
    # Only macOS keeps the Claude token in the Keychain, where no file shows it. Anywhere else a
    # missing credentials file means the account is signed out, whatever Naota noted earlier.
    return sys.platform == 'darwin' and (folder / _SIGNED_IN_MARK).exists()


def _folder_on_disk(provider: str, account_id: str) -> Path | None:
    """An extra account's folder once it exists; None for account 1 or a folder never made."""
    existing = home(provider, account_id, create=False)
    return existing if existing is not None and existing.exists() else None


def _agy_signed_in(folder: Path) -> bool:
    return agy_token_file(folder) is not None


_SIGN_IN_CHECKS = {
    'codex': _codex_signed_in,
    'grok': _grok_signed_in,
    'agy': _agy_signed_in,
    'claude': _claude_signed_in,
}


def _extra_signed_in(provider: str, account_id: str) -> bool:
    folder = _folder_on_disk(provider, account_id)
    return folder is not None and _SIGN_IN_CHECKS[_kind(provider)](folder)


def signed_in(provider: str, account_id: str) -> bool:
    """Whether an account can run. Account 1 always can: its own card already says when not."""
    return account_id == MAIN or _extra_signed_in(provider, account_id)


def agy_token_file(folder) -> Path | None:
    """Where an extra Antigravity account keeps its Google token (file storage mode); None if
    nowhere."""
    with suppress(OSError):
        for item in Path(folder, *_AGY_TOKEN_SUBDIR).iterdir():
            if item.is_file() and 'token' in item.name.lower():
                return item
    return None


def _entry(account: dict, account_id: str) -> dict:
    label = str(account.get('label') or '')[:60]
    return {'id': account_id, 'label': label, 'enabled': account.get('enabled') is not False}


def _main_entry() -> dict:
    return {'id': MAIN, 'label': '', 'enabled': True}


def _first_of_each(rows, wanted=None) -> dict:
    """Clean entries by id, in order. A row is left out when it is not a dict, has no id, repeats
    an id already seen, or carries an id `wanted` rejects."""
    kept: dict = {}
    for row in rows:
        row_id = str(row.get('id') or '') if isinstance(row, dict) else ''
        if row_id and row_id not in kept and (wanted is None or wanted(row_id)):
            kept[row_id] = _entry(row, row_id)
    return kept


def accounts(m: dict, provider: str) -> list[dict]:
    """[{'id', 'label', 'enabled'}] in the owner's order. Account 1 is always present, even before
    any list has been saved."""
    rows = ((m or {}).get('accounts') or {}).get(provider) or []
    by_id = _first_of_each(rows)
    listed = list(by_id.values())
    if MAIN not in by_id:
        listed.insert(0, _main_entry())
    return listed


def _ready(provider: str, account: dict, now) -> bool:
    if not account['enabled']:
        return False
    resting = model_routing.resting_until(provider, account['id'], now)
    return not resting and bool(signed_in(provider, account['id']))


def usable(m: dict, provider: str, now: float | None = None) -> list[dict]:
    # When the provider has locked one of a card's accounts, the whole card waits for the owner
    # (plan_ban).
    card_paused = plan_ban.paused(provider)
    if card_paused:
        return []
    return [entry for entry in accounts(m, provider) if _ready(provider, entry, now)]


def has_extra(m: dict, provider: str) -> bool:
    return any(entry['id'] != MAIN for entry in accounts(m, provider))


def pick(m: dict, provider: str) -> dict | None:
    """The account a run should take now, or None when none can run (all off, resting or signed
    out)."""
    return next(iter(usable(m, provider)), None)


def fallback(m: dict, provider: str) -> dict | None:
    """What runs when no account is usable: the first account that is switched on and signed in,
    even while resting (the provider then reports the quota itself). An account the owner turned
    off is never chosen; None when all are off.

    While the card is paused because the provider locked one of its accounts (plan_ban), the
    answer is that LOCKED account. A caller that runs the card regardless (the last card left for
    a chat turn, a lone background link, a voice call) is then turned down by the provider again,
    rather than landing on a healthy account of the card such as the owner's main one."""
    locked = plan_ban.locked(provider)
    for entry in accounts(m, provider):
        if locked:
            if entry['id'] in locked:
                return entry
        elif entry['enabled'] and signed_in(provider, entry['id']):
            return entry
    return None


def save(m: dict, provider: str, items: list, removed: Iterable | None = None) -> None:
    """Store the account list (order, label, on/off).

    Only the accounts named in `removed` are deleted, together with their login folder. An account
    merely absent from `items` (a page drawn before that account signed in, say) is kept and moves
    to the end. Account 1 is never removed."""
    before = accounts(m, provider)
    known_ids = {entry['id'] for entry in before}
    deleted = {str(item) for item in (removed or []) if str(item) != MAIN} & known_ids
    remaining = known_ids - deleted
    chosen = _first_of_each(items or [], remaining.__contains__)
    ordered = list(chosen.values())
    if MAIN not in chosen:
        previous_main = next((dict(entry) for entry in before if entry['id'] == MAIN), None)
        ordered.insert(0, previous_main or _main_entry())
    # Left out by a stale page without being deleted: it stays, at the end.
    placed = set(chosen) | {MAIN} | deleted
    ordered.extend(dict(entry) for entry in before if entry['id'] not in placed)
    m.setdefault('accounts', {})[provider] = ordered
    for account_id in deleted:
        remove_folder(provider, account_id)
        model_routing.clear_rest(provider, account_id)
    # A locked account that is now off or gone no longer holds the card back (plan_ban).
    switched_off = [entry['id'] for entry in ordered if not entry['enabled']]
    plan_ban.forget(provider, switched_off + sorted(deleted))


def add(m: dict, provider: str, account_id: str, label: str = '') -> None:
    """Put an account that just signed in at the END of the card's list (spec 2.2.6)."""
    listed = accounts(m, provider)
    if all(entry['id'] != account_id for entry in listed):
        listed.append({'id': account_id, 'label': str(label or '')[:60], 'enabled': True})
        m.setdefault('accounts', {})[provider] = listed


def remove_folder(provider: str, account_id: str) -> None:
    kind_folder = home(provider, account_id, create=False)
    if not kind_folder:
        return
    # A kind folder sitting directly under `accounts/<id>` takes that whole `<id>` folder along.
    by_id = kind_folder.parent
    target = by_id if by_id.parent == root() else kind_folder
    with suppress(OSError):
        shutil.rmtree(target, ignore_errors=True)


def _claude_email(folder: Path, plan_limits) -> str | None:
    # Claude Code caches the login's profile in `.claude.json`; it holds no token.
    for candidate in plan_limits._file_claude_json(folder):
        profile = (_json_dict(candidate) or {}).get('oauthAccount') or {}
        address = profile.get('emailAddress') if isinstance(profile, dict) else None
        if address:
            return str(address).strip()[:120]
    return None


def _claude_identity(folder: Path, found: dict, plan_limits) -> None:
    email = _claude_email(folder, plan_limits)
    if email is not None:
        found['email'] = email
    found['plan'] = plan_limits.ten_goi_claude(folder, found['email'])


def _codex_identity(folder: Path, found: dict, plan_limits) -> None:
    from openai_oauth import _decode_jwt_claims

    auth = json.loads((folder / 'auth.json').read_text(encoding='utf-8')) or {}
    claims = _decode_jwt_claims(str((auth.get('tokens') or {}).get('id_token') or ''))
    found['email'] = str(claims.get('email') or '').strip()[:120]
    plan_type = (claims.get('https://api.openai.com/auth') or {}).get('chatgpt_plan_type')
    found['plan'] = plan_limits.ten_goi(str(plan_type or ''), 'codex')


def _grok_identity(folder: Path, found: dict, plan_limits) -> None:
    from grok_cli import auth_status

    status = auth_status(home=folder)
    found['email'] = str(status.get('account') or '').strip()[:120]
    found['plan'] = plan_limits.ten_goi(str(status.get('plan') or ''), 'grok')


_IDENTITY_READERS = {'claude': _claude_identity, 'codex': _codex_identity, 'grok': _grok_identity}


def _read_identity(provider: str, folder: Path, found: dict) -> None:
    try:
        import plan_limits

        reader = _IDENTITY_READERS.get(_kind(provider))
        if reader is not None:
            reader(folder, found, plan_limits)
    except Exception as e:  # noqa: BLE001 - without a name the status line is merely shorter
        print(f'[plan accounts] identity {provider}: {type(e).__name__}: {e}', file=sys.stderr)


def identity(provider: str, account_id: str) -> dict:
    """{'email', 'plan'} of an EXTRA account, as its CLI wrote them into its folder ("" where
    unknown).

    The card's status line names the account running now. It once showed account 1's e-mail and
    plan whichever account ran, so a card running on a Max account still said "Pro" (owner's
    video, 10/11/2026). Account 1 is the card's own login, which the card already reads, so it
    gets {}. No CLI is started and nothing is guessed."""
    if account_id == MAIN:
        return {}
    found = {'email': '', 'plan': ''}
    folder = _folder_on_disk(provider, account_id)
    if folder is not None:
        _read_identity(provider, folder, found)
    return found


def _main_claude_token_dates() -> dict:
    """Token dates of Claude account 1, from the card's own long-lived token; {} when it signs in
    some other way."""
    with suppress(Exception):
        import claude_auth

        if claude_auth.che_do() == claude_auth.TOKEN:
            details = claude_auth.token_info()
            if details.get('set') and details.get('expires_at'):
                return {
                    'token_set': True,
                    'token_expires_at': details['expires_at'],
                    'token_days_left': details.get('days_left', 0),
                    'token_expired': bool(details.get('expired')),
                }
    return {}


def _view_row(provider: str, account: dict, locked) -> dict:
    account_id = account['id']
    row = {
        'id': account_id,
        'label': account['label'],
        'enabled': account['enabled'],
        'main': account_id == MAIN,
        'signed_in': signed_in(provider, account_id),
        'resting_until': model_routing.resting_until(provider, account_id),
        'locked': account_id in locked,
    }
    if row['signed_in']:
        row.update(identity(provider, account_id))
    if KIND.get(provider) == 'claude':
        dates = (
            _main_claude_token_dates()
            if account_id == MAIN
            else claude_token_info(home(provider, account_id, create=False))
        )
        row.update(dates)
    return row


def view(m: dict, provider: str) -> list[dict]:
    """Rows the Models page draws for a plan card's accounts. `locked`: the provider locked it
    (plan_ban)."""
    locked = plan_ban.locked(provider)
    return [_view_row(provider, account, locked) for account in accounts(m, provider)]


# ---------------------------------------------------------------- pointing engines at an account


def _claude_on_api_key() -> bool:
    with suppress(Exception):  # unknown mode: the plan list stays in charge
        import claude_auth

        return claude_auth.che_do() == claude_auth.API_KEY
    return False


def in_use(provider: str) -> bool:
    """Whether the account list is steering this provider's runs right now. False for Claude Code
    on an Anthropic API key: the key pays, so no plan account is picked or moved on to."""
    return supported(provider) and (provider != 'anthropic-cli' or not _claude_on_api_key())


def current(m: dict, provider: str) -> str:
    """Id of the account a run on this provider takes now. MAIN when account 1 runs, when the card
    has no extra account, or when nothing can run (the turn then shows the provider's own error, as
    before).

    `apply` points engines at this account and the ChatGPT model list queries the same one, so the
    picker always lists the models of the account that will answer. The list used to come from
    account 1 each time: with a Free account 1 switched off and a Plus account on, the picker
    offered 3 models while the turns ran on Plus."""
    if in_use(provider) and has_extra(m, provider):
        chosen = pick(m, provider) or fallback(m, provider)
        if chosen:
            return chosen['id']
    return MAIN


def _folder_for(provider: str, account_id: str):
    return None if account_id == MAIN else home(provider, account_id)


def run_env(m: dict, provider: str) -> tuple:
    """(account id, environment) for a CLI started directly (a model list, for instance) on the
    account that runs now (`current`). The variables point the CLI at that account's folder; {}
    for account 1, which runs unchanged."""
    account_id = current(m or {}, provider)
    account_home = _folder_for(provider, account_id)
    prepare(provider, account_home)
    return account_id, env_for(provider, account_home)


def apply(engine, provider: str, m: dict):
    """Point an engine at the account that should run now and return its id (see `current`)."""
    if engine is not None and in_use(provider):
        account_id = current(m, provider)
        use(engine, provider, account_id)
        return account_id
    return MAIN


def _with_claude_account(env: dict, config_dir: str, own_token: str) -> dict:
    # The CLI reads CLAUDE_CODE_OAUTH_TOKEN ahead of its config folder, so account 1's long-lived
    # token (claude_auth.TOKEN) would run every extra account on account 1's plan; only the
    # account's own token may remain.
    adjusted = dict(env)
    adjusted.pop('CLAUDE_CODE_OAUTH_TOKEN', None)
    adjusted['CLAUDE_CONFIG_DIR'] = config_dir
    if own_token:
        adjusted['CLAUDE_CODE_OAUTH_TOKEN'] = own_token
    return adjusted


def claude_env(m: dict, base_env: dict) -> dict:
    """Environment for a `claude` process that builds its own SDK options (a voice call, say), on
    the Claude account that should run now.

    For account 1 it is `base_env` unchanged (it already holds claude_auth.env_cho_cli()). An extra
    account gets its own config folder and its own long-lived token, never account 1's: once, with
    account 1 switched off, a voice call still ran on it."""
    folder = _folder_for('anthropic-cli', current(m or {}, 'anthropic-cli'))
    if folder:
        return _with_claude_account(base_env, str(folder), claude_token(folder))
    return base_env


_ENGINE_HOME_FIELD = {'codex': 'codex_home', 'grok': 'grok_home', 'agy': 'agy_home'}


def use(engine, provider: str, account_id: str):
    """Point `engine` at one given account. Background work makes one link per account with it."""
    account_home = home(provider, account_id)
    prepare(provider, account_home)
    engine.account_provider = provider
    engine.account_id = account_id
    field = _ENGINE_HOME_FIELD.get(_kind(provider))
    if field is not None:
        setattr(engine, field, str(account_home) if account_home else None)
        return engine
    _claude_use(engine, account_home)
    _claude_drop_foreign_thread(engine, account_home)
    return engine


_SESSION_ID_CHARS = frozenset('0123456789abcdefABCDEF-')


def _claude_thread_in(folder: Path, session_id: str) -> bool:
    """Whether a Claude config folder has the transcript of `session_id`
    (projects/<cwd>/<id>.jsonl)."""
    with suppress(OSError):
        return any(Path(folder, 'projects').glob(f'*/{session_id}.jsonl'))
    return False


def _all_claude_folders() -> list[Path]:
    folders = [default_home('anthropic-cli')]
    with suppress(OSError):
        folders += [child / 'claude' for child in root().iterdir() if child.is_dir()]
    return folders


def _own_claude_folder(folder) -> Path:
    return Path(folder) if folder else default_home('anthropic-cli')


def claude_thread_owner(session_id: str, folder=None):
    """The account folder holding a Claude thread: `folder` itself if it does (None meaning
    account 1), the one other account's folder that does, or "" when none has it (Claude Code
    reports that itself)."""
    thread = str(session_id or '')
    if not (0 < len(thread) <= 80 and _SESSION_ID_CHARS.issuperset(thread)):
        return ''
    mine = _own_claude_folder(folder)
    if _claude_thread_in(mine, thread):
        return mine
    for other in _all_claude_folders():
        if other != mine and _claude_thread_in(other, thread):
            return other
    return ''


def _claude_drop_foreign_thread(engine, folder) -> None:
    """Keep a chat that moved to another Claude account from resuming the thread of the account it
    left.

    Claude Code stores a thread in the config folder of the account that wrote it, so `--resume`
    from another account finds nothing and exits with code 1 straight away. That happened when
    account 1 ran out and the chat moved to account 2: every turn failed with "SDK engine:
    ProcessError: Command failed with exit code 1". Clearing the id here sends the turn down the
    ordinary "no thread" path, which seeds a new thread from the saved history. The id is only
    cleared on firm evidence: the transcript sits in another account's folder and not in this
    one."""
    thread = getattr(engine, 'session_id', None)
    if not thread:
        return
    try:
        owner = claude_thread_owner(thread, folder)
        if owner and owner != _own_claude_folder(folder):
            engine.session_id = None
            print(
                f'[plan accounts] claude: thread {str(thread)[:8]} belongs to another account, '
                'priming a new one',
                file=sys.stderr,
            )
    except Exception as e:  # noqa: BLE001 - choosing an account must never block a turn
        print(f'[plan accounts] claude thread check: {type(e).__name__}: {e}', file=sys.stderr)


def _claude_use(engine, account_folder) -> None:
    """Point a Claude engine at an account.

    Claude runs through claude-agent-sdk, which builds new options for every run, so the account's
    folder has to reach the environment the SDK passes to the `claude` process. The engine file is
    pinned (improvement profile) and stays untouched; the options it builds are wrapped here
    instead. An extra account that signed in with a long-lived token gets that token, never
    account 1's."""
    engine.claude_config_dir = str(account_folder) if account_folder else None
    engine.claude_account_token = claude_token(account_folder) if account_folder else ''
    # One wrapper PER INSTANCE. Background work clones the chat's engine (copy.copy) for a second
    # account, and that clone must build options from its own attributes, not through the
    # original's closure.
    if getattr(engine, '_naota_wrap_owner', None) is engine:
        return
    engine_class = type(engine)
    original = getattr(engine_class, '_options', None)
    if original is None:
        return
    build = original.__get__(engine, engine_class)

    def options_for_account(*args, **kwargs):
        options = build(*args, **kwargs)
        config_dir = getattr(engine, 'claude_config_dir', None)
        if config_dir and hasattr(options, 'env'):
            env = dict(getattr(options, 'env', None) or {}) or dict(os.environ)
            token = getattr(engine, 'claude_account_token', '') or ''
            options.env = _with_claude_account(env, config_dir, token)
        return options

    engine._options = options_for_account
    engine._naota_wrap_owner = engine
