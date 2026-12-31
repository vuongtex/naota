"""The MCP connections Naota keeps, one per account.

The catalog (`mcp_catalog`) holds connector templates; each connection here is an account made
from one of them. The whole store is the single file STATE_DIR/mcp_servers.json, version 2:

    {"version": 2, "connections": [{...}, ...]}

- An old version 1 file (a flat "servers" list) is upgraded the first time it is read, and the
  original is kept beside it as mcp_servers.v1.bak.json.
- Secret values (fields, headers, env) are stored encrypted, through `secrets_store`.
- The legacy calls (list_servers, add_server, ..., servers_for_client, rebuild_config,
  disallowed_tools) remain for the old /mcp/* endpoints and for running without the hub."""

import collections, contextlib, functools, itertools, json, os, re, sys  # noqa: E401
from hashlib import sha256
from pathlib import Path
from shutil import rmtree
from threading import RLock
from unicodedata import category, normalize
from uuid import uuid4

import config, localefmt, mcp_catalog, secrets_store, store_guard  # noqa: E401

STATE_DIR = config.STATE_DIR

# Endpoints on the event loop and plain threads (zalo_login) both write the store, so each
# read-change-write cycle runs under this lock. It is re-entrant, as locked calls nest.
_LOCK = RLock()

STORE = STATE_DIR / 'mcp_servers.json'
_LEGACY_STORE = Path(__file__).parent / 'mcp_servers.json'  # the location before STATE_DIR existed
CONFIG = Path(__file__).parent / '.mcp_config.json'

WRITE_HINTS = mcp_catalog.WRITE_HINTS  # kept for older code that imports it from this module

_CUSTOM = 'custom'

# Stored map of a connection, and the key of the same values in an edit patch.
_SECRET_MAPS = (('secrets', 'fields'), ('headers', 'headers'), ('env', 'env'))


def _warn(text: str) -> None:
    print(f'[mcp_store] {text}', file=sys.stderr)


def _describe(error: Exception) -> str:
    return f'{type(error).__name__}: {error}'


def _attempt(work, complaint, detailed=True, errors=Exception):
    """`work()`, or None after logging `complaint` when it raises one of `errors`."""
    try:
        return work()
    except errors as exc:
        _warn(f'{complaint}: {_describe(exc) if detailed else exc}')
    return None


def _slugify(text):
    """A label as an ASCII slug of 32 characters or fewer; 'acc' if nothing survives.

    Tool names are built as namespace__tool and capped at 64 characters, so a long shop name
    must leave room for the tool part (see _mk_fn in mcp_client)."""
    marks_split = normalize('NFD', str(text or ''))
    bare = ''.join(ch for ch in marks_split if category(ch) != 'Mn')
    bare = bare.replace('đ', 'd').replace('Đ', 'D').strip().lower()
    slug = re.sub(r'[^a-zA-Z0-9]+', '-', bare).strip('-')[:32]
    return slug.strip('-') or 'acc'


def _first_free(base, is_taken):
    """The first of `base`, `base-2`, `base-3`... that `is_taken` refuses."""
    if not is_taken(base):
        return base
    numbered = (f'{base}-{n}' for n in itertools.count(2))
    return next(name for name in numbered if not is_taken(name))


def _command_text(command, args) -> str:
    """What a server runs, lowercased into one string, so it can be recognised by its command."""
    joined_args = ' '.join(map(str, args))
    return f'{command or ""} {joined_args}'.lower()


# ---- The file itself: read, write, upgrade ----
def _under_lock(fn):
    """Decorator: `fn` runs with the store lock held."""

    @functools.wraps(fn)
    def holding_lock(*args, **kwargs):
        _LOCK.acquire()
        try:
            return fn(*args, **kwargs)
        finally:
            _LOCK.release()

    return holding_lock


def _empty_store():
    return {'version': 2, 'connections': []}


def _write_store_file(data):
    """Replace the store whole, so a save cut off half way leaves the previous list."""
    staging = STORE.with_name(f'.{STORE.name}.{os.getpid()}.tmp')
    try:
        staging.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(staging, STORE)
    finally:
        with contextlib.suppress(OSError):
            staging.unlink(missing_ok=True)


@_under_lock
def _load():
    """The whole store. A damaged file is moved aside by store_guard, never saved over; while the
    file cannot be opened the answer is an empty stand-in that `_save` refuses."""
    candidates = [path for path in (STORE, _LEGACY_STORE) if path.exists()]
    source = candidates[0] if candidates else None
    try:
        data = source and store_guard.read_json(
            source, tell=('kết nối của bạn', 'list of connections')
        )
    except store_guard.StoreLocked:
        return store_guard.Held(_empty_store())
    if not data:
        if source == STORE and not STORE.exists():
            # Moved aside just now. An empty store in its place, or the next read would fall back to
            # a list from before STATE_DIR existed.
            _attempt(lambda: _write_store_file(_empty_store()), 'không ghi được sổ kết nối mới')
        return _empty_store()
    current = data.get('version') == 2 and 'connections' in data
    return data if current else _upgrade_v1(data, source)


