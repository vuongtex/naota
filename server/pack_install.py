"""Installing and removing extension packs: open the zip, inspect it, ask, and only then shelve it.

Why this is not part of `packs.py`
----------------------------------
`packs.py` sits on the hot path: `mcp_catalog.load()` reaches it on every chat turn, so it may import
only `config`, `secrets_store`, `fastyaml` and the standard library, which keeps it clear of import
cycles and of deadlocks with `plugins_host`. Installing is the opposite: it happens a handful of
times in the life of an install and has to touch `purge`, `mcp_hub` and `mcp_store`. Two different
rhythms, two modules.

Two steps, and the first one shelves NOTHING
--------------------------------------------
`soi()` opens the zip, applies every rule, extracts into `packs-staging/` and reports exactly what is
about to happen, together with the file's `sha256`. `cai()` goes ahead only when the caller hands
that same sha256 back. That ties **what was on the screen to what gets installed**: nothing can
change between the moment the owner reads the consent screen and the moment they press Install.

Staging lives OUTSIDE `packs/` on purpose: `packs._quet()` only scans `packs/`, so a pack waiting
for consent can never be half loaded.

Zip rules: refuse by default
----------------------------
A zip from a stranger is hostile data until shown otherwise. Each rule below closed a real hole
somewhere, none of them is hypothetical:

- **Traversal** (`../../x`) and **absolute paths** overwrite files outside the pack folder.
- **Symlinks**: a member called `plugin.py` that points at `.secret_key` would be served back whole
  by any endpoint that reads files. `zipfile` does not stop this; `external_attr` has to be checked.
- **Exec bits**: the mode stored in the archive is never trusted; files always get 0o644.
- **Compression ratio**: 42 KB growing into 4 GB is a way to fill the server's disk.
- **Sensitive names** (`.env`, `*.pem`, `id_rsa*`): nothing a pack needs to carry, and exactly what
  passes for a real file once it sits in the tree.
- **Zip only, never tar**: Python 3.12's tar extraction still defaults to `filter=None`, which
  follows symlinks and absolute paths. That door stays shut.
- **Manifest size cap** before `safe_load`: `SafeLoader` still expands anchors, and a few MB of
  aliases is an out-of-memory crash.

Removal is clean, and the pack's connections go WITH it
-------------------------------------------------------
There is no "keep the connection, just in case". An orphaned connection is a row that still holds
its command, url and secret. `mcp_store.resolved` refuses to build a dial spec for it now, but a
dead row carrying a credential is still a credential left behind. The dialog names every connection
and the owner confirms; nothing is removed silently.
"""

from __future__ import annotations

import asyncio, contextlib, hashlib, json, os, shutil, stat, sys, threading, time  # noqa: E401
import zipfile  # the only archive format accepted (tar would follow symlinks on extract)
from pathlib import Path

import packs, localefmt, pack_fetch  # noqa: E401
from config import STATE_DIR

LEDGER = STATE_DIR / 'packs.json'
STAGING = STATE_DIR / 'packs-staging'

# Limits: generous next to a real pack (a manifest, some YAML, a few icons), tight enough that a
# hostile file cannot eat the disk.
MAX_ZIP = 25 * 1024 * 1024  # the uploaded archive
MAX_GIAI_NEN = 40 * 1024 * 1024  # everything once extracted
MAX_MOT_TEP = 5 * 1024 * 1024  # any single member
MAX_SO_TEP = 500
MAX_TI_LE = 100  # extracted / compressed, against zip bombs
MAX_MANIFEST = 256 * 1024
STAGING_TTL = 30 * 60  # an inspected pack nobody installed is cleared after 30 minutes

# Top-level folders a pack may carry. Anything else is skipped without a word (README, LICENSE,
# .github...), but a sensitive name rejects the whole pack.
_ALLOWED_TOP_FOLDERS = ('connectors', 'plugins', 'assets', 'pages', 'docs')
_FORBIDDEN_NAMES = ('.env', '.git', 'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519')
_FORBIDDEN_SUFFIXES = ('.pem', '.p12', '.pfx', '.key', '.ppk')
# Code nobody can read before installing it: the consent screen shows sources only.
_COMPILED_SUFFIXES = ('.pyc', '.pyo', '.pyd', '.so', '.dll', '.dylib', '.exe', '.com', '.scr', '.msi')

_PLUGIN_ENTRY_FILES = ('plugin.py', '__init__.py')


def _now() -> float:
    return time.time()