def _connection_from_v1(server, connector_id, slug):
    """One v1 server entry as a v2 connection, keys in the order the store writes them."""
    old_perm = server.get('perm')
    upgraded = {
        'id': server.get('id') or uuid4().hex[:12],
        'connector_id': connector_id,
        'label': server.get('name') or connector_id,
        'slug': slug,
        'transport': server.get('transport') or 'http',
    }
    for key in ('url', 'command'):
        upgraded[key] = (server.get(key) or '').strip()
    upgraded['args'] = server.get('args') or []
    for key in ('headers', 'env'):
        upgraded[key] = secrets_store.encrypt_map(server.get(key) or {})
    upgraded.update(secrets={}, config={})
    upgraded['auth'] = server.get('auth') or 'header'
    upgraded['enabled'] = bool(server.get('enabled'))
    upgraded['perm'] = old_perm if old_perm in mcp_catalog.PERM_RANK else 'full'
    upgraded['deny_tools'] = server.get('deny_tools') or []
    upgraded['is_default'] = False
    return upgraded


def _upgrade_v1(old, source):
    """Upgrade a v1 store ({"servers": [...]}) to v2 connections once, keeping a backup."""
    taken = set()
    connections = []
    for server in old.get('servers', []) or []:
        connector_id = mcp_catalog.match_url(server.get('url')) or _CUSTOM
        wanted = _slugify(server.get('name') or connector_id)
        slug = _first_free(wanted, lambda name: (connector_id, name) in taken)
        taken.add((connector_id, slug))
        connections.append(_connection_from_v1(server, connector_id, slug))
    # Each connector's first account is its default one.
    seen_connectors = set()
    for conn in connections:
        first = conn['connector_id'] not in seen_connectors
        seen_connectors.add(conn['connector_id'])
        if first:
            conn['is_default'] = True
    upgraded = _empty_store()
    upgraded['connections'] = connections

    def keep_backup():
        if source and source.exists():
            source.replace(source.with_name('mcp_servers.v1.bak.json'))

    _attempt(keep_backup, 'không backup được v1', detailed=False)
    _save(upgraded)
    _warn(f'đã migrate {len(connections)} server v1 → connection v2')
    return upgraded


def _hub_enabled():
    hub = True
    with contextlib.suppress(Exception):
        hub = bool(config.read_settings().get('mcp', {}).get('hub', True))
    return hub


# Each is called without arguments after every save (a connection added, edited or switched).
# A worker thread may be the caller, so they have to be quick.
ON_SAVE: list = []


def _drop_plain_config():
    # The hub needs no .mcp_config.json, and that file would hold decrypted headers and env
    # values in plain text beside the encrypted store, so it is removed.
    with contextlib.suppress(Exception):
        CONFIG.unlink(missing_ok=True)


def _save(data):
    """Raises store_guard.StoreLocked for a store that could not be read."""
    with _LOCK:
        store_guard.refuse_held(STORE, data)
        _write_store_file(data)
    for listener in list(ON_SAVE):
        _attempt(listener, 'on-save listener')  # a listener must never break a save
    if _hub_enabled():
        _drop_plain_config()
    else:
        rebuild_config()


def _by_id(store, cid):
    return next((conn for conn in store['connections'] if conn.get('id') == cid), None)


def _starting_perm(template):
    """The level a connection of this kind has until its owner picks one."""
    suggested = (template or {}).get('default_perm')
    return suggested if suggested in mcp_catalog.PERM_RANK else 'full'


def _perm_of(conn, template=None):
    """The level this connection works at. The Connections page, the hub and plugins that hold a
    token all get this one answer: a row without a level was once shown and run as "full" while its
    pack treated it as read only."""
    if conn.get('perm') in mcp_catalog.PERM_RANK:
        return conn['perm']
    return _starting_perm(template or mcp_catalog.get(conn.get('connector_id')))


def _for_dashboard(conn):
    """What the dashboard may know of a connection: names of secrets, never their values."""
    shown = dict(id=conn.get('id'), connector_id=conn.get('connector_id', _CUSTOM))
    shown['name'] = shown['label'] = conn.get('label')
    shown['slug'] = conn.get('slug', '')
    for key in ('transport', 'url', 'auth'):
        shown[key] = conn.get(key)
    shown['enabled'] = bool(conn.get('enabled'))
    shown['perm'] = _perm_of(conn)
    shown['deny_tools'] = conn.get('deny_tools') or []
    shown['is_default'] = bool(conn.get('is_default'))
    shown['command'] = conn.get('command', '')
    shown['args'] = conn.get('args') or []
    for listed, stored in (
        ('header_keys', 'headers'),
        ('env_keys', 'env'),
        ('secret_keys', 'secrets'),
    ):
        shown[listed] = list((conn.get(stored) or {}).keys())
    return shown


# ---- Connections (v2) ----
def list_connections():
    return list(map(_for_dashboard, _load()['connections']))


def get_connection(cid):
    found = _by_id(_load(), cid)
    return _for_dashboard(found) if found else None


def storage_of(cid):
    """What `purge` needs to know about a connection's data on disk and `get_connection` leaves out:
    its `config`, and the NAMES of its saved keys (`secrets`), never their values."""
    conn = _by_id(_load(), cid) or {}
    return {
        'config': dict(conn.get('config') or {}),
        'secrets': dict.fromkeys(conn.get('secrets') or {}, ''),
    }


def homes_of_others(cid):
    """The home folder of every connection except `cid`, one whose connector was removed or that is
    switched off included: deleting `cid` may not touch any of them."""
    homes = []
    for conn in _load()['connections']:
        if conn.get('id') != cid and conn.get('connector_id'):
            homes.append(Path(_own_home(conn)))
            own_env = secrets_store.decrypt_map(
                {k: v for k, v in (conn.get('env') or {}).items() if k in ('HOME', 'USERPROFILE')}
            )
            homes.extend(Path(value) for value in own_env.values() if value)
    return homes


def connection_secrets(cid):
    """One connection's secret fields, decrypted. Server code only (oauth_mcp reading a client id
    and secret the user brought, for one); none of it may reach the dashboard."""
    stored = (_by_id(_load(), cid) or {}).get('secrets') or {}
    return secrets_store.decrypt_map(stored)


# Sign-in keys one Google service may lend another: an OAuth client or a service account file
# (Sheets and Search Console both take one). A donor is offered only when it holds a complete
# set; console.js mirrors this list as REUSE_SETS.
REUSABLE_KEY_SETS = (('client_id', 'client_secret'), ('service_account',))


def donor_connector(conn_id):
    """The catalog connector a connection was made from, or None. Tests swap this function."""
    found = _by_id(_load(), conn_id) if conn_id else None
    return mcp_catalog.get(found.get('connector_id')) if found else None


def reuse_client_fields(target_con, fields, from_cid, keys=None):
    """Copy sign-in keys over from ANOTHER connection, server side only.

    Google connectors can share an OAuth client: after making a key for Calendar the user can let
    Gmail reuse it rather than set it up again. The browser sends only `reuse_from=<conn_id>`, so
    secret values never pass through it. Only keys the TARGET connector asks for are taken, and
    nothing the user typed is replaced.

    Donor and target must share a key family (`mcp_catalog.key_family`), or a forged request could
    pour a Meta app secret into a Google form, say. `keys` defaults to every key in
    `REUSABLE_KEY_SETS`, which lets a Search Console form take the service account Sheets got."""
    filled = dict(fields or {})
    family = mcp_catalog.key_family(target_con) if from_cid else None
    if not family or family != mcp_catalog.key_family(donor_connector(from_cid)):
        return filled
    form_fields = ((target_con or {}).get('auth') or {}).get('fields', [])
    asked = {field.get('key') for field in form_fields}
    donor = connection_secrets(from_cid)
    candidates = keys or list(itertools.chain.from_iterable(REUSABLE_KEY_SETS))
    copied = {
        key: donor[key]
        for key in candidates
        if key in asked and not filled.get(key) and donor.get(key)
    }
    filled.update(copied)
    return filled


def _family_of(conn):
    return mcp_catalog.key_family(mcp_catalog.get(conn.get('connector_id')))


def _full_sets(secrets):
    """The REUSABLE_KEY_SETS of which `secrets` holds every key."""
    return [key_set for key_set in REUSABLE_KEY_SETS if all(secrets.get(key) for key in key_set)]


def holds_last_key(conn_id):
    """True when this connection holds a reusable sign-in key set (REUSABLE_KEY_SETS) that no
    other connection of its key family has.

    Google shows a client secret or a service account key a single time, when it is made. Delete
    the last connection holding it and it is gone, so the delete dialog warns first
    (purge.plan_connection). The comparison stays on the server; only a yes or no goes out."""
    store = _load()
    conn = _by_id(store, conn_id)
    family = _family_of(conn) if conn else None
    if not family:
        return False
    own = connection_secrets(conn_id)
    unique = _full_sets(own)
    relatives = (
        other
        for other in store['connections']
        if other.get('id') != conn_id and _family_of(other) == family
    )
    for other in relatives:
        if not unique:
            break
        theirs = connection_secrets(other.get('id'))
        unique = [ks for ks in unique if any(theirs.get(key) != own.get(key) for key in ks)]
    return bool(unique)


def _cannot_add(connector_id, template):
    """Why a connection to `connector_id` may not be made, or '' when it may."""
    if not template and connector_id != _CUSTOM:
        return localefmt.chu(
            f"Không có connector '{connector_id}' trong kho",
            f"There is no connector '{connector_id}' in the catalog",
        )
    if (template or {}).get('status') == 'soon':
        return localefmt.chu(
            'Connector này chưa mở (đang chờ xác minh endpoint)',
            'This connector is not open yet (waiting for endpoint verification)',
        )
    return ''