def _say(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def _failure(stage: str, error: str, **extra) -> dict:
    """The error reply every step of install and removal hands back."""
    return {'ok': False, 'stage': stage, 'error': error, **extra}


def _slash_path(name: str) -> str:
    return name.replace('\\', '/')


def _path_parts(name: str) -> list:
    """The non-empty pieces of a member name, with either kind of slash."""
    return [piece for piece in _slash_path(name).split('/') if piece]


def _manifest_file(folder: Path):
    """The pack manifest inside `folder`, under whichever accepted name it uses; None when absent."""
    candidates = (folder / name for name in packs.MANIFEST_TEN)
    return next((path for path in candidates if path.is_file()), None)


def _plugin_folders(pack_dir: Path) -> list:
    """Names of the folders under `<pack>/plugins`, sorted; [] when the pack has none."""
    root = pack_dir / 'plugins'
    return sorted(sub.name for sub in root.iterdir() if sub.is_dir()) if root.is_dir() else []


def _attempt(errors: list, work, describe, catch=Exception) -> None:
    """Run one clean-up step; a failure of the `catch` kind goes into `errors` as `describe(exc)`.

    Install and removal both carry on past a step that fails: the main job is already done, and
    one missing piece is reported rather than undoing it.
    """
    try:
        work()
    except catch as exc:
        errors.append(describe(exc))


def _trash_path(pack_id: str) -> Path:
    """A one-off folder name next to the packs, for a copy that is about to be deleted."""
    return packs.PACKS_DIR / f'.trash-{pack_id}-{int(_now())}'


def _inside(folder: Path, root: Path) -> bool:
    return root.resolve() in folder.resolve().parents


# ---------------------------------------------------------------- the install ledger


def _ledger_backup():
    """The .bak copy of the ledger, as written, or {} when it cannot be read either."""
    with contextlib.suppress(Exception):
        return json.loads(LEDGER.with_suffix('.json.bak').read_text(encoding='utf-8'))
    return {}


def doc_so() -> dict:
    """The install ledger: pack id -> what was installed, when, from where and whether it is on."""
    try:
        data = json.loads(LEDGER.read_text(encoding='utf-8'))
    except OSError:
        return {}
    except Exception as exc:
        print(f'[packs] sổ cài đặt hỏng: {exc}', file=sys.stderr)
        # A broken ledger falls back to the .bak copy. Losing the ledger means losing the CONSENT
        # record of packs that run code, and the consequence points the safe way: such a pack asks
        # again instead of starting on its own.
        return _ledger_backup()
    return data if isinstance(data, dict) else {}


def _companion_state(pack_id: str, row) -> str:
    if row:
        return 'disabled' if row.get('enabled') is False else 'installed'
    # Copied in by hand, so no ledger row: that counts as installed, the rule `packs.py` uses.
    return 'installed' if (packs.PACKS_DIR / pack_id).is_dir() else 'missing'


def companion_packs(catalog: dict, connector_ids) -> list:
    """Connected services whose extra tools ship in a store pack (catalog field `companion_pack`).

    The three Zalo plugins (send images, tag people, read group images) left the app for the store
    pack `naota.zalo`, so people who never use Zalo do not carry them. The Zalo connection itself
    stayed in the app, because a pack cannot declare the QR sign-in. Naota never installs a pack on
    its own, so a machine that already used Zalo would lose those tools without a word: this list
    lets the Connect page say so and open the pack's consent screen. `state` is installed |
    disabled | missing."""
    ledger = doc_so()
    in_use = set(connector_ids or ())
    wanted = []
    for connector_id, card in (catalog or {}).items():
        card = card or {}
        pack_id = str(card.get('companion_pack') or '').strip()
        if pack_id and connector_id in in_use:
            wanted.append((connector_id, card, pack_id))
    return [
        {
            'connector_id': connector_id,
            'name': card.get('name') or connector_id,
            'pack': pack_id,
            'state': _companion_state(pack_id, ledger.get(pack_id)),
        }
        for connector_id, card, pack_id in wanted
    ]


def _ghi_so(ledger: dict) -> None:
    """Write the ledger atomically, keeping the previous one as .bak, then drop the packs cache."""
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    if LEDGER.is_file():
        with contextlib.suppress(OSError):
            shutil.copy2(LEDGER, LEDGER.with_suffix('.json.bak'))
    scratch = LEDGER.with_suffix('.json.tmp')
    scratch.write_text(json.dumps(ledger, ensure_ascii=False, indent=1), encoding='utf-8')
    scratch.replace(LEDGER)
    packs.invalidate()


# ---------------------------------------------------------------- zip rules


def _is_symlink(info: zipfile.ZipInfo) -> bool:
    return stat.S_ISLNK((info.external_attr >> 16) & 0o170000)


def _forbidden_piece(piece: str) -> str:
    """Why one path piece is refused (a secret's name or a private key), '' when it is fine."""
    lowered = piece.lower()
    if lowered in _FORBIDDEN_NAMES or lowered.startswith('id_rsa'):
        return _say(f'tên tệp không cho phép: {piece}', f'file name not allowed: {piece}')
    if lowered.endswith(_FORBIDDEN_SUFFIXES):
        return _say(
            f'tệp khoá riêng không cho phép: {piece}', f'private key file not allowed: {piece}'
        )
    if lowered == '__pycache__' or lowered.endswith(_COMPILED_SUFFIXES) or '.so.' in lowered:
        return _say(
            f'không nhận mã đã biên dịch: {piece}', f'compiled code is not accepted: {piece}'
        )
    return ''


def _member_problem(member_name: str) -> str:
    """Why a member is refused, or '' when it is fine."""
    path = _slash_path(member_name)
    if path.startswith('/') or (len(path) > 1 and path[1] == ':'):
        return _say('đường dẫn tuyệt đối', 'absolute path')
    pieces = _path_parts(path)
    if '..' in pieces:
        return _say('đường dẫn leo ra ngoài', 'path escapes the folder')
    return next((why for why in map(_forbidden_piece, pieces) if why), '')


def _wrapper_folder(member_names) -> str:
    """The single folder every member sits in, when the zip was made with one around everything.

    A GitHub zipball and most hand-made zips put it all inside `<repo>-<sha>/`. Recognising that
    folder and peeling it off matters: otherwise the manifest is one level down and every such
    pack is reported as having none."""
    split = [_path_parts(name) for name in member_names]
    # A file at the top level means there is no wrapper.
    if any(len(pieces) < 2 for pieces in split):
        return ''
    tops = {pieces[0] for pieces in split}
    return tops.pop() if len(tops) == 1 else ''


def _zip_rule_broken(info: zipfile.ZipInfo) -> str:
    """The first rule a single member breaks, '' when it keeps them all (the running total aside)."""
    name = info.filename
    if _is_symlink(info):
        return _say(f'chứa liên kết tượng trưng: {name}', f'contains a symbolic link: {name}')
    problem = _member_problem(name)
    if problem:
        return f'{problem} ({name})'
    if info.file_size > MAX_MOT_TEP:
        return _say(f'tệp quá lớn: {name}', f'file too large: {name}')
    squeezed = info.compress_size and info.file_size / max(info.compress_size, 1) > MAX_TI_LE
    if squeezed:
        return _say(f'tỉ lệ nén bất thường ở {name}', f'abnormal compression ratio in {name}')
    return ''


def _check_members(zf: zipfile.ZipFile) -> tuple[list, str, str]:
    """Walk every member through every rule: (members to keep, wrapper folder, refusal reason)."""
    members = [info for info in zf.infolist() if not info.is_dir()]
    count = len(members)
    if count == 0:
        return [], '', _say('tệp nén rỗng', 'the archive is empty')
    if count > MAX_SO_TEP:
        return (
            [],
            '',
            _say(
                f'quá nhiều tệp ({count} > {MAX_SO_TEP})',
                f'too many files ({count} > {MAX_SO_TEP})',
            ),
        )
    running = 0
    for info in members:
        reason = _zip_rule_broken(info)
        running += info.file_size
        if not reason and running > MAX_GIAI_NEN:
            reason = _say(
                'tổng dung lượng sau giải nén vượt trần',
                'total size after extraction exceeds the limit',
            )
        if reason:
            return [], '', reason
    return members, _wrapper_folder([info.filename for info in members]), ''


def _extract_members(zf, members, wrapper: str, target: Path) -> None:
    """Extract by hand rather than with the library's bulk call, so the file mode is OURS."""
    target_root = target.resolve()
    prefix = wrapper + '/'
    for info in members:
        relative = _slash_path(info.filename)
        if wrapper and relative.startswith(prefix):
            relative = relative[len(prefix) :]
        if relative:
            out_path = (target / relative).resolve()
            if target_root not in out_path.parents:
                raise ValueError(f'member thoát khỏi thư mục đích: {info.filename}')
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as source, open(out_path, 'wb') as sink:
                shutil.copyfileobj(source, sink, 64 * 1024)
            with contextlib.suppress(OSError):
                os.chmod(out_path, 0o644)


# ---------------------------------------------------------------- inspect, then install


def zip_too_large(du_lieu: bytes) -> dict:
    """{} when the upload is within MAX_ZIP; otherwise the error dict both installers send back."""
    size = len(du_lieu)
    if size > MAX_ZIP:
        size_mb, cap_mb = size // 1024 // 1024, MAX_ZIP // 1024 // 1024
        return _failure(
            'verify',
            _say(
                f'tệp quá lớn ({size_mb}MB, trần {cap_mb}MB)',
                f'file too large ({size_mb}MB, limit {cap_mb}MB)',
            ),
        )
    return {}


def extract_checked(du_lieu: bytes, kho: Path, tam_zip: Path) -> dict:
    """Check the zip against every rule above, then unpack it into `kho`, choosing file modes ourselves.

    The pack installer and the plugin-zip installer (`plugin_install.py`) both use it, so there is
    exactly one zip extractor to keep safe. Returns {"ok": True, "root": <wrapper folder peeled
    off, or "">} or the error dict to hand straight back to the caller."""
    tam_zip.parent.mkdir(parents=True, exist_ok=True)
    tam_zip.write_bytes(du_lieu)
    reply = None
    try:
        with zipfile.ZipFile(tam_zip) as zf:
            members, wrapper, reason = _check_members(zf)
            if reason:
                reply = _failure('verify', reason)
            else:
                kho.mkdir(parents=True, exist_ok=True)
                _extract_members(zf, members, wrapper, kho)
                reply = {'ok': True, 'root': wrapper}
    except zipfile.BadZipFile:
        reply = _failure('verify', _say('không phải tệp .zip hợp lệ', 'not a valid .zip file'))
    except Exception as exc:
        shutil.rmtree(kho, ignore_errors=True)
        reply = _failure('extract', f'{type(exc).__name__}: {exc}')
    finally:
        with contextlib.suppress(OSError):
            tam_zip.unlink()
    return reply


# A staging folder is named after the first 16 hex characters of the zip's sha256, not all 64.
# Windows limits a path to 260 characters unless long paths are on, and a pack with a deeply nested
# skill already reached about 262 under a 93-character data folder: the full hash alone took 48 of
# them and extraction died with FileNotFoundError. 64 bits still never collide in practice, and
# staging_id and sha256 remain the full hash, so the consent check in cai() and in
# plugin_install.install() is untouched.
STAGING_NAME_LEN = 16


def is_sha256(value: str) -> bool:
    """True for a complete 64-character lowercase sha256 hex digest: the only staging_id cai() takes."""
    return len(value) == 64 and set(value) <= set('0123456789abcdef')


def staging_dir(root: Path, sha: str) -> Path:
    """Where, under `root`, the wrapper folder of a staged zip with this sha256 sits."""
    return root / sha[:STAGING_NAME_LEN]


def _clear_if_stale(entry: Path, cutoff: float) -> bool:
    """Delete one staging entry older than `cutoff`; True when it went."""
    if entry.stat().st_mtime >= cutoff:
        return False
    if entry.is_dir():
        shutil.rmtree(entry, ignore_errors=True)
    else:
        entry.unlink()
    return True


def don_staging(ttl: int = STAGING_TTL, root: Path = None) -> int:
    """Clear what was inspected but never installed; returns how many entries went.

    `root` lets the plugin-zip installer (`plugin_install.py`) clean its own staging folder by the
    same rule; left out, it is the pack staging folder."""
    base = root if root is not None else STAGING
    if not base.is_dir():
        return 0
    # ttl <= 0 means "keep nothing", so even an entry made this very instant has to go. A strict
    # comparison with now - 0 would spare a folder created within the same clock tick, which is
    # precisely the one a caller of don_staging(0) wants gone.
    cutoff = _now() + 1 if ttl <= 0 else _now() - ttl
    cleared = 0
    for entry in list(base.iterdir()):
        with contextlib.suppress(OSError):
            cleared += _clear_if_stale(entry, cutoff)
    return cleared


def _connectors_already_taken(pack_id: str, manifest: dict, ledger: dict) -> tuple[set, list]:
    """Connector ids other packs or the app already use, and the installed packs this one replaces.

    An upgrade of the same pack does not clash with its own old connectors, or every upgrade would
    report itself as a duplicate. The same goes for a pack it replaces under a new id (`replaces`):
    those connectors are its own too."""
    taken = set()
    with contextlib.suppress(Exception):
        import mcp_catalog

        taken = set(mcp_catalog.tat_ca()) | set(packs.connector_layers())
    replaced = [old for old in packs.ma_thay_the(manifest, pack_id) if old in ledger]
    own = [ledger.get(pack_id)] + [ledger.get(old) for old in replaced]
    for row in own:
        taken -= set((row or {}).get('connectors') or [])
    return taken, replaced


def _bundled_name_clashes(plugin_slugs: list) -> list:
    """Plugins of the pack named like a plugin that ships with Naota."""
    with contextlib.suppress(Exception):
        import plugins_host

        return sorted(set(plugin_slugs) & plugins_host._slug_bundled())
    return []


def _staged_plugins(pack_dir: Path) -> list:
    """Plugin folders of a staged pack that hold an entry file, in name order."""
    root = pack_dir / 'plugins'
    if not root.is_dir():
        return []
    return [
        sub.name
        for sub in sorted(root.iterdir())
        if sub.is_dir() and any((sub / f).is_file() for f in _PLUGIN_ENTRY_FILES)
    ]


def _installed_before(previous, replaced: list, ledger: dict):
    """What the consent screen shows as installed now: this version, or the pack it replaces."""
    if previous:
        return {'version': previous.get('version')}
    if replaced:
        return {'version': (ledger.get(replaced[0]) or {}).get('version'), 'replaces': replaced}
    return None


def soi(du_lieu: bytes, ten_tep: str = '') -> dict:
    """Open the zip, check every rule, extract into staging. Shelve NOTHING.

    Returns exactly what the consent screen shows, plus the `sha256` that `cai()` checks against."""
    don_staging()
    too_large = zip_too_large(du_lieu)
    if too_large:
        return too_large
    sha = hashlib.sha256(du_lieu).hexdigest()
    # Staging layout: STAGING/<sha16>/<pack id>/. <sha16> is only a WRAPPER; <pack id> is the pack
    # folder, because `packs._nap_mot` takes the FOLDER NAME as the id, so it must equal the id in
    # the manifest, exactly as once installed. Without the wrapper the folder would be named after
    # the hash and every pack would be told "folder name is not a valid id". The wrapper uses a
    # short hash prefix: see staging_dir().
    wrapper_dir = staging_dir(STAGING, sha)
    unpacked = wrapper_dir / '_giai-nen'
    STAGING.mkdir(parents=True, exist_ok=True)
    if wrapper_dir.is_dir():
        shutil.rmtree(wrapper_dir, ignore_errors=True)

    extracted = extract_checked(du_lieu, unpacked, STAGING / f'{wrapper_dir.name}.zip')
    if not extracted.get('ok'):
        return extracted

    def refuse(error: str) -> dict:
        shutil.rmtree(unpacked, ignore_errors=True)
        return _failure('validate', error)

    manifest_path = _manifest_file(unpacked)
    if manifest_path is None:
        return refuse(_say('trong gói không có naota-pack.yaml', 'the pack has no naota-pack.yaml'))
    if manifest_path.stat().st_size > MAX_MANIFEST:
        return refuse(_say('manifest quá lớn', 'manifest too large'))

    # The id is the FOLDER NAME, and a zip has no folder yet: read the id from the manifest and
    # rename the staging folder to match, so `packs._nap_mot` checks it just as it will installed.
    try:
        manifest = packs._doc_file(manifest_path)
        pack_id = str((manifest or {}).get('id') or '').strip()
    except Exception as exc:
        return refuse(_say(f'manifest lỗi: {exc}', f'manifest error: {exc}'))
    if not packs._ID_RE.match(pack_id):
        return refuse(_say(f'id gói không hợp lệ: {pack_id!r}', f'invalid pack id: {pack_id!r}'))

    pack_dir = wrapper_dir / pack_id
    if pack_dir.is_dir():
        shutil.rmtree(pack_dir, ignore_errors=True)
    unpacked.replace(pack_dir)

    ledger = doc_so()
    taken, replaced = _connectors_already_taken(pack_id, manifest, ledger)
    report = packs._nap_mot(pack_dir, taken)
    code_files = sorted(_slash_path(str(p.relative_to(pack_dir))) for p in pack_dir.rglob('*.py'))

    # The pack's plugins are listed for the consent screen, and a name that matches a plugin bundled
    # with the app is REFUSED. Here rather than at load time: a pack quietly replacing `naota_task`
    # or `naota_schedule` behind a screen that only says "this pack runs code" is exactly the kind
    # of surprise to avoid, and the owner has to see why BEFORE anything lands on disk.
    plugin_slugs = _staged_plugins(pack_dir)
    clashes = _bundled_name_clashes(plugin_slugs)
    if clashes:
        shutil.rmtree(wrapper_dir, ignore_errors=True)
        names = ', '.join(clashes)
        return _failure(
            'validate',
            _say(
                f'gói mang plugin trùng tên plugin có sẵn của Naota: {names}. '
                'Đổi tên trong gói rồi thử lại.',
                f'the pack carries a plugin with the same name as a built-in Naota plugin: {names}. '
                'Rename it in the pack and try again.',
            ),
        )

    valid = report['ok']
    problem = report['error']
    # Licence terms the owner must accept, and files this machine will fetch from the official
    # source at install time (pack_fetch). Both are refused here when malformed, so the consent
    # screen never shows a half-understood pack.
    terms, terms_problem = pack_fetch.license_terms(manifest)
    fetch, fetch_problem = pack_fetch.fetch_spec(manifest)
    unusable = terms_problem or fetch_problem or _fetch_without_terms(terms, fetch)
    if unusable:
        shutil.rmtree(wrapper_dir, ignore_errors=True)
        return _failure('validate', unusable)
    vault = _vault_contents(pack_dir)
    if fetch and fetch['kind'] == 'github' and not (vault or {}).get('skills'):
        # The skills arrive at install time: list the ones the manifest promises.
        vault = dict(vault or {})
        vault['skills'] = [str(name) for name in (manifest.get('provides') or {}).get('skills') or []]
    return {
        'ok': bool(valid),
        'stage': 'validate' if not valid else '',
        'error': problem if not valid else '',
        'warning': problem if valid else '',
        'staging_id': sha,
        'sha256': sha,
        'filename': ten_tep,
        'id': pack_id,
        'name': report['name'],
        'description': report['description'],
        'version': report['version'],
        'author': report.get('author') or {},
        'tier': report['tier'],
        'connectors': report['connectors'],
        'plugins': plugin_slugs,
        # Inbox channels the pack adds (`provides.channels`). The consent screen spells out what a
        # channel may do: speak to customers in the shop's name and open a public webhook, which
        # "runs code" alone does not convey.
        'channels': list(report.get('channels') or []),
        # Agents, workflows and skills are written into the owner's BRAIN, not the pack folder, so
        # they show on the consent screen more plainly than connectors: they are the only part of a
        # pack that reaches where the owner writes their own things.
        'vault': vault,
        'license_terms': terms,
        'fetch': fetch,
        'py_files': code_files,
        'size': len(du_lieu),
        'da_cai': _installed_before(ledger.get(pack_id), replaced, ledger),
        # Installed packs this one replaces (new id); the consent screen says the old one is removed.
        'replaces': replaced,
    }


def _brain_step(work, complaint: str, fallback):
    """Run a brain-content step; a failure is logged and `fallback(exc)` is returned instead.

    The brain part never blocks an install: the pack folder is the part that has to be right.
    """
    try:
        return work()
    except Exception as exc:
        print(f'[packs] {complaint}: {exc}', file=sys.stderr)
        return fallback(exc)


def _vault_contents(folder):
    """What the pack would write into a brain; {} when that module fails, which never blocks install."""

    def listing():
        import pack_content_glue

        return pack_content_glue.carried(folder)

    return _brain_step(listing, 'không đọc được năng lực brain của gói', lambda exc: {})


def _write_to_brain(pack_id: str, pack_dir: Path, brain_root: str) -> dict:
    """Copy the pack's agents, workflows and skills into the brain; failures come back under 'loi'."""

    def placing():
        import pack_content_glue

        return pack_content_glue.content().install(pack_id, pack_dir, brain_root)

    return _brain_step(placing, 'ghi năng lực vào brain', lambda exc: {'loi': [str(exc)]})


def _swap_in(staged: Path, destination: Path, trash: Path, keep_old=None) -> str:
    """Move the staged pack to its final folder, parking any old copy in `trash` first.

    os.replace onto a folder that is NOT empty fails on Windows and POSIX alike, so the old copy has
    to move aside before the new one moves in. Returns '' or the error text; on failure the old
    copy is put back when it can be. Once the new one is in place the old copy is handed to
    `keep_old(trash)` (an update keeps it for pack_rollback) and deleted when that declines."""
    parked = False
    problem = ''
    try:
        if destination.exists():
            destination.replace(trash)
            parked = True
        shutil.move(str(staged), str(destination))
    except Exception as exc:
        if parked and not destination.exists():
            with contextlib.suppress(OSError):
                trash.replace(destination)
        problem = f'{type(exc).__name__}: {exc}'
    finally:
        both_there = parked and trash.exists() and destination.exists()
        if both_there and not (keep_old and keep_old(trash)):
            shutil.rmtree(trash, ignore_errors=True)
    return problem


def _staged_pack(sha: str, consent: str):
    """(staged pack folder, wrapper folder, refusal) for a staging id handed back by the screen."""
    wrapper_dir = staging_dir(STAGING, sha)
    known = is_sha256(sha) and wrapper_dir.is_dir() and _inside(wrapper_dir, STAGING)
    if not known:
        return (
            None,
            wrapper_dir,
            _say(
                'bản soi đã hết hạn, hãy chọn lại tệp',
                'the preview has expired, please choose the file again',
            ),
        )
    if not consent or consent != sha:
        # The heart of the two-step flow: what was shown is what gets installed.
        return (
            None,
            wrapper_dir,
            _say(
                'nội dung gói đã đổi so với lúc xem, hãy xem lại',
                'the pack changed since you previewed it, please review it again',
            ),
        )
    staged = [sub for sub in wrapper_dir.iterdir() if sub.is_dir()]
    if len(staged) != 1:
        return (
            None,
            wrapper_dir,
            _say(
                'bản soi hỏng, hãy chọn lại tệp',
                'the preview is broken, please choose the file again',
            ),
        )
    return staged[0], wrapper_dir, ''


def _ledger_row(installed: dict, enabled: bool, sha: str, source, pack_dir: Path, takeover):
    row = {
        'version': installed.get('version', ''),
        'enabled': enabled,
        'tier': installed.get('tier', 'data'),
        'installed_at': _now(),
        'sha256': sha,
        'source': source or {'kind': 'zip'},
        # Fingerprint of the code: a later stage checks it again at LOAD time, not only at install.
        # Whoever can write plugin.py can write this ledger too, so the gate belongs at loading.
        'code_digest': _digest_ma(pack_dir),
        'connectors': installed.get('connectors') or [],
        'plugins': _plugin_folders(pack_dir),
    }
    if takeover['aliases']:
        row['plugin_aliases'] = takeover['aliases']
    if takeover['ids']:
        row['replaced'] = takeover['ids']
    return row


def _fetch_without_terms(terms, fetch) -> str:
    if terms or not fetch:
        return ''
    return _say(
        'gói tải từ nguồn ngoài thì phải khai license_terms để người dùng đồng ý trước',
        'a pack that fetches from an outside source must declare license_terms for the owner to accept',
    )


# Packs being fetched right now, so a second press of Install does not start a second download.
_FETCHING: set = set()
_FETCHING_LOCK = threading.Lock()


def fetch_files(staging_id: str, consent_sha256: str, *, license_ack: bool = False) -> dict:
    """First half of an install: download what the pack fetches into its staging folder.

    It can take minutes, so the route runs it in a worker thread and only then calls `cai` with the
    result on the event loop, where every other change to the ledger happens too. {'ok': True} at
    once for a pack that fetches nothing."""
    sha = str(staging_id or '').strip()
    staged_dir, _wrapper, refusal = _staged_pack(sha, consent_sha256)
    if refusal:
        return _failure('commit', refusal)
    manifest = _manifest(staged_dir)
    terms, terms_problem = pack_fetch.license_terms(manifest)
    fetch, fetch_problem = pack_fetch.fetch_spec(manifest)
    unusable = terms_problem or fetch_problem or _fetch_without_terms(terms, fetch)
    if unusable:
        return _failure('validate', unusable)
    if terms and not license_ack:
        # The licence box on the consent screen is mandatory: no tick, no install.
        return {
            **_failure(
                'consent',
                _say(
                    f'Giấy phép của gói này: {terms["name"]}. Đọc điều khoản và tick ô đồng ý trước khi cài.',
                    f'Licence of this pack: {terms["name"]}. Read the terms and tick the box before installing.',
                ),
            ),
            'code': 'license_ack_required',
        }
    if not fetch:
        return {'ok': True}
    with _FETCHING_LOCK:
        if sha in _FETCHING:
            busy = _say('Gói này đang được tải, chờ chút nhé.', 'This pack is already being downloaded, please wait.')
            return {**_failure('fetch', busy), 'code': 'fetch_busy'}
        _FETCHING.add(sha)
    try:
        # Downloaded HERE, on the owner's machine, from the official source: NAOTA never hands
        # out these files (their licences do not allow it).
        fetched = pack_fetch.run(fetch, staged_dir)
    finally:
        with _FETCHING_LOCK:
            _FETCHING.discard(sha)
    if not fetched.get('ok'):
        return {**_failure('fetch', fetched.get('error') or ''), 'code': 'fetch_failed'}
    return fetched


def cai(
    staging_id: str,
    consent_sha256: str,
    *,
    enable: bool = False,
    nguon: dict = None,
    brain_root: str = '',
    license_ack: bool = False,
    fetched: dict = None,
) -> dict:
    """Shelve an inspected pack. All or nothing: whichever step fails, things stay as they were.

    `fetched`: what `fetch_files` returned for this pack; without it the download happens in here."""
    sha = str(staging_id or '').strip()
    staged_dir, wrapper_dir, refusal = _staged_pack(sha, consent_sha256)
    if refusal:
        return _failure('commit', refusal)
    pack_id = staged_dir.name
    if not packs._ID_RE.match(pack_id):
        return _failure('commit', _say('id gói không hợp lệ', 'invalid pack id'))
    # Refuse to install what the inspection reported broken. Without this a pack with a bad
    # manifest would still get in just because the owner clicked through the warning.
    recheck = packs._nap_mot(staged_dir, set())
    if not recheck['ok']:
        return _failure('validate', recheck['error'])
    staged_manifest = _manifest(staged_dir)
    terms, _ = pack_fetch.license_terms(staged_manifest)
    fetch, _ = pack_fetch.fetch_spec(staged_manifest)
    if fetched is None or (terms and not license_ack):
        fetched = fetch_files(sha, consent_sha256, license_ack=license_ack)
    if not fetched.get('ok'):
        return fetched

    packs.PACKS_DIR.mkdir(parents=True, exist_ok=True)
    pack_dir = packs.PACKS_DIR / pack_id
    # The row of the version this install replaces: an update keeps that version aside so the
    # owner can go back to it from the Store (pack_rollback).
    previous_row = doc_so().get(pack_id)
    kept = []

    def keep_old(parked: Path) -> bool:
        import pack_rollback

        kept.append(bool(pack_rollback.keep(pack_id, parked, previous_row, sha)))
        return kept[-1]

    error = _swap_in(staged_dir, pack_dir, _trash_path(pack_id), keep_old)
    if error:
        if fetched.get('added'):
            pack_fetch.remove_claude_plugin(fetched['plugin'])
        return _failure('commit', error)
    shutil.rmtree(wrapper_dir, ignore_errors=True)

    # A pack that REPLACES older ones (new id): move what they left behind to the new id and remove
    # them. This comes BEFORE the pack list is reread (an old pack's connector still on disk would
    # make the new pack's connector of the same name a duplicate) and before writing into the brain
    # (the old pack's capability record must carry the new name first, or every skill it placed
    # would look like someone else's).
    takeover = _thay_the(packs.ma_thay_the(_manifest(pack_dir), pack_id), pack_id, pack_dir)

    packs.invalidate()
    installed = next((p for p in packs.installed() if p['id'] == pack_id), None) or {}
    if any(kept) and not installed.get('ok'):
        # The new version does not load here: the version that ran before goes back in place,
        # rather than leaving the owner with a pack that does nothing.
        import pack_rollback

        why = installed.get('error') or ''
        if pack_rollback.undo_failed_update(pack_id):
            return {
                'ok': False,
                'stage': 'validate',
                'code': 'update_rolled_back',
                'error': _say(
                    f'Bản mới không chạy được ({why}). Naota giữ bản đang dùng.',
                    f'The new version does not run ({why}). Naota kept the version in use.',
                ),
            }

    # Agents, workflows and skills go into the brain AFTER the pack folder is settled, so if this
    # part fails the pack is still properly installed rather than half done.
    vault_report = _write_to_brain(pack_id, pack_dir, brain_root) if brain_root else {}

    # When an enabled pack is replaced the new one is enabled too, since an update must not quietly
    # switch off something that runs. BUT only for the official store's release (security fix):
    # `replaces` is declared by the pack itself, so a stranger's pack claiming
    # `replaces: ["naota.zalo"]` used to come up enabled though the owner left it off, and ran its
    # plugin.py inside the server with the old pack's Zalo data.
    enabled = _bat_sau_cai(enable, takeover, pack_id, sha)
    ledger = doc_so()
    for old in takeover['ids']:
        ledger.pop(old, None)
    ledger[pack_id] = _ledger_row(installed, enabled, sha, nguon, pack_dir, takeover)
    if terms:
        ledger[pack_id]['license_ack'] = {'name': terms['name'], 'url': terms['url'], 'at': _now()}
    if fetch:
        ledger[pack_id]['fetched_from'] = fetch['url']
    if fetched.get('plugin'):
        # `added` survives an update of the pack: by then the plugin is there because of Naota.
        before = (previous_row or {}).get('claude_plugin') or {}
        added = bool(fetched.get('added') or (before.get('id') == fetched['plugin'] and before.get('added')))
        ledger[pack_id]['claude_plugin'] = {'id': fetched['plugin'], 'added': added}
    _ghi_so(ledger)
    return {
        'ok': True,
        'id': pack_id,
        'enabled': enabled,
        'replaced': takeover['ids'],
        'tier': installed.get('tier', 'data'),
        'connectors': installed.get('connectors') or [],
        'vault': vault_report,
        'warning': installed.get('error') or _left_out_note(fetched.get('left_out')),
    }


def _left_out_note(files) -> str:
    """Which files of the source were not installed (code Naota would load, keys, links)."""
    if not files:
        return ''
    shown = ', '.join(files[:5]) + ('...' if len(files) > 5 else '')
    return _say(
        f'Bỏ {len(files)} tệp của nguồn vì lý do an toàn: {shown}',
        f'Left out {len(files)} files of the source for safety: {shown}',
    )


def _manifest(thu_muc: Path) -> dict:
    """The pack manifest of an installed folder as a dict; {} when missing or unreadable."""
    path = _manifest_file(thu_muc)
    data = None
    with contextlib.suppress(Exception):
        data = packs._doc_file(path) if path else {}
    return data if isinstance(data, dict) else {}


def _ban_kho_chinh_thuc(pid: str, sha: str) -> bool:
    """True when the OFFICIAL store index lists exactly this sha256 as the zip of this pack id.

    The index comes over HTTPS from the default store URL (a custom `store_url` does not count), so
    a pack id and hash found there were published by the Naota store, not picked by whoever built
    the zip."""
    with contextlib.suppress(Exception):
        import packs_store

        if packs_store.url_kho() != packs_store.STORE_MAC_DINH:
            return False
        listings = [x for x in packs_store._doc_cache().get('packs') or [] if isinstance(x, dict)]
        mine = next((x for x in listings if x.get('id') == pid), None)
        if mine is not None:
            listed_sha = str((mine.get('download') or {}).get('sha256') or '')
            return bool(sha) and listed_sha.lower() == sha.lower()
    return False


def _bat_sau_cai(enable, thay: dict, pid: str, sha: str) -> bool:
    """On/off for a freshly installed pack: what the owner chose, or the replaced pack's state when
    (and only when) this zip is the official store's release of that pack id."""
    return True if enable else bool(thay.get('enabled')) and _ban_kho_chinh_thuc(pid, sha)


def _plugin_pairs(old_plugins: list, new_plugins: list) -> dict:
    """Old plugin slug -> new one: same name means the same plugin, and one on each side pair up."""
    pairs = {slug: slug for slug in old_plugins if slug in new_plugins}
    single = len(old_plugins) == 1 and len(new_plugins) == 1
    return pairs if pairs or not single else {old_plugins[0]: new_plugins[0]}


def _take_over_one(old_id: str, old_row: dict, pid: str, new_plugins: list, result: dict) -> None:
    """Carry what one replaced pack left behind over to `pid`, then delete its folder."""
    errors = result['errors']
    old_plugins = [str(slug) for slug in (old_row.get('plugins') or [])]
    pairs = _plugin_pairs(old_plugins, new_plugins)
    # Aliases from an even older rename keep pointing on to the new name.
    for alias, target in (old_row.get('plugin_aliases') or {}).items():
        if target in pairs:
            result['aliases'][str(alias)] = pairs[target]
    plugin_data = STATE_DIR / 'plugin-data'
    for old_slug, new_slug in pairs.items():
        if old_slug != new_slug:
            result['aliases'][old_slug] = new_slug
            source, destination = plugin_data / old_slug, plugin_data / new_slug

            def move_data():
                if source.is_dir() and not destination.exists():
                    source.replace(destination)

            _attempt(errors, move_data, lambda exc: f'plugin-data {old_slug}: {exc}', OSError)

    def unload_old():
        import plugins_host

        for slug in old_plugins:
            plugins_host.unload(slug)

    _attempt(errors, unload_old, lambda exc: f'unload {old_id}: {exc}')

    def move_record():
        import pack_content_glue

        old_record = pack_content_glue.ledger_file(old_id)
        new_record = pack_content_glue.ledger_file(pid)
        if old_record.is_file() and not new_record.exists():
            old_record.replace(new_record)

    _attempt(errors, move_record, lambda exc: f'packs-state {old_id}: {exc}', OSError)
    old_dir = packs.PACKS_DIR / old_id
    if old_dir.is_dir() and _inside(old_dir, packs.PACKS_DIR):
        trash = _trash_path(old_id)

        def drop_folder():
            old_dir.replace(trash)
            shutil.rmtree(trash, ignore_errors=True)

        _attempt(errors, drop_folder, lambda exc: f'{old_id}: {exc}', OSError)


def _thay_the(ma_cu: list, pid: str, dich: Path) -> dict:
    """Pack `pid` replaces the packs `ma_cu` (new id): carry over what they left, then remove them.

    Carried over: each plugin's private data (`plugin-data/<slug>`: tokens, settings), the brain
    capability record (`packs-state/<id>.json`), and `plugin_aliases` so an `/ext/<old slug>/`
    address already pasted somewhere still reaches the new plugin. The old pack's connections and
    brain capabilities are NOT deleted: they belong to the new pack now. A step that fails is logged
    and skipped; the new pack is already in place, and a missing piece of old data is no reason to
    fail the whole install."""
    ledger = doc_so()
    result = {'ids': [], 'enabled': False, 'aliases': {}, 'errors': []}
    new_plugins = _plugin_folders(dich)
    for old_id in ma_cu:
        old_row = ledger.get(old_id)
        if old_id != pid and isinstance(old_row, dict):
            result['ids'].append(old_id)
            result['enabled'] = result['enabled'] or bool(old_row.get('enabled', True))
            _take_over_one(old_id, old_row, pid, new_plugins, result)
    for message in result['errors']:
        print(f'[packs] thay gói cũ bằng {pid}: {message}', file=sys.stderr)
    if result['ids']:
        with contextlib.suppress(Exception):
            import plugins_host

            plugins_host.invalidate()
        packs.invalidate()
    return result


def _digest_ma(thu_muc: Path) -> str:
    """SHA256 over every .py file of the pack, in path order; '' when the pack has no code.

    plugins_host computes the same value at load time and compares, so both must agree bit for bit:
    for each file, its slash-separated relative path (UTF-8) and then its bytes."""
    digest = hashlib.sha256()
    hashed_any = False
    for path in sorted(thu_muc.rglob('*.py')):
        # A file that cannot be read still leaves its path in the digest, as plugins_host does.
        with contextlib.suppress(OSError):
            digest.update(_slash_path(str(path.relative_to(thu_muc))).encode('utf-8'))
            digest.update(path.read_bytes())
            hashed_any = True
    return digest.hexdigest() if hashed_any else ''


def dat_bat_tat(pid: str, bat: bool) -> dict:
    """Switch an installed pack on or off in the ledger."""
    ledger = doc_so()
    if pid in ledger:
        ledger[pid]['enabled'] = bool(bat)
        _ghi_so(ledger)
        return {'ok': True, 'enabled': bool(bat)}
    return {
        'ok': False,
        'error': _say(
            'gói này không có trong sổ cài đặt', 'this pack is not in the install ledger'
        ),
    }


# ---------------------------------------------------------------- removal

# What _compat_range returns when there is no manifest to read a range from.
_NO_RANGE = object()


def _compat_range(pack_dir: Path):
    """The pack's `compat.app` range, or _NO_RANGE when its manifest is missing or unreadable."""
    manifest_path = _manifest_file(pack_dir)
    if manifest_path is not None:
        with contextlib.suppress(Exception):
            return ((packs._doc_file(manifest_path) or {}).get('compat') or {}).get('app')
    return _NO_RANGE


def quet_tuong_thich() -> list:
    """At startup, switch OFF every pack whose `compat.app` range no longer fits this Naota version.

    Needed although the installer checked: `update.sh` runs `git pull` and `updater.py` runs
    `git reset --hard`, and neither runs the installer again. Without this pass the `compat` range
    would act once, at the first install, and be decoration after that.

    OFF rather than deleted, with the reason recorded: downgrade Naota and upgrade again, and the
    pack simply runs again."""
    ledger = doc_so()
    disabled = []
    for installed in packs.installed():
        pack_id = installed['id']
        row = ledger.get(pack_id)
        switched_on = row and row.get('enabled', True)
        app_range = _compat_range(Path(installed['dir'])) if switched_on else _NO_RANGE
        if app_range is _NO_RANGE:
            continue
        fits, why = packs._hop_compat(app_range)
        if not fits:
            row['enabled'] = False
            row['disabled_reason'] = why
            disabled.append({'id': pack_id, 'reason': why})
            print(f"[packs] tắt '{pack_id}': {why}", file=sys.stderr)
    if disabled:
        _ghi_so(ledger)
    return disabled


def _folder_bytes(folder: Path) -> int:
    total = 0
    with contextlib.suppress(OSError):
        total = sum(f.stat().st_size for f in folder.rglob('*') if f.is_file())
    return total


def ke_hoach_go(pid: str) -> dict:
    """What removing this pack takes away. The removal dialog is drawn from exactly this."""
    installed = next((p for p in packs.installed() if p['id'] == pid), None)
    if installed is None:
        return {'ok': False, 'error': _say('không tìm thấy gói', 'pack not found')}
    pack_connectors = set(installed['connectors'])
    connections = []
    with contextlib.suppress(Exception):
        import mcp_store

        connections = [
            {'id': c['id'], 'label': c.get('label') or c['id']}
            for c in mcp_store.list_connections()
            if c.get('connector_id') in pack_connectors
        ]
    pack_dir = Path(installed['dir'])
    data_root = STATE_DIR / 'plugin-data'
    plugin_data = (
        [
            sub.name
            for sub in data_root.iterdir()
            if sub.is_dir() and (pack_dir / 'plugins' / sub.name).is_dir()
        ]
        if data_root.is_dir()
        else []
    )
    vault = {'xoa': [], 'giu': []}
    with contextlib.suppress(Exception):
        import pack_content_glue

        vault = pack_content_glue.content().preview_removal(pid)
    return {
        'ok': True,
        'id': pid,
        'name': installed['name'],
        'tier': installed['tier'],
        'connectors': installed['connectors'],
        'connections': connections,
        'bytes': _folder_bytes(pack_dir),
        'plugin_data': plugin_data,
        'vault': vault,
        # Named only when Naota added it: a plugin the owner had before stays.
        'claude_plugin': _added_plugin(doc_so().get(pid)),
    }


def _added_plugin(row) -> str:
    """The Claude Code plugin this ledger row brought in, or ''."""
    plugin = (row or {}).get('claude_plugin') or {}
    return str(plugin.get('id') or '') if plugin.get('added') else ''


async def go(pid: str, *, purge_data: bool = False, purge_audit: bool = False) -> dict:
    """Remove the pack and what hangs off it. Connections made from its connectors go WITH it.

    Why keeping them is not offered: an orphaned connection is still a row with its command, url
    and secret. `mcp_store.resolved` now refuses to build a dial spec for it, so it cannot run, but
    a dead row carrying a credential is still a credential left lying around. The dialog names each
    one and the owner confirms first; that is where the decision is made, not in a hidden checkbox."""
    plan = ke_hoach_go(pid)
    if not plan.get('ok'):
        return plan
    report = {'ok': True, 'id': pid, 'connections_purged': [], 'errors': []}
    errors = report['errors']

    import purge

    for connection in plan['connections']:
        label = connection['label']
        try:
            outcome = await purge.purge_connection(
                connection['id'], mode='trash', purge_audit=purge_audit
            )
            busy = outcome.get('busy')
            if not busy:
                report['connections_purged'].append(label)
        except Exception as exc:
            errors.append(f'{label}: {exc}')
            busy = False
        if busy:
            return {
                'ok': False,
                'busy': True,
                'error': _say(
                    f"Kết nối '{label}' đang chạy dở một việc. Chờ nó xong rồi gỡ.",
                    f"Connection '{label}' is in the middle of a job. "
                    'Wait for it to finish, then uninstall.',
                ),
            }

    # STOP the pack's plugins before touching the folder: `unload` runs on_unload and drops the
    # module from sys.modules. Skip it and the pack is gone while its code still lives in the
    # process, along with any thread or socket it opened.
    def stop_plugins():
        import plugins_host

        for slug in (doc_so().get(pid) or {}).get('plugins') or []:
            plugins_host.unload(slug)
        plugins_host.invalidate()

    _attempt(
        errors,
        stop_plugins,
        lambda exc: _say(f'dừng plugin của gói: {exc}', f'stopping the pack plugins: {exc}'),
    )

    pack_dir = packs.PACKS_DIR / pid
    if pack_dir.is_dir() and _inside(pack_dir, packs.PACKS_DIR):
        trash = _trash_path(pid)
        try:
            pack_dir.replace(trash)
            shutil.rmtree(trash, ignore_errors=True)
        except OSError as exc:
            errors.append(_say(f'xoá thư mục gói: {exc}', f'deleting the pack folder: {exc}'))

    if purge_data:
        data_root = STATE_DIR / 'plugin-data'
        doomed = [data_root / slug for slug in plan.get('plugin_data') or []]
        for data_dir in doomed:
            if data_dir.is_dir() and _inside(data_dir, data_root):
                shutil.rmtree(data_dir, ignore_errors=True)

    # Remove the brain capabilities, and ONLY those still untouched. Whatever the owner edited is
    # kept and reported: the pack reinstalls in three seconds, what they wrote does not.
    def clean_brain():
        import pack_content_glue

        report['vault'] = pack_content_glue.content().remove(pid)

    _attempt(
        errors,
        clean_brain,
        lambda exc: _say(
            f'dọn năng lực trong brain: {exc}', f'cleaning capabilities in the brain: {exc}'
        ),
    )

    ledger = doc_so()
    row = ledger.pop(pid, None) or {}
    _ghi_so(ledger)

    # The Claude Code plugin this pack brought in goes with it, unless the owner had it before.
    plugin = _added_plugin(row)
    if plugin:
        problem = await asyncio.to_thread(pack_fetch.remove_claude_plugin, plugin)
        if problem:
            errors.append(problem)

    def forget_previous():
        import pack_rollback

        pack_rollback.forget(pid)

    def refresh_hub():
        import mcp_hub

        mcp_hub.invalidate_cache()

    _attempt(errors, forget_previous, lambda exc: f'packs-previous: {exc}')
    _attempt(
        errors,
        refresh_hub,
        lambda exc: _say(f'làm mới cache: {exc}', f'refreshing the cache: {exc}'),
    )
    return report