@_under_lock
def add_connection(connector_id, data):
    """Add one account. data: {label?, fields{}, headers{}, env{}, url?, command?, args?, transport?,
    perm?, config{}, auth?, deny_tools?}. Returns (id, None) or (None, error message)."""
    connector_id = (connector_id or _CUSTOM).strip() or _CUSTOM
    template = mcp_catalog.get(connector_id)
    problem = _cannot_add(connector_id, template)
    if problem:
        return None, problem
    spec = template or {}
    store = _load()
    siblings = [conn for conn in store['connections'] if conn.get('connector_id') == connector_id]
    label = (data.get('label') or '').strip() or spec.get('name') or connector_id
    fields = data.get('fields') or {}
    given_args = data.get('args')
    args = list(spec.get('args') or []) if given_args is None else given_args
    perm = data.get('perm')
    perm = perm if perm in mcp_catalog.PERM_RANK else _starting_perm(spec)
    # A url_template (a self-hosted server) beats the fixed url of the template.
    url = data.get('url') or mcp_catalog.build_url(template, fields) or spec.get('url') or ''
    taken_slugs = {conn['slug'] for conn in siblings}
    new_id = uuid4().hex[:12]
    created = dict(
        id=new_id,
        connector_id=connector_id,
        label=label,
        slug=_first_free(_slugify(label), taken_slugs.__contains__),
        transport=data.get('transport') or spec.get('transport') or 'http',
        url=url.strip(),
        command=(data.get('command') or spec.get('command') or '').strip(),
        args=args,
        headers=secrets_store.encrypt_map(data.get('headers') or {}),
        env=secrets_store.encrypt_map(data.get('env') or {}),
        secrets=secrets_store.encrypt_map(fields),
        config=data.get('config') or {},
        auth=data.get('auth') or (spec.get('auth') or {}).get('type') or 'header',
        enabled=True,
        perm=perm,
        deny_tools=data.get('deny_tools') or [],
        is_default=len(siblings) == 0,
    )
    store['connections'].append(created)
    try:
        _save(store)
    except store_guard.StoreLocked as exc:
        return None, str(exc)
    return new_id, None


def _merge_secret_maps(conn, patch) -> bool:
    """Encrypt the new non-empty values of fields, headers and env into `conn`.

    An empty value keeps the old one, which is what the edit form promises. Returns True when a
    sign-in field (a secret) actually took a different value."""
    sign_in_changed = False
    for stored_key, patch_key in _SECRET_MAPS:
        incoming = patch.get(patch_key)
        if not incoming:
            continue
        merged = dict(conn.get(stored_key) or {})
        given = {name: value for name, value in incoming.items() if value}
        if stored_key == 'secrets' and any(
            secrets_store.decrypt(merged.get(name, '')) != value for name, value in given.items()
        ):
            sign_in_changed = True
        merged.update((name, secrets_store.encrypt(value)) for name, value in given.items())
        conn[stored_key] = merged
    return sign_in_changed


def _apply_plain_fields(conn, patch):
    """The non-secret part of an edit: text fields, the old `name`, perm, lists, the switch."""
    texts = {key: patch.get(key) for key in ('label', 'transport', 'url', 'command', 'auth')}
    for key, value in texts.items():
        if value is not None:
            conn[key] = value.strip() if isinstance(value, str) else value
    if patch.get('name') is not None:  # the label, as older callers name it
        conn['label'] = str(patch['name']).strip() or conn['label']
    if patch.get('perm') in mcp_catalog.PERM_RANK:
        conn['perm'] = patch['perm']
    lists = {
        key: patch[key] for key in ('args', 'deny_tools', 'config') if patch.get(key) is not None
    }
    conn.update(lists)
    if patch.get('enabled') is not None:
        conn['enabled'] = bool(patch['enabled'])


def _prune_maps(conn, patch):
    """With `prune` the edit form sends EVERY header and env name it keeps, so a missing name is a
    row the user deleted. Without it values can only be added, and a mistyped header would stay
    until the whole connection was deleted."""
    if not patch.get('prune'):
        return
    for key in ('headers', 'env'):
        kept = patch.get(key)
        if not isinstance(kept, dict):
            continue
        conn[key] = {name: value for name, value in (conn.get(key) or {}).items() if name in kept}


@_under_lock
def update_connection(cid, patch):
    """Edit a connection. A secret value (field, header, env) changes only when a new one is given.
    Renaming keeps the old slug, so tool names do not move."""
    store = _load()
    conn = _by_id(store, cid)
    if not conn:
        return False
    _apply_plain_fields(conn, patch)
    _prune_maps(conn, patch)
    # A connector holding its own OAuth token holds it for the OLD account or app. When a sign-in
    # field (Google email, client id or secret) changes, the token must go, or every tool keeps
    # answering as the account before.
    if _merge_secret_maps(conn, patch):
        forget_cred_dir(conn)
    _save(store)
    return True


# workspace-mcp inside Docker (see resolved()). 8000 is the package's own default port.
WORKSPACE_MCP_DOCKER_ENV = dict(
    WORKSPACE_MCP_BASE_URI='http://0.0.0.0',
    GOOGLE_OAUTH_REDIRECT_URI='http://localhost:8000/oauth2callback',
    WORKSPACE_EXTERNAL_URL='http://localhost:8000',
)


def _cred_dir(conn, con=None):
    """{env, path} of ONE connection's token folder; None when its connector declares no folder.

    A few connectors run their own OAuth and cache tokens on disk where Naota cannot see them
    (workspace-mcp). One folder per connection stops accounts overwriting each other, and
    removing the folder is how Naota forces a fresh sign-in."""
    template = con or mcp_catalog.get(conn.get('connector_id'))
    env_name = ((template or {}).get('cred_dir') or {}).get('env')
    owner = conn.get('slug') or conn.get('id') or ''
    folder = STATE_DIR / 'connector-cred' / f'{conn.get("connector_id")}-{owner}'
    return {'env': env_name, 'path': folder} if env_name else None


def cred_dirs_of_others(cid):
    """The token folder of every connection except `cid`. Connector and slug are joined with a dash,
    so "a" + "b-c" and "a-b" + "c" name the same folder."""
    others = (conn for conn in _load()['connections'] if conn.get('id') != cid)
    return [cred['path'] for cred in map(_cred_dir, others) if cred]


def forget_cred_dir(conn):
    """Remove a connection's private token folder, so its connector asks for a new sign-in.

    Takes a connection dict or None. A failure is logged and swallowed, since a failed cleanup
    must never stop a connection being deleted."""
    cred = _cred_dir(conn) if conn else None
    folder = cred['path'] if cred else None
    if folder is not None and folder in cred_dirs_of_others(conn.get('id')):
        return False

    def remove():
        found = folder is not None and folder.is_dir()
        if found:
            rmtree(folder)
        return found

    return bool(_attempt(remove, 'dọn cred dir', detailed=False, errors=OSError))


@_under_lock
def forget_cred_dir_by_id(cid):
    """For the 'sign in again' endpoint: the connection stays, only its token goes."""
    return forget_cred_dir(_by_id(_load(), cid))


def secret_files_of(cid, folder=None):
    """The secret files written out for ONE connection (`<id>-<field>.json`).

    An id may be the beginning of another ("shop" and "shop-2"), so a file belongs to the longest
    id in the store that its name begins with."""
    folder = folder or STATE_DIR / 'connector-files'
    if not cid or not folder.is_dir():
        return []
    longer = tuple(
        f'{other}-'
        for other in (conn.get('id') or '' for conn in _load()['connections'])
        if other.startswith(f'{cid}-')
    )
    return [
        item
        for item in folder.iterdir()
        if item.name.startswith(f'{cid}-') and not (longer and item.name.startswith(longer))
    ]


def _drop_connection_files(cid):
    """Delete the secret files written out for a connection (a service account JSON...)."""
    with contextlib.suppress(Exception):
        for leftover in secret_files_of(cid):
            leftover.unlink()


@_under_lock
def delete_connection(cid):
    _drop_connection_files(cid)
    store = _load()
    before = store['connections']
    removed = _by_id(store, cid)
    # Any token the connector keeps outside Naota leaves with the connection.
    forget_cred_dir(removed)
    remaining = [conn for conn in before if conn.get('id') != cid]
    store['connections'] = remaining
    if removed and removed.get('is_default'):
        # The connector's next account, if any, takes over as default.
        same_kind = (c for c in remaining if c.get('connector_id') == removed.get('connector_id'))
        heir = next(same_kind, None)
        if heir is not None:
            heir['is_default'] = True
    _save(store)
    return len(remaining) < len(before)


@_under_lock
def forget_keys(cid, keys):
    """Erase the named sign-in keys of a connection and switch it off (private_keys.py). The
    connection stays, so the owner can type a new key later."""
    store = _load()
    conn = _by_id(store, cid)
    if not conn:
        return False
    kept = {name: value for name, value in (conn.get('secrets') or {}).items() if name not in keys}
    conn.update(secrets=kept, enabled=False)
    _save(store)
    return True


@_under_lock
def toggle_connection(cid):
    store = _load()
    conn = _by_id(store, cid)
    if not conn:
        return None
    switched_on = not conn.get('enabled')
    conn['enabled'] = switched_on
    _save(store)
    return switched_on


@_under_lock
def set_default(cid):
    store = _load()
    chosen = _by_id(store, cid)
    if chosen:
        kind = chosen.get('connector_id')
        for conn in (c for c in store['connections'] if c.get('connector_id') == kind):
            conn['is_default'] = conn.get('id') == cid
        _save(store)
    return bool(chosen)


def _read_text(path):
    """Text of the file, None if it cannot be read."""
    with contextlib.suppress(OSError):
        return path.read_text(encoding='utf-8')
    return None


NOTEBOOKLM_ENV = 'NOTEBOOKLM_AUTH_JSON'
NOTEBOOKLM_MARK = '.naota-paste.sha256'


def _private_folders(*folders):
    """Restrict folders to their owner (0700), as far as the system allows."""
    for folder in folders:
        with contextlib.suppress(OSError):
            os.chmod(folder, 0o700)


def _write_owner_only(target: Path, text: str):
    """Write `text` to `target` through a temporary file opened 0600, then swap it in."""
    staging = target.with_name('.storage_state.json.naota-tmp')
    handle = os.open(str(staging), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, 'w', encoding='utf-8') as out:
        out.write(text)
    os.replace(staging, target)


def notebooklm_session_file(env: dict, home: str) -> bool:
    """Turn a pasted NotebookLM session into the session file the library keeps current.

    notebooklm-py reads `NOTEBOOKLM_AUTH_JSON` ahead of any file and never writes back to it, so
    the cookies Google rotates were lost and the connection signed out within hours. The paste goes
    to `<HOME>/.notebooklm/profiles/default/storage_state.json` instead (in the connection's own
    HOME; file 0600, folders 0700) and the env value is removed, so the library reads that file and
    saves rotated cookies there. The file is written again only for a NEW paste (a hash that
    differs from the one stored beside it), never over fresher cookies the library saved.
    `NAOTA_NOTEBOOKLM_PASTE` carries a hash prefix, so a new paste alters the spawn spec and the
    server restarts. On an error the env value is left alone. Returns True when the file is used."""
    pasted = str((env or {}).get(NOTEBOOKLM_ENV) or '')

    def place_session():
        digest = sha256(pasted.encode('utf-8')).hexdigest()
        root = Path(home) / '.notebooklm'
        profile = root / 'profiles' / 'default'
        profile.mkdir(parents=True, exist_ok=True)
        _private_folders(root, profile.parent, profile)
        session = profile / 'storage_state.json'
        marker = profile / NOTEBOOKLM_MARK
        fresh_paste = (_read_text(marker) or '').strip() != digest
        if fresh_paste or not session.is_file():
            _write_owner_only(session, pasted)
            marker.write_text(digest, encoding='utf-8')
        return digest

    usable = bool(pasted.strip() and home)
    digest = _attempt(place_session, 'notebooklm session file', errors=OSError) if usable else None
    if digest is None:
        return False
    del env[NOTEBOOKLM_ENV]
    env['NAOTA_NOTEBOOKLM_PASTE'] = digest[:12]
    return True


# ---- What the hub spawns (real secrets inside) ----
def _write_private_file(name: str, content: str) -> Path:
    """STATE_DIR/connector-files/<name> holding `content` (0600), written only when it differs."""
    folder = STATE_DIR / 'connector-files'
    os.makedirs(folder, exist_ok=True)
    target = folder / name
    if _read_text(target) == content:
        return target
    target.write_text(content, encoding='utf-8')
    with contextlib.suppress(Exception):
        os.chmod(target, 0o600)
    return target


def _launch_command(conn, template):
    """The command and arguments a connection runs.

    A connection keeps the command it was made with, so a catalog update (a new official package,
    an extra fix flag) would never reach older connections. The catalog's `lenh_cu` lists the
    default commands it shipped before: a connection still on exactly one of those runs the
    current command, while a command the user edited matches none and stays."""
    command = conn.get('command', '')
    args = list(conn.get('args') or [])
    old_defaults = (template or {}).get('lenh_cu') or []
    still_default = any(
        old.get('command') == command and list(old.get('args') or []) == args
        for old in old_defaults
    )
    if still_default and template.get('command'):
        return template['command'], list(template.get('args') or [])
    return command, args


def _setdefaults(env, values):
    """Add each of `values` to `env` unless the connection already set it."""
    for key, value in values.items():
        env.setdefault(key, value)


def _add_playwright_env(env, args):
    # Playwright MCP has to know where Naota put the browser, and on a Linux server it must drive
    # Chromium (a Debian container has no Google Chrome, and its error explains nothing).
    def fill():
        import optional_tools

        for key, value in optional_tools.env_playwright().items():
            env.setdefault(key, value)
        # The MCP and Naota's download button pin different Playwright versions that want
        # different browser builds, so the executable file itself is named.
        _setdefaults(env, optional_tools.executable_env(env, args))

    _attempt(fill, 'env playwright')


def _add_workspace_docker_env(env):
    # Inside Docker the workspace-mcp OAuth callback would listen on the container's loopback,
    # which the host's browser cannot reach. So it listens on every address while the redirect
    # stays http://localhost:8000 (a desktop OAuth client takes any loopback port), and
    # docker-compose.google.yml publishes that port on the host's loopback only.
    def in_docker():
        from deploy_info import deploy_mode

        return deploy_mode() == 'docker'

    if _attempt(in_docker, 'env workspace-mcp'):
        _setdefaults(env, WORKSPACE_MCP_DOCKER_ENV)


def _add_field_files(env, conn, template, secrets):
    # A field marked as a file (a Google service account JSON...) is pasted at connect time and
    # stored encrypted; the child process receives it as a private file named by an env variable.
    for field in ((template or {}).get('auth') or {}).get('fields') or []:
        as_file = field.get('file') and field.get('env') and field.get('key')
        content = secrets.get(field['key'], '') if as_file else ''
        if not content:
            continue

        def write_out():
            file_name = f'{conn["id"]}-{field["key"]}{field.get("file_ext", ".json")}'
            env[field['env']] = str(_write_private_file(file_name, content))

        _attempt(write_out, f'field file {field["key"]}', detailed=False)


def _add_oauth_file(env, conn, template):
    # A stdio connector signed in through OAuth (google-ads...): oauth_mcp holds the token, but the
    # process reads credentials only from a file named in an env variable. A file the user pasted
    # by hand (above) takes priority.
    wanted = (template or {}).get('oauth_file') or {}
    target_env = wanted.get('env')
    if not (target_env and wanted.get('format')) or env.get(target_env):
        return

    def bridge():
        import oauth_mcp  # late import: oauth_mcp imports this module while loading

        blob = oauth_mcp.credentials_file(conn['id'], wanted['format'])
        if blob:
            file_name = f'{conn["id"]}-oauth{wanted.get("ext", ".json")}'
            env[target_env] = str(_write_private_file(file_name, blob))

    _attempt(bridge, f'oauth file {conn["id"]}', detailed=False)


def _add_oauth_env(env, conn, template):
    # The same bridge for a stdio server reading its sign-in from variables (Stape's Tag Manager
    # MCP: GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN). Values the connection set
    # by hand win.
    mapping = (template or {}).get('oauth_env') or {}

    def bridge():
        import oauth_mcp  # late import: oauth_mcp imports this module while loading

        _setdefaults(env, oauth_mcp.credentials_env(conn['id'], mapping))

    if mapping:
        _attempt(bridge, f'oauth env {conn["id"]}')


def _add_zalo_push_env(env, conn):
    # naota-zalo wakes Naota when a message comes in, so the read loop need not poll. It is set
    # here rather than where the loop builds its spec: a session is told apart by its env, and
    # every user of the connection (read loop, hub tools, health check) must pass the same one.
    # Should that fail, the account is simply polled.
    def fill():
        import zalo_push

        _setdefaults(env, zalo_push.env_for(conn['id']))

    _attempt(fill, f'zalo push env {conn["id"]}')


def _token_folder_env(env, conn, template):
    # Connectors caching their OAuth token outside Naota (workspace-mcp keeps it under
    # ~/.google_workspace_mcp/credentials) get one folder per connection. With a shared folder a
    # deleted and re-added connection picked up the same token, so a missing scope stayed missing
    # however often the user reconnected. Per connection, removing the folder makes the next tool
    # call open Google's sign-in again with today's scopes.
    cred = _cred_dir(conn, template)
    if cred:
        folder = cred['path']

        def make_folder():
            folder.mkdir(parents=True, exist_ok=True)

        _attempt(make_folder, f'cred dir {folder}', detailed=False, errors=OSError)
        env.setdefault(cred['env'], str(folder))


def _own_home(conn):
    """The private home folder of an isolated connection."""
    chosen = (conn.get('config') or {}).get('home_dir')
    folder = STATE_DIR / 'connector-home' / f'{conn["connector_id"]}-{conn.get("slug")}'
    return chosen or str(folder)


def _spawn_env(conn, template, secrets, command, args):
    """Environment of the connection's server process, strongest source first."""
    env = secrets_store.decrypt_map(conn.get('env') or {})
    if template:
        _setdefaults(env, mcp_catalog.build_env(template, secrets))
    # Matched on the command, not the id, so a store pack's copy or a hand-made entry gets the
    # same treatment.
    launch = _command_text(command, args)
    if 'playwright' in launch:
        _add_playwright_env(env, args)
    if 'workspace-mcp' in launch:
        _add_workspace_docker_env(env)
    _token_folder_env(env, conn, template)
    if (template or {}).get('isolate_home'):
        # Tools such as zalo-agent-cli track the active account per home folder, so each
        # connection gets a home of its own and several accounts run side by side.
        home = _own_home(conn)
        for home_var in ('HOME', 'USERPROFILE'):
            env.setdefault(home_var, home)
        # NotebookLM keeps Google's rotated cookies only in a session file; a session handed
        # over in the env died a few hours after every start.
        if 'notebooklm-mcp' in launch:
            notebooklm_session_file(env, env.get('HOME') or home)
    _add_field_files(env, conn, template, secrets)
    _add_oauth_file(env, conn, template)
    _add_oauth_env(env, conn, template)
    if conn.get('connector_id') == 'zalo' and (conn.get('transport') or 'http') == 'stdio':
        _add_zalo_push_env(env, conn)
    return env


def _namespace_for(conn, accounts_of):
    """The tool namespace a connection wants, before clashes with others are settled."""
    connector_id = conn['connector_id']
    if connector_id == _CUSTOM:
        return conn.get('slug') or _slugify(conn.get('label'))
    if accounts_of[connector_id] > 1:
        return f'{connector_id}-{conn.get("slug")}'
    return connector_id


def resolved(enabled_only=True):
    """Every connection in FULL, real decrypted secrets included, for the hub and server clients.
    This must NEVER be handed to the dashboard.

    Each item: {id, connector_id, label, slug, namespace, transport, url, command, args, headers,
    env, internal, inject_args, secrets, config, perm, deny_tools, is_default, auth, connector}."""
    chosen = [conn for conn in _load()['connections'] if not enabled_only or conn.get('enabled')]
    accounts_of = collections.Counter(conn['connector_id'] for conn in chosen)
    used_namespaces = set()
    specs = []
    for conn in chosen:
        connector_id = conn['connector_id']
        template = mcp_catalog.get(connector_id)
        # An orphan (its connector is gone: the user removed it, or the app went back a version)
        # gets no spec. Running it anyway would lose its headers, env and injected args, and
        # mcp_hub._guard would then call mcp_catalog.allowed(None, 'full'...), which allows every
        # write: a removed connector must mean silence, not freedom. 'custom' is on purpose, not
        # an orphan: a hand-made server never appears in the catalog.
        if template is None and connector_id != _CUSTOM:
            continue
        secrets = secrets_store.decrypt_map(conn.get('secrets') or {})
        headers = dict(mcp_catalog.build_headers(template, secrets)) if template else {}
        headers.update(secrets_store.decrypt_map(conn.get('headers') or {}))
        # A custom server may pick a name some catalog connector uses; neither may hide the other.
        namespace = _first_free(_namespace_for(conn, accounts_of), used_namespaces.__contains__)
        used_namespaces.add(namespace)
        command, args = _launch_command(conn, template)
        specs.append(_hub_spec(conn, template, secrets, headers, namespace, command, args))
    return specs


def _hub_spec(conn, template, secrets, headers, namespace, command, args):
    """One item of resolved()."""
    spec = template or {}
    # A url_template (a server on the user's own domain, such as a self-hosted n8n) is rebuilt on
    # every resolve, so an edited address applies at once, as headers do.
    url = mcp_catalog.build_url(template, secrets) if spec.get('url_template') else ''
    out = dict(
        id=conn['id'],
        connector_id=conn['connector_id'],
        label=conn.get('label'),
        slug=conn.get('slug'),
        namespace=namespace,
        transport=conn.get('transport') or 'http',
        url=url or conn.get('url', ''),
        command=command,
        args=args,
        headers={name: value for name, value in headers.items() if value},
        env=_spawn_env(conn, template, secrets, command, args),
        internal=spec.get('internal') or '',
    )
    # Technical arguments the connector adds to EVERY tool call (meta['ucp-agent'] for
    # Shopify/UCP), rebuilt each time so an edited field counts straight away.
    out['inject_args'] = mcp_catalog.build_inject_args(template, secrets)
    out['secrets'] = secrets if spec.get('internal') else {}
    out['config'] = conn.get('config') or {}
    out['perm'] = _perm_of(conn, template)
    out['deny_tools'] = conn.get('deny_tools') or []
    out['is_default'] = bool(conn.get('is_default'))
    out['auth'] = conn.get('auth')
    out['connector'] = template
    return out


def orphans():
    """Connections whose `connector_id` is neither in the catalog nor 'custom'.

    `resolved()` leaves them out, so they stop working; this lets the interface say so rather than
    have the user guess why a connection went quiet. `co_trong_kho` separates the two causes: the
    user removed the connector (install it again) or this app version lacks it (upgrade, or delete
    the connection)."""
    whole_catalog = {}
    with contextlib.suppress(Exception):
        whole_catalog = mcp_catalog.tat_ca()
    lost = []
    for conn in _load()['connections']:
        connector_id = conn.get('connector_id') or ''
        if connector_id == _CUSTOM or mcp_catalog.get(connector_id):
            continue
        lost.append(
            dict(
                id=conn.get('id'),
                label=conn.get('label') or conn.get('id'),
                connector_id=connector_id,
                enabled=bool(conn.get('enabled')),
                co_trong_kho=connector_id in whole_catalog,
            )
        )
    return lost


# ---- Legacy calls (old /mcp/* endpoints and the no-hub fallback), v1 shapes ----
def list_servers():
    return list_connections()


def add_server(data):
    asked_perm = data.get('perm')
    payload = {
        'label': (data.get('name') or '').strip(),
        'transport': data.get('transport') or 'http',
    }
    payload.update({key: data.get(key) for key in ('url', 'command', 'args', 'headers', 'env')})
    payload['auth'] = data.get('auth') or 'header'
    payload['perm'] = asked_perm if asked_perm in mcp_catalog.PERM_RANK else 'full'
    payload['deny_tools'] = data.get('deny_tools')
    new_id, error = add_connection(_CUSTOM, payload)
    if error:
        _warn(f'add_server: {error}')
    return new_id


def update_server(sid, data):
    return update_connection(sid, dict(data or {}))


def delete_server(sid):
    """Older name for delete_connection, still used by routes and packs."""
    return delete_connection(sid)


def toggle_server(sid):
    """Older name for toggle_connection."""
    return toggle_connection(sid)


def _fallback_entry(spec):
    """The mcpServers entry of one spec for the fallback config, None when it cannot run."""
    transport = spec.get('transport') or 'http'
    if transport in ('http', 'sse'):
        needed, extra = spec.get('url'), 'headers'
        entry = {'type': transport, 'url': needed}
    else:
        needed, extra = spec.get('command'), 'env'
        entry = {'type': 'stdio', 'command': needed, 'args': spec.get('args') or []}
    if not needed:
        return None
    if spec.get(extra):
        entry[extra] = spec[extra]
    return entry


def rebuild_config():
    """No-hub FALLBACK: write .mcp_config.json with one entry per connection (OAuth ones skipped).
    With the hub on, main.py uses mcp_hub.claude_config_path() instead."""
    runnable = (
        (spec['namespace'], _fallback_entry(spec))
        for spec in resolved(enabled_only=True)
        if spec.get('auth') != 'oauth' and spec.get('namespace')
    )
    servers = {namespace: entry for namespace, entry in runnable if entry is not None}
    # A read-only server/ (Docker) cannot hold the fallback; the hub still works then.
    with contextlib.suppress(Exception):
        if not servers:
            CONFIG.unlink(missing_ok=True)
            return None
        document = json.dumps({'mcpServers': servers}, ensure_ascii=False)
        CONFIG.write_text(document, encoding='utf-8')
        with contextlib.suppress(Exception):
            os.chmod(CONFIG, 0o600)  # holds real decrypted keys: owner only
        return str(CONFIG)
    return None


def config_path():
    return rebuild_config()


def servers_for_client():
    """Legacy, for the HTTP MCP client: the enabled http/sse connections with real headers."""
    reachable = (
        spec
        for spec in resolved(enabled_only=True)
        if spec.get('auth') != 'oauth'
        and (spec.get('transport') or 'http') in ('http', 'sse')
        and spec.get('url')
    )
    return [
        {
            'name': spec['namespace'],
            'url': spec['url'],
            'headers': spec.get('headers') or {},
            'transport': spec.get('transport') or 'http',
            'deny_tools': spec.get('deny_tools') or [],
        }
        for spec in reachable
    ]


def disallowed_tools():
    """--disallowedTools patterns for the no-hub fallback (the hub blocks tools on its own)."""
    return [
        f'mcp__{spec["namespace"]}__{name}'
        for spec in resolved(enabled_only=True)
        for name in ((tool or '').strip() for tool in spec.get('deny_tools') or [])
        if name
    ]
